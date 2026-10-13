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


# ---- a returning player: the ending, not the whole of it -----------------------------------
# The full 11.75 s played on every launch, and the fiftieth launch is where it is a toll
# rather than a moment.  The first plays it whole; later ones come in at the cut to black.

def test_the_first_launch_plays_it_whole_and_later_ones_the_ending(fresh):
    assert fresh.boot_screen.start_from == 0
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= game.BootScreen.TRANSITION
    fresh.update(1 / 60)
    assert fresh.state == game.STATE_MENU
    again = game.Game()
    assert again.state == game.STATE_BOOT_SCREEN
    assert again.boot_screen.start_from == game.BootScreen.SHORT_FROM


def test_skipping_it_counts_as_having_seen_it(fresh):
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    assert game.Game().boot_screen.start_from == game.BootScreen.SHORT_FROM


def test_the_short_version_is_short_and_hands_over_on_its_own(fresh):
    fresh._finish_intro()
    again = game.Game()
    again.update(1 / 60)
    assert again.boot_screen.elapsed() >= game.BootScreen.SHORT_FROM
    assert game.BootScreen.TRANSITION - game.BootScreen.SHORT_FROM < 2.5
    again.boot_screen.start_time -= game.BootScreen.TRANSITION - game.BootScreen.SHORT_FROM + 0.1
    again.update(1 / 60)
    assert again.state == game.STATE_MENU


def test_the_short_version_does_not_fire_every_earlier_sound_at_once(fresh):
    fresh._finish_intro()
    boot = game.Game().boot_screen
    played = []
    boot._play = played.append
    boot.update(1 / 60)
    assert played == [], "nothing from before the dark it comes in on"
    boot.start_time -= game.BootScreen.RUN_APPEAR - game.BootScreen.SHORT_FROM
    boot.update(1 / 60)
    assert played == ["run_impact"], "and RUN. lands as it always does"


