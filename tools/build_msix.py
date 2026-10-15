"""Package the built game as an MSIX for the Microsoft Store.

    python tools/build_app.py           # first: dist/PhantomChase/
    python tools/build_msix.py          # dist/PhantomChase-<version>.msix, to upload in Partner Center
    python tools/build_msix.py --sign-test   # also signed with a throwaway certificate, to install locally

The package is the PyInstaller folder as it is, plus a manifest and the tile logos.  The
manifest's identity comes from packaging/msix_identity.json, copied from Partner Center's
Product identity page; it has to match that page letter for letter, or the upload is refused.
The version is the game's own (phantom_chase/__init__.py) with a fourth part of 0, which
the Store keeps for itself.

No certificate is needed for the Store: Microsoft re-signs the package after certification.
--sign-test is only for installing the package on this machine before submitting it.

makeappx, makepri and signtool come from the Windows SDK, or from the MSIX Packaging Tool,
which carries its own copies.
"""

import argparse
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from phantom_chase import SUPPORT_EMAIL, VERSION

IDENTITY = ROOT / "packaging" / "msix_identity.json"
APP_DIR = ROOT / "dist" / "PhantomChase"
STAGE = ROOT / "build" / "msix"
EXE = "PhantomChase.exe"
MIN_WINDOWS = "10.0.17763.0"            # Windows 10 1809, the first to run packaged desktop apps well
TESTED_WINDOWS = "10.0.26100.0"
DESCRIPTION = "An endless runner: outrun the Phantom through a neon city."

# Each logo the manifest names, at its size at 100% scale; drawn at 100, 200 and 400%.
LOGOS = {"Square44x44Logo": (44, 44), "Square150x150Logo": (150, 150),
         "Wide310x150Logo": (310, 150), "StoreLogo": (50, 50)}
