"""Presentation helpers: safe captions, reaction phrases and coloured buttons."""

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


pyrogram = types.ModuleType("pyrogram")
pyrogram_types = types.ModuleType("pyrogram.types")
pyrogram_types.InlineKeyboardButton = FakeButton
pyrogram_types.InlineKeyboardMarkup = FakeMarkup
pyrogram.types = pyrogram_types
sys.modules["pyrogram"] = pyrogram
sys.modules["pyrogram.types"] = pyrogram_types

curse = types.ModuleType("Curse")
curse.__path__ = [str(ROOT / "Curse")]
sys.modules["Curse"] = curse
utils = types.ModuleType("Curse.utils")
utils.__path__ = [str(ROOT / "Curse" / "utils")]
sys.modules["Curse.utils"] = utils

text_style_spec = importlib.util.spec_from_file_location(
    "Curse.utils.text_style", ROOT / "Curse" / "utils" / "text_style.py"
)
text_style = importlib.util.module_from_spec(text_style_spec)
sys.modules["Curse.utils.text_style"] = text_style
text_style_spec.loader.exec_module(text_style)

spec = importlib.util.spec_from_file_location(
    "presentation_under_test", ROOT / "Curse" / "utils" / "presentation.py"
)
presentation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(presentation)


def test_safe_escapes_html_and_user_input():
    assert presentation.safe("<b>hello</b> & bye") == "&lt;b&gt;hello&lt;/b&gt; &amp; bye"


def test_reaction_caption_includes_sender_and_target():
    text = presentation.reaction_caption(
        "hug",
        '<a href="tg://user?id=1">Ami</a>',
        '<a href="tg://user?id=2">Rin</a>',
    )
    assert "wrapped" in text
    assert "Ami" in text and "Rin" in text
    assert text.startswith("🤗")


def test_reaction_caption_solo_variant():
    text = presentation.reaction_caption("dance", "Ami")
    assert "dancing" in text


def test_media_caption_is_trimmed_to_telegram_limit():
    caption = presentation.media_caption(
        "🎨 AI artwork", "x" * 2000, "footer"
    )
    assert len(caption) <= presentation.MAX_CAPTION
    assert caption.startswith("🎨 AI artwork")
    assert "footer" in caption


def test_buttons_get_explicit_style():
    item = presentation.button("Another", callback_data="wall_next:any", style="success")
    assert item.callback_data == "wall_next:any"
    assert item.style == "success"
    assert item.text == text_style.smallcaps("Another")


def test_nav_buttons_are_danger():
    rows = presentation.nav_buttons()
    assert [btn.callback_data for btn in rows[0]] == ["start_back", "close_menu"]
    assert all(btn.style == "danger" for btn in rows[0])
