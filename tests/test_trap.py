"""The thrown trap: aimed while holding back, thrown on a ballistic arc, and the Phantom that
touches it JAMMED (no tricks) and EXPOSED (the next dash into it is a perfect one that pays).

docs/research/2026-10-22-rework-research.md, section 7.  Everything runs on a real SimCore.
"""

import json

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import pad, tuning
from phantom_chase import trap as tp

pg = game.pygame
STEP = 1 / 60
LEFT, F, SHIFT, RSHIFT = pg.K_LEFT, pg.K_f, pg.K_LSHIFT, pg.K_RSHIFT
ALL = {"double_jump": 1, "dash": 2, "shoot": 2, "trap": 2}


def _flat(sim, pieces=((-3000, 9000),)):
    """The street as nothing but road: *pieces* of ground (left, right), nothing else on it."""
    w = sim.world
    w.platforms = [game.Platform(a, game.GROUND_Y, b - a, 100) for a, b in pieces]
    w.obstacles, w.lasers, w.pads, w.vents, w.coins, w.powerups = [], [], [], [], [], []
    return w


@pytest.fixture
def sim():
    set_seed(0)
    s = make_sim(ALL, sound=CountingSound())
    s.reset()
    s.game_time = 20.0
    _flat(s)
    p = s.player
    p.y, p.vy, p.on_ground = float(game.GROUND_Y), 0.0, True
    s.enemy.world_x = p.world_x - 2500         # out of the way unless a test brings it in
    s.enemy._decision_timer = 99
    return s


def step(sim, *held):
    return sim.step(STEP, Keys(set(held)))


def hold_back(sim, frames=3):
    for _ in range(frames):
        step(sim, LEFT)


# ---- aiming -----------------------------------------------------------------------------------

def test_aiming_needs_holdback_a_ready_trap_and_the_trap_unlocked(sim):
    step(sim)
    assert not sim.trap_aiming                              # no Holdback: no aiming
    step(sim, LEFT)
    assert sim.trap_aiming
    sim.trap_charge.spend()
    step(sim, LEFT)
    assert not sim.trap_aiming                              # nothing ready
    sim.trap_charge.left = 0
    sim.player.can_trap = False
    step(sim, LEFT)
    assert not sim.trap_aiming                              # not earned yet


def test_letting_go_of_holdback_cancels_and_keeps_the_trap(sim):
    hold_back(sim, 10)
    assert sim.trap_aiming
    step(sim)                                               # let go
    assert not sim.trap_aiming
    step(sim, F)                                            # F is the blaster again
    assert sim.trap is None and sim.trap_charge.ready
    assert sim.player.fireballs


@pytest.mark.parametrize("key", [F, SHIFT, RSHIFT])
def test_while_aiming_the_throw_input_throws_and_the_dash_and_blaster_do_not(sim, key):
    hold_back(sim)
    events = step(sim, LEFT, key)
    p = sim.player
    assert events["trap"] == "thrown" and sim.trap is not None
    assert p.dash_timer == 0 and not p.fireballs
    assert not sim.trap_charge.ready and not sim.trap_aiming


def test_without_a_trap_ready_holdback_is_plain_holdback(sim):
    sim.trap_charge.spend()
    hold_back(sim)
    step(sim, LEFT, SHIFT)
    assert sim.player.dash_timer > 0 and sim.trap is None   # the dash
    step(sim, LEFT, F)
    assert sim.player.fireballs                             # and the blaster


def test_with_a_trap_ready_a_dash_without_holdback_is_a_dash(sim):
    """Dashing through a laser gate, or anything else, is untouched: only Holdback aims."""
    events = step(sim, SHIFT)
    assert sim.player.dash_timer > 0 and sim.trap is None and events["trap"] is None
    assert sim.trap_charge.ready


def test_a_throw_key_held_on_past_the_throw_does_not_fire_once_holdback_is_let_go(sim):
    hold_back(sim)
    step(sim, LEFT, F, SHIFT)
    for _ in range(5):
        step(sim, F, SHIFT)                                 # Holdback let go, both still down
    p = sim.player
    assert not p.fireballs and p.dash_timer == 0
    step(sim)                                               # released...
    step(sim, F)                                            # ...and pressed again: the blaster
    assert p.fireballs