SCALES = (100, 200, 400)
TARGET_SIZES = (16, 24, 32, 48, 256)    # the taskbar and Start's list ask for these exactly
TOOL_GUESSES = [r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64"]


def load_identity(path=IDENTITY):
    identity = json.loads(Path(path).read_text(encoding="utf-8"))
    if any("PLACEHOLDER" in str(v) for k, v in identity.items() if not k.startswith("_")):
        raise SystemExit(f"{path} still has placeholders: copy the values from Partner Center's "
                         "Product identity page first")
    return identity


def require_support_email():
    """The crash dialog emails reports to SUPPORT_EMAIL: a Store build without one loses them."""
    if "@" not in (SUPPORT_EMAIL or ""):
        raise SystemExit("set SUPPORT_EMAIL in phantom_chase/__init__.py first: it is where "
                         "players' crash reports are sent")


def store_version():
    parts = [int(p) for p in VERSION.split(".")] + [0, 0, 0]
    return ".".join(str(p) for p in parts[:3]) + ".0"


def manifest(identity):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="uap rescap">
  <Identity Name="{identity['name']}" Publisher="{identity['publisher']}"
            Version="{store_version()}" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>{identity['display_name']}</DisplayName>
    <PublisherDisplayName>{identity['publisher_display_name']}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="{MIN_WINDOWS}" MaxVersionTested="{TESTED_WINDOWS}" />
  </Dependencies>
  <Resources>
    <Resource Language="en-us" />
  </Resources>
  <Applications>
    <Application Id="PhantomChase" Executable="{EXE}" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="{identity['display_name']}" Description="{DESCRIPTION}"
                          BackgroundColor="transparent"
                          Square150x150Logo="Assets\\Square150x150Logo.png"
                          Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""


def _icon_art():
    spec = importlib.util.spec_from_file_location("make_icon", ROOT / "tools" / "make_icon.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.art


def write_logos(stage):
    """Every logo the manifest names, at each scale, from the same art as the window icon."""
    import pygame
    art = _icon_art()
    out = Path(stage) / "Assets"
    out.mkdir(parents=True, exist_ok=True)
    written = []

    def save(surface, name):
        path = out / name
        pygame.image.save(surface, str(path))
        written.append(path)

    for stem, (w, h) in LOGOS.items():
        for scale in SCALES:
            sw, sh = w * scale // 100, h * scale // 100
            canvas = pygame.Surface((sw, sh), pygame.SRCALPHA)
            side = min(sw, sh)
            canvas.blit(art(side), ((sw - side) // 2, (sh - side) // 2))
            save(canvas, f"{stem}.scale-{scale}.png")
    for size in TARGET_SIZES:
        tile = art(size)
        save(tile, f"Square44x44Logo.targetsize-{size}.png")
        save(tile, f"Square44x44Logo.targetsize-{size}_altform-unplated.png")
    return written


def _packaging_tool_sdk():
    """The MSIX Packaging Tool's own SDK folder.  WindowsApps cannot be listed, so ask Windows."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-AppxPackage Microsoft.MSIXPackagingTool).InstallLocation"],
                             capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(out.splitlines()[-1]) / "SDK" if out else None


def find_tool(name):
    on_path = shutil.which(name)
    if on_path:
        return on_path
    for pattern in TOOL_GUESSES:
        for folder in sorted(glob.glob(pattern), reverse=True):
            candidate = Path(folder) / name
            if candidate.exists():
                return str(candidate)
    # The MSIX Packaging Tool's copies can be read but not run where they are installed
    # (WindowsApps), so they are copied out once and run from build/.
    local = ROOT / "build" / "msix-sdk"
    if not (local / name).exists():
        sdk = _packaging_tool_sdk()
        if sdk is not None and (sdk / name).exists():
            shutil.copytree(sdk, local, dirs_exist_ok=True)
    if (local / name).exists():
        return str(local / name)
    raise SystemExit(f"{name} not found: install the Windows SDK or the MSIX Packaging Tool")


def run(cmd):
    print("$", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True)


def build_resources(stage):
    """resources.pri: how Windows picks the right scale of each logo."""
    makepri = find_tool("makepri.exe")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(stage / "Assets", tmp / "Assets")
        shutil.copy(stage / "AppxManifest.xml", tmp / "AppxManifest.xml")
        run([makepri, "createconfig", "/cf", tmp / "priconfig.xml", "/dq", "en-US", "/pv", "10.0.0", "/o"])
        run([makepri, "new", "/pr", tmp, "/cf", tmp / "priconfig.xml", "/mn", tmp / "AppxManifest.xml",
             "/of", tmp / "resources.pri", "/o"])
        shutil.copy(tmp / "resources.pri", stage / "resources.pri")


def sign_for_testing(package, publisher):
    """Sign with a self-made certificate named as the publisher, to install it on this machine."""
    pfx = ROOT / "build" / "msix-test.pfx"
    if not pfx.exists():
        script = (f"$c = New-SelfSignedCertificate -Type Custom -Subject '{publisher}' -KeyUsage DigitalSignature "
                  "-FriendlyName 'Phantom Chase test signing' -CertStoreLocation 'Cert:\\CurrentUser\\My' "
                  "-TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}'); "
                  "$p = ConvertTo-SecureString -String 'phantom' -Force -AsPlainText; "
                  f"Export-PfxCertificate -Cert $c -FilePath '{pfx}' -Password $p | Out-Null; "
                  f"Export-Certificate -Cert $c -FilePath '{pfx.with_suffix('.cer')}' | Out-Null")
        run(["powershell", "-NoProfile", "-Command", script])
    run([find_tool("signtool.exe"), "sign", "/fd", "SHA256", "/f", pfx, "/p", "phantom", package])
    return pfx.with_suffix(".cer")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sign-test", action="store_true", help="sign with a throwaway certificate to install locally")
    args = ap.parse_args(argv)

    identity = load_identity()
    require_support_email()
    if not (APP_DIR / EXE).exists():
        raise SystemExit(f"{APP_DIR / EXE} is not there: run tools/build_app.py first")
    if STAGE.exists():
        shutil.rmtree(STAGE)
    shutil.copytree(APP_DIR, STAGE)
    (STAGE / "AppxManifest.xml").write_text(manifest(identity), encoding="utf-8")
    write_logos(STAGE)
    build_resources(STAGE)

    package = ROOT / "dist" / f"PhantomChase-{store_version()}.msix"
    run([find_tool("makeappx.exe"), "pack", "/d", STAGE, "/p", package, "/h", "SHA256", "/o"])
    if args.sign_test:
        cer = sign_for_testing(package, identity["publisher"])
        print(f"\nsigned for testing; trust {cer} (Local Machine > Trusted People) to install it")
    print(f"\n{package}  ({package.stat().st_size / 2 ** 20:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
