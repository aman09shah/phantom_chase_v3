"""Characters: other bodies for the runner.  Looks only -- the hitbox, the moves and every number
stay the droid's.

Each one is modelled and keyframed in Blender (tools/skins/) and baked to one sheet in
assets/skins: a run loop of SKIN_RUN frames, then a still for each moment of a jump and the dash.
The body's travel is taken out of the art before it is baked, so the sprite carries only the
pose and the game's own physics does the jumping and the surging.

The run loop is stepped by ground covered, as the droid's hover is: one frame per SKIN_STRIDE_PX,
the distance the street moves under a planted foot in the art between two frames, so a foot on
the road stays put on the road.
"""

import functools

import pygame

from phantom_chase import draw as d
from phantom_chase.paths import resource
from phantom_chase.sprites import RUNNER_STRIDE_PX

SKINS = ('droid', 'courier', 'shade', 'volt', 'glide', 'stomp', 'pulse', 'pixel', 'wisp')
SKIN_RUN = 24                                   # frames in the run loop
STILLS = ('rise', 'apex', 'fall', 'land', 'dash')
CELLS = tuple(f'run_{i:02d}' for i in range(SKIN_RUN)) + STILLS
SKIN_W, SKIN_H = 92, 90                         # a frame, in game coordinates
SKIN_AX, SKIN_AY = 49, 80                       # where the road is in it
SHEET_SS = 2                                    # the sheets are baked at twice that, for big screens
SKIN_STRIDE_PX = 81 / SKIN_RUN                  # one loop covers 81 px of street
APEX_VY = 3.0                                   # slower than this, up or down, is the top of a jump


def skin_pose(on_ground, vy, dashing, landing):
    """Which picture the runner is: runner_pose's moments, with the jump split three ways."""
    if dashing:
        return 'dash'
    if not on_ground:
        if vy < -APEX_VY:
            return 'rise'
        return 'fall' if vy > APEX_VY else 'apex'
    return 'land' if landing else 'run'


def run_frame(hover_phase):
    """The loop's frame after *hover_phase* of the droid's frames of ground (see sprites)."""
    return int(hover_phase * RUNNER_STRIDE_PX / SKIN_STRIDE_PX) % SKIN_RUN


@functools.lru_cache(maxsize=None)
def _sheet(name):
    return pygame.image.load(resource('assets', 'skins', name + '.png'))


@functools.lru_cache(maxsize=512)
def skin_frame(name, key, frame=0, ghost=0, out=None):
    """One picture of character *name*: key 'run' at loop *frame*, or one of STILLS.

    Shared: do not draw on it.  ghost: 0 solid, else the alpha of a dash afterimage.
    *out* asks for a size other than the run's, scaled from the sheet itself (as runner_frame
    draws big rather than blowing up the small one).
    """
    cell = CELLS.index(f'run_{frame % SKIN_RUN:02d}' if key == 'run' else key)
    w, h = SKIN_W * SHEET_SS, SKIN_H * SHEET_SS
    art = _sheet(name).subsurface((cell * w, 0, w, h))
    surf = d.surface(out or (SKIN_W, SKIN_H), pygame.SRCALPHA)
    pygame.transform.smoothscale(art.convert_alpha() if pygame.display.get_surface() else art,
                                 pygame.Surface.get_size(surf), surf)
    if ghost:
        surf.set_alpha(ghost, pygame.RLEACCEL)
    return surf


d.on_scale_change(skin_frame.cache_clear)
