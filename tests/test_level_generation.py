"""Level generation: no soft-locks, and coins on one uniform grid.

The trap these guard against was reported from play: the player stood under
the end of a low ledge with a wall flush in front.  Every jump hit the ledge,
the wall could not be passed, and the player has no way to move backwards.
The old rule kept a wall's *centre* 40px from a ledge, so a 50px wall could
end 15px from it -- narrower than the player.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.perception import gap_distance, wall_distance
from phantom.runner import make_sim
from phantom.seeding import set_seed

SEEDS = range(12)


def _world(seed, chunks=60):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.allowed_obstacle_types = ["barrier"]
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return world


def test_the_generator_knows_the_players_real_size():
    player = game.Player(game.SPAWN_X, game.SPAWN_Y)
    assert (player.width, player.height) == (game._PLAYER_W, game._PLAYER_H)


# ---- coins -------------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_coins_sit_on_one_uniform_grid(seed):
    world = _world(seed)
    spacing = game._COIN_SPACING_X
    xs = {c.x for c in world.coins}
    assert all(x % spacing == spacing // 2 for x in xs)
    slots = range(spacing // 2, 60 * game.CHUNK_WIDTH, spacing)
    for x in slots:
        if x in xs or x < game.SPAWN_X + 50:
            continue
        # the only empty slots are ones a power-up already occupies
        assert any(abs(p.x - x) < 40 for p in world.powerups), f"no coin at x={x}"


@pytest.mark.parametrize("seed", SEEDS)
def test_coins_float_a_fixed_height_and_never_inside_anything(seed):
    world = _world(seed)
    for coin in world.coins:
        c = game._COIN_CLEARANCE
        tops = [p.y for p in world.platforms if p.x - c <= coin.x <= p.x + p.width + c]
        tops += [o.get_rect().top for o in world.obstacles
                 if abs(o.x - coin.x) <= o.width // 2 + c]
        surface = min(tops) if tops else game.GROUND_Y - game._COIN_AIR_LIFT
        assert coin.y == surface - game._COIN_Y_ABOVE_SURFACE
        # the coin's 8px disc and most of its glow touch nothing solid -- not
        # merely a centre outside the rect, which still let one weld itself
        # to a wall's corner
        solids = [p.get_rect() for p in world.platforms] + [o.get_rect() for o in world.obstacles]
        assert not any(r.inflate(24, 24).collidepoint(coin.x, coin.y) for r in solids), coin.x


def test_placing_a_coin_does_not_touch_the_world_rng():
    import random
    random.seed(1)
    expected = random.random()
    random.seed(1)
    game.Coin(1000, 500)
    assert random.random() == expected


# ---- traps -------------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_no_ground_wall_crowds_a_ledge(seed):
    world = _world(seed)
    ledges = [p.get_rect() for p in world.platforms if p.height < 100]
    for wall in world.obstacles:
        if wall.y != game.GROUND_Y:
            continue
        r = wall.get_rect()
        for ledge in ledges:
            gap = max(ledge.left - r.right, r.left - ledge.right)
            assert gap >= game._JUMP_CLEARANCE, (tuple(r), tuple(ledge))


@pytest.mark.parametrize("seed", SEEDS)
def test_no_ledge_you_can_walk_under_reaches_a_gap(seed):
    world = _world(seed)
    ground = sorted((p.get_rect() for p in world.platforms if p.height >= 100),
                    key=lambda r: r.left)
    gaps = [(a.right, b.left) for a, b in zip(ground, ground[1:]) if b.left > a.right]
    for p in world.platforms:
        if p.height >= 100:
            continue
        if p.y + p.move_range + p.height > game.GROUND_Y - game._PLAYER_H:
            continue                                   # a step: jumped onto, not walked under
        for left, right in gaps:
            reaches = (p.x - game._JUMP_CLEARANCE < right
                       and p.x + p.width + game._JUMP_CLEARANCE > left)
            assert not reaches, ((p.x, p.y, p.width), (left, right))


def _careful_jumper():
    """Hold forward; jump a wall or gap within 90px, holding the key for a full jump."""
    pg = game.pygame
    state = {"hold": 0, "rest": 0}

    def act(sim, step):
        held = {pg.K_RIGHT}
        p = sim.player
        if state["hold"]:
            held.add(pg.K_SPACE)
            state["hold"] -= 1
            if not state["hold"]:
                state["rest"] = 2
        elif state["rest"]:
            state["rest"] -= 1
        elif p.on_ground and min(gap_distance(p, sim.world.platforms),
                                 wall_distance(p, sim.world.platforms, sim.world.obstacles)) < 90:
            held.add(pg.K_SPACE)
            state["hold"] = 17
        return Keys(held)

    return act


@pytest.mark.parametrize("seed", range(4))
def test_a_player_who_jumps_obstacles_is_never_stuck(seed):
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    act = _careful_jumper()
    last, still, longest = None, 0, 0
    for step in range(6000):
        sim.player.health = sim.player.max_health
        sim.step(1 / 60, act(sim, step))
        x = sim.player.world_x
        still = still + 1 if last is not None and x - last < 0.5 else 0
        longest = max(longest, still)
        last = x
    assert longest < 180, f"seed {seed}: player made no progress for {longest} frames"
