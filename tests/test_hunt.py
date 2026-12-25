"""The HUNT: you are the Phantom on your own, against a pack of bot runners, for one timed round
(phantom_chase/hunt.py).  Every catch joins a chain, and a clean one raises it: the right move for
that runner, and not the move just used."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.players.hunters import DASH, DIVE, SHOT, SUPER, VANISH, Hunter
from phantom.runner import make_sim
from phantom_chase import bots, hunt, hunt_game, prey as preys, prowl
from phantom_chase.tuning import (DIFFICULTY, HUNT_CHAIN_MAX, HUNT_CLEAN_POINTS, HUNT_PERFECT_POINTS, HUNT_TWIST_S,
                                  HUNT_TWISTS, HUNT_FRENZY_POINTS, HUNT_FRENZY_S, HUNT_MARK_S,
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
    sim.rules.chain_left = 1
    _steps(sim, 3 * FPS + 1)
    assert sim.rules.over == hunt.TIME


def test_a_chain_still_on_as_the_clock_runs_out_plays_on_until_it_breaks():
    sim = _hunt(round_s=4)
    _steps(sim, 4 * FPS - 2)
    _alone(sim, gap=2000)
    sim.rules.catch(sim, sim.enemy, 1, prowl.POUNCE)
    left = sim.rules.chain_left
    _steps(sim, left - 1)
    assert sim.rules.overtime and sim.rules.over is None
    sim.rules.catch(sim, sim.enemy, 2, hunt.AMBUSH)
    sim.rules.catch(sim, sim.enemy, 3, prowl.POUNCE)
    assert sim.rules.chain_left < 0.9 * sim.rules.chain_for     # each catch buys less than the last, so it does end
    _steps(sim, sim.rules.chain_left + 1)
    assert sim.rules.over == hunt.TIME


# ---- the score ------------------------------------------------------------------------------

def test_only_the_right_move_and_not_the_last_one_again_raises_the_chain():
    sim = _hunt()
    chain, clean = [], []
    for way, kind, mood in ((prowl.POUNCE, 'runner', preys.CALM),
                            (prowl.POUNCE, 'runner', preys.CALM),       # the same move again
                            (prowl.DIVE, 'runner', preys.CALM),         # nothing ready: a dive is wasted on it
                            (prowl.POUNCE, 'runner', preys.CALM),
                            (prowl.DIVE, 'shield', preys.CALM),
                            (hunt.AMBUSH, 'runner', preys.ALERT),
                            (prowl.NIGHTMARE, 'runner', preys.CALM)):
        _alone(sim, kind, mood=mood)
        sim.rules.taken = {}
        sim.rules.catch(sim, sim.enemy, 1, way)
        chain.append(sim.rules.chain)
        clean.append(sim.rules.catches[-1].clean)
    assert clean == [1, 0, 0, 1, 1, 1, 0]
    assert chain == [1, 1, 1, 2, 3, 4, 4]           # and the wrong one, third, would have taken a step off


@pytest.mark.parametrize('kind', list(hunt.BEST))
def test_the_best_move_for_each_kind_is_perfect_and_worth_two_steps(kind):
    sim = _hunt()
    rules = sim.rules
    prey, p = _alone(sim, kind, mood=preys.ALERT)
    way = hunt.BEST[kind]
    if kind == 'runner':
        p.dash_cooldown = p.dash_cooldown_max - 5       # its dash just spent
    if way == prowl.SHOT:
        prey.shot(p)
    rules.chain, rules.chain_left, rules.last_way = 3, 300, 'another'
    rules.catch(sim, sim.enemy, 1, way)
    assert rules.catches[-1].clean == hunt.PERFECT and rules.chain == 5


def test_the_wrong_move_takes_a_step_off_the_chain():
    sim = _hunt()
    _alone(sim)
    rules = sim.rules
    rules.chain, rules.chain_left, rules.last_way = 4, 300, prowl.POUNCE
    rules.catch(sim, sim.enemy, 1, prowl.DIVE)          # it had nothing ready: a pounce was the move
    assert rules.chain == 3 and rules.catches[-1].clean == 0


def test_an_ambush_seen_by_another_is_not_clean_and_leaves_them_ready():
    sim = _hunt()
    _alone(sim, mood=preys.ALERT)
    other, q = sim.rules.prey[2], sim.seats[2].player
    q.world_x = sim.seats[1].player.world_x + 60
    q.dash_cooldown = 90
    sim.rules.catch(sim, sim.enemy, 1, hunt.AMBUSH)
    assert sim.rules.catches[-1].clean == 0
    assert other.answer(q) == 'dash'


def test_a_dive_is_judged_by_what_the_runner_had_as_it_went_under():
    sim = _hunt()
    prey, p = _alone(sim, 'gunner', gap=200, mood=preys.ALERT)
    assert prey.answer(p) == 'gun'
    _steps(sim, 60, DIVE)
    prey.mood = preys.CALM                              # it cannot see it down there, and forgets
    p.world_x = sim.enemy.world_x + 10
    caught = _caught(_steps(sim, 30))
    assert caught and caught[0][8] == hunt.PERFECT


def test_a_runner_hunted_long_enough_makes_a_break_and_escaping_costs_a_step():
    sim = _hunt()
    prey, p = _alone(sim, gap=500, mood=preys.ALERT)
    rules = sim.rules
    prey.nerve = 10 ** 4
    _steps(sim, 1)
    assert prey.breaking and prey.answer(p) is None     # flat out, nothing ready
    rules.chain, rules.chain_left = 4, 10 ** 4
    p.world_x = sim.camera.x + game.WIDTH + 60
    seen = _steps(sim, 1)
    assert any(e[0] == 'away' for e in seen) and rules.chain == 3 and rules.away == 1


def test_a_runner_run_past_has_not_escaped():
    sim = _hunt()
    _, p = _alone(sim)
    _steps(sim, 1)
    p.world_x = sim.camera.x - 400
    _steps(sim, 1)
    assert sim.seats[1].out == hunt.LEFT and sim.rules.away == 0


@pytest.mark.parametrize('twist', sorted(HUNT_TWISTS))
def test_the_twist_a_hunt_announces_is_the_one_that_comes(twist):
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules(seed=3, twist=twist)
    sim.reset(seed=3, seats=[Seat(Seat.PHANTOM)] + [Seat(Seat.RUNNER, {}) for _ in range(5)])
    rules.open(sim)
    rules.frames = round(HUNT_TWIST_S[0] * FPS)
    seen, kinds = [], []
    for _ in range(12):
        for i in range(1, 6):
            rules.back_at[i], sim.seats[i].out = 0, 'caught'
        seen += _steps(sim, 1)
        kinds += [prey.kind for prey in rules.prey.values()]
    assert ('twist', twist) in seen and twist in hunt_game.TWIST
    if twist == 'gold':
        assert sum(e[0] == 'mark_in' for e in seen) == 2
    else:
        most = max(HUNT_TWISTS[twist], key=HUNT_TWISTS[twist].get)
        assert kinds.count(most) > len(kinds) / 2


def test_a_move_that_catches_no_one_costs_the_chain_a_step_and_some_time():
    sim = _hunt()
    _alone(sim, gap=2000)
    sim.rules.chain, sim.rules.chain_left = 4, 300
    seen = _steps(sim, 40, DASH)
    assert any(e[0] == 'miss' for e in seen)
    assert sim.rules.chain == 3 and sim.rules.chain_left < 300 - 40


def test_a_nightmare_holds_the_chains_time():
    sim = _hunt()
    _alone(sim, gap=2000)
    sim.rules.chain, sim.rules.chain_left = 4, 300
    sim.enemy.prowl.nightmare = 60
    _steps(sim, 30)
    assert sim.rules.chain_left == 300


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
def test_a_catch_is_worth_its_kind_times_the_chain_and_the_level_and_more_clean_or_in_the_frenzy(level):
    share = DIFFICULTY[level]['score']
    for kind, worth in HUNT_POINTS.items():
        assert hunt.catch_points(kind, 3, level) == round(3 * worth * share)
        assert hunt.catch_points(kind, 3, level, clean=hunt.CLEAN) == round(3 * worth * HUNT_CLEAN_POINTS * share)
        assert hunt.catch_points(kind, 3, level, clean=hunt.PERFECT) == round(3 * worth * HUNT_PERFECT_POINTS * share)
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


@pytest.mark.parametrize('spent', [0, 90])
def test_a_runner_with_its_dash_ready_is_out_of_a_shots_way_and_one_without_is_hit(spent):
    sim = _hunt()
    prey, p = _alone(sim, gap=350, mood=preys.ALERT)
    p.dash_cooldown = spent
    _steps(sim, 1, SHOT)
    seen = _steps(sim, 40, bots_run=True)
    assert any(e[0] == 'shot' for e in seen) == bool(spent)


def test_a_pounce_straight_after_one_it_dodged_is_not_clean():
    sim = _hunt()
    prey, p = _alone(sim, mood=preys.ALERT)
    seen = _steps(sim, 25, DASH, bots_run=True)
    assert any(e[0] == 'dodged' for e in seen) and prey.answer(p) is None
    sim.rules.catch(sim, sim.enemy, 1, prowl.POUNCE)
    assert sim.rules.catches[-1].clean == 0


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


def test_a_nightmare_needs_full_terror_and_knocks_down_who_it_touches_but_only_a_swipe_catches():
    sim = _hunt()
    e = sim.enemy
    e.prowl.terror = HUNT_TERROR - 1
    _steps(sim, 1, SUPER)
    assert not e.prowl.nightmare
    _steps(sim, 1)
    e.prowl.terror = HUNT_TERROR
    prey, p = _alone(sim, 'shield', gap=120)
    seen = _steps(sim, 1, SUPER)
    p.world_x = e.world_x + 20
    seen += _steps(sim, 2, SUPER)
    assert sim.rules.nightmares == 1 and not _caught(seen)
    assert prey.mood == preys.DOWN and not prey.shield
    caught = _caught(_steps(sim, 20, SUPER, DASH))
    assert caught and caught[0][3] == prowl.NIGHTMARE


def test_the_nightmares_twin_catches_only_when_you_swipe():
    sim = _hunt()
    e = sim.enemy
    e.prowl.terror = HUNT_TERROR
    _steps(sim, 1, SUPER)
    _steps(sim, 30)
    _, p = _alone(sim, gap=2000)
    p.world_x = sim.rules.twin.world_x
    assert not _caught(_steps(sim, 1))
    assert _caught(_steps(sim, 10, DASH))


def test_a_runner_goes_back_for_one_who_is_down_and_has_nothing_ready_while_it_does():
    sim = _hunt()
    prey, p = _alone(sim, gap=300, mood=preys.ALERT)
    assert prey.answer(p) == 'dash'
    other = sim.rules.prey[2]
    sim.seats[2].player.world_x = p.world_x - 40
    other.knock()
    left = other.left
    _steps(sim, 10, bots_run=True)
    assert prey.helping and prey.answer(p) is None
    assert left - other.left > 10                   # up sooner for the help


def test_in_the_frenzy_the_shot_is_a_bomb_that_knocks_down_everyone_by_it():
    sim = _hunt(round_s=16)                         # the frenzy is on from the start
    _steps(sim, 5)
    sim.heli_bomber.active = True
    _alone(sim, gap=300)
    sim.seats[2].player.world_x = sim.seats[1].player.world_x + 60
    _steps(sim, 1, SHOT)
    _steps(sim, 45)
    assert not sim.rules.bolts
    assert [sim.rules.prey[i].mood for i in (1, 2)] == [preys.DOWN] * 2


def test_the_frenzys_bomb_follows_the_runner_it_was_dropped_on():
    sim = _hunt(round_s=16)
    _steps(sim, 5)
    sim.heli_bomber.active = True
    prey, p = _alone(sim, gap=300)
    _steps(sim, 1, SHOT)
    p.world_x += 260                                # past the blast of where it was aimed
    _steps(sim, 45)
    assert prey.mood == preys.DOWN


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


def test_a_runners_well_timed_dash_does_not_stun_it():
    sim = _hunt()
    _, p = _alone(sim, gap=60, mood=preys.ALERT)
    sim.seat = sim.seats[1]
    p._ready_for, sim.enemy.vx = 10 ** 3, p.running_speed() + 5
    assert not sim._perfect_dash() and sim.enemy.stunned == 0


# ---- the arc --------------------------------------------------------------------------------

def test_the_marks_come_in_and_the_frenzy_is_the_last_of_the_round():
    sim, marks, frenzy = _hunt(pack=4), [], []
    who = Hunter('hunter', 1)
    while not sim.rules.over:
        sim.step(1 / 60, [bots.Held(who(sim))] + [sim.rules.keys(sim, i) or NO_KEYS for i in range(1, 5)])
        marks += [sim.rules.frames / FPS for e in sim.rules.events if e[0] == 'mark_in']
        frenzy += [sim.rules.frames / FPS for e in sim.rules.events if e[0] == 'frenzy']
    assert len(marks) == 2
    if sim.rules.twist != 'gold':
        assert all(first <= at < last + 8 for at, (first, last) in zip(marks, HUNT_MARK_S))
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
    rules.chain_left, rules.round_frames = 1, rules.frames + 1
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
