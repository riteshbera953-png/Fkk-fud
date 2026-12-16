
import os
import asyncio
import logging
import signal
import threading

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ==================================================
# CONFIGURATION
# ==================================================

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
PORT = int(os.getenv("PORT", "10000"))

FORCE_CHANNELS = [
    "@jalimjoker420",
    "@PANELEMPIRE2"
]

# ==================================================
# LOGGING
# ==================================================

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)

# ==================================================
# HEALTH SERVER
# ==================================================

class HealthHandler(BaseHTTPRequestHandler):

    def do_GET(self):

        if self.path in ("/", "/health", "/healthz"):

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            self.wfile.write(
                b'{"status":"healthy","service":"APK Telegram Bot"}'
            )

        else:

            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            self.wfile.write(b'{"status":"not_found"}')

    def log_message(self, format, *args):
        logger.info("HTTP: " + format, *args)


def start_health_server():

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        HealthHandler
    )

    server.daemon_threads = True

    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True
    )

    thread.start()

    logger.info("Health server running on port %s", PORT)

    return server


# ==================================================
# FORCE JOIN
# ==================================================

def join_keyboard():

    buttons = []

    for i, channel in enumerate(FORCE_CHANNELS):

        buttons.append([
            InlineKeyboardButton(
                f"Join Channel {i + 1}",
                url=f"https://t.me/{channel.lstrip('@')}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "✅ I Have Joined",
            callback_data="check_join"
        )
    ])

    return InlineKeyboardMarkup(buttons)


async def check_membership(bot, user_id):

    for channel in FORCE_CHANNELS:

        try:

            member = await bot.get_chat_member(
                chat_id=channel,
                user_id=user_id
            )

            if member.status in ("left", "kicked"):
                return False

            if member.status == "restricted" and not member.is_member:
                return False

        except Exception:

            logger.exception(
                "Membership verification failed: %s",
                channel
            )

            return False

    return True


async def force_join(update, context):

    user = update.effective_user

    if not user:
        return False

    joined = await check_membership(
        context.bot,
        user.id
    )

    if not joined:

        await update.effective_message.reply_text(
            "🔒 Please join both channels first!\n\n"
            "After joining, click I Have Joined.",
            reply_markup=join_keyboard()
        )

        return False

    return True


# ==================================================
# START COMMAND
# ==================================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not await force_join(update, context):
        return

    await update.effective_message.reply_text(
        "👋 Welcome to APK Bot!\n\n"
        "📦 Send your APK file here.\n\n"
        "⚠️ Notice: Files submitted here will be "
        "forwarded to the bot administrator.\n\n"
        "Only upload files you are authorized to share."
    )


# ==================================================
# JOIN VERIFICATION
# ==================================================

async def check_join(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query

    await query.answer()

    joined = await check_membership(
        context.bot,
        query.from_user.id
    )

    if joined:

        await query.edit_message_text(
            "✅ Verification Successful!\n\n"
            "You can now send your APK file."
        )

    else:

        await query.answer(
            "❌ You must join both channels first!",
            show_alert=True
        )


# ==================================================
# APK HANDLER
# ==================================================

async def handle_apk(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not await force_join(update, context):
        return

    document = update.effective_message.document

    if not document or not document.file_name:

        await update.effective_message.reply_text(
            "❌ Invalid document."
        )

        return

    if not document.file_name.lower().endswith(".apk"):

        await update.effective_message.reply_text(
            "❌ Please send a valid APK file."
        )

        return

    if ADMIN_ID <= 0:

        await update.effective_message.reply_text(
            "❌ Admin configuration error. Please try later."
        )

        return

    user = update.effective_user

    status = await update.effective_message.reply_text(
        "⏳ APK received. Sending to administrator..."
    )

    try:

        await context.bot.send_document(
            chat_id=ADMIN_ID,
            document=document.file_id,
            caption=(
                "📦 NEW APK RECEIVED\n\n"
                f"👤 Name: {user.full_name}\n"
                f"🆔 User ID: {user.id}\n"
                f"📁 Filename: {document.file_name}\n"
                f"📏 Size: {document.file_size} bytes\n\n"
                "📨 Received through APK Bot"
            )
        )

        await status.edit_text(
            "✅ Your APK was successfully sent "
            "to the administrator."
        )

        logger.info(
            "APK sent to admin from user %s",
            user.id
        )

    except Exception:

        logger.exception("APK forwarding failed")

        await status.edit_text(
            "❌ Failed to send APK. Please try again later."
        )


# ==================================================
# ERROR HANDLER
# ==================================================

async def error_handler(update, context):

    logger.error(
        "Telegram update error",
        exc_info=context.error
    )


# ==================================================
# ASYNC BOT LIFECYCLE
# ==================================================

async def run_bot():

    app = Application.builder().token(TOKEN).build()

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CallbackQueryHandler(
            check_join,
            pattern="^check_join$"
        )
    )

    app.add_handler(
        MessageHandler(
            filters.Document.ALL,
            handle_apk
        )
    )

    app.add_error_handler(error_handler)

    initialized = False
    started = False
    polling = False

    try:

        logger.info("Initializing Telegram application...")

        await app.initialize()
        initialized = True

        await app.updater.start_polling(
            drop_pending_updates=False
        )
        polling = True

        await app.start()
        started = True

        logger.info("APK Telegram Bot started successfully!")

        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()

        try:
            loop.add_signal_handler(signal.SIGTERM, stop_event.set)
        except (NotImplementedError, RuntimeError):
            pass

        await stop_event.wait()

    finally:

        logger.info("Stopping Telegram application...")

        if polling:
            await app.updater.stop()

        if started:
            await app.stop()

        if initialized:
            await app.shutdown()

        logger.info("Telegram application stopped.")


# ==================================================
# MAIN
# ==================================================

def main():

    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing!")

    if ADMIN_ID <= 0:
        raise RuntimeError("ADMIN_ID is missing or invalid!")

    health_server = start_health_server()

    try:
        asyncio.run(run_bot())

    except KeyboardInterrupt:
        logger.info("Bot stopped by keyboard interrupt.")

    finally:
        health_server.shutdown()
        health_server.server_close()


if __name__ == "__main__":
    main()
