"""The Store listing (packaging/store_listing.md) and the art tool (tools/store_art.py), held to
Microsoft's limits: a field over its limit is refused in Partner Center, an image the wrong size
is refused on upload, and a caption that drifts from its screenshot describes something else.

The tool is read, not imported: importing it moves the data folder to a throwaway one.
"""

import ast
import json
from pathlib import Path

from phantom_chase import SUPPORT_EMAIL

ROOT = Path(__file__).resolve().parents[1]
LISTING = (ROOT / "packaging" / "store_listing.md").read_text(encoding="utf-8")


def _section(title):
    body = LISTING.split(f"## {title}\n", 1)[1]
    return body.split("\n## ", 1)[0].strip()


def _items(title, marker="- "):
    return [line[len(marker):] for line in _section(title).splitlines() if line.startswith(marker)]


def _tool_constant(name):
    tree = ast.parse((ROOT / "tools" / "store_art.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found in tools/store_art.py")


def test_the_descriptions_fit_their_fields():
    short, long = _section("Short description"), _section("Description")
    assert 0 < len(short) <= 270                 # shown whole in every view
    assert 0 < len(long) <= 10_000
    assert "http" not in long and "www." not in long     # links go in their own fields


def test_the_features_fit_theirs():
    features = _items("Product features")
    assert 0 < len(features) <= 20
    assert all(0 < len(f) <= 200 for f in features)


def test_the_search_terms_fit_theirs():
    terms = _items("Search terms")
    assert 0 < len(terms) <= 7
    assert all(len(t) <= 30 for t in terms)
    assert sum(len(t.split()) for t in terms) <= 21


def test_every_caption_fits_and_matches_the_screenshot_it_belongs_to():
    captions = [line.split(". ", 1)[1] for line in _section("Screenshot captions").splitlines()
                if line[:1].isdigit()]
    assert 0 < len(captions) <= 10 and all(len(c) <= 200 for c in captions)
    shots = _tool_constant("SCREENSHOTS")
    assert captions[:len(shots)] == [caption for _, _, caption in shots]


def test_every_image_is_a_size_the_store_takes():
    sizes = _tool_constant("SIZES")
    w, h = sizes["screenshot"]
    assert w >= 1366 and h >= 768
    assert sizes["hero"] in [(1920, 1080), (3840, 2160)]
    assert sizes["poster"] in [(720, 1080), (1440, 2160)]
    assert sizes["box"] in [(1080, 1080), (2160, 2160)]
    assert sizes["tile"] == (300, 300)


def test_the_listing_names_the_same_publisher_and_support_address_as_the_game():
    publisher = json.loads((ROOT / "packaging" / "msix_identity.json").read_text(encoding="utf-8"))
    assert publisher["publisher_display_name"] in _section("Other fields")
    assert SUPPORT_EMAIL in _section("Other fields")


def test_the_listing_does_not_sell_what_is_still_being_made():
    """The Daily Run is marked in development in the game: the listing does not promise it."""
    assert "daily" not in LISTING.lower()


def test_the_listing_does_not_mention_what_was_removed():
    """Adaptive left the game in 1.9.0 and sprint became full speed with Holdback: a listing
    still selling either describes a game nobody can download."""
    assert "adaptive" not in LISTING.lower()
    assert "sprint" not in LISTING.lower()


def test_the_certification_notes_name_holdback():
    """The tester plays from these notes: Holdback is named with the keys the game gives it."""
    from phantom.headless import game
    notes = _section("Submission options").split("Notes for certification:", 1)[1]
    controls = notes.split("Controls:", 1)[1].split(";", 1)[0]
    clause, = [c for c in controls.split(",") if "Holdback" in c]
    words = set(clause.lower().replace(".", " ").split())
    keys = (game.DEFAULT_BINDINGS["holdback"], *game.ALTERNATE_KEYS["holdback"])
    assert {game.key_label(k).lower() for k in keys} <= words
