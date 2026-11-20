"""Characters: other bodies for the runner.  Looks only -- the hitbox, the moves and every number
stay the droid's.

Each one is modelled and keyframed in Blender (tools/skins/) and baked to one sheet in
assets/skins: a row each for the run loop, the jump and the dash (ROWS), every frame of them.
The body's travel is taken out of the art before it is baked, so the sprite carries only the
pose and the game's own physics does the jumping and the surging.

The run loop is stepped by ground covered: one frame per SKIN_STRIDE_PX, the distance a planted
foot is carried back between two frames of the art, so it keeps its grip on the street -- up to
CADENCE_MAX frames a tick, past which a runner's legs would blur into ten steps a second and the
foot is let slip instead.  The jump's frame comes from the runner's own vertical speed, the dash's
from its timer, and the loop picks up after a landing or a dash at the frame that looks most like
the pose it left.
"""

import functools

import pygame

from phantom_chase import draw as d
from phantom_chase.paths import resource
from phantom_chase.tuning import DASH_DURATION, DASH_EASE_FRAMES, PLAYER_JUMP_POWER

SKINS = ('droid', 'courier', 'shade', 'glide', 'stomp', 'pulse', 'pixel', 'wisp',    # Volt, the robo-fox, cut after play
         'stride', 'spray')                     # one modelled, rigged body each (tools/skins/chars_rigged.py)
ROWS = (('run', 32), ('jump', 32), ('dash', 24))           # the sheet's rows, top down
SKIN_RUN, SKIN_JUMP, SKIN_DASH = (n for _, n in ROWS)
SKIN_W, SKIN_H = 92, 90                         # a frame, in game coordinates
SKIN_AX, SKIN_AY = 49, 80                       # where the road is in it
SHEET_SS = 2                                    # the sheets are baked at twice that, for big screens

# tools/skins: chars_street.STANCE, the Blender units a planted foot goes back a frame, at
# pack_skins.UNIT game px a unit
SKIN_STRIDE_PX = 0.11 * 38
CADENCE_MAX = 1.5                               # frames of the loop a tick: ~5.6 steps a second

# The jump row (motion.root_motion): a crouch, the air from rise to fall, then the landing.
JUMP_AIR = (5, 25)
JUMP_LAND = 26
LAND_TICKS = 7                                  # Player.land_squash, as drawn: 7 down to 1
# The dash row: a wind-up, the surge, then the recovery.
DASH_SURGE = (2, 10)
DASH_RECOVER = (11, SKIN_DASH - 1)


def stride_step(px):
    """Frames of the run loop for *px* of ground covered in a tick."""
    return min(px / SKIN_STRIDE_PX, CADENCE_MAX)


def run_frame(ground_px):
    """The loop's frame after *ground_px* of street at a steady pace no faster than the start's
    (a preview's), a frame per SKIN_STRIDE_PX."""
    return int(ground_px / SKIN_STRIDE_PX) % SKIN_RUN


def _along(span, k):
    a, b = span
    return a + round((b - a) * max(0.0, min(1.0, k)))


def skin_cell(on_ground, vy, dash_timer, dash_ease, land_squash, stride, launch=PLAYER_JUMP_POWER):
    """Which picture the runner is, as (row, frame).  *launch*: the fastest it has risen since it
    left the ground, so a vent's launch goes through the same arc as a jump, only taller."""
    if dash_timer > 0:
        return 'dash', _along(DASH_SURGE, (DASH_DURATION - dash_timer) / (DASH_DURATION - 1))
    if not on_ground:
        up = max(-1.0, min(1.0, vy / min(PLAYER_JUMP_POWER, launch)))  # 1 leaving the ground, -1 as fast falling
        return 'jump', _along(JUMP_AIR, (1 - up) / 2)
    if dash_ease > 0:
        return 'dash', _along(DASH_RECOVER, (DASH_EASE_FRAMES - dash_ease) / (DASH_EASE_FRAMES - 1))
    if land_squash > 0:
        return 'jump', _along((JUMP_LAND, SKIN_JUMP - 1), (LAND_TICKS - land_squash) / (LAND_TICKS - 1))
    return 'run', int(stride) % SKIN_RUN


@functools.lru_cache(maxsize=None)
def resume_frame(name, after):
    """The run frame most like the last of a landing ('land') or a dash ('dash'): where the loop
    picks up, so the legs carry on from where they were rather than jumping to anywhere."""
    last = ('jump', SKIN_JUMP - 1) if after == 'land' else ('dash', SKIN_DASH - 1)
    pose = pygame.mask.from_surface(skin_frame(name, *last), 100)
    return max(range(SKIN_RUN),
               key=lambda f: pose.overlap_area(pygame.mask.from_surface(skin_frame(name, 'run', f), 100), (0, 0)))


@functools.lru_cache(maxsize=None)
def _sheet(name):
    return pygame.image.load(resource('assets', 'skins', name + '.png'))


@functools.lru_cache(maxsize=512)
def skin_frame(name, key, frame=0, ghost=0, out=None):
    """One picture of character *name*: frame *frame* of row *key* ('run', 'jump' or 'dash').

    Shared: do not draw on it.  ghost: 0 solid, else the alpha of a dash afterimage.
    *out* asks for a size other than the run's, scaled from the sheet itself (as runner_frame
    draws big rather than blowing up the small one).
    """
    row = [r for r, _ in ROWS].index(key)
    w, h = SKIN_W * SHEET_SS, SKIN_H * SHEET_SS
    art = _sheet(name).subsurface(((frame % dict(ROWS)[key]) * w, row * h, w, h))
    surf = d.surface(out or (SKIN_W, SKIN_H), pygame.SRCALPHA)
    pygame.transform.smoothscale(art.convert_alpha() if pygame.display.get_surface() else art,
                                 pygame.Surface.get_size(surf), surf)
    if ghost:
        surf.set_alpha(ghost, pygame.RLEACCEL)
    return surf


d.on_scale_change(skin_frame.cache_clear)
d.on_scale_change(resume_frame.cache_clear)
