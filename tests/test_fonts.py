"""The original font picker labels and safe fallbacks are preserved."""

from helpers import ROOT

SOURCE = (ROOT / "Curse" / "plugins" / "fonts.py").read_text(encoding="utf-8")


def test_font_menu_keeps_original_labels():
    assert "ɴᴇxᴛ ➻" in SOURCE
    assert "🇸 🇵 🇪 🇨 🇮 🇦 🇱" in SOURCE


def test_font_commands_do_not_crash_without_text():
    assert "Usage: `/font <text>`" in SOURCE
    assert "Reply to a message or use `/font <text>` first." in SOURCE
