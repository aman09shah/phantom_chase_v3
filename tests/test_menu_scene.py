"""The main menu's street: wet, rained on, and showing the city back in it."""

import pytest

from phantom.headless import game
from phantom_chase import draw as gfx

pg = game.pygame


@pytest.fixture
def menu():
    return game.MenuSystem()


def test_the_street_mirrors_a_light_above_it(menu):
    surf = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(surf, (10, 10, 20))
    street = menu.MENU_STREET
    gfx.rect(surf, (255, 0, 160), (600, street - 30, 40, 12))      # a sign just above the street
    before = surf.get_at((620, street + 14))[:3]
    menu._draw_menu_reflection(surf, 0.0)
    after = surf.get_at((620, street + 14))[:3]
    assert after[0] > before[0] + 40 and after[2] > before[2] + 25   # its pink, on the wet road
    assert surf.get_at((620, street - 24))[:3] == (255, 0, 160)       # and the sign itself untouched


def test_nothing_bright_above_means_nothing_in_the_street(menu):
    surf = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(surf, (0, 0, 0))
    menu._draw_menu_reflection(surf, 0.0)
    assert surf.get_at((640, menu.MENU_STREET + 20))[:3] == (0, 0, 0)


def test_the_selection_glides_to_the_row_rather_than_jumping(menu):
    menu.add_button('a', 'A', pg.Rect(84, 262, 430, 46), lambda: None)
    menu.add_button('b', 'B', pg.Rect(84, 372, 430, 46), lambda: None)
    menu.select('a')
    menu._ease_selector(10.0)
    assert menu._selector_y == pytest.approx(262)
    menu.select('b')
    menu._ease_selector(10.0 + 1 / 60)
    assert 262 < menu._selector_y < 372 - 20                        # on its way
    menu._ease_selector(10.0 + 0.5)
    assert menu._selector_y == pytest.approx(372, abs=1)


def test_the_city_leans_with_the_mouse_only_when_it_is_over_the_window(menu, monkeypatch):
    monkeypatch.setattr(pg.mouse, "get_focused", lambda: False)
    assert menu._mouse_lean(5.0) == 0.0
    monkeypatch.setattr(pg.mouse, "get_focused", lambda: True)
    monkeypatch.setattr(game, "mouse_pos", lambda pos=None: (game.WIDTH, game.HEIGHT // 2))
    for i in range(120):
        lean = menu._mouse_lean(6.0 + i / 60)
    assert lean == pytest.approx(menu.MENU_LEAN_PX, rel=0.05)
