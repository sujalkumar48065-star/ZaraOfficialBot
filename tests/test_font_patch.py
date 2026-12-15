"""Global small-caps patch, including the raw bypass used by /font."""

import asyncio
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

pyrogram = types.ModuleType("pyrogram")
pyrogram.Client = type("Client", (), {})
pyrogram_types = types.ModuleType("pyrogram.types")
pyrogram_types.Message = type("Message", (), {})
pyrogram.types = pyrogram_types
sys.modules["pyrogram"] = pyrogram
sys.modules["pyrogram.types"] = pyrogram_types

curse = types.ModuleType("Curse")
curse_utils = types.ModuleType("Curse.utils")
curse.utils = curse_utils
sys.modules["Curse"] = curse
sys.modules["Curse.utils"] = curse_utils

spec = importlib.util.spec_from_file_location(
    "Curse.utils.text_style", ROOT / "Curse" / "utils" / "text_style.py"
)
text_style = importlib.util.module_from_spec(spec)
sys.modules["Curse.utils.text_style"] = text_style
spec.loader.exec_module(text_style)

patch_spec = importlib.util.spec_from_file_location(
    "font_patch_under_test", ROOT / "Curse" / "utils" / "font_patch.py"
)
font_patch = importlib.util.module_from_spec(patch_spec)
patch_spec.loader.exec_module(font_patch)


class FakeClient:
    async def send_message(self, chat_id, text=None, **kwargs):
        return text


font_patch._patch(FakeClient, "send_message", "text", 1)


def test_outgoing_text_is_smallcaps_by_default():
    assert asyncio.run(FakeClient().send_message(1, "Hello")) == "ʜᴇʟʟᴏ"


def test_raw_bypass_keeps_font_preview_exact():
    assert asyncio.run(FakeClient().send_message(1, "Hello", _zara_raw=True)) == "Hello"
