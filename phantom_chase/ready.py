"""What the Phantom can do now, three ways of showing it, chosen in HUNT's pause menu (the setting ``hunt_ready``).

- **mark**: one mark over the Phantom, never two: the move that best beats what the droid can do this moment, with its button.
- **dial**: every move as a round picture in the dark of the road, close under the chase and always in the same place.
- **sight**: a sight round the droid, an arc of it to each move, and the one mark beside it.

Each takes the moves as the HUD has them (hud.Move) and *best*, the one to stand out, or None.  *late* is
{move: frames since it was pressed too soon}.  *key(move, rect, most)* draws a move's button.
"""

import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hud
from phantom_chase.screen import WIDTH

LOOKS = (('mark', "ONE MARK"), ('dial', "DIAL"), ('sight', "SIGHT"))         # the first is what a new player gets
INK, WHITE = (8, 8, 20), (255, 255, 255)
LATE_FRAMES = 40                        # pressed too soon, how long it has yet is shown for this long
POP_FRAMES = 14                         # one that is back swells in over this many

MARK_PX, MARK_UP = 42, 84               # its size, and how far over the Phantom's middle
MARK_TOP = 120                          # no mark is higher than this
MARK_NEWS = 45                          # with nothing to stand out, one just back is shown this long

DIAL_Y, DIAL_STEP, DIAL_PX, DIAL_BEST = 664, 74, 42, 56     # in the road (GROUND_Y 620 to the foot of the screen)
DIAL_KEY_Y = 702

SIGHT_R, SIGHT_GAP = 64, 9              # its radius, and degrees between two arcs
SIGHT_FROM = 180                        # the first move's arc: on the left of the droid, where you come from
SIGHT_MARK, SIGHT_PX = -48, 38          # where its one mark is: ahead of the droid and over it, off you both


def arc(surf, colour, at, r, start, sweep, width):
    """Part of a ring: *sweep* degrees clockwise from *start* (0 is to the right)."""
    if sweep <= 0:
        return
    n = max(2, int(sweep / 7))
    points = [(at[0] + r * math.cos(math.radians(start + sweep * i / n)), at[1] + r * math.sin(math.radians(start + sweep * i / n)))
              for i in range(n + 1)]
    gfx.lines(surf, colour, False, points, width)


def popped(m, size):
    """*size*, larger as the move comes back."""
    k = 1.0 if m.ready_age is None else min(1.0, m.ready_age * 60 / POP_FRAMES)
    return round(size * (1 + 0.4 * (1 - k) ** 2) / 2) * 2, k


def ring_out(surf, m, at, size, k):
    if k < 1:
        gfx.circle(surf, m.colour, (int(at[0]), int(at[1])), int(size / 2 + 24 * k), max(1, int(5 * (1 - k))))


def waiting(surf, m, at, since):
    """How long a move pressed too soon needs yet, shaking its head."""
    words = f"{math.ceil(m.secs)}" if m.secs > 0 else f"{int(100 * m.frac)}%"
    x = at[0] + (4 * math.sin(since * 1.6) if since < 12 else 0)
    hud.text_ink(surf, words, 30, hud.mix(m.colour, WHITE, 0.45), x, at[1], anchor='centre', shadow=230)


def draw_one(surf, moves, best, late, key, at, px, news=True):
    """One mark at *at*, never two: the move you are in, running down; else one pressed too soon; else the best;
    else, for a moment, one just back."""
    by = {m.move: m for m in moves}
    soon = min((name for name, since in late.items() if since < LATE_FRAMES), key=late.get, default=None)
    running = next((m for m in moves if m.running), None)
    if running is not None:
        hud.blit_centred(surf, hud.badge(running.move, px, running.colour, False), at)
        arc(surf, INK, at, px / 2 + 5, -90, 360 * running.frac, 7)
        arc(surf, WHITE, at, px / 2 + 5, -90, 360 * running.frac, 4)
        return
    if soon is not None:
        waiting(surf, by[soon], at, late[soon])
        return
    back = [m for m in moves if news and m.ready and m.ready_age is not None and m.ready_age * 60 < MARK_NEWS]
    m = by[best] if best is not None else min(back, key=lambda m: m.ready_age, default=None)
    if m is None:
        return
    size, k = popped(m, px if best is not None else px - 10)
    ring_out(surf, m, at, size, k)
    hud.blit_centred(surf, hud.badge(m.move, size, m.colour, best is not None), at)
    if best is not None:
        key(m.move, pygame.Rect(round(at[0] + px / 2 + 5), round(at[1] - 12), 64, 24), 24)


