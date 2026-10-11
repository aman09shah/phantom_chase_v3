"""Adaptive difficulty as a player sees it: a mode, an explanation, a HUD readout."""

import json
from pathlib import Path

import pytest

from phantom.headless import game
from phantom.players.archetypes import make_player
from phantom.seeding import set_seed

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


def _play(g, seed=None):
    """Start a run.  Given a *seed*, the same one every time.

    An unranked run draws its level from the global random stream, so without a seed
    a test plays whatever level the tests that ran before it happened to leave the
    stream pointing at.
    """
    if seed is not None:
        set_seed(seed)
    g.start_game()
    g._countdown_start -= 10
    g.update(1 / 60)
    assert g.state == game.STATE_PLAYING


def _drive(g, monkeypatch, style="cautious", seed=3):
    """Hand the controls to a scripted player; returns the frame counter it reads.

    A player that presses nothing runs straight into the first pit, and a pit kills
    whatever a test does to the health bar.  These are the same archetypes the
    research harness drives, and their randomness is their own, so they cannot shift
    the level out from under the seed above.
    """
    policy, clock = make_player(style, seed), [0]
    monkeypatch.setattr(g.input, "game_keys", lambda raw: policy(g.sim, clock[0]))
    return clock


def test_it_is_off_by_default(g):
    assert game.DEFAULT_SETTINGS["mode"] == "rookie"
    assert g.sim.dda is None


# ---- the band, and which way it can move -------------------------------------------------

def test_the_game_steers_to_its_own_band_not_the_study_s(g):
    """The study fitted its band on simulated players; this game is played with armour."""
    g.play_mode("adaptive")
    assert (g.sim.dda.low, g.sim.dda.high) == (game.DDA_BAND["low"], game.DDA_BAND["high"])
    fitted = json.loads((Path(game.DDA_RESULTS_DIR) / "skill.json").read_text())["flow_band"]
    assert g.sim.dda.high < fitted["low"]           # the whole shipped band sits under it


def test_a_real_run_that_ended_in_death_no_longer_reads_as_too_easy(g):
    # 11 pips in 114 seconds, the run the Phantom caught and killed.  The study's band
    # called that "too few hits, push harder" and drove the offset to its ceiling.
    rate = 11 / (114 / 60)
    g.play_mode("adaptive")
    assert g.sim.dda.low <= rate <= g.sim.dda.high


def test_easing_is_quicker_than_hardening(g):
    """A bored player has time; an overwhelmed one is dying while the correction creeps in."""
    g.play_mode("adaptive")
    assert g.sim.dda.ease_gain > g.sim.dda.gain


def test_too_many_hits_now_eases_before_a_player_could_die_of_them(g):
    g.play_mode("adaptive")
    dda = g.sim.dda
    dda.seed(4.0)
    over = dda.high + 2.0                            # being hit a little too often
    seconds = 0
    while dda.value > 0 and seconds < 600:
        dda._correct(over, dda.gain, dda.ease_gain)
        seconds += 1
    pips, life = 10, 10 / over * 60
    assert seconds < life, f"{seconds}s to ease, {life:.0f}s of life at {over:.1f} hits/min"


# ---- what one run tells the next ----------------------------------------------------------

def test_a_run_that_ended_early_leaves_the_next_one_easier(g):
    g.play_mode("adaptive")
    g.dda_skill = 0.0
    g.sim.dda.seed(0.0)
    g.game_time = game.DDA_SHORT_RUN_S - 1
    g._carry_dda_skill()
    assert g.dda_skill == -game.DDA_DEATH_NUDGE


def test_a_long_run_carries_part_of_what_it_learned(g):
    g.play_mode("adaptive")
    g.sim.dda.seed(4.0)
    g.game_time = game.DDA_SHORT_RUN_S + 120
    g._carry_dda_skill()
    assert g.dda_skill == pytest.approx(game.DDA_CARRY * 4.0)


def test_the_next_run_starts_from_it_instead_of_zero(g):
    """reset() clears the run, which is right, and the player with it, which is not."""
    g.play_mode("adaptive")
    g.dda_skill = -2.0
    _play(g)
    assert g.sim.dda.value == -2.0 and g.sim.dda_offset == -2.0


