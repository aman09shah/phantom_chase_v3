"""The HUNT: the chase from the other side (phantom_chase/hunt.py).  You are the Phantom, one droid
runs from you, and how both of them move is the chase's own."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.players.hunters import BACK, DASH, JUMP, SHOOT, TRICK, Hunter
from phantom.runner import make_sim
from phantom_chase import bots, districts, hunt, hunt_game
from phantom_chase.render import text_surface
from phantom_chase.tuning import (DASH_DURATION, DIFFICULTIES, HUNT_CLOSE_PX, HUNT_CLOSE_REFILL, HUNT_COINS, HUNT_COINS_ACE, HUNT_COINS_QUARRY, HUNT_GUN_S, HUNT_PRESS_FRAMES, HUNT_WISE_S, HUNT_CAMERA_EASE_PX, HUNT_CAMERA_PX, HUNT_CHAIN_MAX, HUNT_CHAIN_S, HUNT_CLEAN_PIPS, HUNT_CLEAN_S, HUNT_CLOCK_S,
                                  HUNT_KEPT_FRAMES, HUNT_COIN_FRAMES, HUNT_SAID_TIMES, HUNT_STAGGER_MAX, HUNT_ACE_EVERY, HUNT_ACE_PIPS, HUNT_PACE_STEP, HUNT_PACE_STEPS, HUNT_RIFT_PACE, HUNT_RISE_FRAMES, HUNT_RISE_PULL_PX, HUNT_DOWN_FRAMES, HUNT_EASY_MARKED_DROIDS, HUNT_FIRST_DROID, HUNT_HARD_PIPS, HUNT_HABITS, HUNT_RAGE_PIPS, HUNT_SETTLE_FRAMES, HUNT_TWO_HABITS_FROM, HUNT_JUMPY_PX, HUNT_NOW_FRAMES, HUNT_VERDICT_FRAMES, HUNT_QUICK_TAIL_FRAMES, HUNT_SOON_PX,
                                  HUNT_STREAK, HUNT_STREAK_PIPS, HUNT_LAST_S, HUNT_THROW_FRAMES, HUNT_BAIT_FRAMES, HUNT_BAIT_PIPS, HUNT_CLOCK_MAX_S,
                                  HUNT_PANIC_PX, HUNT_RANKS, HUNT_MARKED_DROIDS, HUNT_QUARRY_EVERY, HUNT_HOP_RESTS, HUNT_REFUND, HUNT_RIFT_FRAMES, HUNT_LOW_PX, HUNT_DASH_CLIMB_PX, HUNT_LATE_FRAMES, HUNT_AIM_FRAMES,
                                  HUNT_SHOT_DOWN_BLINK, HUNT_SHOT_DOWN_VY, HUNT_DASH_REACH_Y, HUNT_DODGED_S, HUNT_DROIDS, HUNT_DROUGHT_S, HUNT_TRIP_FRAMES, HUNT_TRIP_PX, HUNT_AGAIN, HUNT_RIFT_PAST_PX, HUNT_WHIFF_S,
                                  HUNT_TAIL_FRAMES, HUNT_TAIL_PX, HUNT_TRICK_FRAMES,
                                  PERFECT_READY_FRAMES, PHANTOM_BASE_SPEED)

Seat = game.Seat
FPS = 60


def _hunt(level='normal', seed=5, droids=0, habit=None):
    """A hunt at *level*, *droids* already taken down, on an empty flat street; the droid has *habit*."""
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules(level, seed)
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
    rules.droids = droids
    rules.open(sim)
    rules.bot = hunt.HuntBot(rules.kind['plays'], seed, habit)
    sim.seats[1].player.habit = habit or ''
    hunt.refill(sim.enemy)
    _clear(sim)
    return sim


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


# ---- it is the chase ------------------------------------------------------------------------------

@pytest.mark.parametrize('level', DIFFICULTIES)
def test_both_bodies_run_at_the_chases_speeds_and_nothing_else_sets_them(level):
    sim = _hunt(level)
    you, seen = Hunter('hunter', 1), 0
    for _ in range(20 * FPS):
        sim.step(1 / 60, [you(sim), sim.rules.keys(sim)])
        e, p = sim.enemy, sim.seats[1].player
        assert type(e) is game.ChaserEnemy and type(p) is game.Player and p.pace == hunt.pace(sim.rules.droids)
        assert e.base_speed == pytest.approx(PHANTOM_BASE_SPEED * game.speed_factor(int(sim.difficulty)))
        seen += 1
    assert seen and sim.rules.hits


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
        sim = _hunt(droids=0)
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


def test_the_tricks_come_in_the_order_the_chase_uses_them():
    sim = _hunt()
    done = []
    for _ in range(4):
        hunt.refill(sim.enemy)
        sim.enemy.current_ability = None
        named = hunt.next_trick(sim.enemy)
        sim.enemy.stunned = 0
        _step(sim, TRICK)
        assert sim.enemy.telegraph == named                 # what the HUD called it is what it does
        done.append(named)
        sim.enemy.interrupt()
        _step(sim)
    cycle = game.ChaserEnemy.ABILITY_CYCLE
    assert done == [cycle[k % len(cycle)] for k in range(4)]


def test_holdback_and_trick_pass_on_to_the_next_without_doing_one():
    sim = _hunt()
    _settle(sim)
    e, seen = sim.enemy, []
    for _ in range(4):
        e.ability_cycle_timer = HUNT_TRICK_FRAMES
        seen.append(hunt.next_trick(e))
        _step(sim, pygame.K_LEFT, TRICK)
        _step(sim)
        assert e.telegraph is None and e.current_ability is None and hunt.trick_ready(e)
    assert seen == [e.ABILITY_CYCLE[k % len(e.ABILITY_CYCLE)] for k in range(4)]


def test_a_trick_is_never_the_one_you_did_last():
    sim = _hunt()
    _settle(sim)
    e, last = sim.enemy, None
    for passes in (0, 1, 2, 3, 1, 2):
        for _ in range(passes):
            _step(sim, pygame.K_LEFT, TRICK)
            _step(sim)
            assert hunt.next_trick(e) != last
        hunt.refill(e)
        named = hunt.next_trick(e)
        _step(sim, TRICK)
        assert e.telegraph == named != last
        last = named
        e.interrupt()
        _step(sim)


def test_in_rage_its_blaster_does_nothing_to_you():
    def shot(rage):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 120, dash_ready=False)
        if rage:
            e._begin_ability('rage')
        told = []
        for f in range(40):
            _clear(sim)
            e.attack_cooldown = 9
            told += [ev[0] for ev in _step(sim, droid=bots.Held({bots.SHOOT} if f < 2 else set()))]
            if e.stunned:
                return True, told
        return False, told
    assert shot(False)[0]
    held, told = shot(True)
    assert not held and hunt.SHRUG in told


def test_stealth_fools_each_droid_once():
    sim = _hunt(droids=1)
    _settle(sim)
    for fooled in (True, False):
        e, p = _put(sim, 100)
        e.interrupt()
        e.stunned = e.pounce_cooldown = 0
        e._begin_ability('stealth')
        assert hunt.exposed(e, p) == fooled
        pips = p.health
        for f in range(DASH_DURATION + 4):
            _clear(sim)
            _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim))
        assert (p.health < pips) == fooled


# ---- the droid is a player ----------------------------------------------------------------------------

def _dash_at_it(level, droids, dash_ready, stealth=False, light_in=0, up=0, gap=120):
    """The share of dashes from *gap* behind it that hit, the droid played by its bot: the light
    over its head coming on *light_in* frames after you press, or the droid *up* px over you as you go."""
    hits = tries = 0
    for seed in range(12):
        sim = _hunt(level, seed, droids)
        _settle(sim)
        e, p = _put(sim, gap, dash_ready)
        if stealth:
            e._begin_ability('stealth')
        if light_in:
            p._since_ready = PERFECT_READY_FRAMES - light_in
        tries += 1
        for f in range(DASH_DURATION + 4):
            _clear(sim)
            if up and f == 0:
                p.y, p.vy, p.on_ground = e.y - up, -8.0, False
            hits += any(ev[0] in (hunt.HIT, hunt.TAKEDOWN) for ev in _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim)))
    return hits / tries


def test_a_good_droid_dashes_out_of_your_dash_unless_its_own_is_spent_or_it_cannot_see_you():
    for n in range(len(HUNT_DROIDS) - 1):       # the same answer every time, from every droid with a dash
        assert _dash_at_it('normal', n, dash_ready=True) == 0
        assert _dash_at_it('normal', n, dash_ready=False) == 1
        assert _dash_at_it('normal', n, dash_ready=True, stealth=True) == (not hunt.quarry(n))     # a QUARRY hears you


def test_the_light_you_pressed_on_is_the_one_that_counts():
    assert _dash_at_it('normal', 2, dash_ready=True, light_in=5) == 1
    assert _dash_at_it('normal', 2, dash_ready=True, light_in=3, gap=50) == 1


def test_your_dash_follows_an_open_droid_up_when_it_hops():
    assert _dash_at_it('normal', 2, dash_ready=False, up=HUNT_DASH_REACH_Y) == 1


def test_a_droid_hung_on_shoots_only_while_its_blaster_is_loaded_and_it_sees_you():
    def shot(loaded=True, stealth=False):
        sim = _hunt(droids=1)
        _settle(sim)
        for f in range(HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES + 20):
            e, p = _put(sim, 120, dash_ready=False)
            e.attack_cooldown = 9
            if not loaded:
                p.charges = 0
            if stealth and e.current_ability is None:
                e._begin_ability('stealth')
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
            if p.fireballs:
                return f
        return None
    assert shot() >= HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES - 1
    assert shot(loaded=False) is None and shot(stealth=True) is None


def test_a_quick_droid_hits_back_sooner_on_its_tail():
    sim = _hunt(droids=1)
    _settle(sim)
    sim.rules.bot = hunt.HuntBot('normal', 0, 'quick')
    for f in range(HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES):
        e, p = _put(sim, 120, dash_ready=False)
        e.attack_cooldown = 9
        _clear(sim)
        _step(sim, droid=sim.rules.keys(sim))
        if p.fireballs:
            break
    assert HUNT_QUICK_TAIL_FRAMES - 1 <= f - HUNT_AIM_FRAMES < HUNT_TAIL_FRAMES - 10


def test_a_droid_with_a_trap_throws_it_once_you_have_hung_on_and_not_before():
    def thrown(near=True):
        sim = _hunt(droids=4)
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
        sim, you, path = _hunt(seed=5, droids=5), Hunter('lit', 1), []
        sim.rules.bot = hunt.HuntBot('hard', seed)
        for _ in range(900):
            _step_with(sim, you)
            p = sim.seats[1].player
            path.append((round(p.world_x, 3), round(p.y, 3), p.health, p.dash_timer))
        return path
    assert run(1) == run(2)


def test_a_droid_that_cannot_see_you_does_not_count_you_on_its_tail():
    sim = _hunt(droids=1)
    _settle(sim)
    e, p = _put(sim, 120, dash_ready=False)
    e._begin_ability('stealth')
    for f in range(HUNT_TAIL_FRAMES):
        _clear(sim)
        _put(sim, 120, dash_ready=False)
        e.attack_cooldown, e.ability_timer = 9, 60
        _step(sim, droid=sim.rules.keys(sim))
        assert not p.fireballs and not sim.rules.bot._tail


def test_a_droid_not_hit_for_long_enough_trips_once_with_its_dash_spent_and_runs_on():
    sim = _hunt(droids=2)
    _settle(sim)
    p = sim.seats[1].player
    street = p.running_speed()
    assert hunt.dash_lit(p) and not hunt.exposed(sim.enemy, p)
    sim.rules.since, told, slowest = round(HUNT_DROUGHT_S * FPS) - 1, [], street
    for f in range(HUNT_TRIP_FRAMES + 45):
        _clear(sim)
        far = f < 5
        sim.enemy.world_x, sim.enemy.stunned = p.world_x - (HUNT_TRIP_PX + 60 if far else HUNT_TRIP_PX - 60), 5
        told += [ev[0] for ev in _step(sim, droid=sim.rules.keys(sim))]
        assert not far or hunt.TRIP not in told             # not until you could make something of it
        if hunt.TRIP in told:
            assert hunt.exposed(sim.enemy, p)
        slowest = min(slowest, p.vx)
    assert told.count(hunt.TRIP) == 1 and slowest < 0.8 * street
    assert p.vx > 0.95 * street                             # up again, and running


def test_a_hit_on_a_droid_that_tripped_by_itself_takes_its_pips_and_pays_nothing():
    """Waiting for a trip is not a way to play: no time, no run of clean hits, and its dash is back."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 110)
    p.health = p.max_health = sim.rules.health = 9
    sim.rules.since, p._since_ready, sim.rules.chain = round(HUNT_DROUGHT_S * FPS), 999, 1
    _step(sim)
    assert sim.rules.gift and hunt.exposed(e, p)
    left, frames = sim.rules.left, sim.rules.frames
    for f in range(45):
        _clear(sim)
        p.y, p.vy = game.GROUND_Y, 0.0
        if any(ev[0] == hunt.HIT for ev in _step(sim, *([DASH] if f < 2 else []))):
            break
    assert 9 - p.health == HUNT_CLEAN_PIPS and sim.rules.chain == 1 and not sim.rules.gave
    assert left - sim.rules.left == sim.rules.frames - frames          # nothing but the clock's own
    assert p.dash_cooldown == 0 and not sim.rules.gift


