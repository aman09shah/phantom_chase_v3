"""Phase 04: perception, archetypes, telemetry, labels, splits and baselines."""

import importlib
import random

import numpy as np
import pytest

from phantom.nulls import CountingSound
from phantom.players import archetypes, perception, telemetry
from phantom.players.baselines import LastActionMarkov, MajorityClass, last_event_class
from phantom.players.dataset import (INPUT_FIELDS, LABELS, label_frames, session_windows,
                                     split_players)
from phantom.runner import make_sim
from phantom.seeding import set_seed

F = len(perception.PERCEPTION_FIELDS)


# ---- perception ------------------------------------------------------------

def test_perception_fields_match_a_real_frame():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    assert tuple(perception.perceive(sim)) == perception.PERCEPTION_FIELDS


def test_importing_perception_leaves_the_global_rng_alone():
    random.seed(7)
    expected = random.random()
    random.seed(7)
    importlib.reload(perception)
    assert random.random() == expected


# ---- archetypes ------------------------------------------------------------

def _keys_for(family, player_seed, world_seed, frames=600):
    player = archetypes.make_player(family, player_seed)
    set_seed(world_seed)
    sim = make_sim(archetypes.ALL_ABILITIES)
    sim.reset()
    out = []
    for step in range(frames):
        keys = player(sim, step)
        out.append(keys)
        sim.step(1 / 60, keys)
    return out


def test_a_player_is_deterministic():
    assert _keys_for("dasher", 3, 11) == _keys_for("dasher", 3, 11)


def test_players_in_a_family_have_different_traits():
    a = archetypes.make_profile("gunner", 0).traits
    b = archetypes.make_profile("gunner", 1).traits
    assert a["shoot_range"] != b["shoot_range"]


def test_an_archetype_never_draws_from_the_world_rng():
    player = archetypes.make_player("panicker", 0)
    set_seed(5)
    sim = make_sim(archetypes.ALL_ABILITIES)
    sim.reset()
    for step in range(300):
        state = random.getstate()
        keys = player(sim, step)
        assert random.getstate() == state
        sim.step(1 / 60, keys)


# ---- telemetry -------------------------------------------------------------

class _CountingList(list):
    """A fireball list that counts what the game actually launched."""

    appended = 0

    def append(self, item):
        self.appended += 1
        super().append(item)


def _record_immortal(family, frames=1800):
    sound = CountingSound()
    set_seed(21)
    sim = make_sim(archetypes.ALL_ABILITIES, sound=sound)
    sim.reset()
    shots = _CountingList()
    sim.player.fireballs = shots
    player = archetypes.make_player(family, 2)
    recorder = telemetry.Recorder("t", "p", family)
    for step in range(frames):
        sim.player.health = sim.player.max_health     # long enough to see every action
        keys = player(sim, step)
        recorder.before_step(sim, keys)
        sim.step(1 / 60, keys)
        recorder.after_step(sim)
    return recorder, sound, shots


@pytest.mark.parametrize("family", sorted(archetypes.FAMILIES))
def test_recorded_actions_match_what_the_game_did(family):
    """Labels come from state changes; check them against independent evidence."""
    recorder, sound, shots = _record_immortal(family)
    _, _, events = recorder.arrays()
    jumps, dashes, fired = (int(v) for v in events.sum(axis=0))
    assert jumps == sound.counts.get("jump", 0) + sound.counts.get("double_jump", 0)
    assert dashes == sound.counts.get("dash", 0)
    assert fired == shots.appended


def test_every_action_class_occurs():
    seen = {}
    for family in ("hopper", "dasher", "gunner"):
        _, _, events = _record_immortal(family)[0].arrays()
        for j, name in enumerate(telemetry.EVENTS):
            seen[name] = seen.get(name, 0) + int(events[:, j].sum())
    assert all(count > 0 for count in seen.values()), seen


def test_a_session_round_trips(tmp_path):
    player = archetypes.make_player("hopper", 1)
    recorder = telemetry.record_episode(player, seed=3, session_id="s",
                                        player_id="hopper-0001", family="hopper",
                                        max_steps=300)
    path = recorder.save(tmp_path / "s.npz", traits=player.profile.traits)
    session = telemetry.load_session(path)
    features, _, events = recorder.arrays()
    assert np.array_equal(session.features, features)
    assert np.array_equal(session.events, events)
    assert session.features.shape == (len(recorder), F)
    assert session.meta["player_id"] == "hopper-0001"


