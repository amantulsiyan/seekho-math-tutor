"""Read-aloud: maths is spelled out for the voice; the API call itself is faked."""
import pytest
from fastapi.testclient import TestClient

from app import main, tts
from app.tts import say_maths, speakable


@pytest.mark.parametrize("expr,spoken", [
    ("3x + 6 = 18", "3 x plus 6 equals 18"),
    ("x^2 - 5x + 6 = 0", "x squared minus 5 x plus 6 equals 0"),
    ("x = 16/3", "x equals 16 by 3"),
    ("x = ±3", "x equals plus or minus 3"),
    ("√(x+1) = 3", "the square root of x plus 1 equals 3"),
    ("3(x + 2) = 18", "3 x plus 2 equals 18"),
    ("x = -4", "x equals minus 4"),
])
def test_maths_in_english(expr, spoken):
    assert say_maths(expr, "en") == spoken


def test_maths_in_hinglish_and_hindi():
    assert say_maths("x^2 = 9", "hinglish") == "x ka square barabar 9"
    assert say_maths("x = 16/3", "hi") == "x बराबर 16 बटा 3"


def test_speakable_strips_markup():
    out = speakable("Look at `3x + 2 = 18`. Something changed.", "en")
    assert "`" not in out and out == "Look at 3 x plus 2 equals 18. Something changed."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "CACHE_DIR", tmp_path / "tts")
    return TestClient(main.app)


class FakeStream:
    def __init__(self, chunks, status_code=200):
        self.chunks, self.status_code, self.closed = chunks, status_code, False

    async def aiter_bytes(self):
        for c in self.chunks:
            yield c

    async def aread(self):
        return b"bad key"

    async def aclose(self):
        self.closed = True


def fake_provider(monkeypatch, chunks=(b"ID3", b"part2"), status=200):
    """Replace the HTTP client: records each request, answers with `chunks`."""
    sent = Sent()

    class FakeClient:
        def __init__(self, **kw):
            self.closed = False

        async def send(self, request, stream=False):
            sent.append({"url": str(request.url), "headers": request.headers,
                         "json": __import__("json").loads(request.content)})
            sent.streams.append(FakeStream(list(chunks), status))
            return sent.streams[-1]

        async def aclose(self):
            self.closed = True

    monkeypatch.setattr(tts.httpx, "AsyncClient", FakeClient)
    return sent


class Sent(list):
    """Requests the fake provider got, plus the response streams it handed out."""
    def __init__(self):
        super().__init__()
        self.streams = []


def play(client, text, lang="en"):
    r = client.post("/api/tts", json={"text": text, "lang": lang})
    if r.status_code != 200:
        return r
    return client.get(r.json()["url"])


def test_deepgram_streams_english_and_caches(client, monkeypatch):
    sent = fake_provider(monkeypatch)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for _ in range(2):
        r = play(client, "Check `x^2 = 9`.")
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3part2"
    assert len(sent) == 1                                   # second time served from the cache
    c = sent[0]
    assert c["url"].startswith(tts.DEEPGRAM_URL) and "model=aura-2-thalia-en" in c["url"] and "encoding=mp3" in c["url"]
    assert c["headers"]["authorization"] == "Token dg-test"
    assert c["json"] == {"text": "Check x squared equals 9."}


def test_hindi_needs_openai(client, monkeypatch):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert client.get("/api/config").json() == {"tts": True, "tts_langs": ["en", "hinglish"]}
    assert play(client, "x बराबर 3", "hi").status_code == 503


def test_hindi_streams_from_openai(client, monkeypatch):
    sent = fake_provider(monkeypatch, chunks=(b"ID3hi",))
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    monkeypatch.setenv("OPENAI_API_KEY", "oa-test")
    r = play(client, "`x = 3`", "hi")
    assert r.status_code == 200 and r.content == b"ID3hi"
    assert sent[0]["url"] == tts.OPENAI_URL and sent[0]["headers"]["authorization"] == "Bearer oa-test"
    assert sent[0]["json"]["input"] == "x बराबर 3" and sent[0]["json"]["response_format"] == "mp3"


def test_provider_error_is_502_and_not_cached(client, monkeypatch):
    fake_provider(monkeypatch, status=401)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "bad")
    assert play(client, "hello").status_code == 502
    assert not list((tts.CACHE_DIR).glob("*.mp3")) if tts.CACHE_DIR.exists() else True


def test_unknown_or_bad_id(client):
    assert client.get("/api/tts/" + "0" * 24).status_code == 404
    assert client.get("/api/tts/..%2F..%2Fsecret").status_code == 404


def test_tts_without_keys(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    assert client.get("/api/config").json() == {"tts": False, "tts_langs": []}
    assert client.post("/api/tts", json={"text": "hello", "lang": "en"}).status_code == 503


def test_cancelled_stream_cleans_up_and_replay_works(client, monkeypatch):
    """Student taps stop mid-sentence, then plays the same message again."""
    import anyio
    sent = fake_provider(monkeypatch)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    key = tts.prepare("Look at line two.", "en")

    async def scenario():
        abandoned = await tts.open_stream(key)
        assert await abandoned.__anext__() == b"ID3"          # first chunk sent...
        full = b"".join([c async for c in await tts.open_stream(key)])   # ...replay meanwhile
        await abandoned.aclose()                               # ...then the hang-up is processed
        return full

    assert anyio.run(scenario) == b"ID3part2"
    assert all(s.closed for s in sent.streams)                 # both provider connections closed
    assert (tts.CACHE_DIR / f"{key}.mp3").read_bytes() == b"ID3part2"
    assert not list(tts.CACHE_DIR.glob("*.part"))              # no half-written files left
    assert play(client, "Look at line two.").content == b"ID3part2" and len(sent) == 2


def test_cancelled_stream_is_not_cached(client, monkeypatch):
    import anyio
    fake_provider(monkeypatch)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    key = tts.prepare("Stop me.", "en")

    async def scenario():
        s = await tts.open_stream(key)
        await s.__anext__()
        await s.aclose()

    anyio.run(scenario)
    assert not list(tts.CACHE_DIR.glob("*"))                   # nothing cached, nothing left over
