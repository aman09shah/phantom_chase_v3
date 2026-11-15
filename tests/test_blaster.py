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


# ---- a press fires a round: one shot, then a double and a triple blast, their stuns stacked -------
# (Aman, 15 November: "double blast, triple blast round on press. stun time stacked.")

GAP = tuning.BLASTER_ROUND_GAP_FRAMES
TOP = len(tuning.BLASTER_ROUND_BY_LEVEL)


def _kit(level):
    return dict(game.STARTER_LOADOUT, shoot=level)


def _shots_of_a_press(level, frames=None):
    """How many shots had left, frame by frame, after one press of F at blaster *level*."""
    set_seed(3)
    s = make_sim(_kit(level)).reset()
    s.enemy.world_x = s.player.world_x - 5000           # nothing for them to land on
    seen, left = set(), []
    for frame in range(frames or GAP * 4):
        s.step(1 / 60, FIRE if frame == 0 else NONE)
        seen |= {id(fb) for fb in s.player.fireballs}
        left.append(len(seen))
    s.kept = list(s.player.fireballs)
    return s, left


def test_the_ladder_is_a_single_shot_then_a_double_and_a_triple_blast():
    rounds = tuning.BLASTER_ROUND_BY_LEVEL
    assert rounds[0] == 1                                   # the starter is one shot
    assert list(rounds) == sorted(rounds) and rounds[-2:] == (2, 3)
    assert len(rounds) == len(tuning.FIREBALL_STUN_BY_LEVEL) == len(tuning.FIREBALL_COOLDOWN_BY_LEVEL)
    stuns = [tuning.blaster_round_stun(level) for level in range(1, TOP + 1)]
    assert stuns == sorted(set(stuns))                      # every level holds it longer than the last
    assert stuns[-1] <= tuning.BLASTER_STUN_CAP


@pytest.mark.parametrize("level", range(1, TOP + 1))
def test_a_press_fires_the_round_its_level_says(level):
    s, left = _shots_of_a_press(level)
    assert left[-1] == tuning.at_level(tuning.BLASTER_ROUND_BY_LEVEL, level) == s.player.fireball_round


def test_the_shots_of_a_round_leave_a_few_frames_apart_on_one_recharge():
    s, left = _shots_of_a_press(TOP)
    assert [left[0], left[GAP - 1], left[GAP], left[2 * GAP - 1], left[2 * GAP]] == [1, 1, 2, 2, 3]
    assert 2 <= GAP <= 8                                    # a burst, not one fat ball nor three presses
    # the recharge runs from the press, and the whole round is one of them
    assert s.player.fireball_cooldown == s.player.fireball_cooldown_max - len(left)
    rounds = {fb.round for fb in s.kept}
    assert len(rounds) == 1 and None not in rounds
    assert {fb.stun for fb in s.kept} == {s.player.fireball_stun}


def test_the_next_press_is_another_round():
    s, _ = _shots_of_a_press(TOP)
    first = {fb.round for fb in s.kept}
    s.player.fireball_cooldown = 0
    s.step(1 / 60, FIRE)
    assert {fb.round for fb in s.player.fireballs} - first


def _round_at(e, gap, shots, stun=tuning.FIREBALL_STUN_BURST):
    """*shots* of one round arriving on *e*, the runner who fired them *gap* ahead of it."""
    balls = [_shot_at(e, gap)[0] for _ in range(shots)]
    for fb in balls:
        fb.owner, fb.stun, fb.round = balls[0].owner, stun, 1
    return balls


def _land(e, fb):
    """One shot arriving; the Phantom a frame further into its stun before the next."""
    hit = e.check_hit([fb], NullParticles(), CountingSound())
    said, e.blast_event = e.blast_event, None
    e.stunned = max(0, e.stunned - 1)
    return hit, said


