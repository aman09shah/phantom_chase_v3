"""The sim's effects (sounds, particles, the camera's shake) as events (phantom_chase/fx.py).

Rollback netcode steps frames again when a late input arrives: the world must come out the same
however its effects are handled, and the effects of a frame stepped twice must be heard once.
"""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound
from phantom.players.archetypes import make_player
from phantom.runner import make_sim
from phantom.seeding import set_vfx_seed
from phantom_chase import fx

LOADOUT = {'shoot': 2, 'dash': 2, 'double_jump': 2, 'trap': 1, 'super': 1}


def _run(mode, frames=40 * 60, seed=6):
    """A gunner's run with its effects *mode*d; held effects are played after each step, as an
    owner holding them would.  What the world did, and what the senses got, frame by frame."""
    set_vfx_seed(3)
    sound, particles, camera = CountingSound(), game.ParticleSystem(), game.Camera()
    sim = make_sim(LOADOUT, particles=particles, sound=sound, camera=camera).reset(seed=seed)
    sim.fx_mode = mode
    player, world, senses = make_player('gunner', 2), [], []
    for frame in range(frames):
        died = sim.step(1 / 60, player(sim, frame))['died']
        if mode == fx.HOLD:
            fx.play(sim.fx, {'sound': sound, 'particles': particles, 'camera': camera})
            sim.fx.clear()
        p, e = sim.player, sim.enemy
        world.append((round(p.world_x, 4), round(p.y, 4), p.health, round(e.world_x, 4), sim.score,
                      round(camera.x, 4)))
        senses.append((dict(sound.counts), len(particles.particles), round(camera.shake, 6)))
        if died:
            break
    return world, senses, sim


def test_held_effects_played_after_the_step_are_what_live_play_gives():
    live_world, live_senses, _ = _run(fx.LIVE)
    held_world, held_senses, _ = _run(fx.HOLD)
    assert held_world == live_world
    assert held_senses == live_senses
    assert live_senses[-1][0].get('shoot') and max(s[2] for s in live_senses) > 0   # it shot, and shook


def test_muted_effects_reach_no_device_and_change_nothing_in_the_world():
    live_world, _, _ = _run(fx.LIVE)
    muted_world, muted_senses, sim = _run(fx.MUTE)
    assert muted_world == live_world
    assert all(counts == {} and n == 0 and shake == 0 for counts, n, shake in muted_senses)
    assert sim.fx == []


def test_the_sim_never_reaches_a_device_but_through_its_outlets():
    """Held, not one call gets to a device that raises on every call."""
    class Untouchable:
        x = shake = 0.0

        def __getattr__(self, name):
            raise AssertionError(f'the sim reached past its outlet: {name}')

    sim = make_sim(LOADOUT).reset(seed=6)
    sim.fx_mode = fx.HOLD
    sim.sound = sim.particles = Untouchable()
    player = make_player('gunner', 2)
    for frame in range(20 * 60):
        sim.step(1 / 60, player(sim, frame))
    assert {e.device for e in sim.fx} == {'sound', 'particles', 'camera'}


def test_a_device_given_to_the_sim_is_held_behind_an_outlet():
    sim = make_sim()
    counted = CountingSound()
    sim.sound = counted
    assert isinstance(sim.sound, fx.Outlet) and sim.sound.device is counted
    sim.sound.play('coin')
    assert sim.sound.counts == {'coin': 1}            # what is not an effect is the device's own
    sim.camera.x = 120.0
    assert sim.camera.device.x == 120.0


def test_the_camera_s_follow_and_settle_are_its_update():
    a, b = game.Camera(), game.Camera()
    for cam in (a, b):
        cam.add_shake(10)
    a.update(500.0, 6)
    b.follow(500.0, 6)
    b.settle()
    assert (a.x, a.shake) == (b.x, b.shake)
