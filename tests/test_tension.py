"""The music's tension layer rises as the Phantom closes in, and ebbs after an escape."""

import pytest

from phantom.headless import game


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.sim.game_time = 20.0
    return shell


def _hold_gap(g, px, frames):
    for _ in range(frames):
        g.player.invincible, g.player.health = 99, g.player.max_health
        g.enemy.world_x = g.player.world_x - px
        g.update(1 / 60)
    return g.sound.tension


def test_it_rises_as_the_phantom_closes_and_ebbs_slower_after(g, monkeypatch):
    monkeypatch.setattr(game, 'PHANTOM_LEASH_PX', 10 ** 6)   # held 2000 px back, where its leash would not leave it
    assert _hold_gap(g, 2000, 30) == 0.0
    assert _hold_gap(g, 60, 60) == pytest.approx(1.0)
    after = _hold_gap(g, 2000, 20)
    assert 0.5 < after < 1.0                                   # still lingering
    assert _hold_gap(g, 2000, 120) == 0.0


def test_it_stops_when_the_run_ends(g):
    _hold_gap(g, 60, 60)
    g.player.health = 0
    g.update(1 / 60)
    assert g.sound.tension == 0.0


def test_the_layer_divides_the_chase_exactly_so_the_two_stay_in_step():
    # A quarter of the chase since it became a 32-bar arrangement: four of its loops to one
    # of the chase's, sample for sample, without holding a chase's length of it in memory
    from phantom_chase import audio
    pg = game.pygame
    tracks = {name: len(pg.sndarray.array(pg.mixer.Sound(str(game.AUDIO_DIR) + f"/music/{name}.ogg")))
              for name in ("game", "tension")}
    assert tracks["game"] == tracks["tension"] * (audio.CHASE_BARS // audio.TENSION_BARS)
