"""The middle level (phantom_chase/midway.py): a second street half way up, with walls and spikes of its own.

What is held here: nothing in a stretch overlaps or crowds anything else, its distances are ones a jump can use at every
speed, a hazard is never on both floors at once, and a body meets it as it looks.
"""
import functools
import random

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts, midway
from phantom_chase.tuning import MID_APART, MID_FROM_CHUNK, MID_SIGHT, MID_STEP_Y, MID_THICK, MID_Y

pg = game.pygame
NONE, HOLD = Keys(), Keys({pg.K_SPACE})
STREET = game.GROUND_Y
CW = game.CHUNK_WIDTH


# ---- the streets the generator makes ---------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _streets(seeds=40, chunks=70):
    """Streets built as a run builds them, faster as they go: [(world, its landing reach where each stretch starts)]."""
    out = []
    for seed in range(seeds):
        w = game.InfiniteWorldGenerator(random.Random(seed))
        w.calendar, w.player_health_ratio = True, 0.5       # hurt, so that heals are laid as well
        reach, before = {}, -1
        for c in range(chunks):
            w.speed_factor = game.speed_factor(c * CW / game.DIFFICULTY_STEP_PX + 1)
            w.generate_chunk(c)
            if w.mid_to != before:
                before, reach[c] = w.mid_to, w.landing_reach()
        out.append((w, reach, before))
    return out


def _stretches():
    """(world, landing reach, steps, decks, hazards) of each stretch, left to right in each."""
    for w, reach, last in _streets():
        thin = [p for p in w.platforms if p.thin]
        starts = sorted(reach)
        for i, c in enumerate(starts):
            left, right = c * CW, starts[i + 1] * CW if i + 1 < len(starts) else 10 ** 9
            mine = sorted((p for p in thin if left <= p.x < right), key=lambda p: p.x)
            steps, decks = [p for p in mine if p.y == MID_STEP_Y], [p for p in mine if p.y == MID_Y]
            end = decks[-1].x + decks[-1].width
            hazards = sorted((o for o in w.obstacles if steps[0].x <= o.x <= end), key=lambda o: o.x)
            yield w, reach[c], steps, decks, hazards


def test_a_third_of_the_street_has_a_middle_level():
    chunks = sum(last is not None and 70 for _, _, last in _streets())
    decked = sum(p.width for w, _, _ in _streets() for p in w.platforms if p.thin and p.y == MID_Y)
    assert 0.2 < decked / (chunks * CW) < 0.45
    assert all(len(steps) == len(decks) >= 2 for _, _, steps, decks, _ in _stretches())


def test_nothing_overlaps_anything_in_it():
    """Its floors, and its walls and spikes, clear of each other and of everything else the street is made of."""
    for w, _, steps, decks, hazards in _stretches():
        for floor in steps + decks:
            box = floor.get_rect()
            truss = pg.Rect(box.x, box.y, box.w, box.h + 20)
            for p in w.platforms:
                if p is not floor:
                    gap = (0, 0) if p.thin else (40, 80)        # a step may run on under the deck it leads to
                    assert not truss.colliderect(p.get_rect().inflate(gap)), (floor.x, floor.y, p.x, p.y)
            for o in w.obstacles:
                r = o.get_rect()
                assert not truss.colliderect(r.move(0, -1)) or r.bottom == box.top, (floor.x, o.x, o.y)
            column = pg.Rect(box.x, 0, box.w, STREET)
            for left, right in w.columns:                       # a pad's throw and a vent
                assert not (left < box.right and right > box.left), (floor.x, left)
            for g in w.lasers:
                assert not (g.span[0] < box.right and g.span[1] > box.left), (floor.x, g.x)
            for ld in w.loads:
                assert not (ld.left < column.right and ld.right > column.left), (floor.x, ld.left)
            for left, right in w.gaps:
                assert not (left < box.right and right > box.left), (floor.x, left)


def test_every_coin_and_power_up_in_it_hangs_clear():
    """In no floor or hazard, and a power-up where taking it costs nothing."""
    seen = 0
    for w, _, steps, decks, hazards in _stretches():
        left, right = steps[0].x - 60, decks[-1].x + decks[-1].width + 60
        solid = [pg.Rect(f.x, f.y, f.width, f.height + 18) for f in steps + decks] + [o.get_rect() for o in hazards]
        for c in w.coins:
            if left < c.x < right:
                assert not any(r.inflate(24, 24).collidepoint(c.x, c.y) for r in solid), (c.x, c.y)
        for pu in w.powerups:
            if left < pu.x < right:
                seen += 1
                assert not any(r.inflate(60, 40).collidepoint(pu.x, pu.y) for r in solid), (pu.x, pu.y)
    assert seen > 20                                            # heals and power-ups are still met in one


