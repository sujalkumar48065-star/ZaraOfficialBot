"""Bot-API helpers for coloured inline keyboards.

Pyrogram 2.x speaks MTProto and cannot send the newer Bot API ``style`` field,
so menu screens that need colours are sent through the plain HTTPS Bot API.
Everything else keeps using Pyrogram.
"""

from __future__ import annotations

import json

import httpx

from Curse import LOGGER
from Curse.utils.text_style import stylish
from Curse.vars import Config

API_ROOT = "https://api.telegram.org/bot{token}/{method}"
STYLES = ("primary", "success", "danger")
MEDIA_FIELDS = {"photo": "sendPhoto", "animation": "sendAnimation", "video": "sendVideo"}


def _style_for(button) -> str:
    """Use an explicit per-button style, then fall back to semantic colours."""
    explicit = getattr(button, "style", None)
    if explicit in STYLES:
        return explicit
    label = (button.text or "").strip().lower()
    data = (button.callback_data or "").lower()
    if any(word in label for word in ("back", "close", "cancel", "delete", "stop")) or any(
        word in data for word in ("close", "back", "cancel", "delete")
    ):
        return "danger"
    if any(word in label for word in ("next", "prev", "more", "page")) or any(
        word in data for word in ("next", "prev", "more", "page")
    ):
        return "primary"
    return "success"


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


async def _call(method: str, timeout: float = 25, **payload):
    token = Config.BOT_TOKEN
    if not token:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(API_ROOT.format(token=token, method=method), json=payload)
            data = response.json()
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Styled %s failed: %s", method, exc)
        return None
    if not data.get("ok"):
        LOGGER.warning("Styled %s rejected: %s", method, data.get("description"))
        return None
    return data.get("result")


def _rows_payload(rows) -> dict:
    return {"inline_keyboard": rows_to_json(rows)}


async def _call_file(method: str, field: str, path: str, payload: dict, timeout: float = 90):
    token = Config.BOT_TOKEN
    if not token:
        return None
    data = {key: value if isinstance(value, (str, dict)) else str(value) for key, value in payload.items()}
    data.pop(field, None)
    data["reply_markup"] = json.dumps(payload["reply_markup"])
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            with open(path, "rb") as handle:
                files = {field: (path.rsplit("/", 1)[-1] or "media", handle)}
                response = await client.post(
                    API_ROOT.format(token=token, method=method), data=data, files=files
                )
            result = response.json()
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Styled %s failed: %s", method, exc)
        return None
    if not result.get("ok"):
        LOGGER.warning("Styled %s rejected: %s", method, result.get("description"))
        return None
    return result.get("result")


async def send_media(
    chat_id: int,
    kind: str,
    media: str,
    caption: str,
    rows,
    parse_mode: str | None = "HTML",
    reply_to: int | None = None,
    timeout: float = 90,
):
    """Send a photo/GIF/video by URL or local path with coloured buttons."""
    method = MEDIA_FIELDS.get((kind or "photo").lower())
    if not method or not media:
        return None
    field = "photo" if method == "sendPhoto" else "animation" if method == "sendAnimation" else "video"
    payload = {
        "chat_id": chat_id,
        field: media,
        "caption": stylish(caption),
        "reply_markup": _rows_payload(rows),
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_to:
        payload["reply_to_message_id"] = reply_to
        payload["allow_sending_without_reply"] = True

    if str(media).startswith(("http://", "https://")):
        return await _call(method, timeout=timeout, **payload)
    return await _call_file(method, field, str(media), payload, timeout=timeout)


async def edit_media(
    chat_id: int,
    message_id: int,
    kind: str,
    media: str,
    caption: str,
    rows,
    parse_mode: str | None = "HTML",
):
    """Replace a photo/GIF/video and keep coloured buttons."""
    method = MEDIA_FIELDS.get((kind or "photo").lower())
    if not method or not media:
        return None
    item = {"type": "photo" if method == "sendPhoto" else "animation" if method == "sendAnimation" else "video", "media": media}
    if caption:
        item["caption"] = stylish(caption)
        if parse_mode:
            item["parse_mode"] = parse_mode
    return await _call(
        "editMessageMedia",
        chat_id=chat_id,
        message_id=message_id,
        media=item,
        reply_markup=_rows_payload(rows),
        timeout=90,
    )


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


async def send_text(chat_id: int, text: str, rows, parse_mode: str | None = "HTML"):
    return await _call(
        "sendMessage",
        chat_id=chat_id,
        text=text,
        parse_mode=parse_mode,
        disable_web_page_preview=True,
        reply_markup={"inline_keyboard": rows_to_json(rows)},
    )


async def send_video(chat_id: int, video: str, caption: str, rows, parse_mode: str | None = None, reply_to: int | None = None):
    payload = {
        "chat_id": chat_id,
        "video": video,
        "caption": stylish(caption),
        "supports_streaming": True,
        "reply_markup": {"inline_keyboard": rows_to_json(rows)},
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_to:
        payload["reply_to_message_id"] = reply_to
        payload["allow_sending_without_reply"] = True
    return await _call("sendVideo", **payload)


async def send_photo(chat_id: int, photo_path: str, caption: str, rows, parse_mode: str | None = None, reply_to: int | None = None):
    token = Config.BOT_TOKEN
    if not token:
        return None
    data = {
        "chat_id": str(chat_id),
        "caption": stylish(caption),
        "reply_markup": json.dumps({"inline_keyboard": rows_to_json(rows)}),
    }
    if parse_mode:
        data["parse_mode"] = parse_mode
    if reply_to:
        data["reply_to_message_id"] = str(reply_to)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            with open(photo_path, "rb") as handle:
                files = {"photo": (photo_path.rsplit("/", 1)[-1], handle, "image/jpeg")}
                response = await client.post(
                    API_ROOT.format(token=token, method="sendPhoto"), data=data, files=files
                )
            payload = response.json()
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Styled sendPhoto failed: %s", exc)
        return None
    if not payload.get("ok"):
        LOGGER.warning("Styled sendPhoto rejected: %s", payload.get("description"))
        return None
    return payload.get("result")
