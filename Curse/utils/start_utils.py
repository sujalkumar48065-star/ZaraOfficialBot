from html import escape
from secrets import choice
from traceback import format_exc

from pyrogram.errors import RPCError
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from Curse import HELP_COMMANDS, LOGGER
from Curse.bot_class import app
from Curse.database.chats_db import Chats
from Curse.database.notes_db import Notes
from Curse.database.rules_db import Rules
from Curse.utils.cmd_senders import send_cmd
from Curse.utils.kbhelpers import ikb
from Curse.utils.paginate import paginate_modules
from Curse.utils.msg_types import Types
from Curse.utils.string import (
    build_keyboard,
    escape_mentions_using_curly_brackets,
    parse_button,
)
from Curse.utils.text_style import help_to_html, smallcaps, stylish
from Curse.vars import Config

# Initialize
notes_db = Notes()


def _telegram_url(username, query=""):
    username = (username or "").lstrip("@")
    return f"https://t.me/{username}{query}" if username else "https://t.me/"


def _external_url(value):
    """Return an http(s) URL unchanged, otherwise turn a username into a t.me link."""
    value = (value or "").strip()
    if value.startswith(("https://", "http://")):
        return value
    return _telegram_url(value)


def _support_url():
    target = (
        getattr(Config, "SUPPORT_INVITE", "")
        or getattr(Config, "SUPPORT_USERNAME", "")
        or Config.SUPPORT_GROUP
    )
    return _external_url(target)


def _updates_url():
    target = getattr(Config, "UPDATE_CHANNEL_URL", "") or Config.SUPPORT_CHANNEL
    return _external_url(target)


def _developer_url():
    target = (
        getattr(Config, "DEVELOPER_USERNAME", "")
        or getattr(Config, "owner_username", "")
        or Config.SUPPORT_GROUP
    )
    return _external_url(target)


def _start_button(label, *, callback=None, url=None, style=None):
    """Build one start-menu button and attach the Bot API colour style."""
    text = smallcaps(label)
    if callback is not None:
        button = InlineKeyboardButton(text, callback_data=callback)
    else:
        button = InlineKeyboardButton(text, url=_external_url(url))
    if style:
        button.style = style
    return button


async def gen_cmds_kb(m: Message or CallbackQuery):
    """Generate the keyboard"""
    if isinstance(m, CallbackQuery):
        m = m.message

    cmds = sorted(list(HELP_COMMANDS.keys()))
    kb = [cmd.lower() for cmd in cmds]

    return [kb[i : i + 3] for i in range(0, len(kb), 3)]


async def gen_start_kb(q: Message or CallbackQuery):
    """Generate keyboard with start menu options.

    The colours are a deliberate mix: green for friendly actions, blue for
    navigation/information and red only for destructive buttons (which live on
    the sub-screens).  The bot API supports only primary/success/danger, so
    every row is balanced between those instead of painting everything green.
    """
    add_url = _telegram_url(Config.BOT_USERNAME, "?startgroup=new")
    return InlineKeyboardMarkup(
        [
            [
                _start_button(
                    "Chat with me", callback="chat_with_me", style="success"
                ),
            ],
            [
                _start_button("Help & Commands", callback="commands", style="primary"),
                _start_button("Add me to a group", url=add_url, style="success"),
            ],
            [
                _start_button("Support", url=_support_url(), style="success"),
                _start_button(
                    getattr(Config, "UPDATE_CHANNEL_LABEL", "") or "Updates",
                    url=_updates_url(),
                    style="primary",
                ),
            ],
            [
                _start_button("Developer", url=_developer_url(), style="primary"),
                _start_button("About Me", callback="details", style="success"),
            ],
        ]
    )


