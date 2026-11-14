"""The super: the Reversal.  For a few seconds the chase turns round -- the Phantom is thrown out
ahead of the runner and flees, and the runner hunts it.

Aman, 12 November: the sticky bomb "seems an amateur poorly thought up concept".  It was a bigger
stun on a three-press key, in a game that already stuns the Phantom four other ways.  This is
the one thing no other move does (Pac-Man's power pellet is the reference: prey for most of the
round, predator for a few seconds of it):
- it charges as before: every point the combo is fed is a point, SUPER_CHARGE fill it;
- its key (Q; RB on a pad), full, starts it at once: the Phantom is put REVERSAL_AHEAD_PX ahead
  and flees on its feet about as fast as the hunter runs, so running alone barely gains on it and
  a dash or a charge gains all it is worth; nothing hurts the hunter while it lasts;
- touching it is a STRIKE: coins, style, and it is knocked further ahead; the REVERSAL_STRIKES-th
  banishes it far behind, stunned, and gives a pip back; out of time, it slips back behind.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame
Q = Keys({pg.K_q})
NONE = Keys()
Seat = game.Seat


def _bare(s):
    s.calendar = False
    w = s.world                                         # one bare street
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    return s


@pytest.fixture
def sim():
    set_seed(9)
    s = _bare(make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset())
    s.enemy.world_x = s.player.world_x - 300
    return s


def _fill(sim):
    sim._feed_combo(game.SUPER_CHARGE, sim._events())
    assert sim.super_charge == game.SUPER_CHARGE


def _reverse(sim):
    _fill(sim)
    return sim.step(1 / 60, Q)


def _onto(sim):
    """Put the fleeing Phantom on the runner, as catching it up does."""
    e, p = sim.enemy, sim.player
    e.flee_lead, e.flee_push, e.struck = 0.0, 0.0, 0
    return sim.step(1 / 60, NONE)


def test_every_player_has_it_from_the_first_run_and_it_starts_empty(sim):
    assert sim.player.can_super and sim.super_charge == 0
    sim.step(1 / 60, Q)
    assert sim.hunt == 0 and sim.enemy.fleeing == 0     # nothing to spend


def test_it_charges_from_what_feeds_the_combo_and_a_hit_takes_nothing(sim):
    sim._feed_combo(7, sim._events())
    assert sim.super_charge == 7
    sim.player.take_hit(1, 'phantom')
    assert sim.super_charge == 7
    sim._feed_combo(10_000, sim._events())
    assert sim.super_charge == game.SUPER_CHARGE


def test_full_its_key_turns_the_chase_round(sim):
    events = _reverse(sim)
    e, p = sim.enemy, sim.player
    assert events['super'] == 'reversal'
    assert sim.super_charge == 0 and sim.hunt > 0 and e.fleeing > 0
    assert e.world_x > p.world_x                        # it is ahead of the runner now
    assert abs((e.world_x - p.world_x) - game.REVERSAL_AHEAD_PX) < 30
    assert e.stunned == 0 and e.telegraph is None and e.current_ability is None


def test_time_runs_at_its_own_pace_through_it(sim):
    _reverse(sim)
    assert sim.time_scale == 1.0


# ---- catching it takes doing something ----------------------------------------------------------
# Aman, 14 November: "in reversal phantom is easily caught for all three times, dont even have to do
# anything".  It fled at a share of whatever pace the hunter made, so running alone ate 45% of its
# own pace off the lead and a dash only 45% of its burst: kit bots that never chased it struck it
# 2.1 times a hunt, all three in a third of them, and dashing at it only made that 2.6.

def _lead(sim):
    return sim.enemy.world_x - sim.player.world_x


def test_running_flat_out_gains_only_a_little_on_it(sim):
    _reverse(sim)
    lead = _lead(sim)
    for _ in range(30):
        sim.step(1 / 60, NONE)
    gained = lead - _lead(sim)
    assert 0.8 * game.REVERSAL_GAIN_PX * 30 <= gained <= game.REVERSAL_GAIN_PX * 30 + 1, gained


def test_a_dash_gains_its_whole_burst_on_it(sim):
    _reverse(sim)
    p = sim.player
    for _ in range(30):
        sim.step(1 / 60, NONE)
    lead = _lead(sim)
    p.dash_cooldown = 0
    sim.step(1 / 60, Keys({pg.K_LSHIFT}))
    for _ in range(29):
        sim.step(1 / 60, NONE)
    burst = (game.DASH_SPEED_MULT - game.FULL_SPEED_MULT) * p.scroll_speed * game.DASH_DURATION
    assert lead - _lead(sim) >= 0.9 * burst + game.REVERSAL_GAIN_PX * 30, (lead - _lead(sim), burst)


def test_a_speed_boost_gains_no_more_on_it_than_running(sim):
    """It is a power-up's, picked up on the way, not a move made at the Phantom."""
    _reverse(sim)
    sim.player.speed_boost_timer = game.SPEED_BOOST_FRAMES
    for _ in range(30):
        sim.step(1 / 60, NONE)
    lead = _lead(sim)
    for _ in range(30):
        sim.step(1 / 60, NONE)
    assert lead - _lead(sim) <= game.REVERSAL_GAIN_PX * 30 + 1


