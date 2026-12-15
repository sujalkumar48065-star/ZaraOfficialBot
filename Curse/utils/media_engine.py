"""Dynamic, SFW media selection for Zara.

Providers always return *many* candidates.  A small per-chat recency deck
makes sure the same GIF, photo or wallpaper is not shown twice in a row, and
every candidate is checked against the adult-term blocklist and a list of
known adult hosts before it can be sent.

The module only depends on ``httpx`` plus the pure helpers in
:mod:`Curse.utils.safe_categories` and :mod:`Curse.utils.web_search`, which
keeps it easy to unit test.
"""

from __future__ import annotations

import asyncio
import random
import re
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import httpx

from Curse.utils.safe_categories import contains_adult_terms, is_allowed_reaction
from Curse.utils.web_search import bing_images

NEKOS_BEST = "https://nekos.best/api/v2/{category}"
OTAKUGIFS = "https://api.otakugifs.xyz/gif?reaction={category}"
DOG_CEO = "https://dog.ceo/api/breeds/image/random/{count}"
CAT_API = "https://api.thecatapi.com/v1/images/search"
COSPLAY_API = "https://black-bay.vercel.app/cosplay"
ANIME_QUOTE_API = "https://api.animechan.io/v1/quotes/random"

USER_AGENT = "ZaraBot/1.0 (+https://t.me/Meee_Zarabot)"
GIF_DIR = Path(__file__).resolve().parents[2] / "assets" / "gifs"

#: Nekos.best categories used by /gif and the reaction commands.  The names
#: are re-checked at runtime by :func:`reaction_candidates`.
OTAKUGIFS_ALIASES = {
    "waifu": "hug",
    "neko": "hug",
    "shinobu": "pat",
    "megumin": "pat",
    "awoo": "happy",
    "glomp": "cuddle",
    "cringe": "slap",
    "bully": "bonk",
    "yeet": "highfive",
    "handhold": "highfive",
    "cry": "cry",
}

#: Hosts that should never be used even if a search engine returns them.
BLOCKED_HOST_PARTS = (
    "nhentai",
    "hentai",
    "rule34",
    "gelbooru",
    "danbooru",
    "sankaku",
    "e-hentai",
    "exhentai",
    "hanime",
    "fakku",
    "yande.re",
    "konachan",
    "e621",
    "porn",
    "xvideos",
    "xnxx",
    "redtube",
    "spankbang",
    "onlyfans",
    "lewd",
    "nsfw",
)

WALLPAPER_QUERIES = {
    "cute": [
        "cute kawaii anime wallpaper hd",
        "chibi anime girl wallpaper cute",
        "pastel anime wallpaper cute",
    ],
    "aesthetic": [
        "aesthetic anime wallpaper 4k",
        "retro anime aesthetic wallpaper",
        "vaporwave anime wallpaper aesthetic",
    ],
    "scenery": [
        "anime scenery wallpaper hd",
        "anime landscape wallpaper 4k",
        "studio ghibli scenery wallpaper",
    ],
    "boy": [
        "cute anime boy wallpaper aesthetic",
        "anime guy wallpaper hd",
        "handsome anime boy wallpaper",
    ],
    "couple": [
        "cute anime couple wallpaper wholesome",
        "anime couple wallpaper aesthetic",
    ],
    "dark": [
        "dark anime wallpaper 4k",
        "anime city night wallpaper",
    ],
}

WALLPAPER_STYLES = tuple(WALLPAPER_QUERIES)

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
ANIMATION_EXTS = (".gif",)
VIDEO_EXTS = (".mp4", ".webm", ".m4v")


@dataclass(frozen=True)
class MediaItem:
    """One usable piece of media returned by a provider."""

    url: str
    source: str
    title: str = ""
    artist: str = ""
    page: str = ""
    kind: str = "photo"

    @property
    def safe(self) -> bool:
        if not self.url or not str(self.url).startswith(("http://", "https://")):
            # Local bundled GIFs are selected by us and are always safe.
            if self.source != "local":
                return False
        return not any(
            contains_adult_terms(value)
            for value in (self.title, self.artist, self.page, self.url)
        )


@dataclass(frozen=True)
class AnimeQuote:
    text: str
    anime: str
    character: str


