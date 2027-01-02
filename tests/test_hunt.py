"""The HUNT: the chase from the other side (phantom_chase/hunt.py).  You are the Phantom, one droid
runs from you, and every rule is the chase's own."""

from collections import Counter

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.players.hunters import BACK, DASH, JUMP, KEY, SHOOT, Hunter
from phantom.runner import make_sim
from phantom_chase import bots, districts, hands, hands_view, hud, hunt, hunt_game, ready
from phantom_chase.render import text_surface
from phantom_chase.tuning import (ARMOR_PIPS_PER_LEVEL, DASH_DURATION, DIFFICULTIES, HELI_DOORS_OPEN_S, HELI_DROP_INTERVAL_MIN_S, HUNT_AIM_FRAMES,
                                  HUNT_AMBUSH_AHEAD_PX, HUNT_AMBUSH_GONE_FRAMES, HUNT_CALM_FRAMES, HUNT_COINS,
                                  HUNT_ANSWER_FRAMES, HUNT_CUED, HUNT_CUE_PX, HUNT_FEAT_BACK_FRAMES, HUNT_FEAT_COINS,
                                  HUNT_FEAT_FRAMES, HUNT_FEAT_POWER, HUNT_HELI_FROM_CHUNK, HUNT_HIT_READIES_DASH,
                                  HUNT_KEPT_FRAMES, HUNT_KIT, HUNT_POWER, HUNT_POWER_COIN, HUNT_POWER_PIP, HUNT_RAMP,
                                  HUNT_RANKS, HUNT_REVERSAL_HOLD_FRAMES, HUNT_REVERSAL_PX, HUNT_REVERSAL_S,
                                  HUNT_REVERSAL_SLOW_FRAMES, HUNT_REVERSAL_TELL_FRAMES, HUNT_RIFT_FRAMES,
                                  HUNT_RIFT_PAST_PX, HUNT_RISE_FRAMES, HUNT_STEADY_FRAMES, HUNT_TAIL_FRAMES,
                                  HUNT_TAIL_PX, HUNT_TRICK_COOLDOWN, HUNT_YOU_AT, PHANTOM_BASE_SPEED, PLAYER_PIPS, PX_PER_M,
                                  RAGE_FRAMES, REVERSAL_FRAMES, REVERSAL_STRIKES, SPLIT_FRAMES, SUPER_CHARGE)

Seat = game.Seat
FPS, PIPS = 60, hunt.pips('normal')


def _hunt(level='normal', seed=5):
    """A hunt at *level* on an empty flat street."""
    sim = make_sim()
    sim.rules = hunt.HuntRules(level, seed)
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
    sim.rules.open(sim)
    _ready(sim.enemy)
    _clear(sim)
    return sim


def _ready(e):
    """Every move of yours, ready."""
    e.pounce_cooldown = e.fireball_cooldown = e.ability_cooldown = e.shot_charge = 0
    e.cool, e.power = dict.fromkeys(hunt.TRICKS, 0), HUNT_POWER


def _clear(sim):
    w = sim.world
    w.platforms = [p for p in w.platforms if p.is_ground]
    w.obstacles, w.lasers, w.vents, w.pads, w.coins, w.powerups = [], [], [], [], [], []


def _put(sim, gap, dash_ready=True):
    """The droid *gap* px ahead of you, both running flat out, able to be hit."""
    e, p = sim.enemy, sim.seats[1].player
    e.world_x, e.y, e.on_ground = p.world_x - gap, p.y, True
    e.vx = p.vx = p.running_speed()
    p.invincible = 0
    p.dash_cooldown = 0 if dash_ready else 999
    return e, p


def _step(sim, *held, droid=NO_KEYS):
    sim.step(1 / 60, [bots.Held(set(held)), droid])
    return sim.rules.events


def _step_with(sim, you):
    sim.step(1 / 60, [you(sim), sim.rules.keys(sim)])


def _settle(sim, n=40):
    for _ in range(n):
        _clear(sim)
        _step(sim)


def _touch(sim, frames=3, pips=None):
    """You run into the droid, which does nothing about it: what was told."""
    e, p = _put(sim, 30, dash_ready=False)
    e.attack_cooldown = e.stunned = 0
    p.health = sim.rules.health = pips or p.health
    told = []
    for _ in range(frames):
        told += _step(sim)
        if sim.rules.over:
            break
    return told


# ---- the rules: what takes its pips, what stuns you, and when it ends ----------------------------------------
def test_a_touch_takes_one_pip_and_throws_you_back():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    told = _touch(sim)
    assert [ev[:2] for ev in told] == [(hunt.HIT, 'phantom')]
    assert p.health == PIPS - 1 == sim.rules.health and p.invincible > 0
    assert sim.enemy.stunned > 0 and not sim.rules.stuns        # the recoil of your own catch: not something it did


@pytest.mark.parametrize('up', (False, True))
def test_a_dash_catches_it_when_its_own_is_spent_and_not_when_it_dashes_clear(up):
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 130, dash_ready=up)
    p.can_shoot, told = False, []
    for f in range(40):
        _clear(sim)
        told += [ev[0] for ev in _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim))]
    assert (told.count(hunt.HIT), PIPS - p.health) == ((0, 0) if up else (1, 1))
    assert not up or hunt.CLEAR in told or hunt.STUN in told    # and it is told why


def test_your_shot_takes_a_pip_if_it_does_not_see_it_in_time():
    def told(gap, still=False):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, gap, dash_ready=False)
        p.can_shoot, out = False, []
        for f in range(70):
            _clear(sim)
            e.attack_cooldown = 9
            out += [ev[1] for ev in _step(sim, *([SHOOT] if f < 2 else []),
                                          droid=NO_KEYS if still else sim.rules.keys(sim)) if ev[0] == hunt.HIT]
        assert p.health == PIPS - len(out)
        return out
    assert told(90) == ['phantom_shot'] == told(260, still=True)
    assert told(260) == []                                      # from here it jumps it


def _perfect(sim):
    _, p = _put(sim, 110)
    p._ready_for = 99
    return [({DASH}, set())] * 3 + [(set(), {bots.DASH})] * 3 + [(set(), set())] * 10


def _shot(sim):
    _put(sim, 130)
    sim.enemy.attack_cooldown = 60
    return [(set(), {bots.SHOOT})] * 2 + [(set(), set())] * 40


def _trap(sim):
    e, _ = _put(sim, 300)
    sim.seats[1].trap = game.traps.Trap.armed_at(e.world_x + 60, game.GROUND_Y)
    return [(set(), set())] * 20


def _load(sim):
    e, _ = _put(sim, 700)
    ld = game.loads.Load(e.world_x + 120)
    ld.fell, ld.by = 0, sim.seats[1]
    sim.world.loads = [ld]
    return [(set(), set())] * 24


def _cracked(sim):
    e, _ = _put(sim, 700)
    ledge = game.Platform(e.world_x + 20, game.GROUND_Y - 200, 200, 25)
    sim.world.falling = [game.crumble.Falling(ledge, sim.seats[1])]
    return [(set(), set())] * 30


def _gate(sim):
    e, _ = _put(sim, 700)
    sim.world.lasers = [game.LaserGate(e.world_x + 30)]
    return [(set(), set())] * 10


def _rubble(sim):
    e, _ = _put(sim, 700)
    steps, _ledge = game.bulkhead(e.world_x + 120, 0, 77)
    sim.world.obstacles += steps
    sim._shatter_bulkhead(77)
    return [(set(), set())] * 40


def _spikes(sim):
    e, _ = _put(sim, 700)
    bed = game.Obstacle(e.world_x + 5, game.GROUND_Y, 'hazard')
    bed.beat = next(b for b in range(game.SPIKE_CYCLE_FRAMES) if setattr(bed, 'beat', b) is None
                    and bed.live(sim.frame + 1) and not bed.live(sim.frame))
    sim.world.obstacles.append(bed)
    return [(set(), set())] * 3


def _downdraft(sim):
    e, _ = _put(sim, 700)
    vent = game.Updraft(e.world_x + 10, 200)
    vent.downdraft, vent.spent = 20, True
    sim.world.vents, sim.camera.x = [vent], e.world_x - 200
    return [(set(), set())] * 4


def _gun(sim):
    e, _ = _put(sim, 700)
    gun = sim.cyber_gun
    gun.active, gun.appear_anim, gun.last_damage_time = True, 1.0, sim.game_time
    gun.projectiles.append(gun.shot(e.world_x + 40, e.y - e.height / 2, -9.0))
    return [(set(), set())] * 20


def _bomb(sim):
    e, _ = _put(sim, 700)
    bomb = game.HeliBomb(e.world_x + 40, e.y - 30, e.world_x + 40, e.y)
    bomb.frame = bomb.FALL_FRAMES - 3
    sim.heli_bomber.bombs.append(bomb)
    return [(set(), set())] * 8


def _reversal(sim):
    _put(sim, 120)
    sim.seats[1].super_charge = SUPER_CHARGE
    return [(set(), {bots.BOMB})] * 2 + [(set(), set())] * 30 + [(set(), set())] * REVERSAL_FRAMES


def _shield(sim):
    _, p = _put(sim, 30, dash_ready=False)
    p.shield_timer = 300
    return [(set(), set())] * 4


