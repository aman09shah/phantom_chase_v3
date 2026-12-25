"""Make the repo root importable and force headless SDL before pygame loads."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import phantom.headless  # noqa: E402,F401  (sets the dummy SDL drivers on import)


@pytest.fixture(autouse=True)
def _player_files_to_tmp(tmp_path, monkeypatch):
    """Keep everything the game writes out of the player's own folder.

    A finished run appends a line to RUNS_FILE and most screens save, and tests
    finish runs by the hundred.  These used to be relative names, so a test that
    changed directory was safe by accident; they are absolute now (the game is
    an application and writes to the per-user data folder), and the accident no
    longer holds -- a test run wrote two dozen junk runs over a real save.  So
    point every one of them at the test's own directory, up front and for every
    test.  A test that wants to read what it wrote uses the same paths, through
    ``game.SAVE_FILE`` and the rest.
    """
    import phantoms_assasin
    from phantom_chase import history
    for name, filename in (("SAVE_FILE", "phantom_chase_save.json"),
                           ("RUNS_FILE", history.FILE),
                           ("LOG_FILE", "phantom_chase_display.log"),
                           ("CRASH_DIR", "crash_reports")):
        monkeypatch.setattr(phantoms_assasin, name, str(tmp_path / filename))


def pytest_addoption(parser):
    parser.addoption("--testmap", action="store_true", default=False,
                     help="record which functions each test runs, for tools/select_tests.py")


def pytest_configure(config):
    if config.getoption("--testmap"):
        import importlib.util
        spec = importlib.util.spec_from_file_location("select_tests", ROOT / "tools" / "select_tests.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        config.pluginmanager.register(module.Recorder(config), "phantom-testmap")


@pytest.fixture(autouse=True)
def _the_whole_hud(request, monkeypatch):
    """A new save's HUD comes a part at a time (Game.HUD_PARTS).  Only tests/test_hud_reveal.py is
    about that: everywhere else a new game has all of it, as anyone who has played does."""
    if request.path.name != "test_hud_reveal.py":
        from phantom.headless import game
        monkeypatch.setattr(game.Game, "HUD_AT_FIRST", game.Game.HUD_PARTS)
