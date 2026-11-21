"""Dash takes a fresh press, and back-to-back dashes tire: holding Shift used to be a cheat code."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


@pytest.fixture
def sim():
    set_seed(0)
    sim = make_sim({"dash": 2}, sound=CountingSound())
    sim.reset()
    return sim


def frames(sim, n, *held):
    for _ in range(n):
        sim.step(1 / 60, Keys(held))


def dashes(sim):
    return sim.sound.counts.get("dash", 0)


def test_holding_dash_gives_one_dash(sim):
    frames(sim, 600, pg.K_LSHIFT)
    assert dashes(sim) == 1


def test_a_fresh_press_once_it_is_ready_dashes_again(sim):
    frames(sim, 1, pg.K_LSHIFT)
    frames(sim, game.DASH_COOLDOWN + game.DASH_REST_FRAMES + 5)
    frames(sim, 1, pg.K_LSHIFT)
    assert dashes(sim) == 2
    assert sim.player.dash_fatigue == 0                    # rested in between
    assert sim.player.dash_cooldown_now == game.DASH_COOLDOWN


def _spam(sim, presses):
    """Press again the moment it is ready, *presses* times."""
    taken = []
    while len(taken) < presses:
        ready = sim.player.dash_cooldown <= 0 and sim.player.dash_timer <= 0
        frames(sim, 1, *([pg.K_LSHIFT] if ready else []))
        if ready:
            taken.append(sim.player.dash_cooldown_now)
        frames(sim, 1)                                     # release
    return taken


def test_back_to_back_dashes_recharge_slower_up_to_a_limit(sim):
    base = game.DASH_COOLDOWN
    assert _spam(sim, 4) == [base, int(base * 1.5), int(base * 2.0), int(base * 2.0)]


def test_a_rest_makes_it_fresh_again(sim):
    _spam(sim, 3)
    frames(sim, game.DASH_COOLDOWN * 2 + game.DASH_REST_FRAMES + 5)
    frames(sim, 1, pg.K_LSHIFT)
    assert sim.player.dash_fatigue == 0 and sim.player.dash_cooldown_now == game.DASH_COOLDOWN


def test_a_tired_dash_leaves_you_winded(sim):
    _spam(sim, 2)
    p = sim.player
    while p.dash_timer > 0:
        frames(sim, 1)
    assert p.winded > 0
    frames(sim, game.DASH_EASE_FRAMES)                     # eased down to it, not dropped
    assert p.vx == pytest.approx(p.running_speed() * game.DASH_WINDED_SPEED)


def test_a_fresh_dash_does_not(sim):
    frames(sim, 1, pg.K_LSHIFT)
    while sim.player.dash_timer > 0:
        frames(sim, 1)
    assert sim.player.winded == 0


def test_the_hud_shows_the_recharge(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.owned_abilities["dash"] = 1
    g.start_game()
    for fatigue, cooldown in ((0, 0), (0, 60), (2, 200)):
        g.player.dash_fatigue, g.player.dash_cooldown = fatigue, cooldown
        g.player.dash_cooldown_now = max(cooldown, 1)
        g._draw_hud(0.0)


# ---- coming out of a dash ---------------------------------------------------------

def _speeds_after_a_dash(sim, tired=False, after=game.DASH_EASE_FRAMES + 3):
    sim.enemy.active = False
    if tired:
        sim.player.dash_fatigue = 1                       # a back-to-back dash: it winds you
        sim.player._since_ready = 1
    frames(sim, 1, pg.K_LSHIFT)
    while sim.player.dash_timer > 0:
        frames(sim, 1)
    out = []
    for _ in range(after):                                  # from the first frame after it
        frames(sim, 1)
        out.append(sim.player.vx / sim.player.scroll_speed)
    return out


def test_a_dash_eases_back_to_running_speed(sim):
    """It dropped from 3.5x to 1x in one frame, and read as hitting a wall.  Running is at
    full speed now, so that is what it eases back to."""
    speeds = _speeds_after_a_dash(sim)
    assert game.FULL_SPEED_MULT < speeds[0] < game.DASH_SPEED_MULT
    assert all(b <= a + 1e-12 for a, b in zip(speeds, speeds[1:]))     # vx / scroll_speed: float noise
    assert speeds[game.DASH_EASE_FRAMES] == pytest.approx(game.FULL_SPEED_MULT)


def test_a_tired_dash_eases_down_to_winded(sim):
    """Winded is a share of the runner's running speed, full speed with nothing held."""
    winded = game.DASH_WINDED_SPEED * game.FULL_SPEED_MULT
    speeds = _speeds_after_a_dash(sim, tired=True)
    assert winded < speeds[0] < game.DASH_SPEED_MULT
    assert speeds[game.DASH_EASE_FRAMES] == pytest.approx(winded)


