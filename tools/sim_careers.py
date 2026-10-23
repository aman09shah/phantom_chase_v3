"""Simulated careers: scripted players start from an empty save and play run after run.

    python tools/sim_careers.py                       # 5 play styles x 8 players x 6 runs
    python tools/sim_careers.py --players 4 --runs 3 --json out.json
    python tools/sim_careers.py --set HAZARD_START_S=25 --set "BARRIER_START_S=(4, 8)"

Moves earned in a run carry into the next, as in the game; nothing is bought.
For each run number it reports how long runs last and how far they get, what
ends them, when each move unlocks, and when each threat is first met - so a
balance change can be checked against every play style in a minute.

The players are the capstone's scripted archetypes: stand-ins for people, good
for seeing where the design pushes, not for predicting how people will play.
"""

import argparse
import ast
import json
import os
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phantom.headless import game
from phantom.players.archetypes import FAMILIES, make_player
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase.hunter import HunterController

FPS = 60
NEAR_PX = game.WIDTH // 2       # a threat counts as met once it is this close ahead or behind


def threats_in_view(sim):
    """The threats the player can see this step, by name."""
    seen = set()
    x = sim.player.world_x
    for obs in sim.world.obstacles:
        if obs.active and abs(obs.x - x) < NEAR_PX:
            seen.add("walls" if obs.otype == "barrier" else "spikes")
    if any(abs(gate.x - x) < NEAR_PX for gate in sim.world.lasers):
        seen.add("laser_gate")
    if sim.cyber_gun is not None and sim.cyber_gun.active:
        seen.add("cyber_gun")
    if sim.heli_bomber is not None and sim.heli_bomber.active:
        seen.add("heli_bomber")
    if sim.enemy is not None and sim.enemy.current_ability:
        seen.add(f"phantom_{sim.enemy.current_ability}")
    return seen


def play_run(sim, player, max_steps):
    """One run to death or the cap.  Returns what happened in it."""
    sim.reset()
    met, unlocked = {}, {}
    died = False
    perfect = 0
    breaks = Counter()
    for step in range(1, max_steps + 1):
        events = sim.step(1 / FPS, player(sim, step))
        perfect += bool(events["perfect"])
        combo = events.get("combo")
        if combo and combo[0] == "lost":
            breaks[combo[1]] += 1
        t = round(sim.game_time, 2)
        for move in events["unlocked"]:
            unlocked[move] = t
        for threat in threats_in_view(sim):
            met.setdefault(threat, t)
        if events["died"]:
            died = True
            break
    return {
        "seconds": round(sim.game_time, 2),
        "metres": round(sim.player.distance / game.PX_PER_M, 1),
        "died": died,
        "cause": (sim.player.last_hurt_by or "unknown") if died else "survived",
        "unlocked": unlocked,
        "met": met,
        # What the run earned and how its combo went, for the combo and the shop's prices
        "coins": sim.player.coins,                  # banked at the end of the run
        "coins_collected": sim.player.coins_collected,
        "best_combo": sim.player.best_combo,
        "breaks": dict(breaks),                     # combos lost, by 'hit' or 'clock'
        "score": sim.score,
        "perfect": perfect,
        "district": sim.district + 1,
        # ...and the rest of what the missions read (Game._track_run)
        "stuns": sim.enemy.stun_count if sim.enemy is not None else 0,
        "pads": sim.pads_taken,
        "vent_s": sim.vent_frames // FPS,
        "powerups": sim.powerups_taken,
        "smashes": sim.bulkheads_broken,
    }


def career(family, index, runs, max_steps, move_unlocks, overrides=None, owned=None, chaser="scripted"):
    """One scripted player's first *runs* runs, carrying earned moves between them.

    *overrides* sets tuning constants first (in this process: workers do not
    inherit the parent's).
    """
    for name, value in (overrides or {}).items():
        if not hasattr(game, name):
            raise ValueError(f"no tuning constant {name}")
        setattr(game, name, value)
    owned = dict(owned or {})
    player = make_player(family, index)
    results = []
    for run in range(runs):
        set_seed(10_000 * (index + 1) + run)
        sim = make_sim(owned)
        sim.move_unlocks = tuple(move_unlocks)
        if chaser == "hunter":
            sim.controller_factory = lambda: HunterController(game.ChaserEnemy.ACTIONS)
        result = play_run(sim, player, max_steps)
        for move in result["unlocked"]:
            owned[move] = max(1, int(owned.get(move, 0)))
        result.update(family=family, player=index, run=run + 1, owned_after=sorted(k for k, v in owned.items() if v))
        results.append(result)
    return results