def test_catching_your_breath_still_works_with_a_trap_ready(sim):
    p = sim.player
    p.dash_cooldown = p.breakthrough_cooldown = 200
    hold_back(sim, round(game.HOLDBACK_EASE_DOWN_S * 60) + 2)
    assert sim.trap_aiming and p.catching_breath == 1.0
    before = p.dash_cooldown, p.breakthrough_cooldown
    step(sim, LEFT)
    assert before[0] - p.dash_cooldown == pytest.approx(game.HOLDBACK_RECHARGE_MULT)
    assert before[1] - p.breakthrough_cooldown == pytest.approx(game.HOLDBACK_RECHARGE_MULT)


# ---- where it goes ------------------------------------------------------------------------------

def _throw(sim, aim):
    """Aim, read the preview, throw, and fly it out: (the preview's trap, the thrown one, events seen).
    *aim* may be a function of the hand's position as the runner is when it throws."""
    hold_back(sim)
    sim.trap_aim = aim(*sim.trap_origin()) if callable(aim) else aim
    _, preview = sim.trap_preview()
    step(sim, LEFT, F)
    thrown, seen = sim.trap, []
    for _ in range(tuning.TRAP_PREVIEW_FRAMES + 5):
        seen.append(step(sim)["trap"])
        if thrown.state != tp.FLYING:
            break
    return preview, thrown, seen


@pytest.mark.parametrize("dx", [320, -250])
def test_a_throw_lands_where_its_preview_said_forward_and_back(sim, dx):
    hand = []
    preview, thrown, seen = _throw(sim, lambda ox, oy: hand.append(ox) or ("point", dx, game.GROUND_Y - oy))
    assert preview.state == thrown.state == tp.ARMED and "landed" in seen
    assert (thrown.x, thrown.y) == (preview.x, preview.y)
    assert thrown.x == pytest.approx(hand[0] + dx, abs=1.0) and thrown.y == game.GROUND_Y
    assert sim.trap is thrown                                # it stays, armed


def test_a_throw_onto_a_platform_sticks_to_its_top(sim):
    ox, oy = sim.trap_origin()
    ledge = game.Platform(int(ox) + 180, game.GROUND_Y - 130, 220, 20)
    sim.world.platforms.append(ledge)
    preview, thrown, _ = _throw(sim, lambda x, y: ("point", ox + 290 - x, ledge.y - y))
    assert (thrown.x, thrown.y) == (preview.x, preview.y)
    assert thrown.state == tp.ARMED and thrown.y == ledge.y and ledge.x <= thrown.x < ledge.x + ledge.width
    assert thrown.support is ledge


def test_a_throw_into_a_pit_is_lost_and_not_refunded(sim):
    ox, oy = sim.trap_origin()
    _flat(sim, ((-3000, int(ox) + 120), (int(ox) + 520, 9000)))
    preview, thrown, seen = _throw(sim, ("point", 320, game.GROUND_Y - oy))
    assert preview.state == thrown.state == tp.LOST and "lost" in seen
    assert sim.trap is None and not sim.trap_charge.ready


@pytest.mark.parametrize("stick, ahead", [((-0.7, -0.7), False), ((1.0, -0.3), True), ((0.0, -1.0), None)])
def test_the_stick_aims_by_angle_and_pushes_by_power(sim, stick, ahead):
    hold_back(sim)
    ox, _ = sim.trap_origin()
    preview, thrown, _ = _throw(sim, ("stick", *stick))
    assert (thrown.x, thrown.y) == (preview.x, preview.y) and thrown.state == tp.ARMED
    if ahead is not None:
        assert (thrown.x > ox) == ahead
    soft = tp.aim_velocity(("stick", stick[0] * 0.5, stick[1] * 0.5))
    hard = tp.aim_velocity(("stick", *stick))
    assert abs(complex(*soft)) < abs(complex(*hard))        # a lighter push is a softer throw


def test_with_no_aim_it_drops_in_the_phantom_s_path_behind_the_runner(sim):
    hand = []
    preview, thrown, _ = _throw(sim, lambda ox, oy: hand.append(ox))
    assert thrown.state == tp.ARMED and thrown.x == pytest.approx(hand[0], abs=1.0)
    assert thrown.x < sim.player.world_x                     # by the time it lands, it is behind


