"""The Phantom's catch-up, round 2 (Aman, 16 November, on HARD: "it still catches up in the very next
moment almost immediately").

A stun now costs it a moment to get up: PHANTOM_GETUP_FRAMES slower than its run, with no catch-up,
drawn as stumbling first steps, so a 1 s stun leaves the street empty for a moment and not a blink.

With the off-screen catch-up keeping it near, it was stunned 37-40% of a strong player's run: close to
the stun-lock the chase rules out.  So a stun that starts soon after the last one ended -- or while one
still holds it -- is resisted: STUN_FATIGUE_MULT as long, and RESISTED said over it.  The Neural
Blaster's stack on a Phantom it already holds is one stun and is never cut, and the trap's blast and a
perfect dash, the two stuns a player sets up on purpose, are never weakened.

And its return from out of sight is seen and heard: the screen's left edge flashes red, the tell sounds,
and it trails speed streaks while it sprints at its catch-up."""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import tuning
from phantom_chase.tuning import STARTER_LOADOUT, maxed_loadout

NONE = Keys()
pg = game.pygame


def _sim(kit=None, seed=3):
    sim = make_sim(dict(kit or STARTER_LOADOUT)).reset(seed=seed)
    sim.god = True
    for _ in range(30):
        sim.step(1 / 60, NONE)
    return sim


def _step(sim, n=1):
    for _ in range(n):
        sim.player.health = sim.player.max_health
        sim.step(1 / 60, NONE)


def _free(sim):
    """Step until the stun that holds it is over."""
    for _ in range(600):
        if sim.enemy.stunned <= 0:
            return
        _step(sim)
    raise AssertionError("still stunned")


# ---- RESISTED -------------------------------------------------------------------------------------

def test_a_first_stun_is_full_length():
    sim = _sim()
    assert sim.enemy.stun(tuning.CROSSFIRE_STUN) == tuning.CROSSFIRE_STUN
    assert sim.enemy.stunned == tuning.CROSSFIRE_STUN and not sim.enemy.resisted


