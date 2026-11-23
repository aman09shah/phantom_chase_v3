"""The HUNT: you are the Phantom on your own, against bot runners, for one timed round
(phantom_chase/hunt.py).  A runner out of the round comes back at the front of the pack, so the
round always has someone to catch, and every catch scores, more for a quick one."""

import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim
from phantom_chase import hunt, versus
from phantom_chase.tuning import maxed_loadout
from phantom_chase.tuning import (DIFFICULTY, HUNT_CATCH_POINTS, HUNT_FAST_BONUS, HUNT_FAST_S, HUNT_RESPAWN_S,
                                  HUNT_ROUND_S, VERSUS_SPAWN_GAP)

Seat = game.Seat
FPS = 60


def _hunt(runners=2, seed=5, round_s=HUNT_ROUND_S):
    sim = make_sim()
    sim.rules = hunt.HuntRules(round_s)
    seats = [Seat(Seat.PHANTOM)] + [Seat(Seat.RUNNER, maxed_loadout()) for _ in range(runners)]
    return sim.reset(seed=seed, seats=seats)


def _steps(sim, n):
    for _ in range(n):
        sim.step(1 / 60, [NO_KEYS] * len(sim.seats))


def _off_the_edge(sim, seat):
    seat.player.world_x = sim.camera.x - 300


def test_a_runner_out_of_the_hunt_is_back_at_the_front_of_the_pack_after_the_respawn_time():
    sim = _hunt(2)
    _steps(sim, 2 * FPS)
    a, b = sim.seats[1], sim.seats[2]
    _off_the_edge(sim, b)
    _steps(sim, 1)
    assert b.out == versus.EDGE
    _steps(sim, int(HUNT_RESPAWN_S * FPS) - 2)
    assert b.out is not None                        # not before its time
    _steps(sim, 2)
    assert b.out is None and b in sim.runners
    assert b.player.world_x >= a.player.world_x + VERSUS_SPAWN_GAP - 1
    assert b.player.health == b.player.max_health   # a fresh runner, every pip back


def test_the_hunt_ends_on_the_clock_and_never_because_everyone_is_out():
    sim = _hunt(1, round_s=4)
    _steps(sim, FPS)
    _off_the_edge(sim, sim.seats[1])
    _steps(sim, 1)
    assert not sim.runners
    assert sim.rules.over is None                   # versus would end here: the Phantom caught everyone
    _steps(sim, int(HUNT_RESPAWN_S * FPS) + 1)
    assert sim.runners                              # back, though no step ran with a runner in it
    _steps(sim, 3 * FPS)
    assert sim.rules.over == 'time'


def test_every_runner_out_is_a_catch_with_how_long_it_had_lasted():
    sim = _hunt(2)
    _steps(sim, 3 * FPS)
    _off_the_edge(sim, sim.seats[2])
    _steps(sim, 1)
    assert sim.rules.catches == [(2, 3 * FPS + 1)]
    _steps(sim, int(HUNT_RESPAWN_S * FPS) + 2 * FPS)
    _off_the_edge(sim, sim.seats[2])                # the same runner again: its time counts from its return
    _steps(sim, 1)
    assert sim.rules.catches[-1][0] == 2
    assert abs(sim.rules.catches[-1][1] - 2 * FPS) <= 2


@pytest.mark.parametrize('lasted_s, points', [
    (0, HUNT_CATCH_POINTS + HUNT_FAST_BONUS),
    (HUNT_FAST_S / 2, HUNT_CATCH_POINTS + HUNT_FAST_BONUS // 2),
    (HUNT_FAST_S, HUNT_CATCH_POINTS),
    (HUNT_FAST_S * 3, HUNT_CATCH_POINTS),
])
def test_a_catch_scores_its_points_and_more_the_quicker_it_was(lasted_s, points):
    assert hunt.catch_points(int(lasted_s * FPS)) == points


@pytest.mark.parametrize('level', ['easy', 'normal', 'hard'])
def test_the_hunts_score_is_its_catches_points_at_the_runners_levels_share(level):
    catches = [(1, 0), (2, int(HUNT_FAST_S * FPS))]
    raw = hunt.catch_points(0) + hunt.catch_points(int(HUNT_FAST_S * FPS))
    assert hunt.score(catches, level) == round(raw * DIFFICULTY[level]['score'])


def test_each_runner_count_and_level_keeps_its_own_best():
    stats = {}
    assert hunt.record_best(stats, 2, 'normal', 500) is True
    assert hunt.record_best(stats, 2, 'normal', 400) is False
    assert hunt.record_best(stats, 3, 'normal', 300) is True
    assert hunt.record_best(stats, 2, 'hard', 200) is True
    assert hunt.best(stats, 2, 'normal') == 500
    assert hunt.best(stats, 3, 'normal') == 300
    assert hunt.best(stats, 1, 'normal') is None


# ---- the shell: PLAY > HUNT, and a hunt ---------------------------------------------------------

import pygame

from phantom_chase import hunt_game


def _key(G, key):
    G._handle_modes_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=''))


def test_play_hunt_page_starts_a_hunt_with_the_runners_and_level_chosen():
    G = game.Game()
    G.open_modes()
    _key(G, pygame.K_TAB)
    assert G.play_tab() == 'hunt' and G._mode_choice == 'hunt'
    _key(G, pygame.K_DOWN)
    _key(G, pygame.K_RIGHT)
    assert G.hunt_runners() == 3
    _key(G, pygame.K_UP)
    _key(G, pygame.K_UP)
    _key(G, pygame.K_RIGHT)
    assert G.settings['difficulty'] == 'hard'
    _key(G, pygame.K_DOWN)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'hunt'
    H = hunt_game.build_hunt(game)()
    roles = [seat.role for seat in H.sim.seats]
    assert roles == [Seat.PHANTOM] + [Seat.RUNNER] * 3
    assert H.level == 'hard' and all(bot.level == 'hard' for bot in H.lobby.devices[1:])


def test_learn_the_phantom_is_on_the_hunt_page():
    G = game.Game()
    G.set_play_tab('hunt')
    G.open_modes()
    _key(G, pygame.K_RIGHT)
    _key(G, pygame.K_RETURN)
    assert G.handoff == 'practice'


def test_a_hunt_shows_the_score_it_played_and_keeps_its_best_in_the_save():
    G = game.Game()
    G.settings['hunt_runners'] = 1
    G._save(bank_coins=False)
    H = hunt_game.build_hunt(game)()
    for _ in range(int(3.5 * FPS)):                 # the intro
        H.update(1 / 60)
    for _ in range(2):
        for _ in range(2 * FPS):
            H.update(1 / 60)
        _off_the_edge(H.sim, H.sim.seats[1])
        H.update(1 / 60)
    H.sim.rules.round_frames = H.sim.rules.frames + 1
    for _ in range(3 * FPS):
        H.update(1 / 60)
    assert H.vs == hunt_game.MATCH_OVER
    played = hunt.score(H.sim.rules.catches, 'normal')
    assert len(H.sim.rules.catches) == 2 and played > 0
    shown = [words for words, _, _ in H._match_lines()]
    assert f"2 CAUGHT   {played:,} PTS" in shown
    assert hunt.best(game.Game().stats, 1, 'normal') == played     # in the save, for the PLAY page