def test_a_mouse_target_past_the_range_is_brought_in(sim):
    far = tp.aim_velocity(("point", 5000.0, 0.0))
    assert far == pytest.approx(tp.aim_velocity(("point", float(tuning.TRAP_RANGE_PX), 0.0)))


def test_one_trap_in_the_world_at_a_time(sim):
    _throw(sim, ("point", 200, 30))
    first = sim.trap
    sim.trap_charge.left = 0
    _throw(sim, ("point", 400, 30))
    assert sim.trap is not first and sim.trap.state == tp.ARMED


def test_a_trap_left_far_behind_goes(sim):
    _throw(sim, None)
    sim.player.world_x += 3 * game.WIDTH
    sim.camera.x = sim.player.world_x - game.SPAWN_X
    step(sim)
    assert sim.trap is None


# ---- what sets it off ------------------------------------------------------------------------------

def _armed_at(sim, x):
    sim.trap = tp.Trap.armed_at(float(x), float(game.GROUND_Y))
    return sim.trap


def _phantom_runs_over(sim, e, frames=90):
    seen = []
    for _ in range(frames):
        e._decision_timer = 99
        e._pending_action = game.ChaserEnemy.ACTIONS.index("advance")
        seen.append(step(sim)["jammed"])
    return seen


def test_the_phantom_running_into_an_armed_trap_is_jammed_once(sim):
    p, e = sim.player, sim.enemy
    p.invincible = 9999
    e.world_x, e.y = p.world_x - 300, float(game.GROUND_Y)
    _armed_at(sim, p.world_x - 100)
    seen = _phantom_runs_over(sim, e)
    assert seen.count("phantom") == 1 and sim.trap is None and sim.jams == 1
    assert e.jammed > 0


def test_its_split_echo_is_burst_by_one(sim):
    p, e = sim.player, sim.enemy
    p.invincible = 9999
    e.world_x = p.world_x - 2500
    sim._split()
    echo = sim.echo
    echo.world_x, echo.y, echo.stunned = p.world_x - 300, float(game.GROUND_Y), 0
    _armed_at(sim, p.world_x - 100)
    seen = _phantom_runs_over(sim, echo)
    assert "echo" in seen and sim.echo is None and not e.jammed


# ---- the blast: what a player sees it do ---------------------------------------------------------
# Aman, 12 November: the trap "seems quite pointless".  Its jam stopped tricks the player never
# saw not happen, and the Phantom ran on at the same pace.  Sprung, it now goes off: the Phantom
# is thrown back TRAP_BLAST_PX and stunned, as well as jammed.

def _spring(sim):
    """The Phantom run onto a trap: (where the trap was, the events of the frame it went off)."""
    p, e = sim.player, sim.enemy
    p.invincible = 9999
    e.world_x, e.y = p.world_x - 300, float(game.GROUND_Y)
    at = _armed_at(sim, p.world_x - 100).x
    for _ in range(120):
        e._decision_timer = 99
        e._pending_action = game.ChaserEnemy.ACTIONS.index("advance")
        events = step(sim)
        if events["jammed"]:
            return at, events
    raise AssertionError("it never reached the trap")


def test_sprung_it_blasts_the_phantom_back_and_stuns_it(sim, monkeypatch):
    monkeypatch.setattr(game, 'PHANTOM_LEASH_PX', 10 ** 6)   # the blast alone: off the screen its leash holds it
    e = sim.enemy
    stuns = e.stun_count
    at, _ = _spring(sim)
    assert e.stunned > 0 and e.stun_count == stuns + 1 and e.jammed > 0
    for _ in range(20):
        step(sim)
    assert at - e.world_x > tuning.TRAP_BLAST_PX * 0.8
    assert e.stunned > 0                                    # still down: the stun outlasts the throw


def test_the_blast_is_seen_where_it_went_off(sim):
    before = len(sim.blasts)
    at, _ = _spring(sim)
    assert len(sim.blasts) == before + 1
    assert abs(sim.blasts[-1].x - at) < 80


def test_thrown_straight_into_the_phantom_it_goes_off_at_once(sim):
    p, e = sim.player, sim.enemy
    p.invincible = 9999
    e.world_x, e.y = p.world_x - 60, float(game.GROUND_Y)
    sim.trap = tp.Trap(e.world_x, e.y - 20, 0.0, -12.0)       # rising through its body
    assert step(sim)["jammed"] == "phantom"
    assert sim.trap is None and e.stunned > 0


