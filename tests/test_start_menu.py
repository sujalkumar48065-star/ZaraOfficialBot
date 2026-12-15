"""Start menu layout: restored media surface, new buttons and made colours."""

import asyncio
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FakeButton:
    def __init__(self, text, callback_data=None, url=None):
        self.text = text
        self.callback_data = callback_data
        self.url = url
        self.style = None


class FakeMarkup:
    def __init__(self, inline_keyboard=None):
        self.inline_keyboard = inline_keyboard or []


def _install_stubs():
    pyrogram = types.ModuleType("pyrogram")
    pyrogram_errors = types.ModuleType("pyrogram.errors")
    pyrogram_errors.RPCError = Exception
    pyrogram_types = types.ModuleType("pyrogram.types")
    pyrogram_types.CallbackQuery = object
    pyrogram_types.InlineKeyboardButton = FakeButton
    pyrogram_types.InlineKeyboardMarkup = FakeMarkup
    pyrogram_types.Message = object
    pyrogram.errors = pyrogram_errors
    pyrogram.types = pyrogram_types
    sys.modules["pyrogram"] = pyrogram
    sys.modules["pyrogram.errors"] = pyrogram_errors
    sys.modules["pyrogram.types"] = pyrogram_types

    curse = types.ModuleType("Curse")
    curse.HELP_COMMANDS = {}
    curse.LOGGER = types.SimpleNamespace(info=lambda *a, **k: None, error=lambda *a, **k: None)
    curse_utils = types.ModuleType("Curse.utils")
    curse.utils = curse_utils
    sys.modules["Curse"] = curse
    sys.modules["Curse.utils"] = curse_utils

    text_style_spec = importlib.util.spec_from_file_location(
        "Curse.utils.text_style", ROOT / "Curse" / "utils" / "text_style.py"
    )
    text_style = importlib.util.module_from_spec(text_style_spec)
    sys.modules["Curse.utils.text_style"] = text_style
    text_style_spec.loader.exec_module(text_style)

    bot_class = types.ModuleType("Curse.bot_class")
    bot_class.app = object()
    sys.modules["Curse.bot_class"] = bot_class

    for name, attr, value in (
        ("Curse.database.chats_db", "Chats", type("Chats", (), {})),
        ("Curse.database.notes_db", "Notes", type("Notes", (), {"__init__": lambda self: None})),
        ("Curse.database.rules_db", "Rules", type("Rules", (), {})),
    ):
        module = types.ModuleType(name)
        setattr(module, attr, value)
        sys.modules[name] = module

    cmd_senders = types.ModuleType("Curse.utils.cmd_senders")
    cmd_senders.send_cmd = lambda *a, **k: None
    sys.modules["Curse.utils.cmd_senders"] = cmd_senders

    kbhelpers = types.ModuleType("Curse.utils.kbhelpers")
    kbhelpers.ikb = lambda rows=None, *a, **k: FakeMarkup(rows or [])
    sys.modules["Curse.utils.kbhelpers"] = kbhelpers

    paginate = types.ModuleType("Curse.utils.paginate")
    paginate.paginate_modules = lambda *a, **k: []
    sys.modules["Curse.utils.paginate"] = paginate

    msg_types = types.ModuleType("Curse.utils.msg_types")
    msg_types.Types = types.SimpleNamespace(
        TEXT=1, STICKER=2, VIDEO_NOTE=3, CONTACT=4, ANIMATED_STICKER=5
    )
    sys.modules["Curse.utils.msg_types"] = msg_types

    string = types.ModuleType("Curse.utils.string")
    string.build_keyboard = lambda *a, **k: None
    string.escape_mentions_using_curly_brackets = lambda *a, **k: None
    string.parse_button = lambda *a, **k: (None, None)
    sys.modules["Curse.utils.string"] = string

    config = types.SimpleNamespace(
        BOT_USERNAME="Meee_Zarabot",
        BOT_NAME="Zara",
        SUPPORT_GROUP="Tilx1",
        SUPPORT_CHANNEL="Tilx1",
        SUPPORT_USERNAME="Tilx1",
        SUPPORT_INVITE="",
        DEVELOPER_USERNAME="Tilx1",
        UPDATE_CHANNEL_URL="https://t.me/+HjHouGnrhjNlZTA1",
        UPDATE_CHANNEL_LABEL="Zara Updates",
        owner_username="",
    )
    vars_module = types.ModuleType("Curse.vars")
    vars_module.Config = config
    sys.modules["Curse.vars"] = vars_module

    spec = importlib.util.spec_from_file_location(
        "start_utils_under_test", ROOT / "Curse" / "utils" / "start_utils.py"
    )
    start_utils = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(start_utils)
    return start_utils


start_utils = _install_stubs()


def _rows():
    keyboard = asyncio.run(start_utils.gen_start_kb(None))
    return keyboard.inline_keyboard


def _labels():
    return [[button.text for button in row] for row in _rows()]


def test_start_menu_has_new_sections_in_order():
    labels = _labels()
    assert labels[0] == ["ᴄʜᴀᴛ ᴡɪᴛʜ ᴍᴇ"]
    assert labels[1] == ["ʜᴇʟᴘ & ᴄᴏᴍᴍᴀɴᴅꜱ", "ᴀᴅᴅ ᴍᴇ ᴛᴏ ᴀ ɢʀᴏᴜᴘ"]
    assert labels[2] == ["ꜱᴜᴘᴘᴏʀᴛ", "ᴢᴀʀᴀ ᴜᴘᴅᴀᴛᴇꜱ"]
    assert labels[3] == ["ᴅᴇᴠᴇʟᴏᴘᴇʀ", "ᴀʙᴏᴜᴛ ᴍᴇ"]


def test_channel_button_is_gone_and_updates_uses_channel_link():
    flat = [button for row in _rows() for button in row]
    assert not any("ᴄʜᴀɴɴᴇʟ" == button.text for button in flat)
    updates = next(button for button in flat if button.text == "ᴢᴀʀᴀ ᴜᴘᴅᴀᴛᴇꜱ")
    assert updates.url == "https://t.me/+HjHouGnrhjNlZTA1"


def test_support_and_developer_links_resolve():
    flat = [button for row in _rows() for button in row]
    support = next(button for button in flat if button.text == "ꜱᴜᴘᴘᴏʀᴛ")
    developer = next(button for button in flat if button.text == "ᴅᴇᴠᴇʟᴏᴘᴇʀ")
    assert support.url == "https://t.me/Tilx1"
    assert developer.url == "https://t.me/Tilx1"


def test_start_menu_colours_are_mixed_by_section():
    rows = _rows()
    styles = [[button.style for button in row] for row in rows]
    assert styles == [
        ["success"],
        ["primary", "success"],
        ["success", "primary"],
        ["primary", "success"],
    ]
    assert {style for row in styles for style in row} == {"primary", "success"}


def test_chat_with_me_is_text_only_and_has_no_url():
    button = _rows()[0][0]
    assert button.callback_data == "chat_with_me"
    assert button.url is None
