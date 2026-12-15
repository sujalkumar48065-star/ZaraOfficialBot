"""Help-menu pagination: 3x4 grid, page-aware callbacks."""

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


# Minimal stubs so paginate.py can be imported without Pyrogram/Curse deps.
pyrogram = types.ModuleType("pyrogram")
pyrogram_types = types.ModuleType("pyrogram.types")
pyrogram_types.InlineKeyboardButton = FakeButton
pyrogram.types = pyrogram_types
sys.modules.setdefault("pyrogram", pyrogram)
sys.modules["pyrogram.types"] = pyrogram_types

curse_pkg = types.ModuleType("Curse")
curse_utils = types.ModuleType("Curse.utils")
curse_pkg.utils = curse_utils
sys.modules["Curse"] = curse_pkg
sys.modules["Curse.utils"] = curse_utils

text_style_spec = importlib.util.spec_from_file_location(
    "Curse.utils.text_style", ROOT / "Curse" / "utils" / "text_style.py"
)
text_style = importlib.util.module_from_spec(text_style_spec)
sys.modules["Curse.utils.text_style"] = text_style
text_style_spec.loader.exec_module(text_style)

paginate_spec = importlib.util.spec_from_file_location(
    "paginate_under_test", ROOT / "Curse" / "utils" / "paginate.py"
)
paginate = importlib.util.module_from_spec(paginate_spec)
paginate_spec.loader.exec_module(paginate)


def _modules(count):
    return {f"plugins.module_{i:02d}": {} for i in range(count)}


def test_first_page_has_12_buttons_and_nav_row():
    rows = paginate.paginate_modules(0, _modules(30), "help")
    assert len(rows) == 5  # 4 module rows + navigation
    assert sum(len(row) for row in rows[:-1]) == 12
    assert len(rows[0]) == 3
    assert [button.text for button in rows[-1]] == ["ᴘʀᴇᴠ", "ʙᴀᴄᴋ", "ɴᴇxᴛ"]


def test_module_callback_carries_page_and_name():
    rows = paginate.paginate_modules(1, _modules(30), "help")
    first = rows[0][0]
    assert first.callback_data.startswith("help_module(1,")


def test_prev_next_wrap_pages():
    rows = paginate.paginate_modules(0, _modules(30), "help")
    callbacks = [button.callback_data for button in rows[-1]]
    assert callbacks[0] == "help_prev(0)"
    assert callbacks[2] == "help_next(0)"


def test_last_page_can_be_shorter():
    rows = paginate.paginate_modules(2, _modules(30), "help")
    assert sum(len(row) for row in rows[:-1]) == 6


def test_empty_module_list_still_has_back():
    rows = paginate.paginate_modules(0, {}, "help")
    assert rows[0][0].callback_data == "help_back(0)"
    assert rows[0][0].style == "danger"


def test_help_palette_is_designed_not_all_green():
    rows = paginate.paginate_modules(0, _modules(30), "help")
    module_styles = {button.style for row in rows[:-1] for button in row}
    nav_styles = [button.style for button in rows[-1]]
    assert module_styles == {"primary"}
    assert nav_styles == ["success", "danger", "success"]
