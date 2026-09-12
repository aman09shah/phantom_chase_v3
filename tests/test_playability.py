"""Is it still a game?

Every phase of the roadmap changes how the chaser behaves, and a crash-free
simulation is not the same as a playable one.  These assert the properties a
player would notice immediately, which unit tests on reward and buckets cannot.

They exist because removing the catch-up override broke exactly this and the
whole suite stayed green: during the 15s opening grace the chaser runs at 55%
speed, the gap reached ~900px, and at the sprint multiplier of the time it took
until t=30s to come back on screen.  For twenty seconds the player was being
chased by something they could not see.
"""

import statistics

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

SEEDS = (0, 1, 2, 3, 4, 5)

# The camera holds the player at x=300 and the renderer culls at -100, so the
# chaser is visible while the gap is under 400px.
VISIBLE_GAP = 400.0

HOLDING_FORWARD = Keys({game.pygame.K_RIGHT})   # the common way to play


def chase_stats(seed, keys=HOLDING_FORWARD, max_steps=3600):
    set_seed(seed)
    sim = make_sim()
    sim.reset()

    onscreen = 0
    gaps = []
    steps = 0
    for steps in range(1, max_steps + 1):
        events = sim.step(1 / 60, keys)
        gap = sim.player.world_x - sim.enemy.world_x
        gaps.append(gap)
        screen_x = sim.enemy.world_x - sim.camera.x
        if -100 < screen_x < game.WIDTH + 100:
            onscreen += 1
        if events["died"]:
            break

    return {
        "steps": steps,
        "onscreen_fraction": onscreen / steps,
        "max_gap": max(gaps),
        "mean_gap": statistics.fmean(gaps),
        "died": sim.player.health <= 0,
    }


@pytest.mark.parametrize("seed", SEEDS)
def test_the_chaser_stays_on_screen(seed):
    """A player holding forward must be able to see what is chasing them."""
    stats = chase_stats(seed)
    assert stats["onscreen_fraction"] >= 0.90, (
        f"seed {seed}: chaser visible only "
        f"{stats['onscreen_fraction']:.0%} of frames, max gap {stats['max_gap']:.0f}px")


@pytest.mark.parametrize("seed", SEEDS)
def test_the_gap_never_runs_away(seed):
    """The chaser must recover a gap, not merely shrink it slowly.

    A cap a little above the visible range allows brief excursions — a knockback
    or a dash — while still failing if the chase becomes unrecoverable.
    """
    stats = chase_stats(seed)
    assert stats["max_gap"] < VISIBLE_GAP * 1.6, (
        f"seed {seed}: gap reached {stats['max_gap']:.0f}px")


@pytest.mark.parametrize("seed", SEEDS)
def test_the_chaser_eventually_catches_a_forward_running_player(seed):
    """The scripted chaser is a threat, not scenery."""
    stats = chase_stats(seed, max_steps=7200)
    assert stats["died"], f"seed {seed}: player survived 120s untouched"


def test_an_idle_player_is_caught_quickly():
    """Standing still should be punished well inside a normal run."""
    stats = chase_stats(0, keys=Keys(), max_steps=7200)
    assert stats["died"]
    assert stats["steps"] < 3600


def test_sprint_can_out_pace_a_forward_running_player():
    """The property the sprint multiplier exists to guarantee.

    A chaser whose top speed is below the player's is in a near-absorbing
    state once the gap opens: no action recovers it, so the episode is decided
    before the policy gets a say.
    """
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for _ in range(1200):                      # past the opening grace
        sim.step(1 / 60, HOLDING_FORWARD)

    enemy, player = sim.enemy, sim.player
    sprint_speed = enemy.speed * enemy.SPRINT_MULT
    assert sprint_speed > player.vx, (
        f"sprint {sprint_speed:.2f}px/frame cannot catch a player at {player.vx:.2f}")
