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
# A figure made of solid, rounded shapes under one outline, so it reads as a person
# even filled in black -- the silhouette test character artists use -- and drawn at
# 4x then scaled down smoothly, so its edges are clean rather than stepped.
#
# The run is built the way games plant feet: each foot follows a path -- flat on the
# ground and sliding back exactly as fast as the ground does, then lifting, kicking
# up behind, driving the knee forward and reaching for the next step -- and the knee
# is solved from where the hip and foot are (two-bone IK).  So the planted foot never
# skates.  Over that: the animator's beats of contact, down, passing and up -- the
# body lowest just after a foot lands and highest in the flight between steps, both
# feet off the ground there -- arms swinging against the legs, and a lean into it.
# Angles are degrees from straight down, positive forward.

RUNNER_FRAMES = 16              # one full cycle: a step with each leg
_CYCLE_PX = 104                 # ground covered in a cycle: two steps, each about the runner's height
RUNNER_STRIDE_PX = _CYCLE_PX / RUNNER_FRAMES    # a frame per this many pixels run
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the feet sit on the sprite
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')

_SS = 4                         # drawn this many times larger, then scaled down
_THIGH, _SHIN = 11, 11
_UPPER_ARM, _FOREARM = 8, 8
_TORSO = 13                     # hip to shoulder
_NECK = 5                       # shoulder to the centre of the head
_HEAD_R = 7
_OUTLINE = 1.5
_FOOT = 5                       # ankle to toe
_SOLE = 2.4 + _OUTLINE          # the shoe's thickness under the ankle

# One leg's cycle, as a fraction p of it.  The foot is on the ground for the first
# _CONTACT of it, sliding from _PLANT_X ahead of the hip to _PLANT_X behind: that
# distance at ground speed, so it stays put in the world.  The rest is its swing,
# through these ankle positions (x forward of the hip, y up negative): toe-off, heel
# rising behind, heel kicked up, passing under the hip with the knee driven forward,
# knee high with the shin unfolding, reaching, and down onto the ground again.
_PLANT_X = 11
_CONTACT = 2 * _PLANT_X / _CYCLE_PX
_ANKLE_Y = -_SOLE                                    # an ankle on the ground
_SWING = ((_CONTACT, (-_PLANT_X, _ANKLE_Y)), (0.32, (-17, -10)), (0.45, (-12, -19)),
          (0.62, (2, -16)), (0.78, (13, -12)), (0.92, (14, -7)), (1.0, (_PLANT_X, _ANKLE_Y)))
_HIP_Y = -21.5                  # hip height through a stride...
_BOB = 1.8                      # ...lower by this just after each landing, higher in the flight
_ARM_SWING = 50                 # how far each upper arm swings either way

# Held poses: near leg, far leg, near arm, far arm (upper, lower), lean, and whether
# the pose is in the air (0) or has its feet on the ground (None)
_POSES = {
    'jump': ((70, -25), (15, -75), (115, 150), (-60, -15), 12, 0),        # knee driven up, arm thrown forward
    'fall': ((30, 10), (-20, -55), (110, 140), (-75, -40), 6, 0),         # reaching for the ground, arms out
    'dash': ((55, 20), (-60, -75), (-110, -85), (-95, -70), 34, 0),       # flat out, arms swept back
    'land': ((75, -45), (40, -80), (60, 110), (20, 80), 24, None),        # knees soaking the drop
}


def _limb(start, angle_deg, length):
    a = math.radians(angle_deg)
    return (start[0] + math.sin(a) * length, start[1] + math.cos(a) * length)


def _reach(leg):
    """How far below the hip this leg's foot reaches, sole and toe included."""
    upper, lower = leg[:2]
    ankle = _THIGH * math.cos(math.radians(upper)) + _SHIN * math.cos(math.radians(lower))
    toe = ankle + _FOOT * math.cos(math.radians(lower + 90))
    return max(ankle, toe) + _SOLE


def _catmull(p0, p1, p2, p3, t):
    return tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                 for a, b, c, d in zip(p0, p1, p2, p3, strict=True))


