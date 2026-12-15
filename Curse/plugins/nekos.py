"""SFW anime reaction GIFs, wallpapers and stickers.

Sources, in order of preference:

1. Bundled GIFs in ``assets/gifs`` (fast, never rate limited).
2. nekos.best v2 — needs the custom User-Agent it asks for.
3. otakugifs.xyz.

Every category is validated against
:mod:`Curse.utils.safe_categories`, so unknown or adult names never reach a
provider.
"""

from __future__ import annotations

import random
from pathlib import Path

import httpx
from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from Curse.bot_class import app
from Curse.database.toggle_mongo import is_nekomode_on, nekomode_off, nekomode_on
from Curse.extras.https import fetch
from Curse.utils.custom_filters import admin_filter
from Curse.utils.safe_categories import contains_adult_terms, is_allowed_reaction

GIF_DIR = Path(__file__).resolve().parents[2] / "assets" / "gifs"
NEKOS_BEST = "https://nekos.best/api/v2/{category}"
OTAKUGIFS = "https://api.otakugifs.xyz/gif?reaction={category}"
USER_AGENT = "ZaraBot/1.0 (+https://t.me/Meee_Zarabot)"

REACTIONS = [
    "waifu",
    "neko",
    "shinobu",
    "megumin",
    "bully",
    "cuddle",
    "cry",
    "hug",
    "awoo",
    "kiss",
    "pat",
    "smug",
    "bonk",
    "yeet",
    "blush",
    "smile",
    "wave",
    "highfive",
    "handhold",
    "nom",
    "bite",
    "glomp",
    "slap",
    "happy",
    "wink",
    "poke",
    "dance",
    "cringe",
    "tickle",
]

OTAKUGIFS_ALIASES = {
    "waifu": "hug",
    "neko": "hug",
    "shinobu": "pat",
    "megumin": "pat",
    "awoo": "happy",
    "glomp": "cuddle",
    "cringe": "slap",
    "bully": "bonk",
    "yeet": "highfive",
    "handhold": "highfive",
    "cry": "cry",
}


def _local_gif(name: str):
    files = sorted(GIF_DIR.glob(f"{name}-*.gif"))
    return random.choice(files) if files else None


async def _remote_gif(name: str):
    sources = (
        NEKOS_BEST.format(category=name) + "?amount=20",
        OTAKUGIFS.format(category=OTAKUGIFS_ALIASES.get(name, name)),
    )
    for source in sources:
        try:
            response = await fetch.get(source, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            continue
        if isinstance(payload, dict):
            results = payload.get("results")
            if isinstance(results, list) and results:
                # Random pick from the pool so the same GIF is not repeated.
                urls = [
                    row["url"]
                    for row in results
                    if isinstance(row, dict)
                    and row.get("url")
                    and not contains_adult_terms(row.get("url") or "")
                    and not contains_adult_terms(row.get("anime_name") or "")
                ]
                if urls:
                    return random.choice(urls)
            if payload.get("url") and not contains_adult_terms(payload.get("url") or ""):
                return payload["url"]
            data = payload.get("data")
            if isinstance(data, dict) and data.get("url"):
                return data["url"]
    return None


async def _picker(_, message):
    """Shared body for every /reaction command."""
    if not await is_nekomode_on(message.chat.id):
        return await message.reply_text("Fun mode is off here. Enable it with /nekomode on")
    target = (message.command[0] if message.command else "").lower()
    if not is_allowed_reaction(target):
        return await message.reply_text("That category is not available.")

    # Remote first: the provider returns a fresh result on every call.
    # Bundled GIFs are only the fallback when the provider is down.
    url = await _remote_gif(target)
    if url:
        return await message.reply_animation(animation=url)

    local = _local_gif(target)
    if local is not None:
        return await message.reply_animation(animation=str(local))

    return await message.reply_text("Couldn't get a GIF right now. Try again in a moment.")


@app.on_message(filters.command(REACTIONS))
async def nekomode_commands(_, message):
    await _picker(_, message)


@app.on_message(filters.command("wallpaper"))
async def wallpaper(_, message):
    if not await is_nekomode_on(message.chat.id):
        return await message.reply_text("Fun mode is off here. Enable it with /nekomode on")
    photo = None
    for category in ("waifu", "neko"):
        try:
            response = await fetch.get(
                NEKOS_BEST.format(category=category) + "?amount=20",
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
            results = response.json().get("results") or []
            urls = [
                row["url"]
                for row in results
                if isinstance(row, dict)
                and row.get("url")
                and not contains_adult_terms(row.get("url") or "")
            ]
            if urls:
                photo = random.choice(urls)
                break
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            continue
    if not photo:
        return await message.reply_text("Couldn't fetch a wallpaper right now. Try again later.")
    await message.reply_photo(photo=photo)


@app.on_message(filters.command("nekomode") & admin_filter)
async def nekomode_toggle(_, message):
    args = message.command[1:] if len(message.command) > 1 else []
    action = args[0].lower() if args else ""
    if action in {"on", "yes", "enable", "1"}:
        await nekomode_on(message.chat.id)
        return await message.reply_text("Fun GIF mode enabled.")
    if action in {"off", "no", "disable", "0"}:
        await nekomode_off(message.chat.id)
        return await message.reply_text("Fun GIF mode disabled.")
    return await message.reply_text("Usage: /nekomode on — or /nekomode off")


@app.on_callback_query(filters.regex(r"^more_nekos$"))
async def more_nekos_callback(_, query: CallbackQuery):
    await query.answer()
    await query.message.edit_text(
        "**More fun commands**\n\n"
        "• /cuddle — random cuddle GIF\n"
        "• /cry — random crying GIF\n"
        "• /bonk — bonk someone\n"
        "• /smug — smug reaction\n"
        "• /slap — playful slap\n"
        "• /hug — hug someone\n"
        "• /pat — pat someone\n"
        "• /dance — dance GIF\n"
        "• /poke — poke someone\n"
        "• /wink — wink reaction\n"
        "• /bite — playful bite\n"
        "• /handhold — hold hands\n"
        "• /tickle — tickle someone\n"
        "• /highfive — high five\n"
        "• /wallpaper — SFW anime wallpaper",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("Back", callback_data="commands")]]
        ),
    )


__PLUGIN__ = "Nekos"
__buttons__ = [
    [("More", "more_nekos")],
]

__HELP__ = """
**Fun reaction GIFs (SFW only)**

• /nekomode on — enable fun GIFs in this chat
• /nekomode off — disable them
• /wallpaper — random SFW anime wallpaper

• /hug • /kiss • /pat • /cuddle
• /slap • /bonk • /bite • /poke
• /tickle • /highfive • /handhold
• /dance • /wave • /smile • /blush
• /happy • /wink • /smug • /cry
• /waifu • /neko • /shinobu • /megumin
• /awoo • /glomp • /cringe • /yeet • /bully
"""
