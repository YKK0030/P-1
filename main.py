from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes
)
from telegram import Update
import os
from adk_runner import run_agent
from memory.cache import get_cache, clear_cache
from config.logger import get_logger
import json
import html


def preview_text(text: str, limit: int = 160) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."

def safe_html(text: str) -> str:
    return html.escape(text)

logger = get_logger()
BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")
ALLOWED_TELEGRAM_USER_ID = "1254758211"
UNAUTHORIZED_MESSAGE = 'THIS BOT IS ONLY ACCESSIBLE FOR "YKK"'


def is_authorized_user(update: Update) -> bool:
    if not update.message:
        return False
    return str(update.message.chat_id) == ALLOWED_TELEGRAM_USER_ID


async def reject_unauthorized(update: Update) -> None:
    if not update.message:
        return
    user_id = str(update.message.chat_id)
    logger.warning("🔒 Unauthorized access attempt from %s", user_id)
    logger.info("📤 Sending unauthorized reply to %s: %s", user_id, UNAUTHORIZED_MESSAGE)
    await update.message.reply_text(UNAUTHORIZED_MESSAGE)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update):
        await reject_unauthorized(update)
        return
    reply = (
        "👋 Hello! I'm your assistant — say hi or ask for today's emails.\n\n"
        "Commands:\n"
        "/clear - Clear conversation history"
    )
    logger.info("📤 Sending /start reply to %s: %s", update.message.chat_id, preview_text(reply))
    await update.message.reply_text(reply)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update):
        await reject_unauthorized(update)
        return

    user_id = str(update.message.chat_id)
    text = update.message.text

    logger.info(f"📩 Received message from {user_id}: {text}")

    logger.info("📤 Sending thinking message to %s", user_id)
    await update.message.reply_text("🤖 Thinking...")

    response = await run_agent(
        user_id=user_id,
        query_text=text
    )

    # If response is a string, just send it as text
    if isinstance(response, str):
        logger.info("📤 Sending text reply to %s: %s", user_id, preview_text(response))
        await update.message.reply_text(response)
        return

    # If response is a dict with image data
    if isinstance(response, dict) and response.get("type") == "image":
        logger.info(
            "📤 Sending image reply to %s: url=%s prompt=%s",
            user_id,
            response.get("url"),
            preview_text(response.get("prompt", "")),
        )
        await update.message.reply_photo(
            photo=response["url"],
            caption=(
                "<b>Nova 🤖</b>\n\n"
                f"🖼️ <i>Generated image for:</i>\n"
                f"<code>{safe_html(response['prompt'])}</code>"
            ),
            parse_mode="HTML"
        )
        return

    # Fallback if response is dict but not image type
    if isinstance(response, dict):
        response_text = json.dumps(response, indent=2)
        logger.info("📤 Sending JSON reply to %s: %s", user_id, preview_text(response_text))
        await update.message.reply_text(response_text)
        return


async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Clear the user's conversation history from Redis."""
    if not is_authorized_user(update):
        await reject_unauthorized(update)
        return

    user_id = str(update.message.chat_id)
    if clear_cache(user_id):
        reply = "✅ Conversation history cleared!"
        logger.info("📤 Sending /clear success reply to %s: %s", user_id, reply)
        await update.message.reply_text(reply)
    else:
        reply = "❌ Failed to clear history"
        logger.info("📤 Sending /clear failure reply to %s: %s", user_id, reply)
        await update.message.reply_text(reply)


if __name__ == "__main__":
    logger.info("Nova started")
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear_history))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    app.run_polling()
