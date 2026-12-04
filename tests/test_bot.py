"""The Telegram bot's conversation, run against the real MathMind API in-process.

No Telegram and no network: BotCore talks to the FastAPI app through an ASGI
transport, and the photo reader is a fake that returns known lines and boxes.
"""
import io

import anyio
import httpx
import pytest
from PIL import Image, ImageDraw

from app import extractor, main, tts
from app.bot.core import BotCore, is_maths, parse_typed, to_html
from app.bot.ring import RED, draw_ring, ring_box

CHAT = 42


class FakeLLM:
    def vision_json(self, prompt, images):
        return {"question": "Solve 5x - 3 = 2x + 9",
                "steps": [{"text": "5x - 2x = 9 - 3", "confidence": 0.95, "box": None},
                          {"text": "3x = 6", "confidence": 0.95, "box": None},
                          {"text": "x = 2", "confidence": 0.95, "box": None}],
                "notes": ""}

    def text_json(self, system, user):
        return {"label": "question"}


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_llm", FakeLLM())
    monkeypatch.setattr(main, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(extractor, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(tts, "CACHE_DIR", tmp_path / "tts")
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test")
    return BotCore(client)


def run(coro_fn, *args):
    return anyio.run(coro_fn, *args)


def photo(w=800, h=600, rows=4) -> bytes:
    """A page with `rows` dark lines of 'handwriting', so the line finder has ink to find."""
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    for i in range(rows):
        y = 90 + i * 110
        for x in range(100, 600, 24):                  # letters with gaps, like a written line
            d.rectangle([x, y, x + 16, y + 34], fill="black")
    b = io.BytesIO()
    img.save(b, format="JPEG")
    return b.getvalue()


def buttons(outs):
    return [data for o in outs for row in o.buttons for _, data in row]


def text(outs):
    return "\n".join(o.text or "" for o in outs)


def test_photo_to_ringed_line_to_fix(bot):
    outs = run(bot.on_photo, CHAT, photo())
    assert "5x - 2x = 9 - 3" in text(outs) and buttons(outs) == ["go", "edit"]

    wrong = bot.chat(CHAT).boxes[0][0]                        # line 1's box, found from the ink
    assert wrong is not None
    outs = run(bot.on_button, CHAT, "go")
    ringed = [o for o in outs if o.photo]
    assert len(ringed) == 1                                   # the photo comes back with the ring
    img = Image.open(io.BytesIO(ringed[0].photo)).convert("RGB")
    x0, y0, x1, y1 = ring_box(wrong, *img.size)
    left = img.getpixel((round(x0) + 2, round((y0 + y1) / 2)))
    assert left[0] > 180 and left[1] < 90 and left[2] < 90   # red on the ring's left edge
    assert "line 1" in text(outs).lower()
    assert set(buttons(outs)) == {"hint", "confused"}        # no read-aloud without a voice key

    outs = run(bot.on_text, CHAT, "5x - 2x = 9 + 3")          # the fix
    assert "correct" in text(outs) and not any(o.photo for o in outs)

    outs = run(bot.on_button, CHAT, "confused")               # used to crash the server
    assert "nothing to fix" in text(outs)

    run(bot.on_text, CHAT, "3x = 12")
    outs = run(bot.on_text, CHAT, "x = 4")
    assert bot.chat(CHAT).session                             # solved: on to the transfer problem
    assert "One more" in text(outs)


def test_typed_problem_has_no_ring_and_finishes(bot):
    outs = run(bot.on_text, CHAT, "Solve 2x + 4 = 10\n2x = 6\nx = 3")
    assert "go" in buttons(outs)
    outs = run(bot.on_button, CHAT, "go")
    assert not any(o.photo for o in outs)
    assert bot.chat(CHAT).session is None                     # all correct: done straight away
    assert "All done" in text(outs)


def test_fixing_a_misread_line(bot):
    run(bot.on_photo, CHAT, photo())
    outs = run(bot.on_button, CHAT, "edit")
    assert "<pre>" in text(outs) and "Solve 5x - 3 = 2x + 9" in text(outs)
    outs = run(bot.on_text, CHAT, "Solve 5x - 3 = 2x + 9\n5x - 3 = 2x + 9\n5x - 2x = 9 + 3\n3x = 12\nx = 4")
    assert "9 + 3" in text(outs) and buttons(outs) == ["go", "edit"]
    assert bot.chat(CHAT).boxes == []                         # 4 lines typed, 3 on the photo: no ring
    outs = run(bot.on_button, CHAT, "go")
    assert not any(o.photo for o in outs)


def test_edit_keeps_ring_when_line_count_matches(bot):
    run(bot.on_photo, CHAT, photo())
    run(bot.on_button, CHAT, "edit")
    run(bot.on_text, CHAT, "Solve 5x - 3 = 2x + 9\n5x - 2x = 9 - 3\n3x = 6\nx = 2")
    assert bot.chat(CHAT).boxes                               # same shape as the photo: ring still works
    assert any(o.photo for o in run(bot.on_button, CHAT, "go"))


def test_language_and_unknown_buttons(bot):
    outs = run(bot.on_start, CHAT)
    assert buttons(outs) == ["lang:en", "lang:hi", "lang:hinglish"]
    outs = run(bot.on_button, CHAT, "lang:hinglish")
    assert bot.chat(CHAT).lang == "hinglish" and "Hinglish" in text(outs)
    assert "photo" in text(run(bot.on_button, CHAT, "hint")).lower()       # no session yet
    assert run(bot.on_button, CHAT, "lang:fr")                              # ignored, no crash
    assert bot.chat(CHAT).lang == "hinglish"


def test_read_aloud_sends_audio(bot, monkeypatch):
    from tests.test_tts import fake_provider
    fake_provider(monkeypatch, chunks=(b"ID3", b"voice"))
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg-test")
    run(bot.on_photo, CHAT, photo())
    outs = run(bot.on_button, CHAT, "go")
    say = [d for d in buttons(outs) if d.startswith("say:")]
    assert len(say) == 1
    outs = run(bot.on_button, CHAT, say[0])
    assert outs[0].audio == b"ID3voice"


def test_server_down_is_a_friendly_message():
    core = BotCore(httpx.AsyncClient(base_url="http://127.0.0.1:9"))       # nothing listens here
    outs = run(core.on_photo, CHAT, photo())
    assert "can't reach" in text(outs).lower()


def test_api_errors_are_shown(bot):
    outs = run(bot.on_text, CHAT, "Solve x + 1 = 2\n@@@ ###")
    outs = run(bot.on_button, CHAT, "go")
    assert "couldn't read" in text(outs).lower()


def test_helpers():
    assert to_html("Look at `x < 3` & <b>") == "Look at <code>x &lt; 3</code> &amp; &lt;b&gt;"
    assert is_maths("3x = 6", None) and is_maths("12", None) and is_maths("seven", "number")
    assert not is_maths("why is it wrong?", None)
    assert parse_typed("Q: Solve x + 1 = 3\n1. x = 2\n\nSolve 2x = 4\n- x = 2") == [
        {"question": "Solve x + 1 = 3", "steps": ["x = 2"]},
        {"question": "Solve 2x = 4", "steps": ["x = 2"]}]
    assert parse_typed("hello") == []


def test_ring_is_drawn_on_upright_photo():
    out = Image.open(io.BytesIO(draw_ring(photo(1000, 500), [400, 400, 600, 600])))
    assert out.size == (1000, 500)
    x0, y0, x1, y1 = ring_box([400, 400, 600, 600], 1000, 500)
    assert out.convert("RGB").getpixel((round(x0) + 2, round((y0 + y1) / 2)))[0] > 180
    assert RED == (220, 38, 38)


def test_telegram_wiring_sends_each_kind_of_reply():
    from types import SimpleNamespace
    from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler
    from app.bot.core import Out
    from app.bot.telegram_app import _markup, build, send

    app = build("123456:TEST-TOKEN", "http://test")             # builds offline, no network
    kinds = [type(h) for group in app.handlers.values() for h in group]
    assert kinds.count(CommandHandler) == 4 and MessageHandler in kinds and CallbackQueryHandler in kinds

    sent = []

    class FakeBot:
        async def send_message(self, chat_id, text, **kw): sent.append(("text", text, kw.get("reply_markup")))
        async def send_photo(self, chat_id, photo, **kw): sent.append(("photo", kw.get("caption"), kw.get("reply_markup")))
        async def send_audio(self, chat_id, audio, **kw): sent.append(("audio", kw.get("filename"), None))

    update = SimpleNamespace(effective_chat=SimpleNamespace(id=CHAT))
    outs = [Out("<b>hi</b>", buttons=[[("Hint", "hint"), ("I'm confused", "confused")]]),
            Out("look", photo=b"jpg"), Out(audio=b"mp3"), Out()]
    anyio.run(send, update, SimpleNamespace(bot=FakeBot()), outs)
    assert [s[0] for s in sent] == ["text", "photo", "audio"]   # an empty reply sends nothing
    kb = sent[0][2].inline_keyboard
    assert [[b.callback_data for b in row] for row in kb] == [["hint", "confused"]]
    assert _markup(Out("x")) is None
