"""A person's Phantom in a VERSUS room.

It is HUNT's (Aman, 1 January: "in versus why is the phantom gameplay different than the hunt?"): the same seven
moves on the same keys, stepped by the same code (phantom_chase/hands.py), which tests/test_hunt.py tests.  Here is
what only a room has: more than one runner to be after, and more than one Phantom, each with moves of its own."""

import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.runner import make_sim
from phantom_chase import hands, versus
from phantom_chase.tuning import (HUNT_AMBUSH_AHEAD_PX, HUNT_AMBUSH_GONE_FRAMES, HUNT_DASH_COOLDOWN, HUNT_FEAT_POWER, HUNT_POWER,
                                  HUNT_POWER_PIP, HUNT_TRICK_TELL_FRAMES, PILOT_JAM_FRAMES)

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}
KEY = {move: codes[0] for move, codes in hands.KEYS.items()}


def room(runners=1, phantoms=1, far=2000):
    """A bare street, the runners *far* ahead of the Phantoms, whose moves are all back."""
    s = make_sim()
    s.rules = versus.VersusRules()
    s.reset(seed=12, seats=[Seat(Seat.PHANTOM) for _ in range(phantoms)] + [Seat(Seat.RUNNER, dict(MAXED)) for _ in range(runners)])
    s.rules.open(s)
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    for e in s.pilot_bodies():
        e.cool, e.power = dict.fromkeys(e.cool, 0), HUNT_POWER
        for k, seat in enumerate(s.runners):
            seat.player.world_x = e.world_x + far + 60 * k
    return s


def press(sim, *moves, by=0):
    keys = [NO_KEYS] * len(sim.seats)
    keys[by] = Keys({KEY[m] for m in moves})
    sim.step(1 / 60, keys)


def wait(sim, n=1):
    for _ in range(n):
        sim.step(1 / 60, [NO_KEYS] * len(sim.seats))


def caught(sim, e, p):
    """*e* put on top of *p*: whether it cost them a pip."""
    had = p.health
    p.invincible, e.attack_cooldown, e.stunned = 0, 0, 0
    e.world_x, e.y = p.world_x, p.y
    wait(sim)
    return p.health == had - 1


DID = {'dash': lambda sim, e: e.pouncing > 0, 'shoot': lambda sim, e: bool(e.fireballs),
       'stealth': lambda sim, e: e.current_ability == 'stealth', 'rage': lambda sim, e: e.rage_active,
       'phase_shift': lambda sim, e: e.buried, 'ambush': lambda sim, e: e.ambushing > 0, 'split': lambda sim, e: sim.echo is not None}


@pytest.mark.parametrize('move', hands.MOVES)
def test_every_one_of_hunt_s_moves_is_on_its_key_in_a_room(move):
    sim = room()
    e = sim.enemy
    wait(sim, 2)
    assert hands.ready(e, move)
    press(sim, move)
    did = False
    for _ in range(HUNT_TRICK_TELL_FRAMES + HUNT_AMBUSH_GONE_FRAMES + 4):
        did = did or DID[move](sim, e)
        wait(sim)
    assert did and not hands.ready(e, move)


def test_two_phantoms_have_a_set_of_moves_each():
    sim = room(runners=2, phantoms=2)
    e, r = sim.pilot_bodies()
    press(sim, 'dash', 'rage', by=1)
    wait(sim, HUNT_TRICK_TELL_FRAMES + 2)
    assert r.rage_active and not e.rage_active
    assert r.pounce_cooldown > HUNT_DASH_COOLDOWN / 2 and hands.ready(e, 'dash') and hands.ready(e, 'rage')


def test_a_pip_fills_the_meter_of_the_phantom_that_took_it_and_more_out_of_an_ability():
    sim = room(runners=2, phantoms=2)
    e, r = sim.pilot_bodies()
    a, b = (seat.player for seat in sim.runners)
    b.world_x = a.world_x + 400
    e.power = r.power = 0
    assert caught(sim, r, b)
    assert (e.power, r.power) == (0, HUNT_POWER_PIP)
    assert ('hit', 3) in sim.rules.events
    r.world_x = a.world_x - 1500                        # and off: the rest is the first one's
    b.world_x = a.world_x + 900
    press(sim, 'stealth')
    wait(sim, HUNT_TRICK_TELL_FRAMES + 2)
    assert hands.unseen(e) and caught(sim, e, a)
    assert (e.power, r.power) == (HUNT_FEAT_POWER, HUNT_POWER_PIP)


def test_a_split_waits_while_the_other_phantom_s_is_out():
    """There is one second Phantom on a street: taken from its owner, both meters would have bought one."""
    sim = room(runners=2, phantoms=2)
    e, r = sim.pilot_bodies()
    press(sim, 'split')
    wait(sim)
    assert sim.echo is not None and sim.echo.split_from is e and e.power < HUNT_POWER
    press(sim, 'split', by=1)
    wait(sim)
    assert sim.echo.split_from is e and r.power == HUNT_POWER


def test_an_ambush_comes_out_ahead_of_the_runner_it_was_called_on():
    """A runner who comes nearer while it is gone does not draw it off them."""
    sim = room(runners=2, far=500)
    e = sim.enemy
    a, b = (seat.player for seat in sim.runners)
    b.world_x = a.world_x + 400
    press(sim, 'ambush')
    for _ in range(HUNT_AMBUSH_GONE_FRAMES + 1):
        b.world_x, b.y = e.world_x + 5, a.y - 300
        wait(sim)
        if e.ambushing:
            break
    assert e.ambushing and abs(e.world_x - a.world_x - HUNT_AMBUSH_AHEAD_PX) < 60


def test_the_scripted_phantom_has_none_of_it():
    sim = make_sim().reset(seed=3)
    for _ in range(600):
        sim.step(1 / 60, NO_KEYS)
    assert sim.enemy.pilot is None and sim.enemy.pouncing == 0


# ---- a trap on a person's Phantom ----------------------------------------------------------------

def test_a_trap_jams_a_person_s_phantom_only_briefly():
    """Runners' traps kept a person's Phantom jammed, and so without its moves, for most of a round:
    a jam meant for the scripted Phantom's tricks locked a player out of playing."""
    sim = room()
    e = sim.enemy
    e.jam(10 * 60)
    assert e.jammed == PILOT_JAM_FRAMES < 10 * 60 and not hands.ready(e, 'rage')
    wait(sim, PILOT_JAM_FRAMES + 1)
    assert hands.ready(e, 'rage')


def test_the_scripted_phantom_is_jammed_for_as_long_as_ever():
    sim = make_sim().reset(seed=3)
    sim.enemy.jam(10 * 60)
    assert sim.enemy.jammed == 10 * 60