def test_a_person_s_phantom_is_thrown_stunned_and_jammed_by_it_as_any_is():
    set_seed(2)
    s = make_sim()
    s.reset(seed=3, seats=[game.Seat(game.Seat.RUNNER, tuning.maxed_loadout()), game.Seat(game.Seat.PHANTOM)])
    _flat(s)
    e, runner = s.enemy, s.seats[0]
    e.world_x, e.y = runner.player.world_x - 400, float(game.GROUND_Y)
    runner.trap = tp.Trap.armed_at(e.world_x + 30, float(game.GROUND_Y))
    for _ in range(30):
        x = e.world_x
        if s.step(STEP, [Keys(), Keys()])[0]['jammed']:
            break
    assert e.jammed > 0 and e.stunned > 0
    s.step(STEP, [Keys(), Keys()])
    assert e.world_x < x


def test_the_runner_never_sets_off_its_own_trap(sim):
    p = sim.player
    t = _armed_at(sim, p.world_x + 60)
    for _ in range(60):
        step(sim)
    assert p.world_x > t.x + 100 and sim.trap is t and t.state == tp.ARMED


def test_a_trap_in_flight_past_the_runner_sets_off_nothing(sim):
    p = sim.player
    sim.trap = tp.Trap(p.world_x, p.y - 20, 0.0, -12.0)       # rising through the runner's own body
    assert step(sim)["jammed"] is None and sim.trap is not None


# ---- JAMMED: no tricks --------------------------------------------------------------------------

def test_a_jam_ends_a_stealth_at_once(sim):
    e = sim.enemy
    e.current_ability, e.ability_timer, e.stealth_alpha = "stealth", 200, 38
    e.announce_timer = 60
    e.jam(tuning.TRAP_JAM_FRAMES)
    assert e.current_ability is None and e.stealth_alpha == 255 and e.announce_timer == 0


def test_a_jam_ends_a_rage_at_once(sim):
    e = sim.enemy
    e.current_ability, e.ability_timer, e.rage_active = "rage", 200, True
    e.speed = e.base_speed * game.RAGE_SPEED_MULT
    e.jam(tuning.TRAP_JAM_FRAMES)
    step(sim)
    assert not e.rage_active and e.current_ability is None and e.speed == e.base_speed


def test_a_jam_ends_a_phase_shift(sim):
    e = sim.enemy
    e.current_ability, e.ability_timer = "phase_shift", 100
    e.phase_shift_active = True
    e.jam(tuning.TRAP_JAM_FRAMES)
    assert e.current_ability is None and not e.phase_shift_active


def test_a_jam_cancels_a_wind_up_and_a_charging_shot(sim):
    e = sim.enemy
    e.telegraph, e.telegraph_timer = "rage", 20
    e.shot_charge = 10
    e.jam(tuning.TRAP_JAM_FRAMES)
    assert e.telegraph is None and e.telegraph_timer == 0 and e.shot_charge == 0


class AlwaysAbility(game.ChaseController):
    """A driver that asks for its ability every decision: the Hunter's 'ability' action, say."""
    is_hunter = False

    def act(self, obs):
        return game.ChaserEnemy.ACTIONS.index("ability")


@pytest.mark.parametrize("driver", ["scripted", "always"])
def test_jammed_it_uses_no_ability_and_fires_no_shot_and_after_it_does_again(sim, monkeypatch, driver):
    monkeypatch.setattr(game, "PHANTOM_SHOT_CHANCE", 1.0)
    p, e = sim.player, sim.enemy
    p.invincible, p.health = 99999, 99
    if driver == "always":
        e.controller = AlwaysAbility()
    late = float(game.PHANTOM_SHOOTS_FROM_LEVEL)             # far enough in that it shoots
    sim.difficulty = late
    monkeypatch.setattr(sim, "_distance_difficulty", lambda: late)
    e.world_x, e.y = p.world_x - 120, float(game.GROUND_Y)
    e.ability_cycle_timer, e.ability_cooldown, e.fireball_cooldown = 10_000, 0, 0
    e.jam(tuning.TRAP_JAM_FRAMES)
    for _ in range(tuning.TRAP_JAM_FRAMES):
        step(sim)
        e.world_x = p.world_x - 120                         # kept in range throughout
        assert e.telegraph is None and e.current_ability is None and not e.shot_charge and not e.fireballs
    assert not e.jammed and not e.exposed
    tells = shots = 0
    for _ in range(e.ability_cycle_interval + game.PHANTOM_TELL_FRAMES + 30):
        step(sim)
        e.world_x = p.world_x - 120
        tells += bool(e.telegraph)
        shots += bool(e.shot_charge)
    assert tells and shots                                  # its tricks come back once it is over


