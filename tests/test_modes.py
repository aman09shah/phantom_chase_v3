"""PLAY names the modes: Rookie (scripted) and Hunter (learned)."""

import json

import pytest

from phantom.headless import game
from phantom_chase.hunter import HunterController

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.stats["runs"] = 1             # not a new player, whom PLAY points at the tutorial
    return shell


def key(k):
    return pg.event.Event(pg.KEYDOWN, key=k, mod=0, unicode="", scancode=0)


def test_play_opens_the_choice_with_the_last_mode_picked(g):
    g.set_mode("hunter")
    g.menu.activate("play")
    assert g.state == game.STATE_MODES and g._mode_choice == "hunter"
    g.draw()


def test_arrows_choose_and_enter_runs(g):
    g.open_modes()
    g.handle_event(key(pg.K_RIGHT))
    assert g._mode_choice == "hunter"
    g.handle_event(key(pg.K_RETURN))
    assert g.state == game.STATE_PLAYING
    assert isinstance(g.enemy.controller, HunterController)
    assert game.Game().settings["mode"] == "hunter"          # remembered for next time


def test_clicking_a_card_runs_it(g):
    g.open_modes()
    card = g._mode_cards()["rookie"]
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=card.center))
    assert g.state == game.STATE_PLAYING and g.settings["mode"] == "rookie"


def test_escape_goes_back(g):
    g.open_modes()
    g.handle_event(key(pg.K_ESCAPE))
    assert g.state == game.STATE_MENU


def test_there_are_two_modes():
    assert game.MODES == ("rookie", "hunter")


def _loaded(monkeypatch, tmp_path, settings, **rest):
    """A Game started on a save written by an earlier version, with *settings* in it."""
    save = tmp_path / "old_save.json"
    save.write_text(json.dumps({"settings": settings, **rest}), encoding="utf-8")
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    return game.Game()


def test_an_adaptive_save_loads_on_rookie(monkeypatch, tmp_path):
    """1.8.x saved the mode it was last played in, and Adaptive was one of them."""
    shell = _loaded(monkeypatch, tmp_path, {"mode": "adaptive"})
    assert shell.settings["mode"] == "rookie"
    assert shell.sim.controller_factory is None              # the scripted Phantom


def test_an_old_adaptive_flag_loads_on_rookie(monkeypatch, tmp_path):
    """Before modes, Adaptive was an on/off setting: a save from then carries the flag."""
    shell = _loaded(monkeypatch, tmp_path, {"adaptive_difficulty": True})
    assert shell.settings["mode"] == "rookie"
    assert "adaptive_difficulty" not in shell.settings
    shell._save(bank_coins=False)
    assert "adaptive_difficulty" not in json.loads((tmp_path / "old_save.json").read_text())["settings"]


def test_each_mode_keeps_its_own_best(g):
    for mode, metres in (("rookie", 300), ("hunter", 180), ("rookie", 250)):
        g.set_mode(mode)
        g.start_game()
        g.player.distance = metres * game.PX_PER_M
        g._record_run()
    assert g.stats["best_by_mode"] == {"rookie": 300, "hunter": 180}


def _run(g, mode, level, metres):
    g.set_mode(mode)
    g.set_difficulty(level)
    g.start_game()
    g.player.distance = metres * game.PX_PER_M
    g._record_run()


def test_each_difficulty_keeps_its_own_best_distance(g):
    """They were one number, so a best could not be told from another's: HARD's post stood where EASY's run ended."""
    for level, metres in (("easy", 900), ("hard", 200), ("easy", 500)):
        _run(g, "rookie", level, metres)
    _run(g, "hunter", "hard", 120)
    g.start_game(ranked=True)                   # the Daily's chaser is its own, whichever mode was last picked
    g.player.distance = 9000 * game.PX_PER_M
    g._record_run()
    assert g.stats["best_by_level"] == {"rookie": {"easy": 900, "hard": 200}, "hunter": {"hard": 120}}
    assert [g.best_metres("rookie", lv) for lv in game.DIFFICULTIES] == [900, 0, 200]
    assert g.best_metres("hunter", "easy") == 0


