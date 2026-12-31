"""Render caches: fonts, text and glow surfaces built once and shared across frames."""

import functools
from collections import OrderedDict

import numpy as np
import pygame

from phantom_chase import draw as d
from phantom_chase import paths
from phantom_chase.screen import HEIGHT, WIDTH

# ============================================================================
# RENDER CACHES
# ============================================================================
# Draw code runs 60 times a second. Building a font reads its file from disk and
# every new surface allocates memory, so anything that looks the same from one
# frame to the next is built once and reused. This is what keeps the frame budget
# on a slow machine. Cached surfaces are shared: never draw on, or set_alpha on,
# one returned from here.

_FONTS = OrderedDict()
_FONTS_MAX = 96          # sizes that animate frame by frame would otherwise pile up

# The game's type, bundled in assets/fonts under the SIL Open Font License.  It was
# pygame's default face, which is what every quickly made pygame game looks like.
FACES = {'display': 'ChakraPetch-Bold.ttf',       # titles, banners, the big numbers
         'text': 'ChakraPetch-SemiBold.ttf',      # everything else
         'label': 'SairaSemiCondensed-SemiBold.ttf',   # labels and small print (Aman chose it, 24 Nov)
         'menu': 'Audiowide-Regular.ttf'}         # menu rows and screen headings: the title's own face
DISPLAY_FROM_PX = 40     # a size this large or larger is a title, and set in the display weight
_FACE_SCALE = {}


def _cap_height(font):
    return font.render("HXE", True, (255, 255, 255)).get_bounding_rect().h


def _face_scale(face):
    """How much smaller *face* is set than the size asked for, so its capitals stand as
    tall as the default face's did: every layout in the game was drawn against that one."""
    scale = _FACE_SCALE.get(face)
    if scale is None:
        probe = 80
        ours = pygame.font.Font(paths.resource('assets', 'fonts', FACES[face]), probe)
        scale = _FACE_SCALE[face] = _cap_height(pygame.font.Font(None, probe)) / _cap_height(ours)
    return scale


def _face_font(face, px):
    """*face* at what renders as *px* of the default face, in real pixels."""
    return pygame.font.Font(paths.resource('assets', 'fonts', FACES[face]),
                            max(1, round(px * _face_scale(face))))


_TRIM = {}


def _cap_top(font):
    return font.render("HXE", True, (255, 255, 255)).get_bounding_rect().y


def top_trim(size, face=None):
    """Real pixels to cut from the top of text at *size* (in *face*, if not the size's own).

    Chakra Petch stands its capitals lower in its line than the default face did, so
    every label that a layout centres or stacks came out a few pixels low; cut, the
    capitals start where they always started.  Descenders are left alone.
    """
    key = size if face is None else (face, size)
    trim = _TRIM.get(key)
    if trim is None:
        px = d.font_size(size)
        trim = _TRIM[key] = max(0, _cap_top(real_font(size, face)) - _cap_top(pygame.font.Font(None, px)))
    return trim


def real_font(size, face=None):
    """The pygame font for a size in the game's coordinates, built once per size.

    *face* is one of FACES; left out, the size picks it (display for a title, text for the rest).

    It is built at the screen's scale, so its letters are drawn with every pixel
    the screen has; what it renders is therefore bigger than the size asked for,
    which is why nothing outside this module measures or draws with it directly.
    """
    key = size if face is None else (face, size)
    font = _FONTS.get(key)
    if font is None:
        face = face or ('display' if size >= DISPLAY_FROM_PX else 'text')
        font = _FONTS[key] = _face_font(face, d.font_size(size))
        if len(_FONTS) > _FONTS_MAX:
            _FONTS.popitem(last=False)          # least recently used
    else:
        _FONTS.move_to_end(key)
    return font


_TEXT_CACHE = OrderedDict()
_TEXT_CACHE_MAX = 512


def text_surface(text, size, color, alpha=None, face=None):
    """Rendered text, cached by content, size, colour, alpha and face (see real_font)."""
    key = (text, size, color, alpha, face)
    surf = _TEXT_CACHE.get(key)
    if surf is None:
        raw, trim = real_font(size, face).render(text, True, color), top_trim(size, face)
        if trim:
            w, h = raw.get_size()
            raw = raw.subsurface((0, trim, w, h - trim)).copy()
        surf = d.wrap(raw)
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

    def __init__(self, px, face=None):
        self.px, self.face = px, face

    def render(self, text, antialias=True, color=(255, 255, 255)):
        return text_surface(text, self.px, color, face=self.face)

    def size(self, text):
        w, h = real_font(self.px, self.face).size(text)
        return (round(w / d.scale), round((h - top_trim(self.px, self.face)) / d.scale))

    def get_height(self):
        return round((real_font(self.px, self.face).get_height() - top_trim(self.px, self.face)) / d.scale)


# Labels are set this much larger than the size asked for: Share Tech Mono at the sizes the
# layouts asked for was thin and hard to read, and Aman asked for the new face larger as well.
LABEL_SCALE = 1.2


class LabelFont:
    """The labels' face (Saira Semi Condensed), rendering and measuring in the game's coordinates.

    The cards' captions, the key strips, the chart's axes and the intro's HUD.  This was Share Tech
    Mono, a terminal's voice that Aman found thin and illegible; like CachedFont it is built at the
    screen's scale and measures back down, so the code above it goes on working in 1280x720.
    """

    def __init__(self, px):
        self.px, self.font = px, _face_font('label', d.font_size(px * LABEL_SCALE))

    def render(self, text, antialias=True, color=(255, 255, 255), background=None):
        args = (text, antialias, color) if background is None else (text, antialias, color, background)
        return d.wrap(self.font.render(*args))

    def size(self, text):
        w, h = self.font.size(text)
        return (round(w / d.scale), round(h / d.scale))

    def get_height(self):
        return round(self.font.get_height() / d.scale)


_SIZED_FONTS = OrderedDict()


def get_font(size, face=None):
    """A font for a size in the game's coordinates, built once per size (and face)."""
    key = size if face is None else (face, size)
    font = _CACHED_FONTS.get(key)
    if font is None:
        font = _CACHED_FONTS[key] = CachedFont(size, face)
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
def soft_circle(radius, rgba):
    """A light: *rgba* at its middle, gone at *radius*.  Its corner is at (-radius, -radius) from it."""
    surf = d.surface((2 * radius, 2 * radius), pygame.SRCALPHA)
    w, h = pygame.Surface.get_size(surf)
    x, y = np.ogrid[:w, :h]
    far = np.hypot((x + 0.5) * 2 / w - 1, (y + 0.5) * 2 / h - 1)
    pygame.Surface.fill(surf, (*rgba[:3], 0))
    alpha = pygame.surfarray.pixels_alpha(surf)
    alpha[:] = rgba[3] * np.clip(1 - far, 0, 1) ** 1.7
    del alpha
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
    for cached in (glow_circle, soft_circle, alpha_rect, edge_glow, alpha_ellipse, section_bar,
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
