import io

import pytest
from PIL import Image

from app import extractor
from app.extractor import build_extraction, extract, prepare_image
from app.llm.base import LLMError


def png(w=2400, h=1800) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def vision_json(self, prompt, images):
        self.calls += 1
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def text_json(self, system, user):
        raise NotImplementedError


GOOD = {
    "question": "3(x+2) = 18",
    "steps": [
        {"text": "3x + 2 = 18", "confidence": 0.95, "box": [100, 300, 700, 360]},
        {"text": "3x = 16", "confidence": 0.6, "box": None},
        {"text": "x = 16/3", "confidence": 0.9, "box": [100, 500, 2000, 400]},
    ],
    "notes": "",
}


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(extractor, "CACHE_DIR", tmp_path)


def test_prepare_image_shrinks():
    out = Image.open(io.BytesIO(prepare_image(png())))
    assert max(out.size) == extractor.MAX_SIDE and out.format == "JPEG"


def test_not_an_image():
    with pytest.raises(ValueError):
        prepare_image(b"hello")


def test_build_flags_low_confidence():
    ex = build_extraction(GOOD)
    p = ex.problems[0]
    assert p.question.text == "3(x+2) = 18"
    assert [s.needs_confirm for s in p.steps] == [False, True, False]
    assert all(s.box is None for s in p.steps)           # no image given: no boxes


def test_build_splits_multiple_questions():
    ex = build_extraction({"problems": [
        {"question": "5(x-2) = 3x+4", "steps": [{"text": "5x - 10 = 3x + 4", "confidence": 0.9}]},
        {"question": "2x = 10", "steps": [{"text": "x = 5", "confidence": 0.9}]},
    ]})
    assert len(ex.problems) == 2
    assert ex.problems[1].question.text == "2x = 10"


def test_unparseable_line_needs_confirm():
    ex = build_extraction({"question": "2x = 4", "steps": [{"text": "2x + = ", "confidence": 0.99}]})
    assert not ex.problems[0].steps[0].parse_ok and ex.problems[0].steps[0].needs_confirm


def test_missing_parts_give_warnings():
    ex = build_extraction({"question": "", "steps": []})
    assert len(ex.warnings) == 2


def test_extract_retries_then_caches():
    llm = FakeLLM([LLMError("bad json"), GOOD])
    ex = extract([png()], llm)
    assert llm.calls == 2 and len(ex.problems[0].steps) == 3 and not ex.from_cache
    again = extract([png()], FakeLLM([]))     # no replies left: must come from cache
    assert again.from_cache and again.problems[0].steps[0].text == "3x + 2 = 18"


def test_extract_gives_up_cleanly():
    with pytest.raises(LLMError):
        extract([png()], FakeLLM([LLMError("x"), {"oops": 1}]))


def test_no_images():
    with pytest.raises(ValueError):
        extract([], FakeLLM([]))


def test_page_with_two_questions_gets_line_positions():
    """So the UI can circle the wrong line on the photo for every question on the page."""
    from pathlib import Path
    data = prepare_image((Path(__file__).resolve().parent.parent / "samples" / "two_questions.png").read_bytes())
    step = lambda t: {"text": t, "confidence": 0.95}
    ex = build_extraction({"problems": [
        {"question": "3(x + 2) = 18", "steps": [step("3x + 2 = 18"), step("3x = 16"), step("x = 16/3")]},
        {"question": "2x + 5 = 11", "steps": [step("2x = 11 + 5"), step("2x = 16"), step("x = 8")]},
    ]}, image=data)
    assert all(s.box is not None for p in ex.problems for s in p.steps)
    assert ex.problems[1].steps[0].box[1] > ex.problems[0].steps[-1].box[3]
