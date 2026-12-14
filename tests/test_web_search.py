from helpers import load

ws = load("web_search_under_test", "Curse/utils/web_search.py")


def test_unwrap_bing_redirect():
    encoded = "a1aHR0cHM6Ly9leGFtcGxlLmNvbQ"
    url = f"https://www.bing.com/ck/a?!&&p=abc&u={encoded}&ntb=1"
    assert ws._unwrap_bing(url) == "https://example.com"


def test_unwrap_bing_keeps_direct_urls():
    assert ws._unwrap_bing("https://example.com") == "https://example.com"


def test_unwrap_ddg_redirect():
    url = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com&rut=1"
    assert ws._unwrap_ddg(url) == "https://example.com"


def test_clean_title_unescapes_html():
    assert ws._clean_title("<b>Hello</b> &amp; bye") == "Hello & bye"
