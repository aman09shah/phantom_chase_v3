"""Behavioural cloning of players from telemetry (roadmap 6.1).

    python -m phantom.players.clone --data data/telemetry --out results/phase06/clone

A clone is a policy ``(sim, step) -> Keys`` learned from recorded play, so it
drops in anywhere an archetype does.  It decides every ``DECISION_FRAMES``
frames, like the chaser, and holds its keys in between.

**Actions.** Sprint held or not, jump held or not, and a tap -- none, dash or
shoot: 12 combinations.  Labelled from the keys actually held in each block of
frames: sprint if held for most of it, jump or a tap if held at all (dash wins
if both taps happen).  Jump is its own axis because jump height depends on how
long it is held, and players often dash or shoot in mid-air.

**Inputs.** Only what the player could see and had already done at the
decision, never the decision's own outcome: the Phase 04 window features over
the last 30 frames of perception and past actions, the clone's last
``HISTORY`` decisions, and its family.

**Two tests.** Open loop scores predicted decisions on the test players'
recorded frames.  Closed loop lets each clone *play*.  There, one wrong
decision changes everything it sees next -- the compounding error that makes
cloning hard -- so it is compared on what it does over whole sessions against
what the real test players did.
"""

import argparse
import json
import statistics
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from phantom.nulls import Keys
from phantom.players.archetypes import FAMILIES, K_DASH, K_FORWARD, K_JUMP, K_SHOOT
from phantom.players.dataset import EVENT_OFFSET, HOLDOUT_FAMILY, WINDOW, load_index, split_players
from phantom.players.models import hand_features
from phantom.players.perception import PERCEPTION_FIELDS, perceive
from phantom.players.telemetry import EVENTS, body_state, detect_events, load_session

FORMAT_VERSION = 1
DECISION_FRAMES = 4
HISTORY = 8
TAPS = ("none", "dash", "shoot")
ACTIONS = tuple(("sprint" if s else "coast") + ("+jump" if j else "") + ("" if t == "none" else f"+{t}")
                for s in (0, 1) for j in (0, 1) for t in TAPS)
TRAIN_FAMILIES = tuple(sorted(f for f in FAMILIES if f != HOLDOUT_FAMILY))
N_WINDOW_FEATURES = 2 * (len(PERCEPTION_FIELDS) + len(EVENTS)) + 3 * len(PERCEPTION_FIELDS) + 2 * len(EVENTS)
INPUT_DIM = N_WINDOW_FEATURES + HISTORY * len(ACTIONS) + len(TRAIN_FAMILIES)
METRICS = ("seconds", "jumps_per_min", "dashes_per_min", "shots_per_min", "hits_per_min")
SESSION_FRAMES = 3600          # the Phase 04 recording cap


# ---------------------------------------------------------------------------
# actions and inputs
# ---------------------------------------------------------------------------

def action_index(sprint, jump, tap):
    return int(bool(sprint)) * 6 + int(bool(jump)) * 3 + TAPS.index(tap)


def action_parts(index):
    """``(sprint, jump, tap)`` for an action index."""
    sprint, rest = divmod(int(index), 6)
    jump, tap = divmod(rest, 3)
    return bool(sprint), bool(jump), TAPS[tap]


def action_keys(index):
    sprint, jump, tap = action_parts(index)
    held = set()
    if sprint:
        held.add(K_FORWARD)
    if jump:
        held.add(K_JUMP)
    if tap == "dash":
        held.add(K_DASH)
    elif tap == "shoot":
        held.add(K_SHOOT)
    return Keys(held)


def block_actions(keys, frames=DECISION_FRAMES):
    """The action held in each complete block of recorded keys.

    ``keys`` columns are forward, jump, dash, shoot (``telemetry.KEY_FIELDS``).
    """
    n = len(keys) // frames
    blocks = np.asarray(keys[: n * frames]).reshape(n, frames, 4) > 0
    sprint = blocks[:, :, 0].sum(axis=1) * 2 > frames
    jump = blocks[:, :, 1].any(axis=1)
    tap = np.where(blocks[:, :, 2].any(axis=1), 1, np.where(blocks[:, :, 3].any(axis=1), 2, 0))
    return sprint.astype(np.int64) * 6 + jump.astype(np.int64) * 3 + tap


