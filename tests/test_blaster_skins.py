"""Blaster skins: how the Neural Blaster's shot looks, bought in the LOCKER, and nothing else.

Aman, round 3 of the blaster: "what if we introduce this bolt design as a blaster skin? more stuff
for player to buy."  The blaster goes back to a plasma fireball, every player's from the start, and
the neural bolt is a skin.  Only the shot is skinned -- the shot, its trail, its muzzle flash and its
impacts; the cage, the lock and the words over a held Phantom are every skin's.
"""

import json

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import blaster_art, tuning

pg = game.pygame
NONE, FIRE = Keys(), Keys({pg.K_f})
KEYS = [row[0] for row in tuning.BLASTER_SKINS]
PARTS = ('bolt', 'muzzle', 'flinch', 'stun', 'stack2', 'stack3')


def _ink(draw):
    """How many pixels *draw* lit on a black surface."""
    surf = pg.Surface((240, 160))
    surf.fill((0, 0, 0))
    draw(surf)
    return sum(1 for x in range(0, 240, 2) for y in range(0, 160, 2) if surf.get_at((x, y))[:3] != (0, 0, 0))


def _draw_part(skin, part, tick=6):
    def draw(surf):
        if part == 'bolt':
            blaster_art.bolt(surf, 140, 80, -1, [(140 + 14 * k, 80) for k in range(6, 0, -1)], tick, skin=skin)
        elif part == 'muzzle':
            blaster_art.muzzle(surf, 120, 80, -1, 0.3, skin=skin)
        else:
            life = blaster_art.IMPACT_FRAMES[part]
            blaster_art.impact(surf, 120, 80, part, life - 3, skin=skin)
    return draw


# ---- the table and the art ------------------------------------------------------------------------

def test_every_skin_on_sale_has_its_art_and_every_art_is_on_sale():
    assert set(KEYS) == set(blaster_art.ART) and len(KEYS) == len(set(KEYS))


def test_the_blaster_every_player_starts_with_is_the_plasma_fireball_and_costs_nothing():
    assert tuning.DEFAULT_BLASTER_SKIN == KEYS[0] == 'plasma'
    assert tuning.BLASTER_SKINS[0][3] == 0


def test_the_neural_bolt_is_priced_in_the_colours_range():
    price = next(row[3] for row in tuning.BLASTER_SKINS if row[0] == 'neural')
    colours = [row[3] for row in tuning.SKINS]
    assert min(colours) <= price <= max(colours)


@pytest.mark.parametrize('skin', KEYS)
@pytest.mark.parametrize('part', PARTS)
def test_every_skin_draws_every_part_of_the_shot(skin, part):
    assert _ink(_draw_part(skin, part)) > 40


@pytest.mark.parametrize('part', PARTS)
def test_the_neural_bolt_looks_nothing_like_the_fireball(part):
    def pixels(skin):
        surf = pg.Surface((240, 160))
        surf.fill((0, 0, 0))
        _draw_part(skin, part)(surf)
        return pg.image.tobytes(surf, 'RGB')
    a, b = pixels('plasma'), pixels('neural')
    differ = sum(1 for i in range(0, len(a), 3) if a[i:i + 3] != b[i:i + 3])
    assert differ > 300


def test_a_skin_the_game_does_not_know_is_drawn_as_the_fireball():
    def pixels(skin):
        surf = pg.Surface((240, 160))
        _draw_part(skin, 'bolt')(surf)
        return pg.image.tobytes(surf, 'RGB')
    assert pixels('no_such_skin') == pixels(None) == pixels('plasma')


# ---- worn in a run -------------------------------------------------------------------------------

def _recording(monkeypatch, skin):
    seen = []
    real = blaster_art.ART[skin]
    monkeypatch.setitem(blaster_art.ART, skin, lambda surface, part, *a, **k: (seen.append(part),
                                                                               real(surface, part, *a, **k)))
    return seen


def test_the_runner_wears_the_skin_the_run_was_started_in():
    s = make_sim(dict(game.STARTER_LOADOUT))
    s.blaster_skin = 'neural'
    s.reset()
    assert s.player.blaster_skin == 'neural'
    assert make_sim(dict(game.STARTER_LOADOUT)).reset().player.blaster_skin == tuning.DEFAULT_BLASTER_SKIN


def test_a_runner_s_bolt_and_muzzle_flash_are_drawn_in_the_skin_they_wear(monkeypatch):
    seen = _recording(monkeypatch, 'neural')
    p = game.Player()
    p.world_x, p.blaster_skin = 400.0, 'neural'
    fb = game.Fireball(300.0, p.y - 20, -1, True)
    fb.owner = p
    p.fireballs.append(fb)
    p.muzzle = blaster_art.MUZZLE_FRAMES - 1
    p.draw(pg.Surface((game.WIDTH, game.HEIGHT)), 0.0, 1.0)
    assert 'bolt' in seen and 'muzzle' in seen


