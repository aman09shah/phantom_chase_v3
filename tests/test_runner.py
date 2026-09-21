"""The player: a chunky hover-bot, built to the rules of the pixel-art reference."""

import pytest

from phantom.headless import game
from phantom_chase import sprites as S

pg = game.pygame
COLOURS = (game.NEON_CYAN, (18, 18, 30), game.NEON_PINK)


def _lit(surface, min_alpha=100):
    alpha = pg.surfarray.array_alpha(surface)
    return alpha > min_alpha


def _erode(mask):
    """The mask minus its own one-pixel border: the inside of the shape."""
    inner = mask.copy()
    inner[1:, :] &= mask[:-1, :]
    inner[:-1, :] &= mask[1:, :]
    inner[:, 1:] &= mask[:, :-1]
    inner[:, :-1] &= mask[:, 1:]
    return inner


def test_frames_are_built_once():
    assert S.runner_frame(*COLOURS, "run", 3) is S.runner_frame(*COLOURS, "run", 3)


def test_every_frame_of_the_cycle_differs():
    frames = {pg.image.tobytes(S.runner_frame(*COLOURS, "run", f), "RGBA") for f in range(S.RUNNER_FRAMES)}
    assert len(frames) == S.RUNNER_FRAMES


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_every_pose_fits_the_hitbox(pose):
    """What you see is what gets hit: the bot stays within its 30 x 50 box, near enough."""
    for f in range(S.RUNNER_FRAMES):
        box = S.runner_frame(*COLOURS, pose, f).get_bounding_rect(min_alpha=100)
        hit = pg.Rect(S.RUNNER_AX - 15, S.RUNNER_AY - 50, 30, 50)
        assert box.top >= hit.top - 3 and box.bottom <= hit.bottom + 3, (pose, f, box)
        assert box.width <= hit.width + 26, (pose, f, box)


@pytest.mark.parametrize("args, pose", [((True, 0, False, False), "run"), ((False, -8, False, False), "jump"),
                                        ((False, 4, False, False), "fall"), ((True, 0, True, False), "dash"),
                                        ((True, 0, False, True), "land")])
def test_the_pose_follows_what_the_runner_is_doing(args, pose):
    assert S.runner_pose(*args) == pose


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_the_bot_is_mass_not_outline(pose):
    """Solid fill in a dark outline, not a ring of bright thin edges.

    This is the measurement four earlier designs failed.  The last of them drew 57% of
    its lit pixels bright -- a wireframe of thin limbs with nothing solid inside it --
    while the Phantom, which reads perfectly at speed, draws 30%.  The fix was not to
    drop the body but to take the reference's inversion: the outline goes near-black
    and the body carries the colour.
    """
    surface = S.runner_frame(*COLOURS, pose, 4)
    lit = _lit(surface)
    rgb = pg.surfarray.array3d(surface)
    bright = lit & (rgb.max(axis=2) > 140)
    assert int(lit.sum()) > 800, pose
    assert bright.sum() / lit.sum() < 0.45, (pose, bright.sum() / lit.sum())


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_the_outline_is_darker_than_the_body(pose):
    """The reference's rule, and the one that makes it read as an object.

    Every earlier attempt drew a bright neon outline around a near-black interior,
    which at this size is a wireframe.  Here the darkest pixels are the edge and the
    body is the lit part, so the bot is a solid thing with a line around it.
    """
    import numpy as np

    surface = S.runner_frame(*COLOURS, pose, 4)
    lit = _lit(surface)
    value = pg.surfarray.array3d(surface).max(axis=2)
    rim = lit & ~_erode(lit)
    assert np.median(value[rim]) < np.median(value[_erode(lit)]), pose


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_the_silhouette_is_one_piece(pose):
    """Filled flat it has to be a single connected shape, not a shape plus loose bits.

    An earlier pass left a dead block drawing two vanes that no longer belonged to the
    design; filled in one colour they showed up immediately as prongs floating off the
    back, which is exactly what this catches.
    """
    import numpy as np

    lit = _lit(S.runner_frame(*COLOURS, pose, 4), min_alpha=90)
    seen = np.zeros_like(lit)
    starts = np.argwhere(lit)
    stack = [tuple(starts[0])]
    seen[stack[0]] = True
    while stack:
        x, y = stack.pop()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < lit.shape[0] and 0 <= ny < lit.shape[1] and lit[nx, ny] and not seen[nx, ny]:
                seen[nx, ny] = True
                stack.append((nx, ny))
    assert seen.sum() == lit.sum(), (pose, int(lit.sum() - seen.sum()))


@pytest.mark.parametrize("pose", S.RUNNER_POSES)
def test_nothing_ever_touches_the_road(pose):
    """It hovers: the landing gear hangs, it never stands on the road."""
    for f in range(S.RUNNER_FRAMES):
        box = S.runner_frame(*COLOURS, pose, f).get_bounding_rect(min_alpha=40)
        assert box.bottom <= S.RUNNER_AY - 1, (pose, f, box.bottom)


def test_the_visor_stays_inside_the_head():
    """The band is a visor set into the faceplate, not a bar stuck across the bot."""
    hx, _, hw, _ = S._HEAD
    for pose in S.RUNNER_POSES:
        for f in range(S.RUNNER_FRAMES):
            rig = S.runner_joints(pose, f)
            lead = S._SHEAR * rig.lean * (-rig.eye[1])
            back, front = (hx * S._LAYOUT * rig.wide + lead,
                           (hx + hw) * S._LAYOUT * rig.wide + lead)
            assert back < rig.eye[0] < front, (pose, f, rig.eye[0], back, front)


def test_the_shoulders_are_the_widest_part_not_the_head():
    """Head wider than the body and the bot reads as a television on a small frame."""
    head = S._HEAD[2]
    shoulders = (S._PAD_NEAR[0] + S._PAD_NEAR[2]) - S._PAD_FAR[0]
    assert shoulders > head + 4, (shoulders, head)


def test_squash_and_stretch_keeps_the_bot_s_mass():
    """A solid shape can squash, which a pair of legs never could -- that is the point.

    Landing has to spread as it flattens.  Shrink it in both directions at once and it
    reads as the sprite getting smaller, not as weight arriving.
    """
    rest = S._POSES['run']
    for pose in ('land', 'dash'):
        wide, tall = S._POSES[pose][:2]
        assert tall < rest[1] and wide > rest[0], pose
        assert 0.8 < (wide * tall) / (rest[0] * rest[1]) < 1.2, pose
    assert S._POSES['jump'][1] > rest[1] and S._POSES['jump'][0] < rest[0]


def test_the_secondary_motion_moves_and_loops():
    """Hover, lean, visor and thrust all breathe -- and all come back where they started."""
    rigs = [S.runner_joints("run", f) for f in range(S.RUNNER_FRAMES)]
    for name, spread in (('hover', 2.0), ('lean', 0.5), ('visor', 0.3), ('thrust', 0.3)):
        values = [getattr(r, name) for r in rigs]
        assert max(values) - min(values) > spread, name
    eyes = [r.eye[0] for r in rigs]
    assert max(eyes) - min(eyes) > 2.0                  # the pupil tracks along the band
    first, wrapped = rigs[0], S.runner_joints("run", S.RUNNER_FRAMES)
    assert wrapped.hover == pytest.approx(first.hover)
    assert wrapped.lean == pytest.approx(first.lean)
    assert wrapped.eye == pytest.approx(first.eye)


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)
