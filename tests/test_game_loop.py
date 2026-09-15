"""The main loop: fixed simulation steps whatever the frame rate, and a loop the browser can run."""

import asyncio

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


def test_the_async_loop_the_browser_runs_saves_and_stops_on_quit(g, monkeypatch):
    saved = []
    monkeypatch.setattr(g, "_save", lambda *args, **kwargs: saved.append(True))
    monkeypatch.setattr(game.pygame, "quit", lambda: None)
    pg.event.clear()
    pg.event.post(pg.event.Event(pg.QUIT))
    asyncio.run(g.run_async())
    assert saved == [True]
