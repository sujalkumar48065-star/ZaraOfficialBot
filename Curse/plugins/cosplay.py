import httpx
from pyrogram import filters
from pyrogram.types import Message

from Curse import LOGGER
from Curse.bot_class import app

COSPLAY_API = "https://black-bay.vercel.app/cosplay"


@app.on_message(filters.command("cosplay"))
async def cosplay(_, message: Message):
    status = await message.reply("Finding a cosplay photo...")
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(COSPLAY_API)
        response.raise_for_status()
        data = response.json()
        photo_url = data.get("url") if isinstance(data, dict) else None
        if not photo_url or not str(photo_url).startswith("http"):
            return await status.edit_text("Couldn't find a cosplay photo right now.")
        await message.reply_photo(
            photo=photo_url,
            caption="Cosplay photo \u2728",
        )
        await status.delete()
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Cosplay fetch failed: %s", exc)
        await status.edit_text(
            "The cosplay service is unavailable right now. Please try again later."
        )


__PLUGIN__ = "Cosplay"
__HELP__ = """
**Cosplay**

• `/cosplay` — fetch a random cosplay photo

Photos come from a public cosplay gallery.
"""
