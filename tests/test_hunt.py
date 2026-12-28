"""The HUNT: the chase from the other side (phantom_chase/hunt.py).  You are the Phantom, one droid
runs from you, and how both of them move is the chase's own."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.players.hunters import DASH, SHOOT, TRICK, Hunter
from phantom.runner import make_sim
from phantom_chase import bots, hunt, hunt_game
from phantom_chase.tuning import (DASH_DURATION, DIFFICULTIES, HUNT_CLOCK_S, HUNT_COIL_FRAMES, HUNT_DROIDS, HUNT_HIT_S,
                                  PHANTOM_BASE_SPEED)

Seat = game.Seat
FPS = 60


def _hunt(level='normal', seed=5, droids=0):
    """A hunt at *level*, *droids* already taken down, on an empty flat street."""
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules(level, seed)
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
    rules.droids = droids
    rules.open(sim)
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
        assert type(e) is game.ChaserEnemy and type(p) is game.Player and p.pace == 1.0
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
        for f in range(HUNT_COIL_FRAMES + DASH_DURATION):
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


# ---- the droid is a player ----------------------------------------------------------------------------

def _dash_at_it(level, droids, dash_ready, stealth=False):
    """The share of dashes from right behind it that hit, the droid played by its bot."""
    hits = tries = 0
    for seed in range(12):
        sim = _hunt(level, seed, droids)
        _settle(sim)
        e, p = _put(sim, 120, dash_ready)
        if stealth:
            e._begin_ability('stealth')
        tries += 1
        for f in range(HUNT_COIL_FRAMES + DASH_DURATION + 4):
            _clear(sim)
            hits += any(ev[0] in (hunt.HIT, hunt.TAKEDOWN) for ev in _step(sim, *([DASH] if f < 2 else []), droid=sim.rules.keys(sim)))
    return hits / tries


def test_a_good_droid_dashes_out_of_your_dash_unless_its_own_is_spent_or_it_cannot_see_you():
    last = len(HUNT_DROIDS) - 1
    assert _dash_at_it('normal', last, dash_ready=True) < 0.35
    assert _dash_at_it('normal', last, dash_ready=False) > 0.65
    assert _dash_at_it('normal', last, dash_ready=True, stealth=True) > 0.65


def test_a_droid_spooked_by_you_right_behind_it_is_not_when_you_are_in_stealth():
    def spooked(stealth):
        sim = _hunt(droids=3)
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
    assert spooked(False) and not spooked(True)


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


def test_a_hit_takes_a_pip_throws_you_back_and_gives_a_little_time():
    sim = _hunt()
    _settle(sim)
    p, left = sim.seats[1].player, sim.rules.left
    pips = p.health
    assert [ev[0] for ev in _hit(sim)] == [hunt.HIT]
    assert p.health == pips - 1 and sim.rules.hits == 1
    assert sim.rules.left == left - 1 + HUNT_HIT_S * FPS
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
    assert sim.rules.left == left - 1 + round((HUNT_HIT_S + given) * FPS)
    assert now.health == hunt.droid(1, 'normal')['pips'] and now.can_shoot      # NORMAL's second has the blaster
    assert now.world_x > at and all(v >= 1 for v in hunt.charges(sim.enemy).values())
    _step(sim, DASH)
    assert sim.enemy.pounce_tell                            # and nothing holds you from using them


def test_a_takedown_gives_less_each_time_so_a_hunt_ends():
    given = [hunt.takedown_s(n) for n in range(1, 30)]
    assert given == sorted(given, reverse=True) and given[-1] < given[0]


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


def test_every_move_fits_on_its_tile_and_the_tiles_on_the_screen():
    H = _shell()
    tiles = list(H.move_tiles().values())
    assert tiles[0].left >= 0 and tiles[-1].right <= game.WIDTH and tiles[-1].bottom <= game.HEIGHT
    assert all(a.right < b.left for a, b in zip(tiles, tiles[1:]))
    widest = max(hunt_game.text_surface(word, 28, hunt_game.WHITE).get_width() for word, _ in hunt_game.TRICKS.values())
    assert widest < H.TILE_W - 60
