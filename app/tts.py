"""Read tutor messages aloud: Deepgram Aura voices, OpenAI as the Hindi fallback.

Two parts:
  speakable()   tutor text -> words a voice can say. Maths in backticks is spelled
                out ("3x + 6 = 18" -> "3 x plus 6 equals 18"), in English or in the
                Hindi words students hear in class ("barabar", "ka square").
  synthesize()  words -> MP3, cached on disk so a repeated hint costs nothing.

Which voice speaks:
  English, Hinglish   Deepgram (DEEPGRAM_API_KEY). Hinglish is Roman letters, so an
                      English voice can say it.
  Hindi               Deepgram has no Hindi voice, so OpenAI speaks it if
                      OPENAI_API_KEY is set; otherwise read-aloud is off in Hindi.
Only this file talks to speech APIs.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import uuid

import anyio
import httpx
from pathlib import Path

from .llm.base import LLMError

CACHE_DIR = Path(__file__).resolve().parent.parent / "cache" / "tts"
MAX_CHARS = 1200                      # Deepgram's limit is 2000 per request

DEEPGRAM_URL = "https://api.deepgram.com/v1/speak"
DEEPGRAM_DEFAULT_MODEL = "aura-2-thalia-en"
DEEPGRAM_LANGS = ("en", "hinglish")    # no Hindi voice on Deepgram
OPENAI_DEFAULT_MODEL = "gpt-4o-mini-tts"
OPENAI_DEFAULT_VOICE = "marin"

INSTRUCTIONS = {
    "en": "You are a warm, patient maths tutor talking to a school student. Speak clearly at a calm pace, "
          "with a light Indian English accent. Pause briefly around maths expressions.",
    "hi": "You are a warm, patient maths teacher in India. Speak natural, simple Hindi at a calm pace, "
          "like a kind school teacher. English maths words (plus, minus, equation) are said the Indian way.",
    "hinglish": "You are a warm, patient maths tutor in India. The text is Hinglish: Hindi written in Roman "
                "letters, mixed with English. Pronounce the Hindi words as Hindi, naturally, at a calm pace.",
}

# spoken maths words; Hinglish uses the same words as Hindi, written in Roman letters
_WORDS = {
    "en": {"=": "equals", "+": "plus", "-": "minus", "*": "times", "/": "divided by", "frac": "by",
           "sq": "squared", "cube": "cubed", "pow": "to the power", "root": "the square root of",
           "pm": "plus or minus", "or": "or"},
    "hi": {"=": "बराबर", "+": "प्लस", "-": "माइनस", "*": "गुणा", "/": "भाग", "frac": "बटा",
           "sq": "का स्क्वेयर", "cube": "का क्यूब", "pow": "की पावर", "root": "का स्क्वेयर रूट",
           "pm": "प्लस माइनस", "or": "या"},
    "hinglish": {"=": "barabar", "+": "plus", "-": "minus", "*": "guna", "/": "bhaag", "frac": "bata",
                 "sq": "ka square", "cube": "ka cube", "pow": "ki power", "root": "ka square root",
                 "pm": "plus minus", "or": "ya"},
}

_MATH_SPAN = re.compile(r"`([^`]+)`")


def say_maths(expr: str, lang: str = "en") -> str:
    """One maths expression -> spoken words."""
    w = _WORDS.get(lang, _WORDS["en"])
    s = expr.replace("−", "-").replace("–", "-").replace("×", "*").replace("·", "*").replace("÷", "/")
    s = s.replace("²", "^2").replace("³", "^3").replace("+-", "±")
    s = re.sub(r"\bsqrt\s*", "√", s)

    # square root: "√(x+1)" / "√9" -> marker words placed in the right order for the language
    def root(m):
        inner = m.group(1) or m.group(2)
        return f" {w['root']} {inner} " if lang == "en" else f" {inner} {w['root']} "
    s = re.sub(r"√\s*(?:\(([^()]*)\)|(\w+))", root, s)

    s = re.sub(r"\^\s*2\b", f" {w['sq']} ", s)
    s = re.sub(r"\^\s*3\b", f" {w['cube']} ", s)
    s = re.sub(r"\^\s*(-?\w+)", rf" {w['pow']} \1 ", s)
    s = re.sub(r"(\d)\s*/\s*(\d)", rf"\1 {w['frac']} \2", s)          # 16/3 -> 16 by 3
    s = s.replace("±", f" {w['pm']} ")
    s = re.sub(r"(?<=[\w)])\s*-\s*|^\s*-\s*|(?<=[=(])\s*-\s*", f" {w['-']} ", s)
    for op in ("=", "+", "*", "/"):
        s = s.replace(op, f" {w[op]} ")
    s = re.sub(r"\bor\b", w["or"], s)
    s = re.sub(r"(\d)([a-zA-Z])", r"\1 \2", s)                         # 3x -> 3 x
    s = s.replace("(", " ").replace(")", " ")
    return re.sub(r"\s+", " ", s).strip()


def speakable(text: str, lang: str = "en") -> str:
    """A tutor message -> text for the voice: maths spelled out, markup removed."""
    out = _MATH_SPAN.sub(lambda m: f" {say_maths(m.group(1), lang)} ", text)
    out = out.replace("`", "").replace("*", "")
    out = re.sub(r"\s+([.,?!:;])", r"\1", out)
    return re.sub(r"\s+", " ", out).strip()[:MAX_CHARS]


def _cache_key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]


def _backend(lang: str) -> str | None:
    """Which service speaks this language, or None if none is configured."""
    if lang in DEEPGRAM_LANGS and os.getenv("DEEPGRAM_API_KEY"):
        return "deepgram"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return None


def languages() -> list[str]:
    """Languages read-aloud works in with the keys that are set."""
    return [l for l in INSTRUCTIONS if _backend(l)]


def available() -> bool:
    return bool(languages())


# ---------- streaming ----------
# The browser first POSTs the text (prepare), gets an id, then points an <audio>
# element at GET /api/tts/<id>. Audio is passed on chunk by chunk as the provider
# sends it, so playback starts after the first chunk, not the whole file.

OPENAI_URL = "https://api.openai.com/v1/audio/speech"
_PENDING: dict[str, tuple[str, str, str]] = {}      # id -> (backend, lang, words)
_MAX_PENDING = 500


def _model(backend: str) -> str:
    if backend == "deepgram":
        return os.getenv("DEEPGRAM_TTS_MODEL", DEEPGRAM_DEFAULT_MODEL)
    return os.getenv("OPENAI_TTS_MODEL", OPENAI_DEFAULT_MODEL) + "/" + os.getenv("OPENAI_TTS_VOICE", OPENAI_DEFAULT_VOICE)


def prepare(text: str, lang: str = "en") -> str:
    """Register a message to be spoken; returns the id to stream it from.
    Raises ValueError for empty text, LLMError if no voice is set up for the language."""
    if lang not in INSTRUCTIONS:
        lang = "en"
    words = speakable(text, lang)
    if not words:
        raise ValueError("Nothing to read aloud.")
    backend = _backend(lang)
    if backend is None:
        raise LLMError("Read-aloud isn't set up for this language. Add DEEPGRAM_API_KEY to .env "
                       "(Hindi also needs OPENAI_API_KEY).")
    key = _cache_key(backend, _model(backend), lang, words)
    if len(_PENDING) >= _MAX_PENDING:
        _PENDING.pop(next(iter(_PENDING)))
    _PENDING[key] = (backend, lang, words)
    return key


def _request(backend: str, lang: str, words: str) -> httpx.Request:
    if backend == "deepgram":
        return httpx.Request("POST", DEEPGRAM_URL,
                             params={"model": _model("deepgram"), "encoding": "mp3"},
                             headers={"Authorization": f"Token {os.environ['DEEPGRAM_API_KEY']}"},
                             json={"text": words})
    model, voice = _model("openai").split("/", 1)
    return httpx.Request("POST", OPENAI_URL,
                         headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                         json={"model": model, "voice": voice, "input": words,
                               "instructions": INSTRUCTIONS[lang], "response_format": "mp3"})


async def open_stream(key: str):
    """Start speaking a prepared message. Returns an async iterator of MP3 chunks.

    The provider's status is checked *before* returning, so a failure becomes a
    proper HTTP error instead of a broken audio stream. Raises KeyError for an
    unknown id and LLMError if the provider refuses.

    Async on purpose: when the listener hangs up (taps stop, or plays another
    message) the server cancels the generator, and its `finally` closes the
    provider connection and removes the half-written file straight away.
    """
    path = CACHE_DIR / f"{key}.mp3"
    if path.exists():
        data = path.read_bytes()

        async def cached():
            yield data
        return cached()
    backend, lang, words = _PENDING[key]
    client = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10))
    try:
        resp = await client.send(_request(backend, lang, words), stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        raise LLMError(f"Text-to-speech failed: {exc}") from exc
    if resp.status_code != 200:
        detail = (await resp.aread())[:200].decode("utf-8", "replace")
        await resp.aclose(); await client.aclose()
        raise LLMError(f"Text-to-speech failed: {backend} returned {resp.status_code} {detail}")

    async def chunks():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # each stream gets its own temp file, so two plays of the same message never clash
        part = CACHE_DIR / f"{key}.{uuid.uuid4().hex[:8]}.part"
        complete = False
        try:
            with open(part, "wb") as f:
                async for chunk in resp.aiter_bytes():
                    f.write(chunk)
                    yield chunk
            complete = True
        finally:
            # file work first (no awaits, so cancellation can't skip it). The cache is
            # only an optimisation: a file error must never break audio already sent.
            with contextlib.suppress(OSError):
                if complete:
                    part.replace(path)      # only a finished clip goes in the cache
                    _PENDING.pop(key, None)
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)   # gone already if it was moved into the cache
            with anyio.CancelScope(shield=True):   # still close the connection if cancelled
                await resp.aclose(); await client.aclose()
    return chunks()


async def _collect(text: str, lang: str) -> bytes:
    return b"".join([c async for c in await open_stream(prepare(text, lang))])


def synthesize(text: str, lang: str = "en") -> bytes:
    """Whole MP3 in one go (for scripts)."""
    return anyio.run(_collect, text, lang)
