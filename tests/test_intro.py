"""The intro, THE HUNT: the Phantom finds the droid, the droid runs, the title lands.

The whole of it plays on every launch.  The first time it cannot be skipped; after that
ENTER or SPACE (A or START on a pad) skips it, and it says so where you can read it.  It
hands over to a menu that has the title exactly where the intro left it.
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


@pytest.fixture
def seen(monkeypatch, tmp_path):
    """A game whose player has watched the intro through once."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    first = game.Game()
    first._finish_intro()
    return game.Game()


def _key(key):
    return pg.event.Event(pg.KEYDOWN, key=key, mod=0, unicode="", scancode=0)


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


def test_skipping_stops_its_sounds(seen, monkeypatch):
    stopped = []
    monkeypatch.setattr(seen.boot_screen, "stop", lambda: stopped.append(True))
    seen.update(1 / 60)
    seen.handle_event(_key(pg.K_SPACE))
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


def test_a_skipped_intro_still_starts_the_menu_music(seen, monkeypatch):
    calls = []
    monkeypatch.setattr(seen.sound, "play_music", lambda track='menu', fade_ms=0: calls.append(track))
    seen.update(1 / 60)
    seen.handle_event(_key(pg.K_SPACE))
    assert calls == ['menu']


def test_the_menu_music_survives_the_intro_handing_over(fresh):
    """The intro stopped every channel it had ever played on.  One whose sound had ended was
    free, the menu's music could start on it at the slam, and the handover cut the music."""
    for k in range(int(Intro.FIND * 20)):             # played through, so a handful of cues go off
        _at(fresh, k / 20)
    used = [channel for channel, _ in fresh.boot_screen._channels]
    assert len(used) >= 2
    for channel in used[1:]:
        channel.stop()                                # their sounds are over: the channels are free
    still = used[0]
    still_sound = still.get_sound()
    used[1].play(fresh.sound.music['menu'], loops=-1) # and the music lands on one of them
    fresh.sound.music_channel = used[1]
    fresh._intro_music = True
    fresh._finish_intro()
    assert used[1].get_busy()
    if still_sound is not None:                       # its own sound, still going, is cut
        assert not still.get_busy()


# ---- every launch, and skipping ----------------------------------------------------------

def test_it_hands_over_to_the_menu_on_its_own(fresh):
    assert fresh.state == game.STATE_BOOT_SCREEN
    _at(fresh, Intro.TRANSITION - 0.5)
    assert fresh.state == game.STATE_BOOT_SCREEN
    _at(fresh, Intro.TRANSITION + 0.1)
    assert fresh.state == game.STATE_MENU


def test_every_launch_plays_the_whole_of_it(seen):
    assert seen.state == game.STATE_BOOT_SCREEN
    seen.update(1 / 60)
    assert seen.boot_screen.elapsed() < 0.5, "from the dark, not from the title"


@pytest.mark.parametrize("event", [
    _key(pg.K_SPACE), _key(pg.K_RETURN), _key(pg.K_a),
    pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(640, 360)),
    pg.event.Event(pg.JOYBUTTONDOWN, button=0, instance_id=1, joy=1),
], ids=["space", "enter", "a key", "click", "pad A"])
def test_the_first_time_it_cannot_be_skipped(fresh, event):
    fresh.update(1 / 60)
    fresh.handle_event(event)
    assert fresh.state == game.STATE_BOOT_SCREEN


@pytest.mark.parametrize("event", [
    _key(pg.K_SPACE), _key(pg.K_RETURN), _key(pg.K_KP_ENTER),
    pg.event.Event(pg.JOYBUTTONDOWN, button=0, instance_id=1, joy=1),
    pg.event.Event(pg.JOYBUTTONDOWN, button=game.InputState.PAD_START, instance_id=1, joy=1),
], ids=["space", "enter", "keypad enter", "pad A", "pad START"])
def test_once_seen_enter_or_space_skips_it(seen, event):
    seen.update(1 / 60)
    assert seen.handle_event(event)
    assert seen.state == game.STATE_MENU


@pytest.mark.parametrize("event", [
    _key(pg.K_a), _key(pg.K_ESCAPE), _key(pg.K_DOWN),
    pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(640, 360)),
    pg.event.Event(pg.FINGERDOWN, x=0.5, y=0.5, finger_id=0, touch_id=0, dx=0, dy=0, pressure=1),
], ids=["a key", "escape", "arrow", "click", "tap"])
def test_once_seen_nothing_else_skips_it(seen, event):
    seen.update(1 / 60)
    seen.handle_event(event)
    assert seen.state == game.STATE_BOOT_SCREEN