def test_a_hit_puts_the_trip_off():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    sim.rules.since, p.on_ground, p.y = round(HUNT_DROUGHT_S * FPS), False, p.y - 100
    _step(sim)
    assert sim.rules._trips                                 # in the air: once it is down
    _hit(sim)
    assert not sim.rules._trips


def test_a_shot_at_a_droid_off_its_feet_cannot_be_jumped_and_takes_its_dash():
    """... one that knows your shot too, and one that has landed before it gets there."""
    def told(leaps):
        sim = _hunt(droids=HUNT_QUARRY_EVERY - 1, habit='cool')
        _settle(sim)
        e, p = _put(sim, 170)
        p.can_shoot, p._since_ready, out, pips = False, 999, [], p.health
        for f in range(70):
            _clear(sim)
            keys = sim.rules.keys(sim) if f >= 12 or not leaps else bots.Held({JUMP} if f < 3 else set())
            out += [ev[1 if ev[0] == hunt.MISS else 0] for ev in _step(sim, *([SHOOT] if 1 < f < 4 else []), droid=keys)]
            if hunt.HIT in out:
                assert p.health == pips                     # opened, not worn down
                return out, hunt.exposed(e, p)
        return out, hunt.exposed(e, p)
    assert told(False) == (['wise'], False)
    out, open_ = told(True)
    assert open_ and hunt.HIT in out and out[-1] in (hunt.DOWN, hunt.TRIP)     # said last, so that it is what is read


def test_the_cue_for_one_that_knows_your_shot_comes_as_it_leaves_its_feet():
    sim = _hunt(droids=HUNT_QUARRY_EVERY - 1, habit='cool')
    _settle(sim)
    e, p = _put(sim, 170)
    p.can_shoot, p._since_ready, e.ability_cycle_timer = False, 999, 0
    assert hunt.cue(e, p) is None and hunt.cue_wrong(e, p, 'shoot')
    p.on_ground = False
    assert hunt.cue(e, p) == 'shoot' and not hunt.cue_wrong(e, p, 'shoot')


@pytest.mark.parametrize('up', (110, -110))
def test_a_dash_goes_up_or_down_to_a_droid_that_is_open(up):
    """A droid with no outline is yours, over you or under you; one that can dodge is not gone after."""
    def lands(open_):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 110, dash_ready=not open_)
        p._since_ready, high = 999, e.y - abs(up)
        ledge = game.Platform(p.world_x - 600, high, 2000, 20)
        for f in range(45):
            _clear(sim)
            sim.world.platforms.append(ledge)               # one of you is on it: the DASH goes through
            if f == 0 and up < 0:
                e.y = high
            p.y, p.vy = game.GROUND_Y - max(0, up), 0.0
            if any(ev[0] in (hunt.HIT, hunt.TAKEDOWN) for ev in _step(sim, *([DASH] if f < 2 else []))):
                return True
        return False
    assert lands(True) and not lands(False)


def test_a_rage_goes_through_a_shield_and_lands():
    def struck(rage):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 90, dash_ready=False)
        if rage:
            e._begin_ability('rage')
        p.shield_timer, pips, held = 600, p.health, 0
        for f in range(40):
            _clear(sim)
            _step(sim, *([DASH] if f < 2 else []))
            if p.health < pips:
                break
            held += e.stunned > 0
        return pips - p.health, p.shield_timer, held
    pips, shield, held = struck(True)
    assert pips >= HUNT_RAGE_PIPS and not shield and not held
    assert struck(False)[0] == 0


def test_the_last_chance_starts_with_nothing_holding_you_and_every_move_back():
    sim = _hunt()
    _settle(sim)
    e = sim.enemy
    sim.rules.struck, sim.rules.left, sim.rules._owed = True, 1, 20
    e.stunned, e.pounce_cooldown, e.fireball_cooldown = 20, 99, 99
    assert hunt.LAST in [ev[0] for ev in _step(sim)]
    assert e.stunned == 0 and hunt.dash_ready(e) and hunt.shot_ready(e) and not sim.rules._owed


def test_a_phase_shift_it_spends_its_dash_on_leaves_you_free_to_strike():
    sim = _hunt(habit='cool')
    _settle(sim)
    e, p = _put(sim, 60)
    sim.rules._was = None
    e._begin_ability('phase_shift')
    for f in range(400):
        _clear(sim)
        p._since_ready, was = 999, e.phase_shift_active
        p.wise, e.world_x = True, p.world_x - 20 if e.buried and getattr(e, 'rise', None) is None else e.world_x
        events = _step(sim, *([TRICK] if f > 20 and e.buried and getattr(e, 'rise', None) is None else []), droid=sim.rules.keys(sim))
        if was and not e.phase_shift_active:
            break
    assert 'baited' in [ev[1] for ev in events if ev[0] == hunt.MISS]
    assert e.stunned <= 0 and p.dash_timer > 0             # its dash, spent on that, and you are not held


def test_clean_hits_in_a_row_give_more_until_one_of_yours_is_answered():
    assert all(abs(hunt.clean_s(n) - HUNT_CLEAN_S - (n - 1) * HUNT_CHAIN_S) <= 0.5 for n in (1, 2, 3))
    assert all(hunt.clean_s(n, d) == int(hunt.clean_s(n, d)) for n in range(1, 9) for d in range(20))      # as it is shown
    assert hunt.clean_s(99) == hunt.clean_s(HUNT_CHAIN_MAX)
    sim = _hunt()
    sim.rules.chain = 3
    sim.rules._missed('baited', sim.enemy)
    assert sim.rules.chain == 3
    for why, cost in hunt.COSTS.items():
        sim.rules.chain, left = 3, sim.rules.left
        sim.rules._missed(why, sim.enemy)
        assert sim.rules.chain == 0 and left - sim.rules.left == round(cost * FPS)
    given = [hunt.clean_s(1, n) for n in range(40)]             # and less as the droids go down, so a hunt ends
    assert given == sorted(given, reverse=True) and 0 < given[-1] < given[0]


def test_only_a_jumpy_droid_is_spooked_by_you_right_behind_it_and_not_when_you_are_in_stealth():
    def spooked(stealth=False, habit='jumpy'):
        sim = _hunt(droids=3, habit=habit)
        _settle(sim)
        for _ in range(60):
            e, p = _put(sim, 50)
            e.attack_cooldown = 9                       # close, and not catching it
            if stealth and e.current_ability is None:
                e._begin_ability('stealth')
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
            if sim.seats[1].player.dash_timer:
                return True
        return False
    assert spooked() and not spooked(stealth=True) and not spooked(habit='quick')


def test_your_shot_climbs_to_a_droid_in_the_air_and_knocks_it_down():
    def shot(on_ground):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 180, dash_ready=False)
        told = []
        for f in range(60):
            _clear(sim)
            if not on_ground and not any(ev[0] == hunt.DOWN for ev in told):
                p.y, p.vy, p.on_ground = e.y - 110, 0.0, False
            told += list(_step(sim, *([SHOOT] if f < 2 else [])))
            if any(ev[0] == hunt.HIT for ev in told):       # said last, so that it is what is read
                return [ev[0] for ev in told if ev[0] in (hunt.HIT, hunt.DOWN)], p.vy, p.invincible
        return [], 0, 0
    told, vy, blink = shot(False)
    assert told == [hunt.HIT, hunt.DOWN] and vy == HUNT_SHOT_DOWN_VY and blink == HUNT_SHOT_DOWN_BLINK
    assert shot(True)[0] == [hunt.HIT]


def test_your_shot_knocks_a_droid_off_its_ledge_and_a_dash_on_it_then_is_paid_as_a_bait():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 180, dash_ready=False)
    p.health = p.max_health = sim.rules.health = 9
    ledge = game.Platform(p.world_x - 300, e.y - 110, 2000, 20)
    p.y, told, ys = float(ledge.y), [], []
    for f in range(200):
        _clear(sim)
        sim.world.platforms.append(ledge)
        p.dash_cooldown, p.can_shoot = 999, False
        down = any(ev[0] == hunt.DOWN for ev in told)
        told += _step(sim, *([SHOOT] if f < 2 else [DASH] if down and hunt.in_reach(e, p) else []),
                      droid=sim.rules.keys(sim) if not down else NO_KEYS)
        ys.append(p.y)
        if sum(ev[0] == hunt.HIT for ev in told) == 2:
            break
    assert [ev[0] for ev in told if ev[0] in (hunt.HIT, hunt.DOWN)] == [hunt.HIT, hunt.DOWN, hunt.HIT]
    assert ys[-1] > ledge.y + 60 and max(b - a for a, b in zip(ys, ys[1:])) < 40        # down through it, not snapped
    assert 9 - p.health == HUNT_CLEAN_PIPS + HUNT_BAIT_PIPS


