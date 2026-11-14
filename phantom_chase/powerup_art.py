"""Power-ups on the street: a neon hex capsule in the power-up's colour, its own picture on a dark
face -- the HUD's shield, bolt and magnet, the heal's plus, the surge's battery -- in a soft glow.

Aman chose it on 14 November, over a glass orb, the bare picture turning and a drone pod.  Shield,
speed and magnet were one diamond in three colours, told apart by colour alone; a hexagon is not
round like the coin, and the picture says what it does.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hud

VOID = (8, 8, 18)
WHITE = (255, 255, 255)
# The HUD's chip colours, so the capsule and the chip it becomes are one colour
COLOUR = {'shield': hud.EFFECT_COLOUR['shield'], 'speed': hud.NEON_YELLOW, 'magnet': hud.NEON_PINK,
          'heal': hud.NEON_GREEN, 'surge': hud.ICON_COLOUR['surge']}
R = 21                  # the capsule's corner radius, in game units
HEAL_R = 25             # the heal, bigger: it is what you need when you are low on pips
ICON_SHARE = 1.05       # the picture's size, as a share of R
_SS = 4


def radius(kind):
    return HEAL_R if kind == 'heal' else R


def _hex(cx, cy, r):
    """Pointed at the top and bottom, flat at the sides."""
    return [(cx + r * math.cos(math.pi / 6 + k * math.pi / 3), cy + r * math.sin(math.pi / 6 + k * math.pi / 3))
            for k in range(6)]


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


@functools.lru_cache(maxsize=16)
def capsule(kind):
    """The capsule, (2r+6) game units square.  Shared: never draw on it."""
    r = radius(kind)
    col = COLOUR[kind]
    box = 2 * r + 6
    k = gfx.scale * _SS
    side = max(1, round(box * k))
    big = pygame.Surface((side, side), pygame.SRCALPHA)
    c = side / 2
    pygame.draw.polygon(big, (*_mix(col, VOID, 0.8), 255), _hex(c, c, r * k))
    pygame.draw.polygon(big, col, _hex(c, c, r * k), max(1, round(3 * k)))
    pygame.draw.polygon(big, _mix(col, WHITE, 0.5), _hex(c, c, (r - 6) * k), max(1, round(k)))
    out = gfx.surface((box, box), pygame.SRCALPHA)
    pygame.transform.smoothscale(big, pygame.Surface.get_size(out), out)
    pic = hud.icon(kind, round(r * ICON_SHARE))
    w, h = pic.get_size()
    gfx.blit(out, pic, (box / 2 - w / 2, box / 2 - h / 2))
    return out


@functools.lru_cache(maxsize=16)
def glow(kind):
    """A soft light in its colour, to add onto what is under it (BLEND_RGB_ADD)."""
    g = radius(kind) + 2
    surf = gfx.surface((4 * g, 4 * g))
    surf.fill((0, 0, 0))
    centre, reach = gfx.pt((2 * g, 2 * g)), gfx.px(2 * g)
    for i in range(reach, 0, -1):
        a = 0.5 * (1 - i / reach) ** 1.6                # premultiplied: an added blit ignores alpha
        pygame.draw.circle(surf, tuple(int(v * a) for v in COLOUR[kind]), centre, i)
    return surf


gfx.on_scale_change(capsule.cache_clear)
gfx.on_scale_change(glow.cache_clear)


def draw(surface, x, y, kind):
    """The power-up centred on (x, y), in its glow."""
    g = radius(kind) + 2
    gfx.blit(surface, glow(kind), (x - 2 * g, y - 2 * g), special_flags=pygame.BLEND_RGB_ADD)
    img = capsule(kind)
    w, h = img.get_size()
    gfx.blit(surface, img, (x - w / 2, y - h / 2))
