import os
import uuid
from urllib.parse import quote

import httpx
from pyrogram import Client, filters
from pyrogram.enums import MessageMediaType
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from Curse import LOGGER, PREFIX_HANDLER
from Curse.bot_class import app as pbot

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

COMMANDS = ["reverse", "grs", "gis", "pp", "p", "sauce"]


async def _catbox_upload(path: str) -> str | None:
    """Upload a local image and return a public URL."""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            with open(path, "rb") as handle:
                response = await client.post(
                    "https://catbox.moe/user/api.php",
                    data={"reqtype": "fileupload"},
                    files={"fileToUpload": handle},
                )
        if response.status_code == 200:
            url = response.text.strip()
            if url.startswith("http"):
                return url
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Catbox upload failed: %s", exc)
    return None


async def _mirror_upload(path: str) -> str | None:
    """Secondary host when catbox is unavailable."""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            with open(path, "rb") as handle:
                response = await client.post("https://envs.sh", files={"file": handle})
        if response.status_code == 200:
            url = response.text.strip()
            if url.startswith("http"):
                return url
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Mirror upload failed: %s", exc)
    return None


async def _lens_link(image_url: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=45, follow_redirects=False) as client:
            response = await client.get(
                "https://lens.google.com/v3/upload",
                params={"url": image_url},
                headers={"User-Agent": UA},
            )
        if response.status_code in (301, 302, 303, 307, 308):
            return response.headers.get("location")
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Google Lens lookup failed: %s", exc)
    return None


def _yandex_link(image_url: str) -> str:
    return (
        "https://yandex.com/images/search?rpt=imageview&url="
        + quote(image_url, safe="")
    )


@pbot.on_message(filters.command(COMMANDS, PREFIX_HANDLER), group=9999)
async def on_google_lens_search(client: Client, message: Message) -> None:
    status = await message.reply("Preparing your reverse image search...")
    image_url = None
    local_path = None

    try:
        if len(message.command) > 1 and message.command[1].startswith("http"):
            image_url = message.command[1]
        else:
            reply = message.reply_to_message
            if not reply or reply.media not in (
                MessageMediaType.PHOTO,
                MessageMediaType.STICKER,
                MessageMediaType.DOCUMENT,
            ):
                return await status.edit(
                    "Reply to a photo, sticker, or image file, or pass an image URL."
                )
            if reply.document and not (reply.document.mime_type or "").startswith("image/"):
                return await status.edit("That file isn't an image.")

            local_path = f"temp/reverse_{uuid.uuid4().hex}"
            os.makedirs("temp", exist_ok=True)
            try:
                local_path = await client.download_media(reply, file_name=local_path)
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("Reverse image download failed: %s", exc)
                return await status.edit("I couldn't download that image.")

            await status.edit("Uploading the image for visual search...")
            image_url = await _catbox_upload(local_path) or await _mirror_upload(local_path)
            if not image_url:
                return await status.edit(
                    "The image hosting services are unavailable right now. "
                    "Please try again in a minute."
                )

        await status.edit("Searching visually...")
        lens_url = await _lens_link(image_url)
        yandex_url = _yandex_link(image_url)

        buttons = []
        if lens_url:
            buttons.append([InlineKeyboardButton("Google Lens results", url=lens_url)])
        buttons.append([InlineKeyboardButton("Yandex image results", url=yandex_url)])
        buttons.append([InlineKeyboardButton("Open the image", url=image_url)])

        caption = (
            "**Reverse image search ready**\n\n"
            "Tap a button below to see visually similar images and sources."
        )
        try:
            await message.reply_photo(
                photo=image_url,
                caption=caption,
                reply_markup=InlineKeyboardMarkup(buttons),
            )
            await status.delete()
        except Exception:  # noqa: BLE001
            await status.edit(
                caption,
                reply_markup=InlineKeyboardMarkup(buttons),
                disable_web_page_preview=True,
            )
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Reverse image search failed: %s", exc)
        await status.edit("Reverse image search failed. Please try again later.")
    finally:
        if local_path and os.path.exists(local_path):
            try:
                os.remove(local_path)
            except OSError:
                pass


__PLUGIN__ = "Reverse Search"
__HELP__ = """
**Reverse Image Search**

• `/reverse` — reply to an image (or give an image URL)
• `/p`, `/pp`, `/grs`, `/sauce`, `/gis` — same command

Zara uploads the image, then gives you Google Lens and Yandex visual-search
buttons. Works with photos, stickers, and image files.
"""