def test_a_hazard_is_never_on_both_floors_at_once():
    """Half a jump or more between one floor's and the other's: there is always a clear floor, and time to change."""
    kinds = set()
    for _, reach, _, _, hazards in _stretches():
        kinds |= {(o.otype, o.y) for o in hazards}
        for a in hazards:
            for b in hazards:
                if a.y != b.y:
                    assert max(a.x, b.x) - min(a.x, b.x) - (a.width + b.width) / 2 >= reach / 2, (a.x, b.x)
    assert kinds == {(k, y) for k in ('barrier', 'hazard') for y in (STREET, MID_Y)}


def test_its_distances_are_ones_a_jump_can_use():
    jump = game._SAFE_JUMP_HEIGHT
    assert STREET - MID_STEP_Y <= jump and MID_STEP_Y - MID_Y <= jump
    assert STREET - (MID_Y + MID_THICK + 20) >= game._PLAYER_H + 50 + 20      # room to go over a wall under it
    for _, reach, steps, decks, hazards in _stretches():
        for a, b in zip(decks, decks[1:]):
            gap = b.x - a.x - a.width
            assert 80 <= gap <= reach / 1.2 * 0.7, (gap, reach)
            first = min(o.get_rect().left for o in hazards if o.y == MID_Y and o.x > b.x)
            assert first - b.x >= reach + MID_SIGHT             # a jump over the gap is down, and it has been seen
            street = min(o.get_rect().left for o in hazards if o.y == STREET and o.x > a.x + a.width)
            assert street - a.x - a.width >= 1.25 * reach + MID_SIGHT       # and so is one that misses, down on the street
        for o in hazards:                                       # the floor runs on past every hazard on it
            if o.y == MID_Y:
                deck = next(d for d in decks if d.x < o.x < d.x + d.width)
                assert deck.x + deck.width - o.get_rect().right >= reach


def test_it_has_its_street_to_itself_and_gives_it_back():
    for w, reach, last in _streets():
        for c in reach:
            assert c >= MID_FROM_CHUNK and not districts.in_breather(c)
        starts = sorted(reach)
        ends = [max(p.x + p.width for p in w.platforms if p.thin and p.x < (b or 10 ** 9) * CW) for b in starts[1:] + [None]]
        for end, nxt in zip(ends, starts[1:]):
            assert nxt * CW - end > MID_APART * CW


def test_the_widths_it_is_laid_out_with_are_the_hazards_own():
    assert midway.WIDE == {k: v['width'] for k, v in game.Obstacle.TYPES.items()}


# ---- what a body meets -----------------------------------------------------------------------------

def _street(difficulty=0, **kit):
    """A runner under way on one bare street, the Phantom kept out of it."""
    set_seed(7)
    s = make_sim({**game.STARTER_LOADOUT, **kit}).reset()
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, STREET, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers', 'loads'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.cyber_gun.appear_time = s.heli_bomber.appear_time = float('inf')
    s.game_time = 30.0 + difficulty * game.DIFFICULTY_STEP_PX / 60
    s.enemy.active = False
    for _ in range(30):
        s.step(1 / 60, NONE)
    return s


def _floor(s, ahead, width, y=MID_Y):
    f = game.Platform(s.player.world_x + ahead, y, width, MID_THICK)
    f.thin = f.sky = True
    s.world.platforms.append(f)
    return f


def _on_deck(s, width=6000):
    """The runner put down on a deck, running."""
    f = _floor(s, -500, width)
    s.player.y, s.player.vy = float(MID_Y), 0.0
    for _ in range(3):
        s.step(1 / 60, NONE)
    assert s.player.on_ground and s.player.y == MID_Y
    return f


def _hazard(s, ahead, kind, top):
    o = game.Obstacle(s.player.world_x + ahead, top, kind)
    s.world.obstacles.append(o)
    return o


def test_one_jump_onto_the_step_and_one_more_is_up_on_the_deck():
    """No second jump needed, so it is open to everyone."""
    s = _street(double_jump=0)
    p = s.player
    step = _floor(s, 300, 130, MID_STEP_Y)
    deck = _floor(s, 460, 1200)
    stood = set()
    for _ in range(240):
        jumping = p.world_x > step.x - 90 and not MID_Y - 1 <= p.y <= MID_Y and s.frame % 30 > 2     # a fresh press twice a second
        s.step(1 / 60, HOLD if jumping else NONE)
        if p.on_ground:
            stood.add(round(p.y))
        if p.world_x > deck.x + 500:
            break
    assert stood >= {STREET, MID_STEP_Y, MID_Y}, stood


