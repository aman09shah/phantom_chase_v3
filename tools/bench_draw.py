"""How long each screen takes to draw, measured headless.

    python tools/bench_draw.py                 # a table of mean and p95 ms per screen
    python tools/bench_draw.py --json out.json

The frame budget at 60 fps is 16.7 ms. The browser build runs Python compiled to
WebAssembly, which is slower than native, so treat these desktop numbers as a
floor and keep plenty of headroom under the budget.

A fixed seed, player and loadout, so two runs draw the same frames and the
numbers compare across changes.
"""

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BUDGET_MS = 1000 / 60
LOADOUT = {"shoot": 2, "dash": 2, "double_jump": 1, "armor_level": 2}
PLAY_MARKS_S = (5, 35, 65)


def run(frames=120):
    # A fresh save in a temporary folder: a new player's menus, and the real
    # save file is never read or written.
    os.chdir(tempfile.mkdtemp(prefix="bench_draw_"))
    from phantom.headless import game as g
    from phantom.players.archetypes import make_player
    from phantom.seeding import set_seed

    G = g.Game()
    G._save = lambda *args, **kwargs: None
    results = {}

    def measure(label):
        times = []
        for _ in range(frames):
            start = time.perf_counter()
            G.draw()
            times.append((time.perf_counter() - start) * 1000)
        times.sort()
        results[label] = {"mean_ms": round(statistics.fmean(times), 2),
                          "p95_ms": round(times[max(0, int(0.95 * len(times)) - 1)], 2)}

    G.state = g.STATE_MENU
    G._menu_enter_time = time.time() - 10
    G._first_menu_visit = False
    measure("main menu")

    G.owned_abilities.update(LOADOUT)
    set_seed(1234)
    G.start_game()
    G.state = g.STATE_PLAYING
    player = make_player("cautious", 3)
    frame = 0
    for mark in PLAY_MARKS_S:
        while frame < mark * 60:
            if G.sim.step(1 / 60, player(G.sim, frame))["died"]:
                break
            frame += 1
        measure(f"gameplay at {mark} s")

    G.state = g.STATE_PAUSED
    measure("pause")
    G._game_over()
    measure("game over")
    G.restart_game()
    G.resume_game()                    # the countdown now follows a pause or a continue
    G._countdown_start = time.time() - 1.2
    measure("countdown")
    G.open_shop()
    measure("shop")
    G.open_guide()
    measure("guide")
    return results


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--json", help="also write the results here")
    args = ap.parse_args(argv)
    out = Path(args.json).resolve() if args.json else None
    results = run(args.frames)
    print(f"{'screen':22s} {'mean ms':>8s} {'p95 ms':>8s}   (budget {BUDGET_MS:.1f} ms at 60 fps)")
    for label, r in results.items():
        flag = "  over budget" if r["p95_ms"] > BUDGET_MS else ""
        print(f"{label:22s} {r['mean_ms']:8.2f} {r['p95_ms']:8.2f}{flag}")
    if out:
        out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"wrote {out}")
    return results


if __name__ == "__main__":
    _main()
