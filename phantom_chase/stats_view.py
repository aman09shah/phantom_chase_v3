"""The stats screen: lifetime totals as tiles, and the run history as charts.

It was a column of thirteen numbers.  The totals are still here, but the screen
leads with what only the run history can show -- how far each recent run got, in
which mode, against the best and the average, and what keeps ending them.  The
history is phantom_chase/history.py's one line per run; the totals are the
save's.  Everything here draws in the game's 1280x720.
"""

import functools
import math
from collections import namedtuple

import pygame

from phantom_chase import draw as gfx
from phantom_chase.render import LabelFont, alpha_rect, text_surface

INTRO_S = 0.9                   # the charts grow in over this long when the screen opens
RECENT = 30                     # runs on the bar chart

# In the menus' margins (84px each side), under the column's heading and its small print
TILES_RECT = pygame.Rect(84, 170, 1112, 76)
CHART_RECT = pygame.Rect(84, 260, 664, 280)
ENDINGS_RECT = pygame.Rect(762, 260, 434, 280)
STRIP_RECT = pygame.Rect(84, 554, 1112, 44)

EDGE = (40, 46, 72)             # a panel on the evenly darkened page: an outline, not a fill
GRID = (36, 40, 66)
DIM = (120, 128, 170)
SOFT = (200, 204, 224)
WHITE = (255, 255, 255)

# What ends a run: its name on the legend, and its colour on the ring.  The keys are
# the ones a run records as its cause (Game.DEATH_CAUSES); anything else is 'other'.
CAUSES = {
    'phantom': ("Caught by the Phantom", (255, 50, 80)),
    'phantom_shot': ("The Phantom's shot", (255, 70, 210)),
    'cyber_gun': ("The Cyber Gun", (255, 140, 0)),
    'bomb': ("A bomb blast", (255, 225, 40)),
    'spikes': ("Spikes", (0, 220, 160)),
    'laser_gate': ("A laser gate", (170, 100, 255)),
    'pit': ("A fall", (80, 140, 255)),
    'other': ("Something else", (130, 130, 160)),
}

Run = namedtuple('Run', 'distance mode best')
Ending = namedtuple('Ending', 'key count share')
Tile = namedtuple('Tile', 'label value fmt sub colour')


# ---- what the charts are read from ---------------------------------------------

def _finished(rows):
    return [r for r in rows if isinstance(r.get('distance_m'), (int, float))]


def recent_runs(rows, limit=RECENT):
    """The latest *limit* runs, oldest first, with the longest of them marked."""
    runs = _finished(rows)[-limit:]
    best = max(range(len(runs)), key=lambda i: runs[i]['distance_m'], default=None)
    return [Run(int(r['distance_m']), r.get('mode') or 'rookie', i == best) for i, r in enumerate(runs)]


def run_endings(rows):
    """What ended each run, counted: largest first, and anything unnamed last."""
    counts = {}
    for r in _finished(rows):
        key = r.get('cause') if r.get('cause') in CAUSES else 'other'
        counts[key] = counts.get(key, 0) + 1
    total = sum(counts.values())
    order = sorted(counts.items(), key=lambda kv: (kv[0] == 'other', -kv[1]))
    return [Ending(k, n, n / total) for k, n in order]


def nice_ceiling(value):
    """The top of an axis: the first round number at or above *value*."""
    if value <= 10:
        return 10
    magnitude = 10 ** math.floor(math.log10(value))
    for step in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if step * magnitude >= value:
            return int(step * magnitude)
    return int(10 * magnitude)


def intro(seconds):
    """How far grown the charts are, *seconds* after the screen opened: eased out."""
    p = max(0.0, min(1.0, seconds / INTRO_S))
    return 1.0 - (1.0 - p) ** 3


# ---- drawing ---------------------------------------------------------------------

@functools.lru_cache(maxsize=8)
def _label(px):
    return LabelFont(px)


def _panel(surface, rect, title=None):
    gfx.rect(surface, EDGE, rect, 1, border_radius=4)
    if title:
        gfx.blit(surface, _label(19).render(title, True, DIM), (rect.x + 18, rect.y + 14))


def draw(surface, seconds, tiles, runs, endings, strip, mode_colours):
    """The whole screen below its title, *seconds* after it opened."""
    grow = intro(seconds)
    draw_tiles(surface, TILES_RECT, tiles, grow)
    draw_distance_chart(surface, CHART_RECT, runs, seconds, mode_colours)
    draw_endings(surface, ENDINGS_RECT, endings, grow)
    draw_strip(surface, STRIP_RECT, strip)


