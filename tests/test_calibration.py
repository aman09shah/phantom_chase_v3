"""tools/calibration.py: a balance baseline summarised, and a later run checked against it.

A retune is measured against what the game was, so the summary has to take the medians
and shares it says it takes, and the comparison has to flag what moved: a median by more
than 10% of itself, a share by more than 10 points.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("calibration", ROOT / "tools" / "calibration.py")
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


def _run(family, seconds, metres, cause, unlocked=None, met=None, run=1, owned=None):
    return {"family": family, "player": 0, "run": run, "seconds": seconds, "metres": metres,
            "died": cause != "survived", "cause": cause,
            "unlocked": unlocked or {}, "met": met or {}, "owned_after": sorted(owned or [])}


RUNS = [
    _run("runner", 40.0, 300.0, "spikes", {"double_jump": 20.0}, {"spikes": 5.0},
         owned=["double_jump"]),
    _run("runner", 60.0, 500.0, "phantom", {"double_jump": 30.0}, {"spikes": 7.0},
         run=2, owned=["double_jump"]),
    _run("jumper", 90.0, 800.0, "spikes", {"double_jump": 50.0, "dash": 80.0}, {"spikes": 9.0, "walls": 30.0},
         owned=["dash", "double_jump"]),
]


def test_summary_takes_medians_and_shares():
    s = calibration.summary(RUNS)
    assert s["median_s"] == 60.0
    assert s["median_m"] == 500.0
    assert s["causes"] == pytest.approx({"spikes": 2 / 3, "phantom": 1 / 3})
    assert sum(s["causes"].values()) == pytest.approx(1.0)
    assert s["unlock_s"] == {"double_jump": 30.0, "dash": 80.0}
    assert s["met_s"] == {"spikes": 7.0, "walls": 30.0}
    assert s["by_family"]["runner"]["median_s"] == 50.0
    assert s["by_family"]["runner"]["unlock_s"] == {"double_jump": 25.0}
    assert s["by_family"]["jumper"]["causes"] == {"spikes": 1.0}


def test_summary_takes_the_share_of_runs_reaching_each_move_and_threat():
    s = calibration.summary(RUNS)
    assert s["unlock_share"] == pytest.approx({"double_jump": 1.0, "dash": 1 / 3})
    assert s["met_share"] == pytest.approx({"spikes": 1.0, "walls": 1 / 3})
    # owned after the first run (two runs) and after the last run (run 2: one run)
    assert s["owned_run1"] == pytest.approx({"double_jump": 1.0, "dash": 0.5})
    assert s["owned_last"] == {"double_jump": 1.0}
    assert s["by_family"]["runner"]["unlock_share"] == {"double_jump": 1.0}
    assert s["by_family"]["jumper"]["owned_run1"] == {"dash": 1.0, "double_jump": 1.0}


def _line(lines, metric):
    [line] = [l for l in lines if l.split()[1] == metric]
    return line


def _flagged(lines, metric):
    return _line(lines, metric).startswith(calibration.FLAG)


def _seconds(*seconds):
    return calibration.summary([_run("runner", s, 500.0, "spikes") for s in seconds])


def test_compare_flags_a_change_over_ten_percent():
    before = _seconds(100.0)
    much = _seconds(115.0)
    assert _flagged(calibration.compare(before, much), "median_s")
    assert not _flagged(calibration.compare(before, _seconds(105.0)), "median_s")
    assert not _flagged(calibration.compare(before, much), "median_m")
    assert _flagged(calibration.compare(before, much), "runner.median_s")


def test_compare_flags_a_median_above_ten_percent_exactly():
    before = _seconds(100.0)
    assert not _flagged(calibration.compare(before, _seconds(110.0)), "median_s")
    assert _flagged(calibration.compare(before, _seconds(111.0)), "median_s")


def _dash_share(reached, total):
    """*total* runs, *reached* of which unlock the dash and own it after the run."""
    return calibration.summary(
        [_run("runner", 100.0, 500.0, "spikes", {"dash": 50.0} if i < reached else {},
              owned=["dash"] if i < reached else [])
         for i in range(total)])


def test_compare_flags_a_share_by_ten_points_not_by_ten_percent():
    # 30% -> 40% is a third more, but ten points: not flagged (and not tripped by 0.4 - 0.3 > 0.1 in floats)
    lines = calibration.compare(_dash_share(30, 100), _dash_share(40, 100))
    assert not _flagged(lines, "unlock_share.dash")
    assert not _flagged(lines, "owned_run1.dash")
    # 30% -> 41% is eleven points: flagged
    lines = calibration.compare(_dash_share(30, 100), _dash_share(41, 100))
    assert _flagged(lines, "unlock_share.dash")
    assert _flagged(lines, "owned_last.dash")
    assert _flagged(lines, "runner.owned_run1.dash")
    # 2% -> 4% doubles, but a small share moving two points is noise
    assert not _flagged(calibration.compare(_dash_share(2, 100), _dash_share(4, 100)), "unlock_share.dash")


def test_compare_catches_a_move_reached_less_often_at_the_same_median_time():
    lines = calibration.compare(_dash_share(33, 100), _dash_share(10, 100))
    assert not _flagged(lines, "unlock_s.dash")
    assert _flagged(lines, "unlock_share.dash")
    assert _flagged(lines, "owned_run1.dash")


def test_compare_counts_a_share_that_disappears_as_zero():
    before = calibration.summary([_run("runner", 100.0, 500.0, "spikes")] * 19
                                 + [_run("runner", 100.0, 500.0, "pit")])
    after = calibration.summary([_run("runner", 100.0, 500.0, "spikes")] * 20)
    lines = calibration.compare(before, after)
    assert not _flagged(lines, "causes.pit")        # 5% -> 0%: five points
    assert "0.05 -> 0" in _line(lines, "causes.pit")
    lines = calibration.compare(_seconds(100.0), calibration.summary([_run("runner", 100.0, 500.0, "phantom")]))
    assert _flagged(lines, "causes.spikes")
    assert _flagged(lines, "causes.phantom")


def test_compare_flags_a_median_that_appears_or_disappears():
    lines = calibration.compare(_dash_share(0, 10), _dash_share(5, 10))
    assert _flagged(lines, "unlock_s.dash")


def test_compare_prints_the_sample_size_beside_each_median():
    lines = calibration.compare(calibration.summary(RUNS), calibration.summary(RUNS[:2]))
    assert _line(lines, "median_s").endswith("n=3/2")
    assert _line(lines, "unlock_s.dash").endswith("n=1/0")
    assert _line(lines, "runner.unlock_s.double_jump").endswith("n=2")
    assert "n=" not in _line(lines, "unlock_share.double_jump")


def test_a_run_from_after_moves_were_earned_has_nothing_unlocked():
    """tools/sim_careers.py stopped writing "unlocked" once every move came from the first run:
    such a run summarises as unlocking nothing, so a new career compares against an old baseline."""
    now = {k: v for k, v in _run("runner", 70.0, 600.0, "phantom", met={"spikes": 6.0}).items() if k != "unlocked"}
    s = calibration.summary(RUNS + [now])
    assert s["median_m"] == 550.0 and s["unlock_share"]["double_jump"] == pytest.approx(3 / 4)
