"""Render caches: fonts, text and glow surfaces built once and shared across frames."""

import functools
from collections import OrderedDict

import pygame

from phantom_chase.screen import HEIGHT, WIDTH

# ============================================================================
# RENDER CACHES
# ============================================================================
# Draw code runs 60 times a second. Building a font reads its file from disk and
# every new surface allocates memory, so anything that looks the same from one
# frame to the next is built once and reused. The browser build runs Python
# compiled to WebAssembly, several times slower than native, which is where this
# matters most. Cached surfaces are shared: never draw on, or set_alpha on, one
# returned from here.

_FONTS = {}


def get_font(size):
    """pygame.font.Font(None, size), built once per size."""
    font = _FONTS.get(size)
    if font is None:
        font = _FONTS[size] = pygame.font.Font(None, size)
    return font


_TEXT_CACHE = OrderedDict()
_TEXT_CACHE_MAX = 512


def text_surface(text, size, color, alpha=None):
    """Rendered text in the default font, cached by content, size, colour and alpha."""
    key = (text, size, color, alpha)
    surf = _TEXT_CACHE.get(key)
    if surf is None:
        surf = get_font(size).render(text, True, color)
        if alpha is not None:
            surf.set_alpha(alpha)
        _TEXT_CACHE[key] = surf
        if len(_TEXT_CACHE) > _TEXT_CACHE_MAX:
            _TEXT_CACHE.popitem(last=False)      # least recently used
    else:
        _TEXT_CACHE.move_to_end(key)
    return surf


class CachedFont:
    """A stand-in for a default-font Font whose render() goes through text_surface.

    For antialiased text with no background, which is all the guide draws.
    """

    def __init__(self, px):
        self.px = px

    def render(self, text, antialias, color):
        return text_surface(text, self.px, color)


_SIZED_FONTS = OrderedDict()


def get_font_sized(size, keep=48):
    """Like get_font, for sizes that animate frame to frame: holds only the latest *keep*."""
    font = _SIZED_FONTS.get(size)
    if font is None:
        font = _SIZED_FONTS[size] = pygame.font.Font(None, size)
        if len(_SIZED_FONTS) > keep:
            _SIZED_FONTS.popitem(last=False)
    else:
        _SIZED_FONTS.move_to_end(size)
    return font


@functools.lru_cache(maxsize=512)
def glow_circle(box, radius, rgba):
    """A transparent box x box surface with a filled RGBA circle at its centre."""
    surf = pygame.Surface((box, box), pygame.SRCALPHA)
    pygame.draw.circle(surf, rgba, (box // 2, box // 2), radius)
    return surf


@functools.lru_cache(maxsize=256)
def alpha_rect(width, height, rgba, border_radius=0):
    """A transparent surface filled with an RGBA (optionally rounded) rectangle."""
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surf, rgba, (0, 0, width, height), border_radius=border_radius)
    return surf


@functools.lru_cache(maxsize=24)
def edge_glow(width, height, rgb, alpha):
    """A band fading inward from the left edge, built once per strength."""
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    for x in range(width):
        step = int(alpha * (1 - x / width) ** 2)
        if step > 0:
            pygame.draw.line(surf, (*rgb, step), (x, 0), (x, height))
    return surf


@functools.lru_cache(maxsize=64)
def alpha_ellipse(width, height, rgba):
    """A transparent surface filled with an RGBA ellipse."""
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.ellipse(surf, rgba, (0, 0, width, height))
    return surf


@functools.lru_cache(maxsize=64)
def sun_glow(sun_r, outer_alpha, inner_alpha):
    """The sun's two-ring halo."""
    surf = pygame.Surface((sun_r * 4, sun_r * 4), pygame.SRCALPHA)
    pygame.draw.circle(surf, (255, 220, 100, outer_alpha), (sun_r * 2, sun_r * 2), sun_r * 2)
    pygame.draw.circle(surf, (255, 240, 150, inner_alpha), (sun_r * 2, sun_r * 2), sun_r)
    return surf


@functools.lru_cache(maxsize=64)
def section_bar(width, height, rgb):
    """The guide's tinted section header with its accent edge."""
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.rect(surf, (*rgb, 25), (0, 0, width, height), border_radius=4)
    pygame.draw.line(surf, (*rgb, 180), (0, 0), (0, height), 4)
    return surf


_DIM = {}


def dim_overlay(alpha):
    """A shared black full-screen layer at *alpha*, instead of a new 1280x720 surface each frame."""
    surf = _DIM.get('surface')
    if surf is None:
        surf = _DIM['surface'] = pygame.Surface((WIDTH, HEIGHT))
    surf.set_alpha(alpha)
    return surf
