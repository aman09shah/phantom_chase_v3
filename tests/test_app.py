"""Being an installed application: where files are kept, and what happens when that fails."""

import json
import struct
import sys
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import paths

pg = game.pygame


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """A data folder of this test's own, as the game would resolve it."""
    monkeypatch.setenv(paths.ENV, str(tmp_path / "data"))
    paths.reset()
    yield tmp_path
    paths.reset()


# ---- where the writable files live ------------------------------------------

def test_what_the_game_writes_goes_to_the_users_own_folder(data_dir):
    where = paths.data_dir()
    assert where.is_dir()                                    # made, not merely named
    assert paths.resolve("save.json") == str(where / "save.json")


def test_a_data_folder_that_cannot_be_made_falls_back_rather_than_stopping(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.ENV, str(tmp_path / "blocked" / "under"))
    monkeypatch.chdir(tmp_path)
    paths.reset()

    def refuse(*a, **k):
        raise OSError("read-only")

    monkeypatch.setattr(Path, "mkdir", refuse)
    assert paths.data_dir() == Path.cwd()
    paths.reset()


def test_a_save_beside_the_game_is_carried_across_once(data_dir, monkeypatch):
    old = data_dir / "install"
    old.mkdir()
    (old / "phantom_chase_save.json").write_text('{"total_coins": 19125}', encoding="utf-8")
    monkeypatch.setattr(paths, "legacy_dirs", lambda: [old])

    assert paths.migrate(["phantom_chase_save.json"]) == ["phantom_chase_save.json"]
    moved = Path(paths.resolve("phantom_chase_save.json"))
    assert json.loads(moved.read_text())["total_coins"] == 19125
    assert (old / "phantom_chase_save.json").exists()        # copied: the original is someone's hours

    # a second launch must not reach back over the save the game has since written
    moved.write_text('{"total_coins": 20000}', encoding="utf-8")
    assert paths.migrate(["phantom_chase_save.json"]) == []
    assert json.loads(moved.read_text())["total_coins"] == 20000


