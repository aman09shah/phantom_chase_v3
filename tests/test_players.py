"""Perception, archetypes and telemetry: the scripted players the dev tools drive."""

import importlib
import random

import numpy as np
import pytest

from phantom.nulls import CountingSound
from phantom.players import archetypes, perception, telemetry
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
