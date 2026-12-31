"""LEARN THE PHANTOM (Aman, 11 November: "a tutorial for phantom controls/movements"): you are the
Phantom against an easy bot runner, told first what the Phantom is for, then shown one move at a
time -- each passing only once it has done its job -- and last a timed hunt, a real round.

Aman, 13 November: improve it until an outside judge rates it 8/10.  The first judge's 4.9 came
from a lesson that never said what the Phantom is for, passed a pounce at nothing and a wall
anywhere, never pointed at the HUD, left a stuck player alone, and ended in a hunt with no clock
that sent you to the menu."""

import random

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom_chase import versus_game

pg = game.pygame
STEP = 1 / 60
KEYBOARD = versus_game.KEYBOARD
DASH, JUMP, BACK, SHOOT, SUPER, CALL = (pg.K_LSHIFT, pg.K_SPACE, pg.K_LEFT, pg.K_f, game.SUPER_KEY,
                                        game.BREAKTHROUGH_KEY)
LEFT, RIGHT, UP, DOWN = game.EYE_KEYS


@pytest.fixture
def p(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    random.seed(7)                                  # the lesson's street and its bot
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


def _runner(p):
    return p.sim.seats[1].player


def _eye_to(p, ahead, frames=60, y=None):
    """Steer the Eye to *ahead* px in front of the runner, at their middle (or at *y*)."""
    for _ in range(frames):
        r, e = _runner(p), p.sim.enemy
        want = (r.world_x - p.sim.camera.x + ahead, (r.y - r.height / 2) if y is None else y)
        p.held = set()
        if e.eye[0] < want[0] - 12: p.held.add(RIGHT)
        if e.eye[0] > want[0] + 12: p.held.add(LEFT)
        if e.eye[1] < want[1] - 12: p.held.add(DOWN)
        if e.eye[1] > want[1] + 12: p.held.add(UP)
        p.update(STEP)
    p.held = set()


def _eye_to_lead(p, beyond=0, y=None, frames=200):
    """Steer the Eye onto the ghost of where they will be (and *beyond* it), and stop there once
    it is where the Eye can go -- a dashing runner's ghost can be off past the screen's edge."""
    for k in range(frames):
        lx, ly = p.lead_point()
        want = (lx + beyond, ly if y is None else y)
        e = p.sim.enemy
        if k > 20 and p.lead_reachable() and abs(e.eye[0] - want[0]) < 16 and abs(e.eye[1] - want[1]) < 16:
            break
        p.held = set()
        if e.eye[0] < want[0] - 12: p.held.add(RIGHT)
        if e.eye[0] > want[0] + 12: p.held.add(LEFT)
        if e.eye[1] < want[1] - 12: p.held.add(DOWN)
        if e.eye[1] > want[1] + 12: p.held.add(UP)
        p.update(STEP)
    p.held = set()


def _next(p):
    """Wait out the read and the NICE! beat, on to the next move."""
    step = p.practice_step()
    for _ in range(int((versus_game.PRACTICE_READ_S + versus_game.PRACTICE_NICE_S) * 60) + 10):
        if p.practice_step() != step:
            return
        p.update(STEP)


def _begin(p):
    assert p.practice_step() == 'goal'
    p.pick('begin', KEYBOARD)


def _do(p, step):
    """Each move, done the way the lesson asks for it."""
    if step == 'goal':
        _begin(p)
    elif step == 'sprint':
        _hold(p, [DASH], 90)
    elif step == 'pounce':
        for _ in range(5):
            for _ in range(300):                    # sprint in close, till IN REACH...
                if p.in_reach() and _runner(p).y == game.GROUND_Y:
                    break
                _hold(p, [DASH], 1)
            _tap(p, DASH)                           # ...then tap
            _hold(p, (), 30)
            if p._achieved:
                break
    elif step == 'air_jump':
        for _ in range(900):                        # on to the wall: jump at it, again at the top
            if p._achieved:
                break
            e, wall = p.sim.enemy, p._jump_wall.get_rect()
            if e.on_ground and 0 < wall.left - (e.world_x + e.width / 2) < 70:
                _tap(p, JUMP)
            elif not e.on_ground and e.vy > -2 and e.air_jumps and e.world_x < wall.left:
                _tap(p, JUMP)
            else:
                p.update(STEP)
    elif step == 'eye':
        _hold(p, [RIGHT], 12)
        _hold(p, [UP], 12)
    elif step == 'wall':
        _eye_to_lead(p, 110, game.GROUND_Y - 20)    # past the ghost: on it, it rises under them
        _tap(p, SHOOT)
        for _ in range(240):                        # and they come to it
            if p._achieved:
                break
            p.update(STEP)
    elif step == 'strike':
        for _ in range(240):                        # them running on the street
            r = _runner(p)
            if r.invincible == 0 and r.y == game.GROUND_Y:
                break
            p.update(STEP)
        _eye_to_lead(p)
        _tap(p, CALL)
        _hold(p, (), game.VERSUS_STRIKE_TELL_FRAMES + 4)
    elif step == 'combo':
        for _ in range(4):
            for _ in range(600):                    # them running on the street, an OVERDRIVE worn off
                r = _runner(p)
                if r.invincible == 0 and r.y == game.GROUND_Y and not p.sim.enemy.stunned and r.boost == 0:
                    break
                p.update(STEP)
            _eye_to_lead(p)
            _tap(p, CALL)                           # the strike...
            for _ in range(game.VERSUS_STRIKE_TELL_FRAMES + 60):
                if p._achieved:
                    break
                if p.sim.seats[1].snared and p.in_reach():
                    _hold(p, (), 1)                 # let go of the sprint...
                    _tap(p, DASH)                   # ...and, slowed, the pounce as POUNCE REACH lights
                    _hold(p, (), 30)
                    break
                hit = p.sim.seats[1].snared > 0     # the strike falls where the Eye is: sprint once it has
                _hold(p, [DASH] if hit else [], 1)  # (held, not tapped: no stray pounce)
            if p._achieved:
                break
    elif step == 'blink':
        for _ in range(3):                          # (a runner who dashes off mid-aim: again)
            for _ in range(600):
                if p.sim.enemy.blink_ready():
                    break
                p.update(STEP)
            _eye_to_lead(p, 120, game.GROUND_Y - 30)    # past where they will be when you land
            _tap(p, SUPER)
            _hold(p, (), game.VERSUS_BLINK_TELL_FRAMES + 4)
            if p._achieved:
                break
    elif step == 'turn':
        for k in range(600):                        # ahead of them: LEFT, back to them...
            if p._achieved:
                break
            r, e = _runner(p), p.sim.enemy
            up = r.y < e.y - 60 and 0 < e.world_x - r.world_x < 140 and k % 8 == 0
            _hold(p, [BACK, JUMP] if up else [BACK], 1)     # ...and up to them if they are over you
    elif step == 'meet':
        for _ in range(10):                         # (a catch in passing stuns you, or they jump you: again)
            for _ in range(120):                    # its stun over, and them back
                if not p.sim.enemy.stunned and not _runner(p).invincible:
                    break
                p.update(STEP)
            _eye_to(p, 600, y=game.GROUND_Y - 30)   # as far ahead as the Eye goes
            _tap(p, SUPER)
            for _ in range(240):                    # landed ahead: they run into you
                if p._achieved or (p.sim.enemy.stunned and not p._blinked):
                    break
                p.update(STEP)
            if p._achieved:
                break
    elif step == 'reversal':
        for _ in range(3 * (int(game.REVERSAL_S * 60) + 120)):   # hunted: away from them until it ends,
            if p._achieved:                                     # sprinting as they close (the tank is 3 s)
                break
            close = abs(_runner(p).world_x - p.sim.enemy.world_x) < 220
            _hold(p, [DASH] if close else [], 1)
    elif step == 'trap':
        for _ in range(1200):                       # it is thrown; jump it when JUMP NOW says to,
            if p._achieved:                         # again until one is cleared
                break
            if p.trap_jump_now():
                _tap(p, JUMP)                       # and again in the air: one jump comes down on it
                _hold(p, (), 5)
                _tap(p, JUMP)
                _hold(p, (), 40)
            else:
                p.update(STEP)


def test_it_opens_on_what_the_phantom_is_for_with_the_world_held(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    frame = p.sim.frame
    for _ in range(120):
        p.update(STEP)
    assert p.practice_step() == 'goal' and p.sim.frame == frame         # it waits for you, the world held
    p.draw()
    said = " | ".join(drawn)
    assert "YOU ARE THE PHANTOM" in said and "CLOCK" in said and "CATCH" in said and "HOLDS OUT" in said
    assert p.focus == 'begin'
    _hold(p, (), 1)
    monkeypatch.setattr(p, '_controls', lambda d: {'select'} if d == KEYBOARD else set())
    p.update(STEP)                                  # ENTER (or A, or a click) and it starts
    assert p.practice_step() == 'sprint'


def test_each_move_waits_until_it_is_done_then_the_next_comes(p):
    order = []
    for _ in range(len(p.STEPS) - 1):
        step = p.practice_step()
        order.append(step)
        _do(p, step)
        _next(p)
        assert p.practice_step() != step, (step, p.note_words())
    order.append(p.practice_step())
    assert order == ['goal', 'sprint', 'pounce', 'air_jump', 'eye', 'wall', 'strike', 'combo', 'blink', 'turn', 'meet', 'trap',
                     'reversal', 'catch']


def _at(p, step):
    if p.practice_step() == 'goal':
        _begin(p)
    p.step_at = p.STEPS.index(step)
    p._enter_step()


def test_a_pounce_at_nothing_does_not_pass_and_says_to_get_closer(p):
    _at(p, 'pounce')
    p.sim.enemy.world_x = _runner(p).world_x - 700          # far behind
    _hold(p, (), 2)
    _tap(p, DASH)
    _hold(p, (), 40)
    assert p.practice_step() == 'pounce' and "CLOSE" in p.note_words()


def test_a_lunge_that_misses_them_is_not_praised(p):
    """A lunge that ended within 120 px passed, NICE! and all, without touching them (the sixth judge)."""
    _at(p, 'pounce')
    e = p.sim.enemy
    p._lunge_near = 50                                      # a lunge just ended, near them, no catch
    e.pounce_tell = e.pouncing = 0
    p.update(STEP)
    assert not p._achieved and p.note_words()


def test_in_reach_is_what_a_pounce_reaches_at_their_speed(p):
    """A pounce gains little on a runner at full speed: IN REACH at 120 px lit for lunges that fell
    short.  Its reach is worked out from both speeds."""
    _at(p, 'pounce')
    r = _runner(p)
    r.vx = 5.3                                              # this lesson's runner at its pace...
    fast = p.pounce_reach()
    r.vx = 5.3 * game.VERSUS_SNARE_PACE                     # ...and slowed: catches land from 80 px, not 100
    slow = p.pounce_reach()
    assert fast < 60 and 80 < slow < 100


def test_the_pounce_is_learned_on_a_slowed_runner_and_says_why(p):
    _at(p, 'pounce')
    p.update(STEP)
    assert p.sim.seats[1].snared and "SLOW" in p.why_words()


def test_a_strike_that_hits_says_how_long_it_slows_them_and_promises_no_pounce(p):
    """A hit slows them for a second; the step promised a pounce from 300 px behind that could not
    land, then moved on without it (the ninth judge)."""
    _at(p, 'strike')
    _do(p, 'strike')
    said = p.note_words()
    assert p._achieved and f"{game.VERSUS_STRIKE_SNARE_FRAMES / 60:g} S" in said and "POUNCE" not in said
    assert 'reach' not in p.callouts()


def test_a_wall_passes_once_they_have_come_to_it(p):
    _at(p, 'wall')
    _eye_to_lead(p, 110, game.GROUND_Y - 20)
    _tap(p, SHOOT)
    _hold(p, (), game.VERSUS_WALL_TELL_FRAMES + 2)
    assert not p._achieved                                  # up, and they have not reached it yet
    for _ in range(240):
        if p._achieved:
            break
        p.update(STEP)
    assert p._achieved and "OVER IT" in p.note_words()


def test_thrown_back_by_their_reversal_is_tried_again(p):
    _at(p, 'reversal')
    seat, e = p.sim.seats[1], p.sim.enemy
    seat.strikes = game.REVERSAL_STRIKES                    # touched three times...
    e.fleeing = 1                                           # ...and it ends
    p.update(STEP)
    p.update(STEP)
    assert not p._achieved and e.fleeing > 0 and "THROWN BACK" in p.note_words()


def test_the_reversal_says_its_buttons_and_counts_the_touches(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'reversal')
    assert "LEFT SHIFT" in p.cue_words() and "SPRINT" in p.cue_words()     # (jumping did worse than running)
    p.draw()
    assert any("TOUCHED 0 / 3" in w for w in drawn)


def test_the_pounce_starts_within_reach_of_a_sprint(p):
    _at(p, 'pounce')
    gap = _runner(p).world_x - p.sim.enemy.world_x
    assert gap <= versus_game.PRACTICE_POUNCE_FROM_PX + 40


def test_a_wall_behind_them_does_not_pass(p):
    _at(p, 'wall')
    _eye_to(p, -300, y=game.GROUND_Y - 20)
    _tap(p, SHOOT)
    _hold(p, (), game.VERSUS_WALL_TELL_FRAMES + 4)
    assert p.practice_step() == 'wall' and "AHEAD" in p.note_words()


def test_a_strike_that_misses_does_not_pass_and_says_so(p):
    _at(p, 'strike')
    _eye_to(p, -400)
    _tap(p, CALL)
    _hold(p, (), game.VERSUS_STRIKE_TELL_FRAMES + 4)
    assert p.practice_step() == 'strike' and "MISSED" in p.note_words()


def test_a_blink_behind_them_does_not_pass(p):
    _at(p, 'blink')
    _eye_to(p, -250, y=game.GROUND_Y - 30)
    _tap(p, SUPER)
    _hold(p, (), game.VERSUS_BLINK_TELL_FRAMES + 4)
    assert p.practice_step() == 'blink' and "AHEAD" in p.note_words()


def test_a_success_clears_the_miss_said_before_it(p):
    """NICE! went up beside TOO FAR TO REACH THEM, from the miss just before."""
    _at(p, 'pounce')
    p._say("TOO FAR TO REACH THEM: GET CLOSE FIRST, THEN TAP")
    _do(p, 'pounce')
    assert p._achieved and "TOO FAR" not in (p.note_words() or "")


def test_a_move_is_praised_at_once_but_its_cue_stays_until_read(p):
    """The double jump passed 0.6 s in, and NICE! covered the cue before a newcomer had read it;
    then NICE! waited out the read, which the third judge saw as praise coming late."""
    _at(p, 'air_jump')
    _do(p, 'air_jump')
    assert p._shown < versus_game.PRACTICE_READ_S and p._achieved
    assert p._nice > 0                                      # praised on the frame
    while p._shown < versus_game.PRACTICE_READ_S - 0.05:
        p.update(STEP)
        assert p.practice_step() == 'air_jump'              # ...and the cue up until it has been read
    for _ in range(int(versus_game.PRACTICE_READ_S * 60)):
        p.update(STEP)
    assert p.practice_step() == 'eye'


def test_a_counted_move_shows_how_far_along_it_is(p):
    _at(p, 'sprint')
    assert p.progress() == 0
    _hold(p, [DASH], 30)
    assert 0 < p.progress() < 1
    _at(p, 'pounce')
    assert p.progress() is None                             # done in one go: nothing to count


def test_a_stuck_player_is_told_more_after_a_while(p):
    _at(p, 'wall')
    assert p.note_words() is None
    for _ in range(int(versus_game.PRACTICE_STUCK_S * 60) + 2):
        p.update(STEP)
    assert p.note_words() == p.help_words()


def test_what_matters_on_the_hud_is_pointed_at_in_its_step(p):
    wanted = {'sprint': {'tank'}, 'pounce': {'pounce', 'reach'}, 'eye': {'eye'}, 'wall': {'eye', 'dread', 'lead'},
              'strike': {'eye', 'dread', 'lead', 'pips'}, 'combo': {'eye', 'lead', 'reach'}, 'blink': {'eye', 'dread', 'lead'}, 'turn': set(), 'meet': {'eye', 'aim'},
              'trap': {'trap'}, 'reversal': {'hunted', 'tank'},
              'catch': {'reach', 'dread', 'hunted', 'trap'}}
    for step, marks in wanted.items():
        _at(p, step)
        assert p.callouts() == marks, step
        p.draw()


def test_every_cue_says_why_as_well_as_what(p):
    for step in p.STEPS[1:]:
        assert p.cue_words(step) and p.why_words(step) and p.help_words(step), step


def test_the_bot_card_shows_no_kit_it_is_not_using(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'sprint')
    p.draw()
    assert "REVERSAL" not in drawn and "TRAP" not in drawn


# ---- the hunt: a real round ----------------------------------------------------------------------

def test_the_hunt_has_a_clock_and_a_runner_who_holds_out_wins_it(p, monkeypatch):
    _at(p, 'catch')
    assert p.hunt_left() == pytest.approx(versus_game.PRACTICE_HUNT_S, abs=0.1)
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    p.draw()
    assert f"0:{int(versus_game.PRACTICE_HUNT_S):02d}" in drawn
    p._countdown = 0                                        # (its 3-2-1 has its own test)
    p.sim.rules.round_frames = p.sim.rules.frames + 2
    for _ in range(int(versus_game.PRACTICE_CAUGHT_S * 60) + 10):
        p.update(STEP)
    assert p.vs == versus_game.MATCH_OVER and p.result == 'runners'
    assert [k for k, _, _ in p.items()] == ['versus', 'again', 'menu']
    assert p.focus == 'again'                                   # lost: the cursor on HUNT AGAIN


def test_a_catch_ends_the_hunt_with_the_point_and_what_comes_next(p):
    _at(p, 'catch')
    p._countdown = 0
    p.sim.seats[1].out = 'caught'
    p.sim.rules.over = 'phantom'
    p.update(STEP)
    assert p.practice_step() == 'catch' and p.vs != versus_game.MATCH_OVER     # CAUGHT! first
    for _ in range(int(versus_game.PRACTICE_CAUGHT_S * 60) + 2):
        p.update(STEP)
    assert p.vs == versus_game.MATCH_OVER and p.result == 'phantom' and p.match.points[0] == 1
    assert p.sim.enemy.stunned == 0                          # drawn, not frozen mid-blink
    p.draw()
    p.pick('again', KEYBOARD)                                # HUNT AGAIN: the hunt, from its start
    assert p.practice_step() == 'catch' and p.vs == versus_game.PLAYING and p.sim.seats[1].out is None
    assert p.sim.seats[0].role == game.Seat.PHANTOM          # still you
    p.vs = versus_game.MATCH_OVER
    p.pick('versus', KEYBOARD)
    assert p.handoff == 'versus'


def test_a_runner_caught_before_the_hunt_comes_back_ahead(p):
    _at(p, 'sprint')
    runner = p.sim.seats[1]
    runner.out = 'caught'
    p.sim.rules.over = 'phantom'
    p.update(STEP)
    assert runner.out is None and p.sim.rules.over is None and runner.player.world_x > p.sim.enemy.world_x


def test_the_cue_names_the_move_s_buttons(p):
    assert "LEFT SHIFT" in p.cue_words('sprint')
    assert "TAP LEFT SHIFT" in p.cue_words('pounce')
    assert "Q" in p.cue_words('meet')
    _at(p, 'pounce')
    p.draw()


def test_esc_pauses_the_lesson_and_leave_the_lesson_goes_back(p):
    """ESC and START left the lesson at once, wherever you were in it (Aman: very poor mapping)."""
    _at(p, 'sprint')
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
    assert isinstance(nxt, game.Game) and nxt.practice_step() == 'goal'


def test_up_goes_back_to_the_cards(g):
    g.open_friends()
    _key(g, pygame.K_DOWN)
    _key(g, pygame.K_UP)
    assert g._friends_choice in g.FRIENDS


def test_there_is_no_clock_or_round_to_show_before_the_hunt(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'blink')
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
            wide = versus_game.text_surface(f"NICE!   {p.cue_words(step)}", 28, (255, 255, 255)).get_width()
            assert wide <= p.CUE_W - 40, (device, step, wide)


def test_every_line_under_the_cue_and_on_the_cards_fits(p):
    from test_versus_game import FakePad
    room = p.CUE_W - 40
    for device in ('keyboard', 'pad'):
        if device == 'pad':
            p.input.joysticks[3] = FakePad()
            p.input.last_device = 'pad'
        for step in p.STEPS:
            for words in (p.why_words(step), p.help_words(step)):
                assert versus_game.text_surface(words, 22, (255, 255, 255)).get_width() <= room, (device, step, words)
        for p.result in ('phantom', 'runners'):
            for words, size, _ in p._match_lines() + p._goal_lines():
                wide = versus_game.text_surface(words, size, (255, 255, 255)).get_width()
                assert wide <= p.PANEL_W - 40, (device, words, wide)


# ---- the second judge (6.6): the cue over the chase, a "back" step passed by running away, a
# strike made easy by the last step's wall, nothing that fights back before the hunt -------------

def test_the_cue_sits_under_the_street_not_over_the_chase(p):
    assert p.CUE_TOP >= game.GROUND_Y and p.CUE_TOP + p.CUE_H <= game.HEIGHT


def test_meeting_them_passes_on_a_catch_after_a_blink_ahead_not_on_holding_back(p):
    _at(p, 'meet')
    _hold(p, [BACK], 90)                                    # turning back alone: running away
    assert p.practice_step() == 'meet'
    _do(p, 'meet')
    assert p._achieved


def test_a_trap_is_thrown_at_you_and_what_it_does_is_said(p):
    _at(p, 'trap')
    for _ in range(300):                                    # nothing pressed: you run into it
        p.update(STEP)
        if p.sim.enemy.jammed:
            break
    assert p.sim.enemy.jammed and "JAMMED" in p.note_words()


def test_jumping_the_trap_passes(p):
    _at(p, 'trap')
    _do(p, 'trap')
    assert p._achieved and not p.sim.enemy.jammed


def test_a_wall_from_an_earlier_step_is_gone_when_the_next_begins(p):
    _at(p, 'wall')
    _do(p, 'wall')
    assert any(getattr(o, 'raised', False) for o in p.sim.world.obstacles)
    _at(p, 'strike')
    assert not any(getattr(o, 'raised', False) for o in p.sim.world.obstacles)


def test_a_runner_caught_during_the_lesson_is_said_to_come_back(p):
    _at(p, 'sprint')
    p.sim.seats[1].out = 'caught'
    p.update(STEP)
    assert "BACK" in p.note_words()


def test_pounce_reach_lights_when_they_are_in_it(p):
    _at(p, 'pounce')
    e, r = p.sim.enemy, _runner(p)
    r.world_x, r.y = e.world_x + p.pounce_reach() - 10, e.y
    assert p.in_reach()
    r.world_x = e.world_x + 400
    assert not p.in_reach()


def test_the_hunt_names_the_buttons_of_its_moves(p):
    """One plan at a time, by where you are: far, blink ahead and turn back; close, strike and pounce."""
    _at(p, 'catch')
    p._countdown = 0
    e, r = p.sim.enemy, _runner(p)
    assert "(Q)" in p.why_words() and "TURN BACK" in p.why_words()    # 450 px behind them
    e.world_x = r.world_x - 150
    assert "(B)" in p.why_words() and "LEFT SHIFT" in p.why_words()


def test_turning_back_is_taught_where_it_is_needed(p):
    """It was a step of its own, passed by holding LEFT and running away.  Now: landed far
    ahead of them, LEFT turns you back to them; and if they get past, you sprint after them."""
    _at(p, 'meet')
    p._blinked = True
    p.sim.enemy.world_x = _runner(p).world_x + 700          # far ahead of them
    p.update(STEP)
    assert "TURN BACK" in p.note_words() and "LEFT" in p.note_words()
    p._blinked, p._note_left = True, 0.0
    p.sim.enemy.world_x = _runner(p).world_x - 150          # they got by
    p.update(STEP)
    assert "PAST" in p.note_words() and "SHIFT" in p.note_words()


# ---- the third judge (7.3): silent catches in steps not about catching, a runner back out of the
# sky, a hunt that starts in pounce reach with nothing thrown at you, turning back untaught -------

@pytest.mark.parametrize('step', ['sprint', 'air_jump', 'eye', 'wall', 'strike', 'blink', 'trap'])
def test_no_one_is_caught_in_a_step_that_is_not_about_catching(p, step):
    _at(p, step)
    r, e = _runner(p), p.sim.enemy
    contacts = e.contact_count
    for _ in range(30):
        r.world_x, r.y = e.world_x + 5, e.y                 # right on top of it
        r.invincible = 0
        p.update(STEP)
    assert e.contact_count == contacts                      # (a catch, then a revive, left no other mark)


def test_the_bot_dodges_no_trick_while_it_is_being_learned_but_does_in_the_hunt(p):
    """An easy bot dashes out from under a quarter of the strikes it reads: a strike aimed right
    failed the lesson one time in four."""
    _at(p, 'strike')
    assert p._bots[1].DODGE_BASE == 0
    _at(p, 'catch')
    assert p._bots[1].DODGE_BASE == versus_game.bots.RunnerBot.DODGE_BASE > 0


def test_a_catch_where_catching_is_the_lesson_is_shown_and_they_come_back_on_their_feet(p):
    _at(p, 'meet')
    e, r = p.sim.enemy, _runner(p)
    for _ in range(5):
        r.world_x, r.y, r.invincible = e.world_x + 10, e.y, 0
        p.update(STEP)
        if p.note_words():
            break
    assert "CAUGHT" in p.note_words() and "ENDS" in p.note_words()
    assert p._caught_at is not None                          # CAUGHT! where it happened
    assert r.y == p.sim._ground_under(r.world_x, game.GROUND_Y - 5) and r.vy == 0      # on the street


def test_the_hunt_starts_out_of_reach_and_the_runner_throws_a_trap_in_it(p):
    _at(p, 'catch')
    e, r = p.sim.enemy, _runner(p)
    assert r.world_x - e.world_x >= versus_game.PRACTICE_HUNT_GAP_PX and not p.in_reach()
    for _ in range(int((versus_game.PRACTICE_COUNTDOWN_S + 1) * 60)):
        p.update(STEP)
    assert p.sim.seats[1].trap is None                      # not at once: once you have closed on them
    for _ in range(int(8 * 60)):
        e.world_x = r.world_x - 250                         # closed on them
        p.update(STEP)
        if p.sim.seats[1].trap is not None:
            break
    assert p.sim.seats[1].trap is not None


def test_falling_behind_in_the_hunt_is_said_at_once(p):
    _at(p, 'catch')
    p.sim.enemy.world_x = _runner(p).world_x - 600
    assert "BLINK" in p.note_words()
    p.sim.enemy.world_x = _runner(p).world_x - 150
    assert p.note_words() is None


def test_turning_back_is_a_move_of_its_own_passed_on_a_catch_made_running_at_them(p):
    """It passed in 0.35 s, a reflex, and the runner went through the Phantom uncaught (the fourth
    judge).  Now they are slowed while it is learned, and it ends in the catch."""
    _at(p, 'turn')
    e, r = p.sim.enemy, _runner(p)
    assert e.world_x - r.world_x >= 400                     # well ahead of them
    contacts = e.contact_count
    _hold(p, (), 40)
    assert not p._achieved and p.sim.seats[1].snared        # slowed, while you take it in
    _do(p, 'turn')
    assert p._achieved and e.contact_count > contacts


def test_in_the_pounce_step_only_a_pounce_catches(p):
    """Sprinting into them caught them, which is not a pounce: no pass, and they came back out of
    reach -- the scripted player failed the step twice that way."""
    _at(p, 'pounce')
    r, e = _runner(p), p.sim.enemy
    contacts = e.contact_count
    for _ in range(20):
        r.world_x, r.y, r.invincible = e.world_x + 5, e.y, 0
        p.update(STEP)
    assert e.contact_count == contacts


def test_left_far_behind_in_the_pounce_step_you_are_put_back_behind_them(p):
    """The runner up on the ledges and the tank run dry, the gap only grew: a scripted player
    sprinted 5 s without getting close."""
    _at(p, 'pounce')
    _hold(p, (), 120)                                       # the street under way
    p.sim.enemy.world_x = _runner(p).world_x - 680
    p.update(STEP)
    assert _runner(p).world_x - p.sim.enemy.world_x <= versus_game.PRACTICE_POUNCE_FROM_PX + 20


# ---- the fourth judge (7.3): the Eye on the ghost's words, rings cut by the cue band, the
# Phantom 800 px from the tricks it is aiming, LEFT named to a mouse player ----------------------

def test_the_ghost_s_words_are_over_it_clear_of_an_eye_ring_on_it(p):
    _at(p, 'strike')
    box, words = p.ghost_layout()
    assert words.bottom <= box.centery - 40                 # a ring of the Eye's size on the ghost misses them


def test_nothing_pointed_at_is_cut_off_by_the_cue(p, monkeypatch):
    clips, real = [], p._draw_callouts
    _at(p, 'eye')
    monkeypatch.setattr(p, '_draw_callouts', lambda screen: clips.append(screen.get_clip()) or real(screen))
    p.draw()
    assert clips == [game.screen.get_rect()]


def test_blink_here_goes_once_the_meet_is_done(p):
    _at(p, 'meet')
    assert 'aim' in p.callouts()
    p._achieved = True
    assert 'aim' not in p.callouts()


@pytest.mark.parametrize('step', ['wall', 'strike', 'blink'])
def test_a_trick_is_learned_near_them_not_from_the_screen_s_edge(p, step):
    _at(p, step)
    assert _runner(p).world_x - p.sim.enemy.world_x <= versus_game.PRACTICE_TRICK_FROM_PX + 20


def test_a_keyboard_player_is_told_both_keys_that_turn_back(p):
    assert "LEFT OR A" in p.cue_words('turn')


def test_the_result_says_how_to_answer_a_reversal(p):
    p.result = 'phantom'
    said = " ".join(words for words, _, _ in p._match_lines())
    assert "REVERSAL" in said and "UNTIL IT ENDS" in said


def test_a_move_done_says_nice_where_you_are(p):
    _at(p, 'air_jump')
    _do(p, 'air_jump')
    assert p._pop is not None and p._pop[0] == "NICE!"


def test_nice_and_caught_are_drawn_in_a_step_with_nothing_to_ring(p, monkeypatch):
    """The callouts returned early in a step with nothing ringed, and took NICE! and CAUGHT! with them."""
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'turn')
    e = p.sim.enemy
    p._pop, p._caught_at = ("NICE!", e.world_x, e.y, 1.0), (e.world_x, e.y, 1.0)
    p.draw()
    assert "NICE!" in drawn and "CAUGHT!" in drawn


def test_the_turn_s_slowing_is_gone_when_the_next_step_begins(p):
    _at(p, 'turn')
    p.update(STEP)
    _at(p, 'meet')
    assert p.sim.seats[1].snared == 0


# ---- the fifth judge (7.4): CAUGHT! on NICE!, the Reversal never met, a ghost in mid-air for a
# wall on the street, tags on tags, a hunt opening 235 px off with its trap thrown at once --------

def test_a_catch_says_caught_not_nice_on_top_of_it(p):
    _at(p, 'meet')
    e, r = p.sim.enemy, _runner(p)
    p._blinked = True
    for _ in range(5):
        r.world_x, r.y, r.invincible = e.world_x + 10, e.y, 0
        p.update(STEP)
        if p._achieved:
            break
    assert p._achieved and p._caught_at is not None and p._pop is None


def test_their_reversal_is_met_once_before_the_hunt_and_passes_once_it_ends(p):
    _at(p, 'reversal')
    e = p.sim.enemy
    assert e.fleeing > 0                                    # the hunt is on you
    assert "hunted" in p.callouts() and "UNTIL IT ENDS" in p.cue_words()     # its seconds: the HUNTED clock
    _do(p, 'reversal')
    assert p._achieved and e.fleeing == 0


def test_the_wall_s_ghost_stands_on_the_street(p):
    _at(p, 'wall')
    r = _runner(p)
    r.y = game.GROUND_Y - 200                               # up in the air
    box, _ = p.ghost_layout()
    assert box.bottom == game.GROUND_Y or box.bottom == p.sim._ground_under(r.world_x + r.vx * 36, game.GROUND_Y - 5)


def test_blink_here_is_on_open_street(p):
    _at(p, 'meet')
    for _ in range(200):
        p.update(STEP)
        x = p.blink_here()
        if x is None:
            continue
        wx = x + p.sim.camera.x
        assert p.sim._ground_under(wx, game.GROUND_Y - 5) is not None
        assert not any(o.get_rect().collidepoint(wx, game.GROUND_Y - 10) for o in p.sim.world.obstacles if o.active)


def test_your_eye_is_named_only_while_it_is_new_in_a_step(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'wall')
    p.draw()
    assert "YOUR EYE" in drawn
    for _ in range(int(versus_game.PRACTICE_TAG_S * 60) + 2):
        p.update(STEP)
    drawn.clear()
    p.draw()
    assert "YOUR EYE" not in drawn and 'eye' in p.callouts()            # the ring stays


def test_the_pounce_bracket_is_named_before_it_lights(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'pounce')
    p.sim.enemy.world_x = _runner(p).world_x - 400
    p.draw()
    assert "POUNCE REACH" in drawn


def test_the_hunt_opens_on_a_count_with_the_world_held(p):
    _at(p, 'catch')
    frame = p.sim.frame
    for _ in range(int(versus_game.PRACTICE_COUNTDOWN_S * 60) - 2):
        p.update(STEP)
    assert p.sim.frame == frame and p.hunt_left() == pytest.approx(versus_game.PRACTICE_HUNT_S)
    for _ in range(4):
        p.update(STEP)
    assert p.sim.frame > frame


def test_the_count_is_three_two_one(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'catch')
    seen = []
    while p._countdown > 0:
        drawn.clear()
        p.draw()
        seen += [w for w in drawn if w in ('1', '2', '3', '4') and w not in seen]
        p.update(STEP)
    assert seen == ['3', '2', '1']


# ---- the seventh judge (7.7): NICE! over a trap the Phantom then landed on, a hunt whose runner
# never used the Reversal the result warns of, a strike's pounce promised and never given time ----

def test_the_trap_is_cleared_only_once_you_are_down_past_it_unjammed(p):
    _at(p, 'trap')
    seat, e = p.sim.seats[1], p.sim.enemy
    for _ in range(240):                                    # the trap, armed
        p.update(STEP)
        if seat.trap is not None and seat.trap.state == 'armed':
            break
    e.world_x = seat.trap.x + 35                            # just past it...
    e.y, e.vy, e.on_ground = game.GROUND_Y - 120, 0.0, False     # ...and still up over it
    p._check_trap(e, seat)
    assert not p._achieved


def test_jammed_by_the_trap_another_is_thrown_and_it_ends_only_on_a_clear(p):
    _at(p, 'trap')
    seat, e = p.sim.seats[1], p.sim.enemy
    for _ in range(400):                                    # pressing nothing: run into it
        p.update(STEP)
        if e.jammed:
            break
    assert e.jammed and "JAMMED" in p.note_words()
    for _ in range(game.VERSUS_JAM_FRAMES + 60):
        p.update(STEP)
    assert not p._achieved and (seat.trap is not None or p._bots[1]._trap_frames)     # another
    for _ in range(900):                                    # jammed again and again: never passed
        p.update(STEP)
    assert p.practice_step() == 'trap' and not p._achieved     # you leave it having jumped one (the 11th judge)


def test_going_under_a_trap_that_lies_on_a_ledge_is_not_jumping_it(p):
    _at(p, 'trap')
    seat, e = p.sim.seats[1], p.sim.enemy
    while seat.trap is None or seat.trap.state != 'armed':
        p.update(STEP)
    e.jammed, e.on_ground = 0, True
    seat.trap.x, seat.trap.y = e.world_x - 40, e.y - 300
    assert not p._check_trap(e, seat) and p._bots[1]._trap_frames        # another
    seat.trap.x, seat.trap.y = e.world_x - 40, e.y
    assert p._check_trap(e, seat)


def test_the_hunt_s_runner_uses_its_reversal_once(p):
    _at(p, 'catch')
    p._countdown = 0
    e, r = p.sim.enemy, _runner(p)
    turned = 0
    for _ in range(int(25 * 60)):
        if e.fleeing <= 0:
            e.world_x = r.world_x - 150                     # close on them
        p.update(STEP)
        turned = max(turned, e.fleeing)
        if p.vs != versus_game.PLAYING:
            break
    assert turned > 0 and p._hunt_reversals == 0


def test_stuck_on_a_trick_an_arrow_shows_where_the_eye_should_go(p):
    _at(p, 'wall')
    assert p.help_arrow() is None
    for _ in range(int(versus_game.PRACTICE_STUCK_S * 60) + 2):
        p.update(STEP)
    start, end = p.help_arrow()
    e = p.sim.enemy
    assert start == (int(e.eye[0]), int(e.eye[1]))
    p.draw()


# ---- the eighth judge (7.7): a strike's pounce promised from 400 px, labels printed on labels and
# off the screen, a Reversal asking 6 s of sprint of a 3 s tank, the hunt's trap unringed ---------

def _labels_apart(p):
    """Every label the lesson put on the street: on the screen, over the cue, and none on another
    or on a name tag."""
    p.draw()
    placed = p._placed
    screen = pygame.Rect(0, 0, game.WIDTH, p.CUE_TOP)
    for k, (name, rect) in enumerate(placed):
        assert screen.contains(rect), (name, rect)
        for other_name, other in placed[:k]:
            assert not rect.colliderect(other), (name, other_name)
        for what, shape in p._shapes:                       # nor on a ring, the ghost, a body
            assert not rect.colliderect(shape), (name, what)


@pytest.mark.parametrize('step', ['eye', 'wall', 'strike', 'blink', 'meet', 'pounce', 'trap', 'reversal'])
def test_no_label_lands_on_another_or_off_the_screen(p, step):
    _at(p, step)
    for k in range(150):
        p.update(STEP)
        if k % 15 == 0:
            if step == 'meet':                              # the Eye near BLINK HERE and the screen's edge
                p.sim.enemy.eye[:] = [game.WIDTH - game.VERSUS_EYE_MARGIN, game.GROUND_Y - 10]
                p._shown = 0.5
            _labels_apart(p)


def test_the_reversal_fits_the_sprint_tank(p):
    assert 'tank' in p.CALLOUTS['reversal']
    assert f"{game.VERSUS_SPRINT_S:g} S" in p.why_words('reversal')


def test_the_hunt_s_trap_is_ringed_and_said(p):
    _at(p, 'catch')
    p._countdown = 0
    assert 'trap' in p.callouts()
    e, r = p.sim.enemy, _runner(p)
    p._shown = versus_game.PRACTICE_HUNT_TRAP_AFTER_S
    for _ in range(300):
        e.world_x = r.world_x - 250
        p.update(STEP)
        if p.sim.seats[1].trap is not None:
            break
    p.update(STEP)
    assert "TRAP" in p.note_words()


def test_the_pounce_claims_no_far_reach_and_a_short_lunge_says_close_in(p):
    assert "FAR" not in p.why_words('pounce')
    _at(p, 'pounce')
    p._lunge_near = 150
    p.update(STEP)
    assert "CLOSE IN" in p.note_words()


def test_jump_now_is_said_when_the_trap_is_one_jump_ahead(p):
    _at(p, 'trap')
    seat, e = p.sim.seats[1], p.sim.enemy
    for _ in range(300):
        p.update(STEP)
        t = seat.trap
        if t is not None and t.state == 'armed' and 0 < t.x - e.world_x < 95:
            break
    assert p.trap_jump_now() and "JUMP NOW" in p.note_words()


# ---- the ninth judge (7.7): a strike's pounce that could not land, a hunt whose Reversal a good
# player never met, a reach mark gone nameless when it mattered, rings on the cue's header ---------

def test_the_hunt_s_reversal_comes_the_first_time_you_close_on_them(p):
    """It waited 12 s; a good player had caught them in 12."""
    _at(p, 'catch')
    p._countdown = 0
    e, r = p.sim.enemy, _runner(p)
    p.update(STEP)
    e.world_x = r.world_x - 100                             # in on them, a second in
    p.update(STEP)
    assert e.fleeing > 0 and p._hunt_reversals == 0


def test_the_hunt_s_reversal_comes_when_you_are_ahead_of_them_too(p):
    _at(p, 'catch')
    p._countdown = 0
    e, r = p.sim.enemy, _runner(p)
    p.update(STEP)
    e.world_x = r.world_x + 100                             # blinked in front of them
    p.update(STEP)
    assert e.fleeing > 0


def test_the_result_claims_no_jam_that_never_happened(p):
    p.result = 'phantom'
    said = " ".join(words for words, _, _ in p._match_lines())
    assert "AS YOU SAW" not in said and "TRAP" in said
    p.sim.enemy.jammed = 30
    p.update(STEP)
    p.result = 'phantom'
    said = " ".join(words for words, _, _ in p._match_lines())
    assert "AS YOU SAW" in said


def test_the_pounce_cue_names_the_mark_it_waits_on(p):
    assert "POUNCE REACH" in p.cue_words('pounce')


def test_the_reach_mark_is_named_even_with_them_where_its_name_goes(p):
    _at(p, 'pounce')
    e, r = p.sim.enemy, _runner(p)
    p.update(STEP)
    e.facing = 1
    r.world_x = e.world_x + p.pounce_reach() + 60           # unlit, and on the mark's words
    r.y = e.y
    p.draw()
    assert any(name == 'reach' for name, _ in p._placed)


def test_a_short_pounce_says_out_of_reach_on_the_mark(p, monkeypatch):
    drawn, real = [], versus_game.text_surface
    monkeypatch.setattr(versus_game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    _at(p, 'pounce')
    p._lunge_near = 150
    p.update(STEP)
    p.sim.enemy.world_x = _runner(p).world_x - 300
    drawn.clear()
    p.draw()
    assert "OUT OF REACH" in drawn


@pytest.mark.parametrize('step', ['trap', 'reversal'])
def test_rings_on_the_street_stay_over_the_cue(p, monkeypatch, step):
    rings, real = [], game.gfx.circle
    monkeypatch.setattr(game.gfx, 'circle', lambda s, c, at, r, *a, **k: rings.append((at, r)) or real(s, c, at, r, *a, **k))
    _at(p, step)
    for k in range(240):
        p.update(STEP)
        if k % 20 == 0:
            rings.clear()
            p.draw()
            for (x, y), r in [ring for ring in rings if ring[1] >= 20]:     # rings, not the cue's dots
                assert y + r <= p.CUE_TOP, (step, k, y, r)


def test_name_tags_do_not_print_over_each_other_when_the_bodies_meet(p):
    _at(p, 'turn')
    _hold(p, (), game.REVERSAL_FLIGHT_FRAMES + 2)           # any glide into place over
    e, r = p.sim.enemy, _runner(p)
    r.world_x, r.y = e.drawn_at()
    tags = p._tag_rects()
    assert len(tags) == 2 and not tags[0].colliderect(tags[1])


def test_the_reversal_s_why_is_one_short_clause(p):
    assert len(p.why_words('reversal')) <= 60


def test_the_hunt_cue_names_the_combos_just_taught(p):
    assert "TURN BACK" in p.why_words('catch')


def test_labels_keep_off_your_eye_even_where_it_is_not_ringed(p):
    """POUNCE REACH was printed across the Eye's crosshair in the pounce step."""
    _at(p, 'pounce')
    p.draw()
    assert 'eye' in [what for what, _ in p._shapes]


# ---- the tenth judge (7.7): the game's real combo, strike then pounce, never practised; a hunt
# that said CATCH THEM under a Reversal; why-lines too long to read on the run --------------------

def test_strike_then_pounce_is_learned_right_after_the_strike(p):
    assert p.STEPS.index('combo') == p.STEPS.index('strike') + 1


def test_the_combo_runner_runs_at_full_speed_until_hit(p):
    _at(p, 'combo')
    _hold(p, (), 30)
    assert p.sim.seats[1].snared == 0


def test_the_combo_passes_on_a_pounce_that_catches_them_slowed(p):
    _at(p, 'combo')
    _do(p, 'combo')
    assert p._achieved


def test_in_the_combo_a_touch_without_the_hit_catches_no_one(p):
    _at(p, 'combo')
    e, r = p.sim.enemy, _runner(p)
    contacts = e.contact_count
    for _ in range(3):
        r.world_x, r.y, r.invincible = e.world_x + 5, e.y, 0
        p.update(STEP)
    assert e.contact_count == contacts and not p._achieved


def test_the_combo_s_cue_names_both_buttons(p):
    words = p.cue_words('combo')
    assert "B" in words and "LEFT SHIFT" in words and "POUNCE" in words


def test_the_hunt_s_reversal_takes_over_the_cue_and_drops_the_reach_mark(p):
    _at(p, 'catch')
    p._countdown = 0
    e, r = p.sim.enemy, _runner(p)
    p.update(STEP)
    e.world_x = r.world_x - 100
    p.update(STEP)
    assert e.fleeing > 0
    assert "REVERSAL" in p.cue_words() and 'reach' not in p.callouts()


@pytest.mark.parametrize('step', ['sprint', 'pounce', 'air_jump', 'eye', 'wall', 'strike', 'combo', 'blink', 'turn',
                                  'meet', 'trap', 'reversal', 'catch'])
def test_every_why_line_is_eight_words_or_fewer(p, step):
    """Read on the run.  (The hunt's names its buttons, and is read under the 3-2-1, the world held.)"""
    assert len(p.why_words(step).split()) <= 8, p.why_words(step)


@pytest.mark.parametrize('step', ['eye', 'wall', 'strike'])
def test_the_eye_s_ring_stays_over_the_cue(p, monkeypatch, step):
    rings, real = [], game.gfx.circle
    monkeypatch.setattr(game.gfx, 'circle', lambda s, c, at, r, *a, **k: rings.append((at, r)) or real(s, c, at, r, *a, **k))
    _at(p, step)
    p.sim.enemy.eye[:] = [game.WIDTH // 2, game.GROUND_Y - 4]     # on the street
    p._shown = 0.5
    p.draw()
    big = [ring for ring in rings if ring[1] >= 20]
    assert big and all(y + r <= p.CUE_TOP for (x, y), r in big), big


def test_the_loss_card_s_advice_is_the_hunt_s(p):
    p.result = 'runner'
    said = " ".join(words for words, _, _ in p._match_lines())
    assert "TURN BACK" in said


def test_the_first_card_is_three_lines_under_its_title(p):
    lines = p._goal_lines()
    assert len(lines) <= 5, lines                           # LEARN THE PHANTOM, the title, three lines


def test_in_reach_stays_dark_while_a_pounce_would_land_on_their_invincible_blink(p):
    """A hit leaves them untouchable 30 of its 60 slowed frames: IN REACH lit over that lit for
    pounces that passed through them."""
    _at(p, 'pounce')
    e, r = p.sim.enemy, _runner(p)
    p.update(STEP)
    e.facing = 1
    r.world_x, r.y = e.world_x + 50, e.y
    r.invincible = 0
    assert p.in_reach()
    r.invincible = game.SHOT_INVINCIBLE_FRAMES
    assert not p.in_reach()


# ---- the eleventh judge (7.7): a double jump over nothing, a trap step passed jammed twice, labels
# on the bodies and rings, a ghost the screen never calls one ------------------------------------

def test_the_double_jump_is_learned_over_a_wall_one_jump_does_not_clear(p):
    _at(p, 'air_jump')
    wall = p._jump_wall
    assert wall in p.sim.world.obstacles
    e, r = p.sim.enemy, _runner(p)
    assert e.world_x < wall.get_rect().left < r.world_x                 # between you and them
    assert "WALL" in p.cue_words()


def test_the_double_jump_passes_once_you_are_over_the_wall(p):
    _at(p, 'air_jump')
    _do(p, 'air_jump')
    assert p._achieved and p.sim.enemy.world_x > p._jump_wall.get_rect().right


def test_a_single_jump_does_not_clear_the_lesson_s_wall(p):
    _at(p, 'air_jump')
    e = p.sim.enemy
    for _ in range(900):
        wall = p._jump_wall.get_rect()
        if e.on_ground and 0 < wall.left - (e.world_x + e.width / 2) < 70:
            _tap(p, JUMP)                                   # one jump only
            break
        p.update(STEP)
    _hold(p, (), 90)
    assert not p._achieved and e.world_x < p._jump_wall.get_rect().left


def test_name_tags_keep_off_the_other_body(p):
    """The BOT tag was buried under the Phantom as their Reversal threw it over them."""
    _at(p, 'turn')
    _hold(p, (), game.REVERSAL_FLIGHT_FRAMES + 2)
    e, r = p.sim.enemy, _runner(p)
    ex, ey = e.drawn_at()
    r.world_x, r.y = ex, ey + r.height + 20                 # the Phantom right over the runner's head
    tags = p._tag_rects()
    phantom = pygame.Rect(int(ex - p.camera.get_x() - e.width / 2), int(ey - e.height), e.width, e.height)
    assert not tags[1].colliderect(phantom)


def test_the_hunted_ring_keeps_off_your_name_tag(p, monkeypatch):
    rings, real = [], game.gfx.circle
    monkeypatch.setattr(game.gfx, 'circle', lambda s, c, at, rad, *a, **k: rings.append((at, rad)) if tuple(c)[:3] == (120, 200, 255)
                        else None or real(s, c, at, rad, *a, **k))
    _at(p, 'reversal')
    _hold(p, (), game.REVERSAL_FLIGHT_FRAMES + 2)
    rings.clear()
    p.draw()
    tag = p._tag_rects()[0]
    blue = [ring for ring in rings if ring[1] >= 20]
    assert blue
    for (x, y), rad in blue:
        assert y - rad > tag.bottom, ((x, y), rad, tag)


def test_out_of_reach_is_said_on_the_mark_it_is_about(p):
    _at(p, 'pounce')
    p._lunge_near = 150
    p.update(STEP)
    e = p.sim.enemy
    e.world_x = _runner(p).world_x - 300
    p.draw()
    rect = dict(p._placed)['reach']
    fx = e.world_x - p.camera.get_x() + (e.facing or 1) * p.pounce_reach()
    assert rect.left <= fx <= rect.right


def test_labels_on_the_street_sit_on_plates(p, monkeypatch):
    plated, real = {}, p._put
    monkeypatch.setattr(p, '_put', lambda screen, name, surf, spots, plate=False: plated.__setitem__(name, plate)
                        or real(screen, name, surf, spots, plate))
    _at(p, 'strike')
    p._shown = 0.5
    p.draw()
    assert plated.get('eye') and plated.get('ghost')


def test_the_ghost_is_called_a_ghost_where_it_is_drawn(p):
    _at(p, 'strike')
    assert "GHOST" in p._ghost_words()
