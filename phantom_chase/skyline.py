"""Landmarks on the horizon: the part of the background that is actually a district.

Every district already had its own sky, its own cast over the buildings, its own neon
and its own music, but the city itself was one strip of rectangles built at startup
and reused everywhere.  The Foundry and the Skyway were the same town in different
light, and a player could not tell from the background which one they were in.

So each district gets a handful of landmarks -- sign masts, water tanks, chimneys,
pylons, ruins -- standing between the middle distance and the near buildings, which
hide their feet.  They break the far skyline into the sky, which is the only place on
this screen where a shape has nothing drawn behind it.

They are placed in *world* coordinates rather than baked into the scrolling strip,
and that is what makes a district change work without a cut.  This layer drifts at
0.22 of the player's speed, so the right-hand edge of the screen is showing the city
about 58 m ahead: the Foundry's chimneys rise over the horizon a few seconds before
the road turns into the Foundry, while the Stacks' water tanks are still leaving on
the left.  The transition is the run itself, not a crossfade -- which also means the
frame never pays for two skylines at once.

Nothing here draws from ``random``.  Each slot's shape comes from a hash of its index,
so drawing the background cannot perturb the world's stream (the promise in
``phantom.seeding.set_seed``) and the same stretch of city looks the same every time
you run past it.
"""

import collections
import functools
import math

from phantom_chase import districts
from phantom_chase import draw as gfx
from phantom_chase.screen import WIDTH

# The depth these stand at: slower than the near buildings (0.30) that hide their
# feet, faster than the middle distance (0.15) they rise out of.
PAR = 0.22
SPACING = 300               # layer pixels between slots: about one landmark per 20 m
JITTER = 110                # how far a landmark may sit off its slot
MARGIN = 170                # half the widest landmark, so none pops in at the edge
BASE = 592                  # the line they stand on, down behind the near buildings
MIN_H, MAX_H = 300, 385
CEILING = 196               # nothing reaches above this; the sky above it stays empty


def _rand(slot, salt):
    """A stable 0..1 for one slot, from its index alone.

    A hash rather than a generator: drawing must not take numbers out of the world's
    stream, and a landmark has to look the same on the way past as it did coming up.
    """
    h = (slot * 0x9E3779B1 + salt * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x7FEB352D) & 0xFFFFFFFF
    h ^= h >> 15
    h = (h * 0x846CA68B) & 0xFFFFFFFF
    h ^= h >> 16
    return h / 0x100000000


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b, strict=True))


Palette = collections.namedtuple('Palette', 'body rim lamp dark smoke')


# A landmark is scenery on the horizon, and it used to be lit in the district's
# neon at full strength -- the very same cyan as the platform edges and the
# droid.  The droid is about a twenty-fifth of the screen high, and in a busy
# frame the sign-masts out-contrasted it badly enough that the player was hard to
# find.  So the lit parts are pulled back toward the stone: still plainly the
# district's colour, no longer the brightest thing in the picture.
LANDMARK_LIT = 0.52         # how much of the district's neon a landmark's lamps keep
LANDMARK_RIM = 0.18         # and how much its stonework catches


@functools.lru_cache(maxsize=16)
def _palette(district):
    """Stone, its lit edge, the neon, a hole and smoke, for one district.

    Only the lit parts carry the district's colour.  The stonework is one grey-violet
    everywhere, a shade lighter than the near buildings so a landmark separates from
    the mass behind it -- the district's cast is laid over all of this a moment later
    and is what actually colours the city.
    """
    body = (38, 30, 58)
    return Palette(body, _mix(body, district.edge, LANDMARK_RIM),
                   _mix(body, district.edge, LANDMARK_LIT),
                   (18, 14, 32), _mix(body, (170, 175, 195), 0.5))


def _blink(t, phase, rate=1.6, duty=0.0):
    return math.sin(t * rate + phase * 6.283) > duty


# ---- the districts, one recipe each ---------------------------------------------------
#
# Each is a silhouette first: at this distance a landmark is a shape against the sky
# long before any of its detail resolves, so the outline has to say which district it
# is on its own.  The lit parts are the second pass, and they are what moves.


