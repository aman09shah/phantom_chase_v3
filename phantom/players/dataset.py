"""The player-modelling dataset (roadmap 4.2-4.4).

The task (4.3): at frame *t*, given the last ``WINDOW`` frames of what the
player could see plus the actions they took, predict the first action the
player starts in frames ``t+1 .. t+HORIZON`` -- none, jump, dash or shoot.

* ``HORIZON`` is 15 frames, 0.25 s.  The chaser decides every 4 frames, so
  that is several decisions of warning: enough to act on, short enough that
  the answer is about this moment rather than the player's habits in general.
* ``WINDOW`` is 30 frames, 0.5 s, of history, *including the player's own past
  actions*.  Those are fair inputs -- the chaser saw that dash happen.  Keys
  are not; see :mod:`phantom.players.perception`.

The split (4.4) is by **player**.  Windows from one session overlap heavily and
one player's frames resemble each other, so a random-frame split would put
near-copies of test windows into training and report an accuracy that means
nothing.  On top of that, one whole family is held out of training, which asks
the harder question: does a model of these players transfer to a different
*kind* of player?

    python -m phantom.players.dataset --out data/telemetry
"""

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from phantom.players.archetypes import FAMILIES, ArchetypePlayer, sample_profiles
from phantom.players.perception import PERCEPTION_FIELDS
from phantom.players.telemetry import EVENTS, index_row, load_session, record_episode

LABELS = ("none",) + EVENTS          # class c > 0 is event channel c - 1
# If two actions start on the same frame, the one that matters most to the
# chaser wins: a dash makes the player fast and invincible, a shot stuns.
PRIORITY = (2, 3, 1)                 # dash, shoot, jump
INPUT_FIELDS = PERCEPTION_FIELDS + tuple(f"past_{e}" for e in EVENTS)
EVENT_OFFSET = len(PERCEPTION_FIELDS)

WINDOW = 30
HORIZON = 15
STRIDE = 8                           # frames between samples; windows overlap anyway

# World seeds for recording, disjoint from the chaser experiments' pools
# (training 0+, evaluation 1,000,000+, learning curves 2,000,000+).
SEED_BASE = 3_000_000

# Fixed before any model was trained.  The panicker is the family whose
# behaviour is least like the others -- everything at once, triggered by the
# chaser -- so it is the honest transfer test rather than an easy one.
HOLDOUT_FAMILY = "panicker"


# ---------------------------------------------------------------------------
# collection
# ---------------------------------------------------------------------------

