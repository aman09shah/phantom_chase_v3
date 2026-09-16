"""The boot sequence: under two seconds, first launch only, and any input ends it."""

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def test_the_title_and_its_prompt_arrive_within_two_seconds():
    boot = game.BootScreen
    assert boot.PHASE1_START < boot.BLACKOUT_TIME < boot.RUN_APPEAR < boot.PROMPT_AT <= 2.0


def test_the_boot_waits_on_its_title_instead_of_timing_out(fresh):
    assert fresh.state == game.STATE_BOOT_SCREEN
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= 60
    fresh.update(1 / 60)
    assert fresh.state == game.STATE_BOOT_SCREEN


@pytest.mark.parametrize("event", [
    pg.event.Event(pg.KEYDOWN, key=pg.K_a, mod=0, unicode="a", scancode=0),
    pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(640, 360)),
    pg.event.Event(pg.FINGERDOWN, x=0.5, y=0.5, finger_id=0, touch_id=0, dx=0, dy=0, pressure=1),
], ids=["any key", "click", "tap"])
def test_any_input_ends_the_intro(fresh, event):
    fresh.update(1 / 60)
    assert fresh.handle_event(event)
    assert fresh.state == game.STATE_MENU


def test_the_key_that_skips_does_not_also_press_a_menu_button(fresh):
    fresh.boot_screen.start_time = None
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode="\r", scancode=0))
    assert fresh.state == game.STATE_MENU


def test_later_launches_open_on_the_menu(fresh):
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    again = game.Game()
    assert again.state == game.STATE_MENU


@pytest.mark.parametrize("seconds", [0.0, 0.2, 0.5, 0.7, 1.0, 1.25, 1.5, 2.2, 6.0])
def test_every_moment_of_the_boot_draws(fresh, seconds):
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= seconds
    fresh.update(1 / 60)
    fresh.draw()


def test_menu_buttons_take_clicks_within_a_second(fresh):
    assert game.MenuSystem.BUTTONS_AT_S < 1.0
