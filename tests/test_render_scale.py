"""Drawing at the screen's resolution while the code keeps its 1280x720 coordinates."""

import pytest

from phantom.headless import game
from phantom_chase import draw as gfx
from phantom_chase import render, sprites

pg = game.pygame


@pytest.fixture
def at_scale():
    """Draw at a given scale, with every cache built at that scale and cleared after."""
    def use(value):
        _clear()
        gfx.set_scale(value)
        return value
    yield use
    _clear()
    gfx.set_scale(1.0)


def _clear():
    render._FONTS.clear()
    render._TEXT_CACHE.clear()
    render._SIZED_FONTS.clear()
    render._CACHED_FONTS.clear()
    render._DIM.clear()
    for module in (render, sprites):
        for name in dir(module):
            attr = getattr(module, name)
            if hasattr(attr, 'cache_clear'):
                attr.cache_clear()


def test_a_surface_is_measured_in_the_games_coordinates(at_scale):
    at_scale(1.5)
    surf = gfx.surface((100, 40))
    assert surf.get_size() == (100, 40)          # what the layout code sees
    assert pg.Surface.get_size(surf) == (150, 60)  # what the screen gets
    assert surf.get_rect(center=(50, 50)) == pg.Rect(0, 30, 100, 40)


def test_what_is_drawn_lands_where_it_would_have(at_scale):
    at_scale(2.0)
    surf = gfx.surface((40, 40), pg.SRCALPHA)
    gfx.rect(surf, (255, 0, 0), (10, 10, 10, 10))
    assert surf.get_at((21, 21)) == (255, 0, 0, 255)      # inside, in real pixels
    assert surf.get_at((19, 19)) != (255, 0, 0, 255)      # and not before it starts
    assert gfx.unscale(pg.Surface.get_bounding_rect(surf)) == pg.Rect(10, 10, 10, 10)


def test_a_hairline_never_disappears(at_scale):
    at_scale(1.5)
    assert gfx.thickness(1) >= 1
    assert gfx.thickness(0) == 0                 # 0 still means filled, not a hairline


def test_text_is_drawn_bigger_but_lays_out_the_same(at_scale):
    at_scale(1.0)
    plain = render.text_surface("SCORE 1234", 36, (255, 255, 255))
    small, real_small = plain.get_size(), pg.Surface.get_size(plain)
    at_scale(1.5)
    sharp = render.text_surface("SCORE 1234", 36, (255, 255, 255))
    assert pg.Surface.get_size(sharp)[0] > real_small[0] * 1.3    # more pixels to the letters
    # A bigger font is not exactly a scaled-up one, so the room it takes moves a little
    assert sharp.get_size()[0] == pytest.approx(small[0], rel=0.08)
    assert render.get_font(36).size("SCORE 1234")[0] == pytest.approx(sharp.get_size()[0], abs=2)


def test_sprites_are_built_at_the_scale(at_scale):
    colours = (game.NEON_CYAN, (18, 18, 30), game.NEON_PINK)
    at_scale(1.5)
    runner = sprites.runner_frame(*colours, "run", 0)
    assert runner.get_size() == (sprites.RUNNER_W, sprites.RUNNER_H)
    assert pg.Surface.get_size(runner) == (round(sprites.RUNNER_W * 1.5), round(sprites.RUNNER_H * 1.5))


def test_a_click_lands_where_it_looks_like_it_does(at_scale, monkeypatch):
    at_scale(1.5)
    monkeypatch.setattr(game.gfx, "scale", 1.5, raising=False)
    event = pg.event.Event(pg.MOUSEBUTTONDOWN, {"pos": (300, 150), "button": 1})
    assert game.logical_event(event).pos == (200, 100)
    monkeypatch.setattr(pg.mouse, "get_pos", lambda: (960, 540))
    assert game.mouse_pos() == (640, 360)                # the middle stays the middle


def test_the_whole_game_draws_at_scale(at_scale, monkeypatch, tmp_path):
    """Every screen still draws, with the frame the size of the screen."""
    at_scale(1.5)
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(game, "screen", gfx.surface((game.WIDTH, game.HEIGHT)))
    shell = game.Game()
    shell.start_game()
    for _ in range(30):
        shell.advance(game.Game.STEP)
    for state in (game.STATE_PLAYING, game.STATE_PAUSED, game.STATE_SETTINGS, game.STATE_SHOP):
        shell.state = state
        shell.draw()
    assert pg.Surface.get_size(game.screen) == (1920, 1080)


def test_the_scale_comes_from_the_screen_and_the_setting(monkeypatch):
    monkeypatch.setenv("PHANTOM_RENDER_SCALE", "1.75")
    assert game.choose_render_scale() == 1.75
    monkeypatch.setenv("PHANTOM_RENDER_SCALE", "9")
    assert game.choose_render_scale() == game.MAX_RENDER_SCALE      # capped
    monkeypatch.delenv("PHANTOM_RENDER_SCALE")
    assert game.choose_render_scale() == 1.0                        # headless in tests