def test_each_shot_of_a_round_that_lands_adds_its_stun(e):
    a, b, c = _round_at(e, NEAR, 3)
    assert _land(e, a) == (True, 'point_blank') and e.blast_stack == 1
    assert _land(e, b) == (True, 'point_blank') and e.blast_stack == 2
    assert e.stunned == 2 * tuning.FIREBALL_STUN_BURST - 2
    assert _land(e, c) == (True, 'point_blank') and e.blast_stack == 3
    assert e.stunned == 3 * tuning.FIREBALL_STUN_BURST - 3
    assert e.stun_count == 1                    # one stun, however many shots made it
    assert not (a.active or b.active or c.active)


def test_a_counter_s_round_stacks_though_the_first_shot_ended_the_wind_up(e):
    e.telegraph, e.telegraph_timer = 'rage', 20
    a, b = _round_at(e, FAR, 2)
    assert _land(e, a) == (True, 'counter')
    assert not e.winding_up
    assert _land(e, b) == (True, 'counter') and e.blast_stack == 2
    assert e.stunned == 2 * tuning.FIREBALL_STUN_BURST - 2


def test_a_stacked_stun_stops_at_the_cap(e):
    for fb in _round_at(e, NEAR, 3, stun=tuning.BLASTER_STUN_CAP - 10):
        _land(e, fb)
    assert e.stunned == tuning.BLASTER_STUN_CAP - 1         # capped as the last landed, a frame ago
    assert tuning.BLASTER_STUN_CAP >= tuning.blaster_round_stun(TOP)


def test_a_shot_of_another_round_passes_through_a_stunned_phantom_as_it_always_did(e):
    a, = _round_at(e, NEAR, 1)
    other, = _round_at(e, NEAR, 1)
    other.round = 2
    _land(e, a)
    stunned = e.stunned
    assert _land(e, other) == (False, None) and other.active    # or stun-lock comes back
    assert e.stunned == stunned - 1 and e.blast_stack == 1
    nobody = game.Fireball(e.world_x, e.y - e.height // 2, -1, True)
    assert _land(e, nobody) == (False, None) and nobody.active


def test_a_round_that_only_made_it_flinch_adds_no_stun(e):
    a, b, c = _round_at(e, FAR, 3)
    assert _land(e, a) == (True, 'flinch')
    for fb in (b, c):
        assert _land(e, fb) == (True, None) and not fb.active       # spent on it, and nothing said
    assert e.stunned == tuning.BLASTER_FLINCH_FRAMES - 3 and e.stun_count == 0 and e.blast_stack == 0


def test_the_stack_is_forgotten_when_the_stun_ends(e):
    for fb in _round_at(e, NEAR, 2):
        _land(e, fb)
    assert e.stun_stars > game.ChaserEnemy.STUN_STARS       # more stars round its head than a plain stun's
    e.stunned = 1
    p = game.Player()
    p.world_x = e.world_x + 600
    for _ in range(3):
        e.update(p, [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)], NullParticles(), 0, 30.0, [])
    assert e.stunned == 0 and e.blast_stack == 0
    e.stunned = tuning.PERFECT_DASH_STUN                    # a stun that is not the blaster's
    assert e.stun_stars == game.ChaserEnemy.STUN_STARS


def _sim_with(level):
    set_seed(5)
    s = _bare(make_sim(_kit(level), sound=CountingSound()).reset())
    s.game_time = 30.0
    for _ in range(30):
        s.step(1 / 60, NONE)
    s.enemy.ability_timer = 10 ** 6
    return s


def _fire_round(sim, gap, tell=None):
    """Fire with the Phantom *gap* behind: everything the run said of the round's shots."""
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - gap, p.y, 0.0, 0
    p.fireball_cooldown = 0
    said, keys = [], FIRE
    for _ in range(60):
        if tell and not said:
            e.telegraph, e.telegraph_timer = tell, 20
        events = sim.step(1 / 60, keys)
        keys = NONE
        if events['blaster']:
            said.append((events['blaster'], events['blaster_stack']))
    return said


