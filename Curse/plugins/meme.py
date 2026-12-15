from __future__ import annotations

from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.toggle_mongo import is_meme_on, meme_off, meme_on
from Curse.extras.https import fetch
from Curse.utils import styled_ui
from Curse.utils.custom_filters import admin_filter
from Curse.utils.presentation import button, media_caption, quote, safe
from Curse.utils.safe_categories import contains_adult_terms

subreddit_mapping = {
    "memes": "Animemes",
    "dank": "dankmemes",
    "wmeme": "wholesomememes",
    "pewds": "PewdiepieSubmissions",
    "fbi": "FBI_Memes",
    "shitposting": "shitposting",
    "cursed": "cursedcomments",
}


async def get_random_meme(subreddit):
    meme_url = f"https://meme-api.com/gimme/{subreddit}"
    response = await fetch.get(meme_url)
    if response and response.status_code == 200:
        return response.json()
    return None


def _keyboard(command: str, post_link: str | None):
    rows = [
        [button("Next meme", callback_data=f"meme_next:{command}", style="success")],
    ]
    if post_link and post_link.startswith("http"):
        rows[0].append(button("Open post", url=post_link, style="primary"))
    return InlineKeyboardMarkup(rows)


def _caption(meme_data: dict) -> str:
    title = safe(meme_data.get("title") or "Fresh meme", 220)
    subreddit = safe(meme_data.get("subreddit") or "memes", 40)
    return media_caption("😂 Meme time", f"{title}\n\nr/{subreddit}", "Tap Next meme for more")


async def _send_meme(client, anchor, command: str) -> bool:
    subreddit = subreddit_mapping.get(command)
    if not subreddit:
        await anchor.reply_text("That meme command isn't available.")
        return False

    try:
        meme_data = await get_random_meme(subreddit)
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Meme fetch failed: %s", exc)
        meme_data = None

    if not meme_data:
        await anchor.reply_text("😿 Couldn't fetch a meme right now. Try again later.")
        return False

    title = meme_data.get("title") or ""
    if meme_data.get("nsfw") or contains_adult_terms(title):
        await anchor.reply_text(
            "🛡️ <b>That post was filtered for safety.</b>\n"
            + quote("Try the command again for a different meme.")
        )
        return False

    # Prefer the original image (full quality); previews are smaller copies
    # that exist for images Telegram's crawler might reject.
    candidates: list[str] = []
    for value in [meme_data.get("url"), *(reversed(meme_data.get("preview") or []))]:
        if value and str(value).startswith("http") and value not in candidates:
            candidates.append(value)
    if not candidates:
        await anchor.reply_text("😿 Couldn't fetch a meme right now. Try again later.")
        return False

    caption = _caption(meme_data)
    keyboard = _keyboard(command, meme_data.get("postLink"))

    for media_url in candidates:
        lower = media_url.lower().split("?")[0]
        kind = (
            "video"
            if lower.endswith((".mp4", ".webm"))
            else "animation"
            if lower.endswith(".gif")
            else "photo"
        )
        if await styled_ui.send_media(
            anchor.chat.id,
            kind,
            media_url,
            caption,
            keyboard.inline_keyboard,
            reply_to=anchor.id,
        ):
            return True
        try:
            if kind == "video":
                await anchor.reply_video(
                    video=media_url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            elif kind == "animation":
                await anchor.reply_animation(
                    animation=media_url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            else:
                await anchor.reply_photo(
                    photo=media_url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            return True
        except Exception as exc:  # noqa: BLE001 - some hosts block Telegram
            LOGGER.warning("Meme media failed for %s: %s", media_url[:80], exc)

    post = meme_data.get("postLink")
    if post and str(post).startswith("http"):
        await anchor.reply_text(
            media_caption("😂 Meme time", f"{safe(title, 200)}\n\nOpen the post below."),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                [[button("Open post", url=post, style="primary")]]
            ),
        )
        return True
    await anchor.reply_text("😿 Couldn't load that meme. Try again later.")
    return False


@app.on_message(filters.command(list(subreddit_mapping.keys())))
async def mimi(client, message):
    chat_id = message.chat.id
    if not await is_meme_on(chat_id):
        return await message.reply_text(
            "🙈 <b>Meme mode is off here.</b>\n"
            + quote("An admin can enable it with /mememode on")
        )

    command = message.command[0].lower()
    await _send_meme(client, message, command)


@app.on_callback_query(filters.regex(r"^meme_next:(.+)$"))
async def meme_next(client, query: CallbackQuery):
    command = query.data.split(":", 1)[1].lower()
    await query.answer("Fetching a fresh meme ✨")
    if not await is_meme_on(query.message.chat.id):
        await query.answer("Meme mode is off here.", show_alert=True)
        return
    sent = await _send_meme(client, query.message, command)
    if sent:
        try:
            await query.message.delete()
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass


@app.on_message(filters.command(["mememode"]) & admin_filter)
async def toggle_functionality(client, message):
    chat_id = message.chat.id
    if len(message.command) < 2:
        await client.send_message(chat_id, "Usage: /mememode [on|off]")
        return

    option = message.command[1].lower()
    functionality_enabled = await is_meme_on(chat_id)

    if option == "on":
        if functionality_enabled:
            await client.send_message(chat_id, "✨ Meme mode is already enabled.")
        else:
            await meme_on(chat_id)
            await client.send_message(chat_id, "✨ Meme mode enabled. Try /memes or /dank!")
    elif option == "off":
        if not functionality_enabled:
            await client.send_message(chat_id, "🌙 Meme mode is already disabled.")
        else:
            await meme_off(chat_id)
            await client.send_message(chat_id, "🌙 Meme mode disabled.")
    else:
        await client.send_message(chat_id, "Invalid option. Use either 'on' or 'off'.")


__PLUGIN__ = "Memes"
__HELP__ = """
**Memes**

• `/memes`, `/dank`, `/wmeme`, `/pewds`, `/fbi`, `/shitposting`, `/cursed`
  — fetch a random meme from that community

• `/mememode on|off` — allow or block meme commands in this chat (admins)

NSFW and adult-titled posts are filtered automatically. Use the **Next meme**
button to browse without retyping the command.
"""
