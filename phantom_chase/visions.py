"""The main menu's visions: the droid and the Phantom, large, out of the haze over the city and gone again
(Aman's idea, 1 January, in place of a small chase along the street).

They tell the chase and do not take turns: two eyes open in the dark and the Phantom comes round them; the droid,
and it looks behind it; the Phantom, nearer; the droid small and alone, and it rising over the droid, its hands
closing on it until there is nothing of it to see; and the city alone for a moment.
Slow, each a second to come and another to go, but for the one thing that is sudden: the hands.  The art is
tools/make_menu_visions.py's; where it stands is clear of the menu's words.
"""

import functools
import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase.paths import resource

LOOP_S = 23.0
ART = 1.5                           # the art's pixels to one of the game's
MID_X, FOOT_Y = 873, 641            # where a vision stands on the screen: its middle, and its foot
SHUT_S = 20.7                       # its hands are shut on the droid: the beat the music's heart stops on (audio.py, the tenth bar)
SNAP_S = 0.12                       # how long they take to shut: it is over before you have seen it start
WIND_S, DRAWN = 19.95, 0.85         # they start to draw back then, this far
ART_NAMES = ('rise', 'rise_eyes', 'droid_on', 'droid_turning', 'droid_back', 'near', 'near_eyes', 'loom', 'loom_eyes', 'prey', 'grasp',
             'claw_left', 'claw_right')
AWAY_S = 0.5                        # not drawn for this long, they begin again from the eyes


@functools.lru_cache(maxsize=16)
def _art(name):
    """(the picture, cut to what there is of it; where that is on its whole box)."""
    art = pygame.image.load(resource('assets', 'menu', 'visions', name + '.png'))
    box = art.get_bounding_rect()
    part = art.subsurface(box)
    return (part.convert_alpha() if pygame.display.get_surface() else part.copy()), box, art.get_size()


@functools.lru_cache(maxsize=8)
def _sized(name, size):
    """Its picture at *size*.  Kept: most frames ask for the size the last one did, and scaling is most of what they cost."""
    part = _art(name)[0]
    return part if size == part.get_size() else pygame.transform.smoothscale(part, size)