def _signs(s, x, h, pal, r, t, nxt):
    """NEON ROW -- a board on a lattice tower.  Where it starts, and it is selling something.

    The tower matters as much as the board: a lit rectangle on a bare pole reads as a
    sign floating in the sky, and four of them across the screen read as lollipops.
    """
    top = BASE - h
    bw = 54 + r[2] * 40
    bh = bw * (0.80 + r[3] * 0.50)
    bx, by = x - bw / 2, top
    waist, foot = 9 + bw * 0.05, (9 + bw * 0.05) * 2.6
    span = BASE - (by + bh)
    gfx.line(s, pal.rim, (x - waist, by + bh), (x - foot, BASE), 3)
    gfx.line(s, pal.rim, (x + waist, by + bh), (x + foot, BASE), 3)
    for k in range(4):
        f0, f1 = k / 4, (k + 1) / 4
        y0, y1 = by + bh + span * f0, by + bh + span * f1
        w0, w1 = waist + (foot - waist) * f0, waist + (foot - waist) * f1
        gfx.line(s, pal.body, (x - w0, y0), (x + w1, y1), 2)        # the bracing
        gfx.line(s, pal.rim, (x - w1, y1), (x + w1, y1), 2)         # and the rungs
    gfx.rect(s, pal.dark, (bx - 4, by - 4, bw + 8, bh + 8))
    gfx.rect(s, pal.lamp, (bx, by, bw, bh), 2)
    for i in range(3):                       # the board cycles, as every strip sign does
        gfx.rect(s, pal.lamp if _blink(t, r[4] + i * 0.27, 2.2, -0.3) else pal.dark,
                 (bx + 6, by + 7 + i * (bh - 14) / 2, bw - 12, 3))


