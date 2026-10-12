"""Drawing at the screen's resolution while the code keeps its 1280x720 coordinates."""

import os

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
    render.clear_caches()
    sprites.clear_caches()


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


@pytest.mark.parametrize("window", [(1920, 1080), (1600, 900), (1280, 720)])
def test_a_click_lands_where_it_looks_like_it_does(at_scale, monkeypatch, window):
    """Whatever size the window ended up, a click maps back to the same spot in the game."""
    at_scale(1.5)
    monkeypatch.setattr(game, "_window", pg.Surface(window))
    width, height = window
    event = pg.event.Event(pg.MOUSEBUTTONDOWN, {"pos": (width // 4, height // 2), "button": 1})
    assert game.logical_event(event).pos == (game.WIDTH // 4, game.HEIGHT // 2)
    monkeypatch.setattr(pg.mouse, "get_pos", lambda: (width // 2, height // 2))
    assert game.mouse_pos() == (game.WIDTH // 2, game.HEIGHT // 2)   # the middle stays the middle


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


def test_changing_the_scale_throws_away_art_built_at_the_old_one(at_scale):
    """The bug this guards: a 1280x720 layout drawn in letters half again too big."""
    at_scale(1.0)
    render.text_surface("SCORE", 36, (255, 255, 255))            # into the cache at 1.0
    sprites.runner_frame(game.NEON_CYAN, (18, 18, 30), game.NEON_PINK, "run", 0)
    gfx.set_scale(1.5)                                           # no explicit clearing
    assert pg.Surface.get_size(render.text_surface("SCORE", 36, (255, 255, 255)))[1] > 30
    runner = sprites.runner_frame(game.NEON_CYAN, (18, 18, 30), game.NEON_PINK, "run", 0)
    assert pg.Surface.get_size(runner)[0] == round(sprites.RUNNER_W * 1.5)
    assert render.get_font(36).size("SCORE")[0] == pytest.approx(
        render.real_font(36).size("SCORE")[0] / 1.5, abs=2)


def test_a_frame_bigger_than_the_window_is_fitted_not_cropped(at_scale, monkeypatch):
    """However the display turned out, the whole picture reaches it."""
    at_scale(1.5)
    frame = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(frame, (10, 20, 30))
    gfx.rect(frame, (255, 0, 0), (game.WIDTH - 40, game.HEIGHT - 40, 30, 30))   # far corner
    window = pg.Surface((game.WIDTH, game.HEIGHT))                              # a smaller window
    monkeypatch.setattr(game, "screen", frame)
    monkeypatch.setattr(game, "_window", window)
    monkeypatch.setattr(game, "_sharp", True)
    monkeypatch.setattr(pg.display, "flip", lambda: None)
    game.present()
    red, green, blue = window.get_at((game.WIDTH - 25, game.HEIGHT - 25))[:3]
    assert red > 200 and green < 60 and blue < 60      # the far corner arrived, a little blended


def test_a_frame_smaller_than_the_window_is_stretched_to_fill_it(at_scale, monkeypatch):
    """PERFORMANCE and BALANCED draw fewer pixels than the window has, and fill it anyway."""
    at_scale(1.0)
    frame = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(frame, (10, 20, 30))
    gfx.rect(frame, (255, 0, 0), (game.WIDTH - 40, game.HEIGHT - 40, 40, 40))   # far corner
    window = pg.Surface((1920, 1080))
    monkeypatch.setattr(game, "screen", frame)
    monkeypatch.setattr(game, "_window", window)
    monkeypatch.setattr(pg.display, "flip", lambda: None)
    for sharp in (True, False):
        window.fill((0, 0, 0))
        monkeypatch.setattr(game, "_sharp", sharp)
        game.present()
        assert window.get_at((1910, 1070))[:3] == (255, 0, 0)
        assert window.get_at((10, 10))[:3] == (10, 20, 30)


def test_only_fullscreen_switches_while_the_game_runs(monkeypatch, tmp_path):
    """Re-opening the display mid-game is what broke; the scaling filter waits for a restart."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    calls = []
    monkeypatch.setattr(game, "set_display_mode", lambda *a: calls.append(a))
    shell.toggle_setting('sharp_scaling')
    assert calls == []
    shell.toggle_setting('fullscreen')
    assert calls and calls[-1][0] is True


def test_the_headless_shim_hands_back_a_running_game(monkeypatch, tmp_path):
    """Loading the shim mid-play must not start a second copy of the game.

    The PLAY screen asks whether Adaptive mode can run, which loads the difficulty
    controller, which comes through phantom.headless.  Importing the game again
    from there ran its start-up a second time: SDL pointed at the dummy driver,
    the window re-opened at 1280x720 and the render scale dropped to 1 under art
    already built at 1.5.
    """
    import importlib
    import sys
    import types

    running = types.ModuleType("__main__")
    running.__file__ = str(tmp_path / "phantoms_assasin.py")
    monkeypatch.setitem(sys.modules, "__main__", running)
    monkeypatch.delitem(sys.modules, "phantom.headless", raising=False)
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)

    shim = importlib.import_module("phantom.headless")
    assert shim.game is running                          # the game that is already playing
    assert "SDL_VIDEODRIVER" not in os.environ           # and its display left alone
