"""Trivial player-model baselines (roadmap 4.5).

A learned model has to beat both of these to be worth anything.  The majority
class is the floor that exposes class imbalance -- with "none" the most common
label, it scores a respectable accuracy and a terrible macro-F1.  The one-step
Markov model is the harder floor: a player who just jumped often jumps again,
and a model that only rediscovers that has learned nothing about the player.
"""

import numpy as np

from phantom.players.dataset import EVENT_OFFSET, LABELS, PRIORITY
from phantom.players.telemetry import EVENTS


def last_event_class(X):
    """The class of the most recent action inside each window, 0 if none."""
    events = X[:, :, EVENT_OFFSET:EVENT_OFFSET + len(EVENTS)] > 0     # (n, W, 3)
    fired = events.any(axis=2)                                        # (n, W)
    window = X.shape[1]
    last = window - 1 - np.argmax(fired[:, ::-1], axis=1)
    at_last = events[np.arange(len(X)), last]                         # (n, 3)
    classes = np.zeros(len(X), dtype=np.int64)
    for cls in reversed(PRIORITY):
        classes[at_last[:, cls - 1]] = cls
    classes[~fired.any(axis=1)] = 0
    return classes


class MajorityClass:
    """Always predicts the most common training label."""

    name = "majority"

    def fit(self, X, y):
        self.label_ = int(np.bincount(y, minlength=len(LABELS)).argmax())
        return self

    def predict(self, X):
        return np.full(len(X), self.label_, dtype=np.int64)


class LastActionMarkov:
    """One-step Markov over actions: what most often follows the latest one.

    "Latest" is the most recent action in the window; a window with none maps
    to its own row.  A previous action never seen in training falls back to
    the majority class.
    """

    name = "markov"

    def fit(self, X, y):
        previous = last_event_class(X)
        counts = np.zeros((len(LABELS), len(LABELS)))
        np.add.at(counts, (previous, y), 1)
        majority = np.bincount(y, minlength=len(LABELS)).argmax()
        self.table_ = np.where(counts.sum(axis=1) > 0, counts.argmax(axis=1), majority)
        return self

    def predict(self, X):
        return self.table_[last_event_class(X)]


class BalancedMarkov(LastActionMarkov):
    """The same transition table, deciding by lift instead of raw frequency.

    With "none" about three labels in four, P(none | previous action) is the
    largest entry in every row, and the plain Markov model collapses into the
    majority class -- on the archetype data it predicts "none" for everything.
    Dividing each row by the labels' overall rates asks which action is most
    *over-represented* after the previous one.  That is the decision rule the
    class-weighted learned models are trained under, so it is their
    like-for-like floor.  The plain version stays in the report: the collapse
    is itself worth showing.
    """

    name = "markov_balanced"

    def fit(self, X, y):
        previous = last_event_class(X)
        counts = np.zeros((len(LABELS), len(LABELS)))
        np.add.at(counts, (previous, y), 1)
        prior = np.bincount(y, minlength=len(LABELS)) / max(1, len(y))
        rows = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1.0)
        lift = rows / np.maximum(prior, 1e-12)
        majority = np.bincount(y, minlength=len(LABELS)).argmax()
        self.table_ = np.where(counts.sum(axis=1) > 0, lift.argmax(axis=1), majority)
        return self