def test_a_shot_that_misses_does_not_end_a_run_of_clean_hits():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 150, dash_ready=False)
    sim.rules.chain, told = 2, []
    for f in range(90):
        _clear(sim)
        p.invincible = 9                            # blinking: it goes through
        told += [ev[1] for ev in _step(sim, *([SHOOT] if f < 2 else [])) if ev[0] == hunt.MISS]
    assert told == ['wide'] and sim.rules.chain == 2


def test_no_hunt_opens_with_a_trick_ready_and_each_droid_after_brings_it_back():
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules('normal', 5)
    sim.reset(seed=5, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
    rules.open(sim)
    assert hunt.charges(sim.enemy) == {'dash': 1, 'shoot': 1, 'trick': 0}
    _settle(sim, 70)
    sim.seats[1].player.health = rules.health = 1
    _hit(sim)
    assert rules.droids == 1 and hunt.charges(sim.enemy)['trick'] == 1


def test_on_its_last_pip_any_droid_spends_its_dash_on_you_coming_near():
    def dashed(health, habit=None):
        sim = _hunt(droids=1, habit=habit)
        _settle(sim)
        e, p = _put(sim, HUNT_PANIC_PX - 30)
        p.health = sim.rules.health = health
        for f in range(40):
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
            if p.dash_timer:
                return True
        return False
    assert dashed(1) and dashed(1, 'cool') and not dashed(2) and not dashed(2, 'cool')


def test_a_quarrys_time_is_given_past_the_most_the_clock_holds():
    sim = _hunt(droids=HUNT_QUARRY_EVERY - 1)
    _settle(sim, 70)
    sim.seats[1].player.health = sim.rules.health = 1
    sim.rules.left = round(HUNT_CLOCK_MAX_S * FPS)
    assert next(ev for ev in _hit(sim) if ev[0] == hunt.TAKEDOWN)[4] == 2 * hunt.takedown_s(HUNT_QUARRY_EVERY)


def test_the_result_card_gives_each_rank_something_new_to_learn():
    H = _shell('idle', 3)
    H.sim.enemy.asked, said = 1, set()
    for need, _ in HUNT_RANKS:
        H.sim.rules.droids = need
        said.add(H.advice())
    assert len(said) == len(HUNT_RANKS)
    H.sim.rules.dodged = 5
    assert H.advice() not in said


def test_a_dash_that_came_back_too_late_for_you_to_see_does_not_dodge_you():
    def told(lit_for):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 120)
        p._since_ready = PERFECT_READY_FRAMES + lit_for
        out = []
        for f in range(40):
            _clear(sim)
            out += [ev[0] for ev in _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim)) if ev[0] in (hunt.HIT, hunt.MISS)]
        return out[0]
    assert told(2) == hunt.HIT and told(HUNT_LATE_FRAMES + 5) == hunt.MISS


def test_an_open_droid_off_your_level_is_pointed_to():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 120, dash_ready=False)
    assert hunt.off_level(e, p) == 0
    p.y = e.y - HUNT_DASH_CLIMB_PX + 5
    assert hunt.off_level(e, p) == 0                        # it climbs that far after one
    p.y = e.y - HUNT_DASH_CLIMB_PX - 5
    assert hunt.off_level(e, p) == 1
    p.y = e.y + HUNT_DASH_CLIMB_PX + 5
    assert hunt.off_level(e, p) == -1
    p.dash_cooldown = 0
    assert hunt.off_level(e, p) == 0


def _dived(droid_dash, up_at, held=(), habit=None, high=0):
    """You dive 200 px behind a droid and come up with TRICK once it is *up_at* px ahead: (sim, its pips lost, what was said)."""
    sim = _hunt(droids=1, habit=habit)
    _settle(sim)
    e, p = _put(sim, 200, droid_dash)
    p.can_shoot, pips, told, pressed = False, p.health, [], False
    e._begin_ability('phase_shift')
    ledge = game.Platform(p.world_x - 300, e.y - high, 6000, 20) if high else None
    for f in range(HUNT_RIFT_FRAMES + 60):
        _clear(sim)
        if high:
            sim.world.platforms.append(ledge)
            p.y = ledge.y if not told and p.health == pips else p.y
        p.dash_cooldown = 0 if droid_dash and not p.dash_timer else 999
        now = up_at is not None and not pressed and p.world_x - e.world_x <= up_at
        pressed = pressed or now
        told += [ev[1] for ev in _step(sim, *held, *([TRICK] if now else []), droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
        if not e.phase_shift_active:
            break
    return sim, pips - p.health, told


def test_a_phase_shift_is_steered_and_comes_up_under_a_droid_when_you_say():
    assert _dived(False, 60)[1:] == (HUNT_CLEAN_PIPS, [])           # just short of it, both running on
    assert _dived(False, 200)[1:] == (0, ['behind'])
    assert _dived(False, None)[1:] == (0, ['ahead'])                # never pressed: up by itself, far too late
    assert _dived(True, 90)[1:] == (0, ['clear'])                   # its dash in hand, it hears you coming up
    assert all(hunt.COSTS[why] > 0 for why in ('behind', 'ahead', 'clear'))     # so a trick pressed blindly is not free


def test_a_droid_bolts_from_you_right_beneath_it_unless_it_is_cool():
    assert _dived(True, None)[2][0] == 'baited' and 'baited' not in _dived(True, None, habit='cool')[2]


def test_holdback_hangs_you_beneath_the_droid_in_a_phase_shift():
    def gap(*held):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 100, dash_ready=False)
        e._begin_ability('phase_shift')
        for _ in range(40):
            _clear(sim)
            _step(sim, *held)
        return p.world_x - e.world_x
    assert gap() < 0 < gap(BACK) < 160


def test_a_phase_shift_reaches_a_droid_on_a_ledge_from_below():
    assert _dived(False, 60, high=100)[1] == HUNT_CLEAN_PIPS


def _dashed(sim):
    """What your DASH came to, on a droid that does nothing about it: the HIT."""
    for f in range(60):
        _clear(sim)
        hit = next((ev for ev in _step(sim, *([DASH] if f < 2 else [])) if ev[0] == hunt.HIT), None)
        if hit:
            return hit


def test_a_droid_that_has_no_dash_at_all_is_open_to_a_clean_hit():
    sim = _hunt('easy')
    _settle(sim, 70)
    e, p = _put(sim, 100)
    assert not p.can_dash and hunt.opening(e, p) == 'now'
    assert _dashed(sim)[4]


def test_a_clean_dash_gives_some_of_itself_back_and_a_plain_one_says_why_it_was_plain():
    def after(clean):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 100, dash_ready=not clean)
        p._since_ready = PERFECT_READY_FRAMES + 60
        assert _dashed(sim)[4] == clean
        return hunt.charges(e)['dash'], sim.rules.late
    assert after(True)[0] >= HUNT_REFUND > after(False)[0]
    assert (after(True)[1], after(False)[1]) == (False, True)


def test_your_shot_is_never_fired_back_the_way_you_came():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, -40, dash_ready=False)
    p.invincible = 60
    for f in range(30):
        _clear(sim)
        if not e.fireballs:
            p.world_x = e.world_x - 40
        _step(sim, *([SHOOT] if f < 2 else []))
        if len(e.fireballs) and f > 25:
            break
    assert e.fireballs and all(b.vx > 0 for b in e.fireballs)


def test_each_droid_carries_at_least_what_the_last_did():
    for was, now in zip(HUNT_DROIDS, HUNT_DROIDS[1:]):
        assert now['pips'] >= was['pips'] and bots.LEVELS.index(now['plays']) >= bots.LEVELS.index(was['plays'])
        assert all(now['kit'].get(k, 0) >= n for k, n in was['kit'].items())
        assert (now['kit'], now['plays'], now['pips']) != (was['kit'], was['plays'], was['pips'])


# ---- hits, takedowns and the clock ------------------------------------------------------------------

def _hit(sim):
    _put(sim, 20, dash_ready=False)
    sim.enemy.attack_cooldown = sim.enemy.stunned = 0
    return _step(sim)


def test_a_plain_hit_takes_a_pip_and_throws_you_back_and_gives_no_time():
    sim = _hunt()
    _settle(sim)
    p, left = sim.seats[1].player, sim.rules.left
    pips = p.health
    assert [ev[0] for ev in _hit(sim)] == [hunt.HIT]
    assert p.health == pips - 1 and sim.rules.hits == 1
    assert sim.rules.left == left - 1 and sim.rules.clean == 0
    assert sim.enemy.stunned > 0 and p.world_x - sim.enemy.world_x > 20


def test_the_last_pip_is_a_takedown_time_your_moves_and_the_next_droid():
    sim = _hunt()
    _settle(sim)
    first = sim.seats[1].player
    first.health = sim.rules.health = 1
    sim.enemy.pounce_cooldown = sim.enemy.ability_cooldown = 100
    left, at = sim.rules.left, sim.enemy.world_x
    events = _hit(sim)
    given = next(ev for ev in events if ev[0] == hunt.TAKEDOWN)[4]
    now = sim.seats[1].player
    assert sim.rules.droids == 1 and now is not first
    assert given == hunt.takedown_s(1)
    assert sim.rules.left == left - 1 + round(given * FPS)
    assert now.health == hunt.droid(1, 'normal')['pips'] and now.can_shoot      # NORMAL's second has the blaster
    assert now.world_x > at and all(v >= 1 for v in hunt.charges(sim.enemy).values())
    _step(sim, DASH)
    assert not sim.enemy.pouncing and hunt.dash_ready(sim.enemy)     # the press meant for the last one is not spent
    for _ in range(HUNT_SETTLE_FRAMES):
        _step(sim)
    _step(sim, DASH)
    assert sim.enemy.pouncing                            # and nothing holds you from using them after


def _land_a_dash(dash_ready=False, stealth=False, pips=9):
    """A DASH from close on a droid that does nothing: (pips it took, seconds it gave)."""
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100, dash_ready)
    p.health = p.max_health = sim.rules.health = pips
    if stealth:
        e._begin_ability('stealth')
    left = sim.rules.left
    for f in range(1, 60):
        _clear(sim)
        if any(ev[0] == hunt.HIT for ev in _step(sim, *([DASH] if f < 3 else []))):
            return pips - p.health, (sim.rules.left - left + f) / FPS
    raise AssertionError("it never landed")