def test_the_jam_resets_its_ability_clock_so_nothing_fires_the_moment_it_ends(sim):
    e = sim.enemy
    e.ability_cycle_timer = 10_000
    e.jam(5)
    for _ in range(5):
        step(sim)
    assert not e.jammed and e.ability_cycle_timer < e.ability_cycle_interval and not e.ability_ready()


def test_a_set_piece_being_warned_is_called_off_and_comes_again_after(sim):
    p, e = sim.player, sim.enemy
    p.invincible = 9999
    sim.setpiece = ["ambush", 200]
    sim.setpieces_done.add(sim.district)
    e.world_x, e.y = p.world_x - 300, float(game.GROUND_Y)
    _armed_at(sim, p.world_x - 100)
    cancelled = None
    for _ in range(90):
        e._decision_timer, e._pending_action = 99, game.ChaserEnemy.ACTIONS.index("advance")
        events = step(sim)
        if events["setpiece"] and events["setpiece"][0] == "cancel":
            cancelled = events["setpiece"]
            break
    assert cancelled == ("cancel", "ambush") and sim.setpiece is None
    assert sim.district not in sim.setpieces_done           # its district may have it again


# ---- EXPOSED: the next dash into it is perfect, and pays ------------------------------------------

def _exposed(sim, behind=200):
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx = p.world_x - behind, p.y, 0.0     # not closing in: no ordinary perfect dash
    e.jam(tuning.TRAP_JAM_FRAMES)
    p._since_ready = 0                                      # and not held in reserve
    p.breakthrough_cooldown = 300
    return p, e


def test_a_dash_at_the_jammed_phantom_is_perfect_whatever_its_timing_and_pays(sim):
    p, e = _exposed(sim)
    coins = p.coins
    events = step(sim, SHIFT)
    assert events["perfect"] and events["trap_payout"] == tuning.TRAP_PAYOUT_COINS
    assert e.stunned >= game.PERFECT_DASH_STUN - 1
    assert p.coins == coins + tuning.TRAP_PAYOUT_COINS
    assert p.dash_cooldown == 0 and p.breakthrough_cooldown == 0
    assert not e.exposed


def test_the_exposed_payout_comes_once(sim):
    p, e = _exposed(sim)
    step(sim, SHIFT)
    coins = p.coins
    for _ in range(game.DASH_DURATION + game.PERFECT_DASH_STUN + 2):
        step(sim)
    e.world_x = p.world_x - 200
    events = step(sim, SHIFT)
    assert not events["trap_payout"] and p.coins == coins


def test_a_dash_out_of_its_reach_spends_nothing(sim):
    p, e = _exposed(sim, behind=game.PERFECT_TELL_PX + 400)
    events = step(sim, SHIFT)
    assert not events["trap_payout"] and e.exposed


def test_it_is_no_longer_exposed_once_the_jam_ends(sim):
    p, e = _exposed(sim)
    e.jammed = 3
    for _ in range(3):
        step(sim)
    assert not e.exposed
    assert not step(sim, SHIFT)["trap_payout"]


# ---- owning it, and its charge -------------------------------------------------------------------

def test_it_recharges_on_its_timer(sim):
    hold_back(sim)
    step(sim, LEFT, F)
    for _ in range(tuning.TRAP_COOLDOWN - 1):
        step(sim)
    assert not sim.trap_charge.ready
    assert sim.trap_charge.frac == pytest.approx(1 - 1 / tuning.TRAP_COOLDOWN)
    step(sim)
    assert sim.trap_charge.ready and sim.trap_charge.frac == 1.0


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.input.last_device = 'keyboard'
    return shell


