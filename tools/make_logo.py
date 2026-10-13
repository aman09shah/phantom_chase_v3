"""Draw the game's logo and write assets/logo.png.

    python tools/make_logo.py

PHANTOM over CHASE, where the O of PHANTOM is the Phantom's hood: a red rim with
nothing inside it but two slanted amber eyes.  The intro opens on those eyes in the
dark and ends on them in the title.

Drawn large (about 2700 px across) and only ever scaled down in the game, so it is sharp
on any screen the game renders for.  Audiowide and Michroma are SIL OFL, like the game's
other faces; only this tool reads them, so they sit beside it (tools/fonts/OFL-*.txt)
rather than shipping with the game.
"""

import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

pygame.init()

FONTS = ROOT / "tools" / "fonts"            # the logo's faces: read here, never shipped
OUT = ROOT / "assets" / "logo.png"
WORD_H = 300                                   # PHANTOM's cap height, in pixels: ~2700 px across, enough for 4K
CYAN, RED, AMBER = (0, 255, 255), (255, 34, 74), (255, 176, 40)


def text(face, size, s, tracking=0):
    """White text as an alpha array (width, height), trimmed to its ink."""
    font = pygame.font.Font(str(FONTS / face), size)
    adv = [font.size(c)[0] for c in s]
    surf = pygame.Surface((sum(adv) + tracking * (len(s) - 1) + 80, font.get_height() + 40), pygame.SRCALPHA)
    x = 40
    for c, a in zip(s, adv):
        surf.blit(font.render(c, True, (255, 255, 255)), (x, 20))
        x += a + tracking
    return trim(pygame.surfarray.array_alpha(surf).astype(np.float32) / 255)


def trim(a):
    xs, ys = np.where(a.max(axis=1) > 0.01)[0], np.where(a.max(axis=0) > 0.01)[0]
    return a[xs[0]:xs[-1] + 1, ys[0]:ys[-1] + 1]


def fit(a, w=None, h=None):
    W, H = a.shape
    k = w / W if w else h / H
    s = from_mask(a)
    s = pygame.transform.smoothscale(s, (max(1, round(W * k)), max(1, round(H * k))))
    return pygame.surfarray.array_alpha(s).astype(np.float32) / 255


def from_mask(a):
    s = pygame.Surface(a.shape, pygame.SRCALPHA)
    s.fill((255, 255, 255, 0))
    pygame.surfarray.pixels_alpha(s)[:] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    return s


def blur(a, r):
    grey = np.repeat((np.clip(a, 0, 1) * 255).astype(np.uint8)[:, :, None], 3, 2)
    s = pygame.transform.gaussian_blur(pygame.surfarray.make_surface(grey), int(r))
    return pygame.surfarray.array3d(s)[:, :, 0].astype(np.float32) / 255


def erode(a, r):
    out = a.copy()
    rr = int(math.ceil(r))
    for dx in range(-rr, rr + 1):
        for dy in range(-rr, rr + 1):
            if dx * dx + dy * dy <= r * r:
                out = np.minimum(out, np.roll(np.roll(a, dx, 0), dy, 1))
    return out


def poly(shape, pts):
    s = pygame.Surface(shape, pygame.SRCALPHA)
    pygame.draw.polygon(s, (255, 255, 255, 255), pts)
    return pygame.surfarray.array_alpha(s).astype(np.float32) / 255


def at(shape, mask, x, y):
    out = np.zeros(shape, np.float32)
    mw, mh = mask.shape
    out[x:x + mw, y:y + mh] = mask
    return out


