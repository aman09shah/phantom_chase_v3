"""Event words stamped onto the run: CROSSFIRE!, SPIKED!, PERFECT DASH! and the rest.

They used to rise as flat text.  Aman's visuals list (item 12) asked for impact lettering instead:
each word slams in with a scale-pop, shards burst off it as it lands -- the same family as the
bulkhead's shatter -- and each has its own colour and a small icon
beside it (a spike, a vent's arrows, a crosshair...).

A word stays readable at speed (thick dark edge round every letter, and the pop is over in a
tenth of a second) and never covers the runner or the Phantom: it is set above the one it is
about, and pushed up clear of any other figure it would overlap, however big it is mid-pop.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import icons
from phantom_chase.anim import in_quad, out_cubic
from phantom_chase.render import text_surface

POP_S = 0.1                     # slammed in from big, landing at full size this far in...
POP_FROM = 1.7                  # ...from this much bigger
SHARD_S = 0.45                  # ...where its shards fly off, gone by this long after
CLEAR_GAP = 6                   # kept this far off a figure it would otherwise cover
EDGE = (10, 10, 24)
SHINE = (255, 255, 255)

# A word's look, by what it is about: (colour, icon).  An icon is one drawn below, or one of the
# shared icon sheet's (icons.NAMES).
STYLES = {
    'crossfire': ((255, 100, 0), 'crosshair'),
    'shield': ((255, 255, 255), 'shield'),        # the shield's blue is lost on a day sky
    'spikes': ((255, 90, 120), 'spike'),          # the spikes' own current
    'load': ((255, 170, 40), 'crate'),            # a load's amber
    'cracked': ((255, 160, 40), 'crate'),         # what breaks is amber
    'vent': ((70, 140, 255), 'vent'),             # a vent's blue, deep enough to read on its white
    'counter': ((0, 255, 255), 'counter'),
    'point_blank': ((0, 255, 255), 'bullseye'),
    'caged': ((120, 250, 255), 'blaster'),
    'overload': ((255, 90, 225), 'blaster'),
    'blasted': (None, 'trap'),                    # the trap's own colour, given by the game
    'echo': (None, 'trap'),
    'perfect': ((0, 255, 255), 'dash'),
    'adrenaline': ((255, 70, 200), 'bolt'),
    'resisted': ((200, 220, 255), 'shield_cracked'),
    'reversal': (None, 'chevrons'),               # the Reversal's yellow, given by the game
    'slip': ((230, 120, 255), 'slip'),            # a Phase Shift's violet: its pillar got out of the way of
}


def _spike(surf, c, x, y, s, colour):
    for i in (-1, 0, 1):
        bx = x + i * s * 0.62
        tall = s * (1.0 if i == 0 else 0.72)
        pts = [(bx - s * 0.3, y + s * 0.5), (bx, y + s * 0.5 - tall), (bx + s * 0.3, y + s * 0.5)]
        gfx.polygon(surf, colour, pts)
        gfx.polygon(surf, EDGE, pts, 1)


def _vent(surf, c, x, y, s, colour):
    for dx in (-0.36, 0.36):                      # two arrows bearing down: the vent turned
        ax = x + dx * s
        gfx.rect(surf, colour, (ax - s * 0.1, y - s * 0.5, s * 0.2, s * 0.5))
        gfx.polygon(surf, colour, [(ax - s * 0.3, y), (ax + s * 0.3, y), (ax, y + s * 0.42)])
    gfx.rect(surf, SHINE, (x - s * 0.6, y + s * 0.5, s * 1.2, max(2, s * 0.1)))


def _crate(surf, c, x, y, s, colour):
    gfx.rect(surf, colour, (x - s * .5, y - s * .55, s, s * .6))                # a crate, and what is under it
    gfx.rect(surf, EDGE, (x - s * .5, y - s * .55, s, s * .6), 2)
    for dx in (-.2, .2):
        gfx.line(surf, EDGE, (x + dx * s, y - s * .5), (x + dx * s, y), 2)
    gfx.line(surf, SHINE, (x - s * .62, y + s * .3), (x + s * .62, y + s * .3), max(2, int(s * .16)))


def _crosshair(surf, c, x, y, s, colour):
    w = max(2, int(s * 0.14))
    gfx.circle(surf, colour, (x, y), s * 0.42, w)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        gfx.line(surf, colour, (x + dx * s * 0.2, y + dy * s * 0.2), (x + dx * s * 0.58, y + dy * s * 0.58), w)


def _bullseye(surf, c, x, y, s, colour):
    _crosshair(surf, c, x, y, s, colour)
    gfx.circle(surf, SHINE, (x, y), max(2, s * 0.13))


def _counter(surf, c, x, y, s, colour):
    w = max(2, int(s * 0.14))                     # a shot sent back the way it came
    gfx.arc(surf, colour, (x - s * 0.45, y - s * 0.4, s * 0.9, s * 0.8), 0.2, math.pi, w)
    gfx.polygon(surf, colour, [(x - s * 0.62, y - s * 0.05), (x - s * 0.22, y - s * 0.05), (x - s * 0.42, y + s * 0.3)])
    gfx.line(surf, SHINE, (x + s * 0.1, y + s * 0.3), (x + s * 0.55, y + s * 0.3), w)


def _bolt(surf, c, x, y, s, colour):
    pts = [(x + s * 0.12, y - s * 0.55), (x - s * 0.32, y + s * 0.06), (x - s * 0.02, y + s * 0.06),
           (x - s * 0.14, y + s * 0.55), (x + s * 0.32, y - s * 0.08), (x + s * 0.02, y - s * 0.08)]
    gfx.polygon(surf, colour, pts)
    gfx.polygon(surf, SHINE, pts, 1)


def _shield_pts(x, y, s):
    return [(x - s * 0.42, y - s * 0.45), (x + s * 0.42, y - s * 0.45), (x + s * 0.42, y + s * 0.02),
            (x, y + s * 0.52), (x - s * 0.42, y + s * 0.02)]


def _shield(surf, c, x, y, s, colour):
    gfx.polygon(surf, colour, _shield_pts(x, y, s))
    gfx.polygon(surf, EDGE, _shield_pts(x, y, s * 0.55), 2)


def _shield_cracked(surf, c, x, y, s, colour):
    gfx.polygon(surf, colour, _shield_pts(x, y, s))
    w = max(2, int(s * 0.1))                      # a stun that glanced off: cracked, holding
    gfx.lines(surf, EDGE, False, [(x - s * 0.05, y - s * 0.45), (x + s * 0.1, y - s * 0.15),
                                  (x - s * 0.08, y + s * 0.05), (x + s * 0.06, y + s * 0.4)], w)


def _chevrons(surf, c, x, y, s, colour):
    for dx in (-0.2, 0.2):                        # the chase turned round
        cx = x + dx * s
        pts = [(cx + s * 0.18, y - s * 0.42), (cx - s * 0.22, y), (cx + s * 0.18, y + s * 0.42)]
        gfx.lines(surf, colour, False, pts, max(3, int(s * 0.18)))


def _slip(surf, c, x, y, s, colour):
    pillar = (x - s * 0.02, y - s * 0.58, s * 0.26, s * 0.92)   # its pillar, come up empty...
    gfx.rect(surf, colour, pillar)
    gfx.rect(surf, SHINE, (pillar[0] + s * 0.08, pillar[1], s * 0.08, pillar[3]))
    w = max(3, int(s * 0.16))                     # ...and the runner gone past it
    path = [(x - s * 0.62, y + s * 0.42), (x - s * 0.1, y + s * 0.5), (x + s * 0.42, y + s * 0.4)]
    gfx.lines(surf, EDGE, False, path, w + 2)
    gfx.lines(surf, SHINE, False, path, w)
    tip = (x + s * 0.62, y + s * 0.3)
    gfx.polygon(surf, SHINE, [tip, (x + s * 0.3, y + s * 0.2), (x + s * 0.4, y + s * 0.6)])


PAINTERS = {'crate': _crate, 'slip': _slip, 'spike': _spike, 'vent': _vent, 'crosshair': _crosshair, 'bullseye': _bullseye,
            'counter': _counter, 'bolt': _bolt, 'shield': _shield, 'shield_cracked': _shield_cracked,
            'chevrons': _chevrons}


@functools.lru_cache(maxsize=64)
def _plate(word, px, colour, icon):
    """The stamp at rest: a dark badge with the icon, then the word, edged thick in dark ink."""
    text = text_surface(word, px, colour)
    edge = text_surface(word, px, EDGE)
    tw, th = text.get_size()
    badge = int(th * 1.05) if icon else 0
    pad = 4
    w, h = badge + (8 if icon else 0) + tw + 2 * pad, max(th, badge) + 2 * pad + 3
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    if icon:
        cx, cy, r = pad + badge / 2, h / 2, badge / 2
        gfx.circle(surf, EDGE, (cx, cy), r)
        gfx.circle(surf, colour, (cx, cy), r, max(2, int(r * 0.14)))
        if icon in PAINTERS:
            PAINTERS[icon](surf, None, cx, cy, r * 1.15, colour)
        else:
            img = icons.image(icon, int(r * 1.5))
            gfx.blit(surf, img, (round(cx - img.get_width() / 2), round(cy - img.get_height() / 2)))
    tx, ty = pad + badge + (8 if icon else 0), (h - th) / 2 - 1
    for dx in (-3, -2, 0, 2, 3):
        for dy in (-3, -2, 0, 2, 3):
            if abs(dx) + abs(dy) and abs(dx) + abs(dy) <= 4:
                gfx.blit(surf, edge, (tx + dx, ty + dy))
    gfx.blit(surf, edge, (tx + 2, ty + 4))                # its weight, pressed down
    gfx.blit(surf, text, (tx, ty))
    return surf


gfx.on_scale_change(_plate.cache_clear)


def scale_at(age):
    """How big the stamp is *age* seconds in: slammed down from POP_FROM, a jolt as it lands."""
    if age < POP_S:
        return POP_FROM - (POP_FROM - 1.0) * in_quad(age / POP_S)
    since = age - POP_S
    return 1.0 + 0.12 * math.exp(-since * 20) * math.cos(since * 42)


def box(word, px, colour, icon, age, centre_x, bottom, clear=(), width=1280):
    """Where the stamp is drawn: centred on *centre_x* with its foot at *bottom* (above the figure
    it is about), pushed up clear of every rect in *clear*, and kept on the screen's width."""
    pw, ph = _plate(word, px, colour, icon).get_size()
    k = scale_at(age)
    w, h = round(pw * k), round(ph * k)
    r = pygame.Rect(0, 0, w, h)
    r.midbottom = (round(centre_x), round(bottom))
    r.x = max(10, min(width - w - 10, r.x))
    moved = True
    while moved:                                          # up and over whatever it would cover
        moved = False
        for c in clear:
            if c is not None and r.colliderect(c.inflate(2 * CLEAR_GAP, 2 * CLEAR_GAP)):
                r.bottom = c.top - CLEAR_GAP - 1
                moved = True
    return r