@pytest.mark.parametrize('why, scene', (
    ('load', _load), ('cracked', _cracked), ('perfect', _perfect), ('shot', _shot), ('trap', _trap), ('gate', _gate), ('rubble', _rubble),
    ('spikes', _spikes), ('downdraft', _downdraft), ('gun', _gun), ('bomb', _bomb),
    ('reversal', _reversal), ('shield', _shield)))
def test_whatever_stuns_the_phantom_in_a_chase_stuns_you_and_is_named(why, scene):
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    sim = H.sim
    _settle(sim)
    p, told, said = sim.seats[1].player, [], []
    before = p.health
    for yours, its in scene(sim):
        told += [ev[1] for ev in _step(sim, *yours, droid=bots.Held(its)) if ev[0] == hunt.STUN]
        H._news(sim.rules.events)
        if told:
            said.append((H._why, sim.enemy.stunned))
    assert told == [why] and sim.rules.stuns == {why: 1}
    assert said[0][0] == why and said[0][1] > 0 and p.health == before      # stunned, and it cost the droid nothing


def test_every_stun_has_its_scene_above_and_its_words():
    marks = test_whatever_stuns_the_phantom_in_a_chase_stuns_you_and_is_named.pytestmark
    assert {why for why, _ in marks[0].args[1]} == set(hunt.STUNS) == set(hunt_game.STUNNED)


def test_rubble_trips_only_who_runs_through_it():
    sim = _hunt()
    _settle(sim)
    script = _rubble(sim)
    field, e = sim.rubble[0], sim.enemy
    for _ in range(4 * len(script)):                        # over it: a jump, and a second at the top of the first
        up = field.left - 40 < e.world_x < field.right and not (e.air_jumps and -4 < e.vy < 1 and not e.on_ground)
        _step(sim, *([JUMP] if up else []))
    assert e.world_x > field.right and not sim.rules.stuns


def test_a_laser_gate_opens_for_you_if_you_hold_back_on_its_strip_as_it_does_for_the_droid():
    def through(*held):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 300)
        gate = game.LaserGate(e.world_x + 700)
        for _ in range(4 * FPS):
            _clear(sim)
            p.invincible = 5
            sim.world.lasers = [gate]
            _step(sim, *(held if gate.in_zone(e.world_x + e.width / 2) else ()))
            if e.world_x > gate.x + 60 or sim.rules.stuns:
                break
        assert p.world_x > gate.x                               # the droid was through it first
        return e.world_x > gate.x and not sim.rules.stuns
    assert through(BACK) and not through()


def test_the_street_takes_its_pips_and_can_finish_it():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 500, dash_ready=False)
    p.health = sim.rules.health = 1
    sim.world.lasers = [game.LaserGate(p.world_x + 40)]
    for _ in range(20):
        _step(sim)
        if sim.rules.over:
            break
    assert sim.rules.over == 'caught' and sim.rules.took == {'laser_gate': 1} and sim.rules.hits == 0


def test_a_hunt_is_over_when_its_last_pip_goes_and_not_before():
    sim = _hunt()
    _settle(sim)
    for left in range(PIPS - 1, -1, -1):
        assert sim.rules.over is None
        _touch(sim)
        assert sim.rules.health == left
    assert sim.rules.over == 'caught' and sim.rules.took == {'phantom': PIPS}


def test_no_clock_ends_a_hunt_and_nothing_done_to_you_does():
    sim = _hunt()
    _settle(sim)
    sim.rules.frames = 60 * 60 * FPS
    for _ in range(3):
        _put(sim, 900)
        sim.enemy.stun(60)
        for _ in range(100):
            _clear(sim)
            _step(sim)
    assert sim.rules.over is None


def test_a_heal_gives_the_droid_pips_back_and_is_told():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    _touch(sim)
    p.health += 1
    assert hunt.HEAL in [ev[0] for ev in _step(sim)]
    assert sim.rules.health == PIPS


# ---- it is the chase ------------------------------------------------------------------------------
@pytest.mark.parametrize('level', DIFFICULTIES)
def test_both_bodies_run_at_the_chases_speeds_and_nothing_else_sets_them(level):
    sim = _hunt(level)
    you, seen = Hunter('hunter', 1), 0
    for _ in range(20 * FPS):
        sim.step(1 / 60, [you(sim), sim.rules.keys(sim)])
        if sim.rules.over:
            break
        e, p = sim.enemy, sim.seats[1].player
        assert type(e) is game.ChaserEnemy and type(p) is game.Player
        assert e.base_speed == pytest.approx(PHANTOM_BASE_SPEED * game.speed_factor(int(sim.difficulty)))
        seen += 1
    assert seen and sim.rules.took


def test_with_nothing_held_you_settle_behind_a_steady_droid_and_do_not_catch_it():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 400)
    for _ in range(6 * FPS):
        _clear(sim)
        _step(sim)
    first = p.world_x - e.world_x
    _settle(sim, 60)
    assert 60 < first < 200 and abs(p.world_x - e.world_x - first) < 12
    assert sim.rules.hits == 0


def test_your_dash_gains_as_much_as_the_droids_does():
    def gain(yours):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 700)
        ran, body = [], e if yours else p
        for f in range(DASH_DURATION):
            _clear(sim)
            x = body.world_x
            on = f < 2
            _step(sim, *([DASH] if yours and on else []), droid=bots.Held({DASH} if on and not yours else ()))
            ran.append(body.world_x - x)
        return sum(sorted(ran)[-DASH_DURATION:])
    assert gain(True) == pytest.approx(gain(False), rel=0.06)


def _power(move, gap=250, droid=False, dash_ready=False, frames=0):
    """AMBUSH or SPLIT, asked for *gap* px behind the droid with the meter full."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, gap, dash_ready=dash_ready)
    e.power, p.can_shoot, p.can_trap = HUNT_POWER, False, False
    told = _step(sim, KEY[move])
    for _ in range(frames):
        _clear(sim)
        told += _step(sim, droid=sim.rules.keys(sim) if droid else NO_KEYS)
    return sim, e, p, told


def test_an_ambush_puts_you_ahead_of_the_droid_running_at_it_and_catches_one_that_does_nothing():
    sim, e, p, told = _power('ambush', frames=HUNT_AMBUSH_GONE_FRAMES)
    assert (hunt.POWER, 'ambush') in [ev[:2] for ev in told] and e.power < HUNT_POWER
    assert e.active and e.ambushing and e.facing == -1 and abs(e.world_x - p.world_x - HUNT_AMBUSH_AHEAD_PX) < 60
    for _ in range(60):
        _clear(sim)
        told += _step(sim)
    assert [ev[1] for ev in told if ev[0] == hunt.HIT] == ['phantom'] and not sim.rules.stuns
    for _ in range(120):                                    # and then it is a chase again
        _clear(sim)
        _step(sim)
    assert not e.ambushing and e.facing == 1 and e.world_x < p.world_x


def test_an_ambush_comes_at_the_droids_own_level_and_through_the_walls_between():
    sim, e, p, _ = _power('ambush')
    ledge = game.Platform(p.world_x - 200, p.y - 150, 3000, 20)
    sim.world.platforms.append(ledge)
    p.y, p.vy, p.on_ground = float(ledge.y), 0.0, True
    for _ in range(HUNT_AMBUSH_GONE_FRAMES):
        _step(sim)
    assert e.ambushing and abs(e.y - p.y) < 8
    wall = game.Obstacle((e.world_x + p.world_x) / 2, ledge.y, 'barrier')
    sim.world.obstacles = [wall]
    met = False
    for _ in range(70):
        _step(sim, droid=NO_KEYS)
        p.vx, p.world_x = 0.0, min(p.world_x, wall.x - 90)
        met |= e.world_x < wall.x
    assert met and not wall.active


@pytest.mark.parametrize('ready', (False, True))
def test_the_droid_dashes_through_an_ambush_or_with_that_spent_jumps_it(ready):
    sim, e, p, told = _power('ambush', droid=True, dash_ready=ready, frames=HUNT_AMBUSH_GONE_FRAMES)
    dashed, high, street = False, 0.0, p.y
    for _ in range(70):
        _clear(sim)
        told += _step(sim, droid=sim.rules.keys(sim))
        dashed |= p.dash_timer > 0
        high = max(high, street - p.y)
    assert dashed is ready and (high > 60) is not ready and p.health == PIPS
    assert e.world_x < p.world_x


def test_a_splits_second_you_catches_a_droid_that_is_watching_you():
    """It chased as a chase's does, which waits for a runner to slip: over 25 splits it never took a pip."""
    sim, e, p, told = _power('split')
    assert (hunt.POWER, 'split') in [ev[:2] for ev in told] and sim.echo is not None and e.power < HUNT_POWER
    by_it, frames = 0, 0
    while sim.echo is not None:
        _clear(sim)
        e.world_x, e.stunned = p.world_x - 600, 0           # you, out of it: what is caught, it caught
        sim.cyber_gun.active, p.can_shoot, p.can_trap = False, False, False
        p.dash_cooldown = 0
        told = _step(sim, droid=sim.rules.keys(sim))
        by_it += sum(ev[:2] == (hunt.HIT, 'phantom') for ev in told)
        frames += 1
        assert frames < 2 * SPLIT_FRAMES
    assert by_it >= 1 and frames > SPLIT_FRAMES / 2


