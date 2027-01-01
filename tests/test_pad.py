"""Controllers: remappable, named for the pad in hand, and drawn with what every button does."""

import json
import math
import os
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import inputlog, pad, winpad

pg = game.pygame


class FakePad:
    """A raw joystick with Xbox numbering: A 0, B 1, X 2, Y 3, LB 4, RB 5, START 7; axes lx ly rx ry lt rt."""

    def __init__(self, name="Xbox Controller"):
        self._name, self.buttons, self.axes, self.hat = name, set(), [0.0] * 6, (0, 0)

    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return 6
    def get_axis(self, i): return self.axes[i]


class NoKeys(dict):
    def __missing__(self, key):
        return False


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def held(g):
    keys = g.input.game_keys(NoKeys())
    return {a for a in game.ACTIONS if keys[game.DEFAULT_BINDINGS[a]]}


# ---- names -------------------------------------------------------------------------------

@pytest.mark.parametrize("name, family", [("Xbox Wireless Controller", "xbox"), ("PS5 Controller", "playstation"),
                                          ("DualShock 4", "playstation"), ("Nintendo Switch Pro Controller", "nintendo"),
                                          ("Some Generic Gamepad", "xbox"), (None, "xbox")])
def test_the_pad_family_comes_from_its_name(name, family):
    assert pad.family_of(name) == family


def test_buttons_are_named_the_way_the_pad_names_them():
    assert [pad.label("a", f) for f in ("xbox", "playstation", "nintendo")] == ["A", "CROSS", "A"]
    assert pad.label("rt", "playstation") == "R2"
    assert pad.label("ls_right") == "L-STICK RIGHT" and pad.label("dpad_up") == "D-PAD UP"


# ---- bindings ----------------------------------------------------------------------------

def test_saved_bindings_are_cleaned():
    assert pad.clean_bindings({"jump": "start", "dash": "nonsense", "shoot": "y", "fly": "a"}) == \
        {**pad.PAD_DEFAULTS, "shoot": "y"}


def test_remapping_swaps_and_start_always_pauses():
    b = dict(pad.PAD_DEFAULTS)
    assert pad.rebind(b, "jump", "rt")
    assert b["jump"] == "rt" and b["dash"] == "a"          # the two swapped
    assert not pad.rebind(b, "shoot", "start")


def test_b_is_always_breakthrough_so_nothing_else_can_take_it():
    """Breakthrough is not rebindable, so its button is kept for it as START is for pausing:
    an action remapped onto B would have fired both at once."""
    b = dict(pad.PAD_DEFAULTS)
    assert not pad.rebind(b, "jump", "b") and b == pad.PAD_DEFAULTS
    assert pad.BREAKTHROUGH in pad.RESERVED
    assert pad.clean_bindings({"jump": "b", "version": 3})["jump"] == pad.PAD_DEFAULTS["jump"]
    assert pad.BREAKTHROUGH not in pad.SPARE_CONTROLS
    assert pad.BREAKTHROUGH not in {c for extras in pad.PAD_EXTRAS.values() for c in extras}


def test_a_refused_b_says_why(g):
    g.input.joysticks[1] = FakePad("PS5 Controller")
    g._pad_rebinding = "jump"
    g.finish_pad_rebind("b")
    assert g._controls_message == "CIRCLE is always Breakthrough"
    g._pad_rebinding = "jump"
    g.finish_pad_rebind("start")
    assert g._controls_message == "OPTIONS always pauses"


def test_an_extra_stops_working_once_another_action_claims_it():
    b = dict(pad.PAD_DEFAULTS)
    assert "lt" in pad.controls_for(b, "dash")
    pad.rebind(b, "shoot", "lt")
    assert "lt" not in pad.controls_for(b, "dash")
    assert pad.controls_for(b, "shoot")[0] == "lt"


def test_the_triggers_dash_by_default():
    assert pad.controls_for(dict(pad.PAD_DEFAULTS), "dash") == ("rt", "lt")


