"""Statistics for comparing conditions (roadmap 2.6).

Implemented here rather than pulled from SciPy for two reasons: every number in
the report should come from code a reader can inspect, and the resampling tests
take an explicit seed, so a p-value in the report is reproducible rather than
merely recomputable.

The tests are non-parametric throughout. Episode returns are skewed and bounded
by episode length, so a t-test's normality assumption is not one this data
supports.

All functions describe *a* relative to *b*.
"""

import math
import statistics

import numpy as np

DEFAULT_RESAMPLES = 10_000


# ---------------------------------------------------------------------------
# point estimates
# ---------------------------------------------------------------------------

def describe(values):
    """Mean, spread and quartiles for one condition."""
    values = [float(v) for v in values]
    if not values:
        return None
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": statistics.fmean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "median": statistics.median(ordered),
        "q1": _quantile(ordered, 0.25),
        "q3": _quantile(ordered, 0.75),
        "min": ordered[0],
        "max": ordered[-1],
    }


def _quantile(ordered, q):
    """Linear-interpolation quantile of an already-sorted sequence."""
    if len(ordered) == 1:
        return ordered[0]
    pos = q * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


# ---------------------------------------------------------------------------
# bootstrap
# ---------------------------------------------------------------------------

def bootstrap_ci(values, confidence=0.95, resamples=DEFAULT_RESAMPLES, seed=0):
    """Percentile bootstrap confidence interval for the mean."""
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return None
    if values.size == 1:
        return (float(values[0]), float(values[0]))

    rng = np.random.default_rng(seed)
    draws = rng.choice(values, size=(resamples, values.size), replace=True)
    means = draws.mean(axis=1)
    alpha = (1.0 - confidence) / 2.0
    return (float(np.quantile(means, alpha)), float(np.quantile(means, 1.0 - alpha)))


def bootstrap_diff_ci(a, b, confidence=0.95, resamples=DEFAULT_RESAMPLES, seed=0):
    """Percentile bootstrap CI for ``mean(a) - mean(b)``.

    An interval excluding zero is the estimate-with-uncertainty version of the
    permutation test's p-value, and is the more useful of the two to report:
    it says how large the difference plausibly is, not merely that it exists.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    diffs = (rng.choice(a, size=(resamples, a.size), replace=True).mean(axis=1)
             - rng.choice(b, size=(resamples, b.size), replace=True).mean(axis=1))
    alpha = (1.0 - confidence) / 2.0
    return (float(np.quantile(diffs, alpha)), float(np.quantile(diffs, 1.0 - alpha)))


# ---------------------------------------------------------------------------
# hypothesis tests
# ---------------------------------------------------------------------------

def permutation_test(a, b, resamples=DEFAULT_RESAMPLES, seed=0):
    """Two-sided permutation test on the difference of means.

    Returns the observed difference and a p-value.  Counting the observed
    arrangement among the resamples (the +1 in both numerator and denominator)
    keeps the p-value from ever being exactly zero, which it cannot legitimately
    be from a finite number of resamples.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    observed = float(a.mean() - b.mean())

    pooled = np.concatenate([a, b])
    n_a = a.size
    rng = np.random.default_rng(seed)

    count = 0
    for _ in range(resamples):
        rng.shuffle(pooled)
        if abs(pooled[:n_a].mean() - pooled[n_a:].mean()) >= abs(observed):
            count += 1

    return {"difference": observed, "p_value": (count + 1) / (resamples + 1)}


def mann_whitney_u(a, b):
    """Mann-Whitney U with tie correction and a normal approximation.

    The normal approximation is reliable once both groups have more than about
    20 observations; below that prefer :func:`permutation_test`, which makes no
    distributional assumption at all.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n_a, n_b = a.size, b.size
    total = n_a + n_b

    pooled = np.concatenate([a, b])
    ranks = _average_ranks(pooled)
    u_a = float(ranks[:n_a].sum() - n_a * (n_a + 1) / 2.0)
    u_b = n_a * n_b - u_a

    mean_u = n_a * n_b / 2.0
    _, counts = np.unique(pooled, return_counts=True)
    tie_term = float(((counts ** 3) - counts).sum())
    variance = (n_a * n_b / 12.0) * ((total + 1) - tie_term / (total * (total - 1.0)))

    if variance <= 0:
        p_value = 1.0
        z = 0.0
    else:
        z = (abs(u_a - mean_u) - 0.5) / math.sqrt(variance)   # continuity correction
        p_value = 2.0 * (1.0 - _normal_cdf(abs(z)))

    return {"u_a": u_a, "u_b": u_b, "z": float(z),
            "p_value": float(min(1.0, max(0.0, p_value)))}


def _average_ranks(values):
    """Ranks 1..n, with tied values sharing their average rank."""
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    ranks[order] = np.arange(1, len(values) + 1, dtype=float)

    ordered = values[order]
    start = 0
    for i in range(1, len(ordered) + 1):
        if i == len(ordered) or ordered[i] != ordered[start]:
            if i - start > 1:
                ranks[order[start:i]] = ranks[order[start:i]].mean()
            start = i
    return ranks


def _normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


# ---------------------------------------------------------------------------
# effect size
# ---------------------------------------------------------------------------

def cliffs_delta(a, b):
    """Cliff's delta: P(a > b) - P(a < b), in [-1, 1].

    A p-value says a difference is unlikely to be chance; it says nothing about
    whether the difference matters.  Delta answers the second question and,
    being rank-based, survives the skew in episode returns.

    Magnitude thresholds follow Romano et al. (2006): |d| < 0.147 negligible,
    < 0.33 small, < 0.474 medium, otherwise large.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    comparisons = np.sign(a[:, None] - b[None, :])
    delta = float(comparisons.sum() / (a.size * b.size))

    magnitude = ("negligible" if abs(delta) < 0.147 else
                 "small" if abs(delta) < 0.33 else
                 "medium" if abs(delta) < 0.474 else "large")
    return {"delta": delta, "magnitude": magnitude}


# ---------------------------------------------------------------------------
# one call for a full comparison
# ---------------------------------------------------------------------------

def compare(a, b, label_a="a", label_b="b", confidence=0.95,
            resamples=DEFAULT_RESAMPLES, seed=0):
    """Everything needed to state a comparison honestly in one place."""
    return {
        "label_a": label_a,
        "label_b": label_b,
        label_a: describe(a),
        label_b: describe(b),
        "difference": float(np.mean(a) - np.mean(b)),
        "difference_ci": bootstrap_diff_ci(a, b, confidence, resamples, seed),
        "confidence": confidence,
        "permutation": permutation_test(a, b, resamples, seed),
        "mann_whitney": mann_whitney_u(a, b),
        "effect_size": cliffs_delta(a, b),
    }
