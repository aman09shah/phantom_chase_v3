"""The thrown trap: how it is aimed, how it flies, and where it lands (SimCore throws it and
springs it; docs/research/2026-10-22-rework-research.md, section 7).

An aim is what the shell reads from the player, in one of three shapes:

* ``None`` -- nothing aimed: a lob that drops where the runner threw it from.  By the time it
  lands the runner is past it, so it lies in the Phantom's path, behind them on the screen.
* ``('point', dx, dy)`` -- the mouse: the point to land on, from the hand, brought in to
  TRAP_RANGE_PX.  The lob passes through it exactly, so on open ground it lands under the cursor.
* ``('stick', x, y)`` -- the right stick: its angle is the direction, its push the speed.

A Trap steps the same way in flight as the aim's preview does (flight() runs a copy of it
forward), so it lands where the arc said it would, against the same platforms.
"""

import math
import random

import pygame

from phantom_chase import draw as d
from phantom_chase import hardlight as hl
from phantom_chase.screen import HEIGHT
from phantom_chase.tuning import (
    PIT_FALL_PX,
    TRAP_BLINK_HZ,
    TRAP_GRAVITY,
    TRAP_HAND_PX,
    TRAP_LOB_FRAMES,
    TRAP_LOB_FRAMES_PER_100PX,
    TRAP_PREVIEW_FRAMES,
    TRAP_RANGE_PX,
    TRAP_THROW_SPEED_MAX,
    TRAP_THROW_SPEED_MIN,
    TRAP_TRIGGER_H,
    TRAP_TRIGGER_PX,
)

FLYING, ARMED, LOST = 'flying', 'armed', 'lost'
COLOUR = (180, 255, 60)         # the trap's neon: lime, a colour nothing else in the run is
STICK_DEADZONE = 0.25           # a stick pushed less than this is not aiming
LOST_Y = HEIGHT + PIT_FALL_PX   # below this it has gone down a pit, as a runner has
MAX_STEP = 4.0                  # it moves no more than this between collision checks
STATIC_EVERY = 6                # the jam's static is redrawn every this many frames


def lob_frames(dx, dy):
    """How long a lob to a point (dx, dy) from the hand takes, in whole frames."""
    return round(TRAP_LOB_FRAMES + TRAP_LOB_FRAMES_PER_100PX * math.hypot(dx, dy) / 100)


def _lob(dx, dy):
    """The throw that passes through (dx, dy) from the hand, as the world steps it: each frame
    vy += g, then the move -- so after n frames it has risen n*vy0 + g*n*(n+1)/2."""
    n = lob_frames(dx, dy)
    return dx / n, (dy - TRAP_GRAVITY * n * (n + 1) / 2) / n


def aim_velocity(aim):
    """(vx, vy) for an *aim* (see the module's docstring), px a frame in the world."""
    if aim is not None and aim[0] == 'point':
        dx, dy = float(aim[1]), float(aim[2])
        d = math.hypot(dx, dy)
        if d > TRAP_RANGE_PX:
            dx, dy = dx * TRAP_RANGE_PX / d, dy * TRAP_RANGE_PX / d
        return _lob(dx, dy)
    if aim is not None and aim[0] == 'stick':
        x, y = float(aim[1]), float(aim[2])
        m = math.hypot(x, y)
        if m >= STICK_DEADZONE:
            power = min(1.0, (m - STICK_DEADZONE) / (1 - STICK_DEADZONE))
            speed = TRAP_THROW_SPEED_MIN + (TRAP_THROW_SPEED_MAX - TRAP_THROW_SPEED_MIN) * power
            return x / m * speed, y / m * speed
    return _lob(0.0, float(TRAP_HAND_PX))         # nothing aimed: down where it was thrown from