def test_a_daily_run_teaches_nothing_because_it_is_the_same_for_everyone(g):
    g.play_mode("adaptive")
    g.dda_skill = 1.5
    g.ranked = True
    g.game_time = 1.0
    g._carry_dda_skill()
    assert g.dda_skill == 1.5
    g.ranked = False


def test_what_the_runs_taught_survives_the_save(g):
    g.play_mode("adaptive")
    g.dda_skill = -1.75
    g._save(bank_coins=False)
    assert json.loads(Path(game.SAVE_FILE).read_text())["dda_skill"] == -1.75


def test_adaptive_mode_attaches_the_predictive_controller_and_is_saved(g):
    g.open_modes()
    g.play_mode("adaptive")
    assert g.sim.dda is not None and g.sim.dda.predictor is not None
    assert g.state == game.STATE_PLAYING
    assert json.loads(Path(game.SAVE_FILE).read_text())["settings"]["mode"] == "adaptive"


def test_a_save_from_before_modes_keeps_adaptive_on(g):
    g.settings["adaptive_difficulty"] = True
    g.settings.pop("mode")
    g._save(bank_coins=False)
    assert game.Game().settings["mode"] == "adaptive"


def test_leaving_it_mid_run_leaves_no_offset_behind(g):
    g.set_mode("adaptive")
    _play(g)
    g.sim.dda_offset = 2.5
    g.set_mode("rookie")
    assert g.sim.dda is None and g.sim.dda_offset == 0.0
    g.update(1 / 60)
    assert g.sim.threat_difficulty == g.sim.difficulty


def test_missing_model_files_leave_it_off_with_a_reason(g, tmp_path):
    g.dda_dir = str(tmp_path)
    assert g.mode_unavailable("adaptive")                 # the card says why, and cannot be played
    g.set_mode("adaptive")
    assert g.sim.dda is None and g.settings["mode"] == "rookie"
    assert g.dda_error.startswith("Unavailable")
    assert g._setting_help_lines("adaptive_difficulty")[0] == g.dda_error


def test_the_command_line_switch_uses_the_same_controller(g):
    assert g.enable_adaptive_difficulty(game.DDA_RESULTS_DIR)
    assert g.sim.dda.predictor is not None


def test_an_overmatched_player_gets_easier_threats(g, monkeypatch):
    """Thirty hits a minute is three times the band: the threats have to back off.

    The controller needs a full thirty-second window before it measures anything, so
    the run has to last.  This used to be played by nobody -- no key was ever pressed
    -- and about one level in thirteen dropped that idle player into a pit inside
    thirty seconds.  The run ended, the window never closed, the offset stayed at
    zero, and the test failed for a reason that had nothing to do with difficulty.
    Hence both the seed and the scripted player, and hence the first assertion below,
    which says so out loud if it ever happens again.
    """
    g.set_mode("adaptive")
    _play(g, seed=0)
    clock = _drive(g, monkeypatch)
    player = g.sim.player
    for frame in range(60 * 36):                     # hit every two seconds: ~30 a minute
        clock[0] = frame
        player.health = player.max_health - (1 if frame % 120 == 0 else 0)   # one pip
        player.invincible = 0
        g.update(1 / 60)
    assert g.state == game.STATE_PLAYING, "the run ended early, so the window never closed"
    assert g.sim.dda.tracker.frames >= g.sim.dda.window_frames
    assert g.sim.dda_offset < 0
    assert g.sim.threat_difficulty <= g.sim.difficulty


def test_the_hud_says_what_it_is_doing(g, monkeypatch):
    g.set_mode("adaptive")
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
    assert "adaptive_difficulty" not in g.settings_menu.buttons      # a mode now, chosen on PLAY


def test_the_settings_menu_still_fits_the_screen(g):
    buttons = g.settings_menu.buttons.values()
    assert max(b["rect"].bottom for b in buttons) <= game.HEIGHT - 40
    assert max(b["rect"].right for b in buttons) + 32 < game.WIDTH - 300   # room for the help panel


def test_the_guide_explains_it(g):
    sections = {title: lines for title, _, lines in g._get_guide_sections()}
    title = next(t for t in sections if t.startswith("ADAPTIVE MODE"))
    band = g.dda_band()
    assert any(f"{band[0]:.0f}-{band[1]:.0f} hits a minute" in line for line in sections[title])
    assert any("never change" in line for line in sections[title])