# --------------------------------------------------------------------------- #
# Recency deck
# --------------------------------------------------------------------------- #

RECENT_LIMIT = 14
_HISTORY: dict[tuple[int, str], deque[str]] = {}


def reset_history() -> None:
    """Clear the recency decks (used by tests and reloads)."""
    _HISTORY.clear()


def _history_key(chat_id, category: str) -> tuple[int, str]:
    try:
        chat = int(chat_id)
    except (TypeError, ValueError):
        chat = 0
    return chat, str(category)


def choose_media(
    items: list[MediaItem] | tuple[MediaItem, ...],
    chat_id,
    category: str,
    limit: int = RECENT_LIMIT,
) -> MediaItem | None:
    """Pick a random, safe item that was not recently shown in this chat.

    When the whole pool has been used, the deck resets automatically so content
    never gets stuck.
    """
    pool = [item for item in items if item and item.safe]
    if not pool:
        return None

    key = _history_key(chat_id, category)
    seen = _HISTORY.get(key)
    fresh = [item for item in pool if seen is None or item.url not in seen]
    if not fresh:
        if seen is not None:
            seen.clear()
        fresh = pool

    picked = random.choice(fresh)
    deck = _HISTORY.setdefault(key, deque(maxlen=max(1, limit)))
    deck.append(picked.url)
    return picked


# --------------------------------------------------------------------------- #
# Provider helpers
# --------------------------------------------------------------------------- #

_CACHE: dict[str, tuple[float, list[MediaItem]]] = {}
_CACHE_TTL = 90.0


async def _cached(key: str, loader, ttl: float = _CACHE_TTL) -> list[MediaItem]:
    now = time.monotonic()
    entry = _CACHE.get(key)
    if entry and now - entry[0] < ttl:
        return entry[1]
    try:
        items = await loader()
    except Exception:  # noqa: BLE001 - providers are allowed to be down
        items = []
    _CACHE[key] = (now, items)
    return items


def _kind_for(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(ANIMATION_EXTS):
        return "animation"
    if path.endswith(VIDEO_EXTS):
        return "video"
    return "photo"


def is_safe_media_url(url: str) -> bool:
    """Reject non-http URLs, known adult hosts and adult words in the URL."""
    if not url or not str(url).startswith(("http://", "https://")):
        return False
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    if any(part in host for part in BLOCKED_HOST_PARTS):
        return False
    if contains_adult_terms(parsed.path) or contains_adult_terms(parsed.query):
        return False
    return True


async def _nekos_best_loader(category: str) -> list[MediaItem]:
    payload = None
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, verify=False) as client:
        for params in ({"amount": 20}, None):
            try:
                response = await client.get(
                    NEKOS_BEST.format(category=category),
                    params=params,
                    headers={"User-Agent": USER_AGENT},
                )
                response.raise_for_status()
                payload = response.json()
                break
            except Exception:  # noqa: BLE001 - try the plain endpoint once
                payload = None
    if not payload:
        return []

    items: list[MediaItem] = []
    for row in payload.get("results") or []:
        url = row.get("url")
        if not url:
            continue
        items.append(
            MediaItem(
                url=url,
                source="nekos.best",
                title=row.get("anime_name") or "",
                artist=row.get("artist_name") or "",
                page=row.get("source_url") or "",
                kind=_kind_for(url),
            )
        )
    return [item for item in items if item.safe]


async def _otakugifs_loader(category: str) -> list[MediaItem]:
    alias = OTAKUGIFS_ALIASES.get(category, category)
    try:
        async with httpx.AsyncClient(
            timeout=20, follow_redirects=True, verify=False
        ) as client:
            response = await client.get(
                OTAKUGIFS.format(category=alias),
                headers={"User-Agent": USER_AGENT},
            )
            response.raise_for_status()
            payload = response.json()
    except Exception:  # noqa: BLE001
        return []

    url = payload.get("url") if isinstance(payload, dict) else None
    if not url:
        return []
    return [MediaItem(url=url, source="otakugifs", kind=_kind_for(url))]


