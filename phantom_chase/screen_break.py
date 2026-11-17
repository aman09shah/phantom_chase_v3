"""GAME OVER: the screen cracks and falls away in pieces, the way a bulkhead does under Breakthrough.

Aman's visuals list (item 16).  The frame the run ended on cracks from where the runner fell --
jagged cracks running out to the edges and rings joining them, light leaking along each in the
bulkhead's amber (phantom_chase/shatter.py) -- then breaks along those cracks into glass-like
pieces that are thrown out from the point of impact, spin, and drop off the screen, uncovering
the game-over card as it builds itself behind them.

Every pose comes from the break and its age alone, so the frames a test or a tool asks for are the
frames a player sees.
"""

import math
import random

import pygame

from phantom_chase import draw as gfx
from phantom_chase.anim import out_cubic
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.shatter import BREAKS, GAP, HOT, _jagged

CRACK_S = 0.2                   # the cracks running out from the impact...
FALL_AT_S = 0.2                 # ...the pieces starting to go...
FALL_S = 0.5                    # ...each falling this long, the last gone by about 0.85 s
STAGGER_S = 0.15                # the outermost ring of pieces goes this long after the first
RINGS = (70, 190, 360, 620)     # where the rings of cracks cross the radial ones, px from the impact
SPOKES = 11                     # cracks running out from the impact
FAR = 1700                      # past every corner of the screen
GRAVITY = 2600                  # px/s/s: glass, not plate, but it still drops

LEAK = tuple(int(c * 0.62) for c in BREAKS)
LIP = tuple(int(c + (255 - c) * 0.55) for c in BREAKS)


class Break:
    """The cracks and the pieces of one screen, broken from (*cx*, *cy*)."""

    def __init__(self, frame, cx, cy, seed=0):
        self.cx, self.cy = cx, cy
        rng = random.Random(seed * 7919 + int(cx) * 31 + int(cy))
        base = rng.uniform(0, math.tau)
        angles = sorted(base + (i + rng.uniform(-0.3, 0.3)) * math.tau / SPOKES for i in range(SPOKES))
        radii = RINGS + (FAR,)
        # The nodes where the spokes cross the rings, jittered so no two pieces are alike
        self.nodes = [[(cx + math.cos(a + rng.uniform(-0.08, 0.08)) * r * rng.uniform(0.85, 1.15),
                        cy + math.sin(a + rng.uniform(-0.08, 0.08)) * r * rng.uniform(0.85, 1.15))
                       for r in radii] for a in angles]
        centre = (cx, cy)
        # The cracks: each spoke from the impact out through its nodes, jagged between them; and each
        # ring, node to node round the impact
        self.spokes = []
        for spoke in self.nodes:
            path, last = [centre], centre
            for node in spoke:
                path += _jagged(last, node, rng, rough=0.18, depth=3)[1:]
                last = node
            self.spokes.append(path)
        self.rings = []
        for j, r in enumerate(RINGS):
            ring = [self.nodes[i][j] for i in range(SPOKES)]
            self.rings.append((r, [p for i in range(SPOKES)
                                   for p in _jagged(ring[i], ring[(i + 1) % SPOKES], rng, rough=0.12, depth=2)[:-1]]))
        # The pieces: a wedge between two spokes, between two rings (the middle one, a fan)
        self.pieces = []
        screen_rect = pygame.Rect(0, 0, WIDTH, HEIGHT)
        for i in range(SPOKES):
            a, b = self.nodes[i], self.nodes[(i + 1) % SPOKES]
            for j in range(len(radii)):
                poly = [centre, a[0], b[0]] if j == 0 else [a[j - 1], a[j], b[j], b[j - 1]]
                box = pygame.Rect(_bounds(poly)).clip(screen_rect)
                if box.w < 2 or box.h < 2:
                    continue
                self.pieces.append(_Piece(frame, poly, box, j, rng, centre))

    def crack_share(self, age):
        """How far out the cracks have run *age* seconds in, 0-1."""
        return min(1.0, (max(0.0, age) / CRACK_S) ** 1.4)  # running out, faster as they go

    def done(self, age):
        return age >= FALL_AT_S + STAGGER_S + FALL_S

    def draw(self, surface, age):
        """The break *age* seconds in: the pieces still there (whole, or falling), and the cracks
        on the ones that have not gone yet.  What they no longer cover is left as it was drawn."""
        reach = self.crack_share(age) * FAR
        still = [p for p in self.pieces if p.fall_u(age) <= 0]
        for p in still:
            gfx.blit(surface, p.image, p.box.topleft)
        if still:
            self._draw_cracks(surface, reach)
        for p in sorted(self.pieces, key=lambda p: -p.ring):
            u = p.fall_u(age)
            if 0 < u < 1:
                p.draw_falling(surface, u)
        if age < 0.12:                                     # the hit: a flash where it broke
            k = 1 - age / 0.12
            gfx.circle(surface, LIP, (self.cx, self.cy), 10 + 50 * (1 - k), max(1, int(8 * k)))

    def _draw_cracks(self, surface, reach):
        for colour, width in ((LEAK, 5), (GAP, 2)):
            for path in self.spokes:
                pts = _upto(path, (self.cx, self.cy), reach)
                if len(pts) > 1:
                    gfx.lines(surface, colour, False, pts, width)
            for r, ring in self.rings:
                if reach > r * 1.1:
                    gfx.lines(surface, colour, True, ring, max(1, width - 1))
        for path in self.spokes:                           # a lit lip along one side of each spoke
            pts = _upto(path, (self.cx, self.cy), reach * 0.7)
            if len(pts) > 1:
                gfx.lines(surface, LIP, False, [(x - 1, y - 1) for x, y in pts], 1)


