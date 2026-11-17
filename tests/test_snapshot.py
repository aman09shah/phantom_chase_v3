"""Saving a run and putting it back (SimCore.snapshot / restore): what rollback netcode does
whenever a late input shows its guess was wrong -- back to the last frame both machines agree
on, then the frames since stepped again with the input as it really was."""

import time

import pygame

from phantom.headless import game
from phantom.nulls import NO_KEYS, CountingSound, Keys
from phantom.runner import make_sim
from phantom_chase import fx

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}


def _room(seed=31):
    return make_sim().reset(seed=seed, seats=[Seat(Seat.RUNNER, dict(MAXED)), Seat(Seat.RUNNER, dict(MAXED)),
                                              Seat(Seat.PHANTOM)])


def _keys(frame):
    return [Keys({pygame.K_SPACE}) if frame % 45 == 0 else NO_KEYS,
            Keys({pygame.K_LSHIFT}) if frame % 70 < 8 else NO_KEYS,
            Keys({pygame.K_LSHIFT}) if frame % 100 < 50 else Keys({pygame.K_f}) if frame % 61 == 0 else NO_KEYS]


def _where(sim):
    return (sim.frame, sim.camera.x, round(sim.enemy.world_x, 6), sim.rng.getstate()[1][:4],
            tuple((round(s.player.world_x, 6), round(s.player.y, 6), s.player.health, s.score, s.player.coins)
                  for s in sim.runners),
            len(sim.world.platforms), len(sim.world.coins), sum(c.collected for c in sim.world.coins))


def test_a_run_put_back_plays_on_exactly_as_it_did():
    sim = _room()
    for frame in range(600):
        sim.step(1 / 60, _keys(frame))
    saved = sim.snapshot()
    later = []
    for frame in range(600, 1500):
        sim.step(1 / 60, _keys(frame))
        later.append(_where(sim))
    sim.restore(saved)
    again = []
    for frame in range(600, 1500):
        sim.step(1 / 60, _keys(frame))
        again.append(_where(sim))
    assert again == later


def test_a_snapshot_is_not_changed_by_the_run_going_on():
    sim = _room()
    for frame in range(300):
        sim.step(1 / 60, _keys(frame))
    saved = sim.snapshot()
    here = _where(sim)
    for frame in range(300, 900):
        sim.step(1 / 60, _keys(frame))
    sim.restore(saved)
    assert _where(sim) == here
    sim.restore(saved)                                  # and it can be gone back to again
    assert _where(sim) == here


def test_putting_back_keeps_the_devices_and_the_effects_mode():
    sound = CountingSound()
    sim = _room()
    sim.sound = sound
    sim.fx_mode = fx.MUTE
    saved = sim.snapshot()
    sim.fx_mode = fx.LIVE
    sim.restore(saved)
    assert sim.sound.device is sound and sim.fx_mode == fx.LIVE
    for frame in range(300):
        sim.step(1 / 60, _keys(frame))
    assert sound.counts                                 # the sounds still reach the real device


def test_saving_and_putting_back_fit_in_a_frame_many_times_over():
    """Rollback may go back eight frames and step them all again inside one 16.7 ms frame."""
    sim = _room()
    for frame in range(1200):
        sim.step(1 / 60, _keys(frame))
    timings = []                    # the best of several: a laptop on battery, or seven other
    for _ in range(5):              # workers, slows a batch without the code being any slower
        t = time.perf_counter()
        for _ in range(10):
            sim.restore(sim.snapshot())
        timings.append((time.perf_counter() - t) / 10)
    each = min(timings)
    assert each < 0.002, f'{each * 1000:.2f} ms a save and restore'


def test_a_gate_zaps_a_phantom_once_even_after_the_run_is_put_back():
    """A gate remembered whom it had zapped by id(), the object's address: a run put back is all
    new objects, so after a rollback the same gate zapped the same Phantom again -- and two
    machines, which put back different frames, disagreed on how many times."""
    sim = make_sim().reset(seed=3)
    gate = game.LaserGate(sim.player.world_x + 3000, 30)
    sim.world.lasers[:] = [gate]
    e = sim.enemy
    e.world_x, e.y, e.stunned = float(gate.x), float(game.GROUND_Y), 0
    sim._update_lasers(sim._events())
    assert sim.laser_zaps == 1
    sim.restore(sim.snapshot())
    sim.enemy.stunned = 0                               # recovered, and still in the beam
    sim._update_lasers(sim._events())
    assert sim.laser_zaps == 1
