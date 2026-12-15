"""Keyless text-to-image generation with a retry/restyle UI.

The original provider (``lexica.qewertyy.dev``) is offline.  Zara keeps the
same command names and uses GrexLabs' keyless image API first, with
Pollinations as a fallback.  Prompts are checked against the SFW blocklist
before anything is generated.
"""

from __future__ import annotations

import random
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from uuid import uuid4

import httpx
from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from Curse import LOGGER
from Curse.bot_class import app
from Curse.utils import styled_ui
from Curse.utils.presentation import button, media_caption, quote as blockquote, safe
from Curse.utils.safe_categories import contains_adult_terms

MODEL_STYLES = {
    "meinamix": "anime style",
    "darksushi": "dark anime style",
    "darksushimix": "dark mixed anime style",
    "anylora": "anime illustration",
    "anything": "detailed anime illustration",
    "cetusmix": "vibrant anime art",
    "absolute": "high quality anime art",
    "darkv2": "dark fantasy anime",
    "creative": "creative digital art",
}

MODEL_LABELS = {
    "meinamix": "MeinaMix",
    "darksushi": "Dark Sushi",
    "darksushimix": "Dark Sushi Mix",
    "anylora": "AnyLoRA",
    "anything": "Anything",
    "cetusmix": "Cetus Mix",
    "absolute": "Absolute Reality",
    "darkv2": "Dark v2",
    "creative": "Creative",
}

#: Recent prompt/style pairs so Regenerate and Restyle buttons keep working.
REGEN: dict[str, tuple[str, str]] = {}
REGEN_LIMIT = 400


def _remember(command: str, prompt: str) -> str:
    token = uuid4().hex[:12]
    REGEN[token] = (command, prompt)
    while len(REGEN) > REGEN_LIMIT:
        REGEN.pop(next(iter(REGEN)))
    return token


def _keyboard(token: str):
    rows = [
        [
            button("Regenerate", callback_data=f"zara_regen:{token}", style="success"),
            button("Try another style", callback_data=f"zara_restyle:{token}", style="primary"),
        ]
    ]
    return InlineKeyboardMarkup(rows)


def _caption(command: str, prompt: str) -> str:
    label = MODEL_LABELS.get(command, command)
    return media_caption(
        "🎨 AI artwork",
        f"{safe(prompt, 260)}\nStyle: {label}",
        "Tap Regenerate for a new take",
    )


async def _download(url: str) -> tuple[bytes, str] | None:
    try:
        async with httpx.AsyncClient(timeout=150, follow_redirects=True) as http:
            response = await http.get(url)
        content_type = response.headers.get("content-type", "")
        if (
            response.status_code == 200
            and content_type.startswith("image/")
            and len(response.content) > 1000
        ):
            return response.content, content_type
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Generated image download failed: %s", exc)
    return None


async def _generate(prompt: str, command: str) -> tuple[bytes, str] | None:
    style = MODEL_STYLES.get(command, "digital art")
    full_prompt = f"{prompt}, {style}"

    # GrexLabs is the reliable keyless provider; retry once on a cold start.
    for _ in range(2):
        try:
            async with httpx.AsyncClient(timeout=120) as http:
                response = await http.post(
                    "https://grexlabs.in/api/v1/images/generations",
                    json={
                        "prompt": full_prompt,
                        "n": 1,
                        "size": "768x768",
                        "response_format": "url",
                    },
                )
            if response.status_code == 200:
                data = response.json()
                image_url = (data.get("data") or [{}])[0].get("url")
                if image_url:
                    result = await _download(image_url)
                    if result:
                        return result
            LOGGER.warning("GrexLabs image generation returned HTTP %s", response.status_code)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("GrexLabs image generation failed: %s", exc)

    # Pollinations is an intermittent extra fallback; both its old and new
    # endpoints have been rotated, so try the current one and retry with a
    # fresh seed instead of pretending a 402/503 is an image.
    encoded = quote(full_prompt, safe="")
    for attempt in range(3):
        seed = random.randint(1, 10_000_000)
        for base in ("https://pollinations.ai/p/", "https://image.pollinations.ai/prompt/"):
            url = (
                f"{base}{encoded}?width=768&height=768&model=flux"
                f"&seed={seed + attempt}"
            )
            result = await _download(url)
            if result:
                return result

    return None


def _buffer(content: bytes, content_type: str) -> BytesIO:
    buffer = BytesIO(content)
    buffer.name = "zara_generated.webp" if "webp" in content_type else "zara_generated.jpg"
    return buffer


