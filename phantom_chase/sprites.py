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
# The player rides a hoverboard.  This replaced a bipedal run cycle, and then a
# one-wheeler, for the same reason both failed: a run cycle is the one animation
# every viewer has ground truth for, and at 72x76 in thin neon line art it reads as
# two scribbling sticks however correct the IK underneath it is -- while a rider
# folded over a big wheel reads as sitting on it rather than riding it.
#
# The board solves both.  The legs stop cycling and become a stance, which is the
# thing that was cheap; the silhouette becomes a standing figure over one thin
# horizontal bar, which is unmistakable at any size; and the rider keeps a free hand,
# so the blaster has somewhere to come from.  Against the Phantom it still reads as
# machine against ghost: the board holds a hard, level line, the cloak has none.
#
# Three rules hold the drawing together:
#   * there is always visible daylight under the board.  A board resting on the road
#     is a skateboard; the gap, and the glow filling it, is the whole hover read.
#   * the board bobs more than the rider does.  Knees eat most of the travel, which
#     is what suspension looks like -- move the two together and it reads as the
#     sprite being dragged up and down rather than as something being ridden.
#   * the leading arm stays out front.  It is the shooting arm, and a held gesture
#     reads as intent where a swinging arm reads as noise.
#
# Coordinates are relative to the road under the board: x forward, y up negative.
# Angles are degrees from straight down; the torso tilts on 180 - lean, so a bigger
# lean puts the shoulders further AHEAD of the hips.

RUNNER_FRAMES = 16              # one hover cycle
_CYCLE_PX = 104                 # ground covered in a cycle
RUNNER_STRIDE_PX = _CYCLE_PX / RUNNER_FRAMES    # a frame per this many pixels travelled
RUNNER_W, RUNNER_H = 72, 76
RUNNER_AX, RUNNER_AY = 36, 70   # where the road is
RUNNER_POSES = ('run', 'jump', 'fall', 'dash', 'land')

_SS = 4                         # drawn this many times larger, then scaled down
_THIGH, _SHIN = 10, 10
_UPPER_ARM, _FOREARM = 7.5, 7.5
_TORSO = 12.5                   # hip to shoulder
_NECK = 5.2                     # shoulder to the centre of the head
_HEAD_R = 5.8
_OUTLINE = 1.5
_BOARD_BACK, _BOARD_FRONT = -18.0, 16.0     # the deck, before its kicked nose and tail
_KNEE_ABSORB = 0.7              # how much of the board's travel the knees eat

# Each pose: ride height, how high the hips sit above the deck, the lean, where the two
# feet stand, where the leading hand is held, and the board's pitch (nose up positive).
# Nothing here is a cycle -- every pose is one held shape, and the animation is the
# hover, the jets and the secondary motion in _micro below.
_POSES = {
    #        hover  hip   lean  back foot  front foot  hand        pitch
    'run':  (7.0,   15.0,  24,  -10.0,      9.0,       (17, 20),    2.0),
    'jump': (8.5,   12.5,  14,   -8.0,      7.0,       (14, 27),  -11.0),   # board snapped nose-up
    'fall': (7.0,   15.5,  28,  -11.0,     10.0,       (18, 16),    9.0),   # nose down, reaching
    'dash': (5.5,   11.5,  52,   -9.5,      8.5,       (21, 13),    0.0),   # flat out, as low as it goes
    'land': (4.5,    9.5,  30,   -9.0,      8.0,       (15, 15),    1.0),   # knees soaking the drop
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
    """The secondary motion: everything that makes it look ridden rather than dragged.

    All of it is periodic over the 16 baked frames, so it costs nothing at run time --
    the frames are built once and blitted from then on.
    """
    tw = 2 * math.pi * (frame % RUNNER_FRAMES) / RUNNER_FRAMES
    return {
        'bob': math.sin(tw) * 1.6,                              # the board riding its cushion
        'pitch': math.sin(tw + 1.0) * 2.2,                      # the nose hunting up and down
        'sway': math.cos(tw) * 0.5,                             # weight shifting fore and aft
        'lean': math.sin(2 * tw + 1.1) * 2.2,                   # the body answering the road
        'visor': 0.3 + 0.5 * (0.5 + 0.5 * math.sin(3 * tw)),    # the visor sweeping the street
        'jet_a': 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2 * tw)),          # the two thrusters,
        'jet_b': 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2 * tw + 2.2)),    # ...beating out of step
        'hand': math.sin(2 * tw + 0.6) * 1.1,                   # the leading hand riding the air
        'trail': math.sin(tw + 2.4) * 4.0,                      # the trailing arm counterbalancing
    }


