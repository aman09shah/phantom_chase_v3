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
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g._draw_crossfire()
    assert said == [word]


def test_a_flinch_is_not_said(g, monkeypatch):
    events = g.sim._events()
    events['blaster'] = 'flinch'
    g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text))   # stamped in (impact.py)
    g._draw_crossfire()
    assert said == []


def test_the_shoot_tip_waits_for_a_shot_that_would_stun(g):
    p, e = g.player, g.enemy
    p.can_shoot, p.fireball_cooldown = True, 0
    g.tips_done.add('jump')                             # the jump's tip comes before every other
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


# ---- ammo: the blaster holds charges, one shot a press, a burst while held ---------------------
# (Aman, 15 November: "i wanted it like ammo, shown in hud and it would be users choice to press x
# two/three times for two/three shots or make it a burst.")

GAP = tuning.BLASTER_ROUND_GAP_FRAMES
HOLD = tuning.BLASTER_BURST_HOLD_FRAMES
TOP = len(tuning.BLASTER_CHARGES_BY_LEVEL)


def _kit(level):
    return dict(game.STARTER_LOADOUT, shoot=level)


def _alone_with(level):
    """A runner at blaster *level* with the Phantom far off: nothing for a shot to land on."""
    set_seed(3)
    s = make_sim(_kit(level)).reset()
    s.enemy.world_x = s.player.world_x - 5000
    s.enemy.ability_timer = 10 ** 6
    return s


def _play(s, pressed):
    """Step *s* with F held on the frames *pressed* says; the frames a new shot left on."""
    seen, left = {id(fb) for fb in s.player.fireballs}, []
    for frame, down in enumerate(pressed):
        s.enemy.world_x = s.player.world_x - 5000
        s.step(1 / 60, FIRE if down else NONE)
        new = {id(fb) for fb in s.player.fireballs} - seen
        seen |= new
        left += [frame] * len(new)
    return left


def test_the_magazine_holds_one_charge_then_one_two_and_three():
    assert tuning.BLASTER_CHARGES_BY_LEVEL == (1, 1, 2, 3)
    assert (len(tuning.BLASTER_CHARGES_BY_LEVEL) == len(tuning.FIREBALL_COOLDOWN_BY_LEVEL)
            == len(tuning.FIREBALL_STUN_BY_LEVEL))
    for level in range(1, TOP + 1):
        p = _alone_with(level).player
        assert p.charges_max == p.charges == tuning.at_level(tuning.BLASTER_CHARGES_BY_LEVEL, level)
        assert p.shot_ready


def test_a_tap_fires_one_shot_and_spends_one_charge():
    s = _alone_with(TOP)
    assert _play(s, [True] * 2 + [False] * 20) == [0]
    assert s.player.charges == s.player.charges_max - 1 and s.player.shots_fired == 1


def test_a_press_held_short_of_a_burst_is_still_one_shot():
    s = _alone_with(TOP)
    assert _play(s, [True] * (HOLD - 1) + [False] * 20) == [0]


def test_two_taps_are_two_shots_when_the_player_times_them():
    s = _alone_with(TOP)
    assert _play(s, [True] * 2 + [False] * 18 + [True] * 2 + [False] * 5) == [0, 20]
    assert s.player.charges == s.player.charges_max - 2


def test_held_down_every_loaded_charge_goes_as_a_burst():
    s = _alone_with(TOP)
    assert _play(s, [True] * 40) == [0, HOLD - 1, HOLD - 1 + GAP]
    assert s.player.charges == 0 and not s.player.shot_ready
    assert 2 <= GAP < HOLD <= 20                     # a tap is not a burst, and a burst is one sound


def test_with_no_charge_loaded_a_press_fires_nothing():
    s = _alone_with(TOP)
    _play(s, [True] * 40)
    assert _play(s, [False, True, True, False]) == []


def test_charges_come_back_one_at_a_time_each_on_the_level_s_recharge():
    s = _alone_with(TOP)
    p = s.player
    pressed = [True] * (HOLD + GAP) + [False] * (3 * p.fireball_cooldown_max + 10)
    loaded, back = p.charges, []
    for frame, down in enumerate(pressed):
        s.enemy.world_x = p.world_x - 5000
        s.step(1 / 60, FIRE if down else NONE)
        if p.charges > loaded:
            back.append(frame)
        loaded = p.charges
    recharge = tuning.at_level(tuning.FIREBALL_COOLDOWN_BY_LEVEL, TOP)
    assert back == [recharge - 1, 2 * recharge - 1, 3 * recharge - 1]       # from the first shot
    assert p.charges == p.charges_max and p.fireball_cooldown == 0


