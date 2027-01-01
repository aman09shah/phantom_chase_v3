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
    shell.input._jumping.clear()
    shell._apply_settings()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.sim.owned_abilities = shell.owned_abilities      # as a new game has it, whichever test here started a run before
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
    two_down = 100 - 2 * game.VOLUME_STEP
    assert g.settings["music_volume"] == two_down
    assert g.settings_menu.buttons["music_volume"]["text"] == f"MUSIC: {two_down}%"
    assert g.sound.music_volume == pytest.approx(two_down / 100)
    for _ in range(5):
        _key(g.settings_menu, pg.K_RIGHT)
    assert g.settings["music_volume"] == 100                    # clamped
    g.settings_menu.activate("sfx_volume")                       # ENTER steps up and wraps
    assert g.settings["sfx_volume"] == 0
    assert json.loads(Path(game.SAVE_FILE).read_text())["settings"]["sfx_volume"] == 0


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


def _holding(state, *keys):
    """The key codes the simulation sees while *keys* are held."""
    return {c for c in (pg.K_SPACE, pg.K_LEFT, pg.K_RIGHT, pg.K_LSHIFT, pg.K_f) if state.game_keys(Pressed(*keys))[c]}


def test_left_and_a_hold_holdback():
    state = game.InputState()
    assert _holding(state, pg.K_LEFT) == _holding(state, pg.K_a) == {pg.K_LEFT}
    assert _holding(state, pg.K_RIGHT) == _holding(state, pg.K_d) == set()     # sprint is gone


def test_a_saved_sprint_binding_is_dropped():
    state = game.InputState({'sprint': pg.K_RIGHT})
    assert 'sprint' not in state.bindings and state.bindings['holdback'] == pg.K_LEFT
    old_save = {'jump': pg.K_SPACE, 'sprint': pg.K_RIGHT, 'dash': pg.K_LSHIFT, 'shoot': pg.K_f}
    assert game.InputState(old_save).bindings == game.DEFAULT_BINDINGS


def test_holdback_finds_a_key_when_left_is_taken():
    """A save from before Holdback that put jump on Left: jump keeps it, Holdback gets A."""
    state = game.InputState({'jump': pg.K_LEFT})
    assert state.bindings['jump'] == pg.K_LEFT and state.bindings['holdback'] == pg.K_a
    assert _holding(state, pg.K_LEFT) == {pg.K_SPACE}               # Left jumps...
    assert _holding(state, pg.K_a) == {pg.K_LEFT}                   # ...and A holds back


def test_holdback_finds_a_key_when_left_and_a_are_taken():
    state = game.InputState({'jump': pg.K_LEFT, 'shoot': pg.K_a})
    assert (state.bindings['jump'], state.bindings['shoot']) == (pg.K_LEFT, pg.K_a)
    assert state.bindings['holdback'] == pg.K_DOWN
    assert _holding(state, pg.K_DOWN) == {pg.K_LEFT}
    crowded = game.InputState({'jump': pg.K_LEFT, 'shoot': pg.K_a, 'dash': pg.K_DOWN})
    key = crowded.bindings['holdback']
    assert key not in game.RESERVED_KEYS and list(crowded.bindings.values()).count(key) == 1
    assert _holding(crowded, key) == {pg.K_LEFT}


@pytest.mark.parametrize("saved", [
    {'holdback': pg.K_f, 'jump': pg.K_DOWN, 'dash': pg.K_s},                  # shoot's F, and the spares
    {'holdback': pg.K_f, 'jump': pg.K_DOWN, 'dash': pg.K_s, 'shoot': None},
])
def test_a_hand_edited_save_leaves_no_action_without_a_key(saved):
    """Every key shoot could fall back on was taken: it raised StopIteration on loading."""
    state = game.InputState(saved)
    for action, key in saved.items():
        if key is not None:
            assert state.bindings[action] == key, action                  # what was chosen stays
    keys = [state.bindings[a] for a in game.ACTIONS]
    assert len(set(keys)) == len(keys) and not set(keys) & set(game.RESERVED_KEYS)
    assert _holding(state, state.bindings['shoot']) == {pg.K_f}           # and it shoots


def test_every_prompt_names_a_key_the_player_has(g):
    """A tip or tutorial prompt naming an action that is not bound crashes the frame it shows."""
    actions = {a for a, _ in g.TIP_TEXT.values()}
    actions |= {pr[1] for s in game.tut.COURSE for pr in s.prompts} | {c.action for s in game.tut.COURSE for c in s.cues}
    for action in actions - {None, 'trap'}:
        assert g.action_label(action), action
    assert all(g._trap_keys())                      # the trap's two keys, named by the overlay itself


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
    g.start_rebind("holdback")
    g.finish_rebind(pg.K_ESCAPE)
    assert g.input.bindings["holdback"] == pg.K_LEFT and g._rebinding is None


