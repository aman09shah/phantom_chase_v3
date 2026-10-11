"""What the chaser knows about the player's past (roadmap 4.9, 4.11).

The chaser's observation is instantaneous: where the player is and what they
are doing right now.  A context provider adds a few numbers summarising the
player's recent history, so the 4.10 ablation can ask what that history is
worth -- and, with two providers, *why*:

* :class:`HistoryContext` -- frames since the player last jumped, dashed and
  shot.  No learning at all: the cheapest possible use of history, and the
  same measure the gradient-boosted player model leans on.
* :class:`ModelContext` -- a trained player model's probabilities for the
  player's next action, computed from the same window the model was scored on.

If the model condition beats plain history, the model contributes more than a
clock.  If it only matches it, the honest conclusion is that history mattered
and the model did not.

Both see only what the chaser could: the player's visible state and actions it
already took, one frame at a time.  Never keys, never the future.
"""

from collections import deque

import numpy as np

from phantom.players.dataset import EVENT_OFFSET, LABELS, WINDOW
from phantom.players.perception import PERCEPTION_FIELDS, perceive
from phantom.players.telemetry import EVENTS, body_state, detect_events


class ContextObs:
    """A chaser observation with context values attached.

    Every other attribute is read from the wrapped ``ChaseObs``, so the
    scripted chaser, the Q-table and the feature encoder see it unchanged.
    """

    __slots__ = ("base", "context")

    def __init__(self, base, context):
        self.base = base
        self.context = context

    def __getattr__(self, name):
        return getattr(self.base, name)


class FrameBuffer:
    """The player's last ``window`` frames: perception, then actions taken."""

    def __init__(self, window=WINDOW):
        self.window = int(window)
        self.rows = deque(maxlen=self.window)
        self._pending = None

    def reset(self):
        self.rows.clear()
        self._pending = None

    def before_step(self, sim):
        seen = perceive(sim)
        self._pending = ([seen[f] for f in PERCEPTION_FIELDS], body_state(sim.player))

    def after_step(self, sim):
        features, body = self._pending
        events = detect_events(body, body_state(sim.player))
        self.rows.append(np.asarray(features + list(events), dtype=np.float32))
        self._pending = None

    def window_array(self):
        """``(window, len(INPUT_FIELDS))``, or None before the first frame.

        Cold start (4.11): until a full window exists, the earliest frame is
        repeated backwards with its action flags cleared -- a player who has
        just appeared reads as one who has been moving like that, doing
        nothing, all along.  Repeating the flags too would invent actions.
        """
        if not self.rows:
            return None
        rows = list(self.rows)
        if len(rows) < self.window:
            pad = rows[0].copy()
            pad[EVENT_OFFSET:] = 0.0
            rows = [pad] * (self.window - len(rows)) + rows
        return np.stack(rows)


class NoContext:
    """The instantaneous chaser: no history at all."""

    names = ()

    def reset(self, sim):
        pass

    def before_step(self, sim):
        pass

    def after_step(self, sim):
        pass

    def values(self):
        return np.zeros(0, dtype=np.float32)


class HistoryContext:
    """Frames since the last jump, dash and shot, as a fraction of the window.

    1.0 means "not within the window", which is also the value at cold start.
    """

    names = tuple(f"since_{event}" for event in EVENTS)

    def __init__(self, window=WINDOW):
        self.buffer = FrameBuffer(window)

    def reset(self, sim):
        self.buffer.reset()

    def before_step(self, sim):
        self.buffer.before_step(sim)

    def after_step(self, sim):
        self.buffer.after_step(sim)

    def values(self):
        window = self.buffer.window
        since = np.full(len(EVENTS), float(window), dtype=np.float32)
        found = [False] * len(EVENTS)
        for back, row in enumerate(reversed(self.buffer.rows)):
            for j in range(len(EVENTS)):
                if not found[j] and row[EVENT_OFFSET + j] > 0:
                    since[j] = back
                    found[j] = True
            if all(found):
                break
        return since / window


class ModelContext:
    """A trained player model's next-action probabilities."""

    names = tuple(f"p_{label}" for label in LABELS)

    def __init__(self, model, window=None):
        self.model = model
        self.buffer = FrameBuffer(window or getattr(model, "meta", {}).get("window", WINDOW))
        self._cached = None
        self._threads = None
        if not hasattr(model, "net_"):
            # scikit-learn's trees run on an OpenMP pool sized to every core, and
            # waking it for one window costs more than the prediction: 12.8 ms a
            # call against 4.7 ms on one thread, with identical probabilities.
            # Limited per call, so nothing else in the process loses its threads.
            from threadpoolctl import ThreadpoolController
            self._threads = ThreadpoolController()

    def reset(self, sim):
        self.buffer.reset()
        self._cached = None

    def before_step(self, sim):
        self.buffer.before_step(sim)

    def after_step(self, sim):
        self.buffer.after_step(sim)
        self._cached = None

    def values(self):
        if self._cached is None:
            window = self.buffer.window_array()
            if window is None:
                # Nothing seen yet: the model knows nothing, so say so.
                self._cached = np.full(len(LABELS), 1.0 / len(LABELS), dtype=np.float32)
            elif hasattr(self.model, "net_"):
                self._cached = _gru_probabilities(self.model, window)
            elif hasattr(self.model, "predict_proba_one"):
                self._cached = np.asarray(self.model.predict_proba_one(window), dtype=np.float32)
            else:
                with self._threads.limit(limits=1, user_api="openmp"):
                    proba = self.model.predict_proba(window[None])[0]
                self._cached = np.asarray(proba, dtype=np.float32)
        return self._cached


def _gru_probabilities(model, window):
    # One window per chaser decision, hundreds of thousands of times in a run:
    # skip the batching and thread juggling predict_proba does for bulk scoring.
    import torch
    with torch.no_grad():
        logits = model.net_(model._scale(window[None]))
        return torch.softmax(logits, dim=1)[0].numpy().astype(np.float32)


def make_context(kind, model_path=None):
    """``none`` | ``history`` | ``model`` (which needs ``model_path``)."""
    if kind in (None, "none"):
        return NoContext()
    if kind == "history":
        return HistoryContext()
    if kind == "model":
        if model_path is None:
            raise ValueError("a model context needs a trained player model (model_path)")
        from phantom.players.models import load_player_model
        return ModelContext(load_player_model(model_path))
    raise ValueError(f"unknown context {kind!r}")
