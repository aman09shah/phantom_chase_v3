"""The PyInstaller build (packaging/PhantomChase.spec): what goes into the executable's manifest and
what is left out of the folder beside it.

The Windows App Certification Kit warned that the executable declared no DPI awareness.  The game
was aware all along -- SDL sets it when the display opens -- but only once Python and pygame had
started, so the kit, which reads the manifest, could not see it.  It also listed scikit-learn's
bundled datasets and their tests, which the game never opens.
"""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
spec = importlib.util.spec_from_file_location("build_rules", PACKAGING / "build_rules.py")
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)

SETTINGS_2005 = "{http://schemas.microsoft.com/SMI/2005/WindowsSettings}"
SETTINGS_2016 = "{http://schemas.microsoft.com/SMI/2016/WindowsSettings}"


@pytest.fixture(scope="module")
def embedded():
    """The manifest as PyInstaller will embed it: ours, put through its own rewriting."""
    winmanifest = pytest.importorskip("PyInstaller.utils.win32.winmanifest")
    return ET.fromstring(winmanifest.create_application_manifest(rules.MANIFEST.read_bytes()))


def test_the_spec_embeds_our_manifest():
    text = (PACKAGING / "PhantomChase.spec").read_text(encoding="utf-8")
    assert "manifest=str(MANIFEST)" in text and "from build_rules import" in text


def test_the_exe_is_per_monitor_dpi_aware_from_launch(embedded):
    assert embedded.find(f".//{SETTINGS_2016}dpiAwareness").text == "PerMonitorV2, PerMonitor"
    assert embedded.find(f".//{SETTINGS_2005}dpiAware").text == "true/pm"     # before Windows 10 1607


def test_the_manifest_keeps_everything_pyinstallers_own_had(embedded):
    winmanifest = pytest.importorskip("PyInstaller.utils.win32.winmanifest")
    default = ET.fromstring(winmanifest.create_application_manifest())
    def oses(root):
        return {e.get("Id") for e in root.iter("{urn:schemas-microsoft-com:compatibility.v1}supportedOS")}
    assert oses(embedded) == oses(default)
    assert embedded.find(f".//{SETTINGS_2016}longPathAware").text == "true"
    level = embedded.find(".//{urn:schemas-microsoft-com:asm.v3}requestedExecutionLevel")
    assert level.get("level") == "asInvoker"


@pytest.mark.parametrize("dest", [
    "sklearn/datasets/data/digits.csv.gz",
    "sklearn\\datasets\\descr\\iris.rst",
    "sklearn/datasets/tests/data/openml/id_61/data-v1-dl-61.arff.gz",
])
def test_scikit_learns_datasets_are_left_out(dest):
    assert not rules.ships(dest)


@pytest.mark.parametrize("dest", [
    "assets/audio/game.ogg",
    "results/phase05/skill_model.pkl",
    "phantom_chase/hunter_policy.json",
    "sklearn/utils/_typedefs.pxd",
    "sklearn/ensemble/_hist_gradient_boosting/common.pxd",
])
def test_everything_else_ships(dest):
    assert rules.ships(dest)
