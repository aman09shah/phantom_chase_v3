"""Easing curves and keyframe tracks: what the intro's motion is made of."""

import pytest

from phantom_chase import anim

EASES = [anim.linear, anim.in_quad, anim.out_quad, anim.in_cubic, anim.out_cubic, anim.in_out_cubic,
         anim.out_expo, anim.out_back]


@pytest.mark.parametrize("ease", EASES, ids=lambda e: e.__name__)
def test_every_ease_starts_at_nothing_and_arrives(ease):
    assert ease(0.0) == pytest.approx(0.0, abs=1e-3)
    assert ease(1.0) == pytest.approx(1.0, abs=1e-3)


def test_out_back_overshoots_before_it_settles():
    assert max(anim.out_back(k / 100) for k in range(101)) > 1.05


def test_a_track_holds_its_ends_and_eases_between_keys():
    tr = anim.Track((1.0, 10.0), (2.0, 20.0, anim.in_quad))
    assert tr(0.0) == 10.0 and tr(5.0) == 20.0
    assert tr(1.5) == pytest.approx(12.5)                  # a quarter of the way: in_quad(0.5)


def test_a_track_moves_tuples_together():
    tr = anim.Track((0.0, (0.0, 100.0)), (1.0, (10.0, 0.0)))
    assert tr(0.5) == pytest.approx((5.0, 50.0))


def test_keys_must_be_in_order():
    with pytest.raises(ValueError):
        anim.Track((2.0, 0.0), (1.0, 1.0))


def test_window_runs_zero_to_one_and_clamps():
    assert anim.window(0.5, 1.0, 2.0) == 0.0
    assert anim.window(1.5, 1.0, 2.0) == pytest.approx(0.5)
    assert anim.window(9.0, 1.0, 2.0) == 1.0
