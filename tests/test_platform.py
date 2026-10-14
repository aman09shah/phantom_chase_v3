"""Platform polish: volumes, fullscreen, key bindings, gamepads, progress reset, timers."""

import json
from pathlib import Path

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "platform_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


@pytest.fixture
def g(shell):
    shell.settings = dict(game.DEFAULT_SETTINGS)
    shell.input.bindings = dict(game.DEFAULT_BINDINGS)
    shell.input.joysticks.clear()
    shell._apply_settings()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    return shell


def _key(menu, key):
    return menu.handle_event(pg.event.Event(pg.KEYDOWN, key=key))


class Pressed(dict):
    """A ``pygame.key.get_pressed()`` stand-in holding just the keys given."""

    def __init__(self, *keys):
        super().__init__((k, True) for k in keys)

    def __missing__(self, key):
        return False


class FakePad:
    def __init__(self, buttons=(), hat=(0, 0), axes=(0.0,) * 6):
        self.buttons, self.hat, self.axes = set(buttons), hat, list(axes)

    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return len(self.axes)
    def get_axis(self, i): return self.axes[i]


# ---- audio and display -----------------------------------------------------------

def test_volume_steps_with_left_and_right_and_is_saved(g):
    g.open_settings(game.STATE_MENU)
    g.settings_menu.select("music_volume")
    _key(g.settings_menu, pg.K_LEFT)
    _key(g.settings_menu, pg.K_LEFT)
    assert g.settings["music_volume"] == 50
    assert g.settings_menu.buttons["music_volume"]["text"] == "MUSIC: 50%"
    assert g.sound.music_volume == pytest.approx(0.5)
    for _ in range(5):
        _key(g.settings_menu, pg.K_RIGHT)
    assert g.settings["music_volume"] == 100                    # clamped
    g.settings_menu.activate("sfx_volume")                       # ENTER steps up and wraps
    assert g.settings["sfx_volume"] == 0
    assert json.loads(Path(game.SAVE_FILE).read_text())["settings"]["sfx_volume"] == 0


def test_fullscreen_toggles_without_breaking_a_headless_display(g):
    g.toggle_setting("fullscreen")
    assert game.screen.get_size() == (game.WIDTH, game.HEIGHT)
    g.draw()
    g.toggle_setting("fullscreen")
    assert g.settings["fullscreen"] is False


# ---- key bindings ----------------------------------------------------------------------

def test_a_rebound_key_drives_the_key_the_simulation_reads(g):
    g.open_controls()
    g.start_rebind("jump")
    assert g.controls_menu.buttons["jump"]["text"] == "JUMP: PRESS A KEY"
    g.finish_rebind(pg.K_z)
    assert g.input.bindings["jump"] == pg.K_z
    assert g.controls_menu.buttons["jump"]["text"] == "JUMP: Z"
    keys = g.input.game_keys(Pressed(pg.K_z))
    assert keys[pg.K_SPACE] and not keys[pg.K_f]
    assert not g.input.game_keys(Pressed(pg.K_SPACE))[pg.K_SPACE]
    assert g.input.game_keys(Pressed(pg.K_UP))[pg.K_SPACE]        # the alternates still jump
    g.draw()


def test_taking_another_actions_key_swaps_the_two(g):
    assert g.input.rebind("jump", pg.K_f)
    assert (g.input.bindings["jump"], g.input.bindings["shoot"]) == (pg.K_f, pg.K_SPACE)


def test_menu_pause_and_sound_keys_cannot_be_taken(g):
    g.open_controls()
    g.start_rebind("dash")
    g.finish_rebind(pg.K_p)
    assert g.input.bindings["dash"] == pg.K_LSHIFT
    assert g._controls_message


def test_escape_cancels_a_rebind(g):
    g.open_controls()
    g.start_rebind("sprint")
    g.finish_rebind(pg.K_ESCAPE)
    assert g.input.bindings["sprint"] == pg.K_RIGHT and g._rebinding is None


def test_bindings_survive_a_restart(g):
    g.input.rebind("shoot", pg.K_e)
    g._save(bank_coins=False)
    assert game.Game().input.bindings["shoot"] == pg.K_e


def test_every_new_label_fits_its_button(g):
    texts = ["CONFIRM: ERASE ALL?", "PROGRESS ERASED", "MUSIC: 100%", "EFFECTS: 100%", "RESET TO DEFAULTS"]
    for label in game.ACTION_LABELS.values():
        texts.append(f"{label}: PRESS A KEY")
        texts += [f"{label}: {game.key_label(k)}" for k in (pg.K_RSHIFT, pg.K_BACKSPACE, pg.K_RCTRL)]
    width = g.settings_menu.buttons["back"]["rect"].width - 24
    for text in texts:
        assert g.settings_menu.font_md.size(text)[0] <= width, text