def test_the_meter_is_filled_by_the_pips_you_take_and_the_coins_and_not_by_the_citys():
    sim = _hunt()
    _settle(sim)
    e, p = sim.enemy, sim.seats[1].player
    e.power = 0
    assert not any(hunt.ready(e, move) for move in hunt.POWERS)
    _touch(sim)
    assert e.power == HUNT_POWER_PIP
    e, p = _put(sim, 300)
    e.stunned = 0
    sim.world.coins = [game.Coin(e.world_x + e.vx, e.y - e.height / 2)]
    _step(sim)
    assert e.power == HUNT_POWER_PIP + HUNT_POWER_COIN
    _put(sim, 700, dash_ready=False)
    sim.world.lasers = [game.LaserGate(p.world_x + 40)]
    for _ in range(10):
        _step(sim)
    assert sim.rules.took['laser_gate'] == 1 and e.power == HUNT_POWER_PIP + HUNT_POWER_COIN


def _caught_out_of(sim, move, late=0):
    """You take a pip out of *move*, or *late* frames after it: what it paid."""
    e, before = sim.enemy, sim.rules.bonus
    for _ in range(200):                                    # the last one's recoil is over
        _clear(sim)
        e.stunned = min(e.stunned, 1)
        _step(sim)
    _put(sim, 300)
    if move:
        e._begin_ability(move)
        _step(sim)
        e._end_ability()
    for _ in range(late):
        _clear(sim)
        _put(sim, 300)
        _step(sim)
    told = _touch(sim)
    assert sum(ev[0] == hunt.HIT for ev in told) == 1
    return sim.rules.bonus - before


def test_a_pip_out_of_an_ability_pays_more_for_a_different_one_each_time_until_a_stun():
    sim = _hunt('hard')
    first, second, third = HUNT_FEAT_COINS
    assert [_caught_out_of(sim, move) for move in ('rage', None, 'stealth', 'phase_shift')] == [first, 0, second, third]
    assert _caught_out_of(sim, 'phase_shift') == first      # the same again: a new row
    assert _caught_out_of(sim, 'rage', late=HUNT_FEAT_FRAMES + 5) == 0
    assert _caught_out_of(sim, 'rage') == second
    e, p = _put(sim, 300)
    e.steady, e.stunned = 0, 0
    sim.world.lasers = [game.LaserGate(e.world_x + 30)]
    for _ in range(20):
        _step(sim)
    assert sim.rules.stuns['gate'] == 1
    assert _caught_out_of(sim, 'stealth') == first
    assert sim.rules.feats == {'rage': 2, 'stealth': 2, 'phase_shift': 2}


def test_a_pip_out_of_an_ability_brings_the_others_nearer_and_fills_more_of_the_meter():
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 300)
    e.power, e.cool = 0, {'stealth': 500, 'rage': 600, 'phase_shift': 50}
    e._begin_ability('rage')
    _touch(sim, frames=3)
    assert e.cool == {'stealth': 497 - HUNT_FEAT_BACK_FRAMES, 'rage': 597, 'phase_shift': 0} and e.power == HUNT_FEAT_POWER > HUNT_POWER_PIP


def test_each_trick_has_a_clock_of_its_own():
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 600)
    _ready(e)
    for trick in hunt.TRICKS:
        _step(sim, KEY[trick])
        assert e.cool[trick] > 0 and not hunt.ready(e, trick)
        e.interrupt()
        e.world_x, e.phase_shift_active = sim.seats[1].player.world_x - 600, False
        _step(sim)


# ---- the droid's Reversal -----------------------------------------------------------------------------
def _turned(near=True, hidden=False, frames=HUNT_REVERSAL_TELL_FRAMES + 4):
    sim = _hunt()
    _settle(sim)
    seat, told = sim.seats[1], []
    seat.super_charge = SUPER_CHARGE
    for _ in range(frames):
        if seat.hunt <= 0:
            e, p = _put(sim, HUNT_REVERSAL_PX - 60 if near else HUNT_REVERSAL_PX + 120, dash_ready=False)
            p.can_shoot = p.can_trap = False
            e.attack_cooldown = 9
            if hidden:
                e.current_ability, e.stealth_active, e.ability_timer = 'stealth', True, 60
        _clear(sim)
        told += _step(sim, droid=sim.rules.keys(sim))
    return sim, told


def test_the_droids_reversal_turns_on_you_once_you_are_near_and_it_sees_you():
    sim, told = _turned()
    assert hunt.TURNED in [ev[0] for ev in told] and sim.enemy.fleeing > 0 and sim.enemy.world_x > sim.seats[1].player.world_x
    for held in ({'near': False}, {'hidden': True}):
        sim, told = _turned(**held)
        assert hunt.TURNED not in [ev[0] for ev in told] and sim.enemy.fleeing <= 0, held


def test_the_reversal_is_seen_coming_and_stealth_calls_it_off():
    sim, told = _turned(frames=HUNT_REVERSAL_TELL_FRAMES - 4)
    e, p = sim.enemy, sim.seats[1].player
    assert hunt.turning(p) and hunt.TURNED not in [ev[0] for ev in told]
    e.current_ability, e.stealth_active, e.ability_timer = 'stealth', True, 60
    for _ in range(HUNT_REVERSAL_TELL_FRAMES):
        _clear(sim)
        told += _step(sim, droid=sim.rules.keys(sim))
    assert hunt.TURNED not in [ev[0] for ev in told] and not hunt.turning(p)


def test_nothing_new_comes_in_while_it_gathers_its_reversal():
    """The Heli Bomber's coming called the Reversal off, a second into its wind-up."""
    sim, told = _turned(frames=10)
    p = sim.seats[1].player
    far = HUNT_HELI_FROM_CHUNK * game.CHUNK_WIDTH + 100
    for body in (sim.enemy, p):
        body.world_x += far
    for _ in range(HUNT_REVERSAL_TELL_FRAMES):
        _clear(sim)
        told += _step(sim, droid=sim.rules.keys(sim))
    what = [ev[0] for ev in told]
    assert hunt.TURNED in what and hunt.CAME not in what[:what.index(hunt.TURNED)]


def test_the_world_holds_as_it_turns_and_comes_back_to_speed():
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    H.seat_keys = lambda people_only=False: [NO_KEYS, NO_KEYS]
    H._news([(hunt.TURNED, 900.0, 600.0)])
    ran = []
    for _ in range(HUNT_REVERSAL_HOLD_FRAMES + HUNT_REVERSAL_SLOW_FRAMES + 20):
        was = H.sim.frame
        H._advance_round(1 / 60)
        ran.append(H.sim.frame - was)
    held, slow, after = (ran[:HUNT_REVERSAL_HOLD_FRAMES], ran[HUNT_REVERSAL_HOLD_FRAMES:-20], ran[-20:])
    half = len(slow) // 2
    assert sum(held) == 0 and 0 < sum(slow[:half]) < sum(slow[half:]) < half and sum(after) == 20


def test_a_reversal_you_do_nothing_about_strikes_you_and_ends_with_you_behind_it_again():
    sim, told = _turned()
    e, p, health = sim.enemy, sim.seats[1].player, sim.rules.health
    for _ in range(REVERSAL_FRAMES + 10):
        _clear(sim)
        e.pounce_cooldown = 99
        told += _step(sim, BACK, droid=sim.rules.keys(sim))
        if e.fleeing <= 0:
            break
    assert [ev[1] for ev in told if ev[0] == hunt.STRUCK] == list(range(1, REVERSAL_STRIKES + 1))
    assert sim.rules.stuns == {'reversal': 1} and e.world_x < p.world_x and sim.rules.health == health
    assert sim.seats[1].super_charge < SUPER_CHARGE


def test_dashing_away_as_it_comes_gets_you_out_of_a_reversal_and_running_on_does_not():
    def strikes(dashes):
        sim, told = _turned()
        e = sim.enemy
        e.pounce_cooldown = 0
        for _ in range(REVERSAL_FRAMES + 10):
            _clear(sim)
            near = e.world_x - sim.seats[1].player.world_x < 130
            told += _step(sim, *([DASH] if dashes and near else []), droid=sim.rules.keys(sim))
            if e.fleeing <= 0:
                break
        return sum(ev[0] == hunt.STRUCK for ev in told)
    assert strikes(True) < strikes(False) == REVERSAL_STRIKES


@pytest.mark.parametrize('level', DIFFICULTIES)
def test_the_reversal_fills_in_the_time_it_says_and_the_droid_has_the_pips_its_armour_gives(level):
    sim = _hunt(level)
    p, seat = sim.seats[1].player, sim.seats[1]
    assert p.health == p.max_health == hunt.pips(level) == PLAYER_PIPS + ARMOR_PIPS_PER_LEVEL * HUNT_KIT[level].get('armor_level', 0)
    seat.super_charge = 0.0
    for _ in range(FPS):
        _put(sim, 900)
        _clear(sim)
        _step(sim)
    assert seat.super_charge == pytest.approx(SUPER_CHARGE / HUNT_REVERSAL_S[level], rel=0.05)


def test_a_droid_with_a_trap_throws_it_once_you_have_hung_on_and_not_before():
    def thrown(near=True):
        sim = _hunt()
        _settle(sim)
        for f in range(4 * HUNT_TAIL_FRAMES):
            e, p = _put(sim, 120 if near else HUNT_TAIL_PX + 60, dash_ready=False)
            e.attack_cooldown = 9
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
            if not hunt.trap_lit(sim.seats[1]):
                return f
        return None
    assert HUNT_TAIL_FRAMES <= thrown() < 2 * HUNT_TAIL_FRAMES
    assert thrown(near=False) is None


