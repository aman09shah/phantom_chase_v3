"""Drawing at the screen's own resolution, in the game's coordinates.

The game is written on a 1280x720 screen: every position, size and layout in the
code is in those coordinates, and so is the simulation.  A 1080p screen is one
and a half times that, and stretching a finished 720p picture up to it can only
guess at the pixels in between -- text and thin neon lines go soft or ragged.

So the picture is drawn at the screen's real size from the start.  Every drawing
call goes through this module, which multiplies what it is given by the render
scale; surfaces hold real pixels but report their size in the game's coordinates
(see Canvas), so the layout code above keeps working in 1280x720 and never has
to know.  Fonts and sprites are built at the scale too, which is where the
sharpness actually comes from.

The scale is fixed once, before anything is drawn or cached: see set_scale.
At a scale of 1 every call here is the plain pygame one.
"""

import contextlib
import functools
import math

import pygame

scale = 1.0
growth = 1.0                    # how many times its size what is being drawn is (grown)
_onto, _shift = None, (0.0, 0.0)


_rebuilders = []


def on_scale_change(clear):
    """Register something that holds art built at the scale, to be thrown away if it changes."""
    _rebuilders.append(clear)


def set_scale(value):
    """Set the render scale.  Called once at startup, before any art is built.

    Anything already built at the old scale is thrown away, because art of one
    size laid out at another is the bug this guards against: the screen keeps its
    1280x720 layout while every letter comes out half again too big.
    """
    global scale
    if float(value) == scale:
        return
    scale = float(value)
    for clear in _rebuilders:
        clear()


@contextlib.contextmanager
def grown(surf, k, about):
    """Draw what follows onto *surf* *k* times its size, about the point *about* (a body's feet), which stays where it is.

    Everything in it grows together -- the figure, its glows, its lines and how far apart they are -- and is built at
    the size it is shown at, so it is as sharp as the rest.  A surface made inside it is for inside it.  One inside
    another counts from the game's own size, not from the other's: grown(surf, 1, ...) is as if there were none.
    """
    global scale, growth, _onto, _shift
    was = scale, growth, _onto, _shift
    base = scale / growth
    scale, growth, _onto = base * k, k, surf
    _shift = about[0] * base * (1 - k), about[1] * base * (1 - k)
    try:
        yield
    finally:
        scale, growth, _onto, _shift = was


def cached(maxsize):
    """functools.lru_cache for art: what is built at one scale is not handed out at another (grown)."""
    def keep(build):
        @functools.lru_cache(maxsize=maxsize)
        def at(_scale, *args, **kwargs):
            return build(*args, **kwargs)

        @functools.wraps(build)
        def get(*args, **kwargs):
            return at(scale, *args, **kwargs)
        get.cache_clear, get.cache_info = at.cache_clear, at.cache_info
        return get
    return keep


def px(v):
    """A length in the game's coordinates, in real pixels."""
    return round(v * scale)


def thickness(w):
    """A line width: never thinned away to nothing, and 0 (filled) stays 0."""
    return w if w <= 0 else max(1, round(w * scale))


def pt(p, surf=None):
    """A point in real pixels: *surf*'s, if it is the one being drawn onto grown."""
    if _onto is not None and surf is _onto:
        return (round(p[0] * scale + _shift[0]), round(p[1] * scale + _shift[1]))
    return (round(p[0] * scale), round(p[1] * scale))


def pts(seq, surf=None):
    return [pt(p, surf) for p in seq]


def area(r, surf=None):
    """A rect or 4-tuple in real pixels: *surf*'s, if it is the one being drawn onto grown."""
    if r is None:
        return None
    x, y, w, h = r
    if _onto is not None and surf is _onto:
        return pygame.Rect(round(x * scale + _shift[0]), round(y * scale + _shift[1]), round(w * scale), round(h * scale))
    return pygame.Rect(round(x * scale), round(y * scale), round(w * scale), round(h * scale))