@pytest.fixture
def local_appdata(tmp_path, monkeypatch):
    """No override: the folder resolved the way a player's machine resolves it."""
    monkeypatch.delenv(paths.ENV, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    paths.reset()
    yield tmp_path
    paths.reset()


def test_the_installed_game_and_a_run_from_the_code_keep_separate_saves(local_appdata, monkeypatch):
    """They shared one folder, so installing the game on the machine it was made on
    started it with every coin and upgrade from testing: never a fresh start."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    paths.reset()
    installed = paths.data_dir()
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    paths.reset()
    from_code = paths.data_dir()
    assert installed == local_appdata / paths.APP
    assert from_code != installed and from_code.parent == local_appdata


def test_a_run_from_the_code_brings_the_shared_save_across_once(local_appdata, monkeypatch):
    """Progress made while the two shared a folder stays with the code, where it was made."""
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    shared = local_appdata / paths.APP
    shared.mkdir()
    (shared / "phantom_chase_save.json").write_text('{"total_coins": 17321}', encoding="utf-8")
    paths.reset()
    assert paths.migrate(["phantom_chase_save.json"]) == ["phantom_chase_save.json"]
    mine = Path(paths.resolve("phantom_chase_save.json"))
    assert mine.parent != shared
    assert json.loads(mine.read_text())["total_coins"] == 17321


def test_the_installed_game_never_takes_a_save_from_the_code(local_appdata, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    paths.reset()
    assert all(d.name != paths.DEV_APP for d in paths.legacy_dirs())


def test_the_files_that_ship_with_the_game_are_found_beside_it():
    assert Path(paths.resource("assets")).is_dir()
    assert Path(paths.resource("assets", "icon.png")).is_file()


def test_every_file_the_game_writes_is_kept_away_from_the_player_during_tests(tmp_path):
    """The guard on the accident that these paths used to be relative.

    Tests changed directory and were safe by that alone.  The game is an
    application now and writes to an absolute path in the player's own folder,
    so a test run went straight over a real save.  conftest redirects all four.
    """
    import phantoms_assasin
    for name in ("SAVE_FILE", "RUNS_FILE", "LOG_FILE", "CRASH_DIR"):
        written = Path(getattr(phantoms_assasin, name))
        assert written.is_absolute()
        assert written.parent == tmp_path, f"{name} would land in {written.parent}"


# ---- a save that fails, and the one before it -------------------------------

@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.total_coins = 4321
    return g


def test_the_save_before_this_one_is_kept(shell):
    shell._save()
    shell.total_coins = 9999
    shell._save()
    backup = Path(game.SAVE_FILE + game.BACKUP_SUFFIX)
    assert json.loads(Path(game.SAVE_FILE).read_text())["total_coins"] == 9999
    assert json.loads(backup.read_text())["total_coins"] == 4321


def test_a_save_that_will_not_load_falls_back_to_the_backup(shell):
    shell._save()                                            # 4321 -> the save
    shell.total_coins = 9999
    shell._save()                                            # 4321 -> the backup
    Path(game.SAVE_FILE).write_text("{ truncated", encoding="utf-8")
    assert shell._load_save()["total_coins"] == 4321         # a run old, not empty


def test_a_save_that_cannot_be_written_says_so_instead_of_going_quiet(shell, tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "nowhere" / "save.json"))
    assert shell._save() is False
    assert shell.save_error                                  # and the player is told, on every screen
    shell.state = game.STATE_MENU
    shell.draw()                                             # the warning strip must draw


def test_a_save_that_works_clears_the_warning(shell):
    shell.save_error = "something earlier"
    assert shell._save() is True
    assert shell.save_error is None


# ---- quality presets ---------------------------------------------------------

def test_an_older_saves_full_resolution_switch_becomes_a_quality(tmp_path, monkeypatch):
    save = tmp_path / "save.json"
    save.write_text(json.dumps({"settings": {"full_resolution": False}}), encoding="utf-8")
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.saved_quality() == "performance"
    assert game.Game().settings["render_quality"] == "performance"

    save.write_text(json.dumps({"settings": {"full_resolution": True}}), encoding="utf-8")
    assert game.saved_quality() == "balanced"
    assert "full_resolution" not in game.Game().settings


def test_the_quality_steps_through_its_choices_and_stops_at_the_ends(shell):
    shell.settings["render_quality"] = "performance"
    shell.cycle_setting("render_quality", -1)
    assert shell.settings["render_quality"] == "performance"      # already at the bottom
    for expected in ("balanced", "sharp", "sharp"):
        shell.cycle_setting("render_quality", 1)
        assert shell.settings["render_quality"] == expected
    assert "SHARP" in shell.settings_menu.buttons["render_quality"]["text"]


@pytest.mark.parametrize("quality,expected", [("performance", 1.0), ("balanced", 1.5), ("sharp", 2.0)])
def test_the_quality_is_a_ceiling_on_how_much_is_drawn(monkeypatch, quality, expected):
    monkeypatch.delenv("PHANTOM_RENDER_SCALE", raising=False)
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(game, "saved_quality", lambda: quality)
    monkeypatch.setattr(pg.display, "get_desktop_sizes", lambda: [(3840, 2160)])
    assert game.choose_render_scale(fullscreen=True) == expected


def _screen(monkeypatch, desktop, room=None, headless=False):
    """A screen of *desktop* pixels with *room* for a window; *headless* keeps the dummy
    display, for a running shell that must never open a real window."""
    monkeypatch.delenv("PHANTOM_RENDER_SCALE", raising=False)
    if not headless:
        monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(pg.display, "get_desktop_sizes", lambda: [desktop])
    monkeypatch.setattr(game, "work_area", lambda: room or desktop)


@pytest.mark.parametrize("quality,expected", [("performance", 1.0), ("balanced", 1.25), ("sharp", 1.5)])
def test_on_a_1080p_screen_every_quality_draws_something_different(monkeypatch, quality, expected):
    """BALANCED and SHARP were both 1.5 on a 1080p screen, so the choice changed nothing."""
    _screen(monkeypatch, (1920, 1080))
    monkeypatch.setattr(game, "saved_quality", lambda: quality)
    assert game.choose_render_scale(fullscreen=True) == pytest.approx(expected)


@pytest.mark.parametrize("quality", ["performance", "balanced", "sharp"])
def test_the_window_fills_the_room_whatever_the_quality(monkeypatch, quality):
    """PERFORMANCE used to open a smaller window rather than draw less and stretch it."""
    _screen(monkeypatch, (1920, 1080), room=(1600, 900))
    monkeypatch.setattr(game, "saved_quality", lambda: quality)
    assert game.window_size(fullscreen=False) == (1600, 900)
    assert game.window_size(fullscreen=True) == (1920, 1080)


def test_the_quality_row_says_what_it_draws(monkeypatch, shell):
    _screen(monkeypatch, (1920, 1080), headless=True)
    shell.settings["fullscreen"] = True
    shell.settings["render_quality"] = "balanced"
    shell._apply_settings()
    assert "1600x900" in shell.settings_menu.buttons["render_quality"]["text"]


def test_the_quality_help_names_each_resolution(monkeypatch, shell):
    _screen(monkeypatch, (1920, 1080), headless=True)
    shell.settings["fullscreen"] = True
    help_text = " ".join(shell._setting_help_lines("render_quality"))
    for size in ("1280x720", "1600x900", "1920x1080"):
        assert size in help_text
    assert "restart" in help_text.lower()


def test_scaling_is_named_for_what_it_does(shell):
    """SHARP SCALING: ON meant smooth, which is the opposite of what it said."""
    shell.settings["sharp_scaling"] = True
    shell._apply_settings()
    assert shell.settings_menu.buttons["sharp_scaling"]["text"] == "SCALING: SMOOTH"
    shell.toggle_setting("sharp_scaling")
    assert shell.settings_menu.buttons["sharp_scaling"]["text"] == "SCALING: CRISP"


def test_a_window_is_opened_the_size_of_the_frame(monkeypatch):
    """The default used to draw 1920x1080 and smoothscale it into a 1600x900 window."""
    monkeypatch.delenv("PHANTOM_RENDER_SCALE", raising=False)
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(game, "saved_quality", lambda: "sharp")
    monkeypatch.setattr(pg.display, "get_desktop_sizes", lambda: [(1920, 1080)])
    monkeypatch.setattr(game, "work_area", lambda: (1920, 1030))
    scale = game.choose_render_scale(fullscreen=False)
    room = game.window_room()
    assert round(game.WIDTH * scale) <= room[0] and round(game.HEIGHT * scale) <= room[1]
    assert scale == pytest.approx(min(room[0] / game.WIDTH, room[1] / game.HEIGHT))


# ---- vsync is asked for once, and only once ----------------------------------

def _record_opens(monkeypatch):
    """Stand in for SDL, and write down how each window was asked for."""
    asked = []

    def set_mode(size, flags=0, depth=0, display=0, vsync=0):
        asked.append(vsync)
        return pg.Surface(size)

    monkeypatch.setattr(game, "_vsync_spent", False)
    monkeypatch.setattr(pg.display, "set_mode", set_mode)
    return asked


def test_the_second_window_does_not_ask_for_vsync_again(monkeypatch):
    """A vsync display re-opened asking for vsync comes back alive and blank.

    pygame-ce 2.5.8 raises nothing and reports the size that was asked for, so
    the only defence is never making the second request.  This shipped: a save
    with fullscreen on opened a window, then re-opened it, and the game was a
    black rectangle that responded to nothing.
    """
    asked = _record_opens(monkeypatch)
    game._open_display((1280, 720))
    game._open_display((1920, 1080), pg.FULLSCREEN)
    game._open_display((1280, 720))
    assert asked == [1, 0, 0]


def test_a_refused_vsync_is_not_asked_for_a_second_time(monkeypatch):
    """Refusal spends the one request too; what follows must still be drawable."""
    asked = []

    def set_mode(size, flags=0, depth=0, display=0, vsync=0):
        asked.append(vsync)
        if vsync:
            raise pg.error("vsync not available")
        return pg.Surface(size)

    monkeypatch.setattr(game, "_vsync_spent", False)
    monkeypatch.setattr(pg.display, "set_mode", set_mode)
    assert game._open_display((1280, 720)) is not None
    assert game._open_display((1280, 720)) is not None
    assert asked == [1, 0, 0]


def test_the_window_the_game_starts_in_is_the_one_it_was_left_in(monkeypatch):
    """Opening windowed and switching a moment later is the second open to avoid.

    It also chose the render scale for a window the game never used: a fullscreen
    player drew 1600x900 and had it stretched to 1920x1080 every frame.
    """
    monkeypatch.delenv("PHANTOM_RENDER_SCALE", raising=False)
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    monkeypatch.setattr(game, "saved_quality", lambda: "sharp")
    monkeypatch.setattr(pg.display, "get_desktop_sizes", lambda: [(1920, 1080)])
    monkeypatch.setattr(game, "work_area", lambda: (1600, 900))
    assert game.choose_render_scale(fullscreen=True) == pytest.approx(1.5)
    assert game.choose_render_scale(fullscreen=False) == pytest.approx(1.25)


# (a crash and its report: tests/test_crash.py)


# ---- the icon ----------------------------------------------------------------

def test_the_icon_holds_every_size_windows_asks_for():
    blob = Path(paths.resource("assets", "icon.ico")).read_bytes()
    reserved, kind, count = struct.unpack("<HHH", blob[:6])
    assert (reserved, kind) == (0, 1) and count == 7
    sides = {blob[6 + 16 * i] or 256 for i in range(count)}
    assert sides == {16, 24, 32, 48, 64, 128, 256}


def test_a_new_install_sets_aside_every_file_the_game_writes():
    """The installer moves the old progress out of the way by name; a file the game
    writes that it does not know would carry an old run into a 'fresh' install."""
    import os
    import re
    iss = (Path(paths.install_dir()) / "packaging" / "PhantomChase.iss").read_text(encoding="utf-8")
    assert re.search(r"DataFolder = '([^']+)'", iss).group(1) == paths.APP
    names = set(re.findall(r"Names\[\d\] := '([^']+)'", iss))
    written = {os.path.basename(f) for f in (game.SAVE_FILE, game.RUNS_FILE, game.LOG_FILE)}
    written.add(os.path.basename(game.SAVE_FILE) + game.BACKUP_SUFFIX)
    assert written <= names, written - names
    # the crash reports are a folder: a fresh install should not ask for the last one's
    folders = set(re.findall(r"Folders\[\d\] := '([^']+)'", iss))
    assert os.path.basename(game.CRASH_DIR) in folders


# ---- a save edited by hand ------------------------------------------------------------------

def _edit(path, **changes):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data.update(changes)
    Path(path).write_text(json.dumps(data), encoding="utf-8")


def test_a_save_the_game_wrote_is_signed_and_loads_as_its_own(shell):
    shell._save()
    assert "signature" in json.loads(Path(game.SAVE_FILE).read_text())
    again = game.Game()
    assert again.total_coins == 4321 and not again.save_modified


def test_a_save_edited_by_hand_still_loads_but_is_marked_as_edited(shell):
    shell._save()
    _edit(game.SAVE_FILE, total_coins=999999)
    again = game.Game()
    assert again.total_coins == 999999                       # nothing taken away...
    assert again.save_modified                               # ...but it is known
    assert "SAVE EDITED" in again.stats_caption()


def test_the_mark_outlasts_the_next_save(shell):
    shell._save()
    _edit(game.SAVE_FILE, total_coins=999999)
    edited = game.Game()
    edited._save()                                           # signed again, by the game
    assert game.Game().save_modified


def test_a_save_from_before_signatures_is_not_taken_for_an_edited_one(shell):
    Path(game.SAVE_FILE).write_text(json.dumps({"total_coins": 700, "high_score": 50}), encoding="utf-8")
    old = game.Game()
    assert old.total_coins == 700 and not old.save_modified
    old._save()
    assert not game.Game().save_modified


def test_resetting_progress_is_a_fresh_start_for_the_mark_too(shell):
    shell._save()
    _edit(game.SAVE_FILE, total_coins=999999)
    edited = game.Game()
    edited.reset_progress()
    assert not edited.save_modified and not game.Game().save_modified
