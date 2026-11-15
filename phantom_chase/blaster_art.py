"""The Neural Blaster, drawn: its shot in each blaster skin (the shot, its trail, the muzzle flash
on the droid and what a hit does), and what every skin shares -- the stack climbing on a stunned
Phantom, its skid along the screen's edge and its daze after.

SKINS.  A skin is a row of tuning.BLASTER_SKINS and one art function here, registered in ART under
the same key by @skin: art(surface, part, x, y, d, u, tick, trail, scale), *part* one of 'bolt'
(the shot in flight, *trail* the screen points it was at, oldest first, *tick* the frames it has
flown), 'muzzle' (the flash as it leaves, *u* 0 at the shot and 1 when it is gone) or an impact
kind, 'flinch', 'stun', 'stack2' or 'stack3' (*u* 0 at the hit and 1 at the end).  bolt(), muzzle()
and impact() draw the one a runner wears; a skin the game does not know is drawn as the default.

The default is the plasma fireball the blaster always fired, tidied: a white-hot core in an orange
ball, a dark rim so it holds on the day sky, flame licking back off it and a comet's tail of embers;
it bursts into fire where it lands.  The neural bolt (Aman, 15 November: "i dont understand what u
did in the redesign cuz it was exactly the same") is a skin since round 3: a white-hot lens of cyan
in a magenta sheath, live arcs crackling off it and a jagged two-colour trail, lightning where it
lands.

A hit says what it did.  A flinch only glances; an earned stun bursts; each shot stacked on the stun
hits harder (stack2, stack3), and while it is held it shows how, the same in every skin: the stars
for a stun, a neural cage of rings for a second shot, a full lock for the third, with a ring over
its head counting down what is left that grows with each stack.

Nothing here draws from a random stream (a run must play the same on every machine, and the
frames must be the same twice): the crackle and the embers are a hash of the frame.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase.tuning import BLASTER_SKINS, DEFAULT_BLASTER_SKIN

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


def _neural_bolt(surface, x, y, d, trail, tick, scale=1.0):
    """The neural bolt at screen (*x*, *y*), flying along *d*."""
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


def _neural_muzzle(surface, x, y, d, u):
    """The neural bolt's flash on the droid's blaster as it leaves."""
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


def _neural_impact(surface, x, y, kind, u):
    """What a neural bolt did, where it landed: lightning."""
    k = 1 - u
    seed = int(x) * 3 + IMPACT_FRAMES[kind]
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


# ---- the skins --------------------------------------------------------------------------------------

ART = {}


def skin(name):
    """Register an art function as the blaster skin *name* (a key of tuning.BLASTER_SKINS)."""
    def register(fn):
        ART[name] = fn
        return fn
    return register


def art_of(name):
    """The art function of skin *name*; the default's for one the game does not know (or None)."""
    return ART.get(name) or ART[DEFAULT_BLASTER_SKIN]


def spark_colour(name):
    """The colour of the sparks a hit throws, in skin *name* (its row's colour; the default's for
    one the game does not know)."""
    colours = {row[0]: row[4] for row in BLASTER_SKINS}
    return colours.get(name) or colours[DEFAULT_BLASTER_SKIN]


def bolt(surface, x, y, d, trail, tick, scale=1.0, skin=None):
    """The shot at screen (*x*, *y*), flying along *d*; *trail* is where it was (screen points,
    oldest first), *tick* the frames it has flown."""
    art_of(skin)(surface, 'bolt', x, y, d=d, tick=tick, trail=trail, scale=scale)


def muzzle(surface, x, y, d, u, skin=None):
    """The flash on the droid's blaster as a shot leaves: *u* 0 at the shot, 1 when it is gone."""
    if 0 <= u < 1:
        art_of(skin)(surface, 'muzzle', x, y, d=d, u=u)


def impact(surface, x, y, kind, left, skin=None):
    """What a shot did, where it landed: *left* frames of the impact's IMPACT_FRAMES to go."""
    life = IMPACT_FRAMES.get(kind)
    if life and left > 0:
        art_of(skin)(surface, kind, x, y, u=1 - left / life)


@skin('neural')
def neural(surface, part, x, y, d=1, u=0.0, tick=0, trail=(), scale=1.0):
    """The NEURAL BOLT skin."""
    if part == 'bolt':
        _neural_bolt(surface, x, y, d, trail, tick, scale)
    elif part == 'muzzle':
        _neural_muzzle(surface, x, y, d, u)
    else:
        _neural_impact(surface, x, y, part, u)