def _ankle_at(p):
    """Where one ankle is, relative to the hip's x and the ground, a fraction p into its cycle."""
    p %= 1.0
    if p < _CONTACT:                                    # planted: moving back with the ground
        return (_PLANT_X - 2 * _PLANT_X * p / _CONTACT, _ANKLE_Y), True
    keys = _SWING
    for i in range(len(keys) - 1):
        (p1, a), (p2, b) = keys[i], keys[i + 1]
        if p <= p2:
            before = keys[i - 1][1] if i > 0 else (-_PLANT_X - 4, _ANKLE_Y)
            after = keys[i + 2][1] if i + 2 < len(keys) else (_PLANT_X - 4, _ANKLE_Y)
            return _catmull(before, a, b, after, (p - p1) / (p2 - p1)), False
    return (_PLANT_X, _ANKLE_Y), True


def _solve_leg(hip, ankle):
    """Two-bone IK: the thigh and shin angles that put this ankle there, the knee bending forward."""
    vx, vy = ankle[0] - hip[0], ankle[1] - hip[1]
    d = min(math.hypot(vx, vy), _THIGH + _SHIN - 0.01)
    ux, uy = vx / d, vy / d
    along = (_THIGH ** 2 - _SHIN ** 2 + d * d) / (2 * d)
    out = math.sqrt(max(0.0, _THIGH ** 2 - along ** 2))
    px, py = (-uy, ux) if -uy > uy else (uy, -ux)       # the perpendicular pointing forward
    knee = (hip[0] + ux * along + px * out, hip[1] + uy * along + py * out)
    upper = math.degrees(math.atan2(knee[0] - hip[0], knee[1] - hip[1]))
    lower = math.degrees(math.atan2(ankle[0] - knee[0], ankle[1] - knee[1]))
    return upper, lower


def _run_joints(frame):
    p = (frame % RUNNER_FRAMES) / RUNNER_FRAMES
    # lowest a little after each foot lands (the down), highest in the flight between
    sink = math.cos(4 * math.pi * (p - _CONTACT * 0.6))
    hip = (0, _HIP_Y + _BOB * sink)
    legs = []
    for phase in (p, p + 0.5):                          # the far leg half a cycle behind
        ankle, planted = _ankle_at(phase)
        upper, lower = _solve_leg(hip, ankle)
        foot = 90 if planted else lower + 90            # flat on the ground, else square to the shin...
        if not planted and ankle[1] + _FOOT * math.cos(math.radians(foot)) > _ANKLE_Y:
            # ...but never through the ground: pushing off, the heel lifts and the toe pivots
            foot = math.degrees(math.acos(max(-1.0, min(1.0, (_ANKLE_Y - ankle[1]) / _FOOT))))
        legs.append((upper, lower, foot))
    # arms against the legs: the near arm furthest back as the near foot reaches forward,
    # swinging further back than forward, the hand coming up to the chest, not the face
    arms = []
    for phase in (p, p + 0.5):
        swing = -math.cos(2 * math.pi * (phase + 0.05))
        upper = swing * (_ARM_SWING * 0.8 if swing > 0 else _ARM_SWING * 1.1)
        arms.append((upper, upper + 85))
    lean = 14 + 1.5 * sink                              # leaning in hardest as the foot pushes
    return hip, legs, arms, lean


def runner_joints(pose, frame):
    """Hips, shoulders, head, and each limb's (upper, lower) angles, degrees from straight down."""
    if pose == 'run':
        hip, legs, arms, lean = _run_joints(frame)
        shoulder = _limb(hip, 180 + lean, _TORSO)
        head = _limb(shoulder, 180 + lean * 0.6, _NECK)
        return hip, shoulder, head, legs, arms, lean
    near, far, arm_near, arm_far, lean, air = _POSES[pose]
    legs, arms = [near, far], [arm_near, arm_far]
    if air is None:                         # the lower foot on the ground
        hip = (0, -(max(_reach(leg) for leg in legs) + (air or 0)))
    else:                                   # in the air: legs tucked under a hip at running height
        hip = (0, -22)
    shoulder = _limb(hip, 180 + lean, _TORSO)
    head = _limb(shoulder, 180 + lean * 0.6, _NECK)
    return hip, shoulder, head, legs, arms, lean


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


