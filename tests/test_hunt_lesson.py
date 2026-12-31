"""LEARN THE PHANTOM (phantom_chase/hunt_lesson.py): each move met once, stopped for, shown and made; then a hunt."""

import pygame
import pytest

from phantom.headless import game
from phantom.players.hunters import Hunter
from phantom_chase import cinema, hunt
from phantom_chase import hunt_lesson as lesson
from phantom_chase.tuning import FULL_SPEED_MULT, LESSON_HUNT_PIPS, LESSON_LOOK_FRAMES, LESSON_REST_FRAMES

LAST = len(lesson.BEATS)


class Learner:
    """Someone who does what the screen says and nothing else, *wait* frames after it stops, pressing for *tap*."""

    def __init__(self, at=0, seed=3, wait=LESSON_LOOK_FRAMES, tap=3):
        self.g = g = lesson.build(game)()
        g.at, g.match_seed = at, seed
        g.start_round()
        g._cut = 0
        self.keys, self.left, self.wait, self.tap, self.frames = set(), 0, wait, tap, 0
        g.held_keys = lambda: set(self.keys)

    def frame(self, answers=True):
        g = self.g
        self.left -= 1
        if self.left == 0:
            self.keys = set()
        if answers and g.held is not None and g.held >= self.wait and not self.keys:
            self.keys, self.left = {g.SIM_KEY[lesson.BEATS[g.at].press]}, self.tap
        g.update(1 / 60)
        self.frames += 1

    def until(self, what, most=1200):
        for _ in range(most):
            if what():
                return
            self.frame()
        raise AssertionError(f"stuck on {self.g.step}, beat {self.g.at}, {self.g._since} frames in")


def _at(step):
    return next(k for k, b in enumerate(lesson.BEATS) if b.step == step)


@pytest.mark.parametrize('step', lesson.STEPS)
def test_doing_only_what_is_shown_finishes_every_move_the_first_time(step):
    """The least a person does: the button, once, for a twentieth of a second."""
    p = Learner(_at(step))
    g, asked = p.g, []
    while g.step == step and p.frames < 1200:
        if g.held == 1:
            asked.append(g.at)
        p.frame()
    assert g.step != step, f"stuck: stopped for {asked}"
    assert asked == [k for k, b in enumerate(lesson.BEATS) if b.step == step]       # each beat once: none had to be set up again


def test_the_world_waits_for_the_one_button_and_for_as_long_as_it_takes():
    p = Learner(_at('stealth'))
    g = p.g
    p.until(lambda: g.held is not None)
    frame, x = g.sim.frame, g.sim.enemy.world_x
    for _ in range(900):                        # a quarter of a minute, and every other button tried
        p.keys = {g.SIM_KEY[m] for m in ('dash', 'jump', 'shoot', 'rage')} if _ % 40 < 20 else set()
        p.frame(answers=False)
    assert (g.sim.frame, g.sim.enemy.world_x) == (frame, x) and g.held >= 900
    p.keys = {g.SIM_KEY['stealth']}
    p.frame(answers=False)
    p.keys = set()
    for _ in range(6):
        p.frame(answers=False)
    assert hunt.unseen(g.sim.enemy) and g.held is None


def test_a_button_still_down_as_the_world_stops_is_not_the_answer():
    p = Learner(_at('dash'))
    g = p.g
    while g.held is None:
        p.keys = {g.SIM_KEY['dash']}
        p.frame(answers=False)
    for _ in range(90):
        p.frame(answers=False)
    assert g.held == 90                         # held all the while: what it does has not been seen
    p.keys = set()
    p.frame(answers=False)
    p.keys = {g.SIM_KEY['dash']}
    p.frame(answers=False)
    assert g.held is None


def test_a_move_that_does_not_come_off_is_set_up_again():
    p = Learner(_at('shoot'))
    g = p.g
    p.until(lambda: not g._asked)
    g.sim.enemy.fireballs.clear()
    for _ in range(4000):
        p.frame()
        g.sim.enemy.fireballs.clear()           # every shot is lost
        g.sim.seats[1].player.invincible = 0
        if g._asked and g._since > LESSON_REST_FRAMES:
            break
    assert g.step == 'shoot' and g._asked


def test_nothing_the_droid_does_ends_a_lesson_or_takes_from_it():
    p = Learner(0)
    g = p.g
    while g.lesson and p.frames < 6000:
        p.frame()
        q = g.sim.seats[1].player
        assert q.health == q.max_health and g.vs == lesson.PLAYING
    assert not g.lesson


