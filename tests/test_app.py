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
    for name in ("SAVE_FILE", "RUNS_FILE", "LOG_FILE", "CRASH_FILE"):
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


def test_resetting_progress_takes_the_backup_with_it(shell):
    shell._save()
    shell._save()
    shell._delete_save()
    assert not Path(game.SAVE_FILE).exists()
    assert not Path(game.SAVE_FILE + game.BACKUP_SUFFIX).exists()
    assert shell._load_save() == {}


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


# ---- a crash says where it went ----------------------------------------------

def test_a_crash_is_written_down_and_not_swallowed(data_dir, monkeypatch, capsys):
    monkeypatch.setattr(game, "CRASH_FILE", paths.resolve("crash.log"))
    monkeypatch.setattr(game.os, "name", "posix")            # no dialog in a test run
    monkeypatch.setattr(pg.display, "quit", lambda: None)
    try:
        raise ValueError("the phantom ate the frame")
    except ValueError:
        game.report_crash(*sys.exc_info())                   # must not raise
    written = Path(game.CRASH_FILE).read_text(encoding="utf-8")
    assert "the phantom ate the frame" in written
    assert "Traceback" in written
    assert game.CRASH_FILE in capsys.readouterr().err        # and the player is told where


# ---- the icon ----------------------------------------------------------------

def test_the_icon_holds_every_size_windows_asks_for():
    blob = Path(paths.resource("assets", "icon.ico")).read_bytes()
    reserved, kind, count = struct.unpack("<HHH", blob[:6])
    assert (reserved, kind) == (0, 1) and count == 7
    sides = {blob[6 + 16 * i] or 256 for i in range(count)}
    assert sides == {16, 24, 32, 48, 64, 128, 256}