def test_a_save_on_the_old_shoulder_dash_moves_to_the_triggers():
    assert pad.clean_bindings({"dash": "rb"})["dash"] == "rt"
    assert pad.clean_bindings(pad.saved_bindings({**pad.PAD_DEFAULTS, "dash": "rb"}))["dash"] == "rb"   # chosen since
    assert pad.clean_bindings({"dash": "rb", "version": 2})["dash"] == "rb"   # chosen under version 2 too


@pytest.mark.parametrize("version", ["2", 2.5, None, [3]])
def test_a_version_that_is_not_a_number_counts_as_unversioned(version):
    """A hand-edited "2" raised TypeError comparing a string with a number."""
    b = pad.clean_bindings({"dash": "rb", "shoot": "y", "version": version})
    assert b["dash"] == "rt" and b["shoot"] == "y"


def test_old_pad_save_with_sprint_cleans():
    b = pad.clean_bindings({"sprint": "ls_right", "version": 2})
    assert "sprint" not in b and b["holdback"] == "ls_left"
    assert pad.saved_bindings(b)["version"] == pad.BINDINGS_VERSION == 3


def test_holdback_finds_a_control_when_its_default_is_taken():
    """A save that moved jump to the stick's left: jump keeps it, Holdback takes the D-pad's."""
    b = pad.clean_bindings({"jump": "ls_left", "version": 2})
    assert b["jump"] == "ls_left" and b["holdback"] == "dpad_left"
    b = pad.clean_bindings({"jump": "ls_left", "shoot": "dpad_left", "version": 2})
    assert (b["jump"], b["shoot"]) == ("ls_left", "dpad_left")
    assert b["holdback"] not in pad.RESERVED and list(b.values()).count(b["holdback"]) == 1
    assert pad.clean_bindings(pad.saved_bindings(b)) == b                    # and it stays put


# ---- playing with a remapped pad ---------------------------------------------------------

