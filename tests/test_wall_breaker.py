"""Wall Breaker (Phase Dash's top level): a dash that meets a street wall smashes it and runs on.

Aman's list of 15 November asked for a dash that breaks the walls in front of it.  A bulkhead
stays Breakthrough's to smash, and a wall a versus Phantom raises stays standing: its player
paid for it.
"""

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame
AHEAD = 110                     # the wall's near face this far in front of the runner's centre


def _run_at(wall, dash_level, frames=40):
    """A runner at *dash_level* dashing at *wall* (put down AHEAD in front); (sim, wall)."""
    set_seed(0)
    sim = make_sim({"dash": dash_level}, sound=CountingSound())
    sim.reset()
    _land(sim)
    p = sim.player
    wall.x, wall.y = p.world_x + AHEAD + wall.width // 2, p.y
    sim.world.obstacles[:] = [wall]
    for f in range(frames):
        sim.step(1 / 60, Keys({pg.K_LSHIFT} if f == 0 else ()))
    return sim, wall


def _land(sim):
    """The run starts with the runner in the air: let it come down on the street first."""
    sim.enemy.active = False                        # nothing else in the street
    sim.world.obstacles[:] = []
    for _ in range(60):
        sim.step(1 / 60, Keys(()))
    assert sim.player.on_ground


def _wall(**kw):
    return game.Obstacle(0, game.GROUND_Y, 'barrier', **kw)


def test_a_top_level_dash_smashes_a_wall_and_runs_on():
    sim, wall = _run_at(_wall(), game.DASH_WALL_BREAK_LEVEL)
    assert not wall.active
    assert sim.player.world_x > wall.get_rect().right
    assert sim.walls_smashed == 1
    assert sim.sound.counts.get('smash', 0) == 1


def test_a_dash_below_the_top_level_is_stopped_by_it():
    sim, wall = _run_at(_wall(), game.DASH_WALL_BREAK_LEVEL - 1)
    assert wall.active
    assert sim.player.world_x < wall.get_rect().left
    assert sim.walls_smashed == 0


def test_running_into_it_without_dashing_smashes_nothing():
    set_seed(0)
    sim = make_sim({"dash": game.DASH_WALL_BREAK_LEVEL}, sound=CountingSound())
    sim.reset()
    _land(sim)
    wall = _wall()
    wall.x, wall.y = sim.player.world_x + AHEAD + wall.width // 2, sim.player.y
    sim.world.obstacles[:] = [wall]
    for _ in range(40):
        sim.step(1 / 60, Keys(()))
    assert wall.active


def test_a_bulkhead_is_still_breakthrough_s_to_smash():
    sim, step = _run_at(_wall(group=7, height=game.BULKHEAD_STEP_RISE), game.DASH_WALL_BREAK_LEVEL)
    assert step.active and sim.walls_smashed == 0 and sim.bulkheads_broken == 0


def test_a_wall_a_versus_phantom_raised_stays_standing():
    raised = _wall(height=game.VERSUS_WALL_H)
    raised.raised = True
    sim, wall = _run_at(raised, game.DASH_WALL_BREAK_LEVEL)
    assert wall.active and sim.walls_smashed == 0


def test_a_smashed_wall_leaves_rubble_that_trips_nothing():
    """Its shards lie in the street, but only a bulkhead's trip the Phantom: the dash is not
    another stun to chain (the stun share is watched; see tests/test_hard_phantom.py)."""
    sim, _ = _run_at(_wall(), game.DASH_WALL_BREAK_LEVEL)
    fields = [f for f in sim.rubble if f.kind == 'wall']
    assert len(fields) == 1 and not fields[0].armed


def test_it_survives_a_rollback():
    sim, _ = _run_at(_wall(), game.DASH_WALL_BREAK_LEVEL)
    saved = sim.snapshot()
    sim.walls_smashed = 99
    sim.restore(saved)
    assert sim.walls_smashed == 1
