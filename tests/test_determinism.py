"""A seed must be enough to reproduce a run exactly.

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


# ---- the sim owns its random stream (multiplayer Phase 0) ----------------------------------------

def _frames(sim, frames, between=None):
    """Where everything is, each frame of a gunner's run: a gunner, so the Phantom shoots back."""
    from phantom.players.archetypes import make_player
    player, seen = make_player("gunner", 3), []
    for frame in range(frames):
        if between:
            between()
        died = sim.step(1 / 60, player(sim, frame))["died"]
        p, e = sim.player, sim.enemy
        seen.append((round(p.world_x, 4), round(p.y, 4), p.health, round(e.world_x, 4), round(e.y, 4),
                     e.stun_count, sim.score, len(sim.world.platforms), len(sim.world.obstacles)))
        if died:
            break
    return seen


def test_nothing_drawing_from_the_process_s_stream_can_move_the_world():
    """Drawing code (the menu's glitch, the skyline's stars) draws from Python's own stream, and
    the sim drew its levels and the Phantom's shots from it too: two machines drawing at different
    frame rates would build different streets from one seed.  Online play cannot have that."""
    import random
    set_seed(8)
    calm = make_sim()
    calm.reset()
    expected = _frames(calm, 40 * 60)
    set_seed(8)
    busy = make_sim()
    busy.reset()
    assert _frames(busy, 40 * 60, between=lambda: [random.random() for _ in range(7)]) == expected


def test_a_seed_handed_to_reset_names_the_run_whatever_the_process_stream_holds():
    """How every machine in a room will start the same run: from the room's seed, not from
    whatever its own process happens to have drawn before."""
    import random
    random.seed(1)
    a = make_sim().reset(seed=77)
    random.seed(2)
    for _ in range(500):
        random.random()
    b = make_sim().reset(seed=77)
    assert _frames(a, 30 * 60) == _frames(b, 30 * 60)
    assert _frames(make_sim().reset(seed=78), 30 * 60) != _frames(make_sim().reset(seed=77), 30 * 60)


def test_runs_one_after_another_without_a_new_seed_are_not_the_same_run():
    """With no seed a run takes up the process's stream where it stands, as runs always did, and
    leaves it moved on: the next run is a new street, not a replay of the last."""
    set_seed(3)
    first = _frames(make_sim().reset(), 20 * 60)
    second = _frames(make_sim().reset(), 20 * 60)
    assert first != second


def test_the_screen_shake_never_moves_anything_in_the_world():
    """The Cyber Gun put its shot down at the barrel's place on the screen plus the camera as
    shaken, and the shake is jittered from the visual-effects stream and scaled by a setting:
    one runner with shake off and another with it on, in one room, would have been shot from
    different places.  The world reads the camera unshaken; only drawing shakes."""
    def shots(vfx_seed, shake_scale):
        set_vfx_seed(vfx_seed)
        sim = make_sim().reset(seed=12)
        sim.god = True
        sim.camera.shake_scale = shake_scale
        sim.cyber_gun.appear_time = 0
        fired = []
        for _ in range(40 * 60):
            sim.camera.add_shake(12)
            sim.player.invincible = 2          # untouched, so the gun charges
            before = len(sim.cyber_gun.projectiles)
            sim.step(1 / 60, NO_KEYS)
            fired += [round(p['wx'], 6) for p in sim.cyber_gun.projectiles[before:]]
        return fired, [round(f.right, 6) for f in sim.rubble]

    calm = shots(1, 0.0)
    assert calm[0], "the gun never fired: the test proves nothing"
    assert shots(1, 1.0) == calm
    assert shots(2, 1.0) == calm
