"""How the Phantom moves: smoothly, the way a body does, and through nothing solid.

Traced frame by frame it was doing five things wrong.  Its speed was *set* every frame,
so the scripted controller's sprint/advance switch -- which flipped every four frames
when the gap sat near 200px -- tripled and cut its speed in a single frame, over and
over.  With the player overhead it turned round every frame and shivered 1.4px left and
right.  It climbed at one constant speed, a lift rather than a leap, and stopped dead (and then
it stopped climbing at all: it jumps, as the runner does, and nothing more).
It had no ground probe, so on a raised slab it flickered between standing and falling,
the way the runner used to.  And going up it passed straight through slabs.
"""

import math

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim, random_policy, sprinter_policy
from phantom.seeding import set_seed

A = game.ChaserEnemy.ACTIONS


class Fixed(game.ChaseController):
    """Drives the Phantom with whatever action it is told."""

    def __init__(self, name='advance'):
        self.name = name

    def act(self, obs):
        return A.index(self.name)


def _sim():
    sim = make_sim()
    sim.reset()
    sim.enemy.grace = 0.0
    return sim


def _tick(sim, frames=1, player_y=None):
    e = sim.enemy
    for _ in range(frames):
        if player_y is not None:
            sim.player.y, sim.player.vy = float(player_y), 0.0
        e.update(sim.player, sim.world.platforms, sim.particles, 0, 60.0, sim.world.obstacles,
                 pads=sim.world.pads, vents=sim.world.vents)


# ---- speed is steered, not set -----------------------------------------------------------

