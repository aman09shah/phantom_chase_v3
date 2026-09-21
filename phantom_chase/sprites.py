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
# The player is a courier on a single wheel.  This is a deliberate replacement for the
# bipedal run cycle that used to live here: a run cycle is the one animation every
# viewer has ground truth for, and at 72x76 in thin neon line art it reads as two
# scribbling sticks no matter how correct the IK is.  The Phantom works because its
# locomotion IS its design -- a floating hem has no ground truth to fail against -- so
# the player gets the same treatment from the other direction: a machine whose motion
# is one spinning circle.  Machine against ghost, wheel against float.
#
# Three rules hold the drawing together:
#   * the wheel rolls without slipping, exactly as the planted foot used to: one full
#     turn per cycle, and the cycle is the wheel's own circumference,
#   * ONE asymmetric mark on the tyre, because a symmetric pattern tells the eye
#     nothing about which way it is turning (the trick BB-8's panels exist for), and
#   * the wheel is drawn BETWEEN the legs -- far leg, wheel, near leg -- so the rider
#     straddles it instead of being pasted on top of it.
#
# Coordinates are relative to the wheel's contact patch: x forward, y up negative.
# Angles are degrees from straight down; the torso tilts on 180 - lean, so a bigger
# lean puts the shoulders further AHEAD of the hips.

RUNNER_FRAMES = 16              # one full turn of the wheel
_WHEEL_R = 16                   # ...which is this big
_CYCLE_PX = 2 * math.pi * _WHEEL_R          # so the tyre never skates on the road
RUNNER_STRIDE_PX = _CYCLE_PX / RUNNER_FRAMES    # a frame per this many pixels travelled
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the wheel touches the road
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')

_SS = 4                         # drawn this many times larger, then scaled down
_THIGH, _SHIN = 10, 10
_UPPER_ARM, _FOREARM = 7.5, 7.5
_TORSO = 12                     # hip to shoulder
_NECK = 4.2                     # shoulder to the centre of the head
_HEAD_R = 6.4
_OUTLINE = 1.5

# Each pose: how high the seat rides above the axle, the lean, where the two foot pegs
# sit relative to the axle, and where the bars are.  Nothing here is a cycle -- every
# pose is one held shape, and the animation is the wheel plus the secondary motion below.
_POSES = {
    # seat, lean, near peg, far peg, bar (forward, up)
    'run':  (13, 42, (10, -5), (7, -7), (14, 10)),      # knees up in front, folded over the bars
    'jump': (11, 30, (7, -10), (5, -12), (13, 13)),     # knees snapped up, body pulled upright
    'fall': (13, 36, (12, -2), (9, -4), (14, 10)),      # legs reaching out for the road again
    'dash': (10, 58, (9, -7), (6, -9), (16, 7)),        # flat over the bars, as low as it goes
    'land': (9, 34, (8, -9), (5, -11), (13, 11)),       # suspension bottomed out, knees soaking it
}


def _limb(start, angle_deg, length):
    a = math.radians(angle_deg)
    return (start[0] + math.sin(a) * length, start[1] + math.cos(a) * length)