def test_running_alone_strikes_it_once_and_no_more(sim):
    _reverse(sim)
    said = []
    for _ in range(game.REVERSAL_FRAMES + 2):
        said.append(sim.step(1 / 60, NONE)['super'])
    assert sim.strikes == 1 and 'escaped' in said


def test_dashing_and_charging_at_it_banishes_it_inside_the_hunt(sim):
    """A dash whenever it is ready and the Phantom has settled from its knock, Breakthrough when it
    is near: three strikes, inside REVERSAL_S."""
    _reverse(sim)
    e, p = sim.enemy, sim.player
    for k in range(game.REVERSAL_FRAMES):
        held = set()
        settled = e.flee_push < 20 and k % 2 == 0
        if settled and p.dash_cooldown <= 0 and p.dash_timer <= 0:
            held.add(pg.K_LSHIFT)
        elif settled and p.breakthrough_cooldown <= 0 and _lead(sim) < 100:
            held.add(pg.K_b)
        if sim.step(1 / 60, Keys(held))['super'] == 'banished':
            break
    assert sim.banishes == 1, sim.strikes


def test_the_hunt_starts_with_the_dash_and_breakthrough_ready_and_rested(sim):
    p = sim.player
    p.dash_cooldown, p.dash_fatigue, p.breakthrough_cooldown = 150, game.DASH_FATIGUE_MAX, 400
    _reverse(sim)
    assert p.dash_cooldown == 0 and p.dash_fatigue == 0 and p.breakthrough_cooldown == 0
    sim.step(1 / 60, Keys({pg.K_LSHIFT}))
    assert p.dash_timer > 0 and p.dash_fatigue == 0             # not a tired dash: no winding


def test_a_strike_readies_the_dash_again(sim):
    _reverse(sim)
    p = sim.player
    p.dash_cooldown, p.dash_fatigue = 150, 1
    assert _onto(sim)['strike'] == 1
    assert p.dash_cooldown == 0 and p.dash_fatigue == 0


def test_caught_while_its_knock_still_carries_it_is_a_strike(sim):
    """A dash readied by a strike catches it as it sprints off: barred, the runner went through it."""
    _reverse(sim)
    e = sim.enemy
    _onto(sim)
    while e.struck:
        sim.step(1 / 60, NONE)
    assert e.flee_push > 0                                       # still being carried
    e.flee_lead = 0.0                                            # ...and run down
    assert sim.step(1 / 60, NONE)['strike'] == 2


# ---- how it flees: on its feet, as it chases ---------------------------------------------------
# Aman, 14 November: "the phantom behavior in reversal still not solved, random floating movement
# seems very out of character / abrupt / random".  It floated at the runner's height whatever was
# under it -- through bulkheads and steps, drawn inside them -- and a slip threw it 550 px across the
# screen in six frames.  It runs the street now, hops what is in its way, and a push is a sprint.

def _settled(sim):
    _reverse(sim)
    for _ in range(game.REVERSAL_FLIGHT_FRAMES + 2):        # thrown out, and landed
        sim.step(1 / 60, NONE)


def _body(e):
    return pg.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)


class _Hunter:
    """A runner at a steady pace that nothing blocks: the wall in a test stops a real one, and the
    Phantom's place is kept from its hunter's."""

    def __init__(self, x, pace):
        self.world_x, self.y, self.on_ground = x, game.GROUND_Y, True
        self.scroll_speed = pace / game.FULL_SPEED_MULT          # running flat out


