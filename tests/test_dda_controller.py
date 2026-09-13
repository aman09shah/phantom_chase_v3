"""Roadmap 5.4-5.5: the flow controller and the A/B summary."""

import numpy as np
import pytest

from phantom.dda import dataset
from phantom.dda.controller import FlowController
from phantom.dda.evaluate import summarise
from phantom.dda.signals import FPS, FEATURES
from phantom.players import archetypes

BAND = {"low": 6.0, "target": 8.0, "high": 10.0}


def _controller(**kwargs):
    return FlowController(BAND, warmup_seconds=15.0, **kwargs)


def _run(controller, hits_per_minute, seconds=60):
    """Drive the controller's step() with a steady synthetic hit rate."""
    tracker = controller.tracker
    gap = int(FPS * 60 / hits_per_minute) if hits_per_minute else None
    for frame in range(1, seconds * FPS + 1):
        tracker.frames = frame
        if gap and frame % gap == 0:
            tracker.hits += 1
            tracker.hit_frames.append(frame)
        controller.step()
    return controller.value


def test_a_player_inside_the_band_is_left_alone():
    assert _run(_controller(), hits_per_minute=8.0) == 0.0


def test_too_many_hits_eases_the_threats_and_too_few_raises_them():
    assert _run(_controller(), hits_per_minute=20.0) < 0.0
    assert _run(_controller(), hits_per_minute=1.0) > 0.0


def test_nothing_changes_during_the_grace_period():
    assert _run(_controller(), hits_per_minute=40.0, seconds=14) == 0.0


def test_the_offset_is_clamped():
    assert _run(_controller(gain=5.0), hits_per_minute=40.0) == -4.0


def test_reset_clears_the_run():
    controller = _controller()
    _run(controller, hits_per_minute=20.0)
    controller.reset()
    assert controller.value == 0.0 and controller.tracker.frames == 0


def test_predictive_mode_corrects_once_at_the_prediction_frame():
    class Model:
        def predict(self, X):
            assert X.shape == (1, len(FEATURES))
            return np.array([30.0])                 # "this player is overmatched"

    controller = _controller(predictor={"model": Model()}, early_seconds=30,
                             feedforward_gain=0.5, gain=0.0, limits=(-20.0, 20.0))
    assert _run(controller, hits_per_minute=8.0, seconds=29) == 0.0
    assert _run(controller, hits_per_minute=8.0, seconds=31) == pytest.approx(-0.5 * 20.0)


def test_the_controller_runs_inside_a_real_session():
    row = dataset.run_session(archetypes.make_profile("dasher", 3), seed=4,
                              dda=FlowController(BAND, gain=0.2), cap_frames=2400)
    assert row["seconds"] > 0


def _rows(condition, spread):
    rows = []
    for i in range(12):
        seconds = 100 + (i - 6) * spread
        for _ in range(2):
            rows.append({"condition": condition, "player_id": f"p{i}", "family": "f",
                         "seconds": seconds, "hits_per_min": 5 + i * spread / 10,
                         "died": True, "mean_offset": 0.0})
    return rows


def test_summary_reports_the_spread_ratio_against_off():
    summary = summarise(_rows("off", 10) + _rows("feedback", 5), BAND)
    feedback = summary["conditions"]["feedback"]
    assert feedback["survival_sd_ratio"] == pytest.approx(0.5)
    lo, hi = feedback["survival_sd_ratio_ci"]
    assert lo <= 0.5 <= hi
    assert 0.0 <= feedback["in_band_fraction"] <= 1.0