def test_rookie_and_hunter_keep_their_own_best_scores(g):
    """One best a difficulty stood for both, and a Hunter run was held to the Rookie's."""
    for mode, score, new in (("rookie", 5000, True), ("hunter", 900, True), ("hunter", 800, False), ("rookie", 4000, False)):
        g.set_mode(mode)
        g.start_game()
        g.sim.score = score
        g._game_over()
        assert g._new_high_score is new, (mode, score)
    assert g.stats["best_score"] == {"rookie": {"normal": 5000}, "hunter": {"normal": 900}}
    assert g.high_scores["normal"] == 5000


def test_a_save_from_before_gives_its_best_distances_to_the_levels_they_were_run_on(monkeypatch, tmp_path):
    runs = [dict(mode="rookie", level="easy", distance_m=700), dict(mode="rookie", level="hard", distance_m=300),
            dict(mode="rookie", distance_m=450),                                    # before there were levels: NORMAL
            dict(mode="hunter", level="hard", distance_m=5000),                     # before the progress was reset
            dict(mode="daily", ranked=True, level="normal", distance_m=650)]
    monkeypatch.setattr(game.history, "read", lambda *a, **k: runs)
    shell = _loaded(monkeypatch, tmp_path, {"mode": "rookie"}, stats={"runs": 9, "best_by_mode": {"rookie": 700, "hunter": 800}})
    assert shell.stats["best_by_level"] == {"rookie": {"easy": 700, "hard": 300, "normal": 450}, "hunter": {"normal": 800}}


def test_the_hud_names_the_mode(g):
    for mode in game.MODES:
        g.settings["mode"] = mode
        g.start_game()
        g._draw_hud(0.0)


# ---- the drop-in ------------------------------------------------------------------------

def _frames(g, n):
    for _ in range(n):
        g.advance(game.Game.STEP)


def test_choosing_a_mode_opens_with_the_drop_in_and_a_retry_does_not(g):
    """Starting from the menu is an arrival; starting again after a death is not."""
    g.play_mode("rookie")
    assert g.state == game.STATE_PLAYING and g._runin == game.Game.RUNIN_FRAMES
    g.start_game()                                   # the retry path
    assert g._runin == 0


def test_the_world_holds_still_while_the_droid_drops_in(g):
    """No distance, no clock, and the body never leaves the spot the run starts from:
    only the drawing travels, so nothing can reach it and nothing is scored."""
    g.play_mode("rookie")
    x, y, clock = g.player.world_x, g.player.y, g.game_time
    _frames(g, game.Game.RUNIN_FRAMES - 1)
    assert (g.player.world_x, g.player.y, g.game_time) == (x, y, clock)
    _frames(g, 30)
    assert g.game_time > clock and g.player.world_x > x      # and then it is a run


def test_it_falls_from_above_and_behind_and_lands_exactly_where_the_run_starts(g):
    g.play_mode("rookie")
    first = g._runin_offset()
    assert first[0] < -100 and first[1] < -300               # up and to the left
    heights = []
    for _ in range(game.Game.RUNIN_FALL):
        heights.append(g._runin_offset()[1])
        _frames(g, 1)
    assert heights == sorted(heights)                        # only ever coming down
    assert g._runin_offset() == (0.0, 0.0)                   # landed, on the spot


def test_you_arrive_then_it_arrives_then_chase(g):
    """With the Phantom already standing there you saw the threat before yourself,
    and CHASE! sat over the whole drop because the clock it runs on was held."""
    g.play_mode("rookie")
    shown = []
    real = game.text_surface

    def spy(text, *a, **k):
        shown.append(text)
        return real(text, *a, **k)

    game.text_surface = spy
    try:
        _frames(g, game.Game.RUNIN_PHANTOM - 2)
        assert g._phantom_hidden()
        g.draw()
        assert "CHASE!" not in shown
        _frames(g, 4)
        assert not g._phantom_hidden()                       # it has come for you
        shown.clear(); g.draw()
        assert "CHASE!" not in shown                         # ...but the world has not started
        _frames(g, g._runin + 10)                            # the drop ends, the world starts
        shown.clear(); g.draw()
        assert "CHASE!" in shown
    finally:
        game.text_surface = real


def test_every_frame_of_the_drop_in_draws(g):
    g.play_mode("rookie")
    for _ in range(game.Game.RUNIN_FRAMES + 2):
        g.draw()
        _frames(g, 1)


