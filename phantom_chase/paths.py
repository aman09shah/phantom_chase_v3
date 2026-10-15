"""Where the game keeps the things it writes.

The save, the display log and the run history used to be bare relative names:
they landed wherever the game happened to be started from.  That works for a
checkout you run with ``python phantoms_assasin.py`` and fails for an installed
application in two ways at once -- the install folder is not writable, so a
run of the game earns nothing and says nothing about it, and starting the game
from two different folders gives the player two different saves.

So the writable files live in the per-user data folder the platform sets aside
for exactly this, and the install folder holds only the things that ship with
the game.  An existing save beside the script is carried across once (see
:func:`migrate`), because that file is someone's hours and the one thing here
that cannot be rebuilt.

Nothing in this module may raise.  A home folder that cannot be written is a
reason to fall back to the old behaviour, not a reason the game does not start.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

APP = "PhantomChase"
# A run from the code keeps a folder of its own.  The two used to share one, so the
# installed game on the machine it was made on started with every coin and upgrade
# from testing it: never the fresh start a new install should be.
DEV_APP = "PhantomChase-dev"
ENV = "PHANTOM_CHASE_DATA"       # set this to put the save anywhere you like

_dir = None                      # resolved once; None until first asked
_scratch = False                 # a tool's throwaway folder: nothing is migrated into it


def install_dir():
    """The folder the game itself was installed to -- read-only once packaged."""
    if getattr(sys, "frozen", False):                 # PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir():
    """The folder holding the files that ship with the game: art, audio, the policy.

    PyInstaller unpacks those beside the executable rather than into it, and
    says where through ``sys._MEIPASS``; from a checkout it is simply the
    project folder.
    """
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else install_dir()


def resource(*parts):
    """One file that ships with the game, as a string path."""
    return str(resource_dir().joinpath(*parts))


def _platform_base():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(base) if base else Path.home() / "AppData" / "Local"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    base = os.environ.get("XDG_DATA_HOME")
    return Path(base) if base else Path.home() / ".local" / "share"


def _platform_dir():
    """The installed game's folder, or -- run from the code -- a folder of its own."""
    return _platform_base() / (APP if getattr(sys, "frozen", False) else DEV_APP)


def data_dir():
    """The folder for everything the game writes, made if it is not there yet.

    Falls back to the current folder -- the game's old behaviour -- if the
    per-user folder cannot be created, so there is always somewhere to write.
    """
    global _dir
    if _dir is not None:
        return _dir
    override = os.environ.get(ENV)
    want = Path(override) if override else _platform_dir()
    try:
        want.mkdir(parents=True, exist_ok=True)
        _dir = want
    except OSError:
        _dir = Path.cwd()
    return _dir


def package_family():
    """The MSIX package family this copy runs in (the Microsoft Store's build), or None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
        length = ctypes.c_uint32(0)
        if kernel.GetCurrentPackageFamilyName(ctypes.byref(length), None) != 122:   # too small: packaged
            return None
        name = ctypes.create_unicode_buffer(length.value)
        if kernel.GetCurrentPackageFamilyName(ctypes.byref(length), name) != 0:
            return None
        return name.value or None
    except Exception:  # noqa: BLE001 - nothing here may raise
        return None


def shown(path):
    """Where *path* really is on disk, to show a player or open in Explorer.

    Packaged as an MSIX, a folder the game makes under LOCALAPPDATA is made by Windows in
    the package's own folder, ``Packages/<family>/LocalCache/Local``, instead.  The game reads
    and writes it under the usual name without noticing, but Explorer, outside the package,
    would open the usual folder and find it empty.  A folder that was already there (an
    earlier installer's) is written in place, so whichever of the two exists is the real one.
    """
    path = Path(path)
    family, local = package_family(), os.environ.get("LOCALAPPDATA")
    if not family or not local:
        return path
    try:
        inside = path.relative_to(local)
    except ValueError:
        return path
    redirected = Path(local, "Packages", family, "LocalCache", "Local", inside)
    return redirected if redirected.exists() else path


def reset():
    """Forget the resolved folder, so a changed environment is read again (tests)."""
    global _dir
    _dir = None


def scratch(prefix="phantom_"):
    """A throwaway data folder for a tool, so it plays on a fresh save and writes to no real one.

    Call it before the game is imported: the game fixes where its files are when it
    loads.  Changing into a temp folder is not enough on its own -- the files live in
    the data folder, not the current one -- and nothing is migrated into this one, or
    the installed game's save would be copied in as the "fresh" one.
    """
    global _dir, _scratch
    folder = tempfile.mkdtemp(prefix=prefix)
    os.environ[ENV] = folder
    os.chdir(folder)
    _dir, _scratch = None, True
    return folder


def resolve(name):
    """The full path of one file the game writes, as a string."""
    return str(data_dir() / name)


def legacy_dirs():
    """Where a save written by an older build could be: beside the game, or where it was started."""
    seen, out = set(), []
    places = [install_dir(), Path.cwd()]
    if not getattr(sys, "frozen", False):
        # Where the code's save lived while it shared one: first, because it is the live
        # save -- a file beside the script is from before saves moved out of it at all.
        places.insert(0, _platform_base() / APP)
    for d in places:
        try:
            key = d.resolve()
        except OSError:
            continue
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def migrate(names):
    """Bring files written by an older build into the data folder, once.

    Copies rather than moves: the file is the player's progress, and leaving the
    original where it was means an older build keeps working and nothing is lost
    if this one is uninstalled.  A file already in the data folder is never
    overwritten -- that one is the live save and the one beside the game is the
    older copy.

    Returns the names actually brought across, for the display log.
    """
    if _scratch:
        return []
    brought = []
    target = data_dir()
    for name in names:
        dest = target / name
        if dest.exists():
            continue
        for d in legacy_dirs():
            src = d / name
            try:
                if src.is_file() and src.resolve() != dest.resolve():
                    shutil.copy2(src, dest)
                    brought.append(name)
                    break
            except OSError:
                continue
    return brought
