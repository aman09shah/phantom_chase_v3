"""Single-player difficulty (Aman, 11 November): EASY, NORMAL, HARD, chosen on the PLAY screen.

It is the Phantom's: how fast it runs, how often it uses a trick and how often it fires.  The
Daily Run, friend challenges and the tutorial are always NORMAL, so a run there is the same run
for everyone."""

import statistics

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import make_sim
from phantom.players.archetypes import FAMILIES, make_player
from phantom.seeding import set_seed
from phantom_chase import bots
from phantom_chase.hunter import HunterController
from phantom_chase.tuning import DIFFICULTIES, DIFFICULTY, STARTER_LOADOUT


NEUTRAL = {'chain': 0.0, 'dodge': 0.0}              # a share that is a chance, not a scale, is none of it on NORMAL


def _sim(level, seed=4):
    sim = make_sim(dict(STARTER_LOADOUT))
    sim.play_level = level
    return sim.reset(seed=seed)


def test_the_three_levels_and_normal_is_the_game_as_it_was():
    """Every share NORMAL has is the whole of it (and what HARD alone does, none of it): the game as it was."""
    assert DIFFICULTIES == ('easy', 'normal', 'hard')
    assert all(set(DIFFICULTY[lv]) == set(DIFFICULTY['normal']) for lv in DIFFICULTIES)
    assert all(v == NEUTRAL.get(k, 1.0) for k, v in DIFFICULTY['normal'].items()
               if k != 'heal')                 # a count of chunks, not a share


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


def _hunter_sim(level):
    sim = make_sim(dict(STARTER_LOADOUT))
    sim.play_level = level
    sim.controller_factory = lambda: HunterController(game.ChaserEnemy.ACTIONS)
    return sim


def test_on_easy_the_hunter_eases_off_sooner_and_still_presses_closer_than_the_rookie():
    """EASY was hard against the Hunter: its sprint closed all the way in at every level, so a slower
    pace hardly showed (a starting kit lasted 37 s on EASY and 32 s on HARD)."""
    def sprint(sim, gap):
        e = sim.reset(seed=4).enemy
        e._last_dx, e._last_dy, e._runner_untouchable = gap, 0.0, False
        e.apply_action(game.ChaserEnemy.ACTIONS.index('sprint'))
        return e.target_vx / e.speed
    gap = 50                                    # just outside the 40px catch
    easy, normal, hard = (sprint(_hunter_sim(lv), gap) for lv in DIFFICULTIES)
    rookie = sprint(_sim('easy'), gap)
    assert rookie < easy < normal == hard


@pytest.mark.slow
def test_a_starting_kit_lasts_longer_against_the_hunter_on_easy_than_on_normal():
    """Measured 25 December on these 20 runs a level, median seconds: NORMAL 36, EASY 52; EASY was
    43 before it eased off sooner."""
    lasted = {}
    for level in ('easy', 'normal'):
        sim, seconds = _hunter_sim(level), []
        for family in FAMILIES:
            for index in range(4):
                set_seed(1000 + index)
                sim.reset()
                player = make_player(family, index)
                for step in range(120 * 60):
                    if sim.step(1 / 60, player(sim, step))['died']:
                        break
                seconds.append(step / 60)
        lasted[level] = statistics.median(seconds)
    assert lasted['easy'] > 1.3 * lasted['normal'], lasted


@pytest.mark.slow
def test_a_runner_lasts_longer_on_easy_than_on_hard():
    """It could not be told apart in a bot's runs on 14 November (a NORMAL bot lasted 74,346 frames on
    EASY and 74,070 on HARD over 12 seeds): HARD was only its pace.  Since 18 November HARD's Phantom
    winds up quicker, chains its tricks, shakes off stuns and dodges shots, and over 200 runs a NORMAL
    bot's median is 126 s on EASY and 108 s on HARD."""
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
    g.stats['runs'] = 1                 # not a new player, whom PLAY points at the tutorial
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