def frame_inputs(features, events):
    """Per-frame rows a decision may use: perception at frame t, actions before t.

    A frame's recorded events are what that frame's own keys caused, so they are
    shifted back one frame: the window ending at a decision never contains the
    outcome of that decision.
    """
    past = np.zeros(np.shape(events), dtype=np.float32)
    past[1:] = np.asarray(events[:-1], dtype=np.float32)
    return np.concatenate([np.asarray(features, dtype=np.float32), past], axis=1)


def _pad(rows, window):
    """Cold start, as in Phase 04: the first row repeated backwards, actions cleared."""
    pad = np.repeat(rows[:1], window - 1, axis=0)
    pad[:, EVENT_OFFSET:] = 0.0
    return np.concatenate([pad, rows])


def history_one_hot(previous_actions, history=HISTORY):
    """The last ``history`` decisions, most recent first, one-hot each."""
    out = np.zeros(history * len(ACTIONS), dtype=np.float32)
    for k, action in enumerate(reversed(previous_actions[-history:])):
        out[k * len(ACTIONS) + int(action)] = 1.0
    return out


def family_one_hot(family):
    out = np.zeros(len(TRAIN_FAMILIES), dtype=np.float32)
    if family in TRAIN_FAMILIES:
        out[TRAIN_FAMILIES.index(family)] = 1.0
    return out


def decision_inputs(rows, actions, family, window=WINDOW, history=HISTORY):
    """``(X, y)`` for every decision of one session.

    Decision *d* holds its keys for frames ``[4d, 4d + 4)``; its window of rows
    ends at frame ``4d``.  The earliest decisions see a padded window.
    """
    n = len(actions)
    if n == 0:
        return np.zeros((0, INPUT_DIM), dtype=np.float32), np.zeros(0, dtype=np.int64)
    padded = _pad(np.asarray(rows, dtype=np.float32), window)
    ends = np.arange(n) * DECISION_FRAMES + window - 1
    idx = ends[:, None] - np.arange(window - 1, -1, -1)[None, :]
    windows = hand_features(padded[idx])
    hist = np.zeros((n, history * len(ACTIONS)), dtype=np.float32)
    for k in range(1, history + 1):
        d = np.arange(k, n)
        hist[d, (k - 1) * len(ACTIONS) + actions[d - k]] = 1.0
    fam = np.tile(family_one_hot(family), (n, 1))
    return np.concatenate([windows, hist, fam], axis=1).astype(np.float32), np.asarray(actions, np.int64)


def load_decisions(root, index, split, which):
    """Decisions of every session of one split: dict of X, y, players, families."""
    xs, ys, players, families = [], [], [], []
    for row in index:
        if split.get(row["player_id"]) != which:
            continue
        session = load_session(Path(root) / row["path"])
        actions = block_actions(session.keys)
        X, y = decision_inputs(frame_inputs(session.features, session.events), actions, row["family"])
        xs.append(X)
        ys.append(y)
        players += [row["player_id"]] * len(y)
        families += [row["family"]] * len(y)
    return {"X": np.concatenate(xs), "y": np.concatenate(ys),
            "players": np.array(players), "families": np.array(families)}


# ---------------------------------------------------------------------------
# the model
# ---------------------------------------------------------------------------

class CloneNet(nn.Module):
    def __init__(self, in_dim=INPUT_DIM, hidden=(256, 256), n_actions=len(ACTIONS)):
        super().__init__()
        layers, prev = [], in_dim
        for size in hidden:
            layers += [nn.Linear(prev, size), nn.ReLU()]
            prev = size
        layers.append(nn.Linear(prev, n_actions))
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x)


