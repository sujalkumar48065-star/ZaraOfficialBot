"""Search helpers with fallbacks for public endpoints that keep changing.

The original bot code relied on ``sugoi-api.vercel.app`` for image search and
``search-engine-parser`` for web search.  Sugoi now answers every request with
HTTP 500, so each helper here tries the original provider first and silently
falls back to DuckDuckGo / Bing / Pinterest scraping.
"""

from __future__ import annotations

import base64
import html
import re
from urllib.parse import parse_qs, unquote, urlparse

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_RESULT_LINK = re.compile(
    r"<a[^>]+class=['\"]result-link['\"][^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>",
    re.S | re.I,
)


def _clean_title(raw: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", raw or "")).strip()


def _unwrap_ddg(url: str) -> str:
    if "uddg=" in url:
        query = parse_qs(urlparse(url).query)
        target = unquote(query.get("uddg", [""])[0])
        if target:
            return target
    if url.startswith("//"):
        return "https:" + url
    return url


async def ddg_search(query: str, limit: int = 5) -> list[tuple[str, str]]:
    """Web results from DuckDuckGo Lite (no API key)."""
    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        response = await client.get(
            "https://lite.duckduckgo.com/lite/",
            params={"q": query},
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
        text = response.text

    seen: set[str] = set()
    results: list[tuple[str, str]] = []
    for href, title_html in _RESULT_LINK.findall(text):
        url = _unwrap_ddg(href)
        title = _clean_title(title_html)
        if not url.startswith("http") or not title or url in seen:
            continue
        seen.add(url)
        results.append((title, url))
        if len(results) >= limit:
            break
    return results


def _unwrap_bing(url: str) -> str:
    """Bing wraps result links as ``/ck/a?...&u=a1<base64>``."""
    if "bing.com/ck/a" not in url:
        return url
    raw = (parse_qs(urlparse(url).query).get("u") or [""])[0]
    if not raw.startswith("a1"):
        return url
    encoded = raw[2:]
    encoded += "=" * (-len(encoded) % 4)
    try:
        decoded = base64.urlsafe_b64decode(encoded).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return url
    return decoded or url


async def bing_search(query: str, limit: int = 5) -> list[tuple[str, str]]:
    """Web results from Bing HTML (no API key)."""
    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        response = await client.get(
            "https://www.bing.com/search",
            params={"q": query, "count": max(10, limit), "mkt": "en-US", "setlang": "en-US", "cc": "US"},
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        )
        response.raise_for_status()
        text = response.text

    results: list[tuple[str, str]] = []
    seen: set[str] = set()
    for block in re.findall(r'<li class="b_algo".*?</li>', text, re.S):
        match = re.search(
            r"<h2[^>]*>\s*<a[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>", block, re.S
        )
        if not match:
            continue
        url = _unwrap_bing(html.unescape(match.group(1)))
        title = _clean_title(match.group(2))
        if not url.startswith("http") or not title or url in seen:
            continue
        seen.add(url)
        results.append((title, url))
        if len(results) >= limit:
            break
    return results


async def bing_images(query: str, limit: int = 6) -> list[str]:
    """Image URLs from Bing Images async HTML, adult filter forced on."""
    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        response = await client.get(
            "https://www.bing.com/images/async",
            params={"q": query, "first": 1, "count": 35, "adlt": "strict", "mkt": "en-US", "setlang": "en-US"},
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        )
        response.raise_for_status()
        text = response.text

    raw = re.findall(r"murl&quot;:&quot;(.*?)&quot;", text)
    if not raw:
        raw = re.findall(r'"murl":"(.*?)"', text)

    urls: list[str] = []
    for item in raw:
        url = html.unescape(item)
        if url.startswith("http") and url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


async def pinterest_images(query: str, limit: int = 6) -> list[str]:
    """Pinterest images using the current API, old endpoint as fallback."""
    urls: list[str] = []
    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        try:
            response = await client.get(
                "https://pinterest-api-one.vercel.app/api/search",
                params={"q": query, "limit": max(limit, 10)},
                headers={"User-Agent": USER_AGENT},
            )
            data = response.json()
            for item in data.get("results") or []:
                url = item.get("hd") or item.get("hd_fallback") or item.get("url")
                if url:
                    urls.append(url)
        except Exception:  # noqa: BLE001
            urls = []

        if not urls:
            try:
                response = await client.get(
                    "https://pinterest-api-one.vercel.app/",
                    params={"q": query},
                    headers={"User-Agent": USER_AGENT},
                )
                urls = list((response.json() or {}).get("images") or [])
            except Exception:  # noqa: BLE001
                urls = []

    return [url for url in urls if str(url).startswith("http")][:limit]


async def sugoi_images(kind: str, query: str, limit: int = 6) -> list[str]:
    """Attribute the original provider first, then fall back per kind."""
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            response = await client.get(
                f"https://sugoi-api.vercel.app/{kind}",
                params={"keyword": query},
                headers={"User-Agent": USER_AGENT},
            )
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, dict):
                    data = data.get("images") or data.get("results") or []
                urls = [url for url in data if str(url).startswith("http")]
                if urls:
                    return urls[:limit]
    except Exception:  # noqa: BLE001
        pass

    if kind == "bingimg":
        return await bing_images(query, limit)
    return await bing_images(query, limit)
