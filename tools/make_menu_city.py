"""Bake the main menu's city: its sky, its clouds and mist, and four bands of towers.

    python tools/make_menu_city.py              # writes assets/menu/*.png and city.json
    python tools/make_menu_city.py --preview OUT.png [--cam 0]

The run's own city is built at startup out of rectangles, and the menu used to show
that: three bands of boxes in one purple, the same value near and far, under an empty
sky.  The menu has the time and the room for more, so its city is painted once here,
at twice the game's 1280x720, and shipped:

- a sky that glows toward the horizon, with a big moon low over the right, where the
  list is not;
- four bands of towers that lighten into the haze with distance -- that is what makes
  them read as far away -- each lit by windows in rooms and floors rather than
  confetti, with neon trim and signs, and the light of it all bloomed out into the air;
- an elevated line across the middle band for a train to run on;
- tileable cloud and mist strips that drift.

Everything comes from fixed seeds: run it twice and the files are the same.  Each band
wraps: what leaves its right edge is what its left edge starts with, so it scrolls
forever without a seam.  What moves on top of it -- beacons, signs that flicker, the
train, the Phantom's eyes on a billboard -- is drawn by the game (phantom_chase/menu_city.py)
at the places this writes into city.json.
"""

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from phantom_chase.menu_city import (BAKE, BANDS, CLOUD_BAND, MIST_BAND, MOON, STREET_Y,  # noqa: E402
                                     SKY_STOPS, RAIL_Y)

OUT = ROOT / 'assets' / 'menu'
S = 2                   # the scale the piece being painted is painted at (BAKE)
W, H = 1280, 720


def R(v):
    return int(round(v * S))


def at_scale(name):
    """Paint *name* at its own scale from here on: the hazier the piece, the fewer pixels it needs."""
    global S
    S = BAKE[name]


# ---- small numpy tools ---------------------------------------------------------------------

def box_blur(a, r, wrap_x=True):
    """A box blur of radius *r* px along both axes; wraps left-right, clamps top-bottom."""
    if r < 1:
        return a
    out = a.astype(np.float32)
    for axis in (0, 1):
        n = out.shape[axis]
        if axis == 0 and wrap_x:
            pad = np.concatenate([out[-r - 1:], out, out[:r]], axis=0)
        else:
            first = np.take(out, [0], axis=axis)
            last = np.take(out, [n - 1], axis=axis)
            pad = np.concatenate([np.repeat(first, r + 1, axis=axis), out, np.repeat(last, r, axis=axis)], axis=axis)
        c = np.cumsum(pad, axis=axis)
        hi = np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis=axis)
        lo = np.take(c, range(0, n), axis=axis)
        out = (hi - lo) / (2 * r + 1)
    return out


def glow(a, r):
    """Roughly gaussian: three box blurs."""
    k = max(1, int(r / 1.7))
    for _ in range(3):
        a = box_blur(a, k)
    return a