def test_a_stun_soon_after_the_last_one_ended_is_resisted():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    _step(sim, tuning.STUN_FATIGUE_WINDOW // 2)
    e.stun(tuning.CROSSFIRE_STUN)
    assert e.stunned == round(tuning.CROSSFIRE_STUN * tuning.STUN_FATIGUE_MULT)
    assert e.resisted


def test_once_the_window_has_passed_a_stun_is_full_again():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    _step(sim, tuning.STUN_FATIGUE_WINDOW + 1)
    e.stun(tuning.CROSSFIRE_STUN)
    assert e.stunned == tuning.CROSSFIRE_STUN


def test_a_stun_landing_while_another_holds_it_is_resisted():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _step(sim, tuning.CROSSFIRE_STUN - 5)            # 5 frames of it left
    assert 0 < e.stunned <= 5
    e.stun(tuning.LASER_GATE_STAGGER)
    assert e.stunned == round(tuning.LASER_GATE_STAGGER * tuning.STUN_FATIGUE_MULT)


def test_the_trap_s_blast_is_never_weakened_but_opens_the_window():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    sim._jam(e, sim._events())
    assert e.stunned == tuning.TRAP_BLAST_STUN           # its own stun, whole
    _free(sim)
    e.stun(tuning.CROSSFIRE_STUN)
    assert e.stunned == round(tuning.CROSSFIRE_STUN * tuning.STUN_FATIGUE_MULT)


def test_a_perfect_dash_is_never_weakened():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    sim.player._fatigue_before = sim.player.dash_fatigue
    sim._stagger_perfect(e)
    assert e.stunned == tuning.PERFECT_DASH_STUN


def test_the_phantom_s_own_stagger_after_a_catch_is_not_a_stun_that_counts():
    """A catch's stagger is the runner's breather, not something they did to it: no window."""
    sim = _sim()
    e = sim.enemy
    e.stunned = max(e.stunned, e.catch_stun)        # as check_contact does
    _free(sim)
    e.stun(tuning.CROSSFIRE_STUN)
    assert e.stunned == tuning.CROSSFIRE_STUN


def test_the_city_s_stuns_go_through_the_rule():
    """The laser gate, the Cyber Gun and the bombs, the rubble, the trap and a perfect dash: each a
    stun the rule weighs, none set straight on it."""
    import inspect
    src = inspect.getsource(game.SimCore)
    for stun in ('LASER_GATE_STAGGER', 'CROSSFIRE_STUN', 'BULKHEAD_STAGGER', 'TRAP_BLAST_STUN', 'PERFECT_DASH_STUN'):
        assert f'stun({stun}' in src and f'stunned = {stun}' not in src and f'stunned, {stun}' not in src


# ---- the blaster's stack is one stun ---------------------------------------------------------------

TOP = maxed_loadout()
FIRE = Keys({pg.K_f})


def _tap_point_blank(sim, taps):
    p, e = sim.player, sim.enemy
    for down in ([True] * 2 + [False] * 6) * taps:
        e.world_x, e.y = p.world_x - 60, p.y
        p.health = p.max_health
        sim.step(1 / 60, FIRE if down else NONE)


def test_a_blaster_stun_soon_after_another_is_resisted_and_its_stack_adds_in_full():
    sim = _sim(TOP)
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    _step(sim, 10)
    sim.player.charges = sim.player.charges_max
    _tap_point_blank(sim, 1)
    assert e.blast_stack == 1 and e.resisted_count >= 1
    first = e.blast_hold
    assert first < tuning.FIREBALL_STUN                  # the stun it starts is cut
    _tap_point_blank(sim, 1)
    assert e.blast_stack == 2
    assert e.blast_hold == min(tuning.BLASTER_STUN_CAP, first - 8 + tuning.FIREBALL_STUN_BURST) or \
        e.blast_hold > first                             # the stack: its whole burst on what was left


# ---- getting up -------------------------------------------------------------------------------------

def test_a_blaster_flinch_is_too_short_to_need_getting_up_from():
    sim = _sim()
    e = sim.enemy
    e.stunned = tuning.BLASTER_FLINCH_FRAMES
    _free(sim)
    assert e.getup == 0


def _chaser(dx):
    e = game.ChaserEnemy(0.0, float(game.GROUND_Y))
    e.set_difficulty('normal')
    e.speed = e.base_speed = 3.0
    e._last_dx, e._last_dy = float(dx), 0.0
    return e


def _sprint(e):
    e.apply_action(e.ACTIONS.index('sprint'))
    return e.target_vx


def test_getting_up_it_is_slower_and_does_not_catch_up():
    far = game.SPAWN_X + tuning.PHANTOM_CATCHUP_RAMP + 200
    plain = _chaser(far)
    rising = _chaser(far)
    rising.getup = tuning.PHANTOM_GETUP_FRAMES
    assert _sprint(rising) <= _sprint(plain) * tuning.PHANTOM_GETUP_SLOW / tuning.PHANTOM_CATCHUP_MULT + 1e-6
    rising.getup = 1                                     # all but up
    assert _sprint(rising) == pytest.approx(rising.speed * rising.sprint_mult, rel=0.05)


def _bare(s):
    s.calendar = False
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    return s


def _back_after(what, level='normal'):
    """Seconds from a point-blank hit until the Phantom is back on the screen, the runner at full speed
    on a bare street: the room the hit earned.  *what* is a 1 s blaster stun, the trap, or a 3 s lock
    (a stun and two stacks on it)."""
    set_seed(5)
    s = _bare(make_sim(dict(maxed_loadout())))
    s.play_level = level
    s.reset(seed=5)
    _bare(s)
    s.game_time = 60.0
    for _ in range(60 * 6):
        s.player.health = s.player.max_health
        s.enemy.ability_timer = 10 ** 6
        s.enemy.can_shoot = False
        s.step(1 / 60, NONE)
    p, e = s.player, s.enemy
    e.world_x, e.y, e.vx, e.knockback = p.world_x - 80, float(game.GROUND_Y), 0.0, 0
    if what == 'trap':
        s._jam(e, s._events())
    else:
        e.stun(tuning.FIREBALL_STUN_STARTER if what == 'stun' else tuning.FIREBALL_STUN)
        if what == 'lock':
            e.blast_stack = 1
            e._stack_hit(s.particles, s.sound)
            e._stack_hit(s.particles, s.sound)
    gone = False
    for f in range(1, 60 * 20):
        s.player.health = s.player.max_health
        e.ability_timer = 10 ** 6
        s.step(1 / 60, NONE)
        seen = e.world_x + e.width / 2 >= s.camera.get_x()
        gone = gone or not seen
        if gone and seen:
            return f / 60
    return f / 60


def _stunned_on_bare_street(behind, stun):
    set_seed(5)
    s = _bare(make_sim(dict(STARTER_LOADOUT)).reset(seed=5))
    s.game_time = 60.0
    for _ in range(60):
        s.enemy.ability_timer = 10 ** 6
        s.step(1 / 60, NONE)
    p, e = s.player, s.enemy
    e.world_x, e.y, e.vx, e.knockback = p.world_x - behind, float(game.GROUND_Y), 0.0, 0
    e.can_shoot = False
    e.stun(stun)
    for _ in range(stun):
        e.ability_timer = 10 ** 6
        s.step(1 / 60, NONE)
    return s


def _in_sight(s):
    return s.enemy.world_x + s.enemy.width / 2 >= s.camera.get_x()


def test_after_a_stun_on_the_screen_it_is_seen_taking_a_moment_to_get_up():
    """The stumble is drawn to explain a slow Phantom: where the runner can see it, it plays."""
    s = _stunned_on_bare_street(20, tuning.PHANTOM_GETUP_MIN)
    _step(s, 2)
    assert _in_sight(s) and s.enemy.getup > 0


def test_out_of_sight_it_does_not_get_up_but_chases_at_its_capped_catch_up():
    """Critic, round 2: on NORMAL the Phantom spent 22% of a run getting up out of sight, at 40% of its
    pace, where nobody saw the stumble that cost it the ground: the street was empty for nothing.  Out
    of sight it now chases at its catch-up, never above PHANTOM_CATCHUP_MULT its sprint."""
    s = _stunned_on_bare_street(game.SPAWN_X + 300, tuning.CROSSFIRE_STUN)
    e = s.enemy
    assert not _in_sight(s)
    top = 0.0
    for _ in range(40):
        _step(s)
        if _in_sight(s):
            break
        assert e.getup == 0 or e.getup >= tuning.PHANTOM_GETUP_FRAMES - 1     # a frame at most
        top = max(top, abs(e.vx) / (e.speed * e.sprint_mult))
    assert 1.0 < top <= tuning.PHANTOM_CATCHUP_MULT + 1e-6


def test_a_one_second_stun_earns_a_moment_of_street_not_a_blink():
    """It was back 0.65 s after a 1 s stun ended, before the runner had seen it go (Aman, 16 November:
    "it still catches up in the very next moment").  Out of sight it no longer stumbles where nobody
    sees it (critic, round 2), so the room is what the stun and its capped catch-up leave: from the
    hit, at least 1.5 s before it is back."""
    assert tuning.FIREBALL_STUN_STARTER == 60
    assert 1.5 <= _back_after('stun') <= 2.5


def test_a_trap_or_a_long_lock_earns_more_room_than_a_one_second_stun():
    stun = _back_after('stun')
    assert _back_after('trap') > stun and _back_after('lock') > stun


def test_on_hard_it_shakes_the_stun_off_sooner_but_is_still_gone_a_moment_not_a_blink():
    """HARD's Phantom serves DIFFICULTY['hard']['stun'] of a stun (Aman, 18 November): it is back
    sooner than NORMAL's, and still not in the very next moment."""
    assert 1.0 <= _back_after('stun', 'hard') < _back_after('stun')


# ---- RESISTED, said over it --------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.boot_screen.enabled = False
    shell._finish_intro()
    shell.stats['runs'] = 50
    shell.start_game()
    shell.state = game.STATE_PLAYING
    shell.sim.god = True
    for _ in range(30):
        shell.update(1 / 60)
    return shell


def _said(g, monkeypatch):
    said = []
    real, stamp = game.text_surface, game.impact.draw
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: said.append(text) or real(text, *a, **k))
    monkeypatch.setattr(game.impact, "draw", lambda surface, text, *a, **k: said.append(text) or stamp(surface, text, *a, **k))
    g.draw()
    monkeypatch.setattr(game, "text_surface", real)
    monkeypatch.setattr(game.impact, "draw", stamp)
    return said


