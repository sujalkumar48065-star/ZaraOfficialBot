"""Text-to-speech using gTTS, with cute delivery and language support."""

from __future__ import annotations

from pyrogram import enums, filters

from Curse import LOGGER
from Curse.bot_class import app
from Curse.utils.presentation import media_caption, quote, safe
from Curse.utils.speech import (
    LANGUAGE_ALIASES,
    cleanup,
    parse_tts_request,
    synthesize,
    text_for_speech,
)

LANGUAGE_NAMES = {code: name.title() for name, code in LANGUAGE_ALIASES.items()}
LANGUAGE_NAMES.update(
    {
        "en": "English",
        "hi": "Hindi",
        "ur": "Urdu",
        "bn": "Bengali",
        "ja": "Japanese",
        "ko": "Korean",
        "zh-CN": "Chinese",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "it": "Italian",
        "pt": "Portuguese",
        "ru": "Russian",
        "ar": "Arabic",
        "tr": "Turkish",
        "id": "Indonesian",
        "th": "Thai",
        "vi": "Vietnamese",
        "nl": "Dutch",
    }
)


def _replied_text(message) -> str | None:
    replied = getattr(message, "reply_to_message", None)
    if not replied:
        return None
    return replied.text or replied.caption or None


@app.on_message(filters.command(["tts", "speak", "voice"]))
async def tts_command(_, message):
    raw = message.text.split(None, 1)[1] if len(message.text.split(None, 1)) > 1 else ""
    lang, text = parse_tts_request(raw, _replied_text(message))

    if not text:
        return await message.reply_text(
            "🔊 <b>Give me something to say.</b>\n"
            + quote(
                "Usage: /tts Hello there!\n"
                "Or reply to a message with /tts\n"
                "Languages: /tts hindi Namaste doston"
            )
        )

    text = text_for_speech(text)
    if not text:
        return await message.reply_text("That message has nothing readable to speak.")

    status = await message.reply_text("🎙️ Warming up my voice…")
    try:
        await message.reply_chat_action(enums.ChatAction.RECORD_AUDIO)
    except Exception:  # noqa: BLE001
        pass
    path = None
    try:
        path = await synthesize(text, lang)
        caption = media_caption(
            "🔊 Voice note",
            f"{safe(text, 320)}\n\nLanguage: {LANGUAGE_NAMES.get(lang, lang)}",
            "Generated with love by Zara",
        )
        await message.reply_audio(
            audio=path,
            title="Zara says",
            performer="Zara",
            caption=caption,
            parse_mode="HTML",
        )
        await status.delete()
    except Exception as exc:  # noqa: BLE001 - gTTS or Telegram can fail
        LOGGER.warning("TTS failed for language %s: %s", lang, exc)
        try:
            await status.edit_text(
                "😿 <b>I couldn't record that.</b>\n"
                + quote("The voice service is busy. Please try again in a moment.")
            )
        except Exception:  # noqa: BLE001
            pass
    finally:
        cleanup(path)


__PLUGIN__ = "Speech"
__HELP__ = """
**Text to Speech**

• `/tts <text>` — Zara speaks your text
• Reply to any message with `/tts` — speak that message
• `/tts <language> <text>` — choose a voice language

Examples:
`/tts Hello, I am Zara!`
`/tts hindi Namaste, kaise ho?`
`/tts japanese Konnichiwa`

Languages include English, Hindi, Urdu, Bengali, Japanese, Korean, Chinese,
Spanish, French, German, Italian, Portuguese, Russian, Arabic, Turkish,
Indonesian, Thai, Vietnamese and Dutch. Maximum 400 characters.
"""
