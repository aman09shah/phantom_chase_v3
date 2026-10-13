"""A bulkhead smashed by Breakthrough: its shards in the air, then lying in the street.

The wall breaks into pieces the size of its plates.  Each flies on its own arc --
thrown forward, the way the runner was going -- spins, lands, and stays where it
landed: the rubble field the Phantom has to run through, and trips on.

Every pose is worked out from the field and its age alone, never stepped frame by
frame, so a shard lies in the same place every time it is drawn and the frames a
test or a tool asks for are the frames a player sees.
"""

import functools
import math
import random

import pygame

from phantom_chase import draw as gfx
from phantom_chase.render import glow_circle
from phantom_chase.screen import HEIGHT
from phantom_chase.tuning import BULKHEAD_STEP_RISE, BULKHEAD_STEP_W, BULKHEAD_STEPS

GROUND_Y = HEIGHT - 100
GRAVITY = 0.8                   # px per frame per frame: heavy plate, down in half a second
FORWARD = 150                   # how far past the wall the shards are thrown
BEHIND = 12                     # ...and how far back of it a few land
PLATE = 38                      # the size of a piece, before it is cut in two
SHRINK = 0.72                   # a piece is smaller than its plate: the rest went to dust
FLAT = 0.42                     # a piece lying in the street, seen side on: this much of its height
SETTLE = 8                      # frames it takes to fall flat once down
EMBER_S = 3.0                   # seconds the hottest edges glow once down
BREAKS = (255, 160, 40)         # the bulkhead's amber: what can be smashed
FACE = (34, 22, 14)             # its armour...
PLATING = (46, 30, 18)          # ...the panel set in it, and so every shard of it
SEAM = (150, 94, 24)            # a shard's edge, cooled
HOT = (255, 190, 90)
GAP = (10, 5, 3)                # down a crack


class Rubble:
    """A field of shards from *left* to *right* along the street."""

    def __init__(self, left, right, seed=0, wall=None):
        self.left, self.right, self.seed = left, right, seed
        self.wall = wall if wall is not None else (left + BEHIND, right - FORWARD)
        self.age = 0                    # frames since the wall went
        self.armed = True               # until the Phantom has run through it
        self.kicked_at = None           # the age it did, for the scatter it leaves

    @classmethod
    def from_wall(cls, x0, x1, seed=0):
        return cls(x0 - BEHIND, x1 + FORWARD, seed, wall=(x0, x1))

    def covers(self, x):
        return self.left <= x <= self.right


@functools.lru_cache(maxsize=64)
def fracture(x0):
    """The cracks through the bulkhead standing from *x0*: (impact point, ((points, width), ...)).

    One fracture through the whole structure, not a scribble on each step: it starts from
    one impact low on the first step, where Breakthrough hits, runs out in straight cracks
    that branch -- the longest on up through every step -- with rings of short cracks round
    the impact between them.  That is the pattern a struck pane makes, and it reads as broken.
    The same every time, from where the bulkhead stands.
    """
    rng = random.Random(int(x0) * 7919 + 17)
    w, rise, steps = BULKHEAD_STEP_W, BULKHEAD_STEP_RISE, BULKHEAD_STEPS
    impact = (round(x0 + w * rng.uniform(0.38, 0.6), 1), round(GROUND_Y - rise * rng.uniform(0.38, 0.55), 1))
    ring = (14, 28)                 # the first two lengths of every main crack are these, straight
    cracks, mains = [], []

    def walk(start, angle, length, width, branches):
        pts, angles, x, y, a, run = [start], [], start[0], start[1], angle, 0.0
        while run < length:
            fixed = len(pts) <= len(ring)
            seg = ring[len(pts) - 1] - (ring[len(pts) - 2] if len(pts) > 1 else 0) if fixed else rng.uniform(16, 28)
            if not fixed:
                a += rng.uniform(-0.2, 0.2)
            x, y = x + math.cos(a) * seg, min(GROUND_Y - 1, y + math.sin(a) * seg)
            pts.append((round(x, 1), round(y, 1)))
            angles.append(a)
            run += seg
        cracks.append((tuple(pts), width))
        if branches:
            for k in range(2, len(pts) - 1):
                if rng.random() < 0.45:
                    walk(pts[k], angles[k - 1] + rng.choice((-1, 1)) * rng.uniform(0.45, 0.8),
                         rng.uniform(20, 45), max(1, width - 2), False)
        return pts

    # (direction in degrees, screen y down; how far): the long ones up and on, through every step
    for deg, length, width in ((-8, steps * w * 1.05, 4), (-30, steps * w * 0.95, 4), (-62, 110, 3),
                               (-118, 70, 3), (-170, 55, 3), (22, 60, 3), (150, 40, 2)):
        a = math.radians(deg + rng.uniform(-7, 7))
        mains.append((a, walk(impact, a, length, width, True)))
    mains.sort()
    for (a, p), (b, q) in zip(mains, mains[1:]):           # the rings, between neighbouring cracks
        if b - a < math.radians(80):
            for k, chance in ((1, 0.8), (2, 0.5)):
                if rng.random() < chance:
                    cracks.append(((p[k], q[k]), 2))
    return impact, tuple(cracks)


