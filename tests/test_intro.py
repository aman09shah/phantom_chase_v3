"""The intro, THE HUNT: the Phantom finds the droid, the droid runs, the title lands.

The full cinematic plays on the first launch; later launches come in at the dark before
the title.  Any input skips it.  It hands over to a menu that has the title exactly where
the intro left it.
"""

import time

import pytest

from phantom.headless import game
from phantom_chase import intro_sound

pg = game.pygame
Intro = game.IntroScreen


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


@pytest.fixture(autouse=True)
def _quiet_after():
    """Its rain runs 8.7 s and the menu's music loops: left playing, a file of these holds
    every mixer channel, and the tests after them find none free for the music."""
    yield
    pg.mixer.stop()


def _at(g, seconds):
    """Put the intro *seconds* in, and run a frame there."""
    g.update(1 / 60)
    g.boot_screen.start_time = time.time() - seconds
    g.update(1 / 60)


# ---- the shape of it -------------------------------------------------------------------

def test_the_beats_come_in_order():
    i = Intro
    assert (0 < i.EYES_OPEN < i.POV < i.FALSE_LOCK < i.LOCK < i.BOLT < i.PHANTOM_IN < i.WINDUP
            < i.LUNGE < i.SLASH < i.BLACKOUT < i.SLAM < i.HIT < i.HANDOFF[0] < i.HANDOFF[1] <= i.TRANSITION)


def test_it_is_long_enough_to_build_and_short_enough_to_sit_through():
    assert 10.0 <= Intro.TRANSITION <= 12.5


def test_the_chase_cuts_on_the_heartbeat():
    """Every cut after the bolt lands on a beat: the picture and the pulse are one rhythm."""
    for at, _shot in Intro.CUTS[1:]:
        assert at in Intro.BEATS


def test_the_heartbeat_quickens():
    gaps = [b - a for a, b in zip(Intro.BEATS, Intro.BEATS[1:])]
    assert all(later < earlier for earlier, later in zip(gaps, gaps[1:]))


def test_the_dark_before_the_title_is_long_and_silent():
    """The reason the title lands: half a second of nothing, then an inhale into the hit."""
    assert Intro.SLAM - Intro.BLACKOUT > 0.45
    heard = [at for times in Intro.CUES.values() for at in times]
    lasts = intro_sound.sounds()
    for name, times in Intro.CUES.items():
        for at in times:
            if at < Intro.BLACKOUT:
                ends = at + len(lasts[name]) / intro_sound.RATE
                assert ends < Intro.BLACKOUT + 0.2, f"{name} rings on into the dark"
    assert not [at for at in heard if Intro.BLACKOUT < at < Intro.HIT - 0.4]


def test_the_slam_is_the_loudest_thing_in_it():
    import numpy as np
    peaks = {name: float(np.abs(wave).max()) for name, wave in intro_sound.sounds().items()}
    assert max(peaks, key=peaks.get) == 'slam'


# ---- sound -----------------------------------------------------------------------------

def test_it_loads_its_baked_sounds():
    assert set(Intro(game.MenuSystem()).sounds) == set(game.INTRO_SOUND_NAMES)


def test_without_the_files_it_synthesises_the_same_set(tmp_path):
    assert set(intro_sound.sounds()) == set(game.INTRO_SOUND_NAMES)
    assert set(Intro(game.MenuSystem(), audio_dir=str(tmp_path)).sounds) == set(game.INTRO_SOUND_NAMES)


def test_every_cue_is_a_sound_it_has():
    assert set(Intro.CUES) <= set(game.INTRO_SOUND_NAMES)


def test_it_plays_nothing_with_the_sound_off(fresh):
    played = []
    fresh.boot_screen._play = played.append
    fresh.sound.enabled = False
    _at(fresh, Intro.HIT + 0.1)
    assert played == []


