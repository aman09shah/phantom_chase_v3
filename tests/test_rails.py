"""The middle of the street: grind rails (rails.py).

43% of a run had no platform below the skyline on the screen.  What is held here: a rail is a choice that holds nobody up, it is
ridden from the street over its gaps at any pace, it is faster than on foot, and the Phantom can follow.
"""
import pickle

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

pg = game.pygame
NONE, HOLD = Keys(), Keys({pg.K_SPACE})
FAST = 50                       # the street's pace at 3,000 m


def _street(difficulty=0):
    """A runner under way on one bare street, the Phantom kept out of it."""
    set_seed(7)
    s = make_sim({**game.STARTER_LOADOUT}).reset()
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.cyber_gun.appear_time = s.heli_bomber.appear_time = float('inf')
    s.game_time = 30.0 + difficulty * game.DIFFICULTY_STEP_PX / 60
    s.enemy.active = False
    for _ in range(30):
        s.step(1 / 60, NONE)
    return s


def _jump_at(s, x):
    """Run to *x* and jump there, the key let go at the top."""
    while s.player.world_x < x:
        s.step(1 / 60, NONE)
    for _ in range(12):
        s.step(1 / 60, HOLD)


def _rail(s, ahead=500):
    """A rail as the generator lays one, on a bare street."""
    w = s.world
    w.speed_factor, w.flight, c = game.speed_factor(s._distance_difficulty()), 0, int((s.player.world_x + ahead) // game.CHUNK_WIDTH) + 1
    w._rail(c, game.districts.DISTRICTS[0])
    made = [p for p in w.platforms if p.rail]
    assert len(made) == len(tuning.RAIL_SPANS_S)
    return made


def _paced(difficulty=FAST):
    s = _street()
    s._distance_difficulty = lambda: float(difficulty)
    for _ in range(30):
        s.step(1 / 60, NONE)
    return s


def _ride(s, spans, hop):
    """Onto the first span and on, jumping at each lit end if *hop*: the frames held to a line, and the spans reached."""
    p, up, held, reached = s.player, 0, 0, []
    _jump_at(s, spans[0].x - 90)
    for _ in range(420):
        r = p.rail
        if r is not None:
            held += 1
            assert p.y == pytest.approx(r.top_at(p.world_x), abs=1)         # to the line, however it bends
            if r not in reached:
                reached.append(r)
            if hop and not r.last and r.x + r.width - p.world_x < r.lit / 2:
                up = 16
        s.step(1 / 60, HOLD if up else NONE)
        up = max(0, up - 1)
        if reached and p.on_ground and p.rail is None:
            break
    return held, reached


@pytest.mark.parametrize('difficulty', [2, 10, FAST])
def test_a_rail_is_ridden_from_the_street_over_its_gaps_and_throws_you_off_its_end(difficulty):
    s = _paced(difficulty)
    spans = _rail(s)
    p, highest = s.player, 999
    was = p.launch
    thrown = []
    p.launch = lambda power: (thrown.append(power), was(power))
    held, reached = _ride(s, spans, hop=True)
    assert reached == spans and thrown == [tuning.RAIL_FLING]
    assert held > 120                                       # two seconds of it, at any pace
    assert p.world_x > spans[-1].x + spans[-1].width + 250


def test_on_a_rail_you_are_faster_than_on_foot_and_back_to_your_pace_after():
    s = _paced()
    spans = _rail(s)
    p = s.player
    _jump_at(s, spans[0].x - 90)
    while p.world_x < spans[0].x + spans[0].width - 60:
        s.step(1 / 60, NONE)
    assert p.vx == pytest.approx(p.running_speed() * tuning.RAIL_PACE, rel=0.02)
    for _ in range(200):
        s.step(1 / 60, NONE)
    assert p.on_ground and p.vx == pytest.approx(p.running_speed(), rel=0.01)


def test_a_rail_s_gap_missed_is_only_the_street_again_and_the_street_under_one_is_free():
    s = _paced()
    spans = _rail(s)
    held, reached = _ride(s, spans, hop=False)
    assert reached == spans[:1] and s.player.y == game.GROUND_Y and s.player.health == s.player.max_health
    s = _paced()
    spans = _rail(s)
    while s.player.world_x < spans[-1].x + spans[-1].width:
        was = s.player.world_x
        s.step(1 / 60, NONE)
        assert s.player.rail is None and s.player.world_x > was + 1


@pytest.mark.parametrize('difficulty', [5, FAST])
def test_the_phantom_follows_a_runner_up_a_rail(difficulty):
    s = _paced(difficulty)
    spans = _rail(s)
    p, e = s.player, s.enemy
    _jump_at(s, spans[0].x - 90)
    e.active, e.world_x, e.y, e.stunned = True, p.world_x - 220, float(game.GROUND_Y), 0
    for _ in range(200):
        s.step(1 / 60, NONE)
        p.health = p.max_health
        if e.on_ground and spans[0].over(e.world_x) and e.y < game.GROUND_Y - 100:
            return
    pytest.fail("it never got up there")


def test_a_jump_from_right_under_a_rail_comes_up_through_it():
    s = _paced()
    spans = _rail(s)
    p, highest = s.player, 999
    while p.world_x < spans[0].x + 30:
        s.step(1 / 60, NONE)
    for _ in range(30):
        s.step(1 / 60, HOLD)
        highest = min(highest, p.y)
    assert highest < spans[0].top_at(spans[0].x) - 10       # it did not bump a head
    assert tuning.RAIL_FOOT <= game._SAFE_JUMP_HEIGHT


def test_rails_come_from_their_distance_on_and_nothing_is_in_their_way():
    since = tuning.RAIL_FROM_M * tuning.PX_PER_M / game.CHUNK_WIDTH
    rails = 0
    for seed in range(5):
        for start in (0, 200):
            set_seed(seed)
            w = game.InfiniteWorldGenerator()
            w.calendar = True
            for c in range(start, start + 45):
                w.speed_factor = game.speed_factor(c * game.CHUNK_WIDTH / game.DIFFICULTY_STEP_PX + 1)
                w.generate_chunk(c)
            for r in (p for p in w.platforms if p.rail):
                rails += r.ramp
                assert r.chunk_id >= since
                right = r.x + r.width + (0 if r.last else tuning.RAIL_GAP_S * 500)
                line = tuning.RAIL_Y + tuning.RAIL_SAG
                for q in w.platforms:
                    if not (q.rail or q.is_ground or q.x >= right or q.x + q.width <= r.x):
                        assert q.y - q.move_range > line, (seed, r.x, q.x, q.y)
                assert not any(q.route and q.x < r.x + r.width and q.x + q.width > r.x for q in w.platforms), (seed, r.x, 'a rooftop under it')
                assert not any(r.x < g.x < right for g in w.lasers)
                assert not any(o.active and r.x < o.x < right and o.get_rect().top < line for o in w.obstacles)
    assert rails > 30


def test_no_coin_of_the_street_or_its_rooftops_hangs_in_a_rail_s_line():
    """A high ledge laid later under a rail put its coins on the line, and a rooftop run under one put its arcs there."""
    for seed in (1, 2, 15, 53, 58):
        set_seed(seed)
        w = game.InfiniteWorldGenerator()
        w.allowed_obstacle_types = ['barrier']
        for chunk in range(60):
            w.generate_chunk(chunk)
        rails = [p for p in w.platforms if p.rail]
        assert rails
        assert not [(seed, c.kind, c.x) for c in w.coins for p in rails
                    if p.over(c.x) and -12 < c.y - p.top_at(c.x) < p.height + 12]


def test_a_ride_is_in_a_runs_snapshot():
    s = _paced()
    spans = _rail(s)
    _jump_at(s, spans[0].x - 90)
    while s.player.rail is None:
        s.step(1 / 60, NONE)
    player, platforms = pickle.loads(pickle.dumps((s.player, s.world.platforms)))
    assert player.rail in platforms and player.rail.rider == s.player.rail.rider
