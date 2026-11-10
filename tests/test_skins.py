"""Characters: other bodies for the runner, looks only.

Each is modelled and animated in Blender (tools/skins/) and baked to one sheet in assets/skins:
a row each for the run loop, the jump and the dash, every frame of them.  Same hitbox, same
moves, same numbers -- the droid stays the default and a player picks another in SETTINGS.
"""

import itertools
import json
import math
import os
import re

import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom_chase import skins
from phantom_chase.paths import resource

pg = game.pygame
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_droid_comes_first_and_every_other_character_has_its_sheet():
    assert skins.SKINS[0] == 'droid'
    cols = max(n for _, n in skins.ROWS)
    for name in skins.SKINS[1:]:
        sheet = pg.image.load(resource('assets', 'skins', name + '.png'))
        assert sheet.get_size() == (skins.SKIN_W * skins.SHEET_SS * cols, skins.SKIN_H * skins.SHEET_SS * len(skins.ROWS))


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
def test_every_frame_of_each_row_is_drawn(name):
    """The jump and the dash were five stills: a rise held for 15 ticks, then a fall for 16."""
    for row, n in skins.ROWS:
        pics = {pg.image.tobytes(skins.skin_frame(name, row, f), 'RGBA') for f in range(n)}
        # a loop may hold two bobs (the hover ones): half is the floor
        assert len(pics) >= n // 2, row


def _blender_constant(file, name):
    src = open(os.path.join(ROOT, 'tools', 'skins', file), encoding='utf-8').read()
    return float(re.search(rf'^{name} = ([0-9.]+)', src, re.M).group(1))


def test_the_game_steps_the_loop_by_the_stance_the_art_was_baked_with():
    assert skins.SKIN_STRIDE_PX == pytest.approx(_blender_constant('chars_street.py', 'STANCE') * _blender_constant('pack_skins.py', 'UNIT'))


TOP_PACE = game.BASE_SCROLL_SPEED * (1 + game.SPEED_RAMP_MAX) * game.FULL_SPEED_MULT


@pytest.mark.parametrize('pace', [game.BASE_SCROLL_SPEED, game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT, TOP_PACE])
def test_the_legs_turn_at_a_runner_s_cadence(pace):
    """Courier ran ten steps a second: the loop was turned to keep a planted foot on the street
    at a stance of 3.4 px a frame, and skipped every other frame doing it."""
    frames_a_tick = skins.stride_step(pace)
    steps_a_second = 2 * frames_a_tick * game.FPS / skins.SKIN_RUN
    assert 3.0 <= steps_a_second <= 6.5      # a jog held back, up to a sprint
    assert frames_a_tick <= skins.CADENCE_MAX <= 1.5


def test_at_the_starting_pace_a_planted_foot_keeps_its_grip():
    pace = game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT
    assert skins.stride_step(pace) == pytest.approx(pace / skins.SKIN_STRIDE_PX)


def _jump_cells(power):
    vy, cells = power, []
    while vy < -power:
        cells.append(skins.skin_cell(False, vy, 0, 0, 0, 0.0, launch=power))
        vy += game.GRAVITY
    return cells


@pytest.mark.parametrize('power', [game.PLAYER_JUMP_POWER, game.PLAYER_JUMP_POWER * game.DOUBLE_JUMP_MULT, game.LAUNCH_POWER])
def test_a_jump_moves_through_its_frames_from_rise_to_fall(power):
    cells = _jump_cells(power)
    rows, frames = {r for r, _ in cells}, [f for _, f in cells]
    assert rows == {'jump'}
    assert frames == sorted(frames) and frames[-1] - frames[0] >= 15
    held = max(sum(1 for _ in grp) for _, grp in itertools.groupby(frames))
    even = math.ceil(len(frames) / (skins.JUMP_AIR[1] - skins.JUMP_AIR[0] + 1))
    assert held <= even + 1                # it was a single still for 15 ticks of the rise
    # (and a vent's launch, faster than any jump, held the rise and then the fall for 16 and 12)


def test_a_landing_plays_out_and_a_dash_surges_then_recovers():
    land = [skins.skin_cell(True, 0, 0, 0, k, 0.0) for k in range(7, 0, -1)]
    surge = [skins.skin_cell(True, 0, t, 0, 0, 0.0) for t in range(game.DASH_DURATION, 0, -1)]
    out = [skins.skin_cell(True, 0, 0, e, 0, 0.0) for e in range(game.DASH_EASE_FRAMES, 0, -1)]
    for cells, row in ((land, 'jump'), (surge, 'dash'), (out, 'dash')):
        assert {r for r, _ in cells} == {row}
        assert [f for _, f in cells] == sorted(f for _, f in cells) and len({f for _, f in cells}) >= 5
    assert land[0][1] > _jump_cells(game.PLAYER_JUMP_POWER)[-1][1]
    assert out[0][1] > surge[-1][1]
    assert skins.skin_cell(True, 0, 0, 0, 0, 37.6) == ('run', 37 % skins.SKIN_RUN)