def test_the_play_screen_says_each_level_in_one_line_that_fits_and_keeps_its_word(g, monkeypatch):
    """One plain line per level, no stat dump (Aman: no footnote strips), that fits beside the row;
    its words come from how the level's DIFFICULTY row differs from NORMAL's, so a retune that takes
    a trick away takes its words away too."""
    g.open_modes()
    _key(g, pygame.K_UP)
    room = game.WIDTH - 2 * game.MenuSystem.MENU_LEFT
    lines = {}
    for level in DIFFICULTIES:
        g.settings['difficulty'] = level
        lines[level] = g.difficulty_line()
        assert not any(ch.isdigit() for ch in lines[level])          # words, not figures
        assert game.text_surface(lines[level], 22, (255, 255, 255)).get_width() <= room
        g.draw()
    assert len(set(lines.values())) == len(DIFFICULTIES)              # each level says something its own
    assert "dodges" in lines['hard'] and "stuns" in lines['hard']
    monkeypatch.setitem(DIFFICULTY, 'hard', {**DIFFICULTY['hard'], 'dodge': 0.0, 'stun': 1.0})
    assert "dodges" not in g.difficulty_line('hard') and "stuns" not in g.difficulty_line('hard')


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
    share = DIFFICULTY['easy']['score']
    assert (f"x{share:g}", "easy", "x") in g.gameover_terms()
    assert f"{share:g}" in said and "easy" in said
    assert f"x{DIFFICULTY['easy']['score']:g}" in g.difficulty_tag('easy')         # on the PLAY row's button


# ---- round 2 (critic, 16 November): shares from runs, a card that adds up, the share where it is played

def test_the_shares_are_the_measured_ones_not_round_numbers():
    """Measured 16 November, 28 runs a level (starter kit + the Reversal, 300 s cap): to keep the same
    player's expected best of ten about even, HARD's raw score needs x1.20 (HARD bot) and EASY's
    x0.82 (NORMAL bot).  x1.5 and x0.75 made HARD the only level worth a best."""
    assert 0.78 <= DIFFICULTY['easy']['score'] <= 0.88
    assert 1.12 <= DIFFICULTY['hard']['score'] <= 1.25


def _said(g, monkeypatch):
    """Every piece of text the game-over card draws."""
    said = []
    real = game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    g.draw()
    monkeypatch.setattr(game, "text_surface", real)
    return said


def _die_on(g, level, rank=0):
    g.settings['difficulty'] = level
    g.missions['rank'] = rank
    g.start_game(ranked=False)
    g.sim.player.distance = 1234 * game.PX_PER_M
    g.sim.player.coin_points = 987
    g.sim.player.health = 0
    g.update(1 / 60)
    g._dying = 0
    for _ in range(400):
        if g.state == game.STATE_CONTINUE:
            g._continue_decline()
        if g.state == game.STATE_GAME_OVER:
            break
        g.update(1 / 60)
    assert g.state == game.STATE_GAME_OVER


def _num(text):
    return float(text.lstrip('+x').replace(',', ''))


@pytest.mark.parametrize("level, rank", [('hard', 3), ('easy', 2), ('normal', 0)])
def test_the_card_s_sum_multiplies_out_to_the_final_score(g, monkeypatch, level, rank):
    """Every figure of the sum is drawn, and they make the score drawn above them."""
    _die_on(g, level, rank)
    terms = g.gameover_terms()
    said = _said(g, monkeypatch)
    if rank:
        assert f"rank {rank}" in [caption for _, caption, _ in terms]
    total = int(_num(terms[0][0]) + _num(terms[1][0]))
    for figure, caption, op in terms[2:]:
        assert op == 'x', caption
        total = int(total * _num(figure))
    for figure, caption, _ in terms:
        assert figure.lstrip('x') in said and caption in said
    assert total == g.score and f"{g.score:,}" in said


def test_the_level_buttons_show_their_share(g, monkeypatch):
    g.open_modes()
    said = []
    real = game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    g.draw()
    for level in DIFFICULTIES:
        assert f"{level.upper()} x{DIFFICULTY[level]['score']:g}" in said


def test_the_hud_names_the_level_and_its_share_beside_the_mode(g):
    for level in DIFFICULTIES:
        g.settings['difficulty'] = level
        g.start_game(ranked=False)
        g._draw_hud(0.0)
        words = [w for name, w, _, _ in g._hud_layout.texts if name.startswith('tag_')]
        assert words[:2] == [game.MODE_INFO[g.settings['mode']][0], f"{level.upper()} x{DIFFICULTY[level]['score']:g}"]


def test_a_new_high_score_says_which_level_it_was_on(g, monkeypatch):
    g.high_score = 0
    _die_on(g, 'hard')
    said = []
    real = game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    g.draw()
    assert "NEW ROOKIE BEST ON HARD" in said


def _banner(g, monkeypatch):
    said = []
    real = game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    g.draw()
    monkeypatch.setattr(game, "text_surface", real)
    return [t for t in said if t.startswith("NEW ROOKIE BEST ON")]


