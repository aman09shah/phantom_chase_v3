"""Render caches: fonts, text and glow surfaces built once and shared across frames."""

import functools
from collections import OrderedDict

import pygame

from phantom_chase import draw as d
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

_FONTS = OrderedDict()
_FONTS_MAX = 96          # sizes that animate frame by frame would otherwise pile up


def real_font(size):
    """The pygame font for a size in the game's coordinates, built once per size.

    It is built at the screen's scale, so its letters are drawn with every pixel
    the screen has; what it renders is therefore bigger than the size asked for,
    which is why nothing outside this module measures or draws with it directly.
    """
    font = _FONTS.get(size)
    if font is None:
        font = _FONTS[size] = pygame.font.Font(None, d.font_size(size))
        if len(_FONTS) > _FONTS_MAX:
            _FONTS.popitem(last=False)          # least recently used
    else:
        _FONTS.move_to_end(size)
    return font


_TEXT_CACHE = OrderedDict()
_TEXT_CACHE_MAX = 512


def text_surface(text, size, color, alpha=None):
    """Rendered text in the default font, cached by content, size, colour and alpha."""
    key = (text, size, color, alpha)
    surf = _TEXT_CACHE.get(key)
    if surf is None:
        surf = d.wrap(real_font(size).render(text, True, color))
        if alpha is not None:
            surf.set_alpha(alpha)
        _TEXT_CACHE[key] = surf
        if len(_TEXT_CACHE) > _TEXT_CACHE_MAX:
            _TEXT_CACHE.popitem(last=False)      # least recently used
    else:
        _TEXT_CACHE.move_to_end(key)
    return surf


class CachedFont:
    """A font that renders and measures in the game's coordinates.

    render() goes through the text cache (antialiased, no background, which is all
    the game draws) and size() answers in the game's coordinates, whatever the
    screen's scale is.  Everything in the game draws text through one of these.
    """

    def __init__(self, px):
        self.px = px

    def render(self, text, antialias=True, color=(255, 255, 255)):
        return text_surface(text, self.px, color)

    def size(self, text):
        w, h = real_font(self.px).size(text)
        return (round(w / d.scale), round(h / d.scale))

    def get_height(self):
        return round(real_font(self.px).get_height() / d.scale)


class SysFont:
    """A named system font that renders and measures in the game's coordinates.

    The boot screen wants a monospaced face rather than the game's own; like
    CachedFont it is built at the screen's scale and measures back down, so the
    code above it goes on working in 1280x720.
    """

    def __init__(self, name, px, bold=False):
        self.px, self.font = px, pygame.font.SysFont(name, d.font_size(px), bold=bold)

    def render(self, text, antialias=True, color=(255, 255, 255), background=None):
        args = (text, antialias, color) if background is None else (text, antialias, color, background)
        return d.wrap(self.font.render(*args))

    def size(self, text):
        w, h = self.font.size(text)
        return (round(w / d.scale), round(h / d.scale))

    def get_height(self):
        return round(self.font.get_height() / d.scale)


_SIZED_FONTS = OrderedDict()


def get_font(size):
    """A font for a size in the game's coordinates, built once per size."""
    font = _CACHED_FONTS.get(size)
    if font is None:
        font = _CACHED_FONTS[size] = CachedFont(size)
    return font


_CACHED_FONTS = OrderedDict()
_FONTS_MAX = 96          # sizes that animate frame by frame would otherwise pile up


def get_font_sized(size, keep=48):
    """Like get_font, for sizes that animate frame to frame: holds only the latest *keep*."""
    font = _SIZED_FONTS.get(size)
    if font is None:
        font = _SIZED_FONTS[size] = CachedFont(size)
        if len(_SIZED_FONTS) > keep:
            _SIZED_FONTS.popitem(last=False)
    else:
        _SIZED_FONTS.move_to_end(size)
    return font


@functools.lru_cache(maxsize=512)
def glow_circle(box, radius, rgba):
    """A transparent box x box surface with a filled RGBA circle at its centre."""
    surf = d.surface((box, box), pygame.SRCALPHA)
    d.circle(surf, rgba, (box / 2, box / 2), radius)
    return surf


