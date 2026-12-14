"""Repository invariants checked on every test run."""

import re
from collections import defaultdict
from pathlib import Path

from helpers import ROOT, load

audit = load("audit_commands_under_test", "scripts/audit_commands.py")
PLUGIN_DIR = ROOT / "Curse" / "plugins"

STRONG_ADULT_TERMS = re.compile(
    r"\b(hentai|porn|boobs|horny|nudes?|pussy|cock|ahegao|rule34|r34|onlyfans|blowjob)\b",
    re.IGNORECASE,
)
# These files legitimately mention the words while filtering them out.
ADULT_FILTER_FILES = {"antinsfw.py", "safe_categories.py"}


def _results():
    return [audit.audit_file(path) for path in sorted(PLUGIN_DIR.glob("*.py"))]


def test_no_syntax_errors():
    errors = [row for row in _results() if "syntax_error" in row]
    assert errors == []


def test_no_duplicate_function_names_in_a_plugin():
    dups = {row["file"]: row["duplicate_functions"] for row in _results() if row.get("duplicate_functions")}
    assert dups == {}


def test_no_duplicate_commands_across_plugins():
    owners = defaultdict(set)
    for row in _results():
        for command in row.get("commands", []):
            owners[command].add(row["file"])
    shared = {command: sorted(files) for command, files in owners.items() if len(files) > 1}
    assert shared == {}


def test_commands_have_no_whitespace():
    bad = [
        (row["file"], command)
        for row in _results()
        for command in row.get("commands", [])
        if any(char.isspace() for char in command) or not command
    ]
    assert bad == []


def test_no_adult_content_in_plugins():
    hits = []
    for path in sorted(PLUGIN_DIR.glob("*.py")):
        if path.name in ADULT_FILTER_FILES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in STRONG_ADULT_TERMS.finditer(text):
            hits.append((path.name, match.group(0)))
    assert hits == []
