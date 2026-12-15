"""Make every outgoing message use the cute small-caps styling.

Commands (`/cmd`), mentions (`@user`), links and HTML tags are preserved by
:func:`Curse.utils.text_style.stylish`; everything else is converted.
Installed once at import time by monkey-patching the few Pyrogram send/edit
methods that carry text.
"""

from __future__ import annotations

from functools import wraps

from pyrogram import Client
from pyrogram.types import Message

from Curse.utils.text_style import stylish

_TRUTHY = (str,)


def _apply(value):
    return stylish(value) if isinstance(value, _TRUTHY) and value.strip() else value


def _patch(cls, name, field, position=None):
    original = getattr(cls, name, None)
    if original is None or getattr(original, "_zara_styled", False):
        return

    @wraps(original)
    async def wrapper(self, *args, **kwargs):
        # ``_zara_raw`` lets deliberate text (for example the font preview)
        # bypass the global small-caps conversion while keeping the same call.
        if kwargs.pop("_zara_raw", False):
            return await original(self, *args, **kwargs)
        if field in kwargs:
            kwargs[field] = _apply(kwargs[field])
        elif position is not None and len(args) > position:
            args = list(args)
            args[position] = _apply(args[position])
            args = tuple(args)
        return await original(self, *args, **kwargs)

    wrapper._zara_styled = True
    setattr(cls, name, wrapper)


def install() -> None:
    # Client level
    _patch(Client, "send_message", "text", 1)
    _patch(Client, "edit_message_text", "text", 2)
    for name in ("send_photo", "send_video", "send_animation", "send_document", "send_audio"):
        _patch(Client, name, "caption")
    _patch(Client, "edit_message_caption", "caption")

    # Message level
    _patch(Message, "reply", "text", 0)
    _patch(Message, "reply_text", "text", 0)
    _patch(Message, "edit_text", "text", 0)
    _patch(Message, "edit_caption", "caption", 0)
    for name in ("reply_photo", "reply_video", "reply_animation", "reply_document"):
        _patch(Message, name, "caption")
