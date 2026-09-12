"""Roadmap 0.5 — build the world, step it, assert nothing explodes."""

import pytest

from phantom.config import SimConfig
from phantom.nulls import NO_KEYS, CountingSound, NullParticles
from phantom.runner import POLICIES, make_sim, random_policy, run_episode
from phantom.seeding import set_seed


def test_world_builds_and_steps_100_times():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for _ in range(100):
        sim.step(1 / 60, NO_KEYS)
    assert sim.frame == 100
    assert sim.player.health > 0
    assert sim.player.distance > 0


def test_sim_time_tracks_frames_not_wall_clock():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for _ in range(180):
        sim.step(1 / 60, NO_KEYS)
    assert sim.sim_time == pytest.approx(3.0)
    assert sim.game_time == pytest.approx(3.0, abs=1e-9)


def test_reset_returns_world_to_the_start():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for _ in range(300):
        sim.step(1 / 60, NO_KEYS)
    moved = sim.player.distance
    sim.reset()
    assert moved > 0
    assert sim.frame == 0
    assert sim.player.distance == 0
    assert sim.game_time == 0


@pytest.mark.parametrize("name", sorted(POLICIES))
def test_every_scripted_policy_survives_an_episode(name):
    policy = random_policy(seed=1) if name == "random" else POLICIES[name]
    result = run_episode(policy, SimConfig(seed=3, max_steps=1200))
    assert result["steps"] > 0
    assert result["distance"] > 0
    assert result["mean_pursuit_distance"] is not None


def test_episode_ends_when_the_player_dies():
    """A long enough run against the chaser should terminate, not hit the cap."""
    result = run_episode(POLICIES["idle"], SimConfig(seed=0, max_steps=20_000))
    assert result["died"] is True
    assert result["health"] <= 0
    assert result["steps"] < 20_000


def test_counting_sound_records_events():
    sound = CountingSound()
    sim = make_sim(sound=sound)
    set_seed(0)
    sim.reset()
    for _ in range(600):
        sim.step(1 / 60, NO_KEYS)
    assert sum(sound.counts.values()) > 0


def test_null_particles_accept_the_calls_the_sim_makes():
    """If the sim starts emitting differently, this should fail loudly."""
    p = NullParticles()
    p.emit(0, 0, 8, (255, 0, 0), speed=(2, 5), life=(10, 20), size=(2, 5))
    p.emit(0, 0, 6, (255, 0, 0), speed=(1, 3), life=(8, 15), size=(2, 4), angles=(60, 120))
    p.emit_trail(0, 0, (0, 255, 255), 2, 4)
    p.update()
    p.clear()
    assert len(p) == 0
