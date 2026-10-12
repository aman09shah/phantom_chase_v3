"""Level generation: no soft-locks, coins on one uniform grid, and routes that are fair.

The trap these guard against was reported from play: the player stood under
the end of a low ledge with a wall flush in front.  Every jump hit the ledge,
the wall could not be passed, and the player has no way to move backwards.
The old rule kept a wall's *centre* 40px from a ledge, so a 50px wall could
end 15px from it -- narrower than the player.
"""

from itertools import pairwise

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
    xs = {c.x for c in world.coins if c.kind == "grid"}
    assert all(x % spacing == spacing // 2 for x in xs)
    slots = range(spacing // 2, 60 * game.CHUNK_WIDTH, spacing)
    for x in slots:
        if x in xs or x < game.SPAWN_X + 50:
            continue
        # the only empty slots are ones a power-up already occupies, or a rooftop
        # run's, a gap's trail or a bulkhead's ledge replaces
        routed = any(a <= x <= b for a, b in world.routes + world.trails + world.lures)
        assert routed or any(abs(p.x - x) < 40 for p in world.powerups), f"no coin at x={x}"


@pytest.mark.parametrize("seed", SEEDS)
def test_nothing_solid_touches_a_coin(seed):
    world = _world(seed)
    solids = [p.get_rect() for p in world.platforms] + [o.get_rect() for o in world.obstacles]
    for coin in world.coins:
        # the coin's 8px disc and most of its glow touch nothing solid -- not
        # merely a centre outside the rect, which still let one weld itself
        # to a wall's corner
        assert not any(r.inflate(24, 24).collidepoint(coin.x, coin.y) for r in solids), (coin.kind, coin.x)


@pytest.mark.parametrize("seed", SEEDS)
def test_grid_coins_float_a_fixed_height(seed):
    world = _world(seed)
    for coin in (c for c in world.coins if c.kind == "grid"):
        c = game._COIN_CLEARANCE
        tops = [p.y for p in world.platforms if p.x - c <= coin.x <= p.x + p.width + c]
        tops += [o.get_rect().top for o in world.obstacles
                 if abs(o.x - coin.x) <= o.width // 2 + c]
        surface = min(tops) if tops else game.GROUND_Y - game._COIN_AIR_LIFT
        assert coin.y == surface - game._COIN_Y_ABOVE_SURFACE


@pytest.mark.parametrize("seed", SEEDS)
def test_gaps_have_a_trail_that_arcs_over_them(seed):
    world = _world(seed)
    for left, right in world.gaps:
        over = [c for c in world.coins if c.kind == "trail" and left - 60 <= c.x <= right + 60]
        if not over:
            # only where a wall stands on the jump, and the grid's coins stay
            assert any(left - 110 < o.x < right + 110 for o in world.obstacles), (left, right)
            continue
        assert len(over) >= 3, (left, right)
        mid = [c for c in over if left <= c.x <= right]
        assert mid, (left, right)
        top = min(c.y for c in mid)
        assert top < game.GROUND_Y - game._COIN_Y_ABOVE_SURFACE - 20        # it rises over the gap
        assert game.GROUND_Y - top < game._MAX_JUMP_HEIGHT + 45           # within a jump's reach


def _roofs(world):
    return sorted((p for p in world.platforms if getattr(p, "route", False)), key=lambda p: p.x)


@pytest.mark.parametrize("seed", SEEDS)
def test_rooftop_runs_are_fair(seed):
    world = _world(seed)
    roofs = _roofs(world)
    assert roofs, "no rooftop run in 60 chunks"
    by_chunk = {}
    for roof in roofs:
        by_chunk.setdefault(roof.chunk_id, []).append(roof)
    for run in by_chunk.values():
        assert 3 <= len(run) <= 4
        first = run[0]
        assert game.GROUND_Y - first.y <= game._SAFE_JUMP_HEIGHT        # one safe jump up
        for a, b in pairwise(run):
            assert 0 < b.x - (a.x + a.width) <= 90                      # gaps a sprint jump clears
            assert abs(a.y - b.y) <= 20
        for roof in run:
            # high enough to walk under, and no wall or spike below
            assert roof.y + roof.height <= game.GROUND_Y - game._PLAYER_H
            assert not any(roof.x - 60 < o.x < roof.x + roof.width + 60
                           for o in world.obstacles if o.y == game.GROUND_Y)


@pytest.mark.parametrize("seed", SEEDS)
def test_rooftops_pay_more_than_the_street(seed):
    world = _world(seed)
    for roof in _roofs(world):
        on_top = [c for c in world.coins if c.kind == "roof" and roof.x <= c.x <= roof.x + roof.width]
        assert len(on_top) >= roof.width // game.ROOF_COIN_SPACING
    street = [c for c in world.coins if c.kind == "grid"
              and any(a <= c.x <= b for a, b in world.routes)]
    assert not street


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
    # Only ledges low enough to block a jump can trap anyone against a wall; the
    # skyline tier is 300px overhead, so a wall below one crowds nothing.
    head_at_apex = game.GROUND_Y - game._MAX_JUMP_HEIGHT - game._PLAYER_H
    ledges = [p.get_rect() for p in world.platforms
              if p.height < 100 and p.y - p.move_range + p.height >= head_at_apex]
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
    # The trap is a ledge whose underside a jump from the street actually hits.
    # The skyline tier is 300px up: a jump tops out well below it, so walking
    # under one of those is just walking down the street.
    head_at_apex = game.GROUND_Y - game._MAX_JUMP_HEIGHT - game._PLAYER_H
    for p in world.platforms:
        if p.height >= 100:
            continue
        if p.y + p.move_range + p.height > game.GROUND_Y - game._PLAYER_H:
            continue                                   # a step: jumped onto, not walked under
        if p.y - p.move_range + p.height < head_at_apex:
            continue                                   # out of reach overhead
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