def test_a_dash_is_a_clean_hit_on_a_droid_with_its_dash_spent_or_that_cannot_see_you():
    assert _land_a_dash(dash_ready=False) == (HUNT_CLEAN_PIPS, HUNT_CLEAN_S)
    assert _land_a_dash(dash_ready=True, stealth=True) == (HUNT_CLEAN_PIPS, HUNT_CLEAN_S)
    assert _land_a_dash(dash_ready=True) == (1, 0)


def _misses(sim, frames, *held, droid=NO_KEYS):
    out = []
    for f in range(frames):
        _clear(sim)
        out += [ev[1] for ev in _step(sim, *(held if f < 2 else ()), droid=droid(sim) if callable(droid) else droid)
                if ev[0] == hunt.MISS]
    return out


def test_a_dodged_dash_costs_time_and_a_dash_spent_on_your_shot_costs_you_nothing():
    def run(move, why):
        for seed in range(12):
            sim = _hunt('hard', seed, droids=3)
            _settle(sim)
            e, p = _put(sim, 120)
            if move == SHOOT:
                p.charges = 0                       # its blaster empty, or it would shoot you instead
            for _ in range(40):
                got = _misses(sim, 1, move, droid=sim.rules.keys)
                if got:
                    break
            if got == [why]:
                return sim
        raise AssertionError(why)
    sim = run(DASH, 'dodged')
    assert sim.rules.dodged == 1
    assert HUNT_CLOCK_S * FPS - sim.rules.frames - sim.rules.left == HUNT_DODGED_S * FPS
    at, pips, staggered = sim.enemy.world_x, sim.seats[1].player.health, 0
    for _ in range(DASH_DURATION + 3):              # you lunge at where it was, touching no one, and stagger after
        staggered = sim.enemy.stunned
        _clear(sim)
        if _ == DASH_DURATION - 3:
            p = sim.seats[1].player
            p.world_x, p.y, p.invincible, p.dash_timer = sim.enemy.world_x + 10, sim.enemy.y, 0, 0
        _step(sim)
    assert staggered and sim.enemy.world_x - at > 100 and sim.seats[1].player.health == pips
    assert not _misses(sim, HUNT_VERDICT_FRAMES + 5)        # and it is charged once
    sim = run(SHOOT, 'baited')
    assert sim.rules.baited == 1 and sim.rules.dodged == 0 and sim.enemy.stunned == 0 and sim.rules._bait
    assert sim.rules._drew == HUNT_BAIT_PIPS
    assert HUNT_CLOCK_S * FPS - sim.rules.frames == sim.rules.left


def test_a_dash_spent_on_your_shot_costs_you_nothing_with_stealth_coming_on_either():
    sim = _hunt(droids=1)
    _settle(sim)
    e, p = _put(sim, 150)
    p.charges = 0
    for f in range(40):
        _clear(sim)
        _step(sim, *([SHOOT] if f < 2 else []), *([TRICK] if f in (1, 2) else []), droid=sim.rules.keys(sim))
    assert sim.rules.baited == 1 and sim.rules.dodged == 0


def test_a_dash_that_meets_no_one_says_why():
    def why(gap, up=0, blinking=False):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, gap)
        out = []
        for f in range(DASH_DURATION + HUNT_VERDICT_FRAMES + 5):
            p.y, p.vy = e.y - up, 0.0
            p.invincible = 99 if blinking else 0
            _clear(sim)
            out += [ev[1] for ev in _step(sim, *([DASH] if f < 2 else [])) if ev[0] == hunt.MISS]
        return out
    assert why(420) == ['short']
    assert why(100, up=HUNT_DASH_REACH_Y + 60) == ['high']
    assert why(100, blinking=True) == ['blinking']


def test_every_reason_the_rules_give_has_its_words():
    assert {'dodged', 'baited', 'gunned', 'raged', 'zapped', 'short', 'close', 'high', 'low', 'blinking', 'wide', 'jumped', 'wise', 'held', 'shot', 'slammed', 'spiked', 'shield', 'bombed', 'clear', 'behind', 'ahead'} == set(hunt_game.WHY)
    assert set(HUNT_HABITS) == set(hunt_game.HABITS)
    for why, cost in ((w, c) for w, c in hunt.COSTS.items() if c):
        assert f"-{cost:g} S" in hunt_game.WHY[why][0]


def test_the_street_wears_a_droid_down_but_only_you_finish_it():
    for cause in ('spikes', 'pit'):
        sim = _hunt()
        _settle(sim)
        p = sim.seats[1].player
        p.health = sim.rules.health = 1
        p.take_hit(1, cause)
        _step(sim)
        assert sim.seats[1].player is p and p.health == 1 and sim.rules.droids == 0


def test_the_camera_never_moves_faster_than_its_limit_when_the_next_droid_comes():
    sim = _hunt()
    _settle(sim)
    sim.seats[1].player.health = sim.rules.health = 1
    was = sim.camera.x
    _hit(sim)
    assert sim.rules.droids == 1
    pace = sim.camera.x - was
    for _ in range(90):
        was = sim.camera.x
        _clear(sim)
        _step(sim)
        moved = sim.camera.x - was
        assert abs(moved) <= HUNT_CAMERA_PX + 0.01
        assert abs(moved - pace) <= HUNT_CAMERA_EASE_PX + 0.01
        pace = moved


def test_clean_hits_in_a_row_take_more_pips():
    def took(chain):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 100, dash_ready=False)
        p.health = p.max_health = sim.rules.health = 9
        sim.rules.chain = chain
        for f in range(60):
            _clear(sim)
            if any(ev[0] == hunt.HIT for ev in _step(sim, *([DASH] if f < 3 else []))):
                return 9 - p.health
    assert [took(n) for n in (0, HUNT_STREAK - 2, HUNT_STREAK - 1, HUNT_STREAK)] == [HUNT_CLEAN_PIPS] * 2 + [HUNT_STREAK_PIPS] * 2


def test_a_rage_is_spent_by_the_hit_it_lands():
    sim = _hunt()
    _settle(sim)
    sim.enemy._begin_ability('rage')
    assert any(ev[0] == hunt.HIT for ev in _hit(sim))
    assert sim.enemy.current_ability is None and not sim.enemy.rage_active


def test_the_marks_say_now_only_with_time_left_to_act_on_them():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100)
    assert hunt.opening(e, p) is None                           # it would dodge
    for left, mark in ((HUNT_NOW_FRAMES + 30, 'now'), (5, None)):
        p.dash_cooldown, p._since_ready = max(0, left - PERFECT_READY_FRAMES), max(0, PERFECT_READY_FRAMES - left)
        assert hunt.opening(e, p) == mark
    e, p = _put(sim, HUNT_SOON_PX - 20, dash_ready=False)
    assert hunt.opening(e, p) == 'soon'
    e, p = _put(sim, HUNT_SOON_PX + 20, dash_ready=False)
    assert hunt.opening(e, p) is None


def test_a_cool_droid_keeps_its_dash_from_your_shot_and_not_from_your_dash():
    def dashed(habit, move):
        sim = _hunt(droids=1)
        _settle(sim)
        e, p = _put(sim, 120)
        sim.rules.bot, p.charges = hunt.HuntBot('normal', 0, habit), 0
        for f in range(20):
            _clear(sim)
            e.attack_cooldown = 9
            _step(sim, *([move] if f < 2 else []), droid=sim.rules.keys(sim))
            if p.dash_timer:
                return True
        return False
    assert dashed(None, SHOOT) and not dashed('cool', SHOOT) and dashed('cool', DASH)


def test_the_street_runs_faster_after_each_quarry_for_a_while():
    paces = [hunt.pace(n) for n in range(HUNT_QUARRY_EVERY * (HUNT_PACE_STEPS + 2))]
    assert paces == sorted(paces) and paces[0] == 1.0 and paces[-1] == pytest.approx(1 + HUNT_PACE_STEP * HUNT_PACE_STEPS)
    assert paces[HUNT_QUARRY_EVERY - 1] < paces[HUNT_QUARRY_EVERY]
    sim = _hunt(droids=HUNT_QUARRY_EVERY)
    assert sim.seats[1].player.pace == paces[HUNT_QUARRY_EVERY]


def test_the_ace_is_the_tenth_and_changes_its_habit_with_every_hit():
    n = HUNT_ACE_EVERY - 1
    assert [k for k in range(25) if hunt.ace(k)] == [n, n + HUNT_ACE_EVERY] and not hunt.quarry(n)
    sim = _hunt(droids=n)
    _settle(sim, 70)
    p, bot = sim.seats[1].player, sim.rules.bot
    assert p.health == hunt.droid(n, 'normal')['pips'] + HUNT_ACE_PIPS and p.wary
    had = [bot.habit]
    for _ in range(3):
        p.invincible = 0
        _hit(sim)
        had.append(bot.habit)
        assert (bot.patience == HUNT_QUICK_TAIL_FRAMES) == bot.has('quick')
    assert all(a != b for a, b in zip(had, had[1:])) and set(had[1:]) <= set(HUNT_HABITS)


def test_coming_up_you_drift_to_an_open_droid_and_not_to_one_that_can_dodge():
    def off(ready):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 0, dash_ready=ready)
        e._begin_ability('phase_shift')
        e._rift_from, e.rift_path, e.rift_left, e.rise, e.rise_pace = 0.0, [], 60, HUNT_RISE_FRAMES, p.vx
        e.ability_timer = game.PHASE_ERUPT_FRAMES + 20
        x = e.rise_at = p.world_x + p.vx * HUNT_RISE_FRAMES - 60
        hunt.HuntPad().rift(e, p, sim.world.platforms, [], sim.particles)
        return e.rise_at - x
    assert off(False) == pytest.approx(HUNT_RISE_PULL_PX) and off(True) == pytest.approx(0, abs=1e-6)


def test_a_shot_or_a_trick_pressed_as_a_droid_goes_down_is_not_spent():
    for key, move in ((SHOOT, 'shoot'), (TRICK, 'trick')):
        sim = _hunt()
        _settle(sim)
        sim.seats[1].player.health = sim.rules.health = 1
        _hit(sim)
        _step(sim, key)
        assert hunt.charges(sim.enemy)[move] >= 1


def test_a_hunt_you_pressed_nothing_in_is_no_best_and_says_so():
    H = _shell('idle', 3)
    H.sim.rules.droids = 2
    H.end_round()
    assert not H.new_best and H.advice() == hunt_game.UNTRIED
    H.sim.enemy.asked = 1
    H.end_round()
    assert H.new_best and H.advice() != hunt_game.UNTRIED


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


