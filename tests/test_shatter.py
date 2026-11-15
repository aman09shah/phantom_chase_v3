"""A bulkhead smashed by Breakthrough shatters, and its shards lie in the street.

The shards are the trap: a Phantom that runs through them trips and is stunned --
once, because a field it has kicked apart is no longer in the way.
"""

import pytest

from phantom.headless import game as g
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import shatter
from phantom_chase.tuning import (BREAKTHROUGH_DURATION, BULKHEAD_STAGGER, BULKHEAD_STEP_W,
                                  BULKHEAD_STEPS)


@pytest.fixture
def sim():
    set_seed(0)
    sim = make_sim({}, sound=CountingSound())
    sim.reset()
    sim.game_time = 20.0
    return sim


def _wall_ahead(sim, gap=40):
    p = sim.player
    x0 = p.world_x + p.width / 2 + gap
    steps, _ = g.bulkhead(x0, 99, ('bulkhead', 99))
    sim.world.obstacles.extend(steps)
    return x0, x0 + BULKHEAD_STEPS * BULKHEAD_STEP_W


def _smash(sim):
    sim.player.breakthrough_timer = BREAKTHROUGH_DURATION
    for _ in range(30):
        sim.step(1 / 60, Keys())
        if sim.bulkheads_broken:
            return
    raise AssertionError("the wall never broke")


def test_a_shattered_wall_leaves_its_shards_where_it_stood(sim):
    left, right = _wall_ahead(sim)
    _smash(sim)
    assert len(sim.rubble) == 1
    field = sim.rubble[0]
    assert field.left <= left and field.right >= right


@pytest.fixture
def no_leash(monkeypatch):
    """The runner is put well clear in these: the Phantom is not carried up behind them."""
    monkeypatch.setattr(g, 'PHANTOM_LEASH_PX', 10 ** 6)


def test_the_phantom_trips_on_the_shards_and_only_once(sim, no_leash):
    _wall_ahead(sim)
    _smash(sim)
    field, p, e = sim.rubble[0], sim.player, sim.enemy
    p.world_x = field.right + 900                   # well clear: this is about the Phantom
    p.invincible = 10 ** 6
    e.world_x, e.y, e.stunned = field.left - 60, g.GROUND_Y, 0
    stuns = e.stun_count
    for _ in range(400):
        sim.step(1 / 60, Keys())
        if e.world_x > field.right + 40:
            break
    assert e.stun_count == stuns + 1
    assert not field.armed


def test_the_trip_is_as_long_as_a_blaster_stun(sim, no_leash):
    _wall_ahead(sim)
    _smash(sim)
    field, e = sim.rubble[0], sim.enemy
    sim.player.world_x, sim.player.invincible = field.right + 900, 10 ** 6
    e.world_x, e.y, e.stunned = field.left + 5, g.GROUND_Y, 0
    sim.step(1 / 60, Keys())
    assert e.stunned >= BULKHEAD_STAGGER - 2


def test_breaking_it_with_the_phantom_close_behind_does_not_stun_it_on_the_spot(sim):
    """It is the shards that do it now, when it gets to them."""
    left, _ = _wall_ahead(sim, gap=60)
    e = sim.enemy
    e.world_x, e.stunned = sim.player.world_x - 260, 0
    stuns = e.stun_count
    _smash(sim)
    assert e.stun_count == stuns


def test_a_phantom_up_on_the_rooftops_passes_over_them(sim):
    _wall_ahead(sim)
    _smash(sim)
    field, e = sim.rubble[0], sim.enemy
    sim.player.world_x, sim.player.invincible = field.right + 900, 10 ** 6
    e.world_x, e.y, e.stunned = field.left + 5, g.GROUND_Y - 200, 0
    e.on_ground = False
    stuns = e.stun_count
    sim._trip_on_rubble(e)
    assert e.stun_count == stuns


def test_shards_far_behind_are_swept_away(sim):
    _wall_ahead(sim)
    _smash(sim)
    sim.player.world_x += 6 * g.WIDTH
    sim.camera.update(sim.player.world_x, 0)
    sim.camera.x = sim.player.world_x - 300
    sim.step(1 / 60, Keys())
    assert sim.rubble == []


# ---- the shards themselves -----------------------------------------------------------

def test_every_shard_comes_to_rest_on_the_street_inside_the_field():
    field = shatter.Rubble(1000, 1280, seed=7)
    for shard in shatter.shard_poses(field, age=10_000):
        x, y, _ = shard
        assert field.left - 1 <= x <= field.right + 1
        assert y == pytest.approx(g.GROUND_Y, abs=8)


def test_the_shards_fly_before_they_land():
    field = shatter.Rubble(1000, 1280, seed=7)
    early = shatter.shard_poses(field, age=6)
    assert any(y < g.GROUND_Y - 40 for _, y, _ in early)


def test_the_shards_lie_the_same_way_every_frame():
    a = shatter.shard_poses(shatter.Rubble(1000, 1280, seed=3), age=500)
    b = shatter.shard_poses(shatter.Rubble(1000, 1280, seed=3), age=500)
    assert a == b
