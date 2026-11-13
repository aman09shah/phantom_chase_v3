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


def test_a_harder_runner_bot_lasts_longer():
    lasted = {level: sorted(_alone(level, seed).frame for seed in range(3))[1] for level in bots.LEVELS}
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


@pytest.mark.parametrize('role', ['runner', 'phantom'])
def test_make_gives_a_bot_for_either_role(role):
    bot = bots.make(role, 'easy', 0)
    assert bot.role == role and bot.level == 'easy'
