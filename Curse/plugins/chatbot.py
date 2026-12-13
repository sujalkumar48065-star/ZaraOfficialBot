"""Human-like Zara chatbot.

The conversation engine lives in :mod:`Curse.utils.zara_ai` (ported from the
previous Zara bot).  It keeps a per-user memory, detects language/emotion and
talks to Groq/xAI/OpenAI/OpenRouter with graceful local fallbacks, so the bot
answers like a person instead of a formal assistant.
"""

from os import environ

from pyrogram import filters
from pyrogram.enums import ChatAction, ChatType
from pyrogram.types import Message

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.tgdb import SyncClient as MongoClient
from Curse.utils import zara_ai
from Curse.utils.custom_filters import admin_check_func
from Curse.vars import Config

CHATBOT_DB_URI = environ.get("CHATBOT_DB_URI") or Config.BDB_URI or "tgdb"
CHATBOT_DB_NAME = environ.get("CHATBOT_DB_NAME") or Config.DB_NAME or "zara"

mongo = MongoClient(CHATBOT_DB_URI)[CHATBOT_DB_NAME]
chatbot_chats = mongo.enabled_chats

GROUP_TYPES = {ChatType.GROUP, ChatType.SUPERGROUP}


def _chat_type(msg: Message) -> str:
    return "private" if msg.chat.type == ChatType.PRIVATE else "group"


def _bot_id(client) -> int | None:
    bot_id = Config.BOT_ID or getattr(getattr(client, "me", None), "id", None)
    return int(bot_id) if bot_id else None


def _is_reply_to_bot(msg: Message, bot_id: int | None) -> bool:
    replied = msg.reply_to_message
    return bool(
        bot_id
        and replied
        and getattr(replied, "from_user", None)
        and replied.from_user.id == bot_id
    )


def _chat_settings(chat_id: int) -> dict:
    record = chatbot_chats.find_one({"chat_id": chat_id}) or {}
    return {
        "enabled": bool(record.get("enabled")),
        "personality": record.get("personality") or "cute",
        "length": record.get("length") or "medium",
    }


@app.on_message(filters.command("chatbot", Config.PREFIX_HANDLER) & filters.group, group=3500)
async def chatbot_toggle(client, msg: Message):
    if not await admin_check_func(client, None, msg):
        return

    if len(msg.command) < 2:
        return await msg.reply_text(
            "**Usage:**\n• `/chatbot enable` — Zara replies to every message here\n"
            "• `/chatbot disable` — Zara only replies when mentioned or replied to\n"
            "• `/chatbot status` — show the current mode",
        )

    action = msg.command[1].lower()
    if action in ("enable", "on", "yes"):
        chatbot_chats.update_one(
            {"chat_id": msg.chat.id}, {"$set": {"enabled": True}}, upsert=True
        )
        await msg.reply_text("Chatbot enabled! Zara is listening to this group now.")
    elif action in ("disable", "off", "no"):
        chatbot_chats.update_one(
            {"chat_id": msg.chat.id}, {"$set": {"enabled": False}}, upsert=True
        )
        await msg.reply_text(
            "Chatbot disabled. Zara will still reply when you tag her or reply to her.",
        )
    elif action in ("status", "mode"):
        settings = _chat_settings(msg.chat.id)
        mode = "enabled" if settings["enabled"] else "mention-only"
        await msg.reply_text(f"Chatbot mode: **{mode}**")
    else:
        await msg.reply_text("Unknown option. Use `/chatbot enable`, `disable` or `status`.")


@app.on_message(
    (filters.text | filters.sticker) & ~filters.via_bot & ~filters.bot,
    group=3501,
)
async def chatbot_reply(client, msg: Message):
    text = (msg.text or msg.caption or "").strip()
    is_sticker = bool(msg.sticker)
    chat_kind = _chat_type(msg)
    bot_id = _bot_id(client)
    replied_to_bot = _is_reply_to_bot(msg, bot_id)

    if msg.from_user:
        user_id = msg.from_user.id
        user_name = msg.from_user.first_name or msg.from_user.username or ""
        user_gender = None
    else:
        return

    if chat_kind == "group" and zara_ai.is_quiet(text):
        return

    if not zara_ai.should_respond(
        text,
        chat_type=chat_kind,
        is_reply_to_bot=replied_to_bot,
        bot_username=getattr(Config, "BOT_USERNAME", "") or "",
        is_sticker=is_sticker,
    ):
        return

    if chat_kind == "group" and not _chat_settings(msg.chat.id)["enabled"]:
        # Reply only when the user actually addressed Zara.
        addressed = replied_to_bot or zara_ai.should_respond(
            text,
            chat_type="private",
            is_reply_to_bot=False,
            bot_username=getattr(Config, "BOT_USERNAME", "") or "",
        )
        if not addressed:
            return

    if text and not zara_ai.is_telegram_safe(text):
        language = zara_ai.detect_language(text)
        return await msg.reply_text(zara_ai.safe_refusal(language))

    replied_sender = ""
    replied_text = ""
    if msg.reply_to_message and msg.reply_to_message.from_user:
        replied_sender = msg.reply_to_message.from_user.first_name or ""
        replied_text = (msg.reply_to_message.text or msg.reply_to_message.caption or "")[:800]

    sticker_emoji = (msg.sticker.emoji or "") if is_sticker else ""
    prompt_text = text or "(sent a sticker)"

    settings = _chat_settings(msg.chat.id)
    await client.send_chat_action(msg.chat.id, ChatAction.TYPING)

    try:
        reply = await zara_ai.generate_reply(
            text=prompt_text,
            chat_id=msg.chat.id,
            user_id=user_id,
            user_name=user_name,
            user_gender=user_gender,
            replied_sender=replied_sender,
            replied_text=replied_text,
            sticker_emoji=sticker_emoji,
            personality=settings["personality"],
            length=settings["length"],
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("Chatbot reply failed: %s", exc)
        reply = None

    if not reply or not reply.text:
        return

    zara_ai.MEMORY.store(msg.chat.id, user_id, "user", prompt_text)
    zara_ai.MEMORY.store(msg.chat.id, user_id, "assistant", reply.text)

    await msg.reply_text(reply.text)


# Plugin Info
__PLUGIN__ = "ChatBot Enchanter"
__alt_name__ = ["chatbot", "talk_mode"]
__HELP__ = """
 **ChatBot — Human Mode**

Zara talks like a real person now: tag her or reply to her message and she
answers with memory of the last few messages.

**Admin commands:**
• `/chatbot enable` — reply to every message in this group
• `/chatbot disable` — reply only when tagged or replied to
• `/chatbot status` — show the current mode
"""