def test_the_droid_rolls_no_dice():
    """The same street and the same moves of yours: whatever its seed, it answers them the same."""
    def run(seed):
        sim, you, path = _hunt(seed=5), Hunter('lit', 1), []
        sim.rules.bot = hunt.HuntBot('hard', seed)
        for _ in range(900):
            _step_with(sim, you)
            p = sim.seats[1].player
            path.append((round(p.world_x, 3), round(p.y, 3), p.health, p.dash_timer))
        return path
    assert run(1) == run(2)


def test_a_droid_that_cannot_see_you_does_not_count_you_on_its_tail():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 120, dash_ready=False)
    e._begin_ability('stealth')
    for f in range(HUNT_TAIL_FRAMES):
        _clear(sim)
        _put(sim, 120, dash_ready=False)
        e.attack_cooldown, e.ability_timer = 9, 60
        _step(sim, droid=sim.rules.keys(sim))
        assert not p.fireballs and not sim.rules.bot._tail


def _dived(droid_dash, up_at, high=0):
    """You dive 200 px behind a droid and come up with PHASE SHIFT once it is *up_at* px ahead: the pips it lost."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 200, droid_dash)
    p.can_shoot, pips, pressed = False, p.health, False
    e._begin_ability('phase_shift')
    ledge = game.Platform(p.world_x - 300, e.y - high, 6000, 20) if high else None
    for _ in range(HUNT_RIFT_FRAMES + 60):
        _clear(sim)
        if high:
            sim.world.platforms.append(ledge)
            p.y = ledge.y if p.health == pips else p.y
        p.dash_cooldown = 0 if droid_dash and not p.dash_timer else 999
        now = up_at is not None and not pressed and p.world_x - e.world_x <= up_at
        pressed = pressed or now
        _step(sim, *([KEY['phase_shift']] if now else []), droid=sim.rules.keys(sim))
        if not e.phase_shift_active:
            break
    return pips - p.health


def test_a_phase_shift_is_steered_and_comes_up_under_a_droid_when_you_say():
    assert _dived(False, 60) == 1                           # just short of it, both running on
    assert _dived(False, 200) == 0                          # behind it
    assert _dived(False, None) == 0                         # never pressed: up by itself, far too late
    assert _dived(True, 90) == 0                            # its dash in hand, it hears you coming up
    assert _dived(False, 60, high=100) == 1                 # on a ledge, from below


def test_holdback_hangs_you_beneath_the_droid_in_a_phase_shift():
    def gap(*held):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 100, dash_ready=False)
        e._begin_ability('phase_shift')
        for _ in range(40):
            _clear(sim)
            _step(sim, *held)
        return p.world_x - e.world_x
    assert gap() < 0 < gap(BACK) < 160


def test_a_phase_shift_comes_up_where_its_marker_said():
    def wall(sim, x):
        sim.world.obstacles.append(game.Obstacle(x, game.GROUND_Y, 'barrier'))
    for walled in (False, True):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 900)
        e._begin_ability('phase_shift')
        for _ in range(12):
            _clear(sim)
            _step(sim, BACK)
        if walled:
            wall(sim, e.world_x + e.vx * HUNT_RISE_FRAMES)
        _step(sim, BACK, KEY['phase_shift'])
        said, last, steps = e.world_x + e.vx * HUNT_RISE_FRAMES + e.rift_off, e.world_x, []
        while e.buried:
            _step(sim)                                      # HOLDBACK let go: it makes no odds now
            steps.append(abs(e.world_x - last))
            last = e.world_x
        assert abs(last - said) < 25 and max(steps) < 30, (walled, said, last, max(steps))


def test_coming_up_breaks_the_wall_that_stands_there_and_a_wall_does_not_move_the_marker():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 0, dash_ready=False)
    e._begin_ability('phase_shift')
    for _ in range(4):
        _clear(sim)
        _step(sim, BACK)
    x = p.world_x + p.vx * HUNT_RISE_FRAMES                 # a wall just where it will be
    sim.world.obstacles.append(game.Obstacle(x, game.GROUND_Y, 'barrier'))
    _step(sim, BACK, KEY['phase_shift'])
    assert abs(e.mark_at - p.world_x - (e.rise_at - x)) < 25                     # where it was drawn, against the droid
    while e.buried:
        _step(sim)
    assert not any(o.active and o.get_rect().colliderect(e.erupt_rect()) for o in sim.world.obstacles)


def test_the_marker_stays_out_of_a_pit():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 0, dash_ready=False)
    e._begin_ability('phase_shift')
    for f in [f for f in sim.world.platforms if f.x <= e.world_x <= f.x + f.width]:
        f.width = e.world_x + 400 - f.x                     # the street ends ahead
        sim.world.platforms = [f]
    for _ in range(60):
        _step(sim)
        if not e.buried or e.rise is not None:
            break
        assert e._street_near(e.rise_at, sim.world.platforms)[0] == e.rise_at


def test_a_phase_shift_never_carries_you_far_past_the_droid_or_off_the_screen():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 60)
    e._begin_ability('phase_shift')
    far = 0
    for f in range(HUNT_RIFT_FRAMES + 60):
        _clear(sim)
        _step(sim)
        far = max(far, e.world_x - p.world_x)
        assert -10 < e.world_x - sim.camera.get_x() < game.WIDTH + 10
    assert HUNT_RIFT_PAST_PX - 20 < far < HUNT_RIFT_PAST_PX + 60


def test_past_the_droid_the_camera_keeps_you_on_the_screen():
    sim = _hunt()
    _settle(sim)
    e, p = sim.enemy, sim.seats[1].player
    for _ in range(90):
        _clear(sim)
        e.world_x, e.stunned = p.world_x + 700, 5
        _step(sim)
    assert e.world_x - sim.camera.get_x() < game.WIDTH


@pytest.mark.parametrize('gap', (32, 33, 34, 36))
def test_you_are_never_stuck_between_two_ledges(gap):
    """Under the end of one ledge, against the side of the next: seen in four hunts of forty."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 900)
    x = e.world_x
    w = sim.world
    over, step = game.Platform(x + 60, 538, 162, 25), game.Platform(x + 222 + gap, 560, 211, 25)
    for _ in range(150):
        _clear(sim)
        w.platforms += [over, step]
        _step(sim, JUMP)
    assert e.world_x > step.x + step.width


def test_your_dash_goes_through_a_laser_gate_and_your_run_does_not():
    def zapped(dashing):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 700)
        gate = game.LaserGate(e.world_x + 30)
        sim.world.lasers = [gate]
        sim.frame = next(f for f in range(sim.frame, sim.frame + 2000) if all(gate.live(f + k) for k in range(12)))
        if dashing:
            e.pouncing = DASH_DURATION
        for _ in range(10):
            _step(sim)
        return sim.laser_zaps
    assert zapped(False) == 1 and zapped(True) == 0


def test_a_droid_left_hanging_among_walls_climbs_out_and_runs_on():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    x = p.world_x
    walls = [game.Obstacle(x - 30, game.GROUND_Y, 'barrier', height=210), game.Obstacle(x + 40, game.GROUND_Y, 'barrier', height=280)]
    left, right = (w.get_rect() for w in walls)
    p.world_x, p.y, p.vy, p.on_ground, p.jumps_left, p.dash_cooldown = x, float(left.top + 9), 0.0, False, 0, 999
    for _ in range(FPS):
        _clear(sim)
        sim.world.obstacles = walls
        _step(sim, droid=sim.rules.keys(sim))
    assert p.world_x > right.right


def test_a_dash_never_turns_round_and_leaves_you_at_a_run():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 60)
    e.pounce_tell, e.pouncing = 0, DASH_DURATION
    p.invincible = 99                                       # you go through it, and past
    for f in range(DASH_DURATION + 30):
        _clear(sim)
        p.world_x = min(p.world_x, e.world_x - 30) if f > 4 else p.world_x
        x = e.world_x
        _step(sim)
        assert e.facing == 1 and e.world_x > x
    assert e.vx < p.scroll_speed                            # and it is let past again


@pytest.mark.parametrize('jumps', (False, True))
def test_a_droid_takes_aim_before_it_shoots_you_off_its_tail_and_a_jump_goes_over_it(jumps):
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 110)
    p.can_trap, aimed = False, 0                            # no trap: it shoots
    for _ in range(HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES + 40):
        _clear(sim)
        aimed += bool(hunt.aiming(p))
        p.dash_cooldown, e.attack_cooldown = 0, 9
        _step(sim, *([JUMP] if jumps and 0 < hunt.aiming(p) < 14 else []), droid=sim.rules.keys(sim))
    assert aimed >= HUNT_AIM_FRAMES - 1 and sim.rules.stuns == ({} if jumps else {'shot': 1})