def _bounds(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, y0 = math.floor(min(xs)), math.floor(min(ys))
    return x0, y0, math.ceil(max(xs)) - x0 + 1, math.ceil(max(ys)) - y0 + 1


def _upto(path, centre, reach):
    """The part of a crack within *reach* of the impact."""
    return [p for p in path if math.hypot(p[0] - centre[0], p[1] - centre[1]) <= reach]


class _Piece:
    """One piece of the screen: its picture cut out along the cracks, and how it falls."""

    def __init__(self, frame, poly, box, ring, rng, centre):
        self.box, self.ring = box, ring
        self.poly = [(x - box.x, y - box.y) for x, y in poly]
        image = gfx.surface(box.size, pygame.SRCALPHA)
        image.fill((0, 0, 0, 0))
        gfx.polygon(image, (255, 255, 255, 255), self.poly)
        cut = gfx.surface(box.size, pygame.SRCALPHA)
        gfx.blit(cut, frame, (0, 0), box)
        gfx.blit(image, cut, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.image = image                                 # in place: the cracks are drawn over it
        self.loose = image.copy()                          # broken off: its edge lit
        gfx.polygon(self.loose, HOT if rng.random() < 0.3 else LIP, self.poly, 2)
        mx = sum(p[0] for p in poly) / len(poly)
        my = sum(p[1] for p in poly) / len(poly)
        self.mid = box.center                              # what it turns about as it falls
        away = math.atan2(my - centre[1], mx - centre[0])
        speed = rng.uniform(120, 320) * (1.4 - 0.25 * ring)
        self.vx, self.vy = math.cos(away) * speed, math.sin(away) * speed - rng.uniform(150, 450)
        self.spin = rng.uniform(-260, 260)                 # degrees a second
        self.delay = FALL_AT_S + STAGGER_S * ring / (len(RINGS)) + rng.uniform(0, 0.05)

    def fall_u(self, age):
        return (age - self.delay) / FALL_S

    def draw_falling(self, surface, u):
        t = u * FALL_S
        x = self.mid[0] + self.vx * t
        y = self.mid[1] + self.vy * t + 0.5 * GRAVITY * t * t
        # Turned without smoothing, and blitted in real pixels: a piece in flight is a blur of
        # motion anyway, and fifty of them smoothed cost more than the rest of the frame
        img = pygame.transform.rotate(self.loose, self.spin * t)
        if u > 0.6:
            img.set_alpha(int(255 * (1 - u) / 0.4))
        w, h = pygame.Surface.get_size(img)
        pygame.Surface.blit(surface, img, (gfx.px(x) - w // 2, gfx.px(y) - h // 2))
