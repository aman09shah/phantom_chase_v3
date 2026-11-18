"""A district's name as a neon sign hung over the street as you enter it.

The first sign was the name in the game's font with a glow round it, and Aman called it cheap:
text with a glow is not a sign.  So this one is built the way a sign is.  Each letter is bent
glass tube, a single stroke with its own breaks where a real tube would end (the bar of an H
stops short of its legs, an O has its electrode gap at the foot), drawn as a coloured body with
a near-white core and a two-layer bloom.  The tubes are mounted on a dark backing box hung from
two cables off the top of the screen, and their light spills onto it, so the sign reads as lit
glass by day as well as by night without dimming the sky behind it.  The district's emblem is
bent from the same tube.

It switches on the way neon does: each letter buzzes on in its own time, one of them late, then
holds with a faint hum, one tube catching once mid-hold, and powers down at the end -- a dip,
the tubes cut, and the box fading out.  Everything is drawn once into cached surfaces per sign;
a frame is a handful of blits.
"""

import functools
import math
import random

import pygame

from phantom_chase import draw as gfx
from phantom_chase.render import text_surface

LIT_BY_S = 0.45                 # every tube on and steady from here on
CAP = 0.072                     # one unit of the tube alphabet per pixel of the name's size (10 units a capital)
TRACK, SPACE, EMBLEM_GAP = 2.3, 4.6, 3.6    # units between letters, for a space, after the emblem
PAD_X, PAD_TOP, PAD_BOTTOM = 3.4, 2.6, 2.6  # the backing box round the tubes, in units
HEAD_PX = 22                    # the painted line on the box above the tubes
TUBE, CORE = 1.45, 0.5         # the tube's width and its bright core's, in units
SS = 3                          # tubes are drawn this many times over and smoothed down
BOX = (12, 12, 20, 214)
RIM, RIM_LIT = (58, 60, 76), (112, 116, 134)
CABLE = (24, 24, 32)


# ---- the tube alphabet: each glyph is (width, strokes), a stroke a run of (x, y) in units --------