def _runner_at_a_wall(ahead):
    """A runner *ahead* px short of a wall, the Phantom close behind at a sprint, mid-run."""
    sim = _sim()
    sim.game_time = 30.0
    p, e = sim.player, sim.enemy
    p.y, p.on_ground = float(game.GROUND_Y), True
    wall = game.Obstacle(p.world_x + p.width // 2 + ahead + 25, game.GROUND_Y, 'barrier')
    sim.world.obstacles[:] = [wall]
    e.world_x, e.y, e.vx, e.on_ground = p.world_x - 112, float(game.GROUND_Y), 6.9, True
    return sim, wall


def test_held_by_the_wall_its_runner_stands_at_it_does_not_shiver():
    """Pressing on into the wall it crept a pixel in and was put back, every other frame."""
    sim, _ = _runner_at_a_wall(ahead=70)
    e, back = sim.enemy, 0
    for frame in range(300):
        sim.player.health, was = sim.player.max_health, e.world_x
        quiet = e.stunned <= 0 and e.knockback <= 0
        sim.step(1 / 60, Keys())
        back += frame > 60 and quiet and e.stunned <= 0 and e.knockback <= 0 and -1 < e.world_x - was < -0.3
    assert back <= 6, f"{back} small steps back in 4 s"


def test_it_catches_a_runner_who_runs_into_a_wall_instead_of_jumping_onto_it():
    """It jumped the wall the runner was about to hit, sailed over them and landed on top: the
    runner was between it and the wall, and "a barrier ahead: jump it" took no account of that."""
    sim, wall = _runner_at_a_wall(ahead=70)
    hp = sim.player.health
    for _ in range(600):
        sim.step(1 / 60, Keys())                # nothing held: it runs on into the wall
        if sim.player.health < hp:
            return
    e = sim.enemy
    pytest.fail(f"never caught: it is at ({e.world_x:.0f}, {e.y:.0f}) on a wall topped at {wall.get_rect().top}")


def test_it_comes_down_off_a_wall_onto_a_runner_pinned_beneath_it():
    """Stood on the wall straight over the runner, it treated them as 'there' -- the deadzone
    meant for a player overhead -- and stood 50 px above them, out of reach, for good."""
    sim, wall = _runner_at_a_wall(ahead=0)
    p, e = sim.player, sim.enemy
    e.world_x, e.y, e.vx = p.world_x + 1, float(wall.get_rect().top), 0.0
    for _ in range(300):
        _tick(sim)
        if e.check_contact(p, sim.sound, sim.particles, sim.camera):
            return
    pytest.fail(f"still perched at ({e.world_x:.0f}, {e.y:.0f}) over the runner at {p.world_x:.0f}")


def test_it_comes_down_off_a_roof_onto_a_runner_standing_still_just_short_of_under_it():
    """It started for the roof's end, was no longer straight over them, turned back, and so on for good."""
    sim, _ = _runner_at_a_wall(ahead=0)
    p, e = sim.player, sim.enemy
    sim.world.platforms.append(game.Platform(p.world_x - 160, 310, 250, 22))
    e.world_x, e.y, e.vx = p.world_x + 40, 310.0, 0.0
    for _ in range(300):
        _tick(sim)
        if e.y > 400:
            return
    pytest.fail(f"still up there, {e.world_x - p.world_x:.0f} px from over them")


def test_breaking_into_a_sprint_takes_a_moment():
    """advance -> sprint is 2.8 -> 8.4 px a frame; it used to happen between two frames."""
    sim = _sim()
    e = sim.enemy
    e.world_x, e.y = sim.player.world_x - 600, float(game.GROUND_Y)
    e.controller = Fixed('advance')
    _tick(sim, 30)
    cruising = e.vx
    e.controller = Fixed('sprint')
    e._decision_timer = 0                 # it decides afresh on the next frame
    seen = [cruising]
    for _ in range(40):
        _tick(sim)
        seen.append(e.vx)
    steps = [b - a for a, b in zip(seen, seen[1:])]
    assert max(steps) <= game.PHANTOM_ACCEL + 1e-6, f"jumped {max(steps):.2f} px/frame in one frame"
    assert seen[-1] == pytest.approx(e.target_vx, abs=0.6), "and it never got there"
    assert seen[-1] > cruising * 1.5, "and that was not a sprint"


def test_easing_off_a_sprint_takes_a_moment_too():
    sim = _sim()
    e = sim.enemy
    e.world_x, e.y = sim.player.world_x - 600, float(game.GROUND_Y)
    e.controller = Fixed('sprint')
    _tick(sim, 40)
    e.controller = Fixed('advance')
    e._decision_timer = 0                 # it decides afresh on the next frame
    seen = [e.vx]
    for _ in range(40):
        _tick(sim)
        seen.append(e.vx)
    drops = [a - b for a, b in zip(seen, seen[1:])]
    assert max(drops) <= game.PHANTOM_BRAKE + 1e-6, f"dropped {max(drops):.2f} px/frame in one frame"
    assert seen[-1] == pytest.approx(e.speed)


def test_the_scripted_chase_does_not_flicker_between_sprint_and_run():
    """A gap sitting on the threshold used to switch it every decision."""
    brain = game.ScriptedChaser()
    obs = lambda d: game.ChaseObs(dx=d, dy=0, dist=d, closure=0, player_speed=5.5,
                                  ground_ahead=True, barrier_ahead=False, on_ground=True,
                                  ability_ready=False, grace=0.0)
    edge = brain.catchup_distance
    picks = [A[brain.act(obs(edge + (12 if i % 2 else -12)))] for i in range(20)]
    switches = sum(a != b for a, b in zip(picks, picks[1:]))
    assert switches <= 1, f"it switched {switches} times"          # once it is going, it goes on
    # ...but a real change of gap still changes its mind, both ways
    assert A[brain.act(obs(edge + 400))] == 'sprint'
    assert A[brain.act(obs(edge - game.PHANTOM_SPRINT_HYSTERESIS - 10))] != 'sprint'


# ---- facing ------------------------------------------------------------------------------

def test_it_does_not_shiver_with_the_player_straight_overhead():
    sim = _sim()
    e = sim.enemy
    e.controller = Fixed('advance')
    e.world_x, e.y = sim.player.world_x, float(game.GROUND_Y)
    xs, flips = [], []
    for i in range(90):
        sim.player.world_x = e.world_x + (0.5 if i % 2 else -0.5)   # right over its head
        _tick(sim, player_y=game.GROUND_Y - 90)
        xs.append(e.world_x)
        flips.append(e.facing)
    moves = [b - a for a, b in zip(xs, xs[1:])]
    reversals = sum(1 for a, b in zip(moves, moves[1:]) if a * b < 0)
    assert reversals <= 1, f"it turned round {reversals} times in 1.5s"
    assert len(set(flips[10:])) == 1, "and its sprite kept flipping"


# ---- no flying: it goes up only as a jump goes up ----------------------------------------
# It used to float up after any runner more than 130px overhead -- to a ledge, to a rooftop,
# to a runner merely in the air -- and drift back down again.  It has the runner's ways up
# and no others: it jumps.  Traced over real runs it spent a fifth of its time aloft, and
# most of the times it swung past the runner it was in the air on one of those climbs.

def _no_way_up(sim):
    sim.world.pads[:] = []
    sim.world.vents[:] = []


def test_it_cannot_fly_up_to_a_runner_on_the_skyline():
    """With no pad or vent to ride it has the runner's other way up, a jump, and no more."""
    sim = _sim()
    _no_way_up(sim)
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    e.world_x, e.y, e.vy = sim.player.world_x - 150, float(game.GROUND_Y), 0.0
    reach = game.GROUND_Y - e.jump_power ** 2 / (2 * game.GRAVITY)
    lowest = []
    for _ in range(240):
        sim.player.world_x += 4
        sim.player.on_ground = True
        _tick(sim, player_y=game.SKYLINE_TOP)
        lowest.append(e.y)
    assert min(lowest) >= reach - 2, f"it got up to {min(lowest):.0f}: higher than a jump reaches"
    assert abs(sim.player.world_x - e.world_x) < 80, "and it should be on the street beneath them"


def test_a_runner_jumping_on_the_flat_does_not_make_it_jump():
    sim = _sim()
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    sim.world.obstacles[:] = []
    e.world_x, e.y, e.on_ground = sim.player.world_x - 90, float(game.GROUND_Y), True
    for frame in range(180):
        t = frame % 45                                       # a jump every 0.75 s
        sim.player.on_ground = t == 0
        sim.player.vy = -14 + 0.8 * t
        sim.player.world_x += 5
        _tick(sim, player_y=game.GROUND_Y - (14 * t - 0.4 * t * t))
        assert e.y >= game.GROUND_Y - 1, f"it hopped with the runner at frame {frame}"


def test_it_still_jumps_up_to_a_runner_standing_on_a_ledge_it_can_reach():
    sim = _sim()
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    sim.world.obstacles[:] = []
    p = sim.player
    ledge = game.Platform(p.world_x - 60, game.GROUND_Y - 80, 400, 20)
    sim.world.platforms.append(ledge)
    e.world_x, e.y, e.on_ground = ledge.x - 160, float(game.GROUND_Y), True
    for _ in range(150):
        p.on_ground = True
        _tick(sim, player_y=ledge.y)
    assert e.y == pytest.approx(ledge.y, abs=2), f"it stayed at {e.y:.0f}, the ledge is at {ledge.y}"


def test_running_under_a_runner_overhead_it_arrives_rather_than_overshooting():
    """Up on the high road the runner is out of its reach, and it sprints the street to get
    beneath them.  It eased off only in the last 48px, from up to 24px a frame that takes
    ~360px to shed: it ran past, turned, came back -- the swing back and forth under them.
    Counted over two real two-minute runs it passed under them 23 times; now it arrives."""
    from phantom.players.archetypes import make_player
    crossings = 0
    for family, seed in (("panicker", 1), ("hopper", 2)):
        set_seed(seed)
        sim = make_sim({"shoot": 2, "dash": 2, "double_jump": 1, "armor_level": 3})
        sim.reset()
        player, before = make_player(family, seed), None
        for frame in range(60 * 120):
            sim.player.health = sim.player.max_health
            sim.step(1 / 60, player(sim, frame))
            p, e = sim.player, sim.enemy
            dx = p.world_x - e.world_x
            overhead = p.y < e.y - game.PHANTOM_OVERHEAD
            if e.phase_shift_active:
                before = None                       # a Phase Shift's rift runs under them on purpose
                continue
            if before is not None and before * dx < 0 and e.stunned <= 0 and e.on_ground and overhead:
                crossings += 1
            before = dx
    assert crossings <= 12, f"it passed under the runner {crossings} times in four minutes"


def _in_a_vent(sim, e):
    body = game.pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
    return any(v.lift_for(body) > 0 for v in sim.world.vents)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_in_the_air_it_only_ever_falls_like_a_jump_does(seed):
    """The rule, over real runs: once off the ground nothing pushes it up but what pushes the
    runner up -- a pad, a vent -- and otherwise gravity is all that changes how fast it climbs
    or falls, until it lands or bumps its head.  A Phase Shift is its own: it comes up through
    the street and is thrown up its pillar, and falls from there like anything else."""
    set_seed(seed)
    sim = make_sim({"shoot": 2, "dash": 2, "double_jump": 1})
    sim.reset()
    policy = random_policy(seed)
    e = sim.enemy
    lifted = []
    for step in range(60 * 90):
        sim.player.health = sim.player.max_health
        was_air, vy, stunned = not e.on_ground, e.vy, e.stunned
        riding = _in_a_vent(sim, e) or e.phase_shift_active
        sim.step(1 / 60, policy(sim, step))
        takeoff = e.vy in (e.jump_power, e.jump_power * 0.85, game.LAUNCH_POWER)   # touched down, went again
        riding = riding or _in_a_vent(sim, e)                               # a vent's draught, as the runner's
        if (was_air and not e.on_ground and not stunned and not takeoff and not riding
                and e.vy < vy + game.GRAVITY - 0.01):
            lifted.append((step, round(vy, 2), round(e.vy, 2)))
    assert not lifted, f"pushed upward in mid-air: {lifted[:5]}"


# ---- the runner's ways up are its ways up too --------------------------------------------
# Kept on the street it was dull: going up was going somewhere it could never be.  Now it uses
# what the runner uses, by the same physics -- and only when the runner is up out of its reach,
# so a pad it does not need is a pad it runs over.

def _up_high(sim, x):
    sim.player.world_x, sim.player.on_ground = x, True
    _tick(sim, player_y=game.SKYLINE_TOP)


def test_with_the_runner_out_of_reach_above_it_takes_a_pad_it_runs_over():
    sim = _sim()
    _no_way_up(sim)
    sim.world.obstacles[:] = []
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    pad = game.LaunchPad(e.world_x + 150, game.GROUND_Y)
    sim.world.pads.append(pad)
    heights = []
    for _ in range(150):
        _up_high(sim, pad.x + 160)
        heights.append(e.y)
    assert e.launches == 1, "it ran over the pad and was not thrown"
    assert min(heights) < game.SKYLINE_FLOOR, f"it only got to {min(heights):.0f}"


def test_it_runs_over_a_pad_it_has_no_need_of():
    sim = _sim()
    _no_way_up(sim)
    sim.world.obstacles[:] = []
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    pad = game.LaunchPad(e.world_x + 150, game.GROUND_Y)
    sim.world.pads.append(pad)
    for _ in range(120):
        sim.player.world_x, sim.player.on_ground = pad.x + 300, True
        _tick(sim, player_y=game.GROUND_Y)
        assert e.y >= game.GROUND_Y - 1, "a runner on the street, and it went up anyway"
    assert e.launches == 0


def _vent_under(sim, x):
    vent = game.Updraft(x, game.SKYLINE_TOP - 140)
    sim.world.vents.append(vent)
    return vent


def test_it_rides_a_vent_up_to_a_runner_and_arrives_level_rather_than_flying_past():
    sim = _sim()
    _no_way_up(sim)
    sim.world.obstacles[:] = []
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    vent = _vent_under(sim, e.world_x + 120)
    heights = []
    for _ in range(240):
        _up_high(sim, vent.x)
        heights.append(e.y)
    assert min(heights) < game.SKYLINE_TOP + 40, f"it only rose to {min(heights):.0f}"
    assert min(heights) > game.SKYLINE_TOP - 30, f"it flew past them, to {min(heights):.0f}"


def test_it_passes_through_a_vent_it_has_no_need_of():
    sim = _sim()
    _no_way_up(sim)
    sim.world.obstacles[:] = []
    e = sim.enemy
    e.controller = game.ScriptedChaser()
    vent = _vent_under(sim, e.world_x + 120)
    for _ in range(120):
        sim.player.world_x, sim.player.on_ground = vent.x + 250, True
        _tick(sim, player_y=game.GROUND_Y)
        assert e.y >= game.GROUND_Y - 1, "a runner on the street, and it rose anyway"


# ---- what it can and cannot pass through --------------------------------------------------

def _slab_overhead(sim):
    """A slab right over the Phantom, the player on top of it."""
    e = sim.enemy
    e.controller = Fixed('advance')
    e.world_x, e.y, e.vy = sim.player.world_x, float(game.GROUND_Y), 0.0
    slab = game.Platform(int(e.world_x) - 60, game.GROUND_Y - 260, 160, 22)
    sim.world.platforms[:] = [p for p in sim.world.platforms if p.height >= 100] + [slab]
    return slab


def _inside(e, slab):
    body = game.pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
    return body.colliderect(slab.get_rect())


def test_it_cannot_climb_through_a_slab_it_comes_up_under():
    sim = _sim()
    slab = _slab_overhead(sim)
    e = sim.enemy
    through = 0
    for _ in range(240):
        sim.player.world_x = slab.x + 80
        _tick(sim, player_y=slab.y)
        through += _inside(e, slab)
    assert through == 0, f"it was inside the slab for {through} frames"


def test_a_slab_out_of_reach_it_waits_beneath_rather_than_climbing():
    """It used to work its way round to an edge and float up beside it.  Out of a jump's
    reach the runner is out of its reach: it keeps under them and waits for them to come down."""
    sim = _sim()
    _no_way_up(sim)
    slab = _slab_overhead(sim)
    e = sim.enemy
    for _ in range(300):
        sim.player.world_x = slab.x + 80
        _tick(sim, player_y=slab.y)
    assert e.y == pytest.approx(game.GROUND_Y, abs=2), f"it is at {e.y:.0f}, off the street"
    assert abs(e.world_x - (slab.x + 80)) < 60, "and beneath the runner"


# ---- standing on things --------------------------------------------------------------------

def test_it_stands_still_on_a_raised_slab_without_flickering():
    """The runner's ground probe, which it never had: no 1px vibration, no pose strobe."""
    sim = _sim()
    e = sim.enemy
    e.controller = Fixed('hold')
    slab = game.Platform(int(e.world_x) - 100, game.GROUND_Y - 120, 200, 22)
    sim.world.platforms.append(slab)
    e.y, e.vy = float(slab.y), 0.0
    sim.player.world_x = e.world_x + 30           # beside it, not overhead
    grounded, heights = [], []
    for _ in range(60):
        _tick(sim, player_y=slab.y)
        grounded.append(e.on_ground)
        heights.append(e.y)
    assert all(grounded[2:]), f"it flickered off the ground {grounded.count(False)} times"
    assert max(heights) - min(heights) < 1, "and it vibrated"


# ---- a whole run ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed", [0, 1, 2])
def test_over_a_whole_chase_it_never_lurches(seed):
    """Every frame-to-frame change in its speed is a body accelerating -- unless it was hit."""
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    pol = random_policy(seed)
    e = sim.enemy
    last_x, last_dx, lurches, reversals = None, None, 0, 0
    for step in range(2400):
        sim.player.health = max(sim.player.health, 3)          # keep the run going
        quiet = e.stunned <= 0 and e.knockback <= 0
        sim.step(1 / 60, pol(sim, step))
        if last_x is not None:
            dx = e.world_x - last_x
            if last_dx is not None and quiet and e.stunned <= 0:
                if abs(dx - last_dx) > game.PHANTOM_ACCEL + game.PHANTOM_BRAKE:
                    lurches += 1
                if dx * last_dx < 0 and abs(dx) > 0.3 and abs(last_dx) > 0.3:
                    reversals += 1
            last_dx = dx
        last_x = e.world_x
    # a wall it runs into stops it dead, as it does the runner: rare, not every second
    assert lurches <= 25, f"{lurches} lurches in 40s"
    assert reversals <= 6, f"it turned round {reversals} times in 40s"


# ---- holding a distance ------------------------------------------------------------------

def _steady_runner_gaps(speed, frames=1800):
    """The gap behind a runner going at one speed down an empty street."""
    sim = _sim()
    sim.world.platforms[:] = [game.Platform(-1000, game.GROUND_Y, 10 ** 6, 150)]
    sim.world.obstacles[:] = []
    p, e = sim.player, sim.enemy
    e.controller = game.ScriptedChaser(ability_range=0)     # just the chase, no Rage bursts
    p.y = e.y = float(game.GROUND_Y)
    e.world_x = p.world_x - 300
    gaps = []
    for _ in range(frames):
        p.world_x += speed
        p.vx = p.scroll_speed = speed
        e.update(p, sim.world.platforms, sim.particles, 2.0, 60.0, sim.world.obstacles)
        gaps.append(p.world_x - e.world_x)
    return gaps[600:]                      # once it has caught up and settled


@pytest.mark.parametrize("speed", [5.5, 6.5, 7.5])
def test_behind_a_steady_runner_it_holds_its_distance_instead_of_surging(speed):
    """Sprint flat out, drop to a run, fall back, sprint again: it swung 120px every 2s."""
    gaps = _steady_runner_gaps(speed)
    assert max(gaps) - min(gaps) < 30, f"the gap swung {min(gaps):.0f}-{max(gaps):.0f}px"
    assert 60 < sum(gaps) / len(gaps) < 260, "and it held it somewhere you can see it"


# ---- the Hunter's sprint ------------------------------------------------------------------
# The Rookie's sprint eases to the runner's pace ~120px back, so it catches only a runner who
# falters; with that body the retrained network could do no better than the Rookie's rules.
# The Hunter's closes all the way in -- except on a runner it cannot catch.

def _sprint_at(gap, hunter, untouchable=False):
    e = game.ChaserEnemy(0, game.GROUND_Y, 0, 0)
    if hunter:
        e.pace_near, e.pace_ramp = game.HUNTER_PACE_NEAR, game.HUNTER_PACE_RAMP
    e._last_dx, e._last_dy = gap, 0.0
    e._runner_untouchable = untouchable
    e.apply_action(game.ChaserEnemy.ACTIONS.index('sprint'))
    return e.target_vx / e.speed


def test_the_hunters_sprint_closes_where_the_rookies_settles():
    runner = 2.0          # a runner at about twice the Phantom's base speed
    assert _sprint_at(80, hunter=False) < runner         # the Rookie has eased below it: it settles back
    assert _sprint_at(80, hunter=True) > runner          # the Hunter is still closing
    assert _sprint_at(30, hunter=True) <= runner         # ...and settles inside the 40px catch


def test_on_a_runner_it_cannot_catch_the_hunter_keeps_the_rookies_distance():
    for gap in (30, 80, 150):
        assert _sprint_at(gap, hunter=True, untouchable=True) == pytest.approx(_sprint_at(gap, hunter=False))


def test_the_hunter_mode_phantom_gets_the_hunters_sprint():
    sim = make_sim()
    sim.controller_factory = lambda: __import__("phantom_chase.hunter", fromlist=["x"]).HunterController(
        game.ChaserEnemy.ACTIONS)
    sim.reset()
    assert (sim.enemy.pace_near, sim.enemy.pace_ramp) == (game.HUNTER_PACE_NEAR, game.HUNTER_PACE_RAMP)
    assert sim.enemy.sprint_mult == game.HUNTER_SPRINT_MULT
    sim.controller_factory = None
    sim.reset()
    assert (sim.enemy.pace_near, sim.enemy.pace_ramp) == (game.PHANTOM_PACE_NEAR, game.PHANTOM_PACE_RAMP)
