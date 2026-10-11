"""Learned player models (roadmap 4.6, 4.7).

Both take the same windows as the baselines -- ``(n, WINDOW, len(INPUT_FIELDS))``
-- and are scored by the same code on the same held-out players.

* :class:`HandFeatureGBM` (4.6) summarises each window into a fixed vector --
  last frame, averages, extremes, trend, and how recently each action happened
  -- and fits gradient-boosted trees.  Often startlingly competitive: "frames
  since the last jump" is most of what a rhythm player gives away.
* :class:`GRUPlayerModel` (4.7) reads the raw frame sequence.  It has to learn
  those summaries for itself, so it only earns its cost if the order of frames
  carries structure that the summaries throw away.

Both weight classes inversely to their frequency.  "none" dominates the labels
and the headline metric is macro-F1, so an unweighted model would be scored on
exactly the thing it was least trained to do.

The GRU's normalisation statistics are fitted on the training players only and
saved with its weights; a checkpoint is meaningless without them.
"""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.ensemble import HistGradientBoostingClassifier

from phantom.players.dataset import EVENT_OFFSET, INPUT_FIELDS, LABELS
from phantom.players.metrics import macro_f1

FORMAT_VERSION = 1


# ---------------------------------------------------------------------------
# 4.6  hand features + gradient boosting
# ---------------------------------------------------------------------------

def hand_features(X):
    """A fixed-length summary of each window.

    Columns: last frame (all inputs), window mean (all inputs), min, max and
    last-minus-first (perception fields), then per action its count in the
    window and frames since it last happened (the window length if it did not).
    """
    window = X.shape[1]
    percept = X[:, :, :EVENT_OFFSET]
    events = X[:, :, EVENT_OFFSET:] > 0
    fired = events.any(axis=1)
    since = np.where(fired, np.argmax(events[:, ::-1, :], axis=1), window)
    return np.concatenate([
        X[:, -1, :],
        X.mean(axis=1),
        percept.min(axis=1),
        percept.max(axis=1),
        percept[:, -1, :] - percept[:, 0, :],
        events.sum(axis=1),
        since,
    ], axis=1).astype(np.float32)


def _class_weights(y):
    counts = np.bincount(y, minlength=len(LABELS)).astype(np.float64)
    return counts.sum() / (len(LABELS) * np.maximum(counts, 1.0))


class _CompiledTrees:
    """A fitted ``HistGradientBoostingClassifier``'s trees, walked together for one sample.

    scikit-learn predicts tree by tree with Python overhead per tree: 1,200 trees
    cost ~6.5 ms a window, and the chaser asks once per decision -- about 95% of a
    dqn_pm run's time.  Here every tree's nodes sit in flat arrays and all trees
    step down a level at once.  Per class, the leaf values are summed from the
    baseline in scikit-learn's own order, so the raw scores are the same numbers.
    """

    def __init__(self, estimator):
        trees = [p.nodes for iteration in estimator._predictors for p in iteration]
        if any(n["is_categorical"].any() for n in trees):
            raise ValueError("categorical splits are not supported by the fast path")
        width = max(len(n) for n in trees)

        def flat(field, fill, dtype):
            out = np.full((len(trees), width), fill, dtype=dtype)
            for i, nodes in enumerate(trees):
                out[i, :len(nodes)] = nodes[field]
            return out.ravel()

        self.feature = flat("feature_idx", 0, np.int64)
        self.threshold = flat("num_threshold", 0.0, np.float64)
        self.missing_left = flat("missing_go_to_left", 1, bool)
        self.left = flat("left", 0, np.int64)
        self.right = flat("right", 0, np.int64)
        self.leaf = flat("is_leaf", 1, bool)
        self.value = flat("value", 0.0, np.float64)
        self.base = np.arange(len(trees), dtype=np.int64) * width    # each tree's root
        self.k = estimator.n_trees_per_iteration_
        self.baseline = np.asarray(estimator._baseline_prediction, dtype=np.float64).reshape(1, -1)

    def raw(self, x):
        """Raw scores for one feature vector ``x`` (float64), shape ``(k,)``."""
        node = self.base.copy()
        active = np.flatnonzero(~self.leaf[node])
        while active.size:
            at = node[active]
            value = x[self.feature[at]]
            go_left = np.where(np.isnan(value), self.missing_left[at], value <= self.threshold[at])
            at = self.base[active] + np.where(go_left, self.left[at], self.right[at])
            node[active] = at
            active = active[~self.leaf[at]]
        leaves = self.value[node].reshape(-1, self.k)                   # (iterations, k)
        return np.cumsum(np.vstack([self.baseline, leaves]), axis=0)[-1]