# The plasma fireball: white-hot at the heart, yellow, orange, a dark ember-red rim
P_CORE, P_YELLOW, P_ORANGE, P_RED = (255, 252, 225), (255, 220, 60), (255, 130, 20), (230, 50, 20)
P_RIM = (90, 14, 6)
_EMBER = (P_CORE, P_YELLOW, P_ORANGE, P_RED, (120, 30, 20))


def _ember_colour(f):
    """An ember *f* of the way from the heart of the fire (0) to burnt out (1)."""
    f = max(0.0, min(1.0, f)) * (len(_EMBER) - 1)
    i = min(len(_EMBER) - 2, int(f))
    g = f - i
    return tuple(int(a + (b - a) * g) for a, b in zip(_EMBER[i], _EMBER[i + 1]))


def _flame(surface, x, y, d, a, reach, w, colour):
    """A tongue of flame from (*x*, *y*) back against *d*, *a* off the line of flight."""
    ux, uy = -d * math.cos(a), math.sin(a)
    tip = (x + ux * reach, y + uy * reach)
    side = (-uy * w, ux * w)
    base = [(x + side[0], y + side[1]), (x - side[0], y - side[1])]
    gfx.polygon(surface, P_RIM, [base[0], tip, base[1]])
    inner = (x + ux * reach * 0.85, y + uy * reach * 0.85)
    gfx.polygon(surface, colour, [(x + side[0] * 0.7, y + side[1] * 0.7), inner,
                                  (x - side[0] * 0.7, y - side[1] * 0.7)])