def _fled(sim, frames, pace=4.0):
    """The settled Phantom's flight, frame by frame, from a hunter at *pace*."""
    e = sim.enemy
    h = _Hunter(e._hunter_x, pace)
    for _ in range(frames):
        h.world_x += pace
        e.flee(h, sim.world.platforms, sim.world.obstacles)
        yield e


def test_it_flees_on_its_feet_along_the_street(sim):
    _settled(sim)
    e = sim.enemy
    for _ in range(90):
        sim.step(1 / 60, NONE)
        assert e.fleeing > 0 and abs(e.y - game.GROUND_Y) <= 1 and e.on_ground, e.y


def test_it_hops_a_wall_in_its_way_and_is_never_inside_it(sim):
    _settled(sim)
    e = sim.enemy
    wall = game.Obstacle(e.world_x + 160, game.GROUND_Y, 'barrier', width=40, height=70)
    sim.world.obstacles.append(wall)
    tops, inside = [], []
    for e in _fled(sim, 300):
        tops.append(e.y)
        overlap = _body(e).clip(wall.get_rect())
        if overlap.w > 2 and overlap.h > 2:
            inside.append((round(e.world_x), round(e.y)))
        if e.world_x - e.width > wall.get_rect().right:
            break
    assert e.world_x - e.width > wall.get_rect().right, "it never got past the wall"
    assert min(tops) <= wall.get_rect().top + 1              # it went over the top
    assert not inside, inside[:5]


def test_it_climbs_steps_and_comes_down_off_them(sim):
    _settled(sim)
    e = sim.enemy
    x = e.world_x + 120
    steps = [game.Obstacle(x + 40 * i, game.GROUND_Y, 'barrier', width=40, height=50 * (i + 1)) for i in range(3)]
    sim.world.obstacles.extend(steps)
    ys = []
    for e in _fled(sim, 200):
        ys.append(e.y)
        for s in steps:
            o = _body(e).clip(s.get_rect())
            assert not (o.w > 2 and o.h > 2), (round(e.world_x), round(e.y))
    assert min(ys) <= game.GROUND_Y - 150 + 1                # up the top step...
    assert abs(ys[-1] - game.GROUND_Y) <= 1                  # ...and down again past them


def test_a_rooftop_far_overhead_does_not_lift_it(sim):
    _settled(sim)
    e = sim.enemy
    sim.world.platforms.append(game.Platform(e.world_x - 200, game.GROUND_Y - 320, 2000, 30))
    for _ in range(60):
        sim.step(1 / 60, NONE)
        assert abs(e.y - game.GROUND_Y) <= 1


def test_a_shove_ahead_is_a_sprint_never_a_leap(sim):
    """A strike's knock and a slip were paid out as a share of what was left: 130 px in a frame."""
    _settled(sim)
    e, p = sim.enemy, sim.player
    _onto(sim)
    lead = []
    for _ in range(90):
        sim.step(1 / 60, NONE)
        lead.append(e.world_x - p.world_x)
    assert sim.strikes >= 1
    gains = [b - a for a, b in zip(lead, lead[1:])]
    assert max(gains) <= game.REVERSAL_SPRINT_PX + 1, max(gains)


def test_nothing_hurts_the_hunter_and_the_phantom_catches_no_one(sim):
    _reverse(sim)
    p, e = sim.player, sim.enemy
    health = p.health
    for _ in range(40):
        _onto(sim)
    assert p.health == health
    assert p.invincible > 0


def test_touching_it_is_a_strike_that_pays_and_knocks_it_further_ahead(sim):
    _reverse(sim)
    p, e = sim.player, sim.enemy
    coins, combo = p.coins, p.combo
    events = _onto(sim)
    assert events['strike'] == 1 and sim.strikes == 1
    assert p.coins == coins + game.REVERSAL_STRIKE_COINS[0]
    assert p.combo == combo + game.COMBO_STYLE_STRIKE
    assert sim.super_charge == 0                        # its own style is not charge
    ahead = []
    for _ in range(60):                                 # knocked on at a sprint (REVERSAL_SPRINT_PX)
        events = sim.step(1 / 60, NONE)
        assert events['strike'] is None                 # one touch is one strike
        ahead.append(e.world_x - p.world_x)
    assert max(ahead) > game.REVERSAL_KNOCK_PX * 0.6