@functools.lru_cache(maxsize=32)
def fracture_layer(x0, glow, scale):
    """The fracture drawn once over the whole bulkhead's box, for each step to show its part of.

    Light leaking out along each crack, the dark of the gap down it, and a lit lip on one side.
    *glow* (0-3) is how strongly it leaks; *scale* keys the cache to the render scale.
    """
    w, rise, steps = BULKHEAD_STEP_W, BULKHEAD_STEP_RISE, BULKHEAD_STEPS
    top = GROUND_Y - steps * rise
    surf = gfx.surface((steps * w, steps * rise), pygame.SRCALPHA)
    impact, cracks = fracture(x0)
    local = [([(x - x0, y - top) for x, y in pts], width) for pts, width in cracks]
    leak = tuple(int(c * (0.42 + 0.08 * glow)) for c in BREAKS)
    for colour, extra in ((leak, 4), (GAP, 0)):
        for pts, width in local:
            gfx.lines(surf, colour, False, pts, width + extra)
            for p in pts[1:-1]:                                 # round the joins
                gfx.circle(surf, colour, p, (width + extra) / 2)
    lip = tuple(int(c + (255 - c) * 0.5) for c in BREAKS)
    for pts, width in local:
        if width >= 3:
            gfx.lines(surf, lip, False, [(x - 1, y - 1) for x, y in pts], 1)
    ix, iy = impact[0] - x0, impact[1] - top
    gfx.circle(surf, leak, (ix, iy), 8)
    gfx.circle(surf, GAP, (ix, iy), 5)
    return surf


Shard = __import__('collections').namedtuple(
    'Shard', 'points x0 y0 vx vy spin landed_at rest_x rest_angle lift hot')