def test_the_key_that_skips_does_not_also_press_a_menu_button(seen):
    seen.boot_screen.start_time = None
    seen.handle_event(_key(pg.K_RETURN))
    assert seen.state == game.STATE_MENU


def test_watching_it_through_is_what_lets_it_be_skipped(fresh):
    _at(fresh, Intro.TRANSITION + 0.1)
    assert fresh.state == game.STATE_MENU
    assert game.Game().boot_screen.skippable


def test_a_save_from_before_this_with_runs_in_it_has_seen_it(tmp_path, monkeypatch):
    import json
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "stats": {"runs": 3}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().boot_screen.skippable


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


class _Pad:
    """A raw joystick with nothing held."""
    def get_name(self): return "Xbox Controller"
    def get_numbuttons(self): return 12
    def get_button(self, i): return False
    def get_numhats(self): return 1
    def get_hat(self, i): return (0, 0)
    def get_numaxes(self): return 6
    def get_axis(self, i): return 0.0


def _hint_shown(g, at):
    g.boot_screen.start_time = time.time() - at
    g.update(1 / 60)
    g.draw()
    return g.boot_screen.hint_rect() is not None


def test_the_skip_note_is_up_whenever_it_can_be_skipped(seen):
    for at in (0.6, 2.6, 6.5, Intro.HIT + 0.3, Intro.HANDOFF[0] - 0.1):
        assert _hint_shown(seen, at), at
    assert not _hint_shown(seen, Intro.HANDOFF[0] + 0.2), "not over the title on its way to the menu"


def test_no_skip_note_the_first_time(fresh):
    for at in (0.6, 2.6, 6.5, Intro.HIT + 0.3):
        assert not _hint_shown(fresh, at), at


@pytest.mark.parametrize("at", [2.6, 5.3, Intro.HIT + 0.6, 10.0])
def test_the_skip_note_can_be_read_over_whatever_is_behind_it(seen, at):
    """It was grey type a fifth the brightness of the city it sat on.  Light letters on a
    dark plate, the same over the red sight, the chase and the title."""
    _hint_shown(seen, at)
    x, y, w, h = seen.boot_screen.hint_rect()
    s = game.gfx.scale
    plate = game.screen.subsurface((round(x * s), round(y * s), round(w * s), round(h * s)))
    lum = [sum(plate.get_at((px, py))[:3]) / 3 for px in range(0, plate.get_width(), 2)
           for py in range(0, plate.get_height(), 2)]
    lit = sum(1 for v in lum if v > 200)
    dark = sum(1 for v in lum if v < 40)
    assert lit > 40, "the letters are bright"
    assert dark > len(lum) * 0.4, "on something dark"


def test_the_skip_note_names_the_pad_when_one_is_in_use(seen):
    seen.input.joysticks[1] = _Pad()
    seen.input.last_device = 'pad'
    seen.update(1 / 60)
    assert "A" in seen.boot_screen.skip_keys
    seen.input.last_device = 'keyboard'
    seen.update(1 / 60)
    assert seen.boot_screen.skip_keys == ("ENTER", "SPACE")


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
    assert fresh.menu.selected == 'play', "the press that finished the reveal does not also move"
    fresh.handle_event(down)
    assert fresh.menu.selected == 'friends'


def test_the_logo_ships_with_the_game():
    """The build bundles assets by name: a logo it leaves out is a menu that cannot draw."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = open(os.path.join(root, "packaging", "PhantomChase.spec"), encoding="utf-8").read()
    assert re.search(r"'assets',\s*'logo\.png'\)", spec)
    assert os.path.isfile(game.paths.resource("assets", "logo.png"))


def test_the_menu_city_ships_with_the_game():
    """The menu's city is painted files (tools/make_menu_city.py); a build without them is a menu
    with nothing behind it."""
    import os
    import re
    from phantom_chase import menu_city
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = open(os.path.join(root, "packaging", "PhantomChase.spec"), encoding="utf-8").read()
    assert re.search(r"'assets',\s*'menu'\),\s*'assets/menu'", spec)
    for name in menu_city.BAKE:
        file = f"band_{name}.png" if name in {b['name'] for b in menu_city.BANDS} else f"{name}.png"
        assert os.path.isfile(game.paths.resource("assets", "menu", file)), file
    assert os.path.isfile(game.paths.resource("assets", "menu", "city.json"))