@pytest.mark.parametrize("level", range(1, TOP + 1))
def test_point_blank_a_whole_round_lands_and_is_style_once(level):
    sim = _sim_with(level)
    shots = tuning.at_level(tuning.BLASTER_ROUND_BY_LEVEL, level)
    combo, stuns = sim.player.combo, sim.enemy.stun_count
    assert _fire_round(sim, 60) == [('point_blank', n) for n in range(1, shots + 1)]
    assert sim.player.combo == combo + tuning.COMBO_STYLE_POINT_BLANK       # the round, not each shot
    assert sim.enemy.stun_count == stuns + 1


def test_a_round_taken_back_and_played_again_stacks_the_same():
    """Online play goes back to a snapshot and steps again (rollback): the round a stun belongs to
    has to be the same round in the copy, or two machines disagree on how long it is held."""
    set_seed(5)
    sim = make_sim(_kit(TOP)).reset()           # a street as it is built: all of it can be copied
    for _ in range(30):
        sim.step(1 / 60, NONE)
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx, e.stunned = p.world_x - 60, p.y, 0.0, 0
    e.ability_timer = 10 ** 6
    p.fireball_cooldown = 0
    sim.step(1 / 60, FIRE)
    while not sim.enemy.blast_stack:
        sim.step(1 / 60, NONE)
    held = sim.snapshot()                       # one shot landed, the rest of the round still to
    def played_out():
        for _ in range(3 * GAP):
            sim.step(1 / 60, NONE)
        return sim.enemy.stunned, sim.enemy.blast_stack
    first = played_out()
    sim.restore(held)
    assert played_out() == first and first[1] == tuning.BLASTER_ROUND_BY_LEVEL[-1]


def test_a_triple_blast_holds_it_as_long_as_the_shop_says():
    sim = _sim_with(TOP)
    e, held = sim.enemy, 0
    e.world_x, e.y, e.vx, e.stunned = sim.player.world_x - 60, sim.player.y, 0.0, 0
    sim.player.fireball_cooldown = 0
    for frame in range(tuning.BLASTER_STUN_CAP + 120):
        sim.step(1 / 60, FIRE if frame == 0 else NONE)
        sim.player.fireball_cooldown = 10 ** 6              # this round only
        held += e.stunned > 0
    assert abs(held - tuning.blaster_round_stun(TOP)) <= 2, held


def test_a_counter_s_round_is_counted_as_one_counter():
    sim = _sim_with(TOP)
    counters, combo = sim.counters, sim.player.combo
    said = _fire_round(sim, 300, tell='rage')
    assert said == [('counter', n) for n in range(1, tuning.BLASTER_ROUND_BY_LEVEL[-1] + 1)]
    assert sim.counters == counters + 1 and sim.player.combo == combo + tuning.COMBO_STYLE_COUNTER


def test_a_flinch_is_said_once_a_round():
    assert _fire_round(_sim_with(TOP), 560) == [('flinch', 0)]


@pytest.mark.parametrize("stack, word", [(1, "POINT BLANK!"), (2, "POINT BLANK!  x2"), (3, "POINT BLANK!  x3")])
def test_the_word_over_the_phantom_counts_the_stack(g, monkeypatch, stack, word):
    for n in range(1, stack + 1):
        events = g.sim._events()
        events['blaster'], events['blaster_stack'] = 'point_blank', n
        g._crossfire_news(events)
    said = []
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or pg.Surface((10, 10)))
    g._draw_crossfire()
    assert said == [word]


def test_a_stack_does_not_start_the_word_again(g):
    events = g.sim._events()
    events['blaster'], events['blaster_stack'] = 'counter', 1
    g._crossfire_news(events)
    first = g._crossfire_at
    g.game_time += 0.1
    events['blaster_stack'] = 2
    g._crossfire_news(events)
    assert g._crossfire_at == first                         # it rises and fades once, counting up


