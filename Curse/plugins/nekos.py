"""Dynamic SFW anime GIFs, wallpapers and reaction commands.

All providers are asked for *many* candidates and one is picked with
:func:`Curse.utils.media_engine.choose_media`, so the same GIF or wallpaper is
not repeated until the pool cycles.  Bundled GIFs in ``assets/gifs`` are mixed
into the deck as a reliable fallback.
"""

from __future__ import annotations

import random

from pyrogram import enums, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
)

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.toggle_mongo import is_nekomode_on, nekomode_off, nekomode_on
from Curse.utils import styled_ui
from Curse.utils.custom_filters import admin_filter
from Curse.utils.media_engine import (
    WALLPAPER_STYLES,
    choose_media,
    local_gif_candidates,
    reaction_candidates,
    usable_media,
    wallpaper_candidates,
)
from Curse.utils.presentation import (
    button,
    error_text,
    media_caption,
    nav_buttons,
    quote,
    reaction_caption,
    safe,
)
from Curse.utils.safe_categories import is_allowed_reaction
from Curse.utils.text_style import stylish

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
    "love",
    "crush",
    "husbando",
    "kitsune",
    "feed",
    "sleep",
    "thumbsup",
    "laugh",
    "pout",
    "blowkiss",
    "think",
    "spin",
    "wag",
]

WALLPAPER_LABELS = {
    "any": "Mixed",
    "cute": "Cute & kawaii",
    "aesthetic": "Aesthetic",
    "scenery": "Scenery",
    "boy": "Cute boys",
    "couple": "Wholesome couples",
    "dark": "Dark & moody",
}


def _actor_html(user) -> str:
    if not user:
        return "Someone"
    return f'<a href="tg://user?id={user.id}">{safe(user.first_name, 48)}</a>'


def _target_html(message) -> str | None:
    replied = getattr(message, "reply_to_message", None)
    user = getattr(replied, "from_user", None) if replied else None
    if not user or not user.first_name:
        return None
    sender = getattr(message, "from_user", None)
    if sender and sender.id == user.id:
        return None
    return f'<a href="tg://user?id={user.id}">{safe(user.first_name, 48)}</a>'


async def _fun_on(message) -> bool:
    return await is_nekomode_on(message.chat.id)


