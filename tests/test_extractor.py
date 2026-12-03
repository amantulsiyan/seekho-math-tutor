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


def test_build_flags_low_confidence_and_bad_boxes():
    ex = build_extraction(GOOD)
    assert ex.question.text == "3(x+2) = 18"
    assert [s.needs_confirm for s in ex.steps] == [False, True, False]
    assert ex.steps[0].box == [100, 300, 700, 360]
    assert ex.steps[2].box is None          # x1 < x0 / out of range: dropped


def test_unparseable_line_needs_confirm():
    ex = build_extraction({"question": "2x = 4", "steps": [{"text": "2x + = ", "confidence": 0.99}]})
    assert not ex.steps[0].parse_ok and ex.steps[0].needs_confirm


def test_missing_parts_give_warnings():
    ex = build_extraction({"question": "", "steps": []})
    assert len(ex.warnings) == 2


def test_extract_retries_then_caches():
    llm = FakeLLM([LLMError("bad json"), GOOD])
    ex = extract([png()], llm)
    assert llm.calls == 2 and len(ex.steps) == 3 and not ex.from_cache
    again = extract([png()], FakeLLM([]))     # no replies left: must come from cache
    assert again.from_cache and again.steps[0].text == "3x + 2 = 18"


def test_extract_gives_up_cleanly():
    with pytest.raises(LLMError):
        extract([png()], FakeLLM([LLMError("x"), {"oops": 1}]))


def test_no_images():
    with pytest.raises(ValueError):
        extract([], FakeLLM([]))
