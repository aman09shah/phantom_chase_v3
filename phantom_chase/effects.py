"""One-off effects drawn in the world: built once a frame of them, then only blitted.

Each effect is a short fixed sequence, so every frame of it is composed the first
time it is needed -- drawn at twice the real pixels and shrunk, which is what gives
the rings smooth edges -- and cached for every later blast.  Nothing here touches
the simulation; it draws what SimCore says happened.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase.tuning import ADRENALINE_FRAMES, ADRENALINE_RADIUS

CYAN = (0, 255, 255)
PINK = (255, 0, 170)
WHITE = (255, 255, 255)
FEET_BELOW = 25                 # the blast goes off at the runner's middle; its feet are this far down


def _ease_out(p):
    return 1.0 - (1.0 - max(0.0, min(1.0, p))) ** 3


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def blast_radius(age):
    """How far the Adrenaline Rush's ring has got, *age* frames after it went off."""
    return ADRENALINE_RADIUS * _ease_out(age / (ADRENALINE_FRAMES - 1))


@functools.lru_cache(maxsize=ADRENALINE_FRAMES * 2)
def _blast_frame(age, scale):
    """One frame of the blast, centred in its own square: (surface, half its size)."""
    half = ADRENALINE_RADIUS + 34
    k = 2                                           # drawn this many times over, then shrunk
    unit = scale * k
    size = int(math.ceil(half * 2 * scale)) * k
    big = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2

    def circle(colour, alpha, radius, width=0, centre=(0.0, 0.0)):
        if radius * unit < 1 or alpha <= 0:
            return
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        w = 0 if not width else max(1, int(width * unit))
        pygame.draw.circle(layer, (*colour, 255), (c + centre[0] * unit, c + centre[1] * unit),
                           radius * unit, w)
        layer.set_alpha(int(max(0, min(255, alpha))))
        big.blit(layer, (0, 0))

    p = age / (ADRENALINE_FRAMES - 1)
    fade = 1.0 - p
    r = blast_radius(age)

    # The air it shoves: a brief soft disc, gone before the ring is halfway out
    if age < 12:
        f = (1 - age / 12) ** 2
        circle(CYAN, 46 * f, r * 0.92)
        circle(WHITE, 40 * f, r * 0.5)
    # The street takes the shock too: a flat ring along the ground at its feet
    ground = pygame.Surface((size, size), pygame.SRCALPHA)
    gw, gh = r * 2 * unit, max(2.0, 18 * fade) * unit
    pygame.draw.ellipse(ground, (180, 255, 255, 255),
                        pygame.Rect(c - gw / 2, c + FEET_BELOW * unit - gh / 2, gw, gh),
                        max(1, int(3 * unit * fade)))
    ground.set_alpha(int(150 * fade ** 1.5))
    big.blit(ground, (0, 0))
    # The shockwave: white-hot as it leaves, cooling to cyan as it spreads, its edge
    # smeared back toward where it came from so it reads as moving, not as a hoop
    ring = _mix(WHITE, CYAN, min(1.0, p * 2.2))
    tail = fade ** 1.6
    circle(ring, 55 * tail, r, 12 * fade + 5)                # its glow
    for back, alpha in ((14 * fade + 3, 45), (7 * fade + 2, 110), (0, 255)):
        circle(ring, alpha * tail, r - back, 4 * fade + 1.5)
    # A second, faster-fading ring behind it, in the droid's other colour
    if 3 <= age < 17:
        q = (age - 3) / 14
        circle(PINK, 200 * (1 - q) ** 1.5, ADRENALINE_RADIUS * 0.62 * _ease_out(q), 3 * (1 - q) + 1)
    # Spokes thrown out ahead of the ring, for the first two thirds of it
    if p < 0.7:
        spokes = pygame.Surface((size, size), pygame.SRCALPHA)
        for i in range(12):
            a = math.radians(i * 30 + (11 if i % 2 else -7))
            inner = r * (0.62 if i % 2 else 0.78)
            outer = inner + (34 if i % 2 else 22) * (1 - p / 0.7) + 4
            pygame.draw.line(spokes, (*WHITE, 255),
                             (c + math.cos(a) * inner * unit, c + math.sin(a) * inner * unit),
                             (c + math.cos(a) * outer * unit, c + math.sin(a) * outer * unit),
                             max(1, int((2.5 * (1 - p) + 1) * unit)))
        spokes.set_alpha(int(230 * (1 - p / 0.7)))
        big.blit(spokes, (0, 0))
    # The flash it starts with
    if age < 8:
        f = 1 - age / 8
        circle(CYAN, 150 * f, 22 + 30 * (1 - f))
        circle(WHITE, 255 * f, 12 + 14 * (1 - f))

    small = pygame.transform.smoothscale(big, (size // k, size // k))
    return gfx.wrap(small), half


def draw_blast(surface, sx, sy, age):
    """The Adrenaline Rush at screen (*sx*, *sy*), *age* frames after it went off."""
    if not 0 <= age < ADRENALINE_FRAMES:
        return
    frame, half = _blast_frame(int(age), gfx.scale)
    gfx.blit(surface, frame, (sx - half, sy - half))
