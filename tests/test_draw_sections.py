"""tools/draw_sections.py: the per-section draw timer finds the sections and puts the game back."""

import asyncio
import importlib.util
from pathlib import Path

from phantom.headless import game

ROOT = Path(__file__).resolve().parents[1]


def _tool():
    spec = importlib.util.spec_from_file_location("draw_sections", ROOT / "tools" / "draw_sections.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_it_times_menu_sections_and_gameplay_statements_then_restores_the_methods(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    tool = _tool()
    menu_draw, game_draw = game.MenuSystem._draw_main_menu, game.Game._draw_game
    results = {}
    asyncio.run(tool.run(game, game.Game(), results.__setitem__, menu_frames=3, play_frames=3))

    menu = results["main menu"]["sections_ms"]
    assert any("CITYSCAPE" in label for label in menu)
    assert any("SCANLINE" in label for label in menu)
    assert any("self.background.draw" in label for label in results["gameplay"]["sections_ms"])
    assert results["calibration"]["fullscreen_alpha_blit_ms"] > 0
    assert game.MenuSystem._draw_main_menu is menu_draw
    assert game.Game._draw_game is game_draw


def test_it_stays_ascii_so_the_browser_route_can_copy_it():
    (ROOT / "tools" / "draw_sections.py").read_bytes().decode("ascii")
