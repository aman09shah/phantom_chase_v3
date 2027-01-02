"""Loads: a crate hung over the street, and the cord that holds it up.

Shoot the cord or dash through it and the crate comes down where it hangs: on the Phantom, if it is under it by then.
Your shots fly back toward the Phantom, so the cord is shot once you are past it.  Cut too early or too late, the crate
only breaks on the street.  It hangs clear over everything, stops nobody and hurts no runner.

The sim (SimCore._update_loads) cuts it, drops it and says whom it crushed; this is where it is, and how it looks.
"""
import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hardlight as hl
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import FIREBALL_SPEED, LOAD_BOTTOM_Y, LOAD_FALL_FRAMES, LOAD_H, LOAD_SPLASH, LOAD_W

GROUND_Y = HEIGHT - 100
AMBER, HOT, DARK = (255, 170, 40), (255, 245, 200), (12, 10, 24)
SURE = 20                       # a cord is lit only for a landing this far inside what it reaches
UNDER = 18                      # a Phantom under it is this thick
MUZZLE = 30                     # a shot is first seen this far from the runner
FRESH = 88                      # a shot with this many frames left was fired a moment ago
PAINTS = ((214, 62, 86), (26, 132, 186), (226, 128, 30))        # a crate's own colour, by where it hangs