def test_a_shot_lights_the_muzzle():
    s = _alone_with(1)
    _play(s, [True])
    assert s.player.muzzle > 0
    _play(s, [False] * 20)
    assert s.player.muzzle == 0


# ---- the stack: a shot on a Phantom the blaster holds adds to it, and it escalates ---------------

def _then(e, gap):
    """Another runner's shot landing a frame later; what it was said to do."""
    e.stunned = max(0, e.stunned - 1)
    hit = e.check_hit(_shot_at(e, gap), NullParticles(), CountingSound())
    said, e.blast_event = e.blast_event, None
    return hit, said


def test_a_shot_on_a_phantom_the_blaster_holds_stacks_its_stun_from_any_range(e):
    assert _then(e, NEAR) == (True, 'point_blank') and e.blast_stack == 1
    held = e.stunned
    assert _then(e, FAR) == (True, 'point_blank') and e.blast_stack == 2      # the stun it is in, again
    assert e.stunned == held - 1 + tuning.FIREBALL_STUN_BURST
    assert e.stun_count == 1                                                    # one stun, however stacked


def test_the_third_is_a_full_lock_and_the_stack_stops_at_the_cap(e):
    for gap in (NEAR, FAR, FAR):
        _then(e, gap)
    assert e.blast_stack == 3 and e.locked
    assert e.stunned == tuning.BLASTER_STUN_CAP
    _then(e, FAR)
    assert e.blast_stack == 4 and e.stunned == tuning.BLASTER_STUN_CAP


def test_locked_it_does_not_move():
    set_seed(5)
    s = _bare(make_sim(_kit(TOP)).reset())
    for _ in range(30):
        s.step(1 / 60, NONE)
    e = s.enemy
    e.world_x = s.player.world_x - 60           # well inside the screen: nowhere near the edge that drags it
    for gap in (NEAR, FAR, FAR):
        _then(e, gap)
    at = e.world_x
    for _ in range(10):
        s.step(1 / 60, NONE)
    assert e.locked and e.world_x == at


def test_a_flinch_is_judged_again_by_the_next_shot(e):
    assert _then(e, FAR) == (True, 'flinch') and e.blast_stack == 0
    assert _then(e, FAR) == (True, 'flinch') and e.stunned == tuning.BLASTER_FLINCH_FRAMES
    assert _then(e, NEAR) == (True, 'point_blank') and e.blast_stack == 1


def test_a_phantom_stunned_by_something_else_lets_a_shot_through(e):
    e.stunned = tuning.PERFECT_DASH_STUN
    shot = _shot_at(e, NEAR)
    assert not e.check_hit(shot, NullParticles(), CountingSound()) and shot[0].active
    assert e.blast_stack == 0


def test_the_stack_is_forgotten_when_the_stun_ends(e):
    _then(e, NEAR)
    _then(e, FAR)
    e.stunned = 1
    p = game.Player()
    p.world_x = e.world_x + 600
    for _ in range(3):
        e.update(p, [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)], NullParticles(), 0, 30.0, [])
    assert e.stunned == 0 and e.blast_stack == 0 and not e.locked


def test_each_stack_is_heard_heavier(e):
    heard = CountingSound()
    for gap in (NEAR, FAR, FAR):
        e.stunned = max(0, e.stunned - 1)
        e.check_hit(_shot_at(e, gap), NullParticles(), heard)
    assert heard.counts == {'enemy_hit': 1, 'stun_stack': 1, 'stun_lock': 1}


def test_each_hit_leaves_its_own_impact(e):
    kinds = []
    for gap in (FAR, NEAR, FAR, FAR):
        _then(e, gap)
        kinds.append(e.blast_fx[0])
    assert kinds == ['flinch', 'stun', 'stack2', 'stack3']
    assert e.blast_fx[1] > 0


def _sim_with(level):
    set_seed(5)
    s = _bare(make_sim(_kit(level), sound=CountingSound()).reset())
    s.game_time = 30.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    s.enemy.ability_timer = 10 ** 6
    return s


