"""The screens opened from the main menu -- guide, stats, the mode choice, the shop -- in the
menus' language: the city behind, the heading over the rule in the column, the content on
plates, the keys along the bottom.

The guide, the stats and the mode choice were the last of the old look: a centred cyan
title with a purple shadow over a flat grid, boxed cards and outlined panels.
"""

import pytest

from phantom.headless import game
from phantom_chase import stats_view

pg = game.pygame
MenuSystem = game.MenuSystem


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.input.last_device = "keyboard"
    return shell


def key(k):
    return pg.event.Event(pg.KEYDOWN, key=k, mod=0, unicode="", scancode=0)


SCREENS = {"guide": ("open_guide", "HOW TO PLAY"), "stats": ("open_stats", "PROFILE"),
           "modes": ("open_modes", "PLAY"), "shop": ("open_shop", "SHOP")}


@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_each_screen_has_the_city_behind_it_and_the_heading_in_the_column(g, monkeypatch, screen):
    opener, title = SCREENS[screen]
    headings, cities, grids = [], [], []
    monkeypatch.setattr(MenuSystem, "draw_heading", lambda self, s, t, c="", scrim=True: headings.append(t))
    monkeypatch.setattr(MenuSystem, "draw_city", lambda self, s, t=None, **k: cities.append(True))
    real_fill = game.screen.fill
    monkeypatch.setattr(game.screen, "fill", lambda colour, *a, **k: (
        grids.append(True) if tuple(colour)[:3] == tuple(game.MENU_BG)[:3] else None) or real_fill(colour, *a, **k))
    getattr(g, opener)()
    g.draw()
    assert headings == [title], screen
    assert bool(cities) == (screen != "shop"), screen     # the shop is solid: no city
    assert not grids, f"{screen} still paints the old flat backdrop"


# ---- the guide --------------------------------------------------------------------------

def test_the_guide_lists_its_sections_down_the_column(g):
    g.open_guide()
    g.draw()
    rows = g._guide_index_rows()
    assert len(rows) == len(g._get_guide_sections())
    for r in rows:
        assert r.x == MenuSystem.MENU_LEFT and r.right < game.GUIDE_PLATE.x - 12, r
        assert r.top >= MenuSystem.COL_TOP and r.bottom <= game.HEIGHT - 60, r
    for above, below in zip(rows, rows[1:]):
        assert below.top >= above.bottom


def test_every_line_of_the_guide_fits_on_its_plate(g):
    plate = game.GUIDE_PLATE
    for kind, text, colour, indent in g._guide_layout():
        if kind == "line":
            width = game.get_font(game.GUIDE_LINE_PX).size(text)[0]
            assert indent + width <= plate.w - game.GUIDE_PAD, text
    assert plate.right <= game.WIDTH - MenuSystem.MENU_LEFT
    assert plate.top >= MenuSystem.COL_RULE_Y + 30 and plate.bottom <= game.HEIGHT - 56


def test_clicking_a_section_takes_the_page_to_it_and_lights_it(g):
    g.open_guide()
    g.draw()
    assert g._guide_current() == 0
    target = 4
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._guide_index_rows()[target].center))
    assert g._guide_current() == target
    assert g._guide_scroll == min(g._guide_offsets()[target], g._guide_max_scroll())
    g.draw()


def test_left_and_right_step_through_the_sections(g):
    g.open_guide()
    g.draw()
    g.handle_event(key(pg.K_RIGHT))
    g.handle_event(key(pg.K_RIGHT))
    assert g._guide_current() == 2
    g.handle_event(key(pg.K_LEFT))
    assert g._guide_current() == 1
    g.handle_event(key(pg.K_DOWN))                  # and UP / DOWN still scroll
    assert g._guide_scroll == g._guide_offsets()[1] + 40


def test_the_last_section_can_be_reached(g):
    g.open_guide()
    g.draw()
    last = len(g._get_guide_sections()) - 1
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._guide_index_rows()[last].center))
    assert g._guide_current() == last
    g._guide_scroll = g._guide_max_scroll()
    assert g._guide_current() == last


# ---- the stats ----------------------------------------------------------------------------

def test_the_stats_sit_in_the_menus_margins_under_the_heading():
    rects = (stats_view.TILES_RECT, stats_view.CHART_RECT, stats_view.ENDINGS_RECT, stats_view.STRIP_RECT)
    for r in rects:
        assert r.left >= MenuSystem.MENU_LEFT and r.right <= game.WIDTH - MenuSystem.MENU_LEFT, r
    assert stats_view.TILES_RECT.top >= MenuSystem.COL_RULE_Y + 36
    assert stats_view.CHART_RECT.right < stats_view.ENDINGS_RECT.left


def test_the_stats_caption_counts_runs_and_rank(g):
    g.stats["runs"] = 1234
    assert g.stats_caption() == f"NO NAME SET   1,234 RUNS   RANK {g.missions['rank']}"


# ---- the mode choice ------------------------------------------------------------------

