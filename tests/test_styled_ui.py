"""Button colour resolution for the Bot API keyboard helper."""

import asyncio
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


def test_send_media_uses_bot_api_fields(monkeypatch):
    captured = {}

    async def fake_call(method, timeout=25, **payload):
        captured.update(method=method, timeout=timeout, payload=payload)
        return {"message_id": 7}

    monkeypatch.setattr(styled_ui, "_call", fake_call)
    rows = [[FakeButton("Another", callback_data="wall_next:any", style="success")]]
    result = asyncio.run(
        styled_ui.send_media(
            11,
            "animation",
            "https://cdn.example/hug.gif",
            "Hello there",
            rows,
            reply_to=5,
        )
    )

    assert result == {"message_id": 7}
    assert captured["method"] == "sendAnimation"
    assert captured["payload"]["animation"] == "https://cdn.example/hug.gif"
    assert captured["payload"]["reply_to_message_id"] == 5
    assert captured["payload"]["reply_markup"]["inline_keyboard"][0][0]["style"] == "success"
    assert "ʜ" in captured["payload"]["caption"]


def test_edit_media_keeps_coloured_buttons(monkeypatch):
    captured = {}

    async def fake_call(method, timeout=25, **payload):
        captured.update(method=method, payload=payload)
        return {"message_id": 3}

    monkeypatch.setattr(styled_ui, "_call", fake_call)
    rows = [[FakeButton("Close", callback_data="close_menu")]]
    result = asyncio.run(
        styled_ui.edit_media(
            11,
            3,
            "photo",
            "https://cdn.example/wall.jpg",
            "Fresh wallpaper",
            rows,
        )
    )

    assert result == {"message_id": 3}
    assert captured["method"] == "editMessageMedia"
    assert captured["payload"]["media"]["type"] == "photo"
    assert captured["payload"]["media"]["media"] == "https://cdn.example/wall.jpg"
    assert captured["payload"]["reply_markup"]["inline_keyboard"][0][0]["style"] == "danger"
