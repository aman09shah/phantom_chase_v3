"""Paint the shared icon sheet: assets/icons/<name>.png, and the input glyphs under glyphs/.

    python tools/make_icons.py             # re-make every PNG
    python tools/make_icons.py --sheet OUT # ...and a contact sheet of them on dark and bright

The shop's lines, the coin and the revive token, in the HUD's neon: where the HUD already
draws an icon (the coin, the trap, the Jet Boots, the magnet) its own painter is used, so the
shop and the run show the same thing.  Each is painted at SS times its size and smoothed down
to MASTER px; phantom_chase/icons.py loads the PNG and scales it to wherever it is shown.

The glyphs are glyphs.py's key caps and pad buttons, as the move list draws them, saved for the
sheet and for anyone making art from them.  The game itself keeps drawing those live, because
they follow the player's own bindings and pad.
"""

import argparse
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame  # noqa: E402

pygame.init()

from phantom_chase import hud  # noqa: E402
from phantom_chase.icons import MASTER, NAMES  # noqa: E402

OUT = ROOT / 'assets' / 'icons'
SS = 4
WHITE = (255, 255, 255)
INK = (14, 18, 30)
GREEN = (0, 255, 100)
YELLOW = (255, 230, 40)
ORANGE = (255, 120, 20)
CYAN = (0, 255, 255)
POTION = (255, 70, 150)           # the revive token's liquid


def _w(S, k):
    return max(1, round(S * k))


def _badge(s, S):
    """A one-run item's mark: a small yellow plus in a dark ring, top right."""
    c = (S * 0.8, S * 0.2)
    pygame.draw.circle(s, INK, c, S * 0.19)
    pygame.draw.circle(s, YELLOW, c, S * 0.19, _w(S, 0.05))
    a, b = S * 0.035, S * 0.11
    pygame.draw.rect(s, YELLOW, (c[0] - a, c[1] - b, 2 * a, 2 * b))
    pygame.draw.rect(s, YELLOW, (c[0] - b, c[1] - a, 2 * b, 2 * a))


def blaster(s, S):
    """The Neural Blaster: a pistol side on, its round leaving the muzzle as a fireball."""
    body = [(0.04, 0.26), (0.62, 0.26), (0.62, 0.5), (0.44, 0.5), (0.36, 0.9), (0.12, 0.9), (0.2, 0.5),
            (0.04, 0.5)]
    pts = [(x * S, y * S) for x, y in body]
    pygame.draw.polygon(s, INK, pts)
    pygame.draw.polygon(s, ORANGE, pts, _w(S, 0.07))
    pygame.draw.rect(s, WHITE, (S * 0.12, S * 0.34, S * 0.38, S * 0.06))
    cx, cy, r = S * 0.8, S * 0.38, S * 0.15
    pygame.draw.polygon(s, ORANGE, [(cx - r * 2.2, cy), (cx, cy - r), (cx, cy + r)])
    pygame.draw.circle(s, ORANGE, (cx, cy), r)
    pygame.draw.circle(s, (255, 200, 60), (cx, cy), r * 0.72)
    pygame.draw.circle(s, WHITE, (cx + r * 0.1, cy - r * 0.1), r * 0.38)


def dash(s, S):
    """Phase Dash: two chevrons forward, speed lines trailing."""
    w = _w(S, 0.1)
    for colour, width in ((INK, _w(S, 0.18)), (CYAN, w)):      # inked, so it reads on a bright sky too
        for x0 in (0.36, 0.6):
            pts = [(S * x0, S * 0.2), (S * (x0 + 0.22), S * 0.5), (S * x0, S * 0.8)]
            pygame.draw.lines(s, colour, False, pts, width)
    pygame.draw.lines(s, WHITE, False, [(S * 0.6, S * 0.28), (S * 0.76, S * 0.5), (S * 0.6, S * 0.72)], _w(S, 0.04))
    for y, x0 in ((0.32, 0.06), (0.5, 0.02), (0.68, 0.06)):
        pygame.draw.line(s, CYAN, (S * x0, S * y), (S * (x0 + 0.2), S * y), _w(S, 0.05))


def _pip(s, S, rect):
    x, y, w, h = (v * S for v in rect)
    pygame.draw.rect(s, GREEN, (x, y, w, h), border_radius=_w(S, 0.06))
    pygame.draw.rect(s, WHITE, (x, y, w, h), _w(S, 0.045), border_radius=_w(S, 0.06))


