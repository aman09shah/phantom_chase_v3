"""The browser build: what pygbag needs from main.py, and what a browser tab cannot do."""

import ast
import importlib.util
from pathlib import Path

from phantom.headless import game

ROOT = Path(__file__).resolve().parents[1]


def _build_web():
    spec = importlib.util.spec_from_file_location("build_web", ROOT / "tools" / "build_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_main_py_imports_pygame_itself():
    # pygbag installs only what main.py imports.  With pygame named only inside
    # phantoms_assasin it arrived without init() and the page stayed grey.
    tree = ast.parse(_build_web().MAIN)
    imported = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
    assert "pygame" in imported
    assert imported.index("pygame") < imported.index("phantoms_assasin")


def _shown_main_menu(monkeypatch, tmp_path, web):
    monkeypatch.setattr(game, "WEB", web)
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return [name for name, btn in game.Game().menu.buttons.items() if not btn["hidden"]]


def test_the_desktop_main_menu_offers_exit(monkeypatch, tmp_path):
    assert _shown_main_menu(monkeypatch, tmp_path, web=False)[-1] == "exit"


def test_a_browser_tab_gets_no_exit_button(monkeypatch, tmp_path):
    assert _shown_main_menu(monkeypatch, tmp_path, web=True) == ["play", "daily", "shop", "stats", "guide", "settings"]


# Every module the shipped game imports, anywhere in it, as checked running in the
# browser build.  pygbag decides for itself which names are packages to install:
# it took `statistics` for a PyPI package and the page stalled installing it.
# Before adding an import here, build with tools/build_web.py --serve and watch
# the page reach the boot screen.
BROWSER_CHECKED_IMPORTS = {
    'argparse', 'array', 'asyncio', 'base64', 'collections', 'dataclasses', 'datetime', 'functools',
    'itertools', 'json', 'math', 'operator', 'os', 'pathlib', 'random', 'sys', 'time', 'typing', 'zlib',
    'ctypes',            # Windows only (window sizing); never reached in a browser
    'pygame', 'phantom_chase',
    'numpy', 'phantom',      # desktop-only paths, imported inside functions the browser never calls
}


def test_the_game_imports_only_what_the_browser_build_was_checked_with():
    shipped = [ROOT / "phantoms_assasin.py", *sorted((ROOT / "phantom_chase").glob("*.py"))]
    names = set()
    for path in shipped:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names.add(node.module.split(".")[0])
    assert names <= BROWSER_CHECKED_IMPORTS, sorted(names - BROWSER_CHECKED_IMPORTS)
