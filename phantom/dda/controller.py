"""A controller that steers a player's hit rate into the flow band (roadmap 5.4).

Every second, once a full ``window_seconds`` of play has passed, it measures
the player's hit rate over that window and, if the rate is outside the band, moves
the threat offset against the error: too many hits means the game is too hard
for this player, so the threats ease off; too few means they push harder.  The
error is measured to the nearest edge of the band, not its middle, so a player
already inside the band leaves the game alone -- a controller that is always
adjusting would chase its own noise.

It only turns the knob :attr:`SimCore.threat_difficulty` exposes: the chaser,
the Cyber Gun and the Heli Bomber.  The player's speed and the level are never
touched.

``predictive`` adds a one-off correction at the moment the skill regressor
(5.2) can first make its prediction, so a clearly overmatched or clearly bored
player is corrected before thirty seconds of noisy hit counts have accumulated.
Whether that earns its place is an empirical question the evaluation answers.
"""

import json
from pathlib import Path

import numpy as np

from phantom.dda.signals import FEATURES, FPS, RunTracker


class FlowController:
    def __init__(self, band, gain=0.02, window_seconds=30.0, update_every=FPS,
                 warmup_seconds=15.0, limits=(-4.0, 4.0), predictor=None,
                 early_seconds=None, feedforward_gain=0.3, ease_gain=None):
        self.low, self.target, self.high = band["low"], band["target"], band["high"]
        self.gain = gain
        # Easing can be given its own, larger gain.  A player below the band can be
        # the whole width of it below, and has all the time in the world; a player
        # above it is rarely far above, and is dying while the correction creeps in.
        # Symmetric gains therefore do not make a symmetric controller.
        self.ease_gain = gain if ease_gain is None else ease_gain
        self.window_seconds = window_seconds
        self.window_frames = int(window_seconds * FPS)
        self.update_every = int(update_every)
        self.warmup_frames = int(warmup_seconds * FPS)
        self.limits = tuple(limits)
        self.predictor = predictor
        self.early_frames = int(early_seconds * FPS) if early_seconds else None
        self.feedforward_gain = feedforward_gain
        self.tracker = RunTracker()
        self.reset()

    def reset(self):
        self.tracker.reset()
        self.value = 0.0
        self.history = []          # (frame, measured or predicted rate, offset)

    def offset(self, sim):
        """Called by ``SimCore.step`` every frame; returns the threat offset."""
        self.tracker.observe(sim)
        return self.step()

    def step(self):
        frames = self.tracker.frames
        if frames < self.warmup_frames or frames == 0 or frames % self.update_every:
            return self.value
        if self.predictor is not None and frames == self.early_frames:
            row = self.tracker.features()
            x = np.array([[row[f] for f in FEATURES]])
            self._correct(float(self.predictor["model"].predict(x)[0]), self.feedforward_gain)
        elif frames >= self.window_frames:
            # Feedback waits for a full window.  A rate read off two or three
            # hits in fifteen seconds is noise: acting on it nudged a player
            # sitting steadily in the middle of the band.
            self._correct(self.tracker.hits_per_minute(self.window_seconds), self.gain, self.ease_gain)
        return self.value

    def seed(self, value):
        """Start from *value* rather than zero: what the last run learned about this player."""
        self.value = float(np.clip(value, *self.limits))

    def _correct(self, rate, gain, ease_gain=None):
        if rate > self.high:
            error = rate - self.high
            gain = gain if ease_gain is None else ease_gain
        elif rate < self.low:
            error = rate - self.low
        else:
            error = 0.0
        # more hits than the band allows -> too hard for this player -> ease off
        self.value = float(np.clip(self.value - gain * error, *self.limits))
        self.history.append((self.tracker.frames, rate, self.value))

    @classmethod
    def from_results(cls, directory, predictive=False, band=None, **kwargs):
        """Build from the band and skill model written by ``phantom.dda.skill``.

        *band* overrides the fitted one.  The study's band was measured on simulated
        players at the shipped difficulty, and the shipped game hands it one measured
        on the game as it is actually played -- with armour, revives and a real hand
        on the keys.  The results file stays as the record of what the study found.
        """
        directory = Path(directory)
        results = json.loads((directory / "skill.json").read_text(encoding="utf-8"))
        predictor = early = None
        if predictive:
            from phantom.dda.skill import load_model
            predictor = load_model(directory / "skill_model.pkl")
            early = predictor["early_seconds"]
        return cls(band or results["flow_band"], predictor=predictor, early_seconds=early, **kwargs)