def armor(s, S):
    """Reinforced Armor: a chest plate with the HUD's green integrity pips set in it."""
    plate = [(0.14, 0.14), (0.86, 0.14), (0.86, 0.56), (0.5, 0.92), (0.14, 0.56)]
    pts = [(x * S, y * S) for x, y in plate]
    pygame.draw.polygon(s, INK, pts)
    pygame.draw.polygon(s, GREEN, pts, _w(S, 0.06))
    for x in (0.22, 0.41, 0.6):                 # three pips in a row, as the HUD lays them
        _pip(s, S, (x, 0.32, 0.17, 0.14))


def potion(s, S, liquid=POTION):
    """The revive token: a flask of glowing pink, a white plus on it."""
    neck = pygame.Rect(S * 0.4, S * 0.1, S * 0.2, S * 0.2)
    pygame.draw.rect(s, (200, 160, 120), (S * 0.37, S * 0.06, S * 0.26, S * 0.09), border_radius=_w(S, 0.03))
    pygame.draw.rect(s, INK, neck)
    body = (S * 0.5, S * 0.62)
    r = S * 0.32
    pygame.draw.circle(s, INK, body, r)
    clip = s.get_clip()
    s.set_clip(pygame.Rect(0, S * 0.5, S, S))
    pygame.draw.circle(s, liquid, body, r - _w(S, 0.06))
    s.set_clip(clip)
    pygame.draw.circle(s, WHITE, body, r, _w(S, 0.055))
    pygame.draw.rect(s, WHITE, neck, _w(S, 0.05))
    a, b = S * 0.035, S * 0.12
    pygame.draw.rect(s, WHITE, (body[0] - a, body[1] + S * 0.04 - b, 2 * a, 2 * b))
    pygame.draw.rect(s, WHITE, (body[0] - b, body[1] + S * 0.04 - a, 2 * b, 2 * a))
    pygame.draw.circle(s, WHITE, (S * 0.38, S * 0.5), S * 0.04)


def mult(s, S):
    """Score Multiplier: a star with x2 on it."""
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = S * (0.46 if i % 2 == 0 else 0.22)
        pts.append((S / 2 + r * math.cos(a), S * 0.52 + r * math.sin(a)))
    pygame.draw.polygon(s, YELLOW, pts)
    pygame.draw.polygon(s, WHITE, pts, _w(S, 0.04))
    w = _w(S, 0.07)
    c = (S * 0.5, S * 0.55)
    d = S * 0.09
    pygame.draw.line(s, INK, (c[0] - d, c[1] - d), (c[0] + d, c[1] + d), w)
    pygame.draw.line(s, INK, (c[0] - d, c[1] + d), (c[0] + d, c[1] - d), w)


def spare_pip(s, S):
    """Spare Pip: one pip, for one run (the badge)."""
    _pip(s, S, (0.14, 0.42, 0.58, 0.32))
    _badge(s, S)


def spare_revive(s, S):
    potion(s, S)
    _badge(s, S)


# ---- the districts' emblems, in each district's own colours (phantom_chase/districts.py) ------------

def _district(key):
    from phantom_chase import districts
    return next(d for d in districts.DISTRICTS if d.key == key)


def _inked_lines(s, colour, closed, pts, width, ink):
    pygame.draw.lines(s, INK, closed, pts, width + 2 * ink)
    for p in pts:
        pygame.draw.circle(s, INK, p, (width + 2 * ink) / 2)
    pygame.draw.lines(s, colour, closed, pts, width)
    for p in pts:
        pygame.draw.circle(s, colour, p, width / 2)


def neon_row(s, S):
    """Neon Row: a sign hung on two wires, a four-point spark lit on it."""
    d = _district('neon_row')
    w, ink = _w(S, 0.07), _w(S, 0.035)
    for x in (0.3, 0.7):
        _inked_lines(s, WHITE, False, [(S * 0.5, S * 0.04), (S * x, S * 0.26)], _w(S, 0.03), ink)
    box = pygame.Rect(S * 0.08, S * 0.26, S * 0.84, S * 0.62)
    pygame.draw.rect(s, INK, box.inflate(2 * ink, 2 * ink), border_radius=_w(S, 0.12))
    pygame.draw.rect(s, d.accent, box, w, border_radius=_w(S, 0.1))
    cx, cy, r, t = S * 0.5, S * 0.57, S * 0.25, S * 0.06
    star = []
    for i in range(8):
        a = -math.pi / 2 + i * math.pi / 4
        k = r if i % 2 == 0 else t
        star.append((cx + k * math.cos(a), cy + k * math.sin(a)))
    pygame.draw.polygon(s, d.edge, star)
    pygame.draw.circle(s, WHITE, (cx, cy), S * 0.045)


