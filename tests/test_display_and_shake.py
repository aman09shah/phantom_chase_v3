"""Aman, 15 November: "make game full screen by default. no minimize option. remove screen shake."

The game is fullscreen, always: there is no windowed mode to fall back into, so no FULLSCREEN
row in Settings and no F11.  And nothing shakes the camera: not a hit, a smash, a launch pad or
a Reversal.
"""

import json

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    return shell


# ---- fullscreen, always ---------------------------------------------------------------------

def test_settings_has_no_fullscreen_or_windowed_choice(g):
    assert 'fullscreen' not in g.settings_menu.buttons
    assert 'fullscreen' not in game.SETTING_LABELS and 'fullscreen' not in game.SETTING_HELP
    assert 'fullscreen' not in game.DEFAULT_SETTINGS


def test_f11_does_not_leave_fullscreen(g, monkeypatch):
    opened = []
    monkeypatch.setattr(game, "set_display_mode", lambda *a, **k: opened.append(a))
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_F11, mod=0, unicode="", scancode=0))
    assert opened == []


def test_an_old_save_that_chose_a_window_still_starts_fullscreen(monkeypatch, tmp_path):
    save = tmp_path / "save.json"
    save.write_text(json.dumps({'settings': {'fullscreen': False}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.choose_render_scale() == game.choose_render_scale(fullscreen=True)
    shell = game.Game()
    assert 'fullscreen' not in shell.settings
    shell._apply_settings()                                  # and nothing re-opens a window


def test_the_quality_help_speaks_of_the_screen_not_a_window(g):
    assert "the screen." in g._quality_help_lines()[0]


# ---- no screen shake ----------------------------------------------------------------------------

def test_the_camera_has_no_shake_to_give():
    cam = game.Camera()
    assert not hasattr(cam, 'add_shake') and not hasattr(cam, 'shake')
    cam.x = 300.0
    assert cam.get_x() == 300.0


def test_a_hit_does_not_move_the_picture():
    sim = make_sim()
    sim.reset()
    p, e = sim.player, sim.enemy
    p.invincible, p.shield_timer = 0, 0
    ball = game.Fireball(p.world_x, p.y - p.height // 2, 1, False)
    ball.vx = 0.0
    e.fireballs.append(ball)
    health = p.health
    for _ in range(10):
        sim.step(1 / 60, Keys(set()))
        assert sim.camera.get_x() == sim.camera.x
    assert p.health < health                                 # it was hit


def test_settings_has_no_screen_shake_row(g):
    assert 'screen_shake' not in g.settings_menu.buttons and 'screen_shake' not in game.DEFAULT_SETTINGS


def test_the_intro_s_chase_does_not_shake_either(monkeypatch, tmp_path):
    """The intro jolted its whole frame through the chase, and 18 px a frame once the claws tore it."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    intro = game.Game().boot_screen
    placed, real = [], game.gfx.blit
    def blit(dest, src, pos=(0, 0), *a, **k):
        if src is not None and src.get_size() == (game.WIDTH, game.HEIGHT) and dest is game.screen:
            placed.append(tuple(pos))
        return real(dest, src, pos, *a, **k)
    monkeypatch.setattr(game.gfx, 'blit', blit)
    for t in (5.2, 6.0, 7.9, 8.2, 8.5, 8.6):
        intro._draw_chase(game.screen, t)
    assert placed and all(pos == (0, 0) for pos in placed), placed