def test_where_it_lands_the_impact_is_drawn_in_the_skin_of_whoever_fired_it(monkeypatch):
    seen = _recording(monkeypatch, 'neural')
    e = game.ChaserEnemy(1000.0, float(game.GROUND_Y))
    p = game.Player()
    p.world_x, p.blaster_skin = e.world_x + 60, 'neural'
    fb = game.Fireball(e.world_x, e.y - e.height // 2, -1, True)
    fb.owner = p
    assert e.check_hit([fb], NullParticles(), CountingSound())
    e.draw(pg.Surface((game.WIDTH, game.HEIGHT)), e.world_x - 400, 1.0)
    assert 'stun' in seen


def test_a_skin_changes_nothing_but_the_look():
    def run(skin):
        set_seed(5)
        s = make_sim(dict(game.STARTER_LOADOUT, shoot=len(tuning.BLASTER_CHARGES_BY_LEVEL)))
        s.blaster_skin = skin
        s.reset()
        for i in range(400):
            s.step(1 / 60, FIRE if i % 40 < 3 else NONE)
        return s.player.world_x, s.player.y, s.enemy.world_x, s.enemy.stunned, s.enemy.stun_count, s.score
    assert run('neural') == run(None)


# ---- the LOCKER --------------------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.total_coins = 0
    shell.open_locker()
    return shell


def _row(g, key):
    return next(r for r in g._shop_rows() if r['key'] == key)


def test_the_locker_has_a_tab_of_blaster_skins_beside_the_characters_and_the_colours(g):
    tabs = [t for t, _ in g._shop_tabs()]
    assert tabs[:2] == ['characters', 'skins'] and 'blasters' in tabs
    g._open_shop_tab('blasters')
    assert [r['key'] for r in g._shop_rows()] == KEYS
    assert all(r['category'] == 'blaster' for r in g._shop_rows())


def test_a_new_save_wears_the_fireball_and_the_bolt_is_for_sale(g):
    g._open_shop_tab('blasters')
    assert _row(g, 'plasma')['state'] == 'equipped'
    neural = _row(g, 'neural')
    assert neural['state'] == 'buy' and neural['price'] == dict((r[0], r[3]) for r in tuning.BLASTER_SKINS)['neural']


def test_bought_it_is_worn_kept_and_worn_in_the_next_run(g, monkeypatch, tmp_path):
    g._open_shop_tab('blasters')
    price = _row(g, 'neural')['price']
    assert not g._buy(_row(g, 'neural'))                    # not enough coins
    g.total_coins = price + 25
    assert g._buy(_row(g, 'neural'))
    assert g.total_coins == 25 and _row(g, 'neural')['state'] == 'equipped'
    assert _row(g, 'plasma')['state'] == 'equip'
    with open(game.SAVE_FILE) as f:
        saved = json.load(f)['abilities']
    assert saved['blaster_skin'] == 'neural' and saved['owned_blaster_skins'] == ['neural']
    again = game.Game()
    again.start_game()
    assert again.player.blaster_skin == 'neural'


def test_the_fireball_can_be_worn_again_for_nothing(g):
    g._open_shop_tab('blasters')
    g.total_coins = _row(g, 'neural')['price']
    g._buy(_row(g, 'neural'))
    assert g._buy(_row(g, 'plasma')) and g.total_coins == 0
    assert _row(g, 'plasma')['state'] == 'equipped' and _row(g, 'neural')['state'] == 'equip'
    assert not g._buy(_row(g, 'plasma'))                    # already worn


def test_a_skin_worn_but_never_bought_is_not_worn(g):
    g.owned_abilities['blaster_skin'] = 'neural'            # a hand-edited save
    g.start_game()
    assert g.player.blaster_skin == tuning.DEFAULT_BLASTER_SKIN


def test_a_save_from_before_blaster_skins_wears_the_fireball(monkeypatch, tmp_path):
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"total_coins": 10, "abilities": {"skin": "pink", "owned_skins": ["pink"]}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(path))
    shell = game.Game()
    shell.start_game()
    assert shell.player.blaster_skin == tuning.DEFAULT_BLASTER_SKIN
    shell.open_locker()
    shell._open_shop_tab('blasters')
    assert _row(shell, 'plasma')['state'] == 'equipped'


def test_the_tutorial_is_run_in_the_skin_worn(g):
    g.owned_abilities.update(blaster_skin='neural', owned_blaster_skins=['neural'])
    g.start_tutorial()
    assert g.player.blaster_skin == 'neural'


def test_a_skin_s_preview_says_it_is_looks_only_and_changes_no_number(g):
    g._open_shop_tab('blasters')
    view = g._shop_preview(_row(g, 'neural'))
    assert view['changes'] == [] and 'Looks only' in view['blurb']
    assert view['price'] == _row(g, 'neural')['price']


@pytest.mark.parametrize('skin', KEYS)
def test_the_preview_fires_the_skin_and_shows_where_it_lands(g, monkeypatch, skin):
    seen = _recording(monkeypatch, skin)
    clock = [0]
    monkeypatch.setattr(game.pygame.time, "get_ticks", lambda: clock[0])
    g._open_shop_tab('blasters')
    g._shop_selected = KEYS.index(skin)
    for ms in range(0, int(game.Game.SKIN_PREVIEW_S * 1000), 50):
        clock[0] = ms
        g._draw_shop()
    assert {'bolt', 'muzzle', 'flinch', 'stun'} <= set(seen)


class _Sparks:
    def __init__(self):
        self.colours = []

    def emit(self, x, y, count, colour, **kw):
        self.colours.append(colour)


@pytest.mark.parametrize('skin', KEYS)
def test_the_sparks_off_a_hit_are_the_skin_s_colour(skin):
    colour = next(row[4] for row in tuning.BLASTER_SKINS if row[0] == skin)
    for gap in (60, 600):                                   # a stun, and a flinch
        e = game.ChaserEnemy(1000.0, float(game.GROUND_Y))
        p = game.Player()
        p.world_x, p.blaster_skin = e.world_x + gap, skin
        fb = game.Fireball(e.world_x, e.y - e.height // 2, -1, True)
        fb.owner = p
        sparks = _Sparks()
        assert e.check_hit([fb], sparks, CountingSound())
        assert sparks.colours == [colour]
