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
    ramp = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    h = surf.get_height()
    for y in range(h):
        v = int(255 * (top + (bottom - top) * y / (h - 1)))
        pygame.draw.line(ramp, (v, v, v, 255), (0, y), (surf.get_width(), y))
    surf.blit(ramp, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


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

    body = pygame.Surface((SPRITE_W, SPRITE_H), pygame.SRCALPHA)
    body_a = 28 if ghost else 255
    edge_a = ghost if ghost else 255

    # Wisps first, so the cloak covers their roots.
    for x, y, r, fade in _wisps(phase):
        a = int((60 if ghost else 150) * fade)
        pygame.draw.circle(body, (*edge, a), at((x, y)), max(1, round(r * sy)))

    outline = [at(p) for p in _outline(phase)]
    arm, _hand, claws = _arm(phase)
    arm = [at(p) for p in arm]
    if not ghost:
        # A neon halo, so the silhouette reads against the night skyline in any mode.
        for width, a in ((9, 40), (5, 80)):
            for shape in (outline, arm):
                pygame.draw.polygon(body, (*edge, a), shape, width)
    pygame.draw.polygon(body, (*fill, body_a), outline)
    pygame.draw.polygon(body, (*fill, body_a), arm)
    if not ghost:
        _shade(body, 1.0, 0.6)              # darker toward the hem

    # The hood opening: a void the eyes burn out of.
    fw, fh = FACE_SIZE[0] * sx, FACE_SIZE[1] * sy
    fx, fy = at(FACE_CENTRE)
    pygame.draw.ellipse(body, (*VOID, 200 if ghost else 255), (fx - fw / 2, fy - fh / 2, fw, fh))

    # Neon edge and claws, the look it shares with everything else in the city.
    pygame.draw.polygon(body, (*edge, edge_a), outline, 2)
    pygame.draw.polygon(body, (*edge, edge_a), arm, 2)
    for claw in claws:
        pygame.draw.lines(body, (*edge, edge_a), False, [at(p) for p in claw], 2)
    if not ghost:
        for y in (-16, -10):                 # faint circuit ribs, like the runner's
            pygame.draw.line(body, (*edge, 70), at((-13, y)), at((8, y)), 1)

    if flip:
        body = pygame.transform.flip(body, True, False)
    # Static from here on: run-length encoding makes the blit much cheaper
    # in the browser build and changes no pixel.
    body.set_alpha(255, pygame.RLEACCEL)
    return body


# ---- the runner ----------------------------------------------------------------------------

RUNNER_FRAMES = 8               # one stride
RUNNER_STRIDE_PX = 13           # a frame per this many pixels run: the feet keep pace with the ground
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the feet sit on the sprite
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')


def _limb(start, angle_deg, length):
    a = math.radians(angle_deg)
    return (start[0] + math.sin(a) * length, start[1] + math.cos(a) * length)


def runner_joints(pose, frame):
    """Hips, shoulders, head, and each limb's (upper, lower) angles, degrees from straight down."""
    phase = 2 * math.pi * frame / RUNNER_FRAMES
    lean, crouch = 8, 0
    if pose == 'run':
        swing = 38 * math.sin(phase)
        legs = [(swing, swing - 55 * max(0.0, math.sin(phase + math.pi / 2)) - 10),
                (-swing, -swing - 55 * max(0.0, math.sin(phase - math.pi / 2)) - 10)]
        arms = [(-swing * 0.9, -swing * 0.9 + 70), (swing * 0.9, swing * 0.9 + 70)]
        bob = 2 * abs(math.cos(phase))
    elif pose == 'jump':                          # rising: knees up, arms thrown up
        legs, arms, bob = [(60, -40), (25, -70)], [(150, 175), (125, 150)], 0
    elif pose == 'fall':                          # coming down: legs reaching, arms out
        legs, arms, bob = [(20, 5), (-15, -5)], [(100, 120), (70, 95)], 0
    elif pose == 'dash':                          # flat out: a hard lean, legs trailing
        legs, arms, bob, lean = [(-50, -75), (15, -60)], [(-60, -40), (60, 80)], 0, 32
    else:                                         # landing: knees bent, arms down
        legs, arms, bob, crouch = [(40, -60), (-10, -70)], [(30, 60), (-20, 20)], 0, 3
    hip = (0, -22 + crouch - bob)
    shoulder = _limb(hip, 180 + lean, 13)
    head = _limb(shoulder, 180 + lean * 0.7, 8)
    return hip, shoulder, head, legs, arms, lean


@functools.lru_cache(maxsize=256)
def runner_frame(edge, fill, accent, pose, frame=0, ghost=0):
    """The runner in one pose: a neon-outlined figure, the far limbs darker.  Shared: do not draw on it.

    edge: outline colour (the skin, or white while invincible).  fill: body colour.
    accent: the visor.  ghost: 0 solid, else the alpha of a dash afterimage.
    """
    surf = pygame.Surface((RUNNER_W, RUNNER_H), pygame.SRCALPHA)
    hip, shoulder, head, legs, arms, _lean = runner_joints(pose, frame)

    def at(p):
        return (RUNNER_AX + p[0], RUNNER_AY + p[1])

    far = tuple(c // 2 for c in edge)
    alpha = ghost or 255

    def limb(start, upper, lower, length, colour, width):
        knee = _limb(start, upper, length)
        foot = _limb(knee, lower, length)
        for w, c in ((width + 3, colour), (width, fill)):
            pygame.draw.line(surf, (*c, alpha), at(start), at(knee), w)
            pygame.draw.line(surf, (*c, alpha), at(knee), at(foot), w)
            pygame.draw.circle(surf, (*c, alpha), at(knee), w // 2)
        return foot

    # the far leg and arm first, darker, so the near ones read in front
    limb(hip, *legs[1], 11, far, 6)
    limb(shoulder, *arms[1], 8, far, 5)
    # torso: broad shoulders to narrower hips
    sx, sy = shoulder
    hx, hy = hip
    torso = [at((sx - 8, sy - 1)), at((sx + 8, sy - 1)), at((hx + 6, hy + 1)), at((hx - 6, hy + 1))]
    pygame.draw.polygon(surf, (*fill, alpha), torso)
    pygame.draw.polygon(surf, (*edge, alpha), torso, 2)
    pygame.draw.line(surf, (*accent, alpha), at((sx - 3, sy + 4)), at((hx - 2, hy - 3)), 2)   # a neon seam
    limb(hip, *legs[0], 11, edge, 6)
    # helmet and visor
    pygame.draw.circle(surf, (*fill, alpha), at(head), 8)
    pygame.draw.circle(surf, (*edge, alpha), at(head), 8, 2)
    visor = pygame.Rect(0, 0, 10, 5)
    visor.center = at((head[0] + 3, head[1] - 1))
    pygame.draw.rect(surf, (*accent, alpha), visor, border_radius=2)
    limb(shoulder, *arms[0], 8, edge, 5)
    surf.set_alpha(255, pygame.RLEACCEL)
    return surf


def runner_pose(on_ground, vy, dashing, landing):
    """Which pose the runner is in."""
    if dashing:
        return 'dash'
    if not on_ground:
        return 'jump' if vy < -2 else 'fall'
    return 'land' if landing else 'run'