@pytest.mark.parametrize('keys', [NONE, HOLD], ids=['running', 'jumping'])
def test_from_the_street_it_holds_nobody_up_and_bumps_no_head(keys):
    apexes = []
    for floored in (False, True):                       # a jump right under a deck goes as high as one on a bare street
        s = _street(double_jump=0)
        if floored:
            _floor(s, -500, 3000)
        apexes.append(min((s.step(1 / 60, HOLD), s.player.y)[1] for _ in range(20)))
    assert apexes[0] == apexes[1] and apexes[0] - s.player.height < MID_Y
    s = _street()
    p = s.player
    _floor(s, 200, 130, MID_STEP_Y), _floor(s, 360, 1500)
    start, slowest, highest = p.world_x, 99.0, STREET
    while p.world_x < start + 2200:
        was = p.world_x
        s.step(1 / 60, keys if s.frame % 40 < 20 else NONE)
        slowest, highest = min(slowest, p.world_x - was), min(highest, p.y)
    assert slowest > 1
    assert highest == STREET if keys is NONE else highest < MID_STEP_Y


def test_spikes_up_there_do_not_hurt_a_runner_who_jumps_under_them_but_do_on_the_deck():
    s = _street(double_jump=0)
    p = s.player
    _floor(s, 100, 3000)
    for k in range(60):
        _hazard(s, 200 + 35 * k, 'hazard', MID_Y)
    health, highest = p.health, STREET
    for _ in range(300):
        s.step(1 / 60, HOLD if s.frame % 45 < 20 else NONE)
        highest = min(highest, p.y)
    assert highest - p.height < MID_Y - 5 and p.health == health      # head among them, and not hurt
    s = _street()
    _on_deck(s)
    _hazard(s, 200, 'hazard', MID_Y)
    health = s.player.health
    for _ in range(90):
        s.step(1 / 60, NONE)
    assert s.player.health == health - 1


def test_a_wall_up_there_stops_a_runner_and_is_jumped_like_any_other():
    for jump in (False, True):
        s = _street()
        _on_deck(s)
        wall, p = _hazard(s, 400, 'barrier', MID_Y), s.player
        for _ in range(180):
            ahead = wall.get_rect().left - p.world_x
            s.step(1 / 60, HOLD if jump and -30 < ahead < 90 else NONE)
        assert (p.world_x > wall.x) is jump, p.world_x - wall.x
        assert p.y == MID_Y


@pytest.mark.parametrize('difficulty', [0, 3, 8, 20])
def test_however_a_runner_leaves_a_deck_they_are_down_before_the_next_thing_on_either_floor(difficulty):
    """At full speed, from the last of one deck: over the gap, or down through it, leapt or run off."""
    for leap in (False, True):
        s = _street(difficulty)
        s.world.speed_factor = game.speed_factor(s.difficulty)
        reach, p = s.world.landing_reach(), s.player
        deck = _on_deck(s, 1500)
        edge = deck.x + deck.width
        while p.world_x < edge - 12:
            s.step(1 / 60, NONE)
        while True:
            s.step(1 / 60, HOLD if leap and p.world_x < edge + reach / 2 else NONE)
            if p.on_ground and p.y > MID_Y:
                break
        assert p.world_x - edge <= 1.25 * reach, (difficulty, leap)


def test_the_phantom_follows_a_runner_up_and_comes_down_after_them():
    s = _street()
    p, e = s.player, s.enemy
    for k in range(8):
        _floor(s, 300 + 900 * k, 130, MID_STEP_Y)
    deck = _floor(s, -500, 9000)
    p.y = float(MID_Y)
    e.active, e.world_x, e.y, e.stunned = True, p.world_x - 250, float(STREET), 0
    for _ in range(600):
        s.step(1 / 60, NONE)
        p.health = p.max_health
        if e.on_ground and e.y == MID_Y:
            break
    else:
        pytest.fail("it never got up there")
    p.y = float(STREET)                                         # ...and the runner is down on the street again
    for _ in range(120):
        s.step(1 / 60, NONE)
        p.health = p.max_health
        if e.on_ground and e.y == STREET:
            return
    pytest.fail(f"it stayed up on the deck at {e.y}, {deck.x}")


def test_shots_pass_through_it_and_a_trap_and_a_bomb_land_on_it():
    s = _street()
    _on_deck(s)
    p = s.player
    fb = game.Fireball(p.world_x + 100, MID_Y + 4, 1, True, 1.0)
    p.fireballs.append(fb)
    for _ in range(6):
        s.step(1 / 60, NONE)
    assert fb.active
    assert s._ground_under(p.world_x + 100, MID_Y - 30) == MID_Y
    assert s.heli_bomber._target(p, s.world.platforms)[1] == MID_Y
    assert any(pl.thin for _, pl in s._trap_solids() if hasattr(pl, 'thin'))