def stacks(s, S):
    """The Stacks: rooftops stacked up in steps, lit windows in them."""
    d = _district('stacks')
    ink = _w(S, 0.035)
    for x, y, w, h in ((0.06, 0.5, 0.36, 0.44), (0.34, 0.28, 0.32, 0.66), (0.6, 0.08, 0.34, 0.86)):
        r = pygame.Rect(S * x, S * y, S * w, S * h)
        pygame.draw.rect(s, INK, r.inflate(2 * ink, 2 * ink))
        pygame.draw.rect(s, d.edge, r, _w(S, 0.06))
        for wy in range(int((h - 0.12) / 0.14)):
            for wx in (0.3, 0.62):
                pygame.draw.rect(s, d.accent, (r.x + r.w * wx - S * 0.03, r.y + S * (0.1 + wy * 0.14),
                                               S * 0.06, S * 0.06))


def foundry(s, S):
    """The Foundry: a cog with a flame burning in its middle."""
    d = _district('foundry')
    cx, cy = S * 0.5, S * 0.5
    teeth, step = [], math.tau / 8
    for i in range(8):                                   # eight square teeth round a ring
        a = i * step
        for da, r in ((-0.5, 0.34), (-0.24, 0.34), (-0.18, 0.48), (0.18, 0.48), (0.24, 0.34), (0.5, 0.34)):
            teeth.append((cx + S * r * math.cos(a + da * step), cy + S * r * math.sin(a + da * step)))
    pygame.draw.polygon(s, INK, teeth)
    pygame.draw.polygon(s, d.edge, teeth, _w(S, 0.06))
    pygame.draw.circle(s, d.edge, (cx, cy), S * 0.25 + _w(S, 0.03))
    pygame.draw.circle(s, INK, (cx, cy), S * 0.25)
    flame = [(0.5, 0.3), (0.62, 0.5), (0.6, 0.62), (0.5, 0.68), (0.4, 0.62), (0.38, 0.5), (0.46, 0.42)]
    pygame.draw.polygon(s, d.accent, [(x * S, y * S) for x, y in flame])
    core = [(0.5, 0.46), (0.56, 0.58), (0.5, 0.64), (0.44, 0.58)]
    pygame.draw.polygon(s, YELLOW, [(x * S, y * S) for x, y in core])


def skyway(s, S):
    """Skyway: a bridge on two towers, cables swung between them, a gap in its road."""
    d = _district('skyway')
    w, ink = _w(S, 0.06), _w(S, 0.03)
    for x in (0.26, 0.74):
        _inked_lines(s, d.accent, False, [(S * x, S * 0.12), (S * x, S * 0.88)], _w(S, 0.08), ink)
    cable = []
    for i in range(21):
        u = i / 20
        x = 0.02 + 0.96 * u
        if x < 0.26:
            y = 0.62 - (x - 0.02) / 0.24 * 0.48
        elif x > 0.74:
            y = 0.14 + (x - 0.74) / 0.24 * 0.48
        else:
            v = (x - 0.5) / 0.24
            y = 0.14 + 0.32 * (1 - v * v)
        cable.append((S * x, S * y))
    _inked_lines(s, d.edge, False, cable, w, ink)
    for x0, x1 in ((0.02, 0.44), (0.56, 0.98)):           # the road, broken in the middle
        _inked_lines(s, WHITE, False, [(S * x0, S * 0.64), (S * x1, S * 0.64)], _w(S, 0.07), ink)


def blackout(s, S):
    """Blackout: a bulb gone out, struck through."""
    d = _district('blackout')
    w, ink = _w(S, 0.06), _w(S, 0.035)
    bulb = (S * 0.5, S * 0.4)
    pygame.draw.circle(s, INK, bulb, S * 0.3 + ink)
    pygame.draw.circle(s, d.edge, bulb, S * 0.3, w)
    base = pygame.Rect(S * 0.36, S * 0.68, S * 0.28, S * 0.22)
    pygame.draw.rect(s, INK, base.inflate(2 * ink, 2 * ink), border_radius=_w(S, 0.04))
    for y in (0.7, 0.78, 0.86):
        pygame.draw.line(s, d.edge, (S * 0.38, S * y), (S * 0.62, S * y), _w(S, 0.045))
    _inked_lines(s, d.edge, False, [(S * 0.42, S * 0.46), (S * 0.5, S * 0.32), (S * 0.58, S * 0.46)], _w(S, 0.035), 0)
    _inked_lines(s, WHITE, False, [(S * 0.12, S * 0.12), (S * 0.88, S * 0.86)], _w(S, 0.07), ink)