RunnerRig = collections.namedtuple(
    'RunnerRig', 'deck pitch hip shoulder head hand back_foot front_foot lean hover visor jets')


def _rotate(point, pivot, degrees):
    a = math.radians(degrees)
    dx, dy = point[0] - pivot[0], point[1] - pivot[1]
    return (pivot[0] + dx * math.cos(a) - dy * math.sin(a),
            pivot[1] + dx * math.sin(a) + dy * math.cos(a))


def runner_joints(pose, frame=0):
    """Where every part of the rider is, in coordinates relative to the road."""
    hover, seat, lean0, back_x, front_x, hand, pitch0 = _POSES[pose]
    m = _micro(frame)
    # The board moves by the full bob; the hips only by what the knees do not absorb.
    hover += m['bob']
    deck = -(hover + 4.0)
    pitch = pitch0 + m['pitch']
    centre = (0.0, deck)

    def on_deck(x):
        return _rotate((x, deck), centre, pitch)

    back_foot, front_foot = on_deck(back_x), on_deck(front_x)
    # The hips follow only what the knees do not eat, so the board travels further
    # than the rider does.  Move the two together and it reads as the whole sprite
    # being hauled up and down rather than as something being ridden.
    hip = (m['sway'] - 3, deck - seat + m['bob'] * _KNEE_ABSORB)
    lean = lean0 + m['lean']
    shoulder = _limb(hip, 180 - lean, _TORSO)
    head = _limb(shoulder, 180 - lean * 0.45, _NECK)
    return RunnerRig(deck, pitch, hip, shoulder, head,
                     (hand[0] + m['hand'], deck - hand[1] + m['hand'] * 0.5),
                     back_foot, front_foot, lean, hover, m['visor'], (m['jet_a'], m['jet_b']))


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
    """The rider in one pose: solid shapes under a neon outline, the far side darker.

    Shared: do not draw on it.  edge: outline colour (the suit, or white while
    invincible).  fill: the body.  accent: visor, deck stripe and thrusters.  ghost: 0
    solid, else the alpha of a dash afterimage.
    """
    big = pygame.Surface((RUNNER_W * _SS, RUNNER_H * _SS), pygame.SRCALPHA)
    big.fill((*edge, 0))            # transparent, but edge-coloured, so the scaled edge doesn't darken
    rig = runner_joints(pose, frame)
    suit = _mix(fill, edge, 0.28)
    far_edge, far_fill = _mix(fill, edge, 0.3), _mix(fill, edge, 0.08)
    o = _OUTLINE
    centre = (0.0, rig.deck)

    def at(p):
        return ((RUNNER_AX + p[0]) * _SS, (RUNNER_AY + p[1]) * _SS)

    def on_deck(x, up=0.0):
        return _rotate((x, rig.deck - up), centre, rig.pitch)

    def leg(foot, near):
        c_e, c_f = (edge, suit) if near else (far_edge, far_fill)
        knee = _bend(rig.hip, foot, _THIGH, _SHIN, forward=True)
        for grow, colour in ((o if near else o * 0.75, c_e), (0, c_f)):
            _capsule(big, colour, at(rig.hip), at(knee), (2.9 + grow) * _SS)
            _capsule(big, colour, at(knee), at(foot), (2.3 + grow) * _SS)
            _capsule(big, colour, at((foot[0] - 2.6, foot[1] - 0.4)),      # the boot, flat on the deck
                     at((foot[0] + 2.4, foot[1] - 0.4)), (1.8 + grow) * _SS)

    def arm(hand, near, forward=False):
        c_e, c_f = (edge, suit) if near else (far_edge, far_fill)
        elbow = _bend(rig.shoulder, hand, _UPPER_ARM, _FOREARM, forward=forward)
        for grow, colour in ((o if near else o * 0.75, c_e), (0, c_f)):
            _capsule(big, colour, at(rig.shoulder), at(elbow), (2.1 + grow) * _SS)
            _capsule(big, colour, at(elbow), at(hand), (1.8 + grow) * _SS)

    # --- the trailing arm, thrown back behind everything, counterbalancing the lean ---
    trail = _micro(frame)['trail']
    arm((rig.shoulder[0] - 10.5, rig.shoulder[1] + 9.5 + trail * 0.5), False, forward=True)
    # --- the back leg, behind the board ---
    leg(rig.back_foot, False)

    nose, tail = on_deck(_BOARD_FRONT), on_deck(_BOARD_BACK)
    tip = _rotate((_BOARD_FRONT + 4.6, rig.deck - 2.6), centre, rig.pitch)
    heel = _rotate((_BOARD_BACK - 3.4, rig.deck - 1.8), centre, rig.pitch)
    for grow, colour in ((o, edge), (0, suit)):
        _capsule(big, colour, at(tail), at(nose), (2.2 + grow) * _SS)
        _capsule(big, colour, at(nose), at(tip), (1.5 + grow) * _SS)        # the kicked nose
        _capsule(big, colour, at(tail), at(heel), (1.4 + grow) * _SS)       # ...and a shorter tail
    # one bright line along the deck, and the two vents it feeds
    _capsule(big, accent, at(on_deck(_BOARD_BACK + 2, 1.6)), at(on_deck(_BOARD_FRONT - 1, 1.6)), 0.7 * _SS)
    for x, heat in ((-9.5, rig.jets[0]), (7.0, rig.jets[1])):
        _capsule(big, _mix(accent, (255, 255, 255), 0.3 * heat),
                 at(on_deck(x - 2.2, -1.4)), at(on_deck(x + 2.2, -1.4)), 1.0 * _SS)

    # --- the thrust, spilling down into the hover gap.  This is the whole reason the
    # --- board is not just resting on the road, so it has to be visible under there.
    for x, heat in ((-9.0, rig.jets[0]), (6.5, rig.jets[1])):
        nozzle = on_deck(x, -2.6)
        reach = 2.5 + 4.5 * heat
        steps = 7
        for step in range(steps, 0, -1):
            k = step / steps
            # Scaled RGB, not alpha: BLEND_RGB_ADD adds the colour and ignores the
            # surface's alpha entirely, so dimming it there does nothing at all.
            lit = (1 - k * 0.8) ** 1.5 * heat * 0.45
            wide = (2.4 - 1.4 * k) * _SS
            glow = pygame.Surface((int(wide * 2) + 2, int(wide * 2) + 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, tuple(int(c * lit) for c in accent) + (255,), (wide, wide), wide)
            spot = at((nozzle[0], nozzle[1] + k * reach))
            big.blit(glow, (spot[0] - wide, spot[1] - wide), special_flags=pygame.BLEND_RGB_ADD)

    # --- the body, then the near leg and the leading arm in front of it ---
    chest = _limb(rig.hip, 180 - rig.lean, 8)
    for grow, colour in ((o + 0.2, edge), (0, suit)):
        _capsule(big, colour, at(rig.hip), at(chest), (3.6 + grow) * _SS)
        _capsule(big, colour, at(chest), at(rig.shoulder), (4.6 + grow) * _SS)
        pygame.draw.circle(big, colour, at(rig.head), (_HEAD_R + grow) * _SS)
    pygame.draw.line(big, accent, at(_limb(rig.hip, 180 - rig.lean, 10.5)),
                     at(_limb(rig.hip, 180 - rig.lean, 3)), 2 * _SS)
    # the visor, swept back along the lean, so the helmet points where it is going
    tilt = rig.lean * 0.45
    fx, fy = math.sin(math.radians(90 - tilt)), math.cos(math.radians(90 - tilt))
    ux, uy = math.sin(math.radians(180 - tilt)), math.cos(math.radians(180 - tilt))

    def face(forward, up):
        return (rig.head[0] + fx * forward + ux * up, rig.head[1] + fy * forward + uy * up)

    pygame.draw.polygon(big, accent, [at(face(-1.2, 2.4)), at(face(6.2, 1.9)),
                                      at(face(5.9, -2.0)), at(face(-1.2, -2.0))])
    pygame.draw.circle(big, _mix(accent, (255, 255, 255), rig.visor),
                       at(face(3.2 + rig.visor * 1.5, 0.3)), 1.3 * _SS)
    leg(rig.front_foot, True)
    arm(rig.hand, True)
    # the blaster hand: open, held out front, and lit -- where the shot comes from
    pygame.draw.circle(big, edge, at(rig.hand), 2.1 * _SS)
    pygame.draw.circle(big, _mix(accent, (255, 255, 255), 0.3), at(rig.hand), 1.3 * _SS)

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
