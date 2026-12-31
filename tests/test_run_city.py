"""The painted city behind a run (phantom_chase/run_city.py): the same towers by night and by day, bright, dark in a pit, and the
next district's seen before it is reached."""

import json
import math
import random
import re
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import districts as D
from phantom_chase import run_city as R

pg = game.pygame
ROOT = Path(__file__).resolve().parents[1]
NIGHT, DAY = 0.0, 30.0                                  # a run's clock, in seconds (ParallaxBackground.draw)
CITIES = [d.key for d in D.DISTRICTS]
# How bright each district's sky and buildings were, night and day, when they were boxes (31 December)
WAS = {'neon_row': (22.7, 83.5), 'stacks': (32.5, 95.1), 'foundry': (29.2, 90.6), 'skyway': (29.2, 96.2), 'blackout': (9.2, 46.8)}
MIDDLE = game.WIDTH / 2


def _screen():
    return game.gfx.surface((game.WIDTH, game.HEIGHT))


def _frame(cam_x, game_time):
    surface = _screen()
    game.ParallaxBackground().draw(surface, cam_x, 4.0, game_time=game_time)
    return pg.surfarray.array3d(surface).astype(float)


@pytest.mark.parametrize('key', CITIES)
def test_every_band_has_the_same_towers_by_day_as_by_night(key):
    """One fades into the other: a tower in only one of them would come and go with the sun."""
    for spec in R.BANDS:
        piece = R.Piece(key, spec['name'], 0)
        solid = [pg.surfarray.array_alpha(piece.hours[when]) > 200 for when in ('night', 'day')]
        assert solid[0].mean() > 0.08 and (solid[0] != solid[1]).mean() < 0.02, spec['name']


@pytest.mark.parametrize('n', range(len(CITIES)))
def test_a_painted_city_is_no_darker_than_the_boxes_it_replaced_and_dark_under_the_street(n):
    """The bright background is part of what the game is; and a pit is seen through to what is under the street."""
    for hour, was in zip((NIGHT, DAY), WAS[CITIES[n]]):
        frame = _frame(n * R.DISTRICT_PX + 7000 - MIDDLE, hour)
        assert frame[:, :R.FOOT].mean() > was
        under = frame[:, R.FOOT + 14:].mean()
        assert under < 60 and under < frame[:, 400:R.FOOT].mean() / 1.5


def test_the_next_districts_towers_come_up_before_the_road_reaches_it_and_the_last_ones_go_by():
    end = R.DISTRICT_PX - MIDDLE                        # the camera, with the border in the middle of the screen
    def seen(cam):
        return {(n, name) for n, name, _, _ in R.RunCity._seen(cam)}
    assert seen(end - 6000) == {(0, 'mid'), (0, 'near')}
    assert seen(end - 1500) == {(0, 'mid'), (0, 'near'), (1, 'mid'), (1, 'near')}
    assert (0, 'mid') in seen(end + 2500) and seen(end + 6000) == {(1, 'mid'), (1, 'near')}
    assert R.RunCity._back(end - 1)[:2] == (0, None) and R.RunCity._back(end + 10)[:2] == (1, 0)
    assert R.RunCity._back(end + D.BREATHER_CHUNKS * R.CHUNK_WIDTH)[:2] == (1, None)


@pytest.mark.parametrize('name', R.FRONT)
def test_no_tower_is_cut_where_two_cities_meet(name):
    spec = next(s for s in R.BANDS if s['name'] == name)
    for n in range(1, 10):                              # twice round the districts
        at = (R.stands_at(n, name) - R.stands_at(n - 1, name)) % spec['tile']
        band = R.Piece(R.district(n - 1), name, 0).hours['night']
        k = game.gfx.scale
        x, y = round(at * k) % band.get_width(), round((R.FOOT - 9 - spec['top']) * k)
        assert band.get_at((x, y)).a < 128, (n, R.district(n - 1))