def test_a_new_player_has_one_from_the_first_run(g):
    assert g.owned_abilities["trap"] == 1 and g.sim.player.can_trap
    assert g.sim.trap_charge.full == tuning.TRAP_COOLDOWN_STARTER
    assert g._hud_state().slots and g._hud_state().slots[0].label == "TRAP"
    g.draw()


def test_the_daily_run_has_the_trap_and_the_reversal_the_same_for_everyone(g):
    """It had neither while they were being tried out, which left the one mode everyone runs alike
    without the two moves the chase is built round (scored 5/10)."""
    assert game.DAILY_LOADOUT["trap"] == game.STARTER_LOADOUT["trap"] and game.DAILY_LOADOUT["super"] == 1
    g.owned_abilities["trap"] = 2                           # what the save holds changes nothing
    g.start_game(ranked=True)
    p = g.sim.player
    assert p.can_trap and p.can_super
    assert g.sim.trap_charge.full == tuning.TRAP_COOLDOWN_STARTER
    g.sim.player.distance = 2_000 * game.PX_PER_M
    g.update(STEP)
    assert g.sim.player.can_trap and g.owned_abilities["trap"] == 2     # and the run changes nothing in the save
    g.start_game(ranked=False)
    assert g.sim.player.can_trap


def test_an_old_save_without_a_trap_gets_the_starter_trap(tmp_path, monkeypatch):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True,
                                "abilities": {"dash": 1, "shoot": 1, "double_jump": 1},
                                "bindings": {"holdback": pg.K_a, "shoot": pg.K_f},
                                "pad_bindings": {"jump": "a", "holdback": "ls_left", "dash": "rt",
                                                 "shoot": "x", "version": 3}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    shell = game.Game()
    shell.start_game()
    assert shell.sim.player.can_trap and shell.owned_abilities["trap"] == 1
    assert shell.owned_abilities["dash"] == 2 and shell.owned_abilities["shoot"] == 2    # moved up
    assert shell.input.bindings["holdback"] == pg.K_a
    assert "lb" in pad.controls_for(shell.input.pad_bindings, "holdback")


# ---- the controller ----------------------------------------------------------------------------

class FakePad:
    """A raw joystick with Xbox numbering: A 0, B 1, X 2, Y 3, LB 4, RB 5; axes lx ly rx ry lt rt."""

    def __init__(self, name="Xbox Controller"):
        self._name, self.buttons, self.axes, self.hat = name, set(), [0.0] * 6, (0, 0)

    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return 6
    def get_axis(self, i): return self.axes[i]


class NoKeys(dict):
    def __missing__(self, key):
        return False


