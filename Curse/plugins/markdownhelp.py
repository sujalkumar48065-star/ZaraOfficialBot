"""Formatting cheat-sheet for notes, filters and rules."""

from pyrogram import filters

from Curse.bot_class import app


@app.on_message(filters.command(["markdownhelp", "formatting"]))
async def markdown_help(_, message):
    await message.reply_text(
        "**Formatting cheat-sheet**\n\n"
        "**Bold:** `**text**` or `<b>text</b>`\n"
        "**Italic:** `__text__` or `<i>text</i>`\n"
        "**Underline:** `<u>text</u>`\n"
        "**Strike:** `~~text~~` or `<s>text</s>`\n"
        "**Code:** `` `text` `` or `<code>text</code>`\n"
        "**Code block:** ``` ```text``` ``` or `<pre>text</pre>`\n"
        "**Link:** `[label](https://example.com)` or `<a href=\"https://example.com\">label</a>`\n"
        "**Mention:** `[name](tg://user?id=123456789)`\n"
        "**Spoiler:** `||hidden text||`\n"
        "**Quote:** `> quoted line`\n\n"
        "These formats work in /save notes, /filter replies, /rules and welcome messages."
    )


__PLUGIN__ = "Formatting Help"
__HELP__ = """
**Formatting Help**

• `/markdownhelp` — show every supported text format
• `/formatting` — same as /markdownhelp
"""
