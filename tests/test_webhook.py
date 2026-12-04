import anyio
from fastapi.testclient import TestClient

from app.bot import webhook
from app.main import app

UPDATE = {"update_id": 1, "message": {"message_id": 5, "date": 0, "chat": {"id": 42, "type": "private"},
                                      "text": "hi"}}


class FakeApp:
    def __init__(self):
        self.bot = None
        self.seen = []

    async def process_update(self, update):
        self.seen.append(update)


def test_off_unless_configured(monkeypatch):
    monkeypatch.delenv("TELEGRAM_WEBHOOK_URL", raising=False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    assert anyio.run(webhook.start) is None
    with TestClient(app) as client:
        assert client.post(webhook.PATH, json=UPDATE).status_code == 404


def test_secret_is_checked_and_update_is_processed(monkeypatch):
    fake = FakeApp()
    monkeypatch.setitem(webhook._state, "app", fake)
    monkeypatch.setitem(webhook._state, "secret", "s3cret")
    client = TestClient(app)                                   # no lifespan: keep the injected state
    assert client.post(webhook.PATH, json=UPDATE).status_code == 403
    assert client.post(webhook.PATH, json=UPDATE,
                       headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    r = client.post(webhook.PATH, json=UPDATE, headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert len(fake.seen) == 1 and fake.seen[0].message.text == "hi"


def test_secret_and_api_url_defaults(monkeypatch):
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    s = webhook.secret_for("123:abc")
    assert s == webhook.secret_for("123:abc") != webhook.secret_for("456:def")
    assert s.isalnum() and len(s) <= 256 and "123:abc" not in s
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "mine")
    assert webhook.secret_for("123:abc") == "mine"

    monkeypatch.delenv("MATHMIND_API_URL", raising=False)
    monkeypatch.setenv("PORT", "10000")
    assert webhook.api_url() == "http://127.0.0.1:10000"
    monkeypatch.setenv("MATHMIND_API_URL", "http://x")
    assert webhook.api_url() == "http://x"
