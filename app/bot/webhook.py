"""Runs the Telegram bot inside the web server, using a webhook instead of long polling.

Used when the server is hosted (e.g. Render), where a separate always-on polling process
is not available. Turned on by setting both TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_URL
(the server's public address, e.g. https://mathmind.onrender.com). On startup the server
tells Telegram to POST updates to {TELEGRAM_WEBHOOK_URL}/telegram/webhook; each request
must carry the secret token, so nobody else can feed the bot fake updates.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os

from fastapi import APIRouter, HTTPException, Request
from telegram import Update
from telegram.ext import Application

from .telegram_app import build

log = logging.getLogger("mathmind.bot")
PATH = "/telegram/webhook"
router = APIRouter()
_state: dict = {"app": None, "secret": None, "tasks": set()}


def secret_for(token: str) -> str:
    """TELEGRAM_WEBHOOK_SECRET if set, else one derived from the bot token (Telegram allows A-Z a-z 0-9 _ -)."""
    return os.getenv("TELEGRAM_WEBHOOK_SECRET") or hashlib.sha256(f"mathmind-webhook:{token}".encode()).hexdigest()


def api_url() -> str:
    """The bot calls this same server's API; on Render that is the local port."""
    return os.getenv("MATHMIND_API_URL") or f"http://127.0.0.1:{os.getenv('PORT', '8000')}"


async def start() -> Application | None:
    token, base = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_WEBHOOK_URL")
    if not (token and base):
        return None
    logging.getLogger("httpx").setLevel(logging.WARNING)         # its log lines include the bot token
    app = build(token, api_url())
    secret = secret_for(token)
    await app.initialize()
    await app.start()
    await app.bot.set_webhook(base.rstrip("/") + PATH, secret_token=secret,
                              allowed_updates=Update.ALL_TYPES, drop_pending_updates=False)
    _state.update(app=app, secret=secret)
    log.info("Telegram webhook set to %s%s", base.rstrip("/"), PATH)
    return app


async def stop():
    app = _state["app"]
    if app is None:
        return
    for task in list(_state["tasks"]):
        task.cancel()
    await app.stop()
    await app.shutdown()                                          # leaves the webhook set, so updates wait for the next start
    _state.update(app=None, secret=None)


@router.post(PATH, include_in_schema=False)
async def webhook(request: Request):
    app, secret = _state["app"], _state["secret"]
    if app is None:
        raise HTTPException(404)
    given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(given, secret):
        raise HTTPException(403)
    update = Update.de_json(await request.json(), app.bot)
    # Reply 200 at once and handle the update in the background: reading a photo can take
    # longer than Telegram waits, and Telegram resends updates that are not acknowledged.
    task = asyncio.create_task(app.process_update(update))
    _state["tasks"].add(task)
    task.add_done_callback(_state["tasks"].discard)
    return {"ok": True}
