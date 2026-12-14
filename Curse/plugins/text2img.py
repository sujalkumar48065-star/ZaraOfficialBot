"""Keyless text-to-image generation.

The original provider (``lexica.qewertyy.dev``) is offline.  Zara keeps the
same command names and uses GrexLabs' keyless image API first, with
Pollinations as a fallback.  Prompts are checked against the SFW blocklist
before anything is generated.
"""

from __future__ import annotations

import random
from io import BytesIO
from urllib.parse import quote

import httpx
from pyrogram import filters

from Curse import LOGGER
from Curse.bot_class import app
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


async def generate_image_handler(client, message, command: str):
    parts = message.text.split(None, 1)
    if len(parts) < 2 or not parts[1].strip():
        return await message.reply("Please provide a prompt to draw.")
    prompt = parts[1].strip()
    if len(prompt) > 400:
        return await message.reply("That prompt is too long. Keep it under 400 characters.")
    if contains_adult_terms(prompt):
        return await message.reply("That prompt isn't allowed here. Please keep it safe for work.")

    style = MODEL_STYLES.get(command, "digital art")
    full_prompt = f"{prompt}, {style}"
    status = await message.reply("Drawing your image...")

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

    result = None
    try:
        async with httpx.AsyncClient(timeout=180) as http:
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
        if result is None:
            LOGGER.warning("GrexLabs image generation returned HTTP %s", response.status_code)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("GrexLabs image generation failed: %s", exc)

    if result is None:
        fallback_url = (
            "https://image.pollinations.ai/prompt/"
            + quote(full_prompt, safe="")
            + "?width=768&height=768&nologo=true&model=flux&seed="
            + str(random.randint(1, 10_000_000))
        )
        result = await _download(fallback_url)

    if result is None:
        return await status.edit("The image service is busy right now. Please try again.")

    content, content_type = result
    buffer = BytesIO(content)
    buffer.name = "zara_generated.webp" if "webp" in content_type else "zara_generated.jpg"
    try:
        await message.reply_photo(
            photo=buffer,
            caption=f"**{command}** \u00b7 {prompt[:200]}",
        )
        await status.delete()
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Image generation failed: %s", exc)
        await status.edit("I couldn't draw that image. Please try again later.")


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

Example: `/meinamix a girl reading under a cherry tree`
"""
