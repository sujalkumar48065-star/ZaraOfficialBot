from helpers import load

sc = load("safe_categories_under_test", "Curse/utils/safe_categories.py")


def test_allowlist_accepts_known_reactions():
    for name in ("hug", "kiss", "pat", "dance", "smile", "neko"):
        assert sc.is_allowed_reaction(name)
    assert sc.is_allowed_reaction("  HUG  ")


def test_allowlist_accepts_cute_media_categories():
    for name in ("husbando", "kitsune", "feed", "sleep", "laugh", "wag", "love", "crush"):
        assert sc.is_allowed_reaction(name)


def test_allowlist_rejects_adult_categories():
    for name in ("spank", "hentai", "nsfw", "rule34", "lick", ""):
        assert not sc.is_allowed_reaction(name)


def test_adult_term_detection():
    assert sc.contains_adult_terms("send nudes please")
    assert sc.contains_adult_terms("rule34 search")
    assert not sc.contains_adult_terms("hello world")


def test_clean_categories_filters_unknown():
    assert sc.clean_categories(["hug", "hentai", "dance"]) == ["hug", "dance"]
