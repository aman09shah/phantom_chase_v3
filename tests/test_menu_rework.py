"""The main menu as Aman approved it (22 October) and asked for (15 November, "start menu rework"):

    PLAY             Rookie / Hunter, the Tutorial and the Daily Run
    PLAY WITH FRIENDS
    CHALLENGES       missions, the daily streak and the feats, each with its reward
    LOCKER           characters and skins
    SHOP             abilities and upgrades
    PROFILE          name, rank, bests and lifetime totals (what STATS was)
    SETTINGS         with HOW TO PLAY (what GAME GUIDE was)
    EXIT
"""

import json

import pytest

from phantom.headless import game
from phantom_chase import skins, unlocks

pg = game.pygame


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


def _drawn(monkeypatch):
    seen, real = [], game.text_surface
    monkeypatch.setattr(game, 'text_surface', lambda text, *a, **k: seen.append(str(text)) or real(text, *a, **k))
    return seen


# ---- the main menu ----------------------------------------------------------------------------

def test_the_main_menu_is_the_approved_one(g):
    assert list(g.menu.buttons) == ['play', 'friends', 'challenges', 'locker', 'shop', 'profile', 'settings', 'exit']
    assert [b['text'] for b in g.menu.buttons.values()] == [
        'PLAY', 'PLAY WITH FRIENDS', 'CHALLENGES', 'LOCKER', 'SHOP', 'PROFILE', 'SETTINGS', 'EXIT']


@pytest.mark.parametrize('row,state', [('challenges', 'STATE_CHALLENGES'), ('locker', 'STATE_SHOP'),
                                       ('shop', 'STATE_SHOP'), ('profile', 'STATE_STATS')])
def test_each_row_opens_its_screen_and_esc_comes_back(g, row, state):
    g.menu.buttons[row]['callback']()
    assert g.state == getattr(game, state)
    g.draw()
    g.handle_event(key(pg.K_ESCAPE))
    assert g.state == game.STATE_MENU


# ---- PLAY -------------------------------------------------------------------------------------

def test_play_has_the_daily_run_under_hunter_and_the_tutorial_under_rookie(g):
    g.open_modes()
    cards = g._mode_cards()
    tut, daily = g._tutorial_tile(), g._daily_tile()
    assert tut.top > cards['rookie'].bottom and daily.top == tut.top
    assert tut.centerx == cards['rookie'].centerx and daily.centerx == cards['hunter'].centerx
    assert daily.bottom <= game.HEIGHT - 56


def test_down_from_hunter_reaches_the_daily_run_and_enter_starts_it(g, monkeypatch):
    started = []
    monkeypatch.setattr(g, 'start_daily', lambda: started.append(True))
    g.open_modes()
    g._choose_mode('hunter')
    g.handle_event(key(pg.K_DOWN))
    assert g._mode_choice == 'daily'
    g.handle_event(key(pg.K_LEFT))
    assert g._mode_choice == 'tutorial'
    g.handle_event(key(pg.K_RIGHT))
    g.handle_event(key(pg.K_RETURN))
    assert started


def test_up_from_the_daily_run_goes_back_to_hunter(g):
    g.open_modes()
    g._choose_mode('daily')
    g.handle_event(key(pg.K_UP))
    assert g._mode_choice == 'hunter'


def test_a_click_on_the_daily_tile_starts_it(g, monkeypatch):
    started = []
    monkeypatch.setattr(g, 'start_daily', lambda: started.append(True))
    g.open_modes()
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._daily_tile().center))
    assert started


def test_play_shows_the_daily_run_and_no_longer_the_missions(g, monkeypatch):
    seen = _drawn(monkeypatch)
    g.open_modes()
    g.draw()
    assert "DAILY RUN" in seen and "MISSIONS" not in seen


# ---- CHALLENGES -------------------------------------------------------------------------------

def test_challenges_shows_the_missions_the_streak_and_every_feat_with_its_reward(g, monkeypatch):
    seen = _drawn(monkeypatch)
    g.open_challenges()
    g.draw()
    said = " | ".join(seen)
    assert "MISSIONS" in seen and "DAILY STREAK" in seen and "FEATS" in seen
    for feat in unlocks.FEATS:
        assert feat.words in said and feat.character.upper() in said


def test_a_feat_done_says_so_and_one_not_done_says_how_far(g, monkeypatch):
    g.stats['smashes'] = 10
    g.stats['perfect_dashes'] = 3
    seen = _drawn(monkeypatch)
    g.open_challenges()
    g.draw()
    said = " | ".join(seen)
    assert "EARNED" in said and "3 of 15" in said


def test_the_streak_says_how_many_days_and_what_it_pays(g, monkeypatch):
    g.daily = {'streak': 4, 'last_day': game.daily_date()}
    seen = _drawn(monkeypatch)
    g.open_challenges()
    g.draw()
    said = " | ".join(seen)
    assert "4 DAYS" in said and str(game.DAILY_STREAK_COINS) in said