def test_a_remapped_pad_plays_the_game(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    fake.buttons = {2}                                      # X: shoot by default
    assert held(g) == {"shoot"}
    g.input.rebind_pad("jump", "x")
    assert held(g) == {"jump"}                              # now it jumps, and no longer shoots
    fake.buttons = {0}
    assert held(g) == {"shoot"}                             # A was jump's: the two swapped


def test_pad_stick_left_and_dpad_left_hold_holdback(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    fake.axes[0] = -0.9                                     # left stick, pushed left
    assert held(g) == {"holdback"}
    fake.axes[0], fake.hat = 0.0, (-1, 0)                   # D-pad left
    assert held(g) == {"holdback"}
    fake.hat = (1, 0)
    assert held(g) == set()                                 # right does nothing now
    fake.hat, fake.axes[0] = (0, 0), 0.9
    assert held(g) == set()


def test_the_stick_held_left_holds_back_in_a_run(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    g.start_game()
    g._countdown_start -= 10
    fake.axes[0] = -0.9
    for _ in range(round(game.HOLDBACK_EASE_DOWN_S * 60) + 5):
        g.update(1 / 60)
    assert g.state == game.STATE_PLAYING and g.sim.player.holdback == 1.0


def test_stick_and_dpad_left_still_step_menus_left(g):
    def key(kind, playing=False, **fields):
        return g.input.menu_key(pg.event.Event(kind, instance_id=0, **fields), playing=playing)

    assert key(pg.JOYHATMOTION, value=(-1, 0)) == pg.K_LEFT
    assert [key(pg.JOYAXISMOTION, axis=0, value=v) for v in (-0.9, 0.0, 0.9)] == [pg.K_LEFT, None, pg.K_RIGHT]
    assert key(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_DPAD_LEFT) == pg.K_LEFT
    assert key(pg.CONTROLLERAXISMOTION, axis=pg.CONTROLLER_AXIS_LEFTX, value=-30000) == pg.K_LEFT
    assert key(pg.JOYHATMOTION, playing=True, value=(-1, 0)) is None          # in a run it is Holdback
    assert key(pg.CONTROLLERBUTTONDOWN, playing=True, button=pg.CONTROLLER_BUTTON_DPAD_LEFT) is None


def test_the_prompts_follow_whatever_the_player_last_used(g):
    fake = FakePad("PS5 Controller")
    g.input.joysticks[1] = fake
    assert g.action_label("jump") == "SPACE"
    fake.buttons = {0}
    held(g)
    assert g.action_label("jump") == "CROSS"
    fake.buttons = set()
    space = NoKeys()
    space[pg.K_SPACE] = True
    g.input.game_keys(space)
    assert g.action_label("jump") == "SPACE"


# ---- the Controls screen -----------------------------------------------------------------

def test_controls_open_on_the_controller_page_when_one_is_connected(g):
    g.open_controls()
    assert g._controls_view == "keyboard"
    g.input.joysticks[1] = FakePad()
    g.open_controls()
    assert g._controls_view == "controller"
    g.draw()


def test_remapping_takes_the_next_press_and_is_saved(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    g.open_controls()
    fake.buttons = {0}                                      # A, still held from choosing the action
    g.pad_menu.activate("shoot")
    assert g._pad_rebinding == "shoot"
    assert g.pad_menu.buttons["shoot"]["text"] == "SHOOT: PRESS A BUTTON"
    g.update(1 / 60)
    assert g._pad_rebinding == "shoot"                      # the held A does not count
    fake.buttons = set()
    g.update(1 / 60)
    fake.buttons = {3}                                      # Y
    g.update(1 / 60)
    assert g._pad_rebinding is None and g.input.pad_bindings["shoot"] == "y"
    assert g.pad_menu.buttons["shoot"]["text"] == "SHOOT: Y"
    assert json.loads(Path(game.SAVE_FILE).read_text())["pad_bindings"]["shoot"] == "y"
    assert game.Game().input.pad_bindings["shoot"] == "y"


def test_start_is_kept_for_pausing(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    g.open_controls()
    g.start_pad_rebind("jump")
    fake.buttons = {7}
    g.update(1 / 60)
    assert g.input.pad_bindings["jump"] == "a" and "pauses" in g._controls_message


def test_escape_cancels_and_a_pad_press_does_not_drive_the_menu_meanwhile(g):
    g.input.joysticks[1] = FakePad()
    g.open_controls()
    g.start_pad_rebind("dash")
    g.handle_event(pg.event.Event(pg.JOYBUTTONDOWN, button=1, instance_id=1))     # B: not "back" now
    assert g.state == game.STATE_CONTROLS and g._pad_rebinding == "dash"
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE, mod=0, unicode="", scancode=0))
    assert g._pad_rebinding is None and g.state == game.STATE_CONTROLS


def test_remapping_needs_a_controller(g):
    g.open_controls()
    g.show_controls("controller")
    g.start_pad_rebind("jump")
    assert g._pad_rebinding is None and "Connect a controller" in g._controls_message
    g.draw()


def test_reset_to_defaults(g):
    g.input.rebind_pad("jump", "lb")
    g.reset_pad_bindings()
    assert g.input.pad_bindings == pad.PAD_DEFAULTS


def test_the_diagram_says_what_every_bound_button_does():
    texts = pad.callouts(dict(pad.PAD_DEFAULTS))
    assert texts["a"] == "JUMP" and texts["x"] == "SHOOT" and texts["rt"] == texts["lt"] == "DASH"
    assert texts["start"] == "PAUSE" and texts["b"] == "BREAKTHROUGH"
    assert "LEFT: HOLDBACK" in texts["ls"] and "LEFT: HOLDBACK" in texts["dpad"] and "UP: JUMP" in texts["dpad"]
    assert texts["lb"] == "HOLDBACK"                       # LB holds back too: the trap is aimed while it does
    assert "SPRINT" not in " ".join(texts.values())


@pytest.mark.parametrize("name", ["Xbox Controller", "PS4 Controller", "Nintendo Switch Pro Controller"])
def test_the_diagram_draws_for_every_family(g, name):
    g.input.joysticks[1] = FakePad(name)
    g.open_controls()
    g.draw()


# ---- standard controller events in menus -------------------------------------------------

def test_standard_controller_events_drive_menus(g):
    def key(kind, playing=False, **fields):
        return g.input.menu_key(pg.event.Event(kind, instance_id=0, **fields), playing=playing)

    assert key(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_A) == pg.K_RETURN
    assert key(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_B) == pg.K_ESCAPE
    assert key(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_DPAD_DOWN) == pg.K_DOWN
    assert key(pg.CONTROLLERBUTTONDOWN, playing=True, button=pg.CONTROLLER_BUTTON_START) == pg.K_ESCAPE
    assert key(pg.CONTROLLERBUTTONDOWN, playing=True, button=pg.CONTROLLER_BUTTON_A) is None
    steps = [key(pg.CONTROLLERAXISMOTION, axis=pg.CONTROLLER_AXIS_LEFTY, value=v) for v in (30000, 31000, 0, -30000)]
    assert steps == [pg.K_DOWN, None, None, pg.K_UP]


# ---- the tutorial, taken with a pad ----------------------------------------------------
# What the prompts name followed only the buttons held in play: a player who drove the
# menus with a pad and opened the tutorial was told to press SPACE to jump.

def _press_a(g):
    g.handle_event(pg.event.Event(pg.JOYBUTTONDOWN, button=0, instance_id=1, joy=1))


def test_a_pad_that_drove_the_menus_has_the_tutorial_name_its_buttons(g):
    g.input.joysticks[1] = FakePad()
    g._finish_intro()
    _press_a(g)
    g.start_tutorial()
    assert g.input.last_device == 'pad'
    assert g.action_label('jump') == g.input.pad_label('jump') == 'A'
    assert ("key", "SPACE") not in sum(g._controls_hint_groups(), [])


def test_a_key_brings_the_keyboard_names_back(g):
    g.input.joysticks[1] = FakePad()
    g._finish_intro()
    _press_a(g)
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode="", scancode=0))
    assert g.input.last_device == 'keyboard'
    assert g.action_label('jump') == game.key_label(g.input.bindings['jump'])


def test_plugging_a_pad_in_makes_it_the_one_the_prompts_name(g, monkeypatch):
    monkeypatch.setattr(game.pad, "open_pad", lambda index: (1, FakePad()))
    g.input.handle_device(pg.event.Event(pg.JOYDEVICEADDED, device_index=0))
    assert g.input.last_device == 'pad'


@pytest.mark.parametrize("name, label", [("Xbox Controller", "B"), ("PS5 Controller", "CIRCLE"),
                                         ("Nintendo Switch Pro Controller", "B")])
def test_breakthrough_is_named_for_the_pad_in_hand(g, name, label):
    """On B: Circle on a PlayStation pad, B on the others."""
    g.start_game()
    g.input.joysticks[1] = FakePad(name)
    g.input.last_device = 'pad'
    assert g.action_label('breakthrough') == label
    groups = g._controls_hint_groups()
    family = g.input.pad_family()
    assert [("pad", game.pad.BREAKTHROUGH, family), "BREAKTHROUGH"] in groups
    assert game.pad.label(game.pad.BREAKTHROUGH, family) == label
    chords = [group for group in groups if "+" in group]   # the trap is hold-and-press, and says so...
    assert [group[-1] for group in chords] == ["TRAP"]          # ...and nothing else is a chord


def test_the_guide_names_b_for_breakthrough_on_a_pad(g):
    text = "\n".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    assert "B Breakthrough" in text and "both triggers" not in text


# ---- B is Breakthrough; the triggers only dash -------------------------------------------------
# Breakthrough was both triggers together, but the dash is on both triggers too (RT, and LT as
# an extra), so holding both to dash fired Breakthrough by accident, and a lone trigger waited
# CHORD_FRAMES before it dashed in case the other was coming.

LT, RT, B = 4, 5, 1


def _frames(g, fake, axes, n, buttons=()):
    """Hold *axes* and *buttons* for *n* frames; what each frame handed the sim: (dash, breakthrough)."""
    seen = []
    for _ in range(n):
        fake.axes = [0.0] * 6
        for i in axes:
            fake.axes[i] = 1.0
        fake.buttons = set(buttons)
        keys = g.input.game_keys(NoKeys())
        seen.append((keys[game.DEFAULT_BINDINGS["dash"]], keys[pg.K_b]))
    return seen


@pytest.mark.parametrize('read', [lambda g: g.input.game_keys(NoKeys()), lambda g: g.input.device_keys(NoKeys(), 1)])
def test_a_press_of_jump_counts_with_the_stick_resting_upward(g, read):
    """The stick up is a jump too, so with it held the game never saw A go down."""
    fake = g.input.joysticks[1] = FakePad()
    jumps = []
    for stick, buttons in ((-0.8, set()), (-0.8, set()), (-0.8, {0}), (-0.8, {0}), (-0.8, set()), (-0.8, {0}), (-0.8, {0})):
        fake.axes[1], fake.buttons = stick, buttons
        jumps.append(read(g)[pg.K_SPACE])
    assert jumps == [True, True, False, True, True, False, True]
    fake.axes[1], fake.buttons = 0.0, set()
    read(g)
    jumps = []
    for stick in (0.0, 0.0, -0.8, -0.8):        # the stick tipping up under a held A is no second press
        fake.axes[1], fake.buttons = stick, {0}
        jumps.append(read(g)[pg.K_SPACE])
    assert all(jumps)


def test_pad_b_fires_breakthrough(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    g.input.last_device = 'keyboard'
    seen = _frames(g, fake, [], 3, buttons=[B])
    assert all(b for _, b in seen) and not any(d for d, _ in seen)
    assert g.input.last_device == 'pad'
    assert not any(b for _, b in _frames(g, fake, [], 2))


def test_either_trigger_dashes_at_once_and_both_never_break_through(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    for axes in ([LT], [RT], [LT, RT]):
        seen = _frames(g, fake, axes, 6)
        assert all(d for d, _ in seen), axes             # from the first frame: no wait for a chord
        assert not any(b for _, b in seen), axes
        _frames(g, fake, [], 1)


def test_b_in_a_run_is_not_a_menu_key(g):
    """In a menu B is BACK; in a run it is Breakthrough and nothing else (START pauses)."""
    for event in (pg.event.Event(pg.CONTROLLERBUTTONDOWN, instance_id=0, button=pg.CONTROLLER_BUTTON_B),
                  pg.event.Event(pg.JOYBUTTONDOWN, instance_id=1, joy=1, button=B)):
        assert g.input.menu_key(event, playing=True) is None


# ---- one press, one step ------------------------------------------------------------------------

@pytest.fixture
def menu(monkeypatch, tmp_path):
    import time as _time
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.boot_screen.enabled = False
    shell._finish_intro()
    shell._menu_enter_time = _time.time() - 30
    clock = [100.0]
    monkeypatch.setattr(game.InputState, 'now', staticmethod(lambda: clock[0]))
    shell.clock = clock
    return shell


def _steps(g, events):
    order = list(g.menu.buttons)
    g.menu.selected = 'play'
    for e in events:
        g.handle_event(e)
    return order.index(g.menu.selected)


def test_a_d_pad_press_that_arrives_twice_moves_the_menu_once(menu):
    """On Aman's PC a press on the pad moved the main menu two rows (11 November) while the arrow
    keys moved it one: the same press came by two ways.  A twin of a move, by another way and at
    once, is the same press."""
    down_pad = pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_DPAD_DOWN, instance_id=0)
    down_key = pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode='', scancode=0)
    down_hat = pg.event.Event(pg.JOYHATMOTION, value=(0, -1), hat=0, instance_id=9, joy=9)
    assert _steps(menu, [down_pad, down_key]) == 1                     # the pad, and an arrow it sent
    assert _steps(menu, [down_hat, down_pad]) == 1                     # its hat and its D-pad button
    menu.clock[0] += 1.0
    assert _steps(menu, [down_pad, down_hat]) == 1


def test_two_real_presses_are_two_steps(menu):
    down_pad = pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_DPAD_DOWN, instance_id=0)
    down_key = pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode='', scancode=0)
    assert _steps(menu, [down_pad, down_pad]) == 2                     # the same way twice: pressed twice
    menu.clock[0] += 1.0
    assert _steps(menu, [down_key, down_key]) == 2
    menu.clock[0] += 1.0
    order = list(menu.menu.buttons)
    menu.menu.selected = 'play'
    menu.handle_event(down_pad)
    menu.clock[0] += 0.5                                               # well apart: two presses
    menu.handle_event(down_key)
    assert order.index(menu.menu.selected) == 2