def _bend(a, b, upper, lower, forward=True):
    """Two-bone IK: the joint between a and b, bent toward the front or the back."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    dist = min(math.hypot(vx, vy), upper + lower - 0.01) or 0.01
    ux, uy = vx / dist, vy / dist
    along = (upper ** 2 - lower ** 2 + dist * dist) / (2 * dist)
    out = math.sqrt(max(0.0, upper ** 2 - along ** 2))
    px, py = -uy, ux
    if (px > 0) != forward:
        px, py = -px, -py
    return (a[0] + ux * along + px * out, a[1] + uy * along + py * out)


def _micro(frame):
    """The secondary motion: everything that makes it look alive rather than dragged.

    All of it is periodic over the 16 baked frames, so it costs nothing at run time --
    the frames are built once and blitted from then on, exactly as the old cycle was.
    """
    tw = 2 * math.pi * (frame % RUNNER_FRAMES) / RUNNER_FRAMES
    return {
        'spin': tw,                                             # the wheel itself
        'squat': math.sin(2 * tw) * 0.9,                        # suspension, twice a turn
        'sway': math.cos(tw) * 0.6,                             # weight rocking fore and aft
        'lean': math.sin(2 * tw + 1.1) * 2.6,                   # the body answering the road
        'visor': 0.3 + 0.5 * (0.5 + 0.5 * math.sin(3 * tw)),    # the visor sweeping the street
        'glow': 0.5 + 0.5 * (0.5 + 0.5 * math.sin(2 * tw)),     # the hub motor pulsing
        'grip': math.sin(2 * tw + 0.6) * 1.3,                   # hands working the bars
        'peg': math.sin(2 * tw + 2.0) * 0.8,                    # pegs riding the bumps
    }


RunnerRig = collections.namedtuple(
    'RunnerRig', 'hub hip shoulder head grip peg_near peg_far lean spin glow visor')


def runner_joints(pose, frame=0):
    """Where every part of the courier is, in coordinates relative to the contact patch."""
    seat, lean0, pn, pf, (bar_f, bar_u) = _POSES[pose]
    m = _micro(frame)
    hub = (0.0, -_WHEEL_R - 1 + m['squat'] * 0.35)
    hip = (m['sway'] - 4, hub[1] - seat + m['squat'])
    lean = lean0 + m['lean']
    shoulder = _limb(hip, 180 - lean, _TORSO)
    head = _limb(shoulder, 180 - lean * 0.45, _NECK)
    grip = (hub[0] + bar_f, hub[1] - bar_u + m['squat'] + m['grip'])
    return RunnerRig(hub, hip, shoulder, head, grip,
                     (hub[0] + pn[0], hub[1] + pn[1] + m['peg']),
                     (hub[0] + pf[0], hub[1] + pf[1] - m['peg']),
                     lean, m['spin'], m['glow'], m['visor'])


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


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b, strict=True))


@functools.lru_cache(maxsize=384)
def runner_frame(edge, fill, accent, pose, frame=0, ghost=0):
    """The courier in one pose: solid shapes under a neon outline, the far side darker.

    Shared: do not draw on it.  edge: outline colour (the paint, or white while
    invincible).  fill: the body.  accent: visor, hub and the tyre's mark.  ghost: 0
    solid, else the alpha of a dash afterimage.
    """
    big = pygame.Surface((RUNNER_W * _SS, RUNNER_H * _SS), pygame.SRCALPHA)
    big.fill((*edge, 0))            # transparent, but edge-coloured, so the scaled edge doesn't darken
    rig = runner_joints(pose, frame)
    suit = _mix(fill, edge, 0.28)
    far_edge, far_fill = _mix(fill, edge, 0.26), _mix(fill, edge, 0.05)
    o = _OUTLINE

    def at(p):
        return ((RUNNER_AX + p[0]) * _SS, (RUNNER_AY + p[1]) * _SS)

    def leg(peg, near):
        c_e, c_f = (edge, suit) if near else (far_edge, far_fill)
        knee = _bend(rig.hip, peg, _THIGH, _SHIN, forward=True)
        for grow, colour in ((o if near else o * 0.75, c_e), (0, c_f)):
            _capsule(big, colour, at(rig.hip), at(knee), (2.9 + grow) * _SS)
            _capsule(big, colour, at(knee), at(peg), (2.3 + grow) * _SS)
            if near:                                # only the near boot gets a sole
                _capsule(big, colour, at((peg[0] - 3.4, peg[1] + 0.8)),
                         at((peg[0] + 1.8, peg[1] + 0.8)), (1.7 + grow) * _SS)

    def arm(near):
        c_e, c_f = (edge, suit) if near else (far_edge, far_fill)
        grip = rig.grip if near else (rig.grip[0] - 3.5, rig.grip[1] + 1.5)
        elbow = _bend(rig.shoulder, grip, _UPPER_ARM, _FOREARM, forward=False)
        for grow, colour in ((o if near else o * 0.75, c_e), (0, c_f)):
            _capsule(big, colour, at(rig.shoulder), at(elbow), (2.4 + grow) * _SS)
            _capsule(big, colour, at(elbow), at(grip), (2.1 + grow) * _SS)

    # --- behind the wheel: the far leg, and nothing else.  A second arm back there is
    # --- pure noise at this size; one arm on the bars is enough to read as holding on.
    leg(rig.peg_far, False)

    # --- the wheel: a bright rim, a hole you can see the city through, and one mark ---
    pygame.draw.circle(big, edge, at(rig.hub), (_WHEEL_R + 1.4) * _SS)
    pygame.draw.circle(big, _mix(fill, edge, 0.10), at(rig.hub), _WHEEL_R * _SS)
    pygame.draw.circle(big, (6, 6, 14), at(rig.hub), (_WHEEL_R - 3.4) * _SS)
    for k, (length, width, colour) in enumerate(((_WHEEL_R - 1.2, 2.1, accent),
                                                 (_WHEEL_R - 5.5, 1.3, _mix(accent, fill, 0.55)))):
        ang = rig.spin + k * 2.3        # the two marks unequal and out of step, on purpose
        tip = (rig.hub[0] + math.sin(ang) * length, rig.hub[1] + math.cos(ang) * length)
        _capsule(big, colour, at(rig.hub), at(tip), width * _SS)

    # --- the frame hung off the axle: a seat post and a stem out to the bars ---
    for grow, colour in ((o, edge), (0, suit)):
        _capsule(big, colour, at((rig.hub[0] - 1.5, rig.hub[1] + 1)),
                 at((rig.hip[0], rig.hip[1] + 2)), (2.1 + grow) * _SS)
        _capsule(big, colour, at((rig.hub[0] + 2, rig.hub[1] - 1)), at(rig.grip), (1.7 + grow) * _SS)
    pygame.draw.circle(big, edge, at(rig.hub), 3.6 * _SS)
    pygame.draw.circle(big, suit, at(rig.hub), 2.2 * _SS)
    pygame.draw.circle(big, _mix(accent, suit, 1 - rig.glow), at(rig.hub), 1.1 * _SS)

    # --- in front of the wheel: the body, then the near leg and the near arm over it ---
    chest = _limb(rig.hip, 180 - rig.lean, 8)
    for grow, colour in ((o + 0.2, edge), (0, suit)):
        _capsule(big, colour, at(rig.hip), at(chest), (3.6 + grow) * _SS)
        _capsule(big, colour, at(chest), at(rig.shoulder), (5.4 + grow) * _SS)
        pygame.draw.circle(big, colour, at(rig.head), (_HEAD_R + grow) * _SS)
    pygame.draw.line(big, accent, at(_limb(rig.hip, 180 - rig.lean, 10.5)),
                     at(_limb(rig.hip, 180 - rig.lean, 3)), 2 * _SS)
    # the visor, swept back along the lean, so the helmet points where it is going
    fx, fy = math.sin(math.radians(90 - rig.lean)), math.cos(math.radians(90 - rig.lean))
    ux, uy = math.sin(math.radians(180 - rig.lean)), math.cos(math.radians(180 - rig.lean))

    def face(forward, up):
        return (rig.head[0] + fx * forward + ux * up, rig.head[1] + fy * forward + uy * up)

    pygame.draw.polygon(big, accent, [at(face(-1.4, 2.8)), at(face(6.8, 2.2)),
                                      at(face(6.4, -2.2)), at(face(-1.4, -2.2))])
    pygame.draw.circle(big, _mix(accent, (255, 255, 255), rig.visor),
                       at(face(3.2 + rig.visor * 1.5, 0.3)), 1.3 * _SS)
    leg(rig.peg_near, True)
    arm(True)
    pygame.draw.circle(big, accent, at(rig.grip), 1.7 * _SS)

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
