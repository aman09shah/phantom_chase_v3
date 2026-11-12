"""A run with more than one player in it (multiplayer Phase 0): a seat each, runners and the
Phantom's, stepped by one sim (SimCore.seats)."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.players.archetypes import make_player
from phantom.runner import make_sim
from phantom_chase.tuning import VERSUS_SPAWN_GAP

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}


def _room(*roles, seed=21):
    return make_sim().reset(seed=seed, seats=[Seat(role, dict(MAXED)) for role in roles])


def _trail(sim, frames, keys_for):
    seen = []
    for frame in range(frames):
        sim.step(1 / 60, keys_for(sim, frame))
        seen.append(tuple((round(s.player.world_x, 3), round(s.player.y, 3), s.player.health)
                          for s in sim.runners) + (round(sim.enemy.world_x, 3),))
    return seen


def test_one_seat_given_is_the_run_on_your_own():
    alone = make_sim(dict(MAXED)).reset(seed=4)
    seated = make_sim().reset(seed=4, seats=[Seat(Seat.RUNNER, dict(MAXED))])
    player = make_player('gunner', 1)
    again = make_player('gunner', 1)
    assert _trail(alone, 30 * 60, player) == _trail(seated, 30 * 60, again)


def test_every_runner_has_a_body_of_their_own_and_keys_of_their_own():
    sim = _room(Seat.RUNNER, Seat.RUNNER)
    a, b = (seat.player for seat in sim.runners)
    assert a is not b and b.world_x - a.world_x == VERSUS_SPAWN_GAP
    jump = Keys({pygame.K_SPACE})
    for frame in range(12):
        events = sim.step(1 / 60, [NO_KEYS, jump if frame == 2 else NO_KEYS])
    assert isinstance(events, list) and len(events) == 2
    assert a.y == game.GROUND_Y and b.y < game.GROUND_Y          # only the one who jumped is up
    assert sim.player is a                                       # the shell reads the first seat


def test_a_room_s_run_is_the_same_run_every_time():
    def play(sim, frame):
        return [make_player('cautious', 1)(sim, frame) if frame < 0 else
                (Keys({pygame.K_SPACE}) if frame % 50 == 0 else NO_KEYS),
                Keys({pygame.K_LEFT}) if frame % 90 < 30 else NO_KEYS]
    assert _trail(_room(Seat.RUNNER, Seat.RUNNER), 20 * 60, play) == \
        _trail(_room(Seat.RUNNER, Seat.RUNNER), 20 * 60, play)


def test_the_phantom_catches_whoever_it_reaches_and_only_them():
    sim = _room(Seat.RUNNER, Seat.RUNNER)
    a, b = (seat.player for seat in sim.runners)
    b.world_x = a.world_x + 900                    # far ahead, out of reach
    e = sim.enemy
    e.world_x, e.y = a.world_x, a.y
    health = a.health, b.health
    for _ in range(3):
        sim.step(1 / 60, [NO_KEYS, NO_KEYS])
    assert a.health < health[0] and b.health == health[1]


def test_each_runner_keeps_their_own_coins_and_score():
    sim = _room(Seat.RUNNER, Seat.RUNNER)
    a, b = (seat.player for seat in sim.runners)
    coin = next(c for c in sim.world.coins if not c.collected)
    b.world_x, b.y = coin.x, coin.y + b.height // 2
    sim.step(1 / 60, [NO_KEYS, NO_KEYS])
    assert (a.coins_collected, b.coins_collected) == (0, 1)
    assert sim.runners[1].score > sim.runners[0].score


def test_the_phantom_goes_for_the_runner_nearest_it():
    sim = _room(Seat.RUNNER, Seat.RUNNER)
    a, b = (seat.player for seat in sim.runners)
    sim.enemy.world_x = b.world_x + 300            # past both: the second runner is nearer
    assert sim._quarry() is sim.runners[1]
    sim.enemy.world_x = a.world_x - 300
    assert sim._quarry() is sim.runners[0]


# ---- a person playing the Phantom ---------------------------------------------------------------

def _hunted(seed=21):
    return _room(Seat.RUNNER, Seat.PHANTOM, seed=seed)


def test_a_person_s_phantom_runs_on_by_itself_and_turns_back_with_holdback():
    sim = _hunted()
    e = sim.enemy
    assert e.pilot is not None and not e.auto_traverse
    for _ in range(60):
        sim.step(1 / 60, [NO_KEYS, NO_KEYS])
    on = e.world_x
    for _ in range(40):
        sim.step(1 / 60, [NO_KEYS, Keys({pygame.K_LEFT})])
    assert e.world_x < on and e.facing == -1


def test_its_sprint_is_dash_and_it_jumps_on_jump():
    walk, sprint = _hunted(), _hunted()
    for frame in range(90):
        walk.step(1 / 60, [NO_KEYS, NO_KEYS])
        sprint.step(1 / 60, [NO_KEYS, Keys({pygame.K_LSHIFT})])
    assert sprint.enemy.world_x > walk.enemy.world_x + 50
    sim = _hunted()
    for _ in range(5):
        sim.step(1 / 60, [NO_KEYS, NO_KEYS])
    sim.step(1 / 60, [NO_KEYS, Keys({pygame.K_SPACE})])
    sim.step(1 / 60, [NO_KEYS, Keys({pygame.K_SPACE})])
    assert sim.enemy.y < game.GROUND_Y


def test_it_fires_no_shot_and_starts_no_trick_on_its_own_or_when_asked():
    """A person's Phantom casts from its Eye (tests/test_phantom_kit.py): the scripted one's shot
    and its cycle of tricks are not a person's."""
    sim = _hunted()
    e = sim.enemy
    for frame in range(20 * 60):                   # long past when the controller would have
        sim.step(1 / 60, [NO_KEYS, Keys({pygame.K_f}) if frame % 50 == 0 else NO_KEYS])
    assert not e.fireballs and not e.shot_charge
    assert e.telegraph is None and e.current_ability is None