@pytest.mark.parametrize('aimed', (False, True))
def test_a_rage_is_not_shot_or_trapped_off_you(aimed):
    """In a chase what answers a RAGE is the dash.  The droid shot you out of every one begun on its tail."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 110)
    if aimed:                                               # begun as it takes aim: it thinks better of it
        p.can_trap = False
        while not hunt.aiming(p):
            _clear(sim)
            p.dash_cooldown, e.attack_cooldown = 999, 9
            _step(sim, droid=sim.rules.keys(sim))
    e._begin_ability('rage')
    frames = 0
    while e.rage_active and frames < RAGE_FRAMES + 5:
        _clear(sim)
        e.world_x, p.dash_cooldown, e.attack_cooldown = p.world_x - 110, 999, 9
        _step(sim, droid=sim.rules.keys(sim))
        assert not p.fireballs and sim.seats[1].trap is None and not sim.rules.stuns
        frames += 1
    assert frames >= RAGE_FRAMES - 1                        # all of it was yours


def test_a_shot_from_too_far_to_stun_is_a_flinch_and_is_not_called_a_stun():
    sim = _hunt()
    _settle(sim)
    e, _p = _put(sim, 330)
    e._begin_ability('rage')
    e.attack_cooldown = 99
    bolt = game.Fireball(e.world_x + 60, e.y - e.height / 2, -1, True, 1.0)
    bolt.owner = sim.seats[1].player
    sim.seats[1].player.fireballs.append(bolt)
    for _ in range(12):
        _clear(sim)
        _step(sim)
    assert not bolt.active and e.rage_active and not sim.rules.stuns


# ---- the city: all of it is met inside a hunt, however good you are ----------------------------------------
def test_every_hunt_meets_the_whole_of_what_the_city_brings():
    """It came in where a chase's does, from 300 m on, and a good hunt is over by then: no gate, gun or bomb."""
    met = Counter()
    for seed in range(1, 6):
        sim = make_sim()
        sim.rules = hunt.HuntRules('normal', seed)
        sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
        sim.rules.open(sim)
        you, shots, bombs, gates, spikes = Hunter('cued', seed), set(), set(), set(), False
        while not sim.rules.over and sim.rules.frames < 50 * FPS:
            _step_with(sim, you)
            shots |= {id(s) for s in sim.cyber_gun.projectiles}
            bombs |= {id(b) for b in sim.heli_bomber.bombs}
            gates |= {g.x for g in sim.world.lasers if g.x < sim.seats[1].player.world_x}
            spikes |= any(o.otype == 'hazard' and o.x < sim.seats[1].player.world_x for o in sim.world.obstacles)
        if sim.rules.frames > 35 * FPS:                       # by now both guns have come, and fired
            assert shots and bombs, (seed, sim.rules.frames / FPS)
        met['gate'] += bool(gates)
        met['spikes'] += spikes
        met['long'] += sim.rules.frames > 35 * FPS
    assert met['long'] >= 2 and met['gate'] >= 3 and met['spikes'] >= 3, met


def _shot_at_the_droid(sim, gap):
    e, p = _put(sim, gap)
    gun = sim.cyber_gun
    gun.active, gun.appear_anim, gun.last_damage_time = True, 1.0, sim.game_time
    gun.projectiles.append(gun.shot(p.world_x + 420, p.y - p.height / 2, -4.0))
    return e, p


@pytest.mark.parametrize('jumps', (False, True))
def test_the_droid_jumps_the_cyber_guns_shot_and_what_it_jumps_is_yours_to_jump(jumps):
    sim = _hunt()
    _settle(sim)
    e, p = _shot_at_the_droid(sim, 220)
    p.can_shoot = p.can_trap = False
    for _ in range(80):
        _clear(sim)
        e.attack_cooldown = 9
        near = any(0 < s['wx'] - e.world_x < 130 for s in sim.cyber_gun.projectiles)
        _step(sim, *([JUMP] if jumps and near else []), droid=sim.rules.keys(sim))
    assert p.health == PIPS and sim.rules.stuns == ({} if jumps else {'gun': 1})


def test_the_droid_holds_back_from_the_heli_bombers_ring():
    sim = _hunt()
    _settle(sim)
    _e, p = _put(sim, 500)
    held = 0
    sim.heli_bomber._drop_bomb(p, sim.camera.x, sim.sound, sim.particles, sim.world.platforms)
    bomb = sim.heli_bomber.bombs[-1]
    while not bomb.exploded:
        _clear(sim)
        keys = sim.rules.keys(sim)
        held += bool(keys[bots.BACK])
        _step(sim, droid=keys)
        bomb.update(p, sim.particles, sim.sound, 0) if not sim.heli_bomber.active and bomb not in sim.heli_bomber.bombs else None
    assert held and p.health == PIPS


@pytest.mark.parametrize('near, ready, dashes', ((True, True, True), (True, False, False), (False, True, False)))
def test_the_droid_dashes_a_laser_gate_with_you_on_its_tail_and_holds_back_on_its_strip_otherwise(near, ready, dashes):
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 200 if near else 900, dash_ready=ready)
    p.can_shoot = p.can_trap = False
    gate, dashed, held = game.LaserGate(p.world_x + 500), False, False
    for _ in range(110):
        _clear(sim)
        sim.world.lasers = [gate]
        e.world_x, e.attack_cooldown, e.stunned = p.world_x - (200 if near else 900), 9, 0
        keys = sim.rules.keys(sim)
        held |= keys[bots.BACK]
        _step(sim, droid=keys)
        dashed |= p.dash_timer > 0
    assert (dashed, held) == (dashes, not dashes) and p.world_x > gate.x and p.health == PIPS


def test_a_pip_you_take_does_not_put_the_cyber_gun_off_for_good():
    """In a chase a hit holds its fire, and there it is a hit every fifteen seconds: here it never fired."""
    sim = _hunt()
    _settle(sim)
    gun, fired = sim.cyber_gun, 0
    for f in range(30 * FPS):
        _clear(sim)
        if f % (6 * FPS) == 0:
            _touch(sim, pips=PIPS)
        was = len(gun.projectiles)
        _step(sim)
        sim.seats[1].player.health = sim.rules.health = PIPS
        fired += len(gun.projectiles) > was
    assert fired >= 2


# ---- the pace -------------------------------------------------------------------------------------------
@pytest.mark.parametrize('level', DIFFICULTIES)
def test_the_street_gets_faster_at_a_share_of_a_chases_rate(level):
    def harder(rules):
        sim = make_sim()
        sim.rules = rules
        sim.reset(seed=5, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
        rules.open(sim)
        sim.seat = sim.seats[1]
        sim.player.distance = 300 * PX_PER_M
        return sim._distance_difficulty()
    rules, whole = hunt.HuntRules(level, 5), hunt.HuntRules(level, 5)
    whole.ramp = 1.0
    assert harder(rules) == pytest.approx(HUNT_RAMP[level] * harder(whole)) and HUNT_RAMP[level] < 1


@pytest.mark.parametrize('level', DIFFICULTIES)
def test_after_a_pip_you_take_the_droid_only_runs_for_a_while(level):
    def shot_after(calm):
        sim = _hunt(level)
        _settle(sim)
        e, p = _put(sim, 110)
        p.can_trap = False
        sim.rules.calm = calm
        for f in range(calm + HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES + 600):
            _clear(sim)
            e.world_x, p.dash_cooldown, e.attack_cooldown = p.world_x - 110, 999, 9
            _step(sim, droid=sim.rules.keys(sim))
            if hunt.aiming(p):
                return f
        return None
    sim = _hunt(level)
    _settle(sim)
    _touch(sim)
    assert sim.rules.calm > HUNT_CALM_FRAMES[level] - 5
    assert shot_after(HUNT_CALM_FRAMES[level]) - shot_after(0) >= HUNT_CALM_FRAMES[level] - 2


def test_the_bombers_belly_is_shut_through_the_droids_rest():
    """A bomb due in the rest waits for its end: held a moment from falling, its belly hung open all through."""
    sim = _hunt()
    _settle(sim)
    heli = sim.heli_bomber
    heli.appear_time, heli.base_drop_interval = 0.0, HELI_DROP_INTERVAL_MIN_S
    _step(sim)
    heli.drop_timer, sim.rules.calm = sim.game_time - HELI_DROP_INTERVAL_MIN_S + 1.5, 300
    while sim.rules.calm > 5:
        _step(sim)
        assert heli.active and not heli.bombs and heli.due >= HELI_DOORS_OPEN_S - 1 / 30


@pytest.mark.parametrize('scene', (_spikes, _downdraft, _gun, _bomb, _rubble, _gate))
def test_nothing_stuns_you_again_as_you_come_out_of_a_stun(scene):
    sim = _hunt()
    _settle(sim)
    e, _p = _put(sim, 600)
    e.stun(60)
    while e.stunned > 0:
        _clear(sim)
        _step(sim)
    assert e.steady >= HUNT_STEADY_FRAMES - 1
    steps = scene(sim)
    for held in steps[:HUNT_STEADY_FRAMES - 2]:
        _step(sim, *held[0], droid=bots.Held(held[1]))
        assert e.stunned <= 0 and not sim.rules.stuns


@pytest.mark.parametrize('level', DIFFICULTIES)
def test_a_pip_you_take_readies_its_dash_but_on_easy(level):
    sim = _hunt(level)
    _settle(sim)
    _touch(sim)
    assert hunt.dash_lit(sim.seats[1].player) is (level in HUNT_HIT_READIES_DASH)


def test_a_dash_does_not_stun_you_under_the_street():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 60)
    e._begin_ability('phase_shift')
    for _ in range(40):
        _clear(sim)
        _step(sim)
        if e.buried:
            break
    assert e.buried
    e.world_x, e.vx, p.dash_cooldown, p._ready_for = p.world_x - 60, 3 * p.vx, 0, 999
    dashed = False
    for _ in range(12):
        _clear(sim)
        e.world_x = min(e.world_x, p.world_x - 40)
        _step(sim, droid=bots.Held({bots.DASH}))
        dashed |= p.dash_timer > 0
    assert dashed and e.buried and e.stunned <= 0 and not sim.rules.stuns


