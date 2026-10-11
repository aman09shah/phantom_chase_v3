"""Roadmap 2.6 — the statistics, checked against values worked out by hand.

A significance test that is quietly wrong is worse than none: it converts a
guess into a number the report will present as evidence. Every case here has an
expected value derived independently of the implementation.
"""

import pytest

from phantom import stats


# ---- ranking --------------------------------------------------------------

def test_ties_share_their_average_rank():
    import numpy as np
    ranks = stats._average_ranks(np.array([1.0, 1.0, 2.0]))
    assert list(ranks) == [1.5, 1.5, 3.0]


def test_ranks_are_one_based_and_complete():
    import numpy as np
    ranks = stats._average_ranks(np.array([30.0, 10.0, 20.0]))
    assert list(ranks) == [3.0, 1.0, 2.0]


# ---- Mann-Whitney U -------------------------------------------------------

def test_u_statistic_for_perfect_separation():
    """a = [1,2,3,4] ranks 1-4, so R_a = 10 and U_a = 10 - 4*5/2 = 0."""
    result = stats.mann_whitney_u([1, 2, 3, 4], [5, 6, 7, 8])
    assert result["u_a"] == 0.0
    assert result["u_b"] == 16.0


def test_u_statistic_with_ties_worked_by_hand():
    """a=[1,2,3] b=[2,3,4]: pooled ranks 1, 2.5, 2.5, 4.5, 4.5, 6.

    R_a = 1 + 2.5 + 4.5 = 8, so U_a = 8 - 3*4/2 = 2 and U_b = 9 - 2 = 7.
    """
    result = stats.mann_whitney_u([1, 2, 3], [2, 3, 4])
    assert result["u_a"] == 2.0
    assert result["u_b"] == 7.0


def test_u_statistics_sum_to_the_product_of_sizes():
    result = stats.mann_whitney_u([4, 8, 15, 16], [23, 42, 1])
    assert result["u_a"] + result["u_b"] == 4 * 3


def test_identical_samples_are_not_significant():
    sample = list(range(30))
    assert stats.mann_whitney_u(sample, sample)["p_value"] > 0.9


def test_well_separated_samples_are_significant():
    a = list(range(0, 30))
    b = list(range(100, 130))
    assert stats.mann_whitney_u(a, b)["p_value"] < 0.001


def test_all_values_tied_is_reported_as_no_difference():
    result = stats.mann_whitney_u([5.0] * 10, [5.0] * 10)
    assert result["p_value"] == 1.0


# ---- Cliff's delta --------------------------------------------------------

def test_delta_is_minus_one_when_a_is_wholly_below_b():
    assert stats.cliffs_delta([1, 2, 3], [4, 5, 6])["delta"] == -1.0


def test_delta_is_plus_one_when_a_is_wholly_above_b():
    assert stats.cliffs_delta([4, 5, 6], [1, 2, 3])["delta"] == 1.0


def test_delta_is_zero_for_identical_samples():
    sample = [1, 2, 3, 4]
    assert stats.cliffs_delta(sample, sample)["delta"] == 0.0


@pytest.mark.parametrize("delta_target,expected", [
    (0.0, "negligible"), (0.2, "small"), (0.4, "medium"), (1.0, "large"),
])
def test_magnitude_labels_follow_romano_thresholds(delta_target, expected):
    """Construct samples with a known delta by controlling the overlap."""
    n = 100
    above = int(round((delta_target + 1) / 2 * n))
    a = [1.0] * n
    b = [0.0] * above + [2.0] * (n - above)
    result = stats.cliffs_delta(a, b)
    assert result["delta"] == pytest.approx(delta_target, abs=0.02)
    assert result["magnitude"] == expected


# ---- bootstrap ------------------------------------------------------------

def test_bootstrap_of_a_constant_sample_has_zero_width():
    assert stats.bootstrap_ci([7.0] * 20) == (7.0, 7.0)


def test_bootstrap_interval_brackets_the_mean():
    values = [10, 12, 11, 13, 9, 14, 10, 12]
    low, high = stats.bootstrap_ci(values, resamples=2000, seed=1)
    assert low < sum(values) / len(values) < high


def test_bootstrap_narrows_as_the_sample_grows():
    import numpy as np
    rng = np.random.default_rng(0)
    small = rng.normal(0, 1, 20).tolist()
    large = rng.normal(0, 1, 2000).tolist()

    def width(v):
        low, high = stats.bootstrap_ci(v, resamples=2000, seed=2)
        return high - low

    assert width(large) < width(small)


def test_difference_interval_excludes_zero_for_separated_samples():
    low, high = stats.bootstrap_diff_ci(list(range(100, 130)), list(range(0, 30)),
                                        resamples=2000, seed=3)
    assert low > 0


def test_difference_interval_includes_zero_for_identical_samples():
    sample = list(range(40))
    low, high = stats.bootstrap_diff_ci(sample, sample, resamples=2000, seed=4)
    assert low <= 0 <= high


# ---- permutation test -----------------------------------------------------

def test_permutation_p_value_is_never_zero_or_above_one():
    result = stats.permutation_test(list(range(0, 20)), list(range(1000, 1020)),
                                    resamples=200, seed=5)
    assert 0.0 < result["p_value"] <= 1.0


def test_permutation_detects_a_real_difference():
    result = stats.permutation_test(list(range(100, 130)), list(range(0, 30)),
                                    resamples=2000, seed=6)
    assert result["p_value"] < 0.01
    assert result["difference"] == pytest.approx(100.0)


def test_permutation_finds_nothing_in_identical_samples():
    sample = list(range(40))
    result = stats.permutation_test(sample, sample, resamples=1000, seed=7)
    assert result["p_value"] > 0.9
    assert result["difference"] == 0.0


def test_permutation_is_reproducible_from_its_seed():
    a, b = list(range(20)), list(range(5, 25))
    first = stats.permutation_test(a, b, resamples=500, seed=11)
    again = stats.permutation_test(a, b, resamples=500, seed=11)
    different = stats.permutation_test(a, b, resamples=500, seed=12)
    assert first == again
    assert first["p_value"] != different["p_value"] or first == different


# ---- describe / compare ---------------------------------------------------

def test_describe_reports_quartiles():
    result = stats.describe([1, 2, 3, 4, 5])
    assert result["n"] == 5
    assert result["median"] == 3
    assert result["q1"] == 2
    assert result["q3"] == 4
    assert result["min"] == 1
    assert result["max"] == 5


def test_describe_handles_a_single_observation():
    result = stats.describe([42.0])
    assert result["stdev"] == 0.0
    assert result["mean"] == 42.0


def test_compare_carries_every_piece_a_claim_needs():
    result = stats.compare(list(range(100, 130)), list(range(0, 30)),
                           label_a="learned", label_b="scripted",
                           resamples=500, seed=8)
    assert result["difference"] == pytest.approx(100.0)
    assert result["difference_ci"][0] > 0
    assert result["permutation"]["p_value"] < 0.05
    assert result["effect_size"]["delta"] == 1.0
    assert result["effect_size"]["magnitude"] == "large"
    assert result["learned"]["n"] == 30
    assert result["scripted"]["n"] == 30
