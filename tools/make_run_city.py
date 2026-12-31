"""Paint the city a run goes through: for each painted district two skies and four bands of towers, by night and by day.

    python tools/make_run_city.py              # writes assets/city/<district>/*.webp and city.json
    python tools/make_run_city.py --out DIR    # ...somewhere else, to look at first

The menu's city (tools/make_menu_city.py) was painted for a page that stands still in the dark.  A run is bright, is run
at speed and has ledges, coins and a droid in front of it, so its city is painted by the same hand to other rules:

- every band twice, by night and by day, tower for tower the same, so that one can fade into the other;
- air: each band further off is paler and nearer the colour of the sky, and that is what makes it far;
- light from one side: a tower has a lit edge and a side in shade;
- the lane is calm: the nearest towers are low, dark and nearly unlit, and hold no signs.

Everything comes from fixed seeds: run it twice and the files are the same.  Each band wraps.
"""

import argparse
import json
import os
import random
import sys
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import make_menu_city as paint  # noqa: E402
from phantom_chase.run_city import BAKE, BANDS, CITIES, FOOT, SKY_BAKE  # noqa: E402

OUT = ROOT / 'assets' / 'city'
W, H = 1280, 720


def scale_to(s):
    paint.S = s


# ---- the towers -------------------------------------------------------------------------------------
def shade(band, x, w, top, spec):
    """One tower, given a side in shade and an edge that catches the light."""
    side = w * spec['side']
    for surf in (band.body, band.lit):
        for xx in band.each(x + w - side, side):
            r = pygame.Rect(paint.R(xx), band.y(top), max(1, paint.R(side)), band.h)
            surf.fill((168, 168, 186) if surf is band.body else (120, 120, 140), r, special_flags=pygame.BLEND_RGB_MULT)