def test_no_stagger_is_longer_than_its_most_and_a_move_pressed_near_its_end_is_made():
    for key, on in ((DASH, lambda e: e.pouncing), (SHOOT, lambda e: e.fireballs), (TRICK, lambda e: e.telegraph)):
        def made(early):
            sim = _hunt()
            _settle(sim)
            e, p = _put(sim, 250, dash_ready=False)
            p.can_shoot, e.stunned = False, 500
            hunt.refill(e)
            _step(sim)
            assert e.stunned < HUNT_STAGGER_MAX
            while e.stunned > early:
                _step(sim)
            _step(sim, key)
            for _ in range(early + 2):
                _step(sim)
                if on(e):
                    return True
            return False
        assert made(HUNT_KEPT_FRAMES - 3) and not made(HUNT_KEPT_FRAMES + 8)


def test_no_move_is_lit_while_you_are_staggered():
    H = _shell('idle', 3)
    hunt.refill(H.sim.enemy)
    seen = {}
    for stunned in (0, 20):
        H.sim.enemy.stunned = stunned
        H.draw()
        seen[stunned] = [game.screen.get_at((r.right - 14, r.centery))[:3] for r in H.move_tiles().values()]
    assert all(sum(a) > sum(b) + 100 for a, b in zip(seen[0], seen[20]))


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
        obs = list(sim.world.obstacles)
        _step(sim, BACK, TRICK)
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
    _step(sim, BACK, TRICK)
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


# ---- what the screen tells you, obeyed as a person would --------------------------------------------

def test_a_dash_pressed_a_moment_after_now_is_read_still_lands_clean():
    """From the frame it says NOW, on a flat street, at every pace of reading up to HUNT_PRESS_FRAMES."""
    told = 0
    for gap in range(40, 200, 20):
        for spent in (True, False):                         # drawn out by your shot: it is still dashing away
            for late in (0, 12, HUNT_PRESS_FRAMES):
                sim = _hunt()
                _settle(sim)
                e, p = _put(sim, gap)
                if spent:
                    _step(sim, SHOOT, droid=bots.Held({bots.DASH}))
                else:
                    p.dash_cooldown = 200
                now, clean = None, sim.rules.clean
                for k in range(150):
                    if now is None and hunt.opening(e, p) == 'now':
                        now = k
                    _clear(sim)
                    _step(sim, *[DASH] * (now is not None and k == now + late))
                    if sim.rules.clean > clean or now is not None and k > now + late + 45:
                        break
                told += now is not None
                assert now is None or sim.rules.clean > clean, (gap, spent, late)
    assert told > 20


def test_now_is_not_said_of_a_droid_that_will_be_out_of_reach_by_the_time_you_press():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 140, dash_ready=False)
    assert hunt.opening(e, p) == 'now'
    e.vx = p.vx - 2
    assert hunt.opening(e, p) == 'soon'                     # drawing away: 36 px more, once you have read it


def test_a_droid_wearing_its_outline_dodges_every_dash_from_the_first_frame_it_is_drawn():
    for level in DIFFICULTIES:
        for late in (0, 1, 5, 20, 60):
            sim = _hunt(level, droids=3)
            sim.rules.bot = hunt.HuntBot(level)
            _settle(sim)
            e, p = _put(sim, 110)
            p.can_shoot, p.health, p._since_ready = False, 3, PERFECT_READY_FRAMES + HUNT_LATE_FRAMES - 1 + late
            while not hunt.dash_lit(p):
                _clear(sim)
                _step(sim, droid=sim.rules.keys(sim))
            hits, told = sim.rules.hits, []
            for f in range(50):
                _clear(sim)
                told += [ev[1] for ev in _step(sim, *[DASH] * (f == 0), droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
            assert told == ['dodged'] and sim.rules.hits == hits, (level, late)


def test_on_its_last_pip_a_droid_stumbles_as_it_lands_and_you_gain_on_it():
    def gained(pips):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 300, dash_ready=False)
        p.health, p.y, p.on_ground, p.vy = pips, p.y - 40, False, 0.0
        for _ in range(45):
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
        return 300 - (p.world_x - e.world_x)
    assert gained(1) > gained(3) + 20


def _gun_shot(sim, p, away=300):
    gun = sim.cyber_gun
    gun.active, gun.last_damage_time = True, sim.game_time
    gun.projectiles = [gun.shot(p.world_x + away, p.y - p.height // 2, p.vx - 9)]


def test_the_citys_gun_makes_a_droid_spend_its_dash_or_takes_a_pip_and_never_the_last():
    for ready, pips, left, said in ((True, 3, 3, 'gunned'), (False, 3, 2, None), (False, 1, 1, None)):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 400, dash_ready=ready)
        p._since_ready, p.health = 999, pips
        _gun_shot(sim, p)
        told, down = [], sim.rules.droids
        for _ in range(60):
            _clear(sim)
            events = _step(sim, droid=sim.rules.keys(sim))
            told += [ev[1] for ev in events if ev[0] == hunt.MISS]
        assert p.health == left and sim.rules.droids == down and told == [said] * bool(said), (ready, pips)
        assert not hunt.dash_lit(p)                         # yours to strike


def test_the_citys_gun_goes_by_you_and_fires_only_at_a_droid_left_alone():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 300)
    gun = sim.cyber_gun
    gun.projectiles = [gun.shot(e.world_x + 60, e.y - 25, p.vx - 9)]
    for _ in range(30):
        _clear(sim)
        _step(sim)
        assert e.stunned <= 0
    p.world_x += districts.CHUNK_WIDTH * (districts.DISTRICT_CHUNKS + districts.BREATHER_CHUNKS)
    hunt.HuntRules._bring_gun(sim, p)
    assert gun.appear_time <= sim.game_time and gun.base_threshold == HUNT_GUN_S


def test_a_dash_that_breaks_a_shield_costs_nothing_and_leaves_the_droid_open():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100, dash_ready=False)
    p.dash_cooldown, p.shield_timer, sim.rules.chain = 200, 400, 2
    left, told = sim.rules.left, []
    for f in range(90):
        _clear(sim)
        told += [ev[1] for ev in _step(sim, *[DASH] * (f == 0)) if ev[0] == hunt.MISS]
        assert not told or e.pounce_cooldown == 0           # STRIKE, it says
    assert told == ['shield'] and p.shield_timer == 0 and not hunt.dash_lit(p)
    assert left - sim.rules.left == 90 and sim.rules.chain == 2


def test_a_rage_runs_through_the_walls_in_its_way():
    for trick, stands in (('rage', False), ('stealth', True)):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 300)
        e._begin_ability(trick)
        wall = game.Obstacle(e.world_x + 90, game.GROUND_Y, 'barrier')
        sim.world.obstacles.append(wall)
        for _ in range(12):
            _step(sim)
        assert wall.active == stands


def test_a_bomb_takes_a_pip_or_a_dash_and_staggers_you_if_you_stand_in_it():
    for near, ready, raging in ((0, False, False), (0, True, False), (0, False, True), (400, False, False)):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, near)
        e.attack_cooldown = 99
        p.can_shoot, p.health = False, 3
        p.dash_cooldown, p._since_ready = 0 if ready else 999, 999
        if raging:
            e._begin_ability('rage')
        bomb = game.HeliBomb(p.world_x, 100, p.world_x + p.vx * 20, game.GROUND_Y)
        bomb.frame = bomb.FALL_FRAMES - 20
        sim.heli_bomber.bombs.append(bomb)
        told = []
        for _ in range(26):
            _clear(sim)
            told += [ev[1] for ev in _step(sim, droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
        assert p.health == (3 if ready else 2) and ('gunned' in told) == ready, (near, ready)
        assert ('bombed' in told) == (near == 0 and not raging)


def test_a_hunt_pays_for_each_droid_and_the_card_shows_what_the_save_keeps():
    assert hunt.coins(0) == 0 and hunt.coins(1) == HUNT_COINS
    assert hunt.coins(HUNT_ACE_EVERY) == HUNT_COINS * (HUNT_ACE_EVERY + sum(
        HUNT_COINS_ACE - 1 if hunt.ace(n) else HUNT_COINS_QUARRY - 1 if hunt.quarry(n) else 0 for n in range(HUNT_ACE_EVERY)))
    H = _shell()
    had, H.sim.rules.droids = H.total_coins, 4
    H.end_round()
    assert H.paid == hunt.coins(4) and H.total_coins == had + H.paid
    assert hunt_game.build_hunt(game)().total_coins == had + H.paid


def test_close_on_its_tail_your_dash_comes_back_faster_and_from_stealth_or_further_off_it_does_not():
    def back(gap, stealth=False):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, gap)
        if stealth:
            e._begin_ability('stealth')
        e.pounce_cooldown = 200
        _step(sim)
        return 200 - e.pounce_cooldown
    assert back(80) == HUNT_CLOSE_REFILL and back(HUNT_CLOSE_PX + 30) == 1 and back(80, stealth=True) == 1


def test_a_shot_at_a_droid_that_knows_it_costs_you_and_ends_your_run():
    for habit, wise, cost in (('cool', False, HUNT_WISE_S), (None, True, HUNT_WISE_S)):
        sim = _hunt(droids=1, habit=habit)
        _settle(sim)
        e, p = _put(sim, 160)
        p.wise, p._since_ready, p.can_shoot, sim.rules.chain, told = wise, 999, False, 2, []
        for k in range(90):
            _clear(sim)
            was = sim.rules.left
            sim.step(1 / 60, [bots.Held({SHOOT} if k == 0 else set()), sim.rules.keys(sim)])
            if any(ev[0] == hunt.MISS and ev[1] == 'wise' for ev in sim.rules.events):
                told.append(was - 1 - sim.rules.left)
                break
        assert told == [pytest.approx(cost * FPS, abs=1)] and sim.rules.chain == 0


def test_a_dash_that_misses_in_a_rage_costs_nothing_and_is_ready_again():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 60)
    p.y -= 300                                              # well over you
    e._begin_ability('rage')
    left, said = sim.rules.left, []
    for k in range(60):
        p.y, p.vy = min(p.y, game.GROUND_Y - 300), 0.0
        _clear(sim)
        said += [ev[1] for ev in _step(sim, *[DASH] * (k == 0)) if ev[0] == hunt.MISS]
    assert not said and left - sim.rules.left == 60 and hunt.dash_ready(e)


def test_a_quarry_ignores_shots_and_a_trick_draws_its_dash_out_for_nothing():
    n = HUNT_QUARRY_EVERY - 1
    for seed in range(8):
        for k in (n, n + HUNT_QUARRY_EVERY, n + 3 * HUNT_QUARRY_EVERY):
            rules = hunt.HuntRules('normal', seed)
            rules.droids = k
            assert 'cool' in rules.kind['habit'].split('+') and len(rules.kind['habit'].split('+')) <= 2
    for habit, said, cost in (('cool', 'baited', 0), (None, 'clear', hunt.COSTS['clear'])):
        sim = _hunt(droids=1, habit=habit)
        _settle(sim)
        e, p = _put(sim, 0)
        e._begin_ability('phase_shift')
        e.ability_timer, e.erupt_x, e._rift_from = 1, p.world_x, 0.0
        p.dash_timer, left = 5, sim.rules.left
        p.invincible = 20
        told = [ev[1] for ev in _step(sim) if ev[0] == hunt.MISS]
        assert told == [said] and left - 1 - sim.rules.left == round(cost * FPS)


