"""The hunt on a controller: every move on one button, named on the screen as the button that does it."""

import pygame
import pytest

from phantom.headless import game
from phantom_chase import hunt_game, pad, prowl

FPS = 60
RAW = pad.RAW_BUTTONS


class FakePad:
    """A raw joystick with Xbox numbering, pressed by control name."""

    def __init__(self, name="Xbox Controller"):
        self._name, self.down = name, set()

    def press(self, *controls): self.down = set(controls)
    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return any(RAW.get(c) == i for c in self.down)
    def get_numhats(self): return 1
    def get_numaxes(self): return 6

    def get_hat(self, _):
        return (('dpad_right' in self.down) - ('dpad_left' in self.down),
                ('dpad_up' in self.down) - ('dpad_down' in self.down))

    def get_axis(self, i):
        name = next(k for k, v in pad.RAW_AXES.items() if v == i)
        if name in ('lt', 'rt'):
            return 1.0 if name in self.down else -1.0
        s = name[0] + 's_'
        pair = ('right', 'left') if name[1] == 'x' else ('down', 'up')
        return float((s + pair[0] in self.down) - (s + pair[1] in self.down))


@pytest.fixture
def hunt(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))

    def make(bindings=None, name="Xbox Controller"):
        H = hunt_game.build_hunt(game)()
        if bindings:
            H.input.pad_bindings = pad.clean_bindings({**bindings, 'version': pad.BINDINGS_VERSION})
        H.input.joysticks[7] = FakePad(name)
        H.input.last_device = 'pad'
        H._bots = {i: (lambda sim, seat: game.ActionKeys(())) for i in H._bots}
        return H, H.input.joysticks[7]
    return make


def _begin(H, p):
    H.timer = 0.0
    p.press()
    _run(H, 3)
    for seat in H.sim.runners:
        seat.player.world_x += 300          # out of the way
    assert H.vs == hunt_game.PLAYING


def _run(H, n=1):
    for _ in range(n):
        H.update(1 / FPS)


def _did(H):
    e = H.sim.enemy
    return {move for move in prowl.MOVES if e.prowl.wait[move]}


@pytest.mark.parametrize('control, move', [('rt', 'pounce'), ('lt', 'pounce'), ('x', 'shot'), ('b', 'rage'),
                                           ('rb', 'dive'), ('y', 'stealth')])
def test_each_button_does_its_one_move(hunt, control, move):
    H, p = hunt()
    _begin(H, p)
    p.press(control)
    _run(H, 2)
    assert _did(H) == {move}


def test_a_jumps_and_the_stick_turns_back_even_pulled_down_as_well(hunt):
    H, p = hunt()
    _begin(H, p)
    p.press('ls_left', 'ls_down')
    _run(H, 2)
    assert H.sim.enemy.facing == -1 and _did(H) == set()
    p.press('a')
    _run(H, 1)
    assert H.sim.enemy.vy < 0


def test_the_shot_charges_and_the_dive_stays_under_while_their_buttons_are_held(hunt):
    H, p = hunt()
    _begin(H, p)
    p.press('x')
    _run(H, 60)
    assert H.sim.enemy.shot_charge == 1 and not H.sim.enemy.fireballs
    p.press()
    _run(H, 1)
    assert H.sim.enemy.fireballs
    p.press('rb')
    _run(H, 20)
    assert H.sim.enemy.prowl.diving
    p.press()
    _run(H, 2)
    assert not H.sim.enemy.prowl.diving


LAYOUTS = [None, {'dash': 'rb'}, {'shoot': 'y'}, {'dash': 'rb', 'shoot': 'y', 'jump': 'lb'},
           {'jump': 'rb', 'holdback': 'dpad_down', 'dash': 'y', 'shoot': 'lb'}]


@pytest.mark.parametrize('bindings', LAYOUTS)
def test_the_button_a_move_is_named_by_is_the_one_that_does_it_however_the_pad_is_bound(hunt, bindings):
    H, p = hunt(bindings)
    controls = H.pad_controls()
    every = [c for cs in controls.values() for c in cs]
    assert len(every) == len(set(every))                    # nothing does two things
    for move, _, action, _, _ in hunt_game.MOVES:
        H, p = hunt(bindings)
        _begin(H, p)
        named = next(c for c in pad.CONTROLS if pad.label(c) == H._button(0, action))
        p.press(named)
        _run(H, 2)
        assert _did(H) == {move}


@pytest.mark.parametrize('control', ['a', 'b'])
def test_the_button_that_resumes_a_paused_hunt_is_not_a_move(hunt, control):
    H, p = hunt()
    _begin(H, p)
    p.press('start')
    _run(H, 1)
    assert H.paused
    p.press()
    _run(H, 1)
    p.press(control)
    _run(H, 10)
    assert not H.paused
    assert _did(H) == set() and H.sim.enemy.on_ground
    p.press()
    _run(H, 2)
    p.press(control)                                        # let go and pressed again, it is
    _run(H, 1)
    assert _did(H) == {'rage'} if control == 'b' else H.sim.enemy.vy < 0


def test_a_held_from_the_menu_does_not_skip_the_intro_and_a_fresh_press_does_without_a_jump(hunt):
    H, p = hunt()
    p.press('a')
    _run(H, 90)
    assert H.vs == hunt_game.INTRO
    p.press()
    _run(H, 1)
    p.press('a')
    _run(H, 5)
    assert H.vs == hunt_game.PLAYING and H.sim.enemy.on_ground


def test_the_buttons_are_named_for_the_pad_in_hand_and_for_the_keyboard_once_it_is_used(hunt):
    H, p = hunt(name="PS5 Controller")
    _run(H, 1)
    assert [H._button(0, m[2]) for m in hunt_game.MOVES] == ['R2', 'SQUARE', 'CIRCLE', 'R1', 'TRIANGLE']
    H.input.last_device = 'keyboard'
    _run(H, 1)
    assert H._button(0, 'stealth') == 'DOWN'
