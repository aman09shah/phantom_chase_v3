"""The coin: a gold disc with a dark rim, an inner ring, a stamped bar and a glint, turning as it
floats on the street and standing still as an icon in the HUD and the menus.

Aman chose it on 14 November, over a neon hex chip, a notched arcade token and a pixel coin, to
replace a yellow disc with a white ring and a red dot that read as a target, not as money, inside
a glow that came out olive over the dark street.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx

GOLD = (255, 196, 40)
GOLD_DARK = (196, 112, 18)
GOLD_LIGHT = (255, 240, 150)
RIM = (120, 60, 10)
GLOW = (255, 170, 30)

STREET_R = 11           # a coin on the street, in game units
SPIN_HZ = 1.0           # turns a second
STEPS = 24              # faces baked for one turn
EDGE_ON = 0.35          # turned this far from face-on, the rim's thickness shows behind it
_SS = 4                 # painted at this many times the real pixels, then smoothed down


def paint_face(s, x, y, r):
    """The coin's face, r across in *s*'s own pixels, at (x, y).  The HUD's icons paint with it too."""
    pygame.draw.circle(s, RIM, (x, y), r)
    pygame.draw.circle(s, GOLD, (x, y), r - max(1.0, r * 0.13))
    pygame.draw.circle(s, GOLD_DARK, (x, y), r * 0.66, max(1, round(r * 0.16)))
    bw, bh = max(2.0, r * 0.22), r * 0.8                            # the stamped bar
    pygame.draw.rect(s, GOLD_DARK, (x - bw / 2, y - bh / 2, bw, bh), border_radius=max(1, round(bw / 2)))
    pygame.draw.circle(s, GOLD_LIGHT, (x - r * 0.42, y - r * 0.42), max(1.5, r * 0.18))   # the glint


def spin_at(t, phase):
    """Where in its turn a coin is, 0..1, at *t* seconds: *phase* (radians) staggers its neighbours."""
    return (t * SPIN_HZ + phase / (2 * math.pi)) % 1.0


@functools.lru_cache(maxsize=256)
def frame(r, step):
    """The coin, r game units across, at one of STEPS points of its turn.  Shared: never draw on it."""
    box = 2 * r + 4
    k = gfx.scale * _SS
    side = max(1, round(box * k))
    big = pygame.Surface((side, side), pygame.SRCALPHA)
    c, rr = side / 2, r * k
    squeeze = abs(math.cos(2 * math.pi * step / STEPS))
    if squeeze < EDGE_ON:
        rim = pygame.Rect(0, 0, max(3, round(r * 0.35 * k)), round(2 * rr))
        rim.center = (round(c), round(c))
        pygame.draw.rect(big, GOLD_DARK, rim, border_radius=round(k))
        pygame.draw.line(big, GOLD_LIGHT, (rim.centerx, rim.top + 2 * k), (rim.centerx, rim.bottom - 3 * k),
                         max(1, round(k)))
    face = pygame.Surface((side, side), pygame.SRCALPHA)
    paint_face(face, c, c, rr)
    turned = pygame.transform.smoothscale(face, (max(1, round(side * squeeze)), side))
    big.blit(turned, turned.get_rect(center=(round(c), round(c))))
    out = gfx.surface((box, box), pygame.SRCALPHA)
    pygame.transform.smoothscale(big, pygame.Surface.get_size(out), out)
    return out


@functools.lru_cache(maxsize=16)
def glow(r):
    """A soft warm light around a coin r across, to add onto what is under it (BLEND_RGB_ADD)."""
    g = r + 4
    surf = gfx.surface((4 * g, 4 * g))
    surf.fill((0, 0, 0))
    centre, reach = gfx.pt((2 * g, 2 * g)), gfx.px(2 * g)
    for i in range(reach, 0, -1):
        a = 0.45 * (1 - i / reach) ** 1.6                # premultiplied: an added blit ignores alpha
        pygame.draw.circle(surf, tuple(int(v * a) for v in GLOW), centre, i)
    return surf


gfx.on_scale_change(frame.cache_clear)
gfx.on_scale_change(glow.cache_clear)


def draw(surface, x, y, r=STREET_R, spin=0.0, lit=True):
    """The coin centred on (x, y), *spin* of the way through its turn, in its glow if *lit*."""
    if lit:
        g = r + 4
        gfx.blit(surface, glow(r), (x - 2 * g, y - 2 * g), special_flags=pygame.BLEND_RGB_ADD)
    img = frame(r, round(spin * STEPS) % STEPS)
    w, h = img.get_size()
    gfx.blit(surface, img, (x - w / 2, y - h / 2))
