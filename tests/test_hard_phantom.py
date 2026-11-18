"""HARD is hard by what the Phantom does, not by how fast it comes back (Aman, 18 November: "it
shouldnt be just the very unrealistic catchup speed to make the hard mode hard").  Each of these is
a share in its DIFFICULTY row, none of it on NORMAL: tricks chained, a quicker recovery, and a dodge.
(The shorter tell is tests/test_phantom_tell.py's.)"""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

NONE = Keys()


def _sim(level, seed=0):
    set_seed(seed)
    s = make_sim({'dash': 2}, sound=CountingSound())        # rage waits for the dash
    s.play_level = level
    s.reset()
    s.game_time = 60.0                                       # past the opening grace
    return s


def _step(s, n=1):
    for _ in range(n):
        s.player.health = s.player.max_health
        s.step(1 / 60, NONE)


class _Roll:
    """The run's stream, with the next rolls fixed."""
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


def _run_out_stealth(s, roll=0.0):
    """Stealth, a frame from running its course, with the chain's roll fixed at *roll*."""
    e = s.enemy
    e.ability_cycle_index = game.ChaserEnemy.ABILITY_CYCLE.index('rage')   # rage comes next
    e._begin_ability('stealth')
    e.ability_timer = 1
    e.rng = _Roll(roll)
    _step(s)
    assert e.current_ability is None
    return e


# ---- chained tricks ---------------------------------------------------------------------------------

def test_on_hard_a_trick_that_runs_its_course_can_be_followed_by_the_next_after_a_short_gap():
    s = _sim('hard')
    e = _run_out_stealth(s)
    gap = 0
    while e.telegraph is None and gap < 200:
        _step(s)
        gap += 1
    assert e.telegraph == 'rage'
    assert gap == pytest.approx(tuning.PHANTOM_CHAIN_GAP_FRAMES, abs=1)
    assert gap < tuning.PHANTOM_ABILITY_COOLDOWN                     # well inside its old cooldown
    _step(s, e.tell_frames + 1)
    assert e.current_ability == 'rage' and e.chained and e.chains == 1


def test_the_second_of_a_chain_is_never_followed_by_a_third():
    s = _sim('hard')
    e = _run_out_stealth(s)
    _step(s, tuning.PHANTOM_CHAIN_GAP_FRAMES + e.tell_frames + 2)
    assert e.current_ability == 'rage'
    e.ability_timer = 1
    _step(s, 1 + tuning.PHANTOM_CHAIN_GAP_FRAMES + 5)
    assert e.chain_wait == 0 and e.telegraph is None and e.chains == 1


@pytest.mark.parametrize('level', ['easy', 'normal'])
def test_only_hard_chains(level):
    s = _sim(level)
    e = _run_out_stealth(s)
    assert e.chain_wait == 0
    _step(s, tuning.PHANTOM_CHAIN_GAP_FRAMES + 5)
    assert e.telegraph is None and e.chains == 0


def test_hard_does_not_chain_every_trick():
    s = _sim('hard')
    e = _run_out_stealth(s, roll=tuning.DIFFICULTY['hard']['chain'])    # the roll that just misses
    assert e.chain_wait == 0 and e.chain_next is None


def test_a_stun_in_the_gap_spoils_the_chain():
    s = _sim('hard')
    e = _run_out_stealth(s)
    _step(s, 5)
    e.stun(30)
    _step(s, 40 + tuning.PHANTOM_CHAIN_GAP_FRAMES)
    assert e.chains == 0 and e.current_ability is None


def test_a_trick_cut_short_is_not_chained():
    s = _sim('hard')
    e = s.enemy
    e._begin_ability('rage')
    e.rng = _Roll(0.0)
    s._jam(e, s._events())                                       # the trap ends it at once
    _step(s, tuning.PHANTOM_CHAIN_GAP_FRAMES + 5)
    assert e.chain_wait == 0 and e.chains == 0