def collect(out_dir, per_family=30, sessions=2, families=None, max_steps=3600,
            seed_base=SEED_BASE, profile_seed_base=0, on_progress=print):
    """Record ``sessions`` episodes for each of ``per_family`` players per family."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    profiles = sample_profiles(families, per_family, profile_seed_base)
    index = []
    start = time.perf_counter()
    for i, profile in enumerate(profiles):
        player = ArchetypePlayer(profile)
        for k in range(sessions):
            seed = seed_base + i * 100 + k
            session_id = f"{profile.player_id}-s{k}"
            recorder = record_episode(player, seed, session_id, profile.player_id,
                                      profile.family, max_steps)
            rel = Path(profile.player_id) / f"s{k}.npz"
            recorder.save(out / rel, traits=profile.traits)
            index.append(index_row(recorder, rel))
        if on_progress and (i + 1) % max(1, len(profiles) // 10) == 0:
            on_progress(f"  {i + 1}/{len(profiles)} players  "
                        f"({time.perf_counter() - start:.0f}s)")
    with open(out / "index.jsonl", "w", encoding="utf-8") as f:
        for row in index:
            f.write(json.dumps(row) + "\n")
    (out / "profiles.json").write_text(
        json.dumps({p.player_id: {"family": p.family, "seed": p.seed, "traits": p.traits}
                    for p in profiles}, indent=2), encoding="utf-8")
    return index


def load_index(root):
    with open(Path(root) / "index.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------------------
# labels and windows
# ---------------------------------------------------------------------------

def frame_classes(events):
    """The class of the action starting on each frame, 0 where none does."""
    classes = np.zeros(len(events), dtype=np.int64)
    for cls in reversed(PRIORITY):           # lowest priority first; higher overwrite
        classes[events[:, cls - 1] > 0] = cls
    return classes


def label_frames(events, horizon=HORIZON):
    """Label each frame with the first action starting in ``(t, t + horizon]``.

    Frames whose whole horizon is not recorded get -1: a session that ends
    three frames later cannot say "nothing happened in the next fifteen".
    """
    n = len(events)
    classes = frame_classes(events)
    next_event = np.empty(n, dtype=np.int64)
    upcoming = n
    for t in range(n - 1, -1, -1):
        next_event[t] = upcoming
        if classes[t]:
            upcoming = t

    frames = np.arange(n)
    labels = np.full(n, -1, dtype=np.int64)
    complete = frames + horizon <= n - 1
    labels[complete] = 0
    soon = complete & (next_event - frames <= horizon)
    labels[soon] = classes[next_event[soon]]
    return labels


def session_windows(session, window=WINDOW, horizon=HORIZON, stride=STRIDE):
    """(inputs, labels) for one session: inputs ``(n, window, len(INPUT_FIELDS))``.

    Each window ends *at* its decision frame and contains nothing after it.
    """
    inputs = np.concatenate([session.features, session.events.astype(np.float32)], axis=1)
    labels = label_frames(session.events, horizon)
    ends = np.arange(window - 1, len(labels), stride)
    ends = ends[labels[ends] >= 0]
    if not len(ends):
        return (np.zeros((0, window, inputs.shape[1]), dtype=np.float32),
                np.zeros(0, dtype=np.int64))
    rows = ends[:, None] - np.arange(window - 1, -1, -1)[None, :]
    return inputs[rows], labels[ends]


# ---------------------------------------------------------------------------
# splits
# ---------------------------------------------------------------------------

def split_players(index, holdout_family=HOLDOUT_FAMILY, val_frac=0.15, test_frac=0.2, seed=0):
    """Assign every *player* to train / val / test / holdout.

    Stratified by family, so each seen family appears in every split.  Returns
    ``{player_id: split}``; a player can only ever be in one.
    """
    players = sorted({(row["player_id"], row["family"]) for row in index})
    rng = np.random.default_rng(seed)
    split, by_family = {}, {}
    for player_id, family in players:
        if family == holdout_family:
            split[player_id] = "holdout"
        else:
            by_family.setdefault(family, []).append(player_id)
    for family in sorted(by_family):
        ids = by_family[family]
        n_test = max(1, round(len(ids) * test_frac))
        n_val = max(1, round(len(ids) * val_frac))
        for rank, i in enumerate(rng.permutation(len(ids))):
            split[ids[i]] = ("test" if rank < n_test
                             else "val" if rank < n_test + n_val else "train")
    return split


@dataclass
class Split:
    X: np.ndarray           # (n, window, len(INPUT_FIELDS))
    y: np.ndarray           # (n,)
    players: np.ndarray     # (n,) player_id per sample -- the resampling unit
    families: np.ndarray    # (n,)


def load_split(root, index, split, which, window=WINDOW, horizon=HORIZON, stride=STRIDE):
    root = Path(root)
    xs, ys, players, families = [], [], [], []
    for row in index:
        if split.get(row["player_id"]) != which:
            continue
        X, y = session_windows(load_session(root / row["path"]), window, horizon, stride)
        xs.append(X)
        ys.append(y)
        players += [row["player_id"]] * len(y)
        families += [row["family"]] * len(y)
    if not xs:
        return Split(np.zeros((0, window, len(INPUT_FIELDS)), np.float32),
                     np.zeros(0, np.int64), np.array([]), np.array([]))
    return Split(np.concatenate(xs), np.concatenate(ys), np.array(players), np.array(families))


def class_balance(y):
    counts = np.bincount(y, minlength=len(LABELS)) if len(y) else np.zeros(len(LABELS))
    total = max(1, int(counts.sum()))
    return {LABELS[i]: round(float(counts[i]) / total, 4) for i in range(len(LABELS))}


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Record the scripted-archetype dataset.")
    ap.add_argument("--out", default="data/telemetry")
    ap.add_argument("--per-family", type=int, default=30)
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--families", help=f"comma-separated subset of {sorted(FAMILIES)}")
    ap.add_argument("--max-steps", type=int, default=3600)
    args = ap.parse_args(argv)

    families = args.families.split(",") if args.families else None
    index = collect(args.out, args.per_family, args.sessions, families, args.max_steps)
    frames = sum(r["frames"] for r in index)
    print(f"recorded {len(index)} sessions, {frames:,} frames -> {args.out}")
    for family in sorted({r["family"] for r in index}):
        rows = [r for r in index if r["family"] == family]
        f = sum(r["frames"] for r in rows)
        print(f"  {family:9s} sessions={len(rows):3d} mean {f / len(rows) / 60:5.1f}s  "
              + "  ".join(f"{e}s/min={sum(r[e + 's'] for r in rows) / (f / 3600):5.1f}"
                          for e in EVENTS))
    return index


if __name__ == "__main__":
    _main()
