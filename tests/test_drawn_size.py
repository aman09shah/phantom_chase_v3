"""The droid and the Phantom are drawn larger than the bodies the rules use, and only drawn so."""
import pygame
import pytest

from phantom.headless import game
from phantom_chase import draw as gfx
from phantom_chase.tuning import DROID_DRAWN, PHANTOM_DRAWN

FEET = (300, 400)


def _ink(body, monkeypatch=None, name=None):
    """What *body* puts on an empty surface, its feet at FEET."""
    if name:
        monkeypatch.setattr(game, name, 1.0)
    surf = gfx.surface((600, 600), pygame.SRCALPHA)
    body.world_x, body.y = FEET
    if isinstance(body, game.Player):
        body.on_ground, body.invincible = True, 0
        body.draw(surf, 0, 0.0, blink=False)
    else:
        body.draw(surf, 0, 0.0)
    return surf.get_bounding_rect(min_alpha=200)


@pytest.mark.parametrize('make, name, k', [(lambda: game.Player(), 'DROID_DRAWN', DROID_DRAWN),
                                           (lambda: game.ChaserEnemy(*FEET), 'PHANTOM_DRAWN', PHANTOM_DRAWN)])
def test_a_body_is_drawn_larger_from_its_feet_up(make, name, k, monkeypatch):
    large, plain = _ink(make()), _ink(make(), monkeypatch, name)
    assert large.height == pytest.approx(plain.height * k, abs=4)
    assert large.width == pytest.approx(plain.width * k, abs=4)
    assert abs(large.bottom - plain.bottom) <= 3            # it stands on the street still


def test_the_bodies_the_rules_use_are_their_own_size():
    p, e = game.Player(), game.ChaserEnemy(*FEET)
    assert (p.drawn_h, e.drawn_h) == (round(p.height * DROID_DRAWN), round(e.height * PHANTOM_DRAWN))
    p.world_x, p.y = FEET
    assert p.get_rect().size == (p.width, p.height)


def test_art_kept_for_one_size_is_not_used_at_another():
    made = []

    @gfx.cached(8)
    def art():
        made.append(gfx.growth)
        return len(made)

    surf = gfx.surface((50, 50), pygame.SRCALPHA)
    plain = art()
    with gfx.grown(surf, 1.5, (25, 50)):
        large = art()
        assert art() == large
    assert plain != large and art() == plain and len(made) == 2
