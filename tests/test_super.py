"""The super: slow time, stick a bomb on the Phantom, set it off when you choose.

Aman's idea (2026-10-22), and the three calls it left open, made here:
- it charges from play: every point the combo is fed (a coin, a move with style) is a point of
  charge, SUPER_CHARGE of them fill it, and a hit takes nothing from it;
- one key does all of it (Q; RB on a pad): full, it slows time and shows the throw; pressed again
  it throws (so does the slow running out); with a bomb stuck, it sets it off;
- set off, the bomb throws the Phantom back SUPER_BLAST_PX and stuns it SUPER_STUN_FRAMES: a gap
  opened when the player wants one.  The trap stops its tricks where you leave it; this moves it.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame
Q = Keys({pg.K_q})
NONE = Keys()


@pytest.fixture
def sim():
    set_seed(9)
    s = make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset()
    s.calendar = False
    s.god = True
    w = s.world                                         # one bare street: nothing in the bomb's way
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.enemy.world_x = s.player.world_x - 300
    return s


def _tap(sim, n=1):
    """Press Q for a frame, then let go for *n*."""
    out = [sim.step(1 / 60, Q)]
    out += [sim.step(1 / 60, NONE) for _ in range(n)]
    return out


def _fill(sim):
    sim._feed_combo(game.SUPER_CHARGE, sim._events())
    assert sim.super_charge == game.SUPER_CHARGE


def _stick(sim):
    """Charge, slow, throw, and step until the bomb is on the Phantom."""
    _fill(sim)
    _tap(sim)
    _tap(sim)
    for _ in range(game.SUPER_BOMB_FRAMES):
        if sim.bomb_on is not None:
            return
        sim.enemy.world_x = sim.player.world_x - 300          # held in range while it flies
        sim.step(1 / 60, NONE)
    raise AssertionError("the bomb never reached the Phantom")


def test_every_player_has_it_from_the_first_run_and_it_starts_empty(sim):
    assert sim.player.can_super
    assert sim.super_charge == 0
    _tap(sim)
    assert sim.super_slow == 0 and sim.time_scale == 1.0       # nothing to spend


def test_it_charges_from_what_feeds_the_combo_and_a_hit_takes_nothing(sim):
    ev = sim._events()
    sim._feed_combo(1, ev)
    sim._feed_combo(game.COMBO_STYLE_PERFECT, ev)
    assert sim.super_charge == 1 + game.COMBO_STYLE_PERFECT
    sim.player.take_hit(1, 'spikes')
    assert sim.player.combo == 0 and sim.super_charge == 1 + game.COMBO_STYLE_PERFECT
    sim._feed_combo(10 * game.SUPER_CHARGE, ev)
    assert sim.super_charge == game.SUPER_CHARGE


def test_full_its_key_slows_time_and_spends_the_charge(sim):
    _fill(sim)
    events = sim.step(1 / 60, Q)
    assert events['super'] == 'slow'
    assert sim.super_slow > 0 and sim.time_scale == game.SUPER_TIME_SCALE < 1
    assert sim.super_charge == 0


def test_the_key_again_throws_and_time_runs_on(sim):
    _fill(sim)
    _tap(sim)
    events = sim.step(1 / 60, Q)
    assert events['super'] == 'thrown' and sim.bomb is not None
    assert sim.super_slow == 0 and sim.time_scale == 1.0


def test_held_from_the_press_that_slowed_time_it_does_not_throw_at_once(sim):
    _fill(sim)
    for _ in range(5):
        sim.step(1 / 60, Q)
    assert sim.bomb is None and sim.super_slow > 0


def test_the_slow_running_out_throws_it_for_you(sim):
    _fill(sim)
    sim.step(1 / 60, Q)
    said = [sim.step(1 / 60, NONE)['super'] for _ in range(game.SUPER_AIM_FRAMES + 1)]
    assert 'thrown' in said and sim.super_slow == 0


def test_unaimed_it_goes_at_the_phantom_and_sticks(sim):
    _stick(sim)
    assert sim.bomb_on is sim.enemy and sim.bomb is None
    assert sim.enemy.stunned == 0                              # nothing happens on the hit


def test_aimed_it_goes_where_it_is_aimed(sim):
    _fill(sim)
    _tap(sim)
    sim.trap_aim = ('point', 300.0, -300.0)                    # up and ahead: away from the Phantom
    sim.step(1 / 60, Q)
    assert sim.bomb.vx > 0 and sim.bomb.vy < 0
    for _ in range(game.SUPER_BOMB_FRAMES + 2):
        sim.step(1 / 60, NONE)
    assert sim.bomb is None and sim.bomb_on is None            # missed: gone


def test_a_wall_in_the_way_stops_it(sim):
    p = sim.player
    sim.world.obstacles.append(game.Obstacle(p.world_x - 150, game.GROUND_Y, 'barrier'))
    wall = sim.world.obstacles[-1]
    wall.height = 400                                          # too tall to throw over on the flat
    _fill(sim)
    _tap(sim)
    _tap(sim)
    said = [sim.step(1 / 60, NONE)['super'] for _ in range(game.SUPER_BOMB_FRAMES)]
    assert 'lost' in said and sim.bomb_on is None


def test_stuck_the_key_sets_it_off_and_the_phantom_is_thrown_back_and_stunned(sim):
    _stick(sim)
    e = sim.enemy
    e.current_ability, e.rage_active = 'rage', True
    x = e.world_x
    events = sim.step(1 / 60, Q)
    assert events['super'] == 'detonated' and sim.bomb_on is None
    assert e.stunned >= game.SUPER_STUN_FRAMES - 1 and e.current_ability is None and not e.rage_active
    for _ in range(40):
        sim.step(1 / 60, NONE)
    assert x - e.world_x >= game.SUPER_BLAST_PX * 0.9


def test_it_does_not_charge_while_a_bomb_is_out(sim):
    _stick(sim)
    sim._feed_combo(30, sim._events())
    assert sim.super_charge == 0
    _tap(sim)                                                  # set off: it charges again
    sim._feed_combo(30, sim._events())
    assert sim.super_charge == 30


def test_setting_it_off_is_a_move_with_style(sim):
    _stick(sim)
    combo = sim.player.combo
    sim.step(1 / 60, Q)
    assert sim.player.combo == combo + game.COMBO_STYLE_BOMB


def test_the_daily_run_and_the_tutorial_are_without_it():
    assert 'super' not in game.DAILY_LOADOUT and 'super' not in game.STARTER_LOADOUT
    set_seed(1)
    plain = make_sim({'double_jump': 1}).reset()
    assert not plain.player.can_super
    plain._feed_combo(game.SUPER_CHARGE, plain._events())
    assert plain.super_charge == 0


# ---- the shell --------------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    set_seed(5)
    shell = game.Game()
    shell.start_game()
    shell.state = game.STATE_PLAYING
    shell._runin = 0
    return shell


def test_an_ordinary_run_carries_it_whatever_the_save_holds(g):
    assert g.player.can_super and 'super' not in g.owned_abilities
    g.start_game(ranked=True)
    assert not g.player.can_super                              # the Daily Run: the same moves for everyone


def test_the_keyboard_s_q_is_the_super_s_key(g):
    pressed = {pg.K_q: True}

    class Held(dict):
        def __getitem__(self, k):
            return self.get(k, False)
    assert g.input.game_keys(Held(pressed))[pg.K_q]
    assert not g.input.game_keys(Held())[pg.K_q]


def test_slowed_the_world_steps_a_quarter_as_often(g):
    g.input.game_keys = lambda pressed: NONE
    g._lag = 0.0
    assert g.advance(game.Game.STEP * 4) == 4
    g.sim.super_slow = game.SUPER_AIM_FRAMES
    g._lag = 0.0
    assert g.advance(game.Game.STEP * 4) == round(4 * game.SUPER_TIME_SCALE)


def _said(g):
    drawn, real = [], game.text_surface
    game.text_surface = lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k)
    try:
        g.draw()
    finally:
        game.text_surface = real
    return " | ".join(drawn)


def test_the_run_shows_the_meter_then_the_throw_then_the_bomb(g):
    g.input.game_keys = lambda pressed: NONE
    assert "Q" in _said(g)                                      # its key, on the meter
    g.sim.super_charge = game.SUPER_CHARGE
    assert "READY" in _said(g)
    g.sim.super_charge, g.sim.super_slow = 0, 20
    assert "THROW" in _said(g)
    g.sim.super_slow, g.sim.bomb_on = 0, g.sim.enemy
    assert "DETONATE" in _said(g)


def test_the_key_strip_and_the_guide_name_it(g):
    assert "Bomb" in g._controls_hint_text()
    guide = " | ".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    assert "STICKY BOMB" in guide and f"{game.SUPER_BLAST_PX // game.PX_PER_M} m" in guide


def test_a_tip_says_its_key_when_it_is_first_full_and_another_when_one_is_stuck(g):
    g.tips_done.update(t for t in g.TIP_ORDER if t not in ('bomb', 'detonate'))
    assert not g._tip_applies('bomb')
    g.sim.super_charge = game.SUPER_CHARGE
    assert g._tip_applies('bomb')
    g._tip = 'bomb'
    assert "SLOW TIME" in g._tip_shown()[1] and "Q" in g._tip_shown()[1]
    g._super_news({**g.sim._events(), 'super': 'thrown'})
    assert 'bomb' in g.tips_done
    g.sim.super_charge, g.sim.bomb_on = 0, g.sim.enemy
    assert g._tip_applies('detonate')
    g._tip = 'detonate'
    assert "SET IT OFF" in g._tip_shown()[1]
    g._super_news({**g.sim._events(), 'super': 'detonated'})
    assert 'detonate' in g.tips_done and g._hitstop >= game.HITSTOP_STUN


def test_setting_it_off_says_so_over_the_runner_and_ends_the_phantom_s_banner(g):
    g.input.game_keys = lambda pressed: NONE
    e = g.sim.enemy
    g.sim.bomb_on = e
    e.announce_timer, e.ability_announce = 90, "RAGE BURST!"
    events = g.sim._events()
    g.sim._set_off(events)
    assert e.announce_timer == 0
    g._super_news(events)
    assert "BLOWN BACK" in _said(g)


def test_the_meter_s_words_fit_inside_it(g):
    """READY, THROW and DETONATE were drawn 20 px tall on an 8 px bar."""
    x, y, w, h = g.SUPER_METER
    for word in g.SUPER_WORDS.values():
        surf = game.text_surface(word, g.SUPER_WORD_PX, game.WHITE)
        assert surf.get_height() <= h and surf.get_width() < w - 60, word
    assert g.SUPER_BAR_INSET * 2 <= h - 14                     # the bar fills the meter, not a sliver of it


def test_a_tap_between_two_slowed_steps_still_throws(g):
    """Slowed, the world steps once in four frames: a tap that came and went between two steps
    was never seen, and the throw was lost."""
    held = {'q': False}
    g.input.game_keys = lambda pressed: Q if held['q'] else NONE
    g.sim.god = True
    g.sim.super_charge = game.SUPER_CHARGE
    held['q'] = True
    g._lag = 0.0
    while g.sim.super_slow == 0:
        g.advance(game.Game.STEP)
    held['q'] = False
    for _ in range(8):
        g.advance(game.Game.STEP)
    g._lag = 0.0
    held['q'] = True
    g.advance(game.Game.STEP)                                   # a frame with no step in it
    held['q'] = False
    for _ in range(8):
        g.advance(game.Game.STEP)
    assert g.sim.bomb is not None or g.sim.bomb_on is not None