def test_a_resisted_stun_is_reported_and_said_over_the_phantom(g, monkeypatch):
    e = g.sim.enemy
    e.world_x = g.player.world_x - 150
    e.stun(60)
    e.stun(60)                                       # while the first holds it
    seen = []
    real = g.sim.step

    def step(*a, **k):
        out = real(*a, **k)
        seen.append(out['resisted'])
        return out
    monkeypatch.setattr(g.sim, "step", step)
    g.update(1 / 60)
    assert seen == [True]
    assert "RESISTED" in _said(g, monkeypatch)


# ---- said in the guide ---------------------------------------------------------------------------------

def test_the_guide_says_it_catches_up_fast_out_of_sight(g):
    enemy_ai = next(lines for title, _, lines in g._get_guide_sections() if title.startswith("ENEMY AI"))
    text = "\n".join(enemy_ai)
    assert "out of sight" in text.lower()
    assert f"{tuning.PHANTOM_LEASH_PX // tuning.PX_PER_M} m" in text
    assert f"x{tuning.PHANTOM_CATCHUP_MULT:g}" in text
    assert "RESISTED" in text and f"{tuning.STUN_FATIGUE_WINDOW / 60:g} s" in text


# ---- coming back from out of sight is seen and heard ------------------------------------------------------

def _from_far(sim):
    """The Phantom far out of sight, then running back: the frame it reappears."""
    e, p = sim.enemy, sim.player
    e.world_x = p.world_x - 4000
    e.stunned = e.getup = 0
    for i in range(60 * 20):
        p.health = p.max_health
        out = sim.step(1 / 60, NONE)
        if out['returning']:
            return out, i
    raise AssertionError("it never came back")


