"""The LOCKER's looks: the droid and the Phantom, which everyone starts with, or a figure worn in place of one.
Free, looks only, and kept in the save."""

import json

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom_chase import hunt_game, looks, manner, sprites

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
    assert looks.wearing == ORIGINALS and [t for t, _ in again._shop_tabs()] == ['runners', 'phantoms', 'blasters']
    there = {r['key'] for r in again._all_shop_rows() if r['category'] in game.LOOKS}
    assert there == set(ORIGINALS.values()) | {f'bot:{k}' for k in sprites.DROIDS if k} | {f'kin:{k}' for k in sprites.PHANTOM_SHAPES if k}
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


# ---- the kin of the droid and the Phantom: the same drawing, in other proportions ----------------------------
DROIDS = [k for k in sprites.DROIDS if k]
SHAPES = [k for k in sprites.PHANTOM_SHAPES if k]


def _ink(art):
    return art.get_bounding_rect(min_alpha=100)


@pytest.mark.parametrize("kin", DROIDS)
def test_a_droid_s_kin_is_where_it_is_hit_and_is_all_on_its_frame(kin):
    hull, light = looks.PAINT[kin]
    for pose in sprites.RUNNER_POSES:
        for f in range(0, sprites.RUNNER_FRAMES, 3):
            art = sprites.runner_frame(hull, (18, 18, 30), light, pose, f, look=kin)
            box = _ink(art)
            assert 0 < box.x and box.right < sprites.RUNNER_W and 0 < box.y, (pose, f, box)
            assert box.top >= sprites.RUNNER_AY - 60 and -8 <= box.bottom - sprites.RUNNER_AY <= 3, (pose, f, box)
            assert 24 <= box.w <= 62, (pose, f, box)            # the 30 x 50 it is hit in, and what hangs off it


@pytest.mark.parametrize("kin", SHAPES)
def test_a_phantom_s_kin_catches_where_it_is_and_shows_its_states(kin):
    e = game.ChaserEnemy(200, 250)
    art = sprites.phantom_frame(*looks.PAINT[kin], 0, 0, look=kin)
    box = _ink(art)
    assert 0 < box.x and box.right < sprites.SPRITE_W and 0 <= box.y, box
    inside = sum(art.get_at((x, y)).a > 128 for x in range(sprites.ANCHOR_X - 20, sprites.ANCHOR_X + 20) for y in range(sprites.ANCHOR_Y - 45, sprites.ANCHOR_Y))
    assert inside / (e.width * e.height) > 0.55
    for ex, ey in sprites.eye_positions(0, kin):                # its eyes are in the dark of its hood
        assert sum(art.get_at((sprites.ANCHOR_X + ex, sprites.ANCHOR_Y + ey))[:3]) < 60
    looks.wear(phantom=f'kin:{kin}')
    seen = set()
    for state in ({}, {'rage_active': True}, {'stunned': 20}, {'current_ability': 'stealth', 'stealth_alpha': 200}):
        e = game.ChaserEnemy(200, 250)
        for k, v in state.items():
            setattr(e, k, v)
        seen.add(e._palette(0.2))
    assert len(seen) == 4


def test_a_kin_is_worn_in_play_and_a_seat_s_colour_still_goes_over_it():
    p = game.Player(200, 250)
    looks.wear('bot:scout')
    its_own = _drawn(lambda s: p.draw(s, 0, 1.0))
    p.skin_color, p.seat_rgb = 'gold', game.SKIN_COLOURS['gold']
    assert _drawn(lambda s: p.draw(s, 0, 1.0)) != its_own and looks.runner() is None


# ---- and how each of them moves (manner.py) ------------------------------------------------------------------
ROUND = [n / 30 for n in range(int(manner.ROUND_S * 30))]


@pytest.mark.parametrize("kin", DROIDS + SHAPES)
def test_a_kin_is_whole_in_everything_it_does(kin):
    """Heaved up, dropped flat, leaning into a dash or standing over you: none of it is cut off by its frame's edge."""
    hull, light = looks.PAINT[kin]
    for t in ROUND:
        p, e, _, tell = manner.staged(t)
        if kin in DROIDS:
            art = sprites.runner_frame(hull, (18, 18, 30), light, 'run', 0, look=kin, rig=manner.droid(kin, p, t))
            assert _ink(art).bottom - sprites.RUNNER_AY <= 3, t                 # nor is it in the road
        else:
            art = sprites.phantom_frame(hull, light, 0, sprites.crouch_step(tell), look=kin, hold=manner.phantom(kin, e, t, tell))
        box = _ink(art)
        assert 0 < box.x and box.right < art.get_width() and 0 < box.y and box.bottom < art.get_height(), (t, box)


def _runner(**now):
    p = manner.staged(0.1)[0]
    p.threat = None
    for k, v in now.items():
        setattr(p, k, v)
    return p


def test_the_scout_looks_at_what_matters():
    def looks_at(t=0.1, **now):
        return manner.droid('scout', _runner(**now), t).gaze
    times = [n / 10 for n in range(40)]
    assert {looks_at(t, threat=(-150, 0))[0] for t in times} == {-1, 1}         # behind it, with glances at the road
    assert all(looks_at(t, threat=(-manner.NEAR_PX - 1, 0))[0] >= 0 for t in times)         # far off, it is nothing yet
    assert looks_at(on_ground=False, vy=9, threat=(-150, 0))[1] > 0.9           # falling, the ground comes first
    assert looks_at(ahead=(100, 70))[1] > 0.9 and looks_at(ahead=(100, 0))[1] < 0.1


def test_a_runner_knows_its_leaps_and_its_landings():
    sim = make_sim()
    sim.reset(seed=4)
    p, seen = sim.player, []
    for n in range(240):
        sim.step(1 / 60, Keys((pg.K_SPACE,) if 60 <= n < 66 or 80 <= n < 86 else ()))
        if p.since_leap == 0:
            seen.append('leap')
        if p.since_land == 0 and n > 60:                    # a run starts with a small drop
            seen.append('land')
            hard = p.landed_hard
            assert manner.thump(p)[0] > 0.3
    assert seen == ['leap', 'land', 'leap', 'land'], seen
    assert hard > 5 and not manner.thump(_runner(since_land=0, landed_hard=2))[0]           # a step down is no thump


def test_a_phantom_in_stealth_is_not_looked_at():
    sim = make_sim()
    sim.reset(seed=4)
    e = sim.enemy
    while not e.active:
        sim.step(1 / 60, Keys(()))
    sim._tell_manners(sim.runners)
    assert sim.player.threat is not None and e.prey is not None
    e.current_ability = 'stealth'
    sim._tell_manners(sim.runners)
    assert sim.player.threat is None and e.prey is not None


@pytest.mark.parametrize("kin", SHAPES)
def test_a_kin_drawn_all_through_a_stun_changes_nothing_in_it(kin):
    """What is kept for drawing it once had the name of the count of its stun, and a stunned one stopped the game."""
    ends = []
    for look in (None, f'kin:{kin}'):
        looks.wear(phantom=look)
        sim = make_sim()
        sim.reset(seed=4)
        e, went = sim.enemy, []
        while not e.active:
            sim.step(1 / 60, Keys(()))
        e.stunned = 40
        for _ in range(120):
            sim.step(1 / 60, Keys(()))
            e.draw(game.screen, sim.camera.get_x(), sim.game_time)
            went.append((e.world_x, e.y, e.stunned, e._held))
        ends.append(went)
    assert ends[0] == ends[1]
