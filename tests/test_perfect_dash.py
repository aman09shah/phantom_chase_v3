"""The perfect dash: held in reserve, fired as the Phantom closes in, and it staggers."""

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
    sim.game_time = 20.0
    return sim


def _set_up(sim, behind, closing=True, ready_for=60):
    p, e = sim.player, sim.enemy
    p._since_ready = ready_for
    e.world_x = p.world_x - behind
    e.y = p.y
    e.vx = p.scroll_speed * 2 if closing else 0.0
    e.stunned = 0
    e._decision_timer = 99                      # hold its speed for the frame
    return p, e


def _dash(sim):
    return sim.step(1 / 60, Keys({pg.K_LSHIFT}))


def test_a_dash_as_it_closes_in_staggers_it(sim):
    p, e = _set_up(sim, behind=80)
    events = _dash(sim)
    assert events["perfect"]
    assert e.stunned >= game.PERFECT_DASH_STUN - 1
    assert p.dash_fatigue == 0


def test_too_far_or_not_closing_is_just_a_dash(sim):
    _set_up(sim, behind=300)
    assert not _dash(sim)["perfect"]


def test_not_closing_is_just_a_dash(sim):
    _set_up(sim, behind=80, closing=False)
    assert not _dash(sim)["perfect"]


def test_firing_it_the_moment_it_recharges_is_not_perfect(sim):
    _set_up(sim, behind=80, ready_for=game.PERFECT_READY_FRAMES - 5)
    assert not _dash(sim)["perfect"]


def test_dashing_through_its_wind_up_cancels_the_ability(sim):
    _, e = _set_up(sim, behind=220, closing=False)
    e.telegraph, e.telegraph_timer = "rage", 20
    assert _dash(sim)["perfect"]
    assert e.telegraph is None and e.current_ability is None


def test_a_perfect_dash_never_tires(sim):
    p, _ = _set_up(sim, behind=80)
    p.dash_fatigue, p._since_ready = 1, 40              # tired, but held back since it recharged
    _dash(sim)
    assert p.dash_fatigue == 1
    assert p.dash_cooldown_now == int(p.dash_cooldown_max * (1 + game.DASH_FATIGUE_STEP))


def test_it_cannot_stagger_what_is_already_stunned(sim):
    _, e = _set_up(sim, behind=80)
    e.stunned = 10
    assert not _dash(sim)["perfect"]


def test_the_shell_names_it_counts_it_and_teaches_it(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.owned_abilities["dash"] = 1
    g.start_game()
    g.sim.game_time = 20.0
    g.tips_done.update({"jump", "dash", "shoot", "holdback", "double_jump"})
    _set_up(g.sim, behind=80)
    assert g._tip_applies("perfect")
    g.input.game_keys = lambda pressed: Keys({pg.K_LSHIFT})
    g.update(1 / 60)
    assert g.stats["perfect_dashes"] == 1
    assert "perfect" in g.tips_done
    g.draw()


def test_the_perfect_window_reaches_further_back(sim):
    """At 110px it had to be nearly on you; it counts from ~150px now.  Set 130px back, it is
    ~144px behind when the dash is judged (the first frame of the dash has carried you on)."""
    assert game.PERFECT_DASH_PX >= 150
    _set_up(sim, behind=130)
    assert _dash(sim)["perfect"]


# ---- "lunging" is closing on the runner, not outpacing the street ------------------------

def test_a_phantom_only_faster_than_the_street_is_not_lunging(sim):
    """At full speed the runner outpaces the street by FULL_SPEED_MULT: a Phantom between
    the two is falling behind, and dashing then is no answer to anything."""
    p, e = _set_up(sim, behind=80)
    e.vx = p.scroll_speed * (1 + game.FULL_SPEED_MULT) / 2
    assert not _dash(sim)["perfect"]


def test_a_phantom_faster_than_the_runner_is_lunging(sim):
    p, e = _set_up(sim, behind=80)
    e.vx = p.scroll_speed * game.FULL_SPEED_MULT * 1.2
    assert _dash(sim)["perfect"]


def test_against_a_held_back_runner_less_is_lunging(sim):
    """Held back to the street's pace, a Phantom a little faster than the street is closing."""
    p, e = _set_up(sim, behind=80)
    p.holdback = 1.0
    e.vx = p.scroll_speed * (1 + game.FULL_SPEED_MULT) / 2
    assert sim.step(1 / 60, Keys({pg.K_LSHIFT, pg.K_LEFT}))["perfect"]
