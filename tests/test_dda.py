"""Roadmap 5.4: the threat-difficulty knob a DDA controller turns."""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

FORWARD = Keys({game.pygame.K_RIGHT})


class Constant:
    """A controller that always asks for the same offset."""

    def __init__(self, value):
        self.value = value
        self.resets = 0

    def reset(self):
        self.resets += 1

    def offset(self, sim):
        return self.value


def _sim(dda=None, frames=1):
    set_seed(3)
    sim = make_sim()
    sim.dda = dda
    sim.reset()
    for _ in range(frames):
        sim.step(1 / 60, FORWARD)
    return sim


def test_without_a_controller_threat_difficulty_is_plain_difficulty():
    sim = _sim(frames=600)
    assert sim.dda_offset == 0.0
    assert sim.threat_difficulty == sim.difficulty


def test_an_offset_moves_the_threats_and_not_the_player():
    plain, pushed = _sim(), _sim(Constant(5.0))
    assert pushed.threat_difficulty == pytest.approx(plain.difficulty + 5.0)
    assert pushed.enemy.difficulty == int(plain.difficulty + 5.0)
    assert pushed.enemy.difficulty > plain.enemy.difficulty
    assert pushed.cyber_gun.no_damage_threshold < plain.cyber_gun.no_damage_threshold
    assert pushed.heli_bomber._difficulty > plain.heli_bomber._difficulty
    # the player's own speed and the level stay tied to distance
    assert pushed.player.scroll_speed == plain.player.scroll_speed
    assert pushed.difficulty == plain.difficulty


def test_a_negative_offset_cannot_push_difficulty_below_zero():
    sim = _sim(Constant(-10.0))
    assert sim.threat_difficulty == 0.0
    assert sim.enemy.difficulty == 0


def test_starting_a_run_resets_the_controller():
    controller = Constant(1.0)
    sim = _sim(controller)
    before = controller.resets
    sim.reset()
    assert controller.resets == before + 1
