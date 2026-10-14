"""The overlay menus -- pause, settings, controls, the tutorial's end card -- in the main
menu's language: a column down the left, a heading over a rule, the list as labels with a
bar, a strip of keys along the bottom, and the world left alone on the right.

They were stacks of identical outlined boxes down the middle of the screen, the look the
main menu had left behind, so the game read as two games.
"""

import pytest

from phantom.headless import game

pg = game.pygame
MenuSystem = game.MenuSystem


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "overlays_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


def _overlays(g):
    return {"pause": g.pause_menu, "tutorial pause": g.tutorial_pause_menu,
            "tutorial end": g.tutorial_end_menu, "settings": g.settings_menu,
            "controls": g.controls_menu, "controller": g.pad_menu}


def test_every_overlay_is_a_column_down_the_left_like_the_main_menu(shell):
    for name, menu in _overlays(shell).items():
        assert menu.column, name
        for key, btn in menu.buttons.items():
            assert btn["rect"].x == MenuSystem.MENU_LEFT, (name, key, btn["rect"])
            assert btn["rect"].top >= MenuSystem.COL_RULE_Y + 30, (name, key)   # under the small print


def test_a_setting_reads_as_its_name_and_its_value():
    assert MenuSystem.split_label("SOUND: ON") == ("SOUND", "ON")
    assert MenuSystem.split_label("QUALITY: BALANCED 1280x720") == ("QUALITY", "BALANCED 1280x720")
    assert MenuSystem.split_label("RESET PROGRESS") == ("RESET PROGRESS", None)


def test_the_key_strip_names_keys_on_a_keyboard_and_buttons_on_a_pad(shell):
    shell.input.last_device = "keyboard"
    keys = dict(shell.overlay_keys(game.STATE_SETTINGS))
    assert keys["ENTER"] == "SELECT" and "ESC" in keys and "LEFT / RIGHT" in keys
    shell.input.last_device = "pad"
    family = shell.input.pad_family()
    keys = dict(shell.overlay_keys(game.STATE_PAUSED))
    assert keys[game.pad.label("a", family)] == "SELECT"
    assert keys[game.pad.label("b", family)] == "RESUME"         # B on the pause menu goes back to the run
    shell.input.last_device = "keyboard"


@pytest.mark.parametrize("state", [game.STATE_PAUSED, game.STATE_SETTINGS, game.STATE_CONTROLS,
                                   game.STATE_TUTORIAL_END])
def test_every_overlay_says_how_to_leave_it(shell, state):
    assert any(what in ("BACK", "RESUME", "MAIN MENU") for _, what in shell.overlay_keys(state))


def test_the_settings_help_sits_beside_the_list_not_on_it(shell):
    rows = [b["rect"] for b in shell.settings_menu.buttons.values()]
    assert shell.SETTING_HELP_X >= max(r.right for r in rows) + 24


def test_the_end_cards_buttons_are_rows_with_their_keys(shell):
    """The game-over and continue cards' boxes go too: a label, a bar and the key that does it."""
    shell.start_game()
    shell.state = game.STATE_GAME_OVER
    shell.draw()
    assert set(shell._gameover_buttons) == {"again", "menu"}
    assert shell.GAMEOVER_KEYS == {"again": "SPACE", "menu": "ESC"}
    shell.revives = 1
    shell.state = game.STATE_CONTINUE
    shell.continue_timer = 5
    shell.draw()
    assert shell._continue_yes_rect.right < shell._continue_no_rect.left


def test_settings_from_a_pause_closes_up_where_reset_was(shell):
    """Erasing progress is not offered mid-run; its row is hidden, and left a hole above BACK."""
    shell.open_settings(game.STATE_PAUSED)
    rows = shell.settings_menu.buttons
    assert rows["reset"]["hidden"]
    assert rows["back"]["rect"].top == rows["controls"]["rect"].bottom + MenuSystem.COL_TIGHT_GAP
    shell.open_settings(game.STATE_MENU)
    assert rows["back"]["rect"].top == rows["reset"]["rect"].bottom + MenuSystem.COL_TIGHT_GAP


def test_the_pause_caption_keeps_its_metres_lower_case(shell):
    shell.start_game()
    assert shell._pause_caption().split()[1] == "m"


def _brightness(points):
    return sum(sum(game.screen.get_at(pt)[:3]) for pt in points)


def test_the_paused_run_is_dimmed_behind_the_menu(shell):
    """The pause menu was laid straight over the run with nothing between: on the right of the
    screen it read as no pause at all.  The run stays visible, but held back."""
    shell.start_game()
    shell._countdown_start -= 10
    for _ in range(120):
        shell.update(1 / 60)
    points = [(x, y) for x in range(760, 1240, 60) for y in range(100, 600, 70)]
    shell._draw_game(live=False)
    running = _brightness(points)
    shell.state = game.STATE_PAUSED
    shell.draw()
    paused = _brightness(points)
    assert paused < running * 0.65, f"the run behind the pause kept {paused / running:.0%} of its light"
    assert paused > running * 0.25, "but it should still be there to see"
    shell.open_settings(game.STATE_PAUSED)                   # and the screens opened from it
    shell.draw()
    assert _brightness(points) < running * 0.65
    shell.close_settings()
