"""Dynamic cosplay photos with a clean presentation."""

from __future__ import annotations

from pyrogram import enums, filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from Curse import LOGGER
from Curse.bot_class import app
from Curse.utils import styled_ui
from Curse.utils.media_engine import choose_media, cosplay_candidates
from Curse.utils.presentation import button, error_text, media_caption


def _keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                button("Another", callback_data="cosplay_next", style="success"),
                button("Close", callback_data="close_menu", style="danger"),
            ]
        ]
    )


def _caption() -> str:
    return media_caption(
        "🌸 Cosplay spotlight",
        "A fresh cosplay photo, picked just for you",
        "Tap Another for a different one",
    )


async def _send_cosplay(message) -> bool:
    try:
        await message.reply_chat_action(enums.ChatAction.UPLOAD_PHOTO)
    except Exception:  # noqa: BLE001
        pass
    candidates = await cosplay_candidates(6)
    if not candidates:
        await message.reply_text(error_text("a cosplay photo"))
        return False

    for _ in range(3):
        item = choose_media(candidates, message.chat.id, "cosplay")
        if not item:
            break
        caption = _caption()
        if await styled_ui.send_media(
            message.chat.id,
            item.kind,
            item.url,
            caption,
            _keyboard().inline_keyboard,
            reply_to=message.id,
        ):
            return True
        try:
            await message.reply_photo(
                photo=item.url,
                caption=caption,
                parse_mode="HTML",
                reply_markup=_keyboard(),
            )
            return True
        except Exception as exc:  # noqa: BLE001 - try the next photo
            LOGGER.warning("Cosplay photo failed: %s", exc)

    await message.reply_text(error_text("a cosplay photo"))
    return False


@app.on_message(filters.command("cosplay"))
async def cosplay(_, message):
    await _send_cosplay(message)


@app.on_callback_query(filters.regex(r"^cosplay_next$"))
async def cosplay_next(_, query: CallbackQuery):
    await query.answer("Finding another cosplay ✨")
    sent = await _send_cosplay(query.message)
    if sent:
        try:
            await query.message.delete()
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass


__PLUGIN__ = "Cosplay"
__HELP__ = """
**Cosplay**

• `/cosplay` — fetch a fresh cosplay photo

Photos come from a public SFW cosplay gallery. Every request returns a new
photo and recent results are remembered so you don't see duplicates in a row.
Use the Another button to keep browsing.
"""