def test_shoot_is_its_wall_and_super_its_blink():
    sim = _hunted()
    e = sim.enemy
    e.dread = game.VERSUS_DREAD_MAX
    sim.step(1 / 60, [NO_KEYS, Keys({game.SUPER_KEY})])
    assert [h['kind'] for h in e.haunts] == ['blink']


def test_a_person_s_phantom_draws_nothing_from_the_run_s_stream():
    """The controller's rolls are the run's stream's; a person's choices are not rolls."""
    class NoRolls:
        def __getattr__(self, name):
            raise AssertionError(f"a person's Phantom rolled: {name}")

    sim = _hunted()
    sim.enemy.rng = NoRolls()
    cast = 0
    for frame in range(30 * 60):
        sim.step(1 / 60, [NO_KEYS, Keys({pygame.K_f}) if frame % 40 == 0 else
                          Keys({game.SUPER_KEY}) if frame % 97 == 0 else
                          Keys({game.BREAKTHROUGH_KEY}) if frame % 131 == 0 else NO_KEYS])
        cast += len(sim.haunt_events)
    assert cast > 0                                                     # and it did cast


@pytest.mark.parametrize('roles', [(Seat.PHANTOM,), (Seat.RUNNER, Seat.PHANTOM, Seat.PHANTOM, Seat.PHANTOM)])
def test_a_room_needs_a_runner_and_has_two_phantoms_at_most(roles):
    with pytest.raises(AssertionError):
        _room(*roles)


def test_a_runner_it_touches_is_caught_though_it_was_after_another():
    """Contact is every runner's, not only the one it was after (a catch then staggers it, as
    on your own, so it is one catch a frame)."""
    sim = _room(Seat.RUNNER, Seat.RUNNER)
    a, b = (seat.player for seat in sim.runners)
    e = sim.enemy
    e.world_x, e.y = a.world_x + 15, a.y
    b.world_x, b.y = e.world_x, a.y - 300          # right over it, out of reach: its quarry
    assert sim._quarry() is sim.runners[1]
    health = a.health
    sim.step(1 / 60, [NO_KEYS, NO_KEYS])
    assert a.health < health


# ---- 2v2: two Phantoms, a person each -----------------------------------------------------------

def test_a_second_phantom_seat_steers_a_second_phantom():
    sim = _room(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM, Seat.PHANTOM)
    e, r = sim.enemy, sim.rival
    assert r is not None and r.pilot is not None and r is not e and r.eid != e.eid
    for _ in range(60):
        sim.step(1 / 60, [NO_KEYS, NO_KEYS, NO_KEYS, Keys({pygame.K_LSHIFT})])
    assert r.target_vx > e.target_vx                # only the rival's player is sprinting
    for _ in range(30):
        sim.step(1 / 60, [NO_KEYS, NO_KEYS, Keys({pygame.K_LEFT}), NO_KEYS])
    assert e.facing == -1 and r.facing == 1


def test_either_phantom_catches_and_each_goes_for_the_runner_nearest_it():
    sim = _room(Seat.RUNNER, Seat.RUNNER, Seat.PHANTOM, Seat.PHANTOM)
    a, b = sim.runners
    b.player.world_x = a.player.world_x + 2000
    sim.enemy.world_x = a.player.world_x - 500
    sim.rival.world_x, sim.rival.y = b.player.world_x, b.player.y        # on b
    assert sim._quarry(sim.enemy) is a and sim._quarry(sim.rival) is b
    health = b.player.health
    sim.step(1 / 60, [NO_KEYS] * 4)
    assert b.player.health < health


def test_with_one_phantom_seat_there_is_no_rival():
    assert _room(Seat.RUNNER, Seat.PHANTOM).rival is None
    assert make_sim().reset(seed=2).rival is None


def test_a_runner_s_reversal_turns_the_room_s_phantom_whatever_seat_it_is_in():
    """With a Phantom in the first seat, the super read whichever seat the sim was left on (the
    bomb's slow never reached the shell that way).  The Reversal is the runner's who pressed it,
    and nothing slows the room."""
    sim = _room(Seat.PHANTOM, Seat.RUNNER, Seat.RUNNER)
    hunter = sim.seats[2]
    hunter.super_charge = game.SUPER_CHARGE
    sim.step(1 / 60, [NO_KEYS, NO_KEYS, Keys({game.SUPER_KEY})])
    assert hunter.hunt > 0 and sim.seats[1].hunt == 0
    assert sim.enemy.fleeing > 0 and sim.enemy.world_x > hunter.player.world_x
    assert sim.time_scale == 1.0
