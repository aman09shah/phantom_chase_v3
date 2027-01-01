"""The runners and the Phantom that can be worn in place of the originals: figures from sheets of frames, and their colours.

The sheets (assets/characters, drawn by tools/characters/bake.py) hold palette numbers and not
colours.  Each number is one stuff -- cloth, hood or hair, scarf, skin, metal -- at one brightness,
so a colour is a palette over the same frames, and so is a state the game must show on them: a
shield, a rage, a ghost.

A frame is a Canvas of a fixed size with the feet at a fixed place on it (ANCHOR), whatever the
figure is doing, so a caller puts it down without knowing which frame it got.
"""

import functools
import json
import math

import numpy as np
import pygame

from phantom_chase import draw as d
from phantom_chase.paths import resource

ART = 1.5                       # the sheets' pixels to one of the game's: a 1080p screen's, one to one

# What a stuff is dyed: brightness 0..1 along these.  A stuff left out keeps the sheet's own colours.
WHITE_R = ((104, 108, 158), (208, 212, 240), (246, 247, 255), (255, 255, 255))
PALE = ((60, 62, 100), (178, 180, 220), (250, 250, 255))
OLIVE = ((16, 18, 8), (52, 58, 26), (104, 112, 48), (158, 164, 84))
OLIVE_SCARF = ((40, 40, 10), (124, 118, 34), (188, 178, 66), (232, 222, 128))
DARK_RED = ((34, 4, 14), (112, 14, 34), (182, 34, 54), (232, 92, 96))
RED = ((44, 2, 12), (160, 8, 28), (240, 28, 48), (255, 128, 118))
CYAN = ((2, 26, 54), (4, 92, 148), (18, 186, 232), (170, 250, 255))
BLUE_BLACK = ((6, 10, 26), (18, 38, 82), (44, 96, 160), (130, 210, 240))
SKIN = ((62, 30, 40), (150, 92, 84), (222, 164, 136), (246, 206, 176))
ICE = ((16, 30, 66), (62, 108, 176), (128, 188, 244), (222, 244, 255))
SLATE = ((6, 10, 24), (20, 32, 62), (50, 74, 124), (112, 144, 200))
EMBER = ((40, 0, 6), (168, 10, 20), (248, 48, 40), (255, 150, 96))
CHAR = ((10, 2, 6), (38, 6, 14), (84, 14, 26), (150, 36, 44))

RUNNER_COLOURS = {
    'default': {},
    'white_ops': {'hood': WHITE_R, 'scarf': PALE, 'accent': PALE, 'rim': ((150, 154, 220), (236, 238, 255))},
    'urban': {'scarf': DARK_RED, 'accent': DARK_RED, 'rim': ((96, 20, 40), (214, 70, 86))},
    'forest': {'hood': OLIVE, 'cloth': OLIVE, 'scarf': OLIVE_SCARF, 'accent': OLIVE_SCARF,
               'rim': ((92, 98, 34), (206, 204, 110))},
    'neo': {'hood': BLUE_BLACK, 'scarf': CYAN, 'accent': CYAN, 'eye': CYAN, 'rim': ((8, 110, 170), (110, 232, 255))},
    'rebel': {'scarf': RED, 'accent': RED, 'eye': RED, 'rim': ((150, 10, 34), (255, 78, 84))},
}
PHANTOM_COLOURS = {
    'default': {},
    'wraith': {'hood': SLATE, 'cloth': SLATE, 'scarf': ICE, 'accent': ICE, 'eye': ICE, 'metal': ICE, 'rim': ((70, 120, 200), (178, 220, 255))},
    'corrupted': {'hood': CHAR, 'cloth': CHAR, 'scarf': EMBER, 'accent': EMBER, 'eye': EMBER, 'rim': ((190, 10, 26), (255, 84, 70))},
    'overclocked': {'eye': ((2, 60, 80), (20, 220, 240), (230, 255, 255))},
}
# The Phantom's states: what is dyed over whatever colour it is worn in
STATES = {
    'rage': {'hood': ((4, 6, 40), (16, 26, 130), (40, 70, 230)), 'cloth': ((4, 6, 40), (16, 26, 130), (40, 70, 230)),
             'scarf': ((6, 10, 90), (24, 60, 255), (150, 225, 255)), 'accent': ((24, 60, 255), (150, 225, 255)),
             'eye': ((40, 120, 255), (210, 245, 255)), 'rim': ((60, 110, 255), (170, 225, 255))},
    'rage_low': {'hood': ((4, 6, 34), (12, 20, 90), (30, 50, 170)), 'cloth': ((4, 6, 34), (12, 20, 90), (30, 50, 170)),
                 'scarf': ((6, 8, 70), (18, 40, 190), (90, 160, 255)), 'accent': ((18, 40, 190), (90, 160, 255)),
                 'eye': ((40, 120, 255), (210, 245, 255)), 'rim': ((40, 70, 230), (90, 150, 255))},
    'stunned': dict.fromkeys(('hood', 'cloth', 'accent', 'metal', 'leather'), ((18, 18, 24), (74, 74, 84), (150, 150, 162)))
    | {'scarf': ((40, 40, 48), (112, 112, 124), (188, 188, 200)), 'eye': ((60, 60, 70), (170, 170, 180)), 'rim': ((120, 120, 132), (205, 205, 215))},
    'afraid': {'hood': ((10, 24, 84), (40, 84, 200), (120, 170, 255)), 'cloth': ((10, 24, 84), (40, 84, 200), (120, 170, 255)),
               'scarf': ((40, 90, 210), (120, 180, 255), (225, 242, 255)), 'accent': ((120, 180, 255), (225, 242, 255)),
               'eye': ((200, 220, 255), (255, 255, 255)), 'rim': ((170, 205, 255), (240, 248, 255))},
    'shadow': {'hood': ((6, 2, 12), (26, 10, 44), (54, 26, 86)), 'scarf': ((14, 4, 26), (52, 20, 84), (104, 52, 156))},
    'hot': 'flat', 'overload': 'flat',
}
FLAT = {'hot': ((120, 190, 230), (255, 255, 255)), 'overload': ((200, 20, 170), (255, 150, 245))}
TINTED = ('scarf', 'accent', 'rim', 'eye')      # what a shield, a boost or a seat's colour in VERSUS is seen on
# States that show only some of it: how much of each stuff, over the ghost's own alpha
PARTLY = {'veil': (0.25, {'rim': 1.0, 'eye': 1.0, 'scarf': 0.42, 'ink': 0.12})}     # stealthed: its edge and its eye