def test_a_stall_does_not_fire_every_sound_it_missed_at_once(fresh):
    """Dragging the window stops the clock's frames, not the clock: a cue that is late
    is out of step with the picture, and a pile of them at once is noise."""
    played = []
    boot = fresh.boot_screen
    boot._play = played.append
    boot.update(1 / 60)
    played.clear()                                  # the rain, which starts with it
    boot.start_time -= Intro.BOLT + 0.05
    boot.update(1 / 60)
    assert played == ['bolt']


def test_skipping_stops_its_sounds(fresh, monkeypatch):
    stopped = []
    monkeypatch.setattr(fresh.boot_screen, "stop", lambda: stopped.append(True))
    fresh.update(1 / 60)
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    assert stopped


def test_the_menu_music_comes_in_on_the_slam_and_is_not_started_again(fresh, monkeypatch):
    calls = []
    monkeypatch.setattr(fresh.sound, "play_music", lambda track='menu', fade_ms=0: calls.append(track))
    _at(fresh, Intro.HIT - 0.2)
    assert calls == []
    _at(fresh, Intro.HIT + 0.05)
    assert calls == ['menu']
    _at(fresh, Intro.TRANSITION + 0.1)
    assert fresh.state == game.STATE_MENU and calls == ['menu']


def test_a_skipped_intro_still_starts_the_menu_music(fresh, monkeypatch):
    calls = []
    monkeypatch.setattr(fresh.sound, "play_music", lambda track='menu', fade_ms=0: calls.append(track))
    fresh.update(1 / 60)
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    assert calls == ['menu']


# ---- skipping, and coming back ---------------------------------------------------------

def test_it_hands_over_to_the_menu_on_its_own(fresh):
    assert fresh.state == game.STATE_BOOT_SCREEN
    _at(fresh, Intro.TRANSITION - 0.5)
    assert fresh.state == game.STATE_BOOT_SCREEN
    _at(fresh, Intro.TRANSITION + 0.1)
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
    assert game.Game().state == game.STATE_BOOT_SCREEN


def test_the_first_launch_plays_it_whole_and_later_ones_the_ending(fresh):
    assert fresh.boot_screen.start_from == 0
    _at(fresh, Intro.TRANSITION + 0.1)
    assert fresh.state == game.STATE_MENU
    again = game.Game()
    assert again.state == game.STATE_BOOT_SCREEN
    assert again.boot_screen.start_from == Intro.SHORT_FROM


def test_skipping_it_counts_as_having_seen_it(fresh):
    fresh.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_SPACE, mod=0, unicode=" ", scancode=0))
    assert game.Game().boot_screen.start_from == Intro.SHORT_FROM


def test_a_save_from_before_this_with_runs_in_it_has_seen_it(tmp_path, monkeypatch):
    import json
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "stats": {"runs": 3}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().boot_screen.start_from == Intro.SHORT_FROM


def test_the_short_version_is_short_and_hands_over_on_its_own(fresh):
    fresh._finish_intro()
    again = game.Game()
    again.update(1 / 60)
    assert again.boot_screen.elapsed() >= Intro.SHORT_FROM
    assert Intro.TRANSITION - Intro.SHORT_FROM < 2.5
    again.boot_screen.start_time -= Intro.TRANSITION - Intro.SHORT_FROM + 0.1
    again.update(1 / 60)
    assert again.state == game.STATE_MENU


def test_the_short_version_does_not_fire_every_earlier_sound_at_once(fresh):
    fresh._finish_intro()
    boot = game.Game().boot_screen
    played = []
    boot._play = played.append
    boot.update(1 / 60)
    assert played == [], "nothing from before the dark it comes in on"
    boot.start_time -= Intro.HIT - Intro.SHORT_FROM
    boot.update(1 / 60)
    assert 'slam' in played and 'heart' not in played


