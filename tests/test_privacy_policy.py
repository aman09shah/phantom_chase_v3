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


# Online versus, which the player starts by hosting or joining a room: the only code that may
# reach a network, and what the policy's "Playing with friends" says it does
ONLINE = {ROOT / "phantom_chase" / "netplay.py", ROOT / "phantom_chase" / "versus_game.py"}


def test_nothing_but_online_versus_makes_a_network_connection():
    for path in _shipped_sources():
        if path not in ONLINE:
            assert not _networked(path), f"{path.relative_to(ROOT)} imports {_networked(path)}"


def test_online_versus_goes_to_no_server_of_ours():
    """It talks to the friends in the room, at the addresses the room was given: nothing in it
    names a host of its own to reach."""
    for path in ONLINE:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"https?://", text), path.name
        for literal in re.findall(r"'[^'\n]*'|\"[^\"\n]*\"", text):      # a domain, in a string
            words = re.sub(r"\{[^}]*\}", "", literal)                    # not an f-string's code
            assert not re.search(r"\b[a-z0-9-]+\.(com|net|org|io|gg)\b", words), (path.name, literal)


@pytest.mark.release
def test_the_policy_says_what_online_play_sends_and_to_whom():
    text = _text().lower()
    for fact in ("online versus", "friend challenge", "(ip) address", "no server of ours", "buttons you press",
                 "no chat", "no matchmaking with strangers", "the name you set in settings"):
        assert fact in text, fact


@pytest.mark.release
def test_the_policy_names_who_is_responsible_and_how_to_reach_them():
    text = _text()
    assert "Alku Studios" in text and SUPPORT_EMAIL in text
    assert f"mailto:{SUPPORT_EMAIL}" in POLICY.read_text(encoding="utf-8")


@pytest.mark.release
def test_the_policy_says_what_the_game_keeps_and_what_it_sends():
    text = _text().lower()
    for fact in ("does not collect", "save", "crash report", "clipboard", "your own email", "no network",
                 "children", "microsoft"):
        assert fact in text, fact


@pytest.mark.release
def test_the_policy_is_dated_and_stands_alone():
    html = POLICY.read_text(encoding="utf-8")
    assert re.search(r"Last updated:?\s*(<[^>]+>)?\s*\d{1,2} \w+ 20\d\d", html)
    assert "<title>" in html and 'name="viewport"' in html
    assert not re.search(r'(src|href)="(?!mailto:|#|https://)', html)     # nothing it needs is a separate file


@pytest.mark.release
@pytest.mark.parametrize("claim", ["accounts", "advertising", "analytics"])
def test_the_policy_rules_out_what_the_game_does_not_have(claim):
    assert claim in _text().lower()
