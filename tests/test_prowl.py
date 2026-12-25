"""The Phantom as a person hunts with it (phantom_chase/prowl.py): what each move does, what the
street does to it, and that playing it better catches more."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim
from phantom_chase import bots, hunt, prowl, versus
from phantom_chase.tuning import (HUNT_BUMP_FRAMES, HUNT_DIVE_COOLDOWN_S, HUNT_HIT_GRACE_S, HUNT_HIT_STUN, HUNT_SHOT_SLOW_S,
                                  PHANTOM_SHOT_TELL_FRAMES, maxed_loadout)

Seat, FPS = game.Seat, 60
JUMP, DASH, SHOOT, RAGE, DIVE = pygame.K_SPACE, pygame.K_LSHIFT, pygame.K_f, pygame.K_b, pygame.K_q
GROUND_Y = game.GROUND_Y


def _hunt(runners=1, seed=5, flat=True):
    """A hunt under way; *flat*: on an endless bare street, so only what a test puts there is met."""
    sim = make_sim()
    sim.rules = hunt.HuntRules()
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM)] + [Seat(Seat.RUNNER, {**maxed_loadout(), 'super': 0})
                                                       for _ in range(runners)])
    if flat:
        w = sim.world
        w.platforms[:] = [game.Platform(-2000, GROUND_Y, 60000, 150, 0, rng=sim.rng)]
        for things in (w.obstacles, w.lasers, w.vents, w.pads):
            things.clear()
        w.update = lambda *a: None
    return sim


def _step(sim, *held, n=1):
    for _ in range(n):
        sim.step(1 / 60, [bots.Held(held)] + [NO_KEYS] * (len(sim.seats) - 1))


def _wall(sim, ahead):
    wall = game.Obstacle(sim.enemy.world_x + ahead, GROUND_Y, 'barrier', width=50, height=60, rng=game._NoPhase)
    sim.world.obstacles.append(wall)
    return wall


def _gap(sim, runner=1):
    return sim.seats[runner].player.world_x - sim.enemy.world_x


def _put(sim, gap, runner=1):
    p = sim.seats[runner].player
    p.world_x, p.y, p.invincible = sim.enemy.world_x + gap, float(GROUND_Y), 0


def test_a_pounce_catches_a_runner_the_marker_says_it_reaches_and_not_one_well_past_it():
    for over, caught in ((-15, 1), (70, 0)):
        sim = _hunt()
        _step(sim, n=40)
        _put(sim, sim.enemy.prowl.pounce_reach(sim.seats[1].player.vx) + over)
        _step(sim, DASH)
        _step(sim, n=22)
        assert len(sim.rules.catches) == caught


def test_a_shot_slows_a_runner_and_costs_them_no_pip():
    sim = _hunt()
    _step(sim, n=30)
    p = sim.seats[1].player
    pips = p.health
    _step(sim, SHOOT, n=PHANTOM_SHOT_TELL_FRAMES + 20)
    assert not sim.enemy.fireballs                          # held, it waits
    _step(sim)
    assert len(sim.enemy.fireballs) == 1                    # let go, it is gone
    for _ in range(90):
        if sim.seats[1].snared:
            break
        _step(sim)
    assert sim.seats[1].snared == round(HUNT_SHOT_SLOW_S * FPS)
    assert p.health == pips
    before = _gap(sim)
    _step(sim, n=60)
    assert before - _gap(sim) > 100


def test_rage_goes_through_a_wall_that_stops_it_otherwise():
    ran = {}
    for rage in (False, True):
        sim = _hunt()
        _step(sim, n=30)
        wall = _wall(sim, 300)
        _step(sim, *([RAGE] if rage else []))
        _step(sim, n=89)
        ran[rage] = sim.enemy.world_x - wall.x
        assert wall.active is not rage
    assert ran[False] < 0 < ran[True]


def test_running_into_a_wall_costs_it_ground_that_jumping_it_does_not():
    ended, slowed = {}, {}
    for jump in (False, True):
        sim = _hunt()
        _step(sim, n=30)
        start = sim.enemy.world_x
        _wall(sim, 160)
        slowed[jump] = 0
        for i in range(90):
            # one jumps before it, the other once it has run into it
            _step(sim, *([JUMP] if (i == 10 if jump else i == 40) else []))
            slowed[jump] += 0 < sim.enemy.target_vx < sim.enemy.prowl.full * 0.9
        ended[jump] = sim.enemy.world_x - start
    assert ended[True] > ended[False] + 60
    assert slowed == {False: HUNT_BUMP_FRAMES, True: 0}     # not only stopped: slow to get going


def test_a_pit_takes_it_and_it_climbs_out_past_it_having_lost_the_time():
    sim = _hunt()
    _step(sim, n=30)
    edge = sim.enemy.world_x + 200
    street = sim.world.platforms[0]
    street.width = edge - street.x
    sim.world.platforms.append(game.Platform(edge + 220, GROUND_Y, 50000, 150, 1, rng=sim.rng))
    fell = False
    for _ in range(4 * FPS):
        _step(sim)
        fell = fell or 'fell' in sim.enemy.prowl.events
        if fell:
            break
    assert fell and sim.enemy.stunned > 0
    assert sim.enemy.world_x >= edge + 220
    _step(sim, n=FPS)
    assert sim.enemy.stunned == 0 and sim.enemy.on_ground


def test_spikes_stagger_it_once_a_bed():
    sim = _hunt()
    _step(sim, n=30)
    sim.world.obstacles.append(game.Obstacle(sim.enemy.world_x + 200, GROUND_Y, 'hazard', rng=game._NoPhase))
    times = 0
    for _ in range(3 * FPS):
        _step(sim)
        times += 'spiked' in sim.enemy.prowl.events
    assert times == 1
    assert sim.world.obstacles[-1].spiked == {sim.enemy.eid}


def test_a_dive_stays_under_while_it_is_held_and_comes_up_into_the_runner_it_was_under():
    sim = _hunt(2)
    _step(sim, n=30)
    _put(sim, 120, runner=1)
    _put(sim, 700, runner=2)                    # the first runner checked is not the one it comes up into
    sim.seats[1], sim.seats[2] = sim.seats[2], sim.seats[1]
    near = sim.seats[2]
    _step(sim, DIVE)
    e = sim.enemy
    while e.prowl.diving:
        assert e.buried
        _step(sim, *([] if e.prowl.comes_up_under(e, near.player) else [DIVE]))
    while e.phase_shift_active and not sim.rules.catches:
        _step(sim)
    assert [i for i, _ in sim.rules.catches] == [2]


def test_a_catch_brings_every_move_back():
    sim = _hunt()
    _step(sim, n=30)
    e = sim.enemy
    e.prowl.wait = {move: 300 for move in prowl.MOVES}
    assert not any(e.prowl.ready(e, move) for move in prowl.MOVES)
    _put(sim, 5)
    _step(sim)
    assert sim.seats[1].out == versus.CAUGHT and e.stunned == 0
    assert all(e.prowl.ready(e, move) for move in prowl.MOVES)


def test_a_move_is_back_after_its_own_time_and_not_before():
    sim = _hunt()
    _step(sim, n=5)
    _put(sim, 700)
    _step(sim, DIVE)
    e = sim.enemy
    frames = 0
    while e.prowl.wait[prowl.DIVE] and frames < 2 * HUNT_DIVE_COOLDOWN_S * FPS:
        _step(sim)
        frames += 1
        for seat in sim.runners:
            seat.player.world_x = e.world_x + 700       # never caught: that would bring it back
    assert frames == HUNT_DIVE_COOLDOWN_S * FPS


def test_a_bolt_staggers_it_briefly_and_the_next_does_nothing_until_its_grace_is_over():
    sim = _hunt()
    _step(sim, n=30)
    e, p = sim.enemy, sim.seats[1].player

    def bolt():
        fb = game.Fireball(e.world_x + 10, e.y - e.height // 2, -1)
        fb.owner = p
        return e.check_hit([fb], sim.particles, sim.sound), fb
    assert bolt()[0] and e.stunned == HUNT_HIT_STUN
    _step(sim, n=HUNT_HIT_STUN + 5)
    hit, fb = bolt()
    assert not hit and not e.stunned and not fb.active
    _step(sim, n=round(HUNT_HIT_GRACE_S * FPS))
    assert bolt()[0]


def test_a_bot_runner_does_not_see_it_in_stealth_until_it_is_right_there():
    sim = _hunt()
    _step(sim, n=30)
    bot = bots.make('runner', 'hard', 1)
    e = sim.enemy
    _put(sim, 150)
    assert bot._look(sim, sim.seats[1])['chaser'] == pytest.approx(150)
    e.current_ability, e.ability_timer = 'stealth', 100
    assert bot._look(sim, sim.seats[1])['chaser'] > 1000
    _put(sim, 50)
    assert bot._look(sim, sim.seats[1])['chaser'] == pytest.approx(50)


def test_versus_phantom_has_none_of_it():
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=1, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, maxed_loadout())])
    assert sim.enemy.prowl is None and isinstance(sim.enemy.pilot, game.PhantomPad)


def _round(phantom, seed, runners=2, level='normal', restore_at=None):
    sim = _hunt(runners, seed, flat=False)
    crew = {i: bots.make('runner', level, seed * 7 + i) for i in range(1, runners + 1)}
    me = bots.ProwlerBot(phantom, seed) if phantom else None
    for _ in range(sim.rules.round_frames + 5):
        if sim.rules.over:
            break
        if sim.frame == restore_at:
            sim.restore(sim.snapshot())
        keys = [me(sim, sim.seats[0], sim.enemy) if me else NO_KEYS]
        sim.step(1 / 60, keys + [NO_KEYS if sim.seats[i].out else bot(sim, sim.seats[i]) for i, bot in crew.items()])
    return sim


def test_a_hunt_put_back_from_a_snapshot_plays_out_the_same():
    ends = []
    for at in (None, 600):
        sim = _round('hard', 3, restore_at=at)
        ends.append((sim.rules.catches, sim.rules.away, sim.enemy.world_x))
    assert ends[0] == ends[1]


@pytest.mark.slow
def test_playing_the_phantom_better_catches_more():
    """The old Phantom caught 1, 35 and 1 at EASY, NORMAL and HARD: how it was played did not matter."""
    caught = {who: sum(len(_round(who, seed).rules.catches) for seed in range(1, 7))
              for who in (None, 'easy', 'normal', 'hard')}
    assert caught[None] <= 2
    assert caught[None] < caught['easy'] < caught['normal'] < caught['hard']
    assert caught['hard'] >= 6 * 5              # five a round and up
