"""Characters are earned by feats, and the result card says what to go for next.

They were all free in SETTINGS from the first launch, and a finished run's card showed a score
and two buttons: nothing in the game outlasted a run.  See phantom_chase/unlocks.py.
"""

import json

import pytest

from phantom.headless import game
from phantom.seeding import set_seed
from phantom_chase import districts, skins, unlocks

pg = game.pygame


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    set_seed(5)
    return game.Game()


def _said(g, draw):
    drawn, real = [], game.text_surface
    game.text_surface = lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k)
    try:
        draw()
    finally:
        game.text_surface = real
    return " | ".join(drawn)


# ---- the feats ----------------------------------------------------------------------------

def test_a_new_save_runs_the_droid_and_every_other_character_has_one_feat():
    assert unlocks.unlocked(dict(game.DEFAULT_STATS)) == ('droid',)
    assert sorted(f.character for f in unlocks.FEATS) == sorted(skins.SKINS[1:])
    assert all(f.stat in game.DEFAULT_STATS for f in unlocks.FEATS)


def test_four_are_for_how_deep_a_run_has_got_and_name_the_district():
    reach = [f for f in unlocks.FEATS if f.stat == 'best_district']
    assert [f.need for f in reach] == [2, 3, 4, 5]
    assert [f.words for f in reach] == [f"Reach {d.name}" for d in districts.DISTRICTS[1:]]
    stats = {**game.DEFAULT_STATS, 'best_district': 3}
    assert unlocks.unlocked(stats) == ('droid', 'courier', 'pixel')


def test_a_counted_feat_names_the_figure_it_reads_and_counts_it_as_the_stat_runs():
    """The words are what a player runs towards: the number in them is the one the feat needs,
    and the stat that grows in a run (the distance, the runs) is the one it reads."""
    for f in unlocks.FEATS:
        if f.stat != 'best_district':
            assert f"{f.need:,}" in f.words, f
            assert unlocks.how_far({**game.DEFAULT_STATS, f.stat: f.need - 1}, f) == f"{f.need - 1:,} of {f.need:,}"
            assert f.character not in unlocks.unlocked({**game.DEFAULT_STATS, f.stat: f.need - 1})
            assert f.character in unlocks.unlocked({**game.DEFAULT_STATS, f.stat: f.need})


def test_a_save_from_before_this_is_read_by_its_best_distance():
    far = (districts.DISTRICT_CHUNKS * game.CHUNK_WIDTH) // game.PX_PER_M + 5          # just into The Stacks
    assert unlocks.unlocked({**game.DEFAULT_STATS, 'best_distance_m': far - 10}) == ('droid',)
    assert 'courier' in unlocks.unlocked({**game.DEFAULT_STATS, 'best_distance_m': far})


def test_the_next_feat_is_the_one_nearest_done():
    stats = {**game.DEFAULT_STATS, 'best_district': 1, 'smashes': 9}
    feat, got, need = unlocks.next_feat(stats)
    assert (feat.character, got, need) == ('stomp', 9, 10)
    done = {f.stat: f.need for f in unlocks.FEATS}
    assert unlocks.next_feat({**game.DEFAULT_STATS, **done, 'best_district': 5}) is None


def test_a_feat_done_in_a_run_is_new_once():
    before = dict(game.DEFAULT_STATS)
    after = {**before, 'best_district': 2, 'best_combo': 10}
    assert [f.character for f in unlocks.newly(before, after)] == ['courier']
    assert unlocks.newly(after, after) == []


# ---- in the game --------------------------------------------------------------------------

def test_the_locker_offers_only_the_characters_earned(g):
    g.open_locker()
    state = lambda: {r['key']: r['state'] for r in g._shop_rows()}
    assert [k for k, s in state().items() if s != 'locked'] == ['droid']     # nothing else to wear yet
    g.stats['best_district'] = 3
    assert [k for k, s in state().items() if s != 'locked'] == ['droid', 'courier', 'pixel']


def test_a_character_not_earned_runs_as_the_droid(g):
    g.settings['character'] = 'shade'
    g._apply_settings()
    assert g.settings['character'] == 'droid'


