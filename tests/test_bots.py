"""Bots (phantom_chase/bots.py): runners and Phantoms played by the game, at three levels."""

import pytest

from phantom.headless import game
from phantom.runner import make_sim
from phantom_chase import bots, versus
from phantom_chase.tuning import STARTER_LOADOUT, maxed_loadout

Seat = game.Seat


def _alone(level, seed, kit=None, limit=120 * 60):
    sim = make_sim(dict(kit or STARTER_LOADOUT)).reset(seed=200 + seed)
    bot = bots.RunnerBot(level, seed)
    for _ in range(limit):
        if sim.step(1 / 60, bot(sim, sim.seats[0]))['died']:
            break
    return sim


@pytest.mark.slow
def test_a_harder_runner_bot_lasts_longer():
    """Over four minutes: with no pip back for a district, a normal and a hard bot both outlast
    two minutes, and a two-minute window could not tell them apart."""
    lasted = {level: sorted(_alone(level, seed, limit=240 * 60).frame for seed in range(3))[1] for level in bots.LEVELS}
    assert lasted['easy'] < lasted['normal'] < lasted['hard'], lasted


def test_a_runner_bot_uses_the_reversal_and_the_trap():
    sim = make_sim(maxed_loadout()).reset(seed=101)
    sim.god = True
    bot = bots.RunnerBot('hard', 1)
    for _ in range(90 * 60):
        sim.step(1 / 60, bot(sim, sim.seats[0]))
    assert sim.reversals > 0 and sim.banishes + sim.strikes > 0 and sim.traps_thrown > 0


def _room(phantom_level, runner_level, seed, frames=75 * 60):
    seats = [Seat(Seat.PHANTOM), Seat(Seat.RUNNER, maxed_loadout()), Seat(Seat.RUNNER, maxed_loadout())]
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=seed, seats=seats)
    pb = bots.PhantomBot(phantom_level, seed)
    rb = [bots.RunnerBot(runner_level, seed * 10 + k) for k in range(2)]
    seen = {'pounce': 0, 'casts': set(), 'trail': []}
    for _ in range(frames):
        if sim.rules.over:
            break
        bodies = sim.pilot_bodies()
        keys = [pb(sim, sim.seats[0], bodies[0] if bodies else sim.enemy)]
        keys += [rb[k](sim, sim.seats[k + 1]) for k in range(2)]
        sim.step(1 / 60, keys)
        e = sim.enemy
        seen['pounce'] += e.pouncing == game.VERSUS_POUNCE_FRAMES - 1
        seen['casts'] |= {ev[1] for ev in sim.haunt_events if ev[0] == 'cast'}
        seen['trail'].append((round(e.world_x, 3), tuple(round(s.player.world_x, 3) for s in sim.seats[1:])))
    return sim, seen


def test_a_phantom_bot_pounces_and_casts_all_three_from_its_eye():
    seen = {'pounce': 0, 'casts': set()}
    for seed in range(3):
        _, one = _room('hard', 'hard', 30 + seed)
        seen['pounce'] += one['pounce']
        seen['casts'] |= one['casts']
    assert seen['pounce'] > 0 and seen['casts'] == {'wall', 'strike', 'blink'}, seen


def test_a_room_of_bots_plays_out_the_same_every_time():
    assert _room('normal', 'normal', 9, 20 * 60)[1]['trail'] == _room('normal', 'normal', 9, 20 * 60)[1]['trail']


def test_a_bot_starts_afresh_on_a_new_round():
    sim = make_sim(dict(STARTER_LOADOUT)).reset(seed=5)
    bot = bots.RunnerBot('normal', 3)
    first = [bot(sim, sim.seats[0])[game.pygame.K_SPACE] for _ in range(1)]
    for _ in range(300):
        sim.step(1 / 60, bot(sim, sim.seats[0]))
    sim.reset(seed=5)
    again = bots.RunnerBot('normal', 3)
    assert bot(sim, sim.seats[0])[game.pygame.K_SPACE] == again(sim, sim.seats[0])[game.pygame.K_SPACE] == first[0]
    assert len(bot._seen) == 1                                  # its memory of the last round is gone


def test_a_hunted_phantom_bot_flees_without_hopping_the_whole_way():
    """In a runner's Reversal it jumped every time its hunter came within 170 px, so for the six
    seconds of it the bot's Phantom bounced up and down the street (Aman: "very messy")."""
    seats = [Seat(Seat.PHANTOM), Seat(Seat.RUNNER, maxed_loadout())]
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=8, seats=seats)
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.god = True
    runner = sim.seats[1]
    sim.seat = runner
    sim._feed_combo(game.SUPER_CHARGE, sim._events())
    bot = bots.PhantomBot('hard', 1)
    none = bots.Held()
    sim.step(1 / 60, [bot(sim, sim.seats[0], sim.enemy), bots.Held({game.SUPER_KEY})])
    e, p = sim.enemy, runner.player
    assert e.fleeing > 0
    hops, grounded = 0, e.on_ground
    for _ in range(150):
        p.world_x = e.world_x - 120                         # its hunter, close behind it all the while
        sim.step(1 / 60, [bot(sim, sim.seats[0], e), none])
        hops += grounded and not e.on_ground and e.vy < 0
        grounded = e.on_ground
    assert hops <= 2, hops


