from helpers import load

ts = load("text_style_under_test", "Curse/utils/text_style.py")


def test_smallcaps_converts_and_strips_emoji():
    assert ts.smallcaps("hello") == "ʜᴇʟʟᴏ"
    assert ts.smallcaps("Hi 😀") == "ʜɪ "


def test_smallcaps_html_keeps_tags():
    out = ts.smallcaps_html("<b>Hello</b>")
    assert out == "<b>ʜᴇʟʟᴏ</b>"


def test_stylish_protects_commands_mentions_links():
    text = "Hello /start @someone https://example.com"
    out = ts.stylish(text)
    assert "ʜᴇʟʟᴏ" in out
    assert "/start" in out
    assert "@someone" in out
    assert "https://example.com" in out


def test_stylish_protects_code_blocks():
    code = "<code>my_variable = 1</code>"
    out = ts.stylish(code)
    assert "my_variable = 1" in out
    assert "ᴍʏ" not in out


def test_stylish_is_idempotent():
    once = ts.stylish("Hello **world** /help")
    assert ts.stylish(once) == once


def test_blockquote_prefixes_non_empty_lines():
    assert ts.blockquote("one\n\ntwo") == "> one\n\n> two"
    assert ts.blockquote("") == ""


def test_help_to_html_converts_markdown_and_escapes_placeholders():
    out = ts.help_to_html(
        "**Bold**\n`/start`\n<text>\nKeep <b>html</b> & entities &amp;"
    )
    assert "<b>Bold</b>" in out
    assert "<code>/start</code>" in out
    assert "&lt;text&gt;" in out
    assert "<b>html</b>" in out
    assert "&amp; entities &amp;" in out


def test_help_to_html_escapes_unclosed_angle_bracket():
    out = ts.help_to_html("/save `<name>` <`content>`")
    assert out == "/save <code>&lt;name&gt;</code> &lt;<code>content&gt;</code>"
    assert "<<" not in out


def test_stylish_preserves_html_entities_and_code_content():
    out = ts.stylish("<blockquote>&lt;text&gt;</blockquote> <code>on/off</code>")
    assert "&lt;text&gt;" in out
    assert "on/off" in out
    assert "ᴏɴ" not in out