def test_winded_eases_back_up_to_running_speed(sim):
    """It ended in one frame, from 0.6x the street's pace to full speed: the runner lurched."""
    speeds = _speeds_after_a_dash(sim, tired=True, after=game.DASH_WINDED_FRAMES
                                  + round(game.DASH_WINDED_EASE_S * 60) + 5)
    recovery = speeds[game.DASH_WINDED_FRAMES - 1:]
    assert all(b >= a - 1e-12 for a, b in zip(recovery, recovery[1:]))
    assert max(b - a for a, b in zip(recovery, recovery[1:])) < (1 - game.DASH_WINDED_SPEED) * game.FULL_SPEED_MULT / 4
    assert speeds[-1] == pytest.approx(game.FULL_SPEED_MULT)


def _ground(dash):
    set_seed(0)
    sim = make_sim({"dash": 2}, sound=CountingSound())
    sim.reset()
    x0 = sim.player.world_x
    for f in range(40):
        sim.step(1 / 60, Keys({pg.K_LSHIFT} if dash and f == 0 else ()))     # nothing held: full speed
    return sim.player.world_x - x0


def test_a_dash_carries_you_well_clear():
    """It added ~97px over running -- too little to feel like an escape.  Now ~40% more."""
    assert _ground(True) - _ground(False) >= 130


def _charge_ground(charge):
    set_seed(0)
    sim = make_sim({"dash": 2}, sound=CountingSound())
    sim.reset()
    x0 = sim.player.world_x
    for f in range(40):
        sim.step(1 / 60, Keys({pg.K_b} if charge and f == 0 else ()))
    return sim.player.world_x - x0


def test_a_breakthrough_charge_carries_you_further_too():
    """It added ~49px over running; raised by the dash's ~40%."""
    assert _charge_ground(True) - _charge_ground(False) >= 68


def _ink(sim):
    """How much of the droid a frame draws: pixels lit on a black surface."""
    surf = pg.Surface((game.WIDTH, game.HEIGHT))
    surf.fill((0, 0, 0))
    sim.player.draw(surf, sim.camera.x, sim.game_time)
    return sum(1 for x in range(0, game.WIDTH, 3) for y in range(0, game.HEIGHT, 3) if surf.get_at((x, y))[:3] != (0, 0, 0))


def test_a_dash_is_seen_on_every_frame_of_it(sim):
    """A dash's own invincibility set off the hit-blink, so the droid vanished on half the frames
    of every dash: the blink says you were hit, and a dash is not a hit."""
    frames(sim, 60)
    sim.step(1 / 60, Keys({pg.K_LSHIFT}))
    seen = []
    while sim.player.dash_timer > 0:
        seen.append(_ink(sim))
        sim.step(1 / 60, Keys(()))
    assert len(seen) >= game.DASH_DURATION - 1 and min(seen) > 50, seen


def test_a_hit_still_blinks(sim):
    frames(sim, 60)
    sim.player.invincible = game.HIT_INVINCIBLE_FRAMES
    drawn = []
    for _ in range(8):
        drawn.append(_ink(sim))
        sim.player.invincible -= 1
    assert min(drawn) < 5 < max(drawn), drawn
