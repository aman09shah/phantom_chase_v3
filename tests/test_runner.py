"""The rider: a hoverboard that never lands, a stance that never takes a step."""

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
        assert box.width <= hit.width + 26, (pose, f, box)      # the board reaches out either side


@pytest.mark.parametrize("args, pose", [((True, 0, False, False), "run"), ((False, -8, False, False), "jump"),
                                        ((False, 4, False, False), "fall"), ((True, 0, True, False), "dash"),
                                        ((True, 0, False, True), "land")])
def test_the_pose_follows_what_the_runner_is_doing(args, pose):
    assert S.runner_pose(*args) == pose


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_nothing_ever_touches_the_road(pose):
    """There is always daylight under the board.  Resting on the road it is a skateboard.

    Measured on the drawn pixels, not the rig, so the deck, its kicked tail and the
    thrust spilling out from under it all have to clear the ground.
    """
    for f in range(S.RUNNER_FRAMES):
        box = S.runner_frame(*COLOURS, pose, f).get_bounding_rect(min_alpha=40)
        assert box.bottom <= S.RUNNER_AY - 2, (pose, f, box.bottom)


def test_the_board_travels_further_than_the_rider():
    """The knees eat most of the hover, which is what suspension looks like.

    Move the board and the body together and it reads as the sprite being hauled up
    and down rather than as someone riding something.
    """
    rigs = [S.runner_joints("run", f) for f in range(S.RUNNER_FRAMES)]
    board = max(r.deck for r in rigs) - min(r.deck for r in rigs)
    rider = max(r.hip[1] for r in rigs) - min(r.hip[1] for r in rigs)
    assert board > 2.0
    assert rider < board * 0.5, (board, rider)


def test_both_feet_stay_on_the_deck():
    """A stance, not a stride: neither foot ever leaves the board, in any pose."""
    for pose in S.RUNNER_POSES:
        for f in range(S.RUNNER_FRAMES):
            rig = S.runner_joints(pose, f)
            assert rig.back_foot[0] < rig.front_foot[0], (pose, f)
            for foot in (rig.back_foot, rig.front_foot):
                assert S._BOARD_BACK <= foot[0] <= S._BOARD_FRONT, (pose, f, foot)


def test_the_leading_hand_is_always_out_front():
    """It is the blaster hand.  Held out it reads as intent; swinging it reads as noise."""
    for pose in S.RUNNER_POSES:
        for f in range(S.RUNNER_FRAMES):
            rig = S.runner_joints(pose, f)
            assert rig.hand[0] > rig.shoulder[0] + 4, (pose, f)
            assert rig.hand[1] < rig.deck - 8, (pose, f)        # and up off the deck


def test_the_two_thrusters_beat_out_of_step():
    """In step they pulse as one lamp under the board; apart they read as two engines."""
    gaps = [abs(a - b) for a, b in (S.runner_joints("run", f).jets for f in range(S.RUNNER_FRAMES))]
    assert max(gaps) > 0.3


def test_the_secondary_motion_moves_and_loops():
    """Hover, pitch, lean, visor and thrust all breathe -- and all come back where they started.

    Without the first half the rider is a decal dragged along the road; without the
    second the cycle pops every sixteenth frame.
    """
    rigs = [S.runner_joints("run", f) for f in range(S.RUNNER_FRAMES)]
    for name, spread in (('hover', 2.0), ('pitch', 2.0), ('lean', 0.5), ('visor', 0.1)):
        values = [getattr(r, name) for r in rigs]
        assert max(values) - min(values) > spread, name
    first, wrapped = rigs[0], S.runner_joints("run", S.RUNNER_FRAMES)
    assert wrapped.hip == pytest.approx(first.hip)
    assert wrapped.deck == pytest.approx(first.deck)
    assert wrapped.lean == pytest.approx(first.lean)


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)
