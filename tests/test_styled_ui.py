"""Button colour resolution for the Bot API keyboard helper."""

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FakeButton:
    def __init__(self, text, callback_data=None, url=None, style=None):
        self.text = text
        self.callback_data = callback_data
        self.url = url
        if style is not None:
            self.style = style


curse = types.ModuleType("Curse")
curse.LOGGER = types.SimpleNamespace(warning=lambda *a, **k: None)
sys.modules.setdefault("Curse", curse)

vars_module = types.ModuleType("Curse.vars")
vars_module.Config = types.SimpleNamespace(BOT_TOKEN="")
sys.modules["Curse.vars"] = vars_module

spec = importlib.util.spec_from_file_location(
    "styled_ui_under_test", ROOT / "Curse" / "utils" / "styled_ui.py"
)
styled_ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(styled_ui)


def test_explicit_style_wins_over_semantics():
    button = FakeButton("Back", callback_data="start_back", style="success")
    assert styled_ui._style_for(button) == "success"


def test_fallback_rules_still_apply():
    assert styled_ui._style_for(FakeButton("Back", callback_data="start_back")) == "danger"
    assert styled_ui._style_for(FakeButton("Close", callback_data="close_menu")) == "danger"
    assert styled_ui._style_for(FakeButton("Next", callback_data="help_next(0)")) == "primary"
    assert styled_ui._style_for(FakeButton("Hug", callback_data="hug")) == "success"


def test_rows_to_json_carries_style_and_targets():
    rows = [
        [
            FakeButton("Developer", url="https://t.me/Tilx1", style="primary"),
            FakeButton("Close", callback_data="close_menu"),
        ]
    ]
    payload = styled_ui.rows_to_json(rows)
    assert payload[0][0] == {
        "text": "Developer",
        "url": "https://t.me/Tilx1",
        "style": "primary",
    }
    assert payload[0][1]["style"] == "danger"
