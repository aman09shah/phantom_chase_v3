"""The painted city behind a run (phantom_chase/run_city.py): the same towers by night and by day, bright, and dark in a pit."""

import math
import random
import re
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import districts as D
from phantom_chase import run_city as R
from phantom_chase.tuning import CHUNK_WIDTH

pg = game.pygame
ROOT = Path(__file__).resolve().parents[1]
NIGHT, DAY = 0.0, 30.0                                  # a run's clock, in seconds (ParallaxBackground.draw)


def _frame(world_x, game_time):
    random.seed(4)
    surface = game.gfx.surface((game.WIDTH, game.HEIGHT))
    game.ParallaxBackground().draw(surface, world_x, 4.0, game_time=game_time, world_x=world_x)
    return pg.surfarray.array3d(surface).astype(float)


@pytest.mark.parametrize('key', sorted(R.CITIES))
@pytest.mark.parametrize('band', [spec['name'] for spec in R.BANDS])
def test_a_band_has_the_same_towers_by_day_as_by_night(key, band):
    """One fades into the other: a tower in only one of them would come and go with the sun."""
    solid = [pg.surfarray.array_alpha(R.city(key)._art()[band, when]) > 200 for when in ('night', 'day')]
    assert solid[0].mean() > 0.1 and (solid[0] != solid[1]).mean() < 0.02


def test_a_painted_district_gives_way_to_the_next_over_its_clear_first_chunks():
    start = D.DISTRICT_CHUNKS * CHUNK_WIDTH
    clear = D.BREATHER_CHUNKS * CHUNK_WIDTH
    shares = [R.share(start + clear * k / 10)[1] for k in range(10)]
    assert R.share(start - 1) == ('neon_row', 1.0) and R.share(start + clear) == (None, 0.0)
    assert shares == sorted(shares, reverse=True) and shares[0] == 1.0 and shares[-1] == pytest.approx(0.1)


@pytest.mark.parametrize('hour', (NIGHT, DAY))
def test_a_painted_city_is_no_darker_than_the_boxes_it_replaced(hour, monkeypatch):
    """The bright background is part of what the game is."""
    now = _frame(2000, hour)[:, :R.FOOT].mean()
    monkeypatch.setattr(R, 'CITIES', {})
    assert now > _frame(2000, hour)[:, :R.FOOT].mean()


@pytest.mark.parametrize('hour', (NIGHT, DAY))
def test_under_the_street_it_is_dark_for_a_pit_is_seen_through_to_it(hour):
    frame = _frame(2000, hour)
    assert frame[:, R.FOOT + 14:].mean() < 60 and frame[:, R.FOOT + 14:].mean() < frame[:, 400:R.FOOT].mean() / 1.5


def test_the_hour_is_mixed_a_slice_a_frame_and_keeps_up_with_the_sun(monkeypatch):
    """A whole piece in one frame was a dropped frame, some fifty times in every run's first 300 m."""
    city, mixed = R.RunCity('neon_row'), []
    monkeypatch.setattr(city, '_mixed', lambda *a, _m=city._mixed: (mixed.append(a), _m(*a))[1])
    city._hour(0.0)
    for frame in range(1, 1351):                        # the sun is up in 22.5 s
        mixed.clear()
        day = (math.sin((frame / 1350 - 0.5) * math.pi) + 1) / 2
        city._hour(day)
        assert len(mixed) <= 1, frame
        assert all(abs(at - R.STEPS * day) < R.FAR_OUT for at, _ in city._now.values()), frame
    city._hour(0.0)                                     # another run, another hour: all of it at once
    assert {at for at, _ in city._now.values()} == {0}


def test_the_slices_of_a_piece_make_the_whole_picture():
    city = R.RunCity('neon_row')
    whole = city._art()['near', 'day']
    surface = pg.Surface(whole.get_size(), pg.SRCALPHA)
    city._tiled(surface, city._hour(1.0)['near'], 0, 0)
    assert (pg.surfarray.array_alpha(surface) == pg.surfarray.array_alpha(whole)).all()


