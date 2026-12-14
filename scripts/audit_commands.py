"""Static command audit for the Zara bot.

Parses every plugin, extracts registered commands, inline callbacks, help text
and external hosts, then reports inconsistencies (duplicates, undocumented
commands, stale help entries, missing error handlers).

Run:  python scripts/audit_commands.py
"""

from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "Curse" / "plugins"
URL_RE = re.compile(r"https?://[^\s\"'<>)`]+")
HELP_CMD_RE = re.compile(r"/([A-Za-z0-9_]{2,})")


def _const_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _module_constants(tree: ast.Module) -> dict[str, list[str] | str]:
    """Collect module level string / list-of-string assignments."""
    consts: dict[str, list[str] | str] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        value = node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            consts[target.id] = value.value
        elif isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            items = [v for v in (_const_str(e) for e in value.elts) if v]
            if items:
                consts[target.id] = items
    return consts


def _command_names(call: ast.Call, consts: dict[str, list[str] | str]) -> list[str]:
    """Extract command names from filters.command(...) / command(...)."""
    names: list[str] = []

    def extend(node):
        if isinstance(node, ast.Name) and node.id in consts:
            value = consts[node.id]
            names.extend([value] if isinstance(value, str) else value)
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            for item in node.elts:
                extend(item)
        else:
            value = _const_str(node)
            if value:
                names.append(value)
    for arg in call.args:
        extend(arg)
    for kw in call.keywords:
        if kw.arg == "commands":
            extend(kw.value)
    return names


def _walk_filters(node: ast.AST):
    """Yield every Call node inside the decorator expression."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            yield child


def _decorator_calls(fn: ast.AST):
    for dec in getattr(fn, "decorator_list", []):
        for call in _walk_filters(dec):
            func = call.func
            name = getattr(func, "attr", None) or getattr(func, "id", None)
            if name in {"command", "on_message", "on_callback_query", "on_inline_query"}:
                yield name, call


def audit_file(path: Path):
    src = path.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:  # pragma: no cover - reported
        return {"file": path.name, "syntax_error": str(exc)}

    consts = _module_constants(tree)
    commands: list[str] = []
    callbacks: list[str] = []
    handler_count = 0
    func_names: list[str] = []
    error_wrapped = 0
    help_text = ""
    urls: set[str] = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            handler_count += 1
            func_names.append(node.name)
            decs = list(_decorator_calls(node))
            if any("capture_err" in ast.dump(dec) for dec in node.decorator_list):
                error_wrapped += 1
            for name, call in decs:
                if name == "command":
                    commands.extend(c.strip().lstrip("/") for c in _command_names(call, consts))
                elif name == "on_callback_query":
                    for child in ast.walk(call):
                        if isinstance(child, ast.Call) and getattr(child.func, "attr", None) == "regex":
                            value = _const_str(child.args[0]) if child.args else None
                            if value:
                                callbacks.append(value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__HELP__":
                    value = _const_str(node.value)
                    if value:
                        help_text = value
                if isinstance(target, ast.Name) and target.id == "__HELP__" and isinstance(node.value, ast.JoinedStr):
                    help_text = ast.dump(node.value)

    for match in URL_RE.finditer(src):
        urls.add(match.group(0).rstrip(".,);"))

    return {
        "file": path.name,
        "commands": sorted({c for c in commands if c}),
        "callbacks": callbacks,
        "handlers": handler_count,
        "error_wrapped": error_wrapped,
        "help": help_text,
        "urls": sorted(urls),
        "lines": src.count("\n") + 1,
        "duplicate_functions": sorted(
            name for name, count in Counter(func_names).items() if count > 1
        ),
    }


def main() -> None:
    files = sorted(p for p in PLUGIN_DIR.glob("*.py") if p.name != "__init__.py")
    results = [audit_file(p) for p in files]
    syntax_errors = [r for r in results if "syntax_error" in r]

    command_owner: dict[str, list[str]] = defaultdict(list)
    for row in results:
        for cmd in row.get("commands", []):
            command_owner[cmd].append(row["file"])

    help_commands: dict[str, list[str]] = defaultdict(list)
    for row in results:
        for match in HELP_CMD_RE.finditer(row.get("help", "")):
            help_commands[match.group(1).lower()].append(row["file"])

    registered = set(command_owner)
    documented = set(help_commands)
    dups = {c: owners for c, owners in command_owner.items() if len(set(owners)) > 1}
    stale_help = {c: owners for c, owners in help_commands.items() if c not in registered}
    undocumented = {c: owners for c, owners in command_owner.items() if c not in documented}
    no_help = [r["file"] for r in results if not r.get("help")]
    all_urls = Counter(u for row in results for u in row.get("urls", []))

    report = {
        "plugins": len(results),
        "total_lines": sum(r.get("lines", 0) for r in results),
        "commands": len(registered),
        "handlers": sum(r.get("handlers", 0) for r in results),
        "syntax_errors": syntax_errors,
        "duplicate_commands": dups,
        "stale_help_commands": stale_help,
        "undocumented_commands": undocumented,
        "plugins_without_help": no_help,
        "duplicate_functions": {
            r["file"]: r["duplicate_functions"]
            for r in results
            if r.get("duplicate_functions")
        },
        "unique_external_urls": len(all_urls),
        "urls": dict(all_urls),
    }

    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    (out / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"plugins          : {report['plugins']}")
    print(f"lines            : {report['total_lines']}")
    print(f"commands         : {report['commands']}")
    print(f"handlers         : {report['handlers']}")
    print(f"external urls    : {report['unique_external_urls']}")
    print(f"syntax errors    : {len(syntax_errors)}")
    print(f"duplicate cmds   : {len(dups)} {list(dups)[:10]}")
    print(f"stale help cmds  : {len(stale_help)} {list(stale_help)[:15]}")
    print(f"undocumented cmds: {len(undocumented)} {list(undocumented)[:15]}")
    print(f"plugins no help  : {len(no_help)} {no_help[:10]}")
    print(f"duplicate funcs  : {report['duplicate_functions']}")


if __name__ == "__main__":
    main()
