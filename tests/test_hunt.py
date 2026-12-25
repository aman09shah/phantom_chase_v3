"""The HUNT: you are the Phantom on your own, against a pack of bot runners, for one timed round
(phantom_chase/hunt.py).  Every catch joins a chain, and a different way from the last raises it."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.players.hunters import DASH, DIVE, SHOT, SUPER, VANISH, Hunter
from phantom.runner import make_sim
from phantom_chase import bots, hunt, hunt_game, prey as preys, prowl
from phantom_chase.tuning import (DIFFICULTY, HUNT_CHAIN_MAX, HUNT_FRENZY_POINTS, HUNT_FRENZY_S, HUNT_MARK_S,
                                  HUNT_POINTS, HUNT_RESPAWN_S, HUNT_ROUND_S, HUNT_RUNNERS, HUNT_RUNNERS_DEFAULT,
                                  HUNT_TERROR)

Seat = game.Seat
FPS = 60


def _hunt(pack=3, seed=5, round_s=HUNT_ROUND_S, level='normal'):
    sim = make_sim()
    sim.rules = hunt.HuntRules(round_s, level=level, seed=seed)
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM)] + [Seat(Seat.RUNNER, {}) for _ in range(pack)])
    sim.rules.open(sim)
    return sim


def _steps(sim, n=1, *held, bots_run=False):
    """*n* steps with you holding *held*; everything that happened in them."""
    seen = []
    for _ in range(n):
        runners = [sim.rules.keys(sim, i) if bots_run else NO_KEYS for i in range(1, len(sim.seats))]
        sim.step(1 / 60, [bots.Held(set(held))] + [k or NO_KEYS for k in runners])
        seen += sim.rules.events
    return seen


def _alone(sim, kind='runner', gap=150, mood=preys.CALM):
    """One runner of *kind* in the street, *gap* ahead of the Phantom, the rest a long way off."""
    rules, e = sim.rules, sim.enemy
    sim.world.obstacles.clear()
    for i, seat in enumerate(sim.seats[1:], 1):
        rules._bring_in(sim, i, e.world_x + (gap if i == 1 else 2600 + 300 * i), kind if i == 1 else 'runner')
    prey = rules.prey[1]
    prey.mood, prey.noticed = mood, 10 ** 6 if mood == preys.ALERT else 0
    return prey, sim.seats[1].player


def _caught(events):
    return [e for e in events if e[0] == 'catch']


# ---- the round ------------------------------------------------------------------------------

def test_a_runner_caught_is_out_and_another_joins_after_the_respawn_time():
    sim = _hunt()
    _alone(sim)
    sim.rules.catch(sim, sim.enemy, 1, prowl.POUNCE)
    _steps(sim)
    assert sim.seats[1].out == 'caught'
    _steps(sim, round(HUNT_RESPAWN_S * FPS) - 2)
    assert sim.seats[1].out is not None             # not before its time
    _steps(sim, 3)
    assert sim.seats[1].out is None and sim.seats[1] in sim.runners
    assert sim.seats[1].player.world_x > sim.enemy.world_x


def test_the_hunt_ends_on_the_clock_though_everyone_is_caught_at_once():
    sim = _hunt(round_s=4)
    _steps(sim, FPS)
    for i in (1, 2, 3):
        sim.rules.catch(sim, sim.enemy, i, prowl.POUNCE)
    _steps(sim, 2)
    assert sim.rules.over is None and sim.runners   # nobody in: the next comes in at once
    _steps(sim, 3 * FPS + 1)
    assert sim.rules.over == hunt.TIME


# ---- the score ------------------------------------------------------------------------------

def test_a_different_way_raises_the_chain_and_the_same_way_only_holds_it():
    sim = _hunt()
    chain = []
    for way in (prowl.POUNCE, prowl.POUNCE, prowl.DIVE, prowl.POUNCE, prowl.POUNCE):
        _alone(sim)
        sim.rules.taken = {}
        sim.rules.catch(sim, sim.enemy, 1, way)
        chain.append(sim.rules.chain)
    assert chain == [1, 1, 2, 3, 3]


def test_a_chain_left_too_long_is_over():
    sim = _hunt()
    _alone(sim, gap=2000)
    sim.rules.catch(sim, sim.enemy, 1, prowl.POUNCE)
    assert sim.rules.chain == 1
    left = sim.rules.chain_left
    _steps(sim, left - 1)
    assert sim.rules.chain == 1
    _steps(sim, 1)
    assert sim.rules.chain == 0


@pytest.mark.parametrize('level', ['easy', 'normal', 'hard'])
def test_a_catch_is_worth_its_kind_times_the_chain_and_the_level_and_more_in_the_frenzy(level):
    share = DIFFICULTY[level]['score']
    for kind, worth in HUNT_POINTS.items():
        assert hunt.catch_points(kind, 3, level) == round(3 * worth * share)
        assert hunt.catch_points(kind, 3, level, frenzy=True) == round(3 * worth * HUNT_FRENZY_POINTS * share)


def test_each_pack_and_level_keeps_its_own_best():
    stats = {}
    assert hunt.record_best(stats, 4, 'normal', 500) is True
    assert hunt.record_best(stats, 4, 'normal', 400) is False
    assert hunt.record_best(stats, 4, 'normal', 600) is True
    assert hunt.record_best(stats, 5, 'normal', 300) is True
    assert hunt.record_best(stats, 4, 'hard', 200) is True
    assert hunt.best(stats, 4, 'normal') == 600
    assert hunt.best(stats, 5, 'normal') == 300
    assert hunt.best(stats, 3, 'normal') is None


def test_the_rank_shown_next_is_the_rank_those_points_earn():
    for pack in HUNT_RUNNERS:
        for level in DIFFICULTY:
            points, ranks = 0, [hunt.rank(0, pack, level)]
            while (up := hunt.next_rank(points, pack, level)) is not None:
                assert hunt.rank(up[1] - 1, pack, level) == ranks[-1]
                points = up[1]
                ranks.append(hunt.rank(points, pack, level))
                assert ranks[-1] == up[0]
            assert tuple(ranks) == hunt.RANKS


# ---- the moves, and what each kind of runner does about them ------------------------------------

def test_a_pounce_catches_a_runner_who_has_not_seen_it_and_comes_straight_back():
    sim = _hunt()
    _alone(sim)
    _steps(sim, 1)
    caught = _caught(_steps(sim, 25, DASH))
    assert [c[3] for c in caught] == [prowl.POUNCE]
    assert sim.enemy.prowl.wait[prowl.POUNCE] == 0


def test_an_alert_runner_with_its_dash_ready_dodges_a_pounce_and_one_without_does_not():
    for spent, dodges in ((False, True), (True, False)):
        sim = _hunt()
        prey, p = _alone(sim, gap=240, mood=preys.ALERT)
        p.dash_cooldown = 200 if spent else 0
        _steps(sim, 1)
        assert bool(prey.answer(p)) is dodges       # the "!" over it
        seen = _steps(sim, 25, DASH, bots_run=True)
        assert bool(_caught(seen)) is not dodges


def test_a_shield_turns_a_pounce_away_and_is_broken_by_it():
    sim = _hunt()
    prey, _ = _alone(sim, 'shield')
    _steps(sim, 1)
    seen = _steps(sim, 25, DASH)
    assert not _caught(seen) and any(e[0] == 'bounced' for e in seen)
    assert prey.shield is False


def test_a_dive_comes_up_through_a_shield_and_not_through_a_flyer():
    for kind, caught in (('shield', 1), ('flyer', 0)):
        sim = _hunt()
        prey, p = _alone(sim, kind, gap=30)
        _steps(sim, 2, DIVE)
        p.world_x = sim.enemy.world_x + 10
        seen = _steps(sim, 30)
        assert len(_caught(seen)) == caught
        assert not caught or _caught(seen)[0][3] == prowl.DIVE


def test_a_shot_brings_a_flyer_down_and_the_pounce_after_it_is_the_shots():
    sim = _hunt()
    prey, _ = _alone(sim, 'flyer', gap=260)
    _steps(sim, 1)
    _steps(sim, 1, SHOT)
    _steps(sim, 40)
    assert prey.mood == preys.DOWN and not prey.aloft
    caught = _caught(_steps(sim, 25, DASH))
    assert [c[3] for c in caught] == [prowl.SHOT]


def test_a_vanishing_ends_out_ahead_of_the_next_runner_unseen_and_a_pounce_from_it_is_an_ambush():
    sim = _hunt()
    prey, p = _alone(sim, gap=300, mood=preys.ALERT)
    _steps(sim, 1, VANISH)
    e = sim.enemy
    assert e.world_x > p.world_x and e.prowl.hidden and not prey.sees(e, p)
    _steps(sim, 10, bots_run=True)
    seen = []
    for _ in range(90):
        seen += _steps(sim, 1, *([DASH] if e.prowl.lock is p else []), bots_run=True)
    assert [c[3] for c in _caught(seen)][:1] == [hunt.AMBUSH]


def test_a_nightmare_needs_full_terror_and_then_touch_catches_even_a_shield():
    sim = _hunt()
    e = sim.enemy
    e.prowl.terror = HUNT_TERROR - 1
    _steps(sim, 1, SUPER)
    assert not e.prowl.nightmare
    _steps(sim, 1)
    e.prowl.terror = HUNT_TERROR
    _alone(sim, 'shield', gap=120)
    seen = _steps(sim, 60, SUPER)
    assert sim.rules.nightmares == 1 and _caught(seen)[0][3] == prowl.NIGHTMARE


def test_a_gunners_bolt_staggers_it_and_halves_the_chain_and_a_dive_goes_under_it():
    for under, staggers in ((False, 1), (True, 0)):
        sim = _hunt()
        _alone(sim, gap=2000)
        rules, e = sim.rules, sim.enemy
        rules.chain, rules.chain_left = 6, 300
        _steps(sim, 2, *([DIVE] if under else []))
        rules.shots = [[e.world_x + 40, e.y - e.height / 2, -15.0, 70]]
        _steps(sim, 6, *([DIVE] if under else []))
        assert rules.staggers == staggers
        assert rules.chain == (3 if staggers else 6)


# ---- the arc --------------------------------------------------------------------------------

def test_the_marks_come_in_and_the_frenzy_is_the_last_of_the_round():
    sim, marks, frenzy = _hunt(pack=4), [], []
    who = Hunter('hunter', 1)
    while not sim.rules.over:
        sim.step(1 / 60, [bots.Held(who(sim))] + [sim.rules.keys(sim, i) or NO_KEYS for i in range(1, 5)])
        marks += [sim.rules.frames / FPS for e in sim.rules.events if e[0] == 'mark_in']
        frenzy += [sim.rules.frames / FPS for e in sim.rules.events if e[0] == 'frenzy']
    assert len(marks) == len(HUNT_MARK_S)
    assert all(0 <= at - due < 8 for at, due in zip(marks, HUNT_MARK_S))
    assert frenzy == [pytest.approx(HUNT_ROUND_S - HUNT_FRENZY_S, abs=0.05)]
    assert sim.rules.points == sum(c.points for c in sim.rules.catches)


# ---- the shell: PLAY > HUNT, and a hunt ---------------------------------------------------------

def _key(G, key):
    G._handle_modes_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=''))


def test_play_hunt_page_starts_a_hunt_with_the_runners_and_level_chosen():
    G = game.Game()
    G.open_modes()
    _key(G, pygame.K_TAB)
    assert G.play_tab() == 'hunt' and G._mode_choice == 'hunt'
    _key(G, pygame.K_DOWN)
    _key(G, pygame.K_RIGHT)
    more = HUNT_RUNNERS[HUNT_RUNNERS.index(HUNT_RUNNERS_DEFAULT) + 1]
    assert G.hunt_runners() == more
    _key(G, pygame.K_UP)
    _key(G, pygame.K_UP)
    _key(G, pygame.K_RIGHT)
    assert G.settings['difficulty'] == 'hard'
    _key(G, pygame.K_DOWN)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'hunt'
    H = hunt_game.build_hunt(game)()
    assert [seat.role for seat in H.sim.seats] == [Seat.PHANTOM] + [Seat.RUNNER] * more
    assert H.level == H.sim.rules.level == 'hard'


def test_learn_the_phantom_is_on_the_hunt_page():
    G = game.Game()
    G.set_play_tab('hunt')
    G.open_modes()
    _key(G, pygame.K_RIGHT)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'practice'


def _shell():
    H = hunt_game.build_hunt(game)()
    for _ in range(int((hunt_game.INTRO_S + 0.2) * FPS)):
        H.update(1 / 60)
    assert H.vs == hunt_game.PLAYING
    return H


def test_a_hunt_keeps_the_score_it_played_as_the_best_in_the_save():
    H = _shell()
    rules = H.sim.rules
    for way in (prowl.POUNCE, prowl.DIVE):
        rules.catch(H.sim, H.sim.enemy, rules._running(H.sim)[0][0], way)
        for _ in range(30):
            H.update(1 / 60)
    rules.round_frames = rules.frames + 1
    for _ in range(4 * FPS):
        H.update(1 / 60)
        H.draw()
    assert H.vs == hunt_game.MATCH_OVER and H.new_best
    assert rules.points == sum(c.points for c in rules.catches) > 0
    assert hunt.best(game.Game().stats, H.runners, H.level) == rules.points     # in the save, for the PLAY page


def test_no_pad_control_does_two_things_in_a_hunt_and_every_move_has_one():
    H = _shell()
    controls = [c for cs in H.pad_controls().values() for c in cs]
    assert len(controls) == len(set(controls))
    assert all(H.pad_controls()[action] for _, _, action, _, _ in hunt_game.MOVES)


def test_every_move_fits_on_its_tile_and_the_tiles_on_the_screen():
    H = _shell()
    tiles = list(H.move_tiles().values())
    assert tiles[0].left >= 0 and tiles[-1].right <= game.WIDTH and tiles[0].bottom <= game.HEIGHT
    assert all(a.right < b.left for a, b in zip(tiles, tiles[1:]))


assert HUNT_CHAIN_MAX > 3
