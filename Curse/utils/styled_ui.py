"""Bot-API helpers for coloured inline keyboards.

Pyrogram 2.x speaks MTProto and cannot send the newer Bot API ``style`` field,
so menu screens that need colours are sent through the plain HTTPS Bot API.
Everything else keeps using Pyrogram.
"""

from __future__ import annotations

import hashlib

import httpx

from Curse import LOGGER
from Curse.vars import Config

API_ROOT = "https://api.telegram.org/bot{token}/{method}"
STYLES = ("primary", "success", "danger")


def _style_for(button) -> str:
    key = (button.callback_data or button.url or button.text or "").encode()
    return STYLES[hashlib.md5(key).digest()[0] % len(STYLES)]


def rows_to_json(rows) -> list[list[dict]]:
    payload: list[list[dict]] = []
    for row in rows:
        out_row = []
        for button in row:
            item = {"text": button.text}
            if getattr(button, "callback_data", None):
                item["callback_data"] = button.callback_data
            elif getattr(button, "url", None):
                item["url"] = button.url
            else:
                continue
            item["style"] = _style_for(button)
            out_row.append(item)
        if out_row:
            payload.append(out_row)
    return payload


async def _call(method: str, **payload):
    token = Config.BOT_TOKEN
    if not token:
        return None
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.post(API_ROOT.format(token=token, method=method), json=payload)
            data = response.json()
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Styled %s failed: %s", method, exc)
        return None
    if not data.get("ok"):
        LOGGER.warning("Styled %s rejected: %s", method, data.get("description"))
        return None
    return data.get("result")


async def edit_caption(chat_id: int, message_id: int, caption: str, rows, parse_mode: str | None = "HTML"):
    return await _call(
        "editMessageCaption",
        chat_id=chat_id,
        message_id=message_id,
        caption=caption,
        parse_mode=parse_mode,
        reply_markup={"inline_keyboard": rows_to_json(rows)},
    )


async def edit_text(chat_id: int, message_id: int, text: str, rows, parse_mode: str | None = "HTML"):
    return await _call(
        "editMessageText",
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        parse_mode=parse_mode,
        disable_web_page_preview=True,
        reply_markup={"inline_keyboard": rows_to_json(rows)},
    )
