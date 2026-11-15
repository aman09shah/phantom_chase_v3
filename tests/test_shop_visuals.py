"""The shop said what it means in words: "180 COINS TO SPEND", "600 coins / 420 short", "Lv 1/4".
Aman and a friend who played it asked for pictures in their place.  This is what those pictures do:
the coins count down as they are spent and fly into what was bought."""

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "shop_visuals_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


@pytest.fixture
def g(shell, monkeypatch):
    clock = [0]
    monkeypatch.setattr(game.pygame.time, "get_ticks", lambda: clock[0])
    shell.clock = clock
    shell.total_coins = 0
    shell.owned_abilities.clear()
    shell.reset_game()
    shell.open_shop()
    shell._shop_spent = None
    return shell


def _row(g, key):
    return next(r for r in g._shop_rows() if r["key"] == key)


def _buy(g, key, at_ms=0):
    g.clock[0] = at_ms
    g._shop_selected = [r["key"] for r in g._shop_rows()].index(key)
    assert g._buy(_row(g, key))


# ---- 1: the coins in the heading ------------------------------------------------------------

def test_the_heading_has_the_coin_and_the_number_and_no_words_about_coins(g, monkeypatch):
    captions = []
    monkeypatch.setattr(game.MenuSystem, "draw_heading",
                        lambda self, s, t, c="", scrim=True: captions.append(c))
    for opener in (g.open_shop, g.open_locker):
        opener()
        g.draw()
    assert captions and not any("COIN" in c for c in captions), captions


def test_the_count_runs_down_over_the_purchase_and_stops_at_what_is_left(g):
    g.total_coins = 1000
    price = _row(g, "shoot")["price"]
    _buy(g, "shoot")
    shown = [g.shop_coins_shown(t) for t in (0.0, 0.1, 0.2, 0.3, game.Game.SHOP_COUNT_S, 1.0)]
    assert shown[0] == 1000 and shown[-2] == shown[-1] == 1000 - price
    assert 1000 - price < shown[2] < 1000
    assert shown == sorted(shown, reverse=True)


def test_with_nothing_bought_the_count_is_what_you_have(g):
    g.total_coins = 2400
    assert g.shop_coins_shown(5.0) == 2400


def test_coins_fly_from_the_count_into_the_row_bought_and_are_gone_after(g):
    g.total_coins = 1000
    _buy(g, "dash")
    row = g._shop_row_rect(g._shop_selected)
    early = g.shop_flying_coins(0.05)
    assert early, "nothing left the count"
    assert all(y < row.top for _x, y, _a in early)          # they start up at the heading
    late = g.shop_flying_coins(game.Game.SHOP_FLY_S - 0.01)
    assert late and all(row.inflate(40, 40).collidepoint(x, y) for x, y, _a in late)
    assert g.shop_flying_coins(game.Game.SHOP_FLY_S + 0.3) == []


def test_wearing_a_skin_you_own_spends_nothing_and_flies_nothing(g):
    g.total_coins = 0
    g._shop_spent = None
    g.open_locker()
    g._open_shop_tab("characters")
    row = next(r for r in g._shop_rows() if r["state"] == "equipped")
    g._buy(row)
    assert g.shop_flying_coins(0.1) == []


def test_the_price_bar_is_the_share_of_the_price_you_have(g):
    g.total_coins = 420
    assert g.shop_price_share(600) == pytest.approx(0.7)
    g.total_coins = 9000
    assert g.shop_price_share(600) == 1.0
