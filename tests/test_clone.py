"""Roadmap 6.1: behavioural cloning of players."""

import numpy as np
import pytest

from phantom.players import clone
from phantom.players.archetypes import ALL_ABILITIES
from phantom.players.perception import PERCEPTION_FIELDS
from phantom.runner import make_sim
from phantom.seeding import set_seed


def test_actions_are_every_sprint_jump_tap_combination():
    assert len(clone.ACTIONS) == 12 and len(set(clone.ACTIONS)) == 12
    for index in range(12):
        assert clone.action_index(*clone.action_parts(index)) == index


def test_blocks_label_holds_and_taps():
    keys = np.zeros((8, 4), dtype=np.uint8)
    keys[0:4, 0] = [1, 1, 1, 0]       # sprint for 3 of 4 frames: held
    keys[1, 1] = 1                    # jump for one frame: held
    keys[2, 2] = 1                    # a dash ...
    keys[3, 3] = 1                    # ... and a shot in one block: dash wins
    keys[4:8, 0] = [1, 1, 0, 0]       # sprint for 2 of 4: not held
    keys[6, 3] = 1
    labels = clone.block_actions(keys)
    assert [clone.action_parts(a) for a in labels] == [(True, True, "dash"), (False, False, "shoot")]


def test_a_decision_never_sees_its_own_outcome():
    frames, window = 16, 4
    features = np.zeros((frames, len(PERCEPTION_FIELDS)), dtype=np.float32)
    events = np.zeros((frames, 3), dtype=np.uint8)
    events[8, 0] = 1                  # a jump caused by frame 8's keys: decision 2's outcome
    X, _ = clone.decision_inputs(clone.frame_inputs(features, events),
                                 np.zeros(frames // 4, dtype=np.int64), "dasher", window=window)
    jumps_in_window = 2 * (len(PERCEPTION_FIELDS) + 3) + 3 * len(PERCEPTION_FIELDS)   # events.sum column
    assert X[2, jumps_in_window] == 0
    assert X[3, jumps_in_window] == 1


def test_history_and_family_are_encoded():
    rows = np.zeros((12, len(PERCEPTION_FIELDS) + 3), dtype=np.float32)
    actions = np.array([5, 7, 11], dtype=np.int64)
    X, y = clone.decision_inputs(rows, actions, "gunner")
    hist = X[:, clone.N_WINDOW_FEATURES:clone.N_WINDOW_FEATURES + clone.HISTORY * 12]
    assert hist[0].sum() == 0                          # nothing before the first decision
    assert hist[2, 7] == 1 and hist[2, 12 + 5] == 1    # most recent first
    fam = X[:, -len(clone.TRAIN_FAMILIES):]
    assert fam[0, clone.TRAIN_FAMILIES.index("gunner")] == 1
    assert X.shape[1] == clone.INPUT_DIM and y.tolist() == actions.tolist()


def test_the_held_out_family_is_not_a_clone_family():
    from phantom.players.dataset import HOLDOUT_FAMILY
    assert HOLDOUT_FAMILY not in clone.TRAIN_FAMILIES


def _tiny_policy():
    rng = np.random.default_rng(0)
    data = {"X": rng.normal(size=(400, clone.INPUT_DIM)).astype(np.float32),
            "y": rng.integers(0, 12, 400), "players": np.array(["a"] * 400),
            "families": np.array(["dasher"] * 400)}
    return clone.train_clone(data, data, hidden=(16,), max_epochs=2, patience=1)


def _play(policy, seed, frames=120):
    set_seed(3)
    sim = make_sim(ALL_ABILITIES)
    sim.reset()
    player = clone.ClonePlayer(policy, "dasher", seed=seed)
    keys = []
    for step in range(frames):
        k = player(sim, step)
        keys.append(tuple(sorted(k._held)))
        sim.step(1 / 60, k)
    return keys, player


def test_a_clone_plays_deterministically_and_holds_keys_between_decisions():
    policy = _tiny_policy()
    first, player = _play(policy, seed=7)
    second, _ = _play(policy, seed=7)
    assert first == second
    for block in range(0, 120, clone.DECISION_FRAMES):
        assert len(set(first[block:block + clone.DECISION_FRAMES])) == 1
    assert len(player._actions) == 120 // clone.DECISION_FRAMES


def test_a_saved_clone_loads_with_the_same_probabilities(tmp_path):
    policy = _tiny_policy()
    x = np.random.default_rng(1).normal(size=(3, clone.INPUT_DIM)).astype(np.float32)
    loaded = clone.ClonePolicy.load(policy.save(tmp_path / "clone.pt"))
    assert np.allclose(loaded.probabilities(x), policy.probabilities(x))


def test_session_stats_count_drops_not_heals():
    features = np.zeros((3600, len(PERCEPTION_FIELDS)), dtype=np.float32)
    health = PERCEPTION_FIELDS.index("health_frac")
    features[:, health] = 1.0
    features[100:, health] = 0.9       # a hit
    features[200:, health] = 1.0       # a heal
    features[300:, health] = 0.8       # another hit
    events = np.zeros((3600, 3), dtype=np.uint8)
    events[::60, 0] = 1
    stats = clone.session_stats(features, events)
    assert stats["seconds"] == 60.0
    assert stats["hits_per_min"] == 2.0
    assert stats["jumps_per_min"] == 60.0


def test_fidelity_counts_medians_inside_the_real_iqr():
    rows = []
    for i in range(8):
        base = {"family": "dasher", "seconds": 50.0 + i, "jumps_per_min": 30.0 + i,
                "dashes_per_min": 20.0, "shots_per_min": 0.0, "hits_per_min": 10.0 + i}
        rows.append({**base, "kind": "real", "player_id": f"d{i}"})
        rows.append({**base, "kind": "clone", "player_id": f"d{i}",
                     "jumps_per_min": 90.0})                     # clones jump far too much
    result = clone.fidelity(rows)
    dasher = result["families"]["dasher"]
    assert dasher["seconds"]["pass"] and not dasher["jumps_per_min"]["pass"]
    assert (result["passed"], result["total"]) == (4, 5)
