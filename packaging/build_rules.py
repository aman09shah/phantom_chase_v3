"""What packaging/PhantomChase.spec puts in the build and what it leaves out, kept here so the
tests can hold it to that without running PyInstaller.
"""

from pathlib import Path

# The executable's manifest: PyInstaller's own, plus per-monitor DPI awareness.  SDL makes the
# game aware when the display opens (SDL_WINDOWS_DPI_AWARENESS in phantoms_assasin.py), which is
# what a player sees; declaring it here makes it true from launch, crash dialogs included, and
# lets the Windows App Certification Kit, which reads only the manifest, see it.
MANIFEST = Path(__file__).with_name("PhantomChase.manifest")

# Folders the game never reads from, by where they land in the build.  scikit-learn's toy
# datasets, their descriptions and their tests: Adaptive mode only unpickles a fitted model.
LEFT_OUT = ("sklearn/datasets/",)


def ships(dest):
    """Whether a data file bound for *dest* (relative to the build folder) goes into it."""
    dest = dest.replace("\\", "/")
    return not dest.startswith(LEFT_OUT)
