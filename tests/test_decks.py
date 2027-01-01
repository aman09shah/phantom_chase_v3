"""The middle of the street: decks with a ramp up to them, and cargo haulers to land on and ride (decks.py).

43% of a run had no platform below the skyline on the screen.  What is held here: both are a choice that holds nobody up, the
ramp is run up without a jump, a hauler carries whoever lands on it, and the Phantom can follow.
"""
import pickle

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import decks
from phantom_chase.tuning import (DECK_THICK, HAULER_COINS_AT, HAULER_CRUISE_Y, HAULER_PACE, HAULER_PARK, HAULER_W, RAMP_FOOT, RAMP_W)

pg = game.pygame
NONE, HOLD = Keys(), Keys({pg.K_SPACE})
TOP = 410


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


def _deck(s, ahead=400, width=400):
    x = s.player.world_x + ahead
    made = [decks.Ramp(x, TOP, RAMP_W), decks.Deck(x + RAMP_W, TOP, width)]
    s.world.platforms.extend(made)
    return made


def _hauler(s, ahead=400):
    h = decks.Hauler(s.player.world_x + ahead, game.GROUND_Y - HAULER_PARK)
    s.world.platforms.append(h)
    return h


def _jump_at(s, x):
    """Run to *x* and jump there, the key let go at the top."""
    while s.player.world_x < x:
        s.step(1 / 60, NONE)
    for _ in range(12):
        s.step(1 / 60, HOLD)


def test_one_jump_onto_the_ramp_and_running_on_takes_you_up_to_the_deck():
    s = _street()
    ramp, deck = _deck(s)
    p = s.player
    _jump_at(s, ramp.x - 70)
    on_ramp = airborne = 0
    while p.world_x < deck.x + 100:
        was = p.world_x
        s.step(1 / 60, NONE)
        assert p.world_x > was + 1, "held up on the way"
        if p.on_ground:
            on_ramp += ramp.over(p.world_x)
        elif on_ramp:
            airborne += 1
    assert on_ramp > 10 and not airborne                    # run up, feet on it all the way
    assert (p.on_ground, p.y) == (True, TOP)


@pytest.mark.parametrize('keys', [NONE, HOLD], ids=['running', 'jumping'])
def test_the_street_under_a_deck_and_a_hauler_holds_nobody_up(keys):
    """Run or jump straight through them from below: no end to run into, and no head bumped on the way up."""
    s = _street()
    ramp, deck = _deck(s)
    h = _hauler(s, 1400)
    p, slowest = s.player, 99.0
    while p.world_x < h.x + HAULER_W + 100 and p.world_x < deck.x + 3000:
        was = p.world_x
        s.step(1 / 60, keys if s.frame % 40 < 20 else NONE)
        slowest = min(slowest, p.world_x - was)
    assert slowest > 1
    if keys is NONE:
        assert p.y == game.GROUND_Y and not h.pace          # never lifted onto either, and it was not set off


def test_a_jump_from_right_under_a_hauler_comes_up_through_it_and_lands_on_it():
    s = _street()
    h = _hauler(s, -60)
    p, highest = s.player, 999
    for _ in range(45):
        s.step(1 / 60, HOLD if highest > 540 else NONE)
        highest = min(highest, p.y)
    assert highest < h.parked - 10                          # its bed did not bump a head
    assert h.pace and p.y < game.GROUND_Y - 50


@pytest.mark.parametrize('difficulty', [0, 8])
def test_a_hauler_landed_on_lifts_off_and_gives_a_ride(difficulty):
    s = _street(difficulty)
    h = _hauler(s)
    p = s.player
    _jump_at(s, h.x - 70)
    rode, highest, start = 0, h.y, h.x
    for _ in range(400):
        s.step(1 / 60, NONE)
        if p.on_ground and h.over(p.world_x, p.width / 2) and p.y < game.GROUND_Y - 10:
            rode, highest = rode + 1, min(highest, p.y)
        elif rode:
            break
    assert rode >= 60                                       # a second of it at the least
    assert highest == pytest.approx(HAULER_CRUISE_Y, abs=12)
    assert h.pace == pytest.approx(p.running_speed() * HAULER_PACE, rel=0.05)
    assert h.x - start > 200
    for _ in range(90):
        s.step(1 / 60, NONE)
    assert h.y < HAULER_CRUISE_Y - 100                      # and left, it flies off


def test_the_phantom_follows_a_runner_up_the_ramp():
    s = _street()
    ramp, deck = _deck(s, width=3000)
    p, e = s.player, s.enemy
    _jump_at(s, ramp.x - 70)
    e.active, e.world_x, e.y, e.stunned = True, p.world_x - 220, float(game.GROUND_Y), 0
    for _ in range(300):
        s.step(1 / 60, NONE)
        p.health = p.max_health
        if e.on_ground and deck.over(e.world_x) and abs(e.y - TOP) < 2:
            return
    pytest.fail("it never got up there")


def test_every_way_up_is_one_safe_jump_from_the_street():
    assert max(RAMP_FOOT, HAULER_PARK) + 4 <= game._SAFE_JUMP_HEIGHT        # 4: how far a waiting hauler bobs


def _streets(seeds=12, chunks=40):
    for seed in range(seeds):
        set_seed(seed)
        w = game.InfiniteWorldGenerator()
        w.calendar = True
        for c in range(chunks):
            w.generate_chunk(c)
        yield w


def test_the_generator_gives_the_middle_something_and_never_through_something_else():
    ramps = haulers = 0
    for w in _streets():
        thin = [p for p in w.platforms if p.thin]
        ramps += sum(p.ramp for p in thin)
        haulers += sum(p.flies for p in thin)
        for r in (p for p in thin if p.ramp):
            deck = next(p for p in thin if p.x == r.x + r.width and not p.ramp)
            assert deck.y == r.y                            # it arrives level with its deck
            box = deck.get_rect()
            for q in w.platforms:
                if q is not deck and not q.ramp:
                    assert not box.colliderect(q.get_rect().inflate(0, 2 * DECK_THICK)), (deck.x, q.x, q.y)
        for h in (p for p in thin if p.flies):              # the way it flies is clear of decks
            assert not any(h.x < d.x + d.width and d.x < h.x + HAULER_COINS_AT + HAULER_W for d in thin if d is not h), h.x
    assert ramps >= 40 and haulers >= 15


def test_a_hauler_under_way_is_in_a_runs_snapshot():
    h = decks.Hauler(0, 500)
    h.pace, h.vx = 5.0, 2.0
    again = pickle.loads(pickle.dumps(h))
    for _ in range(50):
        h.update(1.0), again.update(1.0)
    assert (h.x, h.y) == (again.x, again.y)
