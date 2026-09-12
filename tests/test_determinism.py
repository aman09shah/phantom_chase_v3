"""Roadmap 0.6 / 7.1 — a seed must be enough to reproduce a run exactly.

These are the tests that make every later experiment trustworthy.  Comparing
final distance is not enough: two runs can agree at the finish and still have
diverged in between, so everything here compares the trajectory digest.
"""

import pytest

from phantom.config import SimConfig
from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim, random_policy, run_episode, sprinter_policy
from phantom.seeding import set_seed, set_vfx_seed


def _reproducible(result):
    """Everything in an episode summary except how long the machine took."""
    return {k: v for k, v in result.items() if k != "wall_seconds"}


def test_same_seed_reproduces_the_whole_trajectory():
    a = run_episode(sprinter_policy, SimConfig(seed=42, max_steps=1500))
    b = run_episode(sprinter_policy, SimConfig(seed=42, max_steps=1500))
    assert a["digest"] == b["digest"]
    assert _reproducible(a) == _reproducible(b)


def test_different_seeds_diverge():
    a = run_episode(sprinter_policy, SimConfig(seed=1, max_steps=1500))
    b = run_episode(sprinter_policy, SimConfig(seed=2, max_steps=1500))
    assert a["digest"] != b["digest"]


def test_reproducible_across_an_intervening_run():
    """A run in between must not leak RNG state into the next one."""
    first = run_episode(sprinter_policy, SimConfig(seed=7, max_steps=900))
    run_episode(random_policy(seed=99), SimConfig(seed=123, max_steps=900))
    again = run_episode(sprinter_policy, SimConfig(seed=7, max_steps=900))
    assert first["digest"] == again["digest"]


def test_visual_effects_rng_cannot_perturb_the_world():
    """The whole point of splitting VFX_RNG: drawing must not change the game.

    If particle emission still drew from the simulation's stream, advancing the
    VFX stream here would shift world generation and the digests would differ.
    """
    baseline = run_episode(sprinter_policy, SimConfig(seed=5, max_steps=900))

    set_vfx_seed(0)
    for _ in range(10_000):
        game.VFX_RNG.random()
    perturbed = run_episode(sprinter_policy, SimConfig(seed=5, max_steps=900))

    assert baseline["digest"] == perturbed["digest"]


def test_simulation_never_reads_the_wall_clock(monkeypatch):
    """Fail the run loudly if anything in the sim path asks what time it is.

    Wall-clock reads are the reason a seeded run would otherwise still drift,
    so this is enforced rather than documented.
    """
    def forbidden(*a, **kw):
        raise AssertionError("simulation read the wall clock")

    monkeypatch.setattr(game.pygame.time, "get_ticks", forbidden)
    monkeypatch.setattr(game.time, "time", forbidden)

    result = run_episode(sprinter_policy, SimConfig(seed=11, max_steps=1200))
    assert result["steps"] == 1200 or result["died"]


def test_a_real_particle_system_does_not_change_the_outcome():
    """Headless and rendered play must simulate the same world."""
    cfg = SimConfig(seed=21, max_steps=900)

    set_seed(cfg.seed)
    null_sim = make_sim()
    null_result = run_episode(sprinter_policy, cfg, sim=null_sim)

    set_seed(cfg.seed)
    real_sim = make_sim(particles=game.ParticleSystem())
    real_result = run_episode(sprinter_policy, cfg, sim=real_sim)

    assert null_result["digest"] == real_result["digest"]


def test_step_count_and_sim_time_stay_locked_together():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for i in range(1, 241):
        sim.step(1 / 60, NO_KEYS)
        assert sim.frame == i
        assert sim.sim_time == pytest.approx(i / 60)
