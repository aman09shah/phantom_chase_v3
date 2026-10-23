"""The shop's prices against what a run earns.

Half the shop was bought after two or three good runs: the levels cost 75-480 against Aman's
median run of 667 coins, and every upgrade came to 2,965 (docs/research/2026-10-22-rework-research.md,
sections 1 and 4).  Now the first paid level of each line costs about one run, each level after it
twice the last, and the whole set takes some 40-60 runs.  Every move is owned from the first run at
a starter level, and the shop sells the levels after it.
"""

import json

import pytest

from phantom.headless import game
from phantom_chase import tuning

RUN = tuning.SHOP_REFERENCE_RUN_COINS


def _lines():
    """{key: [price of each paid level, in order]}"""
    return {key: [price for price, _ in levels if price is not None]
            for key, _name, _cat, levels in game.SHOP_ITEMS}


def test_every_move_starts_at_a_level_no_one_pays_for():
    free = {key for key, _n, _c, levels in game.SHOP_ITEMS if levels[0][0] is None}
    assert free == {'shoot', 'dash', 'double_jump', 'trap'} == set(tuning.STARTER_LOADOUT)


def test_the_first_paid_level_of_every_line_costs_about_one_run():
    for key, prices in _lines().items():
        if key == 'score_mult' or not prices:
            continue
        assert prices[0] == tuning.SHOP_FIRST_PRICE, key
    assert 0.8 * RUN <= tuning.SHOP_FIRST_PRICE <= 1.25 * RUN


def test_each_further_level_costs_about_twice_the_last():
    for key, prices in _lines().items():
        for a, b in zip(prices, prices[1:]):
            assert b == a * tuning.SHOP_PRICE_GROWTH, key
    assert 1.8 <= tuning.SHOP_PRICE_GROWTH <= 2.2


def test_the_whole_upgrade_set_takes_forty_to_sixty_runs():
    total = sum(sum(prices) for prices in _lines().values())
    assert 40 <= total / RUN <= 60


def test_a_new_player_can_still_buy_a_first_level_within_a_few_runs():
    """A first run earns about a hundred coins, and the missions a new player's first sets pay
    more than the runs do (tools/sim_careers.py): a first level is a few runs away, not dozens."""
    assert tuning.SHOP_FIRST_PRICE <= 3 * tuning.NEW_PLAYER_RUN_COINS


def test_a_consumable_costs_part_of_a_run_and_less_than_a_level():
    for _key, _name, _desc, price, _slot in game.CONSUMABLES:
        assert RUN / 3 <= price < tuning.SHOP_FIRST_PRICE


def test_skins_are_long_term_goals():
    prices = [price for *_, price in game.SKINS]
    assert min(prices) >= 2 * RUN
    assert sum(prices) >= 40 * RUN
    assert tuning.SCORE_MULT_PRICE >= 10 * RUN


def test_a_save_keeps_every_level_and_every_coin_it_had(tmp_path, monkeypatch):
    """Levels bought at the old prices stay bought: nothing refunded, nothing taken.  The dash
    and blaster gained a starter level 1 since, so theirs read one up (tests/test_new_player.py)."""
    owned = {"shoot": 3, "dash": 3, "double_jump": 1, "armor_level": 4, "revival_potion": 3,
             "magnet_upgrade": 1, "score_mult": 1, "skin": "gold", "owned_skins": ["gold"]}
    now = {**owned, "shoot": 4, "dash": 4, "trap": 1}
    save = tmp_path / "rich.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True, "total_coins": 1234,
                                "abilities": owned}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    g = game.Game()
    assert g.total_coins == 1234
    for key, level in now.items():
        assert g.owned_abilities[key] == level, key
    g._save()
    again = json.loads(save.read_text())
    assert again["total_coins"] == 1234 and again["abilities"]["armor_level"] == 4


def test_the_shop_asks_the_price_in_the_table(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "s.json"))
    g = game.Game()
    g.open_shop()
    for key, _name, _cat, levels in game.SHOP_ITEMS:
        row = next(r for r in g._all_shop_rows() if r["key"] == key)
        if row["state"] == "buy":
            assert row["price"] == levels[int(g.owned_abilities.get(key, 0))][0], key
    for key, _name, _desc, price in game.SKINS:
        assert next(r for r in g._all_shop_rows() if r["key"] == key)["price"] == price


def test_the_readme_describes_the_shop_as_it_prices():
    from pathlib import Path
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    line = next(l for l in readme.splitlines() if l.startswith("- **Shop:**"))
    assert f"{tuning.SHOP_FIRST_PRICE:,} coins" in line and "twice" in line
    assert "100, 200, then 400" not in line, "continues cost revive tokens, never coins"