def test_the_last_strike_banishes_it_behind_and_hands_the_kit_back_ready(sim):
    """It gave a pip back, and runs fed on themselves: a kit bot's median run went from 180 s to
    346 s, each banishing paying for the hits before the next.  It hands back what the runner
    spent getting there instead -- the trap, the dash, Breakthrough -- and no pip."""
    _reverse(sim)
    p, e = sim.player, sim.enemy
    p.health = p.max_health - 2
    p.breakthrough_cooldown = 500
    sim.trap_charge.spend()
    assert not sim.trap_charge.ready
    for k in range(game.REVERSAL_STRIKES):
        events = _onto(sim)
        assert events['strike'] == k + 1
    assert events['super'] == 'banished'
    assert sim.hunt == 0 and e.fleeing == 0
    assert p.health == p.max_health - 2
    assert sim.trap_charge.ready and p.dash_cooldown == 0 and p.breakthrough_cooldown == 0
    assert p.world_x - e.world_x >= game.REVERSAL_BANISH_PX - 30
    assert e.stunned > 0 and sim.banishes == 1


def test_the_meter_takes_a_combo_past_its_second_tier_to_fill():
    """At 60 points a kit bot turned the chase round every 33 s and the Phantom was hunted or
    thrown back for a third of the run.  It is a super: it comes about as often as a combo
    reaches x3, not as often as it reaches x2."""
    assert game.COMBO_TIERS[1] <= game.SUPER_CHARGE <= game.COMBO_TIERS[2]


def test_out_of_time_it_slips_back_behind_and_the_chase_is_on_again(sim):
    events = _reverse(sim)
    p, e = sim.player, sim.enemy
    said = []
    for _ in range(game.REVERSAL_FRAMES + 2):
        e.flee_lead = max(e.flee_lead, 200.0)           # never caught up with
        said.append(sim.step(1 / 60, NONE)['super'])
    assert 'escaped' in said
    assert sim.hunt == 0 and e.fleeing == 0
    assert 0 < p.world_x - e.world_x <= game.REVERSAL_ESCAPE_PX + 60
    for _ in range(30):
        sim.step(1 / 60, NONE)
    assert p.invincible == 0                            # ...and the hunter can be hurt again


def test_run_past_it_and_it_slips_ahead_again_without_a_strike(sim):
    _reverse(sim)
    p, e = sim.player, sim.enemy
    e.flee_lead = -game.REVERSAL_SLIP_PX - 40.0                # run well past it, out of reach behind
    events = sim.step(1 / 60, NONE)
    assert events['strike'] is None
    for _ in range(60):                                         # slipping by the runner is no strike
        assert sim.step(1 / 60, NONE)['strike'] is None
    assert e.world_x > p.world_x and sim.strikes == 0


def test_it_does_not_charge_while_the_hunt_is_on(sim):
    _reverse(sim)
    sim._feed_combo(30, sim._events())
    assert sim.super_charge == 0


def test_a_shot_or_a_trap_does_nothing_to_one_in_flight(sim):
    _reverse(sim)
    e = sim.enemy
    sim.trap = game.traps.Trap.armed_at(e.world_x, e.y)
    sim.player.fireballs.append(game.Fireball(e.world_x, e.y - 30, 1))
    sim.step(1 / 60, NONE)
    assert e.stunned == 0 and e.jammed == 0 and e.fleeing > 0


def test_the_echo_of_a_split_bursts_when_the_chase_turns(sim):
    sim._split()
    assert sim.echo is not None
    _reverse(sim)
    assert sim.echo is None


def test_a_set_piece_being_warned_is_called_off_and_none_starts_during_it(sim):
    sim.setpiece = ['ambush', 30]
    events = _reverse(sim)
    assert sim.setpiece is None
    for _ in range(60):
        sim.step(1 / 60, NONE)
        assert sim.setpiece is None


def test_with_no_phantom_about_the_key_keeps_its_charge(sim):
    sim.enemy.active = False
    _reverse(sim)
    assert sim.super_charge == game.SUPER_CHARGE and sim.hunt == 0


def test_the_run_is_the_same_run_every_time_through_it():
    def play():
        set_seed(3)
        s = make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset(seed=77)
        trail = []
        for frame in range(900):
            if frame == 200:
                s._feed_combo(game.SUPER_CHARGE, s._events())
            keys = Keys({pg.K_q} if frame == 201 else {pg.K_SPACE} if frame % 45 == 0 else set())
            s.step(1 / 60, keys)
            trail.append((round(s.player.world_x, 3), round(s.enemy.world_x, 3), round(s.enemy.y, 3), s.strikes))
        return trail
    assert play() == play()