class Load:
    """One crate, its middle at *x*.  It hangs by a cord down its middle to the street until that is cut."""

    def __init__(self, x, chunk_id=0):
        self.x, self.chunk_id = x, chunk_id
        self.fell = None                # frames since it was cut; None while it hangs
        self.by = None                  # the seat that cut it: what it does is theirs
        self.ripe = False               # cut now, it lands on a Phantom: its cord and its mark are lit
        self.crushed = set()            # the Phantoms it has come down on, by number: each once
        self.on = None                  # the one it lies on, until that heaves it off

    @property
    def left(self):
        return self.x - LOAD_W / 2

    @property
    def right(self):
        return self.x + LOAD_W / 2

    @property
    def bottom(self):
        """Its underside: falling, on gravity, from where it hung to the street in LOAD_FALL_FRAMES."""
        k = min(1.0, (self.fell or 0) / LOAD_FALL_FRAMES)
        return LOAD_BOTTOM_Y + (GROUND_Y - LOAD_BOTTOM_Y) * k * k

    @property
    def landed(self):
        return self.fell is not None and self.fell >= LOAD_FALL_FRAMES

    def rect(self):
        return pygame.Rect(int(self.left), int(self.bottom) - LOAD_H, LOAD_W, LOAD_H)

    def reach(self):
        """What it hits this frame: itself, and as it breaks on the street a little either side."""
        return self.rect().inflate(2 * LOAD_SPLASH, 0) if self.fell == LOAD_FALL_FRAMES else self.rect()

    def cut_by(self, p, ran_from):
        """Did runner *p*, who was at *ran_from* a frame ago, cut the cord this frame: dashed through it, or shot it?"""
        if p.dash_timer > 0 and min(ran_from, p.world_x) - p.width / 2 <= self.x <= max(ran_from, p.world_x) + p.width / 2:
            return True
        for shot in p.fireballs:
            lo, hi = sorted((shot.x, shot.x - shot.vx))
            if shot.life >= FRESH:              # just fired: it came from the runner, not from where it is first seen
                lo, hi = min(lo, p.world_x), max(hi, p.world_x)
            if shot.active and lo - shot.radius <= self.x <= hi + shot.radius and LOAD_BOTTOM_Y < shot.y < GROUND_Y:
                shot.active = False
                return True
        return False

    def lands_on(self, e, frames):
        """Will Phantom *e*, at the pace it has, be under it *frames* from now?"""
        at, reach = e.world_x + e.vx * frames, LOAD_W / 2 + LOAD_SPLASH + e.width / 2 - SURE
        return abs(at - self.x) < reach

    def shot_lands(self, p, e):
        """Would a shot *p* fired now bring it down on *e*?  Only once past it: a shot goes back."""
        past = p.world_x - self.x
        return 0 < past and self.lands_on(e, max(0, past - MUZZLE) / FIREBALL_SPEED + LOAD_FALL_FRAMES)

    def dash_lands(self, p, e):
        """Would a dash through the cord, from right in front of it, bring it down on *e*?"""
        short = self.x - p.world_x
        return 0 <= short < 110 and self.lands_on(e, short / max(1.0, 2 * p.vx) + LOAD_FALL_FRAMES)

    def draw(self, surface, cam_x, t):
        """It hanging: what holds it, its cord, and the mark on the street where it will land.  Cut, only the mark."""
        sx = self.x - cam_x
        if not -LOAD_W < sx < WIDTH + LOAD_W:
            return
        draw_mark(surface, sx, self.ripe or self.fell is not None)
        top = LOAD_BOTTOM_Y - LOAD_H
        if self.fell is not None:               # let go: its hook springs up, empty
            top -= 30 * (1 - math.exp(-self.fell / 5))
        for dx in (-26, 26):                    # the crane's lines, up out of the picture
            gfx.line(surface, DARK, (sx + dx, 0), (sx + dx * .5, top - 44), 4)
            gfx.line(surface, (150, 156, 190), (sx + dx, 0), (sx + dx * .5, top - 44), 2)
        for dx in (-LOAD_W / 2 + 12, LOAD_W / 2 - 12) if self.fell is None else ():
            gfx.line(surface, DARK, (sx, top - 34), (sx + dx, top + 2), 5)
            gfx.line(surface, (190, 196, 224), (sx, top - 34), (sx + dx, top + 2), 2)
        gfx.rect(surface, DARK, (sx - 20, top - 52, 40, 22), 0, 5)
        gfx.rect(surface, AMBER, (sx - 20, top - 52, 40, 22), 2, 5)
        if self.fell is not None:
            return
        gfx.blit(surface, crate(self.paint), (sx - LOAD_W / 2, top))
        self._draw_cord(surface, sx, t)

    def _draw_cord(self, surface, sx, t):
        """The cord, taut from the crate's latch to a winch in the street: what is cut."""
        glow = hl.side_glow(44 if self.ripe else 28, GROUND_Y - LOAD_BOTTOM_Y, hl.mul(AMBER, .9 if self.ripe else .5))
        hl.add(surface, glow, (sx - (22 if self.ripe else 14), LOAD_BOTTOM_Y))
        gfx.line(surface, DARK, (sx, LOAD_BOTTOM_Y), (sx, GROUND_Y - 10), 8)
        gfx.line(surface, HOT if self.ripe else AMBER, (sx, LOAD_BOTTOM_Y), (sx, GROUND_Y - 10), 5 if self.ripe else 4)
        for i in range(4):                      # its strain running down it
            y = LOAD_BOTTOM_Y + ((t * 130 + i * 84) % (GROUND_Y - LOAD_BOTTOM_Y - 14))
            gfx.line(surface, (255, 255, 255), (sx, y), (sx, y + 12), 3)
        gfx.rect(surface, DARK, (sx - 13, LOAD_BOTTOM_Y - 8, 26, 16), 0, 4)
        gfx.rect(surface, AMBER, (sx - 13, LOAD_BOTTOM_Y - 8, 26, 16), 2, 4)
        gfx.polygon(surface, DARK, ((sx - 17, GROUND_Y), (sx - 9, GROUND_Y - 16), (sx + 9, GROUND_Y - 16), (sx + 17, GROUND_Y)))
        gfx.lines(surface, AMBER, False, ((sx - 17, GROUND_Y), (sx - 9, GROUND_Y - 16), (sx + 9, GROUND_Y - 16), (sx + 17, GROUND_Y)), 2)

    @property
    def paint(self):
        return PAINTS[int(self.x) % len(PAINTS)]

    def draw_falling(self, surface, cam_x):
        """It coming down, in front of the Phantom it comes down on, its cut cord whipping up after it."""
        sx = self.x - cam_x
        if self.fell is None or not -LOAD_W < sx < WIDTH + LOAD_W:
            return
        box = self.rect()
        if self.landed:                         # on the Phantom: it bounces once, and lies on what is left
            on = self.fell - LOAD_FALL_FRAMES
            side = 0 if self.on is None else max(-1.0, min(1.0, (self.x - self.on.world_x) / (LOAD_W / 2)))
            lean = math.asin(UNDER / LOAD_W) * side     # its far end on the street, this one on the Phantom
            up = UNDER * (1 - abs(side)) + 12 * abs(math.sin(on / 3)) * math.exp(-on / 4)
            half = LOAD_H / 2 * math.cos(lean) + LOAD_W / 2 * abs(math.sin(lean))
            turned = pygame.transform.rotozoom(crate(self.paint), -math.degrees(lean), 1)
            at = gfx.pt((sx, GROUND_Y - up - half))
            pygame.Surface.blit(surface, turned, turned.get_rect(center=at) if type(turned) is pygame.Surface
                                else pygame.Rect(at[0] - pygame.Surface.get_width(turned) // 2, at[1] - pygame.Surface.get_height(turned) // 2, 1, 1))
            return
        for dx in (-LOAD_W / 2 + 14, 0, LOAD_W / 2 - 14):       # the air it leaves
            tall = 1.0 * (box.top - (LOAD_BOTTOM_Y - LOAD_H))
            if tall > 8:
                gfx.line(surface, (255, 236, 200), (sx + dx, box.top - min(tall, 120)), (sx + dx, box.top - 4), 2)
        whip = [(sx + math.sin(i * 1.3 + self.fell) * (4 + 3 * i), LOAD_BOTTOM_Y - LOAD_H - 34 + i * 13 - self.fell * 5) for i in range(7)]
        gfx.lines(surface, AMBER, False, whip, 3)
        gfx.blit(surface, crate(self.paint), (sx - LOAD_W / 2, box.top))


def draw_mark(surface, sx, lit):
    """Where it will land: amber stripes along the street's edge, alight when a cut now would catch a Phantom there."""
    gfx.blit(surface, _mark(lit), (sx - LOAD_W / 2, GROUND_Y))
    if lit:
        hl.add(surface, hl.fade_up(LOAD_W, 46, hl.mul(AMBER, .7)), (sx - LOAD_W / 2, GROUND_Y - 46))


@gfx.cached(maxsize=4)
def _mark(lit):
    surf = gfx.surface((LOAD_W, 14), pygame.SRCALPHA)
    gfx.fill(surf, (*DARK, 255))
    for x in range(-14, LOAD_W, 28):
        gfx.polygon(surf, HOT if lit else AMBER, ((x + 10, 0), (x + 24, 0), (x + 14, 14), (x, 14)))
    return surf


@gfx.cached(maxsize=8)
def crate(paint):
    """A shipping crate: ribbed in its own colour, heavy corners, a striped sill under it."""
    w, h = LOAD_W, LOAD_H
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    low = hl.mix(paint, DARK, .55)
    gfx.rect(surf, DARK, (0, 0, w, h), 0, 4)
    gfx.rect(surf, paint, (3, 3, w - 6, h - 6), 0, 3)
    for x in range(16, w - 18, 14):
        gfx.rect(surf, low, (x, 13, 6, h - 36))
        gfx.line(surf, hl.mix(paint, (255, 255, 255), .45), (x + 7, 13), (x + 7, h - 24), 1)
    gfx.rect(surf, hl.mix(paint, (255, 255, 255), .5), (3, 3, w - 6, 5))
    gfx.rect(surf, DARK, (3, h - 19, w - 6, 16))
    for x in range(4, w - 20, 24):
        gfx.polygon(surf, AMBER, ((x + 10, h - 17), (x + 20, h - 17), (x + 12, h - 5), (x + 2, h - 5)))
    plate = pygame.Rect(w // 2 - 34, 24, 68, 32)
    gfx.rect(surf, DARK, plate, 0, 3)
    gfx.rect(surf, AMBER, plate, 2, 3)
    cx = plate.centerx                          # what it is for, in a picture: a weight, coming down
    gfx.polygon(surf, AMBER, ((cx - 15, plate.y + 7), (cx + 15, plate.y + 7), (cx, plate.bottom - 6)))
    for x in (2, w - 14):
        for y in (2, h - 14):
            gfx.rect(surf, (58, 54, 84), (x, y, 12, 12), 0, 2)
            gfx.rect(surf, (150, 150, 190), (x, y, 12, 12), 1, 2)
    return surf


@functools.lru_cache(maxsize=1)
def _pages():
    return [pygame.Surface((1, 1), pygame.SRCALPHA)]


def draw_flat(surface, feet, k, draw):
    """What *draw*(surface) draws round *feet*, squashed to *k* of its height on the street, and as much wider."""
    w, h = 220, 200
    (x0, y0), (pw, ph) = gfx.pt((feet[0] - w / 2, feet[1] - h)), gfx.sized((w, h + 20))
    page = _pages()[0]
    if page.get_size() != surface.get_size() or type(page) is not type(surface):
        page = _pages()[0] = gfx.surface(surface.get_size(), pygame.SRCALPHA)
    pygame.Surface.fill(page, (0, 0, 0, 0), (x0, y0, pw, ph))
    draw(page)
    cut = pygame.Rect(x0, y0, pw, gfx.px(h)).clip((0, 0), pygame.Surface.get_size(page))
    if cut.w < 2 or cut.h < 2:
        return
    wide = 1 + (1 - k) * .55
    size = max(1, round(cut.w * wide)), max(1, round(cut.h * k))
    flat = pygame.transform.smoothscale(pygame.Surface.subsurface(page, cut), size)
    fx, fy = gfx.pt(feet)
    pygame.Surface.blit(surface, flat, (round(fx - (fx - cut.x) * wide), fy - size[1]))