def _hud(kind):
    colour = hud.ICON_COLOUR.get(kind, WHITE)
    return lambda s, S: hud.ICONS[kind](colour, s, S)


PAINTERS = {'coin': _hud('coin'), 'blaster': blaster, 'dash': dash, 'jet': _hud('jet'), 'trap': _hud('trap'),
            'armor': armor, 'potion': potion, 'magnet': _hud('magnet'), 'mult': mult, 'spare_pip': spare_pip,
            'spare_revive': spare_revive, 'district_neon_row': neon_row, 'district_stacks': stacks,
            'district_foundry': foundry, 'district_skyway': skyway, 'district_blackout': blackout}


def paint(name, size=MASTER):
    big = pygame.Surface((size * SS, size * SS), pygame.SRCALPHA)
    PAINTERS[name](big, size * SS)
    return pygame.transform.smoothscale(big, (size, size))


# ---- the input glyphs, from glyphs.py ---------------------------------------------------------

GLYPH_H = 48
KEYS = ('A', 'B', 'D', 'E', 'F', 'N', 'P', 'R', 'Y', 'Q', 'M', 'SPACE', 'ENTER', 'ESC', 'TAB', 'LEFT SHIFT',
        'LEFT', 'RIGHT', 'UP', 'DOWN')
PAD = ('a', 'b', 'x', 'y', 'lb', 'rb', 'lt', 'rt', 'start', 'ls', 'rs', 'ls_left', 'ls_right', 'dpad',
       'dpad_up', 'dpad_down', 'dpad_left', 'dpad_right')


def glyph_tokens():
    out = [(f"key_{k.lower().replace(' ', '_')}", ('key', k)) for k in KEYS]
    for family in ('xbox', 'playstation'):
        out += [(f"{family}_{c}", ('pad', c, family)) for c in PAD]
    return out + [('mouse', ('mouse',))]


def paint_glyphs(pa):
    from phantom_chase import glyphs
    made = {}
    for name, token in glyph_tokens():
        w = glyphs.width_of(pa, token, GLYPH_H)
        surf = pa.gfx.surface((w, GLYPH_H), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))
        glyphs.draw(pa, surf, token, 0, 0, GLYPH_H)
        made[name] = surf
    return made


def _game_module():
    from phantom_chase import paths
    paths.scratch('icons_')
    from phantom.headless import game
    return game


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheet', help='also write a contact sheet here')
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'glyphs').mkdir(exist_ok=True)
    icons = {name: paint(name) for name in NAMES}
    for name, surf in icons.items():
        pygame.image.save(surf, str(OUT / f'{name}.png'))
    pa = _game_module()
    glyph_surfs = paint_glyphs(pa)
    for name, surf in glyph_surfs.items():
        pygame.image.save(surf, str(OUT / 'glyphs' / f'{name}.png'))
    print(f"{len(icons)} icons and {len(glyph_surfs)} glyphs into {OUT}")
    if args.sheet:
        sheet(icons, glyph_surfs, args.sheet)


def sheet(icons, glyph_surfs, out):
    """Every icon at 24, 32 and 48 px on the shop's dark and on a bright sky, then the glyphs."""
    font = pygame.font.Font(None, 18)
    cols = len(icons)
    cell = 70
    bgs = ((18, 24, 50), (120, 200, 255), (255, 170, 210))
    h = 30 + len(bgs) * 3 * 56 + 30 + 4 * 60
    surf = pygame.Surface((max(cols * cell + 20, 1400), h))
    surf.fill((10, 10, 20))
    for i, name in enumerate(icons):
        surf.blit(font.render(name, True, WHITE), (10 + i * cell, 8))
    y = 30
    for bg in bgs:
        for size in (24, 32, 48):
            pygame.draw.rect(surf, bg, (0, y, surf.get_width(), 56))
            for i, name in enumerate(icons):
                img = pygame.transform.smoothscale(icons[name], (size, size))
                surf.blit(img, (10 + i * cell, y + (56 - size) // 2))
            y += 56
    y += 10
    x = 10
    for name, g in glyph_surfs.items():
        if x + g.get_width() > surf.get_width() - 10:
            x, y = 10, y + 60
        surf.blit(g, (x, y))
        x += g.get_width() + 10
    pygame.image.save(surf, out)
    print(f"sheet: {out}")


if __name__ == '__main__':
    main()
