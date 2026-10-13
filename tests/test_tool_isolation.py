"""The development tools run the game on a throwaway save, and write nothing to a real one.

golden_frames, filmstrip and bench_draw changed into a temp folder and called that a fresh
save, but the game keeps its files in the per-user data folder, not the current one.  So
every capture read the developer's own save into frames meant to be reproducible, and
golden_frames' game-over frame appended a 65-second run to the developer's run history.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("golden_frames.py", "filmstrip.py", "bench_draw.py")

PROBE = """
import os, sys
sys.path.insert(0, os.getcwd())      # as every tool does: the scratch folder is about to be the cwd
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
from phantom_chase import paths
scratch = paths.scratch("isolation_")
from phantom.headless import game
print(scratch)
print(game.SAVE_FILE)
print(game.RUNS_FILE)
print(paths.migrate(["phantom_chase_save.json", "phantom_chase_runs.jsonl"]))
"""


def test_a_scratch_data_folder_holds_everything_the_game_writes():
    out = subprocess.run([sys.executable, "-c", PROBE], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.strip().splitlines()[-4:]
    scratch, save, runs, brought = out
    assert Path(save).parent == Path(scratch)
    assert Path(runs).parent == Path(scratch)
    assert brought == "[]", "nobody's save is copied into a scratch folder"


def test_every_tool_that_builds_a_game_uses_one():
    for name in TOOLS:
        source = (ROOT / "tools" / name).read_text(encoding="utf-8")
        assert "paths.scratch(" in source, name
        assert "os.chdir(tempfile" not in source, name
        assert source.index("paths.scratch(") < source.index("phantom.headless"), (
            f"{name}: the data folder is fixed when the game is imported, so it has to come first")
