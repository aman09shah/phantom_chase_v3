"""Make the repo root importable and force headless SDL before pygame loads."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import phantom.headless  # noqa: E402,F401  (sets the dummy SDL drivers on import)
