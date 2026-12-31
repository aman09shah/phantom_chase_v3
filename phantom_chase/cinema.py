"""The picture a lesson stops on, for both tutorials: the world held, black bars in from the top and the bottom, the
one button to press and what it does.

    push_in()   the camera, in on what it is about
    bars()      the two bars, and shut() for a cut from one street to the next
    ask()       the bottom bar: the button going down and up, the verb, and a few words
    told()      the top bar: what is happening, when that has to be known first
    corners()   four corners round what it is about

What the move does is shown, not told: whoever draws the lesson runs a ghost through it, over and over, in the
street between the bars (hunt_lesson.py, and the droid's in phantoms_assasin.py).  Nothing here dims the city.
"""

import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import glyphs
from phantom_chase.render import text_surface
from phantom_chase.screen import HEIGHT, WIDTH

BAR_PX = 98                             # each bar: the bottom one covers the road below the street's surface, and no more
ZOOM = 1.5                              # the camera moves in this far, or as far as keeps what it is about in it
IN_FRAMES, OUT_FRAMES = 16, 16          # they come in over this many frames, and go over this many
DEMO_FRAMES = 96                        # once through the ghost's showing of a move, a rest at its end included
PRESS_FRAMES = 48                       # the button on the bar goes down this often...
PRESS_DOWN = 14                         # ...for this long
KEY_PX, VERB_PX, WORDS_PX = 54, 58, 32
INK, WHITE, GREY = (4, 4, 10), (255, 255, 255), (214, 216, 232)


def ease(k):
    """0 to 1, slow at both ends."""
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def bars(surf, k):
    """The bars, *k* of the way in; returns how tall each is."""
    h = round(BAR_PX * ease(k))
    if h > 0:
        gfx.rect(surf, INK, (0, 0, WIDTH, h))
        gfx.rect(surf, INK, (0, HEIGHT - h, WIDTH, h))
    return h


def push_in(surf, k, left, right, ground, most=ZOOM, bar=None):
    """The camera moving in, *k* of the way: on what is between *left* and *right* on the screen, *ground* staying where
    it is, and no further in than *most* times.  Of the picture already on *surf*, and only the part the bars leave:
    they are *bar* of the way in, or *k* too."""
    most = max(1.0, min(most, WIDTH * 0.8 / max(1, right - left)))
    z = 1 + (most - 1) * ease(k)
    k = k if bar is None else bar
    if z < 1.01:
        return
    wide, top, tall = WIDTH / z, BAR_PX * ease(k), HEIGHT - 2 * BAR_PX * ease(k)
    x = max(0, min(WIDTH - wide, (left + right - wide) / 2))
    seen = gfx.subsurface(surf, (x, ground + (top - ground) / z, wide, tall / z)).copy()
    fit = pygame.transform.smoothscale if k >= 1 else pygame.transform.scale      # on its way, the street moves too: the quick one
    gfx.blit(surf, gfx.wrap(fit(seen, gfx.sized((WIDTH, tall)))), (0, top))


def shut(surf, k):
    """The bars on their way to meeting in the middle: 1 is a black screen."""
    h = round(HEIGHT / 2 * ease(k)) + (k >= 1)
    if h > 0:
        gfx.rect(surf, INK, (0, 0, WIDTH, h))
        gfx.rect(surf, INK, (0, HEIGHT - h, WIDTH, h))


def ask(pa, surf, tokens, verb, words, colour, k, frames, hold=None):
    """The bottom bar, *k* of the way in: the button (*tokens*, glyphs.py's), the *verb* and what it does.
    *hold*, 0 to 1, fills a line under the button for one that is held; None: it is pressed once."""
    k = ease(k)
    mid = HEIGHT - BAR_PX / 2 + BAR_PX * (1 - k)
    down = frames % PRESS_FRAMES
    down = 1.0 if hold is not None else math.sin(math.pi * down / PRESS_DOWN) if down < PRESS_DOWN else 0.0
    h = KEY_PX - round(6 * down)
    wide = glyphs.row_width(pa, tokens, KEY_PX)
    said, more = text_surface(verb, VERB_PX, colour), text_surface(words, WORDS_PX, GREY) if words else None
    total = wide + 26 + said.get_width() + (28 + more.get_width() if more else 0)
    x = (WIDTH - total) / 2
    box = (round(x - 8), round(mid - KEY_PX / 2 - 8), wide + 16, KEY_PX + 16)
    gfx.rect(surf, colour if down > 0.4 else tuple(c // 3 for c in colour), box, 3, border_radius=14)
    glyphs.draw_row(pa, surf, tokens, round(x + (wide - glyphs.row_width(pa, tokens, h)) / 2), round(mid - h / 2 + 2 * down), h)
    if hold is not None:
        gfx.rect(surf, colour, (box[0], box[1] + box[3] + 3, round(box[2] * max(0.0, min(1.0, hold))), 5), border_radius=2)
    x += wide + 26
    gfx.blit(surf, said, (round(x), round(mid - said.get_height() / 2)))
    if more:
        gfx.blit(surf, more, (round(x + said.get_width() + 28), round(mid - more.get_height() / 2 + 4)))


def told(surf, words, colour, k):
    """The top bar: what is happening."""
    if words:
        said = text_surface(words, 40, colour)
        gfx.blit(surf, said, (WIDTH // 2 - said.get_width() // 2, round(BAR_PX / 2 - said.get_height() / 2 - BAR_PX * (1 - ease(k)))))


def corners(surf, rect, colour, frames):
    """Four corners round *rect* on the screen, breathing."""
    r = rect.inflate(18 + round(8 * math.sin(frames / 9)), 18 + round(8 * math.sin(frames / 9)))
    n = max(10, min(r.w, r.h) // 4)
    for wide, rgb in ((8, INK), (4, colour)):
        for x, dx in ((r.left, 1), (r.right, -1)):
            for y, dy in ((r.top, 1), (r.bottom, -1)):
                gfx.lines(surf, rgb, False, [(x + dx * n, y), (x, y), (x, y + dy * n)], wide)