def _arc(cx, cy, rx, ry, a0, a1, n=None):
    n = n or max(6, int(abs(a1 - a0) / 12))
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _glyphs():
    g = {}
    g['A'] = (7, [[(0, 10), (3.5, 0), (7, 10)], [(1.85, 6.4), (5.15, 6.4)]])
    g['B'] = (6, [[(0, 0), (0, 10)],
                  [(0.75, 0), (3.5, 0)] + _arc(3.5, 2.5, 2.5, 2.5, -90, 90) + [(0.75, 5)],
                  [(0.75, 5), (3.7, 5)] + _arc(3.7, 7.5, 2.4, 2.5, -90, 90) + [(0.75, 10)]])
    g['C'] = (6.5, [_arc(3.4, 5, 3.4, 5, -42, -318)])
    g['D'] = (6.5, [[(0, 0), (0, 10)], [(0.75, 0), (2.3, 0)] + _arc(2.3, 5, 4.2, 5, -90, 90) + [(0.75, 10)]])
    g['E'] = (5.4, [[(5.4, 0), (0, 0), (0, 10), (5.4, 10)], [(0.75, 5), (4.4, 5)]])
    g['F'] = (5.2, [[(5.2, 0), (0, 0), (0, 10)], [(0.75, 5), (4.2, 5)]])
    g['G'] = (6.8, [_arc(3.4, 5, 3.4, 5, -42, -360) + [(3.6, 5)]])
    g['H'] = (6, [[(0, 0), (0, 10)], [(6, 0), (6, 10)], [(0.75, 5), (5.25, 5)]])
    g['I'] = (0, [[(0, 0), (0, 10)]])
    g['J'] = (5, [[(5, 0), (5, 7)] + _arc(2.5, 7, 2.5, 3, 0, 180)])
    g['K'] = (6, [[(0, 0), (0, 10)], [(6, 0), (0.8, 5.2), (6, 10)]])
    g['L'] = (5, [[(0, 0), (0, 10), (5, 10)]])
    g['M'] = (7.6, [[(0, 10), (0, 0), (3.8, 6.2), (7.6, 0), (7.6, 10)]])
    g['N'] = (6.4, [[(0, 10), (0, 0), (6.4, 10), (6.4, 0)]])
    g['O'] = (7, [_arc(3.5, 5, 3.5, 5, 100, 440, 36)])
    g['P'] = (6, [[(0, 0), (0, 10)], [(0.75, 0), (3.4, 0)] + _arc(3.4, 2.75, 2.6, 2.75, -90, 90) + [(0.75, 5.5)]])
    g['Q'] = (7.2, [_arc(3.5, 5, 3.5, 5, 100, 440, 36), [(4.6, 7.4), (7.4, 10.4)]])
    g['R'] = (6, [[(0, 0), (0, 10)], [(0.75, 0), (3.4, 0)] + _arc(3.4, 2.75, 2.6, 2.75, -90, 90) + [(0.75, 5.5)],
                  [(3.2, 6.2), (6, 10)]])
    g['S'] = (6, [_arc(3, 2.5, 3, 2.5, -15, -270) + _arc(3, 7.5, 3, 2.5, -90, 165)[1:]])
    g['T'] = (6.4, [[(0, 0), (6.4, 0)], [(3.2, 0.8), (3.2, 10)]])
    g['U'] = (6, [[(0, 0), (0, 7)] + _arc(3, 7, 3, 3, 180, 0) + [(6, 0)]])
    g['V'] = (7, [[(0, 0), (3.5, 10), (7, 0)]])
    g['W'] = (9.4, [[(0, 0), (2.3, 10), (4.7, 2.6), (7.1, 10), (9.4, 0)]])
    g['X'] = (6.4, [[(0, 0), (6.4, 10)], [(6.4, 0), (3.75, 4.15)], [(2.65, 5.85), (0, 10)]])
    g['Y'] = (7, [[(0, 0), (3.5, 5), (7, 0)], [(3.5, 5.8), (3.5, 10)]])
    g['Z'] = (6, [[(0, 0), (6, 0), (0, 10), (6, 10)]])
    g['0'] = g['O']
    g['1'] = (2.5, [[(0, 2), (2.5, 0), (2.5, 10)]])
    g['2'] = (6, [_arc(3, 3, 3, 3, -160, 20) + [(0, 10), (6, 10)]])
    g['3'] = (6, [_arc(3, 2.5, 3, 2.5, -160, 90), _arc(3, 7.5, 3, 2.5, -90, 160)])
    g['-'] = (3, [[(0, 5.5), (3, 5.5)]])
    return g


GLYPHS = _glyphs()

# The emblems, twelve units tall (a capital and a unit more each way), bent from the same tube.
# A stroke's colour: 'sign' the name's, 'edge' the district's neon edge, or an RGB.
WARM, PALE = (255, 214, 120), (236, 240, 255)


def _star():
    pts = []
    for i in range(8):
        a = -math.pi / 2 + i * math.pi / 4
        r = 6 if i % 2 == 0 else 1.7
        pts.append((6 + r * math.cos(a), 5 + r * math.sin(a)))
    return pts + pts[:1]


def _cog():
    pts = []
    for i in range(8):
        a = i * 45
        for da, r in ((-22.5, 4.4), (-12, 4.4), (-8, 6), (8, 6), (12, 4.4)):
            t = math.radians(a + da)
            pts.append((6 + r * math.cos(t), 5 + r * math.sin(t)))
    return pts + pts[:1]


def _cable():
    pts = [(0.4, 6.8), (3, 0.2)]
    pts += [(3.6 + 4.8 * i / 10, 0.2 + 3.4 * (1 - ((i - 5) / 5) ** 2)) for i in range(11)]
    return pts + [(9, 0.2), (11.6, 6.8)]


