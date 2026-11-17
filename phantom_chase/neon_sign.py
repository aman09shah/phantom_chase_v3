"""A district's name as a neon sign over the run: its emblem beside the name, flickering on.

It used to fade in and out as plain lettering.  Aman's visuals list (item 13) asked for a sign
that buzzes on -- a couple of stutters, then steady, then a fade -- with the district's emblem
(assets/icons/district_<key>.png) beside its name.  The tubes are edged in dark ink, as the
stamped event words are, so the name reads at speed on a day sky as well as at night.
"""

import functools

import pygame

from phantom_chase import draw as gfx
from phantom_chase import icons
from phantom_chase.render import text_surface

EDGE = (10, 10, 24)
GLOW = 20                       # how far the tubes' glow spreads past them
GAP = 16                        # between the emblem and the name

# The stutter as it comes on: (until this many seconds in, how lit).  Steady after the last.
NAME_FLICKER = ((0.05, 1.0), (0.11, 0.0), (0.15, 0.85), (0.25, 0.0), (0.29, 0.6), (0.33, 0.1))
EMBLEM_FLICKER = ((0.08, 0.0), (0.12, 1.0), (0.2, 0.0), (0.27, 0.9), (0.31, 0.0))
LIT_BY_S = 0.33                 # steady from here on


def lit(age, flicker=NAME_FLICKER):
    """How lit a tube is *age* seconds after the sign is switched on: 0 dark, 1 full."""
    if age < 0:
        return 0.0
    for until, level in flicker:
        if age < until:
            return level
    return 1.0


def _tint(colour, k):
    return tuple(round(c + (255 - c) * k) for c in colour)


def _blur(surf, radius):
    return gfx.wrap(pygame.transform.gaussian_blur(surf, max(1, gfx.px(radius))))


def _halo(img, size):
    """The tubes' glow: a tight bright blur over a wide soft one."""
    flat = gfx.surface(size, pygame.SRCALPHA)
    flat.fill((0, 0, 0, 0))
    gfx.blit(flat, img, (GLOW, GLOW))
    out = _blur(flat, GLOW // 2)
    gfx.blit(out, _blur(flat, GLOW // 5), (0, 0))
    return out


def _inked(text, px, colour, pad):
    """The name's tubes: the colour, a pale core along them, and a thick dark edge round them."""
    body = text_surface(text, px, colour)
    core = text_surface(text, px, _tint(colour, 0.6), 200)
    edge = text_surface(text, px, EDGE)
    w, h = body.get_size()
    surf = gfx.surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    for dx in (-3, -2, 0, 2, 3):
        for dy in (-3, -2, 0, 2, 3):
            if abs(dx) + abs(dy) and abs(dx) + abs(dy) <= 4:
                gfx.blit(surf, edge, (pad + dx, pad + dy))
    gfx.blit(surf, body, (pad, pad))
    gfx.blit(surf, core, (pad - 1, pad - 1))
    return surf


@functools.lru_cache(maxsize=16)
def parts(name, px, colour, emblem):
    """(lit name, dark name, its glow, lit emblem, dark emblem, emblem glow, emblem size) at rest.

    The dark parts are the sign switched off: the same tubes, unlit, so a stutter shows the
    sign going dark rather than vanishing."""
    name_lit = _inked(name, px, colour, GLOW)
    name_dark = _inked(name, px, tuple(int(c * 0.28) for c in colour), GLOW)
    halo = _halo(text_surface(name, px, colour), name_lit.get_size())
    if not emblem:
        return name_lit, name_dark, halo, None, None, None, 0
    size = int(px * 0.95)
    img = icons.image(emblem, size)
    em_lit = gfx.surface((size + 2 * GLOW, size + 2 * GLOW), pygame.SRCALPHA)
    em_lit.fill((0, 0, 0, 0))
    gfx.blit(em_lit, img, (GLOW, GLOW))
    em_dark = em_lit.copy()
    em_dark.fill((70, 70, 80, 255), special_flags=pygame.BLEND_RGBA_MULT)
    em_halo = _halo(img, em_lit.get_size())
    return name_lit, name_dark, halo, em_lit, em_dark, em_halo, size


gfx.on_scale_change(parts.cache_clear)


def size(name, px, colour, emblem):
    """(w, h) of the sign's tubes, emblem and name, without their glow."""
    name_lit, *_rest, em_size = parts(name, px, colour, emblem)
    w, h = name_lit.get_width() - 2 * GLOW, name_lit.get_height() - 2 * GLOW
    return (w + (em_size + GAP if em_size else 0), max(h, em_size))


def rect(name, px, colour, emblem, centre_x, top):
    w, h = size(name, px, colour, emblem)
    return pygame.Rect(round(centre_x - w / 2), top, w, h)


def _put(surface, img, pos, alpha):
    if alpha <= 0:
        return
    img = img.copy()
    img.set_alpha(min(255, int(alpha)))
    gfx.blit(surface, img, pos)


def draw(surface, name, px, colour, emblem, age, alpha, centre_x, top):
    """The sign for this frame, *age* seconds after it came on, at most *alpha* opaque.  Its
    tubes' top edge is at *top*, the whole of it (emblem and name) centred on *centre_x*."""
    name_lit, name_dark, halo, em_lit, em_dark, em_halo, em_size = parts(name, px, colour, emblem)
    r = rect(name, px, colour, emblem, centre_x, top)
    nh = name_lit.get_height() - 2 * GLOW
    h = r.h
    x = r.x
    if em_size:
        on = lit(age, EMBLEM_FLICKER)
        pos = (x - GLOW, top + (h - em_size) // 2 - GLOW)
        _put(surface, em_dark, pos, alpha * (1 - on))
        _put(surface, em_halo, pos, alpha * on)
        _put(surface, em_lit, pos, alpha * on)
        x += em_size + GAP
    on = lit(age)
    pos = (x - GLOW, top + (h - nh) // 2 - GLOW)
    _put(surface, name_dark, pos, alpha * (1 - on))
    _put(surface, halo, pos, alpha * on)
    _put(surface, name_lit, pos, alpha * on)
    return r