async def reaction_candidates(category: str) -> list[MediaItem]:
    """Return every safe candidate for a reaction category."""
    category = (category or "").strip().lower()
    if not is_allowed_reaction(category):
        return []

    items = await _cached(
        f"nekos:{category}", lambda: _nekos_best_loader(category)
    )
    if not items:
        items = await _cached(
            f"otaku:{category}", lambda: _otakugifs_loader(category)
        )
    return list(items)


def local_gif_candidates(category: str, directory: Path | None = None) -> list[MediaItem]:
    """Bundled GIFs are a reliable fallback and add variety to the deck."""
    folder = directory or GIF_DIR
    try:
        files = sorted(Path(folder).glob(f"{category}-*.gif"))
    except OSError:
        return []
    return [
        MediaItem(url=str(path), source="local", kind="animation")
        for path in files
        if path.is_file()
    ]


def _safe_wallpaper(url: str) -> bool:
    if not is_safe_media_url(url):
        return False
    path = urlparse(url).path.lower()
    if path.endswith(ANIMATION_EXTS + VIDEO_EXTS + (".svg",)):
        return False
    return True


async def _wallpaper_loader(style: str) -> list[MediaItem]:
    queries = WALLPAPER_QUERIES.get(style)
    if not queries:
        queries = [q for group in WALLPAPER_QUERIES.values() for q in group]
        random.shuffle(queries)
        queries = queries[:2]

    items: list[MediaItem] = []
    for query in queries:
        try:
            urls = await bing_images(query, limit=24)
        except Exception:  # noqa: BLE001
            urls = []
        for url in urls:
            if _safe_wallpaper(url):
                items.append(MediaItem(url=url, source="bing", title=query))

    # A reliable anime-art fallback when image search is throttled.
    for category in ("waifu", "neko"):
        for item in await _cached(
            f"nekos:{category}", lambda c=category: _nekos_best_loader(c)
        ):
            if item.kind in {"photo", "animation"} and _safe_wallpaper(item.url):
                items.append(item)

    random.shuffle(items)
    return items


async def wallpaper_candidates(style: str) -> list[MediaItem]:
    """Wallpapers for a style; style ``any`` rotates all collections."""
    return await _cached(f"wall:{style or 'any'}", lambda: _wallpaper_loader(style))


async def _pet_loader(kind: str) -> list[MediaItem]:
    items: list[MediaItem] = []
    if kind in {"dog", "any"}:
        try:
            async with httpx.AsyncClient(
                timeout=20, follow_redirects=True, verify=False
            ) as client:
                response = await client.get(
                    DOG_CEO.format(count=10), headers={"User-Agent": USER_AGENT}
                )
                response.raise_for_status()
                for url in response.json().get("message") or []:
                    if is_safe_media_url(url):
                        items.append(
                            MediaItem(
                                url=url,
                                source="dog.ceo",
                                title=breed_from_url(url) or "Dog",
                                kind=_kind_for(url),
                            )
                        )
        except Exception:  # noqa: BLE001
            pass

    if kind in {"cat", "any"}:
        try:
            async with httpx.AsyncClient(
                timeout=20, follow_redirects=True, verify=False
            ) as client:
                response = await client.get(
                    CAT_API,
                    params={"limit": 10, "mime_types": "jpg,png", "size": "med"},
                    headers={"User-Agent": USER_AGENT},
                )
                response.raise_for_status()
                for row in response.json() or []:
                    url = row.get("url")
                    if url and is_safe_media_url(url):
                        items.append(
                            MediaItem(
                                url=url,
                                source="thecatapi",
                                title="Cat",
                                kind=_kind_for(url),
                            )
                        )
        except Exception:  # noqa: BLE001
            pass
    return items


async def pet_candidates(kind: str = "any") -> list[MediaItem]:
    kind = (kind or "any").lower()
    if kind not in {"dog", "cat", "any"}:
        kind = "any"
    return await _cached(f"pet:{kind}", lambda: _pet_loader(kind), ttl=60.0)


