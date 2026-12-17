import asyncio
import os

from pyrogram import enums, filters

from Curse import LOGGER, PREFIX_HANDLER
from Curse.bot_class import app
from Curse.extras.pastebin import upload_text

MAX_PASTE_BYTES = 1024 * 1024


@app.on_message(~filters.bot & filters.command("paste", PREFIX_HANDLER))
async def paste_code(client, message):
    msg = await message.reply("Pasting...")
    reply = message.reply_to_message
    text = None

    try:
        if not reply:
            parts = message.text.split(None, 1)
            if len(parts) == 1:
                await msg.edit_text(
                    "Usage: /paste <text> — or reply to a text message/file."
                )
                await asyncio.sleep(5)
                await msg.delete()
                return
            text = parts[1]
        elif reply.document:
            mime = reply.document.mime_type or ""
            if not mime.startswith("text/"):
                return await msg.edit_text("That file doesn't look like a text file.")
            if (reply.document.file_size or 0) > MAX_PASTE_BYTES:
                return await msg.edit_text("That file is larger than 1 MB.")
            path = await client.download_media(reply)
            if not path:
                return await msg.edit_text("I couldn't download that file.")
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            finally:
                os.remove(path)
        elif reply.text or reply.caption:
            text = reply.text or reply.caption

        if not text:
            return await msg.edit_text("There is no text to paste.")

        result = await upload_text(text)
        if not result:
            return await msg.edit_text(
                "Paste servers are unavailable right now. Please try again later."
            )

        await msg.edit_text(
            "**Paste created**\n\n"
            f"View: {result['link']}\n"
            f"Raw: {result['raw']}",
            parse_mode=enums.ParseMode.MARKDOWN,
            disable_web_page_preview=True,
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Paste failed: %s", exc)
        await msg.edit_text("Pasting failed. Please try again later.")


__PLUGIN__ = "Paste"
__HELP__ = """
**Pastebin**

• `/paste <text>` — upload text and get view/raw links
• Reply to a text file with `/paste` — upload the whole file

Uses pastes.dev, with envs.sh as a fallback.
"""
