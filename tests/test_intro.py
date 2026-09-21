"""The boot sequence: the full cinematic every launch, then the menu; any input skips it."""

import time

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


@pytest.mark.parametrize("seconds", [0.0, 1.0, 2.5, 3.3, 4.0, 5.2, 6.5, 7.2, 7.45, 7.8, 8.2, 8.9])
def test_every_moment_of_the_boot_draws(fresh, seconds):
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= seconds
    fresh.update(1 / 60)
    fresh.draw()


def test_it_is_short_enough_to_sit_through_every_launch():
    """It used to run 11.8s, of which about three were a cursor blinking and a fade."""
    assert game.BootScreen.TRANSITION <= 9.5


def test_the_corruption_arrives_at_full_exactly_as_the_flash_cuts_it(fresh):
    """Act two ends on its peak, not by draining away -- so the ramp must finish on time."""
    boot = fresh.boot_screen
    fresh.update(1 / 60)
    seen = []
    for at in (boot.PHASE1_START + 0.2, boot.PHASE1_START + 1.9, boot.PHASE2_START - 0.02):
        boot.start_time = time.time() - at
        boot.update(1 / 60)
        seen.append(boot.corruption_intensity)
    assert seen[0] < 0.05                      # barely there while the terminal still reports
    assert seen[1] < 0.35                      # and still building when the voice speaks
    assert seen[2] > 0.95                      # then almost all of it in the last moment
    assert seen == sorted(seen)


def test_the_voice_is_not_log_output(fresh):
    """The two lines that are not the terminal talking are kept apart from the ones that are."""
    boot = fresh.boot_screen
    assert len(boot.voice_lines) == 2
    assert all("watching" not in full and "stop" not in full for _, full in boot.corrupt_lines)
    assert boot.voice_font.get_height() > boot.mono_font.get_height() * 1.3
    spoken = [at for at, _ in boot.voice_lines]
    assert boot.PHASE1_START < spoken[0] < spoken[1] < boot.PHASE2_START


def test_the_city_arrives_where_the_menu_will_start_it(fresh):
    """RUN. plays over the menu's own city, scrolled so the hand-over is not a cut."""
    fresh.update(1 / 60)
    boot = fresh.boot_screen
    boot.start_time = time.time() - boot.RUN_APPEAR
    scene, cam_early, night, world_x = fresh._boot_city()
    boot.start_time = time.time() - boot.TRANSITION
    scene_late, cam_late, _, _ = fresh._boot_city()
    assert scene is scene_late is fresh.menu._menu_scene()   # the very same city, built once
    assert cam_early < cam_late == pytest.approx(0.0)        # ...arriving at the menu's own start
    assert (night, world_x) == (fresh.menu.MENU_NIGHT, fresh.menu.MENU_DISTRICT_X)


def test_you_are_told_you_can_skip_it_but_not_over_the_ending(fresh, monkeypatch):
    shown = []
    boot = fresh.boot_screen
    real = boot.mono_sm.render
    monkeypatch.setattr(boot.mono_sm, "render", lambda s, *a: shown.append(s) or real(s, *a))
    for at, want in ((0.4, False), (2.6, True), (6.0, True), (8.2, False)):
        shown.clear()
        boot.start_time = time.time() - at
        boot.update(1 / 60)
        boot.draw(game.screen)
        assert any("SKIP" in s for s in shown) is want, at