def test_a_phantom_back_from_out_of_sight_says_so_once_as_it_reaches_the_screen():
    sim = _sim()
    _from_far(sim)
    e = sim.enemy
    assert e.world_x + e.width / 2 >= sim.camera.get_x() - 15     # the camera has moved on a frame
    following = [sim.step(1 / 60, NONE)['returning'] for _ in range(60)]
    assert not any(following)


def test_it_comes_back_at_a_surge_the_streaks_are_drawn_for():
    sim = _sim()
    _from_far(sim)
    assert sim.enemy.surge > tuning.PHANTOM_STREAK_SURGE


def test_a_phantom_out_of_sight_only_a_moment_does_not_say_it_is_back():
    sim = _sim()
    e, p = sim.enemy, sim.player
    for _ in range(600):
        p.health = p.max_health
        e.stunned = 0
        e.unseen = min(e.unseen, tuning.PHANTOM_RETURN_UNSEEN_FRAMES - 2)
        assert not sim.step(1 / 60, NONE)['returning']


def test_its_return_flashes_the_left_edge_red_and_plays_the_tell(g, monkeypatch):
    played = []
    monkeypatch.setattr(g.sound, "play", lambda name, *a, **k: played.append(name))
    g._return_news({'returning': True})
    assert 'phantom_tell' in played
    g.draw()
    lit = [game.screen.get_at((game.gfx.px(2), game.gfx.px(y)))[:3] for y in range(200, 600, 40)]
    mid_lit = game.screen.get_at((game.gfx.px(640), game.gfx.px(300)))[:3]
    g._return_at = None
    g.draw()
    plain = [game.screen.get_at((game.gfx.px(2), game.gfx.px(y)))[:3] for y in range(200, 600, 40)]
    redder = sum(a[0] - a[2] for a in lit) - sum(b[0] - b[2] for b in plain)
    assert redder > 40 * len(lit)
    # and the background is never dimmed for it: the middle of the screen is untouched
    assert game.screen.get_at((game.gfx.px(640), game.gfx.px(300)))[:3] == mid_lit


def test_streaks_trail_a_phantom_sprinting_at_its_catch_up(g):
    e = g.sim.enemy
    e.world_x = g.camera.get_x() + 200
    e.y = float(game.GROUND_Y)
    e.stunned = 0

    k = tuning.PHANTOM_DRAWN

    def behind():
        g.draw()
        x0 = int(e.world_x - g.camera.get_x())
        return [game.screen.get_at((game.gfx.px(int(x0 - x * k)), game.gfx.px(int(e.y - y * k))))[:3]
                for x in range(30, 90, 6) for y in (20, 35, 50)]
    e.surge = 0.5                                   # running, not sprinting
    calm = behind()
    e.surge = tuning.PHANTOM_CATCHUP_MULT
    fast = behind()
    assert sum(a != b for a, b in zip(calm, fast)) >= 4


def test_a_catch_s_own_stagger_ends_without_getting_up_even_soon_after_a_stun():
    sim = _sim()
    e = sim.enemy
    e.stun(tuning.CROSSFIRE_STUN)
    _free(sim)
    _step(sim, tuning.PHANTOM_GETUP_FRAMES + 1)
    e.stunned = max(e.stunned, e.catch_stun)        # as check_contact does, inside the window
    _free(sim)
    assert e.getup == 0
