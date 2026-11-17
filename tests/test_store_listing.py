"""The Store listing (packaging/store_listing.md) and the art tool (tools/store_art.py), held to
Microsoft's limits: a field over its limit is refused in Partner Center, an image the wrong size
is refused on upload, and a caption that drifts from its screenshot describes something else.

The tool is read, not imported: importing it moves the data folder to a throwaway one.
"""

import pytest
import ast
import json
import re
from pathlib import Path

from phantom_chase import SUPPORT_EMAIL

# The Store listing and its screenshots only matter before a Store update: `pytest -m release`.
pytestmark = pytest.mark.release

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


_PAD = re.compile(r"(?<![\w-])pads?\b")       # a launch pad, not a d-pad


def test_holdback_is_not_sold_for_launch_pads():
    """Holdback onto a launch pad lands fewer rooftops than full speed (the skyline is laid out for
    a full-speed throw), and the in-run tip no longer points at pads; the listing and the README
    both told the player to hold back for one."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for text in (LISTING, readme):
        for line in text.splitlines():
            if "hold back" in line.lower() or "holdback" in line.lower():
                assert not _PAD.search(line.lower()), line


def test_the_certification_notes_name_holdback():
    """The tester plays from these notes: Holdback is named with the keys the game gives it."""
    from phantom.headless import game
    notes = _section("Submission options").split("Notes for certification:", 1)[1]
    controls = notes.split("Controls:", 1)[1].split(";", 1)[0]
    clause, = [c for c in controls.split(",") if "Holdback" in c]
    words = set(clause.lower().replace(".", " ").split())
    keys = (game.DEFAULT_BINDINGS["holdback"], *game.ALTERNATE_KEYS["holdback"])
    assert {game.key_label(k).lower() for k in keys} <= words


def test_each_screenshot_moment_shows_what_its_caption_says():
    """The screenshots are moments of one scripted run, picked by the second.  Anything that
    moves the run (1.9.0's full speed did) slides each moment off what its caption describes:
    the Foundry shot lost its Phantom shot, the Skyway one its stealth, and the Blackout one
    drew the Phantom ahead of the droid.  So play the tool's own run, without drawing it,
    and check each moment for what its caption promises."""
    import random
    from phantom.headless import game as g
    from phantom.players.archetypes import make_player
    from phantom.seeding import set_seed
    from phantom_chase import districts

    shots = {name: mark for mark, name, _ in _tool_constant("SCREENSHOTS")}
    seed, style = next(  # SEED, STYLE = ... is one statement in the tool
        ast.literal_eval(node.value)
        for node in ast.parse((ROOT / "tools" / "store_art.py").read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple)
        and [t.id for t in node.targets[0].elts] == ["SEED", "STYLE"])
    random.seed(2024)
    g.VFX_RNG.seed(2024)
    game = g.Game()
    game._save = lambda *a, **k: None
    game.owned_abilities.update(_tool_constant("LOADOUT"))
    game.stats["runs"] = _tool_constant("RUNS_PLAYED")
    set_seed(seed)
    game.start_game()
    game.state = g.STATE_PLAYING
    player = make_player(style, 3)

    seen = {}
    frame = 0
    for name, mark in sorted(shots.items(), key=lambda item: item[1]):
        while frame < mark * 60:
            game.sim.step(1 / 60, player(game.sim, frame))
            game.sim.player.health = game.sim.player.max_health
            frame += 1
        p, e, cam = game.sim.player, game.sim.enemy, game.camera.x
        on_screen = lambda x: 0 <= x - cam <= g.WIDTH
        seen[name] = {
            "district": districts.of_chunk(districts.chunk_at(p.world_x)).key,
            "stealth": e.current_ability == "stealth",
            "phantom_behind": on_screen(e.world_x) and e.world_x < p.world_x,
            "shot": any(fb.active and on_screen(fb.x) for fb in e.fireballs),
        }

    assert seen["1-foundry"]["district"] == "foundry"
    assert seen["1-foundry"]["shot"], "the Phantom fires"
    assert seen["1-foundry"]["phantom_behind"] and not seen["1-foundry"]["stealth"]
    assert seen["2-neon-row"]["district"] == "neon_row"
    assert seen["3-the-stacks"]["district"] == "stacks"
    assert seen["4-skyway"]["district"] == "skyway"
    assert seen["4-skyway"]["stealth"], "it fades out of sight"
    assert seen["5-blackout"]["district"] == "blackout"
    assert seen["5-blackout"]["phantom_behind"], "the Phantom right behind you"


def test_the_staged_art_draws_the_droid_in_its_own_colours():
    """The hero, poster and box art clear the power-ups so the droid is drawn untinted.  The
    speed power-up's tint follows how far its ease has run (``boost``), not its timer, since
    1.9.0: clearing the timer alone left the art's droid olive, half way out of yellow.
    Run in a child process, because importing the tool moves the data folder."""
    import subprocess
    import sys
    probe = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "import store_art as sa\n"
        "made = []\n"
        "build = sa._game\n"
        "sa._game = lambda scale: made.append(build(scale)) or made[-1]\n"
        "sa._staged(1.0, 260, 420, 520)\n"
        "p = made[-1].sim.player\n"
        "print(p.speed_boost_timer, p.boost, p.shield_timer, p.magnet_timer)\n")
    out = subprocess.run([sys.executable, "-c", probe, str(ROOT / "tools")], cwd=ROOT,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert [float(v) for v in out.stdout.split()[-4:]] == [0, 0, 0, 0]
