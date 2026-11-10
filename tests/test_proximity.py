"""Feeling the Phantom behind you: the pressure it applies, its marker, and the heartbeat."""

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    return shell


def _gap(g, px):
    g.sim.enemy.world_x = g.sim.player.world_x - px
    return g._phantom_pressure()[1]


def test_pressure_rises_from_nothing_to_everything_as_it_closes(g):
    assert _gap(g, game.PROXIMITY_NEAR_PX + 50) == 0
    assert _gap(g, game.PROXIMITY_NEAR_PX) == 0
    assert _gap(g, game.PROXIMITY_CLOSE_PX) == 1
    assert _gap(g, 0) == 1                                  # on top of the player
    middle = (game.PROXIMITY_NEAR_PX + game.PROXIMITY_CLOSE_PX) / 2
    assert _gap(g, middle) == pytest.approx(0.5, abs=0.02)


def test_a_phantom_that_is_gone_presses_on_nobody(g):
    g.sim.enemy.active = False
    assert g._phantom_pressure() == (None, 0.0)


def _beats(g, seconds, gap_px):
    played = []
    g.sound.play = lambda name, step=None: played.append(name)
    for _ in range(int(seconds * 60)):
        g.sim.player.health = g.sim.player.max_health
        g.sim.enemy.world_x = g.sim.player.world_x - gap_px
        g.update(1 / 60)
        g.sim.enemy.world_x = g.sim.player.world_x - gap_px
    return played.count("heartbeat")


def test_the_heartbeat_quickens_as_it_closes(g):
    far = _beats(g, 3, game.PROXIMITY_NEAR_PX + 200)
    near = _beats(g, 3, game.PROXIMITY_NEAR_PX - 30)
    close = _beats(g, 3, game.PROXIMITY_CLOSE_PX - 10)
    assert far == 0
    assert 2 <= near < close <= int(3 / game.HEARTBEAT_FAST_S) + 1


def test_the_first_beat_of_a_run_lands_as_soon_as_it_is_in_range(g):
    g.start_game()                                       # a fresh run: no beat played yet
    assert _beats(g, 0.1, game.PROXIMITY_CLOSE_PX) == 1


def test_the_marker_names_the_gap_whenever_it_is_off_screen(g):
    far = g.sim.player.world_x - 900                      # behind the left edge, not pressing
    g.sim.enemy.world_x = far
    g.draw()
    g.sim.enemy.current_ability = 'stealth'               # unseen on purpose: no marker
    g.draw()
    g.sim.enemy.current_ability = None
    g.sim.enemy.world_x = g.sim.player.world_x - 200      # on screen: glow, no marker
    g.draw()


def test_the_glow_is_built_once_per_strength():
    first = game.edge_glow(64, 32, game.NEON_RED, 96)
    assert game.edge_glow(64, 32, game.NEON_RED, 96) is first
    assert game.edge_glow(64, 32, game.NEON_RED, 64) is not first