def test_challenges_fits_the_page(g):
    """...and every feat fits its plate: a ninth feat put PULSE over the back strip."""
    g.open_challenges()
    g.draw()
    plates = g._challenge_plates()
    for rect in plates.values():
        assert rect.right <= game.WIDTH - 40 and rect.bottom <= game.HEIGHT - 56, rect
    cells = g._feat_cells(plates['feats'])
    assert len(cells) == len(unlocks.FEATS)
    for i, cell in enumerate(cells):
        assert plates['feats'].contains(cell), cell
        assert not any(cell.colliderect(other) for other in cells[i + 1:]), cell


# ---- LOCKER -----------------------------------------------------------------------------------

def test_the_locker_has_characters_and_skins_and_the_shop_does_not(g):
    g.open_locker()
    assert [t for t, _ in g._shop_tabs()] == ['characters', 'skins', 'blasters']
    g.draw()
    g.open_shop()
    assert [t for t, _ in g._shop_tabs()] == ['abilities', 'upgrades']
    assert all(r['category'] not in ('skin', 'character') for tab, _ in g._shop_tabs()
               for r in [r for r in g._all_shop_rows() if g._shop_tab_of(r) == tab])


def test_every_character_is_listed_earned_or_locked_with_its_feat(g):
    g.open_locker()
    rows = g._shop_rows()
    assert [r['key'] for r in rows] == list(skins.SKINS)
    assert rows[0]['state'] == 'equipped'                               # the droid, worn
    for r in rows[1:]:
        feat = next(f for f in unlocks.FEATS if f.character == r['key'])
        assert r['state'] == 'locked' and feat.words in r['desc']


def test_an_earned_character_is_worn_from_the_locker_and_saved(g):
    g.stats['smashes'] = 10                                             # STOMP's feat
    g.open_locker()
    row = next(r for r in g._shop_rows() if r['key'] == 'stomp')
    assert row['state'] == 'equip'
    g._buy(row)
    assert g.settings['character'] == 'stomp'
    assert json.loads(open(game.SAVE_FILE).read())['settings']['character'] == 'stomp'
    assert next(r for r in g._shop_rows() if r['key'] == 'stomp')['state'] == 'equipped'


def test_a_locked_character_cannot_be_worn(g):
    g.open_locker()
    row = next(r for r in g._shop_rows() if r['key'] == 'wisp')
    assert not g._buy(row) and g.settings['character'] == 'droid'


def test_the_locker_previews_the_character_running(g, monkeypatch):
    drawn = []
    monkeypatch.setattr(game.skins, 'skin_frame', lambda name, *a, **k: drawn.append(name) or pg.Surface((4, 4)))
    g.open_locker()
    g._shop_selected = 2
    g.draw()
    assert skins.SKINS[2] in drawn


def test_the_locker_s_heading_counts_the_roster(g, monkeypatch):
    headings = []
    monkeypatch.setattr(game.MenuSystem, "draw_heading", lambda self, s, t, c="", scrim=True: headings.append((t, c)))
    g.open_locker()
    g.draw()
    assert headings[0][0] == "LOCKER" and f"1 OF {len(skins.SKINS)} CHARACTERS EARNED" in headings[0][1]


# ---- SETTINGS and PROFILE ---------------------------------------------------------------------

def test_settings_has_how_to_play_and_no_longer_the_character(g):
    assert 'character' not in g.settings_menu.buttons
    assert g.settings_menu.buttons['guide']['text'] == 'HOW TO PLAY'


def test_how_to_play_opens_the_guide_and_goes_back_to_settings(g):
    g.open_settings(game.STATE_MENU)
    g.settings_menu.activate('guide')
    assert g.state == game.STATE_GUIDE
    g.draw()
    g.handle_event(key(pg.K_ESCAPE))
    assert g.state == game.STATE_SETTINGS
    g.close_settings()
    assert g.state == game.STATE_MENU


def test_profile_is_headed_profile_with_the_player_s_name(g, monkeypatch):
    g.settings['player_name'] = 'AMAN'
    headings = []
    monkeypatch.setattr(game.MenuSystem, "draw_heading", lambda self, s, t, c="", scrim=True: headings.append((t, c)))
    g.open_stats()
    g.draw()
    assert headings[0][0] == 'PROFILE' and 'AMAN' in headings[0][1]


def test_a_locked_character_s_preview_says_locked(g, monkeypatch):
    seen = _drawn(monkeypatch)
    g.open_locker()
    g._shop_selected = 2                                                # SHADE, not earned
    g.draw()
    assert "LOCKED" in seen


def test_the_locker_s_keys_say_wear(g):
    g.open_locker()
    assert ("ENTER", "WEAR / BUY") in g.shop_keys()
    g.open_shop()
    assert ("ENTER", "BUY") in g.shop_keys()