def _plasma_bolt(surface, x, y, d, trail, tick, s):
    # the tail: a comet of fire filled in along where it was, tapering and cooling away from it
    pts = list(trail) + [(x, y)]
    samples = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 3))
        samples += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
    last = len(samples) - 1
    for i, (tx, ty) in enumerate(samples):           # the far end first, so the hot end lies on top
        f = i / last if last else 1.0                 # 0 at the far end, 1 at the ball
        r = max(2, round((2 + 6 * f) * s))
        wob = noise(tick + i, 3) * s * (1 - f)
        gfx.circle(surface, _ember_colour(0.3 + 0.65 * (1 - f)), (int(tx), int(ty + wob)), r)
    for i in range(5):                                 # embers shed behind, falling away
        age = (tick + i * 3) % 15
        gen = (tick + i * 3) // 15
        ex = x - d * (12 + 3.2 * age) * s + noise(gen, i) * 4 * s
        ey = y + noise(gen, i + 9) * 7 * s + 0.05 * age * age * s
        gfx.circle(surface, _ember_colour(0.15 + age / 18), (int(ex), int(ey)), max(1, round((2.6 - age / 7) * s)))
    # the ball: a halo, flame licking back off it, a dark rim, the orange, the yellow, the white heart
    pulse = 0.5 + 0.5 * math.sin(tick * 1.1)
    _glow(surface, (x, y), 18 * s, P_ORANGE, 110 + 50 * pulse)
    r = (10 + pulse) * s
    for k in (0, 2, 1):                                # tongues of flame, flickering back into the tail
        a = (k - 1) * 0.42 + noise(tick // 2, k) * 0.15
        reach = (15 + 6 * abs(noise(tick // 2, k + 5))) * s * (1.25 if k == 1 else 1.0)
        _flame(surface, x, y, d, a, reach, r * 0.6, P_YELLOW if k == 1 else P_ORANGE)
    gfx.circle(surface, P_RIM, (int(x), int(y)), int(r + 2 * s))
    gfx.circle(surface, P_ORANGE, (int(x), int(y)), int(r))
    gfx.circle(surface, P_YELLOW, (int(x + d * 1.5 * s), int(y)), int(r * 0.68))
    gfx.circle(surface, P_CORE, (int(x + d * 3 * s), int(y - 1 * s)), max(2, int(r * 0.36)))


def _plasma_muzzle(surface, x, y, d, u):
    k = 1 - u
    _glow(surface, (x, y), 20 * k + 6, P_ORANGE, 210 * k)
    gfx.circle(surface, P_RIM, (int(x), int(y)), int(5 + 15 * u) + 1, 4 if u < 0.4 else 3)
    gfx.circle(surface, P_YELLOW if u < 0.4 else P_ORANGE, (int(x), int(y)), int(5 + 15 * u), 2)
    for i in range(7):                                 # petals of flame thrown forward, longest along the shot
        a = (i - 3) * 0.45
        reach = (10 + 22 * math.cos(a) ** 2) * k + 5
        _flame(surface, x, y, -d, a, reach, 3.5 * k + 1.5, P_YELLOW if i == 3 else P_ORANGE)
    gfx.circle(surface, P_CORE, (int(x), int(y)), max(2, int(8 * k)))


def _plasma_impact(surface, x, y, kind, u):
    k = 1 - u
    seed = int(x) * 3 + IMPACT_FRAMES[kind]
    if kind == 'flinch':
        # a glance: a puff of flame and a few sparks thrown off
        gfx.circle(surface, P_RIM, (int(x), int(y)), int(6 + 14 * u) + 1, 4)
        gfx.circle(surface, P_ORANGE, (int(x), int(y)), int(6 + 14 * u), 2)
        for i in range(6):
            a = (i / 6) * math.tau + noise(seed, i)
            r0, r1 = 5 + 14 * u, 10 + 22 * u
            gfx.line(surface, P_YELLOW if i % 2 else P_ORANGE,
                     (x + math.cos(a) * r0, y + math.sin(a) * r0 + 6 * u * u),
                     (x + math.cos(a) * r1, y + math.sin(a) * r1 + 10 * u * u), 2)
        return
    tier = {'stun': 1, 'stack2': 2, 'stack3': 3}[kind]
    big = (1.0, 1.3, 1.75)[tier - 1]
    if u < 0.35:                                     # the white-hot flash, over in a few frames
        _glow(surface, (x, y), 18 + 8 * tier, P_YELLOW, 220 * (1 - u / 0.35))
    # the burst: a ball of flame that swells, cools and is gone
    fire = (12 + 8 * tier) * (0.45 + 0.55 * (1 - (1 - u) ** 2))
    if u < 0.7:
        for i in range(8 + 2 * tier):                # flame bursting out of it all round
            a = (i / (8 + 2 * tier)) * math.tau + noise(seed, i + 70) * 0.25
            reach = fire * (1.35 + 0.35 * abs(noise(seed + int(u * 10), i)))
            _flame(surface, x, y, -1, a, reach, fire * 0.32, _ember_colour(0.25 + 0.8 * u))
        gfx.circle(surface, P_RIM, (int(x), int(y)), int(fire + 2))
        gfx.circle(surface, _ember_colour(0.35 + 0.8 * u), (int(x), int(y)), int(fire))
        gfx.circle(surface, _ember_colour(0.1 + 0.8 * u), (int(x), int(y - fire * 0.15)), int(fire * 0.6))
    if u < 0.18:
        gfx.circle(surface, P_CORE, (int(x), int(y)), int((9 + 4 * tier) * (1 - u / 0.18) + 2))
    for ring in range(tier):                         # shock rings of fire, one more a stack
        v = max(0.0, u - ring * 0.12)
        if v < 0.1:
            continue                                 # still inside the burst
        r = int((12 + 34 * big) * (1 - (1 - v) ** 2)) + 4
        w = max(1, round((4 - ring) * k))
        gfx.circle(surface, P_RIM, (int(x), int(y)), r + 1, w + 2)
        gfx.circle(surface, (P_YELLOW, P_ORANGE, P_RED)[ring], (int(x), int(y)), r, w)
    for i in range(6 + 3 * tier):                    # embers flung out, falling as they cool
        a = (i / (6 + 3 * tier)) * math.tau + noise(seed, i) * 0.4
        speed = (30 + 12 * tier) * (0.6 + 0.4 * abs(noise(seed, i + 40)))
        if u < 0.12:
            continue                                 # thrown out of the burst, not sitting in it
        ex = x + math.cos(a) * (fire * 0.9 + speed * u)
        ey = y + math.sin(a) * (fire * 0.9 + speed * u) + 22 * u * u
        gfx.circle(surface, P_RIM, (int(ex), int(ey)), max(1, round(3.5 * k + 0.5)) + 1)
        gfx.circle(surface, _ember_colour(0.1 + 0.8 * u), (int(ex), int(ey)), max(1, round(3.5 * k + 0.5)))


@skin('plasma')
def plasma(surface, part, x, y, d=1, u=0.0, tick=0, trail=(), scale=1.0):
    """The PLASMA FIREBALL: the blaster as every player has it from the start."""
    if part == 'bolt':
        _plasma_bolt(surface, x, y, d, trail, tick, scale)
    elif part == 'muzzle':
        _plasma_muzzle(surface, x, y, d, u)
    else:
        _plasma_impact(surface, x, y, part, u)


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


SPARK_HOT, SPARK_WARM, SPARK_COOL = (255, 250, 220), (255, 200, 80), (255, 110, 30)
SKID_SPARKS = 14
SKID_SPARK_LIFE = 14            # frames a spark flies before the next takes its place


def skid(surface, x, feet, w, tier, tick):
    """Dragged along the street at the screen's edge: a glowing scrape behind its heels, a fan of
    sparks thrown back off them, and dust.  *feet* is the street's y under it."""
    heel = x - w * 0.3
    # the scrape: white-hot at its heels, cooling to a dull red down the street behind
    _glow(surface, (heel, feet - 2), 14, SPARK_WARM, 150)
    for i in range(10):
        f = i / 10
        x0, x1 = heel - 90 * f, heel - 90 * (f + 0.1)
        colour = tuple(int(a + (b - a) * f) for a, b in zip(SPARK_HOT, (130, 30, 20)))
        gfx.line(surface, colour, (x0, feet - 1), (x1, feet - 1), max(1, round(4 * (1 - f))))
    # dust kicked up, drifting back
    for k in range(3):
        age = ((tick + k * 7) % 21) / 21
        r = 6 + 10 * age
        gfx.blit(surface, _puff(int(r)), (int(heel - 22 - 46 * age - r), int(feet - 5 - 12 * age - r)))
    # the sparks: each thrown back and up off its heels, streaking, falling as it cools
    for i in range(SKID_SPARKS):
        age = (tick + i * 3) % SKID_SPARK_LIFE
        gen = (tick + i * 3) // SKID_SPARK_LIFE
        vx = -(5 + 6 * abs(noise(gen, i * 2)))
        vy = -(2.5 + 5 * abs(noise(gen, i * 2 + 1)))
        x0 = heel + 6 * noise(gen, i + 30)
        at = lambda a: (x0 + vx * a, feet - 2 + vy * a + 0.5 * a * a)
        u = age / SKID_SPARK_LIFE
        colour = SPARK_HOT if u < 0.3 else SPARK_WARM if u < 0.65 else SPARK_COOL
        if i % 5 == 4:                                  # now and then one carries the cage's charge
            colour = TIER_COLOUR.get(tier, CYAN)
        head, tail = at(age), at(max(0.0, age - 2.5))
        if u < 0.5:
            gfx.line(surface, P_RIM, tail, head, 4)
        gfx.line(surface, colour, tail, head, 2 if u < 0.6 else 1)


@functools.lru_cache(maxsize=32)
def _puff(r):
    surf = pygame.Surface(gfx.sized((2 * r, 2 * r)), pygame.SRCALPHA)
    pygame.draw.circle(surf, (190, 180, 200, 70), (gfx.px(r), gfx.px(r)), gfx.px(r))
    return gfx.wrap(surf)


gfx.on_scale_change(_puff.cache_clear)


def daze(surface, cx, cy, w, h, frac, tick):
    """Let go after a cage or a lock and still dazed: the cage's last ring hangs on it, broken and
    wobbling, fading as the daze does (*frac* 1 as it starts, 0 as it ends) and flickering out
    more often the nearer it is done, and sparks circle its head like stars."""
    if frac <= 0:
        return
    t = tick / 60
    beat = tick // 3
    ring_on = abs(noise(beat, 7)) < 0.45 + 0.55 * frac  # flickering out, more often as it ends
    box = int(w * 2 + 40), int(h * 2 + 40)
    layer = gfx.surface(box, pygame.SRCALPHA)
    ox, oy = box[0] / 2, box[1] / 2
    if ring_on:
        wob = math.sin(t * 9) * 0.35
        pts = _ring_points(ox, oy + h * 0.1, w * 0.8, h * 0.2, wob, t * 4)
        for i in range(len(pts)):                     # broken: every third arc of it gone
            if i % 3 == 2:
                continue
            seg = [pts[i], pts[(i + 1) % len(pts)]]
            gfx.lines(layer, INK, False, seg, 6)
            gfx.lines(layer, CYAN if i % 6 < 3 else MAGENTA, False, seg, 3)
    for k in range(3):                                # stars circling its head
        a = t * 7 + k * math.tau / 3
        sx, sy = ox + math.cos(a) * w * 0.6, oy - h * 0.62 + math.sin(a) * 7
        r = 5 if math.sin(a) > 0 else 4               # the near side of the circle a little bigger
        star = [(sx, sy - r - 1), (sx + r * 0.35, sy - r * 0.35), (sx + r + 1, sy), (sx + r * 0.35, sy + r * 0.35),
                (sx, sy + r + 1), (sx - r * 0.35, sy + r * 0.35), (sx - r - 1, sy), (sx - r * 0.35, sy - r * 0.35)]
        gfx.polygon(layer, INK, star, 3)
        gfx.polygon(layer, (CORE, CYAN, MAGENTA)[k], star)
    layer.set_alpha(int(110 + 145 * frac))
    gfx.blit(surface, layer, (int(cx - ox), int(cy - oy)))