EMBLEMS = {
    'district_neon_row': (12, [(_star(), 'edge')]),
    'district_stacks': (11, [([(0, 11), (0, 5.5), (3.4, 5.5), (3.4, 2.4), (7, 2.4), (7, -1), (11, -1), (11, 11)], 'edge'),
                             ([(1.7, 7.4), (1.7, 9)], 'sign'), ([(5.2, 4.6), (5.2, 6.2)], 'sign'),
                             ([(5.2, 8.2), (5.2, 9.8)], 'sign'), ([(9, 1.2), (9, 2.8)], 'sign'),
                             ([(9, 4.8), (9, 6.4)], 'sign'), ([(9, 8.4), (9, 10)], 'sign')]),
    'district_foundry': (12, [(_cog(), 'edge'),
                              ([(6, 1.6), (7.7, 4.3), (8, 6.2), (6.9, 7.9), (6, 8.2), (5.1, 7.9), (4, 6.2), (4.4, 4.4),
                                (5.3, 3.4), (6, 1.6)], 'sign'),
                              ([(6, 4.6), (6.8, 6.4), (6, 7.2), (5.2, 6.4), (6, 4.6)], WARM)]),
    'district_skyway': (12, [([(3, -1), (3, 11)], 'sign'), ([(9, -1), (9, 11)], 'sign'), (_cable(), 'edge'),
                             ([(0, 8.2), (5.2, 8.2)], 'edge'), ([(6.8, 8.2), (12, 8.2)], 'edge')]),
    'district_blackout': (12, [(_arc(6, 4, 4.4, 4.4, 125, 415, 40), 'edge'),
                               ([(4.4, 8.6), (7.6, 8.6)], 'edge'), ([(4.6, 10), (7.4, 10)], 'edge'),
                               ([(0.6, -0.6), (11.4, 10.6)], PALE)]),
}


def _fillet(stroke, d=0.7):
    """Round each bend of a stroke as glass is bent: a short curve instead of a corner."""
    if len(stroke) < 3:
        return stroke
    closed = stroke[0] == stroke[-1]
    out = [stroke[0]]
    for i in range(1, len(stroke) - 1):
        (ax, ay), (bx, by), (cx, cy) = stroke[i - 1], stroke[i], stroke[i + 1]
        la, lc = math.hypot(bx - ax, by - ay), math.hypot(cx - bx, cy - by)
        r = min(d, 0.4 * la, 0.4 * lc)
        if r < 0.05:
            out.append((bx, by))
            continue
        p = (bx + (ax - bx) * r / la, by + (ay - by) * r / la)
        q = (bx + (cx - bx) * r / lc, by + (cy - by) * r / lc)
        for k in range(5):
            t = k / 4
            out.append(((1 - t) ** 2 * p[0] + 2 * (1 - t) * t * bx + t * t * q[0],
                        (1 - t) ** 2 * p[1] + 2 * (1 - t) * t * by + t * t * q[1]))
    out.append(stroke[-1])
    if closed:
        out[0] = out[-1]
    return out


def _tint(colour, k):
    return tuple(round(c + (255 - c) * k) for c in colour)


def _mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def _edge_of(emblem):
    from phantom_chase import districts
    for d in districts.DISTRICTS:
        if f"district_{d.key}" == emblem:
            return d.edge
    return PALE


def _layout(name, emblem):
    """The sign's segments, each one tube circuit that flickers as one: (strokes, colours) in
    units, x from the emblem's left edge, y down from the capitals' top.  Returns them and
    the width they span."""
    groups, x = [], 0.0
    if emblem in EMBLEMS:
        w, strokes = EMBLEMS[emblem]
        edge = _edge_of(emblem)
        # the emblem's outline and its detail are two circuits, so they can come on apart
        main, rest = [], []
        for stroke, role in strokes:
            col = edge if role == 'edge' else role
            (main if not rest and not main else rest).append(([(x + px, py) for px, py in stroke], col))
        groups.append(main)
        if rest:
            groups.append(rest)
        x += w + EMBLEM_GAP
    for ch in name.upper():
        if ch == ' ':
            x += SPACE
            continue
        w, strokes = GLYPHS.get(ch, (4, []))
        if strokes:
            groups.append([([(x + px, py) for px, py in s], 'sign') for s in strokes])
        x += w + TRACK
    return groups, x - TRACK


