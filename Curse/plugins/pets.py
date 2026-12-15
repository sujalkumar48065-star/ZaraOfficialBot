"""Cute, dynamic pet photos (dogs and cats)."""

from __future__ import annotations

from pyrogram import enums, filters
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup

from Curse import LOGGER
from Curse.bot_class import app
from Curse.utils import styled_ui
from Curse.utils.media_engine import choose_media, pet_candidates
from Curse.utils.presentation import button, error_text, media_caption, quote

PET_KINDS = {"dog", "cat", "any"}

PET_ICONS = {"dog": "🐶", "cat": "🐱", "any": "🐾"}
PET_LABELS = {"dog": "doggo", "cat": "kitty", "any": "pet"}


def _keyboard(kind: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                button("Another", callback_data=f"pet:{kind}", style="success"),
                button("Surprise me", callback_data="pet:any", style="primary"),
            ],
            [
                button("Dogs", callback_data="pet:dog", style="primary"),
                button("Cats", callback_data="pet:cat", style="primary"),
            ],
        ]
    )


def _caption(kind: str, item) -> str:
    icon = PET_ICONS.get(kind, "🐾")
    label = PET_LABELS.get(kind, "pet")
    detail = f"{item.title} · a random cute {label}" if item.title else f"a random cute {label}"
    return media_caption(
        f"{icon} Cute pet",
        detail,
        "Tap Another for a different friend",
    )


async def _send_pet(message, kind: str) -> bool:
    if kind not in PET_KINDS:
        kind = "any"
    try:
        await message.reply_chat_action(enums.ChatAction.UPLOAD_PHOTO)
    except Exception:  # noqa: BLE001
        pass
    candidates = await pet_candidates(kind)
    if not candidates:
        await message.reply_text(error_text("a pet photo"))
        return False

    for _ in range(3):
        item = choose_media(candidates, message.chat.id, f"pet:{kind}")
        if not item:
            break
        caption = _caption(kind, item)
        if await styled_ui.send_media(
            message.chat.id,
            item.kind,
            item.url,
            caption,
            _keyboard(kind).inline_keyboard,
            reply_to=message.id,
        ):
            return True
        try:
            await message.reply_photo(
                photo=item.url,
                caption=caption,
                parse_mode="HTML",
                reply_markup=_keyboard(kind),
            )
            return True
        except Exception as exc:  # noqa: BLE001 - try the next photo
            LOGGER.warning("Pet photo failed: %s", exc)

    await message.reply_text(error_text("a pet photo"))
    return False


@app.on_message(filters.command(["pet", "pets"]))
async def pet_command(_, message):
    args = message.command[1:]
    kind = args[0].lower() if args else "any"
    if kind not in PET_KINDS:
        return await message.reply_text(
            "🐾 <b>Pick a pet</b>\n"
            + quote("Usage: /pet dog, /pet cat, or /pet for a surprise")
        )
    await _send_pet(message, kind)


@app.on_callback_query(filters.regex(r"^pet:(dog|cat|any)$"))
async def pet_again(_, query: CallbackQuery):
    kind = query.data.split(":", 1)[1]
    await query.answer("Finding a cute friend ✨")
    sent = await _send_pet(query.message, kind)
    if sent:
        try:
            await query.message.delete()
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass


__PLUGIN__ = "Pets"
__HELP__ = """
**Cute Pets**

• `/pet` — a random surprise pet
• `/pet dog` — a random doggo
• `/pet cat` — a random kitty

Photos are fetched fresh on every request, with a recency deck so you don't
see the same animal twice in a row. Buttons let you switch between dogs,
cats and surprises.
"""