# ---- gamepads ---------------------------------------------------------------------------

@pytest.mark.parametrize("pad, held", [
    (FakePad(buttons={0}), "K_SPACE"),
    (FakePad(hat=(1, 0)), "K_RIGHT"),
    (FakePad(axes=(0.9, 0, 0, 0, 0, 0)), "K_RIGHT"),
    (FakePad(axes=(0, 0, 0, 0, 0, 0.9)), "K_LSHIFT"),         # RT
    (FakePad(buttons={2}), "K_f"),
])
def test_a_gamepad_plays_the_game(g, pad, held):
    g.input.joysticks[7] = pad
    for _ in range(game.pad.CHORD_FRAMES + 1):              # a trigger waits to be sure it is alone
        keys = g.input.game_keys(Pressed())
    assert [k for k in ("K_SPACE", "K_RIGHT", "K_LSHIFT", "K_f") if keys[getattr(pg, k)]] == [held]


def test_a_gamepad_drives_the_menus(g):
    def event(kind, **fields):
        return g.input.menu_key(pg.event.Event(kind, instance_id=0, **fields))

    assert event(pg.JOYBUTTONDOWN, button=0) == pg.K_RETURN
    assert event(pg.JOYBUTTONDOWN, button=1) == pg.K_ESCAPE
    assert event(pg.JOYBUTTONDOWN, button=7) == pg.K_ESCAPE
    assert event(pg.JOYHATMOTION, value=(0, -1)) == pg.K_DOWN
    stick = [event(pg.JOYAXISMOTION, axis=1, value=v) for v in (0.9, 0.95, 0.0, -0.9)]
    assert stick == [pg.K_DOWN, None, None, pg.K_UP]           # one step per push
    in_play = pg.event.Event(pg.JOYBUTTONDOWN, button=0, instance_id=0)
    assert g.input.menu_key(in_play, playing=True) is None      # in play, A is jump


# ---- reset progress ---------------------------------------------------------------------------

def test_reset_progress_takes_a_second_press(g):
    g.total_coins, g.high_score = 500, 9000
    g.owned_abilities["dash"] = 2
    g.stats["runs"] = 12
    g.open_settings(game.STATE_MENU)
    g.settings_menu.select("reset")
    g.settings_menu.activate("reset")
    assert g.total_coins == 500
    assert g.settings_menu.buttons["reset"]["text"] == "CONFIRM: ERASE ALL?"
    g.settings_menu.activate("reset")
    assert (g.total_coins, g.high_score, g.stats["runs"]) == (0, 0, 0)
    assert g.owned_abilities == {} and g.sim.owned_abilities is g.owned_abilities


def test_reset_progress_takes_the_mission_rank_and_the_daily_runs_with_it(g):
    """The rank is worth up to double score: a reset that kept it was not a fresh start."""
    g.missions["rank"], g.missions["completed"] = 7, 21
    g.daily = {"date": "2026-10-13", "streak": 5}
    g.daily_history = {"2026-10-13": {"best": 4000}}
    g.reset_progress()
    assert g.missions == game.missions.fresh()
    assert (g.daily, g.daily_history) == ({}, {})
    assert game.Game().missions["rank"] == 0                     # and so is the save


def test_moving_off_reset_disarms_it(g):
    g.total_coins = 500
    g.open_settings(game.STATE_MENU)
    g.settings_menu.select("reset")
    g.settings_menu.activate("reset")
    _key(g.settings_menu, pg.K_UP)
    g.draw()
    g.settings_menu.select("reset")
    g.settings_menu.activate("reset")
    assert g.total_coins == 500                                 # armed again, not erased


def test_reset_is_not_offered_mid_run(g):
    g.open_settings(game.STATE_PAUSED)
    seen = set()
    for _ in range(len(g.settings_menu.buttons) + 1):
        _key(g.settings_menu, pg.K_DOWN)
        seen.add(g.settings_menu.selected)
    assert "reset" not in seen and "back" in seen


# ---- timers and exit --------------------------------------------------------------------------

def test_the_continue_prompt_counts_game_time_not_the_wall_clock(g):
    g.start_game()
    g.revives = 1
    g._countdown_start -= 10
    g.update(1 / 60)
    g.sim.player.health = 0
    g.update(1 / 60)
    assert g.state == game.STATE_CONTINUE
    g.draw()
    assert g.state == game.STATE_CONTINUE
    for _ in range(int(game.CONTINUE_TIMER_SECONDS / 0.05) + 2):
        g.update(0.05)
    assert g.state == game.STATE_GAME_OVER


def test_exit_raises_system_exit(g, monkeypatch):
    monkeypatch.setattr(game.pygame, "quit", lambda: None)
    with pytest.raises(SystemExit):
        g.exit_game()