def test_lb_holds_back_on_a_pad(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    fake.buttons = {4}
    keys = g.input.game_keys(NoKeys())
    assert keys[pg.K_LEFT] and not keys[pg.K_LSHIFT] and not keys[pg.K_f]
    assert "lb" in pad.PAD_EXTRAS["holdback"] and "lb" not in pad.SPARE_CONTROLS


def test_lb_given_to_another_action_stays_that_action_s():
    b = pad.clean_bindings({"shoot": "lb", "version": 3})
    assert b["shoot"] == "lb" and "lb" not in pad.controls_for(b, "holdback")
    assert pad.clean_bindings(pad.saved_bindings(b)) == b
    b = pad.clean_bindings({"jump": "ls_left", "shoot": "dpad_left", "version": 2})   # an old save
    assert list(b.values()).count(b["holdback"]) == 1 and b["holdback"] not in pad.RESERVED
    assert pad.clean_bindings(pad.saved_bindings(b)) == b


def test_the_right_stick_aims_and_rt_throws(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    p = g.sim.player
    p.can_trap = True
    g.sim.enemy.world_x = p.world_x - 2500
    fake.buttons = {4}                                      # LB: Holdback
    fake.axes[2], fake.axes[3] = 0.9, -0.4                  # the right stick, forward and up
    g.update(STEP)
    assert g.sim.trap_aiming and g.sim.trap_aim == ("stick", 0.9, -0.4)
    fake.axes[5] = 0.9                                      # RT
    g.update(STEP)
    assert g.sim.trap is not None and g.sim.trap.vx > 0 and p.dash_timer == 0


def test_a_centred_stick_is_the_default_throw(g):
    fake = FakePad()
    g.input.joysticks[1] = fake
    g.sim.player.can_trap = True
    fake.buttons = {4}
    fake.axes[2] = 0.1
    g.update(STEP)
    assert g.sim.trap_aim is None


def test_the_mouse_aims_once_it_has_moved(g, monkeypatch):
    g.sim.player.can_trap = True
    assert g._trap_aim_input() is None                      # not moved this run: the default
    g.handle_event(pg.event.Event(pg.MOUSEMOTION, pos=(900, 400), rel=(5, 0), buttons=(0, 0, 0)))
    monkeypatch.setattr(game, "mouse_pos", lambda pos=None: (900, 400))
    kind, dx, dy = g._trap_aim_input()
    ox, oy = g.sim.trap_origin()
    assert kind == "point" and dx == pytest.approx(900 + g.camera.x - ox) and dy == pytest.approx(400 - oy)


# ---- seeing it -----------------------------------------------------------------------------------

def test_the_hud_has_a_trap_slot_only_with_a_trap(g):
    p = g.sim.player
    p.can_trap = False
    assert not g._hud_state().slots
    p.can_trap = True
    slot, = g._hud_state().slots
    assert slot.label == "TRAP" and not slot.key and slot.ready and slot.frac == 1.0      # its name, not its key
    g.sim.trap_charge.spend()
    for _ in range(30):
        g.sim.trap_charge.tick()
    slot, = g._hud_state().slots
    assert not slot.ready and slot.frac == pytest.approx(30 / tuning.TRAP_COOLDOWN_STARTER)


def test_on_a_pad_the_slot_still_names_the_trap(g):
    g.input.joysticks[1] = FakePad("PS5 Controller")
    g.input.last_device = 'pad'
    g.sim.player.can_trap = True
    slot, = g._hud_state().slots
    assert slot.label == "TRAP" and not slot.key


def _fits(layout):
    bad = [(name, words, ink, plate) for name, words, ink, plate in layout.texts if not plate.contains(ink)]
    assert not bad, bad


@pytest.mark.parametrize("case", ["ready", "recharging", "longest_key", "pad", "jammed"])
def test_the_trap_slot_and_jam_chip_fit_their_plates(g, case):
    p = g.sim.player
    p.can_trap = True
    if case == "recharging":
        g.sim.trap_charge.left = tuning.TRAP_COOLDOWN // 3
    elif case == "longest_key":
        g.input.bindings["shoot"] = max((getattr(pg, k) for k in dir(pg) if k.startswith("K_")),
                                        key=lambda key: len(game.key_label(key)))
    elif case == "pad":
        g.input.joysticks[1] = FakePad("Nintendo Switch Pro Controller")
        g.input.last_device = 'pad'
    elif case == "jammed":
        g.sim.enemy.jam(tuning.TRAP_JAM_FRAMES)
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    layout = g._hud_layout
    _fits(layout)
    assert layout.rects["left"].contains(layout.rects["slot_0"])
    if case == "jammed":
        assert "chip_jam" in layout.rects
        assert any("JAMMED" in w for w, _ in g._hud_alerts())


def test_the_armed_trap_blinks_within_the_flash_limit():
    t = tp.Trap.armed_at(0.0, 0.0)
    lit = []
    for _ in range(game.FPS * 4):
        lit.append(t.lit())
        t.age += 1
    rises = sum(1 for a, b in zip(lit, lit[1:]) if b and not a)
    assert 0 < rises <= tuning.HUD_MAX_FLASH_HZ * 4


def test_the_jam_static_changes_no_faster_than_the_flash_limit():
    seeds = [tp.static_seed(f) for f in range(game.FPS)]
    changes = sum(1 for a, b in zip(seeds, seeds[1:]) if a != b)
    assert changes <= tuning.HUD_MAX_FLASH_HZ * 4           # a tear moving, not a strobe


def test_the_trap_tip_shows_with_a_trap_until_the_first_throw(g):
    p = g.sim.player
    p.can_trap = False
    g.tips_done.update(t for t in g.TIP_ORDER if t != "trap")
    g.sim.enemy.world_x = p.world_x - 900
    g._update_tips(g._tip_snapshot(), game.ActionKeys(()))
    assert g._tip is None
    p.can_trap = True
    g._update_tips(g._tip_snapshot(), game.ActionKeys(()))
    assert g._tip == "trap"
    action, words = g._tip_shown()
    assert action is None and g.action_label("holdback") in words and g.action_label("shoot") in words
    g.draw()
    g.input.bindings["holdback"], g.input.bindings["shoot"] = pg.K_a, pg.K_g
    assert "HOLD A," in g._tip_shown()[1] and " G " in g._tip_shown()[1]
    g.input.game_keys = lambda pressed: Keys({pg.K_LEFT})
    g.update(STEP)
    g.input.game_keys = lambda pressed: Keys({pg.K_LEFT, pg.K_f})
    g.update(STEP)
    assert "trap" in g.tips_done and g._tip is None


def test_the_trap_tip_on_a_pad_names_lb_and_the_trigger(g):
    g.input.joysticks[1] = FakePad()
    g.input.last_device = 'pad'
    g.sim.player.can_trap = True
    g._tip = "trap"
    words = g._tip_shown()[1]
    assert "LB" in words and "RT" in words


def test_the_hint_bar_shows_the_trap_while_aiming(g):
    g.stats["runs"] = 40                                     # AUTO would hide it by now
    p = g.sim.player
    p.can_trap = True
    assert "TRAP" in [group[-1] for group in g._controls_hint_groups()]
    assert g._hint_bar_alpha() == 0
    g.sim.trap_aiming = True
    assert g._hint_bar_alpha() == 1.0
    groups = g._controls_hint_groups()
    assert [group[-1] for group in groups] == ["AIM", "THROW", "TO CANCEL"]
    assert ("key", g.action_label("shoot")) in groups[1]
    g.settings["controls_hint"] = "off"
    assert g._hint_bar_alpha() == 0


def test_the_guide_names_the_trap_from_the_constants(g):
    sections = {title: " ".join(lines) for title, _, lines in g._get_guide_sections()}
    controls = sections["CONTROLS"]
    assert "TRAP" in controls and " m)" not in controls          # nothing is earned at a distance
    assert (f"recharging in {tuning.seconds_text(tuning.TRAP_COOLDOWN_STARTER)}"
            f" ({tuning.seconds_text(tuning.TRAP_COOLDOWN)} from Lv 2)") in controls
    assert f"+{tuning.TRAP_PAYOUT_COINS} coins" in controls
    phantom = next(text for title, text in sections.items() if title.startswith("ENEMY AI"))
    assert "JAMMED" in phantom and f"{tuning.TRAP_JAM_S:g} s" in phantom


def test_the_scene_draws_aiming_flying_armed_and_jammed(g, monkeypatch):
    """Every trap state drawn over a run, on the keyboard and on a pad: no exceptions."""
    p = g.sim.player
    p.can_trap = True
    g._mouse_aim = True
    monkeypatch.setattr(game, "mouse_pos", lambda pos=None: (700, 500))
    g.sim.trap_aiming = True
    g.sim.trap_aim = g._trap_aim_input()
    g.draw()
    g.sim.trap = tp.Trap(p.world_x, p.y - 40, 6.0, -8.0)
    g.draw()
    g.sim.trap = tp.Trap.armed_at(p.world_x + 200, float(game.GROUND_Y))
    g.draw()
    g.sim.enemy.jam(tuning.TRAP_JAM_FRAMES)
    g._jam_word = ("phantom", g.game_time)
    g.draw()
    g.input.joysticks[1] = FakePad()
    g.input.last_device = 'pad'
    g.draw()


def test_no_scripted_player_throws_a_trap_by_accident():
    """The play styles hold back and press dash and shoot; with a trap in hand that would throw
    it.  None of them throws traps, so each lets go of Holdback for the press instead
    (phantom/players/archetypes.py), and the sims measure the players they always did."""
    from phantom.players.archetypes import FAMILIES, make_player
    for family in sorted(FAMILIES):
        set_seed(5)
        s = make_sim(ALL)
        s.reset()
        player = make_player(family, 1)
        pressed = 0
        for frame in range(60 * 60):
            keys = player(s, frame)
            pressed += bool(keys[pg.K_LSHIFT] or keys[pg.K_f])
            s.step(STEP, keys)
            s.player.health = s.player.max_health
        assert pressed and s.traps_thrown == 0, family
