"""Text-to-speech helpers built on gTTS.

Voice notes are generated on a worker thread so the Pyrogram event loop keeps
serving other chats while Google renders the audio.
"""

from __future__ import annotations

import asyncio
import os
import re
from tempfile import NamedTemporaryFile

MAX_TTS_CHARS = 400

LANGUAGE_ALIASES = {
    "english": "en",
    "hindi": "hi",
    "urdu": "ur",
    "bengali": "bn",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh-CN",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "italian": "it",
    "portuguese": "pt",
    "russian": "ru",
    "arabic": "ar",
    "turkish": "tr",
    "indonesian": "id",
    "thai": "th",
    "vietnamese": "vi",
    "dutch": "nl",
}

SUPPORTED_LANGS = set(LANGUAGE_ALIASES.values()) | set(LANGUAGE_ALIASES)
_CODE_RE = re.compile(r"^[a-z]{2}(?:-[A-Za-z]{2})?$")


def parse_tts_request(text: str, reply_text: str | None = None) -> tuple[str, str]:
    """Split a message into ``(language_code, spoken_text)``.

    Supports ``/tts <text>``, ``/tts en <text>`` and ``/tts hindi <text>``.
    A replied message is used when no text follows the command.
    """
    raw = (text or "").strip()
    if not raw and reply_text:
        raw = reply_text.strip()
    if not raw:
        return "en", ""

    first, _, rest = raw.partition(" ")
    key = first.lower().rstrip(":")
    if key in LANGUAGE_ALIASES:
        lang = LANGUAGE_ALIASES[key]
        remainder = rest.strip()
        return (lang, remainder) if remainder else ("en", raw)
    if _CODE_RE.match(first) and rest.strip():
        return first, rest.strip()
    return "en", raw


def text_for_speech(text: str, limit: int = MAX_TTS_CHARS) -> str:
    """Normalise whitespace and cap length without cutting mid-word."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:") + "…"


def _render(text: str, lang: str) -> str:
    from gtts import gTTS  # imported lazily so the bot still boots without it

    handle = NamedTemporaryFile(prefix="zara-tts-", suffix=".mp3", delete=False)
    path = handle.name
    handle.close()
    try:
        gTTS(text=text, lang=lang, slow=False).save(path)
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return path


async def synthesize(text: str, lang: str = "en") -> str:
    """Return the path to a rendered mp3 file.  Caller removes the file."""
    return await asyncio.to_thread(_render, text, lang)


def cleanup(path: str | None) -> None:
    if not path:
        return
    try:
        os.unlink(path)
    except OSError:
        pass