def test_the_diagram_names_the_reversal_on_rb_and_the_trap_s_aim_on_the_right_stick():
    """RB threw the sticky bomb with nothing round the drawn pad to say so."""
    texts = pad.callouts(dict(pad.PAD_DEFAULTS))
    assert texts["rb"] == "REVERSAL"
    assert texts["rs"] == "AIM TRAP"
    taken = pad.callouts({**pad.PAD_DEFAULTS, "shoot": "rb"})
    assert taken["rb"] == "SHOOT"                          # given to a move, RB is that move's


def test_the_controls_pages_name_the_fixed_keys_and_the_trap(g, monkeypatch):
    """CONTROLS listed the four keys that can be remapped, and nothing said Q (or RB) was the
    bomb, B Breakthrough, or how a trap is thrown."""
    drawn, real = [], game.text_surface
    monkeypatch.setattr(game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    g.open_controls()
    g.draw()
    said = " | ".join(drawn)
    assert "Q the Reversal" in said and "B Breakthrough" in said and "trap" in said
    drawn.clear()
    g.input.joysticks[1] = FakePad()
    g.open_controls()
    g.draw()
    said = " | ".join(drawn)
    assert "RB the Reversal" in said and "trap" in said


# ---- the shoulders and triggers in a menu (#73) ----------------------------------------------------

def _pull(which, value, **who):
    axis = {'lt': pg.CONTROLLER_AXIS_TRIGGERLEFT, 'rt': pg.CONTROLLER_AXIS_TRIGGERRIGHT}[which]
    return pg.event.Event(pg.CONTROLLERAXISMOTION, axis=axis, value=round(value * 32767), instance_id=0)


def _shoulder(which, raw):
    if raw:
        return pg.event.Event(pg.JOYBUTTONDOWN, button=pad.RAW_BUTTONS[which], instance_id=1, joy=1)
    return pg.event.Event(pg.CONTROLLERBUTTONDOWN, button={'lb': pg.CONTROLLER_BUTTON_LEFTSHOULDER,
                                                           'rb': pg.CONTROLLER_BUTTON_RIGHTSHOULDER}[which], instance_id=0)


@pytest.mark.parametrize('raw', (False, True))
def test_on_play_the_shoulders_step_between_run_and_hunt_and_stop_at_each_end(menu, raw):
    menu.open_modes()
    seen = []
    for which in ('rb', 'rb', 'lb', 'lb'):
        menu.clock[0] += 1.0
        menu.handle_event(_shoulder(which, raw))
        seen.append(menu.play_tab())
    assert seen == ['hunt', 'hunt', 'run', 'run']


@pytest.mark.parametrize('tab', ('run', 'hunt'))
def test_on_play_each_pull_of_a_trigger_is_one_level_wherever_the_cursor_is(menu, tab):
    menu.set_play_tab(tab)
    menu.open_modes()
    cursor, seen = menu._mode_choice, []
    for which in ('rt', 'rt', 'lt', 'lt', 'lt'):
        menu.clock[0] += 1.0
        for value in (0.2, 0.7, 0.9, 1.0, 0.5, 0.0):        # one pull, as it is read
            menu.handle_event(_pull(which, value))
        seen.append(menu.settings['difficulty'])
    assert seen == ['hard', 'hard', 'normal', 'easy', 'easy'] and menu._mode_choice == cursor


def test_a_trigger_still_held_from_a_run_does_not_change_the_level(menu):
    menu.open_modes()
    menu.input.menu_key(_pull('rt', 1.0), playing=True)     # a dash, as the run ends
    menu.handle_event(_pull('rt', 0.95))
    assert menu.settings['difficulty'] == 'normal'


def test_the_shoulders_step_through_the_shop_s_tabs_and_stop_at_its_ends(menu):
    menu.open_shop()
    tabs = [tab for tab, *_ in game.SHOP_TABS]
    seen = []
    for which in ('rb',) * len(tabs) + ('lb',):
        menu.clock[0] += 1.0
        menu.handle_event(_shoulder(which, False))
        seen.append(menu._shop_tab)
    assert len(tabs) > 1 and seen == [*tabs[1:], tabs[-1], tabs[-2]]


# ---- a pad that leans, taps and drops out -----------------------------------------------

def _run(g, fake, frames, seconds=1 / 60):
    """*frames* frames of a run, each *seconds* long, the droid unhurt; how many jumps it made."""
    before = g.player.jump_count
    for _ in range(frames):
        g.player.health = g.player.max_health
        g.advance(seconds)
    return g.player.jump_count - before


@pytest.fixture
def running(g):
    fake = g.input.joysticks[1] = FakePad()
    g.start_game()
    g.state, g._runin = game.STATE_PLAYING, 0
    return g, fake


@pytest.mark.parametrize('lean', [0, 20, 35, 45])
def test_holding_back_on_a_stick_that_leans_up_is_not_a_jump(running, lean):
    """Left on the stick holds back and up on it jumps: pushed left and a little up, the droid jumped at every landing."""
    g, fake = running
    fake.axes[:2] = [-math.cos(math.radians(lean)), -math.sin(math.radians(lean))]
    assert _run(g, fake, 240) == 0
    assert held(g) == {"holdback"}


def test_the_stick_pushed_up_still_jumps_and_a_thumb_hovering_at_the_edge_is_one_press(g):
    fake = g.input.joysticks[1] = FakePad()
    for x in (-0.3, 0.0, 0.3):
        fake.axes[:2] = [x, -0.9]
        assert held(g) == {"jump"}
        fake.axes[:2] = [0.0, 0.0]
        assert held(g) == set()
    seen = []
    for y in (-0.55, -0.47, -0.52, -0.45, -0.1):
        fake.axes[1] = y
        seen.append("jump" in held(g))
    assert seen == [True, True, True, True, False]


@pytest.mark.parametrize('standard', [False, True])
def test_a_tap_that_begins_and_ends_inside_one_long_frame_still_jumps(running, standard):
    """The pad was only looked at once a frame: in a stall a whole press fell between two looks."""
    g, fake = running
    _run(g, fake, 30)
    if standard:
        g.input.joysticks[1].standard = False
        g.input.joysticks[1] = pad.PadDevice(FakePad())
        g.input.joysticks[1].standard = True
        g.input.joysticks[1]._axis = lambda which: 0.0
        g.input.joysticks[1]._button = lambda control: False
        down = pg.event.Event(pg.CONTROLLERBUTTONDOWN, instance_id=1, button=pg.CONTROLLER_BUTTON_A)
    else:
        down = pg.event.Event(pg.JOYBUTTONDOWN, instance_id=1, joy=1, button=0)
    g.handle_event(down)
    assert _run(g, fake, 1, 0.2) == 1
    assert _run(g, fake, 90) == 0                           # once, and not again when it lands


def test_a_tapped_key_inside_one_long_frame_still_jumps(running, monkeypatch):
    g, fake = running
    monkeypatch.setattr(pg.key, 'get_pressed', lambda: NoKeys())
    _run(g, fake, 30)
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=g.input.bindings["jump"], mod=0, unicode='', scancode=0))
    assert _run(g, fake, 1, 0.2) == 1
    assert _run(g, fake, 90) == 0


