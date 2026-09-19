"""Build the zip to send playtesters: the game, a double-click launcher, and nothing else.

    python tools/package_testers.py            # dist/PhantomChase-<date>-<commit>.zip

Inside is one folder, PhantomChase, holding the game, "Play Phantom Chase.bat"
(which installs Python if needed, then the game's three packages, then starts
it), a README for testers, and the adaptive-difficulty model.  No save file,
research code outside what Adaptive mode imports, logs or datasets.
"""

import datetime
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"

FILES = [
    "Play Phantom Chase.bat",
    "requirements-play.txt",
    "phantoms_assasin.py",
    "results/phase05/skill.json",          # Adaptive mode's flow band...
    "results/phase05/skill_model.pkl",     # ...and skill model
]
TREES = ["phantom_chase", "assets", "phantom"]   # phantom/: what Adaptive mode imports
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc"}

README = """PHANTOM CHASE - playtest build {version}
==========================================

Thanks for trying it!

HOW TO PLAY (Windows 10 or 11)
  1. Unzip this folder anywhere (Desktop is fine). Don't run it from inside the zip.
  2. Double-click "Play Phantom Chase.bat".
     - The first time it sets itself up: it installs Python if you don't have it,
       then downloads about 100 MB of game libraries. That takes a minute or two.
     - After that it starts straight away.
  3. If Windows says "Windows protected your PC", click "More info", then "Run anyway".
     (It says that for any file downloaded from someone who isn't a big publisher.)

CONTROLS
  RIGHT or D - sprint        SPACE / W / UP - jump (press again in the air to double jump)
  LEFT SHIFT - dash          F - shoot           ESC or P - pause        M - sound
  A gamepad works too. Keys can be changed in Settings > Controls.

MODES (chosen when you press PLAY)
  ROOKIE    - the Phantom follows fixed rules. Start here.
  HUNTER    - a neural network trained to catch players. After each run it
              tells you what it noticed about how you play.
  ADAPTIVE  - threats ease off when you're struggling and push when you're not.

WHAT WOULD HELP MOST
  - How far did you get, and what ended your runs?
  - Was anything confusing, unfair, or boring? When did you want to stop?
  - Did you want to play "just one more"? Why, or why not?
  - Anything broken: what you were doing, and a screenshot if you can.

Your progress is saved in phantom_chase_save.json in this folder.
To uninstall, delete the folder (Python, if the launcher installed it, stays).
"""


def version():
    date = datetime.datetime.now().astimezone().date().isoformat()
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "local"
    return f"{date}-{commit}"


def files():
    for name in FILES:
        yield ROOT / name
    for tree in TREES:
        for path in sorted((ROOT / tree).rglob("*")):
            if path.is_file() and not (SKIP_PARTS & set(path.parts)) and path.suffix not in SKIP_SUFFIXES:
                yield path


def build(out_dir=DIST):
    tag = version()
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"PhantomChase-{tag}.zip"
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files():
            if not path.exists():
                raise SystemExit(f"missing: {path.relative_to(ROOT)}")
            zf.write(path, Path("PhantomChase") / path.relative_to(ROOT))
            count += 1
        zf.writestr("PhantomChase/README.txt", README.format(version=tag).replace("\n", "\r\n"))
    print(f"wrote {out} ({count + 1} files, {out.stat().st_size / 1e6:.1f} MB)")
    return out


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else DIST)
