"""Pre-rendered sprites: shapes drawn once into frames, then only blitted.

The Phantom is a hooded, hunched thing with a tattered cloak, a clawed arm
reaching for the player and wisps trailing behind it.  Its outline is drawn
point by point, which is too slow to repeat 60 times a second, so each look
(colour, animation frame, crouch) is drawn once, kept, and
blitted from then on.  Everything that pulses every frame, the eyes, stays live.

Coordinates below are relative to the feet: x forward (toward the player), y up
negative.  The hitbox is 40 x 45 around that point and the body fills most of
it, so what you see is what catches you.
"""

import collections
import functools
import math

import pygame

from phantom_chase import draw as d

PHANTOM_FRAMES = 8                  # cloak ripple cycle
PHANTOM_FPS = 10                    # ...played at this rate
PHANTOM_CROUCH_STEPS = 5            # 0 = standing, last = fully wound up
SPRITE_W, SPRITE_H = 92, 72
ANCHOR_X, ANCHOR_Y = 50, 66         # where the feet sit on the sprite

# Crouch at full wind-up: this much shorter, this much wider (the tell).
CROUCH_H = 0.18
CROUCH_W = 0.12

# The hood opening, where the eyes sit, and the two eyes inside it.
FACE_CENTRE = (8, -33)
FACE_SIZE = (18, 13)
EYES = ((3, -33), (12, -32))

VOID = (8, 4, 12)


def crouch_scale(step):
    """(width, height) scale for a crouch step."""
    k = step / (PHANTOM_CROUCH_STEPS - 1)
    return 1 + CROUCH_W * k, 1 - CROUCH_H * k


def crouch_step(tell):
    """The nearest baked crouch step for a wind-up fraction 0..1."""
    return max(0, min(PHANTOM_CROUCH_STEPS - 1, round(tell * (PHANTOM_CROUCH_STEPS - 1))))


def eye_positions(step):
    """The two eyes, relative to the feet, at a crouch step."""
    sx, sy = crouch_scale(step)
    return tuple((round(x * sx), round(y * sy)) for x, y in EYES)


def _outline(phase):
    """The body as one polygon: hood, face, chest, a ragged hem, a hunched back."""
    pts = [(-15, -49), (-8, -46), (-2, -46), (6, -44), (12, -40), (15, -34), (14, -27),
           (10, -24), (14, -18), (13, -8), (16, 0)]
    # Ragged hem from front to back, the tatters swaying with the ripple.
    tatters = 7
    for i in range(1, tatters):
        x = 16 - i * 38 / tatters
        if i % 2:
            pts.append((x + 1.5 * math.sin(phase + i), -6 + math.sin(phase * 2 + i)))
        else:
            pts.append((x - 1.5 * math.sin(phase + i), 2 + 1.5 * math.sin(phase + i * 0.7)))
    pts += [(-22, -3), (-21, -12), (-19, -21), (-17, -31), (-14, -40)]
    return pts


def _wisps(phase):
    """Trailing tendrils: (x, y, radius, fade) dots from the back, fading out."""
    dots = []
    for j, (root_y, amp) in enumerate(((-10, 3.0), (-20, 4.0), (-4, 2.5))):
        for k in range(9):
            f = k / 8
            x = -18 - f * 24
            y = root_y + amp * math.sin(phase + f * 4 + j * 1.7) + f * 3
            dots.append((x, y, 4.5 * (1 - f) + 1, 1 - f))
    return dots


def _arm(phase):
    """The reaching arm as a tapered polygon, its hand, and three hooked claws."""
    bob = 2 * math.sin(phase)
    hand = (24, -18 + bob)
    arm = [(2, -26), (12, -24), hand, (hand[0], hand[1] + 4), (12, -16), (4, -17)]
    claws = [((hand[0] + 1, hand[1] + k), (hand[0] + 6, hand[1] + k * 1.6 - 1),
              (hand[0] + 8, hand[1] + k * 2.2 + 1)) for k in (-2, 1, 4)]
    return arm, hand, claws


