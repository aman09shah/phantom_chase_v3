"""Is it still a game?

Every change to how the chaser behaves risks this, and a crash-free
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

FULL_SPEED = Keys()   # nothing held: the runner runs at full speed, as holding Right once did


def chase_stats(seed, keys=FULL_SPEED, max_steps=3600):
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


def test_a_runner_stood_against_a_wall_under_a_ledge_is_not_safe_there():
    """Seed 4's street: a wall ~119 m in with a ledge over it.  The Phantom hopped the wall onto
    the ledge, and at the ledge's end jumped the drop as if it were a pit, landed back on the
    ledge and did it again: a runner who never moved from the wall was never touched.  Only the
    Cyber Gun arriving at 30 s had been ending that run."""
    set_seed(4)
    sim = make_sim()
    sim.reset()
    sim.calendar = False                             # nothing but the Phantom
    for _ in range(90 * 60):
        if sim.step(1 / 60, Keys())["died"]:
            break
    assert sim.player.health <= 0 and sim.player.last_hurt_by == "phantom"


def test_an_idle_player_is_caught_quickly():
    """Doing nothing at all -- not a jump, not a dash -- should be punished well inside a normal run."""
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
        sim.step(1 / 60, FULL_SPEED)

    enemy, player = sim.enemy, sim.player
    sprint_speed = enemy.speed * enemy.SPRINT_MULT
    assert sprint_speed > player.vx, (
        f"sprint {sprint_speed:.2f}px/frame cannot catch a player at {player.vx:.2f}")


# ---------------------------------------------------------------------------
# long runs
# ---------------------------------------------------------------------------
# Everything above ends when the player dies, around t=20s -- before the chaser
# has met much terrain.  A person who dodges well plays for minutes, and that is
# where it used to get trapped: walking into a barrier or a low ledge on flat
# ground, it zeroed its velocity every frame, and the hop meant to clear the
# obstacle checked on_ground inside the collision loop, where it is never true
# on the flat.  The chaser stood there for the rest of the run.  Keeping the
# player alive is what exposes that.

LONG_SEEDS = tuple(range(8))


def immortal_chase(seed, steps=7200, keys=FULL_SPEED):
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    longest_freeze = freeze = onscreen = 0
    for _ in range(steps):
        sim.player.health = sim.player.max_health
        x0 = sim.enemy.world_x
        sim.step(1 / 60, keys)
        enemy = sim.enemy
        trying = enemy.current_action in ("advance", "sprint", "jump", "ability")
        # Standing still beside the player is arriving, not being trapped: an
        # immortal player can be pinned against a ledge too, and the chaser
        # correctly stops next to them.
        away = abs(sim.player.world_x - enemy.world_x) > 60
        if trying and away and enemy.stunned == 0 and abs(enemy.world_x - x0) < 0.01:
            freeze += 1
            longest_freeze = max(longest_freeze, freeze)
        else:
            freeze = 0
        screen_x = enemy.world_x - sim.camera.x
        onscreen += -100 < screen_x < game.WIDTH + 100
    return {"longest_freeze": longest_freeze, "onscreen_fraction": onscreen / steps}


@pytest.mark.parametrize("seed", LONG_SEEDS)
def test_the_chaser_is_never_trapped_by_terrain(seed):
    """Over two minutes the chaser never stands still for a second while moving."""
    stats = immortal_chase(seed)
    assert stats["longest_freeze"] < 60, (
        f"seed {seed}: chaser frozen {stats['longest_freeze']} frames "
        f"while trying to move")


@pytest.mark.parametrize("seed", LONG_SEEDS)
def test_the_chaser_stays_on_screen_over_a_long_run(seed):
    stats = immortal_chase(seed)
    assert stats["onscreen_fraction"] >= 0.90, (
        f"seed {seed}: chaser visible only {stats['onscreen_fraction']:.0%} of a 2-minute run")
