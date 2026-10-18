# PyInstaller build of Phantom Chase.  Run it through tools/build_app.py, which
# draws the icon, writes the version resource and then calls PyInstaller here.
#
# One folder rather than one file: a one-file build unpacks itself to a temporary
# directory on every launch, which adds seconds to a game that already spends
# twelve on its boot sequence, and trips antivirus scanners besides.
#
# The data below is laid out the way the game looks for it.  Three modules find
# their files relative to their own __file__, which under PyInstaller means the
# unpacked folder: assets/ beside phantom_chase/ (audio.py), hunter_policy.json
# inside it (hunter.py), and results/phase05/ beside the main script
# (phantoms_assasin.py, for Adaptive mode).

import os
import sys

sys.path.insert(0, SPECPATH)
from build_rules import MANIFEST, ships

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
ADAPTIVE = os.environ.get('PHANTOM_BUILD_ADAPTIVE', '1') != '0'

datas = [
    (os.path.join(ROOT, 'assets', 'audio'), 'assets/audio'),
    (os.path.join(ROOT, 'assets', 'fonts'), 'assets/fonts'),
    (os.path.join(ROOT, 'assets', 'icon.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'logo.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'icon.ico'), 'assets'),
    (os.path.join(ROOT, 'phantom_chase', 'hunter_policy.json'), 'phantom_chase'),
]
hiddenimports = []
excludes = ['tkinter', 'matplotlib', 'torch', 'pytest', 'IPython', 'PIL']

if ADAPTIVE:
    # The flow band and the fitted skill model, and the library that unpickles it.
    datas += [(os.path.join(ROOT, 'results', 'phase05'), 'results/phase05')]
    hiddenimports += ['sklearn.ensemble', 'sklearn.linear_model',
                      'sklearn.ensemble._hist_gradient_boosting',
                      'sklearn.utils._typedefs', 'sklearn.utils._heap',
                      'sklearn.tree._partitioner']
else:
    excludes += ['sklearn', 'scipy', 'joblib']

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
a.datas = [entry for entry in a.datas if ships(entry[0])]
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