def test_the_mode_cards_fill_the_menus_margins_under_the_heading(g):
    cards = list(g._mode_cards().values())
    assert cards[0].left == MenuSystem.MENU_LEFT and cards[-1].right <= game.WIDTH - MenuSystem.MENU_LEFT
    assert all(c.top >= MenuSystem.COL_RULE_Y + 36 for c in cards)
    assert g._daily_tile().top > cards[-1].bottom
    assert g._daily_tile().bottom <= game.HEIGHT - 56
    for mode, card in g._mode_cards().items():          # every line of a description beside its scene
        words = g.card_words_rect(card)
        assert words.left >= g.card_scene_rect(card).right and words.right <= card.right
        for line in game.MODE_INFO[mode][3]:
            assert game.get_font(g.CARD_TEXT_PX).size(line)[0] <= words.w, line


def test_the_two_mode_cards_take_the_width_the_three_did(g):
    """Adaptive's card went in 1.9.0; Rookie and Hunter spread across the room it left."""
    rookie, hunter = g._mode_cards()["rookie"], g._mode_cards()["hunter"]
    assert list(g._mode_cards()) == list(game.MODES)
    assert rookie.left == MenuSystem.MENU_LEFT and rookie.size == hunter.size
    assert game.WIDTH - MenuSystem.MENU_LEFT - 1 <= hunter.right <= game.WIDTH - MenuSystem.MENU_LEFT


def test_every_mission_fits_the_missions_plate_on_challenges(g):
    """(On PLAY, beside the tutorial, the longest goal with its runs-left note and count once ran past
    its block's edge.  The missions are on CHALLENGES now.)"""
    from phantom_chase import missions
    width = g._challenge_plates()['missions'].w - 44       # as _draw_challenges hands it to the panel
    size = lambda text, px: game.text_surface(text, px, (255, 255, 255)).get_width()
    for rank in range(12):
        state = {"rank": rank, "set": []}
        for key in missions.POOL:
            n = missions.target(state, key, {})
            row = (size(missions.text(state, key, {}), 24) + 14 + size("2 runs left", 20) + 14
                   + size(f"{n:,} / {n:,}", 24))
            assert row <= width, (rank, key, row, width)
    head = size("RANK 0", 26) + 16 + size("finish all three to rank up: every rank adds 10% to your score", 22)
    assert head <= width - 90 - 8                            # clear of the three pips


# ---- settings ---------------------------------------------------------------------------

def test_every_settings_row_explains_itself(g):
    g.open_settings(game.STATE_MENU)
    for key in g.settings_menu.buttons:
        g.settings_menu.select(key)
        g.draw()
        if key != "back":
            assert g._setting_help_lines(key) != [""], key
    assert "adaptive_difficulty" not in g.settings_menu.buttons


def test_the_settings_menu_still_fits_the_screen(g):
    buttons = g.settings_menu.buttons.values()
    assert max(b["rect"].bottom for b in buttons) <= game.HEIGHT - 40
    assert max(b["rect"].right for b in buttons) + 32 < game.WIDTH - 300   # room for the help panel


def test_the_shop_caption_has_no_coin_floating_after_it(g, monkeypatch):
    drawn = []
    monkeypatch.setattr(g, "_draw_coin_icon", lambda x, y, r: drawn.append((x, y)))
    g.open_shop()
    g.draw()
    assert all(y > game.SHOP_TAB_Y for _, y in drawn)


@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_the_chase_runs_only_where_no_plate_covers_it(g, monkeypatch, screen):
    """The guide's page and the stats' totals reach down to the street, where the menu's chase
    runs; laid over it, the Phantom showed through the plates as a smudge."""
    ran = []
    monkeypatch.setattr(MenuSystem, "_draw_menu_chase", lambda self, *a: ran.append(True))
    opener, _ = SCREENS[screen]
    getattr(g, opener)()
    g.draw()
    assert not ran, screen


def test_no_menu_is_left_in_the_old_look(g):
    """Every menu but the title screen's own is drawn as the column; the boxed buttons
    over a flat grid, with a centred title, are gone."""
    menus = {name: m for name, m in vars(g).items() if isinstance(m, MenuSystem) and m is not g.menu}
    assert len(menus) >= 8, sorted(menus)
    for name, m in menus.items():
        assert m.column, name
    assert not hasattr(MenuSystem, "_draw_buttons")


PAGES = {**{k: v for k, v in SCREENS.items() if k != "shop"}, "settings": ("open_settings", "SETTINGS")}


@pytest.mark.parametrize("screen", sorted(PAGES))
def test_the_page_is_darkened_evenly_as_the_pause_darkens_the_run(g, monkeypatch, screen):
    """One layer over the whole city, the pause's own -- not a plate under each list, which put
    patches of different sizes over the city."""
    pages, fills = [], []
    real_page, real_alpha = MenuSystem.draw_page, game.alpha_rect
    monkeypatch.setattr(MenuSystem, "draw_page", lambda self, *a, **k: pages.append(True) or real_page(self, *a, **k))
    monkeypatch.setattr(game, "alpha_rect", lambda w, h, colour, *a: (
        fills.append((w, h)) if len(colour) == 4 and colour[3] >= 200 and w * h > 20_000 else None) or real_alpha(w, h, colour, *a))
    opener, _ = PAGES[screen]
    getattr(g, opener)(*([game.STATE_MENU] if screen == "settings" else []))
    g.draw()
    assert pages == [True], screen
    assert not fills, f"{screen}: a plate over the page {fills}"
    assert game.Game.PAUSE_DIM == game.MENU_DIM


