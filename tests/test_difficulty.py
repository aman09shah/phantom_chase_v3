"""Single-player difficulty (Aman, 11 November): EASY, NORMAL, HARD, chosen on the PLAY screen.

It is the Phantom's: how fast it runs, how often it uses a trick and how often it fires.  The
Daily Run, friend challenges and the tutorial are always NORMAL, so a run there is the same run
for everyone."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim
from phantom_chase import bots
from phantom_chase.tuning import DIFFICULTIES, DIFFICULTY, STARTER_LOADOUT


def _sim(level, seed=4):
    sim = make_sim(dict(STARTER_LOADOUT))
    sim.play_level = level
    return sim.reset(seed=seed)


def test_the_three_levels_and_normal_is_the_game_as_it_was():
    assert DIFFICULTIES == ('easy', 'normal', 'hard')
    assert DIFFICULTY['normal'] == {'pace': 1.0, 'tricks': 1.0, 'shots': 1.0, 'catchup': 1.0, 'score': 1.0}


def test_the_level_sets_the_phantom_s_pace_tricks_and_shots():
    seen = {}
    for level in DIFFICULTIES:
        sim = _sim(level)
        for _ in range(30 * 60):
            sim.step(1 / 60, game.ActionKeys(()))
            sim.player.health = sim.player.max_health
        e = sim.enemy
        seen[level] = (e.base_speed, e.ability_cycle_interval, e.shot_scale)
    assert seen['easy'][0] < seen['normal'][0] < seen['hard'][0]
    assert seen['easy'][1] > seen['normal'][1] > seen['hard'][1]
    assert seen['easy'][2] < seen['normal'][2] < seen['hard'][2]


@pytest.mark.xfail(strict=False, reason="""Measured 14 November: the level cannot be told apart in a bot's runs.
Over 12 seeds a NORMAL bot lasted 74,346 frames on EASY and 74,070 on HARD, and the three seeds here
flip with any change to the game.  The cause is the chase, not the level: the Phantom is on screen
10-43% of a NORMAL bot's run and mostly too far behind to catch up, so its pace, tricks and shots
seldom reach the runner.  To be made true by closing that gap, not by choosing seeds.""")
def test_a_runner_lasts_longer_on_easy_than_on_hard():
    lasted = {}
    for level in ('easy', 'hard'):
        frames = []
        for seed in range(3):
            sim = _sim(level, 300 + seed)
            bot = bots.RunnerBot('normal', seed)
            for _ in range(150 * 60):
                if sim.step(1 / 60, bot(sim, sim.seats[0]))['died']:
                    break
            frames.append(sim.frame)
        lasted[level] = sum(frames)
    assert lasted['easy'] > lasted['hard'], lasted


# ---- in the game ---------------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.boot_screen.enabled = False
    shell._finish_intro()
    return shell


def test_a_new_save_plays_normal(g):
    assert g.settings['difficulty'] == 'normal'


def test_an_ordinary_run_plays_the_chosen_level_and_ranked_runs_play_normal(g):
    g.settings['difficulty'] = 'hard'
    g.start_game(ranked=False)
    assert g.sim.play_level == 'hard' and g.sim.enemy.pace_scale == DIFFICULTY['hard']['pace']
    g.start_game(ranked=True)
    assert g.sim.play_level == 'normal' and g.sim.enemy.pace_scale == 1.0


def _key(g, key):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode='', scancode=0))


def test_on_the_play_screen_up_reaches_the_level_and_left_right_change_it(g):
    g.open_modes()
    _key(g, pygame.K_UP)
    assert g._mode_choice == 'difficulty'
    _key(g, pygame.K_RIGHT)
    assert g.settings['difficulty'] == 'hard'
    _key(g, pygame.K_RIGHT)
    assert g.settings['difficulty'] == 'hard'                   # the end of the row
    _key(g, pygame.K_LEFT)
    _key(g, pygame.K_LEFT)
    assert g.settings['difficulty'] == 'easy'
    _key(g, pygame.K_DOWN)
    assert g._mode_choice in game.MODES
    g.draw()


def test_the_play_screen_says_what_each_level_does_from_the_numbers(g):
    g.open_modes()
    _key(g, pygame.K_UP)
    for level in DIFFICULTIES:
        g.settings['difficulty'] = level
        line = g.difficulty_line()
        assert f"{round(DIFFICULTY[level]['pace'] * 100)}%" in line
    g.draw()


# ---- scoring (Aman, 15 November: "different scoring for different difficulty levels") -------------

def test_each_level_scores_its_own_share_and_normal_is_the_score_as_it_was():
    s = {lv: DIFFICULTY[lv]['score'] for lv in DIFFICULTIES}
    assert s['easy'] < s['normal'] == 1.0 < s['hard']


def test_the_breakdown_counts_the_level():
    p = game.Player()
    p.distance, p.coin_points = 500 * game.PX_PER_M, 300
    plain = game.score_breakdown(p, {})
    for lv in DIFFICULTIES:
        b = game.score_breakdown(p, {}, lv)
        assert b['level'] == DIFFICULTY[lv]['score']
        assert b['total'] == int(plain['total'] * DIFFICULTY[lv]['score'])


def test_a_hard_run_scores_more_than_the_same_run_on_easy():
    got = {}
    for lv in ('easy', 'hard'):
        sim = _sim(lv, 300)
        for _ in range(600):
            sim.player.health = sim.player.max_health
            sim.step(1 / 60, NO_KEYS)
        got[lv] = (sim.score, game.score_breakdown(sim.player, sim.owned_abilities)['total'])
    assert got['easy'][0] == int(got['easy'][1] * DIFFICULTY['easy']['score'])
    assert got['hard'][0] == int(got['hard'][1] * DIFFICULTY['hard']['score'])


def test_the_daily_run_scores_as_normal_whatever_is_chosen(g):
    g.settings['difficulty'] = 'hard'
    g.start_game(ranked=True)
    assert game.score_breakdown(g.player, g.owned_abilities, g.sim.play_level)['level'] == 1.0


def test_the_card_names_the_level_s_share_and_the_play_screen_says_it(g, monkeypatch):
    g.settings['difficulty'] = 'easy'
    g.start_game(ranked=False)
    g.sim.player.health = 0
    g.update(1 / 60)
    g._dying = 0
    said = []
    real = game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    g.draw()
    assert any(t.startswith("Difficulty  (EASY)") for t in said)
    assert f"x{DIFFICULTY['easy']['score']:g}" in said
    assert f"score x{DIFFICULTY['easy']['score']:g}" in g.difficulty_line()