class Trap:
    """One trap: flying, then ARMED where it landed (on *support*), or LOST down a pit."""

    def __init__(self, x, y, vx, vy):
        self.x, self.y, self.vx, self.vy = float(x), float(y), float(vx), float(vy)
        self.state = FLYING
        self.support = None     # what it landed on: a platform, or a wall's top
        self.age = 0            # frames since it landed (or was thrown, while it flies)

    @classmethod
    def armed_at(cls, x, y, support=None):
        t = cls(x, y, 0.0, 0.0)
        t.state, t.support = ARMED, support
        return t

    def copy(self):
        t = Trap(self.x, self.y, self.vx, self.vy)
        t.state, t.support, t.age = self.state, self.support, self.age
        return t

    def step(self, solids):
        """One frame of flight against *solids*, (rect, owner) pairs: it lands on a top it comes
        down onto, is stopped by a side or an underside it meets, and is lost below the world."""
        if self.state != FLYING:
            return
        self.age += 1
        self.vy += TRAP_GRAVITY
        steps = max(1, math.ceil(max(abs(self.vx), abs(self.vy)) / MAX_STEP))
        sx, sy = self.vx / steps, self.vy / steps
        for _ in range(steps):
            px, py = self.x, self.y
            nx, ny = px + sx, py + sy
            for rect, owner in solids:
                if not rect.left <= nx < rect.right:
                    continue
                if sy >= 0 and py <= rect.top <= ny + 1e-6:          # came down onto its top: it sticks
                    self.x, self.y = nx, float(rect.top)
                    self.vx = self.vy = 0.0
                    self.state, self.support, self.age = ARMED, owner, 0
                    return
                if rect.top < ny < rect.bottom:
                    if sy < 0 and py >= rect.bottom:          # up into its underside
                        ny, sy, self.vy = float(rect.bottom), 0.0, 0.0
                    elif not rect.left <= px < rect.right:    # into its side: it drops down it
                        nx = rect.left - 0.01 if sx > 0 else float(rect.right)
                        sx, self.vx = 0.0, 0.0
            self.x, self.y = nx, ny
        if self.y > LOST_Y:
            self.state = LOST

    def trigger_rect(self):
        """What a Phantom's body has to touch to set it off."""
        return (self.x - TRAP_TRIGGER_PX, self.y - TRAP_TRIGGER_H, 2 * TRAP_TRIGGER_PX, TRAP_TRIGGER_H)

    def lit(self):
        """Armed, it blinks: lit for half of each beat, TRAP_BLINK_HZ beats a second."""
        beat = 60 / TRAP_BLINK_HZ
        return (self.age % beat) < beat / 2


def flight(x, y, vx, vy, solids, frames=TRAP_PREVIEW_FRAMES):
    """Where a throw goes: (the points it passes through, the trap as it ends up), stepped
    exactly as a thrown one is."""
    t = Trap(x, y, vx, vy)
    points = [(t.x, t.y)]
    for _ in range(frames):
        t.step(solids)
        points.append((t.x, t.y))
        if t.state != FLYING:
            break
    return points, t


def static_seed(frame):
    """Which pattern of the jam's static is up on *frame*: it moves on every STATIC_EVERY frames."""
    return frame // STATIC_EVERY


class Charge:
    """The one trap held: ready, or recharging on its timer.  Where the charge comes from is
    here and nowhere else: the timer, and a refill for every new combo tier."""

    def __init__(self, full):
        self.full = full
        self.left = 0           # frames until ready; 0: ready

    @property
    def ready(self):
        return self.left <= 0

    @property
    def frac(self):
        return 1.0 if self.ready else max(0.0, 1 - self.left / self.full)

    def tick(self):
        if self.left > 0:
            self.left -= 1

    def spend(self):
        self.left = self.full

    def refill(self):
        """Ready at once: a new combo tier earns it, whatever the timer says."""
        self.left = 0


# ---- how it looks ------------------------------------------------------------------------------
# Drawn from what the sim says, never the clock: an armed trap blinks by its own age, and the
# jam's static moves on a pattern picked by the frame (static_seed), so a capture is repeatable.

WHITE = (255, 255, 255)
DARK = (14, 18, 30)
LOST_RGB = (255, 70, 90)        # an aim that ends down a pit


