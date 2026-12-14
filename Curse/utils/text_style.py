import re
from html import escape as html_escape


SMALLCAPS_CHARS = {
    "a": "ᴀ",
    "b": "ʙ",
    "c": "ᴄ",
    "d": "ᴅ",
    "e": "ᴇ",
    "f": "ꜰ",
    "g": "ɢ",
    "h": "ʜ",
    "i": "ɪ",
    "j": "ᴊ",
    "k": "ᴋ",
    "l": "ʟ",
    "m": "ᴍ",
    "n": "ɴ",
    "o": "ᴏ",
    "p": "ᴘ",
    "q": "ǫ",
    "r": "ʀ",
    "s": "ꜱ",
    "t": "ᴛ",
    "u": "ᴜ",
    "v": "ᴠ",
    "w": "ᴡ",
    "x": "x",
    "y": "ʏ",
    "z": "ᴢ",
}
SMALLCAPS = str.maketrans(
    {
        **SMALLCAPS_CHARS,
        **{char.upper(): styled for char, styled in SMALLCAPS_CHARS.items()},
    }
)

EMOJI_RE = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\u2B00-\u2BFF"
    "\u2300-\u23FF"
    "\u200D"
    "\uFE0F"
    "]+"
)
HTML_TAG_RE = re.compile(r"(<[^>]+>)")


def strip_emoji(text):
    return EMOJI_RE.sub("", text)


def smallcaps(text):
    return strip_emoji(text).translate(SMALLCAPS)


def smallcaps_html(text):
    return "".join(
        part if part.startswith("<") and part.endswith(">") else smallcaps(part)
        for part in HTML_TAG_RE.split(text)
    )


PROTECTED_RE = re.compile(
    r"(```.*?```|`[^`]*`|<code>.*?</code>|<pre>.*?</pre>"
    r"|<a\s[^>]*>.*?</a>|<[^>]+>"
    r"|&lt;[^<>\n]*&gt;"
    r"|&(?:amp|lt|gt|quot|#\d+|#x[0-9a-f]+);"
    r"|https?://\S+|www\.\S+|@[A-Za-z0-9_]+"
    r"|/[A-Za-z0-9_]+|\[[^\]]*\]\([^)]*\)|\{[^}]*\})",
    re.S | re.I,
)

KNOWN_TAG_RE = re.compile(
    r"</?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|a|blockquote|tg-spoiler|span)"
    r"(?:\s[^<>]*)?/?>",
    re.I,
)
UNKNOWN_TAG_RE = re.compile(r"<([^<>]*)>")
AMP_RE = re.compile(r"&(?!(?:amp|lt|gt|quot|#\d+|#x[0-9a-f]+);)", re.I)
FENCE_RE = re.compile(r"```(.*?)```", re.S)
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
BOLD_RE = re.compile(r"\*\*([^*\n]+)\*\*")
LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")


def help_to_html(text):
    """Turn a plugin's ``__HELP__`` markdown into Bot-API safe HTML.

    Help strings come from two dozen plugins and mix Markdown bold, inline
    code, existing HTML tags, and literal placeholders such as ``<text>``.
    The Bot API only accepts one parse mode, so everything is normalised to
    HTML here. Unknown angle-bracket arguments are escaped instead of being
    sent as unsupported tags.
    """
    if not text:
        return ""

    stash: list[str] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    out = FENCE_RE.sub(
        lambda m: keep("<pre>" + html_escape(m.group(1)) + "</pre>"), text
    )
    out = INLINE_CODE_RE.sub(
        lambda m: keep("<code>" + html_escape(m.group(1)) + "</code>"), out
    )
    out = LINK_RE.sub(
        lambda m: keep(
            '<a href="%s">%s</a>'
            % (html_escape(m.group(2)), html_escape(m.group(1)))
        ),
        out,
    )
    out = KNOWN_TAG_RE.sub(lambda m: keep(m.group(0)), out)
    out = AMP_RE.sub("&amp;", out)
    out = UNKNOWN_TAG_RE.sub(lambda m: "&lt;" + m.group(1) + "&gt;", out)
    # A stray "<" with no closing ">" would otherwise reach the Bot API as a
    # broken tag (for example notes.py has "<`note content`").
    out = out.replace("<", "&lt;")
    out = BOLD_RE.sub(r"<b>\1</b>", out)

    previous = None
    while previous != out:
        previous = out
        out = PLACEHOLDER_RE.sub(lambda m: stash[int(m.group(1))], out)
    return out


def stylish(text):
    """Small-caps styling that keeps commands, mentions, links and HTML intact."""
    parts = []
    for chunk in PROTECTED_RE.split(text or ""):
        if not chunk:
            continue
        if PROTECTED_RE.fullmatch(chunk):
            parts.append(chunk)
        else:
            parts.append(chunk.translate(SMALLCAPS))
    return "".join(parts)


def blockquote(text):
    """Quote every non-empty line using Telegram's blockquote markdown."""
    lines = []
    for line in (text or "").splitlines():
        lines.append(f"> {line}" if line.strip() else "")
    return "\n".join(lines)