def test_each_level_keeps_its_own_best_and_the_card_shows_the_level_s(g, monkeypatch):
    """Critic, round 2: one best for all three levels, so a HARD player whose best was set on NORMAL
    could play a great HARD run and see no banner.  Each level keeps its own; the overall best is
    the highest of them, and the best the card measures a run against is the level's."""
    import json
    _die_on(g, 'hard')
    hard = g.score
    assert g.high_scores == {'easy': 0, 'normal': 0, 'hard': hard} and g.high_score == hard
    assert _banner(g, monkeypatch) == ["NEW ROOKIE BEST ON HARD"]
    _die_on(g, 'normal')                                # the same run, worth less on NORMAL...
    assert g.score < hard
    assert _banner(g, monkeypatch) == ["NEW ROOKIE BEST ON NORMAL"]     # ...but NORMAL's best
    assert g.high_scores['normal'] == g.score and g.high_scores['hard'] == hard == g.high_score
    _die_on(g, 'hard')                                  # no better on HARD: no banner, HARD's best
    assert _banner(g, monkeypatch) == []
    assert f"ROOKIE BEST ON HARD  {hard:,}" in _said(g, monkeypatch)
    saved = json.loads(open(game.SAVE_FILE, encoding='utf-8').read())
    assert saved['high_score_by_level'] == g.high_scores and saved['high_score'] == hard


@pytest.mark.parametrize("history_says, gets_it", [('hard', 'hard'), (None, 'normal')])
def test_a_save_from_before_bests_by_level_keeps_its_best_on_the_level_it_was_set_on(
        tmp_path, monkeypatch, history_says, gets_it):
    """Never lose a player's best: an old save's goes to the level its run was played on, as the
    run history recorded it, and to NORMAL when nothing says."""
    import json
    save, runs = tmp_path / "v4.json", tmp_path / "runs.jsonl"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "high_score": 50_000, "total_coins": 10}))
    lines = [{"score": 12_000, "level": "easy"}, {"score": 50_000, "level": history_says}]
    runs.write_text("".join(json.dumps(r) + "\n" for r in lines if r["level"]))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    monkeypatch.setattr(game, "RUNS_FILE", str(runs))
    g = game.Game()
    assert g.high_score == 50_000
    assert g.high_scores == {lv: 50_000 if lv == gets_it else 0 for lv in DIFFICULTIES}


def test_scores_from_before_the_measured_shares_are_kept_apart(tmp_path, monkeypatch):
    import json
    assert game.SCORE_VERSION >= 4
    save = tmp_path / "v3.json"
    save.write_text(json.dumps({"score_version": 3, "high_score": 50_000, "total_coins": 10}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    g = game.Game()
    assert (g.high_score, g.legacy_high_score) == (0, 50_000)


def test_how_to_play_says_what_each_level_s_score_is_worth(g):
    scoring = next(lines for title, _, lines in g._get_guide_sections() if title == "SCORING")
    line = next(t for t in scoring if "EASY" in t and "HARD" in t)
    for level in DIFFICULTIES:
        assert f"{level.upper()} x{DIFFICULTY[level]['score']:g}" in line


# ---- the street, by level (2 January 2027) --------------------------------------------------------

def test_the_street_is_gentler_on_easy_and_harder_on_hard():
    """Gates, the Cyber Gun and bombs were the same on all three, and ended two in five of Aman's runs."""
    got = {}
    for lv in DIFFICULTIES:
        sim = _sim(lv)
        player = sim.player
        sim.cyber_gun.update(0.0, player, 0, sim.particles, sim.sound, 0)
        got[lv] = (1 / sim.world.laser_gate_chance, sim.cyber_gun.no_damage_threshold, sim.heli_bomber.drop_interval(0),
                   -sim.world.heal_every)
    for easy, normal, hard, what in zip(*(got[lv] for lv in DIFFICULTIES), ("gates", "gun", "bombs", "heals")):
        assert easy > normal > hard, (what, got) if what != "heals" else True
    assert got['normal'][:3] == (1 / game.LASER_GATE_CHANCE, game.CYBER_GUN_THRESHOLD_S, game.HELI_DROP_INTERVAL_S)


def test_a_runs_coins_are_banked_at_the_levels_share(g):
    for lv in DIFFICULTIES:
        g.settings['difficulty'] = lv
        g.start_game(ranked=False)
        bank, g.player.coins = g.total_coins, 50
        g._save()
        assert g.total_coins - bank == round(50 * DIFFICULTY[lv]['score']), lv
        assert g.player.coins == 0