def board(band, rng, x, y, w, h, neon):
    """A billboard on a tower's face: a dark screen in a lit frame, and on it a ring, bars, chevrons or lettering."""
    band.rect(band.body, (14, 10, 30, 255), x, y, w, h)
    band.rect(band.lit, (0, 0, 0), x, y, w, h)              # the windows behind it are covered
    band.rect(band.lit, paint.mix(neon, (0, 0, 0), 0.72), x + 2, y + 2, w - 4, h - 4)
    edge = paint.mix(neon, (0, 0, 0), 0.1)
    for r in ((x, y, w, 1.4), (x, y + h - 1.4, w, 1.4), (x, y, 1.4, h), (x + w - 1.4, y, 1.4, h)):
        band.rect(band.lit, edge, *r)
    bright, mid, kind = paint.mix(neon, (255, 255, 255), 0.45), y + h / 2, rng.randrange(4)
    if kind == 0:                                           # chevrons
        for i in range(int((w - 16) // 13)):
            cx = x + 10 + 13 * i
            band.line(band.lit, bright, (cx, mid - h * 0.24), (cx + 7, mid), 1.8)
            band.line(band.lit, bright, (cx + 7, mid), (cx, mid + h * 0.24), 1.8)
    elif kind == 1:                                         # bars, as of a song
        for i in range(int((w - 14) // 6)):
            tall = h * rng.uniform(0.15, 0.7)
            band.rect(band.lit, bright, x + 8 + 6 * i, y + h * 0.86 - tall, 3.2, tall)
    elif kind == 2:                                         # a ring and a line of lettering
        r = h * 0.28
        points = [(x + 6 + r + r * np.cos(a), mid + r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 19)]
        for a, b in zip(points, points[1:]):
            band.line(band.lit, bright, a, b, 2.0)
        at = x + 14 + 2 * r
        while at + 9 < x + w - 5:
            for a, b in paint.glyph_strokes(rng, at, mid - 6, 8, 12):
                band.line(band.lit, bright, a, b, 1.5)
            at += 12
    else:                                                   # two lines of lettering
        for row, size in ((y + h * 0.16, h * 0.36), (y + h * 0.64, h * 0.2)):
            at = x + 6
            while at + size * 0.7 < x + w - 5:
                for a, b in paint.glyph_strokes(rng, at, row, size * 0.7, size):
                    band.line(band.lit, bright, a, b, 1.5)
                at += size * 0.7 + 4


def build(spec, seed, look):
    rng = random.Random(seed)
    band = paint.Band(spec)
    x, towers = 0.0, []
    while x < band.tile - 30:
        w = min(rng.uniform(*spec['w']), band.tile - x)
        if w < spec['w'][0] * 0.6:
            break
        top = rng.uniform(*(spec['tall'] if rng.random() < spec['tall_p'] else spec['tops']))
        k = 1 + rng.uniform(-0.12, 0.12)
        paint.tower(band, rng, x, w, top, tuple(max(0, min(255, int(c * k))) for c in spec['body']), spec)
        towers.append((x, w, top))
        x += w + rng.uniform(*spec['gap'])
    for x, w, top in towers:
        if w > spec['w'][0]:
            shade(band, x, w, top, spec)
    for x, w, top in towers:                                # over the shading: a screen lights itself
        if w > spec.get('board_from', 1e9) and rng.random() < 0.75:
            bw, bh = min(w - 14, rng.uniform(62, 104)), rng.uniform(34, 50)
            board(band, rng, x + rng.uniform(5, w - bw - 5), top + rng.uniform(12, 24), bw, bh, look['boards'][rng.randrange(len(look['boards']))])
    return band, towers


def by_day(band, night, day):
    """The same towers with the sun up: each wall as much lighter or darker than its band's as it was."""
    out = paint.Band(band.spec)
    rgb = pygame.surfarray.array3d(band.body).astype(np.float32)
    k = rgb.sum(axis=2) / max(1.0, float(sum(night)))
    walls = np.clip(np.array(day, np.float32)[None, None, :] * np.clip(k, 0.3, 1.35)[..., None], 0, 255)
    out.body = band.body.copy()
    pygame.surfarray.blit_array(tmp := pygame.Surface(band.body.get_size()), walls.astype(np.uint8))
    alpha = pygame.surfarray.array_alpha(band.body)
    out.body = pygame.Surface(band.body.get_size(), pygame.SRCALPHA)
    out.body.blit(tmp, (0, 0))
    px = pygame.surfarray.pixels_alpha(out.body)
    px[:] = alpha
    del px
    out.lit = band.lit.copy()
    out.lit.fill((150, 146, 140), special_flags=pygame.BLEND_RGB_MULT)          # lamps, with the sun up
    return out


def rim(rgba, colour, k, px):
    """Light along every edge that faces it (the left, and the roofs)."""
    a = rgba[..., 3].astype(np.float32) / 255
    left = np.clip(a - np.roll(a, px, axis=0), 0, 1)
    up = np.clip(a - np.concatenate([np.zeros((a.shape[0], px), np.float32), a[:, :-px]], axis=1), 0, 1)
    edge = np.clip(left + 0.7 * up, 0, 1)[..., None] * k
    rgba[..., :3] = np.clip(rgba[..., :3] * (1 - edge) + np.array(colour, np.float32) * edge, 0, 255).astype(np.uint8)
    return rgba


def finished(band, spec, look):
    """The band in the air of *look*: its mist, its bloom and the light on its edges."""
    surf = paint.finish(band, {**spec, **look})
    rgba = np.dstack([pygame.surfarray.array3d(surf), pygame.surfarray.array_alpha(surf)])
    return paint.to_surface(rim(rgba, look['rim'], look['rim_k'], max(1, paint.R(1.1))))


# ---- the skies --------------------------------------------------------------------------------------
def bake_sky(look, seed):
    """Its gradient, the light in it (a sun or a moon), its high cloud, and stars if it has them."""
    s = paint.S
    w, h = paint.R(W), paint.R(H)
    ys = np.arange(h) / s
    stops = look['stops']
    col = np.stack([np.interp(ys, [y for y, _ in stops], [c[i] for _, c in stops]) for i in range(3)], axis=1)
    rgb = np.repeat(col[None].astype(np.float32), w, axis=0)
    xx, yy = np.meshgrid(np.arange(w) / s, ys, indexing='ij')
    rng = np.random.default_rng(seed)

    x, y, r = look['orb']
    d = np.hypot(xx - x, yy - y)
    for reach, k, c in look['halo']:
        rgb += (np.exp(-np.maximum(0, d - r) / reach) * k)[..., None] * np.array(c, np.float32)
    for sx, sy, b in rng.random((look['stars'], 3)):
        px, py = int(sx * (w - 2)), int(sy ** 1.4 * 330 * s)
        rgb[px:px + max(1, round(s)), py:py + max(1, round(s))] += np.array((190, 205, 255)) * (0.25 + 0.7 * b) * (1 - sy * 0.8)
    disc = np.clip((r - d) * s, 0, 1)[..., None]
    marks = np.clip((paint.periodic_noise(w, h, 40, 22, rng, octaves=2) - 0.5) * 6, 0, 1) * look['marks']
    face = np.array(look['face'], np.float32) * (1 - 0.1 * np.clip((yy - y + r) / (2 * r), 0, 1) - marks)[..., None]
    rgb = rgb * (1 - disc) + face * disc

    # Long flat banks of cloud, lit along their bellies, thinning to nothing
    n = paint.periodic_noise(w, h, 5, 16, rng, octaves=5)
    m = paint.periodic_noise(w, h, 3, 5, rng, octaves=3)
    band = np.exp(-((ys - look['cloud_y']) / look['cloud_h']) ** 2)[None, :]
    dens = paint.glow(np.clip((n * 0.7 + m * 0.5 - 0.56) * 4.2, 0, 1) * band, paint.R(2)) * look['cloud_k']
    under = np.clip((np.roll(dens, -paint.R(5), axis=1) - dens) * -3 + 0.35, 0, 1)[..., None]
    cloud = np.array(look['cloud'], np.float32) * (1 - under) + np.array(look['belly'], np.float32) * under
    rgb = rgb * (1 - dens[..., None]) + cloud * dens[..., None]
    rgb += (rng.random((w, h, 1)) - 0.5) * 1.6              # a hair of grain: no steps in the gradient
    out = pygame.Surface((w, h))
    pygame.surfarray.blit_array(out, np.clip(rgb, 0, 255).astype(np.uint8))
    return out


def save(surf, path, quality):
    from PIL import Image
    mode = 'RGBA' if surf.get_flags() & pygame.SRCALPHA else 'RGB'
    img = Image.frombytes(mode, surf.get_size(), pygame.image.tobytes(surf, mode))
    img.save(str(path), 'WEBP', quality=quality, method=6, alpha_quality=96)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    out = Path(ap.parse_args().out)
    pygame.init()
    paint.STREET_Y = FOOT
    for city, look in CITIES.items():
        folder = out / city
        folder.mkdir(parents=True, exist_ok=True)
        scale_to(SKY_BAKE)
        for when in ('night', 'day'):
            save(bake_sky(look[when], look['seed']), folder / f'sky_{when}.webp', 94)
        paint.NEON, paint.WINDOW_LIGHTS = look['neon'], look['windows']
        meta = {}
        for i, geometry in enumerate(BANDS):
            name = geometry['name']
            night, day = look['night']['bands'][name], look['day']['bands'][name]
            scale_to(BAKE[name])
            spec = {**geometry, **look.get('shape', {}).get(name, {}), 'body': night['wall']}
            band, _ = build(spec, look['seed'] * 10 + i, look)
            save(finished(band, spec, night), folder / f'{name}_night.webp', 90)
            save(finished(by_day(band, night['wall'], day['wall']), spec, day), folder / f'{name}_day.webp', 90)
            meta[name] = [[x, y, phase] for x, y, phase in band.beacons]
        (folder / 'city.json').write_text(json.dumps(meta), encoding='utf-8')
        print(city, f"{sum(p.stat().st_size for p in folder.iterdir()) / 1e6:.2f} MB in {folder}")


if __name__ == '__main__':
    main()
