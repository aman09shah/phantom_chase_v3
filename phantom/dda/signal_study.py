"""Roadmap 5.1: which per-player performance signal is stable enough to call skill?

The Phase 04 telemetry cannot answer this: sessions were capped at 60 s and most
hit the cap.  Here the cap is 3 minutes, and each candidate signal gets an
ICC(1): the share of its variance that lies *between* players rather than between
one player's sessions.  A skill signal has to be a property of the player, or a
controller cannot tune anything to it.

    python -m phantom.dda.signal_study --out results/phase05

Players (profile seeds from 500) and world seeds (from 5,000,000) are disjoint
from every other stage.  Writes ``signal_study.json``: every session, the ICCs,
per-family means and trait correlations.
"""

import argparse
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

CAP = 10_800            # 3 minutes at 60 fps
SESSIONS = 3
PER_FAMILY = 8
PROFILE_SEED_BASE = 500
SEED_BASE = 5_000_000
METRICS = ("seconds", "hits_per_min", "distance_per_min", "coins_per_min")
TRAITS = ("reaction", "lookahead", "jump_hold")


def play(task):
    from phantom.nulls import CountingSound
    from phantom.players.archetypes import ALL_ABILITIES, ArchetypePlayer
    from phantom.runner import make_sim
    from phantom.seeding import set_seed

    index, profile, session = task
    set_seed(SEED_BASE + index * 10 + session)
    sim = make_sim(ALL_ABILITIES, sound=CountingSound())
    sim.reset()
    player = ArchetypePlayer(profile)
    hits, previous, frames, died = 0, sim.player.health, 0, False
    for step in range(CAP):
        events = sim.step(1 / 60, player(sim, step))
        frames += 1
        if sim.player.health < previous:
            hits += 1
        previous = sim.player.health
        if events["died"]:
            died = True
            break
    minutes = frames / 3600
    return {"player_id": profile.player_id, "family": profile.family, "session": session,
            "seconds": frames / 60, "died": died, "hits_per_min": hits / minutes,
            "distance_per_min": sim.player.distance / minutes,
            "coins_per_min": sim.player.coins / minutes, "traits": profile.traits}


def icc1(groups):
    """One-way random-effects ICC(1) for equal-sized groups."""
    k = len(groups[0])
    grand = statistics.fmean(v for g in groups for v in g)
    means = [statistics.fmean(g) for g in groups]
    msb = k * sum((m - grand) ** 2 for m in means) / (len(groups) - 1)
    msw = sum((v - m) ** 2 for g, m in zip(groups, means) for v in g) / (len(groups) * (k - 1))
    return (msb - msw) / (msb + (k - 1) * msw) if (msb + (k - 1) * msw) else float("nan")


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=v.__getitem__)
        r = [0.0] * len(v)
        for rank, i in enumerate(order):
            r[i] = rank
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def run(out_dir, jobs=5):
    from phantom.players.archetypes import sample_profiles

    profiles = sample_profiles(per_family=PER_FAMILY, seed_base=PROFILE_SEED_BASE)
    tasks = [(i, p, s) for i, p in enumerate(profiles) for s in range(SESSIONS)]
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(play, tasks))

    by_player = {}
    for r in rows:
        by_player.setdefault(r["player_id"], []).append(r)
    players = list(by_player.values())
    summary = {
        "sessions": len(rows),
        "capped": sum(not r["died"] for r in rows),
        "seconds": round(time.perf_counter() - start, 1),
        "icc1": {m: icc1([[r[m] for r in ps] for ps in players]) for m in METRICS},
        "family_means": {fam: {m: statistics.fmean(r[m] for r in rows if r["family"] == fam)
                               for m in METRICS}
                         for fam in sorted({r["family"] for r in rows})},
        "trait_spearman": {f"{t}_vs_{m}": spearman([ps[0]["traits"][t] for ps in players],
                                                   [statistics.fmean(r[m] for r in ps)
                                                    for ps in players])
                           for t in TRAITS for m in ("seconds", "hits_per_min")},
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "signal_study.json").write_text(json.dumps({**summary, "rows": rows}, indent=1),
                                           encoding="utf-8")
    return summary


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="results/phase05")
    ap.add_argument("--jobs", type=int, default=5)
    args = ap.parse_args(argv)
    s = run(args.out, args.jobs)
    print(f"{s['sessions']} sessions in {s['seconds']:.0f}s; capped {s['capped']}/{s['sessions']}")
    print("\nICC(1): share of variance between players (higher = a stable trait)")
    for m, value in s["icc1"].items():
        print(f"  {m:18s} {value:6.3f}")
    print("\nper-family mean")
    for fam, means in s["family_means"].items():
        print(f"  {fam:9s} " + "  ".join(f"{m}={v:7.2f}" for m, v in means.items()))
    print("\nSpearman: trait vs player-mean metric")
    for name, rho in s["trait_spearman"].items():
        print(f"  {name:28s} rho={rho:+.3f}")


if __name__ == "__main__":
    _main()
