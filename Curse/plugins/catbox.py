import os

import httpx
from pyrogram import filters

from Curse import LOGGER
from Curse.bot_class import app


@app.on_message(filters.command("catbox"), group=593828)
async def get_link_group(client, message):
    if not message.reply_to_message:
        return await message.reply_text("Please reply to a media file to upload it to catbox.")

    media = message.reply_to_message
    file_size = 0
    if media.photo:
        file_size = media.photo.file_size
    elif media.video:
        file_size = media.video.file_size
    elif media.document:
        file_size = media.document.file_size
    elif media.audio:
        file_size = media.audio.file_size

    if not file_size:
        return await message.reply_text("Please reply to a photo, video, audio, or file.")
    if file_size > 200 * 1024 * 1024:
        return await message.reply_text("Please provide a media file under 200 MB.")

    status = await message.reply("Downloading your file...")
    local_path = None
    try:
        async def progress(current, total):
            try:
                await status.edit_text(f"Downloading... {current * 100 / total:.1f}%")
            except Exception:  # noqa: BLE001
                pass

        local_path = await media.download(progress=progress)
        if not local_path:
            return await status.edit_text("I couldn't download that file.")

        await status.edit_text("Uploading to catbox...")
        async with httpx.AsyncClient(timeout=180) as client_http:
            with open(local_path, "rb") as handle:
                response = await client_http.post(
                    "https://catbox.moe/user/api.php",
                    data={"reqtype": "fileupload"},
                    files={"fileToUpload": handle},
                )

        if response.status_code == 200 and response.text.strip().startswith("http"):
            await status.edit_text(response.text.strip())
        else:
            LOGGER.warning("Catbox upload failed: HTTP %s", response.status_code)
            await status.edit_text(
                "Catbox rejected the upload right now. Please try again later."
            )
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Catbox upload failed: %s", exc)
        await status.edit_text("Upload failed. Please try again later.")
    finally:
        if local_path and os.path.exists(local_path):
            try:
                os.remove(local_path)
            except OSError:
                pass


__PLUGIN__ = "Catbox"
__HELP__ = """
**Catbox Upload**

• `/catbox` — reply to a photo, video, audio file, or document

Zara uploads the file to catbox.moe and returns a permanent direct link.
Maximum file size: 200 MB.
"""
