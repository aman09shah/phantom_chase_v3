"""Pre-rendered sprites: shapes drawn once into frames, then only blitted.

The Phantom is a hooded, hunched thing with a tattered cloak, a clawed arm
reaching for the player and wisps trailing behind it.  Its outline is drawn
point by point, which is too slow to repeat 60 times a second in the browser
build, so each look (colour, animation frame, crouch) is drawn once, kept, and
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
    # in the browser build and changes no pixel.
    body.set_alpha(255, pygame.RLEACCEL)
    return body


# ---- the runner ----------------------------------------------------------------------------
#
# The player is a hovering droid core: one solid shape, one bright feature, no limbs.
#
# Three attempts at a body failed here -- a bipedal run cycle, a rider on a wheel, a
# rider on a board -- and measuring them said why.  The last one drew 940 lit pixels
# of which 57% were bright outline: a tangle of thin edges with no solid middle.  The
# Phantom, beside it, draws 1642 with only 30% edge -- one mass, one rim, two hot
# eyes -- which is exactly why it reads at speed and the player did not.  A figure
# made of a head, a torso, two arms and two legs needs ten outlines to describe it,
# and at this size ten outlines is a scribble.
#
# So the rules here are the ones that test would have caught from the start:
#   * the silhouette has to read filled in one flat colour.  No detail rescues a
#     shape that fails that, and everything below was checked against it.
#   * mostly mass, not edge.  The interior carries a solid mid-tone instead of the
#     near-black the rest of the art uses, so the player is a shape, not a ring.
#   * one focal feature.  The Phantom has two burning eyes; this has a single visor
#     band with a pupil that tracks along it.  Machine against ghost.
#   * it is round, and the Phantom is a ragged wedge.  Shape language is doing real
#     work: rounded forms read as the protagonist, angular ones as the threat.
#
# Having no limbs is what makes it animate well.  A solid shape can squash and
# stretch, and squash and stretch reads at any size -- landing flattens it, a jump
# draws it tall, a dash smears it into a streak.  A run cycle could never do that.
#
# Coordinates are relative to the road under the core: x forward, y up negative.

RUNNER_FRAMES = 16              # one hover cycle
_CYCLE_PX = 104                 # ground covered in a cycle
RUNNER_STRIDE_PX = _CYCLE_PX / RUNNER_FRAMES    # a frame per this many pixels travelled
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the road is
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')

_SS = 4                         # drawn this many times larger, then scaled down
_CORE_W, _CORE_H = 17.5, 19.5   # the core at rest, as half-width and half-height
_VISOR_Y = -0.34                # where the band sits, as a fraction of the core's height
_VISOR_SPAN = 0.56              # ...and how far across it runs, so it stays inside the hull

# Each pose: how wide, how tall, how far it leans, and how high it rides.  Width and
# height trade against each other so the core keeps its mass -- squashing something
# flat without spreading it reads as the sprite shrinking, not as weight landing.
_POSES = {
    #        wide  tall  lean  hover
    'run':  (1.00, 1.00,   7,   9.0),
    'jump': (0.86, 1.12,  13,   7.0),      # drawn tall, thrust hard
    'fall': (1.06, 0.94,  -7,   8.5),      # heavy, nose tipped back
    'dash': (1.20, 0.83,  21,   7.0),      # smeared into a streak
    'land': (1.22, 0.79,   3,   4.5),      # flattened, riding low
}


# The profile, in units of the core's half-width and half-height, facing forward.  An
# ellipse failed the silhouette test outright -- filled flat it was a potato, with no
# front, no back and nothing to recognise.  What gives this one a face is the brow
# jutting out over a notch: the eye reads that notch as the socket the visor sits in,
# so the shape is looking somewhere.  The back is swept and tapered so it cannot be
# mistaken for the front, and the chin narrows to the thruster.
_PROFILE = (
    (-0.44, -0.98), (0.48, -0.98),                  # a flat top: nothing grown reads like this
    (0.92, -0.54),                                  # the front shoulder, cut hard
    (0.92, 0.24),                                   # ...and a long straight face under it
    (0.46, 0.80),
    (0.06, 1.00),                                   # the nozzle it rides on
    (-0.42, 0.76),
    (-0.88, 0.24),
    (-0.92, -0.52),
)
# One big swept fin off the back.  Earlier passes hung two small ones there and they
# read as bumps; a single bold shape is what makes the back unmistakably the back.
_FIN = ((-0.84, -0.86), (-1.52, -0.56), (-0.84, -0.22))


def _shear(y, tall, lean):
    """How far forward a point at height *y* is carried by the lean."""
    return 0.17 * lean * (-y / (_CORE_H * tall))


def _core_outline(wide, tall, lean):
    """The silhouette, scaled and sheared: one closed shape, solid inside."""
    out = []
    for nx, ny in _PROFILE:
        y = ny * _CORE_H * tall
        out.append((nx * _CORE_W * wide + _shear(y, tall, lean), y))
    return out


RunnerRig = collections.namedtuple(
    'RunnerRig', 'centre wide tall lean hover visor pupil thrust ring band eye')


def _micro(frame):
    """The secondary motion, periodic over the 16 baked frames so it costs nothing live."""
    tw = 2 * math.pi * (frame % RUNNER_FRAMES) / RUNNER_FRAMES
    return {
        'bob': math.sin(tw) * 1.7,                              # riding its own cushion
        'lean': math.sin(2 * tw + 1.1) * 2.4,                   # nosing into the road
        'breathe': 0.035 * math.sin(2 * tw),                    # the shell working
        'pupil': math.sin(tw),                                  # the eye tracking the street
        'visor': 0.45 + 0.55 * (0.5 + 0.5 * math.sin(3 * tw)),  # ...and burning as it goes
        'thrust': 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2 * tw)),
        'ring': tw,                                             # the gyro ring turning
    }


def runner_joints(pose, frame=0):
    """The core's shape and where its one feature is looking, relative to the road."""
    wide, tall, lean0, hover = _POSES[pose]
    m = _micro(frame)
    hover += m['bob']
    wide, tall = wide * (1 - m['breathe']), tall * (1 + m['breathe'])
    lean = lean0 + m['lean']
    centre = (0.0, -(hover + _CORE_H * tall))
    # Where the visor band runs, and where its pupil is on it -- both relative to the
    # road, so the live glow the player draws over the sprite can find the eye without
    # knowing anything about how the hull is built.
    band_y = _CORE_H * tall * _VISOR_Y
    half = _CORE_W * wide * _VISOR_SPAN
    shear = _shear(band_y, tall, lean)
    band = ((centre[0] - half + shear, centre[1] + band_y),
            (centre[0] + half + shear, centre[1] + band_y))
    eye = (centre[0] + shear + half * (0.3 + 0.5 * m['pupil']), centre[1] + band_y)
    return RunnerRig(centre, wide, tall, lean, hover,
                     m['visor'], m['pupil'], m['thrust'], m['ring'], band, eye)


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b, strict=True))


