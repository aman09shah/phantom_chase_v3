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
                                     SKY_STOPS, RAIL_Y, SPIRE)

OUT = ROOT / 'assets' / 'menu'
LANE_H = 86             # the strip above the street the two of them run in: no signs hang in it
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

    # The moon: smaller than it was and made rather than mottled -- a sphere lit from the upper
    # left, darkening to its limb, a few craters with a lit rim and a shadowed wall, a crisp edge,
    # and a cold halo going magenta further out, where the city's light takes over
    mx, my, mr = (R(v) for v in MOON)
    xx, yy = np.meshgrid(np.arange(w), np.arange(h), indexing='ij')
    d = np.sqrt((xx - mx) ** 2 + (yy - my) ** 2)
    out = np.maximum(0, d - mr)
    rgb += (np.exp(-out / R(10)) * 0.30)[..., None] * np.array((150, 214, 255), np.float32)
    rgb += (np.exp(-out / R(45)) * 0.08)[..., None] * np.array((190, 80, 190), np.float32)
    disc = np.clip((mr - d) / 1.2, 0, 1)
    inside = disc > 0
    nx = (xx[inside] - mx) / mr
    ny = (yy[inside] - my) / mr
    nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
    light = np.array((-0.5, -0.42, 0.76))
    light /= np.linalg.norm(light)
    lam = np.clip(nx * light[0] + ny * light[1] + nz * light[2], 0, 1)
    rng = np.random.default_rng(31)
    tex = periodic_noise(2 * mr + 2, 2 * mr + 2, 4, 4, rng, octaves=3)
    mare = tex[np.clip(xx[inside] - (mx - mr), 0, 2 * mr + 1), np.clip(yy[inside] - (my - mr), 0, 2 * mr + 1)]
    bright = (0.55 + 0.45 * lam) * (0.9 + 0.1 * nz ** 0.4) * (0.93 + 0.07 * np.clip((mare - 0.45) * 3, -1, 1))
    for cx, cy, cr in ((-0.35, -0.2, 0.17), (0.28, 0.3, 0.12), (-0.05, 0.45, 0.09), (0.42, -0.35, 0.08),
                       (-0.5, 0.25, 0.07), (0.1, -0.05, 0.06)):
        dx, dy = nx - cx, ny - cy
        dd = np.sqrt(dx * dx + dy * dy) / cr
        floor_ = dd < 0.85
        bright[floor_] *= 0.9
        ring = (dd >= 0.85) & (dd < 1.08)
        facing = (dx[ring] * light[0] + dy[ring] * light[1]) / np.maximum(1e-3, np.sqrt(dx[ring] ** 2 + dy[ring] ** 2))
        bright[ring] *= 1.0 - 0.10 * facing             # the wall toward the light in shadow, the far one lit
    face = np.array((232, 240, 255), np.float32)
    moon = face[None, :] * bright[:, None]
    edge = (d[inside] > mr - R(1.6))
    moon[edge] = np.maximum(moon[edge], np.array((240, 248, 255)) * (0.75 + 0.25 * lam[edge, None]))
    rgb[inside] = rgb[inside] * (1 - disc[inside][:, None]) + np.clip(moon, 0, 255) * disc[inside][:, None]

    # Two thin bars of cloud across its lower half, moonlit along their tops
    for (cy, thick, x0, x1) in ((MOON[1] + 14, 3.5, MOON[0] - 130, MOON[0] + 110),
                               (MOON[1] + 29, 4.5, MOON[0] - 80, MOON[0] + 180)):
        xs = np.arange(R(x0), R(x1))
        taper = np.sin(np.pi * (xs - R(x0)) / (R(x1) - R(x0))) ** 0.7
        for yy_ in range(R(cy - thick), R(cy + thick)):
            k = 1 - abs(yy_ - R(cy)) / R(thick)
            a = (k ** 0.8) * 0.8 * taper
            rgb[xs, yy_] = rgb[xs, yy_] * (1 - a[:, None]) + np.array((40, 44, 92)) * a[:, None]
        top = R(cy - thick * 0.6)
        rgb[xs, top] += np.array((90, 110, 150)) * taper[:, None] * 0.8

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


def bake_spire():
    """The spire on a layer of its own, cut to its bounds: the game draws it over what passes
    behind it -- the cloud on the moon, the rings the lens sends out.  Returns it and its top-left."""
    w, h = R(W), R(H)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    spire(surf)
    box = surf.get_bounding_rect()
    return surf.subsurface(box).copy(), (box.x / S, box.y / S)


