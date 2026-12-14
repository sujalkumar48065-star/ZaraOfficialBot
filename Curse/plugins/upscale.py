import base64
import os
import uuid
from io import BytesIO

import httpx
from PIL import Image
from pyrogram import filters

from Curse import LOGGER, PREFIX_HANDLER
from Curse.bot_class import app

C_HANDLER = PREFIX_HANDLER

_IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a", b"RIFF")


def _looks_like_image(raw: bytes) -> bool:
    return bool(raw) and any(raw.startswith(magic) for magic in _IMAGE_MAGIC)


def _local_upscale(raw: bytes) -> bytes:
    """2x Lanczos fallback that always works, with no third-party API."""
    with Image.open(BytesIO(raw)) as image:
        image = image.convert("RGB")
        width, height = image.size
        # Keep the result below Telegram's 10 000 px / 50 MB limits.
        factor = 2
        while width * factor > 10_000 or height * factor > 10_000:
            factor -= 0.25
            if factor <= 1:
                break
        if factor <= 1:
            factor = 2
        upscaled = image.resize(
            (int(width * factor), int(height * factor)), Image.LANCZOS
        )
        output = BytesIO()
        upscaled.save(output, format="PNG")
        return output.getvalue()


async def _remote_upscale(raw: bytes) -> bytes | None:
    """Optional AI upscaler configured through environment variables."""
    endpoint = os.getenv("UPSCALE_API_URL")
    if not endpoint:
        return None
    headers = {}
    key = os.getenv("UPSCALE_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {"image": base64.b64encode(raw).decode("utf-8"), "scale": 2}
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(endpoint, json=payload, headers=headers)
        if response.status_code == 200 and _looks_like_image(response.content):
            return response.content
        LOGGER.warning("Upscale API returned HTTP %s", response.status_code)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Upscale API failed: %s", exc)
    return None


async def _legacy_upscale(raw: bytes) -> bytes | None:
    """Original provider (kept as a secondary attempt)."""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://lexica.qewertyy.dev/upscale",
                data={"image_data": base64.b64encode(raw).decode("utf-8")},
            )
        if response.status_code == 200 and _looks_like_image(response.content):
            return response.content
    except Exception as exc:  # noqa: BLE001
        LOGGER.debug("Legacy upscaler unavailable: %s", exc)
    return None


@app.on_message(filters.command(["upscale"], C_HANDLER), group=12321)
async def upscale_image(client, message):
    reply = message.reply_to_message
    if not reply or not (reply.photo or (reply.document and (reply.document.mime_type or "").startswith("image/"))):
        return await message.reply_text("Please reply to an image to upscale it.")

    progress = await message.reply_text("Upscaling your image...")
    source_path = upscaled_path = None
    try:
        source_path = await client.download_media(reply)
        if not source_path:
            return await progress.edit_text("I couldn't download that image.")

        with open(source_path, "rb") as handle:
            raw = handle.read()

        result = await _remote_upscale(raw)
        if result is None:
            result = await _legacy_upscale(raw)
        if result is None:
            result = _local_upscale(raw)

        os.makedirs("downloads", exist_ok=True)
        upscaled_path = os.path.join("downloads", f"upscaled_{uuid.uuid4().hex}.png")
        with open(upscaled_path, "wb") as handle:
            handle.write(result)

        await progress.delete()
        await message.reply_document(
            document=upscaled_path,
            caption="Upscaled image \u2728",
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Failed to upscale image: %s", exc)
        await progress.edit_text("I couldn't upscale that image. Please try again.")
    finally:
        for path in (source_path, upscaled_path):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


__PLUGIN__ = "Upscale"
__HELP__ = """
**Image Upscaler**

• `/upscale` — reply to a photo or image file to enlarge it

Zara tries an AI upscaler first and falls back to a local 2x sharp resize,
so the command always returns an image.
"""
