"""Adaptive difficulty as a player sees it: a setting, an explanation, a HUD readout."""

import json
from pathlib import Path

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "dda_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


@pytest.fixture
def g(shell):
    shell.dda_dir = game.DDA_RESULTS_DIR
    shell.dda_error = ""
    shell.settings = dict(game.DEFAULT_SETTINGS)
    shell._apply_settings()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    return shell


class _Spy:
    """Stands in for a pygame font and remembers every string rendered."""

    def __init__(self, font):
        self.font, self.texts = font, []

    def render(self, text, *args):
        self.texts.append(text)
        return self.font.render(text, *args)

    def size(self, text):
        return self.font.size(text)


def _play(g):
    g.start_game()
    g._countdown_start -= 10
    g.update(1 / 60)
    assert g.state == game.STATE_PLAYING


def test_it_is_off_by_default(g):
    assert game.DEFAULT_SETTINGS["adaptive_difficulty"] is False
    assert g.sim.dda is None


def test_the_setting_attaches_the_predictive_controller_and_is_saved(g):
    g.open_settings(game.STATE_MENU)
    g.settings_menu.activate("adaptive_difficulty")
    assert g.sim.dda is not None and g.sim.dda.predictor is not None
    assert g.settings_menu.buttons["adaptive_difficulty"]["text"] == "ADAPTIVE DIFFICULTY: ON"
    assert json.loads(Path(game.SAVE_FILE).read_text())["settings"]["adaptive_difficulty"] is True


def test_turning_it_off_mid_run_leaves_no_offset_behind(g):
    g.toggle_setting("adaptive_difficulty")
    _play(g)
    g.sim.dda_offset = 2.5
    g.toggle_setting("adaptive_difficulty")
    assert g.sim.dda is None and g.sim.dda_offset == 0.0
    g.update(1 / 60)
    assert g.sim.threat_difficulty == g.sim.difficulty


def test_missing_model_files_leave_it_off_with_a_reason(g, tmp_path):
    g.dda_dir = str(tmp_path)
    g.toggle_setting("adaptive_difficulty")
    assert g.sim.dda is None and g.settings["adaptive_difficulty"] is False
    assert g.dda_error.startswith("Unavailable")
    assert g.settings_menu.buttons["adaptive_difficulty"]["text"] == "ADAPTIVE DIFFICULTY: OFF"
    assert g._setting_help_lines("adaptive_difficulty")[0] == g.dda_error


def test_the_command_line_switch_uses_the_same_controller(g):
    assert g.enable_adaptive_difficulty(game.DDA_RESULTS_DIR)
    assert g.sim.dda.predictor is not None


def test_an_overmatched_player_gets_easier_threats(g):
    g.toggle_setting("adaptive_difficulty")
    _play(g)
    player = g.sim.player
    for frame in range(60 * 36):                     # hit every two seconds: ~30 a minute
        player.health = player.max_health - (1 if frame % 120 == 0 else 0)   # one pip
        player.invincible = 0
        g.update(1 / 60)
    assert g.sim.dda_offset < 0
    assert g.sim.threat_difficulty <= g.sim.difficulty


def test_the_hud_says_what_it_is_doing(g, monkeypatch):
    g.toggle_setting("adaptive_difficulty")
    _play(g)
    spy = _Spy(g.font_sm)
    monkeypatch.setattr(g, "font_sm", spy)
    g._draw_hud(0.0)
    assert "Adaptive: reading your play" in spy.texts
    g.sim.dda.tracker.frames = g.sim.dda.window_frames
    g.sim.dda_offset = -1.2
    g._draw_hud(0.0)
    assert "Adaptive: easing off (-1.2)" in spy.texts


def test_every_settings_row_explains_itself(g, monkeypatch):
    g.open_settings(game.STATE_MENU)
    spy = _Spy(g.font_sm)
    monkeypatch.setattr(g, "font_sm", spy)
    for key in g.settings_menu.buttons:
        g.settings_menu.select(key)
        g.draw()
        if key != "back":
            assert g._setting_help_lines(key) != [""], key
    shown = " ".join(spy.texts)
    band = g.dda_band()
    assert f"{band[0]:.0f}-{band[1]:.0f} hits a minute" in shown
    assert "never change" in shown


def test_the_settings_menu_still_fits_the_screen(g):
    buttons = g.settings_menu.buttons.values()
    assert max(b["rect"].bottom for b in buttons) <= game.HEIGHT - 40
    assert max(b["rect"].right for b in buttons) + 32 < game.WIDTH - 300   # room for the help panel


def test_the_guide_explains_it(g):
    sections = {title: lines for title, _, lines in g._get_guide_sections()}
    title = next(t for t in sections if t.startswith("ADAPTIVE DIFFICULTY"))
    assert any("hits a minute" in line for line in sections[title])