# ---- your hands -------------------------------------------------------------------------------------
@pytest.mark.parametrize('seed', range(3))
def test_you_never_leave_the_ground_by_yourself(seed):
    """Over whole streets of walls and ledges, with nothing pressed: only a pad throws you."""
    sim, leapt = _hunt(seed=seed), 0
    for _ in range(40 * FPS):
        stood, sim.world.pads = sim.enemy.on_ground, []
        sim.step(1 / 60, [NO_KEYS, sim.rules.keys(sim)])
        leapt += stood and not sim.enemy.on_ground and sim.enemy.vy < -3
    assert leapt == 0


@pytest.mark.parametrize('key, acts', ((JUMP, lambda e: e.vy < -5), (DASH, lambda e: e.pouncing),
                                       (SHOOT, lambda e: e.fireballs),
                                       *((KEY[trick], lambda e, trick=trick: e.current_ability == trick) for trick in hunt.TRICKS)))
def test_every_move_answers_the_press(key, acts):
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 300, dash_ready=False)
    _ready(e)
    _step(sim, key)
    _step(sim, key)
    assert acts(e)


@pytest.mark.parametrize('held, again', ((3, None), (30, None), (30, 20), (30, 34)))
def test_you_jump_exactly_as_the_droid_does(held, again):
    """A tap, a full jump, and a second one on the way up or down: the same height at every frame."""
    def arc(yours):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 300, dash_ready=False)
        p.can_double_jump, body, ys = True, e if yours else p, []
        ground = body.y
        for f in range(60):
            _clear(sim)
            on = f < held and (again is None or f < again - 3) or again is not None and again <= f < again + 20
            _step(sim, *([JUMP] if yours and on else []), droid=bots.Held({JUMP} if on and not yours else ()))
            ys.append(ground - body.y)
        return ys
    yours, its = arc(True), arc(False)
    assert max(its) > 20 and yours == pytest.approx(its, abs=1.5)


def test_a_jump_pressed_a_moment_late_or_early_is_still_made():
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 300, dash_ready=False)
    e.y, e.vy, e.on_ground, e.air_jumps = e.y - 200, 0.0, False, 0          # just run off a ledge
    _step(sim, JUMP)
    assert e.vy < -5
    e.y, e.vy, e.on_ground, e.air_jumps, e.coyote = game.GROUND_Y - 30, 10.0, False, 0, 0     # just short of landing
    _step(sim)
    for _ in range(5):
        _step(sim, JUMP)
        if e.vy < -5:
            break
    assert e.vy < -5


def test_a_pad_throws_you_as_high_as_it_throws_the_droid():
    def top(yours):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 300, dash_ready=False)
        body = e if yours else p
        ground, high, pad = body.y, 0.0, game.LaunchPad(body.world_x + 40, body.y)
        for _ in range(60):
            _clear(sim)
            sim.world.pads = [pad]
            _step(sim)
            high = max(high, ground - body.y)
        return high
    assert top(True) == pytest.approx(top(False), abs=20) and top(True) > 300


def test_a_vent_lifts_you_while_you_hold_jump_and_not_otherwise():
    def top(*held):
        sim = _hunt()
        _settle(sim)
        e, _ = _put(sim, 300, dash_ready=False)
        ground, high = e.y, 0.0
        for _ in range(50):
            _clear(sim)
            vent = game.Updraft(e.world_x, 200)
            sim.world.vents = [vent]
            _step(sim, *held)
            high = max(high, ground - e.y)
        return high
    assert top() < 5 and top(JUMP) > 200


def test_a_coin_is_yours():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 300, dash_ready=False)
    took = p.coins_collected
    near_it, near_you = (game.Coin(b.world_x + b.vx, b.y - b.height / 2) for b in (p, e))
    sim.world.coins = [near_it, near_you]
    events = _step(sim)
    assert near_you.collected and not near_it.collected and p.coins_collected == took
    assert [ev[0] for ev in events] == [hunt.COIN] and sim.rules.coins == 1


@pytest.mark.parametrize('move', hunt.MOVES)
def test_a_move_pressed_as_a_stun_ends_is_made(move):
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 400)
    _ready(e)
    e.stunned = HUNT_KEPT_FRAMES - 3
    assert not hunt.ready(e, move)
    _step(sim, KEY[move])
    done = {'dash': lambda: e.pouncing, 'shoot': lambda: e.fireballs, 'ambush': lambda: e.gone, 'split': lambda: sim.echo}
    made = False
    for _ in range(HUNT_KEPT_FRAMES):
        _step(sim)
        made = made or bool(done.get(move, lambda: e.current_ability == move)())
    assert made


@pytest.mark.parametrize('level', DIFFICULTIES)
def test_a_droid_with_its_dash_dodges_yours_unless_you_are_right_behind_it(level):
    def met(gap):
        sim = _hunt(level)
        _settle(sim)
        _, p = _put(sim, gap)
        p.can_shoot = False
        for f in range(40):
            _clear(sim)
            _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim))
        return hunt.pips(level) - p.health
    assert all(met(gap) == 0 for gap in (95, 125, 155))


# ---- how the droid runs -------------------------------------------------------------------------------
def _ran(sim, frames, *street):
    """The droid runs *frames* over the flat street and what is in *street*, you far behind: [(its feet, on the ground)]."""
    e, p = sim.enemy, sim.seats[1].player
    out = []
    for f in range(frames):
        _clear(sim)
        w = sim.world
        w.platforms += [s for s in street if isinstance(s, game.Platform)]
        w.obstacles += [s for s in street if isinstance(s, game.Obstacle)]
        e.world_x, e.y, e.stunned = p.world_x - 600, p.y, 5
        sim.rules.since = 0
        _step(sim, droid=sim.rules.keys(sim))
        out.append((p.y, p.on_ground))
    return out


def test_a_droid_runs_off_the_end_of_a_ledge_and_does_not_jump_off_it():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    street, top = p.y, p.y - 150
    ledge = game.Platform(p.world_x - 100, top, 500, 20)
    p.y = float(top)
    ys = _ran(sim, 120, ledge)
    assert min(y for y, _ in ys) >= top - 2 and ys[-1] == (street, True)


def test_a_droid_that_lands_does_not_jump_again_at_nothing():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    street = p.y
    p.y, p.vy, p.on_ground = street - 260, 0.0, False       # from here no footing is near: it saw a gap
    p.jumps_left = 0
    ys = _ran(sim, 80)
    down = next(i for i, (_, ground) in enumerate(ys) if ground)
    assert all(ground for _, ground in ys[down:]) and len(ys) - down > 20


def test_a_droid_hops_what_is_low_with_a_tap():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    street = p.y
    ys = _ran(sim, 130, game.Obstacle(p.world_x + 350, street, 'hazard'))
    assert p.health == p.max_health and 45 < street - min(y for y, _ in ys) < 110
    rose = sum(was[1] and not now[1] for was, now in zip(ys, ys[1:]))
    assert rose == 1


# ---- how good it was ------------------------------------------------------------------------------------
def test_the_rank_shown_next_is_the_rank_that_distance_earns():
    for metres in range(0, 1500, 25):
        up = hunt.next_rank(metres)
        if up is None:
            assert hunt.rank(metres) == HUNT_RANKS[0][1]
        else:
            assert hunt.rank(up[1]) == up[0] != hunt.rank(up[1] + 1) and up[1] < metres
            names = [name for _, name in HUNT_RANKS]
            assert names.index(up[0]) == names.index(hunt.rank(metres)) - 1


def test_the_best_is_the_shortest_at_each_level():
    stats = {}
    assert [hunt.record(stats, 'normal', m) for m in (500, 700, 500, 300)] == [True, False, False, True]
    assert hunt.best(stats, 'normal') == 300 and hunt.best(stats, 'hard') is None and stats['hunts_caught'] == 4


@pytest.mark.slow
def test_reading_the_droid_pays_over_pressing_everything():
    from tools.hunt_curve import play
    # Stopped at 80 s: a masher rarely catches it at all, and what is cut off only makes mashing look better than it is
    mean = lambda who: sum(play(('normal', who, s), 80)['got'] for s in range(1, 7)) / 6     # noqa: E731
    assert mean('mash') >= 1.4 * mean('hunter')


# ---- the shell --------------------------------------------------------------------------------------------
def _key(G, key):
    G._handle_modes_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=''))


def _shell(who='hunter', seed=3):
    H = hunt_game.build_hunt(game)()
    H.match_seed = seed
    H.start_round()
    H.vs, bot = hunt_game.PLAYING, Hunter(who, seed)
    H.seat_keys = lambda people_only=False: [bot(H.sim), None if people_only else H.sim.rules.keys(H.sim)]
    return H


def test_play_hunt_page_starts_a_hunt_at_the_level_chosen():
    G = game.Game()
    G.open_modes()
    _key(G, pygame.K_TAB)
    assert G.play_tab() == 'hunt' and G._mode_choice == 'hunt'
    _key(G, pygame.K_UP)
    _key(G, pygame.K_RIGHT)
    assert G.settings['difficulty'] == 'hard'
    _key(G, pygame.K_DOWN)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'hunt'
    H = hunt_game.build_hunt(game)()
    assert H.level == H.sim.rules.level == 'hard'


def test_learn_the_phantom_is_on_the_hunt_page():
    G = game.Game()
    G.set_play_tab('hunt')
    G.open_modes()
    _key(G, pygame.K_RIGHT)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'practice'


