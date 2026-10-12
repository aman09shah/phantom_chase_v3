"""Adrenaline Rush: a catch you live through goes off around you, and that is what stuns it.

The Phantom used to stagger from its own catch, which read as nothing at all: it had
caught you, and then it stopped.  Now the catch sets off a blast around the runner,
and the Phantom is thrown back by it.
"""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase.tuning import ADRENALINE_FRAMES, CATCH_PUSHBACK_PX

pg = game.pygame


@pytest.fixture
def sim():
    set_seed(0)
    sim = make_sim({}, sound=CountingSound())
    sim.reset()
    sim.game_time = 20.0
    return sim


def _caught(sim, health=None):
    p, e = sim.player, sim.enemy
    if health is not None:
        p.health = health
    p.invincible = 0
    e.world_x, e.y = p.world_x - 10, p.y
    e.stunned = e.attack_cooldown = 0
    return p, e


def test_a_catch_you_live_through_sets_off_a_blast_around_you(sim):
    p, e = _caught(sim)
    sim.step(1 / 60, Keys())
    assert len(sim.blasts) == 1
    blast = sim.blasts[0]
    assert abs(blast.x - p.world_x) < 40 and abs(blast.y - (p.y - p.height / 2)) < 40
    assert e.stunned > 0


def test_a_catch_that_ends_the_run_sets_off_nothing(sim):
    _caught(sim, health=1)
    events = sim.step(1 / 60, Keys())
    assert events["died"]
    assert sim.blasts == []


def test_the_blast_throws_the_phantom_back_rather_than_moving_it_in_a_frame(sim):
    p, e = _caught(sim)
    before = e.world_x
    sim.step(1 / 60, Keys())
    assert 0 < before - e.world_x < CATCH_PUSHBACK_PX * 0.6        # on its way, not there
    for _ in range(20):
        e.update(p, [], sim.particles, 0, sim.game_time, [])
    assert e.knockback == 0
    assert before - e.world_x == pytest.approx(CATCH_PUSHBACK_PX, abs=12)   # it drifts a little while stunned


def test_a_blast_burns_out(sim):
    _caught(sim)
    sim.step(1 / 60, Keys())
    for _ in range(ADRENALINE_FRAMES):
        sim.step(1 / 60, Keys())
    assert sim.blasts == []


def test_the_shell_draws_the_ring_out_from_where_you_were_caught(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.state = game.STATE_PLAYING
    p, e = _caught(shell.sim)
    shell.sim.step(1 / 60, Keys())
    blast = shell.sim.blasts[0]
    blast.age = ADRENALINE_FRAMES // 3
    from phantom_chase import effects
    radius = effects.blast_radius(blast.age)
    cx, cy = int(blast.x - shell.camera.get_x()), int(blast.y)

    def ring_row():
        shell.draw()
        return [game.screen.get_at((cx, cy - int(radius) + dy))[:3] for dy in range(-8, 9)]

    with_blast = ring_row()
    shell.sim.blasts.clear()
    without = ring_row()
    # Along the top of the ring, it lights the scene up in cyan: green and blue, not red
    gain = max((g1 - g0) + (b1 - b0) for (_, g1, b1), (_, g0, b0) in zip(with_blast, without))
    assert gain > 80