async def _send_reaction(message, category: str, actor, target: str | None = None) -> bool:
    """Send one reaction GIF, retrying other candidates if Telegram rejects one."""
    try:
        await message.reply_chat_action(enums.ChatAction.UPLOAD_VIDEO)
    except Exception:  # noqa: BLE001
        pass
    candidates = list(await reaction_candidates(category))
    candidates.extend(local_gif_candidates(category))
    if not candidates:
        await message.reply_text(error_text("a GIF"))
        return False

    keyboard = InlineKeyboardMarkup(
        [
            [
                button(
                    f"Another {category}",
                    callback_data=f"react:{category}",
                    style="success",
                ),
                button("Fun menu", callback_data="more_nekos", style="primary"),
            ]
        ]
    )
    caption = reaction_caption(category, _actor_html(actor), target)

    seen: set[str] = set()
    for _ in range(4):
        item = choose_media(candidates, message.chat.id, f"react:{category}")
        if not item or item.url in seen:
            break
        seen.add(item.url)
        sent = await styled_ui.send_media(
            message.chat.id,
            item.kind,
            item.url,
            caption,
            keyboard.inline_keyboard,
            reply_to=message.id,
        )
        if sent:
            return True
        try:
            if item.kind == "photo":
                await message.reply_photo(
                    photo=item.url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            elif item.kind == "video":
                await message.reply_video(
                    video=item.url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            else:
                await message.reply_animation(
                    animation=item.url,
                    caption=caption,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            return True
        except Exception as exc:  # noqa: BLE001 - try the next candidate
            LOGGER.warning("Reaction %s candidate failed: %s", category, exc)

    await message.reply_text(error_text("a GIF"))
    return False


@app.on_message(filters.command(REACTIONS))
async def nekomode_commands(_, message):
    if not await _fun_on(message):
        return await message.reply_text(
            "🙈 <b>Fun mode is off here.</b>\n"
            + quote("An admin can turn it on with /nekomode on")
        )
    category = (message.command[0] if message.command else "").lower()
    if not is_allowed_reaction(category):
        return await message.reply_text("That category isn't available.")
    await _send_reaction(message, category, message.from_user, _target_html(message))


@app.on_callback_query(filters.regex(r"^react:(.+)$"))
async def react_again(_, query: CallbackQuery):
    category = (query.data.split(":", 1)[1] or "").lower()
    await query.answer("Here's another one ✨")
    if not is_allowed_reaction(category):
        return
    if not await _fun_on(query.message):
        return
    sent = await _send_reaction(query.message, category, query.from_user)
    if sent:
        try:
            await query.message.delete()
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass


@app.on_message(filters.command(["gif", "animegif"]))
async def gif_command(_, message):
    if not await _fun_on(message):
        return await message.reply_text(
            "🙈 <b>Fun mode is off here.</b>\n"
            + quote("An admin can turn it on with /nekomode on")
        )
    args = message.command[1:]
    if args:
        category = args[0].lower()
        if not is_allowed_reaction(category):
            return await message.reply_text(
                "😅 <b>That category isn't available.</b>\n"
                + quote("Try: /gif hug, /gif dance, /gif neko or /gif waifu")
            )
    else:
        category = random.choice(REACTIONS)
    await _send_reaction(message, category, message.from_user, _target_html(message))


def _wallpaper_keyboard(style: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                button("Another", callback_data=f"wall_next:{style}", style="success"),
                button("Random style", callback_data="wall_next:any", style="primary"),
            ],
            [button("Close", callback_data="close_menu", style="danger")],
        ]
    )


async def _pick_wallpaper(style: str, chat_id):
    candidates = await wallpaper_candidates(style)
    if not candidates:
        return None
    candidates = await usable_media(candidates, need=5)
    if not candidates:
        return None
    return choose_media(candidates, chat_id, f"wall:{style}")


def _wallpaper_caption(style: str) -> str:
    label = WALLPAPER_LABELS.get(style, style.title())
    return media_caption(
        "🖼️ Anime wallpaper",
        f"{label} collection · a new one every request",
        "Tap Another for a fresh wallpaper",
    )


async def _send_wallpaper(message, style: str, actor) -> bool:
    if style not in WALLPAPER_LABELS:
        style = "any"

    try:
        await message.reply_chat_action(enums.ChatAction.UPLOAD_PHOTO)
    except Exception:  # noqa: BLE001
        pass
    caption = _wallpaper_caption(style)
    keyboard = _wallpaper_keyboard(style)

    for _ in range(3):
        item = await _pick_wallpaper(style, message.chat.id)
        if not item:
            break
        if await styled_ui.send_media(
            message.chat.id,
            "photo",
            item.url,
            caption,
            keyboard.inline_keyboard,
            reply_to=message.id,
        ):
            return True
        try:
            await message.reply_photo(
                photo=item.url,
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            return True
        except Exception as exc:  # noqa: BLE001 - try the next candidate
            LOGGER.warning("Wallpaper candidate failed: %s", exc)

    await message.reply_text(error_text("a wallpaper"))
    return False


@app.on_message(filters.command("wallpaper"))
async def wallpaper(_, message):
    if not await _fun_on(message):
        return await message.reply_text(
            "🙈 <b>Fun mode is off here.</b>\n"
            + quote("An admin can turn it on with /nekomode on")
        )
    args = message.command[1:]
    style = args[0].lower() if args else "any"
    if style not in WALLPAPER_LABELS:
        names = ", ".join(sorted(WALLPAPER_LABELS))
        return await message.reply_text(
            "🎨 <b>Pick a wallpaper style</b>\n"
            + quote(names)
            + "\n\nExample: <code>/wallpaper cute</code>"
        )
    await _send_wallpaper(message, style, message.from_user)


@app.on_callback_query(filters.regex(r"^wall_next:(.+)$"))
async def wall_next(_, query: CallbackQuery):
    style = (query.data.split(":", 1)[1] or "any").lower()
    if style not in WALLPAPER_LABELS:
        style = "any"

    item = await _pick_wallpaper(style, query.message.chat.id)
    if not item:
        await query.answer("Couldn't find a wallpaper right now 😿", show_alert=True)
        return

    caption = _wallpaper_caption(style)
    keyboard = _wallpaper_keyboard(style)
    if await styled_ui.edit_media(
        query.message.chat.id,
        query.message.id,
        "photo",
        item.url,
        caption,
        keyboard.inline_keyboard,
    ):
        await query.answer("Fresh wallpaper ✨")
        return
    try:
        await query.message.edit_media(
            media=InputMediaPhoto(media=item.url, caption=caption, parse_mode="HTML"),
            reply_markup=keyboard,
        )
        await query.answer("Fresh wallpaper ✨")
    except Exception as exc:  # noqa: BLE001 - fall back to a new message
        LOGGER.warning("Wallpaper edit failed: %s", exc)
        if await _send_wallpaper(query.message, style, query.from_user):
            try:
                await query.message.delete()
            except Exception:  # noqa: BLE001
                pass
        await query.answer()


@app.on_message(filters.command("nekomode") & admin_filter)
async def nekomode_toggle(_, message):
    args = message.command[1:] if len(message.command) > 1 else []
    action = args[0].lower() if args else ""
    if action in {"on", "yes", "enable", "1"}:
        await nekomode_on(message.chat.id)
        return await message.reply_text(
            "✨ <b>Fun mode is on!</b>\n" + quote("Try /hug, /dance, /gif or /wallpaper")
        )
    if action in {"off", "no", "disable", "0"}:
        await nekomode_off(message.chat.id)
        return await message.reply_text(
            "🌙 <b>Fun mode is off.</b>\n" + quote("Reaction and wallpaper commands are paused here.")
        )
    current = await is_nekomode_on(message.chat.id)
    state = "on" if current else "off"
    return await message.reply_text(
        f"🎀 <b>Fun mode is {state}.</b>\n"
        + quote("Usage: /nekomode on — or /nekomode off")
    )


@app.on_callback_query(filters.regex(r"^more_nekos$"))
async def more_nekos_callback(_, query: CallbackQuery):
    await query.answer()
    text = stylish(
        "<b>🎀 Fun & cute commands</b>\n"
        "<blockquote>"
        "/hug /kiss /pat /cuddle — wholesome reactions\n"
        "/slap /bonk /poke /tickle — playful reactions\n"
        "/dance /wave /smile /blush — expressive reactions\n"
        "/happy /wink /smug /cry — mood reactions\n"
        "/waifu /neko /husbando /kitsune — cute anime media\n"
        "/shinobu /megumin — character GIFs\n"
        "/awoo /glomp /love /crush — extra sweetness\n"
        "/feed /sleep /thumbsup /laugh /pout — daily moods\n"
        "/blowkiss /think /spin /wag — playful moments\n"
        "/gif &lt;category&gt; — any reaction you like\n"
        "/wallpaper [cute|aesthetic|scenery|boy|couple|dark]\n"
        "/pet [dog|cat] — a random cute pet\n"
        "</blockquote>"
        "<i>Every request picks a different result ✨</i>"
    )
    rows = []
    rows.append(
        [
            button("Wallpaper", callback_data="wall_next:any", style="primary"),
            button("Back", callback_data="commands", style="danger"),
        ]
    )
    await query.message.edit_text(
        text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows)
    )


__PLUGIN__ = "Nekos"
__buttons__ = [
    [("More", "more_nekos")],
]

__HELP__ = """
**Fun reaction GIFs & anime media (SFW only)**

• `/nekomode on|off` — enable or pause fun media in this chat
• `/nekomode` — show the current state
• `/gif <category>` — dynamic anime GIF (hug, dance, neko…)
• `/wallpaper [style]` — dynamic anime wallpaper
  styles: cute, aesthetic, scenery, boy, couple, dark

**Reactions**
• `/hug` `/kiss` `/pat` `/cuddle` `/handhold`
• `/slap` `/bonk` `/bite` `/poke` `/tickle`
• `/dance` `/wave` `/smile` `/blush` `/happy`
• `/wink` `/smug` `/cry` `/nom` `/glomp`
• `/waifu` `/neko` `/husbando` `/kitsune`
• `/shinobu` `/megumin` `/awoo` `/yeet` `/bully` `/cringe`
• `/love` `/crush` `/feed` `/sleep` `/thumbsup`
• `/laugh` `/pout` `/blowkiss` `/think` `/spin` `/wag`

Every command picks a new result and never repeats until the pool cycles.
"""
