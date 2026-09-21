"""The courier: one wheel that never skates, a rider that never takes a step."""

import pytest

from phantom.headless import game
from phantom_chase import sprites as S

pg = game.pygame
COLOURS = (game.NEON_CYAN, (18, 18, 30), game.NEON_PINK)


def test_frames_are_built_once():
    assert S.runner_frame(*COLOURS, "run", 3) is S.runner_frame(*COLOURS, "run", 3)


def test_every_frame_of_the_cycle_differs():
    frames = {pg.image.tobytes(S.runner_frame(*COLOURS, "run", f), "RGBA") for f in range(S.RUNNER_FRAMES)}
    assert len(frames) == S.RUNNER_FRAMES


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_every_pose_fits_the_hitbox(pose):
    """What you see is what gets hit: the figure stays within its 30 x 50 box, near enough."""
    for f in range(S.RUNNER_FRAMES):
        box = S.runner_frame(*COLOURS, pose, f).get_bounding_rect(min_alpha=100)
        hit = pg.Rect(S.RUNNER_AX - 15, S.RUNNER_AY - 50, 30, 50)
        assert box.top >= hit.top - 3 and box.bottom <= hit.bottom + 3, (pose, f, box)
        assert box.width <= hit.width + 26, (pose, f, box)      # the bars may reach out a little


@pytest.mark.parametrize("args, pose", [((True, 0, False, False), "run"), ((False, -8, False, False), "jump"),
                                        ((False, 4, False, False), "fall"), ((True, 0, True, False), "dash"),
                                        ((True, 0, False, True), "land")])
def test_the_pose_follows_what_the_runner_is_doing(args, pose):
    assert S.runner_pose(*args) == pose


def test_the_tyre_never_skates_on_the_road():
    """One frame of spin carries the wheel exactly as far as one frame of travel.

    The old run cycle earned this by sliding a planted foot back at ground speed; the
    wheel earns it by having the cycle BE its circumference.  Get this wrong and the
    tyre visibly spins faster or slower than the street goes by.
    """
    turn = S.runner_joints("run", 1).spin - S.runner_joints("run", 0).spin
    assert turn * S._WHEEL_R == pytest.approx(S.RUNNER_STRIDE_PX, abs=1e-9)
    assert S.runner_joints("run", S.RUNNER_FRAMES).spin == pytest.approx(S.runner_joints("run", 0).spin)


def test_the_rider_never_puts_a_foot_down():
    """Both feet stay on the pegs, in every pose and every frame: there is no step to sell."""
    for pose in S.RUNNER_POSES:
        for f in range(S.RUNNER_FRAMES):
            rig = S.runner_joints(pose, f)
            for peg in (rig.peg_near, rig.peg_far):
                assert peg[1] < -S._WHEEL_R * 0.3, (pose, f, peg)


def test_the_wheel_runs_between_the_legs():
    """The far leg reaches behind the wheel and the near one in front, so it is straddled.

    Both pegs also sit inside the tyre rather than beside it -- a peg outside the rim
    would read as the rider standing next to a wheel instead of riding it.
    """
    for pose in S.RUNNER_POSES:
        for f in range(S.RUNNER_FRAMES):
            rig = S.runner_joints(pose, f)
            assert rig.peg_far[0] < rig.peg_near[0], (pose, f)
            for peg in (rig.peg_near, rig.peg_far):
                reach = ((peg[0] - rig.hub[0]) ** 2 + (peg[1] - rig.hub[1]) ** 2) ** 0.5
                assert reach < S._WHEEL_R, (pose, f, peg, reach)


def test_the_secondary_motion_moves_and_loops():
    """Suspension, lean, visor and motor all breathe -- and all come back where they started.

    Without the first half the courier is a decal dragged along the road; without the
    second the cycle pops every sixteenth frame.
    """
    rigs = [S.runner_joints("run", f) for f in range(S.RUNNER_FRAMES)]
    for name in ('lean', 'glow', 'visor'):
        values = [getattr(r, name) for r in rigs]
        assert max(values) - min(values) > 0.1, name
    seats = [r.hub[1] - r.hip[1] for r in rigs]
    assert max(seats) - min(seats) > 0.5                        # the suspension works
    first, wrapped = rigs[0], S.runner_joints("run", S.RUNNER_FRAMES)
    assert wrapped.hip == pytest.approx(first.hip)
    assert wrapped.lean == pytest.approx(first.lean)


def test_the_tyre_mark_is_asymmetric():
    """A symmetric pattern says nothing about which way it turns -- BB-8's panels exist for this.

    Half a turn apart the wheel must not look like itself, or the spin reads as a blur.
    """
    half = S.RUNNER_FRAMES // 2
    for f in range(half):
        a = pg.image.tobytes(S.runner_frame(*COLOURS, "run", f), "RGBA")
        b = pg.image.tobytes(S.runner_frame(*COLOURS, "run", f + half), "RGBA")
        assert a != b, f


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)