class Canvas:
    """Premultiplied RGBA, painted bottom up."""

    def __init__(self, w, h):
        self.rgb = np.zeros((w, h, 3), np.float32)
        self.a = np.zeros((w, h), np.float32)

    def paint(self, mask, colour):
        col = colour if isinstance(colour, np.ndarray) else np.array(colour, np.float32) / 255
        self.rgb = col * mask[:, :, None] + self.rgb * (1 - mask[:, :, None])
        self.a = mask + self.a * (1 - mask)

    def glow(self, mask, colour, r, strength):
        g = np.clip(blur(mask, r) * strength, 0, 1)
        self.rgb += np.array(colour, np.float32) / 255 * g[:, :, None]
        self.a = np.clip(self.a + g * (1 - self.a), 0, 1)

    def surface(self):
        a = np.clip(self.a, 0, 1)
        straight = np.clip(np.where(a[:, :, None] > 1e-4, self.rgb / np.maximum(a[:, :, None], 1e-4), 0), 0, 1)
        s = pygame.Surface(a.shape, pygame.SRCALPHA)
        pygame.surfarray.pixels3d(s)[:] = (straight * 255).astype(np.uint8)
        pygame.surfarray.pixels_alpha(s)[:] = (a * 255).astype(np.uint8)
        return s


def vgrad(shape, stops):
    W, H = shape
    ys = np.linspace(0, 1, H)
    col = np.stack([np.interp(ys, [p for p, _ in stops], [c[i] for _, c in stops]) for i in range(3)], 1)
    return np.broadcast_to(col[None, :, :], (W, H, 3)).astype(np.float32) / 255


def ellipse(w, h, k):
    return [(w / 2 + math.cos(a) * w / 2 * k, h / 2 + math.sin(a) * h / 2 * k)
            for a in np.linspace(0, 2 * math.pi, 96)]


def art():
    big = int(WORD_H * 1.2)
    left = fit(text("Audiowide-Regular.ttf", big, "PHANT", 40), h=WORD_H)
    oo = fit(text("Audiowide-Regular.ttf", big, "O"), h=WORD_H)
    right = fit(text("Audiowide-Regular.ttf", big, "M"), h=WORD_H)
    gap = int(WORD_H * 0.113)
    pw = left.shape[0] + gap + oo.shape[0] + gap + right.shape[0]
    chase = fit(text("Michroma-Regular.ttf", big // 2, "CHASE", int(WORD_H * 0.5)), w=pw)
    pad = int(WORD_H * 0.4)                    # room for the glow
    W, H = pw + 2 * pad, WORD_H + int(WORD_H * 0.23) + chase.shape[1] + 2 * pad
    cv = Canvas(W, H)
    x0, y0 = pad, pad
    ox = x0 + left.shape[0] + gap
    word = np.maximum(at((W, H), left, x0, y0), at((W, H), right, ox + oo.shape[0] + gap, y0))
    cv.glow(word, (0, 160, 255), WORD_H * 0.06, 0.45)
    cv.paint(word, vgrad((W, H), [(0, (255, 255, 255)), (0.4, (225, 235, 255)), (1, (150, 170, 220))]))

    # The O is the Phantom's hood: a red rim, nothing inside but the eyes
    ring = at((W, H), oo, ox, y0)
    inside = at((W, H), poly(oo.shape, ellipse(*oo.shape, 0.62)), ox, y0)
    cv.glow(ring, RED, WORD_H * 0.073, 0.9)
    cv.paint(inside, (6, 2, 12))
    cv.paint(ring, RED)
    u = WORD_H / 300                           # the eyes were drawn on a 300 px word
    ex, ey = ox + oo.shape[0] / 2, y0 + WORD_H * 0.52
    for side in (-1, 1):
        cx = ex + side * oo.shape[0] * 0.17
        pts = [(cx - 34 * u, ey - 10 * u), (cx + 34 * u, ey - (10 + side * 14) * u),
               (cx + 26 * u, ey + 14 * u), (cx - 26 * u, ey + (14 + side * 4) * u)]
        eye = poly((W, H), pts)
        cv.glow(eye, AMBER, 26 * u, 1.4)
        cv.paint(eye, AMBER)
        cv.paint(erode(eye, 6 * u), (255, 250, 210))

    cm = at((W, H), chase, x0, y0 + WORD_H + int(WORD_H * 0.23))
    cv.glow(cm, CYAN, WORD_H * 0.053, 0.7)
    cv.paint(cm, CYAN)
    return cv.surface()


def _main():
    surf = art()
    pygame.image.save(surf, str(OUT))
    print(f"wrote {OUT} ({surf.get_width()}x{surf.get_height()})")


if __name__ == "__main__":
    sys.exit(_main())
