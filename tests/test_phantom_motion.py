"""How the Phantom moves: smoothly, the way a body does, and through nothing solid.

Traced frame by frame it was doing five things wrong.  Its speed was *set* every frame,
so the scripted controller's sprint/advance switch -- which flipped every four frames
when the gap sat near 200px -- tripled and cut its speed in a single frame, over and
over.  With the player overhead it turned round every frame and shivered 1.4px left and
right.  It climbed at one constant speed, a lift rather than a leap, and stopped dead.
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
        e.update(sim.player, sim.world.platforms, sim.particles, 0, 60.0, sim.world.obstacles)


# ---- speed is steered, not set -----------------------------------------------------------

def _runner_at_a_wall(ahead):
    """A runner *ahead* px short of a wall, the Phantom close behind at a sprint, mid-run."""
    sim = _sim()
    sim.game_time, sim.dda_offset = 30.0, 3.0
    p, e = sim.player, sim.enemy
    p.y, p.on_ground = float(game.GROUND_Y), True
    wall = game.Obstacle(p.world_x + p.width // 2 + ahead + 25, game.GROUND_Y, 'barrier')
    sim.world.obstacles[:] = [wall]
    e.world_x, e.y, e.vx, e.on_ground = p.world_x - 112, float(game.GROUND_Y), 6.9, True
    return sim, wall


def test_it_catches_a_runner_who_runs_into_a_wall_instead_of_jumping_onto_it():
    """It jumped the wall the runner was about to hit, sailed over them and landed on top: the
    runner was between it and the wall, and "a barrier ahead: jump it" took no account of that."""
    sim, wall = _runner_at_a_wall(ahead=70)
    hp = sim.player.health
    for _ in range(600):
        sim.step(1 / 60, Keys({game.pygame.K_RIGHT}))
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


def test_breaking_into_a_sprint_takes_a_moment():
    """advance -> sprint is 2.8 -> 8.4 px a frame; it used to happen between two frames."""
    sim = _sim()
    e = sim.enemy
    e.world_x, e.y = sim.player.world_x - 600, float(game.GROUND_Y)
    e.controller = Fixed('advance')
    _tick(sim, 30)
    cruising = e.vx
    e.controller = Fixed('sprint')
    e.begin_decision()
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
    e.begin_decision()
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


# ---- the climb ---------------------------------------------------------------------------

def _climb(sim, frames=150):
    e = sim.enemy
    e.controller = Fixed('advance')
    e.world_x, e.y, e.vy = sim.player.world_x - 2, float(game.GROUND_Y), 0.0
    # nothing to stand on overhead: this is about the shape of the climb
    sim.world.platforms[:] = [p for p in sim.world.platforms if p.height >= 100]
    ys, vys = [], []
    for _ in range(frames):
        sim.player.world_x = e.world_x + 2
        _tick(sim, player_y=game.SKYLINE_TOP)
        ys.append(e.y)
        vys.append(e.vy)
    return ys, vys


def test_the_climb_gathers_speed_and_eases_in_rather_than_drifting():
    ys, vys = _climb(_sim())
    rises = [a - b for a, b in zip(ys, ys[1:])]            # px gained each frame
    assert rises[0] < game.PHANTOM_RISE_SPEED * 0.5, "it went straight to full climb"
    assert max(rises) == pytest.approx(game.PHANTOM_RISE_SPEED, abs=0.5)
    steps = [abs(b - a) for a, b in zip(rises, rises[1:])]
    assert max(steps) <= game.PHANTOM_RISE_ACCEL + 0.05, "its climb rate jumped"


def test_the_climb_slows_as_it_arrives_and_does_not_overshoot():
    ys, _ = _climb(_sim())
    target = game.SKYLINE_TOP
    assert min(ys) >= target - 12, f"it overshot to {min(ys):.0f}, past {target}"
    near = [i for i, y in enumerate(ys) if y < target + 50]
    assert near, "it never got up there"
    i = near[0]
    assert ys[i - 1] - ys[i] < game.PHANTOM_RISE_SPEED * 0.75, "it was still at full climb 50px out"


def test_the_phantom_still_reaches_the_skyline_in_time():
    ys, _ = _climb(_sim(), 90)
    assert min(ys) < game.SKYLINE_FLOOR, f"in 1.5s it only got to {min(ys):.0f}"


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


def test_it_goes_round_a_slab_to_get_onto_it():
    """Blocked from below, it works its way to an edge and comes up beside it."""
    sim = _sim()
    slab = _slab_overhead(sim)
    e = sim.enemy
    for _ in range(300):
        sim.player.world_x = slab.x + 80
        _tick(sim, player_y=slab.y)
    assert e.y == pytest.approx(slab.y, abs=2), f"it is at {e.y:.0f}, the roof is at {slab.y}"
    assert slab.x <= e.world_x <= slab.x + slab.width


def test_phase_shift_still_goes_straight_through():
    sim = _sim()
    slab = _slab_overhead(sim)
    e = sim.enemy
    e.phase_shift_active = True
    e.current_ability, e.ability_timer = 'phase_shift', 10_000
    through = 0
    for _ in range(120):
        sim.player.world_x = slab.x + 80
        _tick(sim, player_y=slab.y - 200)
        through += _inside(e, slab)
    assert through > 0, "phasing is the one time it passes through"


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
