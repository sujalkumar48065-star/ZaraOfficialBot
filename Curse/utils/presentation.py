"""Shared cute presentation helpers.

Every media command uses the same design language: a bold title, an optional
Telegram blockquote for details and a small faded footer.  Buttons get an
explicit Bot API colour so navigation stays calm instead of turning every
button green.
"""

from __future__ import annotations

from html import escape

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from Curse.utils.text_style import smallcaps

BRAND = "Zara"
MAX_CAPTION = 1024


def safe(text, limit: int | None = None) -> str:
    """Escape user supplied text for HTML captions/messages."""
    value = escape(str(text or ""), quote=False)
    if limit is not None and len(value) > limit:
        value = value[: max(0, limit - 1)].rstrip() + "…"
    return value


def mention(name: str, user_id: int) -> str:
    return f'<a href="tg://user?id={int(user_id)}">{safe(name, 64)}</a>'


def title(icon: str, text: str) -> str:
    return f"{icon} <b>{safe(text)}</b>" if icon else f"<b>{safe(text)}</b>"


def quote(text: str) -> str:
    return f"<blockquote>{text}</blockquote>"


def media_caption(heading: str, body: str = "", footer: str = "") -> str:
    """Build a caption without exceeding Telegram's 1024 character limit."""
    parts = [heading]
    if body:
        parts.append(quote(body))
    if footer:
        parts.append(f"<i>{safe(footer)}</i>")
    caption = "\n".join(parts)
    if len(caption) <= MAX_CAPTION:
        return caption
    # Trim the quoted body, never the heading/buttons.
    overflow = len(caption) - MAX_CAPTION
    trimmed = body[: max(0, len(body) - overflow - 3)].rstrip() + "…"
    return "\n".join([heading, quote(trimmed)] + ([f"<i>{safe(footer)}</i>"] if footer else []))


REACTION_PHRASES: dict[str, tuple[str, str, str]] = {
    "hug": ("🤗", "wrapped {target} in a warm hug", "sent a warm hug to everyone"),
    "kiss": ("😘", "gave {target} a little kiss", "blew a kiss"),
    "pat": ("🫶", "patted {target} gently", "patted the air softly"),
    "cuddle": ("🥰", "cuddled up with {target}", "cuddled a pillow"),
    "slap": ("😤", "gave {target} a playful slap", "slapped the air"),
    "bonk": ("🔨", "bonked {target} on the head", "bonked themselves"),
    "bite": ("😋", "gave {target} a playful bite", "chomped the air"),
    "poke": ("👉", "poked {target}", "poked the screen"),
    "tickle": ("🤭", "tickled {target}", "tickled themselves"),
    "highfive": ("🙌", "high-fived {target}", "high-fived everyone"),
    "handhold": ("🤝", "held {target}'s hand", "held out a hand"),
    "wave": ("👋", "waved at {target}", "waved hello"),
    "smile": ("😊", "smiled at {target}", "smiled brightly"),
    "happy": ("✨", "shared happiness with {target}", "is feeling happy"),
    "blush": ("😳", "blushed at {target}", "blushed"),
    "dance": ("💃", "danced with {target}", "started dancing"),
    "wink": ("😉", "winked at {target}", "winked"),
    "smug": ("😏", "gave {target} a smug look", "looked smug"),
    "cry": ("😭", "cried on {target}'s shoulder", "started crying"),
    "nom": ("🍡", "shared a snack with {target}", "nommed a snack"),
    "glomp": ("🫂", "glomp-hugged {target}", "jumped into a hug"),
    "awoo": ("🐺", "awoo'd at {target}", "awoo'd"),
    "yeet": ("🚀", "playfully yeeted {target}", "yeeted themselves"),
    "bully": ("😈", "teased {target} playfully", "acted mischievous"),
    "cringe": ("😬", "cringed at {target}", "cringed"),
    "love": ("💖", "sent love to {target}", "sent love to everyone"),
    "crush": ("💘", "has a tiny crush on {target}", "is blushing"),
    "neko": ("🐱", "showed {target} a cute neko", "brought a cute neko"),
    "waifu": ("🌸", "showed {target} a lovely waifu", "brought a lovely waifu"),
    "shinobu": ("🦋", "sent {target} a Shinobu GIF", "sent a Shinobu GIF"),
    "megumin": ("💥", "sent {target} a Megumin GIF", "sent a Megumin GIF"),
    "husbando": ("💙", "showed {target} a lovely husbando", "brought a lovely husbando"),
    "kitsune": ("🦊", "showed {target} a cute kitsune", "brought a cute kitsune"),
    "feed": ("🍙", "fed {target} a little snack", "shared a snack"),
    "sleep": ("😴", "fell asleep next to {target}", "is feeling sleepy"),
    "thumbsup": ("👍", "gave {target} a thumbs up", "gave a thumbs up"),
    "laugh": ("😂", "laughed with {target}", "laughed happily"),
    "pout": ("😤", "pouted at {target}", "pouted"),
    "blowkiss": ("😘", "blew a kiss to {target}", "blew a kiss"),
    "think": ("🤔", "thought about {target}", "is thinking"),
    "spin": ("🌀", "spun around with {target}", "spun around"),
    "wag": ("🐕", "wagged their tail at {target}", "wagged their tail"),
}


def reaction_caption(
    action: str,
    sender_html: str,
    target_html: str | None = None,
) -> str:
    icon, with_target, solo = REACTION_PHRASES.get(
        action, ("✨", "shared a {action} moment with {target}", "shared a cute moment")
    )
    if target_html:
        body = with_target.format(target=target_html)
    else:
        body = solo.format(action=action)
    return f"{icon} {sender_html} {body}"


def button(
    label: str,
    *,
    callback_data: str | None = None,
    url: str | None = None,
    style: str | None = None,
) -> InlineKeyboardButton:
    text = smallcaps(label) if label and not label.isupper() else label
    if callback_data is not None:
        item = InlineKeyboardButton(text, callback_data=callback_data)
    else:
        item = InlineKeyboardButton(text, url=url or "https://t.me/")
    if style:
        item.style = style
    return item


def nav_buttons(
    back_callback: str = "start_back",
    close_callback: str = "close_menu",
) -> list[list[InlineKeyboardButton]]:
    return [
        [
            button("Back", callback_data=back_callback, style="danger"),
            button("Close", callback_data=close_callback, style="danger"),
        ]
    ]


def markup(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(rows)


def error_text(what: str = "that") -> str:
    return (
        f"😿 <b>Couldn't fetch {safe(what)} right now.</b>\n"
        f"{quote('The service is taking a short break. Please try again in a moment.')}"
    )