def test_a_snapshot_taken_mid_hunt_plays_on_the_same():
    set_seed(4)
    sim = make_sim({**game.STARTER_LOADOUT, **game.SUPER_LOADOUT}).reset(seed=5)
    _reverse(sim)
    for _ in range(40):
        sim.step(1 / 60, NONE)
    snap = sim.snapshot()
    first = [(round(sim.enemy.world_x, 3), round(sim.enemy.y, 3), sim.step(1 / 60, NONE)['strike']) for _ in range(200)]
    sim.restore(snap)
    again = [(round(sim.enemy.world_x, 3), round(sim.enemy.y, 3), sim.step(1 / 60, NONE)['strike']) for _ in range(200)]
    assert first == again


# ---- how its flight looks (Aman, 13 November: "during reversal phantom movement is very messy") -------
# The sim moves it at a stroke three times -- thrown out ahead, banished, slipped back -- and each
# was drawn as a teleport across the screen (557 px in one frame for a banishing).  It is drawn
# flying there instead: the sim's numbers are as they were, only the picture travels.

DRAWN_STEP_PX = 60          # the most it is drawn moving in a frame, past what the camera moves


def _drawn(e):
    return e.drawn_at()


def test_thrown_out_ahead_it_is_drawn_flying_there_over_the_runner(sim):
    e, p = sim.enemy, sim.player
    before = _drawn(e)
    _reverse(sim)
    assert abs((e.world_x - p.world_x) - game.REVERSAL_AHEAD_PX) < 30      # where the sim put it
    x, y = _drawn(e)
    assert abs(x - before[0]) < DRAWN_STEP_PX + 20                         # ...not where it is drawn yet
    trail = [_drawn(e)]
    for _ in range(40):
        sim.step(1 / 60, NONE)
        trail.append(_drawn(e))
    assert all(abs(b[0] - a[0]) < DRAWN_STEP_PX + 12 for a, b in zip(trail, trail[1:]))
    assert min(y for _, y in trail) < p.y - p.height - 20                  # over the runner's head
    assert trail[-1] == (e.world_x, e.y)                                   # and it has arrived


def test_banished_it_is_drawn_flung_back_not_teleported(sim):
    _reverse(sim)
    e, p = sim.enemy, sim.player
    for _ in range(game.REVERSAL_STRIKES - 1):
        _onto(sim)
    e.flee_lead, e.flee_push, e.struck, e.glide = 0.0, 0.0, 0, None
    e.flee_bob = 0
    struck_at = e.world_x + (p.world_x - e.world_x)     # it is on the runner when the last strike lands
    events = sim.step(1 / 60, NONE)
    assert events['super'] == 'banished' and p.world_x - e.world_x >= game.REVERSAL_BANISH_PX - 30
    assert abs(_drawn(e)[0] - struck_at) < DRAWN_STEP_PX + 20
    trail = [_drawn(e)]
    for _ in range(40):
        sim.step(1 / 60, NONE)
        trail.append(_drawn(e))
    assert all(abs(b[0] - a[0]) < DRAWN_STEP_PX + 12 for a, b in zip(trail, trail[1:]))
    assert trail[-1] == (e.world_x, e.y)


def test_out_of_time_it_is_drawn_slipping_back(sim):
    _reverse(sim)
    e = sim.enemy
    trail = []
    for _ in range(game.REVERSAL_FRAMES + 40):
        e.flee_lead = max(e.flee_lead, 200.0)
        sim.step(1 / 60, NONE)
        trail.append(_drawn(e))
    assert all(abs(b[0] - a[0]) < DRAWN_STEP_PX + 12 for a, b in zip(trail[30:], trail[31:]))


def test_in_flight_it_does_not_shake_from_side_to_side(sim, monkeypatch):
    _reverse(sim)
    e = sim.enemy
    for _ in range(40):
        sim.step(1 / 60, NONE)
    feet = []
    monkeypatch.setattr(e, '_blit_sprite', lambda surface, at, *a, **k: feet.append(at))
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    cam = e.world_x - 400
    for frames in (e.fleeing, e.fleeing - 1, e.fleeing - 2, e.fleeing - 3):
        e.fleeing = frames
        e._draw_body(surface, cam, 1.0)
    assert len(set(x for x, _ in feet)) == 1, feet


