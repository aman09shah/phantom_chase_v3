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


# ---- the TUTORIAL bar, under the three cards ---------------------------------------

def test_the_tutorial_is_a_card_under_rookie_and_the_missions_take_the_other_two(g):
    tut, cards, block = g._tutorial_tile(), g._mode_cards(), g._missions_block()
    assert tut.size == cards["rookie"].size and tut.x == cards["rookie"].x
    assert tut.top > cards["rookie"].bottom
    assert block.left == cards["hunter"].left and block.right == cards["adaptive"].right
    assert block.top == tut.top and block.bottom == tut.bottom
    assert tut.bottom <= game.HEIGHT - 56


def test_down_reaches_the_tutorial_and_up_goes_back(g):
    g.open_modes()
    g.handle_event(key(pg.K_RIGHT))
    g.handle_event(key(pg.K_DOWN))
    assert g._mode_choice == "tutorial"
    g.handle_event(key(pg.K_LEFT))                          # sideways on the bar does nothing
    assert g._mode_choice == "tutorial"
    g.handle_event(key(pg.K_UP))
    assert g._mode_choice == "hunter"                       # the card it came down from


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
