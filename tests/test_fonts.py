"""The game's type: Chakra Petch for titles and text, Saira Semi Condensed for the labels and
small print, and Audiowide for the menus' rows and headings (tests/test_menu_font.py).

Every layout in the game was drawn against pygame's default face, so the bundled faces are
sized to stand their capitals as tall as that face's did at the same size; a size asked for
still means the size the layout was drawn for.
"""

import os
import re

import pygame
import pytest

from phantom_chase import paths, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _font():
    pygame.font.init()


def _cap(font):
    return font.render("HXE", True, (255, 255, 255)).get_bounding_rect().h


def test_text_is_set_in_chakra_petch():
    assert render.real_font(24).name == "Chakra Petch"
    assert render.real_font(24).style_name == "SemiBold"


def test_titles_are_set_in_the_bold_weight():
    assert render.real_font(render.DISPLAY_FROM_PX).style_name == "Bold"
    assert render.real_font(render.DISPLAY_FROM_PX - 1).style_name == "SemiBold"


def test_labels_are_set_in_saira_semibold():
    """Share Tech Mono was thin and spindly at label sizes: Aman called it slop and chose Saira."""
    font = render.LabelFont(17).font
    assert (font.name, font.style_name) == ("Saira SemiCondensed", "SemiBold")


@pytest.mark.parametrize("px", [15, 24, 40, 72])
def test_capitals_stand_as_tall_as_the_face_the_layouts_were_drawn_for(px):
    drawn_for = _cap(pygame.font.Font(None, px))
    assert abs(_cap(render.real_font(px)) - drawn_for) <= 1


def test_label_capitals_stand_a_step_taller_than_the_layouts_were_drawn_for():
    """Aman asked for the labels larger: every label is set LABEL_SCALE up from its size."""
    assert render.LABEL_SCALE > 1
    want = _cap(pygame.font.Font(None, round(40 * render.LABEL_SCALE)))
    assert abs(_cap(render.LabelFont(40).font) - want) <= 1


def test_the_faces_and_their_licences_ship_with_the_game():
    for face in render.FACES.values():
        assert os.path.isfile(paths.resource("assets", "fonts", face))
    fonts = os.path.join(ROOT, "assets", "fonts")
    licences = [f for f in os.listdir(fonts) if f.startswith("OFL")]
    assert len(licences) == 3
    spec = open(os.path.join(ROOT, "packaging", "PhantomChase.spec"), encoding="utf-8").read()
    assert re.search(r"'assets',\s*'fonts'\)", spec)


@pytest.mark.parametrize("px", [15, 24, 40, 72])
def test_capitals_start_where_the_layouts_expect_them(px):
    """Chakra Petch sits its capitals lower in its box than the default face did; every
    layout that centres or stacks text was tuned to the default's, so the extra is trimmed."""
    def cap_top(surf):
        return surf.get_bounding_rect().y
    drawn_for = cap_top(pygame.font.Font(None, px).render("HXE", True, (255, 255, 255)))
    assert abs(cap_top(render.text_surface("HXE", px, (255, 255, 255))) - drawn_for) <= 1
    assert render.CachedFont(px).get_height() == render.text_surface("Hg", px, (255, 255, 255)).get_height()
