"""Roadmap 6.3: the level generator's difficulty as a knob a controller turns."""

import statistics

import pytest

from phantom.dda import evaluate
from phantom.dda.dataset import run_session
from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.archetypes import make_profile
from phantom.runner import make_sim
from phantom.seeding import set_seed


class _Fixed:
    """A controller that always answers the same offset."""

    def __init__(self, value):
        self.value, self.resets = value, 0

    def reset(self):
        self.resets += 1

    def offset(self, sim):
        return self.value


def test_the_offset_shifts_chunk_difficulty_within_its_range():
    world = game.InfiniteWorldGenerator()
    assert world.get_difficulty(16) == 2.0
    world.difficulty_offset = 3.0
    assert world.get_difficulty(16) == 5.0
    world.difficulty_offset = -4.0
    assert world.get_difficulty(16) == 0.0


def test_the_level_goes_on_getting_harder_past_the_knee():
    # Difficulty used to stop dead at 8, which a run reaches about a kilometre in,
    # so every chunk after that came out of identical odds however far you got.
    world = game.InfiniteWorldGenerator()
    knee = int(game.LEVEL_DIFFICULTY_KNEE * 8)              # difficulty 8.0 -> chunk 64
    assert world.get_difficulty(knee - 8) == game.LEVEL_DIFFICULTY_KNEE - 1   # below it, unchanged
    assert world.get_difficulty(knee) == game.LEVEL_DIFFICULTY_KNEE
    later = world.get_difficulty(knee * 2)
    assert game.LEVEL_DIFFICULTY_KNEE < later < game.LEVEL_DIFFICULTY_MAX     # ...and keeps climbing
    assert world.get_difficulty(knee * 20) == game.LEVEL_DIFFICULTY_MAX       # but does stop somewhere


def _terrain_count_span(first, last, seed):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.allowed_obstacle_types = ["barrier", "hazard"]
    for chunk in range(first, last):
        world.generate_chunk(chunk)
    return len(world.gaps) + len(world.obstacles)


def test_a_later_stretch_of_the_same_district_is_denser():
    # Both stretches are Skyway -- 76 chunks apart is four districts -- so the only
    # difference is how deep into the run they sit.  One chunk of terrain is noisy
    # (sd ~3.5 per 19-chunk stretch against a mean of ~33), and the effect is a
    # gentle one, so this averages over enough seeds to see it at all: about 33
    # obstacles and gaps at the old ceiling against about 36 far past it.
    seeds = range(40)
    early = statistics.mean(_terrain_count_span(64, 83, s) for s in seeds)
    late = statistics.mean(_terrain_count_span(292, 311, s) for s in seeds)
    assert late > early + 1.5


def test_the_sim_hands_the_level_controller_to_the_generator_and_not_the_threats():
    set_seed(0)
    sim = make_sim()
    sim.level_dda = _Fixed(-2.5)
    sim.reset()
    assert sim.level_dda.resets == 1
    sim.step(1 / 60, Keys())
    assert sim.world.difficulty_offset == -2.5
    assert sim.threat_difficulty == sim.difficulty


def _terrain_count(offset, seed=3, chunks=40):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.allowed_obstacle_types = ["barrier", "hazard"]
    world.difficulty_offset = offset
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return len(world.gaps) + len(world.obstacles)


def test_harder_levels_hold_more_gaps_and_obstacles():
    assert _terrain_count(4.0) > _terrain_count(0.0) > _terrain_count(-4.0)


def test_a_session_reports_the_level_offset():
    row = run_session(make_profile("dasher", 0), seed=123, cap_frames=300, level_dda=_Fixed(1.5))
    assert row["mean_level_offset"] == pytest.approx(1.5)
    assert row["mean_offset"] == 0.0


def test_each_condition_builds_its_own_controllers():
    assert evaluate.make_controllers("off", "results/phase05") == (None, None)
    threat, level = evaluate.make_controllers("level", "results/phase05")
    assert threat is None and level.predictor is not None
    threat, level = evaluate.make_controllers("both", "results/phase05")
    assert threat is not level and threat.predictor is not None and level.predictor is not None
    with pytest.raises(ValueError):
        evaluate.make_controllers("sideways", "results/phase05")


def test_the_summary_reports_level_offsets_per_family():
    rows = []
    for condition, level in (("off", 0.0), ("level", -1.0)):
        for i, family in enumerate(("dasher", "gunner", "dasher", "gunner")):
            rows.append({"condition": condition, "player_id": f"{family}-{i}", "family": family,
                         "seconds": 60.0 + 10 * i, "died": True, "hits_per_min": 8.0 + i,
                         "mean_offset": 0.0, "mean_level_offset": level})
    summary = evaluate.summarise(rows, {"low": 8.0, "high": 10.0})
    assert summary["conditions"]["level"]["families"]["dasher"]["mean_level_offset"] == -1.0
    assert "survival_sd_ratio_ci" in summary["conditions"]["level"]