def test_the_locker_names_each_character_s_feat_and_how_far_it_is(g):
    g.stats['best_district'] = 2
    g.open_locker()
    pixel = next(r for r in g._shop_rows() if r['key'] == 'pixel')
    assert pixel['state'] == 'locked' and "Reach THE FOUNDRY" in pixel['desc'] and "past your best" in pixel['desc']


def test_the_developer_panel_gives_the_whole_roster(g, tmp_path):
    g._dev_everything()
    assert g.characters() == skins.SKINS
    g._save(bank_coins=False)
    assert game.Game().characters() == skins.SKINS
    g._dev_starter()
    assert g.characters() == ('droid',)


def _end_a_run(g, metres=0, **run):
    g.start_game()
    g.state = game.STATE_PLAYING
    p = g.player
    p.distance = float(metres * game.PX_PER_M)
    p.world_x = game.SPAWN_X + p.distance
    g.sim.district = districts.number(districts.chunk_at(p.world_x))
    g._track_run(g.sim._events())
    g.run_stats.update(run)
    p.health = 0
    g._game_over()


def test_a_run_into_the_stacks_earns_the_courier_and_the_card_says_so(g):
    _end_a_run(g, metres=320)
    assert g.stats['best_district'] == 2 and [f.character for f in g._new_feats] == ['courier']
    said = _said(g, g._draw_game_over)
    assert "NEW CHARACTER: COURIER" in said and "LOCKER" in said
    _end_a_run(g, metres=330)
    assert g._new_feats == []                               # earned once


def test_smashes_are_kept_for_life(g):
    _end_a_run(g, metres=50, smashes=2)
    _end_a_run(g, metres=50, smashes=1)
    assert g.stats['smashes'] == 3


def test_with_nothing_left_to_buy_the_card_names_the_next_character(g, monkeypatch):
    """One line of news: the coins come first, and with nothing left to spend them on, the next
    character and the feat that earns it."""
    _end_a_run(g, metres=100)
    monkeypatch.setattr(g, "_next_buy", lambda: None)
    said = _said(g, g._draw_game_over)
    assert "NEXT CHARACTER" in said and "COURIER" in said and "Reach THE STACKS" in said


def test_the_card_says_what_the_coins_are_for(g):
    """The wallet was not on the card at all: coins were a number that left the screen."""
    g.total_coins = 0
    _end_a_run(g, metres=100)
    row = g._next_buy()
    assert row is not None and row['price'] == game.SHOP_FIRST_PRICE
    said = _said(g, g._draw_game_over)
    assert f"{game.SHOP_FIRST_PRICE - g.total_coins:,} more coins" in said
    g.total_coins = game.SHOP_FIRST_PRICE + 5
    said = _said(g, g._draw_game_over)
    assert "You can afford" in said and "SHOP" in said


def test_the_best_score_and_distance_are_still_on_the_card(g):
    _end_a_run(g, metres=200)
    said = _said(g, g._draw_game_over)
    assert "200 m" in said and f"BEST ON {g.sim.play_level.upper()}" in said


def test_a_save_keeps_the_new_stats(g, tmp_path):
    _end_a_run(g, metres=320, smashes=1)
    data = json.loads((tmp_path / 'save.json').read_text())
    assert data['stats']['best_district'] == 2 and data['stats']['smashes'] == 1


def test_a_district_feat_says_how_far_past_your_best_it_is():
    """ "(1 of 2)" for a district said nothing a player could run towards."""
    stats = {**game.DEFAULT_STATS, 'best_distance_m': 250}
    feat = unlocks.FEATS[0]
    start = districts.DISTRICT_CHUNKS * game.CHUNK_WIDTH // game.PX_PER_M
    assert unlocks.how_far(stats, feat) == f"{start - 250} m past your best"
    combo = next(f for f in unlocks.FEATS if f.stat == 'best_combo')
    assert unlocks.how_far({**stats, 'best_combo': 30}, combo) == f"30 of {combo.need}"
