"""A bulkhead smashed by Breakthrough, or a street wall by a Wall Breaker dash: its shards in
the air, then lying in the street.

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
WALL_PLATE = 16                 # ...a street wall's: a 50 px wall in 38 px plates broke into one or two
CRATE_PLATE = 26                # ...and a crate's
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
# What each kind of wall breaks into: (face, seam, hot edge, lit top edge, ember, dust).  A
# street wall keeps its own navy face and cyan light, so what went is plainly the wall.
LOOKS = {
    'bulkhead': (PLATING, SEAM, HOT, (255, 175, 80), (255, 140, 40), (150, 110, 80)),
    'load': ((168, 92, 34), (255, 170, 40), (255, 226, 160), (255, 196, 90), (255, 150, 40), (170, 150, 140)),
    'wall': ((22, 30, 56), (0, 150, 185), (200, 250, 255), (120, 240, 255), (0, 200, 255), (120, 150, 175)),
}
LOAD_BURST = 70                 # a crate's pieces are thrown this far past it, either way
WALL_FORWARD = 110              # a dash throws a small wall's pieces on not quite so far


class Rubble:
    """A field of shards from *left* to *right* along the street."""

    def __init__(self, left, right, seed=0, wall=None, kind='bulkhead', height=0):
        self.left, self.right, self.seed = left, right, seed
        self.wall = wall if wall is not None else (left + BEHIND, right - FORWARD)
        self.kind, self.height = kind, height       # height: a street wall's (a bulkhead's are its steps)
        self.age = 0                    # frames since the wall went
        self.armed = kind == 'bulkhead'     # until the Phantom has run through it; a wall's never trips it

    @classmethod
    def from_wall(cls, x0, x1, seed=0):
        return cls(x0 - BEHIND, x1 + FORWARD, seed, wall=(x0, x1))

    @classmethod
    def from_block(cls, x0, x1, height, seed=0):
        """A street wall from *x0* to *x1*, *height* tall, gone under a dash."""
        return cls(x0 - BEHIND, x1 + WALL_FORWARD, seed, wall=(x0, x1), kind='wall', height=height)

    @classmethod
    def from_load(cls, x0, x1, height, seed=0):
        """A crate that came down on the street from *x0* to *x1*: it bursts both ways."""
        return cls(x0 - LOAD_BURST, x1 + LOAD_BURST, seed, wall=(x0, x1), kind='load', height=height)

    def covers(self, x):
        return self.left <= x <= self.right


CRACK_W = 3                     # a crack's width where it starts; a fork is narrower
MARGIN = 9                      # how far inside the step's frame a crack keeps, past where it starts


def _jagged(a, b, rng, rough=0.32, depth=4):
    """A crack's path from *a* to *b*: each half pushed aside at random, over and over, so it
    wanders the way a crack does instead of running in a few straight strokes."""
    pts = [a, b]
    for level in range(depth):
        out = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            dx, dy = q[0] - p[0], q[1] - p[1]
            push = rng.uniform(-rough, rough) * (0.65 ** level)
            out += [((p[0] + q[0]) / 2 - dy * push, (p[1] + q[1]) / 2 + dx * push), q]
        pts = out
    return pts


@functools.lru_cache(maxsize=256)
def step_cracks(left, height):
    """The cracks in the bulkhead step standing from *left*, *height* tall: ((points, width), ...).

    Every step cracks on its own, from where it stands: a few cracks, more in a taller step,
    each running in from a random point on the step's edge to somewhere inside it, jagged,
    sometimes forking.  One fracture drawn across all four steps read as a pattern; this is
    damage.  The same every frame.
    """
    rng = random.Random(int(left) * 7919 + int(height) * 104729)
    w, top, bottom = BULKHEAD_STEP_W, GROUND_Y - height, GROUND_Y
    # Off the frame by a margin: a crack along the step's own edge read as part of its border
    inside = lambda x, y: (min(left + w - MARGIN, max(left + MARGIN, x)), min(bottom - MARGIN, max(top + MARGIN, y)))  # noqa: E731
    from_edge = lambda p: min(p[0] - left, left + w - p[0], p[1] - top, bottom - p[1])  # noqa: E731
    cracks = []
    for _ in range(rng.randint(1, 1 + max(1, height // BULKHEAD_STEP_RISE))):
        for _try in range(6):
            side = rng.choices(('left', 'right', 'top', 'bottom'), (3, 3, 2, 1))[0]
            if side in ('left', 'right'):
                start = (left if side == 'left' else left + w, rng.uniform(top + 10, bottom - 10))
            else:
                start = (rng.uniform(left + 10, left + w - 10), top if side == 'top' else bottom)
            # Into the step, toward somewhere well inside it, as far as the step allows
            end = (rng.uniform(left + 16, left + w - 16),
                   rng.uniform(max(top + 16, start[1] - 110), min(bottom - 16, start[1] + 110)))
            aim = math.atan2(end[1] - start[1], end[0] - start[0])
            reach = math.hypot(end[0] - start[0], end[1] - start[1])
            line = [start] + [inside(*p) for p in _jagged(start, end, rng)[1:]]
            if sum(map(from_edge, line)) / len(line) >= 12:     # not hugging the frame
                break
        cracks.append((tuple((round(x, 1), round(y, 1)) for x, y in line), CRACK_W))
        for _ in range(rng.choice((0, 0, 1, 1, 2))):
            k = rng.randrange(len(line) // 3, len(line) - 2)
            fa = aim + rng.choice((-1, 1)) * rng.uniform(0.35, 0.9)
            fl = reach * rng.uniform(0.2, 0.4)
            fend = inside(line[k][0] + math.cos(fa) * fl, line[k][1] + math.sin(fa) * fl)
            fork = [inside(*p) for p in _jagged(line[k], fend, rng, depth=3)]
            cracks.append((tuple((round(x, 1), round(y, 1)) for x, y in fork), CRACK_W - 1))
    return tuple(cracks)


@functools.lru_cache(maxsize=64)
def crack_layer(left, height, glow, scale):
    """A step's cracks drawn once onto a surface its size: light leaking out along each, the
    dark of the gap down it, a lit lip on one side.  Each thins to nothing toward its end.
    *glow* (0-3) is how strongly it leaks; *scale* keys the cache to the render scale."""
    w, top = BULKHEAD_STEP_W, GROUND_Y - height
    surf = gfx.surface((w, height), pygame.SRCALPHA)
    leak = tuple(int(c * (0.42 + 0.08 * glow)) for c in BREAKS)
    lip = tuple(int(c + (255 - c) * 0.5) for c in BREAKS)
    for colour, extra in ((leak, 3), (GAP, 0)):
        for pts, width in step_cracks(left, height):
            local = [(x - left, y - top) for x, y in pts]
            n = len(local) - 1
            for k, (p, q) in enumerate(zip(local, local[1:])):
                thick = max(1, round(width * (1 - k / n) ** 0.7)) + extra * (1 - k / n)
                gfx.line(surf, colour, p, q, max(1, round(thick)))
    for pts, width in step_cracks(left, height):
        if width >= CRACK_W:
            local = [(x - left - 1, y - top - 1) for x, y in pts]
            gfx.lines(surf, lip, False, local[: len(local) * 2 // 3], 1)
    return surf


Shard = __import__('collections').namedtuple(
    'Shard', 'points x0 y0 vx vy spin landed_at rest_x rest_angle lift hot')


def _pieces(wall, rng, height=0):
    """The wall's plates, each cut corner to corner: (centre x, centre y, local points).  A
    bulkhead's are its four steps; with *height*, it is one street wall that tall."""
    x0, x1 = wall
    columns = ((x0, height),) if height else tuple(
        (x0 + i * (x1 - x0) / BULKHEAD_STEPS, (i + 1) * BULKHEAD_STEP_RISE) for i in range(BULKHEAD_STEPS))
    step_w = (x1 - x0) / len(columns)
    plate = PLATE if not height else WALL_PLATE if x1 - x0 < 100 else CRATE_PLATE
    out = []
    for left, height in columns:
        for row in range(max(1, int(height // plate))):
            for col in range(max(1, int(step_w // plate))):
                cx = left + (col + 0.5) * step_w / max(1, int(step_w // plate))
                cy = GROUND_Y - (row + 0.5) * plate
                h = plate / 2 * SHRINK
                jitter = lambda: rng.uniform(-5, 5) * plate / PLATE     # noqa: E731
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
def _shards(left, right, wall, seed, height=0):
    rng = random.Random(seed * 7919 + int(left))
    shards = []
    for x, y, pts in _pieces(wall, rng, height):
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
    return _shards(field.left, field.right, tuple(field.wall), field.seed,
                   field.height if field.kind != 'bulkhead' else 0)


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
def _resting(left, right, wall, seed, kind, height, scale):
    """Every shard lying still, drawn once onto a strip of street: (surface, its left, top)."""
    field = Rubble(left, right, seed, wall, kind, height)
    face, seam, _, lit, _, _ = LOOKS[kind]
    top = GROUND_Y - 30
    strip = gfx.surface((right - left + 60, 36), pygame.SRCALPHA)
    for s in shards_of(field):
        pts = [(px - left + 30, py - top) for px, py in _lying(s.points, s.rest_x, s.rest_angle, FLAT)]
        _draw_shard(strip, pts, face, seam)
        hi = sorted(pts, key=lambda p: p[1])[:2]          # the top edge catches the neon
        gfx.line(strip, lit, hi[0], hi[1], 2)
    return strip, left - 30, top


def draw_rubble(surface, cam_x, field):
    """The wall coming apart, and then what is left of it in the street."""
    age = field.age
    shards = shards_of(field)
    face, seam, hot, _, ember, dust_rgb = LOOKS[field.kind]
    if age >= max(s.landed_at for s in shards) + SETTLE:
        strip, x, top = _resting(field.left, field.right, tuple(field.wall), field.seed, field.kind,
                                 field.height, gfx.scale)
        gfx.blit(surface, strip, (x - cam_x, top))
    else:
        # A cloud of dust where it stood, rolling out along the street
        if age < 40:
            k = age / 40
            x0, x1 = field.wall
            w, h = (x1 - x0) * (0.8 + 1.2 * k), 24 + 30 * k
            dust = gfx.surface((w, h), pygame.SRCALPHA)
            gfx.ellipse(dust, (*dust_rgb, int(80 * (1 - k) ** 1.5)), (0, 0, w, h))
            gfx.blit(surface, dust, ((x0 + x1) / 2 - w / 2 - cam_x + 50 * k, GROUND_Y - h * 0.75))
        for s, (x, y, angle) in zip(shards, shard_poses(field, age)):
            down = age - s.landed_at
            if down < 0:
                pts = _turned(s.points, x - cam_x, y, angle)
                # White-hot along its broken edges as it goes, cooling to the wall's own seams
                heat = max(0.0, 1 - age / 24)
                edge = (255, 255, 230) if age < 3 else tuple(int(c + (h - c) * heat) for c, h in zip(seam, hot))
                _draw_shard(surface, pts, face, edge, 2 if age < 3 else 1)
            else:
                squash = 1 - (1 - FLAT) * min(1.0, down / SETTLE)
                _draw_shard(surface, _lying(s.points, x - cam_x, angle, squash), face, seam)
    # Embers: the hottest pieces glow a while on the ground
    t = age / 60
    if t < EMBER_S:
        fade = 1 - t / EMBER_S
        for s in shards:
            if s.hot and age >= s.landed_at:
                flicker = 0.6 + 0.4 * math.sin(age * 0.4 + s.rest_x)
                a = int(130 * fade * flicker)
                if a > 8:
                    gfx.blit(surface, glow_circle(14, 5, (*ember, a)), (s.rest_x - cam_x - 7, GROUND_Y - 9))