def _ramp(stops, k):
    x = max(0.0, min(1.0, k)) * (len(stops) - 1)
    i = min(int(x), len(stops) - 2)
    return tuple(a + (b - a) * (x - i) for a, b in zip(stops[i], stops[i + 1], strict=True))


class _Sheet:
    def __init__(self, who):
        with open(resource('assets', 'characters', who + '.json'), encoding='utf-8') as f:
            self.info = json.load(f)
        self.box = self.info['box']
        self.moves = self.info['moves']
        self.who = who
        self._px = {}

    def pixels(self, big):
        if big not in self._px:
            art = pygame.image.load(resource('assets', 'characters', self.who + ('_big' if big else '') + '.png'))
            self._px[big] = pygame.surfarray.array2d(art).T.astype(np.uint8)
        return self._px[big]

    def numbers(self, move, i, big):
        """The palette numbers of one frame, on its whole box."""
        k = 2 if big else 1
        at = (self.info['big'][move] if big else self.moves[move][0]) + i
        x, y, w, h, left, top = self.info['big_frames' if big else 'frames'][at]
        out = np.zeros((self.box[1] * k, self.box[0] * k), np.uint8)
        out[top:top + h, left:left + w] = self.pixels(big)[y:y + h, x:x + w]
        return out


class _Drawn:
    """The hooded runner drawn in the game's own style (tools/characters/drawn.py): a sheet to a colour, and
    one of where its scarf and its light are, which is what a shield or a seat's colour is seen on."""

    def __init__(self):
        with open(resource('assets', 'characters', 'drawn.json'), encoding='utf-8') as f:
            self.info = json.load(f)
        self.box, self.moves = self.info['box'], self.info['moves']

    @functools.lru_cache(maxsize=8)     # noqa: B019 -- there is one of these, for good
    def art(self, colour):
        return pygame.image.load(resource('assets', 'characters', f'drawn_{colour}.png'))

    def cell(self, colour, move, i, tint, ghost):
        """One frame on its whole box, at the sheets' size."""
        x, y, w, h, left, top = self.info['frames'][self.moves[move][0] + i]
        cell = pygame.Surface(self.box, pygame.SRCALPHA)
        cell.blit(self.art(colour), (left, top), (x, y, w, h))
        if tint:
            rgb, much = tint
            over = pygame.surfarray.array3d(pygame.Surface.subsurface(self.art('mask'), (x, y, w, h))).astype(float) / 255 * much
            px = pygame.surfarray.pixels3d(cell)
            part = px[left:left + w, top:top + h]
            part[:] = part * (1 - over) + np.array(rgb) * (part.max(axis=2, keepdims=True) / 255) * over     # as light and as dark as it was
            del px, part
        if ghost:
            cell.fill((255, 255, 255, ghost), special_flags=pygame.BLEND_RGBA_MULT)
        return cell


@functools.lru_cache(maxsize=None)
def sheet(who):
    return _Drawn() if who == 'drawn' else _Sheet(who)


def sheet_name(figure, colour):
    """Whose frames a look uses: FOREST is worn with a hood up, by the runner who has none."""
    return 'cowl' if (figure, colour) == ('hair', 'forest') else figure