def test_the_short_version_does_not_open_on_a_white_screen(fresh):
    fresh._finish_intro()
    again = game.Game()
    again.update(1 / 60)
    again.draw()
    r, g_, b, _ = game.screen.get_at((game.WIDTH // 2, game.HEIGHT // 2))
    assert max(r, g_, b) < 40, "the first thing a returning player sees is the dark, not the flash"


def test_a_save_from_before_this_with_runs_in_it_has_seen_it(tmp_path, monkeypatch):
    import json
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "stats": {"runs": 3}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().boot_screen.start_from == game.BootScreen.SHORT_FROM


@pytest.mark.parametrize("seconds", [0.0, 1.0, 2.4, 2.9, 3.6, 4.3, 4.9, 6.2, 7.3,
                                     8.2, 9.4, 9.65, 10.0, 10.5, 11.4])
def test_every_moment_of_the_boot_draws(fresh, seconds):
    fresh.update(1 / 60)
    fresh.boot_screen.start_time -= seconds
    fresh.update(1 / 60)
    fresh.draw()


def test_it_is_long_enough_to_build_and_short_enough_to_sit_through():
    """It has run at both extremes.  11.8s with three dead seconds in it was long;
    9.0s with those cut left nothing to build with.  This is the middle, and every
    second of it has something developing in it."""
    assert 10.0 <= game.BootScreen.TRANSITION <= 12.5


def test_the_loading_bar_never_finishes(fresh):
    """It stops short of full and hangs there, which says the machine is not fine
    a good two seconds before any line admits it."""
    boot = fresh.boot_screen
    fresh.update(1 / 60)
    boot.start_time = time.time() - (boot.BAR_END + 1.0)
    boot.update(1 / 60)
    assert 0.9 < boot.loading_bar_progress < 1.0
    assert boot.loading_bar_progress == pytest.approx(boot.BAR_STALL)


def test_a_check_waits_before_it_answers(fresh):
    """MEMORY CHECK: and SIGNAL LINK: stop before their answer.

    The pause is the drama.  A line that prints its own bad news at typing speed is
    a status line; one that stops and thinks about it for most of a second is a beat.
    """
    boot = fresh.boot_screen
    held = [(trig, full, hold) for trig, full, hold in boot.boot_lines if hold]
    assert len(held) == 2
    for trig, full, (idx, pause) in held:
        assert pause >= 0.4
        waiting = boot._typewriter(full, trig, trig + idx * boot.char_speed + pause * 0.5,
                                   hold=(idx, pause))
        answered = boot._typewriter(full, trig, trig + idx * boot.char_speed + pause + 0.3,
                                    hold=(idx, pause))
        assert waiting == full[:idx]          # stopped, mid-line
        assert len(answered) > idx            # and then it answers


def test_the_beep_lands_with_the_answer_not_with_the_question(fresh):
    boot = fresh.boot_screen
    for trig, full, hold in boot.boot_lines:
        if hold:
            assert boot._answer_at(trig, hold) > trig + hold[1] * 0.9


def test_something_is_wrong_before_anything_says_so(fresh):
    """One flicker and a few bad glyphs while the terminal still reads clean."""
    boot = fresh.boot_screen
    assert boot.GLITCH_AT < boot.PHASE1_START - 1.0
    assert boot.GLITCH_S < 0.3                      # you are meant to half-miss it


def test_the_corruption_climbs_in_steps_and_goes_quiet_before_the_voice(fresh):
    """A staircase, not a ramp.

    Each line that lands makes it worse and then it settles, so the next step is
    felt as a step; and it drops almost to nothing right before the voice, because
    a line lands harder out of silence than out of noise.
    """
    boot = fresh.boot_screen
    spoke_at = boot.voice_lines[0][0] - boot.PHASE1_START
    hit = boot._corruption_at(0.30)
    calm = boot._corruption_at(0.90)
    error = boot._corruption_at(1.95)
    quiet = boot._corruption_at(spoke_at)
    peak = boot._corruption_at(boot.PHASE2_START - boot.PHASE1_START)
    assert calm < hit                               # it steadies after the first hit
    assert error > hit                              # the next step is worse than the first
    assert quiet < calm * 0.6                       # and then the floor drops out
    assert peak > 0.99                              # everything, exactly at the cut


def test_the_voice_is_spelled_out_rather_than_printed(fresh):
    boot = fresh.boot_screen
    assert boot.VOICE_SPEED > boot.char_speed * 2


def test_the_dark_before_run_is_long_enough_to_be_felt(fresh):
    """The longest the sequence holds still, and the reason RUN. lands at all."""
    boot = game.BootScreen
    flash = 0.18
    assert boot.RUN_APPEAR - boot.BLACKOUT_TIME - flash > 0.45


def test_the_panel_is_sized_to_what_it_holds(fresh):
    """A panel stretched to both edges keeps the empty half it was drawn to fix."""
    boot = fresh.boot_screen
    px, _, pw, _ = boot.PANEL
    widest = max(boot.mono_font.size("> " + full)[0] for _, full, _h in boot.boot_lines)
    assert px + pw // 2 == pytest.approx(game.WIDTH // 2, abs=8)     # centred on the screen
    assert boot.TEXT_X + widest < px + pw                            # and it fits
    assert pw < game.WIDTH * 0.7


def test_the_voice_is_not_log_output(fresh):
    """The two lines that are not the terminal talking are kept apart from the ones that are."""
    boot = fresh.boot_screen
    assert len(boot.voice_lines) == 2
    assert all("watching" not in full and "stop" not in full for _, full in boot.corrupt_lines)
    assert boot.voice_font.get_height() > boot.mono_font.get_height() * 1.3
    spoken = [at for at, _ in boot.voice_lines]
    assert boot.PHASE1_START < spoken[0] < spoken[1] < boot.PHASE2_START


def test_you_are_told_you_can_skip_it_but_not_over_the_ending(fresh, monkeypatch):
    shown = []
    boot = fresh.boot_screen
    real = boot.mono_sm.render
    monkeypatch.setattr(boot.mono_sm, "render", lambda s, *a: shown.append(s) or real(s, *a))
    for at, want in ((0.4, False), (2.6, True), (7.5, True), (10.4, False)):
        shown.clear()
        boot.start_time = time.time() - at
        boot.update(1 / 60)
        boot.draw(game.screen)
        assert any("SKIP" in s for s in shown) is want, at


def test_a_key_during_the_menus_reveal_finishes_it_rather_than_being_lost(fresh):
    """The list flickers in over 2.5 s and took no input until it had: a returning player's
    ENTER, pressed the moment the menu came up, did nothing at all."""
    fresh._finish_intro()
    assert fresh.state == game.STATE_MENU
    down = pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode="", scancode=0)
    fresh.handle_event(down)
    assert time.time() - fresh._menu_enter_time >= game.MenuSystem.BUTTONS_AT_S
    assert fresh.menu.selected is None, "the press that finished the reveal does not also move"
    fresh.handle_event(down)
    assert fresh.menu.selected is not None