def _capsule(surf, colour, a, b, r):
    """A thick rounded stroke from a to b."""
    pygame.draw.circle(surf, colour, a, r)
    pygame.draw.circle(surf, colour, b, r)
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    if n:
        ox, oy = -dy / n * r, dx / n * r
        pygame.draw.polygon(surf, colour, [(a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy),
                                           (b[0] - ox, b[1] - oy), (a[0] - ox, a[1] - oy)])


@functools.lru_cache(maxsize=384)
def runner_frame(edge, fill, accent, pose, frame=0, ghost=0):
    """The core in one pose: a solid shape, a bright rim, and one visor band.

    Shared: do not draw on it.  edge: the rim (the hull, or white while invincible).
    fill: the shell.  accent: the visor and the thrust.  ghost: 0 solid, else the
    alpha of a dash afterimage.
    """
    big = pygame.Surface((RUNNER_W * _SS, RUNNER_H * _SS), pygame.SRCALPHA)
    big.fill((*edge, 0))            # transparent, but edge-coloured, so the scaled edge doesn't darken
    rig = runner_joints(pose, frame)
    cx, cy = rig.centre
    # A solid mid-tone, not the near-black the rest of the art fills with.  The player
    # is the smallest thing that has to be found instantly, so it is a mass, not a ring.
    shell = _mix(fill, edge, 0.42)
    deep = _mix(fill, edge, 0.20)

    def at(p):
        return ((RUNNER_AX + cx + p[0]) * _SS, (RUNNER_AY + cy + p[1]) * _SS)

    # --- the shell: one closed shape, drawn rim first then filled --------------------
    shape = _core_outline(rig.wide, rig.tall, rig.lean)
    pygame.draw.polygon(big, edge, [at(p) for p in shape])
    inner = [(x * 0.90, y * 0.90) for x, y in _core_outline(rig.wide, rig.tall, rig.lean)]
    pygame.draw.polygon(big, shell, [at(p) for p in inner])
    # The gyro ring lives INSIDE the hull: a turning detail on the shell rather than
    # something sticking out of the silhouette, where it read as a stalk on a fruit.
    ring_r = _CORE_W * rig.wide * 0.52
    ring = pygame.Rect(at((-ring_r, -ring_r - _CORE_H * rig.tall * 0.30)),
                       (ring_r * 2 * _SS, ring_r * 2 * _SS))
    for sweep, width, colour in ((2.3, 1.5, deep), (0.9, 1.5, _mix(accent, shell, 0.45))):
        pygame.draw.arc(big, colour, ring, rig.ring, rig.ring + sweep, int(width * _SS))

    # --- the thrust, drawn AFTER the hull so it is not painted over ---------------------------------
    for i, (dx, spread) in enumerate(((0.6, 1.15), (-5.0, 0.7))):
        heat = rig.thrust * (1.0 if i == 0 else 0.7)
        mouth = (dx + _shear(_CORE_H * rig.tall * 0.94, rig.tall, rig.lean),
                 _CORE_H * rig.tall * 0.94)
        for step in range(9, 0, -1):
            k = step / 9
            lit = (1 - k * 0.55) ** 1.6 * heat * 0.6
            r = (4.0 - 2.4 * k) * spread * _SS
            glow = pygame.Surface((int(r * 2) + 2, int(r * 2) + 2), pygame.SRCALPHA)
            # Scaled RGB, not alpha: BLEND_RGB_ADD adds the colour and ignores alpha.
            pygame.draw.circle(glow, tuple(int(c * lit) for c in accent) + (255,), (r, r), r)
            spot = at((mouth[0] - k * 2.6, mouth[1] + k * (3.5 + 5.5 * heat)))
            big.blit(glow, (spot[0] - r, spot[1] - r), special_flags=pygame.BLEND_RGB_ADD)

    # --- the fin, mounted ON the back of the hull -------------------------------------
    # Drawn after the hull, not under it: under it the hull painted over the fin's
    # middle and all that survived were its two ends, which read as a pair of prongs.
    fin = []
    for nx, ny in _FIN:
        y = ny * _CORE_H * rig.tall
        fin.append((nx * _CORE_W * rig.wide + _shear(y, rig.tall, rig.lean), y))
    pygame.draw.polygon(big, edge, [at(q) for q in fin])
    centroid = (sum(q[0] for q in fin) / 3, sum(q[1] for q in fin) / 3)
    pygame.draw.polygon(big, _mix(fill, edge, 0.34),
                        [at((centroid[0] + (x - centroid[0]) * 0.72,
                             centroid[1] + (y - centroid[1]) * 0.72)) for x, y in fin])

    # --- the visor: the one bright feature, with a pupil tracking along it -----------
    left = (rig.band[0][0] - cx, rig.band[0][1] - cy)
    right = (rig.band[1][0] - cx, rig.band[1][1] - cy)
    _capsule(big, _mix(accent, fill, 0.55), at(left), at(right), 3.1 * _SS)
    _capsule(big, accent, at(left), at(right), 2.1 * _SS)
    pupil = (rig.eye[0] - cx, rig.eye[1] - cy)
    glow_r = 3.0 * _SS
    hot = pygame.Surface((int(glow_r * 2) + 2, int(glow_r * 2) + 2), pygame.SRCALPHA)
    pygame.draw.circle(hot, tuple(int(c * 0.55 * rig.visor) for c in accent) + (255,),
                       (glow_r, glow_r), glow_r)
    spot = at(pupil)
    big.blit(hot, (spot[0] - glow_r, spot[1] - glow_r), special_flags=pygame.BLEND_RGB_ADD)
    pygame.draw.circle(big, _mix(accent, (255, 255, 255), 0.55 + 0.45 * rig.visor),
                       at(pupil), 1.7 * _SS)

    surf = d.surface((RUNNER_W, RUNNER_H), pygame.SRCALPHA)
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