@functools.lru_cache(maxsize=256)
def palette(who, colour, state=None, tint=None, ghost=0):
    """The colour of every palette number, RGBA, for a look.  *tint*: ((r, g, b), how far 0..1)."""
    info = sheet(who).info
    out = np.zeros((256, 4), np.uint8)
    n = len(info['palette'])
    out[1:n, :3] = info['palette'][1:]
    out[1:n, 3] = 255
    dyes = dict((PHANTOM_COLOURS if who == 'phantom' else RUNNER_COLOURS)[colour])
    if who == 'cowl':                       # the face under this hood is a face, not a mask
        dyes |= {'mask': SKIN, 'eye': ((20, 12, 24), (52, 34, 44))}
    if state in STATES:
        dyes |= dict.fromkeys(info['stuff'], FLAT[state]) if STATES[state] == 'flat' else STATES[state]
    for stuff, (first, shades) in info['stuff'].items():
        for j in range(shades):
            k = j / max(1, shades - 1)
            c = _ramp(dyes[stuff], k) if stuff in dyes else out[first + j, :3]
            if tint and stuff in TINTED:
                rgb, much = tint
                dyed = _ramp((tuple(v * 0.22 for v in rgb), rgb, tuple(v + (255 - v) * 0.6 for v in rgb)), k)
                c = tuple(a + (b - a) * much for a, b in zip(c, dyed, strict=True))
            out[first + j, :3] = c
            rest, some = PARTLY.get(state, (1.0, {}))
            out[first + j, 3] = int((ghost or 255) * some.get(stuff, rest))
    return out


def _glitch(rgba, seed):
    """OVERCLOCKED: slices of it out of step, and bars of its cyan where they tore."""
    h, w = rgba.shape[:2]
    rng = np.random.default_rng(seed)
    ys = np.nonzero(rgba[..., 3].any(1))[0]
    if not len(ys):
        return rgba
    unit = max(1, h // 186)
    for n in range(8):
        y, tall, off = int(rng.integers(ys[0], ys[-1])), int(rng.integers(3, 8)) * unit, (int(rng.integers(4, 12)) if n < 4 else 0) * unit * (1 if rng.random() < .5 else -1)
        rgba[y:y + tall] = np.roll(rgba[y:y + tall], off, 1)
        row = np.nonzero(rgba[min(h - 1, y + tall // 2), :, 3])[0]
        if len(row):
            x = int(row[0] if rng.random() < .6 else row[-1]) - 6 * unit
            wide = int(rng.integers(10, 34)) * unit
            x = max(0, min(w - wide, x))
            rgba[y:y + max(1, tall // 3), x:x + wide] = (40, 235, 250, 255) if rng.random() < .75 else (255, 60, 230, 255)
    return rgba


@functools.lru_cache(maxsize=384)         # 60 MB at the most; one made again costs under a millisecond
def frame(who, colour, move, i, state=None, tint=None, ghost=0, flip=False, size=1.0):
    """One frame, *size* times the size it is played at.  Shared: do not draw on it."""
    s = sheet(who)
    if who == 'drawn':
        cell, k = s.cell(colour, move, i, tint, ghost), size / s.info['art']
        out = d.surface((s.box[0] * k, s.box[1] * k), pygame.SRCALPHA)
        pygame.Surface.blit(out, pygame.transform.smoothscale(pygame.transform.flip(cell, flip, False), pygame.Surface.get_size(out)), (0, 0))
        return out
    want = size * d.scale / ART
    big = want > 1.3 and move in s.info['big']
    rgba = palette(who, colour, state, tint, ghost)[s.numbers(move, i, big)]
    if colour == 'overclocked' and state in (None, 'shadow') and not ghost:
        rgba = _glitch(rgba, i // 2 * 31 + s.moves[move][0])
    h, w = rgba.shape[:2]
    art = pygame.image.frombuffer(rgba.tobytes(), (w, h), 'RGBA')
    if flip:
        art = pygame.transform.flip(art, True, False)
    out = d.surface((s.box[0] / ART * size, s.box[1] / ART * size), pygame.SRCALPHA)
    real = pygame.Surface.get_size(out)
    if real != (w, h):
        up = math.ceil(real[0] / w - 0.02)
        if up > 1:                          # larger: whole pixels first, so they stay square and sharp
            art = pygame.transform.scale(art, (w * up, h * up))
        art = pygame.transform.smoothscale(art, real)
    pygame.Surface.blit(out, art, (0, 0))
    return out


def count(who, move):
    return sheet(who).moves[move][1]


def loop(who, move, phase):
    """The frame *phase* (in cycles) into a move that goes round."""
    n = count(who, move)
    return int((phase % 1.0) * n) % n


def through(who, move, k):
    """The frame *k* (0..1) of the way through a move that ends."""
    n = count(who, move)
    return max(0, min(n - 1, round(k * (n - 1))))


def anchor(who, size=1.0, flip=False):
    """Where the feet are on a frame, in the game's coordinates."""
    w, _h, x, y = sheet(who).box
    return ((w - x if flip else x) / ART * size, y / ART * size)


def eye(who, move, i):
    """Where the eye burns, from the feet; None where it cannot be seen."""
    s = sheet(who)
    at = s.info['eyes'][s.moves[move][0] + i]
    return at and (at[0] / ART, at[1] / ART)


def clear_caches():
    frame.cache_clear()


d.on_scale_change(clear_caches)