def _burst_at(sim, gap, frames=60):
    """Hold F with the Phantom *gap* behind: everything the run said of the shots that landed."""
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - gap, p.y, 0.0, 0
    said = []
    for _ in range(frames):
        events = sim.step(1 / 60, FIRE)
        if events['blaster']:
            said.append((events['blaster'], events['blaster_stack']))
    return said


def test_a_burst_point_blank_stacks_to_a_lock_and_is_style_once():
    sim = _sim_with(TOP)
    combo, stuns = sim.player.combo, sim.enemy.stun_count
    assert _burst_at(sim, 60) == [('point_blank', 1), ('point_blank', 2), ('point_blank', 3)]
    assert sim.player.combo == combo + tuning.COMBO_STYLE_POINT_BLANK
    assert sim.enemy.stun_count == stuns + 1 and sim.enemy.locked


def test_a_burst_taken_back_and_played_again_stacks_the_same():
    """Online play goes back to a snapshot and steps again (rollback)."""
    set_seed(5)
    sim = make_sim(_kit(TOP)).reset()
    for _ in range(30):
        sim.step(1 / 60, NONE)
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - 60, p.y, 0.0, 0
    e.ability_timer = 10 ** 6
    while not e.blast_stack:
        sim.step(1 / 60, FIRE)
    held = sim.snapshot()

    def played_out():
        for _ in range(HOLD + 2 * GAP + 10):
            sim.step(1 / 60, FIRE)
        return sim.enemy.stunned, sim.enemy.blast_stack, sim.player.charges
    first = played_out()
    sim.restore(held)
    assert played_out() == first and first[1] == tuning.BLASTER_CHARGES_BY_LEVEL[-1]


@pytest.mark.parametrize("stack", [1, 2, 3, 4])
def test_the_word_over_the_phantom_counts_the_stack_and_pops_again(g, monkeypatch, stack):
    for n in range(1, stack + 1):
        g.game_time += 0.1
        events = g.sim._events()
        events['blaster'], events['blaster_stack'] = 'point_blank', n
        g._crossfire_news(events)
    assert g._crossfire_at[1] == g.game_time                # each stack says it again, not counting up quietly
    said = []
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, size, *a, **k: said.append((text, size)))
    g._draw_crossfire()
    (word, size), = said
    assert (f"x{stack}" in word) == (stack > 1)
    assert ("POINT BLANK" in word) == (stack == 1)
    assert size == game.Game.STACK_WORD_PX[min(stack, 3) - 1]


def test_each_stack_holds_the_world_longer_and_the_lock_flashes(g):
    stops = []
    for n in (1, 2, 3):
        g._hitstop = 0
        events = g.sim._events()
        events['blaster'], events['blaster_stack'] = 'counter', n
        g._crossfire_news(events)
        stops.append(g._hitstop)
    assert stops == list(tuning.BLASTER_STACK_HITSTOP) and stops == sorted(set(stops))
    assert g._lock_flash_at == g.game_time


# ---- what the HUD shows: the charges as ammo cells -----------------------------------------------

def test_the_hud_shows_each_charge_as_a_cell_filling_as_it_comes_back(g):
    g.owned_abilities['shoot'] = TOP
    g.start_game()
    g.state, g.world_ready = game.STATE_PLAYING, True
    p = g.player
    assert g._hud_state().ammo.cells == (1.0, 1.0, 1.0)
    p.charges, p.fireball_cooldown = 1, p.fireball_cooldown_max // 4
    ammo = g._hud_state().ammo
    assert ammo.cells[0] == 1.0 and ammo.cells[2] == 0.0
    assert ammo.cells[1] == pytest.approx(0.75, abs=0.01)
    assert ammo.loaded == 1


def test_a_hud_ammo_cell_flashes_when_it_loads():
    from phantom_chase import hud

    def st(cells):
        return hud.State(pips=3, max_pips=3, dash=None,
                         bt=hud.Gauge("B", 1.0, 3, True, hud.BT_COLOUR, hud.BT_LIT),
                         ammo=hud.Ammo(cells, sum(c >= 1 for c in cells)))
    w, run = hud.Watch(), object()
    w.observe(run, st((1.0, 0.9, 0.0)), 1.0)
    mo = w.observe(run, st((1.0, 1.0, 0.0)), 1.1)
    assert mo.ammo_ready_age == 0 and mo.ammo_ready_cell == 1
    surf = pg.Surface((game.WIDTH, game.HEIGHT))
    out = hud.draw(surf, st((1.0, 1.0, 0.0)), mo, 1.1)
    assert all(f'ammo_cell_{i}' in out.rects for i in range(3))
    assert out.rects['ammo'].colliderect(out.rects['left']) and out.rects['ammo'].right <= out.rects['left'].right


