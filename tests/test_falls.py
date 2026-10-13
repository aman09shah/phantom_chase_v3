"""A fall costs a pip, like every other hit, and puts you back on the far edge.

It used to end the run outright whatever was left: in the run history a fifth of all runs
ended in a pit, half of them in Rookie, with pips to spare -- the one hit the integrity pips
did not count.
"""

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


def _over_a_pit(health=None):
    """A runner falling into a pit 90 px wide, ground both sides of it."""
    set_seed(1)
    sim = make_sim()
    sim.reset()
    p = sim.player
    near = game.Platform(p.world_x - 400, game.GROUND_Y, 440, 150)
    far = game.Platform(p.world_x + 130, game.GROUND_Y, 1200, 150)
    sim.world.platforms[:] = [near, far]
    sim.world.obstacles.clear()
    p.world_x += 80                         # over the middle of it
    p.y, p.vy, p.on_ground = float(game.GROUND_Y + 20), 4.0, False
    if health is not None:
        p.health = health
    return sim, far


def _fall(sim, frames=120):
    for _ in range(frames):
        events = sim.step(1 / 60, Keys())
        if events['died'] or sim.player.y <= game.GROUND_Y:
            return events
    return events


def test_a_fall_costs_one_pip_and_puts_you_back_on_the_far_edge():
    sim, far = _over_a_pit()
    p = sim.player
    events = _fall(sim)
    assert not events['died'], "a fall ended a run with pips left"
    assert p.health == p.max_health - game.PIT_DAMAGE
    assert p.last_hurt_by == 'pit'
    assert far.x <= p.world_x - p.width / 2 < far.x + 3 * game.PIT_RESPAWN_IN
    assert p.y == game.GROUND_Y and p.on_ground
    assert p.invincible > 0, "back on the street with nothing to recover in"


def test_a_fall_on_the_last_pip_still_ends_the_run():
    sim, _ = _over_a_pit(health=game.PIT_DAMAGE)
    events = _fall(sim)
    assert events['died'] and sim.player.last_hurt_by == 'pit'


def test_a_fall_is_counted_as_a_hit_by_the_game(tmp_path, monkeypatch):
    """The flash, the run history and the Cyber Gun all read a hit off the pips going down."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    sim, far = _over_a_pit()
    g.sim.world, g.sim.player = sim.world, sim.player
    for _ in range(120):
        g.update(1 / 60)
        if g.player.y <= game.GROUND_Y:
            break
    assert g.state == game.STATE_PLAYING
    assert g._run_hits.get('pit') == 1 and g.damage_flash > 0
