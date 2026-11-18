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


# ---- a quicker recovery --------------------------------------------------------------------------------

def _shot(s, e):
    """A runner's blaster bolt landing on *e* from point blank."""
    p = s.player
    fb = game.Fireball(e.world_x + 10, e.y - e.height // 2, -1, True)
    fb.stun, fb.owner = tuning.FIREBALL_STUN, p
    return e.check_hit([fb], s.particles, s.sound)


def _held_by(level, shots):
    s = _sim(level)
    e = s.enemy
    e.world_x = s.player.world_x - 100
    e.telegraph = None
    for _ in range(shots):
        assert _shot(s, e)
    return e.stunned


@pytest.mark.parametrize('shots, normal', [(1, tuning.FIREBALL_STUN),
                                           (2, tuning.FIREBALL_STUN + tuning.FIREBALL_STUN_BURST),
                                           (3, tuning.BLASTER_STUN_CAP)])
def test_on_hard_each_blaster_tier_holds_it_its_share_as_long(shots, normal):
    share = tuning.DIFFICULTY['hard']['stun']
    assert _held_by('normal', shots) == normal
    assert _held_by('hard', shots) == pytest.approx(normal * share, abs=1)
    assert _held_by('hard', shots) < normal


def test_on_hard_the_tiers_still_climb_and_the_lock_still_locks():
    held = [_held_by('hard', n) for n in (1, 2, 3)]
    assert held[0] < held[1] < held[2]
    s = _sim('hard')
    e = s.enemy
    e.world_x = s.player.world_x - 100
    for _ in range(3):
        _shot(s, e)
    assert e.locked


def test_on_hard_the_trap_throws_it_as_far_and_jams_it_as_long_but_it_is_down_less():
    got = {}
    for level in ('normal', 'hard'):
        s = _sim(level)
        e = s.enemy
        s._jam(e, s._events())
        got[level] = (e.stunned, e.knockback, e.jammed)
    share = tuning.DIFFICULTY['hard']['stun']
    assert got['hard'][0] == pytest.approx(got['normal'][0] * share, abs=1)
    assert got['hard'][0] < got['normal'][0]
    assert got['hard'][1:] == got['normal'][1:]