def test_a_pad_that_drops_out_in_a_run_pauses_it(running):
    """The run went on with nobody's hands on it."""
    g, fake = running
    _run(g, fake, 5)
    g.input.last_device = 'pad'
    g.handle_event(pg.event.Event(pg.JOYDEVICEREMOVED, instance_id=1))
    assert g.state == game.STATE_PAUSED


def test_a_pad_lying_unused_that_drops_out_does_not_pause_a_keyboard_s_run(running):
    g, fake = running
    _run(g, fake, 5)
    g.input.last_device = 'keyboard'
    g.handle_event(pg.event.Event(pg.JOYDEVICEREMOVED, instance_id=1))
    assert g.state == game.STATE_PLAYING


def test_a_paused_run_leaves_a_record_of_what_was_held(running, monkeypatch, tmp_path):
    g, fake = running
    monkeypatch.setattr(inputlog, 'FILE', str(tmp_path / 'input.log'))
    log = inputlog.InputLog()
    for pause in range(inputlog.KEEP_RUNS + 2):
        g.state, fake.buttons = game.STATE_PLAYING, {0}
        g._log_input(log, 1.0 + pause, 1 / 60)
        g._pause_run()
        g._log_input(log, 1.1 + pause, 1 / 60)
        g._log_input(log, 1.2 + pause, 1 / 60)              # still paused: nothing more
    text = (tmp_path / 'input.log').read_text(encoding='utf-8')
    assert text.count(inputlog.HEAD) == inputlog.KEEP_RUNS
    assert 'held a ' in text and 'stick +0.0,+0.0' in text