# ---- in a room: a person's Phantom ---------------------------------------------------------------

def _room():
    set_seed(5)
    s = make_sim()
    s.reset(seed=21, seats=[Seat(Seat.RUNNER, game.maxed_loadout()), Seat(Seat.PHANTOM)])
    _bare(s)
    s.enemy.world_x = s.seats[0].player.world_x - 250
    s.enemy.y = float(game.GROUND_Y)
    return s


def _room_reverse(s):
    s.seat = s.seats[0]
    s._feed_combo(game.SUPER_CHARGE, s._events())
    return s.step(1 / 60, [Q, NONE])


def test_a_person_s_phantom_is_thrown_ahead_and_still_flies_itself():
    s = _room()
    _room_reverse(s)
    e, p = s.enemy, s.seats[0].player
    assert e.fleeing > 0 and e.world_x > p.world_x
    x = e.world_x
    for _ in range(30):
        s.step(1 / 60, [NONE, Keys({pg.K_LEFT})])       # its player turns it back
    assert e.facing == -1                               # its own keys still fly it


def test_a_person_s_phantom_cannot_catch_while_it_is_hunted_and_a_strike_costs_it_dread():
    s = _room()
    _room_reverse(s)
    e, p = s.enemy, s.seats[0].player
    health, dread = p.health, e.dread
    e.world_x, e.y = p.world_x, p.y
    events = s.step(1 / 60, [NONE, NONE])
    assert p.health == health
    assert events[0]['strike'] == 1
    assert e.dread <= dread - game.VERSUS_REVERSAL_DREAD + 1


def test_a_person_s_phantom_left_alone_is_free_again_when_the_time_is_up():
    s = _room()
    _room_reverse(s)
    e, p = s.enemy, s.seats[0].player
    for _ in range(game.REVERSAL_FRAMES + 1):
        e.world_x = p.world_x + 600                     # kept clear of the hunter
        s.step(1 / 60, [NONE, NONE])
    assert e.fleeing == 0 and s.seats[0].hunt == 0
    assert e.world_x > p.world_x                        # where its player took it: not put behind
    assert e.attack_cooldown > 0                        # ...and a moment before it can catch


# ---- how it moves on the screen (Aman, 15 November: "phantom movement still not fixed in reversal":
# it slid back at the hunter while facing away, its trail saying it fled; and it rode a 120 px wave) -

def _screen_x(sim):
    return sim.enemy.drawn_at()[0] - sim.camera.x


def test_while_it_flees_it_holds_its_place_on_the_screen_and_the_hunter_runs_up_on_it(sim):
    _reverse(sim)
    for _ in range(game.REVERSAL_FLIGHT_FRAMES + 20):      # thrown out, and the camera settled on it
        sim.step(1 / 60, NONE)
    e, p = sim.enemy, sim.player
    ex, px = [], []
    for _ in range(25):
        sim.step(1 / 60, NONE)
        ex.append(_screen_x(sim))
        px.append(p.world_x - sim.camera.x)
    assert sim.strikes == 0 and e.fleeing > 0
    assert max(ex) - min(ex) < 12, (min(ex), max(ex))       # it holds its place: no sliding back at you
    assert px[-1] - px[0] > 0.8 * game.REVERSAL_GAIN_PX * 24  # it is the hunter who closes, on the screen
    assert e.facing == 1                                     # facing the way it holds: away from them


def test_a_runner_on_the_street_reaches_it_without_jumping(sim):
    _reverse(sim)
    for _ in range(game.REVERSAL_FRAMES):
        if sim.strikes:
            break
        sim.step(1 / 60, NONE)                              # running, never a jump
    assert sim.strikes >= 1


def test_the_camera_comes_back_to_the_runner_smoothly_after_the_hunt(sim):
    p = sim.player
    for _ in range(60):
        sim.step(1 / 60, NONE)
    runner_at = p.world_x - sim.camera.x                    # where the camera keeps the runner, running
    _reverse(sim)
    cams = []
    for _ in range(game.REVERSAL_FRAMES + 120):
        sim.step(1 / 60, NONE)
        cams.append(sim.camera.x)
    steps = [b - a for a, b in zip(cams, cams[1:])]
    assert max(abs(s) for s in steps) < 40                  # never a jump
    assert abs((p.world_x - sim.camera.x) - runner_at) < 10
