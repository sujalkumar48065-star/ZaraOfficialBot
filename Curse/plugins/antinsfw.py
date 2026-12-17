"""Anti-NSFW media scanning.

The old hard-coded ARQ endpoint is gone, so the scanner is provider-based:

* ``NSFW_API_URL`` (+ optional ``NSFW_API_KEY``) — any JSON endpoint that
  returns a label/score.  The bot understands the common response shapes.
* ``SIGHTENGINE_API_USER`` / ``SIGHTENGINE_API_SECRET`` — Sightengine.
* ``HF_TOKEN`` — Hugging Face ``Falconsai/nsfw_image_detection``.

When no provider is configured the command says so once instead of pretending
to scan, and the group toggle stays off.
"""

from os import environ

import httpx
from pyrogram import filters

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.toggle_mongo import antinsfw_off, antinsfw_on, is_antinsfw_on
from Curse.extras.errors import capture_err
from Curse.utils.custom_filters import admin_filter
from Curse.vars import Config

MAX_BYTES = 8 * 1024 * 1024
NSFW_URL = environ.get("NSFW_API_URL", "").strip()
NSFW_KEY = environ.get("NSFW_API_KEY", "").strip()
SIGHT_USER = environ.get("SIGHTENGINE_API_USER", "").strip()
SIGHT_SECRET = environ.get("SIGHTENGINE_API_SECRET", "").strip()
HF_TOKEN = environ.get("HF_TOKEN", "").strip()

UNCONFIGURED_TEXT = (
    "Anti-NSFW scanning needs an API key. Set NSFW_API_URL, or "
    "SIGHTENGINE_API_USER + SIGHTENGINE_API_SECRET, or HF_TOKEN in the environment."
)


def _configured() -> bool:
    return bool(NSFW_URL or (SIGHT_USER and SIGHT_SECRET) or HF_TOKEN)


def _verdict(payload) -> bool | None:
    """Normalise assorted provider payloads into a NSFW yes/no."""
    if not isinstance(payload, dict):
        return None

    for key in ("nsfw", "is_nsfw", "explicit"):
        value = payload.get(key)
        if isinstance(value, bool):
            return value

    score = payload.get("nsfw_score") or payload.get("score")
    if isinstance(score, (int, float)):
        return float(score) >= 0.6

    label = str(payload.get("label") or payload.get("class") or "").lower()
    if "nsfw" in label or "porn" in label or "explicit" in label:
        return True
    if label in {"safe", "normal", "neutral"}:
        return False

    for item in payload.get("data") or []:
        if isinstance(item, dict):
            nested = _verdict(item)
            if nested is not None:
                return nested

    nsfw = (payload.get("nsfw") or {}) if isinstance(payload.get("nsfw"), dict) else {}
    if isinstance(nsfw.get("raw"), (int, float)):
        return float(nsfw["raw"]) >= 0.6
    return None


async def _scan_bytes(image: bytes) -> bool | None:
    if NSFW_URL:
        headers = {"Authorization": f"Bearer {NSFW_KEY}"} if NSFW_KEY else {}
        files = {"image": ("media.jpg", image, "image/jpeg")}
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(NSFW_URL, headers=headers, files=files)
            response.raise_for_status()
            return _verdict(response.json())

    if SIGHT_USER and SIGHT_SECRET:
        data = {
            "models": "nudity-2.1",
            "api_user": SIGHT_USER,
            "api_secret": SIGHT_SECRET,
        }
        files = {"media": ("media.jpg", image, "image/jpeg")}
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                "https://api.sightengine.com/1.0/check.json", data=data, files=files
            )
            response.raise_for_status()
            payload = response.json()
        nudity = payload.get("nudity") or {}
        score = max(
            float(nudity.get(key) or 0)
            for key in ("sexual_activity", "sexual_display", "erotica", "very_suggestive")
        )
        return score >= 0.6

    if HF_TOKEN:
        headers = {"Authorization": f"Bearer {HF_TOKEN}"}
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://router.huggingface.co/hf-inference/models/Falconsai/nsfw_image_detection",
                headers=headers,
                content=image,
            )
            response.raise_for_status()
            data = response.json()
        if isinstance(data, list) and data:
            best = max(data, key=lambda item: item.get("score", 0))
            return "nsfw" in str(best.get("label", "")).lower()
    return None


async def _download(message) -> bytes | None:
    try:
        if message.photo:
            media = message.photo
        elif message.sticker and not message.sticker.is_animated:
            media = message.sticker
        elif message.animation:
            media = message.animation
        else:
            return None
        if (getattr(media, "file_size", 0) or 0) > MAX_BYTES:
            return None
        data = await message.download(in_memory=True)
        return bytes(data.getvalue()) if hasattr(data, "getvalue") else bytes(data)
    except Exception as exc:  # noqa: BLE001
        LOGGER.debug("NSFW download failed: %s", exc)
        return None


async def _check_and_enforce(message) -> None:
    image = await _download(message)
    if not image:
        return
    try:
        nsfw = await _scan_bytes(image)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("NSFW scan failed: %s", exc)
        return
    if not nsfw:
        return
    try:
        await message.delete()
        await message.reply_text(
            "NSFW content detected and removed. This group has anti-NSFW enabled."
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("NSFW enforcement failed: %s", exc)


@app.on_message(
    (filters.sticker | filters.photo | filters.animation) & ~filters.private,
    group=8,
)
@capture_err
async def detect_nsfw(_, message):
    if not _configured():
        return
    if not await is_antinsfw_on(message.chat.id):
        return
    await _check_and_enforce(message)


@app.on_message(filters.command(["nsfwscan", f"nsfwscan@{Config.BOT_USERNAME}"]), group=8121)
@capture_err
async def nsfw_scan_command(_, message):
    if not _configured():
        return await message.reply_text(UNCONFIGURED_TEXT)
    target = message.reply_to_message or message
    image = await _download(target)
    if not image:
        return await message.reply_text("Reply to a photo, GIF or sticker to scan it.")
    try:
        nsfw = await _scan_bytes(image)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("NSFW scan failed: %s", exc, exc_info=True)
        return await message.reply_text(
            "The scanner service is unavailable right now. Please try again later."
        )
    if nsfw is None:
        return await message.reply_text("Scanner could not understand the provider response.")
    await message.reply_text("NSFW" if nsfw else "Safe")


@app.on_message(
    filters.command(["antinsfw", f"antinsfw@{Config.BOT_USERNAME}"])
    & ~filters.private
    & admin_filter,
    group=8122,
)
async def nsfw_enable_disable(_, message):
    if len(message.command) != 2:
        return await message.reply_text("Usage: /antinsfw [on/off]")
    if not _configured():
        return await message.reply_text(UNCONFIGURED_TEXT)
    status = message.text.split(None, 1)[1].strip().lower()
    if status in ("on", "yes"):
        await antinsfw_on(message.chat.id)
        await message.reply_text("Anti-NSFW scanning enabled for this chat.")
    elif status in ("off", "no"):
        await antinsfw_off(message.chat.id)
        await message.reply_text("Disabled AntiNSFW System.")
    else:
        await message.reply_text("Unknown option, use /antinsfw on or /antinsfw off")


__PLUGIN__ = "Anti-NSFW"
__HELP__ = """
 **Anti-NSFW**

Scans photos, GIFs and stickers in the group and removes explicit media.

• `/antinsfw on` — enable scanning for this chat
• `/antinsfw off` — disable scanning
• `/nsfwscan` — scan the replied media once
"""