def _pieces(wall, rng):
    """The wall's plates, each cut corner to corner: (centre x, centre y, local points)."""
    x0, x1 = wall
    step_w = (x1 - x0) / BULKHEAD_STEPS
    out = []
    for i in range(BULKHEAD_STEPS):
        height = (i + 1) * BULKHEAD_STEP_RISE
        left = x0 + i * step_w
        for row in range(int(height // PLATE)):
            for col in range(max(1, int(step_w // PLATE))):
                cx = left + (col + 0.5) * step_w / max(1, int(step_w // PLATE))
                cy = GROUND_Y - (row + 0.5) * PLATE
                h = PLATE / 2 * SHRINK
                jitter = lambda: rng.uniform(-5, 5)               # noqa: E731
                corners = [(-h + jitter(), -h + jitter()), (h + jitter(), -h + jitter()),
                           (h + jitter(), h + jitter()), (-h + jitter(), h + jitter())]
                if rng.random() < 0.45:
                    halves = (corners,)                             # some come away whole
                elif rng.random() < 0.5:
                    halves = (corners[:3], [corners[0], corners[2], corners[3]])
                else:
                    halves = ([corners[0], corners[1], corners[3]], corners[1:])
                for tri in halves:
                    mx = sum(p[0] for p in tri) / len(tri)
                    my = sum(p[1] for p in tri) / len(tri)
                    # A broken edge sits a little proud of the triangle, so pieces are not all alike
                    tri = [(px - mx, py - my) for px, py in tri]
                    tri.insert(rng.randrange(1, 3), ((tri[0][0] + tri[1][0]) / 2 * 1.25,
                                                     (tri[0][1] + tri[1][1]) / 2 * 1.25))
                    out.append((cx + mx, cy + my, tri))
    return out


@functools.lru_cache(maxsize=32)
def _shards(left, right, wall, seed):
    rng = random.Random(seed * 7919 + int(left))
    shards = []
    for x, y, pts in _pieces(wall, rng):
        lift = 2 + rng.random() * 2
        # Where it will lie: mostly thrown on, the way the runner went
        rest_x = left + (right - left) * min(1.0, max(0.0, rng.betavariate(2.2, 1.6)))
        vy = -rng.uniform(1.5, 5.5)
        drop = (GROUND_Y - lift) - y                         # >= 0: it falls at least this far
        landed_at = (-vy + math.sqrt(vy * vy + 2 * GRAVITY * drop)) / GRAVITY
        vx = (rest_x - x) / landed_at
        spin = rng.uniform(-0.35, 0.35)
        # It lands lying on a side, not balanced on a corner
        rest_angle = round((spin * landed_at) / (math.pi / 2)) * (math.pi / 2) + rng.uniform(-0.25, 0.25)
        shards.append(Shard(tuple(pts), x, y, vx, vy, spin, landed_at, rest_x, rest_angle, lift,
                            rng.random() < 0.3))
    return tuple(shards)


def shards_of(field):
    return _shards(field.left, field.right, tuple(field.wall), field.seed)


def shard_poses(field, age):
    """Each shard's (x, y, angle) *age* frames after the wall went."""
    poses = []
    for s in shards_of(field):
        if age >= s.landed_at:
            poses.append((s.rest_x, GROUND_Y - s.lift, s.rest_angle))
        else:
            # Its spin eases into the angle it lands at, so the landing is not a snap
            k = age / s.landed_at
            angle = s.spin * age + (s.rest_angle - s.spin * s.landed_at) * k ** 3
            poses.append((s.x0 + s.vx * age, s.y0 + s.vy * age + 0.5 * GRAVITY * age * age, angle))
    return poses


def _turned(points, x, y, angle, squash=1.0):
    """*points* turned by *angle* about (*x*, *y*), then flattened toward the street by *squash*."""
    c, s = math.cos(angle), math.sin(angle)
    return [(x + px * c - py * s, y + (px * s + py * c) * squash) for px, py in points]


def _lying(points, x, angle, squash):
    """A piece down on the street: flattened, its lowest point just into the road."""
    pts = _turned(points, x, 0.0, angle, squash)
    sink = max(p[1] for p in pts)
    return [(px, py - sink + GROUND_Y + 2) for px, py in pts]


def _draw_shard(surface, points, colour, edge, edge_w=1):
    gfx.polygon(surface, colour, points)
    gfx.polygon(surface, edge, points, edge_w)


@functools.lru_cache(maxsize=16)
def _resting(left, right, wall, seed, scale):
    """Every shard lying still, drawn once onto a strip of street: (surface, its left, top)."""
    field = Rubble(left, right, seed, wall)
    top = GROUND_Y - 30
    strip = gfx.surface((right - left + 60, 36), pygame.SRCALPHA)
    for s in shards_of(field):
        pts = [(px - left + 30, py - top) for px, py in _lying(s.points, s.rest_x, s.rest_angle, FLAT)]
        _draw_shard(strip, pts, PLATING, SEAM)
        hi = sorted(pts, key=lambda p: p[1])[:2]          # the top edge catches the neon
        gfx.line(strip, (255, 175, 80), hi[0], hi[1], 2)
    return strip, left - 30, top


def draw_rubble(surface, cam_x, field):
    """The wall coming apart, and then what is left of it in the street."""
    age = field.age
    shards = shards_of(field)
    if age >= max(s.landed_at for s in shards) + SETTLE:
        strip, x, top = _resting(field.left, field.right, tuple(field.wall), field.seed, gfx.scale)
        gfx.blit(surface, strip, (x - cam_x, top))
    else:
        # A cloud of dust where it stood, rolling out along the street
        if age < 40:
            k = age / 40
            x0, x1 = field.wall
            w, h = (x1 - x0) * (0.8 + 1.2 * k), 24 + 30 * k
            dust = gfx.surface((w, h), pygame.SRCALPHA)
            gfx.ellipse(dust, (150, 110, 80, int(80 * (1 - k) ** 1.5)), (0, 0, w, h))
            gfx.blit(surface, dust, ((x0 + x1) / 2 - w / 2 - cam_x + 50 * k, GROUND_Y - h * 0.75))
        for s, (x, y, angle) in zip(shards, shard_poses(field, age)):
            down = age - s.landed_at
            if down < 0:
                pts = _turned(s.points, x - cam_x, y, angle)
                # White-hot along its broken edges as it goes, cooling to the wall's own seams
                heat = max(0.0, 1 - age / 24)
                edge = (255, 255, 230) if age < 3 else tuple(int(c + (h - c) * heat) for c, h in zip(SEAM, HOT))
                _draw_shard(surface, pts, PLATING, edge, 2 if age < 3 else 1)
            else:
                squash = 1 - (1 - FLAT) * min(1.0, down / SETTLE)
                _draw_shard(surface, _lying(s.points, x - cam_x, angle, squash), PLATING, SEAM)
    # Embers: the hottest pieces glow a while on the ground
    t = age / 60
    if t < EMBER_S:
        fade = 1 - t / EMBER_S
        for s in shards:
            if s.hot and age >= s.landed_at:
                flicker = 0.6 + 0.4 * math.sin(age * 0.4 + s.rest_x)
                a = int(130 * fade * flicker)
                if a > 8:
                    gfx.blit(surface, glow_circle(14, 5, (255, 140, 40, a)), (s.rest_x - cam_x - 7, GROUND_Y - 9))