class Canvas(pygame.Surface):
    """A surface of real pixels that measures itself in the game's coordinates.

    So `surf.get_width()`, `get_size()` and `get_rect()` answer in the 1280x720
    the layout code is written in, while the pixels underneath are however many
    the screen has.  Copies, conversions and subsurfaces come back as Canvases too.
    """

    def __new__(cls, size, flags=0, depth=32):
        return super().__new__(cls, (px(size[0]), px(size[1])), flags, depth)

    def __init__(self, size, flags=0, depth=32):
        super().__init__((px(size[0]), px(size[1])), flags, depth)

    def _logical(self):
        w, h = pygame.Surface.get_size(self)
        return (round(w / scale), round(h / scale))

    def get_width(self):
        return self._logical()[0]

    def get_height(self):
        return self._logical()[1]

    def get_size(self):
        return self._logical()

    def get_rect(self, **kwargs):
        rect = pygame.Rect((0, 0), self._logical())
        for key, value in kwargs.items():
            setattr(rect, key, value)
        return rect

    def get_bounding_rect(self, min_alpha=1):
        return unscale(pygame.Surface.get_bounding_rect(self, min_alpha))

    def get_clip(self):
        return unscale(pygame.Surface.get_clip(self))


def unscale(rect):
    """A rect of real pixels, back in the game's coordinates."""
    return pygame.Rect(round(rect.x / scale), round(rect.y / scale),
                       round(rect.width / scale), round(rect.height / scale))


def surface(size, flags=0, depth=32):
    """A drawing surface the size of that many game coordinates."""
    return Canvas(size, flags, depth)


def wrap(surf):
    """The same picture as a Canvas: for surfaces pygame itself made, such as rendered text."""
    w, h = pygame.Surface.get_size(surf)
    out = Canvas((w / scale, h / scale), pygame.SRCALPHA)
    pygame.Surface.fill(out, (0, 0, 0, 0))
    pygame.Surface.blit(out, surf, (0, 0))
    return out


def blit(dest, src, pos=(0, 0), src_area=None, special_flags=0):
    """Blit *src* (already at scale) onto *dest* at a position in game coordinates."""
    where = pt(pos, dest) if not isinstance(pos, pygame.Rect) else area(pos, dest)
    return pygame.Surface.blit(dest, src, where, area(src_area) if src_area is not None else None,
                               special_flags)


def fill(dest, colour, rect=None, special_flags=0):
    return pygame.Surface.fill(dest, colour, area(rect, dest), special_flags)


def set_clip(dest, rect):
    return pygame.Surface.set_clip(dest, area(rect, dest))


def subsurface(src, rect):
    return pygame.Surface.subsurface(src, area(rect))


def scroll(dest, dx=0, dy=0):
    return pygame.Surface.scroll(dest, px(dx), px(dy))


# ---- the drawing primitives, each in the game's coordinates -------------------------------

def rect(surf, colour, r, width=0, border_radius=-1, **corners):
    if border_radius > 0:
        border_radius = px(border_radius)
    radii = {k: px(v) if v > 0 else v for k, v in corners.items()}
    return pygame.draw.rect(surf, colour, area(r, surf), thickness(width), border_radius, **radii)


def circle(surf, colour, centre, radius, width=0, **kwargs):
    return pygame.draw.circle(surf, colour, pt(centre, surf), max(1, px(radius)), thickness(width), **kwargs)


def ellipse(surf, colour, r, width=0):
    return pygame.draw.ellipse(surf, colour, area(r, surf), thickness(width))


def line(surf, colour, start, end, width=1):
    return pygame.draw.line(surf, colour, pt(start, surf), pt(end, surf), thickness(width))


def lines(surf, colour, closed, points, width=1):
    return pygame.draw.lines(surf, colour, closed, pts(points, surf), thickness(width))


def aaline(surf, colour, start, end, blend=1):
    return pygame.draw.aaline(surf, colour, pt(start, surf), pt(end, surf), blend)


def aalines(surf, colour, closed, points, blend=1):
    return pygame.draw.aalines(surf, colour, closed, pts(points, surf), blend)


def polygon(surf, colour, points, width=0):
    return pygame.draw.polygon(surf, colour, pts(points, surf), thickness(width))


def arc(surf, colour, r, start_angle, stop_angle, width=1):
    return pygame.draw.arc(surf, colour, area(r, surf), start_angle, stop_angle, thickness(width))


def sized(size):
    """A size in real pixels, for pygame's own calls (transform.scale and the like)."""
    return (px(size[0]), px(size[1]))


def font_size(size):
    """A font size in the game's coordinates, in the real points to build it at."""
    return max(1, math.floor(size * scale))
