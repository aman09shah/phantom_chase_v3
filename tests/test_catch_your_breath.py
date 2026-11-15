"""Catch your breath: holding back recharges the Phase Dash and Breakthrough faster.

Holdback had no reason to be used once it stopped being needed for a landing, and the dash
came back too soon to be worth saving.  So the dash recharges slower (DASH_COOLDOWN), and
easing off pays it back: while Holdback is held the dash and Breakthrough recharge
HOLDBACK_RECHARGE_MULT times as fast at full Holdback, ramping with the same eased amount
the speed follows.  The blaster is left as it was, and a dash or a charge in progress
gets nothing: a burst is not a breather.

Every rate here is read off a real SimCore, a frame at a time.
"""

import inspect
import math
import re

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

pg = game.pygame
LEFT, SHIFT, B, F = pg.K_LEFT, pg.K_LSHIFT, pg.K_b, pg.K_f
FULL_HOLD = int(game.HOLDBACK_EASE_DOWN_S * 60) + 5        # frames to be eased all the way down


def _sim(abilities=None):
    set_seed(0)
    sim = make_sim(dict(abilities or {"dash": 2}))
    sim.reset()
    sim.enemy.active = False            # nothing catches or is staggered: only the recharge moves
    return sim


def step(sim, *held):
    sim.step(1 / 60, Keys(held))


def _held_back(sim, holding):
    """Eased all the way down (or left at full speed), still holding."""
    for _ in range(FULL_HOLD):
        step(sim, *([LEFT] if holding else []))
    assert sim.player.holdback == (1.0 if holding else 0.0)


def _rate(sim, attr, *held):
    """How much of *attr*'s recharge one frame takes off."""
    before = getattr(sim.player, attr)
    step(sim, *held)
    return before - getattr(sim.player, attr)


def _dash_rates(abilities, holding, tired=False):
    """(rate during the dash, rate after it), holding back or not, for a loadout."""
    sim, p = _sim(abilities), None
    p = sim.player
    if tired:                                       # dash again the moment it is ready: it tires
        step(sim, SHIFT)
        while p.dash_cooldown > 0 or p.dash_timer > 0:
            step(sim)
    _held_back(sim, holding)
    keys = [LEFT] if holding else []
    step(sim, SHIFT, *keys)
    assert p.dash_timer > 0
    if tired:
        assert p.dash_fatigue > 0 and p.dash_cooldown_now > p.dash_cooldown_max
    during = _rate(sim, "dash_cooldown", *keys)
    while p.dash_timer > 0:
        step(sim, *keys)
    after = _rate(sim, "dash_cooldown", *keys)
    return during, after


DASH_LOADOUTS = [{"dash": 2}, {"dash": 4}]


@pytest.mark.parametrize("abilities", DASH_LOADOUTS)
def test_the_dash_recharges_holdback_recharge_mult_times_as_fast_at_full_holdback(abilities):
    assert _dash_rates(abilities, holding=True)[1] == pytest.approx(game.HOLDBACK_RECHARGE_MULT)


@pytest.mark.parametrize("abilities", DASH_LOADOUTS)
def test_without_holdback_the_dash_recharges_as_it_always_has(abilities):
    assert _dash_rates(abilities, holding=False)[1] == 1


def test_a_tired_dash_s_longer_recharge_is_caught_up_on_too():
    assert _dash_rates({"dash": 2}, holding=True, tired=True)[1] == pytest.approx(game.HOLDBACK_RECHARGE_MULT)
    assert _dash_rates({"dash": 2}, holding=False, tired=True)[1] == 1


def test_a_dash_in_progress_gets_no_breather():
    assert _dash_rates({"dash": 2}, holding=True)[0] == 1


def test_the_whole_recharge_comes_back_sooner_held_back():
    """Frames from the end of a dash to ready again: the remainder over the multiplier."""
    taken = {}
    for holding in (False, True):
        sim = _sim()
        p = sim.player
        _held_back(sim, holding)
        keys = [LEFT] if holding else []
        step(sim, SHIFT, *keys)
        while p.dash_timer > 0:
            step(sim, *keys)
        left, n = p.dash_cooldown, 0
        while p.dash_cooldown > 0:
            step(sim, *keys)
            n += 1
        taken[holding] = (left, n)
    left, n = taken[False]
    assert n == left
    left, n = taken[True]
    assert n == math.ceil(left / game.HOLDBACK_RECHARGE_MULT)


def _breakthrough_rates(holding):
    sim = _sim({})
    p = sim.player
    _held_back(sim, holding)
    keys = [LEFT] if holding else []
    step(sim, B, *keys)
    assert p.breakthrough_timer > 0
    during = _rate(sim, "breakthrough_cooldown", *keys)
    while p.breakthrough_timer > 0:
        step(sim, *keys)
    return during, _rate(sim, "breakthrough_cooldown", *keys)