class HandFeatureGBM:
    name = "gbm"
    suffix = ".pkl"
    uses_validation = True

    def __init__(self, max_iter=300, learning_rate=0.1, max_leaf_nodes=31,
                 l2_regularization=1.0, seed=0):
        self.params = dict(max_iter=max_iter, learning_rate=learning_rate,
                           max_leaf_nodes=max_leaf_nodes, l2_regularization=l2_regularization)
        self.seed = seed

    def fit(self, X, y, X_val=None, y_val=None):
        # sklearn's own early stopping carves its validation set out of the
        # training rows at random -- a random-*frame* split, the leak the
        # player-level split exists to prevent.  So it stays off.
        self.model_ = HistGradientBoostingClassifier(
            **self.params, class_weight="balanced", early_stopping=False,
            random_state=self.seed)
        self.model_.fit(hand_features(X), y)
        self.report_ = {"params": dict(self.params)}
        if X_val is not None and len(y_val):
            self.report_["val_macro_f1"] = macro_f1(y_val, self.predict(X_val))
        return self

    def predict_proba(self, X):
        """Probabilities over all of ``LABELS``, even for classes absent in training."""
        proba = self.model_.predict_proba(hand_features(X))
        full = np.zeros((len(X), len(LABELS)), dtype=np.float64)
        full[:, self.model_.classes_] = proba
        return full

    def predict_proba_one(self, window):
        """``predict_proba`` for one ``(WINDOW, len(INPUT_FIELDS))`` window, fast.

        What the chaser calls every decision.  Same probabilities as
        :meth:`predict_proba` (tested); the compiled trees are built on first use
        and never saved.
        """
        if getattr(self, "_compiled", None) is None:
            self._compiled = _CompiledTrees(self.model_)
        x = hand_features(window[None])[0].astype(np.float64)
        proba = self.model_._loss.predict_proba(self._compiled.raw(x)[None, :])[0]
        full = np.zeros(len(LABELS), dtype=np.float64)
        full[self.model_.classes_] = proba
        return full

    def predict(self, X):
        return self.predict_proba(X).argmax(axis=1).astype(np.int64)

    def save(self, path, **meta):
        """Pickle the fitted trees with what is needed to trust them later.

        The scikit-learn version is recorded and checked on load: an estimator
        pickled under another version can load cleanly and predict differently.
        """
        import pickle
        import sklearn
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({
                "format_version": FORMAT_VERSION,
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "model": "HandFeatureGBM",
                "sklearn_version": sklearn.__version__,
                "input_fields": list(INPUT_FIELDS),
                "labels": list(LABELS),
                "params": self.params,
                "seed": self.seed,
                "estimator": self.model_,
                "report": getattr(self, "report_", {}),
                "meta": meta,
            }, f)
        return path

    @classmethod
    def load(cls, path):
        import pickle
        import sklearn
        with open(path, "rb") as f:
            data = pickle.load(f)
        _check_checkpoint(path, data)
        if data["sklearn_version"] != sklearn.__version__:
            raise ValueError(f"{path}: fitted with scikit-learn {data['sklearn_version']}, "
                             f"this environment has {sklearn.__version__}; refit it")
        model = cls(**data["params"], seed=data["seed"])
        model.model_ = data["estimator"]
        model.report_ = data["report"]
        model.meta = data["meta"]
        return model


def _check_checkpoint(path, data):
    if data.get("format_version") != FORMAT_VERSION:
        raise ValueError(f"{path}: player-model format v{data.get('format_version')}, "
                         f"this build reads v{FORMAT_VERSION}")
    if list(data["input_fields"]) != list(INPUT_FIELDS) or list(data["labels"]) != list(LABELS):
        raise ValueError(f"{path}: trained on different inputs or labels; retrain it")


# ---------------------------------------------------------------------------
# 4.7  GRU over the raw frame sequence
# ---------------------------------------------------------------------------

class _GRUNet(nn.Module):
    def __init__(self, in_dim, hidden, n_classes):
        super().__init__()
        self.gru = nn.GRU(in_dim, hidden, batch_first=True)
        self.head = nn.Linear(hidden, n_classes)

    def forward(self, x):
        _, h = self.gru(x)
        return self.head(h[-1])


class _Threads:
    """Temporarily set torch's thread count, restoring the caller's on exit.

    The DQN module pins torch to one thread at import; a GRU over hundreds of
    thousands of windows wants a few more, and must not change the setting for
    anything that runs after it.
    """

    def __init__(self, n):
        self.n = n

    def __enter__(self):
        self.previous = torch.get_num_threads()
        torch.set_num_threads(self.n)

    def __exit__(self, *exc):
        torch.set_num_threads(self.previous)