@functools.lru_cache(maxsize=256)
def alpha_rect(width, height, rgba, border_radius=0):
    """A transparent surface filled with an RGBA (optionally rounded) rectangle."""
    surf = d.surface((width, height), pygame.SRCALPHA)
    d.rect(surf, rgba, (0, 0, width, height), border_radius=border_radius)
    return surf


BEAM_STEPS = 10                 # brightnesses a launch beam is cached at


@functools.lru_cache(maxsize=16)
def launch_beam(width, height, rgb, step):
    """A shaft of light: widest and brightest along its bottom edge, fading out upwards.

    Anchor the surface's bottom where the light comes from -- the pad's face, the
    road under a vent -- and it reads as a beam leaving it.

    Blitted with BLEND_RGB_ADD, so it adds light instead of tinting what is behind
    it -- laid over the dark city with ordinary blending it read as a stained
    building rather than a beam.  That ignores a surface's own alpha, so each
    brightness is its own surface, cached at BEAM_STEPS of them.
    """
    surf = d.surface((width, height), pygame.SRCALPHA)
    strength = step / BEAM_STEPS
    for y in range(0, height, 2):
        up = y / height                 # 0 at the foot of the beam, 1 at its head
        taper = int(width * (1.0 - 0.5 * up) / 2)
        lit = (1.0 - up) ** 2 * strength
        d.rect(surf, tuple(int(c * lit) for c in rgb) + (255,),
               (width // 2 - taper, height - y - 2, taper * 2, 2))
    return surf


@functools.lru_cache(maxsize=24)
def edge_glow(width, height, rgb, alpha):
    """A band fading inward from the left edge, built once per strength."""
    surf = d.surface((width, height), pygame.SRCALPHA)
    for x in range(width):
        step = int(alpha * (1 - x / width) ** 2)
        if step > 0:
            d.rect(surf, (*rgb, step), (x, 0, 1, height))
    return surf


@functools.lru_cache(maxsize=64)
def alpha_ellipse(width, height, rgba):
    """A transparent surface filled with an RGBA ellipse."""
    surf = d.surface((width, height), pygame.SRCALPHA)
    d.ellipse(surf, rgba, (0, 0, width, height))
    return surf


@functools.lru_cache(maxsize=64)
def sun_glow(sun_r, outer_alpha, inner_alpha):
    """The sun's two-ring halo."""
    surf = d.surface((sun_r * 4, sun_r * 4), pygame.SRCALPHA)
    d.circle(surf, (255, 220, 100, outer_alpha), (sun_r * 2, sun_r * 2), sun_r * 2)
    d.circle(surf, (255, 240, 150, inner_alpha), (sun_r * 2, sun_r * 2), sun_r)
    return surf


@functools.lru_cache(maxsize=64)
def section_bar(width, height, rgb):
    """The guide's tinted section header with its accent edge."""
    surf = d.surface((width, height), pygame.SRCALPHA)
    d.rect(surf, (*rgb, 25), (0, 0, width, height), border_radius=4)
    d.rect(surf, (*rgb, 180), (0, 0, 4, height))
    return surf


_DIM = {}


def clear_caches():
    """Throw away every font and surface built at the old render scale."""
    _FONTS.clear()
    _TEXT_CACHE.clear()
    _SIZED_FONTS.clear()
    _CACHED_FONTS.clear()
    _DIM.clear()
    for cached in (glow_circle, alpha_rect, edge_glow, alpha_ellipse, sun_glow, section_bar,
                   launch_beam):
        cached.cache_clear()


d.on_scale_change(clear_caches)


def dim_overlay(alpha):
    """A shared black full-screen layer at *alpha*, instead of a new 1280x720 surface each frame."""
    surf = _DIM.get('surface')
    if surf is None:
        surf = _DIM['surface'] = d.surface((WIDTH, HEIGHT))
    surf.set_alpha(alpha)
    return surf
