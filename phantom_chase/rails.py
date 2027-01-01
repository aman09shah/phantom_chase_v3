"""The middle of the street: grind rails, a live line you jump onto, lock to and shoot along.

Between the low ledges and the skyline there was nothing, for up to a dozen seconds at a stretch.  A rail is a choice: the
street runs on under it untouched.  It is thin: you come up through it from below and land on its top, so it cannot bump a
head, hold a runner against its end or shut them in.

Its spans stand in the world's list of platforms and answer for what a platform does (Platform, in phantoms_assasin.py): where
the line is at a place along it (top_at), and what of it a body meets (footing).
"""
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hardlight as hl
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import RAIL_CLIMB_W, RAIL_FOOT, RAIL_LIP, RAIL_SAG, RAIL_Y, THIN_STEP_PX

GROUND_Y, THICK = HEIGHT - 100, 25
RAIL_HOT, LIT = 40, (255, 200, 60)      # how long a rail glows after you; the end of a span, where you jump
WHITE, STEEL = (255, 255, 255), (46, 40, 74)


class Rail:
    """One span of a grind rail: a live line you land on, lock to and shoot along.  The first rises from a jump over the street,
    the last throws you off its end (*last*)."""
    rail = thin = sky = True                # sky: a tier of its own to the walls, spikes and coins of the street under it
    route = moving = is_ground = open_left = open_right = False
    edge, accent = (0, 255, 255), (180, 60, 255)

    def __init__(self, x, width, first=False, last=False, lit=120, chunk_id=0):
        self.x, self.y, self.width, self.height, self.chunk_id = x, RAIL_Y, width, THICK, chunk_id
        self.ramp, self.last, self.lit = first, last, lit      # lit: how much of its end says jump
        self.low = RAIL_LIP + 90 if first else 0          # how much of it hangs low over the street: no wall stands under that
        self.flat = RAIL_CLIMB_W if first else 0                      # where it starts to hang level
        self.ridden, self.rider = 0, x                          # hot: counts down from when a runner was last on it, and where

    def top_at(self, x):
        at = min(self.width, max(0.0, x - self.x))
        if at < self.flat:
            foot, k = GROUND_Y - RAIL_FOOT, max(0.0, at - RAIL_LIP) / (self.flat - RAIL_LIP)
            return foot + (RAIL_Y - foot) * (k * k * (3 - 2 * k))
        k = (at - self.flat) / (self.width - self.flat)
        return RAIL_Y + RAIL_SAG * 4 * k * (1 - k)

    def update(self, t):
        self.ridden = max(0, self.ridden - 1)

    def carry(self, runner):
        self.ridden, self.rider = RAIL_HOT, runner.world_x

    def get_rect(self):
        """Its level part.  Of one that climbs, the high end: what asks for a platform's box is asking after a level one."""
        if self.ramp:
            return pygame.Rect(int(self.x + self.width) - 1, int(self.y), 1, self.height)
        return pygame.Rect(int(self.x), int(self.y), int(self.width), self.height)

    def over(self, x, half=0):
        return self.x - half <= x <= self.x + self.width + half

    def footing(self, body):
        """What *body* meets of it: the line under their feet, or nothing if their feet are not at it yet."""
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
