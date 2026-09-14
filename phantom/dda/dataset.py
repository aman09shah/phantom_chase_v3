"""Early-run features and later-run pressure, for the skill regressor (roadmap 5.2).

    python -m phantom.dda.dataset --out data/dda

Each session is a scripted player on the shipped difficulty (no DDA) for up to
three minutes.  At ``EARLY_SECONDS`` the tracker's features are frozen; the
target is hits per minute over the rest of the run -- what a controller would
want to know about this player, predicted from what it could have seen by then.

The players are new: profile seeds from ``PROFILE_SEED_BASE``, disjoint from the
Phase 04 players and from the 5.1 signal study, on a fresh pool of world seeds.
"""

import argparse
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

EARLY_SECONDS = 30
CAP_FRAMES = 10_800           # 3 minutes; a 60 s cap censored most Phase 04 runs
MIN_LATE_SECONDS = 15         # a later window shorter than this has no usable rate
SEED_BASE = 6_000_000
PROFILE_SEED_BASE = 1000


def run_session(profile, seed, dda=None, cap_frames=CAP_FRAMES, early_seconds=EARLY_SECONDS,
                level_dda=None):
    """Play one session and summarise it.

    ``dda`` is an optional threat controller (5.4), ``level_dda`` an optional
    level controller (6.3).
    """
    from phantom.dda.signals import RunTracker
    from phantom.players.archetypes import ALL_ABILITIES, ArchetypePlayer
    from phantom.runner import make_sim
    from phantom.seeding import set_seed

    set_seed(seed)
    sim = make_sim(ALL_ABILITIES)
    sim.dda = dda
    sim.level_dda = level_dda
    sim.reset()
    tracker = RunTracker()
    tracker.observe(sim)
    player = ArchetypePlayer(profile)

    early, early_hits, offsets, level_offsets, died = None, 0, [], [], False
    for step in range(cap_frames):
        events = sim.step(1 / 60, player(sim, step))
        tracker.observe(sim)
        if tracker.frames == early_seconds * 60:
            early, early_hits = tracker.features(), tracker.hits
        if step % 60 == 0:
            offsets.append(sim.dda_offset)
            level_offsets.append(sim.world.difficulty_offset)
        if events["died"]:
            died = True
            break

    seconds = tracker.frames / 60
    late_seconds = seconds - early_seconds
    late_rate = None
    if early is not None and late_seconds >= MIN_LATE_SECONDS:
        late_rate = (tracker.hits - early_hits) / (late_seconds / 60)
    return {
        "player_id": profile.player_id, "family": profile.family, "seed": seed,
        "seconds": round(seconds, 3), "died": died, "hits": tracker.hits,
        "hits_per_min": tracker.hits / max(tracker.minutes, 1e-9),
        "early": early, "late_hits_per_min": late_rate,
        "mean_offset": statistics.fmean(offsets) if offsets else 0.0,
        "mean_level_offset": statistics.fmean(level_offsets) if level_offsets else 0.0,
    }


def _session_task(task):
    profile, seed = task
    return run_session(profile, seed)


def collect(out_dir, per_family=30, sessions=3, jobs=5, seed_base=SEED_BASE,
            profile_seed_base=PROFILE_SEED_BASE):
    from phantom.players.archetypes import sample_profiles

    profiles = sample_profiles(per_family=per_family, seed_base=profile_seed_base)
    tasks = [(profile, seed_base + i * 10 + k)
             for i, profile in enumerate(profiles) for k in range(sessions)]
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(_session_task, tasks))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "sessions.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    (out / "meta.json").write_text(json.dumps({
        "per_family": per_family, "sessions": sessions, "cap_frames": CAP_FRAMES,
        "early_seconds": EARLY_SECONDS, "seed_base": seed_base,
        "profile_seed_base": profile_seed_base,
        "wall_seconds": round(time.perf_counter() - start, 1)}, indent=2), encoding="utf-8")
    return rows


def load_sessions(root):
    with open(Path(root) / "sessions.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Record sessions for the DDA skill regressor.")
    ap.add_argument("--out", default="data/dda")
    ap.add_argument("--per-family", type=int, default=30)
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=5)
    args = ap.parse_args(argv)
    rows = collect(args.out, args.per_family, args.sessions, args.jobs)
    usable = sum(r["late_hits_per_min"] is not None for r in rows)
    print(f"{len(rows)} sessions -> {args.out}; {usable} usable for regression; "
          f"capped {sum(not r['died'] for r in rows)}")
    return rows


if __name__ == "__main__":
    _main()