def test_bindings_survive_a_restart(g):
    g.input.rebind("shoot", pg.K_e)
    g._save(bank_coins=False)
    assert game.Game().input.bindings["shoot"] == pg.K_e


def test_every_new_label_fits_its_button(g):
    """Measured as the column draws a row: the name on the left at the row's size, the value
    in the label face on the right (it measured the whole text in a 48 px font no row is drawn in)."""
    menu = g.settings_menu
    rect = menu.buttons["back"]["rect"]
    px, mono = menu.label_px(rect), menu._menu_cache()["label"]
    whole = ["CONFIRM: ERASE ALL?", "PROGRESS ERASED", "RESET TO DEFAULTS"]      # drawn as one label
    split = ["MUSIC: 100%", "EFFECTS: 100%"]
    for label in game.ACTION_LABELS.values():
        split += [f"{label}: PRESS A KEY", f"{label}: PRESS A BUTTON", f"{label}: R-STICK RIGHT"]
        split += [f"{label}: {game.key_label(k)}" for k in (pg.K_RSHIFT, pg.K_BACKSPACE, pg.K_RCTRL)]
    for text in whole:
        assert 34 + menu.row_text(text, px, game.WHITE).get_width() <= rect.width - 14, text
    for text in split:
        name, value = menu.split_label(text)
        name_ends = 34 + menu.row_text(name, px, game.WHITE).get_width()
        value_starts = rect.width - 14 - 18 - mono.size(value)[0]      # 18: an adjustable row's arrows
        assert name_ends + 16 <= value_starts, text


# ---- gamepads ---------------------------------------------------------------------------

@pytest.mark.parametrize("pad, held", [
    (FakePad(buttons={0}), "K_SPACE"),
    (FakePad(hat=(-1, 0)), "K_LEFT"),                          # D-pad left: Holdback
    (FakePad(axes=(-0.9, 0, 0, 0, 0, 0)), "K_LEFT"),           # stick left: Holdback
    (FakePad(axes=(0, 0, 0, 0, 0, 0.9)), "K_LSHIFT"),         # RT
    (FakePad(buttons={2}), "K_f"),
    (FakePad(buttons={1}), "K_b"),                            # B: Breakthrough
    (FakePad(axes=(0, 0, 0, 0, 0.9, 0.9)), "K_LSHIFT"),       # both triggers: still just the dash
])
def test_a_gamepad_plays_the_game(g, pad, held):
    g.input.joysticks[7] = pad
    keys = g.input.game_keys(Pressed())                     # on the first frame: a trigger waits for nothing
    assert [k for k in ("K_SPACE", "K_LEFT", "K_RIGHT", "K_LSHIFT", "K_f", "K_b") if keys[getattr(pg, k)]] == [held]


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
    assert g.owned_abilities == game.STARTER_LOADOUT and g.sim.owned_abilities is g.owned_abilities


def test_a_reset_starts_over_with_every_move_at_its_starter_level(g):
    """A fresh start is a new player's start: every move from the first run, as a new save has.
    It used to empty the moves, leaving jump and Breakthrough alone."""
    g.owned_abilities.update(dash=4, shoot=3, trap=2)
    g.reset_progress()
    assert g.owned_abilities == game.STARTER_LOADOUT
    assert game.Game().owned_abilities == game.STARTER_LOADOUT        # and so is the save
    g.start_game()
    assert all(g.player.has_move(m) for m in ("double_jump", "dash", "shoot", "trap"))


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


def test_numpy_loads_with_one_blas_thread():
    """Its maths library reserves memory for every thread it might use: about 640 MB on an
    8-core laptop, for a game that needs 150.  The setting only counts before numpy loads."""
    import os
    import subprocess
    import sys
    code = (
        "import os, sys\n"
        "class Watch:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'numpy': print('BLAS', os.environ.get('OPENBLAS_NUM_THREADS'), flush=True)\n"
        "sys.meta_path.insert(0, Watch())\n"
        "import phantoms_assasin\n")
    env = {k: v for k, v in os.environ.items() if k != 'OPENBLAS_NUM_THREADS'}
    env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    root = os.path.dirname(os.path.abspath(game.__file__))
    out = subprocess.run([sys.executable, '-c', code], cwd=root, env=env, capture_output=True,
                         text=True, timeout=60).stdout
    assert [line for line in out.splitlines() if line.startswith('BLAS')][:1] == ['BLAS 1']
