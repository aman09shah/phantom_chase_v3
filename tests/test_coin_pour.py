"""The game-over card pours the run's coins into the bank: coins fly from the run's coin figure into
the bank total, which ticks up as they land.  What it settles on is the bank as saved, and a key
press settles it at once."""

import json

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    clock = [0]
    monkeypatch.setattr(game.pygame.time, "get_ticks", lambda: clock[0])
    shell = game.Game()
    shell.clock = clock
    shell.total_coins = 500
    shell.start_game()
    shell.state = game.STATE_PLAYING
    shell.player.coins = 37
    shell._game_over()
    shell._dying = 0
    return shell


def _shown_at(g, ms):
    g.clock[0] = ms
    g.draw()
    return g.coin_pour()


def test_the_bank_settles_on_the_saved_total(g):
    with open(game.SAVE_FILE) as f:
        saved = json.load(f)["total_coins"]
    assert saved == g.total_coins == 537
    before, after = g._pour[0], g._pour[1]
    assert (before, after) == (500, saved)
    _shown_at(g, 1_000)                                        # the card opens: the pour starts
    seen = [_shown_at(g, 1_000 + ms)["bank"] for ms in range(0, 4_000, 50)]
    assert seen[0] == before and seen[-1] == saved
    assert seen == sorted(seen)                                # ticking up, never back
    assert len(set(seen)) > 3                                  # ...in steps, as the coins land
    assert g.coin_pour()["done"]


def test_a_key_press_settles_the_pour_at_once(g):
    _shown_at(g, 1_000)
    mid = _shown_at(g, 1_000 + int(1000 * (g.GAMEOVER_BUILT_S + g.COIN_POUR_DELAY_S + g.COIN_POUR_S / 2)))
    assert g._pour[0] < mid["bank"] < g._pour[1] and not mid["done"]
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT, mod=0, unicode="", scancode=0))
    now = g.coin_pour()
    assert now["bank"] == g.total_coins and now["done"]


def test_a_run_with_no_coins_has_nothing_to_pour(g):
    g.start_game()
    g.state = game.STATE_PLAYING
    g.player.coins = 0
    bank = g.total_coins
    g._game_over()
    g._dying = 0
    pour = _shown_at(g, 9_000)
    assert pour["bank"] == bank and pour["done"]