@pytest.mark.parametrize('who, seed', [('mash', 1), ('hunter', 3)])
def test_a_first_hunt_is_drawn_from_its_moves_to_its_result_and_kept(who, seed):
    H = _shell(who, seed)
    p, f = H.sim.seats[1].player, 0
    p.health = H.sim.rules.health = 1
    while H.vs != hunt_game.MATCH_OVER:
        H.update(1 / 60)
        if f % 3 == 0:
            H.draw()
        f += 1
        assert f < 200 * FPS
    H.draw()
    rules = H.sim.rules
    assert p.health <= 0 and H.new_best and H.got == rules.got(H.sim)
    assert hunt.best(game.Game().stats, H.level) == H.got           # in the save, for the PLAY page
    assert H.paid == HUNT_COINS + rules.coins + rules.bonus


def test_the_hud_shows_the_pips_it_has_how_far_it_ran_and_how_near_its_reversal_is(monkeypatch):
    H, drawn = _shell('idle', 3), []
    monkeypatch.setattr(hud, 'pip', lambda w, h, c: drawn.append('pip') or pygame.Surface((w, h)))
    monkeypatch.setattr(hud, 'socket', lambda w, h: drawn.append('gone') or pygame.Surface((w, h)))
    p = H.sim.seats[1].player
    p.world_x = H.sim.rules.start + 321 * PX_PER_M + 1
    for pips in range(PIPS + 1):
        p.health = pips
        drawn.clear()
        H._draw_hud(game.screen)
        assert (drawn.count('pip'), drawn.count('gone')) == (pips, PIPS - pips)
    assert H.sim.rules.got(H.sim) == 321 and "321 m" in [words for _, words, *_ in H._hud_layout.texts]


def test_every_moves_slot_shows_how_far_back_it_is_and_the_seconds_left():
    H = _shell('idle', 3)
    e = H.sim.enemy
    _ready(e)
    assert all(m.ready and m.frac == 1 for m in H.hud_moves())
    e.pounce_cooldown, e.cool['rage'], e.power = 90, 300, HUNT_POWER // 4
    moves = {m.move: m for m in H.hud_moves()}
    assert not any(moves[k].ready for k in ('dash', 'rage', 'ambush', 'split'))
    assert (moves['dash'].secs, moves['rage'].secs, moves['split'].secs) == (1.5, 5.0, 0)
    assert moves['rage'].frac == pytest.approx(1 - 300 / HUNT_TRICK_COOLDOWN['rage']) and moves['split'].frac == 0.25
    e.stunned = 20                                          # staggered, nothing answers
    assert not any(m.ready for m in H.hud_moves())


def _shown(H, monkeypatch, look='hand'):
    """What is drawn of what is ready: the marks over your head, {move: where}, and how your buttons are, {move: (how lit, where)}."""
    marks, caps, badge = {}, {}, hud.badge
    H.settings['hunt_ready'] = look
    def hand(surf, moves, best, late, key, places):
        caps.update({m.move: ('best' if m.move == best and m.ready else m.ready, places[m.move]) for m in moves})
        return draw(surf, moves, best, late, key, places)
    draw = ready.draw_hand
    with monkeypatch.context() as m:
        m.setattr(hud, 'badge', lambda move, size, colour, lit: marks.update({move: lit}) or badge(move, size, colour, lit))
        m.setattr(ready, 'draw_hand', hand)
        H._draw_ready(game.screen, H.sim.enemy, H.sim.seats[1].player, H.camera.get_x())
    return marks, caps


def _near(H):
    e, p = H.sim.enemy, H.sim.seats[1].player
    _ready(e)
    e.stunned, e.world_x = 0, H.camera.get_x() + HUNT_YOU_AT        # as near the edge as you are ever held
    p.world_x, p.y, p.invincible, p.dash_cooldown = e.world_x + 250, e.y, 0, 0
    return e, p


def test_the_move_that_stands_out_is_the_one_to_use(monkeypatch):
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    e, p = _near(H)
    for spent, best in ((0, 'stealth'), (max(HUNT_ANSWER_FRAMES.values()) + 1, 'ambush')):     # its dash ready: hidden from it; spent: another
        p.dash_cooldown = spent
        H._tick += hands_view.BEST_HELD + 1
        marks, caps = _shown(H, monkeypatch)
        assert marks == {best: True}                        # one over your head, never a stack of them
        assert [move for move, (how, _) in caps.items() if how == 'best'] == [best] and set(caps) == set(hunt.MOVES)


def test_the_move_that_stands_out_stays_long_enough_to_be_read_and_goes_once_it_is_used(monkeypatch):
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    e, p = _near(H)
    assert _shown(H, monkeypatch)[0] == {'stealth': True}
    p.world_x += 5000                                       # it is away, and nothing would beat it
    H._tick += hands_view.BEST_STAYS
    assert _shown(H, monkeypatch)[0] == {'stealth': True}
    H._tick += 1
    assert not _shown(H, monkeypatch)[0]
    p.world_x -= 5000
    assert _shown(H, monkeypatch)[0] == {'stealth': True}
    e.cool['stealth'] = 60
    assert 'stealth' not in _shown(H, monkeypatch)[0]


def test_a_move_that_is_not_ready_is_never_lit(monkeypatch):
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    e = H.sim.enemy
    _ready(e)
    e.cool['stealth'], e.fireball_cooldown, e.power = 60, 60, 0
    H._tick += hands_view.BEST_HELD + 1
    marks, caps = _shown(H, monkeypatch)
    assert {move for move, (how, _) in caps.items() if how} == {'dash', 'rage', 'phase_shift'} and set(marks) <= {'dash', 'rage', 'phase_shift'}
    e.stunned = 30
    marks, caps = _shown(H, monkeypatch)
    assert not marks and not any(how for how, _ in caps.values())


@pytest.mark.parametrize('controls', (None, {'dash': 'rt', 'shoot': 'x', **hands_view.PAD_OWN}, dict(zip(hunt.MOVES, ('dpad_up', 'ls', 'rs', 'a', 'back', 'lt', 'y')))))
def test_every_button_has_a_place_of_its_own_in_the_road(controls):
    H = _shell()
    places = ready.pad_places(controls) if controls else H._places()
    boxes = [pygame.Rect(x - w / 2, y - ready.CAP_H / 2, w, ready.CAP_H) for x, y, w in places.values()]
    assert set(places) == set(hunt.MOVES) and all(b.top > game.GROUND_Y and b.bottom <= game.HEIGHT and 0 < b.left and b.right < game.WIDTH for b in boxes)
    assert not any(a.colliderect(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])


def test_the_pause_changes_how_abilities_are_shown_and_keeps_it():
    H = _shell('idle', 3)
    H.toggle_pause()
    seen = []
    for _ in ready.LOOKS:
        seen.append(dict(H.PAUSE_ITEMS)['ready'])
        H._pause_pick('ready')
        H.draw()
        assert H.paused and H._load_save()['settings']['hunt_ready'] == H.ready_look
    assert len(set(seen)) == len(ready.LOOKS) and dict(H.PAUSE_ITEMS)['ready'] == seen[0]       # and round again


def test_an_ability_coming_back_is_heard_and_one_pressed_too_soon_says_so():
    H = _shell('idle', 3)
    e = H.sim.enemy
    for _ in range(3):
        H._advance_round(1 / 60)
    heard = []
    H.sound.play = lambda name, *a: heard.append(name)
    e.cool.update(stealth=3, rage=200)
    e.power = 0
    for _ in range(5):
        e.stunned = 0
        H._advance_round(1 / 60)
    assert heard.count('beep_high') == 1
    H.seat_keys = lambda people_only=False: [bots.Held({KEY['rage'], KEY['stealth'], KEY['split']}), None if people_only else NO_KEYS]
    H._advance_round(1 / 60)
    assert set(H.view.not_yet) == {'rage', 'split'}


def test_everything_that_takes_a_pip_in_the_sim_is_named():
    """The causes of a runner's death are the causes a hunt has words for."""
    assert set(hunt_game.TOOK) == set(game.Game.DEATH_CAUSES)


@pytest.mark.parametrize('by', sorted(hunt_game.TOOK))
def test_a_pip_gone_is_said_with_what_took_it_and_how_many_are_left(by):
    H = _shell('idle', 3)
    H.sim.seats[1].player.health = 4
    H._news([(hunt.HIT, by, 500.0, 600.0)])
    assert [q[3] for q in H._pops] == [f"{hunt_game.TOOK[by][0]}: 4 LEFT"]


def test_the_hud_leaves_the_heli_bomber_its_sky():
    H = _shell('idle', 3)
    H._advance_round(1 / 60)
    H.settings['hunt_ready'] = 'corner'
    H._draw_hud(game.screen)
    at = H._hud_layout.rects
    assert at['left'].right < game.WIDTH / 2 - 120 and at['prey'] == hud.RIGHT          # where a chase's coins are


def test_the_page_before_a_hunt_gives_the_number_of_pips_and_every_line_fits():
    H = _shell('idle', 3)
    page, wide = H.rules_page(), lambda words, px: text_surface(words, px, (255, 255, 255)).get_width()
    assert str(PIPS) in page[0][0]
    left = hunt_game.PAGE_RIGHT - H.menu.MENU_LEFT - 40
    assert all(wide(line, 25) <= left for _, _, lines in page for line in lines)
    room = game.WIDTH - H.menu.MENU_LEFT - hunt_game.PAGE_RIGHT - 68 - 100
    assert all(wide(does, 22) <= room for *_, does in hunt_game.MOVES)
    assert hunt_game.PAGE_TOP + len(hunt_game.MOVES) * hunt_game.PAGE_ROW_H + 30 < game.HEIGHT - 48 - H.menu.STRIP_GLYPH_H


