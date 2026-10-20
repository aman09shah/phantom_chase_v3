"""What packaging/PhantomChase.spec puts in the build, kept here so the tests can hold it to that
without running PyInstaller.
"""

from pathlib import Path

# The executable's manifest: PyInstaller's own, plus per-monitor DPI awareness.  SDL makes the
# game aware when the display opens (SDL_WINDOWS_DPI_AWARENESS in phantoms_assasin.py), which is
# what a player sees; declaring it here makes it true from launch, crash dialogs included, and
# lets the Windows App Certification Kit, which reads only the manifest, see it.
MANIFEST = Path(__file__).with_name("PhantomChase.manifest")
