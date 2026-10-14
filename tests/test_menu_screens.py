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


SCREENS = {"guide": ("open_guide", "GAME GUIDE"), "stats": ("open_stats", "STATS"),
           "modes": ("open_modes", "PLAY"), "shop": ("open_shop", "SHOP")}


@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_each_screen_has_the_city_behind_it_and_the_heading_in_the_column(g, monkeypatch, screen):
    opener, title = SCREENS[screen]
    headings, cities, grids = [], [], []
    monkeypatch.setattr(MenuSystem, "draw_heading", lambda self, s, t, c="": headings.append(t))
    monkeypatch.setattr(MenuSystem, "draw_city", lambda self, s, t=None, **k: cities.append(True))
    real_fill = game.screen.fill
    monkeypatch.setattr(game.screen, "fill", lambda colour, *a, **k: (
        grids.append(True) if tuple(colour)[:3] == tuple(game.MENU_BG)[:3] else None) or real_fill(colour, *a, **k))
    getattr(g, opener)()
    g.draw()
    assert headings == [title], screen
    assert cities, screen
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


def test_the_stats_caption_counts_runs_and_level(g):
    g.stats["runs"] = 1234
    assert g.stats_caption() == f"1,234 RUNS   LEVEL {g.missions['level']}"


# ---- the mode choice ------------------------------------------------------------------

def test_the_modes_are_rows_in_the_column_with_the_tutorial_last(g):
    g.open_modes()
    g.draw()
    rows = g._mode_rows()
    assert list(rows) == [*game.MODES, "tutorial"]
    for choice, r in rows.items():
        assert r.x == MenuSystem.MENU_LEFT and r.right < game.SHOP_PANEL_X - 24, choice


def test_a_row_says_its_best_or_that_it_is_new(g):
    g.stats["best_by_mode"] = {"rookie": 1434}
    labels = g._mode_labels()
    assert labels["rookie"] == "ROOKIE: 1,434 m"
    assert labels["hunter"] == "HUNTER: NEW"
    g.tutorial_done = True
    assert g._mode_labels()["tutorial"] == "TUTORIAL: DONE"


def test_the_plate_describes_the_chosen_mode_and_follows_the_choice(g):
    g.open_modes()
    g.draw()
    assert g._modes_plate_title == "ROOKIE"
    g.handle_event(key(pg.K_DOWN))
    g.draw()
    assert g._modes_plate_title == "HUNTER"


@pytest.mark.parametrize("screen", sorted(SCREENS))
def test_the_chase_runs_only_where_no_plate_covers_it(g, monkeypatch, screen):
    """The guide's page and the stats' totals reach down to the street, where the menu's chase
    runs; laid over it, the Phantom showed through the plates as a smudge."""
    ran = []
    monkeypatch.setattr(MenuSystem, "_draw_menu_chase", lambda self, *a: ran.append(True))
    opener, _ = SCREENS[screen]
    getattr(g, opener)()
    g.draw()
    assert bool(ran) == (screen in ("modes", "shop")), screen


def test_no_menu_is_left_in_the_old_look(g):
    """Every menu but the title screen's own is drawn as the column; the boxed buttons
    over a flat grid, with a centred title, are gone."""
    menus = {name: m for name, m in vars(g).items() if isinstance(m, MenuSystem) and m is not g.menu}
    assert len(menus) >= 8, sorted(menus)
    for name, m in menus.items():
        assert m.column, name
    assert not hasattr(MenuSystem, "_draw_buttons")
