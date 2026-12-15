"""Download a song from YouTube by name or link."""

from __future__ import annotations

import asyncio
import os
import tempfile
from html import escape
from pathlib import Path

from pyrogram import filters

from Curse import LOGGER
from Curse.bot_class import app

try:
    import yt_dlp
except Exception:  # pragma: no cover - optional dependency
    yt_dlp = None

MAX_BYTES = 49 * 1024 * 1024
AUDIO_EXTS = (".m4a", ".mp3", ".opus", ".ogg", ".webm")


def _download(query: str, folder: str):
    options = {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio",
        "outtmpl": os.path.join(folder, "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "max_filesize": MAX_BYTES,
        "nocheckcertificate": True,
        "extractor_args": {"youtube": {"player_client": ["android", "web_safari"]}},
    }
    cookies = os.environ.get("YT_COOKIES_FILE")
    if cookies and os.path.exists(cookies):
        options["cookiefile"] = cookies
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(query, download=True)
        if info and "entries" in info:
            info = info["entries"][0]
        if not info:
            return None, None, None
        path = ydl.prepare_filename(info)
        base = os.path.splitext(path)[0]
        for ext in AUDIO_EXTS:
            candidate = base + ext
            if os.path.exists(candidate):
                return candidate, info, info.get("duration")
        for candidate in Path(folder).glob("*"):
            if candidate.suffix.lower() in AUDIO_EXTS:
                return str(candidate), info, info.get("duration")
    return None, None, None


@app.on_message(filters.command("music"))
async def music(_, message):
    if len(message.command) < 2:
        return await message.reply_text(
            "Usage: /music <song name or YouTube link>\nExample: /music Kesariya"
        )
    if yt_dlp is None:
        return await message.reply_text("The music downloader is not available on this server.")

    query = message.text.split(None, 1)[1].strip()
    status = await message.reply_text("Searching and downloading…")
    folder = tempfile.mkdtemp(prefix="zara-music-")
    path = None
    try:
        path, info, duration = await asyncio.wait_for(
            asyncio.to_thread(_download, query, folder), timeout=300
        )
        if not path:
            return await status.edit_text("Couldn't find or download that song. Try another name.")
        if os.path.getsize(path) > MAX_BYTES:
            return await status.edit_text("That file is too large for Telegram (over 49 MB).")
        title = (info or {}).get("title") or Path(path).stem
        performer = (info or {}).get("uploader") or (info or {}).get("channel") or "Unknown"
        await message.reply_audio(
            audio=path,
            title=title,
            performer=performer,
            duration=int(duration or (info or {}).get("duration") or 0),
            caption=f"🎵 <b>{escape(title)}</b>\n<blockquote>{escape(performer)}</blockquote>",
            parse_mode="HTML",
        )
        await status.delete()
    except asyncio.TimeoutError:
        await status.edit_text("Download timed out. Try a shorter track or a direct link.")
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Music download failed for %r: %s", query, exc)
        detail = str(exc)
        if "Sign in to confirm" in detail or "bot" in detail.lower():
            await status.edit_text(
                "🎵 <b>YouTube blocked this download.</b>\n"
                "<blockquote>The server IP needs YouTube cookies. "
                "Ask the owner to set YT_COOKIES_FILE, or try a direct link later.</blockquote>"
            )
        else:
            await status.edit_text("Download failed right now. Please try again later.")
    finally:
        for item in Path(folder).glob("*"):
            try:
                item.unlink()
            except OSError:
                pass
        try:
            os.rmdir(folder)
        except OSError:
            pass


__PLUGIN__ = "Music Downloader"
__HELP__ = """
**Download Songs Easily**

Use `/music <song name>` or `/music <YouTube link>` to download audio directly in the chat.

• Fast, high-quality audio
• Works with search words and YouTube links
• No ads, no spam — just music
"""