def test_what_is_coming_is_loaded_before_it_is_needed_and_what_has_gone_is_let_go(monkeypatch):
    """Loading a piece takes longer than a frame: on the thread, or the road stutters at every district."""
    import threading
    here, made = threading.current_thread(), []
    was = R.Piece.__init__
    def noted(self, key, name, step):
        made.append((key, name, threading.current_thread() is here))
        was(self, key, name, step)
    monkeypatch.setattr(R.Piece, '__init__', noted)
    city, screen = R.RunCity(), _screen()
    city.draw(screen, 0, 4.0, 0.0)
    assert {(key, waited) for key, _, waited in made} == {('neon_row', True)}
    made.clear()
    most = 0
    for cam in range(0, 2 * R.DISTRICT_PX, 200):
        city.draw(screen, cam, 4.0, 0.0)
        for piece in city.pieces.values():
            if not isinstance(piece, R.Piece):
                piece.result()                          # the thread has seconds; this test has none
        most = max(most, len(city.pieces))
    assert {(key, waited) for key, _, waited in made} == {('stacks', False), ('foundry', False)}
    assert len(made) == 10 and most <= 10
    assert {key for key, _ in city.pieces} <= {'stacks', 'foundry'}


def test_the_hour_is_mixed_a_slice_a_frame_and_keeps_up_with_the_sun(monkeypatch):
    """A whole piece in one frame was a dropped frame, some fifty times in every run's first 300 m.  Two cities are held here,
    as they are around a border."""
    city, screen, mixed = R.RunCity(), _screen(), []
    was = R.Piece._mixed
    cam = R.DISTRICT_PX - MIDDLE - 300
    city.draw(screen, cam, 4.0, 0.0)
    city.pieces = {k: v if isinstance(v, R.Piece) else v.result() for k, v in city.pieces.items()}
    assert len(city.pieces) == 10
    monkeypatch.setattr(R.Piece, '_mixed', lambda *a: (mixed.append(a), was(*a))[1])
    for frame in range(1, 1351):                        # the sun is up in 22.5 s
        mixed.clear()
        step = round(R.STEPS * (math.sin((frame / 1350 - 0.5) * math.pi) + 1) / 2)
        city._hour(step)
        assert len(mixed) <= 1 and all(abs(p.step - step) <= R.FAR_OUT * 0.6 for p in city.pieces.values()), frame
    city._hour(0)                                       # another run, another hour: all of it at once
    assert {p.step for p in city.pieces.values()} == {0}


def test_a_band_is_drawn_whole_and_only_between_its_edges():
    piece = R.Piece('stacks', 'near', 0)
    whole = piece.hours['night']
    surface = pg.Surface(whole.get_size(), pg.SRCALPHA)
    piece.draw(surface, 0, 0)
    assert (pg.surfarray.array_alpha(surface) == pg.surfarray.array_alpha(whole)).all()
    for x in (-5000, -700, 0):                          # from anywhere, it covers what it was asked to and no more
        surface.fill((0, 0, 0, 0))
        piece.draw(surface, x, 0, 300, 900)
        a = pg.surfarray.array_alpha(surface)
        assert a[300:900].any() and not a[:300].any() and not a[900:].any()


def test_drawing_it_leaves_the_worlds_dice_alone():
    background, surface = game.ParallaxBackground(), _screen()
    before = random.getstate()
    for hour in (NIGHT, 11.0, DAY):
        background.draw(surface, 900, 4.0, game_time=hour)
    assert random.getstate() == before


def test_what_the_game_loads_is_in_the_build():
    """An asset folder left out of the spec is found only by whoever installs it; and every district needs its city."""
    spec = (ROOT / 'packaging' / 'PhantomChase.spec').read_text(encoding='utf-8')
    packed = set(re.findall(r"ROOT, 'assets', '(\w+)'\)", spec))
    assert {p.name for p in (ROOT / 'assets').iterdir() if p.is_dir()} <= packed
    for key in CITIES:
        plan = json.loads((ROOT / 'assets' / 'city' / key / 'city.json').read_text(encoding='utf-8'))
        assert all(plan['gaps'][name] for name in R.FRONT)