def draw_tiles(surface, rect, tiles, grow):
    """The headline numbers, counting up as the screen opens."""
    gap = 16
    w = (rect.w - gap * (len(tiles) - 1)) // len(tiles)
    for i, tile in enumerate(tiles):
        r = pygame.Rect(rect.x + i * (w + gap), rect.y, w, rect.h)
        _panel(surface, r)
        gfx.rect(surface, tile.colour, (r.x, r.y + 14, 4, r.h - 28), border_radius=2)
        gfx.blit(surface, _label(17).render(tile.label, True, DIM), (r.x + 20, r.y + 12))
        value = text_surface(tile.fmt(round(tile.value * grow)), 40, tile.colour)
        gfx.blit(surface, value, (r.x + 20, r.bottom - value.get_height() - 8))
        if tile.sub:
            sub = _label(16).render(tile.sub, True, DIM)
            gfx.blit(surface, sub, (r.right - sub.get_width() - 16, r.y + 13))


def _axis_label(metres):
    return f"{metres / 1000:g}k" if metres >= 1000 else f"{metres}"


def draw_distance_chart(surface, rect, runs, seconds, mode_colours):
    """How far each recent run got, a bar each, in its mode's colour."""
    _panel(surface, rect, f"DISTANCE  /  LAST {len(runs)} RUNS" if runs else "DISTANCE")
    plot = pygame.Rect(rect.x + 62, rect.y + 52, rect.w - 84, rect.h - 92)

    # The modes that are on the chart, as a key along the top
    x = rect.right - 18
    for mode in reversed([m for m in mode_colours if any(r.mode == m for r in runs)]):
        name = _label(16).render(mode.upper(), True, SOFT)
        x -= name.get_width()
        gfx.blit(surface, name, (x, rect.y + 16))
        x -= 16
        gfx.rect(surface, mode_colours[mode], (x, rect.y + 19, 10, 10), border_radius=2)
        x -= 18

    top = nice_ceiling(max(100, max((r.distance for r in runs), default=0)))
    for i in range(5):
        y = plot.bottom - plot.h * i // 4
        gfx.line(surface, GRID, (plot.x, y), (plot.right, y), 1)
        if runs:                            # an empty chart has no scale to read
            label = _label(15).render(_axis_label(top * i // 4), True, DIM)
            gfx.blit(surface, label, (plot.x - label.get_width() - 10, y - label.get_height() // 2))
    for text, right in (("OLDER", False), ("LATEST", True)):
        label = _label(15).render(text, True, DIM)
        gfx.blit(surface, label, (plot.right - label.get_width() if right else plot.x, plot.bottom + 10))

    if not runs:
        for i, h in enumerate((0.3, 0.5, 0.4, 0.7, 0.55, 0.8, 0.6, 0.9)):
            slot = plot.w / 8
            gfx.blit(surface, alpha_rect(int(slot * 0.6), int(plot.h * h), (90, 96, 140, 40), 3),
                     (int(plot.x + i * slot + slot * 0.2), int(plot.bottom - plot.h * h)))
        note = text_surface("Finish a run and it shows up here.", 26, SOFT)
        gfx.blit(surface, note, (plot.centerx - note.get_width() // 2, plot.centery - note.get_height() // 2))
        return

    slot = plot.w / max(len(runs), 12)
    width = max(4, int(slot * 0.68))
    stagger = 0.35 / len(runs)
    best_bar = None
    for i, run in enumerate(runs):
        grown = intro(seconds - i * stagger)
        h = int(plot.h * run.distance / top * grown)
        x = int(plot.x + i * slot + (slot - width) / 2)
        colour = mode_colours.get(run.mode, SOFT)
        if h > 0:
            gfx.blit(surface, _bar(width, h, colour), (x, plot.bottom - h))
        if run.best:
            best_bar = (x, h, run)
    average = sum(r.distance for r in runs) / len(runs)
    grow = intro(seconds)
    # The average and the best are read off the grown bars, so they arrive once the bars have
    labels = max(0.0, min(1.0, (seconds - INTRO_S * 0.75) / (INTRO_S * 0.4)))
    if labels > 0:
        y = int(plot.bottom - plot.h * average / top * grow)
        for dx in range(plot.x, plot.right, 14):
            gfx.line(surface, (210, 214, 240), (dx, y), (min(dx + 7, plot.right), y), 1)
        tag = _label(15).render(f"AVG {round(average):,} m", True, (210, 214, 240))
        pill = pygame.Rect(0, 0, tag.get_width() + 14, tag.get_height() + 4)
        pill.midright = (plot.right, y)
        layer = gfx.surface(pill.size, pygame.SRCALPHA)
        gfx.blit(layer, alpha_rect(pill.w, pill.h, (12, 12, 30, 235), 6))
        gfx.rect(layer, (110, 116, 160), layer.get_rect(), 1, border_radius=6)
        gfx.blit(layer, tag, (7, 2))
        layer.set_alpha(int(255 * labels))
        gfx.blit(surface, layer, pill.topleft)
    if best_bar and best_bar[1] > 0 and labels > 0:
        x, h, run = best_bar
        gfx.rect(surface, WHITE, (x - 2, plot.bottom - h - 2, width + 4, h + 2), 2, border_radius=3)
        tag = text_surface(f"BEST {run.distance:,} m", 20, WHITE, int(255 * labels) // 16 * 16)
        tx = max(rect.x + 12, min(rect.right - tag.get_width() - 12, x + width // 2 - tag.get_width() // 2))
        gfx.blit(surface, tag, (tx, max(rect.y + 34, plot.bottom - h - tag.get_height() - 6)))


@functools.lru_cache(maxsize=256)
def _bar(width, height, colour):
    """One bar: lit at the top and fading toward the floor, with a bright cap."""
    surf = gfx.surface((width, height), pygame.SRCALPHA)
    for y in range(0, height, 2):
        alpha = int(215 - 120 * y / max(1, height))
        gfx.rect(surf, (*colour, alpha), (0, y, width, 2))
    gfx.rect(surf, (*[min(255, c + 70) for c in colour], 255), (0, 0, width, min(height, 3)))
    return surf


@functools.lru_cache(maxsize=64)
def _ring(segments, progress, outer, inner, scale):
    """The ring, drawn three times over and shrunk, so its edges are smooth.

    *segments* is ((colour, share), ...); *progress* how much of the circle is drawn.
    """
    k = 3
    size = int(math.ceil((outer * 2 + 4) * scale))
    big = pygame.Surface((size * k, size * k), pygame.SRCALPHA)
    c = size * k / 2
    ro, ri = outer * scale * k, inner * scale * k

    def arc(a0, a1):
        steps = max(2, int(abs(a1 - a0) / 2) + 1)
        angles = [math.radians(-90 + a0 + (a1 - a0) * j / (steps - 1)) for j in range(steps)]
        out = [(c + ro * math.cos(a), c + ro * math.sin(a)) for a in angles]
        back = [(c + ri * math.cos(a), c + ri * math.sin(a)) for a in reversed(angles)]
        return out + back

    pygame.draw.polygon(big, (*GRID, 255), arc(0, 359.9))
    gap = 1.6 if len(segments) > 1 else 0.0
    start, end = 0.0, 360.0 * progress
    for colour, share in segments:
        a0, a1 = start + gap / 2, min(end, start + 360 * share - gap / 2)
        if a1 > a0:
            pygame.draw.polygon(big, (*colour, 255), arc(a0, a1))
        start += 360 * share
    return gfx.wrap(pygame.transform.smoothscale(big, (size, size)))


RING_X = 96                     # the ring's centre, from the panel's left
RING_OUTER, RING_INNER = 80, 54


def legend_x(rect):
    """Where the names on the ring's key start: a swatch's width clear of the ring."""
    return rect.x + RING_X + RING_OUTER + 28


def draw_endings(surface, rect, endings, grow):
    """What keeps ending runs: a ring, and its key."""
    _panel(surface, rect, "WHAT ENDS YOUR RUNS")
    outer, inner = RING_OUTER, RING_INNER
    cx, cy = rect.x + RING_X, rect.y + rect.h // 2 + 12
    segments = tuple((CAUSES[e.key][1], e.share) for e in endings)
    ring = _ring(segments, round(grow, 2), outer, inner, gfx.scale)
    gfx.blit(surface, ring, (cx - ring.get_width() // 2, cy - ring.get_height() // 2))
    total = sum(e.count for e in endings)
    count = text_surface(f"{round(total * grow)}", 40, WHITE)
    gfx.blit(surface, count, (cx - count.get_width() // 2, cy - count.get_height() // 2 - 8))
    word = _label(15).render("RUNS", True, DIM)
    gfx.blit(surface, word, (cx - word.get_width() // 2, cy + 16))

    if not endings:
        note = text_surface("No runs yet", 22, SOFT)
        gfx.blit(surface, note, (legend_x(rect), cy - note.get_height() // 2))
        return
    shown = endings[:6]
    y = cy - 15 * len(shown)
    for e in shown:
        name, colour = CAUSES[e.key]
        gfx.rect(surface, colour, (legend_x(rect) - 20, y + 8, 12, 12), border_radius=3)
        gfx.blit(surface, text_surface(name, 19, SOFT), (legend_x(rect), y + 3))
        share = text_surface(f"{round(e.share * 100)}%", 20, WHITE)
        gfx.blit(surface, share, (rect.right - 18 - share.get_width(), y + 2))
        y += 30


def draw_strip(surface, rect, fields):
    """The rest of the totals, along the bottom: (label, value) each."""
    _panel(surface, rect)
    w = rect.w / len(fields)
    for i, (label, value) in enumerate(fields):
        x = int(rect.x + i * w)
        if i:
            gfx.line(surface, GRID, (x, rect.y + 9), (x, rect.bottom - 9), 1)
        tag = _label(14).render(label, True, DIM)
        val = text_surface(value, 22, SOFT)
        gfx.blit(surface, tag, (x + 16, rect.y + 5))
        gfx.blit(surface, val, (x + 16, rect.bottom - val.get_height() - 3))
