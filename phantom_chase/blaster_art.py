"""The Neural Blaster, drawn: its bolt, the muzzle flash on the droid, what a hit does, and the
stack climbing on a stunned Phantom.

It was an orange fireball with a comet's tail, the Phantom's own shot in another colour; Aman,
15 November: "i dont understand what u did in the redesign cuz it was exactly the same".  Now it
is a neural pulse: a white-hot lens of cyan in a magenta sheath, a dark rim so it holds on the
day sky as well as the night, live arcs crackling off it, and a jagged two-colour trail.

A hit says what it did.  A flinch only glances: a small cyan ring and a few splinters.  An earned
stun bursts: a white flash, a magenta shock ring and lightning spokes.  Each shot stacked on the
stun hits harder (stack2, stack3), and while it is held it shows how: the stars for a stun, a
neural cage of rings for a second shot, a full lock for the third, with a ring over its head
counting down what is left that grows with each stack.

Nothing here draws from a random stream (a run must play the same on every machine, and the
frames must be the same twice): the crackle is a hash of the frame.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx

CORE = (245, 255, 255)
CYAN = (40, 235, 255)
MAGENTA = (255, 50, 215)
VIOLET = (140, 60, 255)
INK = (34, 0, 70)               # the rim: a cyan bolt on a pale sky needs an edge darker than both
STAR = (255, 255, 0)

TIER_COLOUR = {1: STAR, 2: CYAN, 3: MAGENTA}
IMPACT_FRAMES = {'flinch': 10, 'stun': 16, 'stack2': 18, 'stack3': 24}
MUZZLE_FRAMES = 7


def noise(seed, i):
    """A repeatable jitter in -1..1 for (seed, i)."""
    h = (seed * 73856093 ^ (i + 1) * 19349663) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h >> 8) & 0xFFFF) / 32767.5 - 1.0


def zigzag(a, b, seed, segs=6, amp=6.0):
    """Points of a jagged line from *a* to *b*: lightning, pinned at both ends."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    pts = [(x0, y0)]
    for k in range(1, segs):
        f = k / segs
        off = noise(seed, k) * amp * math.sin(math.pi * f)
        pts.append((x0 + dx * f + nx * off, y0 + dy * f + ny * off))
    pts.append((x1, y1))
    return pts


def bolt_arc(surface, a, b, seed, colour, width=2, segs=6, amp=6.0, rim=True):
    """One crackling arc: dark rim, the colour, and a white thread down its middle."""
    pts = zigzag(a, b, seed, segs, amp)
    if rim:
        gfx.lines(surface, INK, False, pts, width + 2)
    gfx.lines(surface, colour, False, pts, width)
    if width >= 3:
        gfx.lines(surface, CORE, False, pts, 1)