async def _draw(message, command: str, prompt: str, status=None) -> bool:
    result = await _generate(prompt, command)
    if result is None:
        target = status or message
        try:
            await target.edit(
                "😿 <b>I couldn't draw that.</b>\n"
                + blockquote("The image service is busy right now. Please try again in a moment.")
            )
        except Exception:  # noqa: BLE001
            await message.reply_text("😿 Couldn't draw that right now. Please try again later.")
        return False

    token = _remember(command, prompt)
    content, content_type = result
    caption = _caption(command, prompt)
    keyboard = _keyboard(token)
    suffix = ".webp" if "webp" in content_type else ".jpg"
    sent = None
    try:
        with NamedTemporaryFile(prefix="zara-art-", suffix=suffix, delete=False) as handle:
            handle.write(content)
            temp_path = handle.name
        sent = await styled_ui.send_photo(
            message.chat.id,
            temp_path,
            caption,
            keyboard.inline_keyboard,
            parse_mode="HTML",
            reply_to=message.id,
        )
    except Exception as exc:  # noqa: BLE001 - fall back to Pyrogram
        LOGGER.warning("Styled artwork send failed: %s", exc)
        sent = None
    finally:
        try:
            Path(temp_path).unlink(missing_ok=True)
        except (NameError, OSError):
            pass

    if not sent:
        try:
            await message.reply_photo(
                photo=_buffer(content, content_type),
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Image generation delivery failed: %s", exc)
            await message.reply_text("I couldn't send that image. Please try again later.")
            return False

    if status is not None:
        try:
            await status.delete()
        except Exception:  # noqa: BLE001
            pass
    return True


async def generate_image_handler(client, message, command: str):
    parts = message.text.split(None, 1)
    if len(parts) < 2 or not parts[1].strip():
        return await message.reply("Please provide a prompt to draw.")
    prompt = parts[1].strip()
    if len(prompt) > 400:
        return await message.reply("That prompt is too long. Keep it under 400 characters.")
    if contains_adult_terms(prompt):
        return await message.reply("That prompt isn't allowed here. Please keep it safe for work.")

    status = await message.reply("🎨 Drawing your image…")
    await _draw(message, command, prompt, status)


@app.on_callback_query(filters.regex(r"^zara_(regen|restyle):([0-9a-f]{12})$"))
async def regen_callback(_, query: CallbackQuery):
    action = query.data.split(":", 1)[0].split("_", 1)[1]
    token = query.data.rsplit(":", 1)[1]
    record = REGEN.get(token)
    if not record:
        await query.answer("That drawing expired. Send the command again.", show_alert=True)
        return

    command, prompt = record
    if action == "restyle":
        options = [name for name in MODEL_STYLES if name != command]
        command = random.choice(options)

    await query.answer("Painting a new version 🎨")
    sent = await _draw(query.message, command, prompt)
    if sent:
        try:
            await query.message.delete()
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass


@app.on_message(filters.command("meinamix", prefixes="/"), group=701)
async def meinamix_handler(client, message):
    await generate_image_handler(client, message, "meinamix")


@app.on_message(filters.command("darksushi", prefixes="/"), group=702)
async def darksushi_handler(client, message):
    await generate_image_handler(client, message, "darksushi")


@app.on_message(filters.command("darksushimix", prefixes="/"), group=704)
async def darksushimix_handler(client, message):
    await generate_image_handler(client, message, "darksushimix")


@app.on_message(filters.command("anylora", prefixes="/"), group=705)
async def anylora_handler(client, message):
    await generate_image_handler(client, message, "anylora")


@app.on_message(filters.command("anything", prefixes="/"), group=706)
async def anything_handler(client, message):
    await generate_image_handler(client, message, "anything")


@app.on_message(filters.command("cetusmix", prefixes="/"), group=707)
async def cetusmix_handler(client, message):
    await generate_image_handler(client, message, "cetusmix")


@app.on_message(filters.command("absolute", prefixes="/"), group=708)
async def absolute_handler(client, message):
    await generate_image_handler(client, message, "absolute")


@app.on_message(filters.command("darkv2", prefixes="/"), group=709)
async def darkv2_handler(client, message):
    await generate_image_handler(client, message, "darkv2")


@app.on_message(filters.command("creative", prefixes="/"), group=710)
async def creative_handler(client, message):
    await generate_image_handler(client, message, "creative")


__PLUGIN__ = "AI"
__HELP__ = """
**AI Image Generator**

Reply-less commands — just add a prompt after the command:

• `/meinamix <prompt>` — anime style
• `/darksushi <prompt>` — dark anime style
• `/darksushimix <prompt>` — dark mixed style
• `/anylora <prompt>` — anime illustration
• `/anything <prompt>` — detailed anime illustration
• `/cetusmix <prompt>` — vibrant anime art
• `/absolute <prompt>` — high quality anime art
• `/darkv2 <prompt>` — dark fantasy anime
• `/creative <prompt>` — creative digital art

After a drawing appears you can tap **Regenerate** for a new take or
**Try another style** to keep the same prompt in a different model.

Example: `/meinamix a girl reading under a cherry tree`
"""