def phantom_parts(frame):
    """The Phantom's shapes at an animation frame, relative to its feet: (outline, arm, claws, wisps).

    For drawing it at sizes the baked frames are not: the intro's close-ups draw it
    from these at seven times over, sharp, where blowing a frame up would be a blur.
    """
    phase = 2 * math.pi * frame / PHANTOM_FRAMES
    arm, _hand, claws = _arm(phase)
    return _outline(phase), arm, claws, _wisps(phase)


def _shade(surf, top, bottom):
    """Multiply the sprite's colour from *top* at the head down to *bottom* at the hem."""
    ramp = d.surface(surf.get_size(), pygame.SRCALPHA)
    h = surf.get_height()
    for y in range(h):
        v = int(255 * (top + (bottom - top) * y / (h - 1)))
        d.rect(ramp, (v, v, v, 255), (0, y, surf.get_width(), 1))
    d.blit(surf, ramp, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


@functools.lru_cache(maxsize=512)
def phantom_frame(fill, edge, frame, step, ghost=0, flip=False):
    """One baked look of the Phantom.  Shared: never draw on the returned surface.

    fill, edge: RGB body and outline colours.  frame: animation frame.
    step: crouch step.  ghost: 0 for solid, else the outline alpha of its
    stealthed form (a faint body with a shimmering edge).  flip: facing left,
    for when it comes at the runner from ahead.
    """
    phase = 2 * math.pi * frame / PHANTOM_FRAMES
    sx, sy = crouch_scale(step)

    def at(p):
        return (ANCHOR_X + p[0] * sx, ANCHOR_Y + p[1] * sy)

    body = d.surface((SPRITE_W, SPRITE_H), pygame.SRCALPHA)
    body_a = 28 if ghost else 255
    edge_a = ghost if ghost else 255

    # Wisps first, so the cloak covers their roots.
    for x, y, r, fade in _wisps(phase):
        a = int((60 if ghost else 150) * fade)
        d.circle(body, (*edge, a), at((x, y)), max(1, r * sy))

    outline = [at(p) for p in _outline(phase)]
    arm, _hand, claws = _arm(phase)
    arm = [at(p) for p in arm]
    if not ghost:
        # A neon halo, so the silhouette reads against the night skyline in any mode.
        for width, a in ((9, 40), (5, 80)):
            for shape in (outline, arm):
                d.polygon(body, (*edge, a), shape, width)
    d.polygon(body, (*fill, body_a), outline)
    d.polygon(body, (*fill, body_a), arm)
    if not ghost:
        _shade(body, 1.0, 0.6)              # darker toward the hem

    # The hood opening: a void the eyes burn out of.
    fw, fh = FACE_SIZE[0] * sx, FACE_SIZE[1] * sy
    fx, fy = at(FACE_CENTRE)
    d.ellipse(body, (*VOID, 200 if ghost else 255), (fx - fw / 2, fy - fh / 2, fw, fh))

    # Neon edge and claws, the look it shares with everything else in the city.
    d.polygon(body, (*edge, edge_a), outline, 2)
    d.polygon(body, (*edge, edge_a), arm, 2)
    for claw in claws:
        d.lines(body, (*edge, edge_a), False, [at(p) for p in claw], 2)
    if not ghost:
        for y in (-16, -10):                 # faint circuit ribs, like the runner's
            d.line(body, (*edge, 70), at((-13, y)), at((8, y)), 1)

    if flip:
        body = d.wrap(pygame.transform.flip(body, True, False))
    # Static from here on: run-length encoding makes the blit much cheaper
    # and changes no pixel.
    body.set_alpha(255, pygame.RLEACCEL)
    return body


# ---- the runner ----------------------------------------------------------------------------
#
# The player is a chunky hover-bot, drawn to the rules of the pixel-art reference this
# was designed from rather than to the rest of the game's neon-outline style.
#
# Four earlier attempts failed and measuring them said why.  The last body drew 940
# lit pixels of which 57% were bright outline -- a ring of thin edges with nothing
# solid inside it.  The mistake was not that it was humanoid.  It was that everything
# was a thin tube in a bright outline, and at this size that is a scribble.
#
# So the three rules here are taken straight off the reference:
#   * a DARK outline around a SOLID fill.  The body is the colour; the edge is
#     near-black.  This is the inversion of what the rest of the art does, and it is
#     what makes the thing read as an object instead of a wireframe.
#   * few, large, chunky forms.  A big head, wide shoulders, thick stubby limbs.  Each
#     part is a rounded slab, wide enough to survive at 40 pixels.
#   * one huge bright visor bar on a dark faceplate, given real estate.  It is the
#     focal point, and it pairs against the Phantom's two small burning eyes.
#
# It hovers rather than walks: a run cycle is the one animation everyone has ground
# truth for, and it is the thing that read as cheap.  The legs hang as landing gear.
#
# Coordinates are relative to the road: x forward, y up negative.

RUNNER_FRAMES = 16              # one hover cycle
_CYCLE_PX = 190                 # ground covered in a cycle: a slow breath, not a twitch
RUNNER_STRIDE_PX = _CYCLE_PX / RUNNER_FRAMES
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the road is
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')

_SS = 4                         # drawn this many times larger, then scaled down
_LAYOUT = 0.85                  # the whole bot, sized so the tallest pose clears the hitbox
_SHEAR = 0.010                  # forward lead per degree of lean, per pixel of height

# Every part, as (x, y, w, h) with y measured up from the bot's own feet.  Laid out to
# fill the 30 x 50 hitbox: shoulders span it, and the antenna stops just inside the top.
_HEAD = (-9, -45, 21, 15)
_FACE = (-6, -42, 17, 9)        # the dark faceplate the visor sits in
_VISOR = (-4, -40, 14, 5)
_NECK = (-4, -31, 10, 3)
_TORSO = (-12, -29, 25, 16)
_PAD_NEAR = (10, -29, 8, 9)     # shoulder blocks: the widest thing on the bot, not the head
_PAD_FAR = (-16, -28, 7, 8)
_ARM_NEAR = (11, -22, 7, 11)
_ARM_FAR = (-16, -21, 6, 9)
_LEG_NEAR = (2, -14, 9, 11)     # a clear gap between the two, or they merge into the torso
_LEG_FAR = (-10, -14, 8, 10)
_ANTENNA = ((-7, -44), (-12, -52))

# Each pose: how wide, how tall, the lean, and how high it rides.  Width and height
# trade so the bot keeps its mass -- shrinking both at once reads as the sprite
# getting smaller rather than as weight arriving.
_POSES = {
    #        wide  tall  lean  hover
    'run':  (1.00, 1.00,  10,   4.0),
    'jump': (0.91, 1.02,   9,   2.5),
    'fall': (1.05, 0.96,  -5,   4.0),
    'dash': (1.12, 0.90,  16,   3.5),
    'land': (1.14, 0.86,   2,   3.2),
}


def _micro(frame):
    """The secondary motion, periodic over the 16 baked frames so it costs nothing live."""
    tw = 2 * math.pi * (frame % RUNNER_FRAMES) / RUNNER_FRAMES
    return {
        'bob': math.sin(tw) * 2.3,                              # riding its own cushion
        'lean': math.sin(2 * tw + 1.1) * 3.0,
        'legs': -math.sin(tw - 0.7) * 1.1,                      # the gear trailing the bob
        'arm': math.sin(tw + 0.9) * 1.6,                        # ...and the arms with it
        'head': math.sin(2 * tw + 0.4) * 0.8,                   # the head settling on the neck
        'visor': 0.5 + 0.5 * (0.5 + 0.5 * math.sin(3 * tw)),
        'pupil': math.sin(tw),                                  # the eye tracking the street
        'thrust': 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2 * tw)),
    }


