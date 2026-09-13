"""Phase 04 learned player models: hand features, gradient boosting, GRU."""

import numpy as np
import pytest

from phantom.players.dataset import EVENT_OFFSET, INPUT_FIELDS, LABELS
from phantom.players.models import GRUPlayerModel, HandFeatureGBM, hand_features


def _timing_task(n=600, window=8, seed=0):
    """Label "jump" exactly when a jump happened 3 frames before the window ends.

    The signal is *when* something happened inside the window, with noise on
    every other input -- the kind of structure the player models exist for.
    """
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, window, len(INPUT_FIELDS))).astype(np.float32)
    X[:, :, EVENT_OFFSET:] = 0
    jumped = rng.random(n) < 0.4
    X[jumped, window - 4, EVENT_OFFSET] = 1
    y = np.where(jumped, LABELS.index("jump"), 0).astype(np.int64)
    return X, y


def test_hand_features_count_frames_since_each_action():
    X = np.zeros((2, 10, len(INPUT_FIELDS)), dtype=np.float32)
    X[0, 6, EVENT_OFFSET + 1] = 1                    # a dash 3 frames before the end
    features = hand_features(X)
    assert features.shape == (2, 112)
    assert features[0, -3:].tolist() == [10, 3, 10]  # jump, dash, shoot
    assert features[1, -3:].tolist() == [10, 10, 10]
    assert features[0, -6:-3].tolist() == [0, 1, 0]


@pytest.mark.parametrize("make", [
    lambda: HandFeatureGBM(max_iter=60, seed=0),
    lambda: GRUPlayerModel(hidden=16, lr=5e-3, batch_size=64, max_epochs=15,
                           patience=15, threads=1, log=None),
], ids=["gbm", "gru"])
def test_learned_models_pick_up_a_timing_pattern(make):
    X, y = _timing_task(seed=0)
    X_val, y_val = _timing_task(seed=1)
    model = make().fit(X, y, X_val, y_val)
    assert (model.predict(X_val) == y_val).mean() > 0.9
    proba = model.predict_proba(X_val)
    assert proba.shape == (len(y_val), len(LABELS))
    assert np.allclose(proba.sum(axis=1), 1.0, atol=1e-5)


def test_gru_keeps_the_best_epoch_not_the_last():
    X, y = _timing_task(n=300)
    X_val, y_val = _timing_task(n=300, seed=1)
    model = GRUPlayerModel(hidden=8, lr=5e-3, batch_size=64, max_epochs=6, patience=6,
                           threads=1, log=None).fit(X, y, X_val, y_val)
    scores = [row["val_macro_f1"] for row in model.report_["history"]]
    # the history is rounded for the log; the kept score is not
    assert model.report_["best_val_macro_f1"] == pytest.approx(max(scores), abs=1e-5)
    best_epoch = scores.index(max(scores))
    from phantom.players.metrics import macro_f1
    assert macro_f1(y_val, model.predict(X_val)) == pytest.approx(scores[best_epoch], abs=1e-5)


def test_gru_checkpoint_round_trips(tmp_path):
    X, y = _timing_task(n=200)
    model = GRUPlayerModel(hidden=8, max_epochs=2, threads=1, log=None).fit(X, y)
    loaded = GRUPlayerModel.load(model.save(tmp_path / "gru.pt", window=8))
    assert np.allclose(loaded.predict_proba(X), model.predict_proba(X), atol=1e-6)
    assert loaded.meta == {"window": 8}


def test_gbm_checkpoint_round_trips_through_the_generic_loader(tmp_path):
    from phantom.players.models import load_player_model

    X, y = _timing_task(n=300)
    model = HandFeatureGBM(max_iter=20).fit(X, y)
    loaded = load_player_model(model.save(tmp_path / "gbm.pkl", window=8))
    assert isinstance(loaded, HandFeatureGBM)
    assert np.allclose(loaded.predict_proba(X), model.predict_proba(X))
    assert loaded.meta == {"window": 8}