def test_the_tutorials_end_card_holds_the_course_back_as_the_pause_does(g, monkeypatch):
    held = []
    monkeypatch.setattr(g, "_draw_paused_world", lambda: held.append(True))
    g.state = game.STATE_TUTORIAL_END
    g.draw()
    assert held


def test_the_menus_page_is_dark_enough_that_the_city_stays_behind_the_text():
    """At 120 of 255 the city still overpowered the lists over it."""
    assert game.MENU_DIM >= 175


def test_the_shop_is_completely_opaque(g, monkeypatch):
    """Just the shop: a solid page, nothing of the city behind it."""
    cities = []
    monkeypatch.setattr(MenuSystem, "draw_city", lambda self, *a, **k: cities.append(True))
    g.open_shop()
    g.draw()
    assert not cities
    surf = game.screen.surface if hasattr(game.screen, "surface") else game.screen
    top = surf.get_at((surf.get_width() - 5, 2))[:3]
    bottom = surf.get_at((surf.get_width() - 5, surf.get_height() - 2))[:3]
    assert max(abs(a - b) for a, b in zip(top, game.SHOP_BG_TOP)) <= 2, top
    assert max(abs(a - b) for a, b in zip(bottom, game.SHOP_BG_BOTTOM)) <= 2, bottom
    left = surf.get_at((2, surf.get_height() // 2))[:3]
    right = surf.get_at((surf.get_width() - 2, surf.get_height() // 2))[:3]
    assert max(abs(a - b) for a, b in zip(left, right)) <= 2, (left, right)    # no scrim down the left


def test_the_shops_page_is_a_lit_gradient_not_black():
    """Lighter than the near-black it was, and shading from the sky's indigo to the street's plum."""
    assert min(sum(game.SHOP_BG_TOP), sum(game.SHOP_BG_BOTTOM)) >= 70
    assert game.SHOP_BG_TOP != game.SHOP_BG_BOTTOM
    assert all(max(abs(e - c) for e, c in zip(game.CARD_EDGE, colour)) >= 50     # the rows' edges still read
               for colour in (game.SHOP_BG_TOP, game.SHOP_BG_BOTTOM))


def test_the_dailys_card_shows_how_far_the_one_try_got_once_it_is_spent(g, monkeypatch):
    seen, real = [], game.text_surface
    monkeypatch.setattr(game, 'text_surface', lambda text, *a, **k: seen.append(str(text)) or real(text, *a, **k))
    g.open_modes()
    g.draw()
    assert not any("one try:" in words for words in seen)
    g.daily = {'date': game.daily_date(), 'try_m': 1234}
    g.draw()
    assert any("1,234 m" in words for words in seen)


def test_every_shop_row_has_an_edge_of_its_own(g, monkeypatch):
    g.total_coins = 5000
    g.open_shop()
    g._shop_selected = 0
    edges = []
    real = game.gfx.rect
    monkeypatch.setattr(game.gfx, "rect", lambda surf, colour, rect, *a, **k: (
        edges.append(pg.Rect(rect)) if tuple(colour)[:3] == game.CARD_EDGE and a[:1] == (1,) else None)
        or real(surf, colour, rect, *a, **k))
    g.draw()
    rows = [g._shop_row_rect(i) for i in range(len(g._shop_rows()))]
    shown = [r for r in rows if r.top >= game.SHOP_LIST_TOP and r.bottom <= game.SHOP_LIST_BOTTOM]
    assert shown and all(r in edges for r in shown)


def test_a_cards_edge_stands_clear_of_the_page(g):
    """The outline of a card not chosen has to read on the darkened page, not just be there."""
    g.open_modes()
    g.draw()
    g.settings["mode"] = "rookie"
    g.open_modes()
    g.draw()
    card = g._mode_cards()["hunter"]                        # not the one chosen

    def page_under(x, reach):
        """The page as the eye reads it just under the edge: the middle of a run of pixels, not the
        one pixel, which on some frames is a single lit window or a drop of rain in the city behind."""
        run = [game.screen.get_at((x + dx, card.bottom + 6)) for dx in range(-reach, reach + 1, 2)]
        return [sorted(c[i] for c in run)[len(run) // 2] for i in range(3)]

    for x, reach in ((card.centerx, 80), (card.left + 4, 4), (card.right - 5, 4)):     # along it, and its corners
        edge = game.screen.get_at((x, card.bottom - 1))
        page = page_under(x, reach)
        assert max(abs(edge[i] - page[i]) for i in range(3)) >= 70, (x, edge, page)