def test_it_ends_in_a_hunt_that_is_neither_kept_nor_paid():
    p = Learner(LAST)
    g = p.g
    assert g.sim.rules.health == LESSON_HUNT_PIPS and not isinstance(g.sim.rules, lesson.LessonRules)
    before, bot = (g.total_coins, dict(g.stats)), Hunter('hunter', 3)
    g.seat_keys = lambda people_only=False: [bot(g.sim), None if people_only else g.sim.rules.keys(g.sim)]
    p.until(lambda: g.vs == lesson.MATCH_OVER, 9000)
    assert (g.total_coins, dict(g.stats)) == before
    g.pick('hunt', None)
    assert g.handoff == 'hunt'


def test_every_move_can_be_skipped_from_the_pause_menu():
    g = Learner(0).g
    seen = []
    for _ in lesson.STEPS:
        seen.append(g.step)
        g.toggle_pause()
        g.pick('skip', None)
    assert tuple(seen) == lesson.STEPS and not g.lesson
    assert 'skip' not in dict(g.PAUSE_ITEMS)


def test_every_move_a_hunt_has_is_met():
    assert set(hunt.MOVES) | {'jump'} == {b.press for b in lesson.BEATS}


@pytest.mark.parametrize('device', ['keys', 'xbox'])
def test_the_bar_shows_the_button_the_move_is_on(device, monkeypatch):
    p = Learner(_at('ambush'))
    g = p.g
    shown = []
    monkeypatch.setattr(cinema, 'ask', lambda pa, surf, tokens, *rest, **k: shown.append(tokens))
    p.until(lambda: g.held is not None and g._bars > 0)
    if device == 'xbox':
        monkeypatch.setattr(g.input, 'pad', lambda d: type('Pad', (), {'family': 'xbox'})())
        g.lobby.devices[0] = 0
    g.draw()
    own = ('pad', g.pad_controls()['ambush'][0], 'xbox') if device == 'xbox' else ('key', game.key_label(g.key_controls()['ambush']).upper())
    assert shown[-1] == [own]


def test_every_line_fits_its_bar():
    screen = game.gfx.surface((cinema.WIDTH, cinema.HEIGHT))
    for b in lesson.BEATS:
        screen.fill((255, 0, 0))
        pygame.draw.rect(screen, cinema.INK, (0, cinema.HEIGHT - cinema.BAR_PX, cinema.WIDTH, cinema.BAR_PX))
        cinema.ask(game, screen, [('key', "RIGHT SHIFT")], b.verb, b.does, b.colour, 1.0, 20)
        edge = [screen.get_at((x, y))[:3] for x in (8, cinema.WIDTH - 9) for y in range(cinema.HEIGHT - cinema.BAR_PX, cinema.HEIGHT)]
        assert set(edge) == {cinema.INK}, b
        assert cinema.text_surface(b.told, 40, b.colour).get_width() < cinema.WIDTH - 40


@pytest.mark.parametrize('step', lesson.STEPS)
def test_buttons_pressed_at_random_skip_no_stop_and_do_nothing_before_it(step):
    """A leap over the wall before the stop for it left the lesson waiting for a wall that was behind you."""
    import random
    p, rng = Learner(_at(step)), random.Random(4)
    g = p.g
    for _ in range(900):
        if g.held is not None:
            break
        p.keys = {g.SIM_KEY[m] for m in ('jump', *hunt.MOVES) if rng.random() < 0.3}
        p.frame(answers=False)
        assert g.sim.enemy.on_ground and not g.sim.enemy.pouncing and g.sim.enemy.current_ability is None
    assert g.held is not None and g.at == _at(step)
    for n in range(LESSON_LOOK_FRAMES - 1):
        p.keys = {g.SIM_KEY[lesson.BEATS[g.at].press]} if n % 6 < 3 else set()
        p.frame(answers=False)
    assert g.held is not None


def test_the_street_goes_by_at_one_pace_between_moves():
    """Aman, 1 January: too fast, at random.  You were run at your own pace and the droid carried along ahead of you, so
    it went by at anything from four pixels a frame to twenty-one, a RAGE still running on from the move before."""
    p = Learner(0)
    g, paces = p.g, []
    while g.lesson and p.frames < 6000:
        between = g.held is None and not g._acting and not g._cut and g.step != 'jump'
        x = g.sim.camera.x
        p.frame()
        if between and g.held is None and not g._acting and g.lesson and not g._slow:
            paces.append(g.sim.camera.x - x)
    droid = g.sim.seats[1].player
    assert len(paces) > 500 and max(paces) < droid.scroll_speed * FULL_SPEED_MULT * 1.15
