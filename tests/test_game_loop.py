"""The main loop: fixed simulation steps whatever the frame rate."""

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture
def g(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    return shell


def _updates(g, monkeypatch):
    calls = []
    monkeypatch.setattr(g, "update", lambda dt: calls.append(dt))
    return calls


def test_a_slow_display_still_steps_the_world_60_times_a_second(g, monkeypatch):
    calls = _updates(g, monkeypatch)
    for _ in range(30):                               # one second at 30 fps
        g.advance(1 / 30)
    assert len(calls) == 60
    assert set(calls) == {game.Game.STEP}


def test_a_fast_display_does_not_speed_the_game_up(g, monkeypatch):
    calls = _updates(g, monkeypatch)
    for _ in range(144):                              # one second at 144 Hz
        g.advance(1 / 144)
    assert 59 <= len(calls) <= 60


def test_a_stall_is_dropped_rather_than_fast_forwarded(g, monkeypatch):
    _updates(g, monkeypatch)
    assert g.advance(2.0) == game.Game.MAX_STEPS_PER_FRAME
    assert g.advance(0.0) == 0


def test_only_closing_the_window_ends_the_loop(g):
    key = pg.event.Event(pg.KEYDOWN, key=pg.K_p, mod=0, unicode="", scancode=0)
    assert g.handle_event(key) is True
    assert g.handle_event(pg.event.Event(pg.QUIT)) is False


def test_the_loop_saves_and_stops_on_quit(g, monkeypatch):
    saved = []
    monkeypatch.setattr(g, "_save", lambda *args, **kwargs: saved.append(True))
    monkeypatch.setattr(game.pygame, "quit", lambda: None)
    pg.event.clear()
    pg.event.post(pg.event.Event(pg.QUIT))
    g.run()
    assert saved == [True]


# ---- pacing: one step for every frame that took about one ---------------------

def test_a_frame_that_took_about_a_step_is_exactly_one_step(g, monkeypatch):
    """A timer that counts whole milliseconds hands back 16 and 17 ms, never 16.67:
    the leftover piled up into a frame with no step and then one with two -- a hitch
    every half second that grew with the speed of the run."""
    _updates(g, monkeypatch)
    steps = [g.advance(ms / 1000) for ms in [16, 17, 16, 17, 16, 16, 17] * 60]
    assert set(steps) == {1}


class _FakeClock:
    """Time that moves only when slept through or spun on, for _pace."""

    def __init__(self, oversleep=0.0):
        self.t, self.oversleep, self.slept = 100.0, oversleep, []

    def now(self):
        self.t += 0.0001                     # each look at the clock costs a little
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s + self.oversleep


@pytest.mark.parametrize("oversleep", [0.0, 0.0015])
def test_frames_are_paced_on_the_fine_clock_a_step_apart(g, oversleep):
    clock = _FakeClock(oversleep)
    starts = []
    for _ in range(30):
        g._pace(clock.now, clock.sleep)
        starts.append(clock.t)
        clock.t += 0.004                     # the frame's own work
    gaps = [b - a for a, b in zip(starts[1:], starts[2:])]
    assert all(abs(gap - game.Game.STEP) < 0.0005 for gap in gaps), gaps


def test_the_loop_does_not_lean_on_the_coarse_frame_timer(g, monkeypatch):
    """clock.tick() sleeps in the system timer's steps -- 15.6 ms on Windows unless some
    other program has asked for finer -- and frames came 31 ms apart."""
    paced = []
    class Coarse:
        def tick(self, *a):
            pytest.fail("clock.tick paces the loop")
    monkeypatch.setattr(game, "clock", Coarse())
    monkeypatch.setattr(g, "_pace", lambda *a: paced.append(True))
    monkeypatch.setattr(g, "_save", lambda *args, **kwargs: None)
    monkeypatch.setattr(game.pygame, "quit", lambda: None)
    pg.event.clear()
    pg.event.post(pg.event.Event(pg.QUIT))
    g.run()
    assert paced
