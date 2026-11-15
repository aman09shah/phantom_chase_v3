"""Off the screen behind the runner, the Phantom makes up ground faster than it could on it.

Measured 15 November: against a NORMAL bot it was on screen 10-43% of a run.  It sprinted the whole
time it was off it, but closed at only about 4 px a frame on a runner doing 7, and every blaster
shot, trap and knock cost it 400-900 px it then took five seconds to get back.  A chase nobody can
see is not one.  So past the screen's edge its sprint is PHANTOM_CATCHUP_MULT as fast (scaled by
the difficulty), easing in over PHANTOM_CATCHUP_RAMP: a stun still buys the stun and the room it
opened, and no longer five seconds of an empty street after it."""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

NONE = Keys()
EDGE = game.SPAWN_X                     # the runner's place on the screen: further back is off it
FAR = EDGE + tuning.PHANTOM_CATCHUP_RAMP + 200


def _chaser(dx, level='normal'):
    e = game.ChaserEnemy(0.0, float(game.GROUND_Y))
    e.set_difficulty(level)
    e.speed = e.base_speed = 3.0
    e._last_dx, e._last_dy = float(dx), 0.0
    return e


def _sprint(e):
    e.apply_action(e.ACTIONS.index('sprint'))
    return e.target_vx


def test_on_the_screen_a_sprint_is_what_it_was():
    e = _chaser(EDGE - 20)
    assert _sprint(e) == pytest.approx(e.speed * e.sprint_mult)


def test_far_off_the_screen_it_sprints_faster():
    e = _chaser(FAR)
    assert _sprint(e) == pytest.approx(e.speed * e.sprint_mult * tuning.PHANTOM_CATCHUP_MULT)


def test_it_eases_in_from_the_screen_s_edge():
    half = _sprint(_chaser(EDGE + tuning.PHANTOM_CATCHUP_RAMP / 2))
    plain, full = _sprint(_chaser(EDGE - 20)), _sprint(_chaser(FAR))
    assert half == pytest.approx((plain + full) / 2)


def test_harder_it_makes_up_ground_faster_and_easier_slower():
    got = {lv: _sprint(_chaser(FAR, lv)) / 3.0 for lv in tuning.DIFFICULTIES}
    assert got['easy'] < got['normal'] < got['hard']
    assert got['easy'] > game.ChaserEnemy.SPRINT_MULT           # easy still makes up ground


def test_a_first_run_s_phantom_does_not():
    e = _chaser(FAR)
    e.ease_for_newcomer(1.0)
    assert _sprint(e) == pytest.approx(e.speed * e.sprint_mult)


def test_in_a_rage_it_is_no_faster_than_the_rage():
    e = _chaser(FAR)
    e.rage_active, e.speed = True, 3.0 * tuning.RAGE_SPEED_MULT
    assert _sprint(e) == pytest.approx(e.speed * e.sprint_mult)


def test_a_person_s_phantom_runs_at_its_own_pace():
    e = _chaser(FAR)
    pad = game.PhantomPad()
    pad.sprint = True
    e.pilot = pad
    e._fly(pad)
    assert e.target_vx == pytest.approx(e.speed * e.sprint_mult)


def _bare(s):
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    return s


@pytest.fixture
def sim():
    set_seed(5)
    s = _bare(make_sim(dict(game.STARTER_LOADOUT)).reset())
    s.game_time = 30.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    return s


def _frames_back(s):
    """Frames until it is back on the screen."""
    for f in range(1, 1200):
        s.step(1 / 60, NONE)
        if s.enemy.world_x >= s.camera.x:
            return f
    return 1200


def test_thrown_far_behind_it_is_back_on_the_screen_within_a_second(sim, monkeypatch):
    sim.enemy.world_x = sim.player.world_x - 1500
    assert _frames_back(sim) < 60


def test_without_the_catch_up_the_same_ground_takes_longer(sim, monkeypatch):
    monkeypatch.setattr(game, 'PHANTOM_CATCHUP_MULT', 1.0)
    sim.enemy.world_x = sim.player.world_x - 1500
    assert _frames_back(sim) > 60