def test_the_card_holds_the_longest_it_can_be_asked_to_say():
    H = _shell('idle', 3)
    H.got, H.paid, H.sim.enemy.asked = 999, 50, 1
    for why in hunt_game.STUNNED:
        H.sim.rules.stuns = Counter({why: 88, 'another': 1})
        assert all(text_surface(words, 26, (0, 0, 0)).get_width() <= 1000 for words, _ in H.card_lines()), why


def test_the_card_counts_every_pip_once():
    H = _shell('idle', 3)
    H.got, H.paid = 321, 77
    H.sim.rules.took = Counter({'phantom': 3, 'phantom_shot': 2, 'bomb': 2, 'pit': 1})
    said = {name: figure for figure, name, _ in H.gameover_terms()}
    assert (said['pips by you'], said['by the city'], said['rank'], said['coins']) == ('5', '3', hunt.rank(321), '+77')


def test_the_pause_has_the_chases_rows_and_settings_is_the_games_own():
    H = _shell('idle', 3)
    H.toggle_pause()
    shared = {words for _, words in H.PAUSE_ITEMS} & {'RESUME', 'RESTART', 'SETTINGS', 'MAIN MENU'}
    assert len(shared) == 4 and [r for _, r, _ in H._pause_items()][0] == game.MenuSystem.column_row(0)
    H._pause_pick('settings')
    H.draw()
    assert H.state == game.STATE_SETTINGS
    H.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode=''))
    H.update(1 / 60)
    H.draw()
    assert H.state == game.STATE_PLAYING and H.paused and H.vs == hunt_game.PLAYING      # back in its pause, the hunt still there
    H._pause_pick('moves')
    assert H.page_up
    H.draw()
    H.toggle_pause()
    assert H.paused and not H.page_up


def test_a_new_district_brings_its_own_music_as_the_chases_does(monkeypatch):
    H, played = _shell(), []
    monkeypatch.setattr(H.sound, 'play_music', lambda name, **k: played.append(name))
    second = districts.DISTRICTS[1]
    H.sim.seats[1].player.world_x = second_x = districts.DISTRICT_CHUNKS * game.CHUNK_WIDTH + 50.0
    H.sim.enemy.world_x = second_x - 300
    for _ in range(3):
        H.update(1 / 60)
    assert played == [second.music]


@pytest.mark.parametrize('bound', ({}, {'dash': 'lb'}, {'jump': 'y', 'shoot': 'b'}, {'holdback': 'lt', 'dash': 'rb'}))
def test_no_pad_control_does_two_things_in_a_hunt_and_every_move_has_one(bound):
    H = _shell()
    H.input.pad_bindings = {**game.pad.PAD_DEFAULTS, **bound}
    controls = [c for cs in H.pad_controls().values() for c in cs]
    assert len(controls) == len(set(controls)) and 'start' not in controls
    assert all(H.pad_controls()[move] for move in hunt.MOVES)
    assert all(H.pad_controls()[action][0] == control for action, control in bound.items())


@pytest.mark.parametrize('bound', ({}, {'dash': pygame.K_e}, {'shoot': pygame.K_q, 'jump': pygame.K_c}))
def test_no_key_does_two_things_in_a_hunt_whatever_the_player_has_bound(bound, monkeypatch):
    H = _shell()
    H.input.bindings = {**game.DEFAULT_BINDINGS, **bound}
    keys = {**H.key_controls(), **{action: H.input.bindings[action] for action in game.ACTIONS}}
    assert set(keys) == {*hunt.MOVES, 'jump', 'holdback'} and len(set(keys.values())) == len(keys)
    for move, key in keys.items():                          # pressed, it is that move and no other
        monkeypatch.setattr(pygame.key, 'get_pressed', lambda key=key: game.ActionKeys({key}))
        read = hands.Pad.read(game.ActionKeys(H.held_keys()))
        got = {*read.asked, *(['jump'] if read.jump else []), *(['holdback'] if read.back else [])}
        assert got == {move}


@pytest.mark.parametrize('move', hunt.MOVES)
def test_a_move_pressed_while_the_world_holds_a_beat_is_not_lost(move):
    H = _shell('idle', 3)
    H.seat_keys = lambda people_only=False: [game.ActionKeys({H.SIM_KEY[move]} if people_only else ()), None]
    H._latch()
    H._latch()
    assert H._take_latched(H.seat_keys())[0][H.SIM_KEY[move]]


def test_no_move_is_lit_on_your_way_up_out_of_a_phase_shift():
    H = _shell('idle', 3)
    e = H.sim.enemy
    _ready(e)
    e.stunned, e.phase_shift_active, e.current_ability = 0, True, 'phase_shift'     # bursting up: above the street, not yet yours
    assert not any(m.ready for m in H.hud_moves())


@pytest.mark.parametrize('family', (None, 'xbox', 'playstation', 'nintendo'))
def test_every_slot_names_its_move_and_its_button_and_both_fit(family, monkeypatch):
    H, rows = _shell(), []
    H.settings['hunt_ready'] = 'corner'
    if family:
        class Pad:
            def __getattr__(self, name):
                return lambda *a, **k: None
        Pad.family = family
        H.lobby.devices[0] = 0
        monkeypatch.setattr(H.input, 'pad', lambda device: Pad())
    draw = hunt_game.glyphs.draw_row
    monkeypatch.setattr(hunt_game.glyphs, 'draw_row', lambda pa, s, tokens, x, y, h, *a: rows.append((x, tokens, h)) or draw(pa, s, tokens, x, y, h, *a))
    H._draw_hud(game.screen)
    at = H._hud_layout.rects
    slots = [at[f'move_{move}'] for move in hunt.MOVES]
    assert all(a.right < b.left for a, b in zip(slots, slots[1:])) and at['left'].contains(slots[-1])
    for (x, tokens, h), move in zip(rows, hunt.MOVES, strict=True):
        key = at[f'key_{move}']
        assert key.left <= x and x + hunt_game.glyphs.row_width(game, tokens, h) <= key.right + 1 and h >= 12, move
    for what, words, drawn, room in H._hud_layout.texts:
        if what.startswith('move_'):
            assert drawn.w <= room.w, words


def test_the_cue_names_the_move_that_answers_what_is_there():
    def cue(gap=100, ready=True, shot=True, moves=hunt.MOVES, aim=0, up=0):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, gap, dash_ready=ready)
        _ready(e)
        p.y, p.aiming = p.y - up, aim
        e.fireball_cooldown = 0 if shot else 60
        e.cool = {trick: 0 if trick in moves else 99 for trick in hunt.TRICKS}
        e.power = HUNT_POWER if set(moves) & set(hunt.POWERS) else 0
        return hunt.cue(e, p)
    assert cue(ready=False) == 'dash' and cue() == 'shoot' and cue(shot=False) == 'stealth'
    assert cue(shot=False, moves=('split',)) == 'split' and cue(shot=False, moves=()) is None and cue(aim=20) == 'jump'
    assert cue(ready=False, up=120, shot=False, moves=('ambush',)) == 'ambush' and cue(ready=False, up=120, shot=False, moves=()) is None and cue(gap=HUNT_CUE_PX + 50) is None


def test_under_the_street_the_cue_says_come_up_only_if_it_cannot_dash_clear():
    for lit in (False, True):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 120, dash_ready=lit)
        e._begin_ability('phase_shift')
        said = set()
        for _ in range(40):
            _clear(sim)
            p.dash_cooldown = 0 if lit else 999
            _step(sim)
            said.add(hunt.cue(e, p))
        assert ('phase_shift' in said) is not lit


def test_the_cues_are_for_your_first_hunts(monkeypatch):
    H = _shell('idle', 3)
    monkeypatch.setattr(hunt, 'cue', lambda e, p: 'dash')
    for learning in (True, False):
        H.learning, H._cue = learning, (-99, 'dash')
        H.draw()
        assert (H._cue[0] == H._tick) is learning
    for caught in (0, HUNT_CUED):
        H.stats['hunts_caught'] = caught
        H.start_round()
        assert H.learning is (caught == 0)


def test_the_cue_never_covers_you():
    plate = pygame.Rect(400, 300, 260, 34)
    for y in range(60, 620, 20):
        for x in range(320, 700, 20):
            you = pygame.Rect(x, y, 80, 90)
            put = plate.move(0, hunt_game.clear_of(you, plate) - plate.top)
            assert not you.colliderect(put) and put.top >= 84


def test_going_under_the_street_leaves_all_of_the_screen_to_draw_on():
    """At a 1080p screen's scale its clip was put back in the wrong units: for those frames, two thirds of the
    picture was drawn on and the rest was left as it was."""
    game.gfx.set_scale(1.5)
    try:
        H, screen = _shell(), game.frame_surface()
        H.view.dive = (H._tick, H.sim.enemy.y)
        hands_view.draw_plunge(game, screen, H.sim.enemy, H.view, H.camera.get_x(), 0.0, H._tick)
        assert pygame.Surface.get_clip(screen).size == pygame.Surface.get_size(screen) == (1920, 1080)
    finally:
        game.gfx.set_scale(1.0)
        game.frame_surface()