class ClonePolicy:
    """A trained clone network with its input scaling."""

    def __init__(self, net, mean, std, meta=None):
        self.net = net.eval()
        self.mean = np.asarray(mean, dtype=np.float32)
        self.std = np.asarray(std, dtype=np.float32)
        self.meta = meta or {}

    def logits(self, X):
        x = torch.from_numpy(((np.asarray(X, np.float32) - self.mean) / self.std).astype(np.float32))
        with torch.no_grad():
            return self.net(x)

    def probabilities(self, X):
        return torch.softmax(self.logits(X), dim=1).numpy().astype(np.float64)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"format_version": FORMAT_VERSION, "actions": list(ACTIONS),
                    "input_dim": INPUT_DIM, "families": list(TRAIN_FAMILIES),
                    "hidden": list(self.meta.get("hidden", (256, 256))),
                    "state_dict": self.net.state_dict(), "mean": self.mean, "std": self.std,
                    "meta": self.meta}, path)
        return path

    @classmethod
    def load(cls, path):
        data = torch.load(path, weights_only=False)
        if data.get("format_version") != FORMAT_VERSION or list(data["actions"]) != list(ACTIONS) \
                or data["input_dim"] != INPUT_DIM or list(data["families"]) != list(TRAIN_FAMILIES):
            raise ValueError(f"{path}: a clone built for different actions or inputs; retrain it")
        net = CloneNet(hidden=tuple(data["hidden"]))
        net.load_state_dict(data["state_dict"])
        return cls(net, data["mean"], data["std"], data["meta"])


def train_clone(train, val, seed=0, hidden=(256, 256), lr=1e-3, batch_size=1024,
                max_epochs=40, patience=3):
    """Unweighted cross-entropy, early stopping on validation log-loss.

    Unweighted on purpose: a clone should take rare actions as rarely as the
    players did.  Class weights would make it dash and shoot far too often.
    """
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    X, y = train["X"], train["y"]
    mean, std = X.mean(axis=0), X.std(axis=0) + 1e-6
    net = CloneNet(hidden=hidden)
    policy = ClonePolicy(net, mean, std, {"hidden": list(hidden), "seed": seed})
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    Xt = torch.from_numpy(((X - mean) / std).astype(np.float32))
    yt = torch.from_numpy(y)
    best, best_state, stale, history = float("inf"), None, 0, []
    for epoch in range(1, max_epochs + 1):
        net.train()
        order = torch.from_numpy(rng.permutation(len(y)))
        for start in range(0, len(y), batch_size):
            batch = order[start:start + batch_size]
            loss = nn.functional.cross_entropy(net(Xt[batch]), yt[batch])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        net.eval()
        val_loss = log_loss(policy.probabilities(val["X"]), val["y"])
        history.append({"epoch": epoch, "val_log_loss": round(val_loss, 5)})
        if val_loss < best - 1e-4:
            best, stale = val_loss, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= patience:
                break
    net.load_state_dict(best_state)
    net.eval()
    policy.meta.update(history=history, best_val_log_loss=round(best, 5),
                       best_epoch=min(history, key=lambda h: h["val_log_loss"])["epoch"])
    return policy


# ---------------------------------------------------------------------------
# a clone as a player
# ---------------------------------------------------------------------------

class ClonePlayer:
    """A clone playing: ``(sim, step) -> Keys``, deciding every ``DECISION_FRAMES`` frames.

    Builds exactly the inputs the clone was trained on, from what it sees and
    did, and samples its action from the policy with its own generator.
    """

    def __init__(self, policy, family, seed=0, player_id=None):
        self.policy = policy
        self.family = family
        self.seed = int(seed)
        self.player_id = player_id or f"clone-{family}-{seed}"
        self.episodes = 0
        self._sim = None
        self._last_frame = -1

    def _begin_episode(self, sim):
        self._rng = np.random.default_rng([self.seed, self.episodes])
        self.episodes += 1
        self._sim = sim
        self._rows = deque(maxlen=WINDOW)
        self._first = None
        self._actions = []
        self._previous_body = None
        self._frames = 0
        self._keys = Keys()

    def _window(self):
        rows = list(self._rows)
        if len(rows) < WINDOW:
            pad = self._first.copy()
            pad[EVENT_OFFSET:] = 0.0
            rows = [pad] * (WINDOW - len(rows)) + rows
        return np.stack(rows)

    def inputs(self):
        window = hand_features(self._window()[None])[0]
        return np.concatenate([window, history_one_hot(self._actions),
                               family_one_hot(self.family)]).astype(np.float32)

    def __call__(self, sim, step):
        if sim is not self._sim or sim.frame < self._last_frame:
            self._begin_episode(sim)
        self._last_frame = sim.frame

        body = body_state(sim.player)
        events = (detect_events(self._previous_body, body) if self._previous_body is not None
                  else (0, 0, 0))
        self._previous_body = body
        seen = perceive(sim)
        row = np.array([seen[f] for f in PERCEPTION_FIELDS] + list(events), dtype=np.float32)
        if self._first is None:
            self._first = row
        self._rows.append(row)

        if self._frames % DECISION_FRAMES == 0:
            p = self.policy.probabilities(self.inputs()[None])[0]
            action = int(self._rng.choice(len(ACTIONS), p=p / p.sum()))
            self._actions.append(action)
            self._keys = action_keys(action)
        self._frames += 1
        return self._keys


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------

