"""The PyInstaller build (packaging/PhantomChase.spec): what goes into the executable's manifest and
what is left out of the folder beside it.

The Windows App Certification Kit warned that the executable declared no DPI awareness.  The game
was aware all along -- SDL sets it when the display opens -- but only once Python and pygame had
started, so the kit, which reads the manifest, could not see it.  It also listed scikit-learn's
bundled datasets and their tests; scikit-learn was there only for Adaptive mode, which is gone, and
now never goes in at all.
"""

import ast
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


@pytest.mark.release
def test_the_spec_embeds_our_manifest():
    text = (PACKAGING / "PhantomChase.spec").read_text(encoding="utf-8")
    assert "manifest=str(MANIFEST)" in text and "from build_rules import" in text


@pytest.mark.release
def test_the_exe_is_per_monitor_dpi_aware_from_launch(embedded):
    assert embedded.find(f".//{SETTINGS_2016}dpiAwareness").text == "PerMonitorV2, PerMonitor"
    assert embedded.find(f".//{SETTINGS_2005}dpiAware").text == "true/pm"     # before Windows 10 1607


@pytest.mark.release
def test_the_manifest_keeps_everything_pyinstallers_own_had(embedded):
    winmanifest = pytest.importorskip("PyInstaller.utils.win32.winmanifest")
    default = ET.fromstring(winmanifest.create_application_manifest())
    def oses(root):
        return {e.get("Id") for e in root.iter("{urn:schemas-microsoft-com:compatibility.v1}supportedOS")}
    assert oses(embedded) == oses(default)
    assert embedded.find(f".//{SETTINGS_2016}longPathAware").text == "true"
    level = embedded.find(".//{urn:schemas-microsoft-com:asm.v3}requestedExecutionLevel")
    assert level.get("level") == "asInvoker"


def _spec():
    text = (PACKAGING / "PhantomChase.spec").read_text(encoding="utf-8")
    return text, ast.parse(text)


def _assignments(tree, name):
    """Every statement anywhere in the spec that sets or extends the list called *name*."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AugAssign):
            targets = [node.target]
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            found.append(node)
    return found


def test_scikit_learn_never_ships():
    """Adaptive mode was the only thing that unpickled a scikit-learn model.  With it gone there
    is no switch to bring the library back in: one unconditional list of excludes names it and
    the two libraries it drags along, and nothing asks for any of its modules."""
    text, tree = _spec()
    assert "PHANTOM_BUILD_ADAPTIVE" not in text
    sets = _assignments(tree, "excludes")
    assert len(sets) == 1 and isinstance(sets[0], ast.Assign) and sets[0] in tree.body
    assert {"sklearn", "scipy", "joblib"} <= set(ast.literal_eval(sets[0].value))
    for node in _assignments(tree, "hiddenimports"):
        assert "sklearn" not in ast.unparse(node.value)


@pytest.mark.release
def test_the_build_carries_no_results_data():
    """results/phase05 held Adaptive's flow band and skill model, and has been deleted; a build
    that still asked for it would stop at PyInstaller's first look for the folder."""
    text, tree = _spec()
    assert "results" not in {c.value for c in ast.walk(tree)
                             if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    assert "phase05" not in text


def test_nothing_asks_for_scikit_learn():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "scikit-learn" not in requirements
    build_app = (ROOT / "tools" / "build_app.py").read_text(encoding="utf-8")
    assert "--no-adaptive" not in build_app and "PHANTOM_BUILD_ADAPTIVE" not in build_app


@pytest.mark.release
def test_the_readme_names_the_version_being_shipped():
    """1.9.0 changed how the game plays, and the README still called 1.8.3 the next update: the
    build reads VERSION (the version resource and the package are written from it), the README
    is typed by hand."""
    from phantom_chase import VERSION
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    header = " ".join(readme.split("\n\n", 2)[1].split())       # the note under the title
    assert f"{VERSION} is the next update" in header