# ---- room earned stays earned (Aman, 16 November, HARD) -----------------------------------------
# "It still catches up in the very next moment almost immediately": stunned or thrown, it was carried
# along on the leash, so a 3 s lock left it back on the screen 0.8 s after the lock ended, wherever the
# lock had left it.  The leash now waits out a stun, a throw, and PHANTOM_LEASH_GRACE after them.

def test_stunned_it_keeps_the_room_the_stun_earned(sim):
    p, e = sim.player, sim.enemy
    e.world_x, e.vx, e.knockback, e.stunned = p.world_x - 100, 0.0, 0, 120
    at = e.world_x
    for _ in range(110):
        sim.step(1 / 60, NONE)
    assert e.world_x == pytest.approx(at, abs=2)                    # where it was hit, not carried along
    assert p.world_x - e.world_x > game.SPAWN_X + tuning.PHANTOM_LEASH_PX


def test_a_trap_s_blast_is_kept_in_full(sim):
    p, e = sim.player, sim.enemy
    e.world_x, e.vx, e.stunned = p.world_x - 300, 0.0, 0
    at = e.world_x
    sim._jam(e, sim._events())
    for _ in range(30):
        sim.step(1 / 60, NONE)
    assert e.world_x <= at - tuning.TRAP_BLAST_PX + 2               # BLASTED BACK! +8 m, all 8 of it


def test_the_leash_takes_it_again_once_the_grace_after_a_stun_is_over(sim):
    p, e = sim.player, sim.enemy
    e.world_x, e.vx, e.stunned = p.world_x - 800, 0.0, 30
    for _ in range(30 + tuning.PHANTOM_LEASH_GRACE - 5):
        sim.step(1 / 60, NONE)
    assert e.leash_wait > 0                                         # still its own room
    for _ in range(10):
        sim.step(1 / 60, NONE)
    assert e.leash_wait == 0
    e.world_x = p.world_x - 3000
    sim.step(1 / 60, NONE)
    assert p.world_x - e.world_x <= game.SPAWN_X + tuning.PHANTOM_LEASH_PX + 20
    assert e.leashed > 0


def test_even_stunned_it_is_never_further_off_than_the_far_leash(sim):
    """Stun after stun out of sight left the street empty for 8-13 s of a NORMAL bot's run."""
    p, e = sim.player, sim.enemy
    e.world_x, e.stunned = p.world_x - 5000, 120
    for _ in range(100):
        sim.step(1 / 60, NONE)
        assert p.world_x - e.world_x <= game.SPAWN_X + tuning.PHANTOM_LEASH_FAR_PX + 1
    assert e.stunned > 0 and e.leashed > 0              # the stun is still served


def test_unstunned_it_is_never_further_off_the_screen_than_its_leash(sim):
    p, e = sim.player, sim.enemy
    e.world_x = p.world_x - 3000
    for _ in range(100):
        sim.step(1 / 60, NONE)
        assert p.world_x - e.world_x <= game.SPAWN_X + tuning.PHANTOM_LEASH_PX + 1


def test_the_leash_sets_it_down_on_open_street_not_in_a_pit_or_a_wall(sim):
    p, e, w = sim.player, sim.enemy, sim.world
    back = p.world_x - game.SPAWN_X - tuning.PHANTOM_LEASH_PX
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, int(back) - 100 + 10_000, 100),
                      game.Platform(int(back) + 100, game.GROUND_Y, 10_000_000, 100)]   # a pit where it would land
    e.world_x, e.stunned = p.world_x - 1500, 5
    sim.step(1 / 60, NONE)
    assert not (back - 100 < e.world_x < back + 100) and e.y == game.GROUND_Y


def test_a_person_s_phantom_is_not_on_the_leash(sim):
    e = sim.enemy
    e.pilot = game.PhantomPad()
    e.world_x = sim.player.world_x - 1500
    sim.step(1 / 60, NONE)
    assert sim.player.world_x - e.world_x > 1400
