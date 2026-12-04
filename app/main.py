"""FastAPI app: photo -> confirm lines -> tutor conversation.

Routes
  POST /api/analyze          photo(s) -> transcribed question + lines (student confirms next)
  POST /api/start            confirmed question + lines -> first tutor turn
  POST /api/respond          student action -> next tutor turn + state
  GET  /api/session/{id}     state + full trace (for the demo / debugging)
"""
from __future__ import annotations

import json
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .extractor import extract
from .llm.base import LLMError
from .parser import ParseError, is_readable_math
from .llm_tutor import LLMTutor
from .tutor import Tutor
from .walkthrough import Walkthrough
from . import tts
from .bot import webhook as tg_webhook

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

TRACE_DIR = ROOT / "traces"
MAX_UPLOAD = 12 * 1024 * 1024      # 12 MB per photo
MAX_SESSIONS = 500

@asynccontextmanager
async def lifespan(_app):
    await tg_webhook.start()          # Telegram bot in webhook mode; does nothing unless configured
    try:
        yield
    finally:
        await tg_webhook.stop()


app = FastAPI(title="MathMind: maths mistake finder", lifespan=lifespan)
app.include_router(tg_webhook.router)
SESSIONS: dict[str, "Tutor | LLMTutor"] = {}
_llm = None


def get_llm():
    """Create the LLM client on first use, so the app still runs (typed mode) without a key."""
    global _llm
    if _llm is None:
        from .llm import make_provider
        _llm = make_provider()
    return _llm


class StartIn(BaseModel):
    question: str = Field(..., max_length=1500)
    steps: list[str] = Field(..., min_length=1, max_length=20)
    lang: str = Field("en", pattern="^(en|hi|hinglish)$")


class ProblemIn(BaseModel):
    question: str = Field(..., max_length=1500)
    steps: list[str] = Field(..., min_length=1, max_length=20)


class PageIn(BaseModel):
    problems: list[ProblemIn] = Field(..., min_length=1, max_length=10)
    lang: str = Field("en", pattern="^(en|hi|hinglish)$")


class TTSIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    lang: str = Field("en", pattern="^(en|hi|hinglish)$")


@app.get("/api/config")
def config():
    """What the front end may show: read-aloud, and in which languages (depends on the keys set)."""
    return {"tts": tts.available(), "tts_langs": tts.languages()}


@app.post("/api/tts")
def tts_prepare(body: TTSIn):
    """Step 1 of read-aloud: register the text, get back the URL to stream the audio from."""
    try:
        key = tts.prepare(body.text, body.lang)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except LLMError as exc:
        raise HTTPException(503, str(exc))
    return {"url": f"/api/tts/{key}"}


@app.get("/api/tts/{key}")
async def tts_stream(key: str):
    """Step 2: stream the MP3 as the voice provider sends it, so playback starts early."""
    if not re.fullmatch(r"[0-9a-f]{24}", key):
        raise HTTPException(404, "Unknown audio.")
    try:
        chunks = await tts.open_stream(key)
    except KeyError:
        raise HTTPException(404, "This audio has expired. Tap the speaker again.")
    except LLMError as exc:
        raise HTTPException(502, str(exc))
    return StreamingResponse(chunks, media_type="audio/mpeg",
                             headers={"Cache-Control": "private, max-age=86400"})


class RespondIn(BaseModel):
    session_id: str
    kind: str = Field(..., pattern="^(line|text|hint|confused)$")
    content: str = Field("", max_length=600)
    lang: str | None = Field(None, pattern="^(en|hi|hinglish)$")


def _save_trace(sid: str, tutor: Tutor):
    TRACE_DIR.mkdir(exist_ok=True)
    with open(TRACE_DIR / f"{sid}.jsonl", "w", encoding="utf-8") as f:
        for row in tutor.trace:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _new_session(tutor) -> str:
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    sid = uuid.uuid4().hex[:12]
    SESSIONS[sid] = tutor
    return sid


def _turn(sid: str, tutor, messages: list[dict]) -> dict:
    _save_trace(sid, tutor)
    question, lines = tutor.working()
    return {"session_id": sid, "messages": messages, "state": tutor.snapshot(),
            "question": question, "lines": lines}


