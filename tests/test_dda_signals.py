"""Roadmap 5.1-5.3: the run tracker, session runner, skill regressor and flow band."""

import pytest

from phantom.dda import dataset, skill
from phantom.dda.signals import FEATURES, RunTracker
from phantom.nulls import CountingSound
from phantom.players import archetypes
from phantom.runner import make_sim
from phantom.seeding import set_seed


def test_tracker_counts_frames_hits_and_actions():
    sound = CountingSound()
    set_seed(8)
    sim = make_sim(archetypes.ALL_ABILITIES, sound=sound)
    sim.reset()
    player = archetypes.make_player("dasher", 1)
    tracker = RunTracker()
    tracker.observe(sim)
    drops, previous = 0, sim.player.health
    for step in range(1200):
        sim.step(1 / 60, player(sim, step))
        tracker.observe(sim)
        drops += sim.player.health < previous
        previous = sim.player.health
    assert tracker.frames == 1200
    assert tracker.hits == drops
    assert tracker.jumps == sound.counts.get("jump", 0) + sound.counts.get("double_jump", 0)
    assert tracker.dashes == sound.counts.get("dash", 0)
    assert set(tracker.features()) == set(FEATURES)


def test_windowed_hit_rate_counts_only_recent_hits():
    tracker = RunTracker()
    tracker.frames = 3600                    # one minute in
    tracker.hit_frames = [100, 200, 3000, 3500]
    tracker.hits = 4
    assert tracker.hits_per_minute() == pytest.approx(4.0)
    assert tracker.hits_per_minute(window_seconds=15) == pytest.approx(2 / 0.25)


def test_a_session_is_reproducible_and_has_a_target():
    profile = archetypes.make_profile("gunner", 4)
    first = dataset.run_session(profile, seed=12, cap_frames=3600)
    assert first == dataset.run_session(profile, seed=12, cap_frames=3600)
    if first["seconds"] >= dataset.EARLY_SECONDS + dataset.MIN_LATE_SECONDS:
        assert first["early"] is not None and first["late_hits_per_min"] is not None


def test_a_session_records_the_controllers_offset():
    class Constant:
        def reset(self):
            pass

        def offset(self, sim):
            return 2.0

    row = dataset.run_session(archetypes.make_profile("hopper", 2), seed=5,
                              dda=Constant(), cap_frames=600)
    assert row["mean_offset"] == pytest.approx(2.0, abs=0.05)


def _synthetic_rows(n_players=30):
    rows = []
    for i in range(n_players):
        rate = 2.0 + i * 0.3                                  # a stable per-player trait
        for k in range(3):
            early = {f: 0.0 for f in FEATURES}
            early["hits_per_min"] = rate + (k - 1) * 0.1
            rows.append({"player_id": f"p{i}", "family": "x", "seconds": 60.0 + i,
                         "hits_per_min": rate, "early": early,
                         "late_hits_per_min": rate})
    return rows


def test_persistence_beats_the_mean_when_the_rate_is_a_trait():
    cv = skill.cross_validate(_synthetic_rows())
    assert cv["models"]["persistence"]["mae"] < cv["models"]["mean"]["mae"]
    assert cv["n_players"] == 30


def test_flow_band_comes_from_the_middle_survival_tercile():
    band = skill.flow_band(_synthetic_rows())
    # players 10-19 by survival, whose rates run 5.0-7.7
    assert 5.0 <= band["low"] <= band["target"] <= band["high"] <= 7.7
    assert band["players"] == 10
