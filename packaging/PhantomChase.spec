# PyInstaller build of Phantom Chase.  Run it through tools/build_app.py, which
# draws the icon, writes the version resource and then calls PyInstaller here.
#
# One folder rather than one file: a one-file build unpacks itself to a temporary
# directory on every launch, which adds seconds to a game that already spends
# twelve on its boot sequence, and trips antivirus scanners besides.
#
# The data below is laid out the way the game looks for it.  Two modules find
# their files relative to their own __file__, which under PyInstaller means the
# unpacked folder: assets/ beside phantom_chase/ (audio.py), and hunter_policy.json
# inside it (hunter.py).
#
# scikit-learn, and the scipy and joblib it pulls in, are left out always: they
# were there only to unpickle Adaptive mode's skill model, and Adaptive is gone.

import os
import sys

sys.path.insert(0, SPECPATH)
from build_rules import MANIFEST

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))

datas = [
    (os.path.join(ROOT, 'assets', 'audio'), 'assets/audio'),
    (os.path.join(ROOT, 'assets', 'fonts'), 'assets/fonts'),
    (os.path.join(ROOT, 'assets', 'icons'), 'assets/icons'),
    (os.path.join(ROOT, 'assets', 'menu'), 'assets/menu'),
    (os.path.join(ROOT, 'assets', 'city'), 'assets/city'),
    (os.path.join(ROOT, 'assets', 'threats'), 'assets/threats'),
    (os.path.join(ROOT, 'assets', 'characters'), 'assets/characters'),
    (os.path.join(ROOT, 'assets', 'icon.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'logo.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'icon.ico'), 'assets'),
    (os.path.join(ROOT, 'phantom_chase', 'hunter_policy.json'), 'phantom_chase'),
]
hiddenimports = []
excludes = ['tkinter', 'matplotlib', 'torch', 'pytest', 'IPython', 'PIL',
            'sklearn', 'scipy', 'joblib']

a = Analysis(
    [os.path.join(ROOT, 'phantoms_assasin.py')],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PhantomChase',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                      # UPX-packed executables are what scanners flag
    console=False,                  # a game, not a command: no console window behind it
    icon=os.path.join(ROOT, 'assets', 'icon.ico'),
    version=os.path.join(SPECPATH, 'version_info.txt'),
    manifest=str(MANIFEST),         # per-monitor DPI aware from launch: see build_rules.py
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='PhantomChase',
)
