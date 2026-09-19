"""Missions and the account level: three goals at a time, paid when done, harder next time."""

import json
import random
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import missions as M


def test_a_new_player_starts_with_three_first_run_goals():
    state = M.fresh()
    assert [m["key"] for m in state["active"]] == list(M.FIRST)
    assert state["level"] == 1 and state["xp"] == 0


def test_a_broken_save_is_cleaned():
    state = M.clean({"level": 0, "xp": -5, "active": [{"key": "fly"}, {"key": "coins", "progress": 3},
                                                      {"key": "coins"}], "tiers": {"nope": 2}})
    assert state["level"] == 1 and state["xp"] == 0 and state["tiers"] == {}
    keys = [m["key"] for m in state["active"]]
    assert len(keys) == 3 == len(set(keys)) and keys[0] == "coins"


def test_finishing_one_pays_and_the_next_of_its_kind_asks_for_more():
    state = M.fresh()
    first = M.target(state, "coins")
    done, _ = M.check(state, {"coins": first})
    assert done == [(f"Collect {first} coins in one run", M.xp_for(0), M.coins_for(0))]
    assert state["xp"] == M.xp_for(0) and state["tiers"]["coins"] == 1
    assert M.target(state, "coins") > first
    keys = [m["key"] for m in state["active"]]
    assert len(keys) == 3 == len(set(keys)) and "coins" not in keys


def test_not_enough_is_not_done():
    state = M.fresh()
    assert M.check(state, {"coins": M.target(state, "coins") - 1}) == ([], [])


def test_xp_climbs_the_account_level():
    state = M.fresh()
    state["xp"] = M.xp_to_next(1) - 10
    _, levels = M.check(state, {"distance": 10_000})
    assert levels == [(2, M.level_reward(2))] and state["level"] == 2


def test_running_totals_carry_over_from_run_to_run():
    state = M.fresh()
    state["active"] = [{"key": "total", "progress": 0}] + state["active"][:2]
    goal = M.target(state, "total")
    M.bank(state, {"distance": goal - 100})
    assert M.check(state, {"distance": 50}) == ([], [])
    done, _ = M.check(state, {"distance": 100})
    assert done and done[0][0].startswith("Run")


def test_picking_a_mission_never_touches_the_world():
    random.seed(4)
    expected = random.random()
    random.seed(4)
    state = M.fresh()
    for _ in range(10):
        M.check(state, {k: 10 ** 6 for k in ("distance", "coins", "stuns", "combo", "perfect")})
    assert random.random() == expected


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    return shell


def test_a_mission_finished_mid_run_pays_at_once_and_is_saved(g):
    bank = g.total_coins
    goal = M.target(g.missions, "coins")
    for _ in range(16):
        g.player.coins_collected = goal
        g.player.health = g.player.max_health
        g.update(1 / 60)
    assert g.total_coins == bank + M.coins_for(0)
    assert g._mission_news and "MISSION COMPLETE" in g._mission_news[0][0]
    g.draw()
    g._game_over()
    saved = json.loads(Path(game.SAVE_FILE).read_text())["missions"]
    assert saved["tiers"]["coins"] == 1 and saved["xp"] == M.xp_for(0)
    assert game.Game().missions["tiers"]["coins"] == 1


def test_getting_past_an_ambush_uncaught_counts(g):
    g.sim.game_time = 30
    g.update(1 / 60)
    g.sim._ambush()
    g._ambush_watch = (g.enemy.contact_count, g.game_time)
    g.enemy.world_x = g.player.world_x - 200            # it is behind now: passed
    g.player.invincible = 99
    g.update(1 / 60)
    assert g.run_stats["ambush_clean"] == 1


def test_the_panels_draw(g):
    g.open_modes()
    g.draw()
    g.start_game()
    g._run_completed = ["a", "b", "c", "d"]
    g._game_over()
    g.draw()


def test_one_is_singular():
    state = M.fresh()
    assert M.text(state, "perfect") == "Land 1 perfect dash in one run"
    assert M.text(state, "daily") == "Finish 1 Daily Run"
    state["tiers"]["perfect"] = 1
    assert M.text(state, "perfect") == "Land 2 perfect dashes in one run"
