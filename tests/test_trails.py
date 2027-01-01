"""What the droid leaves behind it, what its dash leaves and what closes on a Phantom winding up: bought in the LOCKER,
looks only, and never in the way of the street."""

import json
import math
from types import SimpleNamespace

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom_chase import trails, tuning

pg = game.pygame
SOLD = {category: [row[0] for row in table[1:]] for category, table in trails.TABLES.items()}
BEHIND = SOLD['trail'] + SOLD['dash']


@pytest.fixture(autouse=True)
def plain():
    trails.wear()
    yield
    trails.wear()


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.total_coins = 0
    shell.open_locker()
    return shell


def _row(g, key):
    return next(r for r in g._all_shop_rows() if r['key'] == key)


def test_every_one_on_sale_has_its_art_and_the_first_of_each_is_everyone_s():
    assert set(trails.ART) == {key for keys in SOLD.values() for key in keys}
    assert all(table[0][3] == 0 < min(row[3] for row in table[1:]) for table in trails.TABLES.values())


@pytest.mark.parametrize('category', list(SOLD))
def test_one_is_bought_worn_kept_and_taken_off(g, category):
    tab, table, _worn, _had = game.SKINS[category]
    g._open_shop_tab(tab)
    assert [r['key'] for r in g._shop_rows()] == [row[0] for row in table]
    first, key, price = table[0][0], table[1][0], table[1][3]
    assert _row(g, first)['state'] == 'equipped' and not g._buy(_row(g, key))       # no coins
    g.total_coins = price + 25
    assert g._buy(_row(g, key))
    assert g.total_coins == 25 and trails.wearing[category] == key
    trails.wear()
    again = game.Game()                                     # the game shut, and opened again
    assert trails.wearing[category] == key
    assert again._buy(_row(again, first)) and again.total_coins == 25 and trails.wearing[category] == first
    assert _row(again, key)['state'] == 'equip'


def test_one_that_was_never_bought_is_not_worn(g):
    g._save()
    with open(game.SAVE_FILE) as f:
        save = json.load(f)
    save['abilities'].update({worn: table[-1][0] for _tab, table, worn, _had in game.SKINS.values()})       # a save edited by hand
    with open(game.SAVE_FILE, 'w') as f:
        json.dump(save, f)
    game.Game()
    assert trails.wearing == trails.DEFAULTS


def _ran(keys=(), ticks=200):
    """A runner after *ticks* of a real run, and every tick of it: (the runner, as it was)."""
    sim = make_sim(dict(game.STARTER_LOADOUT))
    sim.reset(seed=4)
    for n in range(ticks):
        sim.step(1 / 60, Keys(keys(n) if callable(keys) else keys))
        yield sim.player


def _ink(draw):
    surface = pg.Surface((900, 900), pg.SRCALPHA)
    draw(surface)
    return surface.get_bounding_rect(min_alpha=12)


def _worn(key):
    return {**trails.DEFAULTS, key.split(':')[0]: key}


def _thrown(dashing):
    """A runner thrown off a launch pad, tick by tick, as Player.been has it."""
    been = [(400 + 5 * n, 600.0, True, False) for n in range(20)]
    for n in range(20):
        been.append((500 + 5 * n, 600 - 26 * n, False, dashing))
        yield SimpleNamespace(been=been[-tuning.TRAIL_FRAMES:], seat_rgb=None)


@pytest.mark.parametrize('key', BEHIND)
def test_what_it_leaves_is_behind_it_and_never_longer_than_it_may_be(key):
    """Thrown off a launch pad as well: a trail once measured its length along the street alone, and was a screen tall."""
    dash = key.startswith('dash')
    longest, drawn = tuning.DASH_TRAIL_PX if dash else tuning.TRAIL_PX, 0
    for p in (*_ran(lambda n: (pg.K_LSHIFT,) if 100 <= n < 103 else ()), *_thrown(dash)):
        box = _ink(lambda s, p=p: trails.behind(s, p, (450, 450), 1.0, None, worn=_worn(key)))
        drawn += box.w > 0
        assert box.right <= 450 + 24 and box.w <= longest + 48 and box.h <= longest + 75, box       # the droid's own size over it
    assert drawn > 15


@pytest.mark.parametrize('key', SOLD['dash'])
def test_a_dash_s_is_gone_soon_after_the_dash(key):
    since, seen = 999, 0
    for p in _ran(lambda n: (pg.K_LSHIFT,) if 100 <= n < 103 else ()):
        since = 0 if p.state == 'dash' else since + 1
        box = _ink(lambda s, p=p: trails.behind(s, p, (450, 450), 1.0, None, worn=_worn(key)))
        seen = max(seen, since if box.w and since < 999 else 0)
        assert not box.w or since <= tuning.TRAIL_FRAMES
    assert seen > 5                                         # it lingers: the game's own goes with the dash


@pytest.mark.parametrize('key', SOLD['windup'])
def test_a_wind_up_closes_as_the_ring_does(key):
    """It is a warning: whatever its shape, it is as far off as the ring would be at every moment of it."""
    def nearest(which, tell):
        surface = pg.Surface((400, 400), pg.SRCALPHA)
        trails.gathering(surface, (200, 200), tell, key=which)
        return min(math.hypot(x - 200, y - 200) for x in range(0, 400, 2) for y in range(0, 400, 2) if surface.get_at((x, y)).a)
    for tell in (0.05, 0.3, 0.6, 0.95):
        ring = nearest('windup:ring', tell)
        assert 0.72 * ring - 3 <= nearest(key, tell) <= ring + 4, tell


def test_none_of_them_changes_what_is_played():
    ends = []
    for worn in [trails.DEFAULTS] + [dict(zip(SOLD, keys)) for keys in zip(*SOLD.values())]:
        trails.wear(**worn)
        sim = make_sim(dict(game.STARTER_LOADOUT))
        sim.reset(seed=4)
        for n in range(420):
            sim.step(1 / 60, Keys((pg.K_LSHIFT,) if n % 120 < 3 else ()))
            for who in (sim.player, sim.enemy):
                who.draw(game.screen, sim.camera.get_x(), sim.game_time)
        ends.append((sim.player.world_x, sim.enemy.world_x, sim.player.health, sim.enemy.telegraph_timer))
    assert all(end == ends[0] for end in ends)
