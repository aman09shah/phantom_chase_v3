"""Coins and power-ups: placed so they read as a path, not scattered over one.

Measured over 8 seeds of 200 chunks before this was written: 36% of power-ups sat on a
coin, 6% against a wall or spikes, 519 pairs of coins overlapped, and street coins came
one every 400 px against the rooftops' 90-100.
"""

import math
import random

import pytest

from phantom.headless import game as g

SEEDS = range(6)
# Coins a chunk paid on average, measured the same way before the lines: what a run
# earns is what the shop's prices were set against, so the lines keep it.
COINS_PER_CHUNK_BEFORE = 5.71


def _world(seed, chunks=200):
    random.seed(seed)
    w = g.InfiniteWorldGenerator()
    w.allowed_obstacle_types = ['barrier', 'hazard']
    for c in range(chunks + 3):
        w.speed_factor = g.speed_factor(c / 8 + 1)
        w.generate_chunk(c)
    return w


@pytest.fixture(scope="module")
def worlds():
    return [_world(s) for s in SEEDS]


def test_power_ups_never_sit_on_a_coin(worlds):
    for w in worlds:
        for p in w.powerups:
            assert all(math.hypot(c.x - p.x, c.y - p.y) >= g.POWERUP_COIN_GAP for c in w.coins), (p.ptype, p.x)


def test_power_ups_stand_clear_of_walls_spikes_and_gaps(worlds):
    """Reaching for one should never mean running into spikes for it."""
    for w in worlds:
        for p in w.powerups:
            assert not any(o.get_rect().inflate(2 * g.POWERUP_CLEAR_PX, 2 * g.POWERUP_CLEAR_PX)
                           .collidepoint(p.x, p.y) for o in w.obstacles), (p.ptype, p.x)
            assert not any(a - g.POWERUP_CLEAR_PX < p.x < b + g.POWERUP_CLEAR_PX for a, b in w.gaps), p.x


def test_power_ups_stand_clear_of_launch_pads_and_vents(worlds):
    """One in ten sat on a launch pad, so taking it threw you to the rooftops; some in a vent."""
    for w in worlds:
        spans = [(pad.x - g.PAD_W / 2, pad.x + g.PAD_W / 2) for pad in w.pads]
        spans += [(v.x - v.width / 2, v.x + v.width / 2) for v in w.vents]
        for p in w.powerups:
            assert not any(a - g.POWERUP_CLEAR_PX < p.x < b + g.POWERUP_CLEAR_PX for a, b in spans), (p.ptype, p.x)


def test_power_ups_float_where_the_coins_do(worlds):
    """At 80 px over the street they needed a jump, where coins at 45 are run through."""
    for w in worlds:
        assert w.powerups
        for p in w.powerups:
            assert p.y == w._coin_height(p.x), (p.ptype, p.x, p.y)


def test_a_run_pays_about_what_it_did(worlds):
    per_chunk = sum(len(w.coins) for w in worlds) / (200 * len(worlds))
    assert abs(per_chunk - COINS_PER_CHUNK_BEFORE) / COINS_PER_CHUNK_BEFORE <= 0.10, per_chunk


# Power-ups a chunk carried on average before: one with nowhere safe to stand is left out
# now, and there must still be about as many.
POWERUPS_PER_CHUNK_BEFORE = 0.175


def test_power_ups_come_about_as_often_as_before(worlds):
    per_chunk = sum(len(w.powerups) for w in worlds) / (200 * len(worlds))
    assert per_chunk >= 0.9 * POWERUPS_PER_CHUNK_BEFORE, per_chunk


def _drawn_extent(ptype):
    """How wide and tall a power-up's white outline is drawn, glow left out."""
    surf = g.pygame.Surface((200, 200), g.pygame.SRCALPHA)
    pu = g.PowerUp(100, 100, ptype)
    pu.phase = 0.0
    pu.draw(surf, 0, 0.0)
    xs, ys = [], []
    for x in range(200):
        for y in range(200):
            r, gr, b, a = surf.get_at((x, y))
            if a > 200 and min(r, gr, b) > 230:
                xs.append(x)
                ys.append(y)
    return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def test_the_heal_is_drawn_bigger_than_the_other_power_ups():
    """The one you need when you are low on pips was the smallest thing on the street."""
    hw, hh = _drawn_extent("heal")
    for other in ("shield", "speed", "magnet"):
        ow, oh = _drawn_extent(other)
        assert hw > ow and hh > oh, (other, (hw, hh), (ow, oh))


def test_the_tutorials_power_ups_float_where_a_runs_do(monkeypatch):
    """At 30 px the bigger heal bobbed down to within a few px of the street.  (The course has
    none now -- THE CHASE's shield was never taught -- but one put back floats as a run's.)"""
    import dataclasses
    course = g.tut.COURSE
    first = dataclasses.replace(course[0], pieces=course[0].pieces + (('powerup', 500, 'heal'),))
    monkeypatch.setattr(g.tut, 'COURSE', (first,) + course[1:])
    world = g.TutorialWorld()
    for c in range(0, 60):
        world.generate_chunk(c)
    assert world.powerups
    assert all(p.y == g.GROUND_Y - g._COIN_Y_ABOVE_SURFACE for p in world.powerups)
