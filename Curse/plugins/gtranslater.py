"""Translation without the fragile ``googletrans`` dependency.

Google's public gtx endpoint is tried first; when it rate-limits the bot,
MyMemory's free API is used as a fallback.  Both need no API key.
"""

from __future__ import annotations

import httpx
from pyrogram import enums, filters

from Curse import LOGGER
from Curse.bot_class import app

LANGUAGE_NAMES = {
    "english": "en",
    "hindi": "hi",
    "urdu": "ur",
    "bengali": "bn",
    "bangla": "bn",
    "tamil": "ta",
    "telugu": "te",
    "marathi": "mr",
    "gujarati": "gu",
    "punjabi": "pa",
    "malayalam": "ml",
    "kannada": "kn",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "italian": "it",
    "portuguese": "pt",
    "russian": "ru",
    "arabic": "ar",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh-CN",
    "turkish": "tr",
    "indonesian": "id",
    "thai": "th",
    "vietnamese": "vi",
    "dutch": "nl",
    "greek": "el",
    "hebrew": "he",
    "polish": "pl",
    "ukrainian": "uk",
    "persian": "fa",
    "farsi": "fa",
}


def _language_code(value: str, default: str = "en") -> str:
    value = (value or "").strip()
    if not value:
        return default
    return LANGUAGE_NAMES.get(value.lower(), value)


async def _google_translate(text: str, source: str, target: str):
    params = {
        "client": "gtx",
        "sl": source or "auto",
        "tl": target,
        "dt": "t",
        "q": text,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            "https://translate.googleapis.com/translate_a/single", params=params
        )
    response.raise_for_status()
    data = response.json()
    translated = "".join(
        segment[0] for segment in (data[0] or []) if segment and segment[0]
    )
    detected = (data[2] if len(data) > 2 else source) or source or "auto"
    if not translated:
        raise ValueError("empty translation")
    return translated, detected


async def _mymemory_translate(text: str, source: str, target: str):
    pair = f"{source or 'autodetect'}|{target}"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text[:500], "langpair": pair},
        )
    response.raise_for_status()
    data = response.json()
    if int(data.get("responseStatus") or 0) != 200:
        raise ValueError(data.get("responseDetails") or "MyMemory rejected the request")
    translated = (data.get("responseData") or {}).get("translatedText")
    if not translated:
        raise ValueError("empty translation")
    return translated, source or "autodetect"


@app.on_message(filters.command(["tr", "tl"]), group=38400)
async def translate_handler(_, message):
    status = await message.reply("Translating...")
    reply = message.reply_to_message
    if not reply:
        return await status.edit_text("Reply to a text message to translate it.")

    source_text = reply.text or reply.caption
    if not source_text:
        return await status.edit_text("There is no text to translate.")
    if len(source_text) > 4000:
        source_text = source_text[:4000]

    try:
        raw_args = message.text.split(maxsplit=1)[1].strip().lower()
    except IndexError:
        raw_args = ""

    if "//" in raw_args:
        source, target = raw_args.split("//", 1)
        source, target = _language_code(source), _language_code(target, "en")
    else:
        source, target = "", _language_code(raw_args, "en")

    try:
        translated, detected = await _google_translate(source_text, source, target)
    except Exception as google_error:  # noqa: BLE001
        LOGGER.warning("Google translate unavailable: %s", google_error)
        try:
            translated, detected = await _mymemory_translate(
                source_text, source, target
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Translation failed: %s", exc)
            return await status.edit_text(
                "Translation services are unavailable right now. "
                "Please try again in a minute."
            )

    await status.edit_text(
        f"**Translated** `{detected}` \u2192 `{target}`\n\n> {translated}",
        parse_mode=enums.ParseMode.MARKDOWN,
    )


__PLUGIN__ = "Translate"
__HELP__ = """
**Translator**

• `/tr <language>` — reply to a message to translate it
• `/tl <language>` — same as /tr
• `/tr es//en` — translate from Spanish to English explicitly

Examples: `/tr hindi`, `/tr french`, `/tr es//en`.
"""
