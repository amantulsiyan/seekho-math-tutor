"""Tutor messages in Hindi or Hinglish, without letting the translator touch the maths.

1. Every piece of maths (`3x + 6 = 18`, "x = 16/3", plain numbers like 22) is swapped
   for a placeholder ⟦0⟧, ⟦1⟧ … before the text goes to the LLM.
2. The LLM translates only the words.
3. The reply is rejected (and the English shown) if any placeholder is missing,
   duplicated or invented, so a number can never be changed or added.
4. The restored text is checked by the leak guard again by the caller.
"""
from __future__ import annotations

import re

LANGS = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}

# order matters: backtick maths first, then "x = 16/3", then bare numbers
_MATH = re.compile(
    r"`[^`]+`"
    r"|\b[a-z]\s*=\s*-?\d+(?:[./]\d+)?"
    r"|(?<![\w⟦])-?\d+(?:[./]\d+)?(?![\w⟧])"
)
_PH = re.compile(r"⟦(\d+)⟧")

SYSTEM = {
    "hi": ("You translate a friendly maths tutor's messages for a Class 10 student in India into simple, "
           "natural Hindi (Devanagari script), the way a kind school teacher speaks. Keep it short. "
           "Common maths words students know in English (equation, bracket, step, term, sign) may stay in English."),
    "hinglish": ("You translate a friendly maths tutor's messages for a Class 10 student in India into Hinglish: "
                 "Hindi written in Roman (English) letters, mixed with English words, the way Indian students text. "
                 "Example: 'Yeh line dekho, yahan kuch galat ho gaya hai.' Keep it short and friendly."),
}
RULES = ("Rules: tokens like ⟦0⟧ stand for maths. Copy every token exactly once, unchanged, and add no new "
         "numbers or maths. Never solve anything. Reply JSON: {\"messages\": [\"...\", ...]} with one "
         "translation per input message, in the same order.")


def protect(text: str) -> tuple[str, list[str]]:
    """Replace maths with ⟦n⟧ placeholders. Returns (text, maths pieces)."""
    pieces: list[str] = []

    def sub(m):
        pieces.append(m.group())
        return f"⟦{len(pieces) - 1}⟧"

    return _MATH.sub(sub, text), pieces


def restore(text: str, pieces: list[str]) -> str | None:
    """Put the maths back. None if placeholders were lost, repeated or invented."""
    found = [int(n) for n in _PH.findall(text)]
    if sorted(found) != list(range(len(pieces))):
        return None
    return _PH.sub(lambda m: pieces[int(m.group(1))], text)


class Translator:
    def __init__(self, llm):
        self.llm = llm
        self.cache: dict[tuple[str, str], str] = {}
        self.last_error: str | None = None      # surfaced in the session trace

    def translate(self, texts: list[str], lang: str) -> list[str | None]:
        """Translate a batch; an entry is None where translation failed (caller keeps English)."""
        if lang == "en" or self.llm is None or not texts:
            return [None] * len(texts)
        out: list[str | None] = [self.cache.get((t, lang)) for t in texts]
        todo = [i for i, o in enumerate(out) if o is None]
        if not todo:
            return out
        protected = [protect(texts[i]) for i in todo]
        try:
            reply = self.llm.text_json(
                SYSTEM[lang] + "\n" + RULES,
                '{"messages": ' + _json_list([p[0] for p in protected]) + "}")
            translated = reply.get("messages") if isinstance(reply, dict) else None
        except Exception as exc:
            self.last_error = str(exc)
            translated = None
        if not isinstance(translated, list) or len(translated) != len(todo):
            return out
        for i, (pt, pieces), tr in zip(todo, protected, translated):
            if isinstance(tr, str) and (r := restore(tr, pieces)):
                out[i] = r
                self.cache[(texts[i], lang)] = r
        return out


def _json_list(items: list[str]) -> str:
    import json
    return json.dumps(items, ensure_ascii=False)