def log_loss(P, y):
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1.0))))


def _macro_f1(y_true, y_pred):
    from sklearn.metrics import f1_score
    return float(f1_score(y_true, y_pred, labels=list(range(len(ACTIONS))), average="macro",
                          zero_division=0))


def _player_ci(y_true, y_pred, players, resamples=500, seed=0):
    ids = np.unique(players)
    by = {p: np.flatnonzero(players == p) for p in ids}
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(resamples):
        idx = np.concatenate([by[p] for p in rng.choice(ids, len(ids))])
        values.append(_macro_f1(y_true[idx], y_pred[idx]))
    return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]


def open_loop(policy, train, test):
    """The clone and two baselines on the test players' recorded decisions."""
    y, fams = test["y"], test["families"]
    P = policy.probabilities(test["X"])
    results = {"clone": {"log_loss": log_loss(P, y)}}
    predictions = {"clone": P.argmax(axis=1)}

    freq = {}
    for family in TRAIN_FAMILIES:
        counts = np.bincount(train["y"][train["families"] == family], minlength=len(ACTIONS)) + 1.0
        freq[family] = counts / counts.sum()
    Pf = np.stack([freq[f] for f in fams])
    results["family_frequency"] = {"log_loss": log_loss(Pf, y)}
    predictions["family_frequency"] = Pf.argmax(axis=1)

    history = test["X"][:, N_WINDOW_FEATURES:N_WINDOW_FEATURES + len(ACTIONS)]
    has_previous = history.sum(axis=1) > 0
    predictions["repeat_last"] = np.where(has_previous, history.argmax(axis=1), Pf.argmax(axis=1))
    results["repeat_last"] = {}

    for name, pred in predictions.items():
        results[name]["accuracy"] = float(np.mean(pred == y))
        results[name]["macro_f1"] = _macro_f1(y, pred)
        results[name]["macro_f1_ci"] = _player_ci(y, pred, test["players"])
    return results


def session_stats(features, events):
    """What a session did: survival, and jumps, dashes, shots and hits per minute."""
    frames = len(events)
    minutes = max(frames / 3600.0, 1e-9)
    health = np.asarray(features)[:, PERCEPTION_FIELDS.index("health_frac")]
    events = np.asarray(events)
    return {"seconds": frames / 60.0,
            "jumps_per_min": float(events[:, 0].sum()) / minutes,
            "dashes_per_min": float(events[:, 1].sum()) / minutes,
            "shots_per_min": float(events[:, 2].sum()) / minutes,
            "hits_per_min": float((np.diff(health) < 0).sum()) / minutes}


_POLICIES = {}


def _closed_loop_task(task):
    from phantom.players.telemetry import record_episode

    policy_path, player_id, family, seeds = task
    if policy_path not in _POLICIES:
        _POLICIES[policy_path] = ClonePolicy.load(policy_path)
    clone = ClonePlayer(_POLICIES[policy_path], family, seed=int(player_id.rsplit("-", 1)[-1]),
                        player_id=f"clone-{player_id}")
    rows = []
    for k, seed in enumerate(seeds):
        recorder = record_episode(clone, seed, f"clone-{player_id}-s{k}", clone.player_id, family,
                                  SESSION_FRAMES)
        features, _, events = recorder.arrays()
        rows.append({"player_id": player_id, "family": family, "seed": seed, "kind": "clone",
                     **session_stats(features, events)})
    return rows


def _player_means(rows):
    by = {}
    for r in rows:
        by.setdefault((r["kind"], r["player_id"]), []).append(r)
    return [{"kind": kind, "player_id": pid, "family": rs[0]["family"],
             **{m: statistics.fmean(r[m] for r in rs) for m in METRICS}}
            for (kind, pid), rs in by.items()]


