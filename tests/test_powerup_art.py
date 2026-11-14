"""Power-ups, as Aman chose on 14 November: a neon hex capsule with the power-up's own picture on a
dark face (the HUD's shield, bolt and magnet; a plus; a battery).  Shield, speed and magnet were
one diamond in three colours, told apart by colour alone."""

import pytest

from phantom.headless import game
from phantom_chase import hud

pg = game.pygame
KINDS = ('shield', 'speed', 'magnet', 'heal', 'surge')


def _drawn(kind):
    surf = pg.Surface((200, 200), pg.SRCALPHA)
    pu = game.PowerUp(100, 100, kind)
    pu.phase = 0.0
    pu.draw(surf, 0, 0.0)
    return surf, (100, 100 + round(game.math.sin(pu.phase) * 8))


def _lit(c):
    return c.a > 200 and c.r + c.g + c.b > 450


def _bright(surf, centre, half=10):
    cx, cy = centre
    return {(x, y) for x in range(cx - half, cx + half) for y in range(cy - half, cy + half)
            if _lit(surf.get_at((x, y)))}


def test_each_power_up_shows_its_own_picture(monkeypatch):
    asked, real = [], hud.icon
    monkeypatch.setattr(hud, 'icon', lambda kind, size: asked.append(kind) or real(kind, size))
    from phantom_chase import powerup_art
    powerup_art.capsule.cache_clear()
    for kind in KINDS:
        _drawn(kind)
    assert set(asked) >= set(KINDS)


@pytest.mark.parametrize("a, b", [("shield", "speed"), ("shield", "magnet"), ("speed", "magnet")])
def test_shield_speed_and_magnet_are_different_shapes_not_one_shape_in_three_colours(a, b):
    sa, ca = _drawn(a)
    sb, cb = _drawn(b)
    ma, mb = _bright(sa, ca), _bright(sb, cb)
    assert len(ma ^ mb) > 0.3 * max(len(ma), len(mb)), (len(ma), len(mb), len(ma ^ mb))


@pytest.mark.parametrize("kind", KINDS)
def test_each_is_a_hexagon_flat_at_the_sides(kind):
    """Not round, as the coin is, and not the diamond, which came to a point at the sides."""
    surf, (cx, cy) = _drawn(kind)
    def solid(x, y):
        return surf.get_at((x, y)).a > 200
    assert solid(cx - 17, cy) and solid(cx + 17, cy)          # its flat sides
    assert solid(cx - 17, cy - 7) and solid(cx + 17, cy + 7)  # straight up and down a way
    assert not solid(cx - 18, cy - 17) and not solid(cx + 18, cy + 17)   # and no corners to it
