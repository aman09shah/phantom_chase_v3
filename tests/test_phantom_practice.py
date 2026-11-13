"""LEARN THE PHANTOM (Aman, 11 November: "a tutorial for phantom controls/movements"): you are the
Phantom against an easy bot runner, shown one move at a time, each waiting until you have done it."""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom_chase import versus_game

pg = game.pygame
STEP = 1 / 60
DASH, JUMP, BACK, SHOOT, SUPER, CALL = (pg.K_LSHIFT, pg.K_SPACE, pg.K_LEFT, pg.K_f, game.SUPER_KEY,
                                        game.BREAKTHROUGH_KEY)


@pytest.fixture
def p(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = versus_game.build_practice(game)()
    shell.held = set()
    shell.input.game_keys = lambda pressed: Keys(set(shell.held))
    return shell


def _hold(p, keys, frames):
    p.held = set(keys)
    for _ in range(frames):
        p.update(STEP)
    p.held = set()


def _tap(p, *keys):
    _hold(p, keys, 2)
    _hold(p, (), 3)


def _next(p):
    """Let the NICE! beat run out, on to the next move."""
    for _ in range(int(versus_game.PRACTICE_NICE_S * 60) + 2):
        p.update(STEP)


def test_you_are_the_phantom_and_an_easy_bot_runs_with_no_kit(p):
    seats = p.sim.seats
    assert seats[0].role == game.Seat.PHANTOM and seats[1].role == game.Seat.RUNNER
    assert p.practice_step() == 'back' and p.vs == versus_game.PLAYING
    bot = p._bots[1]
    assert bot.level == 'easy' and bot.t['kit'] == 0 and bot.t['shoot_at'] == 0


def test_each_move_waits_until_it_is_done_then_the_next_comes(p):
    order = []
    order.append(p.practice_step())
    _hold(p, [BACK], 30)
    _next(p)
    order.append(p.practice_step())
    _hold(p, [DASH], versus_game.pa_tuning.VERSUS_POUNCE_TELL_FRAMES + versus_game.pa_tuning.VERSUS_POUNCE_FRAMES + 50)
    _next(p)
    order.append(p.practice_step())
    _tap(p, DASH)
    for _ in range(20):
        p.update(STEP)
    _next(p)
    order.append(p.practice_step())
    _tap(p, JUMP)
    for _ in range(8):
        p.update(STEP)
    _tap(p, JUMP)
    _next(p)
    order.append(p.practice_step())
    _hold(p, [game.EYE_KEYS[0]], 12)                            # the Eye, pushed about
    _hold(p, [game.EYE_KEYS[2]], 12)
    _next(p)
    order.append(p.practice_step())
    _tap(p, SHOOT)                                              # a wall
    _next(p)
    order.append(p.practice_step())
    _tap(p, CALL)                                               # a strike
    _next(p)
    order.append(p.practice_step())
    _tap(p, SUPER)                                              # a blink: it lands after its tell
    for _ in range(game.VERSUS_BLINK_TELL_FRAMES + 2):
        p.update(STEP)
    _next(p)
    order.append(p.practice_step())
    assert order == ['back', 'sprint', 'pounce', 'air_jump', 'eye', 'wall', 'strike', 'blink', 'catch']


def test_doing_nothing_moves_nothing_on(p):
    for _ in range(300):
        p.update(STEP)
    assert p.practice_step() == 'back'


def test_a_runner_caught_before_the_end_comes_back_and_the_last_catch_ends_it(p):
    runner = p.sim.seats[1]
    runner.out = 'caught'
    p.sim.rules.over = 'phantom'
    p.update(STEP)
    assert runner.out is None and p.sim.rules.over is None and runner.player.world_x > p.sim.enemy.world_x
    p.step_at = p.STEPS.index('catch')
    runner.out = 'caught'
    p.update(STEP)
    assert p.practice_step() is None                            # done: it says so, then goes back
    for _ in range(int(versus_game.PRACTICE_DONE_S * 60) + 2):
        p.update(STEP)
    assert p.handoff == 'menu'


def test_the_cue_names_the_move_s_buttons(p):
    assert "LEFT" in p.cue_words()
    p.step_at = p.STEPS.index('pounce')
    assert "TAP LEFT SHIFT" in p.cue_words()
    p.draw()


def test_esc_pauses_the_lesson_and_leave_the_lesson_goes_back(p):
    """ESC and START left the lesson at once, wherever you were in it (Aman: very poor mapping)."""
    p.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode='', scancode=0))
    assert p.paused and p.handoff is None
    frame = p.sim.frame
    p.update(STEP)
    assert p.sim.frame == frame                                     # the lesson waits
    p.pick('lobby', 'keyboard')                                     # LEAVE THE LESSON
    assert p.handoff == 'menu'


# ---- in the game ---------------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.boot_screen.enabled = False
    shell._finish_intro()
    return shell


def _key(g, key):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode='', scancode=0))


def test_friends_has_learn_the_phantom_under_its_cards(g):
    g.open_friends()
    _key(g, pygame.K_DOWN)
    assert g._friends_choice == 'practice'
    g.draw()
    _key(g, pygame.K_RETURN)
    assert g.handoff == 'practice'
    nxt = game._next_game('practice', g)
    assert isinstance(nxt, game.Game) and nxt.practice_step() == 'back'


def test_up_goes_back_to_the_cards(g):
    g.open_friends()
    _key(g, pygame.K_DOWN)
    _key(g, pygame.K_UP)
    assert g._friends_choice in g.FRIENDS


def test_there_is_no_clock_or_round_to_show(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    p.draw()
    assert not any(":" in w and w.replace(":", "").isdigit() for w in drawn)
    assert not any(w.startswith("ROUND") for w in drawn)


def test_the_friends_strip_says_down_reaches_it(g):
    assert ("DOWN", "LEARN THE PHANTOM") in g.friends_keys()


def test_every_cue_fits_its_panel_on_a_keyboard_and_on_a_pad(p):
    from test_versus_game import FakePad
    for device in ('keyboard', 'pad'):
        if device == 'pad':
            p.input.joysticks[3] = FakePad()
            p.input.last_device = 'pad'
        for step in p.STEPS:
            wide = versus_game.text_surface(p.cue_words(step), 28, (255, 255, 255)).get_width()
            assert wide <= 880, (device, step, wide)