@pytest.mark.parametrize('name', skins.SKINS[1:])
def test_the_run_picks_up_from_the_landing_pose(name):
    """The landing still popped back to wherever the loop happened to be."""
    def silhouette(row, f):
        return pg.mask.from_surface(skins.skin_frame(name, row, f), 100)
    land = silhouette('jump', skins.SKIN_JUMP - 1)
    k = skins.resume_frame(name, 'land')
    best = max(range(skins.SKIN_RUN), key=lambda f: land.overlap_area(silhouette('run', f), (0, 0)))
    assert k == best


def test_a_run_lands_into_the_loop_where_the_landing_left_off(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    g = game.Game()
    g.start_game()
    p = g.sim.player
    p.character = 'courier'
    p.vy, p.on_ground, p.y = 0, False, p.y - 30
    for _ in range(120):
        g.sim.step(1 / 60, NO_KEYS)
        if p.on_ground and p.land_squash == 0:
            break
    assert p.on_ground and p.land_squash == 0
    assert int(p.stride) % skins.SKIN_RUN == skins.resume_frame('courier', 'land')


def test_a_ghost_is_the_same_dash_fainter():
    solid, ghost = skins.skin_frame('courier', 'dash'), skins.skin_frame('courier', 'dash', ghost=60)
    assert ghost.get_alpha() == 60 and solid.get_alpha() in (None, 255)


# ---- choosing one ---------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    return game.Game()


def test_the_droid_is_the_default_and_settings_offers_every_character_earned(g):
    assert game.DEFAULT_SETTINGS['character'] == 'droid'
    assert game.CHOICE_VALUES['character'] == skins.SKINS
    g.characters_all = True                                  # the roster earned (tests/test_unlocks.py)
    assert g.settings_menu.buttons['character']['text'] == 'CHARACTER: DROID'
    g.cycle_setting('character', 1)
    assert g.settings['character'] == skins.SKINS[1]
    assert g.settings_menu.buttons['character']['text'] == f'CHARACTER: {skins.SKINS[1].upper()}'


def test_the_choice_is_kept_and_one_that_is_gone_falls_back_to_the_droid(tmp_path, monkeypatch):
    save = tmp_path / 'save.json'
    monkeypatch.setattr(game, 'SAVE_FILE', str(save))
    g = game.Game()
    g.characters_all = True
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
    g.characters_all = True
    g.settings['character'] = 'courier'
    g._apply_settings()
    assert _lime(_player_box(g)) > 8


def test_the_build_ships_the_sheets():
    spec = open(os.path.join(ROOT, 'packaging', 'PhantomChase.spec'), encoding='utf-8').read()
    assert "(os.path.join(ROOT, 'assets', 'skins'), 'assets/skins')" in spec


def test_a_frame_can_be_drawn_big_from_the_sheet_and_not_blown_up():
    big = skins.skin_frame('shade', 'run', 3, out=(skins.SKIN_W * 2, skins.SKIN_H * 2))
    assert big.get_size() == (skins.SKIN_W * 2, skins.SKIN_H * 2)
    assert big.get_bounding_rect(min_alpha=100).height > 1.8 * skins.skin_frame('shade', 'run', 3).get_bounding_rect(min_alpha=100).height


def _settings_shot(g, name):
    g.characters_all = True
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


def _under_the_feet(g, character):
    g.start_game()
    p = g.sim.player
    p.character = character
    p.on_ground, p.vy, p.y = False, 6, p.y - 60
    g.draw()
    sx = int(p.world_x - g.camera.x)
    box = pg.Rect(sx - 20, int(p.y) + 2, 40, 14)
    shot = game.screen.subsurface(game.gfx.area(box)).copy()
    w, h = shot.get_size()
    return sum(1 for x in range(w) for y in range(h)
               if (lambda c: c.r > c.g + 60 and c.b > c.g + 30)(shot.get_at((x, y))))


def test_a_character_falls_without_the_droid_s_exhaust_under_it(g):
    """The droid's falling jets drew beneath a character's feet, out of nothing."""
    assert _under_the_feet(g, 'droid') > 0
    assert _under_the_feet(g, 'courier') == 0


def test_volt_is_retired_and_a_save_wearing_it_runs_the_droid(tmp_path, monkeypatch):
    """Aman, after playing the eight: the dog goes, the rest stay."""
    assert 'volt' not in skins.SKINS
    assert not os.path.exists(os.path.join(ROOT, 'assets', 'skins', 'volt.png'))
    save = tmp_path / 'save.json'
    monkeypatch.setattr(game, 'SAVE_FILE', str(save))
    g = game.Game()
    g._save(bank_coins=False)
    data = json.loads(save.read_text())
    data['settings']['character'] = 'volt'
    save.write_text(json.dumps(data))
    assert game.Game().settings['character'] == 'droid'