@functools.lru_cache(maxsize=256)
def runner_frame(edge, fill, accent, pose, frame=0, ghost=0):
    """The runner in one pose: solid shapes under a neon outline, the far limbs darker.

    Shared: do not draw on it.  edge: outline colour (the skin, or white while
    invincible).  fill: the suit.  accent: visor and scarf.  ghost: 0 solid, else
    the alpha of a dash afterimage.
    """
    big = pygame.Surface((RUNNER_W * _SS, RUNNER_H * _SS), pygame.SRCALPHA)
    big.fill((*edge, 0))            # transparent, but edge-coloured, so the scaled edge doesn't darken
    hip, shoulder, head, legs, arms, lean = runner_joints(pose, frame)

    def at(p):
        return ((RUNNER_AX + p[0]) * _SS, (RUNNER_AY + p[1]) * _SS)

    suit = _mix(fill, edge, 0.28)           # a mid-tone, so the figure is a solid shape
    suit_far = _mix(fill, edge, 0.12)
    edge_far = _mix(fill, edge, 0.55)
    o = _OUTLINE

    def leg_parts(angles, near):
        knee = _limb(hip, angles[0], _THIGH)
        ankle = _limb(knee, angles[1], _SHIN)
        foot = angles[2] if len(angles) > 2 else angles[1] + 90
        toe = _limb(ankle, foot, _FOOT)                # the foot points forward
        return [(hip, knee, 3.6), (knee, ankle, 3.0), (ankle, toe, 2.4 if near else 2.2)]

    def arm_parts(angles):
        elbow = _limb(shoulder, angles[0], _UPPER_ARM)
        hand = _limb(elbow, angles[1], _FOREARM)
        return [(shoulder, elbow, 2.6), (elbow, hand, 2.3)]

    def group(parts, fill_c, edge_c, tip=None):
        """Draw some parts as one shape: every outline first, then every fill."""
        for grow, colour in ((o, edge_c), (0, fill_c)):
            for a, b, r in parts:
                _capsule(big, colour, at(a), at(b), (r + grow) * _SS)
        if tip:                                     # a bright shoe or glove at the end of a limb
            a, b, r = tip
            _capsule(big, edge_c, at(a), at(b), r * _SS * 0.8)

    # The scarf, streaming back from the neck: the one thing that trails, so motion reads
    wave = math.sin(2 * math.pi * frame / RUNNER_FRAMES) * 2
    neck = _limb(shoulder, 180 + lean, 1)
    tail1 = (neck[0] - 9, neck[1] + 1 + wave * 0.5)
    tail2 = (neck[0] - 16, neck[1] + 3 - wave)
    for grow, colour in ((o * 0.8, _mix(accent, fill, 0.35)), (0, accent)):
        _capsule(big, colour, at(neck), at(tail1), (1.8 + grow) * _SS)
        _capsule(big, colour, at(tail1), at(tail2), (1.2 + grow) * _SS)

    # far side, darker, behind the body
    far_leg = leg_parts(legs[1], False)
    group(far_leg, suit_far, edge_far, far_leg[2])
    group(arm_parts(arms[1]), suit_far, edge_far)

    # the body: torso, a tapered shape broader at the chest, then the helmet
    chest = _limb(hip, 180 + lean, _TORSO * 0.62)
    torso = [(hip, chest, 4.2), (chest, shoulder, 5.0)]
    for grow, colour in ((o, edge), (0, suit)):
        for a, b, r in torso:
            _capsule(big, colour, at(a), at(b), (r + grow) * _SS)
        pygame.draw.circle(big, colour, at(head), (_HEAD_R + grow) * _SS)
    # a neon seam down the chest and a visor across the face, looking forward
    seam_top, seam_bottom = _limb(hip, 180 + lean, _TORSO - 2), _limb(hip, 180 + lean, 3)
    pygame.draw.line(big, accent, at((seam_top[0] + 2, seam_top[1])), at((seam_bottom[0] + 1, seam_bottom[1])), 2 * _SS)
    visor = [at((head[0] - 1, head[1] - 3)), at((head[0] + _HEAD_R + 0.5, head[1] - 3)),
             at((head[0] + _HEAD_R, head[1] + 1.5)), at((head[0] - 1, head[1] + 1.5))]
    pygame.draw.polygon(big, accent, visor)
    pygame.draw.circle(big, _mix(accent, (255, 255, 255), 0.6), at((head[0] + 4, head[1] - 1.5)), 1 * _SS)

    # near side, in front
    near_leg = leg_parts(legs[0], True)
    group(near_leg, suit, edge, near_leg[2])
    arm = arm_parts(arms[0])
    group(arm, suit, edge, (arm[1][1], arm[1][1], 2.6))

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
