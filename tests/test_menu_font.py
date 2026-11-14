"""Menu rows and screen headings are set in Audiowide, the face the title's PHANTOM is set in, as
Aman chose on 14 November: Chakra Petch there "doesn't look good; the title font complements the
game".  Body text (descriptions, help, small print) stays in Chakra Petch, which reads better in
sentences, and so do the HUD's numbers in a run.
"""

import pygame
import pytest

from phantom.headless import game
from phantom_chase import render

pg = game.pygame


def _cap(font):
    return font.render("HXE", True, (255, 255, 255)).get_bounding_rect()


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.input.last_device = "keyboard"
    return shell


@pytest.fixture
def faces(monkeypatch):
    """Every piece of text drawn, with the face it was asked for in."""
    seen, real = [], render.text_surface

    def spy(text, size, color, alpha=None, face=None):
        seen.append((str(text), face))
        return real(text, size, color, alpha, face=face)
    monkeypatch.setattr(render, "text_surface", spy)
    monkeypatch.setattr(game, "text_surface", spy)
    return seen


def test_the_menu_face_is_audiowide():
    assert render.real_font(36, "menu").name == "Audiowide"
    assert render.real_font(36).name == "Chakra Petch"             # body text is left alone


@pytest.mark.parametrize("px", [27, 36, 48, 58])
def test_its_capitals_stand_and_start_where_the_layouts_expect_them(px):
    drawn_for = _cap(pygame.font.Font(None, px))
    assert abs(_cap(render.real_font(px, "menu")).h - drawn_for.h) <= 1
    top = render.text_surface("HXE", px, (255, 255, 255), face="menu").get_bounding_rect().y
    assert abs(top - drawn_for.y) <= 1


def test_the_main_menu_rows_are_set_in_it(g, faces):
    g.draw()
    for row in ("PLAY", "PLAY WITH FRIENDS", "CHALLENGES", "EXIT"):
        assert (row, "menu") in faces, row


def test_an_overlay_s_heading_and_rows_are_set_in_it(g, faces):
    g.open_settings(game.STATE_MENU)
    g.draw()
    assert ("SETTINGS", "menu") in faces
    assert ("HOW TO PLAY", "menu") in faces


def test_a_screen_s_heading_is_set_in_it_and_its_body_text_is_not(g, faces):
    g.open_shop()
    g._shop_selected = 0
    g.draw()
    assert ("SHOP", "menu") in faces
    sentences = [face for text, face in faces if len(text) > 40]       # the item's description
    assert sentences and all(face is None for face in sentences)


def test_the_play_cards_are_titled_in_it(g, faces):
    g.open_modes()
    g.draw()
    for title in ("ROOKIE", "HUNTER", "TUTORIAL", "DAILY RUN"):
        assert (title, "menu") in faces, title


def test_game_over_is_titled_in_it(g, faces):
    g.start_game()
    g.state = game.STATE_GAME_OVER
    g.draw()
    assert ("GAME OVER", "menu") in faces


def test_every_card_title_fits_inside_its_card(g):
    """Audiowide is wider than Chakra Petch: at 52 px CHALLENGE ran out to its card's edges."""
    for choice, card in g._friend_cards().items():
        name = g.FRIENDS_INFO[choice][0]
        assert g.card_title(name, (255, 255, 255), card).get_width() <= card.w - 2 * g.CARD_TITLE_PAD, name
    for choice, card in g._mode_cards().items():
        name = game.MODE_INFO[choice][0]
        assert g.card_title(name, (255, 255, 255), card).get_width() <= card.w - 2 * g.CARD_TITLE_PAD, name


def test_learn_the_phantom_is_titled_in_it(g, faces):
    g.menu.buttons['friends']['callback']()
    g.draw()
    assert ("LEARN THE PHANTOM", "menu") in faces