def summarise(results, runs):
    lines = []
    by_run = defaultdict(list)
    for r in results:
        by_run[r["run"]].append(r)
    moves = list(game.Player.MOVE_FLAGS)
    lines.append(f"{'run':>3} {'median s':>9} {'median m':>9}  "
                 + "  ".join(f"{m + ' by now':>18}" for m in moves) + "   top causes of death")
    for run in range(1, runs + 1):
        rs = by_run[run]
        owned = [sum(move in r["owned_after"] for r in rs) / len(rs) for move in moves]
        causes = Counter(r["cause"] for r in rs).most_common(3)
        lines.append(f"{run:>3} {statistics.median(r['seconds'] for r in rs):>9.0f} "
                     f"{statistics.median(r['metres'] for r in rs):>9.0f}  "
                     + "  ".join(f"{share:>18.0%}" for share in owned)
                     + "   " + ", ".join(f"{c} {n}" for c, n in causes))

    firsts_m = sorted(r["metres"] for r in results if r["run"] == 1)
    cuts = statistics.quantiles(firsts_m, n=10) if len(firsts_m) > 1 else firsts_m * 9
    lines.append("\nfirst-run distance percentiles (m): "
                 + "  ".join(f"p{10 * (i + 1)} {cut:.0f}" for i, cut in enumerate(cuts)))

    lines.append("\nfirst run, by play style: median seconds / metres, and when each threat is first met (median s, share met)")
    firsts = [r for r in results if r["run"] == 1]
    threats = sorted({t for r in firsts for t in r["met"]})
    lines.append(f"{'style':>9} {'s':>5} {'m':>5}  " + "  ".join(f"{t[:14]:>14}" for t in threats))
    for family in FAMILIES:
        rs = [r for r in firsts if r["family"] == family]
        if not rs:
            continue
        cells = []
        for t in threats:
            times = [r["met"][t] for r in rs if t in r["met"]]
            cells.append(f"{statistics.median(times):>6.0f}s {len(times) / len(rs):>4.0%}" if times else f"{'-':>14}")
        lines.append(f"{family:>9} {statistics.median(r['seconds'] for r in rs):>5.0f} "
                     f"{statistics.median(r['metres'] for r in rs):>5.0f}  " + "  ".join(f"{c:>14}" for c in cells))
    return "\n".join(lines)


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--players", type=int, default=8, help="players per play style")
    ap.add_argument("--runs", type=int, default=6, help="runs per career")
    ap.add_argument("--max-seconds", type=float, default=300)
    ap.add_argument("--unlocks", help="override distances, e.g. double_jump=150,dash=350,shoot=600, or none")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="override a tuning constant for this run, e.g. HELI_APPEARS_S=45")
    ap.add_argument("--chaser", choices=("scripted", "hunter"), default="scripted",
                    help="the Phantom's driver: the scripted rules (Rookie) or the learned chaser (Hunter)")
    ap.add_argument("--owned", help="start every career owning these levels, e.g. double_jump=2,dash=1")
    ap.add_argument("--json", help="write every run's result here")
    args = ap.parse_args(argv)

    move_unlocks = game.MOVE_UNLOCKS_M
    if args.unlocks == "none":
        move_unlocks = ()
    elif args.unlocks:
        move_unlocks = tuple((k, float(v)) for k, v in (item.split("=") for item in args.unlocks.split(",")))
    overrides = {name: ast.literal_eval(value) for name, value in (item.split("=", 1) for item in args.set)}
    max_steps = int(args.max_seconds * FPS)
    owned = {k: int(v) for k, v in (item.split("=") for item in args.owned.split(","))} if args.owned else None
    jobs = [(family, index, args.runs, max_steps, move_unlocks, overrides, owned, args.chaser)
            for family in FAMILIES for index in range(args.players)]
    with ProcessPoolExecutor(max_workers=max(1, min(8, (os.cpu_count() or 2) - 2))) as pool:   # a laptop stays usable
        results = [r for rs in pool.map(career, *zip(*jobs)) for r in rs]
    print(f"unlocks: {', '.join(f'{m} at {d:g} m' for m, d in move_unlocks) or 'none'}")
    print(f"chaser: {args.chaser}")
    print(f"owned from the start: {owned or 'nothing'}")
    print(f"tuning: {overrides or 'as shipped'}\n")
    print(summarise(results, args.runs))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    _main()
