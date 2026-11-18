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


def test_a_chain_is_dropped_if_its_wind_up_would_be_out_of_sight():
    """A chained rage begun off the screen came back at 2.5x: the catch-up's cheat, its tell unseen."""
    s = _sim('hard')
    e = _run_out_stealth(s)
    assert e.chain_wait > 0
    for _ in range(tuning.PHANTOM_CHAIN_GAP_FRAMES + e.tell_frames + 5):
        e.world_x = s.player.world_x - game.SPAWN_X - 200
        _step(s)
    assert e.chains == 0 and e.telegraph is None and e.current_ability is None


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


# ---- a dodge ---------------------------------------------------------------------------------------------

FIRE = Keys({game.pygame.K_f})


def _bare(s):
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    s.calendar = False
    return s


def _facing(level, roll, gap=120, seed=3):
    """The runner with a charge in hand and the Phantom *gap* behind on the street, its rolls fixed
    (*roll* None: the run's own)."""
    set_seed(seed)
    s = make_sim(dict(tuning.STARTER_LOADOUT))
    s.play_level = level
    s = _bare(s.reset())
    s.game_time = 60.0
    _step(s, 20)
    p, e = s.player, s.enemy
    e.world_x, e.vx, e.vy, e.y = p.world_x - gap, 0.0, 0.0, float(game.GROUND_Y)
    e.ability_cycle_timer, e.telegraph, e.telegraph_timer = -10_000, None, 0
    if roll is not None:
        e.rng = _Roll(roll)
    p.charges = p.charges_max
    _step(s)
    return s


def _fire(s, frames=20):
    """Fire, and watch the bolt out: whether it stunned the Phantom."""
    s.player.health = s.player.max_health
    s.step(1 / 60, FIRE)
    stunned = False
    for _ in range(frames):
        _step(s)
        stunned = stunned or s.enemy.stunned > 0
    return stunned


def test_on_hard_it_can_hop_a_shot_fired_at_it_and_the_shot_passes_under():
    s = _facing('hard', 0.0)
    e = s.enemy
    ground = e.y
    s.step(1 / 60, FIRE)
    hopped = False
    for _ in range(20):
        _step(s)
        hopped = hopped or e.y < ground - 20
        assert e.stunned <= 0
    assert hopped and e.dodges == 1 and e.dodge_reads == 1


@pytest.mark.parametrize('level', ['easy', 'normal'])
def test_only_hard_dodges(level):
    s = _facing(level, 0.0)
    assert _fire(s) and s.enemy.dodges == 0


def test_hard_does_not_dodge_every_shot():
    s = _facing('hard', tuning.DIFFICULTY['hard']['dodge'])       # the roll that just misses
    assert _fire(s) and s.enemy.dodges == 0


def test_a_counter_on_its_wind_up_always_lands_even_on_hard():
    s = _facing('hard', 0.0)
    e = s.enemy
    e.telegraph, e.telegraph_timer = 'rage', 60
    assert _fire(s) and e.dodges == 0


def test_a_shot_from_too_near_cannot_be_dodged():
    s = _facing('hard', 0.0, gap=tuning.PHANTOM_DODGE_MIN_PX)
    assert _fire(s) and s.enemy.dodges == 0


def test_a_second_shot_as_it_lands_from_a_dodge_gets_it():
    s = _facing('hard', 0.0)
    e = s.enemy
    assert not _fire(s, 5)
    assert e.dodges == 1
    while not e.on_ground:
        _step(s)
    e.world_x = s.player.world_x - 120
    s.player.charges = s.player.charges_max
    s.player.fireball_cooldown = 0
    _step(s)
    assert _fire(s) and e.dodges == 1


def test_with_the_run_s_own_rolls_it_dodges_some_point_blank_shots_and_not_all():
    dodged = []
    for seed in range(24):
        s = _facing('hard', None, seed=seed)
        _fire(s)
        dodged.append(s.enemy.dodges)
    assert 0 < sum(dodged) < len(dodged)
