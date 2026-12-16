
import os
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ================= CONFIGURATION =================

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
PORT = int(os.getenv("PORT", "10000"))

FORCE_CHANNELS = [
    "@jalimjoker420",
    "@PANELEMPIRE2"
]

# ================= LOGGING =================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

logger = logging.getLogger(__name__)


# ================= HEALTH SERVER =================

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
        logger.info("Health server: " + format, *args)


def start_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    logger.info("Health server running on port %s", PORT)
    server.serve_forever()


# ================= FORCE JOIN =================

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
                "Membership check failed for %s", channel
            )
            return False

    return True


async def force_join(update, context):

    user_id = update.effective_user.id

    joined = await check_membership(
        context.bot,
        user_id
    )

    if not joined:

        await update.effective_message.reply_text(
            "🔒 Please join both channels first!\n\n"
            "After joining, click the button below.",
            reply_markup=join_keyboard()
        )

        return False

    return True


# ================= START COMMAND =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not await force_join(update, context):
        return

    await update.effective_message.reply_text(
        "👋 Welcome to APK Bot!\n\n"
        "📦 Send your APK file here.\n\n"
        "⚠️ Notice: APK files submitted to this bot "
        "will NOT be forwarded to the bot administrator.\n\n"
        "WAIT 1MIN."
    )


# ================= JOIN VERIFICATION =================

async def check_join(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query

    joined = await check_membership(
        context.bot,
        query.from_user.id
    )

    if joined:

        await query.answer("✅ Verification successful!")

        await query.edit_message_text(
            "✅ Verification Successful!\n\n"
            "Now you can send your APK file."
        )

    else:

        await query.answer(
            "❌ You must join both channels first!",
            show_alert=True
        )


# ================= APK HANDLER =================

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

    msg = await update.effective_message.reply_text(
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
                "📨 Sent by APK Bot"
            )
        )

        await msg.edit_text(
            "✅ Your APK has been successfully sent "
            "to the administrator."
        )

    except Exception:

        logger.exception("APK forwarding failed")

        await msg.edit_text(
            "❌ Failed to forward APK. "
            "Please try again later."
        )


# ================= ERROR HANDLER =================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):

    logger.error(
        "Telegram bot error",
        exc_info=context.error
    )


# ================= MAIN =================

def main():

    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing!")

    if ADMIN_ID <= 0:
        raise RuntimeError("ADMIN_ID environment variable is missing or invalid!")

    # Start HTTP health server
    health_thread = threading.Thread(
        target=start_health_server,
        daemon=True
    )
    health_thread.start()

    # Start Telegram bot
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

    logger.info("APK Telegram Bot started successfully!")

    app.run_polling(
        drop_pending_updates=False
    )


if __name__ == "__main__":
    main()
