"""Balance rules from the game review: speed ceiling, fair pits, threat pressure.

Each of these came out of simulated play.  A careful scripted player that
jumps anything within 90px died in a pit only one way: it jumped a wall and
came down in a gap just behind it, further out the faster the run.
"""

import pytest

from phantom.headless import game
from phantom.seeding import set_seed


# ---- speed ---------------------------------------------------------------------

def test_speed_rises_towards_a_ceiling():
    assert game.speed_factor(0) == 1.0
    assert game.speed_factor(5) < game.speed_factor(10) < game.speed_factor(40)
    assert game.speed_factor(10_000) == pytest.approx(1 + game.SPEED_RAMP_MAX)


@pytest.mark.parametrize("difficulty", [0, 4, 10, 40])
def test_the_chaser_keeps_pace_with_the_player_at_every_difficulty(difficulty):
    player = game.Player()
    enemy = game.ChaserEnemy(game.SPAWN_X - 120, game.GROUND_Y)
    enemy.update(player, [], game.ParticleSystem(), difficulty, game_time=60)
    player_full = game.BASE_SCROLL_SPEED * game.speed_factor(difficulty) * game.FULL_SPEED_MULT
    assert enemy.base_speed * enemy.SPRINT_MULT > player_full


# ---- pits ----------------------------------------------------------------------

def _world(seed, speed, chunks=100):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.allowed_obstacle_types = ["barrier"]
    world.speed_factor = speed
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return world


@pytest.mark.parametrize("speed", [1.0, 1.9])
@pytest.mark.parametrize("seed", range(8))
def test_a_jump_over_a_wall_never_comes_down_in_a_pit(seed, speed):
    world = _world(seed, speed)
    reach = world.landing_reach()
    ground = sorted((p.get_rect() for p in world.platforms if p.height >= 100), key=lambda r: r.left)
    gaps = [(a.right, b.left) for a, b in zip(ground, ground[1:]) if b.left > a.right]
    assert gaps, "no gaps generated: the test would pass vacuously"
    for wall in world.obstacles:
        if wall.y != game.GROUND_Y:
            continue
        r = wall.get_rect()
        for left, right in gaps:
            if r.right <= left:
                assert left - r.right >= reach, (tuple(r), (left, right))
            else:
                assert r.left - right >= game._JUMP_CLEARANCE, (tuple(r), (left, right))


def test_the_landing_zone_grows_with_speed():
    world = game.InfiniteWorldGenerator()
    slow = world.landing_reach()
    world.speed_factor = 1.9
    assert world.landing_reach() > 1.8 * slow


# ---- threats ---------------------------------------------------------------------

def test_the_bomber_keeps_pressing_after_the_rest_levels_off():
    heli = game.HeliBomber()
    assert heli.drop_interval(0) == 20.0
    assert heli.drop_interval(8) == 10.0
    assert heli.drop_interval(16) < heli.drop_interval(8)
    assert heli.drop_interval(100) == 6.0
