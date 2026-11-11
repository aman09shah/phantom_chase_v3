"""A person's Phantom has moves of its own (Aman, 11 November: "lack of movements/options while
playing as phantom making it absolutely boring"): a pounce on a tap of DASH, a double jump, and
its tricks chosen by the player, each on a cooldown of its own, where SUPER walked a fixed cycle
on a long timer and mostly did nothing."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.runner import make_sim

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}
DASH, JUMP, BACK, SUPER = pygame.K_LSHIFT, pygame.K_SPACE, pygame.K_LEFT, game.SUPER_KEY


@pytest.fixture
def sim():
    s = make_sim().reset(seed=12, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, dict(MAXED))])
    s.god = True
    w = s.world                                         # a bare street
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.runners[0].player.world_x = s.enemy.world_x + 2000    # far off: nothing is caught
    return s


def step(sim, *held, n=1):
    for _ in range(n):
        sim.step(1 / 60, [Keys(set(held)), NO_KEYS])


def test_a_tap_of_dash_pounces_after_a_tell(sim):
    e = sim.enemy
    step(sim, n=30)
    run = abs(e.vx)
    step(sim, DASH)
    step(sim)
    assert e.pounce_tell > 0                                    # it crouches first: the tell
    step(sim, n=game.VERSUS_POUNCE_TELL_FRAMES + 3)
    assert e.vx > run * 2 and e.pouncing > 0


def test_a_pounce_waits_on_its_cooldown(sim):
    e = sim.enemy
    step(sim, DASH)
    step(sim, n=game.VERSUS_POUNCE_TELL_FRAMES + game.VERSUS_POUNCE_FRAMES + 2)
    assert not e.pounce_ready()
    step(sim, DASH)
    assert e.pounce_tell == 0
    step(sim, n=int(game.VERSUS_POUNCE_COOLDOWN_S * 60))
    assert e.pounce_ready()


def test_dash_held_on_after_the_pounce_sprints_on_the_tank(sim):
    e = sim.enemy
    step(sim, DASH, n=game.VERSUS_POUNCE_TELL_FRAMES + game.VERSUS_POUNCE_FRAMES + 20)
    assert e.sprint_fuel < game.VERSUS_SPRINT_S * 60


def test_it_jumps_twice_and_no_more(sim):
    e = sim.enemy
    step(sim, n=10)
    step(sim, JUMP)
    step(sim, n=12)
    assert not e.on_ground
    step(sim, JUMP)
    assert e.vy < 0                                             # the second jump, in the air
    step(sim, n=20)
    vy = e.vy
    step(sim, JUMP)
    assert e.vy >= vy                                           # a third does nothing


@pytest.mark.parametrize('held, trick', [((), 'rage'), ((BACK,), 'stealth'), ((JUMP,), 'phase_shift')])
def test_super_picks_the_trick_by_what_is_held_and_it_comes_at_once(sim, held, trick):
    e = sim.enemy
    step(sim, *held)
    step(sim, SUPER, *held)
    assert e.telegraph == trick or e.current_ability == trick


def test_each_trick_has_a_cooldown_of_its_own(sim):
    e = sim.enemy
    step(sim, SUPER)
    step(sim, n=game.PHANTOM_TELL_FRAMES + game.RAGE_FRAMES + 2)
    assert e.current_ability is None and not e.trick_ready('rage')
    step(sim, SUPER)
    assert e.telegraph is None                                  # rage again: not yet
    step(sim, BACK)
    step(sim, SUPER, BACK)
    assert e.telegraph == 'stealth'                             # another trick: ready


def test_the_scripted_phantom_has_none_of_it():
    s = make_sim().reset(seed=3)
    e = s.enemy
    assert e.pilot is None and e.pounce_tell == 0 and e.pouncing == 0
