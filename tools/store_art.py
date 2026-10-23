"""Render the Microsoft Store listing's images from the game itself.

    python tools/store_art.py                 # dist/store/

Screenshots at 1920x1080 from a fixed scripted run, the 16:9 hero art (no text, no HUD),
the 2:3 poster and 1:1 box art (the title in the top two-thirds, as the Store asks), and
the 300x300 tile icon.  The run, its seed and the clocks are fixed, so the same code makes
the same images.  It plays on a throwaway save: nobody's progress is read or written.

Sizes and rules: learn.microsoft.com/windows/apps/publish/publish-your-app/msix/screenshots-and-images
"""

import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from phantom_chase import paths

paths.scratch("storeart_")                      # before the game is imported

from phantom.headless import game as g          # noqa: E402
from phantom.players.archetypes import make_player  # noqa: E402
from phantom.seeding import set_seed            # noqa: E402
from phantom_chase import draw as gfx, render, sprites  # noqa: E402

pg = g.pygame
OUT = ROOT / "dist" / "store"
SEED, STYLE = 1234, "gunner"
# A seasoned player's run: the trap at its level 2 (the one the run used to earn at 400 m), and
# past the newcomer runs, so the Rookie plays as shipped (newcomer_ease).  Its moments are picked
# by the second: change the run and they slide off their captions (tests/test_store_listing.py).
LOADOUT = {"shoot": 3, "dash": 3, "double_jump": 1, "armor_level": 2, "trap": 2}
RUNS_PLAYED = 40
# (seconds into the run, file name, caption: 200 characters at most)
SCREENSHOTS = [
    (220.9, "1-foundry", "The Phantom fires as you clear its shot in the Foundry."),
    (20, "2-neon-row", "Neon Row: take the rooftops, or keep to the street."),
    (68, "3-the-stacks", "Climb the bulkhead for its coins, or smash straight through it."),
    (116.25, "4-skyway", "Skyway: it fades out of sight. Watch and listen."),
    (162.25, "5-blackout", "Blackout, with the Phantom right behind you."),
]
SIZES = {"screenshot": (1920, 1080), "hero": (3840, 2160), "poster": (1440, 2160),
         "box": (2160, 2160), "tile": (300, 300)}
_clock = {"t": 0}


def _game(scale):
    """A fresh game drawn at *scale*: every cache built at it, on a throwaway save."""
    gfx.set_scale(scale)
    render.clear_caches()
    sprites.clear_caches()
    g.screen = gfx.surface((g.WIDTH, g.HEIGHT))
    pg.time.get_ticks = lambda: _clock["t"]
    random.seed(2024)
    g.VFX_RNG.seed(2024)
    game = g.Game()
    game._save = lambda *a, **k: None
    game.settings["controls_hint"] = "off"
    return game


def _run(game, until_s, marks=(), on_mark=None):
    """The fixed run, played to *until_s*; *on_mark(seconds)* at each of *marks*."""
    game.owned_abilities.update(LOADOUT)
    game.stats["runs"] = RUNS_PLAYED
    set_seed(SEED)
    _clock["t"] = 0
    game.start_game()
    game._countdown_start -= 10
    game.state = g.STATE_PLAYING
    player = make_player(STYLE, 3)
    frame = 0
    for mark in sorted(set(marks) | {until_s}):
        while frame < mark * 60:
            game.sim.step(1 / 60, player(game.sim, frame))
            game.sim.player.health = game.sim.player.max_health     # it lives the whole way
            frame += 1
            _clock["t"] += 16
        if on_mark and mark in marks:
            on_mark(mark)


def _save(surface, name, kind):
    size = pg.Surface.get_size(surface)
    if size != SIZES[kind]:
        raise SystemExit(f"{name} came out {size}, not {SIZES[kind]}")
    path = OUT / f"{name}.png"
    pg.image.save(surface, str(path))
    return path


