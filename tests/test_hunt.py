"""The HUNT: you are the Phantom on your own, against bot runners, for one timed round
(phantom_chase/hunt.py).  A runner out of the round comes back at the front of the pack, so the
round always has someone to catch, and every catch scores, more for a quick one."""

import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim
from phantom_chase import hunt, versus
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import maxed_loadout
from phantom_chase.tuning import (DIFFICULTY, HUNT_AHEAD_PX, HUNT_AWAY_AHEAD_PX, HUNT_AWAY_PX, HUNT_CATCH_POINTS,
                                  HUNT_FAST_BONUS, HUNT_FAST_S, HUNT_PHANTOM_AT, HUNT_RESPAWN_S, HUNT_ROUND_S)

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
    seat.player.world_x = sim.camera.x + WIDTH + HUNT_AWAY_PX + 40


def _catch(sim, seat):
    """The Phantom on top of *seat*, who can be caught."""
    seat.player.invincible = 0
    seat.player.dash_timer = 0
    sim.enemy.stunned = sim.enemy.attack_cooldown = 0
    seat.player.world_x, seat.player.y = sim.enemy.world_x + 5, sim.enemy.y
    _steps(sim, 1)


def test_a_runner_off_the_screen_got_away_and_scores_nothing():
    sim = _hunt(2)
    _steps(sim, FPS)
    _off_the_edge(sim, sim.seats[2])
    _steps(sim, 1)
    assert sim.seats[2].out == hunt.AWAY
    assert sim.rules.catches == [] and sim.rules.away == 1


def test_the_screen_is_the_phantoms_the_camera_holds_it_with_the_street_ahead():
    sim = _hunt(2)
    _steps(sim, 3 * FPS)
    behind = sim.seats[1].player.world_x
    at = sim.enemy.world_x - sim.camera.x
    assert HUNT_PHANTOM_AT - 10 <= at <= HUNT_PHANTOM_AT + 80      # it trails a body on the move a little
    assert behind > sim.enemy.world_x                               # the runners are ahead of it


def test_a_runner_out_of_the_hunt_is_replaced_ahead_of_the_phantom_after_the_respawn_time():
    sim = _hunt(2)
    _steps(sim, 2 * FPS)
    b = sim.seats[2]
    _catch(sim, b)
    assert b.out == versus.CAUGHT
    _steps(sim, int(HUNT_RESPAWN_S * FPS) - 1)
    assert b.out is not None                        # not before its time
    _steps(sim, 1)
    assert b.out is None and b in sim.runners
    assert b.player.world_x >= sim.enemy.world_x + HUNT_AHEAD_PX - 30
    assert b.player.health == b.player.max_health   # a fresh runner, every pip back


def test_letting_a_runner_go_never_brings_a_nearer_one_than_catching_it():
    assert HUNT_AWAY_AHEAD_PX > HUNT_AHEAD_PX


def test_the_street_never_stands_still_with_no_one_in_it():
    sim = _hunt(1)
    _steps(sim, FPS)
    _catch(sim, sim.seats[1])
    assert not sim.runners
    before = sim.enemy.world_x
    _steps(sim, 5)                                  # the only runner: the next is in at once
    assert sim.runners and sim.enemy.world_x > before


def test_the_hunt_ends_on_the_clock():
    sim = _hunt(1, round_s=4)
    _steps(sim, 4 * FPS - 1)
    assert sim.rules.over is None
    _steps(sim, 1)
    assert sim.rules.over == 'time'


def test_a_catch_is_kept_with_how_long_that_runner_had_lasted():
    sim = _hunt(2)
    _steps(sim, 3 * FPS)
    _catch(sim, sim.seats[2])
    assert sim.rules.catches == [(2, 3 * FPS + 1)]
    _steps(sim, int(HUNT_RESPAWN_S * FPS) + 2 * FPS)
    _catch(sim, sim.seats[2])                       # the same seat again: its time counts from its return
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
    for _ in range(int((hunt_game.INTRO_S + 0.5) * FPS)):
        H.update(1 / 60)
    for n in (1, 2):
        for _ in range(2 * FPS):
            H.update(1 / 60)
        runner = H.sim.seats[1].player
        runner.invincible = runner.dash_timer = H.sim.enemy.stunned = 0
        runner.world_x, runner.y = H.sim.enemy.world_x + 5, H.sim.enemy.y
        H.update(1 / 60)
        assert len(H.sim.rules.catches) == n
    H.sim.rules.round_frames = H.sim.rules.frames + 1
    for _ in range(3 * FPS):
        H.update(1 / 60)
    assert H.vs == hunt_game.MATCH_OVER
    played = hunt.score(H.sim.rules.catches, 'normal')
    assert len(H.sim.rules.catches) == 2 and played > 0
    shown = [words for words, _, _ in H._match_lines()]
    assert f"2 CAUGHT   {played:,} PTS" in shown
    assert hunt.best(game.Game().stats, 1, 'normal') == played     # in the save, for the PLAY page
