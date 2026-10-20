"""tools/calibration.py: a balance baseline summarised, and a later run checked against it.

A retune is measured against what the game was, so the summary has to take the medians
and shares it says it takes, and the comparison has to flag what moved more than 10%.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("calibration", ROOT / "tools" / "calibration.py")
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


def _run(family, seconds, metres, cause, unlocked=None, met=None):
    return {"family": family, "player": 0, "run": 1, "seconds": seconds, "metres": metres,
            "died": cause != "survived", "cause": cause,
            "unlocked": unlocked or {}, "met": met or {}, "owned_after": []}


RUNS = [
    _run("runner", 40.0, 300.0, "spikes", {"double_jump": 20.0}, {"spikes": 5.0}),
    _run("runner", 60.0, 500.0, "phantom", {"double_jump": 30.0}, {"spikes": 7.0}),
    _run("jumper", 90.0, 800.0, "spikes", {"double_jump": 50.0, "dash": 80.0}, {"spikes": 9.0}),
]


def test_summary_takes_medians_and_shares():
    s = calibration.summary(RUNS)
    assert s["median_s"] == 60.0
    assert s["median_m"] == 500.0
    assert s["causes"] == pytest.approx({"spikes": 2 / 3, "phantom": 1 / 3})
    assert sum(s["causes"].values()) == pytest.approx(1.0)
    assert s["unlock_s"] == {"double_jump": 30.0, "dash": 80.0}
    assert s["met_s"] == {"spikes": 7.0}
    assert s["by_family"]["runner"]["median_s"] == 50.0
    assert s["by_family"]["runner"]["unlock_s"] == {"double_jump": 25.0}
    assert s["by_family"]["jumper"]["causes"] == {"spikes": 1.0}


def _flagged(lines, metric):
    [line] = [l for l in lines if l.split()[1] == metric]
    return line.startswith(calibration.FLAG)


def test_compare_flags_a_change_over_ten_percent():
    before = calibration.summary([_run("runner", 100.0, 500.0, "spikes")])
    much = calibration.summary([_run("runner", 115.0, 500.0, "spikes")])
    little = calibration.summary([_run("runner", 105.0, 500.0, "spikes")])
    assert _flagged(calibration.compare(before, much), "median_s")
    assert not _flagged(calibration.compare(before, little), "median_s")
    assert not _flagged(calibration.compare(before, much), "median_m")
    assert _flagged(calibration.compare(before, much), "runner.median_s")


def test_compare_flags_a_metric_that_appears_or_disappears():
    before = calibration.summary([_run("runner", 100.0, 500.0, "spikes")])
    after = calibration.summary([_run("runner", 100.0, 500.0, "phantom")])
    lines = calibration.compare(before, after)
    assert _flagged(lines, "causes.spikes")
    assert _flagged(lines, "causes.phantom")
