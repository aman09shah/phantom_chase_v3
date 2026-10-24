"""Characters: other bodies for the runner, looks only.

Each is modelled and animated in Blender (tools/skins/) and baked to one sheet in assets/skins:
a 24-frame run loop and a still for each moment of a jump and the dash.  Same hitbox, same
moves, same numbers -- the droid stays the default and a player picks another in SETTINGS.
"""

import json
import math
import os

import pytest

from phantom.headless import game
from phantom_chase import skins
from phantom_chase.paths import resource
from phantom_chase.sprites import RUNNER_STRIDE_PX

pg = game.pygame
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_droid_comes_first_and_every_other_character_has_its_sheet():
    assert skins.SKINS[0] == 'droid'
    for name in skins.SKINS[1:]:
        sheet = pg.image.load(resource('assets', 'skins', name + '.png'))
        assert sheet.get_size() == (skins.SKIN_W * skins.SHEET_SS * len(skins.CELLS), skins.SKIN_H * skins.SHEET_SS)


@pytest.mark.parametrize('name', skins.SKINS[1:])
def test_a_character_stands_on_the_road_in_every_run_frame(name):
    """Its lowest solid pixels are on the road line, where the droid's thrust meets it, in all
    of the loop: a sheet packed off by a few pixels would run the character in the air or the street."""
    feet = [skins.skin_frame(name, 'run', f).get_bounding_rect(min_alpha=100).bottom for f in range(skins.SKIN_RUN)]
    hover = name in ('pulse', 'pixel', 'wisp')              # the three that float
    jets = 6 if name == 'stomp' else 0                       # Stomp's foot jets fire down onto it on each hop
    assert max(feet) <= skins.SKIN_AY + 2 + jets
    if not hover:
        assert min(feet) >= skins.SKIN_AY - 14 and max(feet) >= skins.SKIN_AY - 2


@pytest.mark.parametrize('name', skins.SKINS[1:])
def test_each_moment_has_a_picture_of_its_own(name):
    shots = {pg.image.tobytes(skins.skin_frame(name, key, 0), 'RGBA') for key in skins.STILLS}
    run = {pg.image.tobytes(skins.skin_frame(name, 'run', f), 'RGBA') for f in range(skins.SKIN_RUN)}
    # a loop may hold two strides (Volt's gallop) or two bobs (the hover ones): half is the floor
    assert len(shots) == len(skins.STILLS) and len(run) >= skins.SKIN_RUN // 2


def test_the_run_steps_with_the_street_so_a_planted_foot_does_not_skate():
    """One frame of the loop per SKIN_STRIDE_PX of ground: a foot on the street in the art is
    carried back at the street's own speed.  hover_phase counts the droid's frames of ground."""
    per_px = 1 / RUNNER_STRIDE_PX
    at = [skins.run_frame(px * per_px) for px in range(0, round(skins.SKIN_STRIDE_PX * skins.SKIN_RUN * 2))]
    assert at[0] == 0 and at[math.floor(skins.SKIN_STRIDE_PX)] == 0 and at[math.ceil(skins.SKIN_STRIDE_PX)] == 1
    assert at[round(skins.SKIN_STRIDE_PX * skins.SKIN_RUN) + 1] == 0           # and round the loop again
    assert set(at) == set(range(skins.SKIN_RUN))


@pytest.mark.parametrize('args, key', [
    ((True, 0, False, False), 'run'),
    ((True, 0, False, True), 'land'),
    ((False, game.PLAYER_JUMP_POWER, False, False), 'rise'),
    ((False, 0.5, False, False), 'apex'),
    ((False, 9, False, False), 'fall'),
    ((False, 9, True, False), 'dash'),
    ((True, 0, True, False), 'dash'),
])
def test_the_picture_follows_what_the_runner_is_doing(args, key):
    assert skins.skin_pose(*args) == key


def test_a_ghost_is_the_same_dash_fainter():
    solid, ghost = skins.skin_frame('courier', 'dash'), skins.skin_frame('courier', 'dash', ghost=60)
    assert ghost.get_alpha() == 60 and solid.get_alpha() in (None, 255)


# ---- choosing one ---------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    return game.Game()


def test_the_droid_is_the_default_and_settings_offers_every_character(g):
    assert game.DEFAULT_SETTINGS['character'] == 'droid'
    assert game.CHOICE_VALUES['character'] == skins.SKINS
    assert g.settings_menu.buttons['character']['text'] == 'CHARACTER: DROID'
    g.cycle_setting('character', 1)
    assert g.settings['character'] == skins.SKINS[1]
    assert g.settings_menu.buttons['character']['text'] == f'CHARACTER: {skins.SKINS[1].upper()}'


def test_the_choice_is_kept_and_one_that_is_gone_falls_back_to_the_droid(tmp_path, monkeypatch):
    save = tmp_path / 'save.json'
    monkeypatch.setattr(game, 'SAVE_FILE', str(save))
    g = game.Game()
    g.settings['character'] = 'shade'
    g._save(bank_coins=False)
    assert game.Game().settings['character'] == 'shade'
    data = json.loads(save.read_text())
    data['settings']['character'] = 'retired_one'
    save.write_text(json.dumps(data))
    assert game.Game().settings['character'] == 'droid'


def _player_box(g):
    """The runner as drawn, from the road up: a box the character fills and the droid does not paint lime."""
    g.start_game()
    g.update(1 / 60)
    g.draw()
    p = g.sim.player
    sx = int(p.world_x - g.camera.x)
    box = pg.Rect(sx - 45, int(p.y) - 80, 90, 82)
    return game.screen.subsurface(game.gfx.area(box)).copy()


def _lime(surf):
    """Pixels of Courier's delivery pack, a lime nothing in the droid's palette comes near."""
    w, h = surf.get_size()
    return sum(1 for x in range(0, w, 2) for y in range(0, h, 2)
               if (lambda c: c.g > 200 and c.r > 110 and c.r < 190 and c.b < 110)(surf.get_at((x, y))))


def test_the_run_draws_the_chosen_character_in_place_of_the_droid(g):
    assert _lime(_player_box(g)) == 0
    g.settings['character'] = 'courier'
    g._apply_settings()
    assert _lime(_player_box(g)) > 8


def test_the_build_ships_the_sheets():
    spec = open(os.path.join(ROOT, 'packaging', 'PhantomChase.spec'), encoding='utf-8').read()
    assert "(os.path.join(ROOT, 'assets', 'skins'), 'assets/skins')" in spec


def test_a_frame_can_be_drawn_big_from_the_sheet_and_not_blown_up():
    big = skins.skin_frame('volt', 'run', 3, out=(skins.SKIN_W * 2, skins.SKIN_H * 2))
    assert big.get_size() == (skins.SKIN_W * 2, skins.SKIN_H * 2)
    assert big.get_bounding_rect(min_alpha=100).height > 1.8 * skins.skin_frame('volt', 'run', 3).get_bounding_rect(min_alpha=100).height


def _settings_shot(g, name):
    g.settings['character'] = name
    g._apply_settings()
    g.open_settings(game.STATE_MENU)
    g.settings_menu.selected = 'character'
    g.draw()
    x = g.SETTING_HELP_X
    return game.screen.subsurface(game.gfx.area(pg.Rect(x - 20, 0, game.WIDTH - x + 20, game.HEIGHT))).copy()


def test_settings_shows_the_chosen_character_running_beside_the_list(g):
    assert _lime(_settings_shot(g, 'droid')) == 0
    assert _lime(_settings_shot(g, 'courier')) > 20
