"""Does the controller pull players towards the band?  (roadmap 5.5, 5.6)

    python -m phantom.dda.evaluate --skill results/phase05 --out results/phase05

New players from all five families each play every condition on the *same*
world seeds, so conditions differ only in the controller:

* ``off``        -- the shipped game.  The A of the A/B test (5.6).
* ``feedback``   -- the flow controller.
* ``predictive`` -- the flow controller plus the skill regressor's early kick.

The roadmap's test is that the spread of outcomes across players shrinks.
Reported per condition: the across-player standard deviation of survival and
of hit rate, with a player-bootstrap CI on its ratio to ``off`` (the same
players in both, so the resampling is paired); how often a run lands inside
the band; and per-family distributions and mean offsets, since a controller
that shrinks the spread by making everyone's game equally easy would pass a
variance test and fail the point of it.

One trap is reported rather than hidden: runs are capped at three minutes, and
a controller that eases weak players can shrink the *survival* spread simply by
pushing more runs into the cap.  The capped fraction sits next to every
survival number.
"""

import argparse
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from phantom.dda.dataset import run_session

CONDITIONS = ("off", "feedback", "predictive")
SEED_BASE = 7_000_000
PROFILE_SEED_BASE = 2000


def make_controller(condition, skill_dir):
    if condition == "off":
        return None
    from phantom.dda.controller import FlowController
    return FlowController.from_results(skill_dir, predictive=(condition == "predictive"))


def _task(task):
    condition, profile, seed, skill_dir = task
    row = run_session(profile, seed, dda=make_controller(condition, skill_dir))
    row["condition"] = condition
    return row


def _player_means(rows):
    by_player = {}
    for r in rows:
        by_player.setdefault(r["player_id"], []).append(r)
    return {pid: {"family": rs[0]["family"],
                  "seconds": statistics.fmean(r["seconds"] for r in rs),
                  "hits_per_min": statistics.fmean(r["hits_per_min"] for r in rs),
                  "offset": statistics.fmean(r["mean_offset"] for r in rs)}
            for pid, rs in by_player.items()}


def _sd_ratio_ci(means, off, metric, resamples=2000, seed=0):
    ids = sorted(set(means) & set(off))
    a = np.array([means[i][metric] for i in ids])
    b = np.array([off[i][metric] for i in ids])
    rng = np.random.default_rng(seed)
    ratios = []
    for _ in range(resamples):
        idx = rng.integers(0, len(ids), len(ids))
        sd_b = b[idx].std(ddof=1)
        if sd_b > 0:
            ratios.append(a[idx].std(ddof=1) / sd_b)
    return [float(np.percentile(ratios, 2.5)), float(np.percentile(ratios, 97.5))]


def _quartiles(values):
    q = np.percentile(values, [25, 50, 75])
    return {"q1": float(q[0]), "median": float(q[1]), "q3": float(q[2])}


def summarise(rows, band):
    conditions = [c for c in CONDITIONS if any(r["condition"] == c for r in rows)]
    means = {c: _player_means([r for r in rows if r["condition"] == c]) for c in conditions}
    summary = {"band": band, "conditions": {}}
    for c in conditions:
        rs = [r for r in rows if r["condition"] == c]
        m = means[c]
        entry = {
            "sessions": len(rs),
            "players": len(m),
            "capped_fraction": sum(not r["died"] for r in rs) / len(rs),
            "in_band_fraction": sum(band["low"] <= r["hits_per_min"] <= band["high"]
                                    for r in rs) / len(rs),
            "survival_sd": float(np.std([p["seconds"] for p in m.values()], ddof=1)),
            "hits_sd": float(np.std([p["hits_per_min"] for p in m.values()], ddof=1)),
            "families": {},
        }
        if c != "off" and "off" in means:
            off = summary["conditions"]["off"]
            entry["survival_sd_ratio"] = entry["survival_sd"] / off["survival_sd"]
            entry["survival_sd_ratio_ci"] = _sd_ratio_ci(m, means["off"], "seconds")
            entry["hits_sd_ratio"] = entry["hits_sd"] / off["hits_sd"]
            entry["hits_sd_ratio_ci"] = _sd_ratio_ci(m, means["off"], "hits_per_min")
        for family in sorted({p["family"] for p in m.values()}):
            fam = [p for p in m.values() if p["family"] == family]
            entry["families"][family] = {
                "seconds": _quartiles([p["seconds"] for p in fam]),
                "hits_per_min": _quartiles([p["hits_per_min"] for p in fam]),
                "mean_offset": statistics.fmean(p["offset"] for p in fam),
            }
        summary["conditions"][c] = entry
    return summary


def run(skill_dir, out_dir, per_family=20, sessions=3, conditions=CONDITIONS, jobs=5):
    from phantom.players.archetypes import sample_profiles

    skill_dir, out = Path(skill_dir), Path(out_dir)
    band = json.loads((skill_dir / "skill.json").read_text(encoding="utf-8"))["flow_band"]
    profiles = sample_profiles(per_family=per_family, seed_base=PROFILE_SEED_BASE)
    tasks = [(c, p, SEED_BASE + i * 10 + k, str(skill_dir))
             for c in conditions for i, p in enumerate(profiles) for k in range(sessions)]
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(_task, tasks))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "dda_sessions.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    summary = summarise(rows, band)
    summary["protocol"] = {"per_family": per_family, "sessions": sessions,
                           "conditions": list(conditions), "seed_base": SEED_BASE,
                           "profile_seed_base": PROFILE_SEED_BASE,
                           "wall_seconds": round(time.perf_counter() - start, 1)}
    (out / "dda_eval.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _main(argv=None):
    ap = argparse.ArgumentParser(description="A/B test the DDA controller.")
    ap.add_argument("--skill", default="results/phase05")
    ap.add_argument("--out", default="results/phase05")
    ap.add_argument("--per-family", type=int, default=20)
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--jobs", type=int, default=5)
    args = ap.parse_args(argv)

    summary = run(args.skill, args.out, args.per_family, args.sessions,
                  tuple(args.conditions.split(",")), args.jobs)
    band = summary["band"]
    print(f"band {band['low']:.2f}-{band['high']:.2f} hits/min; "
          f"{summary['protocol']['wall_seconds']}s")
    for c, e in summary["conditions"].items():
        line = (f"  {c:10s} survival SD {e['survival_sd']:6.2f}s  hits SD {e['hits_sd']:5.2f}  "
                f"in band {e['in_band_fraction']:.0%}  capped {e['capped_fraction']:.0%}")
        if "survival_sd_ratio" in e:
            lo, hi = e["survival_sd_ratio_ci"]
            hlo, hhi = e["hits_sd_ratio_ci"]
            line += (f"  | SD ratio survival {e['survival_sd_ratio']:.2f} [{lo:.2f}, {hi:.2f}]"
                     f"  hits {e['hits_sd_ratio']:.2f} [{hlo:.2f}, {hhi:.2f}]")
        print(line)
        for family, f in e["families"].items():
            print(f"      {family:9s} survival median {f['seconds']['median']:6.1f}s  "
                  f"hits median {f['hits_per_min']['median']:5.2f}  offset {f['mean_offset']:+.2f}")


if __name__ == "__main__":
    _main()
