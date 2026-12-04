import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import extractor, main


class FakeLLM:
    def vision_json(self, prompt, images):
        return {"question": "3(x+2) = 18",
                "steps": [{"text": "3x + 2 = 18", "confidence": 0.9, "box": [50, 200, 600, 260]}],
                "notes": ""}

    def text_json(self, system, user):
        return {"label": "confused"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_llm", FakeLLM())
    monkeypatch.setattr(main, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(extractor, "CACHE_DIR", tmp_path / "cache")
    return TestClient(main.app)


def jpg():
    b = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(b, format="JPEG")
    return b.getvalue()


def test_index_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "MathMind" in r.text


def test_analyze(client):
    r = client.post("/api/analyze", files=[("photos", ("a.jpg", jpg(), "image/jpeg"))])
    assert r.status_code == 200
    assert r.json()["problems"][0]["steps"][0]["text"] == "3x + 2 = 18"


def test_start_page_walks_questions(client):
    r = client.post("/api/start_page", json={"problems": [
        {"question": "3(x+2) = 18", "steps": ["3x + 2 = 18", "x = 16/3"]},
        {"question": "2x = 10", "steps": ["x = 5"]},
    ]})
    assert r.status_code == 200
    body = r.json()
    assert body["state"]["problem"] == 1 and body["state"]["problems_total"] == 2
    assert body["state"]["bad_line"] == 0           # bracket mistake in the first question
    assert body["question"] == "3(x+2) = 18"


def test_analyze_rejects_non_image(client):
    r = client.post("/api/analyze", files=[("photos", ("a.txt", b"hello", "text/plain"))])
    assert r.status_code == 400


def test_full_conversation(client):
    r = client.post("/api/start", json={"question": "3(x+2) = 18", "steps": ["3x + 2 = 18", "x = 16/3"]})
    assert r.status_code == 200
    body = r.json()
    sid = body["session_id"]
    assert body["state"]["misconception"] == "DIST_FIRST_ONLY"
    assert body["state"]["bad_line"] == 0

    r = client.post("/api/respond", json={"session_id": sid, "kind": "text", "content": "huh"})
    assert r.json()["state"]["mode"] == "scaffold"      # fake LLM labels it confused

    r = client.post("/api/respond", json={"session_id": sid, "kind": "line", "content": "3x + 6 = 18"})
    assert r.json()["state"]["phase"] == "finish"

    r = client.get(f"/api/session/{sid}")
    assert len(r.json()["trace"]) >= 3
    assert (main.TRACE_DIR / f"{sid}.jsonl").exists()


def test_bad_line_gives_422(client):
    r = client.post("/api/start", json={"question": "3(x+2) = 18", "steps": ["3x + = "]})
    assert r.status_code == 422 and "couldn't read" in r.json()["detail"]


def test_word_problem_uses_llm_engine(client, monkeypatch):
    monkeypatch.setattr(FakeLLM, "text_json", lambda self, s, u: {
        "first_wrong_line": 1, "mistake": "Wrong operation", "hints": ["Look again."],
        "corrected_line": "3 x 12 = 36", "final_answer": "36", "is_complete": True})
    r = client.post("/api/start", json={"question": "A pen costs 12. What do 3 pens cost?",
                                        "steps": ["3 + 12 = 15"]})
    assert r.status_code == 200
    assert r.json()["state"]["engine"] == "llm" and r.json()["state"]["bad_line"] == 0


def test_unknown_session(client):
    r = client.post("/api/respond", json={"session_id": "nope", "kind": "hint"})
    assert r.status_code == 404


def test_bad_kind_rejected(client):
    r = client.post("/api/respond", json={"session_id": "x", "kind": "delete"})
    assert r.status_code == 422


def test_page_is_always_revalidated():
    """A new build must reach students at once: the page itself is never served stale."""
    from app import main as m
    if not (m.DIST / "index.html").exists():
        import pytest
        pytest.skip("front end not built")
    r = TestClient(m.app).get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
