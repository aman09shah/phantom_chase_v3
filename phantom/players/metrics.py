"""Classification metrics for player models (roadmap 4.8).

Macro-F1 is the headline, not accuracy: "none" dominates the labels, so a
model that never predicts an action scores well on accuracy while being useless
to a chaser that needs to see the dash coming.

Confidence intervals resample **players**, not windows.  Windows from one
player are strongly correlated, so treating tens of thousands of them as
independent would give intervals far narrower than the evidence supports.
"""

import warnings

import numpy as np
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix,
                             f1_score, precision_recall_fscore_support)

from phantom.players.dataset import LABELS

_CLASSES = list(range(len(LABELS)))


def macro_f1(y_true, y_pred):
    return float(f1_score(y_true, y_pred, labels=_CLASSES, average="macro", zero_division=0))


def classification_metrics(y_true, y_pred):
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=_CLASSES, zero_division=0)
    with warnings.catch_warnings():
        # balanced accuracy warns when a class is absent from y_true; the
        # per-class support below already says so explicitly.
        warnings.simplefilter("ignore")
        balanced = float(balanced_accuracy_score(y_true, y_pred))
    return {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": balanced,
        "macro_f1": macro_f1(y_true, y_pred),
        "per_class": {
            LABELS[c]: {"precision": float(precision[c]), "recall": float(recall[c]),
                        "f1": float(f1[c]), "support": int(support[c])}
            for c in _CLASSES
        },
        "confusion": confusion_matrix(y_true, y_pred, labels=_CLASSES).tolist(),
    }


def player_bootstrap(y_true, y_pred, players, metric=macro_f1, resamples=500, seed=0):
    """95% percentile interval for ``metric``, resampling whole players."""
    ids = np.unique(players)
    if len(ids) < 2:
        return (float("nan"), float("nan"))
    rows = {pid: np.flatnonzero(players == pid) for pid in ids}
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(resamples):
        picked = rng.choice(ids, size=len(ids), replace=True)
        idx = np.concatenate([rows[pid] for pid in picked])
        values.append(metric(y_true[idx], y_pred[idx]))
    return (float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5)))