def test_a_round_snares_another_runner_once():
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
    b.player.world_x, b.player.y = a.player.world_x - 120, a.player.y
    sim.enemy.world_x = b.player.world_x - 300
    snares = spent = 0
    for frame in range(40):
        before = [fb for fb in a.player.fireballs if fb.active]
        sim.step(1 / 60, [FIRE if frame == 0 else NONE, NONE, NONE])
        snares += ('snare', 1) in sim.rules.events
        spent += sum(not fb.active and fb.life > 1 for fb in before)
        if frame < 12:
            b.player.world_x, b.player.y = a.player.world_x - 120, a.player.y      # kept in the round's way
    assert snares == 1 and spent == tuning.BLASTER_ROUND_BY_LEVEL[-1]
    assert 0 < b.snared <= tuning.VERSUS_SNARE_FRAMES - 20          # from the first shot, not begun again by the last


# ---- what the shop, the loadout and the guide say of it --------------------------------------------

def test_the_shop_sells_the_double_and_the_triple_blast_in_the_ladder_s_numbers():
    levels = next(lv for key, _, _, lv in tuning.SHOP_ITEMS if key == 'shoot')
    for level, word in ((TOP - 1, "Double blast"), (TOP, "Triple blast")):
        text = levels[level - 1][1]
        shots = tuning.at_level(tuning.BLASTER_ROUND_BY_LEVEL, level)
        assert word in text and f"{shots} shots" in text
        assert (f"{tuning.seconds_text(tuning.blaster_round_stun(level - 1))} -> "
                f"{tuning.seconds_text(tuning.blaster_round_stun(level))}") in text


def test_the_loadout_shows_the_round_and_its_stacked_stun():
    from phantom_chase import loadout
    for level in range(1, TOP + 1):
        shown = {s.label: s for s in loadout.stats({'shoot': level})}
        p = make_sim({'shoot': level}).reset().player
        assert shown["BLASTER ROUND"].value == p.fireball_round
        assert shown["BLASTER STUN"].value == min(tuning.BLASTER_STUN_CAP, p.fireball_round * p.fireball_stun)
    moved = {c.label: c for c in loadout.compare({'shoot': TOP - 1}, {'shoot': TOP})}
    assert moved["BLASTER ROUND"].direction == moved["BLASTER STUN"].direction == 1


def test_the_guide_and_the_move_list_say_the_round_the_player_owns(g):
    from phantom_chase import movelist
    for level in range(1, TOP + 1):
        g.owned_abilities['shoot'] = level
        shoot = next(m for m in movelist.moves(g, game, 'runner') if m.key == 'shoot')
        shots = tuning.at_level(tuning.BLASTER_ROUND_BY_LEVEL, level)
        held = tuning.seconds_text(tuning.blaster_round_stun(level))
        assert (f"stuns it for {held}." if shots == 1 else f"stack: {held} ") in shoot.what
        assert (f"{shots} shots" in shoot.what) == (shots > 1)
    text = "\n".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    assert f"{tuning.blaster_round_stun(TOP) / 60:g} s" in text and "stack" in text.lower()


def test_the_shop_preview_shows_the_round_on_sale(g, monkeypatch):
    """One comet for a single shot, two and three for the blasts: counted by their white cores."""
    def cores(level):
        g.owned_abilities['shoot'] = level - 1
        drawn = []
        real = game.gfx.circle
        monkeypatch.setattr(game.gfx, "circle", lambda s, c, at, r, *a: drawn.append((c, r)) or real(s, c, at, r, *a))
        g._draw_preview_scene(pg.Rect(700, 150, 400, 220), {'key': 'shoot'}, game.NEON_CYAN, 0.9)
        monkeypatch.setattr(game.gfx, "circle", real)
        return sum(1 for c, r in drawn if c == game.WHITE and r == 4)
    assert [cores(level) for level in range(2, TOP + 1)] == list(tuning.BLASTER_ROUND_BY_LEVEL[1:])
