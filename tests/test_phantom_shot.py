"""The Phantom's shot is told before it is fired, and lands like every other hit.

It used to fire on a random roll the same frame it decided to, from ~120px behind:
the ball was on the runner about 0.3 s after it first appeared, under a human's
reaction time, and it was a fifth of every hit the scripted players took.  Every
ability the Phantom has winds up first (PHANTOM_TELL_FRAMES); the shot now does
too, and a stun during the wind-up spoils it, as it does an ability's.  And a shot
that landed was the one hit with no sound and no shake.
"""

import pytest

from phantom.headless import game
from phantom.runner import make_sim
from phantom.nulls import NO_KEYS


def _armed_sim(monkeypatch):
    """A Phantom close behind the runner, at a level where it shoots, rolling every time."""
    sim = make_sim()
    sim.reset()
    e, p = sim.enemy, sim.player
    e.world_x = p.world_x - 200
    e.y, p.y = float(game.GROUND_Y), float(game.GROUND_Y)
    e.fireball_cooldown = 0
    monkeypatch.setattr(sim.rng, 'random', lambda: 0.0)       # its rolls are the run's own stream's
    return sim


def _tick(sim, frames=1):
    e = sim.enemy
    for _ in range(frames):
        e.update(sim.player, sim.world.platforms, sim.particles,
                 game.PHANTOM_SHOOTS_FROM_LEVEL, 60.0, sim.world.obstacles)


def test_the_shot_winds_up_before_it_is_fired(monkeypatch):
    sim = _armed_sim(monkeypatch)
    _tick(sim)
    assert sim.enemy.shot_charge > 0, "a roll that comes up starts the wind-up"
    assert not sim.enemy.fireballs, "nothing is fired on the frame it decides to"
    _tick(sim, game.PHANTOM_SHOT_TELL_FRAMES - 1)
    assert not sim.enemy.fireballs, "the whole wind-up runs before the ball leaves"
    _tick(sim)
    assert len(sim.enemy.fireballs) == 1


def test_the_wind_up_is_a_tell_you_can_hear(monkeypatch):
    sim = _armed_sim(monkeypatch)
    sim.enemy.update = lambda *a, **k: None          # step the sim, but arm the shot by hand
    sim.enemy.shot_charge_started = True
    sim.step(1 / 60, NO_KEYS)
    assert sim.sound.counts.get('phantom_charge') == 1


def test_a_stun_during_the_wind_up_spoils_the_shot(monkeypatch):
    sim = _armed_sim(monkeypatch)
    _tick(sim)
    assert sim.enemy.shot_charge > 0
    sim.enemy.stunned = 30
    _tick(sim, game.PHANTOM_SHOT_TELL_FRAMES + 5)
    assert sim.enemy.shot_charge == 0
    assert not sim.enemy.fireballs


def test_a_shot_that_lands_is_heard_and_felt():
    sim = make_sim()
    sim.reset()
    p, e = sim.player, sim.enemy
    p.invincible, p.shield_timer = 0, 0
    ball = game.Fireball(p.world_x, p.y - p.height // 2, 1, False)
    ball.vx = 0.0
    e.fireballs.append(ball)
    shake_before = sim.camera.shake
    health = p.health
    sim.step(1 / 60, NO_KEYS)
    assert p.health == health - game.PHANTOM_FIREBALL_DAMAGE
    assert p.last_hurt_by == 'phantom_shot'
    assert sim.sound.counts.get('damage', 0) >= 1
    assert sim.camera.shake > shake_before


def test_the_tell_is_long_enough_to_react_to():
    # ~0.25 s to react and a few frames to leave the ball's line: under 0.35 s is a coin toss
    assert game.PHANTOM_SHOT_TELL_FRAMES / 60 >= 0.35