# ---- the TUTORIAL card, under Rookie's ----------------------------------------------

def test_a_new_player_is_offered_the_tutorial_until_they_have_run_or_done_it(g):
    g.stats["runs"], g.tutorial_done = 0, False
    g.open_modes()
    assert g._mode_choice == "tutorial"
    g.stats["runs"] = 1
    g.open_modes()
    assert g._mode_choice == g.settings["mode"]
    g.stats["runs"], g.tutorial_done = 0, True
    g.open_modes()
    assert g._mode_choice == g.settings["mode"]


def test_only_the_tutorial_says_to_start_there():
    assert not any("start here" in " ".join([tag, *lines]).lower() for _, _, tag, lines in game.MODE_INFO.values())


def test_the_hunters_card_does_not_say_it_learns():
    """It was trained before it shipped and never changes: hunter.py's weights are frozen."""
    _, _, tag, lines = game.MODE_INFO["hunter"]
    assert "learn" not in " ".join([tag, *lines]).lower()


def test_the_tutorial_is_a_card_under_rookie_and_the_daily_run_one_under_hunter(g):
    tut, cards, daily = g._tutorial_tile(), g._mode_cards(), g._daily_tile()
    assert tut.size == cards["rookie"].size and tut.x == cards["rookie"].x
    assert tut.top > cards["rookie"].bottom
    assert daily.size == cards["hunter"].size and daily.x == cards["hunter"].x and daily.top == tut.top
    assert tut.bottom <= game.HEIGHT - 56


def test_down_reaches_the_tutorial_and_up_goes_back(g):
    g.open_modes()
    g._choose_mode("rookie")
    g.handle_event(key(pg.K_DOWN))
    assert g._mode_choice == "tutorial"                     # the card under the one it came down from
    g.handle_event(key(pg.K_UP))
    assert g._mode_choice == "rookie"


def test_enter_on_the_bar_starts_the_tutorial(g):
    g.open_modes()
    g.handle_event(key(pg.K_DOWN))
    g.handle_event(key(pg.K_RETURN))
    assert g.state == game.STATE_PLAYING and g.tutorial
    assert g.settings["mode"] == "rookie"                   # choosing the tutorial is not choosing a mode


def test_clicking_the_bar_starts_the_tutorial(g):
    g.open_modes()
    g.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=g._tutorial_tile().center, rel=(0, 0), buttons=(0, 0, 0)))
    assert g._mode_choice == "tutorial"
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._tutorial_tile().center))
    assert g.state == game.STATE_PLAYING and g.tutorial


def test_a_pad_reaches_and_starts_the_tutorial(g):
    g.open_modes()
    g.handle_event(pg.event.Event(pg.JOYHATMOTION, value=(0, -1), instance_id=0, joy=0, hat=0))
    assert g._mode_choice == "tutorial"
    g.handle_event(pg.event.Event(pg.JOYBUTTONDOWN, button=0, instance_id=0, joy=0))
    assert g.state == game.STATE_PLAYING and g.tutorial


def test_card_text_still_fits_the_shorter_cards(g):
    """The last line of the longest description ends above the card's footer."""
    for mode, rect in g._mode_cards().items():
        lines = game.MODE_INFO[mode][3]
        last_bottom = rect.y + g.CARD_LINES_TOP + 28 * (len(lines) - 1) + game.get_font(26).get_height()
        assert last_bottom < rect.bottom - g.CARD_FOOT_UP, mode


def test_the_mode_screen_draws_with_the_bar_chosen_and_done(g):
    g.open_modes()
    g._mode_choice = "tutorial"
    g.draw()
    g.tutorial_done = True
    g.draw()


def test_the_drop_in_does_not_shake_the_screen(g):
    """It jolted the camera twice in the second before CHASE!, as the droid landed and as the
    Phantom tore in, and Aman flagged the screen shake just before the chase starts.  (Now
    nothing shakes the screen at all: tests/test_display_and_shake.py.)"""
    g.play_mode("rookie")
    for _ in range(game.Game.RUNIN_FRAMES):
        _frames(g, 1)
        assert g.camera.get_x() == g.camera.x
