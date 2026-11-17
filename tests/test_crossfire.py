"""Crossfire: the city's guns hit whoever is in the way.

The Cyber Gun and the Heli Bomber were two things to dodge and nothing else: a shot jumped went
on off the screen, a bomb outrun went off on empty street.  A laser gate already zaps the Phantom
that runs into it and a smashed bulkhead's rubble trips it, so the rule was half there: a threat
the runner gets out of the way of lands on the Phantom behind them.

- a Cyber Gun shot that the runner is no longer in front of, reaching the Phantom, stuns it
  (CROSSFIRE_STUN) and is spent;
- a bomb going off with the Phantom in its blast stuns it the same;
- either feeds the combo (COMBO_STYLE_CROSSFIRE) and is an event, 'crossfire', for the shell;
- one hunted in a Reversal is the runner's to strike, and a person's Phantom is a player: neither
  is stunned by the city.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

NONE = Keys()


@pytest.fixture
def sim():
    set_seed(9)
    s = make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset()
    s.calendar = False
    w = s.world                                         # one bare street
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.god = True
    s.enemy.world_x = s.player.world_x - 300
    return s


def _shot_at_the_phantom(sim, dx=30):
    """A Cyber Gun shot already past the runner, a few frames short of the Phantom."""
    e, gun = sim.enemy, sim.cyber_gun
    gun.active, gun.appear_anim = True, 1.0
    gun.last_damage_time = sim.game_time
    gun.projectiles.append(gun.shot(e.world_x + dx, e.y - e.height / 2, -9.0))


def _step_until(sim, what, frames=30):
    for _ in range(frames):
        events = sim.step(1 / 60, NONE)
        if events['crossfire'] == what:
            return events
    return None


def test_a_shot_the_runner_got_out_of_the_way_of_stuns_the_phantom_behind(sim):
    e, p = sim.enemy, sim.player
    combo, stuns = p.combo, e.stun_count
    _shot_at_the_phantom(sim)
    events = _step_until(sim, 'gun')
    assert events is not None, "the shot went through the Phantom"
    assert 0 < e.stunned <= game.CROSSFIRE_STUN and e.stun_count == stuns + 1
    assert not sim.cyber_gun.projectiles                # spent on it
    assert p.combo == combo + game.COMBO_STYLE_CROSSFIRE
    assert sim.crossfires == 1


def test_a_shot_over_its_head_misses_it(sim):
    e = sim.enemy
    _shot_at_the_phantom(sim)
    sim.cyber_gun.projectiles[0]['y'] = e.y - e.height - 60
    assert _step_until(sim, 'gun') is None and e.stunned == 0


def test_a_bomb_that_goes_off_on_the_phantom_stuns_it(sim):
    e, p = sim.enemy, sim.player
    heli = sim.heli_bomber
    heli.active = True
    heli.drop_timer = sim.game_time                     # no drop of its own in the test
    bomb = game.HeliBomb(e.world_x, 60, e.world_x, game.GROUND_Y)
    bomb.frame = game.HeliBomb.FALL_FRAMES - 3
    heli.bombs.append(bomb)
    events = _step_until(sim, 'bomb')
    assert events is not None, "the bomb went off on the Phantom and nothing came of it"
    assert 0 < e.stunned <= game.CROSSFIRE_STUN
    for _ in range(40):                                 # one blast is one stun
        assert sim.step(1 / 60, NONE)['crossfire'] is None


def test_a_bomb_that_goes_off_clear_of_it_does_nothing_to_it(sim):
    e = sim.enemy
    heli = sim.heli_bomber
    heli.active = True
    heli.drop_timer = sim.game_time
    x = e.world_x - 400
    bomb = game.HeliBomb(x, 60, x, game.GROUND_Y)
    bomb.frame = game.HeliBomb.FALL_FRAMES - 3
    heli.bombs.append(bomb)
    assert _step_until(sim, 'bomb') is None and e.stunned == 0


def test_a_phantom_hunted_in_a_reversal_is_left_to_the_runner(sim):
    e = sim.enemy
    sim._feed_combo(game.SUPER_CHARGE, sim._events())
    sim.step(1 / 60, Keys({game.SUPER_KEY}))
    assert e.fleeing > 0
    sim.cyber_gun.active, sim.cyber_gun.appear_anim = True, 1.0
    sim.cyber_gun.last_damage_time = sim.game_time
    sim.cyber_gun.projectiles.append(sim.cyber_gun.shot(e.world_x + 20, e.y - e.height / 2, -9.0))
    assert _step_until(sim, 'gun', 12) is None and e.stunned == 0


def test_the_shell_says_crossfire_over_the_phantom(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    events = g.sim._events()
    events['crossfire'] = 'gun'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g.world_ready = True
    g._draw_crossfire()
    assert any("CROSSFIRE" in s for s in said)