async def _one_cosplay() -> MediaItem | None:
    try:
        async with httpx.AsyncClient(
            timeout=25, follow_redirects=True, verify=False
        ) as client:
            response = await client.get(COSPLAY_API, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            url = (response.json() or {}).get("url")
    except Exception:  # noqa: BLE001
        return None
    if not url or not is_safe_media_url(url):
        return None
    return MediaItem(url=url, source="cosplay", title="Cosplay photo", kind=_kind_for(url))


async def cosplay_candidates(count: int = 6) -> list[MediaItem]:
    results = await asyncio.gather(*[_one_cosplay() for _ in range(max(1, count))])
    seen: set[str] = set()
    items: list[MediaItem] = []
    for item in results:
        if item and item.url not in seen:
            seen.add(item.url)
            items.append(item)
    return items


# --------------------------------------------------------------------------- #
# Reachability probing
# --------------------------------------------------------------------------- #

_PROBE_CACHE: dict[str, bool | None] = {}
_PROBE_SEM = asyncio.Semaphore(8)


async def probe_media(url: str, timeout: float = 8.0) -> bool | None:
    """Check that a URL returns image/video bytes.

    ``None`` means "couldn't tell" (timeout, blocked head request, generic
    octet-stream).  Callers accept ``None`` and let Telegram try, while
    ``False`` (404, HTML page, wrong content type) is a real reject.
    """
    if not url or "://" not in url:
        return True
    if url in _PROBE_CACHE:
        return _PROBE_CACHE[url]

    result: bool | None
    try:
        async with _PROBE_SEM:
            async with httpx.AsyncClient(
                timeout=timeout, follow_redirects=True, verify=False
            ) as client:
                async with client.stream(
                    "GET",
                    url,
                    headers={"User-Agent": USER_AGENT, "Range": "bytes=0-2048"},
                ) as response:
                    status_code = response.status_code
                    ctype = (response.headers.get("content-type") or "").lower()
        if status_code >= 400:
            result = False
        elif ctype.startswith(("image/", "video/")):
            result = True
        elif not ctype or "octet-stream" in ctype:
            result = None
        else:
            result = False
    except Exception:  # noqa: BLE001
        result = None

    _PROBE_CACHE[url] = result
    return result


async def usable_media(
    items: list[MediaItem], need: int = 4, batch: int = 8
) -> list[MediaItem]:
    """Keep the first ``need`` items that are not known-broken."""
    chosen: list[MediaItem] = []
    unknown: list[MediaItem] = []
    queue = list(items)
    while queue and len(chosen) < need:
        group, queue = queue[:batch], queue[batch:]
        verdicts = await asyncio.gather(
            *(probe_media(item.url) for item in group)
        )
        for item, verdict in zip(group, verdicts):
            if verdict is False:
                continue
            if verdict is None:
                unknown.append(item)
            else:
                chosen.append(item)
            if len(chosen) >= need:
                break
    if len(chosen) < need:
        chosen.extend(unknown[: need - len(chosen)])
    return chosen


# --------------------------------------------------------------------------- #
# Anime quotes & pet metadata
# --------------------------------------------------------------------------- #

async def fetch_anime_quote() -> AnimeQuote | None:
    """A single random SFW anime quote, or ``None`` when the API is down."""
    for _ in range(2):
        try:
            async with httpx.AsyncClient(
                timeout=15, follow_redirects=True, verify=False
            ) as client:
                response = await client.get(
                    ANIME_QUOTE_API, headers={"User-Agent": USER_AGENT}
                )
                response.raise_for_status()
                data = response.json().get("data") or {}
        except Exception:  # noqa: BLE001
            return None

        text = (data.get("content") or "").strip()
        anime = ((data.get("anime") or {}).get("name") or "").strip()
        character = ((data.get("character") or {}).get("name") or "").strip()
        if text and not any(
            contains_adult_terms(value) for value in (text, anime, character)
        ):
            return AnimeQuote(text=text, anime=anime, character=character)
    return None


_BREED_RE = re.compile(r"/breeds/([^/]+)/", re.I)


def breed_from_url(url: str) -> str:
    """Return a readable breed name from a dog.ceo image URL."""
    match = _BREED_RE.search(url or "")
    if not match:
        return ""
    return match.group(1).replace("-", " ").replace("_", " ").title()


def search_url(query: str) -> str:
    return f"https://www.google.com/search?q={quote_plus(query)}"


def image_search_url(query: str) -> str:
    return f"https://www.bing.com/images/search?q={quote_plus(query)}&adlt=strict"
