"""What the Phantom can do now, shown where you look.

Over the Phantom, **one mark**, never two: the move that best beats what the droid can do this moment, with its button.
For all of them, one of two (the setting ``hunt_ready``, changed in HUNT's pause menu):

- **hand**: each move on a picture of its own button, laid out in the road as the buttons are under your hands, so
  what is ready and what to press are one look at one place, and the place itself says which finger.
- **corner**: the panel at the top left (hud.draw_hunt).

Each takes the moves as the HUD has them (hud.Move) and *best*, the one to stand out, or None.  *late* is
{move: frames since it was pressed too soon}.  *key(move, rect, most)* draws a move's button.
"""

import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hud
from phantom_chase.screen import WIDTH

LOOKS = (('hand', "ON YOUR BUTTONS"), ('corner', "IN THE CORNER"))         # the first is what a new player gets
INK, WHITE = (8, 8, 20), (255, 255, 255)
LATE_FRAMES = 40                        # pressed too soon, how long it has yet is shown for this long
POP_FRAMES = 14                         # one that is back swells in over this many

MARK_PX, MARK_UP = 42, 84               # its size, and how far over the Phantom's middle
MARK_TOP = 120                          # no mark is higher than this
MARK_NEWS = 45                          # with nothing to stand out, one just back is shown this long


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


def draw_one(surf, moves, best, late, key, at, px):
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
    back = [m for m in moves if m.ready and m.ready_age is not None and m.ready_age * 60 < MARK_NEWS]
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


# ---- your buttons, laid out as they are under your hands
CAP_W, CAP_H, CAP_BEST = 64, 38, 1.18           # one, and how much larger the best is
KEY_ROWS = ('qwertyuiop', 'asdfghjkl', 'zxcvbnm')
# Where each of a pad's buttons goes, from the middle of the road: triggers over bumpers, and the four round ones in their diamond
PAD_AT = {'lt': (-172, 649), 'lb': (-172, 694), 'rt': (172, 649), 'rb': (172, 694),
          'y': (0, 649), 'a': (0, 700), 'x': (-48, 692), 'b': (48, 692)}
PAD_ELSE = ((-250, 670), (250, 670), (-328, 670), (328, 670))           # one bound to anything else
KEY_Y, KEY_GAP, KEY_WIDE = (649, 695), 10, 104          # a key with a long name (Shift) is as wide as it is on a keyboard


def pad_places(controls):
    """{move: (x, y, width)} for {move: the pad control it is on}."""
    spare = iter(PAD_ELSE)
    return {move: (WIDTH / 2 + at[0], at[1], CAP_W) for move, c in controls.items() for at in (PAD_AT.get(c) or next(spare),)}


def key_places(names):
    """{move: (x, y, width)} for {move: its key's name}: the keys over the bottom row on one line, that row and Shift on
    the next, each in the order they are on a keyboard."""
    def where(name):
        for row, keys in enumerate(KEY_ROWS):
            if len(name) == 1 and name.lower() in keys:
                return row // 2, keys.index(name.lower())
        return 1, -1 if name.lower().startswith('left') else 20
    lines = ([], [])
    for move, name in names.items():
        line, column = where(name)
        lines[line].append((column, move, KEY_WIDE if len(name) > 2 else CAP_W))
    out = {}
    for y, line in zip(KEY_Y, lines):
        x = WIDTH / 2 - (sum(w for *_, w in line) + KEY_GAP * (len(line) - 1)) / 2
        for _, move, w in sorted(line):
            out[move] = x + w / 2, y, w
            x += w + KEY_GAP
    return out


def draw_hand(surf, moves, best, late, key, places):
    """Every move on its own button (*places*), filling as it comes back: one look for what is ready and where it is."""
    for m in sorted(moves, key=lambda m: m.move == best):
        (*at, wide), since, lit = places[m.move], late.get(m.move, LATE_FRAMES), m.move == best and m.ready
        k = 1.0 if m.ready_age is None else min(1.0, m.ready_age * 60 / POP_FRAMES)
        grow = (CAP_BEST if lit else 1.0) * (1 + 0.25 * (1 - k) ** 2 if m.ready else 1)
        box = pygame.Rect(0, 0, round(wide * grow), round(CAP_H * grow))
        box.center = at
        r = box.h // 2
        gfx.rect(surf, hud.BT_LIT if lit else INK, box.inflate(10, 10) if lit else box.inflate(4, 4), border_radius=r + 5)
        gfx.rect(surf, INK, box.inflate(4, 4), border_radius=r + 2)
        gfx.rect(surf, hud.mix(m.colour, INK, 0.12 if m.ready else 0.86), box, border_radius=r)
        if not m.ready and m.frac > 0:                  # filling from the left, or running down
            part = pygame.Rect(box.x, box.y, max(1, round(box.w * hud.clamp(m.frac))), box.h)
            gfx.set_clip(surf, part)
            gfx.rect(surf, hud.mix(m.colour, WHITE, 0.35) if m.running else hud.mix(m.colour, INK, 0.60), box, border_radius=r)
            gfx.set_clip(surf, None)
        gfx.rect(surf, WHITE if lit or m.running else hud.mix(m.colour, WHITE, 0.3) if m.ready else hud.mix(m.colour, INK, 0.45), box, 3 if lit else 2, border_radius=r)
        if m.ready and k < 1:
            gfx.rect(surf, m.colour, box.inflate(round(26 * k), round(26 * k)), max(1, int(5 * (1 - k))), border_radius=r + 13)
        left = box.x + 20 * grow
        if since < LATE_FRAMES and not m.ready:
            waiting(surf, m, (left, at[1]), since)
        else:
            hud.blit_centred(surf, hud.mark(m.move, round(24 * grow), WHITE if m.ready or m.running else hud.mix(m.colour, WHITE, 0.25)), (left, at[1]))
        key(m.move, pygame.Rect(round(left + 13 * grow), round(at[1] - 12), round(box.right - left - 19 * grow), 24), 24)
