"""A new player's HUD comes a part at a time (Aman, 25 December): each part the first time it matters."""

import json

import pytest

from phantom.headless import game


@pytest.fixture
def new_game(monkeypatch, tmp_path):
    def make(**save):
        path = tmp_path / "save.json"
        if save:
            path.write_text(json.dumps(save))
        monkeypatch.setattr(game, "SAVE_FILE", str(path))
        shell = game.Game()
        shell.start_game()
        shell.update(1 / 60)
        return shell
    return make


def _parts(g):
    st = g._hud_state()
    return {"dash": st.dash is not None, "breakthrough": st.bt is not None, "ammo": st.ammo is not None,
            "trap": any(s.icon == "trap" for s in st.slots), "coins": st.show_coins, "combo": st.show_combo}


def test_a_new_player_starts_with_none_of_the_parts_and_a_drawn_hud(new_game):
    g = new_game()
    g.hud_seen = set()
    assert not any(_parts(g).values())
    g.draw()
    assert set(g._hud_layout.rects) >= {"left", "strip"} and "coins" not in g._hud_layout.rects


def test_a_player_who_has_played_sees_all_of_it(new_game):
    g = new_game(stats={"runs": 3})
    assert g.hud_seen == set(g.HUD_PARTS) and all(_parts(g).values())


def _wall(g):
    wall = game.Obstacle(g.player.world_x + 200, game.GROUND_Y, "barrier", group=1)
    g.world.obstacles.append(wall)


@pytest.mark.parametrize("part, matters", [
    ("dash", lambda g: setattr(g, "_tip", "dash")),
    ("dash", lambda g: setattr(g.player, "dash_timer", 5)),
    ("ammo", lambda g: setattr(g.player, "shots_fired", 1)),
    ("trap", lambda g: setattr(g, "_tip", "trap")),
    ("breakthrough", _wall),
    ("coins", lambda g: setattr(g.player, "coins", 1)),
    ("combo", lambda g: setattr(g.player, "combo", next(n for n in range(999) if game.combo_multiplier(n) > 1))),
])
def test_a_part_comes_when_it_first_matters_and_stays(new_game, part, matters):
    g = new_game()
    g.hud_seen, g._tip, g.world.obstacles = set(), None, []
    g._reveal_hud()
    assert not _parts(g)[part]
    matters(g)
    g._reveal_hud()
    assert _parts(g)[part]
    g.draw()
    g._save(bank_coins=False)
    g._tip, g.player.dash_timer, g.player.coins, g.player.combo, g.world.obstacles = None, 0, 0, 0, []
    g._reveal_hud()
    assert _parts(g)[part]                              # it does not go again...
    assert part in game.Game().hud_seen                 # ...nor in the next session


def test_the_reversal_s_bar_waits_until_it_is_full(new_game):
    g = new_game()
    g.hud_seen, g.player.can_super = set(), True
    g._reveal_hud()
    assert not g._hud_shows("super")
    g.sim.super_charge = game.SUPER_CHARGE
    g._reveal_hud()
    assert g._hud_shows("super")


def test_finishing_the_tutorial_keeps_the_gauges_it_taught(new_game):
    g = new_game()
    g.start_tutorial()
    g.hud_seen = set()
    g._finish_tutorial()
    g.tutorial = False
    assert all(g._hud_shows(part) for part in ("dash", "breakthrough", "ammo", "trap"))
    assert not g._hud_shows("combo")
