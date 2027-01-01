"""What the droid leaves behind it, what its dash leaves, and what closes on the Phantom as it winds up: skins, bought
with coins in the LOCKER and drawn by this module.

Looks only, and quiet: a trail is behind the droid, never ahead of it, no longer than TRAIL_PX, and gone in
TRAIL_FRAMES, because nothing in a run may pull the eye off the street.  A wind-up closes at the size and the pace of the
ring it is worn in place of, so it says the same thing at the same moment.

Everything is worked out from where the droid has been (Player.been) and keyed to the street itself, so the same run
always leaves the same trail: no dice, and nothing kept.

Another one is a row of tuning.TRAIL_SKINS, DASH_SKINS or WINDUP_SKINS and its art function here, under the same key.
"""

import collections
import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase.sprites import RUNNER_AX, RUNNER_AY, RUNNER_H, RUNNER_W, runner_frame
from phantom_chase.tuning import (
    DASH_SKINS,
    DASH_TRAIL_PX,
    TRAIL_FRAMES,
    TRAIL_PX,
    TRAIL_SKINS,
    WINDUP_SKINS,
)

TABLES = {'trail': TRAIL_SKINS, 'dash': DASH_SKINS, 'windup': WINDUP_SKINS}
DEFAULTS = {category: table[0][0] for category, table in TABLES.items()}
COLOURS = {row[0]: row[4] for table in TABLES.values() for row in table}
wearing = dict(DEFAULTS)
ART = {}                            # key -> its art; the first of each table is the game's own, and has none here
WHITE = (255, 255, 255)
GATHER = (255, 190, 120)            # a wind-up's colour, whatever its shape: it is a warning before it is a skin


def wear(**worn):
    """What a run is drawn with from now on.  One the game does not know is the game's own."""
    for category, table in TABLES.items():
        key = worn.get(category)
        wearing[category] = key if key in {row[0] for row in table} else DEFAULTS[category]


def art(key):
    """Register an art function as the skin *key*."""
    def keep(draw):
        ART[key] = draw
        return draw
    return keep


# ---- where it has been ---------------------------------------------------------------------------------------
# One place it was: where that is now on the screen, whether it was on the street, how far gone (0 to 1), the street's own
# measure of it (world x), and how many ticks ago
Step = collections.namedtuple('Step', 'x y ground gone street ago')


def steps(been, at, k, longest, dashed=False):
    """The places in *been* (Player.been: world x, y, on the street, dashing; the newest last) as Steps, the newest first.

    at: where its feet are on the screen now.  k: how many times its size it is drawn.  *dashed*: only the last dash's.
    It stops where the droid was put somewhere else, and at *longest* px."""
    out, (wx, wy, *_) = [], been[-1]
    last, went, started = (wx, wy), 0.0, False
    for ago, (x, y, ground, dash) in enumerate(reversed(been)):
        moved = math.hypot(x - last[0], y - last[1])
        if moved > 60 or (dashed and started and not dash):
            break
        went, last = went + moved, (x, y)           # up and down as well as along: thrown off a pad, it is no longer than on the road
        if dashed and not dash:             # since it ended: the road between is not the dash's
            continue
        if dashed and not started:
            went = 0.0
        started = True
        gone = max(ago / TRAIL_FRAMES, went / longest)
        if gone >= 1:
            break
        out.append(Step(at[0] + (x - wx) * k, at[1] + (y - wy) * k, ground, gone, x, ago))
    return out


def cells(path, every):
    """The marks on the street, *every* px of it, that *path* went by: (which mark, a Step at it).  The marks are the
    street's and not the droid's, so what is left at one stays where it was left."""
    for new, old in zip(path, path[1:]):
        for n in range(math.floor(old.street / every) + 1, math.floor(new.street / every) + 1):
            u = (n * every - old.street) / max(0.001, new.street - old.street)
            yield n, Step(*(a + (b - a) * u for a, b in zip((old.x, old.y), (new.x, new.y))), old.ground and new.ground,
                          old.gone + (new.gone - old.gone) * u, n * every, old.ago + (new.ago - old.ago) * u)


def any_of(n, salt=0):
    """A number from 0 to 1 that is always this mark's: what makes one spark fall further than the next."""
    v = math.sin(n * 12.9898 + salt * 78.233) * 43758.5453
    return v - math.floor(v)


