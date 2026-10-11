"""The fast one-window GBM path gives exactly scikit-learn's probabilities.

It exists because per-tree Python overhead made the player model ~95% of a
dqn_pm run's time.  A faster path that changed the numbers would change the
4.10 result, so it is held to equality, not closeness.
"""

import numpy as np
import pytest

from phantom.players.dataset import EVENT_OFFSET, INPUT_FIELDS
from phantom.players.models import HandFeatureGBM

WINDOW = 8


def _windows(n, rng, nan_share=0.0):
    X = rng.normal(size=(n, WINDOW, len(INPUT_FIELDS))).astype(np.float32)
    X[:, :, EVENT_OFFSET:] = rng.random((n, WINDOW, len(INPUT_FIELDS) - EVENT_OFFSET)) < 0.1
    if nan_share:
        mask = rng.random(X[:, :, :EVENT_OFFSET].shape) < nan_share
        X[:, :, :EVENT_OFFSET][mask] = np.nan
    return X


@pytest.mark.parametrize("classes, nan_share", [(4, 0.0), (4, 0.05), (2, 0.0)])
def test_one_window_probabilities_equal_scikit_learns(classes, nan_share):
    rng = np.random.default_rng(classes)
    X = _windows(600, rng, nan_share)
    # labels that depend on the inputs, so the trees have real structure to split on
    y = (np.nan_to_num(X[:, -1, 0]) > 0).astype(int) + (np.nan_to_num(X[:, -1, 1]) > 0.5) * (classes > 2)
    y = y % classes
    model = HandFeatureGBM(max_iter=40, max_leaf_nodes=15).fit(X, y)
    test = _windows(200, np.random.default_rng(99), nan_share)
    slow = model.predict_proba(test)
    fast = np.stack([model.predict_proba_one(w) for w in test])
    assert np.array_equal(fast, slow)


def test_a_loaded_model_builds_the_fast_path_and_does_not_save_it(tmp_path):
    rng = np.random.default_rng(1)
    X = _windows(300, rng)
    y = (X[:, -1, 0] > 0).astype(int) + 2 * (X[:, -1, 1] > 0)
    model = HandFeatureGBM(max_iter=20).fit(X, y)
    model.predict_proba_one(X[0])
    loaded = HandFeatureGBM.load(model.save(tmp_path / "gbm.pkl", window=WINDOW))
    assert getattr(loaded, "_compiled", None) is None
    assert np.array_equal(loaded.predict_proba_one(X[5]), model.predict_proba(X[5:6])[0])
