"""PLAY names the modes: Rookie (scripted), Hunter (learned), Adaptive (follows you)."""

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


def test_an_unavailable_mode_is_shown_but_cannot_be_chosen(g, tmp_path):
    g.dda_dir = str(tmp_path)                       # as in a build without the adaptive results
    g.open_modes()
    assert g.mode_unavailable("adaptive")
    for _ in range(4):
        g.handle_event(key(pg.K_RIGHT))
        assert g._mode_choice != "adaptive"
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._mode_cards()["adaptive"].center))
    assert g.state == game.STATE_MODES
    g.draw()


def test_the_browser_build_says_why(g, monkeypatch, tmp_path):
    monkeypatch.setattr(game, "WEB", True)
    g.dda_dir = str(tmp_path / "absent")
    assert g.mode_unavailable("adaptive") == "Not in the browser version yet"


def test_each_mode_keeps_its_own_best(g):
    for mode, metres in (("rookie", 300), ("hunter", 180), ("rookie", 250)):
        g.set_mode(mode)
        g.start_game()
        g.player.distance = metres * game.PX_PER_M
        g._record_run()
    assert g.stats["best_by_mode"] == {"rookie": 300, "hunter": 180}


def test_the_hud_names_the_mode(g):
    for mode in game.MODES:
        g.settings["mode"] = mode
        g.start_game()
        g._draw_hud(0.0)