def draw(surface, word, px, colour, icon, age, alpha, centre_x, bottom, clear=(), width=1280):
    """Stamp *word* for this frame; returns the rect it covers (its shards fly free of it)."""
    plate = _plate(word, px, colour, icon)
    r = box(word, px, colour, icon, age, centre_x, bottom, clear, width)
    img = plate if r.size == plate.get_size() else gfx.wrap(
        pygame.transform.smoothscale(plate, gfx.sized(r.size)))
    if alpha < 255:
        img = img.copy() if img is plate else img
        img.set_alpha(max(0, int(alpha)))
    gfx.blit(surface, img, r.topleft)
    if POP_S <= age < POP_S + SHARD_S:                    # the shards, thrown off as it lands
        u = (age - POP_S) / SHARD_S
        cx, cy = r.center
        for i in range(12):
            a = i * math.tau / 12 + 0.25
            speed = 70 + 34 * (i % 3)
            sx = cx + math.cos(a) * (r.w / 2 * 0.9 + speed * out_cubic(u))
            sy = cy + math.sin(a) * (r.h / 2 + speed * 0.45 * out_cubic(u)) + 90 * u * u
            size = (9 - 3 * (i % 2)) * (1 - u) + 0.5
            spin = a + u * (7 + i % 3)
            pts = [(sx + math.cos(spin + j * 2.2) * size, sy + math.sin(spin + j * 2.2) * size) for j in range(3)]
            gfx.polygon(surface, colour if i % 3 else SHINE, pts)
            if size > 3:
                gfx.polygon(surface, EDGE, pts, 1)
    return r