# Aman, 16 November: "a diamond does not quite say 'blaster'": each cell carries the worn skin's own
# round -- a fireball for the Plasma Fireball, a bullet for the Neural Bolt -- in that skin's colours.

def test_the_hud_ammo_is_the_worn_skin_s(g):
    g.owned_abilities['shoot'] = TOP
    g.start_game()
    assert g._hud_state().ammo.skin == tuning.DEFAULT_BLASTER_SKIN
    g.owned_abilities['owned_blaster_skins'] = ['neural']
    g.owned_abilities['blaster_skin'] = 'neural'
    g.start_game()
    assert g._hud_state().ammo.skin == 'neural'


def _cell_pixels(skin):
    from phantom_chase import hud
    st = hud.State(pips=3, max_pips=3, dash=None, bt=hud.Gauge("B", 1.0, 3, True, hud.BT_COLOUR, hud.BT_LIT),
                   ammo=hud.Ammo((1.0, 1.0), 2, skin))
    surf = pg.Surface((game.WIDTH, game.HEIGHT))
    out = hud.draw(surf, st, hud.Watch().observe(object(), st, 1.0), 1.0)
    r = out.rects['ammo_cell_0']
    return [surf.get_at((game.gfx.px(x), game.gfx.px(y)))[:3]
            for x in range(r.x + 3, r.right - 3) for y in range(r.y + 3, r.bottom - 3)]


def test_every_blaster_skin_has_its_own_ammo_round():
    from phantom_chase import hud
    assert set(hud.AMMO_SKINS) == {key for key, *_ in tuning.BLASTER_SKINS}


def test_a_plasma_cell_burns_orange_and_a_neural_cell_is_magenta_and_cyan():
    plasma, neural = _cell_pixels('plasma'), _cell_pixels('neural')
    orange = sum(1 for r, g, b in plasma if r > 200 and 60 < g < 210 and b < 90)
    assert orange > len(plasma) * 0.3
    assert not any(b > 200 and r < 120 for r, g, b in plasma)                   # no cyan on a fireball
    assert sum(1 for r, g, b in neural if r > 200 and b > 150 and g < 120) > len(neural) * 0.08     # its magenta cell
    assert any(b > 200 and g > 200 and r < 140 for r, g, b in neural)          # its cyan round


def test_the_icons_differ_by_skin():
    from phantom_chase import hud
    assert _cell_pixels('plasma') != _cell_pixels('neural')
    assert hud.AMMO_SKINS['plasma'].icon is not hud.AMMO_SKINS['neural'].icon


def test_no_blaster_no_ammo_on_the_hud(g):
    g.player.can_shoot = False
    assert g._hud_state().ammo is None


# ---- what the shop, the loadout, the move list and the guide say ------------------------------

def test_the_ladder_sells_the_second_and_third_charge_in_the_ladder_s_numbers():
    levels = next(lv for key, _, _, lv in tuning.SHOP_ITEMS if key == 'shoot')
    for level in (TOP - 1, TOP):
        text = levels[level - 1][1]
        charges = tuning.at_level(tuning.BLASTER_CHARGES_BY_LEVEL, level)
        assert f"{charges} charges" in text
        assert (f"{tuning.seconds_text(tuning.blaster_stack_stun(level - 1))} -> "
                f"{tuning.seconds_text(tuning.blaster_stack_stun(level))}") in text
    stuns = [tuning.blaster_stack_stun(level) for level in range(1, TOP + 1)]
    assert stuns == sorted(set(stuns)) and stuns[-1] <= tuning.BLASTER_STUN_CAP


def test_the_loadout_shows_the_charges_and_the_full_stack():
    from phantom_chase import loadout
    for level in range(1, TOP + 1):
        shown = {s.label: s for s in loadout.stats({'shoot': level})}
        p = make_sim({'shoot': level}).reset().player
        assert shown["BLASTER CHARGES"].value == p.charges_max
        assert shown["BLASTER STUN"].value == min(tuning.BLASTER_STUN_CAP,
                                                   p.fireball_stun + (p.charges_max - 1) * tuning.FIREBALL_STUN_BURST)
    moved = {c.label: c for c in loadout.compare({'shoot': TOP - 1}, {'shoot': TOP})}
    assert moved["BLASTER CHARGES"].direction == moved["BLASTER STUN"].direction == 1