def test_a_trick_that_a_quarry_never_falls_for_is_passed_on():
    sim = _hunt()
    e = sim.enemy
    for droids, trick in ((1, 'stealth'), (HUNT_QUARRY_EVERY - 1, 'rage')):
        e.ability_cycle_index, sim.rules.droids = 0, droids
        sim.rules._bring(sim, e.world_x + 300)
        assert hunt.next_trick(e) == trick


def test_a_miss_is_called_as_soon_as_you_have_passed_what_you_missed():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 10, dash_ready=False)
    for f in range(DASH_DURATION + 4):
        _clear(sim)
        p.y, p.vy = e.y - HUNT_DASH_CLIMB_PX - 40, 0.0
        nearest = p.world_x
        if any(ev[:2] == (hunt.MISS, 'high') for ev in _step(sim, *([DASH] if f < 2 else []))):
            break
    else:
        pytest.fail("it was not called")
    x, y = sim.rules.missed_at
    assert abs(x - nearest) < 120 and e.y - y >= HUNT_DASH_CLIMB_PX
    assert not [ev for _ in range(40) for ev in _step(sim) if ev[0] == hunt.MISS]       # and it is said once


def test_a_cue_stays_up_to_be_read_unless_it_has_gone_wrong(monkeypatch):
    H = _shell('idle', 3)
    e, p = H.sim.enemy, H.sim.seats[1].player
    said, wrong = [], [False]
    monkeypatch.setattr(hunt, 'cue', lambda *a: said[-1])
    monkeypatch.setattr(hunt, 'cue_wrong', lambda *a: wrong[0])

    def up(move, ticks=1):
        for _ in range(ticks):
            said.append(move)
            H._tick += 1
            H.draw()
        return H._cue[1] if H._cue[0] == H._tick else None
    H._tick = 1000
    e.stunned = 0
    assert up('shoot') == 'shoot' and up('dash', 5) == 'shoot' and up(None, 5) == 'shoot'
    assert up('dash', 30) == 'dash'
    wrong[0] = True
    assert up(None) is None


def _tailed(jumps):
    """What is said, and whether you are staggered, hanging on a droid's tail until it shoots."""
    sim = _hunt(droids=1)
    _settle(sim)
    e, p = _put(sim, 110)
    said, held, seen = [], 0, False
    for _ in range(HUNT_TAIL_FRAMES + HUNT_AIM_FRAMES + 40):
        _clear(sim)
        cue = hunt.cue(e, p)
        seen = seen or bool(hunt.aiming(p))
        p.dash_cooldown = 0
        e.attack_cooldown = 9
        said += [ev[1] for ev in _step(sim, *([pygame.K_SPACE] if jumps and 0 < hunt.aiming(p) < 14 else []), droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
        held += e.stunned > 0
    return said, held, seen


def test_a_droid_takes_aim_before_it_shoots_you_off_its_tail_and_a_jump_goes_over_it():
    said, held, seen = _tailed(jumps=False)
    assert said == ['shot'] and held and seen
    said, held, seen = _tailed(jumps=True)
    assert not said and not held and seen


def test_a_shot_draws_each_droids_dash_out_once():
    sim = _hunt(droids=1)
    _settle(sim)
    told = []
    for _ in range(2):
        e, p = _put(sim, 200)
        p.can_shoot, p._since_ready = False, PERFECT_READY_FRAMES + HUNT_LATE_FRAMES
        hunt.refill(e)
        e.stunned = e.getup = 0
        for f in range(70):
            _clear(sim)
            e.attack_cooldown = 9
            told += [ev[1] for ev in _step(sim, *([SHOOT] if f < 2 else []), droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
    assert told == ['baited', 'wise'] and hunt.dash_lit(p)
    sim.rules._bring(sim, p.world_x + 300)
    assert not hunt.shot_wise(sim.seats[1].player)          # the next one has it to learn


def test_nothing_holds_you_without_a_word():
    """Whole hunts: each stagger that begins has something said of it, but the walls a droid breaks never trip you."""
    silent = 0
    for seed in range(3):
        sim, you = _hunt(seed=seed), Hunter('marks', seed)
        for _ in range(40 * FPS):
            before, owed = sim.enemy.stunned, sim.rules._owed
            _step_with(sim, you)
            if sim.enemy.stunned > before + 1 and not owed and not sim.rules.events:
                silent += 1
    assert silent == 0


def test_the_wall_keeps_every_droid_ever_taken():
    stats = {}
    first, last = hunt.WALL[0], hunt.WALL[-1]
    assert set(hunt.taken(stats).values()) == {0} and last not in {d['skin'] for d in HUNT_DROIDS}
    assert hunt.record_taken(stats, [first, first, last]) == {first, last}
    assert hunt.record_taken(stats, [first]) == set() and hunt.taken(stats)[first] == 3
    sim = _hunt()
    _settle(sim)
    skin = sim.seats[1].player.skin_color
    sim.seats[1].player.health = sim.rules.health = 1
    _hit(sim)
    assert sim.rules.took_down == [skin]


def test_a_clean_hit_throws_the_droid_out_ahead_and_never_hides_it():
    H = _shell('idle', 3)
    H._hold = 0
    _settle(H.sim)
    e, p = _put(H.sim, 40, dash_ready=False)
    H.sim.rules.fresh, e.stunned = 0, 0
    H.seat_keys = lambda people_only=False: [bots.Held({DASH}), NO_KEYS]
    for _ in range(40):
        _clear(H.sim)
        H.update(1 / 60)
        if H._hold:
            break
    was, kept = p.world_x - e.world_x, []
    H.seat_keys = lambda people_only=False: [NO_KEYS, NO_KEYS]
    for _ in range(hunt_game.HOLD_HIT + 3 + 20):
        H.draw()
        x, y = int(p.world_x - H.camera.get_x()), int(p.y - p.height / 2)
        drawn = game.screen.subsurface((x - 30, y - 40, 60, 70)).copy()
        p.draw, real = lambda *a, **k: None, p.draw         # the same frame without it
        H.draw()
        del p.draw
        kept.append(pygame.image.tobytes(drawn, 'RGB') != pygame.image.tobytes(game.screen.subsurface((x - 30, y - 40, 60, 70)), 'RGB'))
        _clear(H.sim)
        H.update(1 / 60)
    assert all(kept) and p.world_x - e.world_x > was + 60


def test_a_droid_left_hanging_among_walls_climbs_out_and_runs_on():
    sim = _hunt(droids=1)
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


def test_the_marks_never_say_now_for_a_droid_in_the_air():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100, dash_ready=False)
    assert hunt.opening(e, p) == 'now'
    p.on_ground = False                                     # where you would meet it is anyone's guess
    for up in (HUNT_DASH_REACH_Y - 4, HUNT_DASH_REACH_Y + 4):
        p.y = e.y - up
        assert hunt.opening(e, p) == 'soon'


def test_under_the_street_now_is_said_only_if_its_dash_will_still_be_spent():
    def said(left):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 0, dash_ready=False)
        e._begin_ability('phase_shift')
        e.rise, e.vx, p.dash_cooldown, p._since_ready = None, p.vx, 0, PERFECT_READY_FRAMES - left
        return hunt.opening(e, p)
    assert said(HUNT_RISE_FRAMES + HUNT_LATE_FRAMES + 2) == 'now' and said(HUNT_RISE_FRAMES - 10) == 'soon'


def test_the_cue_names_the_move_that_answers_what_is_lit():
    def cue(gap=140, ready=True, habit='', shot=True, trick=None, up=0):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, gap, dash_ready=ready)
        hunt.refill(e)
        p.habit = habit
        p.y -= up
        if not shot:
            e.fireball_cooldown = 60
        while trick and hunt.next_trick(e) != trick:
            e.ability_cycle_index += 1
        return hunt.cue(e, p)
    assert cue() == 'shoot' and cue(ready=False) == 'dash'
    assert cue(ready=False, up=HUNT_DASH_CLIMB_PX + 20) == 'shoot'
    assert cue(habit='cool', trick='rage') == 'trick' and cue(shot=False, trick='stealth') == 'trick'
    assert cue(gap=HUNT_SOON_PX + 50) is None


def test_a_hard_hunts_droids_take_a_pip_more_than_the_same_ones_on_normal():
    ahead = HUNT_FIRST_DROID['hard'] - HUNT_FIRST_DROID['normal']
    for n in range(8):
        assert hunt.droid(n, 'hard')['pips'] == hunt.droid(n + ahead, 'normal')['pips'] + HUNT_HARD_PIPS
    assert _hunt('hard').seats[1].player.health == hunt.droid(0, 'hard')['pips']


def test_the_habits_come_round_and_every_third_droid_is_a_quarry():
    for seed in range(20):
        dealt = [hunt.habit(n, 'hard', seed) for n in range(12)]
        first = dealt.index(next(h for h in dealt if h))
        assert {h.split('+')[0] for h in dealt[first:first + len(HUNT_HABITS)]} == set(HUNT_HABITS)
        two = HUNT_TWO_HABITS_FROM['hard'] - HUNT_FIRST_DROID['hard']       # and from there on, two at once
        assert [len(set(h.split('+'))) for h in dealt[first:]] == [1 + (n >= two) for n in range(first, 12)]
        assert all(a != b for a, b in zip(dealt[first:], dealt[first + 1:]))
    sim = _hunt()
    n = HUNT_QUARRY_EVERY - 1
    assert [hunt.quarry(k) for k in range(2 * HUNT_QUARRY_EVERY)] == ([False] * n + [True]) * 2
    sim.rules.droids = n
    sim.rules._bring(sim, sim.enemy.world_x + 300)
    assert sim.seats[1].player.health == hunt.droid(n, 'normal')['pips']
    _settle(sim, 70)
    sim.seats[1].player.health = sim.rules.health = 1
    assert next(ev for ev in _hit(sim) if ev[0] == hunt.TAKEDOWN)[4] == 2 * hunt.takedown_s(n + 1)


def test_a_shot_that_goes_past_it_is_said():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 150, dash_ready=False)
    told = []
    for f in range(90):
        _clear(sim)
        p.invincible = 9                            # blinking: it goes through
        told += [ev[1] for ev in _step(sim, *([SHOOT] if f < 2 else [])) if ev[0] == hunt.MISS]
    assert told == ['wide']


def test_a_dash_that_ends_in_a_hit_is_never_first_charged_as_a_miss():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 130, dash_ready=False)
    told = []
    for f in range(DASH_DURATION + HUNT_VERDICT_FRAMES + 20):
        _clear(sim)
        after = f - DASH_DURATION
        if after < 6:
            p.y, p.vy, p.on_ground = e.y - HUNT_DASH_REACH_Y - 60, 0.0, False       # over your dash...
        elif not any(t[0] == hunt.HIT for t in told):
            _put(sim, 20, dash_ready=False)                                         # ...and down onto you
            e.attack_cooldown = e.stunned = 0
        told += [ev[:2] for ev in _step(sim, *([DASH] if f < 2 else []))]
    assert [t[0] for t in told] == [hunt.HIT]


