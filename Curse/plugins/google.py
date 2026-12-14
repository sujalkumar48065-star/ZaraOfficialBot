"""Google / Pinterest / Bing search and image search.

Web search uses ``search-engine-parser`` first (the original integration) and
falls back to DuckDuckGo Lite when Google throttles us.  Image search keeps the
original ``sugoi`` provider and falls back to Pinterest / Bing HTML scraping.
"""

from __future__ import annotations

from traceback import format_exc

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Message
from search_engine_parser.core.engines.google import Search as GoogleSearch
from search_engine_parser.core.exceptions import NoResultsFound, NoResultsOrTrafficError

from Curse import LOGGER, SUPPORT_CHANNEL
from Curse import PREFIX_HANDLER as COMMAND_HANDLER
from Curse.bot_class import app
from Curse.utils.web_search import (
    bing_images,
    bing_search,
    ddg_search,
    pinterest_images,
    sugoi_images,
)

gsearch = GoogleSearch()
SEARCHING_TEXT = "sᴇᴀʀᴄʜɪɴɢ..."


async def _web_results(query: str) -> list[tuple[str, str]]:
    """Google first, DuckDuckGo as a fallback."""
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
        return await m.reply_text("Give me a query to search, e.g. /google python tutorials")
    to_del = await m.reply_text(SEARCHING_TEXT)
    query = split[1]
    try:
        rows = await _web_results(query)
    except Exception as exc:  # noqa: BLE001
        await to_del.delete()
        LOGGER.error("Web search failed: %s", exc)
        LOGGER.error(format_exc())
        return await m.reply_text(
            f"Search failed right now.\nReport it at @{SUPPORT_CHANNEL}"
        )
    await to_del.delete()
    if not rows:
        return await m.reply_text("No result found for that query.")
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(title[:60], url=link)] for title, link in rows
        ]
    )
    await m.reply_text(
        f"Here are the results for **{query.upper()}**",
        reply_markup=keyboard,
        disable_web_page_preview=True,
    )
    return


@app.on_message(filters.command(["pinterest", "img"], COMMAND_HANDLER), group=19092)
async def pinterest(_, message):
    chat_id = message.chat.id
    try:
        query = message.text.split(None, 1)[1]
    except IndexError:
        return await message.reply_text("Give me an image name to search.")

    search_message = await message.reply_text(SEARCHING_TEXT)
    try:
        images = await pinterest_images(query, limit=6)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Pinterest search failed: %s", exc)
        images = await bing_images(query, limit=6)

    if not images:
        return await search_message.edit_text("Couldn't find images for that query.")

    media = [InputMediaPhoto(media=url) for url in images]
    try:
        await search_message.delete()
        await _.send_media_group(
            chat_id=chat_id, media=media, reply_to_message_id=message.id
        )
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Pinterest media group failed: %s", exc)
        await message.reply_text("Couldn't load those images. Try another query.")


async def _send_image_results(_, message: Message, text: str, kind: str):
    search_message = await message.reply_text(SEARCHING_TEXT)
    try:
        images = await sugoi_images(kind, text, limit=7)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("%s image search failed: %s", kind, exc)
        images = []

    if not images:
        return await search_message.edit_text("Couldn't find images for that query.")

    media = [InputMediaPhoto(media=url) for url in images]
    try:
        await search_message.delete()
        await message.reply_media_group(media=media)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Image media group failed: %s", exc)
        await message.reply_text("Couldn't load those images. Try another query.")


@app.on_message(filters.command(["bingimg", "bimg"], COMMAND_HANDLER), group=2424)
async def bingimg_search(client: Client, message: Message):
    try:
        text = message.text.split(None, 1)[1]
    except IndexError:
        return await message.reply_text("Provide me a query to search!")
    await _send_image_results(client, message, text, "bingimg")


@app.on_message(filters.command(["googleimg", "gimg"], COMMAND_HANDLER), group=2525)
async def googleimg_search(client: Client, message: Message):
    try:
        text = message.text.split(None, 1)[1]
    except IndexError:
        return await message.reply_text("Provide me a query to search!")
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
"""
