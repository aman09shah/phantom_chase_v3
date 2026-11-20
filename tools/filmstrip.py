"""Consecutive frames of a real run, cropped to the player: the animation, as a strip.

    python tools/filmstrip.py OUT.png                    # 16 frames from 12s in
    python tools/filmstrip.py OUT.png --start 20 --every 3 --zoom 6
    python tools/filmstrip.py OUT.png --character courier --press jump@2:14,dash@40 --frames 64

golden_frames renders unrelated stills with the clock frozen, which is the right tool
for "did this change what the game looks like".  It is the wrong tool for "does the
character animate well", because every frame it captures is a different moment.  This
steps the sim one frame at a time and crops the same window around the player, so what
comes out is what a player actually sees.

Each frame is labelled with the physics behind it -- vertical speed, whether the player
is standing on something, and how far it has run.  That label is how the pose strobe was
found: the player was being reported airborne on every other frame while cruising along
flat ground, which flipped its pose between the ground and air poses about thirty times a
second and made every character design look cheap.  Read the G column before blaming the
artwork.
"""

import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LOADOUT = {"shoot": 3, "dash": 3, "double_jump": 1, "armor_level": 2}
CROP_W, CROP_H = 76, 80


def presses(script):
    """'jump@2:14,dash@40' -> {tick: keys held}: the jump key held for 14 ticks from the strip's
    2nd, the dash key tapped at its 40th.  Ticks count from the strip's first frame."""
    from phantom.players.archetypes import K_DASH, K_JUMP, K_SHOOT
    keys = {'jump': K_JUMP, 'dash': K_DASH, 'shoot': K_SHOOT}
    held = {}
    for item in filter(None, script.split(',')):
        move, at = item.split('@')
        start, _, hold = at.partition(':')
        for t in range(int(start), int(start) + int(hold or 1)):
            held.setdefault(t, set()).add(keys[move])
    return held


def strip(out, start, frames, every, zoom, style, seed, character=None, press=""):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    out = Path(out).resolve()
    from phantom_chase import paths
    paths.scratch("filmstrip_")                         # a fresh save; no real one read or written

    from phantom.headless import game as g
    from phantom.players.archetypes import make_player
    from phantom.seeding import set_seed

    pg = g.pygame
    clock = {"ticks": 0}
    pg.time.get_ticks = lambda: clock["ticks"]

    random.seed(2024)
    g.VFX_RNG.seed(2024)
    game = g.Game()
    game._save = lambda *a, **k: None
    game.owned_abilities.update(LOADOUT)
    set_seed(seed)
    game.start_game()
    game.state = g.STATE_PLAYING
    if character:
        game.sim.player.character = character
    policy = make_player(style, 3)
    script = presses(press) if press else None
    from phantom.nulls import Keys

    frame = 0
    while frame < int(start * 60):
        if game.sim.step(1 / 60, policy(game.sim, frame))["died"]:
            raise SystemExit(f"died at frame {frame}, before the strip starts")
        frame += 1

    shots = []
    for i in range(frames * every):
        keys = Keys(script.get(i, ())) if script is not None else policy(game.sim, frame)
        if game.sim.step(1 / 60, keys)["died"]:
            break
        frame += 1
        if i % every:
            continue
        clock["ticks"] = frame * 1000 // 60
        game.draw()
        p = game.sim.player
        cx = int(p.world_x - game.sim.camera.get_x())
        rect = pg.Rect(cx - CROP_W // 2, int(p.y) - CROP_H + 10, CROP_W, CROP_H)
        shots.append((frame, g.screen.subsurface(rect.clamp(g.screen.get_rect())).copy(),
                      round(p.vy, 2), p.on_ground, round(p.world_x, 1)))

    pad, label_h = 6, 18
    font = pg.font.SysFont("consolas", 12)
    cols = min(8, len(shots))
    rows = (len(shots) + cols - 1) // cols
    sheet = pg.Surface((cols * (CROP_W * zoom + pad) + pad,
                        rows * (CROP_H * zoom + label_h + pad) + pad))
    sheet.fill((14, 15, 24))
    for i, (f, shot, vy, on_ground, world_x) in enumerate(shots):
        x = pad + (i % cols) * (CROP_W * zoom + pad)
        y = pad + (i // cols) * (CROP_H * zoom + label_h + pad)
        sheet.blit(pg.transform.scale(shot, (CROP_W * zoom, CROP_H * zoom)), (x, y))
        tag = f"f{f} vy{vy:+.1f}{' G' if on_ground else ' .'} x{world_x:.0f}"
        sheet.blit(font.render(tag, True, (150, 165, 200)), (x, y + CROP_H * zoom + 2))
    pg.image.save(sheet, str(out))
    print(f"{len(shots)} frames -> {out}  {sheet.get_size()}")


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", help="where to write the strip")
    ap.add_argument("--start", type=float, default=12.0, help="seconds into the run to start")
    ap.add_argument("--frames", type=int, default=16, help="how many to show")
    ap.add_argument("--every", type=int, default=1, help="show one frame in this many")
    ap.add_argument("--zoom", type=int, default=4)
    ap.add_argument("--style", default="cautious", help="which scripted player drives")
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--character", help="who runs (skins.SKINS); the droid by default")
    ap.add_argument("--press", default="", help="moves pressed instead of the bot's in the strip, "
                    "as move@tick[:ticks held], e.g. jump@2:14,dash@40")
    args = ap.parse_args(argv)
    strip(args.out, args.start, args.frames, args.every, args.zoom, args.style, args.seed, args.character, args.press)


if __name__ == "__main__":
    _main()