def _roofs(s, x, h, pal, r, t, nxt):
    """THE STACKS -- a roof worth running, with the tank and the aerial that go on it."""
    block = h * (0.54 + r[2] * 0.10)
    bw = 58 + r[3] * 34
    top = BASE - block
    gfx.rect(s, pal.body, (x - bw / 2, top, bw, block))
    gfx.rect(s, pal.rim, (x - bw / 2, top, bw, 3))
    uw, uh = bw * 0.62, block * 0.30         # the upper floors step in
    roof = top - uh
    gfx.rect(s, pal.body, (x - uw / 2, roof, uw, uh))
    gfx.rect(s, pal.rim, (x - uw / 2, roof, uw, 3))
    lit = int(r[0] * 64)                     # who is still up: the same faces every pass
    for cell in range(6):
        if (cell * 7 + lit) % 5 < 3:
            gfx.rect(s, pal.lamp, (x - bw / 2 + 9 + (cell % 3) * (bw - 18) / 2.6,
                               top + 14 + (cell // 3) * 17, 5, 7))
    tw, legs = uw * 0.46, 12                 # the water tank, on its legs
    for lx in (x - tw / 2 + 2, x + tw / 2 - 2):
        gfx.line(s, pal.body, (lx, roof), (lx, roof - legs), 3)
    th = tw * 0.9
    gfx.rect(s, pal.body, (x - tw / 2, roof - legs - th, tw, th))
    gfx.polygon(s, pal.rim, [(x - tw / 2 - 2, roof - legs - th), (x + tw / 2 + 2, roof - legs - th),
                         (x, roof - legs - th - tw * 0.4)])
    mast = BASE - h + 4                      # and the aerial, with the light it must carry
    gfx.line(s, pal.body, (x + uw * 0.34, roof), (x + uw * 0.34, mast), 2)
    if _blink(t, r[4], 1.4):
        gfx.circle(s, pal.lamp, (x + uw * 0.34, mast), 3)


def _chimneys(s, x, h, pal, r, t, nxt):
    """THE FOUNDRY -- where the spikes underfoot are made, and it is still making them."""
    for side, tall in ((-1, 0.80), (1, 0.50 + r[2] * 0.14)):
        cx = x + side * (18 + r[3] * 10)
        top = BASE - h * tall
        wide, narrow = 13 + r[2] * 4, 8
        gfx.polygon(s, pal.body, [(cx - wide, BASE), (cx + wide, BASE),
                              (cx + narrow, top), (cx - narrow, top)])
        for i in range(2):                   # the bands near the mouth
            gfx.rect(s, pal.rim, (cx - narrow - 1, top + 9 + i * 11, narrow * 2 + 2, 3))
        gfx.rect(s, pal.lamp, (cx - narrow, top, narrow * 2, 3))
        if side < 0:
            # The plume: dense and near the body's colour at the mouth, spreading and
            # thinning as it goes up.  Drawn small -- a few big circles read as balloons.
            for i in range(7):
                p = (t * 0.17 + r[4] + i * 0.143) % 1.0
                gfx.circle(s, _mix(pal.body, pal.smoke, 0.25 + p * 0.45),
                           (cx + p * 20 * (0.4 + r[3]), top - 6 - p * 56), 4 + p * 7)


def _pylons(s, x, h, pal, r, t, nxt):
    """SKYWAY -- the towers the road hangs from, which is why the road has gaps in it."""
    top = BASE - h
    waist = BASE - h * 0.42
    spread = 20 + r[2] * 10
    gfx.line(s, pal.body, (x - spread, BASE), (x - 5, waist), 5)
    gfx.line(s, pal.body, (x + spread, BASE), (x + 5, waist), 5)
    gfx.rect(s, pal.body, (x - 5, top, 10, waist - top))
    for f in (0.20, 0.52):                   # the crossbeams
        gfx.rect(s, pal.rim, (x - 16, top + h * f, 32, 4))
    gfx.rect(s, pal.rim, (x - 8, top, 16, 3))
    if nxt is not None:                      # the cable carries on to the next tower
        nx, nh = nxt
        ntop = BASE - nh
        gfx.lines(s, pal.rim, False,
                  [(x + (nx - x) * k / 4,
                    top + (ntop - top) * k / 4 + 6 + math.sin(k / 4 * math.pi) * 26)
                   for k in range(5)], 2)
    if _blink(t, r[4], 1.1, 0.4):
        gfx.circle(s, pal.lamp, (x, top + 2), 3)


def _derelict(s, x, h, pal, r, t, nxt):
    """BLACKOUT -- walls in the dark, and what is left standing behind them.

    Every line of it is off true: the tower leans, its top is torn into three uneven
    steps and two of its floors are gone.  A clean point at the top would read as a
    spire, which is a building somebody still maintains.
    """
    top = BASE - h * (0.72 + r[2] * 0.22)
    th = BASE - top
    w = 40 + r[3] * 24
    lean = (r[4] - 0.5) * 16
    left, right = x - w / 2, x + w / 2
    gfx.polygon(s, pal.body, [
        (left, BASE), (left + lean, top + th * 0.06), (left + lean + w * 0.28, top + th * 0.05),
        (left + lean + w * 0.31, top), (left + lean + w * 0.59, top + th * 0.03),
        (left + lean + w * 0.63, top + th * 0.16), (right + lean, top + th * 0.13), (right, BASE)])
    for f in (0.30, 0.56):                   # floors that came down
        gfx.rect(s, pal.dark, (left + lean * (1 - f) + 5, top + th * f, w - 11, 8))
    gfx.line(s, pal.dark, (x + lean * 0.5, top + th * 0.18), (x + lean * 0.1, top + th * 0.52), 3)
    sw, sh = w * 0.44, th * (0.30 + r[2] * 0.18)   # the stub of its neighbour, sheared off
    gfx.polygon(s, pal.body, [(right - 3, BASE), (right + sw, BASE),
                          (right + sw, BASE - sh * 0.55), (right - 3, BASE - sh)])
    if _blink(t, r[4], 5.0, 0.55):           # one window still on, and not reliably
        gfx.rect(s, pal.lamp, (x - 4, top + th * 0.30 + 20, 7, 9))


RECIPES = {'signs': _signs, 'roofs': _roofs, 'chimneys': _chimneys,
           'pylons': _pylons, 'derelict': _derelict}


def slots(cam_x, world_x):
    """The landmarks in view, as ``(screen_x, height, district, randoms)``, left to right.

    A slot's world position works out the same however far the camera has travelled,
    so a landmark keeps its shape and its district from the moment it appears on the
    right until it leaves on the left.
    """
    shift = cam_x * PAR
    out = []
    for slot in range(int((shift - MARGIN) // SPACING), int((shift + WIDTH + MARGIN) // SPACING) + 1):
        r = tuple(_rand(slot, k) for k in range(5))
        x = slot * SPACING - shift + (r[0] - 0.5) * JITTER
        ahead = world_x + (x - WIDTH / 2) / PAR
        out.append((x, MIN_H + r[1] * (MAX_H - MIN_H),
                    districts.of_chunk(districts.chunk_at(ahead)), r))
    return out


def draw(surface, cam_x, world_x, t):
    """The horizon at *world_x*, seen from a camera at *cam_x*."""
    here = slots(cam_x, world_x)
    for i, (x, h, district, r) in enumerate(here):
        # The next tower along, for anything that strings something between the two.
        nxt = (here[i + 1][0], here[i + 1][1]) if i + 1 < len(here) \
            and here[i + 1][2] is district else None
        RECIPES[district.skyline](surface, x, h, _palette(district), r, t, nxt)
