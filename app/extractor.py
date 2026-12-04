"""Photo -> the question and the student's lines, exactly as written.

The main risk: vision models tend to *fix* maths while reading it. If the
student wrote `3x + 2 = 18` and the model reads `3x + 6 = 18`, the mistake is
gone. So the prompt insists on an exact copy, and every line comes back to
the student to confirm or edit before we diagnose anything.
"""
from __future__ import annotations

import hashlib
import io
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

from .llm.base import LLMError, LLMProvider
from .lines import assign_boxes, assign_page_boxes
from .llm_tutor import is_broken_maths
from .parser import ParseError, parse_line

MAX_SIDE = 1600          # px; enough for handwriting, keeps requests small
LOW_CONFIDENCE = 0.75
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"

PROMPT = """You are a careful transcriber for a maths teacher. The image shows one or more maths \
questions (equations, or word problems in sentences) and a student's handwritten solution to each.

Copy EXACTLY what is written. The student's work may contain mistakes. DO NOT correct, \
solve, simplify, complete or reorder anything. If a line is wrong, copy it wrong. Your \
copy is used to find the student's mistake, so a "fixed" line ruins everything.

A page often has SEVERAL separate questions, usually numbered (1, 2, 3 or Q1, Q2...). Put each \
question and the working that belongs to it as its OWN entry in "problems", in the order they \
appear. Never merge two questions together, and never split one question's working across entries.

Return JSON only:
{
  "problems": [
    {
      "question": "the question exactly as written: an equation like 3(x+2) = 18, or the whole word problem",
      "steps": [
        {"text": "one line of the student's working for THIS question", "confidence": 0.0-1.0}
      ]
    }
  ],
  "notes": "anything unclear, else empty"
}

Rules:
- One "problems" entry per question on the page. If there is only one question, return one entry.
- Strip the question number from the text (write "5(x-2) = 3x+4", not "1) 5(x-2) = 3x+4").
- One "steps" entry per written line of working, top to bottom. Skip crossed-out lines.
- Lines may be words, sentences or equations. Copy words exactly too (e.g. "Let the number be x").
- Write maths in plain text: use ^ for powers, * only if written, sqrt(), ± where written, \
"or" between answers.
- confidence = how sure you are you read that line correctly.
- If a question's text is not visible, set its "question" to "".
"""


@dataclass
class Line:
    text: str
    confidence: float
    box: list[int] | None = None       # [x0, y0, x1, y1] in 0..1000, found from the pixels
    parse_ok: bool = True
    parse_error: str | None = None
    needs_confirm: bool = False


@dataclass
class Problem:
    question: Line
    steps: list[Line] = field(default_factory=list)


@dataclass
class Extraction:
    problems: list[Problem] = field(default_factory=list)
    notes: str = ""
    image_hash: str = ""
    from_cache: bool = False
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def prepare_image(data: bytes) -> bytes:
    """Fix phone rotation, shrink large photos, re-encode as JPEG."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as exc:
        raise ValueError("That file is not an image we can read. Try a JPG or PNG photo.") from exc
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()


def _hash(images: list[bytes]) -> str:
    h = hashlib.sha256()
    for i in images:
        h.update(i)
    return h.hexdigest()[:16]


def _check_line(text: str, confidence) -> Line:
    try:
        conf = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        conf = 0.5
    line = Line(text=str(text or "").strip(), confidence=conf)
    # a line of words is fine (word problems); only an equation we can't read needs a look
    if is_broken_maths(line.text):
        try:
            parse_line(line.text)
        except ParseError as exc:
            line.parse_ok, line.parse_error = False, str(exc)
    line.needs_confirm = conf < LOW_CONFIDENCE or not line.parse_ok
    return line


def _build_problem(raw: dict) -> Problem:
    q = _check_line(raw.get("question", ""), 1.0 if raw.get("question") else 0.0)
    steps = []
    for s in raw.get("steps") or []:
        if not isinstance(s, dict) or not str(s.get("text", "")).strip():
            continue
        steps.append(_check_line(s.get("text"), s.get("confidence", 0.5)))
    return Problem(q, steps)


def build_extraction(raw: dict, image_hash: str = "", image: bytes | None = None) -> Extraction:
    """Validate the model's JSON. Anything missing becomes something the student can fill in.

    Accepts the multi-question shape {"problems": [...]} and the older single-question
    shape {"question", "steps"} (one problem), so old cache files still load.
    """
    if not isinstance(raw, dict):
        raise LLMError("unexpected reply from the vision model")
    raw_problems = raw.get("problems")
    if not isinstance(raw_problems, list) or not raw_problems:
        raw_problems = [{"question": raw.get("question", ""), "steps": raw.get("steps") or []}]

    problems = [_build_problem(rp) for rp in raw_problems if isinstance(rp, dict)]
    problems = [p for p in problems if p.question.text or p.steps] or [Problem(_check_line("", 0.0), [])]

    ex = Extraction(problems, str(raw.get("notes") or ""), image_hash)
    # where each line is on the photo, found from the pixels, so the UI can circle the wrong one
    if image is not None and len(problems) == 1:
        # the question was read off the photo, so it is written there above the working
        boxes = assign_boxes(image, len(problems[0].steps), question_on_photo=bool(problems[0].question.text))
        for line, box in zip(problems[0].steps, boxes or []):
            line.box = box
    elif image is not None:
        # several questions: only when every line on the page is accounted for, one band each
        page = assign_page_boxes(image, [len(p.steps) for p in problems])
        for problem, boxes in zip(problems, page or []):
            for line, box in zip(problem.steps, boxes):
                line.box = box
    if all(not p.question.text for p in problems):
        ex.warnings.append("No question found. Please type the question.")
    if all(not p.steps for p in problems):
        ex.warnings.append("No working found. Please check the photo or type your steps.")
    return ex


def extract(images: list[bytes], llm: LLMProvider, use_cache: bool = True) -> Extraction:
    if not images:
        raise ValueError("Please upload a photo of your question and working.")
    prepared = [prepare_image(i) for i in images]
    key = _hash(prepared)
    cache_file = CACHE_DIR / f"{key}.json"

    if use_cache and cache_file.exists():
        ex = build_extraction(json.loads(cache_file.read_text(encoding="utf-8")), key, prepared[0])
        ex.from_cache = True
        return ex

    raw = None
    for _ in range(2):  # one retry if the reply is unusable
        try:
            reply = llm.vision_json(PROMPT, prepared)
        except LLMError:
            continue
        if isinstance(reply, dict) and (isinstance(reply.get("problems"), list)
                                        or isinstance(reply.get("steps"), list)):
            raw = reply
            break
    if raw is None:
        raise LLMError("Could not read the photo. Try a clearer, well-lit photo, or type your steps.")

    if use_cache:
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return build_extraction(raw, key, prepared[0])
