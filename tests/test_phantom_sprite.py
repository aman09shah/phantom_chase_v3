"""The Phantom's creature silhouette: pre-rendered frames that match its hitbox."""

import math

from phantom.headless import game
from phantom_chase import sprites

pg = game.pygame
RED = (100, 40, 40)


def _opaque(surface, x, y):
    return surface.get_at((x, y)).a > 128


def test_frames_are_built_once_and_reused():
    a = sprites.phantom_frame(RED, game.NEON_RED, 3, 0)
    assert sprites.phantom_frame(RED, game.NEON_RED, 3, 0) is a


def test_the_body_fills_its_hitbox():
    """What you see is what catches you: the silhouette covers most of the 40 x 45 box."""
    frame = sprites.phantom_frame(RED, game.NEON_RED, 0, 0)
    enemy = game.ChaserEnemy(0, 0)
    left = sprites.ANCHOR_X - enemy.width // 2
    top = sprites.ANCHOR_Y - enemy.height
    inside = sum(_opaque(frame, x, y)
                 for x in range(left, left + enemy.width)
                 for y in range(top, sprites.ANCHOR_Y))
    assert inside / (enemy.width * enemy.height) > 0.6
    assert _opaque(frame, sprites.ANCHOR_X, sprites.ANCHOR_Y - enemy.height // 2)


def _top_row(surface):
    for y in range(surface.get_height()):
        if any(_opaque(surface, x, y) for x in range(surface.get_width())):
            return y


def test_the_wind_up_crouches_it():
    standing = sprites.phantom_frame(RED, game.NEON_RED, 0, 0)
    crouched = sprites.phantom_frame(RED, game.NEON_RED, 0, sprites.PHANTOM_CROUCH_STEPS - 1)
    assert _top_row(crouched) > _top_row(standing) + 5
    assert sprites.crouch_step(0.0) == 0
    assert sprites.crouch_step(1.0) == sprites.PHANTOM_CROUCH_STEPS - 1


def test_the_cloak_moves():
    frames = [pg.image.tobytes(sprites.phantom_frame(RED, game.NEON_RED, f, 0), "RGBA")
              for f in range(sprites.PHANTOM_FRAMES)]
    assert len(set(frames)) == sprites.PHANTOM_FRAMES


def test_pulsing_colours_come_from_a_small_fixed_set():
    """Rage and phase shift pulse; stepped, they bake a handful of frames, not thousands."""
    for flags in ({'rage_active': True}, {'phase_shift_active': True}):
        enemy = game.ChaserEnemy(0, 0)
        for k, v in flags.items():
            setattr(enemy, k, v)
        seen = {enemy._palette(t / 60) for t in range(600)}
        assert len(seen) <= game.ChaserEnemy.PULSE_STEPS + 1


def test_eyes_sit_in_the_hood_and_drop_with_the_crouch():
    standing = sprites.eye_positions(0)
    crouched = sprites.eye_positions(sprites.PHANTOM_CROUCH_STEPS - 1)
    for (x, y), (_, cy) in zip(standing, crouched):
        assert -20 < x < 20 and -45 < y < -20             # in the head, facing the runner
        assert cy > y
    fx, fy = sprites.FACE_CENTRE
    assert all(math.dist((x, y), (fx, fy)) < sprites.FACE_SIZE[0] for x, y in standing)


def test_every_state_draws():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    states = [{}, {'rage_active': True}, {'phase_shift_active': True},
              {'current_ability': 'stealth', 'stealth_alpha': 30},
              {'current_ability': 'stealth', 'stealth_alpha': 200},
              {'phase_shift_active': True, 'ability_timer': 9_999},        # the rift, running
              {'phase_shift_active': True, 'ability_timer': game.PHASE_ERUPT_FRAMES + 10},    # its mark
              {'phase_shift_active': True, 'ability_timer': 2},            # coming up
              {'stunned': 4},
              {'telegraph': 'rage', 'telegraph_timer': 10}]
    for state in states:
        enemy = game.ChaserEnemy(300, 500)
        for k, v in state.items():
            setattr(enemy, k, v)
        for t in range(0, 120, 7):
            enemy.draw(surface, 0, t / 60)