def test_breakthrough_recharges_holdback_recharge_mult_times_as_fast_at_full_holdback():
    assert _breakthrough_rates(holding=True)[1] == pytest.approx(game.HOLDBACK_RECHARGE_MULT)


def test_without_holdback_breakthrough_recharges_as_it_always_has():
    assert _breakthrough_rates(holding=False)[1] == 1


def test_a_charge_in_progress_gets_no_breather():
    assert _breakthrough_rates(holding=True)[0] == 1


@pytest.mark.parametrize("blaster", [1, 2])
def test_the_blaster_recharges_the_same_held_back_or_not(blaster):
    taken = {}
    for holding in (False, True):
        sim = _sim({"shoot": blaster})
        p = sim.player
        _held_back(sim, holding)
        keys = [LEFT] if holding else []
        step(sim, F, *keys)
        assert p.fireball_cooldown > 0
        n = 0
        while p.fireball_cooldown > 0:
            step(sim, *keys)
            n += 1
        taken[holding] = n
    assert taken[True] == taken[False] == p.fireball_cooldown_max - 1


def test_the_breather_ramps_with_the_eased_holdback_and_never_jumps():
    """In and out over the ease, never switched: each frame's rate follows the same eased
    amount the speed does, and no frame moves it by more than one ease step can."""
    sim = _sim()
    p = sim.player
    p.dash_cooldown = p.dash_cooldown_now = p.breakthrough_cooldown = 100_000
    plan = [LEFT] * FULL_HOLD + [None] * (int(game.HOLDBACK_EASE_UP_S * 60) + 5)
    rates, bt_rates = [], []
    for key in plan:
        dash0, bt0 = p.dash_cooldown, p.breakthrough_cooldown
        step(sim, *([key] if key else []))
        expected = 1 + (game.HOLDBACK_RECHARGE_MULT - 1) * game.smoothstep(p.holdback)
        rates.append(dash0 - p.dash_cooldown)
        bt_rates.append(bt0 - p.breakthrough_cooldown)
        assert rates[-1] == pytest.approx(expected) and bt_rates[-1] == pytest.approx(expected)
    # the steepest the eased amount can move in a frame: smoothstep's slope (1.5) over one ease step
    one_step = 1.5 / (min(game.HOLDBACK_EASE_DOWN_S, game.HOLDBACK_EASE_UP_S) * 60)
    biggest = max(abs(b - a) for a, b in zip(rates, rates[1:]))
    assert biggest <= (game.HOLDBACK_RECHARGE_MULT - 1) * one_step + 1e-9
    between = [r for r in rates if 1.05 < r < game.HOLDBACK_RECHARGE_MULT - 0.05]
    assert len(between) >= 6, "it switches rather than ramps"
    assert rates[0] < 1.05 and rates[FULL_HOLD - 1] == pytest.approx(game.HOLDBACK_RECHARGE_MULT)
    assert rates[-1] == 1


# ---- the numbers players read --------------------------------------------------------------

def _secs(frames):
    return f"{round(frames / 60, 1):g} s"


def _dash_level_text(items, level=4):
    """The words for the dash's *level* (4: the fast recharge, after Aero Dash at 3)."""
    levels = next(levels for key, _, _, levels in items if key == "dash")
    return levels[level - 1][1]


def test_the_shop_s_faster_recharge_names_the_recharges_a_run_plays_with():
    starter, slow, fast = (_sim({"dash": level}).player.dash_cooldown_max for level in (1, 3, 4))
    assert _dash_level_text(game.SHOP_ITEMS) == f"Faster recharge: {_secs(slow)} -> {_secs(fast)}"
    plain = _sim({"dash": 2}).player.dash_cooldown_max
    assert _dash_level_text(game.SHOP_ITEMS, 2) == f"Faster recharge: {_secs(starter)} -> {_secs(plain)}"


def _retuned_shop(**values):
    """tuning.py's SHOP_ITEMS as it would be with *values* in place of the constants."""
    source = inspect.getsource(tuning)
    for name, value in values.items():
        source, n = re.subn(rf"^{name} = [^#\n]+", f"{name} = {value!r} ", source, flags=re.M)
        assert n == 1, name
    ns = {}
    exec(compile(source, tuning.__file__, "exec"), ns)
    return ns["SHOP_ITEMS"]