class _Sign:
    """Everything cached for one sign: the box, and for each tube circuit its lit glass, its
    dark glass and its bloom, plus the whole sign's at once for the frames all burn alike."""

    def __init__(self, name, px, colour, emblem, head):
        u = px * CAP
        groups, span = _layout(name, emblem)
        top_u = -1.0 if emblem in EMBLEMS else 0.0
        bot_u = 11.0 if emblem in EMBLEMS else 10.0
        head_h = 0
        if head:
            head_h = text_surface(head, HEAD_PX, (0, 0, 0)).get_height() + 0.9 * u
        self.box_w = round((span + 2 * PAD_X) * u)
        self.box_h = round((bot_u - top_u + PAD_TOP + PAD_BOTTOM) * u + head_h)
        self.head = head
        self.head_y = round(PAD_TOP * u * 0.75)
        ox, oy = PAD_X * u, PAD_TOP * u + head_h - top_u * u     # the tubes' origin in the box
        self.margin = m = round(4.0 * u)                          # bloom spills this far past the box
        self.size = (self.box_w + 2 * m, self.box_h + 2 * m)
        to = lambda p: (m + ox + p[0] * u, m + oy + p[1] * u)

        self.box = self._box(colour)
        circuits = []
        for strokes in groups:
            pts = [([to(p) for p in _fillet(s)], colour if c == 'sign' else c) for s, c in strokes]
            circuits.append(self._circuit(pts, u))
        self.circuits = circuits
        whole = [gfx.surface(self.size, pygame.SRCALPHA) for _ in range(3)]
        for w in whole:
            w.fill((0, 0, 0, 0))
        for c in circuits:
            for w, part in zip(whole, c[1:]):
                gfx.blit(w, part, c[0])
        self.whole = whole
        self.spill = self._spill(colour)
        self.order = _schedule(name, len(circuits))

    # --- building -------------------------------------------------------------------------------

    def _box(self, colour):
        m, w, h = self.margin, self.box_w, self.box_h
        s = gfx.surface((w, h), pygame.SRCALPHA)
        s.fill((0, 0, 0, 0))
        r = max(6, round(h * 0.07))
        gfx.rect(s, BOX, (0, 0, w, h), border_radius=r)
        sheen = gfx.surface((w - 8, h // 2), pygame.SRCALPHA)     # its face catches a little light at the top
        for i in range(h // 8):
            k = 1 - i / max(1, h // 8)
            gfx.fill(sheen, (60, 62, 80, round(40 * k * k)), (0, i * 4, w - 8, 4))
        gfx.blit(s, sheen, (4, 4))
        gfx.rect(s, RIM, (0, 0, w, h), 3, border_radius=r)
        gfx.rect(s, (6, 6, 10), (3, 3, w - 6, h - 6), 1, border_radius=max(1, r - 3))
        gfx.line(s, RIM_LIT, (r, 1), (w - r, 1), 1)
        for bx in (9, w - 10):                                    # the brackets' bolts
            for by in (9, h - 10):
                gfx.circle(s, (34, 36, 46), (bx, by), 3)
                gfx.circle(s, (92, 96, 112), (bx - 1, by - 1), 1)
        if self.head:
            label = text_surface(self.head, HEAD_PX, (178, 182, 200))
            gfx.blit(s, label, ((w - label.get_width()) // 2, self.head_y))
        return s

    def _spill(self, colour):
        """The tubes' light thrown back off the box: a wash of their colour over its face."""
        w, h = self.box_w, self.box_h
        s = gfx.surface((w, h), pygame.SRCALPHA)
        s.fill((0, 0, 0, 0))
        gfx.rect(s, (*colour, 34), (4, 4, w - 8, h - 8), border_radius=max(4, round(h * 0.06)))
        return s

    def _circuit(self, strokes, u):
        """One circuit: (position, lit glass, dark glass, bloom), each cropped to it."""
        sc = gfx.scale
        xs = [x for pts, _ in strokes for x, _ in pts]
        ys = [y for pts, _ in strokes for _, y in pts]
        pad = 5.0 * u
        x0, y0 = max(0, min(xs) - pad), max(0, min(ys) - pad)
        x1, y1 = min(self.size[0], max(xs) + pad), min(self.size[1], max(ys) + pad)
        w, h = math.ceil(x1 - x0), math.ceil(y1 - y0)
        local = [([((x - x0) * sc, (y - y0) * sc) for x, y in pts], col) for pts, col in strokes]

        def tubes(layers, k=SS, ground=(0, 0, 0, 0)):
            big = pygame.Surface((max(1, round(w * sc * k)), max(1, round(h * sc * k))), pygame.SRCALPHA)
            big.fill(ground)
            for width, colour_of in layers:
                for pts, col in local:
                    _stroke(big, colour_of(col), [(x * k, y * k) for x, y in pts], width * u * sc * k)
            if k == 1:
                return big
            return pygame.transform.smoothscale(big, (max(1, round(w * sc)), max(1, round(h * sc))))

        lit = gfx.wrap(tubes(((TUBE, lambda c: _tint(c, 0.08)), (TUBE * 0.66, lambda c: _tint(c, 0.42)),
                              (CORE, lambda c: _tint(c, 0.86)))))
        dark = gfx.wrap(tubes(((TUBE, lambda c: _mix(c, (70, 72, 84), 0.62) + (235,)),
                               (CORE * 0.5, lambda c: (150, 154, 170, 120)))))
        # the bloom: a wide soft haze and a tight bright one, both the tube's own colour
        # (on a clear ground of the tube's own colour, so the blur fades it out rather than to black)
        ground = local[0][1] + (0,)
        wide = _soften(tubes(((TUBE * 2.4, lambda c: c + (165,)),), k=1, ground=ground), 1.5 * u * sc)
        tight = tubes(((TUBE * 1.8, lambda c: _tint(c, 0.12) + (235,)),), k=1, ground=ground)
        tight = pygame.transform.gaussian_blur(tight, max(1, round(0.55 * u * sc)), False)
        wide.blit(tight, (0, 0))
        return (round(x0), round(y0)), lit, dark, gfx.wrap(wide)


def _soften(surf, radius):
    """A wide blur, cheaply: shrunk to a few pixels a radius and smoothed back up, twice over."""
    w, h = surf.get_size()
    k = max(1.0, radius / 2.5)
    small = pygame.transform.smoothscale(surf, (max(1, round(w / k)), max(1, round(h / k))))
    small = pygame.transform.gaussian_blur(small, 2, False)
    return pygame.transform.smoothscale(small, (w, h))


def _stroke(surf, colour, pts, width):
    """A run of tube: thick line with round bends and ends."""
    wi = max(1, round(width))
    if len(pts) > 1:
        pygame.draw.lines(surf, colour, False, pts, wi)
    for p in pts:
        pygame.draw.circle(surf, colour, p, width / 2)


def _schedule(name, n):
    """Each circuit's switch-on, as (until this many seconds, how lit) steps, steady after the
    last; and which circuit is the weak one that catches once mid-hold.  Seeded by the name, so
    a district's sign comes on the same way every time."""
    rnd = random.Random(name)
    late = rnd.randrange(1, n) if n > 1 else 0
    steps = []
    for i in range(n):
        t = 0.02 + rnd.uniform(0, 0.16)
        seq = []
        for _ in range(rnd.choice((1, 2, 2))):
            on, off = rnd.uniform(0.02, 0.05), rnd.uniform(0.03, 0.06)
            seq += [(t, 0.0), (t + on, rnd.choice((0.9, 1.0, 0.6)))]
            t += on + off
            seq.append((t, 0.12))
        if i == late:                     # one tube struggles, and comes on last
            seq += [(LIT_BY_S - 0.09, 0.05), (LIT_BY_S - 0.06, 0.8), (LIT_BY_S - 0.03, 0.0), (LIT_BY_S, 0.5)]
        steps.append(tuple(seq))
    return steps, late


def level(steps, age):
    """How lit a circuit with these switch-on *steps* is *age* seconds after the switch: 0 to 1."""
    if age < 0:
        return 0.0
    for until, how in steps:
        if age < until:
            return how
    return 1.0


# The tail of the sign's life: (this many seconds from the end, how lit), the tubes dipping,
# catching, and cutting out; the box fades in the last POWER_FADE_S after that.
POWER_DOWN = ((0.62, 1.0), (0.57, 0.3), (0.5, 1.0), (0.45, 0.15), (0.42, 0.7), (0.38, 0.0))
POWER_FADE_S = 0.38
BOX_IN_S = 0.08
# The weak tube's catch while the sign holds: (from, to) seconds after the switch, how lit.
CATCH = ((1.40, 1.45, 0.2), (1.45, 1.52, 0.9), (1.52, 1.56, 0.1))


def _power(left):
    if left is None:
        return 1.0
    for until, how in POWER_DOWN:
        if left >= until:
            return how
    return 0.0


@functools.lru_cache(maxsize=8)
def build(name, px, colour, emblem, head=None):
    return _Sign(name, px, colour, emblem, head)


gfx.on_scale_change(build.cache_clear)


def size(name, px, colour, emblem, head=None):
    """(w, h) of the sign's box, which holds its tubes and its painted head line."""
    s = build(name, px, colour, emblem, head)
    return s.box_w, s.box_h


def rect(name, px, colour, emblem, centre_x, top, head=None):
    """The sign's box centred on *centre_x* with its top at *top*: what it covers of the street."""
    w, h = size(name, px, colour, emblem, head)
    return pygame.Rect(round(centre_x - w / 2), top, w, h)


def _put(surface, img, pos, alpha):
    if alpha < 4:
        return
    img.set_alpha(min(255, int(alpha)))
    gfx.blit(surface, img, pos)


def cables(surface, box, alpha, inset=0.16):
    """The two cables the box hangs from, down from the top of the screen."""
    if alpha < 4 or box.top <= 0:
        return
    for x in (box.left + round(box.w * inset), box.right - round(box.w * inset)):
        line = _cable_surf(box.top)
        _put(surface, line, (x - 2, 0), alpha)


@functools.lru_cache(maxsize=8)
def _cable_surf(h):
    s = gfx.surface((5, h + 4), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    gfx.line(s, CABLE, (2, 0), (2, h), 2)
    gfx.rect(s, (40, 42, 54), (0, h - 3, 5, 7), border_radius=1)      # the shackle on the box
    return s


gfx.on_scale_change(_cable_surf.cache_clear)


def draw(surface, name, px, colour, emblem, age, alpha, centre_x, top, head=None, life=None):
    """The sign for this frame, *age* seconds after it was switched on, at most *alpha* opaque,
    its box's top at *top* and centred on *centre_x*.  With *life*, the seconds it shows for,
    it powers down at the end of them.  Returns its box."""
    s = build(name, px, colour, emblem, head)
    r = rect(name, px, colour, emblem, centre_x, top, head)
    left = None if life is None else life - age
    power = _power(left)
    box_alpha = alpha * min(1.0, max(0.0, age / BOX_IN_S))          # hung up in a blink, unlit
    if left is not None:
        box_alpha *= min(1.0, max(0.0, left / POWER_FADE_S))
    cables(surface, r, box_alpha)
    _put(surface, s.box, r.topleft, box_alpha)
    steps, late = s.order
    hum = 0.94 + 0.06 * math.sin(age * 41.0) * math.sin(age * 13.0 + 1.0)
    levels = [level(st, age) for st in steps]
    for a, b, how in CATCH:
        if a <= age < b:
            levels[late] = how
    levels = [lv * hum * power for lv in levels]
    if not any(levels):
        _whole_or_each(surface, s, r, [0.0] * len(levels), box_alpha)
        return r
    spill = sum(levels) / len(levels)
    _put(surface, s.spill, r.topleft, box_alpha * spill)
    _whole_or_each(surface, s, r, levels, box_alpha)
    return r


def _whole_or_each(surface, s, r, levels, alpha):
    ox, oy = r.x - s.margin, r.y - s.margin
    if max(levels) - min(levels) < 0.02:              # all burning alike: the whole sign at once
        on = levels[0]
        lit, dark, bloom = s.whole
        if on < 0.98:
            _put(surface, dark, (ox, oy), alpha)
        _put(surface, bloom, (ox, oy), alpha * on)
        _put(surface, lit, (ox, oy), alpha * on)
        return
    for (pos, lit, dark, bloom), on in zip(s.circuits, levels):
        at = (ox + pos[0], oy + pos[1])
        if on < 0.98:
            _put(surface, dark, at, alpha)
        _put(surface, bloom, at, alpha * on)
        _put(surface, lit, at, alpha * on)


@functools.lru_cache(maxsize=8)
def _plate_surf(w, h):
    s = gfx.surface((w, h), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    gfx.rect(s, (12, 12, 20, 200), (0, 0, w, h), border_radius=8)
    gfx.rect(s, RIM, (0, 0, w, h), 2, border_radius=8)
    gfx.line(s, RIM_LIT, (8, 1), (w - 8, 1), 1)
    return s


gfx.on_scale_change(_plate_surf.cache_clear)


def plate(surface, box, sign, alpha):
    """A smaller box hung under the sign's on two short wires, for the lines that go with it."""
    if alpha < 4:
        return
    wire = _cable_surf(max(1, box.top - sign.bottom))
    for x in (box.left + 18, box.right - 18):
        _put(surface, wire, (x - 2, sign.bottom - 2), alpha)
    _put(surface, _plate_surf(box.w, box.h), box.topleft, alpha)