def test_the_short_version_opens_on_the_dark(fresh):
    fresh._finish_intro()
    again = game.Game()
    again.update(1 / 60)
    again.draw()
    r, g_, b, _ = game.screen.get_at((game.WIDTH // 2, game.HEIGHT // 2))
    assert max(r, g_, b) < 40


# ---- every moment of it ----------------------------------------------------------------

@pytest.mark.parametrize("seconds", [0.0, 0.7, 1.2, 1.9, 2.6, 3.3, 3.6, 3.8, 4.0, 4.3, 4.6, 5.3, 5.7,
                                     6.3, 6.7, 7.1, 7.4, 7.7, 7.9, 8.2, 8.5, 8.65, 9.0, 9.3, 9.4,
                                     9.8, 10.4, 10.9, 11.1])
def test_every_moment_draws(fresh, seconds):
    _at(fresh, seconds)
    fresh.draw()


def test_the_red_sight_gives_way_to_the_city_in_colour(fresh):
    """In its sight the city is one colour, red; when the droid bolts the colour floods back."""
    def tint(seconds):
        _at(fresh, seconds)
        fresh.draw()
        r, g_, b = pg.transform.average_color(game.screen, (0, 0, game.WIDTH, game.HEIGHT // 2))[:3]
        return r, g_, b
    r, g_, b = tint(2.2)
    assert r > 2 * max(g_, b), "the sight is red"
    r, g_, b = tint(Intro.BOLT + 0.8)
    assert b > r, "the night city is back in its own colours"


def test_you_are_told_you_can_skip_it_but_not_over_the_title(fresh, monkeypatch):
    shown = []
    boot = fresh.boot_screen
    real = boot.mono.render
    monkeypatch.setattr(boot.mono, "render", lambda s, *a: shown.append(s) or real(s, *a))
    for at, want in ((0.3, False), (2.6, True), (6.5, True), (Intro.HIT + 0.3, False)):
        shown.clear()
        boot.start_time = time.time() - at
        boot.update(1 / 60)
        boot.draw(game.screen)
        assert any("SKIP" in s for s in shown) is want, at


def test_the_title_lands_where_the_menu_keeps_it(fresh):
    """The intro does not cut to the menu: it moves the title to the menu's place for it."""
    assert fresh.boot_screen.logo_rect(Intro.TRANSITION) == pytest.approx(fresh.menu.logo_rect())


def test_the_menu_draws_the_logo(fresh):
    fresh._finish_intro()
    surf = game.gfx.surface((game.WIDTH, game.HEIGHT))
    game.gfx.fill(surf, (0, 0, 0))
    fresh.menu._draw_menu_title(surf, "PHANTOM CHASE", 1.0, fresh.menu._menu_cache())
    x, y, w, h = fresh.menu.logo_rect()
    lit = sum(1 for px in range(int(x), int(x + w), 6) for py in range(int(y), int(y + h), 6)
              if max(surf.get_at((px, py))[:3]) > 100)
    assert lit > 60


def test_the_logo_is_never_scaled_from_scratch_every_frame(fresh):
    """The slam and the glide change its size every frame: scaled from a near size, kept."""
    menu = fresh.menu
    for w in range(400, 2000, 7):
        menu.logo_at(w)
    assert len(menu._logo_sizes) <= menu.LOGO_SIZES_KEPT


def test_a_key_during_the_menus_reveal_finishes_it_rather_than_being_lost(fresh):
    fresh._finish_intro()
    assert fresh.state == game.STATE_MENU
    down = pg.event.Event(pg.KEYDOWN, key=pg.K_DOWN, mod=0, unicode="", scancode=0)
    fresh.handle_event(down)
    assert time.time() - fresh._menu_enter_time >= game.MenuSystem.BUTTONS_AT_S
    assert fresh.menu.selected is None, "the press that finished the reveal does not also move"
    fresh.handle_event(down)
    assert fresh.menu.selected is not None


def test_the_logo_ships_with_the_game():
    """The build bundles assets by name: a logo it leaves out is a menu that cannot draw."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = open(os.path.join(root, "packaging", "PhantomChase.spec"), encoding="utf-8").read()
    assert re.search(r"'assets',\s*'logo\.png'\)", spec)
    assert os.path.isfile(game.paths.resource("assets", "logo.png"))