def periodic_noise(w, h, cells_x, cells_y, rng, octaves=4):
    """Smooth value noise, 0..1, that wraps left-right: the strip tiles."""
    out = np.zeros((w, h), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cx, cy = cells_x * 2 ** o, cells_y * 2 ** o
        grid = rng.random((cx, cy + 1)).astype(np.float32)
        xs = np.arange(w) * cx / w
        ys = np.arange(h) * cy / h
        x0 = np.floor(xs).astype(int)
        y0 = np.floor(ys).astype(int)
        fx = xs - x0
        fy = ys - y0
        fx = fx * fx * (3 - 2 * fx)
        fy = fy * fy * (3 - 2 * fy)
        x1 = (x0 + 1) % cx
        y1 = np.minimum(y0 + 1, cy)
        a = grid[x0][:, y0]
        b = grid[x1][:, y0]
        c = grid[x0][:, y1]
        d = grid[x1][:, y1]
        top = a + (b - a) * fx[:, None]
        bot = c + (d - c) * fx[:, None]
        out += amp * (top + (bot - top) * fy[None, :])
        total += amp
        amp *= 0.5
    return out / total


def mix(a, b, k):
    return tuple(int(round(x + (y - x) * k)) for x, y in zip(a, b))


# ---- the sky ---------------------------------------------------------------------------------

def bake_sky():
    """The gradient, a band of city glow on the horizon, the moon and a few stars."""
    w, h = R(W), R(H)
    ys = np.arange(h) / S
    rgb = np.zeros((w, h, 3), np.float32)
    stops = SKY_STOPS
    col = np.zeros((h, 3), np.float32)
    for i in range(len(stops) - 1):
        (y0, c0), (y1, c1) = stops[i], stops[i + 1]
        m = (ys >= y0) & (ys <= y1)
        k = ((ys[m] - y0) / (y1 - y0))[:, None]
        k = k * k * (3 - 2 * k)
        col[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    col[ys > stops[-1][0]] = stops[-1][1]
    rgb[:] = col[None, :, :]

    # The moon: a pale disc with soft maria, a rim lit pink by the city under it, a halo
    mx, my, mr = (R(v) for v in MOON)
    xx, yy = np.meshgrid(np.arange(w), np.arange(h), indexing='ij')
    d = np.sqrt((xx - mx) ** 2 + (yy - my) ** 2)
    halo = np.exp(-np.maximum(0, d - mr) / R(70)) * 0.55 + np.exp(-np.maximum(0, d - mr) / R(220)) * 0.35
    halo_col = np.array((255, 120, 190), np.float32)
    rgb += halo[..., None] * halo_col * 0.55
    rng = np.random.default_rng(31)
    tex = periodic_noise(R(2 * MOON[2]) + 2, R(2 * MOON[2]) + 2, 3, 3, rng, octaves=3)
    disc = np.clip((mr - d) / 1.5, 0, 1)
    inside = disc > 0
    lx = np.clip(xx - (mx - mr) - 1, 0, tex.shape[0] - 1)
    ly = np.clip(yy - (my - mr) - 1, 0, tex.shape[1] - 1)
    t = tex[lx[inside], ly[inside]]
    face = np.array((255, 236, 246), np.float32)
    shade = (0.86 + 0.16 * np.clip((t - 0.5) * 1.6 + 0.5, 0, 1))[:, None]
    # lit from below-left by the city: the lower rim warmer
    rim = np.clip((yy[inside] - my) / mr, 0, 1)[:, None]
    moon = face * shade * (1 - 0.18 * (1 - rim)) + np.array((40, -30, -10)) * rim * 0.6
    rgb[inside] = rgb[inside] * (1 - disc[inside][:, None]) + np.clip(moon, 0, 255) * disc[inside][:, None]

    # Stars, only high and only a few: it is a city sky
    srng = random.Random(5)
    for _ in range(70):
        sx, sy = srng.uniform(0, W), srng.uniform(0, 230) ** 1.0
        if math.hypot(sx - MOON[0], sy - MOON[1]) < MOON[2] * 2.2:
            continue
        b = srng.uniform(0.25, 0.85) * (1 - sy / 260)
        px, py = R(sx), R(sy)
        rgb[px:px + S, py:py + S] += np.array((190, 200, 255)) * b

    surf = pygame.Surface((w, h))
    pygame.surfarray.blit_array(surf, np.clip(rgb, 0, 255).astype(np.uint8))
    return surf


# ---- clouds and mist -------------------------------------------------------------------------

def bake_strip(spec, seed, under, over, density_k, cells):
    """A band of cloud or mist that tiles left-right: lit *under* along its belly, *over* on top."""
    tile_w, top, bottom = spec
    w, h = R(tile_w), R(bottom - top)
    rng = np.random.default_rng(seed)
    n = periodic_noise(w, h, cells[0], cells[1], rng, octaves=5)
    ys = np.linspace(0, 1, h)
    # thickest across the middle of the band, thinning to nothing at its top and bottom
    profile = np.sin(np.pi * ys) ** 1.5
    dens = np.clip((n - 0.42) * density_k, 0, 1) * profile[None, :]
    dens = glow(dens, R(2))
    shade = (ys ** 1.3)[None, :, None]
    col = np.array(over, np.float32) * (1 - shade) + np.array(under, np.float32) * shade
    rgba = np.zeros((w, h, 4), np.uint8)
    rgba[..., :3] = np.clip(col + 0 * dens[..., None], 0, 255)
    rgba[..., 3] = np.clip(dens * 255, 0, 255)
    return to_surface(rgba)


def to_surface(rgba):
    w, h = rgba.shape[:2]
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.surfarray.blit_array(surf, rgba[..., :3])
    alpha = pygame.surfarray.pixels_alpha(surf)
    alpha[:] = rgba[..., 3]
    del alpha
    return surf


# ---- the towers ----------------------------------------------------------------------------

WINDOW_LIGHTS = ((255, 196, 130), (150, 225, 255), (255, 140, 210), (230, 230, 255), (255, 214, 160))
NEON = ((0, 255, 255), (255, 50, 200), (255, 180, 60), (120, 255, 200), (180, 90, 255), (255, 60, 90))


class Band:
    """One band of towers, drawn twice the size and wrapped at its tile width."""

    def __init__(self, spec):
        self.spec = spec
        self.tile = spec['tile']
        self.top = spec['top']
        self.w, self.h = R(self.tile), R(STREET_Y + 10 - self.top)
        self.body = pygame.Surface((self.w, self.h), pygame.SRCALPHA)      # what stands there
        self.lit = pygame.Surface((self.w, self.h))                         # what gives off light
        self.body.fill((0, 0, 0, 0))
        self.lit.fill((0, 0, 0))
        self.beacons = []
        self.signs = []

    def y(self, v):
        """A game y on this band's canvas."""
        return R(v - self.top)

    def each(self, x, w):
        """Where to draw something at *x*, *w* wide: there, and wrapped round if it crosses an edge."""
        out = [x]
        if x + w > self.tile:
            out.append(x - self.tile)
        if x < 0:
            out.append(x + self.tile)
        return out

    def rect(self, surf, colour, x, y, w, h):
        for xx in self.each(x, w):
            pygame.draw.rect(surf, colour, (R(xx), self.y(y), max(1, R(w)), max(1, R(h))))

    def line(self, surf, colour, a, b, width):
        for xx in self.each(min(a[0], b[0]), abs(b[0] - a[0]) + 1):
            dx = xx - min(a[0], b[0])
            pygame.draw.line(surf, colour, (R(a[0] + dx), self.y(a[1])), (R(b[0] + dx), self.y(b[1])), max(1, R(width)))

    def poly(self, surf, colour, pts):
        x0 = min(p[0] for p in pts)
        w = max(p[0] for p in pts) - x0
        for xx in self.each(x0, w):
            dx = xx - x0
            pygame.draw.polygon(surf, colour, [(R(px + dx), self.y(py)) for px, py in pts])


def tower(band, rng, x, w, top, body, spec):
    """One building: a body, perhaps set back toward its top, crowned, windowed and trimmed."""
    floor_y = STREET_Y + 10
    band.rect(band.body, (*body, 255), x, top, w, floor_y - top)
    tiers = [(x, w, top)]
    # Setbacks: narrower blocks stacked on the roof
    if w > spec['win'][0] * 6 and rng.random() < spec.get('setback', 0.45):
        for _ in range(rng.randint(1, 2)):
            px, pw, pt = tiers[-1]
            nw = pw * rng.uniform(0.5, 0.8)
            nx = px + (pw - nw) * rng.uniform(0.2, 0.8)
            nt = pt - rng.uniform(14, 46) * spec['scale']
            band.rect(band.body, (*body, 255), nx, nt, nw, pt - nt + 1)
            tiers.append((nx, nw, nt))
    cx, cw, ct = tiers[-1]
    crown = rng.random()
    neon = NEON[rng.randrange(len(NEON))]
    sc = spec['scale']
    spire_p = spec.get('spires', 0.14)
    cuts = [0.26, 0.26 + spire_p, 0.40 + spire_p, 0.52 + spire_p]
    if crown < cuts[0]:                                  # an antenna mast with a beacon
        ax = cx + cw * rng.uniform(0.3, 0.7)
        at = ct - rng.uniform(22, 70) * sc
        band.line(band.body, (*body, 255), (ax, ct), (ax, at), max(1.0, 1.4 * sc))
        if rng.random() < 0.6:
            band.line(band.body, (*body, 255), (ax - 3 * sc, ct - 6 * sc), (ax - 3 * sc, at + 14 * sc), 1.0 * sc)
        band.beacons.append((round(ax % band.tile, 1), round(at, 1), round(rng.uniform(0, 3), 2)))
    elif crown < cuts[1]:                                # a spire
        band.poly(band.body, (*body, 255), [(cx + cw * 0.2, ct + 1), (cx + cw * 0.8, ct + 1),
                                            (cx + cw * 0.5, ct - rng.uniform(30, 80) * sc)])
    elif crown < cuts[2]:                                # a slanted crown, its edge lit
        rise = rng.uniform(10, 30) * sc
        left = rng.random() < 0.5
        pts = [(cx, ct + 1), (cx + cw, ct + 1), (cx + cw, ct - (0 if left else rise)), (cx, ct - (rise if left else 0))]
        band.poly(band.body, (*body, 255), pts)
        if spec['neon'] > 0:
            band.line(band.lit, mix(neon, (0, 0, 0), 0.25), pts[3], pts[2], 1.2 * sc)
    elif crown < cuts[3] and spec.get('tanks'):          # a water tank on legs
        tx = cx + cw * rng.uniform(0.15, 0.55)
        tw = rng.uniform(10, 18) * sc
        band.rect(band.body, (*body, 255), tx, ct - 20 * sc, tw, 14 * sc)
        band.poly(band.body, (*body, 255), [(tx - 1, ct - 20 * sc), (tx + tw + 1, ct - 20 * sc), (tx + tw / 2, ct - 27 * sc)])
        band.line(band.body, (*body, 255), (tx + 2, ct - 6 * sc), (tx + 2, ct), 1.2 * sc)
        band.line(band.body, (*body, 255), (tx + tw - 2, ct - 6 * sc), (tx + tw - 2, ct), 1.2 * sc)

    # On the near roofs: plant boxes, a railing, and now and then a sign up on legs
    if spec.get('roofs'):
        for _ in range(rng.randint(0, 3)):
            bw, bh = rng.uniform(6, 16), rng.uniform(4, 9)
            band.rect(band.body, (*body, 255), cx + rng.uniform(2, max(3, cw - bw - 2)), ct - bh, bw, bh + 1)
        if rng.random() < 0.5:
            band.rect(band.body, (*body, 255), cx, ct - 7, cw, 1.2)
            post = cx
            while post < cx + cw:
                band.rect(band.body, (*body, 255), post, ct - 7, 1.2, 7)
                post += 9
        if rng.random() < spec['roofs'] and cw > 70:
            roof_sign(band, rng, cx + cw * rng.uniform(0.05, 0.3), ct, cw * rng.uniform(0.5, 0.75), neon)

    # Windows, lit by the room and the floor rather than one at a time
    ww, wh, gx, gy = spec['win']
    light = WINDOW_LIGHTS[rng.randrange(len(WINDOW_LIGHTS))]
    style = rng.random()
    strength = spec['lit'] * rng.uniform(0.55, 1.0)
    for (tx, tw, tt) in tiers:
        cols = int((tw - 2 * gx * 0.6) // gx)
        if cols < 1:
            continue
        x0 = tx + (tw - cols * gx) / 2 + (gx - ww) / 2
        rows = int((floor_y - tt - gy) // gy)
        lit_floor = rng.random() < 0.5
        for r in range(rows):
            wy = tt + gy * 0.8 + r * gy
            if wy > floor_y - spec.get('ground', 0) - wh:
                break
            if style < 0.35:                                 # floors lit end to end, others dark
                if r % rng.choice((1, 2, 3)) == 0:
                    lit_floor = rng.random() < 0.45
                p_row = 0.9 if lit_floor else 0.06
            elif style < 0.55:                               # a lit core up the middle
                p_row = None
            else:                                            # rooms: runs along a floor
                p_row = 0.32
            c = 0
            while c < cols:
                if p_row is None:
                    on = abs(c - cols / 2) < max(1, cols * 0.18) or rng.random() < 0.08
                    run = 1
                else:
                    on = rng.random() < p_row
                    run = rng.randint(1, 4)
                for k in range(run):
                    if c + k >= cols:
                        break
                    wx = x0 + (c + k) * gx
                    if on:
                        b = strength * rng.uniform(0.6, 1.0)
                        lc = mix((0, 0, 0), light if rng.random() > 0.12 else WINDOW_LIGHTS[rng.randrange(5)], b)
                        band.rect(band.lit, lc, wx, wy, ww, wh)
                    else:
                        band.rect(band.body, (*mix(body, (0, 0, 0), 0.3), 255), wx, wy, ww, wh)
                c += run

    # At street level, the near band's shops: lit glass under a neon awning
    if spec.get('ground'):
        g = spec['ground']
        glass = mix(mix(WINDOW_LIGHTS[rng.randrange(len(WINDOW_LIGHTS))], neon, 0.35), (0, 0, 0), rng.uniform(0.5, 0.7))
        sx = x + 6
        while sx < x + w - 20:
            sw = min(rng.uniform(26, 60), x + w - 8 - sx)
            if rng.random() < 0.75:
                band.rect(band.lit, glass, sx, floor_y - g + 6, sw, g - 14)
                band.rect(band.body, (*mix(body, (0, 0, 0), 0.5), 255), sx + sw * 0.35, floor_y - g + 10, 1.2, g - 18)
            sx += sw + rng.uniform(6, 16)
        band.rect(band.lit, mix(neon, (0, 0, 0), 0.2), x + 2, floor_y - g + 2, w - 4, 1.6)

    # Neon: a trim along the roof, a stripe up a corner, or a sign hung off the side
    if spec['neon'] > 0 and rng.random() < spec['neon']:
        kind = rng.random()
        n_col = mix(neon, (0, 0, 0), 0.15)
        if kind < 0.35:
            band.rect(band.lit, n_col, x, top, w, max(1.0, 1.5 * sc))
        elif kind < 0.6:
            sx = x + (1.5 * sc if rng.random() < 0.5 else w - 3 * sc)
            band.rect(band.lit, n_col, sx, top + 4 * sc, 1.5 * sc, (floor_y - top) * rng.uniform(0.3, 0.8))
        else:
            vertical_sign(band, rng, x + (w if rng.random() < 0.5 else 0), top, floor_y, neon, sc)


def glyph_strokes(rng, x, y, w, h):
    """A made-up character: a few strokes in a box, read from a distance as lettering."""
    strokes = []
    for _ in range(rng.randint(2, 4)):
        if rng.random() < 0.5:
            yy = y + h * rng.choice((0.0, 0.33, 0.5, 0.66, 1.0))
            a = rng.uniform(0, 0.4)
            strokes.append(((x + w * a, yy), (x + w * rng.uniform(a + 0.4, 1.0), yy)))
        else:
            xx = x + w * rng.choice((0.0, 0.5, 1.0))
            a = rng.uniform(0, 0.4)
            strokes.append(((xx, y + h * a), (xx, y + h * rng.uniform(a + 0.4, 1.0))))
    return strokes


def vertical_sign(band, rng, x, top, floor_y, neon, sc):
    """A tall sign on a bracket off a building's corner: a dark board, a neon border, lettering."""
    sw = rng.uniform(9, 14) * sc
    sh = rng.uniform(50, 120) * sc
    sy = top + rng.uniform(15, 70) * sc
    if sy + sh > floor_y - 20:
        sh = max(30 * sc, floor_y - 20 - sy)
    sx = x - sw / 2
    band.rect(band.body, (12, 8, 22, 255), sx, sy, sw, sh)
    edge = mix(neon, (0, 0, 0), 0.1)
    for a, b in (((sx, sy), (sx + sw, sy)), ((sx + sw, sy), (sx + sw, sy + sh)),
                 ((sx + sw, sy + sh), (sx, sy + sh)), ((sx, sy + sh), (sx, sy))):
        band.line(band.lit, edge, a, b, 0.9 * sc)
    cell = sw - 5 * sc
    yy = sy + 3 * sc
    letter = mix(neon, (255, 255, 255), 0.35)
    while yy + cell < sy + sh - 3 * sc:
        for a, b in glyph_strokes(rng, sx + 2.5 * sc, yy, cell, cell):
            band.line(band.lit, letter, a, b, 0.8 * sc)
        yy += cell + 3 * sc


def roof_sign(band, rng, x, roof, w, neon):
    """A sign up on a roof on two legs: a long dark board, a neon frame, a line of lettering."""
    h = rng.uniform(15, 22)
    legs = rng.uniform(6, 14)
    y = roof - legs - h
    frame = (12, 9, 24, 255)
    for lx in (x + w * 0.15, x + w * 0.85):
        band.rect(band.body, frame, lx - 1, y + h, 2.4, legs + 1)
    band.line(band.body, frame, (x + w * 0.15, y + h + legs * 0.5), (x + w * 0.85, y + h + legs * 0.5), 1.2)
    band.rect(band.body, frame, x, y, w, h)
    edge = mix(neon, (0, 0, 0), 0.1)
    band.rect(band.lit, edge, x, y, w, 1.2)
    band.rect(band.lit, edge, x, y + h - 1.2, w, 1.2)
    band.rect(band.lit, edge, x, y, 1.2, h)
    band.rect(band.lit, edge, x + w - 1.2, y, 1.2, h)
    letter = mix(neon, (255, 255, 255), 0.45)
    cell = h - 8
    lx = x + 5
    while lx + cell < x + w - 4:
        for a, b in glyph_strokes(rng, lx, y + 4, cell * 0.8, cell):
            band.line(band.lit, letter, a, b, 1.3)
        lx += cell * 0.8 + 4


def billboard(band, rng, x, y, w, h, neon):
    """A screen with a frame: where the game hangs its animated pictures (city.json)."""
    band.rect(band.body, (8, 6, 16, 255), x - 2, y - 2, w + 4, h + 4)
    band.rect(band.lit, mix(neon, (0, 0, 0), 0.35), x - 2, y - 2, w + 4, 1.2)
    band.rect(band.lit, mix(neon, (0, 0, 0), 0.35), x - 2, y + h + 0.8, w + 4, 1.2)
    band.rect(band.body, (*mix((10, 8, 20), (0, 0, 0), 0), 255), x, y + h + 2, 2, 24)
    band.rect(band.body, (10, 8, 20, 255), x + w - 2, y + h + 2, 2, 24)


def finish(band, spec):
    """Mist at the foot, light bloomed into the air around it: the band, ready to ship."""
    body = pygame.surfarray.array3d(band.body).astype(np.float32)
    alpha = pygame.surfarray.array_alpha(band.body).astype(np.float32) / 255
    lit = pygame.surfarray.array3d(band.lit).astype(np.float32)
    h = body.shape[1]
    ys = band.top + np.arange(h) / S
    # The mist the city stands in: thicker toward the street, and toward the far bands
    k = np.clip((ys - spec['fog_from']) / (STREET_Y - spec['fog_from']), 0, 1) ** spec['fog_pow']
    fog = np.array(spec['fog'], np.float32)
    body = body * (1 - k[None, :, None] * spec['fog_k']) + fog * k[None, :, None] * spec['fog_k']
    lit_m = lit * (1 - k[None, :, None] * spec['fog_k'] * 0.6)
    # Light: the lit parts over the walls, and their bloom spreading out into the air
    rgb = body * alpha[..., None] * (1 - np.clip(lit_m.max(axis=2, keepdims=True) / 255 * 1.4, 0, 1)) + lit_m
    bloom = glow(lit, R(spec['bloom'])) * spec['bloom_k'] + glow(lit, R(spec['bloom'] * 3.5)) * spec['bloom_k'] * 0.6
    lit_any = (lit.max(axis=2) > 0).astype(np.float32)
    a = np.maximum(alpha, lit_any)
    # premultiplied: the bloom adds light; where there is nothing, it is light hanging in air
    prem = rgb * a[..., None] + bloom
    glow_a = np.clip(bloom.max(axis=2) / 255, 0, 1)
    out_a = np.clip(a + glow_a * (1 - a), 0, 1)
    out_rgb = np.where(out_a[..., None] > 1e-4, prem / np.maximum(out_a[..., None], 1e-4), 0)
    rgba = np.zeros(body.shape[:2] + (4,), np.uint8)
    rgba[..., :3] = np.clip(out_rgb, 0, 255)
    rgba[..., 3] = np.clip(out_a * 255, 0, 255)
    return to_surface(rgba)


def build_band(spec, seed):
    rng = random.Random(seed)
    band = Band(spec)
    x = 0.0
    body = spec['body']
    while x < band.tile - 30:
        w = rng.uniform(*spec['w'])
        if x + w > band.tile:
            w = band.tile - x
        if w < spec['w'][0] * 0.6:
            break
        tall = rng.random() < spec.get('tall_p', 0.15)
        top = rng.uniform(*(spec['tall'] if tall else spec['tops']))
        shade = rng.uniform(-0.12, 0.12)
        b = tuple(max(0, min(255, int(c * (1 + shade)))) for c in body)
        tower(band, rng, x, w, top, b, spec)
        x += w + rng.uniform(*spec['gap'])
    for (bx, by, bw, bh, colour, kind) in spec.get('boards', ()):
        billboard(band, rng, bx, by, bw, bh, colour)
        band.signs.append({'x': bx, 'y': by, 'w': bw, 'h': bh, 'kind': kind})
    if spec.get('rail'):
        rail(band, rng)
    return band


def rail(band, rng):
    """The elevated line: a deck on pylons, a dim strip of lamps along its underside."""
    y = RAIL_Y
    deck = (16, 12, 34, 255)
    band.rect(band.body, deck, 0, y, band.tile, 9)
    band.rect(band.body, (40, 32, 70, 255), 0, y, band.tile, 1.2)
    x = 40.0
    while x < band.tile - 60:
        band.poly(band.body, deck, [(x - 11, y + 9), (x + 11, y + 9), (x + 5, y + 22), (x - 5, y + 22)])
        band.rect(band.body, deck, x - 4, y + 22, 8, STREET_Y + 10 - y - 22)
        x += rng.uniform(240, 330)
    x = 6.0
    while x < band.tile - 6:
        band.rect(band.lit, (0, 70, 96), x, y + 8, 3, 1.0)
        x += 18


def save(surf, path):
    """As a PNG squeezed as small as it goes without losing anything."""
    from PIL import Image
    mode = 'RGBA' if surf.get_flags() & pygame.SRCALPHA else 'RGB'
    img = Image.frombytes(mode, surf.get_size(), pygame.image.tobytes(surf, mode))
    img.save(str(path), optimize=True, compress_level=9)


def preview(out, cam, layers, sky, strips):
    """A still at 1920x1080 of what the game will draw, for looking at while tuning."""
    from phantom_chase.menu_city import compose_preview
    frame = compose_preview(sky, layers, strips, cam, 1.5)
    pygame.image.save(frame, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview')
    ap.add_argument('--cam', type=float, default=0.0)
    args = ap.parse_args()
    pygame.init()
    at_scale('sky')
    sky = bake_sky()
    at_scale('cloud')
    strips = {'cloud': bake_strip(CLOUD_BAND, 11, (236, 120, 176), (74, 46, 118), 3.6, (9, 2))}
    at_scale('mist')
    strips['mist'] = bake_strip(MIST_BAND, 12, (200, 80, 160), (110, 50, 140), 2.0, (12, 2))
    bands, meta = {}, {'bands': {}}
    for i, spec in enumerate(BANDS):
        at_scale(spec['name'])
        band = build_band(spec, 100 + i)
        bands[spec['name']] = finish(band, spec)
        meta['bands'][spec['name']] = {'beacons': band.beacons, 'signs': band.signs}
    if args.preview:
        preview(args.preview, args.cam, bands, sky, strips)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    save(sky, OUT / 'sky.png')
    for name, surf in strips.items():
        save(surf, OUT / f'{name}.png')
    for name, surf in bands.items():
        save(surf, OUT / f'band_{name}.png')
    (OUT / 'city.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    total = sum(p.stat().st_size for p in OUT.iterdir())
    print(f"wrote {len(list(OUT.iterdir()))} files, {total / 1e6:.2f} MB, into {OUT}")


if __name__ == '__main__':
    main()