class Sheet:
    """Somewhere clear to draw a path's light on, and where it goes: so a fade is a fade over whatever is behind it."""

    def __init__(self, path, k, up=60):
        self.x = min(s.x for s in path) - 24 * k
        self.y = min(s.y for s in path) - up * k
        self.surf = gfx.surface((max(s.x for s in path) - self.x + 24 * k, max(s.y for s in path) - self.y + 12 * k), pygame.SRCALPHA)

    def at(self, x, y):
        return x - self.x, y - self.y

    def put(self, surface):
        gfx.blit(surface, self.surf, (self.x, self.y))


def _fade(gone, most):
    return max(0, min(255, int(most * (1 - gone) ** 1.3)))


# ---- trails: as it runs --------------------------------------------------------------------------------------
@art('trail:line')
def _line(surface, path, k, t, rgb, look):
    """A ribbon of light along the way it came, over every leap of it."""
    sheet = Sheet(path, k)
    for most, wide, colour in ((70, 11, rgb), (200, 5, rgb), (230, 1.6, WHITE)):
        for a, b in zip(path, path[1:]):
            wa, wb = (wide * (1 - s.gone) * k / 2 for s in (a, b))
            (ax, ay), (bx, by) = sheet.at(a.x, a.y - 23 * k), sheet.at(b.x, b.y - 23 * k)
            gfx.polygon(sheet.surf, (*colour, _fade(b.gone, most)), ((ax, ay - wa), (bx, by - wb), (bx, by + wb), (ax, ay + wa)))
    sheet.put(surface)


@art('trail:steps')
def _steps(surface, path, k, t, rgb, look):
    """The street lights up where it ran, a slab at a time.  In the air it leaves nothing: there is no street there."""
    sheet = Sheet(path, k)
    for _, s in cells(path, 15):
        if s.ground:
            x, y = sheet.at(s.x, s.y)
            for n, (most, high) in enumerate(((90, 1.0), (130, 0.6), (190, 0.3))):      # light standing up off a slab, strongest at the road
                tall, half = (5 + 17 * (1 - s.gone) ** 1.5) * high * k, (6.5 - n * 0.6) * k
                gfx.polygon(sheet.surf, (*rgb, _fade(s.gone * 0.8, most)), ((x - half, y), (x + half, y), (x + half * 0.75, y - tall), (x - half * 0.75, y - tall)))
            gfx.rect(sheet.surf, (*rgb, _fade(s.gone * 0.8, 255)), (x - 6.5 * k, y - 2 * k, 13 * k, 5 * k))
            gfx.rect(sheet.surf, (255, 225, 245, _fade(s.gone, 255)), (x - 5 * k, y - 1 * k, 10 * k, 2 * k))
    sheet.put(surface)


@art('trail:static')
def _static(surface, path, k, t, rgb, look):
    """Its signal, arriving late: slivers of it, out of line, in the two colours a bad picture splits into."""
    sheet = Sheet(path, k)
    for n, s in cells(path, 17):
        for i in range(6):
            slip, wide = (any_of(n, i) - 0.5) * 14, 5 + 15 * any_of(n, i + 20) * (1 - s.gone)
            if any_of(n, i + 40) < 0.3 + 0.5 * s.gone:          # it breaks up as it goes
                continue
            x, y = sheet.at(s.x + slip * k, s.y - (9 + 7 * i) * k)
            gfx.rect(sheet.surf, (*(rgb if (n + i) % 2 else (255, 60, 200)), _fade(s.gone, 190)), (x - wide * k / 2, y, wide * k, 2.4 * k))
    sheet.put(surface)