def test_two_cities_meeting_are_not_both_redrawn_on_every_frame(monkeypatch):
    """At full size that took longer than a frame lasts for the three seconds of it."""
    background, surface, drawn = game.ParallaxBackground(), game.gfx.surface((game.WIDTH, game.HEIGHT)), []
    monkeypatch.setattr(background, '_draw_plain', lambda *a, _d=background._draw_plain: (drawn.append('plain'), _d(*a)))
    monkeypatch.setattr(R.RunCity, 'draw', lambda *a, _d=R.RunCity.draw: (drawn.append('painted'), _d(*a)))
    start = D.DISTRICT_CHUNKS * CHUNK_WIDTH
    background.draw(surface, start - 400, 4.0, game_time=DAY, world_x=start - 400)
    drawn.clear()
    for x in range(start + 400, start + 440, 8):
        background.draw(surface, x, 4.0, game_time=DAY, world_x=x)
    assert drawn == ['plain', 'painted'] + ['painted', 'plain', 'painted', 'plain']     # both only on the first


def test_the_next_districts_landmarks_come_up_behind_the_painted_towers(monkeypatch):
    """The road ahead is seen before it is reached, from a painted district as from any other."""
    end = D.DISTRICT_CHUNKS * CHUNK_WIDTH
    seen = []
    for name, recipe in list(R.skyline.RECIPES.items()):
        monkeypatch.setitem(R.skyline.RECIPES, name, lambda *a, _n=name, _r=recipe: (seen.append(_n), _r(*a)))
    background, screen = game.ParallaxBackground(), game.gfx.surface((game.WIDTH, game.HEIGHT))
    background.draw(screen, 0, 4.0, game_time=DAY, world_x=0)      # the first packs the boxes too
    seen.clear()
    background.draw(screen, end - 1000, 4.0, game_time=DAY, world_x=end - 1000)
    assert set(seen) == {D.of_chunk(D.DISTRICT_CHUNKS).skyline}
    seen.clear()
    background.draw(screen, 2000, 4.0, game_time=DAY, world_x=2000)
    assert not seen                                     # its own are the painted towers


def test_the_boxes_are_packed_for_the_screen_before_the_run_reaches_them(monkeypatch):
    """The first draw of them onto any surface takes about three frames at full size: a hitch in the middle of the street."""
    background, screen, onto = game.ParallaxBackground(), game.gfx.surface((game.WIDTH, game.HEIGHT)), []
    monkeypatch.setattr(background, '_draw_plain', lambda s, *a, _d=background._draw_plain: (onto.append(s), _d(s, *a)))
    start = D.DISTRICT_CHUNKS * CHUNK_WIDTH
    background.draw(screen, 0, 4.0, game_time=NIGHT, world_x=0)
    assert len(onto) == 1
    for x in (100, start + 400, start + 408, start + 416, start + 9000):
        background.draw(screen, x, 4.0, game_time=NIGHT, world_x=x)
    assert len(onto) > 2 and all(s is screen for s in onto)


def test_drawing_it_leaves_the_worlds_dice_alone():
    background, surface = game.ParallaxBackground(), game.gfx.surface((game.WIDTH, game.HEIGHT))
    before = random.getstate()
    for hour in (NIGHT, 11.0, DAY):
        background.draw(surface, 900, 4.0, game_time=hour, world_x=900)
    assert random.getstate() == before


def test_what_the_game_loads_is_in_the_build():
    """An asset folder left out of the spec is found only by whoever installs it."""
    spec = (ROOT / 'packaging' / 'PhantomChase.spec').read_text(encoding='utf-8')
    packed = set(re.findall(r"ROOT, 'assets', '(\w+)'\)", spec))
    assert {p.name for p in (ROOT / 'assets').iterdir() if p.is_dir()} <= packed
