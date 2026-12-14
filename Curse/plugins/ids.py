"""Show Telegram IDs for chats, users, and replied messages."""

from html import escape

from pyrogram import filters
from pyrogram.types import Message

from Curse.bot_class import app


@app.on_message(filters.command("id"))
async def show_id(client, message: Message):
    chat = message.chat
    lines = [f"**Chat ID:** `{chat.id}`"]
    if chat.title:
        lines.append(f"**Chat:** {escape(chat.title)}")
    if getattr(chat, "username", None):
        lines.append(f"**Username:** @{chat.username}")
    lines.append(f"**Message ID:** `{message.id}`")

    if message.from_user:
        lines.append(f"**Your ID:** `{message.from_user.id}`")
        lines.append(f"**Your name:** {escape(message.from_user.first_name or 'Unknown')}")

    reply = message.reply_to_message
    if reply:
        lines.append(f"**Replied message ID:** `{reply.id}`")
        if reply.from_user:
            lines.append(f"**Replied user ID:** `{reply.from_user.id}`")
            lines.append(
                f"**Replied name:** {escape(reply.from_user.first_name or 'Unknown')}"
            )
        elif reply.sender_chat:
            lines.append(f"**Replied chat ID:** `{reply.sender_chat.id}`")

    if len(message.command) > 1:
        target = message.text.split(None, 1)[1].strip()
        try:
            user = await client.get_users(target)
            lines.append(f"**Looked-up user ID:** `{user.id}`")
            lines.append(f"**Looked-up name:** {escape(user.first_name or 'Unknown')}")
        except Exception:  # noqa: BLE001
            lines.append(f"**Looked up:** `{escape(target)}` (not found)")

    await message.reply_text("\n".join(lines))


__PLUGIN__ = "IDs"
__HELP__ = """
**Telegram IDs**

• `/id` — show the chat ID, your ID, and the message ID
• `/id <username|id>` — look up a user
• Reply to any message with `/id` — also show the replied user's ID
"""