@app.post("/api/analyze")
async def analyze(photos: list[UploadFile] = File(...)):
    if not photos or len(photos) > 3:
        raise HTTPException(400, "Upload one photo (or up to 3) of the question and your working.")
    images = []
    for p in photos:
        data = await p.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "That photo is too large (max 12 MB).")
        images.append(data)
    try:
        ex = extract(images, get_llm())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except LLMError as exc:
        raise HTTPException(502, f"{exc} You can also type your steps instead.")
    return ex.to_dict()


@app.post("/api/start")
def start(body: StartIn):
    steps = [s for s in (x.strip() for x in body.steps) if s]
    if not body.question.strip() or not steps:
        raise HTTPException(400, "Please give the question and at least one line of working.")
    llm = None
    try:
        llm = get_llm()
    except LLMError:
        pass                           # equations still work; free text falls back to keywords
    try:
        # pure equations: SymPy checks every step exactly
        tutor = Tutor(body.question, steps, llm=llm, lang=body.lang)
    except ParseError as exc:
        # a line isn't a plain '=' equation. Genuine garbage (a misread line) is sent back to
        # the student to fix; valid non-equation maths (inequalities, a multi-part question,
        # words) goes to the model, which finds the mistake and SymPy cross-checks what it can.
        garbage = next((s for s in steps if not is_readable_math(s)), None)
        if garbage is not None:
            raise HTTPException(422, f"I couldn't read the line '{garbage}': {exc}. Please fix it and try again.")
        if llm is None:
            raise HTTPException(422, f"{exc}. Type each line as an equation, or add an API key to check other kinds of maths.")
        try:
            tutor = LLMTutor(body.question, steps, llm=llm, lang=body.lang)
        except LLMError as e:
            raise HTTPException(503, str(e))
    sid = _new_session(tutor)
    return _turn(sid, tutor, tutor.start())


@app.post("/api/start_page")
def start_page(body: PageIn):
    """A whole page of questions: the tutor walks through them one after another."""
    problems = []
    for p in body.problems:
        steps = [s for s in (x.strip() for x in p.steps) if s]
        if p.question.strip() and steps:
            problems.append((p.question.strip(), steps))
    if not problems:
        raise HTTPException(400, "Please give at least one question and a line of working.")
    llm = None
    try:
        llm = get_llm()
    except LLMError:
        pass
    # a misread line (garbage) goes back to the student; valid non-equation maths goes to the model
    garbage = next((s for _, steps in problems for s in steps if not is_readable_math(s)), None)
    if garbage is not None:
        raise HTTPException(422, f"I couldn't read the line '{garbage}'. Please fix it and try again.")
    try:
        tutor = Walkthrough(problems, llm=llm, lang=body.lang)
    except ParseError as exc:
        raise HTTPException(422, f"{exc}. Type each line as an equation, or add an API key to check other kinds of maths.")
    except LLMError as e:
        raise HTTPException(503, str(e))
    sid = _new_session(tutor)
    return _turn(sid, tutor, tutor.start())


@app.post("/api/respond")
def respond(body: RespondIn):
    tutor = SESSIONS.get(body.session_id)
    if tutor is None:
        raise HTTPException(404, "This session has expired. Please start again.")
    if body.lang:
        tutor.set_lang(body.lang)
    return _turn(body.session_id, tutor, tutor.respond(body.kind, body.content))


@app.get("/api/session/{sid}")
def session(sid: str):
    tutor = SESSIONS.get(sid)
    if tutor is None:
        raise HTTPException(404, "Session not found.")
    return {"state": tutor.snapshot(), "trace": tutor.trace}


DIST = ROOT / "frontend" / "dist"          # built React app (cd frontend && npm run build)
app.mount("/samples", StaticFiles(directory=ROOT / "samples"), name="samples")
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

_NOT_BUILT = """<!DOCTYPE html><html><head><title>MathMind</title></head><body style="font-family:system-ui;padding:2rem">
<h1>MathMind</h1><p>The front end is not built yet. Run <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code>,
then reload. (For development, run <code>npm run dev</code> and open port 5173.)</p></body></html>"""


@app.get("/favicon.svg")
def favicon():
    f = DIST / "favicon.svg"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f)


@app.get("/")
def index():
    page = DIST / "index.html"
    if not page.exists():
        return HTMLResponse(_NOT_BUILT)
    # always revalidate the page, so a new build reaches students straight away
    # (the JS/CSS it points to have hashed names and can be cached)
    return FileResponse(page, headers={"Cache-Control": "no-cache"})