def _ease(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def _there(t, a, b, last=1.1):
    """How much of a vision up from *a* to *b* there is at *t*."""
    return _ease((t - a) / 1.1) * _ease((b - t) / last)


def _lid(t, at):
    """A blink at *at*: 1 open, 0 shut."""
    return 1 - 0.95 * math.exp(-((t - at) / 0.07) ** 2)


def _grip(t):
    """How shut its hands are at *t*: 0 as they hang there, under 0 drawn back, 1 shut; they snap past it, and bounce."""
    if t < WIND_S:
        return 0.05 * math.sin(t * 5.1) * _ease((t - 18.4) / 0.8)          # they cannot keep still
    if t < SHUT_S - SNAP_S:
        return -DRAWN * _ease((t - WIND_S) / (SHUT_S - SNAP_S - WIND_S - 0.12))        # and hold there a moment
    if t < SHUT_S:
        return -DRAWN + (1 + DRAWN) * ((t - SHUT_S + SNAP_S) / SNAP_S) ** 2
    after = t - SHUT_S
    return (1 + 0.30 * math.exp(-after * 6.5) * math.sin(after * 21)            # the bounce
            + 0.07 * math.exp(-((after - 0.95) / 0.13) ** 2))                   # and, once it has it, one squeeze


def _hand(side, near, g):
    """(how much of its height it has: its fingers bunch as they shut; how far from its place) for the hand from *side*."""
    return 1 - 0.27 * g, (round(side * (330 * (1 - near) - 165 * g)), round((152 - 13 * side) * g))


def scene(t):
    """What there is to see at *t* seconds: [(art, how much of it, how near, lid or None, and how far from its place)].
    Lid: how much of its height it has, for eyes that open and a hand that shuts."""
    t %= LOOP_S
    out = []
    a = _there(t, 0.2, 5.0)
    if a > 0:
        out.append(('rise', a * (0.10 + 0.62 * _ease((t - 1.5) / 2)), 1 + 0.012 * t, None))
        out.append(('rise_eyes', a, 1 + 0.012 * t, _ease((t - 0.5) / 0.4) * _lid(t, 3.0)))
    a = _there(t, 4.7, 9.4)
    if a > 0:
        out.append(('droid_on' if t < 6.0 else 'droid_turning' if t < 6.14 else 'droid_back', 0.94 * a, 1 + 0.01 * (t - 4.7), None))
    a = _there(t, 9.2, 13.8)
    if a > 0:
        out.append(('near', 0.96 * a, 1 + 0.022 * (t - 9.2), None))
        out.append(('near_eyes', 0.96 * a, 1 + 0.022 * (t - 9.2), _lid(t, 12.0)))
    # The last: the droid small, and alone; then eyes over it, far too large; hands from both sides, that hang there,
    # draw back, and snap shut on it
    a, eyes = _there(t, 13.9, 22.3, 0.8), _there(t, 13.9, 22.48, 0.77)       # its eyes are the last of it to go
    if eyes > 0:
        up, near, g, after = _ease((t - 15.4) / 2.6), _ease((t - 16.8) / 2.0), _grip(t), t - SHUT_S
        drawn, struck = max(0.0, -g), max(0.0, g)
        rising = 1 + 0.02 * (min(t, WIND_S) - 15.4) - 0.03 * drawn + 0.085 * struck         # it leans away, and comes down with them
        off = (0, round(60 * (1 - up) - 14 * drawn + 16 * struck))
        wide = 1 - 0.45 * drawn + (0.30 * math.exp(-after * 5) - 0.16 * _ease((after - 0.3) / 0.5) if after >= 0 else 0)   # narrowed; wide as it strikes; pleased
        out.append(('loom', a * up, rising, None, off))
        out.append(('loom_eyes', eyes * _ease((t - 15.2) / 0.9), rising, _ease((t - 15.2) / 0.6) * wide, off))
        if after < 0.05:
            out.append(('prey', a, 1.0, 1 - 0.07 * _ease((t - WIND_S) / 0.3)))              # it ducks
        if after > -SNAP_S:
            out.append(('grasp', a * min(1.0, (after + SNAP_S) / SNAP_S), 1.0, None))
        hands = a * _ease((t - 16.6) / 1.0)
        for name, side in (('claw_left', -1), ('claw_right', 1)):
            if -SNAP_S < after < 0.03:                          # where they were, just now: it is quick
                out.append((name, hands * 0.38, 1.0, _hand(side, near, g)[0], _hand(side, near, _grip(t - 0.03))[1]))
            out.append((name, hands, 1.0, *_hand(side, near, g)))
    return out


class Visions:
    def __init__(self):
        self._from = self._last = None

    def draw(self, surface, t, music=None):
        """Them at *t* seconds on the menu's clock.  *music*: when its music began, for that is written to them:
        they are where it is.  With none, they begin from the eyes each time the menu is come back to."""
        if self._last is None:                          # all of them now: each was read as it came, and the claws came with a hitch
            for name in ART_NAMES:
                _art(name)
        if self._last is None or not 0 <= t - self._last < AWAY_S:
            self._from = t
        self._last = t
        here = _ease((t - self._from) / 0.9)            # come back to part way through, they fade up
        for name, much, near, lid, *off in scene(t - (self._from if music is None else music)):
            much *= here if music is not None else 1
            if much > 0.01 and (lid is None or lid > 0.03):
                self._put(surface, name, much, near * gfx.scale / ART, lid, *off)

    @staticmethod
    def _put(surface, name, much, k, lid, off=(0, 0)):
        _, box, (w, h) = _art(name)
        x, y = (MID_X + off[0]) * gfx.scale - w * k / 2, (FOOT_Y + off[1]) * gfx.scale - h * k
        size = max(1, round(box.w * k)), max(1, round(box.h * k * (1.0 if lid is None else lid)))
        part = _sized(name, size)
        part.set_alpha(round(255 * much))
        pygame.Surface.blit(surface, part, (round(x + box.x * k), round(y + (box.y + box.h / 2) * k - size[1] / 2)))
