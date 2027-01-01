"""The middle of the street: decks with a ramp up to them, cargo haulers to land on and ride, and deep in a run rails to grind.

Between the low ledges and the skyline there was nothing, for up to a dozen seconds at a stretch.  These fill it, and both are a
choice: the street runs on under them untouched.  They are thin: you come up through one from below and land on its top, so none
can bump a head, hold a runner against its end or shut them in.

They stand in the world's list of platforms and answer for what a platform does (Platform, in phantoms_assasin.py): where its
top is at a place along it (top_at), and what of it a body meets (footing).
"""
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hardlight as hl
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (DECK_THICK, HAULER_CRUISE_Y, HAULER_LEAVES_FRAMES, HAULER_PACE, HAULER_RISE, HAULER_W, RAIL_SAG,
                                  RAIL_Y, RAMP_FOOT, RAMP_LIP, RAMP_W, THIN_STEP_PX)

GROUND_Y = HEIGHT - 100
RAIL_HOT, LIT = 40, (255, 200, 60)      # how long a rail glows after you; the end of a span, where you jump
WHITE, SLAB, STEEL, SHADE = (255, 255, 255), (20, 16, 38), (46, 40, 74), (30, 25, 52)


class Deck:
    """A long deck half way up, level from end to end."""
    thin = sky = True                       # sky: a tier of its own to the walls, spikes and coins of the street under it
    ramp = rail = route = moving = is_ground = open_left = open_right = False
    low = 0                                 # how much of it, from its left end, hangs low over the street: no wall stands under that
    flies = False                           # it moves along the street: nothing is left lying on it
    edge, accent = (0, 255, 255), (180, 60, 255)

    def __init__(self, x, y, width, chunk_id=0):
        self.x, self.y, self.width, self.height, self.chunk_id = x, y, width, DECK_THICK, chunk_id

    def update(self, t):
        pass

    def top_at(self, x):
        return self.y

    def get_rect(self):
        return pygame.Rect(int(self.x), int(self.y), int(self.width), self.height)

    def over(self, x, half=0):
        return self.x - half <= x <= self.x + self.width + half

    def footing(self, body):
        """What *body* meets of it: its top under their feet, or nothing if their feet are not at it yet."""
        top = int(self.top_at(body.centerx))
        if not self.over(body.centerx, body.width // 2) or body.bottom - top > THIN_STEP_PX:
            return None
        return pygame.Rect(body.centerx - 200, top, 400, self.height)       # it has no ends to run into

    # ---- how it looks
    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if -self.width - 60 < sx < WIDTH + 60:
            self._draw(surface, sx, t)

    def _draw(self, surface, sx, t):
        """A roadway on a lattice, its rail in the district's neon as every ledge's is."""
        w, y, edge, acc = self.width, self.y, self.edge, self.accent
        hl.add(surface, hl.fade_down(max(8, w - 16), 54, hl.mul(edge, 0.3)), (sx + 8, y + 34))
        gfx.polygon(surface, SLAB, [(sx, y), (sx + w, y), (sx + w, y + 12), (sx, y + 12)])
        gfx.line(surface, STEEL, (sx + 14, y + 34), (sx + w - 14, y + 34), 4)
        n = max(2, round((w - 28) / 38))
        for i in range(n):
            a, b = sx + 14 + (w - 28) * i / n, sx + 14 + (w - 28) * (i + 1) / n
            gfx.line(surface, SHADE, (a, y + 34), ((a + b) / 2, y + 12), 4)
            gfx.line(surface, SHADE, ((a + b) / 2, y + 12), (b, y + 34), 4)
            gfx.circle(surface, hl.mul(acc, 0.85), (int(a), int(y + 34)), 3)
        for ex in (sx + 40, sx + w - 40):               # what holds it up
            gfx.rect(surface, STEEL, (ex - 13, y + 34, 26, 8), border_radius=3)
            hl.add(surface, hl.soft_dot(18, hl.mul(acc, 0.8 + 0.2 * math.sin(t * 3 + ex * 0))), (ex - 18, y + 26))
            gfx.circle(surface, hl.mix(acc, WHITE, 0.5), (int(ex), int(y + 44)), 3)
        _rail(surface, edge, [(sx, y), (sx + w, y)])
        run = (t * 300 + self.x * 0.37) % (w + 80) - 40
        if 0 < run < w - 26:
            gfx.rect(surface, WHITE, (sx + run, y, 26, 3))


class Ramp(Deck):
    """The way up to one, from a lip a jump over the street: run on and it carries you up."""
    ramp, low = True, RAMP_LIP + 90

    def __init__(self, x, top, width, chunk_id=0):
        super().__init__(x, top, width, chunk_id)
        self.foot = GROUND_Y - RAMP_FOOT

    def top_at(self, x):
        k = (x - self.x - RAMP_LIP) / (self.width - RAMP_LIP)
        return self.foot + (self.y - self.foot) * min(1.0, max(0.0, k))

    def get_rect(self):
        """Its high end, level with the deck: what asks for a platform's box is asking after a level one."""
        return pygame.Rect(int(self.x + self.width) - 1, int(self.y), 1, self.height)

    def _draw(self, surface, sx, t):
        w, y, foot, edge, acc = self.width, self.y, self.foot, self.edge, self.accent
        knee = sx + RAMP_LIP
        gfx.polygon(surface, SLAB, [(sx, foot), (knee, foot), (sx + w, y), (sx + w, y + 34), (knee + 6, foot + 16), (sx + 7, foot + 16)])
        slope = (y - foot) / (w - RAMP_LIP)
        long = math.hypot(1, slope)
        ux, uy = 1 / long, slope / long                 # along it
        for i in range(5):                              # light running up it: this is the way up
            k = (i + t * 1.6) % 5 / 5
            ax = knee + 10 + (w - RAMP_LIP - 44) * k
            ay = foot + (ax - knee) * slope + 15
            gfx.line(surface, hl.mix(SLAB, edge, 0.15 + 0.85 * math.sin(math.pi * k)), (ax, ay), (ax + 24 * ux, ay + 24 * uy), 4)
        gfx.rect(surface, STEEL, (sx + 10, foot + 15, 30, 7), border_radius=3)
        hl.add(surface, hl.soft_dot(16, hl.mul(acc, 0.9)), (sx + 9, foot + 8))
        gfx.circle(surface, hl.mix(acc, WHITE, 0.5), (int(sx + 25), int(foot + 23)), 3)
        _rail(surface, edge, [(sx, foot), (knee, foot), (sx + w, y)])


class Hauler(Deck):
    """A cargo hauler hanging over the street.  Land on it and it lifts off and flies on, a little slower than you run."""
    flies, low = True, HAULER_W

    def __init__(self, x, y, chunk_id=0):
        super().__init__(x, y, HAULER_W, chunk_id)
        self.parked, self.vx, self.vy = y, 0.0, 0.0
        self.pace = 0.0                     # what it is making for, once it has been landed on
        self.flown = self.empty = 0         # frames since it was first landed on, and since anyone was last on it

    def carry(self, runner):
        """*runner* has moved: if they are on it, it goes."""
        if runner.on_ground and abs(runner.y - int(self.y)) <= 2 and self.over(runner.world_x, runner.width / 2):
            if not self.pace:
                self.pace = runner.running_speed() * HAULER_PACE
                self.vy = HAULER_RISE / 2       # it dips as it takes the weight
            self.empty = 0

    def update(self, t):
        if not self.pace:
            self.y = self.parked + 4 * math.sin(t * 1.7 + self.x)
            return
        self.flown += 1
        self.empty += 1
        self.vx += (self.pace - self.vx) * 0.12
        left = self.empty > HAULER_LEAVES_FRAMES
        rise = -2 * HAULER_RISE if left else -min(HAULER_RISE, max(0.0, self.y - HAULER_CRUISE_Y) * 0.12)
        self.vy += (rise - self.vy) * 0.15
        self.x += self.vx
        self.y += self.vy

    def _draw(self, surface, sx, t):
        w, y, edge, acc = self.width, self.y, self.edge, self.accent
        going = min(1.0, self.flown / 20)
        burn = 0.55 + 0.45 * going + 0.1 * math.sin(t * 31)
        # its engines, at the back and underneath
        reach = int(26 + 60 * going + 8 * math.sin(t * 47))
        for k, ey in ((1.0, y + 24), (0.7, y + 38)):
            hl.add(surface, hl.soft_dot(20, hl.mul(acc, burn)), (sx - 22, ey - 20))
            gfx.polygon(surface, hl.mix(acc, WHITE, 0.35), [(sx + 2, ey - 5), (sx - reach * k, ey), (sx + 2, ey + 5)])
            gfx.polygon(surface, WHITE, [(sx + 2, ey - 2), (sx - reach * k * 0.5, ey), (sx + 2, ey + 2)])
        # the cargo: three boxes slung under its bed
        box = (w - 84) / 3
        for i, rgb in enumerate((edge, acc, edge)):
            bx = sx + 12 + i * box
            gfx.rect(surface, hl.mix(SLAB, rgb, 0.3), (bx, y + 12, box - 5, 34), border_radius=3)
            gfx.rect(surface, hl.mix(SLAB, rgb, 0.55), (bx, y + 12, box - 5, 34), 2, border_radius=3)
            for r in range(1, 4):
                gfx.line(surface, hl.mix(SLAB, rgb, 0.16), (bx + (box - 5) * r / 4, y + 17), (bx + (box - 5) * r / 4, y + 41), 2)
        # its cab, at the front, its windscreen lit
        cab = sx + w - 70
        hull = [(cab, y + 8), (cab + 56, y + 8), (cab + 72, y + 26), (cab + 66, y + 48), (cab, y + 48)]
        gfx.polygon(surface, hl.mix(STEEL, edge, 0.22), hull)
        gfx.polygon(surface, hl.mix(SLAB, edge, 0.6), hull, 2)
        gfx.polygon(surface, hl.mix(edge, WHITE, 0.55), [(cab + 30, y + 15), (cab + 53, y + 15), (cab + 64, y + 28), (cab + 30, y + 28)])
        gfx.line(surface, SLAB, (cab + 8, y + 36), (cab + 58, y + 36), 3)
        hl.add(surface, hl.soft_dot(14, (255, 240, 190)), (cab + 54, y + 26))
        gfx.circle(surface, (255, 250, 220), (int(cab + 67), int(y + 40)), 3)
        for ex in (sx + 34, sx + w - 40):               # what it hangs on
            gfx.rect(surface, STEEL, (ex - 14, y + 46, 28, 7), border_radius=3)
            hl.add(surface, hl.fade_down(24, 30, hl.mul(acc, 0.8 * burn)), (ex - 12, y + 52))
        gfx.rect(surface, SLAB, (sx, y, w - 8, 13), border_radius=3)
        _rail(surface, edge, [(sx, y), (sx + w - 8, y)])
        if not self.pace:                               # waiting: arrows along its bed, the way it will go
            for i in range(3):
                lit = hl.mix(SLAB, WHITE, 0.25 + 0.75 * max(0.0, math.sin(t * 5 - i * 0.9)))
                ax = sx + w * 0.34 + 22 * i
                gfx.lines(surface, lit, False, [(ax, y + 5), (ax + 5, y + 8), (ax, y + 11)], 2)


class Rail(Deck):
    """One span of a grind rail: a live line you land on, lock to and shoot along.  The first rises from a jump over the street,
    the last throws you off its end (*last*)."""
    rail = True

    def __init__(self, x, width, first=False, last=False, lit=120, chunk_id=0):
        super().__init__(x, RAIL_Y, width, chunk_id)
        self.ramp, self.last, self.lit = first, last, lit      # lit: how much of its end says jump
        self.low = RAMP_LIP + 90 if first else 0
        self.flat = RAMP_W if first else 0                      # where it starts to hang level
        self.ridden, self.rider = 0, x                          # hot: counts down from when a runner was last on it, and where

    def top_at(self, x):
        at = min(self.width, max(0.0, x - self.x))
        if at < self.flat:
            foot, k = GROUND_Y - RAMP_FOOT, max(0.0, at - RAMP_LIP) / (self.flat - RAMP_LIP)
            return foot + (RAIL_Y - foot) * (k * k * (3 - 2 * k))
        k = (at - self.flat) / (self.width - self.flat)
        return RAIL_Y + RAIL_SAG * 4 * k * (1 - k)

    def update(self, t):
        self.ridden = max(0, self.ridden - 1)

    def carry(self, runner):
        self.ridden, self.rider = RAIL_HOT, runner.world_x

    def _draw(self, surface, sx, t):
        """A cable of light, pulses running the way it goes, hung from a floating clamp at either end."""
        w, edge, acc = self.width, self.edge, self.accent
        hot = self.ridden / RAIL_HOT
        line = [(sx + at, self.top_at(self.x + at)) for at in range(0, int(w), 20)] + [(sx + w, self.top_at(self.x + w))]
        cut = max(1, int((w - self.lit) // 20))
        beat = 0.5 + 0.5 * math.sin(t * 12)
        for pts, rgb, rim in ((line[:cut + 1], edge, hl.mul(edge, 0.3 + 0.2 * hot)), (line[cut:], LIT, hl.mix((196, 62, 0), (255, 120, 0), beat))):
            gfx.lines(surface, rim, False, [(x, y + 2) for x, y in pts], 13)
            gfx.lines(surface, hl.mul(edge, 0.6) if rgb is edge else (255, 176, 30), False, [(x, y + 2) for x, y in pts], 7)
            gfx.lines(surface, hl.mix(rgb, WHITE, 0.55 + 0.45 * hot), False, [(x, y + 1) for x, y in pts], 3)
        for i in range(int(w // 170) + 1):              # the current: this way, and fast
            at = (i * 170 + t * 900) % w
            a, b = (sx + at, self.top_at(self.x + at)), (sx + min(w, at + 46), self.top_at(self.x + at + 46))
            gfx.line(surface, WHITE, (a[0], a[1] + 1), (b[0], b[1] + 1), 5)
        for i in range(3):                              # the lit end: arrows up off it
            ax, ay = sx + w - self.lit * (0.8 - 0.3 * i), self.top_at(self.x + w) + 26
            up = [(ax - 13, ay + 11), (ax, ay - 2), (ax + 13, ay + 11)]
            gfx.lines(surface, (120, 36, 0), False, up, 9)
            gfx.lines(surface, hl.mix((255, 150, 20), (255, 250, 200), beat if i % 2 else 1 - beat), False, up, 5)
        if self.ridden == RAIL_HOT:                     # underfoot: the line white behind, and sparks thrown back off it
            at = min(w, max(0.0, self.rider - self.x))
            back = [(sx + a, self.top_at(self.x + a) + 1) for a in range(int(max(0, at - 220)), int(at), 20)] + [(sx + at, self.top_at(self.x + at) + 1)]
            if len(back) > 1:
                gfx.lines(surface, (255, 250, 225), False, back, 9)
            fx, fy = back[-1]
            hl.add(surface, hl.soft_dot(34, (255, 190, 80)), (fx - 34, fy - 34))
            for i in range(9):
                out = (t * 5.3 + i * 0.37) % 1
                rise = (16 + 9 * (i * 7 % 5)) * math.sin(math.pi * (0.15 + 0.85 * out)) - 26 * out
                px, py = fx - 10 - (60 + 16 * (i * 3 % 5)) * out, fy - rise
                gfx.line(surface, hl.mix((255, 110, 0), (255, 252, 220), 1 - out), (px, py), (px - 15 * (1.1 - out), py + 4 * (out - 0.4)), 4)
        for end, rgb in ((0, acc), (w, LIT)):
            ex, ey = sx + end, self.top_at(self.x + end)
            hl.add(surface, hl.soft_dot(22, hl.mul(rgb, 0.8)), (ex - 22, ey - 20))
            gfx.polygon(surface, STEEL, [(ex - 9, ey + 2), (ex + 9, ey + 2), (ex + 5, ey + 30), (ex - 5, ey + 30)])
            gfx.circle(surface, hl.mix(rgb, WHITE, 0.4), (int(ex), int(ey + 2)), 7)
            hl.add(surface, hl.fade_down(16, 30, hl.mul(acc, 0.7)), (ex - 8, ey + 30))


def _rail(surface, edge, points):
    """The bright edge that says a thing can be stood on, as the ledges have it."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if y0 == y1:
            hl.add(surface, hl.fade_up(max(4, int(x1 - x0)), 10, hl.mul(edge, 0.55)), (x0, y0 - 10))
        gfx.line(surface, edge, (x0, y0 + 1), (x1, y1 + 1), 4)
        gfx.line(surface, hl.mix(edge, WHITE, 0.7), (x0, y0), (x1, y1), 1)
