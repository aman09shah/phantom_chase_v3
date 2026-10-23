"""Moves are earned by distance: in the simulation, in the save, in the shop, and for old saves."""

import json
from pathlib import Path

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame
EARNED_AT = dict(game.MOVE_UNLOCKS_M)


def _reach(sim, metres):
    """Put the player *metres* in and step once; returns the moves that step unlocked.

    Unlocks are checked before the player moves, against the distance so far.
    """
    sim.player.distance = metres * game.PX_PER_M
    return sim.step(1 / 60, Keys(set()))["unlocked"]


@pytest.fixture
def sim():
    set_seed(3)
    return make_sim().reset()


def test_moves_arrive_in_order_at_their_distances(sim):
    assert not (sim.player.can_double_jump or sim.player.can_dash or sim.player.can_shoot)
    assert _reach(sim, EARNED_AT["double_jump"] - 1) == []
    assert _reach(sim, EARNED_AT["double_jump"]) == ["double_jump"] and sim.player.can_double_jump
    assert _reach(sim, EARNED_AT["dash"]) == ["dash"] and sim.player.can_dash
    assert _reach(sim, EARNED_AT["shoot"]) == ["shoot"] and sim.player.can_shoot
    assert _reach(sim, EARNED_AT["shoot"] + 50) == []            # each is announced once


def test_moves_already_owned_are_not_announced_again():
    set_seed(3)
    sim = make_sim({"double_jump": 1}).reset()
    assert _reach(sim, EARNED_AT["dash"]) == ["dash"]


def test_an_empty_unlock_table_keeps_a_fixed_loadout(sim):
    sim.move_unlocks = ()
    assert _reach(sim, EARNED_AT["shoot"] + 10) == [] and not sim.player.can_shoot


def test_the_first_move_comes_early_in_a_first_run():
    # About 18 s into a first run for every simulated play style (tools/sim_careers.py)
    assert game.MOVE_UNLOCKS_M[0] == ("double_jump", EARNED_AT["double_jump"])
    assert EARNED_AT["double_jump"] < EARNED_AT["dash"] < EARNED_AT["shoot"] <= 600


# ---- the shell --------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    return shell


def test_an_earned_move_is_saved_at_once_and_announced(g):
    g.sim.player.distance = EARNED_AT["double_jump"] * game.PX_PER_M
    g.update(1 / 60)
    assert g.owned_abilities["double_jump"] == 1
    assert json.loads(Path(game.SAVE_FILE).read_text())["abilities"]["double_jump"] == 1
    assert g._new_move[0] == "double_jump"
    g.draw()                                             # the banner, over the run
    for _ in range(int(g.NEW_MOVE_S * 60) + 2):
        g.sim.player.health = g.sim.player.max_health
        g.update(1 / 60)
    g.draw()


def test_the_next_run_starts_with_it(g):
    g.sim.player.distance = EARNED_AT["dash"] * game.PX_PER_M
    g.update(1 / 60)
    g.start_game()
    assert g.sim.player.can_dash


def test_the_shop_shows_where_a_move_is_earned_and_sells_its_upgrades(g):
    rows = {r["key"]: r for r in g._shop_rows()}
    assert rows["dash"]["state"] == "locked" and rows["dash"]["price"] is None
    assert str(EARNED_AT["dash"]) in rows["dash"]["desc"]
    g.total_coins = 10_000
    assert not g._buy(rows["dash"])
    g.owned_abilities["dash"] = 1
    g.owned_abilities["double_jump"] = 1
    rows = {r["key"]: r for r in g._shop_rows()}
    assert rows["dash"]["state"] == "buy" and rows["dash"]["label"].endswith("Lv 1/3")
    # the boots' level 1 is earned, and Jet Boots and more fuel are sold after it
    assert rows["double_jump"]["state"] == "buy" and rows["double_jump"]["label"].endswith("Lv 1/3")
    g.open_shop()
    g.draw()


def _old_save(tmp_path, monkeypatch, **data):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, **data}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    return save


def test_an_old_save_gets_back_what_level_one_cost(tmp_path, monkeypatch):
    _old_save(tmp_path, monkeypatch, total_coins=5, abilities={"shoot": 2, "dash": 1})
    shell = game.Game()
    assert shell.total_coins == 5 + 30 + 100
    assert shell.owned_abilities["shoot"] == 2 and shell.owned_abilities["dash"] == 1
    assert game.Game().total_coins == 135                 # once, not on every launch


def test_an_old_save_keeps_the_moves_its_best_run_reached(tmp_path, monkeypatch):
    _old_save(tmp_path, monkeypatch, stats={"best_distance_m": EARNED_AT["dash"] + 1})
    shell = game.Game()
    assert shell.owned_abilities.get("double_jump") == 1 and shell.owned_abilities.get("dash") == 1
    assert not shell.owned_abilities.get("shoot")
    assert shell.total_coins == 0


def test_a_new_save_is_not_migrated(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "new.json"))
    shell = game.Game()
    shell.owned_abilities["shoot"] = 1
    shell._save()
    assert game.Game().total_coins == 0
