"""Dynamic media engine: safety filters, recency deck and probing."""

import asyncio
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

curse = types.ModuleType("Curse")
curse.__path__ = [str(ROOT / "Curse")]
sys.modules["Curse"] = curse
utils = types.ModuleType("Curse.utils")
utils.__path__ = [str(ROOT / "Curse" / "utils")]
sys.modules["Curse.utils"] = utils


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_load("Curse.utils.safe_categories", "Curse/utils/safe_categories.py")
_load("Curse.utils.web_search", "Curse/utils/web_search.py")
engine = _load("Curse.utils.media_engine", "Curse/utils/media_engine.py")


def test_safe_url_filters_adult_hosts_and_terms():
    assert engine.is_safe_media_url("https://images.dog.ceo/breeds/pug/a.jpg")
    assert engine.is_safe_media_url("https://cdn.otakugifs.xyz/gifs/hug/a.gif")
    assert not engine.is_safe_media_url("https://rule34.xxx/image.jpg")
    assert not engine.is_safe_media_url("https://example.com/hentai/1.png")
    assert not engine.is_safe_media_url("ftp://example.com/a.jpg")


def test_media_item_blocks_adult_metadata():
    safe_item = engine.MediaItem("https://example.com/a.gif", "nekos.best", title="Kawaii hug")
    bad_item = engine.MediaItem("https://example.com/a.gif", "nekos.best", title="nsfw edit")
    assert safe_item.safe
    assert not bad_item.safe


def test_local_gifs_are_always_safe():
    item = engine.MediaItem(str(ROOT / "assets/gifs/hug-1.gif"), "local", kind="animation")
    assert item.safe


def test_choose_media_avoids_repeats_until_pool_cycles():
    engine.reset_history()
    items = [engine.MediaItem(f"https://example.com/{i}.gif", "test") for i in range(3)]
    picks = [engine.choose_media(items, 123, "react:hug").url for _ in range(3)]
    assert len(set(picks)) == 3
    fourth = engine.choose_media(items, 123, "react:hug")
    assert fourth is not None
    assert fourth.url in {item.url for item in items}


def test_choose_media_is_per_chat():
    engine.reset_history()
    items = [engine.MediaItem("https://example.com/only.gif", "test")]
    assert engine.choose_media(items, 1, "react:hug") is not None
    assert engine.choose_media(items, 2, "react:hug") is not None


def test_choose_media_returns_none_for_empty_pool():
    engine.reset_history()
    assert engine.choose_media([], 1, "x") is None


def test_breed_from_dog_url():
    url = "https://images.dog.ceo/breeds/french-bulldog/n02108915_5201.jpg"
    assert engine.breed_from_url(url) == "French Bulldog"
    assert engine.breed_from_url("https://example.com/cat.jpg") == ""


def test_kind_detection():
    assert engine._kind_for("https://x/a.gif") == "animation"
    assert engine._kind_for("https://x/a.mp4") == "video"
    assert engine._kind_for("https://x/a.jpg") == "photo"


def test_usable_media_drops_known_broken_urls(monkeypatch):
    async def fake_probe(url, timeout=8.0):
        return {
            "https://x/good": True,
            "https://x/bad": False,
            "https://x/unknown": None,
        }[url]

    monkeypatch.setattr(engine, "probe_media", fake_probe)
    items = [
        engine.MediaItem("https://x/bad", "test"),
        engine.MediaItem("https://x/good", "test"),
        engine.MediaItem("https://x/unknown", "test"),
    ]
    result = asyncio.run(engine.usable_media(items, need=2))
    assert [item.url for item in result] == ["https://x/good", "https://x/unknown"]


def test_wallpaper_queries_are_all_sfw():
    for group in engine.WALLPAPER_QUERIES.values():
        for query in group:
            assert not engine.contains_adult_terms(query)
