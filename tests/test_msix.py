"""The Microsoft Store package: a manifest the Store accepts, and every logo it names, drawn.

Partner Center refuses a package whose identity differs from the reserved one by a letter,
and the Store reserves the version's fourth part.  Neither is something to find out on upload.
"""

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from phantom_chase import VERSION

# The Store package only matters before a Store update: `pytest -m release`.
pytestmark = pytest.mark.release

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_msix", ROOT / "tools" / "build_msix.py")
msix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(msix)

NS = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
      "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
      "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"}


@pytest.fixture(scope="module")
def manifest():
    return ET.fromstring(msix.manifest(msix.load_identity()))


def test_the_identity_is_partner_centers_letter_for_letter(manifest):
    saved = json.loads((ROOT / "packaging" / "msix_identity.json").read_text(encoding="utf-8"))
    identity = manifest.find("m:Identity", NS)
    assert identity.get("Name") == saved["name"] == "AlkuStudios.PhantomChase"
    assert identity.get("Publisher") == saved["publisher"]
    assert manifest.find("m:Properties/m:PublisherDisplayName", NS).text == saved["publisher_display_name"]
    assert manifest.find("m:Properties/m:DisplayName", NS).text == saved["display_name"]


def test_the_version_is_the_games_with_the_stores_fourth_part_left_at_zero(manifest):
    version = manifest.find("m:Identity", NS).get("Version")
    parts = [int(p) for p in version.split(".")]
    assert version == VERSION + ".0" and len(parts) == 4 and parts[3] == 0
    assert parts[0] != 0 and all(0 <= p <= 65535 for p in parts)


def test_it_is_a_desktop_game_that_runs_full_trust(manifest):
    family = manifest.find("m:Dependencies/m:TargetDeviceFamily", NS)
    assert family.get("Name") == "Windows.Desktop" and family.get("MinVersion") == "10.0.17763.0"
    app = manifest.find("m:Applications/m:Application", NS)
    assert app.get("EntryPoint") == "Windows.FullTrustApplication"
    assert app.get("Executable") == "PhantomChase.exe"
    assert "name='PhantomChase'" in (ROOT / "packaging" / "PhantomChase.spec").read_text(encoding="utf-8")
    caps = [c.get("Name") for c in manifest.findall("m:Capabilities/rescap:Capability", NS)]
    assert caps == ["runFullTrust"]


def test_no_age_rating_is_declared_in_the_manifest(manifest):
    """Ratings in the manifest have been grounds for rejection since 2020: Partner Center sets them."""
    assert "Rating" not in ET.tostring(manifest, encoding="unicode")


def test_every_logo_the_manifest_names_is_drawn_at_its_sizes(manifest, tmp_path):
    named = set()
    visual = manifest.find("m:Applications/m:Application/uap:VisualElements", NS)
    named |= {visual.get("Square150x150Logo"), visual.get("Square44x44Logo")}
    named.add(visual.find("uap:DefaultTile", NS).get("Wide310x150Logo"))
    named.add(manifest.find("m:Properties/m:Logo", NS).text)
    written = msix.write_logos(tmp_path)
    import pygame
    for logo in named:
        stem = Path(logo.replace("\\", "/")).stem
        scale100 = tmp_path / "Assets" / f"{stem}.scale-100.png"
        assert scale100.exists(), logo
        w, h = msix.LOGOS[stem]
        assert pygame.image.load(str(scale100)).get_size() == (w, h), logo
        assert pygame.image.load(str(tmp_path / "Assets" / f"{stem}.scale-200.png")).get_size() == (2 * w, 2 * h)
    for size in msix.TARGET_SIZES:
        for name in (f"Square44x44Logo.targetsize-{size}.png", f"Square44x44Logo.targetsize-{size}_altform-unplated.png"):
            assert (tmp_path / "Assets" / name) in written


def test_a_placeholder_identity_is_refused(tmp_path):
    bad = tmp_path / "identity.json"
    bad.write_text(json.dumps({"name": "PLACEHOLDER.PhantomChase", "publisher": "CN=PLACEHOLDER",
                               "publisher_display_name": "PLACEHOLDER", "display_name": "Phantom Chase"}))
    with pytest.raises(SystemExit):
        msix.load_identity(bad)


def test_a_store_build_needs_somewhere_for_crash_reports_to_go(monkeypatch):
    """The crash dialog emails the report to SUPPORT_EMAIL: shipped empty, nobody receives it."""
    monkeypatch.setattr(msix, "SUPPORT_EMAIL", "")
    with pytest.raises(SystemExit):
        msix.require_support_email()
    monkeypatch.setattr(msix, "SUPPORT_EMAIL", "support@example.com")
    msix.require_support_email()


def test_the_exe_the_installer_and_the_store_name_one_publisher():
    identity = json.loads((ROOT / "packaging" / "msix_identity.json").read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("build_app", ROOT / "tools" / "build_app.py")
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    iss = (ROOT / "packaging" / "PhantomChase.iss").read_text(encoding="utf-8")
    assert app.COMPANY == identity["publisher_display_name"] == "Alku Studios"
    assert f'#define MyAppPublisher "{app.COMPANY}"' in iss


def test_crash_reports_go_somewhere():
    from phantom_chase import SUPPORT_EMAIL
    assert SUPPORT_EMAIL == "mclovinmill@gmail.com"