class GRUPlayerModel:
    name = "gru"
    suffix = ".pt"
    uses_validation = True

    def __init__(self, hidden=64, lr=1e-3, batch_size=256, max_epochs=15, patience=3,
                 seed=0, threads=4, log=print):
        self.hidden = hidden
        self.lr = lr
        self.batch_size = batch_size
        self.max_epochs = max_epochs
        self.patience = patience
        self.seed = seed
        self.threads = threads
        self.log = log
        self.meta = {}

    def _scale(self, X):
        return torch.from_numpy(((X - self.mean_) / self.std_).astype(np.float32, copy=False))

    def fit(self, X, y, X_val=None, y_val=None):
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        flat = X.reshape(-1, X.shape[2])
        self.mean_ = flat.mean(axis=0).astype(np.float32)
        self.std_ = (flat.std(axis=0) + 1e-6).astype(np.float32)

        self.net_ = _GRUNet(X.shape[2], self.hidden, len(LABELS))
        loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(_class_weights(y), dtype=torch.float32))
        optimiser = torch.optim.Adam(self.net_.parameters(), lr=self.lr)
        targets = torch.from_numpy(y.astype(np.int64))
        validate = X_val is not None and len(y_val) > 0

        best, best_state, stale, history = -1.0, None, 0, []
        with _Threads(self.threads):
            for epoch in range(1, self.max_epochs + 1):
                self.net_.train()
                order = rng.permutation(len(y))
                total = 0.0
                for start in range(0, len(y), self.batch_size):
                    idx = order[start:start + self.batch_size]
                    loss = loss_fn(self.net_(self._scale(X[idx])), targets[torch.from_numpy(idx)])
                    optimiser.zero_grad(set_to_none=True)
                    loss.backward()
                    nn.utils.clip_grad_norm_(self.net_.parameters(), 5.0)
                    optimiser.step()
                    total += loss.item() * len(idx)
                row = {"epoch": epoch, "train_loss": round(total / len(y), 5)}
                if validate:
                    score = macro_f1(y_val, self.predict(X_val))
                    row["val_macro_f1"] = round(score, 5)
                    if score > best:
                        best, stale = score, 0
                        best_state = {k: v.detach().clone()
                                      for k, v in self.net_.state_dict().items()}
                    else:
                        stale += 1
                history.append(row)
                if self.log:
                    self.log(f"    gru epoch {epoch}: {row}")
                if validate and stale >= self.patience:
                    break

        if best_state is not None:
            self.net_.load_state_dict(best_state)       # the best epoch, not the last
        self.report_ = {
            "history": history,
            "best_val_macro_f1": best if best >= 0 else None,
            "params": dict(hidden=self.hidden, lr=self.lr, batch_size=self.batch_size,
                           max_epochs=self.max_epochs, patience=self.patience, seed=self.seed),
        }
        return self

    def predict_proba(self, X, batch_size=4096):
        self.net_.eval()
        out = []
        with torch.no_grad(), _Threads(self.threads):
            for start in range(0, len(X), batch_size):
                logits = self.net_(self._scale(X[start:start + batch_size]))
                out.append(torch.softmax(logits, dim=1).numpy())
        return np.concatenate(out) if out else np.zeros((0, len(LABELS)), dtype=np.float32)

    def predict(self, X):
        return self.predict_proba(X).argmax(axis=1).astype(np.int64)

    # ---- persistence -----------------------------------------------------

    def save(self, path, **meta):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "format_version": FORMAT_VERSION,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "model": "GRUPlayerModel",
            "input_fields": list(INPUT_FIELDS),
            "labels": list(LABELS),
            "hidden": self.hidden,
            "mean": self.mean_,
            "std": self.std_,
            "state_dict": self.net_.state_dict(),
            "report": getattr(self, "report_", {}),
            "meta": meta,
        }, path)
        return path

    @classmethod
    def load(cls, path):
        data = torch.load(path, weights_only=False)
        if data.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"{path}: player-model format v{data.get('format_version')}, "
                             f"this build reads v{FORMAT_VERSION}")
        if list(data["input_fields"]) != list(INPUT_FIELDS) or \
                list(data["labels"]) != list(LABELS):
            raise ValueError(f"{path}: trained on different inputs or labels; retrain it")
        model = cls(hidden=data["hidden"], log=None)
        model.mean_, model.std_ = data["mean"], data["std"]
        model.net_ = _GRUNet(len(INPUT_FIELDS), model.hidden, len(LABELS))
        model.net_.load_state_dict(data["state_dict"])
        model.net_.eval()
        model.report_ = data.get("report", {})
        model.meta = data.get("meta", {})
        return model


def load_player_model(path):
    """Load either kind of player-model checkpoint, chosen by its extension."""
    path = Path(path)
    if path.suffix == ".pkl":
        return HandFeatureGBM.load(path)
    return GRUPlayerModel.load(path)
