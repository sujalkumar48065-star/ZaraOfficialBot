import os
from io import BytesIO
import aiofiles
import aiohttp
import httpx
from pyrogram import filters
from pyrogram.types import Message

from Curse import LOGGER, RMBG
from Curse.bot_class import app
from Curse.vars import Config

# Remove Background Function
async def RemoveBG(input_file_name):
    if not RMBG:
        return False, {"errors": [{"title": "RMBG_API is not configured"}]}

    headers = {"X-API-Key": RMBG}
    async with aiohttp.ClientSession() as session:
        with open(input_file_name, 'rb') as f:
            data = aiohttp.FormData()
            data.add_field('image_file', f, filename=os.path.basename(input_file_name), content_type='application/octet-stream')
            async with session.post("https://api.remove.bg/v1.0/removebg", headers=headers, data=data) as resp:
                if 'image' in resp.headers.get("content-type", ""):
                    name = input_file_name.replace(".jpg", "_nobg.png")
                    async with aiofiles.open(name, "wb") as out:
                        await out.write(await resp.read())
                    return True, name
                else:
                    return False, await resp.json()


# /rmbg Command
@app.on_message(filters.command("rmbg"), group=383937)
async def rmbg_handler(bot, message):
    msg = await message.reply("Processing...")
    replied = message.reply_to_message

    if not replied or not replied.photo:
        return await msg.edit("Reply to a photo to remove its background.")

    photo = await bot.download_media(replied)
    result_path = None
    try:
        success, result = await RemoveBG(photo)
        if not success:
            if isinstance(result, dict) and result.get("errors"):
                err = result["errors"][0]
                detail = err.get("detail") or err.get("title") or "Unknown error"
            else:
                detail = str(result)
            return await msg.edit(f"Background removal failed: {detail}")
        result_path = result
        await message.reply_photo(
            photo=result_path, caption="Here is your image without background."
        )
        await message.reply_document(document=result_path)
        await msg.delete()
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("RMBG failed: %s", exc)
        await msg.edit("Background removal failed. Please try again later.")
    finally:
        for path in (photo, result_path):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


# /write Command
@app.on_message(filters.command("write"), group=383982)
async def write_handler(_, message: Message):
    if message.reply_to_message and message.reply_to_message.text:
        text = message.reply_to_message.text
    elif len(message.command) > 1:
        text = message.text.split(None, 1)[1]
    else:
        return await message.reply_text("Reply to text or use `/write <text>`.")

    if len(text) > 1000:
        return await message.reply_text("That text is too long. Keep it under 1000 characters.")

    status = await message.reply_text("Writing your text...")
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            response = await client.get(
                "https://apis.xditya.me/write", params={"text": text}
            )
        if response.status_code != 200 or not response.content:
            return await status.edit("The handwriting service is unavailable right now.")
        if not response.headers.get("content-type", "").startswith("image/"):
            return await status.edit("The handwriting service returned an unexpected response.")

        buffer = BytesIO(response.content)
        buffer.name = "handwriting.jpg"
        credit = f"@{Config.BOT_USERNAME}" if Config.BOT_USERNAME else Config.BOT_NAME
        await message.reply_photo(
            photo=buffer,
            caption=f"Handwritten by **{credit}**",
        )
        await status.delete()
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Handwriting service failed: %s", exc)
        await status.edit("The handwriting service is unavailable right now.")


# Plugin Info
__PLUGIN__ = "Media Tools"

__HELP__ = """
**Media Tools**

• `/write <text>` — turn text into a handwriting-style image
• `/rmbg` — reply to a photo to remove its background
  (requires an RMBG_API key from remove.bg)

For file hosting, use /envs or /catbox.
"""