async def get_private_note(c: app, m: Message, help_option: str):
    """Get the note in pm of user, with parsing enabled."""
    help_lst = help_option.split("_")
    if len(help_lst) == 2:
        chat_id = int(help_lst[1])

        all_notes = notes_db.get_all_notes(chat_id)
        chat_title = Chats.get_chat_info(chat_id)["chat_name"]
        rply = f"Notes in {chat_title}:\n\n"
        note_list = [
            f"- [{note[0]}]({_telegram_url(Config.BOT_USERNAME, f'?start=note_{chat_id}_{note[1]}')})"
            for note in all_notes
        ]
        rply = f"Available notes in {chat_title}\n"
        rply += "\n".join(note_list)
        rply += "\n\nYou can retrieve these notes by tapping on the notename."
        await m.reply_text(rply, disable_web_page_preview=True, quote=True)
        return

    if len(help_lst) != 3:
        return

    note_hash = help_option.split("_")[2]
    getnotes = notes_db.get_note_by_hash(note_hash)
    if not getnotes:
        await m.reply_text("Note does not exist", quote=True)
        return

    msgtype = getnotes["msgtype"]
    if not msgtype:
        await m.reply_text(
            "<b>Error:</b> Cannot find a type for this note!!",
            quote=True,
        )
        return

    try:
        # support for random notes texts
        splitter = "%%%"
        note_reply = getnotes["note_value"].split(splitter)
        note_reply = choice(note_reply)
    except KeyError:
        note_reply = ""

    parse_words = [
        "first",
        "last",
        "fullname",
        "username",
        "id",
        "chatname",
        "mention",
    ]
    text = await escape_mentions_using_curly_brackets(m, note_reply, parse_words)

    if msgtype == Types.TEXT:
        teks, button = await parse_button(text)
        button = await build_keyboard(button)
        button = ikb(button) if button else None
        if not teks:
            teks = "Here is your note"
        if button:
            try:
                await m.reply_text(
                    teks,
                    reply_markup=button,
                    disable_web_page_preview=True,
                    quote=True,
                )
                return
            except RPCError as ef:
                await m.reply_text(
                    "An error has occured! Cannot parse note.",
                    quote=True,
                )
                LOGGER.error(ef)
                LOGGER.error(format_exc())
                return
        else:
            await m.reply_text(teks, quote=True, disable_web_page_preview=True)
            return
    elif msgtype in (
        Types.STICKER,
        Types.VIDEO_NOTE,
        Types.CONTACT,
        Types.ANIMATED_STICKER,
    ):
        await (await send_cmd(c, msgtype))(m.chat.id, getnotes["fileid"])
    else:
        if getnotes["note_value"]:
            teks, button = await parse_button(getnotes["note_value"])
            button = await build_keyboard(button)
            button = ikb(button) if button else None
        else:
            teks = ""
            button = None
        if button:
            try:
                await (await send_cmd(c, msgtype))(
                    m.chat.id,
                    getnotes["fileid"],
                    caption=teks,
                    reply_markup=button,
                )
                return
            except RPCError as ef:
                await m.reply_text(
                    teks,
                    quote=True,
                    reply_markup=button,
                    disable_web_page_preview=True,
                )
                LOGGER.error(ef)
                LOGGER.error(format_exc())
                return
        else:
            await (await send_cmd(c, msgtype))(
                m.chat.id,
                getnotes["fileid"],
                caption=teks,
            )
    LOGGER.info(
        f"{m.from_user.id} fetched privatenote {note_hash} (type - {getnotes}) in {m.chat.id}",
    )
    return


async def get_private_rules(_, m: Message, help_option: str):
    chat_id = int(help_option.split("_")[1])
    rules = Rules(chat_id).get_rules()
    chat_title = Chats.get_chat_info(chat_id)["chat_name"]
    if not rules:
        await m.reply_text(
            "The Admins of that group have not setup any rules, that dosen't mean you break the decorum of the chat!",
            quote=True,
        )
        return ""
    teks, button = await parse_button(rules)
    button = await build_keyboard(button)
    button = ikb(button) if button else None
    textt = teks
    await m.reply_text(
        f"""The rules for <b>{escape(chat_title)} are</b>:\n
{textt}
""",
        quote=True,
        disable_web_page_preview=True,
        reply_markup=button,
    )
    return ""


async def get_help_msg(m: Message or CallbackQuery, help_option: str):
    """Helper function for getting help_msg and it's keyboard."""
    help_msg = None
    help_kb = None
    help_cmd_keys = sorted(
        k
        for j in [HELP_COMMANDS[i]["alt_cmds"] for i in list(HELP_COMMANDS.keys())]
        for k in j
    )

    if help_option in help_cmd_keys:
        help_option_name = next(
            HELP_COMMANDS[i]
            for i in HELP_COMMANDS
            if help_option in HELP_COMMANDS[i]["alt_cmds"]
        )
        help_option_value = help_option_name["help_msg"]
        ou = next(
            HELP_COMMANDS[i]["buttons"]
            for i in HELP_COMMANDS
            if help_option in HELP_COMMANDS[i]["alt_cmds"]
        )
        help_kb = ikb(ou, True, "commands")
        help_msg = f"<blockquote>{help_to_html(help_option_value)}</blockquote>"
        LOGGER.info(
            f"{m.from_user.id} fetched help for {help_option} in {m.chat.id}",
        )
    else:
        help_msg = stylish(
            """
Here, you will find a list of all the available commands.

All commands can be used with: /

There are additional commands within the buttons as well.
"""
        )
        help_kb = InlineKeyboardMarkup(paginate_modules(0, HELP_COMMANDS, "help"))

    return help_msg, help_kb