def draw_trap(surface, t, cam_x):
    """The trap: a small neon mine, a dark disc with a lime rim and a core that blinks once it is
    armed; spinning end over end while it flies."""
    sx, sy = t.x - cam_x, t.y
    if not -40 < sx < surface.get_width() / d.scale + 40:
        return
    if t.state == FLYING:
        a = t.age * 0.45
        for k in (3, 2, 1):                                         # a short trail behind it
            hl.add(surface, hl.soft_dot(5, hl.mul(COLOUR, 0.18 * (4 - k))),
                   (sx - t.vx * k * 0.8 - 5, sy - t.vy * k * 0.8 - 5))
        pts = [(sx + math.cos(a + i * math.pi / 2) * 8, sy + math.sin(a + i * math.pi / 2) * 4) for i in range(4)]
        d.polygon(surface, DARK, pts)
        d.polygon(surface, COLOUR, pts, 2)
        d.circle(surface, WHITE, (sx, sy), 2)
        return
    lit = t.lit()
    hl.add(surface, hl.soft_dot(18, hl.mul(COLOUR, 0.55 if lit else 0.25)), (sx - 18, sy - 24))
    d.ellipse(surface, DARK, (sx - 13, sy - 7, 26, 8))                          # the base, on the ground
    d.ellipse(surface, hl.mul(COLOUR, 0.9), (sx - 13, sy - 7, 26, 8), 2)
    for side in (-1, 1):                                                         # two prongs
        d.line(surface, hl.mul(COLOUR, 0.8), (sx + side * 6, sy - 6), (sx + side * 10, sy - 13), 2)
    d.rect(surface, DARK, (sx - 5, sy - 13, 10, 8), border_radius=3)             # the dome
    core = hl.mix(COLOUR, WHITE, 0.6) if lit else hl.mul(COLOUR, 0.55)
    d.circle(surface, core, (sx, sy - 10), 3)
    if lit:
        d.circle(surface, WHITE, (sx, sy - 10), 1)


def draw_aim(surface, points, end, cam_x, crosshair=None):
    """The aim: a dotted arc from the hand to where it lands, and a marker there -- a ring on what
    it lands on, or a red cross where it drops out of sight down a pit -- with a crosshair on the
    cursor, if the mouse is aiming."""
    lost = end.state == LOST
    rgb = LOST_RGB if lost else COLOUR
    bottom = surface.get_height() / d.scale
    shown = [(x - cam_x, y) for x, y in points if y < bottom + 10]
    for i, (x, y) in enumerate(shown):
        if i % 2 or i < 2:
            continue
        along = i / max(1, len(shown))
        r = 4 if along < 0.6 else 3
        d.circle(surface, (8, 10, 20), (x, y), r + 1)
        d.circle(surface, hl.mul(rgb, 1 - 0.35 * along), (x, y), r)
    if lost:
        x, y = shown[-1] if shown else (points[-1][0] - cam_x, bottom)
        y = min(y, bottom - 12)
        for a, b in (((-7, -7), (7, 7)), ((-7, 7), (7, -7))):
            d.line(surface, (8, 10, 20), (x + a[0], y + a[1]), (x + b[0], y + b[1]), 5)
            d.line(surface, rgb, (x + a[0], y + a[1]), (x + b[0], y + b[1]), 3)
    elif end.state == ARMED:
        x, y = end.x - cam_x, end.y
        hl.add(surface, hl.soft_dot(16, hl.mul(COLOUR, 0.4)), (x - 16, y - 16))
        d.ellipse(surface, (8, 10, 20), (x - 19, y - 7, 38, 12), 4)
        d.ellipse(surface, COLOUR, (x - 18, y - 6, 36, 10), 2)
        d.line(surface, WHITE, (x, y - 3), (x, y - 17), 2)
        d.polygon(surface, COLOUR, [(x - 5, y - 20), (x + 5, y - 20), (x, y - 13)])
    if crosshair is not None:
        cx, cy = crosshair
        for colour, w in (((8, 10, 20), 4), (WHITE, 2)):
            d.circle(surface, colour, (cx, cy), 11, w)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                d.line(surface, colour, (cx + dx * 6, cy + dy * 6), (cx + dx * 16, cy + dy * 16), w)


def draw_static(surface, cx, feet_y, w, h, frame):
    """Jammed: the body torn by static -- bars of it offset across the figure, a scatter of
    noise, and lime brackets round it.  The same amount of light on every frame: the tear moves
    (every STATIC_EVERY frames), it never flashes."""
    rng = random.Random(static_seed(frame) * 7919 + 101)
    top = feet_y - h - 6
    span = h + 10
    for _ in range(6):
        y = top + rng.uniform(0, span)
        bw = rng.uniform(0.6, 1.3) * (w + 16)
        x = cx - bw / 2 + rng.uniform(-9, 9)
        colour = rng.choice((COLOUR, WHITE, (120, 230, 255)))
        d.rect(surface, hl.mul(colour, 0.85), (x, y, bw, rng.choice((2, 2, 3, 4))))
    for _ in range(18):
        x, y = cx + rng.uniform(-w / 2 - 6, w / 2 + 6), top + rng.uniform(0, span)
        d.rect(surface, rng.choice((COLOUR, WHITE)), (x, y, 2, 2))
    box = pygame.Rect(0, 0, w + 18, h + 14)
    box.midbottom = (cx, feet_y + 4)
    hl.brackets(surface, box, COLOUR, 7, 2)