def fidelity(rows):
    """Per family and metric: does the clones' median sit inside the real players' IQR?"""
    players = _player_means(rows)
    table, passed, total = {}, 0, 0
    for family in sorted({p["family"] for p in players}):
        table[family] = {}
        for metric in METRICS:
            real = [p[metric] for p in players if p["family"] == family and p["kind"] == "real"]
            clones = [p[metric] for p in players if p["family"] == family and p["kind"] == "clone"]
            if not real or not clones:
                continue
            q1, q3 = np.percentile(real, [25, 75])
            median = float(np.median(clones))
            ok = bool(q1 <= median <= q3)
            table[family][metric] = {"real_q1": float(q1), "real_median": float(np.median(real)),
                                     "real_q3": float(q3), "clone_median": median, "pass": ok}
            passed += ok
            total += 1
    return {"families": table, "passed": passed, "total": total,
            "usable": passed >= 16, "criterion": "clone median inside real IQR; usable at >= 16 of 20"}


def run(data, out, seed=0, jobs=8):
    data, out = Path(data), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    index = load_index(data)
    split = split_players(index)
    sets = {which: load_decisions(data, index, split, which) for which in ("train", "val", "test")}
    policy = train_clone(sets["train"], sets["val"], seed=seed)
    policy_path = policy.save(out / "clone.pt")
    results = {"protocol": {"actions": list(ACTIONS), "decision_frames": DECISION_FRAMES,
                            "window": WINDOW, "history": HISTORY, "families": list(TRAIN_FAMILIES),
                            "decisions": {w: int(len(s["y"])) for w, s in sets.items()},
                            "players": {w: int(len(np.unique(s["players"]))) for w, s in sets.items()},
                            "seed": seed},
               "training": policy.meta,
               "open_loop": open_loop(policy, sets["train"], sets["test"])}

    tests = {}
    rows = []
    for row in index:
        if split.get(row["player_id"]) == "test":
            tests.setdefault((row["player_id"], row["family"]), []).append(row["seed"])
            session = load_session(data / row["path"])
            rows.append({"player_id": row["player_id"], "family": row["family"], "seed": row["seed"],
                         "kind": "real", **session_stats(session.features, session.events)})
    tasks = [(str(policy_path), pid, family, sorted(seeds)) for (pid, family), seeds in sorted(tests.items())]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for clone_rows in pool.map(_closed_loop_task, tasks):
            rows += clone_rows
    results["closed_loop"] = fidelity(rows)
    results["wall_seconds"] = round(time.perf_counter() - start, 1)
    with open(out / "clone_sessions.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (out / "clone_eval.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Clone players from telemetry and test the clones.")
    ap.add_argument("--data", default="data/telemetry")
    ap.add_argument("--out", default="results/phase06/clone")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args(argv)
    r = run(args.data, args.out, args.seed, args.jobs)
    p = r["protocol"]
    print(f"decisions {p['decisions']}  players {p['players']}")
    print(f"training: best epoch {r['training']['best_epoch']}, "
          f"val log-loss {r['training']['best_val_log_loss']}")
    for name, m in r["open_loop"].items():
        loss = f"log-loss {m['log_loss']:.3f}  " if "log_loss" in m else " " * 17
        lo, hi = m["macro_f1_ci"]
        print(f"  {name:17s} {loss}acc {m['accuracy']:.3f}  macro-F1 {m['macro_f1']:.3f} [{lo:.3f}, {hi:.3f}]")
    c = r["closed_loop"]
    print(f"closed loop: {c['passed']}/{c['total']} family-metric pairs inside the real IQR "
          f"({'usable' if c['usable'] else 'weak'})")
    for family, metrics in c["families"].items():
        print(f"  {family:9s} " + "  ".join(
            f"{m.split('_')[0]} {v['clone_median']:.1f} [{v['real_q1']:.1f}-{v['real_q3']:.1f}]"
            f"{'' if v['pass'] else '*'}" for m, v in metrics.items()))
    print(f"{r['wall_seconds']}s")


if __name__ == "__main__":
    _main()
