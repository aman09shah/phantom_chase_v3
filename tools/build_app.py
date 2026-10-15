"""Build Phantom Chase into something a player can install and run.

    python tools/build_app.py                 # the application folder
    python tools/build_app.py --installer     # and the Windows installer
    python tools/build_app.py --no-adaptive   # without scikit-learn (a much smaller build)

What it does, in order: draws the icon from the game's own sprite, writes the
version resource Windows reads out of the executable, runs PyInstaller against
packaging/PhantomChase.spec, and -- with --installer -- runs Inno Setup over
packaging/PhantomChase.iss to produce the setup program.

The result is dist/PhantomChase/PhantomChase.exe: no Python to install, no
console window, no pip, and a save that lives in the player's own folder rather
than beside the game (phantom_chase/paths.py).
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
sys.path.insert(0, str(ROOT))

from phantom_chase import VERSION

COMPANY = "Alku Studios"
PRODUCT = "Phantom Chase: Neural Hunter"

# Where Inno Setup puts its compiler, for the common case of not having it on PATH.
ISCC_GUESSES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
]


def version_tuple():
    parts = [int(p) for p in VERSION.split(".")] + [0, 0, 0, 0]
    return tuple(parts[:4])


def write_version_info():
    """The resource Windows shows in the file's Properties, and SmartScreen reads."""
    quad = version_tuple()
    text = f"""# Written by tools/build_app.py -- edit VERSION in phantom_chase/__init__.py instead.
VSVersionInfo(
  ffi=FixedFileInfo(filevers={quad}, prodvers={quad}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
        StringStruct('CompanyName', {COMPANY!r}),
        StringStruct('FileDescription', {PRODUCT!r}),
        StringStruct('FileVersion', {VERSION!r}),
        StringStruct('InternalName', 'PhantomChase'),
        StringStruct('LegalCopyright', {f'Copyright (c) {COMPANY}'!r}),
        StringStruct('OriginalFilename', 'PhantomChase.exe'),
        StringStruct('ProductName', {PRODUCT!r}),
        StringStruct('ProductVersion', {VERSION!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    out = PACKAGING / "version_info.txt"
    out.write_text(text, encoding="utf-8")
    return out


def run(command, **kwargs):
    print("$", " ".join(str(c) for c in command))
    return subprocess.run(command, check=True, **kwargs)


def find_iscc():
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return Path(found)
    for guess in ISCC_GUESSES:
        if guess.is_file():
            return guess
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--installer", action="store_true",
                    help="also build the Windows setup program (needs Inno Setup 6)")
    ap.add_argument("--no-adaptive", action="store_true",
                    help="leave out scikit-learn; Adaptive mode then says it is unavailable")
    ap.add_argument("--clean", action="store_true", help="throw away the previous build first")
    args = ap.parse_args(argv)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is not installed:  pip install -r requirements-build.txt",
              file=sys.stderr)
        return 2

    run([sys.executable, str(ROOT / "tools" / "make_icon.py")])
    print(f"version resource: {write_version_info()}")

    env = dict(os.environ, PHANTOM_BUILD_ADAPTIVE="0" if args.no_adaptive else "1")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm",
               "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"),
               str(PACKAGING / "PhantomChase.spec")]
    if args.clean:
        command.insert(3, "--clean")
    run(command, cwd=str(ROOT), env=env)

    app = ROOT / "dist" / "PhantomChase"
    size = sum(f.stat().st_size for f in app.rglob("*") if f.is_file())
    print(f"\n{app}  ({size / (1 << 20):.0f} MB)")

    if args.installer:
        iscc = find_iscc()
        if iscc is None:
            print("Inno Setup 6 was not found; install it from https://jrsoftware.org/isdl.php",
                  file=sys.stderr)
            return 2
        run([str(iscc), f"/DMyAppVersion={VERSION}", str(PACKAGING / "PhantomChase.iss")],
            cwd=str(ROOT))
        print(f"\ninstaller: {ROOT / 'dist' / f'PhantomChase-{VERSION}-setup.exe'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