RunnerRig = collections.namedtuple(
    'RunnerRig', 'wide tall lean hover visor pupil thrust legs arm head eye')


def runner_joints(pose, frame=0):
    """The bot's shape, and where its visor is looking, relative to the road."""
    wide, tall, lean0, hover = _POSES[pose]
    m = _micro(frame)
    hover += m['bob']
    lean = lean0 + m['lean']
    # the pupil, in world terms, so the live glow can find it without knowing the layout
    vx, vy, vw, vh = _VISOR
    ey = (vy + vh / 2 + m['head']) * _LAYOUT * tall - hover
    ex = (vx + vw * (0.5 + 0.34 * m['pupil'])) * _LAYOUT * wide + _SHEAR * lean * (-ey)
    return RunnerRig(wide, tall, lean, hover, m['visor'], m['pupil'],
                     m['thrust'], m['legs'], m['arm'], m['head'], (ex, ey))


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b, strict=True))


@functools.lru_cache(maxsize=384)
def runner_frame(edge, fill, accent, pose, frame=0, ghost=0, out=None):
    """The bot in one pose: solid slabs in a dark outline, and one bright visor.

    Shared: do not draw on it.  edge: the hull colour (or white while invincible).
    fill: the dark it is mixed against.  accent: the visor.  ghost: 0 solid, else the
    alpha of a dash afterimage.

    *out* asks for a size other than the one the run is played at.  The bot is drawn
    four times over size whatever is asked for and scaled down to it, so a caller that
    wants it big says so here and gets it drawn big: blowing the 72x76 one up instead
    is scaling a thumbnail, and looks it.  Anything up to RUNNER_W * _SS is sharp.
    """
    big = pygame.Surface((RUNNER_W * _SS, RUNNER_H * _SS), pygame.SRCALPHA)
    rig = runner_joints(pose, frame)
    # The reference's palette: a near-black outline, a solid body, a lit top edge and a
    # shaded underside.  Note the outline is DARK -- the body carries the colour.
    outline = _mix(fill, (0, 0, 0), 0.5)
    body = _mix(fill, edge, 0.55)
    light = _mix(body, (255, 255, 255), 0.26)
    shade = _mix(body, fill, 0.42)
    far_body, far_light = _mix(body, fill, 0.42), _mix(body, fill, 0.22)

    def place(rect):
        """A part, scaled and sheared into the pose, in supersampled pixels."""
        x, y, w, h = (v * _LAYOUT for v in rect)
        y0, y1 = y * rig.tall - rig.hover, (y + h) * rig.tall - rig.hover
        lead = _SHEAR * rig.lean * (-(y0 + y1) / 2)
        x0, x1 = x * rig.wide + lead, (x + w) * rig.wide + lead
        return pygame.Rect((RUNNER_AX + x0) * _SS, (RUNNER_AY + y0) * _SS,
                           max(2, (x1 - x0) * _SS), max(2, (y1 - y0) * _SS))

    def slab(rect, fills, radius=3, lit=True):
        """One chunky part: a dark outline, a solid fill, a lit top and a shaded foot."""
        box = place(rect)
        body_c, light_c = fills
        grow = box.inflate(int(2.2 * _SS), int(2.2 * _SS))
        pygame.draw.rect(big, outline, grow, border_radius=int((radius + 1.2) * _SS))
        pygame.draw.rect(big, body_c, box, border_radius=int(radius * _SS))
        if lit and box.height > 5 * _SS:
            top = pygame.Rect(box.x, box.y, box.width, int(box.height * 0.3))
            pygame.draw.rect(big, light_c, top, border_radius=int(radius * _SS))
            foot = pygame.Rect(box.x, box.bottom - int(box.height * 0.22),
                               box.width, int(box.height * 0.22))
            pygame.draw.rect(big, shade, foot, border_radius=int(radius * _SS))
        return box

    def shift(rect, dy):
        return (rect[0], rect[1] + dy, rect[2], rect[3])

    # --- the far side, sunk back so the near side reads in front of it ----------------
    slab(_PAD_FAR, (far_body, far_light), 3)
    slab(shift(_ARM_FAR, rig.arm * 0.7), (far_body, far_light), 3)
    slab(shift(_LEG_FAR, rig.legs * 0.8), (far_body, far_light), 3)

    # --- the antenna, behind the head -------------------------------------------------
    (ax, ay), (bx, by) = _ANTENNA
    a = place((ax, ay, 0.6, 0.6)).center
    b = place((bx, by, 0.6, 0.6)).center
    pygame.draw.line(big, outline, a, b, int(2.6 * _SS))
    pygame.draw.line(big, body, a, b, int(1.2 * _SS))
    pygame.draw.circle(big, outline, b, int(2.6 * _SS))
    pygame.draw.circle(big, accent, b, int(1.5 * _SS))

    # --- the near side and the body ---------------------------------------------------
    slab(shift(_LEG_NEAR, rig.legs), (body, light), 3)
    slab(_NECK, (shade, shade), 2, lit=False)
    slab(_TORSO, (body, light), 4)
    # a plate line across the chest, the one piece of surface detail the size allows
    chest = place((-8, -24, 17, 2))
    pygame.draw.rect(big, shade, chest, border_radius=int(1.2 * _SS))
    slab(_PAD_NEAR, (body, light), 3)
    slab(shift(_ARM_NEAR, -rig.arm), (body, light), 3)

    # --- the head, its dark faceplate, and the visor that is the whole point ----------
    slab(shift(_HEAD, rig.head), (body, light), 4)
    face = place(shift(_FACE, rig.head))
    pygame.draw.rect(big, outline, face, border_radius=int(2.4 * _SS))
    visor = place(shift(_VISOR, rig.head))
    glow_box = visor.inflate(int(3.5 * _SS), int(3.5 * _SS))
    glow = pygame.Surface(glow_box.size, pygame.SRCALPHA)
    pygame.draw.rect(glow, tuple(int(c * 0.35 * rig.visor) for c in accent) + (255,),
                     glow.get_rect(), border_radius=int(3 * _SS))
    big.blit(glow, glow_box.topleft, special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.rect(big, accent, visor, border_radius=int(1.6 * _SS))
    # the pupil: a hot block sliding along the bar, so the bot is looking somewhere
    pupil = visor.copy()
    pupil.width = max(3, visor.width // 4)
    pupil.x = visor.x + int((visor.width - pupil.width) * (0.5 + 0.44 * rig.pupil))
    pygame.draw.rect(big, _mix(accent, (255, 255, 255), 0.55 + 0.45 * rig.visor), pupil,
                     border_radius=int(1.2 * _SS))

    # --- the thrust, last, so the landing gear is not drawn over it ------------------------------
    for dx, spread in ((-6.0, 1.0), (6.5, 1.15)):
        for step in range(7, 0, -1):
            k = step / 7
            # Scaled RGB, not alpha: BLEND_RGB_ADD adds the colour and ignores alpha.
            lit = (1 - k * 0.55) ** 1.4 * rig.thrust * 0.85
            r = (3.6 - 2.1 * k) * spread * _SS
            glow = pygame.Surface((int(r * 2) + 2, int(r * 2) + 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, tuple(int(c * lit) for c in accent) + (255,), (r, r), r)
            spot = place((dx, 0.5 + k * (2.0 + 4.0 * rig.thrust), 1, 1))
            big.blit(glow, (spot.centerx - r, spot.centery - r), special_flags=pygame.BLEND_RGB_ADD)

    surf = d.surface(out or (RUNNER_W, RUNNER_H), pygame.SRCALPHA)
    pygame.transform.smoothscale(big, pygame.Surface.get_size(surf), surf)
    surf.set_alpha(ghost or 255, pygame.RLEACCEL)
    return surf


def clear_caches():
    """Throw away the frames built at the old render scale."""
    phantom_frame.cache_clear()
    runner_frame.cache_clear()


d.on_scale_change(clear_caches)


def runner_pose(on_ground, vy, dashing, landing):
    """Which pose the runner is in."""
    if dashing:
        return 'dash'
    if not on_ground:
        return 'jump' if vy < -2 else 'fall'
    return 'land' if landing else 'run'
