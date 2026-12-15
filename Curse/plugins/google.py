"""Google / Pinterest / Bing search and image search.

Web search uses ``search-engine-parser`` first (the original integration) and
falls back to Bing / DuckDuckGo Lite.  Image search keeps the original
``sugoi`` provider and falls back to Pinterest / Bing HTML scraping.

Image URLs are probed before a media group is sent: Telegram rejects an
entire album when one URL is dead, so broken candidates are dropped and the
rest are delivered one by one if needed.
"""

from __future__ import annotations

import asyncio

from pyrogram import Client, filters
from pyrogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)
from search_engine_parser.core.engines.google import Search as GoogleSearch
from search_engine_parser.core.exceptions import NoResultsFound, NoResultsOrTrafficError

from Curse import LOGGER, SUPPORT_CHANNEL
from Curse import PREFIX_HANDLER as COMMAND_HANDLER
from Curse.bot_class import app
from Curse.utils.media_engine import image_search_url, probe_media, search_url
from Curse.utils.presentation import button, media_caption, quote, safe
from Curse.utils.web_search import (
    bing_images,
    bing_search,
    ddg_search,
    pinterest_images,
    sugoi_images,
)

gsearch = GoogleSearch()
SEARCHING_TEXT = "🔎 Searching…"


async def _web_results(query: str) -> list[tuple[str, str]]:
    """Google first, Bing and DuckDuckGo as fallbacks."""
    try:
        result = await gsearch.async_search(query)
        rows = [
            (item.get("titles") or item.get("title") or "", item.get("links") or item.get("link") or "")
            for item in result
        ]
        rows = [(title, link) for title, link in rows if title and link]
        if rows:
            return rows[:5]
    except (NoResultsFound, NoResultsOrTrafficError):
        pass
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Google search failed for %r: %s", query, exc)
    try:
        rows = await bing_search(query, limit=5)
        if rows:
            return rows
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Bing search failed for %r: %s", query, exc)
    return await ddg_search(query, limit=5)


@app.on_message(filters.command(["google", "googlu"], COMMAND_HANDLER), group=101012)
async def g_search(c: app, m: Message):
    split = m.text.split(None, 1)
    if len(split) == 1:
        return await m.reply_text(
            "🔎 <b>Give me something to search.</b>\n"
            + quote("Example: /google python tutorials")
        )
    to_del = await m.reply_text(SEARCHING_TEXT)
    query = split[1].strip()
    try:
        rows = await _web_results(query)
    except Exception as exc:  # noqa: BLE001
        await to_del.delete()
        LOGGER.error("Web search failed: %s", exc)
        return await m.reply_text(
            "😿 <b>Search failed right now.</b>\n"
            + quote(f"Please try again, or report it at @{SUPPORT_CHANNEL}")
        )
    await to_del.delete()

    if not rows:
        return await m.reply_text(
            "🫧 <b>No results found.</b>\n" + quote(f"Nothing matched “{query}”.")
        )

    keyboard_rows = [
        [InlineKeyboardButton(safe(title, 60) or url, url=url)] for title, url in rows
    ]
    keyboard_rows.append(
        [
            button("Google", url=search_url(query), style="primary"),
            button("Images", url=image_search_url(query), style="success"),
        ]
    )
    text = media_caption("✨ Web results", safe(query, 300))
    await m.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard_rows),
        disable_web_page_preview=True,
    )


async def _valid_images(urls: list[str], need: int = 6) -> list[str]:
    """Drop URLs that clearly return HTML/404 before asking Telegram to fetch."""
    if not urls:
        return []
    urls = urls[: max(need, 8)]
    verdicts = await asyncio.gather(*(probe_media(url) for url in urls))
    valid = [url for url, verdict in zip(urls, verdicts) if verdict is not False]
    return valid[:need]


async def _send_images(client, message: Message, urls: list[str], query: str) -> bool:
    valid = await _valid_images(urls)
    if not valid:
        await message.reply_text("😿 Couldn't find usable images for that query.")
        return False

    caption = media_caption("🖼️ Image results", safe(query, 300))
    media = [
        InputMediaPhoto(
            media=url,
            caption=caption if index == 0 else None,
            parse_mode="HTML" if index == 0 else None,
        )
        for index, url in enumerate(valid)
    ]
    try:
        await client.send_media_group(
            chat_id=message.chat.id, media=media, reply_to_message_id=message.id
        )
        return True
    except Exception as exc:  # noqa: BLE001 - one bad URL kills the whole album
        LOGGER.warning("Image media group failed, retrying individually: %s", exc)

    sent = 0
    for index, url in enumerate(valid[:4]):
        try:
            await client.send_photo(
                chat_id=message.chat.id,
                photo=url,
                caption=caption if index == 0 else None,
                parse_mode="HTML" if index == 0 else None,
                reply_to_message_id=message.id,
            )
            sent += 1
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Image fallback failed: %s", exc)
    if not sent:
        await message.reply_text("😿 Couldn't load those images. Try another query.")
    return bool(sent)


@app.on_message(filters.command(["pinterest", "img"], COMMAND_HANDLER), group=19092)
async def pinterest(_, message):
    try:
        query = message.text.split(None, 1)[1].strip()
    except IndexError:
        return await message.reply_text("🖼️ Give me an image name to search.")

    search_message = await message.reply_text(SEARCHING_TEXT)
    try:
        images = await pinterest_images(query, limit=8)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Pinterest search failed: %s", exc)
        images = []
    if not images:
        try:
            images = await bing_images(query, limit=8)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Bing image fallback failed: %s", exc)
            images = []

    if not images:
        return await search_message.edit_text("😿 Couldn't find images for that query.")

    await search_message.delete()
    await _send_images(_, message, images, query)


async def _send_image_results(_, message: Message, text: str, kind: str):
    search_message = await message.reply_text(SEARCHING_TEXT)
    try:
        images = await sugoi_images(kind, text, limit=8)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("%s image search failed: %s", kind, exc)
        images = []

    if not images:
        return await search_message.edit_text("😿 Couldn't find images for that query.")

    await search_message.delete()
    await _send_images(_, message, images, text)


@app.on_message(filters.command(["bingimg", "bimg"], COMMAND_HANDLER), group=2424)
async def bingimg_search(client: Client, message: Message):
    try:
        text = message.text.split(None, 1)[1].strip()
    except IndexError:
        return await message.reply_text("🖼️ Provide me a query to search!")
    await _send_image_results(client, message, text, "bingimg")


@app.on_message(filters.command(["googleimg", "gimg"], COMMAND_HANDLER), group=2525)
async def googleimg_search(client: Client, message: Message):
    try:
        text = message.text.split(None, 1)[1].strip()
    except IndexError:
        return await message.reply_text("🖼️ Provide me a query to search!")
    await _send_image_results(client, message, text, "googleimg")


# ===================================================================================== #
__PLUGIN__ = "Google"


__alt_name__ = [
    "google",
]

__HELP__ = """
**Search**

**Available commands:**
 /google `<query>` : Search the web for the given query.
 /img (/pinterest) `<query>` : Retrieve images from a Pinterest search.
 /googleimg <search query>: Retrieve images from a Google image search.
 /bingimg <search query>: Retrieve images from a Bing image search.

**Example:**
`/google Python tutorials`: returns the top 5 results.

Results are shown as tappable buttons, with quick links to Google and Safe
image search. Image albums skip broken URLs automatically.
"""
