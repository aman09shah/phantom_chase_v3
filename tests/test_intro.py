"""The boot sequence: the full cinematic every launch, then the menu; any input skips it."""

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def test_the_beats_come_in_order():
    boot = game.BootScreen
    assert (boot.BAR_END < boot.PHASE1_START < boot.BLACKOUT_TIME
            < boot.RUN_APPEAR < boot.TRANSITION)


def test_it_hands_over_to_the_menu_on_its_own(fresh):
    assert fresh.state == game.STATE_BOOT_SCREEN
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= game.BootScreen.TRANSITION - 1
    fresh.update(1 / 60)
    assert fresh.state == game.STATE_BOOT_SCREEN          # still on RUN.
    fresh.boot_screen.start_time -= 2
    fresh.update(1 / 60)
    assert fresh.state == game.STATE_MENU


@pytest.mark.parametrize("event", [
    pg.event.Event(pg.KEYDOWN, key=pg.K_a, mod=0, unicode="a", scancode=0),
    pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(640, 360)),
    pg.event.Event(pg.FINGERDOWN, x=0.5, y=0.5, finger_id=0, touch_id=0, dx=0, dy=0, pressure=1),
], ids=["any key", "click", "tap"])
def test_any_input_skips_the_intro(fresh, event):
    fresh.update(1 / 60)
    assert fresh.handle_event(event)
    assert fresh.state == game.STATE_MENU


def test_the_key_that_skips_does_not_also_press_a_menu_button(fresh):
    fresh.boot_screen.start_time = None
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, mod=0, unicode="\r", scancode=0))
    assert fresh.state == game.STATE_MENU


def test_every_launch_plays_it(fresh):
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    again = game.Game()
    assert again.state == game.STATE_BOOT_SCREEN


@pytest.mark.parametrize("seconds", [0.0, 1.0, 2.8, 4.0, 6.0, 8.5, 9.4, 10.5, 11.5])
def test_every_moment_of_the_boot_draws(fresh, seconds):
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= seconds
    fresh.update(1 / 60)
    fresh.draw()