def test_a_jumpy_droid_spends_its_dash_on_you_coming_near():
    def dashed(habit, gap):
        sim = _hunt(droids=1, habit=habit)
        _settle(sim)
        for _ in range(10):
            e, p = _put(sim, gap)
            _clear(sim)
            _step(sim, droid=sim.rules.keys(sim))
            if p.dash_timer:
                return True
        return False
    assert dashed('jumpy', HUNT_JUMPY_PX - 20)
    assert not dashed('jumpy', HUNT_JUMPY_PX + 20) and not dashed(None, HUNT_JUMPY_PX - 20)


def test_a_power_up_you_reach_first_is_yours_and_brings_every_move_back():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 400)
    e.pounce_cooldown = e.fireball_cooldown = e.ability_cooldown = 200
    power = game.PowerUp(e.world_x + 5, e.y - 30, 'shield')
    sim.world.powerups = [power]
    told = [ev[0] for ev in _step(sim)]
    assert hunt.TOOK in told and power.collected and p.shield_timer <= 0
    assert all(v >= 1 for v in hunt.charges(e).values())


def test_a_takedown_says_all_the_time_it_gave():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100, dash_ready=False)
    p.health = sim.rules.health = 1
    left = sim.rules.left
    for f in range(1, 60):
        _clear(sim)
        said = [ev[4] for ev in _step(sim, *([DASH] if f < 3 else [])) if ev[0] == hunt.TAKEDOWN]
        if said:
            assert said[0] == (sim.rules.left - left + f) / FPS > hunt.takedown_s(1)
            return
    raise AssertionError("it never landed")


def test_a_droid_keeps_its_dash_from_a_rage_winding_up_and_dodging_you_in_one_costs_you_nothing():
    sim = _hunt(droids=1)
    _settle(sim)
    e, p = _put(sim, 150)
    p.charges = 0
    e.ability_cycle_index = e.ABILITY_CYCLE.index('rage')
    for f in range(60):
        _clear(sim)
        e.attack_cooldown = 9
        _step(sim, *([TRICK] if f < 2 else []), droid=sim.rules.keys(sim))
    assert e.current_ability == 'rage' and hunt.dash_lit(p) and sim.rules.baited == 0
    _put(sim, 150)
    told = []
    for f in range(40):
        _clear(sim)
        told += [ev[1] for ev in _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim)) if ev[0] == hunt.MISS]
        assert e.stunned == 0
        if told:
            break
    assert told == ['raged'] and sim.rules.dodged == 0 and not hunt.dash_lit(p) and hunt.dash_ready(e)
    assert e.rage_active and HUNT_CLOCK_S * FPS - sim.rules.frames == sim.rules.left


def test_a_rage_hit_takes_more_than_a_plain_one():
    def pips(rage):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 100)
        p.health = p.max_health = sim.rules.health = 9
        if rage:
            e._begin_ability('rage')
        _hit(sim)
        assert sim.rules.took == 9 - p.health               # what the screen says it took
        return 9 - p.health
    assert (pips(False), pips(True)) == (1, HUNT_RAGE_PIPS)


def test_a_shot_that_lands_keeps_a_spent_dash_down_and_pays_as_a_bait():
    def shot(spent):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 120, dash_ready=not spent)
        if spent:
            p.dash_cooldown = 30                            # nearly back
        p.health = p.max_health = sim.rules.health = 9
        p.take_hit(1, 'phantom_shot')
        _step(sim)
        return sim.rules, p
    rules, p = shot(True)
    assert rules.kept and rules.held == 1 and p.dash_cooldown > p.dash_cooldown_max - 5
    assert rules._bait > 0 and rules._drew == HUNT_BAIT_PIPS
    rules, p = shot(False)
    assert not rules.kept and hunt.dash_lit(p) and rules._bait == 0


def test_what_is_said_of_a_hit_is_what_it_took_and_gave():
    H = hunt_game.build_hunt(game)()
    rules = H.sim.rules
    for clean, paid, took, given, chain, late, kept in ((True, False, 2, 3, 1, False, False), (True, True, 4, 2, 2, False, False),
                                                        (True, False, 3, 0, 3, False, False), (False, False, 1, 0, 0, True, False),
                                                        (False, False, 1, 0, 0, False, True), (False, False, 2, 0, 0, True, False)):
        rules.paid, rules.took, rules.given, rules.chain, rules.late, rules.kept = paid, took, given, chain, late, kept
        said = H.hit_words(clean)
        assert f"{took} PIP" in said and (f"+{given} S" in said) == (clean and given > 0), said
        assert text_surface(said, 28, (255, 255, 255)).get_width() < game.WIDTH - 40, said


def test_every_droid_to_come_is_told_of_in_one_line_and_a_habit_once():
    H = hunt_game.build_hunt(game)()
    for level in ('easy', 'normal', 'hard'):
        for seed in range(8):
            H._met, said = set(), []
            for n in range(14):
                H.sim.rules = rules = hunt.HuntRules(level, seed)
                rules.droids = n
                said.append(H._told())
                assert said[-1] and '\n' not in said[-1]
                assert text_surface(f"NEXT: {said[-1]}", 28, (255, 255, 255)).get_width() < game.WIDTH - 40, said[-1]
            told = [s for s in said if s in hunt_game.HABITS.values()]
            assert len(told) == len(set(told))


def test_a_droid_shot_down_does_not_jump_again_at_once():
    sim = _hunt()
    _settle(sim)
    p, bot = sim.seats[1].player, sim.rules.bot
    bot.downed = HUNT_DOWN_FRAMES
    jumps = []
    for f in range(HUNT_DOWN_FRAMES + 30):
        bot._fingers.tap(bots.JUMP, 3)
        jumps.append(bool(bot(sim, sim.seats[1])[bots.JUMP]))
    assert not any(jumps[:HUNT_DOWN_FRAMES]) and any(jumps[HUNT_DOWN_FRAMES:])


def test_a_droid_that_dashes_as_you_come_up_is_not_seized():
    def seized(dashing):
        sim = _hunt()
        _settle(sim)
        e, p = _put(sim, 0)
        e._begin_ability('phase_shift')
        e.ability_timer, e.erupt_x, e.attack_cooldown, e.stunned = game.PHASE_ERUPT_FRAMES, p.world_x, 0, 0
        p.dash_timer, p.invincible = 5 * dashing, 0
        e.check_contact(p, sim.sound, sim.particles, sim.camera)
        return e.seized
    assert seized(False) and not seized(True)


def test_a_takedown_gives_less_each_time_so_a_hunt_ends():
    given = [hunt.takedown_s(n) for n in range(1, 30)]
    assert given == sorted(given, reverse=True) and given[-1] < given[0]


def test_the_hints_come_back_for_each_habit_not_met_until_that_droid_is_hit():
    sim = _hunt(droids=HUNT_MARKED_DROIDS + 1)
    r = sim.rules
    assert r.new_habit and r.marked                         # none met: it is told
    r.struck = True
    assert not r.marked
    r.struck, r.met = False, set(HUNT_HABITS)
    assert not r.marked


def test_the_same_mistake_on_the_same_droid_costs_more_and_a_new_droid_forgives_it():
    sim = _hunt()
    r, e = sim.rules, sim.enemy
    def cost(why):
        left = r.left
        r._missed(why, e)
        return (left - r.left) / FPS
    assert [cost('dodged'), cost('high'), cost('dodged')] == [HUNT_DODGED_S, HUNT_WHIFF_S, HUNT_AGAIN * HUNT_DODGED_S] and r.again
    _settle(sim)
    sim.seats[1].player.health = r.health = 1
    assert hunt.TAKEDOWN in [ev[0] for ev in _hit(sim)]
    assert cost('dodged') == HUNT_DODGED_S and not r.again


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


def test_a_droid_that_falls_in_a_pit_drops_back_in():
    sim = _hunt()
    _settle(sim)
    p = sim.seats[1].player
    p.health, p.last_hurt_by, sim.rules.health = 0, 'pit', 2
    sim.rules.after(sim, {seat: sim._events() for seat in sim.seats})
    assert p.health == 1 and p.y < game.GROUND_Y - 100 and not p.on_ground


def test_the_marks_round_the_droid_are_only_for_the_first_few():
    for level, first in (('normal', HUNT_MARKED_DROIDS), ('easy', HUNT_EASY_MARKED_DROIDS)):
        for n in range(first + 2):
            rules = _hunt(level, droids=n).rules
            rules.met = set(HUNT_HABITS)
            assert (rules.marked, rules.kind['unmarked']) == (n < first, n == first)        # and it is said as they go


def test_a_clean_dash_soon_after_drawing_its_dash_out_takes_a_pip_more():
    def pips(after, drew=HUNT_BAIT_PIPS):
        sim = _hunt()
        _settle(sim)
        rules = sim.rules
        e, p = _put(sim, 100, dash_ready=False)
        p.health = p.max_health = rules.health = 9
        rules._bait, rules._drew = HUNT_BAIT_FRAMES - after, drew
        for f in range(60):
            _clear(sim)
            if any(ev[0] == hunt.HIT for ev in _step(sim, *([DASH] if f < 2 else []))):
                return 9 - p.health
    assert pips(0) == HUNT_CLEAN_PIPS + HUNT_BAIT_PIPS and pips(HUNT_BAIT_FRAMES) == HUNT_CLEAN_PIPS


def test_the_clock_never_holds_more_than_its_most_and_says_what_it_took():
    rules = _hunt().rules
    rules.left = round((HUNT_CLOCK_MAX_S - 3) * FPS)
    assert rules._give(8) == 3 and rules.left == HUNT_CLOCK_MAX_S * FPS and rules._give(8) == 0


def test_a_clean_hit_leaves_you_your_ground_and_throws_the_droid_on():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 100, dash_ready=False)
    p.health = p.max_health = sim.rules.health = 9
    for f in range(60):
        _clear(sim)
        if any(ev[0] == hunt.HIT for ev in _step(sim, *([DASH] if f < 2 else []))):
            break
    at, gap = e.world_x, p.world_x - e.world_x
    assert e.stunned == 0 and e.knockback == 0
    for _ in range(HUNT_THROW_FRAMES):
        _clear(sim)
        _step(sim)
        assert e.world_x >= at
    assert p.world_x - e.world_x > gap + 15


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