@art('trail:sparks')
def _sparks(surface, path, k, t, rgb, look):
    """It sheds sparks, and they fall where it shed them."""
    sheet = Sheet(path, k)
    for n, s in cells(path, 6):
        fall = 0.07 * s.ago ** 2 - any_of(n, 3) * 1.3 * s.ago
        y = min(-1.0, fall - 8 - 24 * any_of(n, 1))             # none goes through the road
        x0, y0 = sheet.at(s.x + (any_of(n, 2) - 0.5) * 12 * k, s.y + y * k)
        hot = 1 - s.gone
        colour = tuple(int(a + (b - a) * hot ** 2) for a, b in zip(rgb, (255, 244, 190)))
        size, bright = (1.0 + 1.3 * hot * any_of(n, 4)) * k, int(255 * (1 - s.gone) ** 0.6)
        gfx.line(sheet.surf, (*rgb, bright * 3 // 4), (x0, y0), (x0 - 5 * hot * k, y0 - (3 + 2 * any_of(n, 5)) * hot * k), max(1, round(size)))
        gfx.circle(sheet.surf, (*colour, bright), (x0, y0), size)
    sheet.put(surface)


# ---- what a dash leaves --------------------------------------------------------------------------------------
@art('dash:bolt')
def _bolt(surface, path, k, t, rgb, look):
    """Lightning, from where the dash began to the droid: it has already landed."""
    sheet, beat = Sheet(path, k), int(t * 15)
    marks = [(path[0].x, path[0].y - 24 * k, path[0].gone)]
    marks += [(s.x, s.y - (24 + 24 * (any_of(n, beat) - 0.5)) * k, s.gone) for n, s in reversed(list(cells(path, 11)))]
    marks = [(*sheet.at(x, y), gone) for x, y, gone in sorted(marks, reverse=True)]
    for most, wide, colour in ((90, 9, rgb), (220, 4, rgb), (255, 1.6, WHITE)):
        for (ax, ay, _), (bx, by, gone) in zip(marks, marks[1:]):
            gfx.line(sheet.surf, (*colour, _fade(gone, most)), (ax, ay), (bx, by), max(1, round(wide * (1 - 0.6 * gone) * k)))
    for i, (x, y, gone) in enumerate(marks[1:-1]):              # ...and what forks off it, every third mark
        if i % 3 == beat % 3:
            down = 1 if any_of(i, beat + 9) > 0.5 else -1
            gfx.lines(sheet.surf, (*rgb, _fade(gone, 190)), False, ((x, y), (x - 9 * k, y + 8 * down * k), (x - 14 * k, y + 17 * down * k)), max(1, round(1.5 * k)))
    sheet.put(surface)


@functools.lru_cache(maxsize=128)
def _outline(look, rgb, alpha, size):
    """The shape of the droid in a dash, as a line of light and nothing in it."""
    out = (int(RUNNER_W * size), int(RUNNER_H * size))
    body = runner_frame(rgb, (18, 18, 30), rgb, 'dash', 0, out=out, look=look)
    mask = pygame.mask.from_surface(body, 100)
    art = gfx.surface(out, pygame.SRCALPHA)
    for shape in mask.connected_components(minimum=30):
        edge = shape.outline()
        pygame.draw.polygon(art, (*rgb, alpha // 6), edge)
        pygame.draw.lines(art, (*rgb, alpha), True, edge, max(1, gfx.thickness(1.6 * size)))
    return art


@art('dash:stills')
def _stills(surface, path, k, t, rgb, look):
    """Its own shape, left standing in the air where it was, one after another."""
    for n, s in cells(path, 34):
        colour = rgb if n % 2 else (255, 90, 210)
        gfx.blit(surface, _outline(look, colour, _fade(s.gone, 250) // 15 * 15, k), (s.x - RUNNER_AX * k, s.y - RUNNER_AY * k))


@art('dash:burn')
def _burn(surface, path, k, t, rgb, look):
    """A line of fire along the way it went, lowest where it is oldest."""
    sheet = Sheet(path, k)
    for most, size, colour in ((130, 1.0, (255, 70, 20)), (210, 0.68, rgb), (255, 0.34, (255, 240, 170))):
        for n, s in cells(path, 10):
            x, y = sheet.at(s.x, s.y)
            tall = (10 + 15 * any_of(n, 1)) * min(1.0, 0.35 + s.ago / 5) * (1 - s.gone) * size * k
            sway = 3.5 * math.sin(t * 17 + n * 1.9) * size * k
            half = 7.5 * size * k
            gfx.polygon(sheet.surf, (*colour, _fade(s.gone, most)),
                        ((x - half, y), (x - half * 0.7, y - tall * 0.45), (x - 2 * k + sway, y - tall), (x + half * 0.5, y - tall * 0.5), (x + half, y)))
    sheet.put(surface)


@art('dash:wake')
def _wake(surface, path, k, t, rgb, look):
    """The air it pushed aside: two lines of it, opening as they go, and the calm between them."""
    sheet = Sheet(path, k, up=74)
    for up, way, wide in ((-44, -1, 3), (-6, 1, 3), (-34, -0.45, 1.6), (-16, 0.45, 1.6)):
        line = []
        for s in path:
            open_ = 15 * s.gone ** 0.8 * way
            line.append((*sheet.at(s.x, s.y + (up + min(open_, 5)) * k), s.gone))
        for (ax, ay, _), (bx, by, gone) in zip(line, line[1:]):
            gfx.line(sheet.surf, (*rgb, _fade(gone, 90)), (ax, ay), (bx, by), max(1, round(wide * 2.4 * k)))
            gfx.line(sheet.surf, (235, 250, 255, _fade(gone, 225)), (ax, ay), (bx, by), max(1, round(wide * (1 - gone) * k)))
    sheet.put(surface)


# ---- wind-ups: what closes on the Phantom before it strikes ----------------------------------------------------
def _out(x, y, angle, far):
    return x + math.cos(angle) * far, y + math.sin(angle) * far


@art('windup:talons')
def _talons(surface, x, y, r, tell, k):
    """Five claws, closing like a hand."""
    for i in range(5):
        a = math.radians(-90 + 72 * i) + 0.9 * tell
        side, back, belly = a + math.pi / 2, [], []
        for n in range(8):                                      # from its root to its point, which is where the ring would be
            u = n / 7
            bend, thick = 15 * (1 - u) * u ** 0.6 * k, 6 * (1 - u) ** 1.1 * k
            on = _out(x, y, a, r + 32 * (1 - u) * k)
            back.append(_out(*on, side, bend + thick))
            belly.append(_out(*on, side, bend - thick * 0.6))
        gfx.polygon(surface, GATHER, back + belly[::-1])


@art('windup:lock')
def _lock(surface, x, y, r, tell, k):
    """A sight, turning as it comes in, and square as it locks."""
    turn = math.radians(70) * (1 - tell)
    wide = max(2, round(2.4 * k))
    for i in range(4):
        a = math.radians(45 + 90 * i) + turn
        corner = _out(x, y, a, r * 1.12)
        for along in (a + math.radians(135), a - math.radians(135)):
            gfx.line(surface, GATHER, corner, _out(*corner, along, (8 + 0.14 * r / k) * k), wide)
        b = a + math.radians(45)
        gfx.line(surface, GATHER, _out(x, y, b, r * 0.86), _out(x, y, b, r * 0.86 + 7 * k), max(1, round(1.5 * k)))


@art('windup:jaws')
def _jaws(surface, x, y, r, tell, k):
    """Two rows of teeth, and it is between them."""
    half = 20 * k + r * 0.42
    for way in (-1, 1):
        gum = [(x + half * u, y + way * (r + 7 * k - 9 * k * u * u)) for u in (-1, -0.6, -0.2, 0.2, 0.6, 1)]
        gfx.lines(surface, GATHER, False, gum, max(2, round(2.4 * k)))
        for (ax, ay), (bx, by) in zip(gum, gum[1:]):
            gfx.polygon(surface, GATHER, ((ax, ay), (bx, by), ((ax + bx) / 2, (ay + by) / 2 - way * 11 * k)))


# ---- what the game calls -------------------------------------------------------------------------------------
def behind(surface, p, at, t, look, k=1.0, worn=None):
    """What the runner *p* is leaving behind it, drawn before it is; its feet are at *at*.  *look*: which of the droid's kin."""
    worn = worn or wearing
    for category, longest in (('trail', TRAIL_PX), ('dash', DASH_TRAIL_PX)):
        key = worn[category]
        if key in ART and len(p.been) > 1:
            path = steps(p.been, at, k, longest, dashed=category == 'dash')
            if len(path) > 1:
                ART[key](surface, path, k, t, p.seat_rgb or COLOURS[key], look)


def own_dash():
    """Whether the dash leaves what the game itself has it leave: its afterimages."""
    return wearing['dash'] not in ART


def gathering(surface, at, tell, k=1.0, key=None):
    """What closes on a Phantom winding up, *tell* (0 to 1) of the way through, about its middle *at*."""
    r = (int(70 * (1 - tell)) + 20) * k
    draw = ART.get(key or wearing['windup'])
    if draw:
        draw(surface, *at, r, tell, k)
    else:
        gfx.circle(surface, GATHER, at, r, max(2, round(2 * k)))
