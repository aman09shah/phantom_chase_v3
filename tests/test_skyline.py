"""The horizon: each district's own landmarks, and the district change you see coming."""

import random

import numpy as np
import pytest

from phantom.headless import game
from phantom_chase import districts as D
from phantom_chase import skyline as S

pg = game.pygame
BOUND = 2 * D.DISTRICT_CHUNKS * game.CHUNK_WIDTH        # where The Foundry starts
MID = (D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH        # deep inside The Stacks


def _frame(world_x, cam_x=None, t=4.0):
    surface = game.gfx.surface((game.WIDTH, game.HEIGHT), pg.SRCALPHA)
    S.draw(surface, world_x if cam_x is None else cam_x, world_x, t)
    return surface


def test_every_district_brings_its_own_landmarks():
    """Five districts, five horizons.  Sharing one would be the thing this fixes."""
    named = [d.skyline for d in D.DISTRICTS]
    assert all(name in S.RECIPES for name in named)
    assert len(set(named)) == len(D.DISTRICTS)
    assert set(named) == set(S.RECIPES)                  # and no recipe nothing uses


def test_a_landmark_stays_where_it_was_as_the_camera_goes_past():
    """A slot is pinned to a place in the world, not to the screen.

    This is what lets the skyline change district without a crossfade: if a slot's
    district or height were read off the camera, every landmark would restyle itself
    as the run went on and the horizon would crawl.
    """
    first = {round(x + 1234 * S.PAR, 3): (h, d.key)
             for x, h, d, _ in S.slots(1234, MID)}
    for advance in (300, 1000, 5000):
        for x, h, d, _ in S.slots(1234 + advance, MID + advance):
            key = round(x + (1234 + advance) * S.PAR, 3)
            if key in first:
                assert first[key] == (h, d.key), (advance, key)


def test_the_next_district_comes_up_over_the_horizon_before_the_road_reaches_it():
    """Standing on the boundary, the far half of the city is already the new district."""
    on_it = S.slots(BOUND, BOUND)
    ahead = {d.key for x, _, d, _ in on_it if x > game.WIDTH * 0.75}
    behind = {d.key for x, _, d, _ in on_it if x < game.WIDTH * 0.25}
    assert ahead == {"foundry"} and behind == {"stacks"}
    # ...and once the run is well inside, the whole horizon is the one district
    for offset in (-9000, 9000):
        assert {d.key for _, _, d, _ in S.slots(BOUND + offset, BOUND + offset)} == \
            {D.of_chunk(D.chunk_at(BOUND + offset)).key}


def test_drawing_the_skyline_leaves_the_world_stream_untouched():
    """The promise in ``phantom.seeding``: a rendered run and a headless one agree.

    The shapes come out of a hash of the slot index for exactly this reason -- a
    generator seeded from ``random`` would reshape every level drawn after the first
    frame.
    """
    before = random.getstate()
    for district in D.DISTRICTS:
        _frame((D.DISTRICTS.index(district) * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH)
    assert random.getstate() == before


def test_the_same_stretch_of_city_looks_the_same_every_time_you_pass_it():
    assert pg.image.tobytes(_frame(MID), "RGBA") == pg.image.tobytes(_frame(MID), "RGBA")


@pytest.mark.parametrize("district", D.DISTRICTS, ids=[d.key for d in D.DISTRICTS])
def test_nothing_stands_above_the_ceiling_or_hangs_below_the_base(district):
    """The ceiling is what the district's cast is faded in over, so it has to hold.

    Below the base is the other half of it: these stand *behind* the near buildings,
    and anything reaching past their feet would come out in front of the road.
    """
    world_x = (D.DISTRICTS.index(district) * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH
    assert D.of_chunk(D.chunk_at(world_x)) is district
    for t in (0.0, 1.7, 3.4, 5.1):
        box = _frame(world_x, t=t).get_bounding_rect(min_alpha=20)
        assert box.top >= S.CEILING, (district.key, t, box.top)
        assert box.bottom <= S.BASE + 2, (district.key, t, box.bottom)


def test_the_ceiling_is_not_slack():
    """Something has to reach nearly to it, or the cast is being faded over dead sky."""
    tops = []
    for n, district in enumerate(D.DISTRICTS):
        world_x = (n * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH
        tops.append(min(_frame(world_x, cam_x=world_x + k * 700).get_bounding_rect(min_alpha=20).top
                        for k in range(6)))
    assert min(tops) < S.CEILING + 40, tops


def test_the_five_horizons_do_not_look_alike():
    shots = {d.key: pg.image.tobytes(
        _frame((n * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH), "RGBA")
        for n, d in enumerate(D.DISTRICTS)}
    assert len(set(shots.values())) == len(D.DISTRICTS)


def test_the_horizon_is_alive():
    """Lights blink and the Foundry smokes: a still horizon is a painted backdrop."""
    for n, district in enumerate(D.DISTRICTS):
        world_x = (n * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH
        frames = {pg.image.tobytes(_frame(world_x, t=t), "RGBA") for t in (0.0, 0.9, 1.8, 2.7)}
        assert len(frames) > 1, district.key


def test_the_district_cast_reaches_the_landmarks_without_drawing_a_line_in_the_sky():
    """The cast has to cover a chimney standing in clear sky, and squaring it off there
    ruled a hard edge straight across the Foundry's sunset.  It fades in instead.

    Measured as the smallest change any column makes from one row to the next: a
    landmark's own edges move one column at a time, but a band edge moves all of them.
    """
    random.seed(4)
    background = game.ParallaxBackground()
    surface = game.gfx.surface((game.WIDTH, game.HEIGHT))
    world_x = (2 * D.DISTRICT_CHUNKS + 9) * game.CHUNK_WIDTH        # The Foundry, tint 55
    assert D.of_chunk(D.chunk_at(world_x)).tint[3] > 0
    background.draw(surface, world_x, 4.0, game_time=0.0, world_x=world_x)

    rgb = pg.surfarray.array3d(surface).astype(int)
    band = rgb[:, S.CEILING - 12:game.HEIGHT // 2 + 60, :]
    step = np.abs(np.diff(band, axis=1)).max(axis=2)                # per column, per row pair
    assert step.min(axis=0).max() <= 2, int(step.min(axis=0).max())
