"""The Cyber Gun is a sentry to out-think, not a shot to jump (scored 6/10: "one more thing to jump").

It LOCKS the height it will fire along when it starts to charge, and shows it: a sight line across
the screen with the reticle on it.  So it is answered by not being on the line when the shot
comes -- jump, drop, or bait it high and run under -- where it used to follow the runner until
the frame it fired.  Late in a run it fires two, the second locked afresh after the first."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, NullParticles
from phantom_chase import tuning

CHARGE = tuning.CYBER_GUN_CHARGE_FRAMES


def _gun(player):
    gun = game.CyberGun()
    gun.active, gun.appear_anim = True, 1.0
    gun.last_player_health = player.health
    gun.y = player.y - player.height // 2
    return gun


def _tick(gun, player, t, level=0):
    gun.update(t, player, 0.0, NullParticles(), CountingSound(), level)


def _charge(gun, player, level=0):
    """Run it up to the frame its charge begins; the time then."""
    t = gun.no_damage_threshold + 1.0
    _tick(gun, player, t, level)
    assert gun.charge_timer == 1
    return t


@pytest.fixture
def player():
    p = game.Player()
    p.world_x, p.y, p.invincible = 300.0, float(game.GROUND_Y), 10 ** 6    # watched, not hit
    return p


def test_it_follows_the_runner_until_it_starts_to_charge(player):
    gun = _gun(player)
    player.y -= 150
    for k in range(60):
        _tick(gun, player, k / 60)
    assert gun.y == pytest.approx(player.y - player.height // 2, abs=4) and gun.charge_timer == 0


def test_it_locks_its_height_when_the_charge_begins_and_fires_along_it(player):
    gun = _gun(player)
    chest = player.y - player.height // 2
    t = _charge(gun, player)
    assert gun.lock_y == pytest.approx(chest, abs=1)
    player.y -= 160                                     # they jump clear of the line
    for k in range(CHARGE + 2):
        _tick(gun, player, t + k / 60)
        if gun.projectiles:
            break
    assert gun.projectiles and gun.projectiles[0]['y'] == pytest.approx(chest, abs=1)


def test_the_reticle_sits_on_the_locked_line_not_on_the_runner(player):
    gun = _gun(player)
    chest = player.y - player.height // 2
    t = _charge(gun, player)
    player.y -= 160
    _tick(gun, player, t + 1 / 60)
    assert gun.lock_on()[1] == pytest.approx(chest, abs=1)
    assert gun.sight_line() == pytest.approx(chest, abs=1)


def test_no_sight_line_while_it_is_only_watching(player):
    gun = _gun(player)
    _tick(gun, player, 0.0)
    assert gun.sight_line() is None and gun.lock_on() is None


def _shots(gun, player, level, frames=4 * CHARGE):
    t = _charge(gun, player, level)
    fired = []
    for k in range(1, frames):
        before = len(gun.projectiles)
        if k == CHARGE - 5:
            player.y -= 120                             # off the first line before it fires: the second finds them there
        _tick(gun, player, t + k / 60, level)
        if len(gun.projectiles) > before:
            fired.append((k, gun.projectiles[-1]['y']))
    return fired


def test_early_in_a_run_it_fires_one(player):
    assert len(_shots(_gun(player), player, tuning.CYBER_GUN_VOLLEY_FROM_LEVEL - 1)) == 1


def test_late_in_a_run_it_fires_two_and_the_second_is_locked_afresh(player):
    chest = player.y - player.height // 2
    fired = _shots(_gun(player), player, tuning.CYBER_GUN_VOLLEY_FROM_LEVEL)
    assert len(fired) == 2
    (k1, y1), (k2, y2) = fired
    assert k2 - k1 == tuning.CYBER_GUN_VOLLEY_GAP_FRAMES
    assert y1 == pytest.approx(chest, abs=1) and y2 == pytest.approx(chest - 120, abs=1)


def test_a_hit_calls_off_the_rest_of_a_volley(player):
    gun = _gun(player)
    t = _charge(gun, player, tuning.CYBER_GUN_VOLLEY_FROM_LEVEL)
    k = 1
    while not gun.projectiles:
        _tick(gun, player, t + k / 60, tuning.CYBER_GUN_VOLLEY_FROM_LEVEL)
        k += 1
    player.health -= 1                                  # whatever hit them
    for j in range(2 * CHARGE):
        _tick(gun, player, t + (k + j) / 60, tuning.CYBER_GUN_VOLLEY_FROM_LEVEL)
    assert len(gun.projectiles) <= 1 and gun.charge_timer == 0
