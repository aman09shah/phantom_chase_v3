"""Perception, archetypes and telemetry: the scripted players the dev tools drive."""

import importlib
import json
import random

import numpy as np
import pytest

from phantom.nulls import CountingSound, Keys
from phantom.players import archetypes, perception, telemetry
from phantom.runner import make_sim, random_policy, sprinter_policy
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

pg = archetypes.pg


def _keys_for(family, player_seed, world_seed, frames=600, player=None):
    player = player or archetypes.make_player(family, player_seed)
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


def test_an_idle_moment_is_a_holdback():
    """An idle moment used to mean letting go of sprint, back to the street's pace.

    The runner is at full speed with nothing held now, so the same moment holds
    Holdback, and Right, which does nothing, is never held at all.
    """
    traits = {**archetypes.make_profile("cautious", 0).traits, "idle_rate": 1.0, "idle_len": 30}
    player = archetypes.ArchetypePlayer(archetypes.PlayerProfile("idler", "cautious", 0, traits))
    keys = _keys_for("cautious", 0, 4, frames=40, player=player)
    assert not keys[0][pg.K_LEFT]                         # the frame the moment is drawn
    assert all(k[pg.K_LEFT] for k in keys[1:31])
    assert not any(k[pg.K_RIGHT] for k in keys)


def test_a_player_that_never_idles_never_holds_back():
    keys = _keys_for("hopper", 0, 4)
    assert not any(k[pg.K_LEFT] or k[pg.K_RIGHT] for k in keys)


@pytest.mark.parametrize("family", sorted(archetypes.FAMILIES))
def test_every_play_style_holds_back_on_a_laser_gate_s_strip(family):
    """A reflex, not a trait: on a gate's trigger strip every scripted player holds back, which
    powers the gate down; off it, a hopper still holds nothing."""
    from phantom.headless import game
    set_seed(4)
    sim = make_sim(archetypes.ALL_ABILITIES)
    sim.reset()
    p = sim.player
    gate = game.LaserGate(p.world_x + 2_000, 30)
    sim.world.lasers.append(gate)
    left, right = gate.zone()
    player = archetypes.make_player(family, 0)
    on_strip = []
    for step in range(600):
        front = p.world_x + p.width / 2
        keys = player(sim, step)
        if gate.can_open and left <= front <= right:
            on_strip.append(keys[pg.K_LEFT])
        sim.step(1 / 60, keys)
        if not gate.can_open:
            break
    assert on_strip and all(on_strip)
    assert gate.opened_at is not None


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


def _one_frame(held):
    set_seed(2)
    sim = make_sim(archetypes.ALL_ABILITIES)
    sim.reset()
    recorder = telemetry.Recorder("t", "p")
    keys = Keys(held)
    recorder.before_step(sim, keys)
    sim.step(1 / 60, keys)
    recorder.after_step(sim)
    return recorder


@pytest.mark.parametrize("held, row", [({pg.K_LEFT}, (1, 0, 0, 0)), ({pg.K_a}, (1, 0, 0, 0)),
                                       ({pg.K_RIGHT, pg.K_d}, (0, 0, 0, 0))])
def test_telemetry_records_holdback(held, row):
    """The first key column is Holdback now; Right and D move nothing and record nothing."""
    recorder = _one_frame(held)
    assert telemetry.KEY_FIELDS == ("holdback", "jump", "dash", "shoot")
    assert recorder.meta["keys"] == list(telemetry.KEY_FIELDS)
    assert recorder.meta["format_version"] == telemetry.FORMAT_VERSION == 2
    assert tuple(recorder.arrays()[1][0]) == row


def test_a_recording_from_before_holdback_is_refused(tmp_path):
    """Format 1's first column was sprint held: the opposite of Holdback, so it is not converted."""
    path = _one_frame({pg.K_LEFT}).save(tmp_path / "s.npz")
    with np.load(path, allow_pickle=False) as data:
        arrays = {k: data[k] for k in ("features", "keys", "events")}
        meta = json.loads(str(data["meta"]))
    meta.update(format_version=1, keys=["forward", "jump", "dash", "shoot"])
    np.savez_compressed(path, meta=np.array(json.dumps(meta)), **arrays)
    with pytest.raises(ValueError, match="format v1"):
        telemetry.load_session(path)


# ---- the runner's simple policies --------------------------------------------

def test_the_sprinter_holds_nothing_but_jump():
    """It used to hold Right to sprint; full speed is what holding nothing gives now."""
    set_seed(3)
    sim = make_sim()
    sim.reset()
    for step in range(300):
        keys = sprinter_policy(sim, step)
        assert keys[pg.K_SPACE] == sim.player.on_ground
        assert not (keys[pg.K_LEFT] or keys[pg.K_RIGHT])
        sim.step(1 / 60, keys)


def test_the_random_policy_holds_back_its_share_and_jumps_as_it_did():
    """30% of frames held back by default: the old 30% without sprint.

    The jump is still the second draw of each frame, so a seed jumps on the frames it
    always jumped on.
    """
    policy, rng = random_policy(seed=5), random.Random(5)
    frames = [policy(None, step) for step in range(4000)]
    draws = [(rng.random(), rng.random()) for _ in frames]
    assert [k[pg.K_SPACE] for k in frames] == [jump < 0.04 for _, jump in draws]
    assert [k[pg.K_LEFT] for k in frames] == [first < 0.3 for first, _ in draws]
    assert not any(k[pg.K_RIGHT] for k in frames)
    held = random_policy(seed=5, holdback_p=0.8)
    assert sum(held(None, s)[pg.K_LEFT] for s in range(4000)) / 4000 == pytest.approx(0.8, abs=0.03)
