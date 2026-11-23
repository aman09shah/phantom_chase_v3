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


def _loaded(monkeypatch, tmp_path, settings):
    """A Game started on a save written by an earlier version, with *settings* in it."""
    save = tmp_path / "old_save.json"
    save.write_text(json.dumps({"settings": settings}), encoding="utf-8")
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


def test_the_hud_names_the_mode(g):
    for mode in game.MODES:
        g.settings["mode"] = mode
        g.start_game()
        g._draw_hud(0.0)


# ---- the arrival: the menu's chase becomes the run (a mode), the drop-in (the tutorial) -------

def _frames(g, n):
    for _ in range(n):
        g.advance(game.Game.STEP)


def test_choosing_a_mode_opens_on_the_menus_chase_and_a_retry_does_not(g):
    """Starting from the menu is an arrival; starting again after a death is not."""
    g.play_mode("rookie")
    assert g.state == game.STATE_PLAYING and g._flow == game.Game.FLOW_FRAMES and g._runin == 0
    g.start_game()                                   # the retry path
    assert g._flow == 0 and g._runin == 0


@pytest.mark.parametrize("arrive, frames", [("mode", "FLOW_FRAMES"), ("tutorial", "RUNIN_FRAMES")])
def test_the_world_holds_still_while_the_run_arrives(g, arrive, frames):
    """No distance, no clock, and the body never leaves the spot the run starts from:
    only the drawing travels, so nothing can reach it and nothing is scored."""
    g.play_mode("rookie") if arrive == "mode" else g.start_tutorial()
    x, y, clock = g.player.world_x, g.player.y, g.game_time
    _frames(g, getattr(game.Game, frames) - 1)
    assert (g.player.world_x, g.player.y, g.game_time) == (x, y, clock)
    _frames(g, 30)
    assert g.game_time > clock and g.player.world_x > x      # and then it is a run


def _menu_chase_at(g, t):
    """Where the menu draws the droid and the Phantom at time *t*: feet and scale of each."""
    m = g.menu
    rx = int(game.WIDTH * m.MENU_CHASE_X)
    px = rx - m.MENU_GAP_PX - int(70 * (1 + game.math.sin(t * 0.5)))
    return ((rx, m.MENU_STREET), m.MENU_PLAYER_SPRITE), ((px, m.MENU_STREET), m.MENU_SPRITE)


def test_the_shot_starts_as_the_menus_chase_and_ends_as_the_runs_first_frame(g):
    """The droid and the Phantom are where the menu had them, at the menu's size, when the
    run is chosen, and where the run has them, at the run's size, when it starts."""
    g.play_mode("rookie")
    t = 12.5
    droid, phantom = g.flow_cast(0, t)
    want_droid, want_phantom = _menu_chase_at(g, t)
    assert droid[1] == pytest.approx(want_droid[1]) and phantom[1] == pytest.approx(want_phantom[1])
    assert droid[0] == pytest.approx(want_droid[0]) and phantom[0] == pytest.approx(want_phantom[0])
    droid, phantom = g.flow_cast(game.Game.FLOW_FRAMES, t)
    cam = g.camera.get_x()
    assert (*droid[0], droid[1]) == pytest.approx((g.player.world_x - cam, g.player.y, 1.0))
    assert (*phantom[0], phantom[1]) == pytest.approx((g.enemy.world_x - cam, g.enemy.y, 1.0))


def test_the_shot_only_ever_pulls_back(g):
    """From the menu's close shot to the run's wider one, never back in, and on the run's
    framing exactly at the end."""
    g.play_mode("rookie")
    scales = [g.flow_cast(f, 3.0)[0][1] for f in range(game.Game.FLOW_FRAMES + 1)]
    assert scales == sorted(scales, reverse=True)
    assert scales[0] == g.menu.MENU_PLAYER_SPRITE and scales[-1] == 1.0


def test_the_street_speeds_up_from_the_menus_pace_to_the_runs(g):
    """Under the shot the road goes by at the menu's street speed on the screen when it
    starts, and at the run's own pace when the run takes over, so neither is a jolt."""
    g.play_mode("rookie")
    m = g.menu
    assert g.flow_pace(0) * m.MENU_PLAYER_SPRITE * game.FPS == pytest.approx(m.MENU_SCROLL)
    x = g.player.world_x
    _frames(g, game.Game.FLOW_FRAMES + 1)            # the shot, then the run's first step
    assert g.player.world_x - x == pytest.approx(g.flow_pace(game.Game.FLOW_FRAMES), rel=0.01)


def test_every_frame_of_the_shot_draws(g):
    g.open_modes()
    g.draw()
    g.play_mode("rookie")
    for _ in range(game.Game.FLOW_FRAMES + 2):
        g.draw()
        _frames(g, 1)
    assert g._flow == 0


def test_it_falls_from_above_and_behind_and_lands_exactly_where_the_run_starts(g):
    g.start_tutorial()
    first = g._runin_offset()
    assert first[0] < -100 and first[1] < -300               # up and to the left
    heights = []
    for _ in range(game.Game.RUNIN_FALL):
        heights.append(g._runin_offset()[1])
        _frames(g, 1)
    assert heights == sorted(heights)                        # only ever coming down
    assert g._runin_offset() == (0.0, 0.0)                   # landed, on the spot


def test_chase_lands_as_the_world_starts_not_over_the_shot(g):
    """CHASE! runs on the run's clock, which the shot holds: it lands as the world starts.
    Until then the Phantom is the shot's to draw, not the run's."""
    g.play_mode("rookie")
    shown = []
    real = game.text_surface

    def spy(text, *a, **k):
        shown.append(text)
        return real(text, *a, **k)

    game.text_surface = spy
    try:
        _frames(g, game.Game.FLOW_FRAMES - 2)
        assert g._phantom_hidden()
        g.draw()
        assert "CHASE!" not in shown
        _frames(g, 10)                                       # the shot ends, the world starts
        assert not g._phantom_hidden()
        shown.clear(); g.draw()
        assert "CHASE!" in shown
    finally:
        game.text_surface = real


def test_every_frame_of_the_drop_in_draws(g):
    g.start_tutorial()
    for _ in range(game.Game.RUNIN_FRAMES + 2):
        g.draw()
        _frames(g, 1)


# ---- the TUTORIAL card, under Rookie's ----------------------------------------------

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


@pytest.mark.parametrize("arrive", ["mode", "tutorial"])
def test_the_arrival_does_not_shake_the_screen_or_move_the_camera(g, arrive):
    """The drop-in jolted the camera twice in the second before CHASE!, and Aman flagged the
    screen shake just before the chase starts.  (Now nothing shakes the screen at all:
    tests/test_display_and_shake.py.)  The shot's pull-back is drawn, never the camera's."""
    g.play_mode("rookie") if arrive == "mode" else g.start_tutorial()
    x = g.camera.x
    for _ in range(game.Game.RUNIN_FRAMES):
        g.draw()
        _frames(g, 1)
        assert g.camera.get_x() == g.camera.x
        if g._flow or g._runin:
            assert g.camera.x == x
