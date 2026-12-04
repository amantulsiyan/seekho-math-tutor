"""Connects BotCore to Telegram (python-telegram-bot, long polling).

Run the MathMind server first, then:  python -m app.bot
Needs TELEGRAM_BOT_TOKEN in .env (from @BotFather). MATHMIND_API_URL points at the
server (default http://localhost:8000).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

from .core import BotCore, Out

ROOT = Path(__file__).resolve().parent.parent.parent
log = logging.getLogger("mathmind.bot")
MAX_PHOTO = 12 * 1024 * 1024


def _markup(out: Out):
    if not out.buttons:
        return None
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=data) for label, data in row]
                                 for row in out.buttons])


async def send(update: Update, ctx: ContextTypes.DEFAULT_TYPE, outs: list[Out]):
    chat_id = update.effective_chat.id
    for out in outs:
        markup = _markup(out)
        if out.photo:
            await ctx.bot.send_photo(chat_id, out.photo, caption=out.text, parse_mode=ParseMode.HTML,
                                     reply_markup=markup)
        elif out.audio:
            await ctx.bot.send_audio(chat_id, out.audio, title="MathMind", filename="mathmind.mp3",
                                     reply_markup=markup)
        elif out.text:
            await ctx.bot.send_message(chat_id, out.text, parse_mode=ParseMode.HTML, reply_markup=markup,
                                       disable_web_page_preview=True)


def build(token: str, api_url: str) -> Application:
    core = BotCore(httpx.AsyncClient(base_url=api_url, timeout=httpx.Timeout(120, connect=10)))

    async def start(update: Update, ctx):
        await send(update, ctx, await core.on_start(update.effective_chat.id))

    async def help_(update: Update, ctx):
        await send(update, ctx, await core.on_help(update.effective_chat.id))

    async def new(update: Update, ctx):
        await send(update, ctx, await core.on_new(update.effective_chat.id))

    async def lang(update: Update, ctx):
        await send(update, ctx, await core.on_lang(update.effective_chat.id))

    async def photo(update: Update, ctx):
        msg = update.effective_message
        item = msg.photo[-1] if msg.photo else msg.document         # largest size, or an image sent as a file
        if item.file_size and item.file_size > MAX_PHOTO:
            await msg.reply_text("That photo is too large (max 12 MB).")
            return
        chat_id = update.effective_chat.id
        await msg.reply_text(core.t(core.chat(chat_id), "reading"))
        await ctx.bot.send_chat_action(chat_id, ChatAction.TYPING)
        data = bytes(await (await item.get_file()).download_as_bytearray())
        await send(update, ctx, await core.on_photo(chat_id, data))

    async def text(update: Update, ctx):
        chat_id = update.effective_chat.id
        await ctx.bot.send_chat_action(chat_id, ChatAction.TYPING)
        await send(update, ctx, await core.on_text(chat_id, update.effective_message.text or ""))

    async def button(update: Update, ctx):
        q = update.callback_query
        await q.answer()
        if q.data and not q.data.startswith("say:"):
            try:
                await q.edit_message_reply_markup(None)              # buttons are used once
            except Exception:
                pass
        chat_id = update.effective_chat.id
        await ctx.bot.send_chat_action(chat_id, ChatAction.RECORD_VOICE if (q.data or "").startswith("say:")
                                       else ChatAction.TYPING)
        await send(update, ctx, await core.on_button(chat_id, q.data or ""))

    async def error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
        log.exception("bot error", exc_info=ctx.error)
        if isinstance(update, Update) and update.effective_chat:
            await ctx.bot.send_message(update.effective_chat.id, "Something went wrong on my side. Please try again.")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_))
    app.add_handler(CommandHandler("new", new))
    app.add_handler(CommandHandler("lang", lang))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text))
    app.add_handler(CallbackQueryHandler(button))
    app.add_error_handler(error)
    return app


def main():
    load_dotenv(ROOT / ".env")
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)         # its log lines include the bot token
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set. Create a bot with @BotFather and add the token to .env.")
    api_url = os.getenv("MATHMIND_API_URL", "http://localhost:8000")
    try:
        httpx.get(f"{api_url}/api/config", timeout=5).raise_for_status()
    except httpx.HTTPError:
        raise SystemExit(f"Can't reach the MathMind server at {api_url}. Start it first "
                         "(uvicorn app.main:app --port 8000).")
    log.info("MathMind bot running against %s. Press Ctrl+C to stop.", api_url)
    build(token, api_url).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
