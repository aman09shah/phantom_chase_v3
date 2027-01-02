"""Cracked ledges: The Stacks' own.  One gives way a moment after a runner lands on it, and takes a Phantom down with it.

A runner at a run is off it in time; one who stops goes down to the street with it, and is not hurt.  The Phantom weighs
nothing, so it never breaks one; but one that has followed onto it, or is under it as it comes down, is knocked down.  So
going over a cracked ledge with the Phantom close behind is something to do to it (Aman, 2 January 2027: the decks and
rails before it only took you the way you were going).

The sim (SimCore._update_cracked) breaks them and says whom they took; this is a piece coming down, and how all of it looks.
"""
import math
import random

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hardlight as hl
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.shatter import BREAKS
from phantom_chase.tuning import CRACKED_GIVE_FRAMES, GRAVITY

GROUND_Y = HEIGHT - 100
SLAB, DARK, HOT = (40, 27, 30), (12, 10, 18), (255, 232, 180)


class Falling:
    """A ledge that has given way, coming down: nothing stands on it, and it hits a Phantom once."""

    def __init__(self, ledge, seat):
        self.x, self.y, self.width, self.height = ledge.x, float(ledge.y), ledge.width, ledge.height
        self.seat = seat                # the runner who broke it: what it does is theirs
        self.vy, self.took = 0.0, set()

    def step(self):
        self.vy += GRAVITY
        self.y += self.vy

    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.width, self.height)

    def draw(self, surface, cam_x):
        """In two halves, each tipping in toward the break."""
        sx, half, tip = self.x - cam_x, self.width / 2, min(20, self.vy * 1.6)
        if not -self.width - 40 < sx < WIDTH + 40:
            return
        for left, a, b in ((sx, 0, tip), (sx + half + 4, tip, 0)):
            w, h, y = half - 4, self.height, self.y
            pts = [(left, y + a), (left + w, y + b), (left + w, y + b + h), (left, y + a + h)]
            gfx.polygon(surface, SLAB, pts)
            gfx.line(surface, BREAKS, pts[0], pts[1], 4)


def cracks(x, width, height):
    """Its cracks, from its top down through it, as lines within it: the same every frame."""
    rng, out = random.Random(f"cracks:{int(x)}"), []
    for at in range(26, width - 14, 34):
        cx = at + rng.randint(-8, 8)
        out.append([(cx, 3), (cx + rng.randint(-7, 7), height * .4), (cx + rng.randint(-9, 9), height * .7), (cx + rng.randint(-6, 6), height)])
    return out


def draw(surface, ledge, sx, t):
    """A cracked ledge: an amber rail in broken lengths, light in its cracks; given a foot, it shivers and they blaze."""
    w, h, y = ledge.width, ledge.height, ledge.y
    k = 0.0 if ledge.giving is None else min(1.0, ledge.giving / CRACKED_GIVE_FRAMES)
    if ledge.giving is not None:
        sx, y = sx + 2 * math.sin(ledge.giving * 2.3), y + 1 + 3 * k
    hl.add(surface, hl.fade_down(max(8, w - 16), 54, hl.mul(BREAKS, 0.3 + 0.3 * round(k * 4) / 4)), (sx + 8, y + h - 2))
    gfx.polygon(surface, SLAB, [(sx, y), (sx + w, y), (sx + w - 7, y + h), (sx + 7, y + h)])
    rail = hl.mix(BREAKS, HOT, k)
    lines, edge = cracks(ledge.x, w, h), 0
    for line in lines:
        pts = [(sx + a, y + b) for a, b in line]
        gfx.lines(surface, DARK, False, pts, 5)
        gfx.lines(surface, hl.mul(rail, 0.65 + 0.35 * k), False, pts, 2)
    for end in [line[0][0] for line in lines] + [w]:       # its rail, a gap at every crack
        gfx.rect(surface, rail, (sx + edge, y, max(2, end - edge - 5), 4))
        edge = end + 3