# ---- labels, windows, splits -------------------------------------------------

def test_label_is_the_first_action_inside_the_horizon():
    events = np.zeros((40, 3), dtype=np.uint8)
    events[10, 0] = 1                                  # jump at frame 10
    events[12, 1] = 1                                  # dash at frame 12
    labels = label_frames(events, horizon=5)
    assert labels[4] == 0                              # frame 10 is 6 away
    assert labels[5] == LABELS.index("jump")
    assert labels[9] == LABELS.index("jump")
    assert labels[10] == LABELS.index("dash")          # its own jump is not in (10, 15]
    assert labels[12] == 0
    assert (labels[-5:] == -1).all() and labels[-6] >= 0


def test_simultaneous_actions_resolve_by_priority():
    events = np.zeros((20, 3), dtype=np.uint8)
    events[5] = (1, 1, 1)
    assert label_frames(events, horizon=3)[3] == LABELS.index("dash")


def test_a_window_contains_nothing_after_its_decision_frame():
    n = 100
    features = np.tile(np.arange(n, dtype=np.float32)[:, None], (1, F))
    session = telemetry.Session(features, np.zeros((n, 4), np.uint8),
                                np.zeros((n, 3), np.uint8), {})
    X, y = session_windows(session, window=10, horizon=5, stride=1)
    assert X.shape == (len(y), 10, len(INPUT_FIELDS))
    first, last = X[:, 0, 0], X[:, -1, 0]
    assert (last - first == 9).all()
    assert last.max() == n - 1 - 5


def test_split_is_by_player_and_holds_out_a_whole_family():
    index = [{"player_id": f"{fam}-{i:04d}", "family": fam}
             for fam in archetypes.FAMILIES for i in range(10) for _ in range(2)]
    split = split_players(index, holdout_family="panicker")
    assert set(split.values()) == {"train", "val", "test", "holdout"}
    for player_id, which in split.items():
        assert (which == "holdout") == player_id.startswith("panicker")
    tested = {p.split("-")[0] for p, which in split.items() if which == "test"}
    assert tested == set(archetypes.FAMILIES) - {"panicker"}


# ---- baselines -------------------------------------------------------------

def test_markov_baseline_reads_the_most_recent_action():
    X = np.zeros((3, 6, len(INPUT_FIELDS)), dtype=np.float32)
    X[1, 2, F + 0] = 1                                 # a jump, then
    X[1, 4, F + 2] = 1                                 # a shot: the most recent
    X[2, 5, F + 1] = 1
    assert last_event_class(X).tolist() == [0, LABELS.index("shoot"), LABELS.index("dash")]


def test_markov_baseline_learns_a_transition():
    X = np.zeros((4, 3, len(INPUT_FIELDS)), dtype=np.float32)
    X[:2, -1, F + 0] = 1                               # after a jump...
    y = np.array([1, 1, 0, 0])                         # ...another jump; otherwise none
    model = LastActionMarkov().fit(X, y)
    assert model.predict(X).tolist() == [1, 1, 0, 0]


def test_majority_baseline():
    model = MajorityClass().fit(None, np.array([0, 0, 1, 0, 2]))
    assert (model.predict(np.zeros((4, 1, 1))) == 0).all()


def test_balanced_markov_does_not_collapse_into_the_majority_class():
    from phantom.players.baselines import BalancedMarkov

    X = np.zeros((20, 3, len(INPUT_FIELDS)), dtype=np.float32)
    X[:10, -1, F + 0] = 1                     # ten windows end just after a jump
    y = np.array([1] * 4 + [0] * 6 + [0] * 10)  # after a jump: 4 jumps, 6 nones
    # "none" is still the likeliest label after a jump, so plain Markov never
    # predicts an action -- but a jump is 2x over-represented there.
    assert set(LastActionMarkov().fit(X, y).predict(X).tolist()) == {0}
    assert BalancedMarkov().fit(X, y).predict(X)[:10].tolist() == [1] * 10