def test_the_record_shows_what_windows_saw_when_the_game_saw_nothing(running, monkeypatch, tmp_path):
    """Dead controls: with both in the record, it says whether the pad's link or the game lost the presses."""
    g, fake = running
    monkeypatch.setattr(inputlog, 'FILE', str(tmp_path / 'input.log'))
    now = winpad.State()
    now.buttons, now.lx = 0x1000, -32768                    # A, and the left stick held left
    witness = winpad.Witness(read=lambda slot: now if slot == 0 else None)
    log = inputlog.InputLog(witness)
    fake.buttons = set()
    g._log_input(log, 1.0, 1 / 60)
    witness.read = lambda slot: None                        # and then the link itself goes
    g._log_input(log, 1.1, 1 / 60)
    g._pause_run()
    g._log_input(log, 1.2, 1 / 60)
    first, second = (tmp_path / 'input.log').read_text(encoding='utf-8').splitlines()[1:]
    assert 'held - ' in first and 'windows 0: a -1.0,+0.0' in first
    assert 'windows 0: gone' in second


def test_the_record_says_how_the_run_was_paused(running):
    g, _ = running
    g._logging, log = True, inputlog.InputLog()
    for event in (pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE), pg.event.Event(pg.JOYBUTTONDOWN, instance_id=1, button=7),
                  pg.event.Event(pg.KEYDOWN, key=pg.K_q)):
        g._note_event(log, event, 1.0)
    assert [what for _, what in log.lines] == ['ESC on the keyboard', 'start on the pad']


# ---- the way Windows gives the pad --------------------------------------------------------

def test_pads_are_not_read_by_the_route_windows_can_stop_feeding():
    """SDL's RawInput driver goes silent with the pad still connected (SDL issue 13047): off before pygame starts."""
    assert os.environ['SDL_JOYSTICK_RAWINPUT'] == '0'


def test_an_entry_with_nothing_to_steer_with_is_not_a_pad(g, monkeypatch):
    """Off RawInput, one pad is listed again as two entries with no sticks: in VERSUS each would be a player."""
    class Husk(FakePad):
        def get_numaxes(self): return 0
        def get_numhats(self): return 0
        def get_instance_id(self): return 9
        def quit(self): pass

    monkeypatch.setattr(pad, 'sdl_controller', None)
    monkeypatch.setattr(pg.joystick, 'Joystick', lambda index: Husk())
    g.input.last_device = 'keyboard'
    g.input.handle_device(pg.event.Event(pg.JOYDEVICEADDED, device_index=1))
    assert not g.input.joysticks and g.input.last_device == 'keyboard'