def test_the_move_list_and_the_guide_say_the_charges_the_player_owns(g):
    from phantom_chase import movelist
    for level in range(1, TOP + 1):
        g.owned_abilities['shoot'] = level
        shoot = next(m for m in movelist.moves(g, game, 'runner') if m.key == 'shoot')
        charges = tuning.at_level(tuning.BLASTER_CHARGES_BY_LEVEL, level)
        assert (f"{charges} charges" in shoot.what) == (charges > 1)
        if charges > 1:
            assert "hold" in shoot.what.lower()
            assert tuning.seconds_text(tuning.blaster_stack_stun(level)) in shoot.what
    text = "\n".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    assert "charge" in text.lower() and "hold" in text.lower()
    assert f"{tuning.blaster_stack_stun(TOP) / 60:g} s" in text


def test_the_shop_preview_fires_one_bolt_for_each_charge_on_sale(g, monkeypatch):
    drawn = []
    real = game.blaster_art.bolt
    monkeypatch.setattr(game.blaster_art, "bolt", lambda *a, **k: drawn.append(a) or real(*a, **k))

    def bolts(level):
        g.owned_abilities['shoot'] = level - 1
        seen = 0
        for ms in range(0, 3000, 40):
            drawn.clear()
            g._draw_preview_scene(pg.Rect(700, 150, 400, 220), {'key': 'shoot'}, game.NEON_CYAN, ms / 1000)
            seen = max(seen, len(drawn))
        return seen
    assert [bolts(level) for level in range(2, TOP + 1)] == list(tuning.BLASTER_CHARGES_BY_LEVEL[1:])


# ---- the bots: charges held for the moments, and spent to stack ---------------------------------

def test_a_bot_that_knows_the_kit_spends_a_charge_to_stack_a_stun():
    from phantom_chase import bots
    sim = _sim_with(TOP)
    p, e = sim.player, sim.enemy
    bot = bots.RunnerBot('hard', 1)
    fired = 0
    for _ in range(200):
        e.world_x, e.y = p.world_x - 300, p.y
        e.stunned, e.blast_stack, e.blast_kind = 100, 1, 'point_blank'
        p.charges = p.charges_max
        before = p.shots_fired
        sim.step(1 / 60, bot(sim, sim.seats[0]))
        fired += p.shots_fired > before
    assert fired > 0


def test_a_bot_does_not_waste_charges_on_a_far_phantom_that_is_only_running():
    from phantom_chase import bots
    sim = _sim_with(TOP)
    p, e = sim.player, sim.enemy
    bot = bots.RunnerBot('hard', 1)
    for _ in range(200):
        e.world_x, e.y, e.stunned, e.telegraph, e.shot_charge = p.world_x - 400, p.y, 0, None, 0
        sim.step(1 / 60, bot(sim, sim.seats[0]))
    assert p.shots_fired == 0


def test_a_burst_snares_another_runner_once():
    """In versus a bolt slows a rival it hits; a burst's later bolts are spent on the runner it has
    already slowed and do not begin the snare again."""
    from phantom_chase import versus
    Seat = game.Seat
    seats = [Seat(Seat.RUNNER, _kit(TOP)), Seat(Seat.RUNNER, _kit(1)), Seat(Seat.PHANTOM)]
    sim = make_sim()
    sim.rules = versus.VersusRules()
    sim.reset(seed=5, seats=seats)
    idle = [NONE] * 3
    for _ in range(60):
        sim.step(1 / 60, idle)
    a, b = sim.runners
    sim.enemy.world_x = a.player.world_x - 600
    snares = 0
    for frame in range(HOLD + 2 * GAP + 12):
        b.player.world_x, b.player.y = a.player.world_x - 70, a.player.y      # kept in the burst's way
        sim.step(1 / 60, [FIRE, NONE, NONE])
        snares += ('snare', 1) in sim.rules.events
    assert a.player.shots_fired == tuning.BLASTER_CHARGES_BY_LEVEL[-1] and snares == 1
    assert 0 < b.snared <= tuning.VERSUS_SNARE_FRAMES - (HOLD + 2 * GAP)      # from the first bolt


