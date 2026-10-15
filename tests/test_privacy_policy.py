"""The privacy policy (packaging/privacy/index.html) says what the game does: nothing leaves the
machine unless the player emails a crash report.  This holds the game to the first half, so the
page can't go on being true after the code stops being.

The Store requires a privacy policy URL for any package that declares runFullTrust.
"""

import ast
import re
from pathlib import Path

import pytest

from phantom_chase import SUPPORT_EMAIL

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "packaging" / "privacy" / "index.html"

# What would put the game on a network, as full module names.  urllib.parse is not here: it
# only percent-encodes the mailto: link in phantom_chase/crash.py, which opens the player's
# own email program, and the player sends the email.  webbrowser is left out for the same reason.
NETWORK = {"socket", "ssl", "urllib.request", "urllib.error", "urllib3", "http", "requests", "httpx",
           "aiohttp", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc", "websocket",
           "websockets"}


def _shipped_sources():
    """Everything that goes into the installed game."""
    yield ROOT / "phantoms_assasin.py"
    yield from sorted((ROOT / "phantom_chase").glob("*.py"))
    yield from sorted((ROOT / "phantom").rglob("*.py"))


def _imports(path):
    """Every module the file imports, by full dotted name (and a from-import's submodules)."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


def _networked(path):
    return {name for name in _imports(path) if any(name == m or name.startswith(m + ".") for m in NETWORK)}


def _text():
    html = POLICY.read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_game_makes_no_network_connections():
    for path in _shipped_sources():
        assert not _networked(path), f"{path.relative_to(ROOT)} imports {_networked(path)}"


def test_the_policy_names_who_is_responsible_and_how_to_reach_them():
    text = _text()
    assert "Alku Studios" in text and SUPPORT_EMAIL in text
    assert f"mailto:{SUPPORT_EMAIL}" in POLICY.read_text(encoding="utf-8")


def test_the_policy_says_what_the_game_keeps_and_what_it_sends():
    text = _text().lower()
    for fact in ("does not collect", "save", "crash report", "clipboard", "your own email", "no network",
                 "children", "microsoft"):
        assert fact in text, fact


def test_the_policy_is_dated_and_stands_alone():
    html = POLICY.read_text(encoding="utf-8")
    assert re.search(r"Last updated:?\s*(<[^>]+>)?\s*\d{1,2} \w+ 20\d\d", html)
    assert "<title>" in html and 'name="viewport"' in html
    assert not re.search(r'(src|href)="(?!mailto:|#|https://)', html)     # nothing it needs is a separate file


@pytest.mark.parametrize("claim", ["accounts", "advertising", "analytics"])
def test_the_policy_rules_out_what_the_game_does_not_have(claim):
    assert claim in _text().lower()
