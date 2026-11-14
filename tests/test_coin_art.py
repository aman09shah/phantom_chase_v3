"""The coin, as Aman chose it on 14 November: a gold coin that turns as it floats, in place of the
yellow disc with a white ring and a red dot, which read as a target rather than as money."""

import pytest

from phantom.headless import game
from phantom_chase import hud

pg = game.pygame
STREET = (20, 20, 40)           # a dark street to draw on


def _red(surf):
    """Pixels of the old coin's bullseye red."""
    w, h = pg.Surface.get_size(surf)
    return sum(1 for x in range(w) for y in range(h)
               if (lambda c: c.r > 200 and c.g < 110 and c.b < 110 and c.a > 0)(surf.get_at((x, y))))


def _gold(surf):
    w, h = pg.Surface.get_size(surf)
    return sum(1 for x in range(w) for y in range(h)
               if (lambda c: c.r > 200 and 90 < c.g < 230 and c.b < 90 and c.a > 0)(surf.get_at((x, y))))


def _street_coin(x=640, t=0.0):
    surf = pg.Surface((game.WIDTH, 120))
    surf.fill(STREET)
    coin = game.Coin(x, 60)
    coin.draw(surf, 0, t)
    return surf, coin


def _width(surf):
    """How wide the coin itself is: its bright pixels, not its glow."""
    w, h = pg.Surface.get_size(surf)
    xs = [x for x in range(w) for y in range(h) if surf.get_at((x, y)).r > 180]
    return max(xs) - min(xs) + 1 if xs else 0


def test_a_street_coin_is_gold_with_no_red_bullseye():
    surf, _ = _street_coin()
    assert _red(surf) == 0
    assert _gold(surf) > 60


def test_a_street_coin_turns_edge_on_and_back_within_a_second():
    widths = [_width(_street_coin(t=k / 20)[0]) for k in range(21)]
    assert min(widths) * 3 < max(widths), widths           # thin edge-on, full face-on
    assert min(widths) > 0                                   # its rim still shows edge-on
    assert widths[0] == widths[-1]                           # one turn a second


def test_neighbouring_coins_turn_out_of_step():
    """Staggered along a line like their bob, so a row of coins ripples rather than blinks."""
    widths = {_width(_street_coin(x=x, t=0.1)[0]) for x in (600, 640, 680, 720)}
    assert len(widths) > 1


def test_the_coin_s_glow_is_warm_not_olive():
    """The old glow, yellow at a low alpha over the dark street, came out an olive ring."""
    surf, _ = _street_coin()
    w, h = pg.Surface.get_size(surf)
    bright = [(x, y) for x in range(w) for y in range(h) if surf.get_at((x, y)).r > 180]
    cx = (min(x for x, _ in bright) + max(x for x, _ in bright)) // 2
    cy = (min(y for _, y in bright) + max(y for _, y in bright)) // 2
    edge = max(x for x, _ in bright) - cx
    ring = [surf.get_at((cx + edge + dx, cy)) for dx in (2, 3)]
    for c in ring:
        assert c.r - c.g >= 10 and c.r >= STREET[0] + 30, ring


def test_the_hud_coin_is_the_same_gold_coin():
    img = hud.icon('coin', hud.COIN_ICON)
    assert _red(img) == 0 and _gold(img) > 100


@pytest.fixture
def shell(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def test_the_menu_s_coin_icon_is_the_same_gold_coin(shell):
    game.screen.fill(STREET)
    shell._draw_coin_icon(100, 100, 10)
    patch = game.screen.subsurface(pg.Rect(90, 90, 40, 40)).copy()
    assert _red(patch) == 0 and _gold(patch) > 60
