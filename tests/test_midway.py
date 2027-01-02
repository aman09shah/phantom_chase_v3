"""The middle level (phantom_chase/midway.py): small platforms between the low ledges and the skyline.

What is held here: they take nothing from the street they are over, overlap and crowd nothing, are ones a jump can use at
every speed, and a body meets them as they look.
"""
import functools
import random

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts, midway
from phantom_chase.tuning import MID_DROP_REACH, MID_FROM_CHUNK, MID_HEADROOM, MID_HIGH, MID_LOW, SPIKES_FROM_CHUNK

pg = game.pygame
NONE, HOLD = Keys(), Keys({pg.K_SPACE})
STREET = game.GROUND_Y
CW = game.CHUNK_WIDTH
MID_Y, MID_STEP_Y, THICK = STREET - 170, STREET - 88, 25         # a platform and a step, for the bodies below


# ---- the streets the generator makes ---------------------------------------------------------------

def _build(seed, chunks, middle=True):
    w = game.InfiniteWorldGenerator(random.Random(seed))
    w.calendar, w.player_health_ratio, w.mid_level = True, 0.5, middle          # hurt, so that heals are laid as well
    for c in range(chunks):
        w.speed_factor = game.speed_factor(c * CW / game.DIFFICULTY_STEP_PX + 1)
        w.generate_chunk(c)
    return w


@functools.lru_cache(maxsize=None)
def _streets(seeds=40, chunks=70):
    """Streets built as a run builds them, faster as they go."""
    return [_build(seed, chunks) for seed in range(seeds)]


def _floors():
    """(world, its landing reach there, the platform, what stands on it) of every middle platform."""
    for w in _streets():
        for p in w.platforms:
            if p.thin:
                reach = int(game._LANDING_REACH * game.speed_factor((p.x // CW) * CW / game.DIFFICULTY_STEP_PX + 1))
                yield w, reach, p, [o for o in w.obstacles if o.y == p.y and p.x < o.x < p.x + p.width]


def test_the_rest_of_the_street_is_the_same_with_them_or_without():
    """They are added to a street, and never in place of any of it."""
    for seed in range(8):
        a, b = _build(seed, 70, False), _build(seed, 70)
        up = {(o.x, o.y) for p in b.platforms if p.thin for o in b.obstacles if o.y == p.y and p.x < o.x < p.x + p.width}
        assert ([(p.x, p.y, p.width) for p in a.platforms] == [(p.x, p.y, p.width) for p in b.platforms if not p.thin])
        assert [(o.x, o.y, o.otype) for o in a.obstacles] == [(o.x, o.y, o.otype) for o in b.obstacles if (o.x, o.y) not in up]
        assert [(c.x, c.y) for c in a.coins] == [(c.x, c.y) for c in b.coins if c.kind != 'mid']
        for name in ('pads', 'vents', 'lasers', 'loads', 'powerups'):
            assert [q.x for q in getattr(a, name)] == [q.x for q in getattr(b, name)], name
        assert a.gaps == b.gaps


def test_there_are_plenty_small_ones_at_all_heights_with_walls_and_spikes_on_some():
    floors = list(_floors())
    metres = 40 * (70 - MID_FROM_CHUNK) * CW / game.PX_PER_M
    assert len(floors) / metres * 100 > 2
    high = [STREET - p.y for _, _, p, _ in floors if STREET - p.y >= MID_LOW]
    assert min(high) < MID_LOW + 20 and max(high) > MID_HIGH - 20 and max(high) <= MID_HIGH
    assert all(p.width <= 1.1 * reach + 60 for _, reach, p, _ in floors)            # crossed in a jump or so: never a street
    on = [o.otype for *_, obs in floors for o in obs]
    assert 0.12 < len(on) / len(high) < 0.4 and {'barrier', 'hazard'} == set(on)
    for w, _, p, obs in floors:
        assert p.x // CW >= MID_FROM_CHUNK and (p.x // CW >= SPIKES_FROM_CHUNK or all(o.otype == 'barrier' for o in obs))


def test_they_overlap_and_crowd_nothing():
    for w, _, floor, mine in _floors():
        box = floor.get_rect()
        for p in w.platforms:
            r = p.get_rect()
            if p is floor or p.is_ground or r.right <= box.left or r.left >= box.right:
                continue
            assert abs(r.y - box.y) >= 75, (box, r)             # one over another has a body's room between
            if r.y < box.y and not p.thin:
                assert box.y - r.bottom >= MID_HEADROOM and not mine, (box, r)
        for o in w.obstacles:
            r = o.get_rect()
            assert o in mine or not box.inflate(20, 20).colliderect(r), (box, r)
            assert not (o.breakable and r.left < box.right and r.right > box.left), (box, r)
        spans = w.columns + w.keep_clear + [g.span for g in w.lasers] + [(ld.left, ld.right) for ld in w.loads]
        assert not any(a < box.right and b > box.left for a, b in spans), box
        solid = [box] + [o.get_rect() for o in mine]
        for c in w.coins:
            assert not any(r.inflate(20, 20).collidepoint(c.x, c.y) for r in solid), (box, c.x, c.y)
        for pu in w.powerups:
            assert not any(r.inflate(50, 50).collidepoint(pu.x, pu.y) for r in solid), (box, pu.x, pu.y)


def test_each_is_a_jump_from_something_and_coming_down_off_it_is_safe():
    for w, reach, floor, mine in _floors():
        h, left, right = STREET - floor.y, floor.x, floor.x + floor.width
        below = [p for p in w.platforms if p is not floor and not p.sky or p.thin and p.x < left]
        assert h <= game._SAFE_JUMP_HEIGHT or any(
            p.y - floor.y <= game._SAFE_JUMP_HEIGHT and 0 <= left - p.x and left - p.x - p.width <= reach / 2 for p in below
            if not p.is_ground), (left, h)
        assert not any(a < right + MID_DROP_REACH * reach and b > right - 20 for a, b in w.gaps), (left, h)
        for o in w.obstacles:
            if o.otype == 'hazard' and o.y == STREET:
                assert not right - 20 < o.x < right + reach * 0.9, (right, o.x)
        for o in mine:                                          # room to land before it, and to leave after
            r = o.get_rect()
            assert r.left - left >= 0.45 * reach and right - r.right >= 0.3 * reach, (left, r, right)
            assert not any(q.y == STREET and abs(q.x - o.x) < 75 for q in w.obstacles), (left, o.x)


def test_none_hangs_over_the_clear_street_a_district_opens_on():
    assert not any(districts.in_breather(int(p.x // CW)) for _, _, p, _ in _floors() if p.x % CW > 400)


def test_the_widths_they_are_laid_out_with_are_the_hazards_own():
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
    f = game.Platform(s.player.world_x + ahead, y, width, THICK)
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
