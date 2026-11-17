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
    shell._shop_spent = shell._shop_stamp = None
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


# ---- 29: the rows: an icon, the level as pips, and a stamp on a purchase ------------------------

def test_every_row_the_shop_sells_has_its_icon(g):
    from phantom_chase import icons
    for tab, _ in game.SHOP_TABS:
        g._open_shop_tab(tab)
        for row in g._shop_rows():
            assert row.get("icon") in icons.NAMES, row["key"]


def test_a_line_s_row_carries_its_level_and_its_name_alone_for_the_pips(g):
    levels = next(lv for k, _n, _c, lv in game.SHOP_ITEMS if k == "dash")
    row = _row(g, "dash")
    assert row["name"] == "Phase Dash" and row["levels"] == len(levels)
    assert row["level"] == g._owned_level("dash")
    g.total_coins = 10_000
    _buy(g, "dash")
    assert _row(g, "dash")["level"] == row["level"] + 1


def test_a_purchase_slams_its_stamp_onto_the_row_and_it_goes(g):
    g.total_coins = 10_000
    _buy(g, "shoot", at_ms=5_000)
    key, word, age = g.shop_stamp(5.1)
    assert key == "shoot" and word == "UPGRADED" and age == pytest.approx(0.1)
    assert g.shop_stamp(5.0 + game.Game.SHOP_STAMP_S + 0.01) is None


def test_a_one_run_item_is_stamped_bought_not_upgraded(g):
    g.total_coins = 10_000
    g._open_shop_tab("upgrades")
    _buy(g, "spare_pip", at_ms=1_000)
    assert g.shop_stamp(1.2)[1] == "BOUGHT"


def test_nothing_is_stamped_when_nothing_is_bought(g):
    g.total_coins = 0
    g._shop_stamp = None
    assert not g._buy(_row(g, "shoot"))
    assert g.shop_stamp(0.1) is None


def test_the_stamp_never_leaves_its_own_row_while_it_slams_in(g):
    """It used to drop in at 2.2x and cover the rows above and below for its first 0.12 s.  Drawn
    with and without the stamp, nothing outside the row bought may differ before its splinters fly."""
    g.total_coins = 10_000
    for key in ("shoot", "dash"):
        index = [row["key"] for row in g._shop_rows()].index(key)
        _buy(g, key, at_ms=5_000)
        g._shop_spent, g._shop_selected = None, index
        stamp, r = g._shop_stamp, g._shop_row_rect(index)
        for ms in range(0, int(game.Game.SHOP_STAMP_SLAM_S * 1000), 15):
            g.clock[0] = 5_000 + ms
            frames = []
            for with_stamp in (True, False):
                g._shop_stamp = stamp if with_stamp else None
                g.draw()
                frame = game.screen.copy()
                frame.fill((0, 0, 0), r)
                frames.append(pg.image.tobytes(frame, "RGB"))
            g._shop_stamp = stamp
            assert frames[0] == frames[1], (key, ms)
