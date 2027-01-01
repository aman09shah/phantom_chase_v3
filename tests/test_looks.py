"""The LOCKER's looks: the droid and the Phantom, which everyone starts with, or a figure worn in place of one.
Free, looks only, and kept in the save."""

import json

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom_chase import hunt_game, looks

pg = game.pygame
HIDDEN = looks.HIDDEN
ORIGINALS = {'runner': looks.DROID, 'phantom': looks.PHANTOM}


@pytest.fixture(autouse=True)
def offered(monkeypatch):
    monkeypatch.setattr(looks, 'HIDDEN', ())
    yield
    looks.wear()


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.open_locker()
    return shell


def _row(g, category, key):
    return next(r for r in g._all_shop_rows() if (r['category'], r['key']) == (category, key))


def _save_with(g, **settings):
    g._save()
    with open(game.SAVE_FILE) as f:
        save = json.load(f)
    save['settings'].update(settings)
    with open(game.SAVE_FILE, 'w') as f:
        json.dump(save, f)
    return game.Game()


def test_everyone_starts_as_the_droid_hunted_by_the_phantom(g):
    """The new characters took the originals' place once: they are beside them, never instead."""
    assert looks.wearing == ORIGINALS and looks.runner() is None and looks.phantom() is None
    for category, (tab, _setting, rows) in game.LOOKS.items():
        g._open_shop_tab(tab)
        shown = g._shop_rows()
        assert [r['key'] for r in shown] == list(rows)
        assert shown[0]['key'] == ORIGINALS[category] and [r['state'] for r in shown] == ['equipped'] + ['equip'] * (len(shown) - 1)
        assert all(r['price'] is None for r in shown)


def test_a_look_is_worn_at_once_and_after_the_game_is_shut_and_can_be_taken_off(g):
    coins, worn = g.total_coins, {'runner': 'hood:neo', 'phantom': 'corrupted'}
    for category, key in worn.items():
        assert g._buy(_row(g, category, key))
        assert _row(g, category, key)['state'] == 'equipped'
        assert not g._buy(_row(g, category, key))           # worn already
    assert looks.wearing == worn and g.total_coins == coins
    for again in (game.Game, hunt_game.build_hunt(game)):   # HUNT is a game of its own, on the same save
        looks.wear()
        again()
        assert looks.wearing == worn
    for category, key in ORIGINALS.items():
        assert g._buy(_row(g, category, key))
    game.Game()
    assert looks.wearing == ORIGINALS


def test_hidden_there_is_no_sign_of_them_and_a_save_that_wore_one_has_the_originals(g, monkeypatch):
    for category, key in (('runner', 'hood:neo'), ('phantom', 'corrupted')):
        g._buy(_row(g, category, key))
    monkeypatch.setattr(looks, 'HIDDEN', HIDDEN)            # as the game has them
    again = game.Game()
    again.open_locker()
    assert looks.wearing == ORIGINALS and [t for t, _ in again._shop_tabs()] == ['runners', 'blasters']
    assert [r['key'] for r in again._shop_rows()] == [looks.DROID, 'drawn:teal', 'drawn:slate', 'drawn:violet']
    again.draw()
    again._save()
    monkeypatch.setattr(looks, 'HIDDEN', ())
    game.Game()
    assert looks.wearing == {'runner': 'hood:neo', 'phantom': 'corrupted'}          # and what it wore is kept


def test_a_look_the_game_does_not_know_is_the_original(g):
    _save_with(g, runner_look='robot', phantom_look=None)
    assert looks.wearing == ORIGINALS
    again = _save_with(g, runner='hood', runner_colour='neo', phantom_colour='wraith')      # a day's save, when they were the only ones
    assert looks.wearing == ORIGINALS and 'runner_colour' not in again.settings


def test_the_menu_keeps_the_droid_and_the_phantom_whatever_is_worn(g, monkeypatch):
    def menu():
        monkeypatch.setattr(pg.time, 'get_ticks', lambda: 3300)
        monkeypatch.setattr(game.time, 'time', lambda: 1e6)
        g.state, g._menu_enter_time = game.STATE_MENU, 1e6 - 10
        g.draw()
        return pg.image.tobytes(game.screen, 'RGB')
    was = menu()
    g._buy(_row(g, 'runner', 'hair:neo'))
    g._buy(_row(g, 'phantom', 'wraith'))
    assert menu() == was


def _drawn(draw):
    surface = pg.Surface((400, 300), pg.SRCALPHA)
    draw(surface)
    return pg.image.tobytes(surface, 'RGBA')


def test_a_run_is_drawn_in_what_is_worn():
    p, e = game.Player(200, 250), game.ChaserEnemy(200, 250)
    was = [_drawn(lambda s, who=who: who.draw(s, 0, 1.0)) for who in (p, e)]
    looks.wear('hair:default', 'default')
    assert all(_drawn(lambda s, who=who: who.draw(s, 0, 1.0)) != pixels for who, pixels in zip((p, e), was))
    looks.wear()
    assert [_drawn(lambda s, who=who: who.draw(s, 0, 1.0)) for who in (p, e)] == was


def test_a_figure_wears_its_seat_s_colour_in_versus_and_its_own_in_a_run_of_one():
    for owned, rgb in (({}, None), ({'skin': 'gold'}, game.SKIN_COLOURS['gold'])):
        sim = make_sim(owned)
        sim.reset(seed=4)
        assert sim.player.seat_rgb == rgb


def test_no_look_changes_what_is_played():
    """The body is a picture: the same size to hit and the same pace in every one."""
    ends = []
    for look in ((), ('hood:rebel', 'overclocked')):
        looks.wear(*look)
        sim = make_sim()
        sim.reset(seed=4)
        for _ in range(400):
            sim.step(1 / 60, Keys(()))
        ends.append((sim.player.world_x, sim.enemy.world_x, sim.player.health, sim.player.width, sim.player.height))
    assert ends[0] == ends[1]