# ---- playing it as a player would (Aman, 13 November: "improve bot behavior in pvp") ----------------
# Measured over rounds of bots, before: the bot Phantom spent a quarter of every round held at the
# screen's edge, out of the chase; it jumped at runners on ledges anywhere ahead, 40 times a round;
# it cast whatever it could afford at random, and wherever its Eye happened to be when the spot it
# wanted was off the screen.  Runner bots stood against a step they were pressed on with both jumps
# unused, wore themselves out on tired dashes, dodged every strike they saw, and never smashed a
# bulkhead.  Each test here is one of those, put right.

def _bare_room(seed=8, level='normal'):
    seats = [Seat(Seat.PHANTOM), Seat(Seat.RUNNER, maxed_loadout())]
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=seed, seats=seats)
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.god = True
    return sim, sim.seats[1], sim.seats[1].player, sim.enemy


def test_a_wall_the_runner_is_pressed_against_is_one_it_sees():
    sim, seat, p, e = _bare_room()
    front = p.world_x + p.width / 2
    sim.world.obstacles.append(game.Obstacle(front - 0.5 + 20, game.GROUND_Y, 'barrier', width=40, height=60,
                                             rng=game._NoPhase))
    wall = sim.world.obstacles[-1].get_rect()
    p.world_x += wall.left - (p.world_x + p.width / 2) + 0.5            # flush, as the collision leaves it
    assert bots.wall_ahead(p, sim.world.platforms, sim.world.obstacles) == 0


def test_a_runner_bot_waits_for_its_dash_to_be_fresh():
    sim, seat, p, e = _bare_room()
    bot = bots.RunnerBot('hard', 2)
    tired = dashes = 0
    for _ in range(900):
        e.world_x = p.world_x - 150                             # close behind, all the while
        keys = bot(sim, seat)
        before = p.dash_timer
        sim.step(1 / 60, [bots.Held(), keys])
        if p.dash_timer > before:
            dashes += 1
            tired += p.dash_fatigue > 0
    assert dashes >= 3 and tired <= dashes // 4, (dashes, tired)


def test_a_runner_bot_reads_each_strike_once_and_dodges_some_of_them():
    sim, seat, p, e = _bare_room()
    e.world_x = p.world_x + 5000                                # nothing behind to dash from
    bot = bots.RunnerBot('normal', 4)
    dodged = 0
    for k in range(60):
        strike = {'kind': 'strike', 'x': p.world_x + 10.0, 'y': p.y - 30.0 - k, 'frames': 20, 'tell': 42}
        e.haunts = [strike]
        p.dash_cooldown = p.dash_timer = 0
        hit = False
        for frames in range(20, 0, -1):
            strike['frames'] = frames
            hit |= bot(sim, seat)[bots.DASH]
        dodged += hit
        bot._fingers = bots._Fingers()
    assert 0.3 < dodged / 60 < 0.8, dodged


def test_a_runner_bot_smashes_a_bulkhead_in_its_way():
    sim, seat, p, e = _bare_room()
    steps, _ = game.bulkhead(p.world_x + p.width / 2 + 30, 0, ('bulkhead', 1), rng=game._NoPhase)
    sim.world.obstacles.extend(steps)
    bot = bots.RunnerBot('hard', 1)
    assert any(bot(sim, seat)[bots.CALL] for _ in range(10))


def test_a_runner_bot_about_to_be_caught_turns_the_chase_round():
    for seed in range(5):
        sim, seat, p, e = _bare_room(seed)
        seat.super_charge = game.SUPER_CHARGE
        e.world_x = p.world_x - 60
        bot = bots.RunnerBot('hard', seed)
        assert any(bot(sim, seat)[bots.BOMB] for _ in range(3)), seed


def test_a_phantom_bot_left_far_behind_blinks_back_in_first():
    for seed in range(5):
        sim, seat, p, e = _bare_room(seed)
        e.pilot = e.pilot or game.PhantomPad()
        e.world_x, e.dread, e.blink_cooldown = p.world_x - 700, float(game.VERSUS_DREAD_MAX), 0
        bot = bots.PhantomBot('hard', seed)
        first = None
        for _ in range(240):
            e.world_x = p.world_x - 700
            sim.step(1 / 60, [bot(sim, sim.seats[0], e), bots.Held()])
            casts = [ev[1] for ev in sim.haunt_events if ev[0] == 'cast']
            if casts:
                first = casts[0]
                break
        assert first == 'blink', (seed, first)


def test_a_phantom_bot_does_not_jump_at_a_runner_on_a_ledge_far_ahead():
    sim, seat, p, e = _bare_room()
    p.world_x, p.y = e.world_x + 600, game.GROUND_Y - 160.0     # up on a ledge, a long way off
    e.on_ground = True
    bot = bots.PhantomBot('hard', 3)
    assert not any(bot(sim, sim.seats[0], e)[bots.JUMP] for _ in range(120))


def test_a_phantom_bot_waits_for_a_spot_off_the_screen_rather_than_cast_blind():
    sim, seat, p, e = _bare_room()
    p.world_x, p.vx = sim.camera.x + 1200, 7.0                  # near the right edge, going on
    e.world_x, e.on_ground = p.world_x - 150, True
    e.dread = float(game.VERSUS_DREAD_MAX)
    bot = bots.PhantomBot('hard', 3)
    bot._think = 10 ** 6                                        # only the plan given it
    bot._plan = ('strike', game.VERSUS_STRIKE_TELL_FRAMES, 0, bots.STRIKE, 0.0)
    assert not any(bot(sim, sim.seats[0], e)[bots.STRIKE] for _ in range(30))


@pytest.mark.parametrize('role', ['runner', 'phantom'])
def test_make_gives_a_bot_for_either_role(role):
    bot = bots.make(role, 'easy', 0)
    assert bot.role == role and bot.level == 'easy'
