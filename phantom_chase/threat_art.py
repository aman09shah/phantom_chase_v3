"""The Cyber Gun, the Heli Bomber and its bomb: pictures rendered from 3D models (tools/threats), cut to the screen's size once."""

import functools

import pygame

from phantom_chase import draw as d
from phantom_chase.paths import resource

SHEET_SS = 2                    # the pictures' pixels to one of the game's: the most a screen is drawn at
SHEETS = {'gun': (150, 134, 12), 'heli': (190, 110, 5), 'rotor': (190, 110, 6), 'bomb': (44, 44, 1), 'blast': (200, 170, 15)}      # name: (wide, high, frames)
BOMB_TURN = 6                   # degrees between two of the bomb's pictures


@functools.lru_cache(maxsize=None)
def _sheet(name):
    art = pygame.image.load(resource('assets', 'threats', name + '.png'))
    return art.convert_alpha() if pygame.display.get_surface() else art


@functools.lru_cache(maxsize=None)
def frame(name, i):
    """One picture, at the screen's scale.  Shared: do not draw on it."""
    w, h, _ = SHEETS[name]
    surf = d.surface((w, h), pygame.SRCALPHA)
    art = _sheet(name).subsurface((i * w * SHEET_SS, 0, w * SHEET_SS, h * SHEET_SS))
    pygame.transform.smoothscale(art, pygame.Surface.get_size(surf), surf)
    return surf


@functools.lru_cache(maxsize=None)
def _bomb(turn):
    return d.wrap(pygame.transform.rotozoom(frame('bomb', 0), -turn * BOMB_TURN, 1.0))


def part(name, k):
    """The picture *k* (0..1) of the way through *name*'s."""
    return frame(name, round(max(0.0, min(1.0, k)) * (SHEETS[name][2] - 1)))


def bomb(degrees):
    """The bomb, its nose that far down from level."""
    return _bomb(round(degrees / BOMB_TURN))


def blast(k):
    """The bomb's blast, *k* of the way through; its last third fades away."""
    n = SHEETS['blast'][2]
    return _blast(min(n - 1, int(k * n)))


@functools.lru_cache(maxsize=None)
def _blast(i):
    n, img = SHEETS['blast'][2], frame('blast', i)
    if i >= 2 * n // 3:
        img = img.copy()
        img.set_alpha(round(255 * (n - i) / (n - 2 * n // 3 + 1)))
    return img


def put(surface, img, x, y):
    """*img*, its middle at (x, y)."""
    w, h = img.get_size()
    d.blit(surface, img, (x - w / 2, y - h / 2))


def load():
    """Cut every picture now: they come in the middle of a run, which must not wait for them."""
    for name, (_, _, n) in SHEETS.items():
        for i in range(n):
            frame(name, i)


d.on_scale_change(frame.cache_clear)
d.on_scale_change(_bomb.cache_clear)
d.on_scale_change(_blast.cache_clear)