@functools.lru_cache(maxsize=64)
def _soft(r, rgb):
    """A soft disc of light, blurred at the render scale: built once a radius (in steps of 4)."""
    box = 4 * r
    surf = pygame.Surface(gfx.sized((box, box)), pygame.SRCALPHA)
    pygame.draw.circle(surf, (*rgb, 255), (gfx.px(box / 2), gfx.px(box / 2)), gfx.px(r))
    return gfx.wrap(pygame.transform.gaussian_blur(surf, max(1, gfx.px(r // 2))))


def _glow(surface, centre, r, rgb, alpha):
    """Soft light round *centre*: a halo, never a disc with an edge."""
    if r < 2 or alpha <= 0:
        return
    r = max(4, int(r) // 4 * 4)
    img = _soft(r, rgb)
    img.set_alpha(min(255, int(alpha)) // 8 * 8)
    gfx.blit(surface, img, (int(centre[0]) - 2 * r, int(centre[1]) - 2 * r))
    img.set_alpha(None)


gfx.on_scale_change(_soft.cache_clear)


def _lens(cx, cy, d, length, half, back=0.45):
    """A lens pointing along *d* (+1 right, -1 left): nose, top, tail, bottom."""
    return [(cx + d * length * (1 - back), cy), (cx, cy - half),
            (cx - d * length * back, cy), (cx, cy + half)]


def bolt(surface, x, y, d, trail, tick, scale=1.0):
    """The neural bolt at screen (*x*, *y*), flying along *d*; *trail* is where it was (screen
    points, oldest first), *tick* the frames it has flown."""
    s = scale
    # the trail: a crackling ribbon, magenta under cyan, tapering away from the head
    pts = list(trail) + [(x, y)]
    if len(pts) >= 2:
        n = len(pts) - 1
        for i, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
            f = (i + 1) / n                          # 0 at the far end, 1 at the head
            seed = tick * 31 + i * 7
            w = max(1, round(1 + 4 * f * s))
            bolt_arc(surface, (x0, y0 + noise(seed, 9) * 3 * s), (x1, y1 + noise(seed + 1, 9) * 3 * s),
                     seed, MAGENTA, w + 1, 3, 5 * s * f, rim=f > 0.4)
            bolt_arc(surface, (x0, y0), (x1, y1), seed + 3, CYAN, max(1, w - 1), 3, 3 * s, rim=False)
            if i % 2 == 0:                           # a spark shed behind it
                sx = x0 + noise(seed, 4) * 6 * s
                sy = y0 + noise(seed, 5) * 10 * s
                gfx.circle(surface, CORE if f > 0.5 else CYAN, (int(sx), int(sy)), max(1, round(2 * s * f)))
    # the head: a halo, a dark rim, the magenta sheath, the cyan lens, the white-hot core
    pulse = 0.5 + 0.5 * math.sin(tick * 1.3)
    _glow(surface, (x, y), 16 * s, MAGENTA, 120 + 60 * pulse)
    length, half = 34 * s, (9 + 2 * pulse) * s
    gfx.polygon(surface, INK, _lens(x, y, d, length + 6 * s, half + 3 * s))
    gfx.polygon(surface, MAGENTA, _lens(x, y, d, length + 2 * s, half + 1 * s))
    gfx.polygon(surface, CYAN, _lens(x, y, d, length * 0.8, half * 0.7))
    gfx.ellipse(surface, CORE, (int(x - 7 * s + d * 3 * s), int(y - 3 * s), int(14 * s), int(6 * s)))
    # the crackle: three short arcs jumping off it, new every couple of frames
    beat = tick // 2
    for k in range(3):
        a = noise(beat, k * 3) * math.pi
        reach = (12 + 8 * abs(noise(beat, k * 3 + 1))) * s
        end = (x + math.cos(a) * reach - d * 4 * s, y + math.sin(a) * reach)
        bolt_arc(surface, (x, y), end, beat * 5 + k, CORE if k == 0 else CYAN, 2, 3, 4 * s)


def muzzle(surface, x, y, d, u):
    """The flash on the droid's blaster as a bolt leaves: *u* 0 at the shot, 1 when it is gone."""
    if not 0 <= u < 1:
        return
    k = 1 - u
    _glow(surface, (x, y), 18 * k + 6, MAGENTA, 200 * k)
    gfx.circle(surface, CYAN, (int(x), int(y)), int(4 + 14 * u), 2 if u > 0.3 else 3)
    for i in range(6):                               # spikes, longest along the shot
        a = i * math.pi / 3
        along = max(0.0, math.cos(a))
        reach = (8 + 22 * along) * k + 4
        tip = (x + d * math.cos(a) * reach, y + math.sin(a) * reach * 0.8)
        gfx.lines(surface, INK, False, [(x, y), tip], 5)
        gfx.lines(surface, CYAN if i % 2 else MAGENTA, False, [(x, y), tip], 3)
    gfx.circle(surface, CORE, (int(x), int(y)), max(2, int(8 * k)))


def impact(surface, x, y, kind, left):
    """What a shot did, where it landed: *left* frames of the impact's IMPACT_FRAMES to go."""
    life = IMPACT_FRAMES.get(kind)
    if not life or left <= 0:
        return
    u = 1 - left / life                              # 0 at the hit, 1 at the end
    k = 1 - u
    seed = int(x) * 3 + life
    if kind == 'flinch':
        # a glance: a small ring and splinters, thin and quick
        gfx.circle(surface, INK, (int(x), int(y)), int(6 + 16 * u) + 1, 4)
        gfx.circle(surface, CYAN, (int(x), int(y)), int(6 + 16 * u), 2)
        for i in range(5):
            a = (i / 5) * math.tau + noise(seed, i)
            r0, r1 = 6 + 14 * u, 12 + 20 * u
            gfx.line(surface, CORE if i % 2 else CYAN,
                     (x + math.cos(a) * r0, y + math.sin(a) * r0), (x + math.cos(a) * r1, y + math.sin(a) * r1), 2)
        return
    tier = {'stun': 1, 'stack2': 2, 'stack3': 3}[kind]
    big = (1.0, 1.3, 1.75)[tier - 1]
    if u < 0.3:                                      # the white flash, over in a few frames
        _glow(surface, (x, y), 16 + 8 * tier, CORE, 200 * (1 - u / 0.3))
        if u < 0.15:
            gfx.circle(surface, CORE, (int(x), int(y)), int((8 + 4 * tier) * (1 - u / 0.15) + 2))
    for ring in range(tier):                         # shock rings, one more a stack
        v = max(0.0, u - ring * 0.12)
        r = int((10 + 34 * big) * (1 - (1 - v) ** 2)) + 4
        w = max(1, round((4 - ring) * k))
        colour = (MAGENTA, CYAN, CORE)[ring]
        gfx.circle(surface, INK, (int(x), int(y)), r + 1, w + 2)
        gfx.circle(surface, colour, (int(x), int(y)), r, w)
    if u < 0.5:                                      # lightning spokes, out past its body
        spokes = 4 + 2 * tier
        for i in range(spokes):
            a = (i / spokes) * math.tau + noise(seed, i) * 0.3
            reach = (26 + 12 * tier) * (0.5 + u) * (0.7 + 0.3 * abs(noise(seed, i + 40)))
            end = (x + math.cos(a) * reach, y + math.sin(a) * reach)
            bolt_arc(surface, (x, y), end, seed + i + int(u * 8) * 13, CYAN if i % 2 else MAGENTA,
                     3 if tier > 1 else 2, 4, 6)


def ring_radius(tier):
    """The stun ring's radius at each stack: wider with each."""
    return 9 + 6 * (tier - 1)


def stun_ring(surface, cx, cy, frac, tier, stack, tick):
    """Over its head: the stun left as a ring that empties, wider with each stack, and a dot
    on it for each shot in the stack."""
    r = ring_radius(tier)
    colour = TIER_COLOUR[tier]
    gfx.circle(surface, INK, (int(cx), int(cy)), r + 3)
    gfx.circle(surface, (60, 50, 90), (int(cx), int(cy)), r, 3)
    if frac > 0:
        rect = pygame.Rect(0, 0, 2 * r, 2 * r)
        rect.center = (int(cx), int(cy))
        start = math.pi / 2
        gfx.arc(surface, colour, rect, start, start + frac * math.tau, 4 if tier > 1 else 3)
    for i in range(min(stack, 6)):
        a = -math.pi / 2 + (i - (min(stack, 6) - 1) / 2) * 0.55
        gfx.circle(surface, CORE, (int(cx + math.cos(a) * (r + 6)), int(cy + math.sin(a) * (r + 6))), 2)
    if tier == 3 and (tick // 4) % 2 == 0:            # locked: the ring throbs
        gfx.circle(surface, CORE, (int(cx), int(cy)), r + 5, 1)


def _ring_points(cx, cy, rx, ry, tilt, spin, n=18):
    out = []
    ct, st = math.cos(tilt), math.sin(tilt)
    for i in range(n):
        a = spin + i * math.tau / n
        px, py = math.cos(a) * rx, math.sin(a) * ry
        out.append((cx + px * ct - py * st, cy + px * st + py * ct))
    return out


def cage(surface, cx, cy, w, h, tier, tick):
    """A neural cage round a held Phantom: two rings at a stack of two, crackling between them;
    at the lock three, tighter, brighter, and arcs across its body."""
    if tier < 2:
        return
    t = tick / 60
    rings = 2 if tier == 2 else 3
    rx, ry = w * (0.75 if tier == 2 else 0.62), h * 0.18
    nodes = []
    for i in range(rings):
        y = cy + (i - (rings - 1) / 2) * h * (0.42 if tier == 2 else 0.34)
        tilt = (0.25 if i % 2 else -0.25) * math.sin(t * 2 + i)
        pts = _ring_points(cx, y, rx, ry, tilt, t * (5 if i % 2 else -5))
        gfx.lines(surface, INK, True, pts, 5 if tier == 2 else 4)
        gfx.lines(surface, (CYAN, MAGENTA, CYAN)[i], True, pts, 3 if tier == 2 else 2)
        nodes.append(pts)
    beat = tick // 2
    for k in range(4 if tier == 2 else 5):            # arcs leaping between the rings
        i = k % (rings - 1)
        j = int(abs(noise(beat, k)) * 17)
        bolt_arc(surface, nodes[i][j], nodes[i + 1][(j + 3) % 18], beat * 11 + k, CORE if k % 3 == 0 else CYAN,
                 2, 4, 7)
    if tier == 3 and beat % 3 == 0:                   # now and then, a surge across the body itself
        a = (cx + noise(beat, 50) * w * 0.4, cy - h * 0.45)
        b = (cx + noise(beat, 60) * w * 0.4, cy + h * 0.4)
        bolt_arc(surface, a, b, beat * 7, CORE, 2, 6, 9)
    for k in range(3 if tier == 2 else 6):            # sparks off the cage
        a = noise(beat, 80 + k) * math.pi
        d = rx + 6 + 8 * abs(noise(beat, 90 + k))
        gfx.circle(surface, CORE, (int(cx + math.cos(a) * d), int(cy + math.sin(a) * d * 0.6)), 2)


def lock_flash(u):
    """The screen's flash as the lock lands: (colour, alpha) for *u* 0..1 through it."""
    return (CORE if u < 0.35 else CYAN), int(70 * (1 - u) ** 2)
