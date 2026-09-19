"""The runner: a pre-drawn neon figure with a stride timed to the ground, and poses for the air."""

import pytest

from phantom.headless import game
from phantom_chase import sprites as S

pg = game.pygame
COLOURS = (game.NEON_CYAN, (18, 18, 30), game.NEON_PINK)


def test_frames_are_built_once():
    assert S.runner_frame(*COLOURS, "run", 3) is S.runner_frame(*COLOURS, "run", 3)


def test_the_stride_moves():
    frames = {pg.image.tobytes(S.runner_frame(*COLOURS, "run", f), "RGBA") for f in range(S.RUNNER_FRAMES)}
    assert len(frames) == S.RUNNER_FRAMES


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_every_pose_fits_the_hitbox(pose):
    """What you see is what gets hit: the figure stays within its 30 x 50 box, near enough."""
    frames = range(S.RUNNER_FRAMES) if pose == "run" else (0,)
    for f in frames:
        box = S.runner_frame(*COLOURS, pose, f).get_bounding_rect(min_alpha=100)
        hit = pg.Rect(S.RUNNER_AX - 15, S.RUNNER_AY - 50, 30, 50)
        assert box.top >= hit.top - 3 and box.bottom <= hit.bottom + 3, (pose, f, box)
        assert box.width <= hit.width + 26, (pose, f, box)      # limbs may reach out a little


@pytest.mark.parametrize("args, pose", [((True, 0, False, False), "run"), ((False, -8, False, False), "jump"),
                                        ((False, 4, False, False), "fall"), ((True, 0, True, False), "dash"),
                                        ((True, 0, False, True), "land")])
def test_the_pose_follows_what_the_runner_is_doing(args, pose):
    assert S.runner_pose(*args) == pose


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)
