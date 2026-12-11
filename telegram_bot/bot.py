"""Bot Telegram (long polling) yang memanggil run_agent(user_id, text) milik agent.

Jalankan dari ROOT repo:   python -m telegram_bot.bot
Butuh TELEGRAM_BOT_TOKEN di .env (token dari @BotFather). Long polling tidak butuh URL publik.

Perintah: /start /help /reset /statistik /ekspor. Teks biasa dikirim ke agent.
Memory per chat: user_id = "tg_<chat_id>" (menjadi thread_id memory agent).
"""
from __future__ import annotations

import asyncio
import io
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from telegram import BotCommand, InputFile, Update  # noqa: E402
from telegram.constants import ChatAction, ParseMode  # noqa: E402
from telegram.error import BadRequest  # noqa: E402
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters  # noqa: E402

from telegram_bot.formatting import split_message, to_html  # noqa: E402

log = logging.getLogger("telegram_bot")

MAX_QUESTION = 1000
GREETING = (
    "Halo! Aku **Telkom University & Big Data Assistant**.\n\n"
    "Aku bisa menjawab dari dokumen kampus (dengan nama file dan halaman PDF), "
    "dari data kunjungan dan kas Big Data Lab, atau keduanya sekaligus.\n\n"
    "Contoh:\n"
    "- Berapa TAK yang didapat dari perlombaan Belmawa?\n"
    "- Berapa penerimaan uang yang masuk pada Oktober 2026?\n"
    "- Ringkas kunjungan Bima Adinata pada Oktober 2026 dan jelaskan ketentuan penggunaan AI jika RPS belum mengaturnya.\n\n"
    "Perintah: /reset percakapan baru, /statistik ringkasan lab, /ekspor unduh CSV ringkasan, /help bantuan."
)
HELP = (
    "**Cara memakai**\n"
    "Tulis pertanyaan seperti biasa. Pertanyaan lanjutan (mis. \"Kalau berdasarkan periode kas Oktober?\") dipahami "
    "dalam percakapan yang sama.\n\n"
    "/reset - mulai percakapan baru\n/statistik - ringkasan kunjungan dan kas\n/ekspor - CSV ringkasan bulanan\n\n"
    "Data lab adalah data dummy. Jika informasi tidak ada di dokumen atau database, aku akan mengatakannya."
)

_locks: dict[int, asyncio.Lock] = {}


def run_agent(user_id: str, text: str) -> str:  # dibungkus agar mudah diganti di tes
    from agent.graph import run_agent as _run

    return _run(user_id, text)


def user_key(chat_id: int) -> str:
    return f"tg_{chat_id}"


def allowed(chat_id: int) -> bool:
    raw = os.getenv("TELEGRAM_ALLOWED_IDS", "").strip()
    return not raw or str(chat_id) in {x.strip() for x in raw.split(",") if x.strip()}


async def send(update: Update, text: str) -> None:
    """Kirim sebagai HTML; kalau Telegram menolak formatnya, kirim teks polos."""
    for chunk in split_message(text):
        try:
            await update.message.reply_text(to_html(chunk), parse_mode=ParseMode.HTML, disable_web_page_preview=True)
        except BadRequest:
            await update.message.reply_text(chunk)


async def _guard(update: Update) -> bool:
    if update.message is None or update.effective_chat is None:
        return False
    if not allowed(update.effective_chat.id):
        await update.message.reply_text("Maaf, akun ini belum diizinkan memakai bot demo ini.")
        return False
    return True


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _guard(update):
        await send(update, GREETING)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _guard(update):
        await send(update, HELP)


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update):
        return
    from agent.memory import clear_state

    clear_state(user_key(update.effective_chat.id))
    await update.message.reply_text("Percakapan baru dimulai. Silakan tanya apa saja.")


async def statistik(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update):
        return
    from sql.summary import load_summary, summary_text

    try:
        await send(update, summary_text(await asyncio.to_thread(load_summary)))
    except Exception as e:  # noqa: BLE001
        log.exception("statistik gagal")
        await update.message.reply_text(f"Maaf, ringkasan belum bisa dimuat dari database: {str(e)[:120]}")


async def ekspor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update):
        return
    from sql.summary import load_summary, summary_csv

    try:
        csv_text = summary_csv(await asyncio.to_thread(load_summary))
    except Exception as e:  # noqa: BLE001
        log.exception("ekspor gagal")
        await update.message.reply_text(f"Maaf, ekspor belum bisa dibuat: {str(e)[:120]}")
        return
    file = InputFile(io.BytesIO(csv_text.encode("utf-8")), filename="ringkasan_bigdata_lab.csv")
    await update.message.reply_document(file, caption="Ringkasan kunjungan dan penerimaan kas per bulan (data dummy).")


async def _typing(update: Update, context: ContextTypes.DEFAULT_TYPE, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
        except Exception:  # noqa: BLE001
            pass
        try:
            await asyncio.wait_for(stop.wait(), timeout=4)
        except asyncio.TimeoutError:
            pass


def _addressed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Di chat pribadi selalu dijawab; di grup hanya bila bot di-mention atau pesannya dibalas."""
    chat = update.effective_chat
    if chat.type == "private":
        return True
    username = (getattr(context.bot, "username", None) or "").lower()
    text = (update.message.text or "").lower()
    replied = update.message.reply_to_message
    is_reply_to_bot = bool(replied and replied.from_user and replied.from_user.id == context.bot.id)
    return bool(username and f"@{username}" in text) or is_reply_to_bot


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _guard(update) or not _addressed(update, context):
        return
    text = (update.message.text or "").strip()
    if not text:
        return
    username = getattr(context.bot, "username", None)
    if username:
        text = text.replace(f"@{username}", "").strip()
    if len(text) > MAX_QUESTION:
        await update.message.reply_text(f"Pertanyaannya terlalu panjang (maksimal {MAX_QUESTION} karakter).")
        return

    chat_id = update.effective_chat.id
    lock = _locks.setdefault(chat_id, asyncio.Lock())
    if lock.locked():
        await update.message.reply_text("Pertanyaan sebelumnya masih diproses, mohon tunggu sebentar.")
        return
    async with lock:
        stop = asyncio.Event()
        ticker = asyncio.create_task(_typing(update, context, stop))
        try:
            answer = await asyncio.to_thread(run_agent, user_key(chat_id), text)
        finally:
            stop.set()
            await ticker
        await send(update, answer)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Error pada bot Telegram", exc_info=context.error)


async def _post_init(app: Application) -> None:
    await app.bot.set_my_commands([
        BotCommand("start", "Mulai dan contoh pertanyaan"),
        BotCommand("reset", "Mulai percakapan baru"),
        BotCommand("statistik", "Ringkasan kunjungan dan kas lab"),
        BotCommand("ekspor", "Unduh CSV ringkasan bulanan"),
        BotCommand("help", "Bantuan"),
    ])


def build_app(token: str) -> Application:
    app = Application.builder().token(token).post_init(_post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(CommandHandler("statistik", statistik))
    app.add_handler(CommandHandler("ekspor", ekspor))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL request memuat token bot
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN belum diisi di .env (buat bot lewat @BotFather di Telegram).")
    log.info("Bot Telegram berjalan (long polling). Tekan Ctrl+C untuk berhenti.")
    build_app(token).run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
