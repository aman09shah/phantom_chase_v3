"""The world's look: neon-rail platforms, and the road, Cyber Gun and Heli Bomber as hard light.

The platforms and the road were mid-grey, about as light as the city behind them, so what you
could stand on read no more strongly than the scenery.  The answer was not to dim the city (it
is bright on purpose) but to change what sits on it: a platform is a dark slab under a rail of
light, lit from beneath, and the road is a dark circuit floor under a bright edge.

The cached surfaces they are drawn from live here; the drawing stays with each class.
Everything built is cached: never draw on, or set_alpha on, a surface returned from here.
"""

import functools
import random

import pygame

from phantom_chase import draw as d

# One colour for what a thing is to you, the same in every district.  A run used to hold six hues at
# once and the same hue meant different things: orange was a bulkhead and the Foundry's platforms,
# cyan a wall and Neon Row's, a danger red, violet or pink.
DANGER = (255, 40, 60)          # it hurts you, or hunts you
WATCHING = (200, 48, 62)        # ...and has not locked onto you yet: the Cyber Gun's sight
LOCKED = DANGER
PIT = DANGER                    # the lip of a pit
USE = (255, 170, 40)            # use it or break it
# A power-up keeps a colour of its own (Aman, 2 January): at speed it is told by it before its picture is
POWERUPS = {'shield': (60, 150, 255), 'speed': (255, 255, 0), 'magnet': (255, 0, 128), 'surge': (255, 220, 60)}
WALL = (206, 214, 232)          # it blocks you
RAIL, RAIL_LOW = (96, 200, 216), (64, 104, 156)     # you stand on it, where no district says (districts.District.rail)
HEAL = (0, 255, 100)            # your health, on the street and in the HUD


def mul(rgb, k):
    """*rgb* at strength *k*, quantised, so a pulsing glow reuses a few built surfaces."""
    k = round(k * 16) / 16
    return tuple(max(0, min(255, int(c * k))) for c in rgb)


def mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))



@functools.lru_cache(maxsize=256)
def fade_down(w, h, rgb, power=2.0):
    """Light falling off downward from its top edge, black where there is none: blit it added."""
    surf = d.surface((max(1, w), max(1, h)))
    rows, cols = pygame.Surface.get_height(surf), pygame.Surface.get_width(surf)
    for r in range(rows):
        pygame.Surface.fill(surf, mul(rgb, (1 - r / rows) ** power), (0, r, cols, 1))
    return surf


@functools.lru_cache(maxsize=64)
def fade_up(w, h, rgb, power=2.2):
    return pygame.transform.flip(fade_down(w, h, rgb, power), False, True)


@functools.lru_cache(maxsize=64)
def side_glow(w, h, rgb, power=2.0):
    """Light falling off to either side of a line down its middle, black where there is none:
    blit it added.  A laser gate's beam glows like this."""
    surf = d.surface((max(1, w), max(1, h)))
    rows, cols = pygame.Surface.get_height(surf), pygame.Surface.get_width(surf)
    half = cols / 2
    for c in range(cols):
        pygame.Surface.fill(surf, mul(rgb, max(0.0, 1 - abs(c + 0.5 - half) / half) ** power), (c, 0, 1, rows))
    return surf


@functools.lru_cache(maxsize=64)
def soft_dot(r, rgb):
    """A round glow, black outside it: blit it added."""
    surf = d.surface((r * 2, r * 2))
    for i in range(10):
        k = (i + 1) / 10
        d.circle(surf, mul(rgb, k * k), (r, r), max(1, r * (1 - i / 10)))
    return surf


BEAM_ROW = 2                    # how tall the strips a searchlight is made of are


