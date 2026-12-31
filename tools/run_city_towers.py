"""What stands in each district's painted city (tools/make_run_city.py): one builder a district, and what it strings between them.

A builder paints one building onto a band and returns the sides of it to put in shade: [(x, width, top)].  Walls are the band's
own colour, lighter or darker; whatever gives off light goes on ``band.lit``.  Neon Row is paint.tower, the menu's own.
"""

import math

import numpy as np
import pygame

import make_menu_city as paint


def tone(body, k):
    return (*(max(0, min(255, int(c * k))) for c in body), 255)


def lamp(colour, k):
    """*colour* at *k* of its strength."""
    return paint.mix((0, 0, 0), colour, k)


def windows(band, rng, x, y, w, h, spec, body, p=0.32, lights=None, size=1.0):
    """A grid of windows in a wall, lit in runs along a floor; the dark ones show as darker panes."""
    lights = lights or paint.WINDOW_LIGHTS
    ww, wh, gx, gy = (v * size for v in spec['win'])
    cols, rows = int((w - gx * 0.8) // gx), int((h - gy * 0.6) // gy)
    if cols < 1:
        return
    x0, light = x + (w - cols * gx) / 2 + (gx - ww) / 2, lights[rng.randrange(len(lights))]
    for r in range(rows):
        c = 0
        while c < cols:
            on, run = rng.random() < p, rng.randint(1, 3)
            for i in range(c, min(cols, c + run)):
                at = x0 + i * gx, y + gy * 0.6 + r * gy
                if on:
                    band.rect(band.lit, lamp(light, spec['lit'] * rng.uniform(0.5, 1.0)), *at, ww, wh)
                else:
                    band.rect(band.body, tone(body, 0.72), *at, ww, wh)
            c += run


def clear(band, x, y, w, h):
    """A hole right through."""
    band.rect(band.body, (0, 0, 0, 0), x, y, w, h)
    band.rect(band.lit, (0, 0, 0), x, y, w, h)


def aerial(band, rng, x, foot, tall, body, sc, light=True):
    band.line(band.body, tone(body, 1), (x, foot), (x, foot - tall), 1.3 * sc)
    for k in (0.55, 0.75, 0.9):
        half = (1.05 - k) * 14 * sc
        band.line(band.body, tone(body, 1), (x - half, foot - tall * k), (x + half, foot - tall * k), 1.0 * sc)
    if light:
        band.beacons.append((round(x % band.tile, 1), round(foot - tall, 1), round(rng.uniform(0, 3), 2)))


def sagging(band, surf, colour, a, b, sag, width, dots=None):
    """A cable from *a* to *b*; *dots* (spacing, colour, size) hangs lamps on it."""
    n = 14
    at = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n + math.sin(math.pi * i / n) * sag) for i in range(n + 1)]
    for p, q in zip(at, at[1:]):
        band.line(surf, colour, p, q, width)
    if dots:
        every, light, size = dots
        for i in range(1, int(abs(b[0] - a[0]) // every)):
            k = i * every / abs(b[0] - a[0])
            band.rect(band.lit, light, a[0] + (b[0] - a[0]) * k - size / 2, a[1] + (b[1] - a[1]) * k + math.sin(math.pi * k) * sag, size, size)


# ---- THE STACKS: homes piled on homes ----------------------------------------------------------------
def stack(band, rng, x, w, top, body, spec, look):
    sc, floor, sides = spec['scale'], paint.STREET_Y + 10, []
    y, left, wide = floor, x, w
    while y > top:
        tall = min(rng.uniform(26, 46) * sc, max(12, y - top))
        if y < floor - 60 * sc:                             # each home sits a little off the one under it
            nw = wide * rng.uniform(0.86, 1.03)
            left += (wide - nw) * rng.uniform(0.0, 1.0) + rng.uniform(-4, 4) * sc
            wide = nw
        wall = tone(body, rng.uniform(0.84, 1.22))
        band.rect(band.body, wall, left, y - tall, wide, tall + 1)
        band.rect(band.body, tone(body, 0.55), left, y - 2 * sc, wide, 2 * sc)         # the shadow where one rests on the next
        band.rect(band.body, tone(wall[:3], 1.25), left, y - tall, wide, 1.4 * sc)
        windows(band, rng, left, y - tall, wide, tall - 2 * sc, spec, wall[:3], p=0.42)
        sides.append((left, wide, y - tall, y))
        if spec['neon'] and rng.random() < 0.22:            # an awning, lit from under
            aw = wide * rng.uniform(0.25, 0.5)
            ax = left + rng.uniform(0, wide - aw)
            band.rect(band.lit, lamp(look['neon'][rng.randrange(len(look['neon']))], 0.8), ax, y - tall * 0.45, aw, 1.8 * sc)
        if rng.random() < 0.3:                              # a balcony out over the drop
            side = rng.random() < 0.5
            bx = left - 7 * sc if side else left + wide - 3 * sc
            band.rect(band.body, tone(body, 0.7), bx, y - 5 * sc, 10 * sc, 3 * sc)
            band.rect(band.body, tone(body, 0.7), bx, y - 12 * sc, 10 * sc, 1.0 * sc)
            band.rect(band.body, tone(body, 0.7), bx if side else bx + 9 * sc, y - 12 * sc, 1.2 * sc, 9 * sc)
        y -= tall
    # What a roof up here is for: a tank, a hut, washing, and every home's own aerial
    if rng.random() < 0.55:
        tw = min(wide * 0.4, rng.uniform(14, 24) * sc)
        tx = left + rng.uniform(2, max(3, wide - tw - 2))
        for lx in (tx + 2 * sc, tx + tw - 3 * sc):
            band.rect(band.body, tone(body, 0.8), lx, y - 9 * sc, 1.6 * sc, 10 * sc)
        band.rect(band.body, tone(body, 1.1), tx, y - 26 * sc, tw, 18 * sc)
        band.poly(band.body, tone(body, 0.8), [(tx - 2 * sc, y - 26 * sc), (tx + tw + 2 * sc, y - 26 * sc), (tx + tw / 2, y - 34 * sc)])
    else:
        hw = wide * rng.uniform(0.25, 0.45)
        band.rect(band.body, tone(body, 0.92), left + (wide - hw) * rng.random(), y - 13 * sc, hw, 14 * sc)
    for i in range(rng.randint(1, 3)):
        aerial(band, rng, left + wide * rng.uniform(0.08, 0.92), y + 1, rng.uniform(18, 50) * sc, body, sc, light=i == 0 and rng.random() < 0.4)
    return sides


def stack_links(band, rng, towers, spec, look):
    """Washing and strings of lamps from roof to roof."""
    if spec['name'] == 'far':
        return
    sc = spec['scale']
    for (x, w, top), (x2, w2, top2) in zip(towers, towers[1:]):
        if rng.random() < 0.6 and abs(top - top2) < 120:
            y, y2 = top + rng.uniform(4, 40), top2 + rng.uniform(4, 40)
            a, b = (x + w * 0.7, y), (x2 + w2 * 0.3, y2)
            lamps = spec['name'] == 'midfar' or rng.random() < 0.5
            sagging(band, band.body, tone(spec['body'], 0.7), a, b, 10 * sc, 1.0 * sc,
                    (9 * sc, lamp((255, 190, 200), 0.75), 2.0 * sc) if lamps and spec['neon'] else None)
            if not lamps:
                for i in range(2, 12):                       # washing
                    k = i / 14
                    if rng.random() < 0.7:
                        px, py = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k + math.sin(math.pi * k) * 10 * sc
                        band.rect(band.body, tone(spec['body'], rng.uniform(1.1, 1.6)), px, py, rng.uniform(4, 7) * sc, rng.uniform(6, 11) * sc)


# ---- THE FOUNDRY: halls, stacks and tanks -------------------------------------------------------------
def round_side(band, x, w, top, bottom):
    """The shading of something round: lit a third of the way over, dark at both edges."""
    n = max(4, int(w / 2))
    for i in range(n):
        u = (i + 0.5) / n
        k = int(255 * (0.62 + 0.38 * math.exp(-((u - 0.3) / 0.26) ** 2)))
        for xx in band.each(x + w * i / n, w / n):
            r = pygame.Rect(paint.R(xx), band.y(top), max(1, paint.R(w / n + 0.6)), paint.R(bottom - top))
            band.body.fill((k, k, k), r, special_flags=pygame.BLEND_RGB_MULT)


def smoke(band, rng, x, y, sc, body):
    """A plume leaning downwind, painted before whatever makes it."""
    w, h = paint.R(230 * sc), paint.R(110 * sc)
    puff = pygame.Surface((w, h), pygame.SRCALPHA)
    for i in range(16):
        k = i / 15
        r = (5 + 20 * k + rng.uniform(-2, 3) * k) * sc
        px, py = (12 + 185 * k ** 1.25) * sc, 96 * sc - (66 * k ** 0.75 + rng.uniform(-5, 5) * k) * sc
        pygame.draw.circle(puff, (255, 255, 255, 255), (paint.R(px), paint.R(py)), max(1, paint.R(r)))
    a = pygame.surfarray.array_alpha(puff).astype(np.float32) / 255
    a = np.clip(paint.box_blur(paint.box_blur(a, paint.R(5 * sc), wrap_x=False), paint.R(5 * sc), wrap_x=False), 0, 1)
    a *= np.clip(np.linspace(1.0, -0.22, w), 0, 1)[:, None] ** 0.9 * 0.85
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.fill(tone(body, 1.32))
    px = pygame.surfarray.pixels_alpha(out)
    px[:] = (a * 235).astype(np.uint8)
    del px
    for xx in band.each(x - 12 * sc, 230 * sc):
        band.body.blit(out, (paint.R(xx), band.y(y - 96 * sc)))


def chimney(band, rng, x, foot, top, wide, body, sc):
    if rng.random() < 0.7 and top - 92 * sc > band.top:     # with room for it over the stack
        smoke(band, rng, x, top, sc, body)
    n = wide * 0.62
    band.poly(band.body, tone(body, 1.05), [(x - wide / 2, foot), (x + wide / 2, foot), (x + n / 2, top), (x - n / 2, top)])
    band.poly(band.body, tone(body, 0.74), [(x + wide * 0.16, foot), (x + wide / 2, foot), (x + n / 2, top), (x + n * 0.16, top)])
    for i in range(2):
        band.rect(band.body, tone(body, 0.5), x - n / 2 - 0.5, top + (6 + 11 * i) * sc, n + 1.5, 5 * sc)
    band.rect(band.lit, lamp((255, 110, 40), 0.85), x - n / 2, top - 0.5, n, 1.8 * sc)
    band.beacons.append((round(x % band.tile, 1), round(top + 2, 1), round(rng.uniform(0, 3), 2)))


def works(band, rng, x, w, top, body, spec, look):
    sc, floor, wall = spec['scale'], paint.STREET_Y + 10, tone(body, 1)
    kind = rng.random()
    if 0.56 <= kind and floor - top < 230 * sc:             # too low for a furnace or a gantry
        kind *= 0.55
    glow = (255, 140, 60)
    if kind < 0.34 and w > 46 * sc:                         # a hall under a sawtooth roof, its lights along the teeth
        hall = max(top, floor - rng.uniform(150, 250) * sc)
        band.rect(band.body, wall, x, hall, w, floor - hall)
        n = max(2, round(w / (26 * sc)))
        t, rise = w / n, rng.uniform(14, 20) * sc
        for i in range(n):
            band.poly(band.body, wall, [(x + t * i, hall + 1), (x + t * i, hall - rise), (x + t * (i + 1), hall + 1)])
            band.line(band.lit, lamp(glow, 0.8 * spec['lit'] + 0.2), (x + t * i + 1.5 * sc, hall - rise + 4 * sc), (x + t * i + 1.5 * sc, hall - 1), 2.2 * sc)
        for i in range(n):                                  # tall panes, the furnace behind some of them
            hot = rng.random() < 0.45
            for r in range(3):
                pane = x + t * i + t * 0.22, hall + (12 + r * 17) * sc, t * 0.56, 12 * sc
                if hot:
                    band.rect(band.lit, lamp(glow, (0.35 + 0.18 * r) * (0.5 + spec['lit'])), *pane)
                else:
                    band.rect(band.body, tone(body, 0.7), *pane)
                band.rect(band.body, tone(body, 0.9), pane[0] + pane[2] / 2, pane[1], 1.2 * sc, pane[3])
        if rng.random() < 0.75:
            for i in range(rng.randint(1, 2)):
                chimney(band, rng, x + w * (0.25 + 0.4 * i), hall - 2, min(hall - 40 * sc, top - rng.uniform(0, 40) * sc), 15 * sc, body, sc)
        return [(x, w, hall, floor)]
    if kind < 0.56:                                         # tanks, side by side
        n = max(1, int(w / (52 * sc)))
        tw = w / n
        for i in range(n):
            high = min(floor - 60 * sc, max(top, floor - rng.uniform(140, 260) * sc))
            tx, wide = x + tw * i, tw - 3 * sc
            for xx in band.each(tx, wide):
                pygame.draw.ellipse(band.body, wall, (paint.R(xx), band.y(high - 9 * sc), paint.R(wide), paint.R(20 * sc)))
            band.rect(band.body, wall, tx, high, wide, floor - high)
            for k in range(int((floor - high) // (30 * sc))):
                band.rect(band.body, tone(body, 0.8), tx, high + (8 + 30 * k) * sc, wide, 1.6 * sc)
            round_side(band, tx, wide, high - 9 * sc, floor)
            band.line(band.body, tone(body, 0.55), (tx + wide * 0.62, high), (tx + wide * 0.62, floor), 1.4 * sc)
            band.rect(band.lit, lamp(glow, 0.7), tx + wide * 0.46, high + 3 * sc, 3 * sc, 2 * sc)
        return []
    if kind < 0.8:                                          # a furnace: tapering, ringed with walks, alight at its foot
        cx, wide = x + w / 2, min(w * 0.72, 74 * sc)
        high = top
        chimney(band, rng, cx + wide * 0.1, high + 6, high - 44 * sc, 12 * sc, body, sc)
        band.poly(band.body, wall, [(cx - wide / 2, floor), (cx + wide / 2, floor), (cx + wide * 0.44, floor - 90 * sc),
                                    (cx + wide * 0.2, high), (cx - wide * 0.2, high), (cx - wide * 0.44, floor - 90 * sc)])
        band.poly(band.body, tone(body, 0.68), [(cx + wide * 0.2, floor), (cx + wide / 2, floor), (cx + wide * 0.44, floor - 90 * sc), (cx + wide * 0.2, high), (cx + wide * 0.08, high)])
        walks = max(2, int((floor - high) // (42 * sc)))
        for k in range(walks):
            y = high + (8 + 42 * k) * sc
            half = wide * (0.26 + 0.24 * k / walks)
            band.rect(band.body, tone(body, 0.55), cx - half, y, 2 * half, 2.4 * sc)
            band.rect(band.body, tone(body, 0.55), cx - half, y - 6 * sc, 2 * half, 1.0 * sc)
            for lx in (cx - half * 0.7, cx + half * 0.3):
                if rng.random() < 0.7:
                    band.rect(band.lit, lamp(glow, 0.9), lx, y + 3 * sc, 2.4 * sc, 2.4 * sc)
        for i in range(6):
            band.rect(band.lit, lamp((255, 120, 40), 0.12 * (6 - i)), cx - wide * 0.3 + i, floor - (104 + 5 * i) * sc, wide * 0.6 - 2 * i, 4 * sc)
        return []
    # an office block with a gantry over it
    high = max(top, floor - 260 * sc)
    band.rect(band.body, wall, x, high, w, floor - high)
    windows(band, rng, x, high, w, floor - high, spec, body, p=0.3)
    arm, cx = rng.uniform(46, 80) * sc, x + w * 0.35
    tall = high - rng.uniform(40, 66) * sc
    for dx in (-4 * sc, 4 * sc):
        band.line(band.body, tone(body, 0.8), (cx + dx, high + 1), (cx + dx, tall), 1.6 * sc)
    for k in range(5):
        y = high - (high - tall) * k / 5
        band.line(band.body, tone(body, 0.8), (cx - 4 * sc, y), (cx + 4 * sc, y - (high - tall) / 5), 1.0 * sc)
    band.rect(band.body, tone(body, 0.8), cx - arm * 0.45, tall, arm * 1.5, 3 * sc)
    band.line(band.body, tone(body, 0.8), (cx, tall - 12 * sc), (cx + arm, tall), 1.0 * sc)
    band.line(band.body, tone(body, 0.8), (cx, tall - 12 * sc), (cx - arm * 0.45, tall), 1.0 * sc)
    band.line(band.body, tone(body, 0.8), (cx + arm * 0.8, tall), (cx + arm * 0.8, tall + 26 * sc), 1.0 * sc)
    band.beacons.append((round((cx + arm) % band.tile, 1), round(tall, 1), round(rng.uniform(0, 3), 2)))
    return [(x, w, high, floor)]


def works_links(band, rng, towers, spec, look):
    """Pipes from one building into the next, on trestles, with a bend in them."""
    sc, body, floor = spec['scale'], spec['body'], paint.STREET_Y + 10
    if spec['name'] in ('far', 'near'):                      # so near the street, a dark bar in the air is a ledge
        return
    for (x, w, top), (x2, w2, top2) in zip(towers, towers[1:]):
        if rng.random() < 0.5:
            y = floor - rng.uniform(70, 150) * sc
            for i, thick in enumerate((6, 4)):
                yy = y + i * 9 * sc
                band.rect(band.body, tone(body, 0.86), x + w * 0.6, yy, x2 + w2 * 0.4 - x - w * 0.6, thick * sc)
                band.rect(band.body, tone(body, 1.3), x + w * 0.6, yy, x2 + w2 * 0.4 - x - w * 0.6, 1.2 * sc)


# ---- SKYWAY: slim towers over the cloud, and the road that hangs between them -----------------------------
def needle(band, rng, x, w, top, body, spec, look):
    sc, floor, wall = spec['scale'], paint.STREET_Y + 10, tone(body, 1)
    lights = look['windows']
    if rng.random() < 0.5 and floor - top > 220 * sc:       # a taper to a rounded crown, ribbed from foot to top
        wide = min(w, 60 * sc)
        cx, tip = x + w / 2, wide * rng.uniform(0.36, 0.56)
        half = lambda y: (tip + (wide - tip) * ((y - top) / (floor - top)) ** 1.6) / 2
        ys = [top + (floor - top) * i / 24 for i in range(25)]
        band.poly(band.body, wall, [(cx - half(y), y) for y in ys] + [(cx + half(y), y) for y in reversed(ys)])
        for xx in band.each(cx - tip / 2, tip):
            pygame.draw.ellipse(band.body, wall, (paint.R(xx), band.y(top - tip * 0.6), paint.R(tip), paint.R(tip * 1.25)))
        band.poly(band.body, tone(body, 0.76), [(cx + half(y) * 0.35, y) for y in ys] + [(cx + half(y), y) for y in reversed(ys)])
        for u in (-0.55, -0.1):                             # strips of light up the glass
            colour, seen = lights[rng.randrange(len(lights))], rng.uniform(0.45, 0.9)
            for a, b in zip(ys, ys[1:]):
                if rng.random() < seen and b < floor - 30:
                    band.line(band.lit, lamp(colour, spec['lit'] * rng.uniform(0.6, 1)), (cx + half(a) * u, a + 1), (cx + half(b) * u, b - 1.5 * sc), 1.9 * sc)
                else:
                    band.line(band.body, tone(body, 0.8), (cx + half(a) * u, a + 1), (cx + half(b) * u, b - 1.5 * sc), 1.9 * sc)
        aerial(band, rng, cx, top - tip * 0.5, rng.uniform(20, 46) * sc, body, sc * 0.8)
        if rng.random() < 0.55:                             # a deck round it to look out from
            y, reach = top + rng.uniform(18, 44) * sc, wide * rng.uniform(0.62, 0.85)
            for xx in band.each(cx - reach, 2 * reach):
                pygame.draw.ellipse(band.body, tone(body, 0.86), (paint.R(xx), band.y(y), paint.R(2 * reach), max(2, paint.R(10 * sc))))
            band.rect(band.lit, lamp(look['neon'][rng.randrange(len(look['neon']))], 0.85), cx - reach * 0.86, y + 4 * sc, reach * 1.72, 1.6 * sc)
        return []
    # a slab of glass with a cut corner and a slot through it
    wide = min(w, 78 * sc)
    left, cut = x + (w - wide) / 2, min(wide * rng.uniform(0.3, 0.7), (floor - top) * 0.22)
    side = rng.random() < 0.5
    crown = [(left, floor), (left, top + (cut if side else 0)), (left + (cut if side else wide - cut), top), (left + wide, top + (0 if side else cut)), (left + wide, floor)]
    band.poly(band.body, wall, crown)
    band.line(band.lit, lamp(look['neon'][rng.randrange(len(look['neon']))], 0.8 if spec['neon'] else 0.4), crown[1], crown[2] if side else crown[2], 1.4 * sc)
    windows(band, rng, left, top + cut, wide, floor - top - cut, spec, body, p=0.36, lights=lights)
    if rng.random() < 0.4 and wide > 40 * sc:
        clear(band, left + wide * 0.3, top + cut + 12 * sc, wide * 0.4, 22 * sc)
    return [(left, wide, top + (0 if side else cut), floor)]


def skyway_links(band, rng, towers, spec, look):
    """Bridges between towers; and in the second band the road itself, hung from its masts the whole way across."""
    sc, body = spec['scale'], spec['body']
    if spec['name'] == 'mid':
        for (x, w, top), (x2, w2, top2) in zip(towers, towers[1:]):
            if rng.random() < 0.45:
                y = max(top, top2) + rng.uniform(50, 100) * sc
                a, b = x + w * 0.5, x2 + w2 * 0.5
                band.rect(band.body, tone(body, 0.9), a, y, b - a, 6 * sc)
                band.rect(band.lit, lamp(look['windows'][1], 0.7), a, y + 2 * sc, b - a, 1.6 * sc)
                sagging(band, band.body, tone(body, 0.9), (a, y + 6 * sc), (b, y + 6 * sc), -0.0, 1.0)
    if spec['name'] != 'midfar':
        return
    deck, n = 478, 5
    span = band.tile / n
    for i in range(n):
        cx, mast = span * (i + 0.5), deck - 205
        for dx in (-7, 7):
            band.line(band.body, tone(body, 0.86), (cx + dx * 1.7, paint.STREET_Y + 10), (cx + dx * 0.4, mast), 6)
        for y in (deck - 40, deck - 100):
            band.rect(band.body, tone(body, 0.7), cx - 9, y, 18, 5)
        for k in range(1, 9):
            for way in (-1, 1):
                band.line(band.body, tone(body, 1.1), (cx, mast + 4 + k * 7), (cx + way * span * 0.5 * k / 8, deck), 1.2)
        band.beacons.append((round(cx, 1), mast - 2, round(rng.uniform(0, 3), 2)))
    for i in range(4 * n):                                  # what it stands on between them
        band.rect(band.body, tone(body, 0.8), span * (i + 0.5) / 4 - 2.5, deck, 5, paint.STREET_Y + 10 - deck)
    band.rect(band.body, tone(body, 0.62), 0, deck, band.tile, 10)
    band.rect(band.body, tone(body, 1.4), 0, deck, band.tile, 2)
    for i in range(int(band.tile // 23)):
        band.rect(band.lit, lamp((255, 240, 210), 0.75), i * 23 + 4, deck - 5, 1.8, 1.8)


# ---- BLACKOUT: what is left standing -------------------------------------------------------------------
def ruin(band, rng, x, w, top, body, spec, look):
    sc, floor, wall = spec['scale'], paint.STREET_Y + 10, tone(body, rng.uniform(0.9, 1.1))
    lean = rng.uniform(-10, 10) * sc if rng.random() < 0.35 else 0
    n = rng.randint(4, 7)
    broken = rng.random() < 0.72
    edge = [top + (rng.uniform(0, 62) * sc if broken else 0) for _ in range(n)]
    pts = [(x, floor)]
    for i, y in enumerate(edge):                            # torn off in steps, no two alike
        pts += [(x + lean + w * i / n, y), (x + lean + w * (i + rng.uniform(0.75, 1.0)) / n, y + rng.uniform(-3, 5) * sc)]
    pts += [(x + w, floor)]
    band.poly(band.body, wall, pts)
    low = max(edge)
    windows(band, rng, x + max(0, lean), low + 6 * sc, w - abs(lean), floor - low - 6 * sc, spec, body, p=0.035, lights=look['windows'])
    if broken:
        for i, y in enumerate(edge):                        # floors and their steel, out in the air
            fx = x + lean + w * i / n
            for k in range(int((low - y) // (9 * sc))):
                band.rect(band.body, tone(body, 0.6), fx + 1.5 * sc, y + (5 + 9 * k) * sc, w / n - 4 * sc, 4 * sc)
            if rng.random() < 0.6:
                bx = fx + w / n * rng.random()
                band.line(band.body, wall, (bx, y + 1), (bx + rng.uniform(-6, 6) * sc, y - rng.uniform(6, 18) * sc), 1.1 * sc)
        if w > 44 * sc and rng.random() < 0.6:              # and a hole you can see the sky through
            hw, hh = w * rng.uniform(0.2, 0.38), rng.uniform(16, 38) * sc
            hx, hy = x + w * rng.uniform(0.15, 0.5), low + rng.uniform(14, 60) * sc
            for i in range(3):
                clear(band, hx + rng.uniform(-3, 3) * sc, hy + hh * i / 3, hw * rng.uniform(0.7, 1.1), hh / 3 + 1)
            band.line(band.body, wall, (hx + hw * 0.4, hy - 1), (hx + hw * 0.5, hy + hh + 1), 1.4 * sc)
    elif rng.random() < 0.6:
        aerial(band, rng, x + lean + w * 0.5, top + 1, rng.uniform(26, 60) * sc, body, sc)
    if spec['neon'] and rng.random() < 0.34:                # the emergency lights, on their own supply
        ex = x + w * rng.choice((0.12, 0.82))
        for k in range(int((floor - low - 60 * sc) // (15 * sc))):
            if rng.random() < 0.8:
                band.rect(band.lit, lamp((90, 255, 130), 0.75), ex, low + (24 + 15 * k) * sc, 2.4 * sc, 5 * sc)
    if spec.get('board_from') and w > spec['board_from'] and rng.random() < 0.55:      # a sign that went out with the rest
        bw, bh, by = min(w - 14, 84), 38, low + 18
        bx = x + rng.uniform(5, w - bw - 5)
        band.rect(band.body, tone(body, 0.5), bx, by, bw, bh)
        band.rect(band.lit, (0, 0, 0), bx, by, bw, bh)
        band.rect(band.body, tone(body, 1.4), bx, by, bw, 1.4)
        band.rect(band.body, tone(body, 1.4), bx, by, 1.4, bh)
        for i in range(4):
            for a, b in paint.glyph_strokes(rng, bx + 9 + 17 * i, by + 11, 10, 16):
                band.line(band.lit if i == 2 else band.body, lamp((90, 255, 130), 0.6) if i == 2 else tone(body, 0.9), a, b, 1.5)
    return [(x + max(0, lean), w - abs(lean), low, floor)]


def ruin_links(band, rng, towers, spec, look):
    """Lines that came down on one side."""
    if spec['name'] == 'far':
        return
    for (x, w, top), (x2, w2, top2) in zip(towers, towers[1:]):
        if rng.random() < 0.5:
            sagging(band, band.body, tone(spec['body'], 0.8), (x + w * 0.8, top + rng.uniform(30, 80)), (x2 + w2 * 0.2, top2 + rng.uniform(40, 130)),
                    rng.uniform(14, 40) * spec['scale'], 1.1 * spec['scale'])


BUILDERS = {'stack': (stack, stack_links), 'works': (works, works_links), 'needle': (needle, skyway_links), 'ruin': (ruin, ruin_links)}