def spire(surf):
    """The Phantom's spire, far beyond the city and so standing still: a black needle against the
    moon, a crown with a lens in it (the game lights the lens), a mast with crossbars above."""
    x, lens_y = SPIRE
    dark = (8, 9, 22)
    rim = (96, 150, 200)
    def poly(pts, colour=dark):
        pygame.draw.polygon(surf, colour, [(R(px), R(py)) for px, py in pts])
    poly([(x - 13, 340), (x + 13, 340), (x + 7, lens_y + 14), (x - 7, lens_y + 14)])
    poly([(x - 18, lens_y + 14), (x + 18, lens_y + 14), (x + 11, lens_y + 7), (x + 9, lens_y - 4),
          (x - 9, lens_y - 4), (x - 11, lens_y + 7)])                       # the crown
    poly([(x - 5, lens_y - 4), (x + 5, lens_y - 4), (x + 3, lens_y - 30), (x - 3, lens_y - 30)])
    poly([(x - 1.2, lens_y - 30), (x + 1.2, lens_y - 30), (x + 0.6, lens_y - 66), (x - 0.6, lens_y - 66)])
    for by, half in ((lens_y - 40, 7), (lens_y - 52, 4.5)):                  # crossbars on the mast
        poly([(x - half, by), (x + half, by), (x + half, by + 1.4), (x - half, by + 1.4)])
    for step in range(6):                                                     # bands down the shaft
        y = lens_y + 30 + step * 26
        hw = 7 + (13 - 7) * (y - lens_y - 14) / (340 - lens_y - 14)
        poly([(x - hw - 0.6, y), (x + hw + 0.6, y), (x + hw + 0.6, y + 2), (x - hw - 0.6, y + 2)], (14, 16, 34))
    # the moon catches its left edge
    pygame.draw.line(surf, rim, (R(x - 7), R(lens_y + 14)), (R(x - 13), R(340)), max(1, R(0.7)))
    pygame.draw.line(surf, rim, (R(x - 11), R(lens_y + 7)), (R(x - 9), R(lens_y - 4)), max(1, R(0.7)))
    # the lens, unlit: the game lights it
    pygame.draw.circle(surf, (60, 8, 16), (R(x), R(lens_y + 4)), R(3.6))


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
        self.flicker = []           # windows and signs the game makes buzz: [kind, x, y, w, h, colour]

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
    for i, (tx, tw, tt) in enumerate(tiers):
        cols = int((tw - 2 * gx * 0.6) // gx)
        if cols < 1:
            continue
        x0 = tx + (tw - cols * gx) / 2 + (gx - ww) / 2
        # a set-back tier has its own floors only, down to the roof of the one it stands on: run
        # to the street, its grid lay over the one below, offset, as a bright checkered blot
        bottom = floor_y if i == 0 else tiers[i - 1][2]
        rows = int((bottom - tt - gy) // gy)
        lit_floor = rng.random() < 0.5
        for r in range(rows):
            wy = tt + gy * 0.8 + r * gy
            if wy > floor_y - spec.get('ground', 0) - (30 if spec.get('ground') else 0) - wh:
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
                        if spec.get('flicker') and rng.random() < spec['flicker']:
                            band.flicker.append(['win', round(wx % band.tile, 1), round(wy, 1), ww, wh, list(lc)])
                    else:
                        band.rect(band.body, (*mix(body, (0, 0, 0), 0.3), 255), wx, wy, ww, wh)
                c += run

    # At street level, the near band's frontages, set above the height of the two running past,
    # each of its own kind -- a shop's panes lit unevenly, a neon fascia, a row of lanterns, a
    # shuttered front with one lamp -- and under them a dark wall of shutters: the run lane is
    # the calmest strip of the street, so the chase is the clearest thing on it
    if spec.get('ground'):
        storefront(band, rng, x, w, floor_y - spec['ground'], floor_y, body, neon)

    # Neon: a trim along the roof, a stripe up a corner, or a sign hung off the side
    if spec['neon'] > 0 and rng.random() < spec['neon']:
        kind = rng.random()
        n_col = mix(neon, (0, 0, 0), 0.15)
        if kind < 0.35:
            band.rect(band.lit, n_col, x, top, w, max(1.0, 1.5 * sc))
        elif kind < 0.6:
            sx = x + (1.5 * sc if rng.random() < 0.5 else w - 3 * sc)
            reach = floor_y - spec.get('ground', 0) - 30 - top
            band.rect(band.lit, n_col, sx, top + 4 * sc, 1.5 * sc, max(10, reach * rng.uniform(0.4, 0.9)))
        else:
            vertical_sign(band, rng, x + (w if rng.random() < 0.5 else 0), top, floor_y - LANE_H - 10, neon, sc)


def storefront(band, rng, x, w, lane, floor_y, body, neon):
    """One building's street frontage, above the runners' strip, and the shutters below it."""
    kind = rng.choices(('panes', 'fascia', 'lanterns', 'shutter', 'dark'), (3, 3, 2, 2, 1))[0]
    warm = WINDOW_LIGHTS[rng.randrange(len(WINDOW_LIGHTS))]
    dark = (*mix(body, (0, 0, 0), 0.45), 255)
    top = lane - 26
    band.rect(band.body, dark, x + 3, top, w - 6, 24)                       # the frontage itself
    if kind == 'panes':                         # panes, each lit its own way, most of them dim
        sx = x + 8
        while sx < x + w - 18:
            pw = min(rng.uniform(16, 34), x + w - 10 - sx)
            light = rng.random()
            if light < 0.35:                    # lit from inside, brighter toward the top
                c = mix(mix(warm, neon, rng.uniform(0, 0.4)), (0, 0, 0), rng.uniform(0.35, 0.55))
                band.rect(band.lit, c, sx, top + 4, pw, 8)
                band.rect(band.lit, mix(c, (0, 0, 0), 0.45), sx, top + 12, pw, 8)
            elif light < 0.6:                   # a lamp deep in the room: one warm spot
                band.rect(band.lit, mix(warm, (0, 0, 0), 0.6), sx + pw * 0.3, top + 8, pw * 0.3, 10)
            band.rect(band.body, dark, sx + pw / 2, top + 3, 1.2, 18)       # the mullion
            sx += pw + rng.uniform(3, 8)
        band.rect(band.lit, mix(neon, (0, 0, 0), 0.25), x + 4, top - 1, w - 8, 1.4)
    elif kind == 'fascia':                      # a neon sign across the front: lettering, no fill
        letter = mix(neon, (255, 255, 255), 0.3)
        lx = x + 10
        end = x + w - 10 - rng.uniform(0, w * 0.35)
        while lx + 9 < end:
            for p, q in glyph_strokes(rng, lx, top + 6, 8, 11):
                band.line(band.lit, letter, p, q, 1.4)
            lx += 12
        band.rect(band.lit, mix(neon, (0, 0, 0), 0.4), x + 6, top + 2, (end - x) - 4, 1.2)
        band.rect(band.lit, mix(neon, (0, 0, 0), 0.4), x + 6, top + 21, (end - x) - 4, 1.2)
    elif kind == 'lanterns':                    # a row of paper lanterns under an awning
        band.rect(band.lit, mix(neon, (0, 0, 0), 0.3), x + 4, top + 2, w - 8, 1.4)
        lx = x + 10
        while lx < x + w - 10:
            c = mix((255, 150, 70) if rng.random() < 0.7 else (255, 70, 90), (0, 0, 0), rng.uniform(0.15, 0.4))
            band.rect(band.lit, c, lx - 2.5, top + 7, 5, 7)
            band.rect(band.lit, mix(c, (0, 0, 0), 0.6), lx - 0.5, top + 4, 1, 3)
            lx += rng.uniform(11, 18)
    elif kind == 'shutter':                     # shut for the night, one lamp over the door
        lamp_x = x + rng.uniform(14, max(15, w - 14))
        band.rect(band.lit, (255, 214, 150), lamp_x - 2, top + 2, 4, 2)
        for i in range(8):
            k = (1 - i / 8) ** 2 * 0.35
            band.rect(band.lit, mix((0, 0, 0), (255, 190, 120), k), lamp_x - 3 - i, top + 4 + i * 2, 6 + 2 * i, 2)
    shutter = mix(body, (60, 60, 90), 0.18)
    for yy in range(int(lane + 6), int(floor_y - 4), 4):
        band.rect(band.body, (*shutter, 255), x + 4, yy, w - 8, 1)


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
    sh = min(sh, floor_y - sy)                  # never down into the runners' strip
    if sh < 24 * sc:
        return
    sx = x - sw / 2
    band.rect(band.body, (12, 8, 22, 255), sx, sy, sw, sh)
    band.flicker.append(['sign', round(sx % band.tile, 1), round(sy, 1), round(sw, 1), round(sh, 1), list(neon)])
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
    band.flicker.append(['sign', round(x % band.tile, 1), round(y, 1), round(w, 1), round(h, 1), list(neon)])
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
    spire_art, spire_at = bake_spire()
    at_scale('cloud')
    strips = {'cloud': bake_strip(CLOUD_BAND, 11, (150, 186, 236), (40, 52, 106), 3.6, (9, 2))}
    at_scale('mist')
    strips['mist'] = bake_strip(MIST_BAND, 12, (200, 80, 160), (110, 50, 140), 2.0, (12, 2))
    strips['haze'] = bake_strip(MIST_BAND, 13, (90, 170, 210), (50, 90, 140), 1.8, (10, 2))
    bands, meta = {}, {'bands': {}, 'spire': [round(spire_at[0], 2), round(spire_at[1], 2)]}
    for i, spec in enumerate(BANDS):
        at_scale(spec['name'])
        band = build_band(spec, 100 + i)
        bands[spec['name']] = finish(band, spec)
        meta['bands'][spec['name']] = {'beacons': band.beacons, 'signs': band.signs, 'flicker': band.flicker}
    if args.preview:
        preview(args.preview, args.cam, bands, sky, strips)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    save(sky, OUT / 'sky.png')
    save(spire_art, OUT / 'spire.png')
    for name, surf in strips.items():
        save(surf, OUT / f'{name}.png')
    for name, surf in bands.items():
        save(surf, OUT / f'band_{name}.png')
    (OUT / 'city.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    total = sum(p.stat().st_size for p in OUT.iterdir())
    print(f"wrote {len(list(OUT.iterdir()))} files, {total / 1e6:.2f} MB, into {OUT}")


if __name__ == '__main__':
    main()
