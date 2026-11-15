"""The Neural Blaster is a shot to place, not a stun on a timer (scored 6/10: "one more stun").

Measured 15 November: fired whenever it was back, from anywhere, it landed nearly every time, and
with the dash and the trap had the Phantom down for 30% of a bot's run.  Now a shot stuns only
when it is earned: POINT BLANK, the Phantom within BLASTER_POINT_BLANK_PX of the runner as it
lands, or a COUNTER, landed on its wind-up (a trick's tell or a shot it is charging), which stops
what it was winding up from any range.  From further off, on a Phantom that is only running, it
makes it flinch."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning

pg = game.pygame
NONE, FIRE = Keys(), Keys({pg.K_f})
NEAR = tuning.BLASTER_POINT_BLANK_PX - 20
FAR = tuning.BLASTER_POINT_BLANK_PX + 200


def _shot_at(e, gap):
    """A runner's shot arriving on *e*, the runner *gap* ahead of it."""
    p = game.Player()
    p.world_x = e.world_x + gap
    fb = game.Fireball(e.world_x, e.y - e.height // 2, -1, True)
    fb.owner, fb.stun = p, tuning.FIREBALL_STUN
    return [fb]


@pytest.fixture
def e():
    chaser = game.ChaserEnemy(1000.0, float(game.GROUND_Y))
    chaser.speed = chaser.base_speed = 3.0
    return chaser


def _hit(e, gap):
    assert e.check_hit(_shot_at(e, gap), NullParticles(), CountingSound())
    return e.blast_event


def test_point_blank_it_stuns_as_long_as_the_blaster_says(e):
    assert _hit(e, NEAR) == 'point_blank'
    assert e.stunned == tuning.FIREBALL_STUN and e.stun_count == 1


def test_from_further_off_a_phantom_that_is_only_running_flinches(e):
    e.rage_active = True
    assert _hit(e, FAR) == 'flinch'
    assert e.stunned == tuning.BLASTER_FLINCH_FRAMES < tuning.FIREBALL_STUN_STARTER
    assert e.stun_count == 0 and e.rage_active              # not a stun: nothing it is doing ends


def test_landed_on_a_trick_s_tell_it_is_a_counter_from_any_range(e):
    e.telegraph, e.telegraph_timer = 'rage', 20
    assert e.winding_up
    assert _hit(e, FAR) == 'counter'
    assert e.stunned == tuning.FIREBALL_STUN and e.stun_count == 1 and e.telegraph is None


def test_landed_on_a_shot_it_is_charging_it_is_a_counter_and_the_shot_is_spoiled(e):
    e.shot_charge = 10
    assert _hit(e, FAR) == 'counter'
    e.stunned = 0
    assert e.shot_charge == 0


def test_a_shot_nobody_fired_stuns_as_it_always_did(e):
    fb = game.Fireball(e.world_x, e.y - e.height // 2, -1, True)
    assert e.check_hit([fb], NullParticles(), CountingSound()) and e.stunned == fb.stun


def test_the_runner_s_shot_knows_who_fired_it():
    set_seed(3)
    s = make_sim(dict(game.STARTER_LOADOUT)).reset()
    s.step(1 / 60, FIRE)
    assert s.player.fireballs and s.player.fireballs[0].owner is s.player


# ---- in a run ------------------------------------------------------------------------------------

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
    s = _bare(make_sim(dict(game.STARTER_LOADOUT), sound=CountingSound()).reset())
    s.game_time = 30.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    s.enemy.ability_timer = 10 ** 6             # no tricks of its own in the way
    return s


def _fire(sim, gap, tell=None):
    """Fire with the Phantom *gap* behind; what the run said of the shot when it landed."""
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - gap, p.y, 0.0, 0
    p.fireball_cooldown = 0
    keys = FIRE
    for _ in range(90):
        if tell:
            e.telegraph, e.telegraph_timer = tell, 20
        said = sim.step(1 / 60, keys)
        keys = NONE
        if said['blaster']:
            return said
    raise AssertionError("the shot never landed")


def test_a_counter_is_said_and_is_style(sim):
    combo, counters = sim.player.combo, sim.counters
    said = _fire(sim, 450, tell='rage')
    assert said['blaster'] == 'counter'
    assert sim.player.combo == combo + tuning.COMBO_STYLE_COUNTER and sim.counters == counters + 1


def test_point_blank_is_said_and_is_style(sim):
    combo = sim.player.combo
    assert _fire(sim, 60)['blaster'] == 'point_blank'
    assert sim.player.combo == combo + tuning.COMBO_STYLE_POINT_BLANK


def test_a_flinch_is_said_and_is_not_style(sim):
    combo = sim.player.combo
    assert _fire(sim, 560)['blaster'] == 'flinch'
    assert sim.player.combo == combo


# ---- what the player is told -----------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.state = game.STATE_PLAYING
    shell.world_ready = True
    return shell


@pytest.mark.parametrize("what, word", [('counter', "COUNTER!"), ('point_blank', "POINT BLANK!")])
def test_an_earned_stun_is_said_over_the_phantom(g, monkeypatch, what, word):
    events = g.sim._events()
    events['blaster'] = what
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or pg.Surface((10, 10)))
    g._draw_crossfire()
    assert said == [word]


def test_a_flinch_is_not_said(g, monkeypatch):
    events = g.sim._events()
    events['blaster'] = 'flinch'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or pg.Surface((10, 10)))
    g._draw_crossfire()
    assert said == []


def test_the_shoot_tip_waits_for_a_shot_that_would_stun(g):
    p, e = g.player, g.enemy
    p.can_shoot, p.fireball_cooldown = True, 0
    e.world_x, e.telegraph, e.shot_charge = p.world_x - FAR, None, 0
    assert not g._tip_applies('shoot')
    e.telegraph = 'rage'
    assert g._tip_applies('shoot')
    e.telegraph, e.world_x = None, p.world_x - NEAR
    assert g._tip_applies('shoot')


def test_the_guide_says_when_a_shot_stuns_from_the_constants(g):
    text = "\n".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    assert "POINT BLANK" in text and "COUNTER" in text
    assert f"{tuning.BLASTER_FLINCH_FRAMES / 60:.2g} s" in text