@functools.lru_cache(maxsize=1024)
def beam_row(w, rgb):
    """One strip across a searchlight, soft at both ends, black outside it: blit it added."""
    surf = d.surface((w, BEAM_ROW))
    rows, cols = pygame.Surface.get_height(surf), pygame.Surface.get_width(surf)
    edge = max(1, cols // 3)
    for i in range(edge):
        pygame.Surface.fill(surf, tuple(int(c * (i + 1) / edge) for c in rgb), (i, 0, cols - 2 * i, rows))
    return surf


def searchlight(dest, top, foot, r, rgb, k):
    """A beam from *top* down to a pool of light *r* to each side of *foot*, at strength *k*."""
    (x0, y0), (x1, y1) = top, foot
    n = int((y1 - y0) // BEAM_ROW)
    for i in range(n):
        f = i / n
        w = 2 * round(5 + (r - 5) * f)
        add(dest, beam_row(w, mul(rgb, k * (0.20 + 0.30 * f))), (x0 + (x1 - x0) * f - w / 2, y0 + i * BEAM_ROW))


@functools.lru_cache(maxsize=8)
def circuit_tile(acc):
    """A strip of traces and pads for the road, built once and scrolled with it."""
    w, h = 256, 100
    surf = d.surface((w, h))
    pygame.Surface.fill(surf, (15, 12, 30))
    rng = random.Random(7)
    for _ in range(14):
        x, y = rng.randrange(0, w, 16), rng.randrange(12, h, 12)
        pts = [(x, y)]
        for _ in range(3):
            if rng.random() < 0.5:
                x += rng.choice((-1, 1)) * rng.randrange(16, 64, 16)
            else:
                step = rng.choice((-1, 1)) * 12
                x += step
                y += abs(step) * rng.choice((-1, 1))
            pts.append((x % w, max(10, min(h - 4, y))))
        d.lines(surf, mul(acc, 0.32), False, pts, 1)
        d.circle(surf, mul(acc, 0.5), pts[-1], 2)
    for x in range(0, w, 64):
        d.line(surf, (34, 28, 60), (x, 0), (x, h), 1)
    return surf


@functools.lru_cache(maxsize=64)
def marker_ring(r, rgb, step):
    """A bomb's landing ring, filling in: *step* of 8 is how far the bomb has fallen."""
    f = step / 8
    surf = d.surface((r * 2 + 4, r // 2 + 4), pygame.SRCALPHA)
    d.ellipse(surf, (*rgb, int(50 + 70 * f)), (2, 2, r * 2, r // 2))
    d.ellipse(surf, (*rgb, 230), (2, 2, r * 2, r // 2), 2)
    inner = f * r
    if inner > 4:
        d.ellipse(surf, (255, 255, 255, 140), (r + 2 - inner, r // 4 + 2 - inner / 4, inner * 2, inner / 2), 1)
    return surf


@functools.lru_cache(maxsize=64)
def scan_block(w, h, rgb):
    """A wall's face: opaque, so it never reads as something you pass through, with scanlines."""
    surf = d.surface((w, h))
    pygame.Surface.fill(surf, (14, 18, 36))
    for y in range(2, h, 4):
        d.rect(surf, mul(rgb, 0.16), (0, y, w, 1))
    return surf


_SCRATCH = {}


def scratch(w, h):
    """A black surface of this size to draw light on before adding it: one per size, reused."""
    surf = _SCRATCH.get((w, h))
    if surf is None:
        surf = _SCRATCH[w, h] = d.surface((w, h))
    pygame.Surface.fill(surf, (0, 0, 0))
    return surf


def brackets(surface, r, colour, size=8, width=2):
    """Corner brackets just outside *r*, as the menu marks what is selected."""
    for x, dx in ((r.x, 1), (r.right - 1, -1)):
        d.lines(surface, colour, False, [(x + dx * size, r.y - 3), (x, r.y - 3), (x, r.y + size - 3)], width)
        d.lines(surface, colour, False, [(x + dx * size, r.bottom + 2), (x, r.bottom + 2), (x, r.bottom - size + 2)], width)


def add(surface, src, pos, src_area=None):
    d.blit(surface, src, pos, src_area, pygame.BLEND_RGB_ADD)


_BUILT = (fade_down, fade_up, side_glow, soft_dot, circuit_tile, marker_ring, scan_block)


def clear_caches():
    for built in _BUILT:
        built.cache_clear()
    _SCRATCH.clear()


d.on_scale_change(clear_caches)
