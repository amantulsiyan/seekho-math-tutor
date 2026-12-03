"""FastAPI app: photo -> confirm lines -> tutor conversation.

Routes
  POST /api/analyze          photo(s) -> transcribed question + lines (student confirms next)
  POST /api/start            confirmed question + lines -> first tutor turn
  POST /api/respond          student action -> next tutor turn + state
  GET  /api/session/{id}     state + full trace (for the demo / debugging)
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .extractor import extract
from .llm.base import LLMError
from .parser import ParseError
from .tutor import Tutor

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

TRACE_DIR = ROOT / "traces"
MAX_UPLOAD = 12 * 1024 * 1024      # 12 MB per photo
MAX_SESSIONS = 500

app = FastAPI(title="MathMind: Class 10 maths mistake finder")
SESSIONS: dict[str, Tutor] = {}
_llm = None


def get_llm():
    """Create the Groq client on first use, so the app still runs (typed mode) without a key."""
    global _llm
    if _llm is None:
        from .llm.groq_provider import GroqProvider
        _llm = GroqProvider()
    return _llm


class StartIn(BaseModel):
    question: str = Field(..., max_length=200)
    steps: list[str] = Field(..., min_length=1, max_length=20)
    lang: str = Field("en", pattern="^(en|hi|hinglish)$")


class RespondIn(BaseModel):
    session_id: str
    kind: str = Field(..., pattern="^(line|text|hint|confused)$")
    content: str = Field("", max_length=300)
    lang: str | None = Field(None, pattern="^(en|hi|hinglish)$")


def _save_trace(sid: str, tutor: Tutor):
    TRACE_DIR.mkdir(exist_ok=True)
    with open(TRACE_DIR / f"{sid}.jsonl", "w", encoding="utf-8") as f:
        for row in tutor.trace:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _turn(sid: str, tutor: Tutor, messages: list[dict]) -> dict:
    _save_trace(sid, tutor)
    return {"session_id": sid, "messages": messages, "state": tutor.snapshot()}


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
    try:
        llm = None
        try:
            llm = get_llm()
        except LLMError:
            pass                       # free-text classification falls back to keywords
        tutor = Tutor(body.question, steps, llm=llm, lang=body.lang)
    except ParseError as exc:
        raise HTTPException(422, f"I couldn't read one of the lines: {exc}. Please fix it and try again.")
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    sid = uuid.uuid4().hex[:12]
    SESSIONS[sid] = tutor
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


STATIC = ROOT / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/samples", StaticFiles(directory=ROOT / "samples"), name="samples")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
