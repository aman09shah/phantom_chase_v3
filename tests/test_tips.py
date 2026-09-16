"""Tips inside the run: shown at the moment they help, retired for good once done."""

import json
from pathlib import Path

import pytest

from phantom.headless import game

pg = game.pygame
NO_KEYS = game.ActionKeys(())
SPRINT = game.ActionKeys((game.DEFAULT_BINDINGS["sprint"],))


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    shell._tip = None           # the Phantom starts close behind: start each test with no tip up
    return shell


def _tick(g, keys=NO_KEYS, before=None):
    g._update_tips(before or g._tip_snapshot(), keys)
    return g._tip


def _phantom_behind(g, px):
    g.sim.enemy.world_x = g.sim.player.world_x - px


def test_a_wall_ahead_prompts_a_jump_and_jumping_retires_it(g, monkeypatch):
    _phantom_behind(g, 900)
    g.sim.player.on_ground = True
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 200)
    assert _tick(g) == "jump"
    before = g._tip_snapshot()
    g.sim.player.jumps_left -= 1                       # what a jump does
    assert _tick(g, before=before) is None
    assert "jump" in g.tips_done
    g._tip_since -= 5
    assert _tick(g) is None                            # never again


def test_nothing_ahead_and_nothing_behind_shows_nothing(g, monkeypatch):
    _phantom_behind(g, 900)
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    assert _tick(g) is None


def test_the_phantom_close_behind_prompts_a_sprint_until_held(g, monkeypatch):
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    _phantom_behind(g, 150)
    assert _tick(g) == "sprint"
    for _ in range(g.SPRINT_TIP_FRAMES):
        _tick(g, SPRINT)
    assert "sprint" in g.tips_done and g._tip is None


def test_move_tips_wait_for_the_move(g, monkeypatch):
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    g.tips_done.update({"jump", "sprint"})
    _phantom_behind(g, 200)
    assert _tick(g) is None                            # no dash or blaster yet
    g.sim.player.can_dash = True
    assert _tick(g) == "dash"
    before = g._tip_snapshot()
    g.sim.player.dash_timer = game.DASH_DURATION
    _tick(g, before=before)
    assert "dash" in g.tips_done


def test_a_double_jump_retires_both_jump_tips(g):
    p = g.sim.player
    p.can_double_jump, p.on_ground, p.jumps_left = True, False, 1
    before = g._tip_snapshot()
    p.jumps_left = 0
    _tick(g, before=before)
    assert {"jump", "double_jump"} <= g.tips_done


def test_the_tip_draws_above_the_player(g, monkeypatch):
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 100)
    g.sim.player.on_ground = True
    _phantom_behind(g, 900)
    _tick(g)
    g._tip_since -= 1
    g.draw()


def test_the_hazard_probe_runs_on_the_real_world(g):
    assert 0 < g._hazard_ahead_px() <= g.JUMP_TIP_PX


def test_tips_done_are_saved(g):
    g.tips_done.add("jump")
    g._save()
    assert json.loads(Path(game.SAVE_FILE).read_text())["tips_done"] == ["jump"]
    assert "jump" in game.Game().tips_done


def test_a_save_from_before_tips_skips_what_its_player_knows(tmp_path, monkeypatch):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True,
                                "stats": {"runs": 12}, "abilities": {"dash": 2}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().tips_done == {"jump", "sprint", "dash"}


def test_the_key_hint_lists_only_moves_the_player_has(g):
    assert "Dash" not in g._controls_hint_text() and "Shoot" not in g._controls_hint_text()
    g.sim.player.can_dash = True
    assert "Dash" in g._controls_hint_text()
