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
                           ("CRASH_FILE", "phantom_chase_crash.log")):
        monkeypatch.setattr(phantoms_assasin, name, str(tmp_path / filename))