def test_retuning_the_dash_retunes_the_shop_s_words():
    items = _retuned_shop(DASH_COOLDOWN=240, DASH_COOLDOWN_FAST=90, DASH_COOLDOWN_STARTER=420)
    assert _dash_level_text(items) == "Faster recharge: 4 s -> 1.5 s"
    assert _dash_level_text(items, 2) == "Faster recharge: 7 s -> 4 s"
    assert _dash_level_text(_retuned_shop()) == _dash_level_text(tuning.SHOP_ITEMS)


def test_retuning_the_blaster_retunes_the_shop_s_words():
    levels = next(lv for key, _, _, lv in _retuned_shop(FIREBALL_COOLDOWN_MAX=180, FIREBALL_STUN=60,
                                                         FIREBALL_STUN_BURST=30, BLASTER_STUN_CAP=100,
                                                         FIREBALL_COOLDOWN_STARTER=300, FIREBALL_STUN_STARTER=30)
                  if key == "shoot")
    assert levels[1][1] == "Recharge 5 s -> 3 s, stun 0.5 s -> 1 s"
    assert levels[2][1] == "Ammo: 2 charges, stacked stun 1 s -> 1.5 s"
    assert levels[3][1] == "Ammo: 3 charges, stacked stun 1.5 s -> 1.7 s"      # three would be 2 s: the cap


def test_retuning_the_trap_retunes_the_shop_s_words():
    levels = next(lv for key, _, _, lv in _retuned_shop(TRAP_COOLDOWN=600, TRAP_COOLDOWN_STARTER=1200,
                                                         TRAP_JAM_S=4.0, TRAP_JAM_LONG_S=6.5)
                  if key == "trap")
    assert levels[1][1] == "Faster recharge: 20 s -> 10 s"
    assert levels[2][1] == "Longer jam: 4 s -> 6.5 s"


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def _controls(g):
    return "\n".join(next(lines for title, _, lines in g._get_guide_sections() if title == "CONTROLS"))


def test_the_guide_says_holding_back_recharges_the_dash_and_breakthrough(g, monkeypatch):
    text = _controls(g)
    assert f"recharges the dash and Breakthrough {game.HOLDBACK_RECHARGE_MULT:g}x as fast" in text
    assert (f"recharges in {_secs(game.DASH_COOLDOWN_STARTER)} ({_secs(game.DASH_COOLDOWN)} from Lv 2)"
            in text)
    monkeypatch.setattr(game, "HOLDBACK_RECHARGE_MULT", 3.0)
    monkeypatch.setattr(game, "DASH_COOLDOWN_BY_LEVEL", (360, 240, 240, 108))
    text = _controls(g)
    assert "recharges the dash and Breakthrough 3x as fast" in text
    assert "recharges in 6 s (4 s from Lv 2)" in text


def test_the_tutorial_teaches_catching_your_breath_on_a_new_player_s_recharge():
    """It kept a 2 s dash of its own, its course spaced for it.  Reworked, it uses the starter
    dash's real recharge, and its DASH section is where holding back to recharge is taught
    (tests/test_tutorial.py)."""
    from phantom.nulls import CountingSound, NullParticles
    from phantom_chase import tutorial
    set_seed(7)
    sim = game.TutorialSim(NullParticles(), CountingSound(), game.Camera()).reset()
    assert sim.player.dash_cooldown_max == game.DASH_COOLDOWN_STARTER
    dash = next(s for s in tutorial.COURSE if s.key == 'dash')
    assert any(c.action == 'holdback' for c in dash.cues)


def test_the_hud_s_recharge_bars_light_up_while_catching_your_breath(g):
    """Something on screen says easing off is doing something: the dash's and Breakthrough's
    recharge fills burn brighter, and a halo shows round the bars, by as much as it is in."""
    g.owned_abilities["dash"] = 1
    g.start_game()
    p = g.player
    p.dash_cooldown, p.dash_cooldown_now, p.breakthrough_cooldown = 90, 180, 300

    def at(x, y):
        return sum(game.screen.get_at((game.gfx.px(x), game.gfx.px(y)))[:3])

    def bars(lit):
        p.catching_breath = lit
        game.screen.fill((0, 0, 0))
        g._draw_hud(0.0)
        dash, charge = g._hud_layout.rects['dash_gauge'], g._hud_layout.rects['bt_gauge']
        plate = g._hud_layout.rects['left']
        halo = at(dash.right + 3, dash.centery) - at(dash.right + 3, plate.y + 38)   # against the bare plate
        return at(dash.x + 4, dash.centery), at(charge.x + 4, charge.centery), halo

    dark, half, lit = bars(0.0), bars(0.5), bars(1.0)
    assert all(a < b < c for a, b, c in zip(dark, half, lit)), (dark, half, lit)
    assert dark[2] == 0                                     # no halo at all without it
