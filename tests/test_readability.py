"""The player has to be the easiest thing on the screen to find.

Two things worked against that.  Half of every run rendered neon against a
daylight sky, and the landmarks on the horizon were lit in the district's own
neon at full strength -- the same cyan as the platform edges and the droid.
"""

import pytest

from phantom_chase import districts, skyline


def _value(colour):
    """Roughly how bright a colour reads, which is what the neon has to beat."""
    r, g, b = colour[:3]
    return 0.299 * r + 0.587 * g + 0.114 * b


# ---- the sky -----------------------------------------------------------------

@pytest.mark.parametrize("district", districts.DISTRICTS, ids=lambda d: d.key)
def test_no_district_turns_the_sky_brighter_than_its_own_neon(district):
    """Cyan platform edges on a light mauve sky is the frame this prevents."""
    for colour in district.day:
        assert _value(colour) < _value(district.edge) * 0.6


@pytest.mark.parametrize("district", districts.DISTRICTS, ids=lambda d: d.key)
def test_day_is_still_lighter_than_night(district):
    """Dimmer, not abolished: the cycle still has somewhere to go."""
    assert _value(district.day[0]) > _value(district.night[0])
    assert _value(district.day[1]) > _value(district.night[1])


def test_the_dim_keeps_the_authored_hue():
    """It is one multiplier, so a sky stays the colour it was drawn as."""
    noon = ((64, 104, 150), (118, 146, 148))
    dim = districts.dusk(noon)
    for bright, dark in zip(noon, dim, strict=True):
        assert _value(dark) == pytest.approx(_value(bright) * districts.DAY_DIM, rel=0.02)
        assert dark.index(max(dark)) == bright.index(max(bright))      # same channel leads


def test_the_sky_a_district_is_drawn_with_is_the_one_in_its_table():
    """Nothing dims it a second time on the way to the screen."""
    first = districts.DISTRICTS[0]
    assert districts.sky(0) == (first.night, first.day)


# ---- the horizon --------------------------------------------------------------

@pytest.mark.parametrize("district", districts.DISTRICTS, ids=lambda d: d.key)
def test_a_landmark_is_never_as_bright_as_the_thing_the_player_controls(district):
    """The droid is a twenty-fifth of the screen high; the sign-masts were not."""
    pal = skyline._palette(district)
    assert _value(pal.lamp) < _value(district.edge) * 0.75
    assert _value(pal.rim) < _value(pal.lamp)


@pytest.mark.parametrize("district", districts.DISTRICTS, ids=lambda d: d.key)
def test_a_landmark_still_wears_its_districts_colour(district):
    """Pulled back toward the stone, not drained of it: the horizon still says where you are."""
    body, lamp, edge = (38, 30, 58), skyline._palette(district).lamp, district.edge
    assert lamp != body
    assert max(abs(a - b) for a, b in zip(lamp, edge, strict=True)) < 200