def draw_mark(surf, moves, best, late, key, you):
    """*you*: the middle of the Phantom."""
    up = MARK_UP if you[1] - MARK_UP > MARK_TOP else -MARK_UP       # under it, up where the distance is written
    draw_one(surf, moves, best, late, key, (you[0], you[1] - up), MARK_PX)


def dial_at(i, n):
    return WIDTH / 2 + (i - (n - 1) / 2) * DIAL_STEP, DIAL_Y


def draw_dial(surf, moves, best, late, key):
    n = len(moves)
    for i, m in enumerate(moves):
        if m.tied:                                      # one meter fills them both
            (x, y), (x2, _) = dial_at(i, n), dial_at(i + 1, n)
            gfx.line(surf, hud.mix(m.colour, INK, 0.0 if m.ready else 0.55), (x, y), (x2, y), 4)
    for i, m in enumerate(moves):
        at, since = dial_at(i, n), late.get(m.move, LATE_FRAMES)
        lit = m.move == best
        r = DIAL_PX / 2
        if m.ready:
            size, k = popped(m, DIAL_BEST if lit else DIAL_PX)
            if lit:
                hud.glow_disc(surf, at, DIAL_BEST // 2, m.colour, 190, 14)
            ring_out(surf, m, at, size, k)
            hud.blit_centred(surf, hud.badge(m.move, size, m.colour, lit), at)
        else:
            gfx.circle(surf, INK, at, r + 1)
            gfx.circle(surf, (44, 44, 66), at, r - 1, 3)
            arc(surf, WHITE if m.running else hud.mix(m.colour, INK, 0.2), at, r - 2, -90, 360 * hud.clamp(m.frac), 4)
            if since < LATE_FRAMES:
                waiting(surf, m, at, since)
            else:
                img = hud.mark(m.move, 22, WHITE if m.running else hud.mix(m.colour, INK, 0.45))
                hud.blit_centred(surf, img, at)
        key(m.move, pygame.Rect(round(at[0] - 34), DIAL_KEY_Y - 9, 68, 18), 18)


def sight_arc(i, n):
    """(where the *i*-th move's arc starts, how far it goes), in degrees."""
    each = 360 / n
    return SIGHT_FROM - each / 2 + i * each + SIGHT_GAP / 2, each - SIGHT_GAP


def draw_sight(surf, moves, best, late, key, droid):
    """*droid*: the middle of the droid."""
    n, a = len(moves), math.radians(SIGHT_MARK)
    at = droid[0] + (SIGHT_R + 30) * math.cos(a), droid[1] + (SIGHT_R + 30) * math.sin(a)
    for i, m in enumerate(moves):
        start, sweep = sight_arc(i, n)
        lit = m.move == best
        k = 1.0 if m.ready_age is None else min(1.0, m.ready_age * 60 / POP_FRAMES)
        r = SIGHT_R + (22 * (1 - k) ** 2 if m.ready else 0)         # one that is back closes in on it
        arc(surf, INK, droid, r, start - 2, sweep + 4, 12 if lit else 9)
        if m.ready:
            arc(surf, hud.mix(m.colour, WHITE, 0.45 if lit else 0.1), droid, r, start, sweep, 8 if lit else 5)
        else:
            arc(surf, hud.mix(m.colour, INK, 0.72), droid, r, start, sweep, 3)
            arc(surf, WHITE if m.running else hud.mix(m.colour, INK, 0.25), droid, r, start, sweep * hud.clamp(m.frac), 3)
    draw_one(surf, moves, best, late, key, at, SIGHT_PX, news=False)