def screenshots():
    game = _game(1.5)
    written = []

    def shoot(mark):
        name, = [n for m, n, _ in SCREENSHOTS if m == mark]
        game.draw()
        written.append(_save(g.screen, f"screenshot-{name}", "screenshot"))

    _run(game, max(m for m, _, _ in SCREENSHOTS), [m for m, _, _ in SCREENSHOTS], shoot)
    # The run was stepped on the sim alone: count it as the game would have, then end it,
    # so PLAY shows its best and the missions it finished, not an untouched save.
    game._track_run({"perfect": False, "setpiece": None})
    game._pay_missions()
    game.sim.player.health = 0
    game._game_over()
    game.open_modes()
    game.draw()
    written.append(_save(g.screen, "screenshot-6-play", "screenshot"))
    game.total_coins = 2400
    game.open_shop()
    game._shop_tab, game._shop_selected, game._shop_scroll = "upgrades", 1, 0
    game.draw()
    written.append(_save(g.screen, "screenshot-7-shop", "screenshot"))
    return written


ART_AT_S = 104                   # the Foundry, under its orange sky


def _staged(scale, gap, droid_y, phantom_y):
    """The run at ART_AT_S, drawn with no HUD and no text: the droid mid-jump at the centre of
    the screen, the Phantom pouncing *gap* behind it.  Returns the frame in real pixels."""
    game = _game(scale)
    _run(game, ART_AT_S)
    p, e = game.sim.player, game.sim.enemy
    p.y, p.vy, p.on_ground, p.state = float(droid_y), -2.0, False, "jump"
    p.speed_boost_timer = p.shield_timer = p.magnet_timer = 0   # its own colours, untinted:
    p.boost = 0.0                       # the speed tint follows the boost's ease, not its timer
    e.world_x, e.y = p.world_x - gap, float(phantom_y)
    # The high ledges are cut off by any crop, half under the title: not in the picture
    game.sim.world.platforms = [pl for pl in game.sim.world.platforms if pl.y >= 260]
    gun = game.sim.cyber_gun
    gun.charge_timer = 0                                   # no reticle: nothing that reads as UI
    gun.projectiles.clear()
    game.camera.x, game.camera.shake = p.world_x - g.WIDTH / 2, 0
    game._draw_game(live=False)
    return g.screen


def _crop(frame, scale, centre, size):
    """*size* real pixels of *frame* around *centre*, given in the game's 1280x720 coordinates."""
    w, h = size
    x = round(centre[0] * scale - w / 2)
    y = round(centre[1] * scale - h / 2)
    full = pg.Surface.get_size(frame)
    if x < 0 or y < 0 or x + w > full[0] or y + h > full[1]:
        raise SystemExit(f"crop {x, y, w, h} falls outside the {full} frame")
    out = pg.Surface((w, h))                    # a plain image: the game's canvas measures in its own units
    pg.Surface.blit(out, frame, (0, 0), (x, y, w, h))
    return out


def _titled(art):
    """The logo across the top, over a soft fade so it reads on any sky; nothing in the bottom
    third, where the Store lays its own text."""
    w, h = art.get_size()
    fade = pg.Surface((w, h), pg.SRCALPHA)
    for y in range(int(h * 0.45)):
        a = int(215 * (1 - y / (h * 0.45)) ** 1.6)
        pg.draw.line(fade, (6, 7, 16, a), (0, y), (w, y))
    art.blit(fade, (0, 0))
    logo = pg.image.load(str(ROOT / "assets" / "logo.png")).convert_alpha()
    logo = logo.subsurface(logo.get_bounding_rect()).copy()
    lw = int(w * 0.84)
    logo = pg.transform.smoothscale(logo, (lw, round(logo.get_height() * lw / logo.get_width())))
    art.blit(logo, ((w - lw) // 2, int(h * 0.06)))
    return art


def store_art():
    written = []
    hero = _staged(6.0, 260, 420, 520)
    written.append(_save(_crop(hero, 6.0, (g.WIDTH / 2 - 40, 470), SIZES["hero"]), "hero-16x9", "hero"))
    near = _staged(4.0, 170, 400, 500)
    poster = _crop(near, 4.0, (g.WIDTH / 2 - 60, 720 - 270), SIZES["poster"])
    written.append(_save(_titled(poster), "poster-2x3", "poster"))
    box = _crop(near, 4.0, (g.WIDTH / 2 - 60, 720 - 270), SIZES["box"])
    written.append(_save(_titled(box), "box-1x1", "box"))
    gfx.set_scale(1.0)
    import build_msix
    written.append(_save(build_msix._icon_art()(300), "tile-icon-300", "tile"))
    return written


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:] or ["screenshots", "art"]
    if "screenshots" in only:
        for path in screenshots():
            print(path)
    if "art" in only:
        sys.path.insert(0, str(ROOT / "tools"))
        for path in store_art():
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