def test_the_clock_out_with_a_droid_you_have_hurt_is_one_last_chance():
    def run(struck, end):
        sim = _hunt()
        _settle(sim)
        rules = sim.rules
        if struck:
            _hit(sim)
        rules.left = 1
        _clear(sim)
        _step(sim)
        if rules.over:
            return 'over', rules.droids
        assert rules.clock == round(HUNT_LAST_S * FPS)
        if end == 'takedown':
            sim.seats[1].player.health = rules.health = 1
            _hit(sim)
        elif end == 'miss':
            rules._missed('dodged', sim.enemy)
            _step(sim)
        else:
            for _ in range(round(HUNT_LAST_S * FPS)):
                assert not rules.over
                _clear(sim)
                _put(sim, 300)
                _step(sim)
        return bool(rules.over), rules.droids
    assert run(False, None) == ('over', 0)
    assert run(True, 'takedown') == (True, 1)
    assert run(True, 'miss') == run(True, 'wait') == (True, 0)


def test_a_hunt_with_no_hits_is_over_when_the_clock_is():
    sim = _hunt('hard')
    n = 0
    while not sim.rules.over:
        sim.rules.health = sim.seats[1].player.health = 3
        sim.seats[1].player.invincible = 9
        _step(sim)
        n += 1
        assert n <= HUNT_CLOCK_S * FPS
    assert n == HUNT_CLOCK_S * FPS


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


# ---- how good it was ---------------------------------------------------------------------------------------

def test_the_rank_shown_next_is_the_rank_those_droids_earn():
    for n in range(12):
        up = hunt.next_rank(n)
        if up is not None:
            assert hunt.rank(up[1]) == up[0] != hunt.rank(up[1] - 1)


def test_each_level_keeps_its_own_best_by_droids_then_hits():
    stats = {}
    assert not hunt.record_best(stats, 'easy', 0, 0) and hunt.best(stats, 'easy') is None
    assert hunt.record_best(stats, 'easy', 2, 7)
    assert not hunt.record_best(stats, 'easy', 1, 30)
    assert hunt.record_best(stats, 'easy', 2, 8)
    assert hunt.best(stats, 'easy') == (2, 8) and hunt.best(stats, 'hard') is None


@pytest.mark.slow
def test_reading_the_droid_pays_over_pressing_everything():
    from tools.hunt_curve import play
    mean = lambda who: sum(play(('normal', who, s))['droids'] for s in range(1, 7)) / 6     # noqa: E731
    assert mean('hunter') >= 1.4 * mean('mash')


# ---- its screens -----------------------------------------------------------------------------------------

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
    f = 0
    while H.vs != hunt_game.MATCH_OVER:
        if H.sim.rules.droids >= 1:
            H.sim.rules.left = min(H.sim.rules.left, 30)
        H.update(1 / 60)
        if f % 3 == 0:
            H.draw()
        f += 1
        assert f < 200 * FPS
    H.draw()
    rules = H.sim.rules
    assert rules.droids and H.new_best
    assert hunt.best(game.Game().stats, H.level) == (rules.droids, rules.hits)      # in the save, for the PLAY page


def test_a_new_district_brings_its_own_music_as_the_chases_does(monkeypatch):
    H, played = _shell(), []
    monkeypatch.setattr(H.sound, 'play_music', lambda name, **k: played.append(name))
    second = districts.DISTRICTS[1]
    H.sim.seats[1].player.world_x = second_x = districts.DISTRICT_CHUNKS * game.CHUNK_WIDTH + 50.0
    H.sim.enemy.world_x = second_x - 300
    for _ in range(3):
        H.update(1 / 60)
    assert played == [second.music]


def test_no_pad_control_does_two_things_in_a_hunt_and_every_move_has_one():
    H = _shell()
    controls = [c for cs in H.pad_controls().values() for c in cs]
    assert len(controls) == len(set(controls))
    assert all(H.pad_controls()[action] for _, _, action, _, _ in hunt_game.MOVES)


def test_the_keys_the_shell_sends_are_the_ones_the_phantom_reads():
    H = hunt_game.build_hunt(game)()
    for action, want in (('jump', 'jump'), ('dash', 'dash'), ('shoot', 'shoot'), ('super', 'trick'), ('holdback', 'back')):
        pad = hunt.HuntPad.read(bots.Held({H.SIM_KEY[action]}))
        assert getattr(pad, want), action
    assert SHOOT == H.SIM_KEY['shoot']


def test_what_each_move_does_fits_the_opening_page():
    for _, _, _, _, does in hunt_game.MOVES:
        assert text_surface(does, 24, (255, 255, 255)).get_width() <= hunt_game.INTRO_W - 250 - 20, does


def test_no_move_is_lit_on_your_way_up_out_of_a_phase_shift():
    H = _shell('hunter', 3)
    while H.vs != hunt_game.PLAYING:
        H.update(1 / 60)
    e, tile = H.sim.enemy, H.move_tiles()['dash']
    hunt.refill(e)
    e.stunned = 0
    def lit():
        H.draw()
        return game.screen.get_at((tile.right - 12, tile.centery))[0] > 150
    assert lit()
    e.phase_shift_active, e.current_ability = True, 'phase_shift'       # bursting up: above the street, not yet yours
    assert not lit()


def test_every_move_fits_on_its_tile_and_the_tiles_on_the_screen():
    H = _shell()
    tiles = list(H.move_tiles().values())
    assert tiles[0].left >= 0 and tiles[-1].right <= game.WIDTH and tiles[-1].bottom <= game.HEIGHT
    assert all(a.right < b.left for a, b in zip(tiles, tiles[1:]))
    widest = max(hunt_game.text_surface(word, 28, hunt_game.WHITE).get_width() for word, _ in hunt_game.TRICKS.values())
    assert widest < H.TILE_W - 60


# ---- it jumps what it must, and no more -----------------------------------------------------------

def _ran(sim, frames, *street, habit=None, tap=None):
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
    sim = _hunt(droids=1)
    _settle(sim)
    p = sim.seats[1].player
    street = p.y
    ys = _ran(sim, 130, game.Obstacle(p.world_x + 350, street, 'hazard'))
    assert p.health == p.max_health and 45 < street - min(y for y, _ in ys) < 110
    rose = sum(was[1] and not now[1] for was, now in zip(ys, ys[1:]))
    assert rose == 1


def test_a_hopper_rests_between_its_hops():
    sim = _hunt(habit='hopper')
    _settle(sim)
    stood, rests = 0, []
    for _, ground in _ran(sim, 360):
        if not ground and stood:
            rests.append(stood)
        stood = stood + 1 if ground else 0
    assert len(rests) >= 3 and [min(HUNT_HOP_RESTS, key=lambda r: abs(r - n)) for n in rests[-3:]].count(max(HUNT_HOP_RESTS)) == 1


def test_a_droid_with_no_dash_jumps_the_shot_it_sees_and_not_one_it_does_not():
    def told(still=False, plays='normal'):
        sim = _hunt(droids=1)
        _settle(sim)
        sim.rules.bot = hunt.HuntBot(plays, 5)
        e, p = _put(sim, 220, dash_ready=False)
        p.can_shoot, p.dash_cooldown = False, 60
        out = []
        for f in range(70):
            _clear(sim)
            keys = sim.rules.keys(sim) if not still else NO_KEYS
            out += [ev[1] for ev in _step(sim, *([SHOOT] if f < 2 else []), droid=keys) if ev[0] in (hunt.HIT, hunt.MISS)]
        assert p.dash_cooldown > 60                         # hit by it or busy jumping it, its dash starts over
        return out
    assert told() == ['held']
    assert told(still=True) == ['phantom_shot'] and told(plays='easy') == ['phantom_shot']


def test_now_is_said_only_when_a_dash_would_get_there():
    H = _shell('hunter', 3)
    while H.vs != hunt_game.PLAYING:
        H.update(1 / 60)
    _settle(H.sim)
    e, p = _put(H.sim, 100, dash_ready=False)
    e.pounce_cooldown = e.stunned = 0
    street = p.y
    assert H._now()
    p.y = street - HUNT_DASH_CLIMB_PX - 10
    assert not H._now()
    p.y = street
    e._begin_ability('phase_shift')
    assert e.buried and not H._now()                                     # you are under the street


# ---- the controls: the droid's own, and yours alone ---------------------------------------------------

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
                                       (SHOOT, lambda e: e.fireballs), (TRICK, lambda e: e.current_ability)))
def test_every_move_answers_the_press(key, acts):
    sim = _hunt()
    _settle(sim)
    e, _ = _put(sim, 300, dash_ready=False)
    hunt.refill(e)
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


@pytest.mark.parametrize('level', DIFFICULTIES)
def test_a_droid_with_its_dash_dodges_yours_unless_you_are_right_behind_it(level):
    def met(gap):
        sim = _hunt(level, droids=2)
        _settle(sim)
        _, p = _put(sim, gap)
        p._since_ready, p.can_shoot, hits = 999, False, sim.rules.hits
        for f in range(40):
            _clear(sim)
            _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim))
        return sim.rules.hits - hits, sim.rules.dodged
    assert met(60) == (1, 0)
    assert all(met(gap) == (0, 1) for gap in (95, 125, 155))


# ---- the street is yours too ---------------------------------------------------------------------------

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


def test_a_coin_is_yours_and_brings_every_move_back_sooner():
    sim = _hunt()
    _settle(sim)
    e, p = _put(sim, 300, dash_ready=False)
    e.pounce_cooldown = e.fireball_cooldown = 100
    e.ability_cycle_timer, took = 0, p.coins_collected
    near_it, near_you = (game.Coin(b.world_x + b.vx, b.y - b.height / 2) for b in (p, e))
    sim.world.coins = [near_it, near_you]
    events = _step(sim)
    assert near_you.collected and not near_it.collected and p.coins_collected == took
    assert [ev[0] for ev in events] == [hunt.COIN] and sim.rules.coins == 1
    assert e.pounce_cooldown <= 100 - HUNT_COIN_FRAMES and e.fireball_cooldown <= 100 - HUNT_COIN_FRAMES
    assert e.ability_cycle_timer >= HUNT_COIN_FRAMES


def test_what_a_miss_was_is_said_in_words_a_few_times_and_then_only_its_price():
    H = _shell('idle', 3)
    said = []
    for _ in range(HUNT_SAID_TIMES + 1):
        H._pops = []
        H._news([(hunt.MISS, 'dodged', 500, 600)])
        said.append(H._pops[0][3])
    assert said[:-1] == [hunt_game.WHY['dodged'][0]] * HUNT_SAID_TIMES and said[-1] == f"-{hunt.COSTS['dodged']:g} S"
    for _ in range(HUNT_SAID_TIMES + 1):
        H._news([(hunt.MISS, 'baited', 500, 600)])
    assert H._pops == []                                    # nothing lost or won: its outline has gone, and that is seen


def test_the_cue_never_covers_you():
    plate = pygame.Rect(400, 300, 260, 34)
    for y in range(60, 620, 20):
        for x in range(320, 700, 20):
            you = pygame.Rect(x, y, 80, 90)
            put = plate.move(0, hunt_game.clear_of(you, plate) - plate.top)
            assert not you.colliderect(put) and put.top >= 84
