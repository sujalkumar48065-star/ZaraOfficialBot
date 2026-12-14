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
