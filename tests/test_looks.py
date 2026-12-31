"""The LOCKER's looks: which runner, its colour and the Phantom's.  Free, looks only, kept in the save."""

import json

import pytest

from phantom.headless import game
from phantom_chase import figures, hunt_game, sprites


@pytest.fixture(autouse=True)
def as_it_was():
    yield
    sprites.wear('hair', 'default', 'default')


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.open_locker()
    return shell


def _row(g, category, key):
    return next(r for r in g._all_shop_rows() if (r['category'], r['key']) == (category, key))


def test_every_look_has_a_row_on_its_tab_and_costs_nothing(g):
    for category, looks in (('runner', figures.RUNNERS), ('runner_colour', figures.RUNNER_COLOURS), ('phantom_colour', figures.PHANTOM_COLOURS)):
        tab = game.LOOKS[category][0]
        assert tab in dict(g._shop_tabs())
        g._open_shop_tab(tab)
        assert [r['key'] for r in g._shop_rows()] == list(looks)
        assert all(r['price'] is None and r['state'] in ('equip', 'equipped') for r in g._shop_rows())
        assert sum(r['state'] == 'equipped' for r in g._shop_rows()) == 1


def test_a_look_is_worn_at_once_and_after_the_game_is_shut(g):
    coins = g.total_coins
    for category, key in (('runner', 'hood'), ('runner_colour', 'neo'), ('phantom_colour', 'corrupted')):
        assert g._buy(_row(g, category, key))
        assert _row(g, category, key)['state'] == 'equipped'
        assert not g._buy(_row(g, category, key))           # worn already
    worn = {'runner': 'hood', 'colour': 'neo', 'phantom': 'corrupted'}
    assert sprites.wearing == worn and g.total_coins == coins
    sprites.wear('hair', 'default', 'default')
    game.Game()
    assert sprites.wearing == worn
    sprites.wear('hair', 'default', 'default')
    hunt_game.build_hunt(game)()                            # HUNT is a game of its own, on the same save
    assert sprites.wearing == worn


def test_a_look_the_game_does_not_know_is_the_default(g):
    g._save()
    with open(game.SAVE_FILE) as f:
        save = json.load(f)
    save['settings'].update(runner='robot', runner_colour='gone', phantom_colour=None)
    with open(game.SAVE_FILE, 'w') as f:
        json.dump(save, f)
    again = game.Game()
    assert sprites.wearing == {'runner': 'hair', 'colour': 'default', 'phantom': 'default'}
    again.open_locker()
    assert _row(again, 'runner', 'hair')['state'] == 'equipped'


def test_the_menu_s_chase_wears_what_was_just_chosen(g):
    """It keeps its frames by step alone: they stayed in the old colour until the game was started again."""
    pixels = lambda: [game.pygame.image.tobytes(art, 'RGBA') for art in (g.menu._droid_tone(0)[0], g.menu._phantom_shape(0, 0)[0])]    # noqa: E731
    was = pixels()
    g._buy(_row(g, 'runner_colour', 'forest'))
    g._buy(_row(g, 'phantom_colour', 'wraith'))
    assert all(a != b for a, b in zip(was, pixels()))


def test_no_look_changes_what_is_played():
    """The body is a picture: the same size to hit and the same pace in every one."""
    from phantom.nulls import Keys
    from phantom.runner import make_sim
    ends = []
    for look in (('hair', 'default', 'default'), ('hood', 'rebel', 'overclocked')):
        sprites.wear(*look)
        sim = make_sim()
        sim.reset(seed=4)
        for _ in range(400):
            sim.step(1 / 60, Keys(()))
        ends.append((sim.player.world_x, sim.enemy.world_x, sim.player.health, sim.player.width, sim.player.height))
    assert ends[0] == ends[1]
