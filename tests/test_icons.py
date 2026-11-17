"""The shared icon sheet (assets/icons, painted by tools/make_icons.py): one for everything the
shop sells and for the coin, each a PNG the game loads and scales to where it is shown."""

from pathlib import Path

import pygame
import pytest

from phantom.headless import game  # noqa: F401  (sets the display up)
from phantom_chase import icons, tuning

ROOT = Path(__file__).resolve().parents[1]


def test_everything_the_shop_sells_has_an_icon():
    keys = [k for k, *_ in tuning.SHOP_ITEMS] + [k for k, *_ in tuning.CONSUMABLES]
    missing = [k for k in keys if icons.SHOP.get(k) not in icons.NAMES]
    assert not missing, missing


def test_every_district_has_its_own_emblem():
    from phantom_chase import districts
    emblems = [f"district_{d.key}" for d in districts.DISTRICTS]
    assert all(e in icons.NAMES for e in emblems), emblems
    pictures = {(ROOT / "assets" / "icons" / f"{e}.png").read_bytes() for e in emblems}
    assert len(pictures) == len(emblems)


@pytest.mark.parametrize("name", icons.NAMES)
def test_each_icon_is_a_square_png_with_something_on_it(name):
    path = ROOT / "assets" / "icons" / f"{name}.png"
    assert path.exists(), f"run tools/make_icons.py: {path} is missing"
    img = pygame.image.load(str(path))
    assert img.get_size() == (icons.MASTER, icons.MASTER)
    lit = img.get_bounding_rect(min_alpha=40)
    assert lit.w >= icons.MASTER * 0.5 and lit.h >= icons.MASTER * 0.5, (name, lit)


def test_an_icon_is_scaled_to_the_size_it_is_shown_at():
    img = icons.image("coin", 30)
    assert img.get_size() == (30, 30)
    assert img.get_bounding_rect().w > 20


def test_the_built_game_ships_the_icons():
    spec = (ROOT / "packaging" / "PhantomChase.spec").read_text(encoding="utf-8")
    assert "'assets', 'icons'" in spec