def test_a_bolt_in_flight_is_drawn_while_the_runner_blinks(monkeypatch):
    """Hurt, the runner blinks out every other few frames; the bolts it fired did too."""
    drawn = []
    monkeypatch.setattr(game.blaster_art, "bolt", lambda *a, **k: drawn.append(a))
    p = game.Player()
    p.world_x = 400.0
    fb = game.Fireball(300.0, p.y - 20, -1, True)
    p.fireballs.append(fb)
    p.invincible = 4                                    # the blink's hidden half
    p.draw(pg.Surface((game.WIDTH, game.HEIGHT)), 0.0, 1.0)
    assert drawn


def test_the_tutorial_says_the_blaster_is_back_as_a_charge():
    from phantom_chase import tutorial
    prompts = [p for section in tutorial.COURSE for p in section.prompts if 'blaster_ready' in p]
    assert prompts and all("CHARGE" in p[2] for p in prompts)


# ---- held, it stays where it was hit (Aman, 16 November) -------------------------------------------
# d64e74d dragged a caged or locked Phantom along the screen's left edge, skidding: a trap sprung on it
# showed its blast and did nothing, it slid on through a live laser gate, and the slide looked wrong.
# Stunned, it stops where it was hit and leaves the frame as the runner runs on; the off-screen arrow
# carries the cage or the lock from there (Game._draw_phantom_pressure).

STREET = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]


def _stacked(stack):
    """A run at the top blaster level with the Phantom point blank, tapped *stack* times."""
    sim = _sim_with(TOP)
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - 60, p.y, 0.0, 0
    for down in ([True] * 2 + [False] * 6) * stack:
        sim.step(1 / 60, FIRE if down else NONE)
    assert e.blast_stack == stack
    return sim


@pytest.mark.parametrize('stack', [2, 3])
def test_a_caged_or_locked_phantom_never_moves_forward_while_it_is_held(stack):
    sim = _stacked(stack)
    e, frames = sim.enemy, 0
    last = e.world_x
    while e.stunned > 0:
        assert e.stack_tier == stack
        sim.step(1 / 60, NONE)
        # only ever the leash's carry, out of sight (PHANTOM_LEASH_PX past the screen's edge)
        leash = sim.player.world_x - game.SPAWN_X - tuning.PHANTOM_LEASH_PX
        assert e.world_x <= last or e.world_x <= leash + 1
        last, frames = e.world_x, frames + 1
    assert frames > 90
    assert e.world_x - sim.camera.get_x() < 0                  # the runner ran on: it left the frame


@pytest.mark.parametrize('stack', [1, 2, 3])
def test_a_trap_blasts_a_held_phantom_back_like_any_stunned_one(stack):
    sim = _stacked(stack)
    e = sim.enemy
    before = e.world_x
    sim._jam(e, sim._events())
    for _ in range(8):
        sim.step(1 / 60, NONE)
    assert e.world_x <= before - 0.9 * tuning.TRAP_BLAST_PX


@pytest.mark.parametrize('stack', [2, 3])
def test_a_held_phantom_is_not_carried_past_a_wall_by_the_runner_s_lead(e, stack):
    for gap in (NEAR,) + (FAR,) * (stack - 1):
        _then(e, gap)
    p = game.Player()
    p.world_x = e.world_x + game.SPAWN_X + 200             # the screen's edge 200 px past it
    wall = game.Obstacle(e.world_x + 100, game.GROUND_Y - 50, 'barrier')
    at = e.world_x
    for _ in range(30):
        e.update(p, STREET, NullParticles(), 0, 30.0, [wall])
    assert e.world_x <= at < wall.x


@pytest.mark.parametrize('stack', [2, 3])
def test_off_the_screen_the_arrow_carries_the_cage_or_the_lock_and_its_countdown(monkeypatch, tmp_path, stack):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    g.boot_screen.enabled = False
    g._finish_intro()
    g.start_game()
    g.state = game.STATE_PLAYING
    e = g.sim.enemy
    for gap in (NEAR,) + (FAR,) * (stack - 1):
        _then(e, gap)
    e.world_x = g.camera.get_x() - 300
    rings = []
    monkeypatch.setattr(game.blaster_art, "stun_ring",
                        lambda surf, x, y, frac, tier, n, tick: rings.append((x, frac, tier)))
    g.draw()
    at_edge = [r for r in rings if 0 <= r[0] < 140]
    assert at_edge and at_edge[0][2] == stack and 0 < at_edge[0][1] <= 1
