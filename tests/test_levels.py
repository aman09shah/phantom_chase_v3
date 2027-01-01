"""The level generator's difficulty: how far it climbs, and what it does to the street."""

import statistics

from phantom.headless import game
from phantom.seeding import set_seed


def test_distance_sets_a_chunks_difficulty():
    world = game.InfiniteWorldGenerator()
    assert world.get_difficulty(0) == 0.0
    assert world.get_difficulty(16) == 2.0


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


def _terrain_count(difficulty, seed=3, chunks=40):
    """Gaps and obstacles in *chunks* chunks all generated at one *difficulty*."""
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.allowed_obstacle_types = ["barrier", "hazard"]
    world.get_difficulty = lambda chunk_id: difficulty
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return len(world.gaps) + len(world.obstacles)


def test_harder_levels_hold_more_gaps_and_obstacles():
    calm, middling, hard = (statistics.mean(_terrain_count(d, seed) for seed in range(12)) for d in (0.0, 4.0, 8.0))
    assert hard > middling > calm
