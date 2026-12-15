"""Strict allowlist for third-party media categories.

The bot is meant for general audiences, so every category is default-deny:
only names listed here may reach a media provider.
"""

from __future__ import annotations

import re

ALLOWED_REACTIONS = frozenset(
    {
        "hug",
        "pat",
        "cuddle",
        "kiss",
        "slap",
        "bonk",
        "bite",
        "wave",
        "smile",
        "blush",
        "dance",
        "highfive",
        "handhold",
        "nom",
        "poke",
        "tickle",
        "cry",
        "happy",
        "wink",
        "smug",
        "yeet",
        "neko",
        "waifu",
        "shinobu",
        "megumin",
        "awoo",
        "glomp",
        "cringe",
        "bully",
        "love",
        "crush",
        "husbando",
        "kitsune",
        "feed",
        "sleep",
        "thumbsup",
        "laugh",
        "pout",
        "blowkiss",
        "think",
        "spin",
        "wag",
    }
)

ADULT_TERMS = re.compile(
    r"\b("
    r"hentai|nsfw|porn|pornography|xxx|sex|sexy|sexual|nude|nudes|naked|"
    r"boob|boobs|tit|tits|pussy|cock|dick|penis|vagina|anal|orgasm|horny|"
    r"erotic|erotica|lewd|ahegao|rule34|r34|loli|shota|milf|dilf|bdsm|"
    r"onlyfans|cum|squirt|masturbat\w*|blowjob|handjob|creampie"
    r")\b",
    re.IGNORECASE,
)


def is_allowed_reaction(name: str) -> bool:
    return (name or "").strip().lower() in ALLOWED_REACTIONS


def contains_adult_terms(text: str) -> bool:
    return bool(ADULT_TERMS.search(text or ""))


def clean_categories(categories) -> list[str]:
    return [c for c in categories if is_allowed_reaction(c)]
