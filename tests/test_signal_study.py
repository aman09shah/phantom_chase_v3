"""The statistics behind the 5.1 skill-signal study."""

import pytest

from phantom.dda.signal_study import icc1, spearman


def test_icc_is_one_when_all_variance_lies_between_players():
    assert icc1([[1, 1, 1], [5, 5, 5], [9, 9, 9]]) == pytest.approx(1.0)


def test_icc_is_negative_when_players_do_not_differ():
    # identical players: every bit of variance is within a player
    assert icc1([[1, 5, 9], [1, 5, 9], [1, 5, 9]]) == pytest.approx(-0.5)


def test_spearman_follows_rank_order_not_scale():
    assert spearman([1, 2, 3, 4], [10, 200, 3000, 40000]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
