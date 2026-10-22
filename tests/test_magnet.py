"""The magnet power-up: a coin it pulls always reaches the runner.

It pulled a coin a tenth of the way to the runner each frame, in the world.  A coin behind a
runner moving at v px a frame closes only when a tenth of its distance beats v, so it settled
10 v behind: at the speed power-up or in a dash that is 100-150 px, inside the pull's reach and
outside the pickup's, and the coin floated along behind the runner, through the chase, until
the runner slowed.  The pull is now made in the runner's frame for a coin behind it, so it
closes by a tenth of its distance each frame however fast the runner goes.
"""

import math

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


def _street(abilities=None):
    set_seed(3)
    sim = make_sim(abilities or {})
    sim.move_unlocks = ()
    sim.reset()
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    p = sim.player
    p.world_x, p.y, p.vy, p.on_ground = 20_000.0, float(game.GROUND_Y), 0.0, True
    p.distance = p.world_x - game.SPAWN_X
    sim.camera.x = p.world_x - game.SPAWN_X
    sim.enemy.world_x = p.world_x - 4_000
    p.magnet_timer = game.MAGNET_FRAMES
    return sim


def _coin_beside(sim, dx, dy):
    """A coin *dx*, *dy* from the runner's middle: in the pull's reach, out of the pickup's."""
    p = sim.player
    coin = game.Coin(p.world_x + dx, p.y - p.height // 2 + dy)
    sim.world.coins.append(coin)
    return coin


def _distance(sim, coin):
    p = sim.player
    return math.hypot(coin.x - p.world_x, coin.y - (p.y - p.height // 2))


def _pull(sim, coin, keys=lambda frame: set(), frames=40):
    """Distances frame by frame until the coin is collected (or *frames* run out)."""
    seen = []
    for f in range(frames):
        sim.step(1 / 60, Keys(keys(f)))
        if coin.collected:
            return seen, f
        seen.append(_distance(sim, coin))
    return seen, None


SPOTS = [(-60, -100), (0, -120), (-110, -40), (40, -125)]     # behind, over, low behind, ahead and high


@pytest.mark.parametrize("dx,dy", SPOTS)
def test_a_pulled_coin_reaches_the_runner_with_the_speed_power_up(dx, dy):
    sim = _street()
    p = sim.player
    p.speed_boost_timer, p.boost = game.SPEED_BOOST_FRAMES, 1.0      # eased all the way in
    for _ in range(5):
        sim.step(1 / 60, Keys(set()))
    assert p.vx > game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT * game.SPEED_BOOST_MULT * 0.99
    coin = _coin_beside(sim, dx, dy)
    seen, at = _pull(sim, coin)
    assert at is not None, f"still {seen[-1]:.0f} px off after {len(seen)} frames: {[round(d) for d in seen]}"


@pytest.mark.parametrize("dx,dy", SPOTS)
def test_a_pulled_coin_reaches_the_runner_through_a_dash(dx, dy):
    sim = _street({'dash': 1})
    p = sim.player
    p.speed_boost_timer, p.boost = game.SPEED_BOOST_FRAMES, 1.0
    for _ in range(5):
        sim.step(1 / 60, Keys(set()))
    coin = _coin_beside(sim, dx, dy)
    seen, at = _pull(sim, coin, keys=lambda f: {pg.K_LSHIFT} if f == 0 else set())
    assert p.dash_cooldown > 0, "never dashed"
    assert at is not None, f"still {seen[-1]:.0f} px off after {len(seen)} frames: {[round(d) for d in seen]}"


def test_the_pull_still_looks_like_a_pull():
    """Not a snap: a coin at the edge of the reach takes a few frames to come in, closer each one."""
    sim = _street()
    p = sim.player
    p.speed_boost_timer, p.boost = game.SPEED_BOOST_FRAMES, 1.0
    for _ in range(5):
        sim.step(1 / 60, Keys(set()))
    coin = _coin_beside(sim, -100, -100)
    seen, at = _pull(sim, coin)
    assert at is not None and at >= 3, (at, seen)
    assert all(b < a for a, b in zip(seen, seen[1:])), seen


def test_a_coin_out_of_the_pull_s_reach_is_left_alone():
    sim = _street()
    reach = game.MAGNET_PULL_RADIUS
    coin = _coin_beside(sim, -reach - 40, 0)
    x, y = coin.x, coin.y
    sim.step(1 / 60, Keys(set()))
    assert (coin.x, coin.y) == (x, y) and not coin.collected
