"""The in-run HUD: direction A, "Console" (docs/research/2026-10-22-rework-research.md, section 2).

Three clusters that stay where they are, each on a dark translucent plate.  Only the plates
are dark: the world behind them is never dimmed.

* Left, the droid's status: the integrity pips, then the dash and Breakthrough, each a keycap
  naming the player's own binding and a gauge of blocks, one per stretch of the recharge.  In the
  seam past the pips, a slot for the trap once it is earned: its charge filling from the foot,
  and the key that throws it; and one for Jet Boots' fuel once they are bought, draining as it
  burns, amber when low and red when dry.  Under the pips, at the end of the rows, the blaster's
  ammo: a cell for each charge with the worn blaster skin's round on it (a fireball, a bullet), lit
  in that skin's colours when loaded, filling from the foot while it comes back, flashing white as it
  loads and bursting as it is spent.  It takes room from the
  gauges, not the plate: a plate any wider pushed the Phantom's banner off the middle.  A strip
  under the plate names the mode, the revives left and the Daily's gap to the best.
* Centre: the distance, big, and the score under it (in the tutorial, its section).
* Right, the run's loot: the coins, the combo as a multiplier in a ring that drains with its
  grace clock, and each power-up and threat as a chip.

The game fills a State each frame (Game._hud_state); this module only reads it, so the HUD
can be drawn and tested without a run.  Watch turns what changed since the last frame into
the ages of the moments that animate (a coin picked up, a pip lost, a move ready).  draw()
returns a Layout of what went where, which the tests read.

Every surface that does not change from frame to frame is built once and cached, and the
caches are emptied if the render scale changes.
"""

import functools
import math
from dataclasses import dataclass, field

import pygame

from phantom_chase import coin_art
from phantom_chase import draw as gfx
from phantom_chase.render import text_surface
from phantom_chase.screen import FPS, WIDTH
from phantom_chase.trap import COLOUR as trap_colour
from phantom_chase.tuning import (
    HELI_DRIFT_PX,
    HELI_SCREEN_X,
    HUD_HELI_BOTTOM_PX,
    HUD_HELI_MARGIN_PX,
    HUD_MAX_FLASH_HZ,
    HUD_THREAT_BLINK_HZ,
    HUD_THREAT_BLINK_S,
)

VOID = (8, 8, 18)
WHITE = (255, 255, 255)
NEON_CYAN = (0, 255, 255)
NEON_PINK = (255, 0, 128)
NEON_GREEN = (0, 255, 100)
NEON_YELLOW = (255, 255, 0)
NEON_RED = (255, 50, 50)
NEON_ORANGE = (255, 100, 0)
NEON_BLUE = (0, 120, 255)

DASH_COLOUR, DASH_LIT = NEON_CYAN, (170, 255, 255)
BT_COLOUR, BT_LIT = (255, 150, 40), (255, 215, 130)     # the bulkhead amber Breakthrough smashes
FATIGUE = NEON_ORANGE
REVERSAL_COLOUR = (255, 220, 60)
TRAP_COLOUR = trap_colour      # the trap's lime
# Jet Boots' fuel: the droid's own thrust pink, amber once it runs low, red when the tank is dry
JET_COLOUR, JET_LOW_COLOUR, JET_EMPTY = (255, 90, 200), (255, 170, 40), (255, 70, 80)
# The blaster's ammo: each skin's colours and its round, drawn on its cells (AMMO_SKINS, below)
AMMO_COLOUR, AMMO_CORE, AMMO_DIM = (255, 50, 215), (60, 240, 255), (170, 40, 150)     # the Neural Bolt's
EFFECT_COLOUR = {'shield': (60, 150, 255), 'speed': NEON_YELLOW, 'magnet': NEON_PINK,
                 'bomb': NEON_ORANGE, 'gun': NEON_RED, 'jam': TRAP_COLOUR}

# Nothing on the right reaches left of this above HELI_BOTTOM, or it covers the heli bomber
HELI_CLEAR_X = HELI_SCREEN_X + HELI_DRIFT_PX + HUD_HELI_MARGIN_PX
HELI_BOTTOM = HUD_HELI_BOTTOM_PX

PLATE = (8, 8, 18, 205)
EDGE = (70, 78, 120, 255)
SS = 4                          # supersampling for the anti-aliased shapes
RING_STEPS = 120                # a ring's fill is drawn to the nearest of this many steps

# The left plate
LEFT_X, TOP, PAD = 12, 10, 12
PIPS_W, PIPS_H, PIP_GAP = 288, 24, 4
ROW_Y0, ROW_STEP, KEY_H = 42, 30, 26    # the first row's top inside the plate, the step to the next
KEY_MIN_W, KEY_MAX_W, KEY_SIZES = 76, 132, (15, 13, 12, 11)     # the word's room, past its mark
MARK, MARK_GAP = 18, 5          # a move's mark on its name plate, and the gap to the word
SLOT_W, SLOT_GAP = 44, 6
SLOT_KEY_H, SLOT_KEY_SIZES = 18, (13, 12, 11, 10)
AMMO_CELL_W, AMMO_CELL_GAP, AMMO_PAD = 16, 4, 4
STRIP_GAP, STRIP_H, STRIP_SIZE = 4, 24, 18
# The right side
RIGHT = pygame.Rect(HELI_CLEAR_X, TOP, WIDTH - 12 - HELI_CLEAR_X, 66)
COIN_SIZES = (48, 42, 36, 30, 26)
COIN_ICON = 34
COMBO_R = 36
CHIP, CHIP_GAP = 52, 8
# The combo sits under the coins, and the chips beside it start below the heli's clearance
CHIP_TOP = max(RIGHT.bottom + 12 + COMBO_R - CHIP // 2, HELI_BOTTOM + 4)
COMBO_C = (WIDTH - 12 - COMBO_R - 2, CHIP_TOP + CHIP // 2)

# The motion, in seconds
FLY_S = 0.3                     # the "+1" flying into the coin...
FLY_FADE_S = 0.15               # ...and fading as it lands
LAND_S = 0.24                   # when it lands: the count pulses
PULSE_S = 0.3
PIP_FLASH_S = 0.12              # a lost pip goes white once...
PIP_BREAK_S = 0.45              # ...then breaks off
HIT_S = 0.3                     # the plate answers a hit
READY_LIT_S, READY_GLOW_S = 0.25, 0.45
AMMO_LOAD_S, AMMO_SPENT_S = 0.5, 0.3    # a charge loading: white, then a glow; one spent: a magenta burst
COMBO_UP_S = 0.4                # a new tier: the multiplier pops and a ring bursts from the badge
COMBO_LOST_S = 0.9              # a lost combo: the badge's ring shatters and COMBO LOST fades under it
LOST_RED = (255, 70, 80)


# ---- what the game hands over ---------------------------------------------------------------

def blocks(cooldown_frames, block_s):
    """How many blocks a gauge is cut into: one per *block_s* of a plain recharge."""
    return max(1, round(cooldown_frames / (FPS * block_s)))


@dataclass
class Gauge:
    key: str                    # the binding, as the controls name it, for whatever is in hand
    frac: float                 # recharged, 0..1
    blocks: int                 # how many blocks the gauge is cut into
    ready: bool
    colour: tuple
    lit: tuple
    fatigue: bool = False       # back-to-back dashes: amber while it recharges slower


@dataclass
class Effect:
    kind: str                   # shield / speed / magnet / bomb / gun
    secs: float                 # seconds left
    frac: float                 # of its whole time left, 0..1, for the ring
    threat: bool = False
    label: str = ""             # a threat's name...
    detail: str = ""            # ...and what it is doing: "2s", "CHARGING 40%"
    detail_colour: tuple = WHITE

    def blinking(self):
        return self.threat and self.secs <= HUD_THREAT_BLINK_S

    def figure(self):
        """A threat's figure alone, as its ring shows it: "2s", "44%"."""
        return self.detail.split()[-1] if self.detail else ""


@dataclass
class Slot:
    """A socket on the status plate: the trap's charge, and Jet Boots' fuel.  The plate is as wide
    as its pips until something fills one."""
    label: str
    frac: float                 # charged, 0..1
    colour: tuple
    key: str = ""               # the binding that uses it, for its keycap
    ready: bool = False
    aiming: bool = False        # in hand and being aimed: it glows
    icon: str = ""              # its picture (ICONS): named apart from its label, JET BOOTS not JET


@dataclass
class Ammo:
    """The blaster's charges: one cell each, 1.0 loaded, the one coming back part full; *skin* the
    blaster skin worn (tuning.BLASTER_SKINS), whose round and colours the cells carry."""
    cells: tuple
    loaded: int
    skin: str = 'plasma'


@dataclass
class State:
    pips: int
    max_pips: int
    dash: Gauge | None          # None until the dash is owned
    bt: Gauge | None            # None until it first matters to a new player (Game.HUD_PARTS)
    hold: float = 0.0           # how far Holdback is speeding the recharges, 0..1
    hold_rate: float = 1.0      # the recharge rate it gives, as a multiple of the plain one
    slots: tuple = ()
    tags: tuple = ()            # (words, colour) for the strip: the mode, revives, the Daily's gap
    mode_colour: tuple = WHITE
    big: str = ""
    small: str = ""
    big_size: int = 56
    coins: int = 0
    combo: int = 0
    mult: int = 1
    combo_clock: float = 1.0    # the grace left before the combo breaks, 0..1 (1: nothing missed)
    combo_next: float | None = None     # the way to the next multiplier, 0..1; None at the top
    effects: list = field(default_factory=list)
    show_combo: bool = True     # the tutorial leaves it out: it never teaches it
    ammo: Ammo | None = None    # None without the blaster
    show_coins: bool = True     # not before a new player's first coin


@dataclass
class Moments:
    """How long ago each thing that animates happened, in seconds; None if not lately."""
    coin_age: float | None = None
    coin_gain: int = 0
    lost_age: float | None = None
    lost: range = range(0)      # which pips were just lost
    dash_ready_age: float | None = None
    bt_ready_age: float | None = None
    combo_up_age: float | None = None
    combo_lost_age: float | None = None
    combo_lost: int = 0         # how long the combo that was lost was
    ammo_ready_age: float | None = None     # a charge just loaded...
    ammo_ready_cell: int = 0                # ...into this cell
    ammo_spent_age: float | None = None     # a charge just fired...
    ammo_spent_cell: int = 0                # ...out of this one


class Watch:
    """Turns successive States into Moments, against the run's clock.

    A coin restarts the pickup's motion at most HUD_MAX_FLASH_HZ times a second: coins that
    come in faster, off a magnet, add to the "+N" already in flight instead.  A pip lost within
    that time of the last joins its flash rather than flashing again.
    """

    LONG_AGO = 99.0

    def __init__(self):
        self.run = None
        self.seen = None
        self.at = {}
        self.gain = 0
        self.lost = range(0)
        self.combo_lost = 0
        self.cell = {}

    def observe(self, run, st, now):
        if run is not self.run or self.seen is None:
            self.run, self.at, self.gain, self.lost, self.combo_lost = run, {}, 0, range(0), 0
            self.seen = self._snapshot(st)
            return Moments()
        coins, pips, dash, bt, mult, combo, ammo = self.seen
        if st.ammo is not None and ammo is not None:
            if st.ammo.loaded > ammo:
                self.at['ammo_ready'], self.cell['ready'] = now, st.ammo.loaded - 1
            elif st.ammo.loaded < ammo:
                self.at['ammo_spent'], self.cell['spent'] = now, st.ammo.loaded
        gap = 1 / HUD_MAX_FLASH_HZ
        if st.coins > coins:
            if now - self.at.get('coin', -self.LONG_AGO) >= gap:
                self.at['coin'], self.gain = now, st.coins - coins
            else:
                self.gain += st.coins - coins
        if st.pips < pips:
            if now - self.at.get('lost', -self.LONG_AGO) >= gap:
                self.at['lost'], self.lost = now, range(st.pips, pips)
            else:
                self.lost = range(st.pips, max(pips, self.lost.stop))
        if st.dash is not None and st.dash.ready and not dash:
            self.at['dash'] = now
        if st.bt is not None and st.bt.ready and bt is False:
            self.at['bt'] = now
        if st.mult > mult:
            self.at['combo'] = now
        # Lost: it only ever goes down by breaking, and a coin the same frame starts it at 1
        if combo > 1 and st.combo < combo and st.combo <= 2:
            self.at['combo_lost'], self.combo_lost = now, combo
        self.seen = self._snapshot(st)

        def age(key):
            when = self.at.get(key)
            return None if when is None else max(0.0, now - when)
        return Moments(coin_age=age('coin'), coin_gain=self.gain, lost_age=age('lost'), lost=self.lost,
                       dash_ready_age=age('dash'), bt_ready_age=age('bt'), combo_up_age=age('combo'),
                       combo_lost_age=age('combo_lost'), combo_lost=self.combo_lost,
                       ammo_ready_age=age('ammo_ready'), ammo_ready_cell=self.cell.get('ready', 0),
                       ammo_spent_age=age('ammo_spent'), ammo_spent_cell=self.cell.get('spent', 0))

    @staticmethod
    def _snapshot(st):
        return (st.coins, st.pips, st.dash is not None and st.dash.ready,
                None if st.bt is None else st.bt.ready, st.mult, st.combo,
                None if st.ammo is None else st.ammo.loaded)


@dataclass
class Layout:
    """What draw() put where, in the game's coordinates."""
    rects: dict = field(default_factory=dict)
    texts: list = field(default_factory=list)       # (name, words, ink rect, the plate it sits on)
    blocks: dict = field(default_factory=dict)      # gauge name -> blocks drawn
    pip_rects: list = field(default_factory=list)
    pulse: float = 1.0                              # the coin count's scale this frame
    fills: dict = field(default_factory=dict)       # chip name -> how full its threat ring is, 0..1
    moments: Moments = field(default_factory=Moments)
    t: float = 0.0


def clear_span(layout, top, bottom, margin=12):
    """(left, right): the stretch across the screen's middle that nothing of the HUD stands in
    between *top* and *bottom*, a *margin* off whatever is nearest on each side.  Words written
    across the top (the Phantom's banner) are fitted into it."""
    left, right = 0, WIDTH
    for rect in layout.rects.values():
        if rect.bottom <= top or rect.top >= bottom:
            continue
        if rect.centerx < WIDTH // 2:
            left = max(left, rect.right + margin)
        else:
            right = min(right, rect.left - margin)
    return left, right


# ---- easing --------------------------------------------------------------------------------

def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def out_cubic(t):
    return 1 - (1 - clamp(t)) ** 3


def mix(a, b, t):
    t = clamp(t)
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def pop(age, length, amount):
    """1 and a little more, once, just after something happened: a pulse, never a strobe."""
    if age is None or age >= length:
        return 1.0
    u = age / length
    return 1 + amount * math.sin(u * math.pi) * (1 - u)


# ---- cached shapes ---------------------------------------------------------------------------

_CACHED = []


def cached(maxsize):
    def wrap(fn):
        fn = functools.lru_cache(maxsize=maxsize)(fn)
        _CACHED.append(fn)
        return fn
    return wrap


def clear_caches():
    for fn in _CACHED:
        fn.cache_clear()


gfx.on_scale_change(clear_caches)


def _canvas(w, h, painter):
    """Paint at SS times the real pixels, then smooth down into a Canvas of (w, h) game units."""
    k = gfx.scale * SS
    big = pygame.Surface((max(1, round(w * k)), max(1, round(h * k))), pygame.SRCALPHA)
    painter(big, k)
    out = gfx.surface((w, h), pygame.SRCALPHA)
    pygame.transform.smoothscale(big, pygame.Surface.get_size(out), out)
    return out


def _arc_points(cx, cy, r, a0, a1, steps):
    return [(cx + r * math.cos(a), cy + r * math.sin(a))
            for a in (a0 + (a1 - a0) * i / steps for i in range(steps + 1))]


def ring(r, width, frac, colour):
    return _ring(r, width, round(clamp(frac) * RING_STEPS), colour)


@cached(512)
def _ring(r, width, steps, colour):
    """A ring of outer radius *r*, filled clockwise from the top for steps/RING_STEPS of the way."""
    frac = steps / RING_STEPS
    box = 2 * r + 2

    def paint(s, k):
        cx = cy = box * k / 2
        if frac >= 1:
            pygame.draw.circle(s, colour, (cx, cy), r * k, round(width * k))
        elif frac > 0:
            a0 = -math.pi / 2
            a1 = a0 + 2 * math.pi * frac
            n = max(6, int(90 * frac))
            pygame.draw.polygon(s, colour, _arc_points(cx, cy, r * k, a0, a1, n)
                                + _arc_points(cx, cy, (r - width) * k, a1, a0, n))
    return _canvas(box, box, paint)


@cached(64)
def disc(r, rgba):
    box = 2 * r + 2
    return _canvas(box, box, lambda s, k: pygame.draw.circle(s, rgba, (box * k / 2, box * k / 2), r * k))


@cached(128)
def rounded(w, h, rgba, radius, edge=None, edge_w=1):
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    gfx.rect(surf, rgba, (0, 0, w, h), border_radius=radius)
    if edge:
        gfx.rect(surf, edge, (0, 0, w, h), edge_w, border_radius=radius)
    return surf


def plate(surf, rect, rgba=PLATE, radius=10, edge=None, edge_w=1):
    """A dark translucent backing behind the HUD only: the world past it is never dimmed."""
    x, y, w, h = rect
    gfx.blit(surf, rounded(w, h, rgba, radius, edge, edge_w), (x, y))


@cached(64)
def _glow_box(w, h, colour, spread, radius):
    surf = pygame.Surface(gfx.sized((w + 2 * spread, h + 2 * spread)), pygame.SRCALPHA)
    pygame.draw.rect(surf, (*colour, 255), pygame.Rect(gfx.px(spread), gfx.px(spread), gfx.px(w), gfx.px(h)),
                     border_radius=gfx.px(radius))
    return gfx.wrap(pygame.transform.gaussian_blur(surf, max(1, gfx.px(spread // 2))))


def glow(surf, rect, colour, alpha, spread=8, radius=6):
    """A soft halo round *rect*: built once at full strength, faded with surface alpha."""
    if alpha <= 0:
        return
    x, y, w, h = rect
    img = _glow_box(w, h, colour, spread, radius)
    img.set_alpha(min(255, int(alpha)))
    gfx.blit(surf, img, (x - spread, y - spread))


@cached(32)
def _glow_disc(r, colour, spread):
    box = 2 * (r + spread)
    surf = pygame.Surface(gfx.sized((box, box)), pygame.SRCALPHA)
    pygame.draw.circle(surf, (*colour, 255), (gfx.px(box / 2), gfx.px(box / 2)), gfx.px(r))
    return gfx.wrap(pygame.transform.gaussian_blur(surf, max(1, gfx.px(spread // 2))))


def glow_disc(surf, centre, r, colour, alpha, spread=8):
    if alpha <= 0:
        return
    img = _glow_disc(r, colour, spread)
    img.set_alpha(min(255, int(alpha)))
    blit_centred(surf, img, centre)


def blit_centred(surf, img, centre, scale=1.0):
    if scale != 1.0:
        w, h = pygame.Surface.get_size(img)
        img = gfx.wrap(pygame.transform.smoothscale(img, (max(1, round(w * scale)), max(1, round(h * scale)))))
    w, h = img.get_size()
    gfx.blit(surf, img, (round(centre[0] - w / 2), round(centre[1] - h / 2)))


# ---- text ------------------------------------------------------------------------------------

@cached(256)
def _shadow(words, size, colour, alpha):
    mask = pygame.mask.from_surface(text_surface(words, size, colour))
    return gfx.wrap(mask.to_surface(setcolor=(0, 0, 0, alpha), unsetcolor=(0, 0, 0, 0)))


@cached(512)
def ink(words, size):
    """The rect the letters cover inside text_surface's box: what lines up with an icon beside it."""
    return text_surface(words, size, WHITE).get_bounding_rect()


def ink_width(words, size):
    return ink(words, size).w


def fit(words, sizes, width):
    """The largest of *sizes* at which *words* is no wider than *width*."""
    return next((s for s in sizes if ink_width(words, s) <= width), sizes[-1])


def text_ink(surf, words, size, colour, x, mid_y, anchor='left', shadow=170, scale=1.0):
    """Text whose ink (not its line box) is centred on *mid_y*; returns the ink's rect."""
    img = text_surface(words, size, colour)
    box = ink(words, size)
    if scale != 1.0:
        w, h = pygame.Surface.get_size(img)
        img = gfx.wrap(pygame.transform.smoothscale(img, (max(1, round(w * scale)), max(1, round(h * scale)))))
        box = pygame.Rect(box.x * scale, box.y * scale, box.w * scale, box.h * scale)
    top = mid_y - box.y - box.h / 2
    left = {'left': x - box.x, 'right': x - box.x - box.w}.get(anchor, x - box.x - box.w / 2)
    if shadow:
        sh = _shadow(words, size, colour, shadow)
        if scale != 1.0:
            w, h = pygame.Surface.get_size(sh)
            sh = gfx.wrap(pygame.transform.smoothscale(sh, (max(1, round(w * scale)), max(1, round(h * scale)))))
        gfx.blit(surf, sh, (round(left + 2), round(top + 2)))
    gfx.blit(surf, img, (round(left), round(top)))
    return pygame.Rect(round(left + box.x), round(top + box.y), round(box.w), round(box.h))


def text_at(surf, words, size, colour, pos, anchor='midtop'):
    """Text placed by its line box, with the drop shadow the HUD's open text always had."""
    img = text_surface(words, size, colour)
    r = img.get_rect(**{anchor: pos})
    gfx.blit(surf, _shadow(words, size, colour, 170), (r.x + 2, r.y + 2))
    gfx.blit(surf, img, r.topleft)
    b = ink(words, size)
    return pygame.Rect(r.x + b.x, r.y + b.y, b.w, b.h)


# ---- icons -----------------------------------------------------------------------------------

def _coin(c, s, S):
    coin_art.paint_face(s, S / 2, S / 2, S * 0.46)              # the street's coin, face-on


def _shield(c, s, S):
    p = [(x * S, y * S) for x, y in ((0.5, 0.06), (0.88, 0.2), (0.84, 0.56), (0.5, 0.94), (0.16, 0.56), (0.12, 0.2))]
    pygame.draw.polygon(s, (*c, 120), p)
    pygame.draw.polygon(s, c, p, max(1, round(S * 0.09)))
    pygame.draw.line(s, WHITE, (0.5 * S, 0.22 * S), (0.5 * S, 0.74 * S), max(1, round(S * 0.07)))


def _speed(c, s, S):
    p = [(x * S, y * S) for x, y in ((0.58, 0.04), (0.18, 0.56), (0.46, 0.56), (0.38, 0.96), (0.84, 0.4),
                                     (0.54, 0.4), (0.66, 0.04))]
    pygame.draw.polygon(s, c, p)
    pygame.draw.polygon(s, WHITE, p, max(1, round(S * 0.04)))


def _magnet(c, s, S):
    w, cx, cy, r = S * 0.2, S / 2, S * 0.44, S * 0.32
    pygame.draw.circle(s, c, (cx, cy), r, round(w), draw_top_left=True, draw_top_right=True)
    pygame.draw.rect(s, c, (cx - r, cy - 1, w, S * 0.3))
    pygame.draw.rect(s, c, (cx + r - w, cy - 1, w, S * 0.3))
    pygame.draw.rect(s, WHITE, (cx - r, cy + S * 0.24, w, S * 0.18))
    pygame.draw.rect(s, WHITE, (cx + r - w, cy + S * 0.24, w, S * 0.18))


def _bomb(c, s, S):
    pygame.draw.circle(s, (30, 22, 30), (S * 0.46, S * 0.58), S * 0.34)
    pygame.draw.circle(s, c, (S * 0.46, S * 0.58), S * 0.34, max(1, round(S * 0.08)))
    pygame.draw.line(s, c, (S * 0.66, S * 0.3), (S * 0.8, S * 0.14), max(1, round(S * 0.08)))
    pygame.draw.circle(s, NEON_YELLOW, (S * 0.84, S * 0.11), S * 0.09)
    pygame.draw.rect(s, WHITE, (S * 0.42, S * 0.4, S * 0.08, S * 0.2))
    pygame.draw.rect(s, WHITE, (S * 0.42, S * 0.66, S * 0.08, S * 0.08))


def _gun(c, s, S):
    w = max(1, round(S * 0.08))
    pygame.draw.circle(s, c, (S / 2, S / 2), S * 0.34, w)
    for a, b in (((0.5, 0.04), (0.5, 0.3)), ((0.5, 0.7), (0.5, 0.96)), ((0.04, 0.5), (0.3, 0.5)),
                 ((0.7, 0.5), (0.96, 0.5))):
        pygame.draw.line(s, c, (a[0] * S, a[1] * S), (b[0] * S, b[1] * S), w)
    pygame.draw.circle(s, WHITE, (S / 2, S / 2), S * 0.08)


def _heal(c, s, S):
    """The heal: a plus, its core white."""
    a, b, m = S * 0.16, S * 0.42, S / 2
    rr = max(1, round(S * 0.05))
    pygame.draw.rect(s, c, (m - a, m - b, 2 * a, 2 * b), border_radius=rr)
    pygame.draw.rect(s, c, (m - b, m - a, 2 * b, 2 * a), border_radius=rr)
    pygame.draw.rect(s, WHITE, (m - a * 0.35, m - b * 0.8, a * 0.7, b * 1.6))
    pygame.draw.rect(s, WHITE, (m - b * 0.8, m - a * 0.35, b * 1.6, a * 0.7))


def _surge(c, s, S):
    """The surge: a charge cell standing up, three bars lit."""
    body = pygame.Rect(S * 0.28, S * 0.16, S * 0.44, S * 0.76)
    pygame.draw.rect(s, WHITE, (S * 0.42, S * 0.06, S * 0.16, S * 0.12), border_radius=max(1, round(S * 0.03)))
    pygame.draw.rect(s, WHITE, body, max(1, round(S * 0.07)), border_radius=max(1, round(S * 0.08)))
    for k in range(3):
        pygame.draw.rect(s, c, (body.x + S * 0.08, body.bottom - S * 0.08 - (k + 1) * S * 0.2,
                                body.w - S * 0.16, S * 0.15), border_radius=max(1, round(S * 0.03)))


def _trap(c, s, S):
    """The trap: a mine on its base, two prongs and a lit core (phantom_chase/trap.py draws it so)."""
    w = max(1, round(S * 0.08))
    pygame.draw.ellipse(s, (14, 18, 30), (S * 0.08, S * 0.58, S * 0.84, S * 0.3))
    pygame.draw.ellipse(s, c, (S * 0.08, S * 0.58, S * 0.84, S * 0.3), w)
    for side in (-1, 1):
        pygame.draw.line(s, c, (S * (0.5 + side * 0.2), S * 0.6), (S * (0.5 + side * 0.36), S * 0.3), w)
    pygame.draw.rect(s, (14, 18, 30), (S * 0.32, S * 0.34, S * 0.36, S * 0.3), border_radius=max(1, round(S * 0.1)))
    pygame.draw.circle(s, c, (S * 0.5, S * 0.46), S * 0.13)
    pygame.draw.circle(s, WHITE, (S * 0.5, S * 0.46), S * 0.06)


def _jet(c, s, S):
    """Jet Boots: a boot, side on, with thrust flaring from its sole."""
    w = max(1, round(S * 0.08))
    boot = [(S * 0.3, S * 0.12), (S * 0.56, S * 0.12), (S * 0.56, S * 0.4), (S * 0.86, S * 0.48),
            (S * 0.86, S * 0.62), (S * 0.24, S * 0.62)]
    pygame.draw.polygon(s, (14, 18, 30), boot)
    pygame.draw.polygon(s, c, boot, w)
    for x0, x1, tip in ((0.3, 0.5, 0.95), (0.56, 0.76, 0.86)):
        flame = [(S * x0, S * 0.68), (S * x1, S * 0.68), (S * (x0 + x1) / 2, S * tip)]
        pygame.draw.polygon(s, c, flame)
        pygame.draw.polygon(s, WHITE, [(S * (x0 + 0.05), S * 0.68), (S * (x1 - 0.05), S * 0.68),
                                       (S * (x0 + x1) / 2, S * (0.68 + (tip - 0.68) * 0.55))])


def _jam(c, s, S):
    """Jammed: a signal broken by static -- a wave, torn in two, and a bar across it."""
    w = max(1, round(S * 0.09))
    left = [(S * (0.06 + 0.05 * i), S * (0.5 + 0.22 * math.sin(i * 1.3))) for i in range(8)]
    right = [(x + S * 0.5, y - S * 0.12) for x, y in left]
    pygame.draw.lines(s, c, False, left, w)
    pygame.draw.lines(s, c, False, right, w)
    pygame.draw.rect(s, WHITE, (S * 0.1, S * 0.24, S * 0.8, S * 0.08))
    pygame.draw.rect(s, WHITE, (S * 0.28, S * 0.74, S * 0.5, S * 0.06))


# ---- the moves' marks, on their name plates: one colour, the plate's lettering's ---------------

def _dash_mark(c, s, S):
    """Dash: two chevrons forward, with speed lines trailing."""
    w = max(2, round(S * 0.14))
    for x0 in (0.34, 0.58):
        pygame.draw.lines(s, c, False, [(S * x0, S * 0.2), (S * (x0 + 0.24), S * 0.5), (S * x0, S * 0.8)], w)
    for y, x0 in ((0.32, 0.04), (0.5, 0.0), (0.68, 0.04)):
        pygame.draw.line(s, c, (S * x0, S * y), (S * (x0 + 0.22), S * y), max(1, round(S * 0.08)))


def _breakthrough_mark(c, s, S):
    """Breakthrough: a bulkhead split by a deep jagged crack, two big shards thrown off it."""
    slab = [(S * 0.04, S * 0.1), (S * 0.5, S * 0.1), (S * 0.34, S * 0.32), (S * 0.52, S * 0.5),
            (S * 0.32, S * 0.7), (S * 0.46, S * 0.9), (S * 0.04, S * 0.9)]
    pygame.draw.polygon(s, c, slab)
    for pts in (((0.58, 0.08), (0.9, 0.2), (0.78, 0.42), (0.56, 0.32)),
                ((0.66, 0.54), (0.96, 0.62), (0.84, 0.9), (0.6, 0.78))):
        pygame.draw.polygon(s, c, [(S * x, S * y) for x, y in pts])


def _reversal_mark(c, s, S):
    """Reversal: the chase turns round -- a U-turn, its head pointing back the way it came."""
    w = max(2, round(S * 0.15))
    r = S * 0.24
    cx, cy = S * 0.6, S * 0.42
    arc = [(cx + r * math.sin(a), cy - r * math.cos(a)) for a in (i * math.pi / 12 for i in range(13))]
    pygame.draw.lines(s, c, False, [(S * 0.14, cy - r), (cx, cy - r)] + arc + [(S * 0.4, cy + r)], w)
    tip = S * 0.08
    pygame.draw.polygon(s, c, [(tip, cy + r), (S * 0.42, cy + r - S * 0.22), (S * 0.42, cy + r + S * 0.22)])


# The Phantom's, for a HUNT: its moves are on the plate where a chase has the droid's
def _ghost(c, s, S, cx, k=1.0, hollow=False):
    """The Phantom's hood and torn hem, its eyes cut out, *cx* across and *k* of the mark's size."""
    top, w, foot = S * (0.5 - 0.42 * k), S * 0.3 * k, S * (0.5 + 0.44 * k)
    x = S * cx
    hood = [(x + w * math.cos(a), top + w - w * math.sin(a)) for a in (i * math.pi / 10 for i in range(11))]
    hem = [(x - w, foot), (x - w / 2, foot - S * 0.13 * k), (x, foot), (x + w / 2, foot - S * 0.13 * k), (x + w, foot)]
    body = hood + hem
    if hollow:
        pygame.draw.polygon(s, c, body, max(2, round(S * 0.07)))
    else:
        pygame.draw.polygon(s, c, body)
    for side in (-1, 1):
        pygame.draw.circle(s, c if hollow else (0, 0, 0, 0), (x + side * w * 0.42, top + w * 1.15), S * 0.065 * k)


def _shoot_mark(c, s, S):
    """Shoot: a bolt, its trail behind it."""
    pygame.draw.circle(s, c, (S * 0.7, S * 0.5), S * 0.22)
    for y, x0 in ((0.32, 0.2), (0.5, 0.04), (0.68, 0.2)):
        pygame.draw.line(s, c, (S * x0, S * y), (S * 0.5, S * y), max(2, round(S * 0.1)))


def _stealth_mark(c, s, S):
    """Stealth: an outline of it and no more."""
    _ghost(c, s, S, 0.5, hollow=True)


def _rage_mark(c, s, S):
    """Rage: a flame."""
    pygame.draw.polygon(s, c, [(S * x, S * y) for x, y in (
        (0.52, 0.02), (0.6, 0.28), (0.76, 0.18), (0.88, 0.56), (0.74, 0.88), (0.5, 0.98), (0.26, 0.88), (0.12, 0.6),
        (0.26, 0.34), (0.36, 0.46))])
    pygame.draw.polygon(s, (0, 0, 0, 0), [(S * x, S * y) for x, y in ((0.52, 0.52), (0.66, 0.74), (0.5, 0.88), (0.36, 0.74))])


def _phase_mark(c, s, S):
    """Phase Shift: down through the street."""
    w = max(2, round(S * 0.12))
    for a, b in ((0.02, 0.3), (0.7, 0.98)):
        pygame.draw.line(s, c, (S * a, S * 0.42), (S * b, S * 0.42), w)
    pygame.draw.line(s, c, (S * 0.5, S * 0.04), (S * 0.5, S * 0.66), w)
    pygame.draw.polygon(s, c, [(S * 0.5, S * 0.98), (S * 0.24, S * 0.6), (S * 0.76, S * 0.6)])


def _ambush_mark(c, s, S):
    """Ambush: over it, and back at it from ahead."""
    w = max(2, round(S * 0.12))
    arc = [(S * (0.5 - 0.36 * math.cos(a)), S * (0.56 - 0.44 * math.sin(a))) for a in (i * math.pi / 12 for i in range(13))]
    pygame.draw.lines(s, c, False, arc, w)
    pygame.draw.line(s, c, (S * 0.86, S * 0.54), (S * 0.86, S * 0.78), w)
    pygame.draw.line(s, c, (S * 0.9, S * 0.78), (S * 0.5, S * 0.78), w)
    pygame.draw.polygon(s, c, [(S * 0.28, S * 0.78), (S * 0.56, S * 0.58), (S * 0.56, S * 0.98)])


def _split_mark(c, s, S):
    """Split: two of it."""
    _ghost(c, s, S, 0.28, 0.82)
    _ghost(c, s, S, 0.74, 0.82, hollow=True)


def _medal(colour, s, S, kind):
    """A mission's medal: a hexagon in its colour, ringed in dark, with a check for a mission done
    or chevrons for a rank gained, in dark."""
    hexagon = [(S / 2 + S * 0.46 * math.cos(math.pi / 3 * i + math.pi / 6),
                S / 2 + S * 0.46 * math.sin(math.pi / 3 * i + math.pi / 6)) for i in range(6)]
    pygame.draw.polygon(s, VOID, hexagon)
    inner = [(S / 2 + (x - S / 2) * 0.84, S / 2 + (y - S / 2) * 0.84) for x, y in hexagon]
    pygame.draw.polygon(s, colour, inner)
    pygame.draw.polygon(s, mix(colour, WHITE, 0.5), inner, max(1, round(S * 0.05)))
    w = max(2, round(S * 0.11))
    if kind == 'rank':
        for y0 in (0.36, 0.56):
            pygame.draw.lines(s, VOID, False, [(S * 0.3, S * (y0 + 0.12)), (S * 0.5, S * y0),
                                               (S * 0.7, S * (y0 + 0.12))], w)
    else:
        pygame.draw.lines(s, VOID, False, [(S * 0.3, S * 0.52), (S * 0.44, S * 0.66), (S * 0.71, S * 0.36)], w)


@cached(16)
def medal(kind, size):
    """A mission's medal, *size* square: 'mission' (green, a check) or 'rank' (yellow, chevrons)."""
    colour = NEON_YELLOW if kind == 'rank' else NEON_GREEN
    return _canvas(size, size, lambda big, k: _medal(colour, big, k * size, kind))


# ---- what ended a run: a badge for each cause, for the result card ----------------------------

def _cause_phantom(c, s, S):
    """The Phantom: its hooded head, its slit eyes lit."""
    hood = [(S * 0.5, S * 0.16), (S * 0.74, S * 0.3), (S * 0.8, S * 0.62), (S * 0.68, S * 0.84),
            (S * 0.32, S * 0.84), (S * 0.2, S * 0.62), (S * 0.26, S * 0.3)]
    pygame.draw.polygon(s, (30, 12, 40), hood)
    pygame.draw.polygon(s, c, hood, max(1, round(S * 0.05)))
    for x0, x1 in ((0.3, 0.46), (0.54, 0.7)):
        pygame.draw.polygon(s, c, [(S * x0, S * 0.5), (S * x1, S * 0.54), (S * x1, S * 0.6), (S * x0, S * 0.56)])


def _cause_phantom_shot(c, s, S):
    """The Phantom's shot: an orb coming in, its trail behind it."""
    for i, (x, r) in enumerate(((0.26, 0.06), (0.4, 0.09), (0.66, 0.2))):
        pygame.draw.circle(s, c, (S * x, S * (0.62 - 0.12 * i)), S * r)
    pygame.draw.circle(s, WHITE, (S * 0.68, S * 0.36), S * 0.08)


def _cause_cyber_gun(c, s, S):
    """The Cyber Gun: its crosshair."""
    w = max(2, round(S * 0.08))
    pygame.draw.circle(s, c, (S / 2, S / 2), S * 0.28, w)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(s, c, (S / 2 + dx * S * 0.12, S / 2 + dy * S * 0.12),
                         (S / 2 + dx * S * 0.38, S / 2 + dy * S * 0.38), w)
    pygame.draw.circle(s, c, (S / 2, S / 2), S * 0.05)


def _cause_bomb(c, s, S):
    """A bomb: its round body, a cap, and a lit fuse."""
    pygame.draw.circle(s, c, (S * 0.46, S * 0.58), S * 0.24)
    pygame.draw.rect(s, c, (S * 0.52, S * 0.26, S * 0.14, S * 0.12))
    pygame.draw.line(s, c, (S * 0.6, S * 0.28), (S * 0.72, S * 0.18), max(1, round(S * 0.05)))
    pygame.draw.circle(s, WHITE, (S * 0.74, S * 0.16), S * 0.06)
    pygame.draw.circle(s, VOID, (S * 0.38, S * 0.5), S * 0.06)


def _cause_spikes(c, s, S):
    """Spikes: three, the middle one tallest."""
    for x, top in ((0.28, 0.36), (0.5, 0.2), (0.72, 0.36)):
        pygame.draw.polygon(s, c, [(S * (x - 0.12), S * 0.78), (S * x, S * top), (S * (x + 0.12), S * 0.78)])
    pygame.draw.rect(s, c, (S * 0.14, S * 0.76, S * 0.72, S * 0.06))


def _cause_laser_gate(c, s, S):
    """A laser gate: two posts, a beam between them."""
    for x in (0.2, 0.72):
        pygame.draw.rect(s, c, (S * x, S * 0.2, S * 0.08, S * 0.62))
    for y in (0.36, 0.52, 0.68):
        pygame.draw.line(s, WHITE, (S * 0.28, S * y), (S * 0.72, S * y), max(1, round(S * 0.04)))


def _cause_pit(c, s, S):
    """The gap: the street broken off either side, and the way down."""
    w = max(2, round(S * 0.08))
    pygame.draw.line(s, c, (S * 0.12, S * 0.38), (S * 0.34, S * 0.38), w)
    pygame.draw.line(s, c, (S * 0.66, S * 0.38), (S * 0.88, S * 0.38), w)
    pygame.draw.line(s, c, (S * 0.5, S * 0.3), (S * 0.5, S * 0.68), w)
    pygame.draw.polygon(s, c, [(S * 0.38, S * 0.62), (S * 0.62, S * 0.62), (S * 0.5, S * 0.82)])


# The cause's painter and its colour: the ring round the badge and the picture in it
CAUSES = {'phantom': (_cause_phantom, (255, 60, 110)), 'phantom_shot': (_cause_phantom_shot, (255, 60, 110)),
          'cyber_gun': (_cause_cyber_gun, NEON_RED), 'bomb': (_cause_bomb, NEON_ORANGE),
          'spikes': (_cause_spikes, (210, 218, 236)), 'laser_gate': (_cause_laser_gate, (255, 70, 200)),
          'pit': (_cause_pit, (120, 160, 255))}


@cached(16)
def cause_badge(kind, size):
    """What ended a run, *size* square: its picture on a dark disc ringed in its colour."""
    paint, colour = CAUSES[kind]

    def both(big, k):
        S = k * size
        pygame.draw.circle(big, (14, 12, 26), (S / 2, S / 2), S * 0.48)
        pygame.draw.circle(big, colour, (S / 2, S / 2), S * 0.48, max(2, round(S * 0.06)))
        inner = pygame.Surface((round(S * 0.74), round(S * 0.74)), pygame.SRCALPHA)
        paint(colour, inner, S * 0.74)
        big.blit(inner, (S * 0.13, S * 0.13))
    return _canvas(size, size, both)


MARKS = {'dash': _dash_mark, 'breakthrough': _breakthrough_mark, 'reversal': _reversal_mark, 'shoot': _shoot_mark,
         'stealth': _stealth_mark, 'rage': _rage_mark, 'phase_shift': _phase_mark, 'ambush': _ambush_mark, 'split': _split_mark}


@cached(32)
def mark(kind, size, colour):
    """A move's mark, *size* square, in *colour*: drawn in the plate's lettering's colour."""
    return _canvas(size, size, lambda big, k: MARKS[kind](colour, big, k * size))


@cached(64)
def badge(kind, size, colour, lit):
    """A move that is ready, as a coin of its own colour with its mark on it; *lit*, ringed in white."""
    def paint(big, k):
        mid, r = big.get_width() / 2, big.get_width() / 2
        pygame.draw.circle(big, VOID, (mid, mid), r)
        pygame.draw.circle(big, WHITE if lit else mix(colour, WHITE, 0.35), (mid, mid), r - 1.5 * k)
        pygame.draw.circle(big, mix(colour, VOID, 0.2), (mid, mid), r - (4 if lit else 3) * k)
        at = big.get_width() * 0.2
        side = big.get_width() - 2 * at
        layer = pygame.Surface((int(side), int(side)), pygame.SRCALPHA)
        MARKS[kind](WHITE, layer, side)
        big.blit(layer, (at, at))
    return _canvas(size, size, paint)


ICONS = {'coin': _coin, 'shield': _shield, 'speed': _speed, 'magnet': _magnet, 'bomb': _bomb, 'gun': _gun,
         'trap': _trap, 'jam': _jam, 'jet': _jet, 'heal': _heal, 'surge': _surge}
ICON_COLOUR = {'shield': NEON_BLUE, 'speed': NEON_YELLOW, 'magnet': NEON_PINK, 'bomb': NEON_ORANGE, 'gun': NEON_RED,
               'trap': TRAP_COLOUR, 'jam': TRAP_COLOUR, 'jet': JET_COLOUR, 'heal': NEON_GREEN,
               'surge': (255, 220, 60)}


@cached(32)
def icon(kind, size):
    paint = ICONS[kind]
    colour = ICON_COLOUR.get(kind, WHITE)
    return _canvas(size, size, lambda big, k: paint(colour, big, k * size))


# ---- the left plate: the droid's status -------------------------------------------------------

def pip_colour(left, total, t):
    """Green, yellow under half, and the last one pulsing red (at under 2 Hz)."""
    if left == 1:
        p = round(abs(math.sin(t * 6)) * 12) / 12           # in steps, so each is built once
        return (255, int(60 + 80 * p), int(60 + 60 * p))
    return NEON_GREEN if left > total // 2 else NEON_YELLOW


@cached(64)
def pip(w, h, col):
    """A whole pip: its face, the shade along its foot and the glint along its top."""
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    gfx.rect(surf, col, (0, 0, w, h), border_radius=3)
    gfx.rect(surf, mix(col, VOID, 0.45), (0, h - 6, w, 6), border_bottom_left_radius=3, border_bottom_right_radius=3)
    if w > 8:
        gfx.rect(surf, mix(col, WHITE, 0.6), (3, 3, w - 6, 3), border_radius=1)
    return surf


@cached(8)
def socket(w, h):
    """Where a pip was."""
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    gfx.rect(surf, (44, 14, 24), (0, 0, w, h), border_radius=3)
    gfx.rect(surf, (110, 36, 56), (0, 0, w, h), 2, border_radius=3)
    return surf


def ammo_width(ammo):
    """The ammo's cells, side by side: taken off the end of the gauges."""
    if ammo is None:
        return 0
    n = len(ammo.cells)
    return n * AMMO_CELL_W + (n - 1) * AMMO_CELL_GAP + 2 * AMMO_PAD


def left_rect(st):
    rows = max((st.dash is not None) + (st.bt is not None), st.ammo is not None)
    w = PAD + PIPS_W + PAD + sum(slot_width(slot) + SLOT_GAP for slot in st.slots)
    return pygame.Rect(LEFT_X, TOP, w, ROW_Y0 + rows * ROW_STEP + 2)


def _pips(surf, st, mo, t, box, out):
    x0, y0, n = box.x + PAD, box.y + 10, max(1, st.max_pips)
    bw = (PIPS_W - PIP_GAP * (n - 1)) / n
    breaking = mo.lost_age is not None and mo.lost_age < PIP_FLASH_S + PIP_BREAK_S
    for i in range(n):
        x = round(x0 + i * (bw + PIP_GAP))
        r = pygame.Rect(x, y0, round(x0 + (i + 1) * (bw + PIP_GAP) - PIP_GAP) - x, PIPS_H)
        out.pip_rects.append(r)
        if i < st.pips:
            gfx.blit(surf, pip(r.w, r.h, pip_colour(st.pips, n, t)), r.topleft)
        else:
            gfx.blit(surf, socket(r.w, r.h), r.topleft)
        if breaking and i in mo.lost:              # one white flash, then it breaks off its socket
            a = mo.lost_age
            if a < PIP_FLASH_S:
                gfx.rect(surf, WHITE, r.inflate(4, 4), border_radius=4)
            else:
                u = clamp((a - PIP_FLASH_S) / PIP_BREAK_S)
                k = 1 - 0.7 * out_cubic(u)
                core = r.inflate(-round(r.w * (1 - k)), -round(r.h * (1 - k)))
                if core.w > 0 and core.h > 0:
                    img = rounded(core.w, core.h, (*NEON_RED, 255), 2)
                    img.set_alpha(int(255 * (1 - u)))
                    gfx.blit(surf, img, core.topleft)
                    img.set_alpha(None)
                ring_r = r.inflate(round(14 * out_cubic(u)), round(10 * out_cubic(u)))
                halo = rounded(ring_r.w, ring_r.h, (0, 0, 0, 0), 5, (*WHITE, 255), 2)
                halo.set_alpha(int(230 * (1 - u)))
                gfx.blit(surf, halo, ring_r.topleft)
                halo.set_alpha(None)


def _keycap(surf, words, x, y, w, colour, lit, out, name, glyph=None):
    """A move's name plate: lit, filled in its colour with dark lettering; not, dark with its
    lettering in colour.  With a *glyph*, the move's mark leads the word, in the lettering's colour."""
    room = MARK + MARK_GAP if glyph else 0
    size = fit(words, KEY_SIZES, w - 10 - room)
    ink_c = VOID if lit else colour
    if lit:
        plate(surf, (x, y, w, KEY_H), (*colour, 255), 5)
    else:
        plate(surf, (x, y, w, KEY_H), (8, 8, 18, 200), 5, (*colour, 255), 2)
    if glyph:
        blit_centred(surf, mark(glyph, MARK, ink_c), (x + 7 + MARK / 2, y + KEY_H / 2))
        out.rects[f'{name}_mark'] = pygame.Rect(x + 7, y + (KEY_H - MARK) // 2, MARK, MARK)
    r = text_ink(surf, words, size, ink_c, x + room / 2 + w / 2, y + KEY_H / 2, anchor='centre', shadow=0)
    key = pygame.Rect(x, y, w, KEY_H)
    out.rects[name] = key
    out.texts.append((name, words, r, key))


def key_width(st):
    """One width for both keycaps, so their gauges start together: as wide as the longer label."""
    keys = [g.key for g in (st.dash, st.bt) if g is not None]
    need = max(ink_width(k, KEY_SIZES[0]) + round(KEY_H * 0.7) for k in keys) + MARK + MARK_GAP
    return int(clamp(need, KEY_MIN_W + MARK + MARK_GAP, KEY_MAX_W + MARK + MARK_GAP))


GAUGE_GAP = 3


def _block_rects(w, h, segs):
    """Where a gauge's blocks sit, inside a gauge at (0, 0)."""
    sw = (w - 4 - GAUGE_GAP * (segs - 1)) / segs
    out = []
    for i in range(segs):
        sx = 2 + i * (sw + GAUGE_GAP)
        out.append(pygame.Rect(round(sx), 2, round(sx + sw) - round(sx), h - 4))
    return out


@cached(16)
def _track(w, h, segs):
    """A gauge with nothing in it: the groove and its empty blocks, drawn once."""
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    gfx.rect(surf, (22, 22, 40), (0, 0, w, h), border_radius=3)
    for seg in _block_rects(w, h, segs):
        gfx.rect(surf, (38, 38, 62), seg, border_radius=2)
    return surf


def _gauge(surf, x, y, w, h, g, hold, hold_rate, t, ready_age):
    segs = max(1, g.blocks)
    colour = FATIGUE if g.fatigue else g.colour
    lit = g.lit
    held = hold > 0 and not g.ready
    if held:                                        # Holdback is hurrying it: brighter, with a halo
        glow(surf, (x, y, w, h), lit, 150 * hold, 9, 4)
        colour = mix(colour, lit, hold)
    fresh = ready_age is not None and ready_age < READY_LIT_S
    gfx.blit(surf, _track(w, h, segs), (x, y))
    for i, seg in enumerate(_block_rects(w, h, segs)):
        fill = clamp(g.frac * segs - i)
        if fill <= 0:
            break
        seg = seg.move(x, y)
        part = pygame.Rect(seg.x, seg.y, max(2, round(seg.w * fill)), seg.h)
        gfx.rect(surf, lit if g.ready and fresh else colour, part, border_radius=2)
        if fill < 1:                                # the filling edge, white-hot
            gfx.rect(surf, WHITE, (part.right - 2, part.y, 2, part.h))
    if held:                                        # chevrons marching through what is left
        left = x + 2 + g.frac * (w - 4)
        span = x + w - 4 - left
        if span > 14:
            clip = surf.get_clip()
            gfx.set_clip(surf, pygame.Rect(round(left) + 2, y, round(span), h))
            step = 14
            off = (t * 30 * hold_rate) % step
            for k in range(int(span // step) + 2):
                cx = left + k * step + off - step
                gfx.lines(surf, mix(lit, (40, 40, 60), 0.15), False,
                          [(cx, y + 4), (cx + 5, y + h / 2), (cx, y + h - 4)], 2)
            gfx.set_clip(surf, clip)
    if g.ready and ready_age is not None and ready_age < READY_GLOW_S:    # the "ready" pop, once
        u = ready_age / READY_GLOW_S
        glow(surf, (x, y, w, h), lit, 220 * (1 - u), 6 + int(10 * u), 4)
    return segs


def _row(surf, st, g, y, kw, ready_age, box, out, name):
    kx = box.x + PAD
    keycol = FATIGUE if g.fatigue else g.colour
    if g.ready and pop(ready_age, 0.35, 0.18) != 1.0:
        glow(surf, (kx, y, kw, KEY_H), g.lit, 160, 6, 5)
    _keycap(surf, g.key, kx, y, kw, keycol, g.ready, out, f'{name}_key',
            glyph='dash' if name == 'dash' else 'breakthrough')
    gx = kx + kw + 8
    end = box.x + PAD + PIPS_W - (ammo_width(st.ammo) + 6 if st.ammo is not None else 0)
    rect = pygame.Rect(gx, y + 2, end - gx, KEY_H - 4)
    out.blocks[name] = _gauge(surf, *rect, g, st.hold, st.hold_rate, out.t, ready_age)
    out.rects[f'{name}_gauge'] = rect


def slot_width(slot):
    """A slot is as wide as its keycap needs, from SLOT_W up to a gauge keycap's widest."""
    words = slot.key or slot.label
    return int(clamp(ink_width(words, SLOT_KEY_SIZES[0]) + 14, SLOT_W, KEY_MAX_W))


def _slot(surf, x, y, w, h, slot, box, out, i):
    """A socket on the plate: its icon over a keycap, the charge filling it from the foot.  A
    dashed outline while it charges; once ready, a lit edge, and a glow while it is aimed."""
    col, lit = slot.colour, mix(slot.colour, WHITE, 0.55)
    if slot.aiming:
        glow(surf, (x, y, w, h), lit, 170, 8, 5)
    gfx.rect(surf, (16, 16, 30), (x, y, w, h), border_radius=5)
    well = pygame.Rect(x + 3, y + 3, w - 6, h - SLOT_KEY_H - 9)
    if slot.frac > 0:
        fill = round(well.h * clamp(slot.frac))
        shade = mix(col, VOID, 0.3 if slot.aiming else 0.5 if slot.ready else 0.72)   # dark enough for its icon
        gfx.rect(surf, shade, (well.x, well.bottom - fill, well.w, fill), border_radius=3)
        if not slot.ready:                          # the filling edge, white-hot
            gfx.rect(surf, WHITE, (well.x, well.bottom - fill, well.w, 2))
    if slot.ready:
        gfx.rect(surf, lit if slot.aiming else col, (x, y, w, h), 2, border_radius=5)
    else:
        dash = (70, 70, 100)
        for sx in range(x + 3, x + w - 3, 7):
            gfx.line(surf, dash, (sx, y), (min(sx + 3, x + w - 3), y), 2)
            gfx.line(surf, dash, (sx, y + h - 1), (min(sx + 3, x + w - 3), y + h - 1), 2)
        for sy in range(y + 3, y + h - 3, 7):
            gfx.line(surf, dash, (x, sy), (x, min(sy + 3, y + h - 3)), 2)
            gfx.line(surf, dash, (x + w - 1, sy), (x + w - 1, min(sy + 3, y + h - 3)), 2)
    kind = slot.icon
    if kind in ICONS:
        img = icon(kind, max(12, min(26, well.h - 6, w - 12)))
        if not slot.ready:
            img = img.copy()
            img.set_alpha(110)
        blit_centred(surf, img, well.center)
    rect = pygame.Rect(x, y, w, h)
    out.rects[f'slot_{i}'] = rect
    key = pygame.Rect(x + 3, y + h - SLOT_KEY_H - 3, w - 6, SLOT_KEY_H)
    words = slot.key or slot.label
    size = fit(words, SLOT_KEY_SIZES, key.w - 6)
    if slot.ready:
        plate(surf, key, (*col, 255), 4)
        r = text_ink(surf, words, size, VOID, key.centerx, key.centery, anchor='centre', shadow=0)
    else:
        plate(surf, key, (8, 8, 18, 220), 4, (*mix(col, VOID, 0.5), 255), 1)
        r = text_ink(surf, words, size, mix(col, (100, 100, 130), 0.5), key.centerx, key.centery,
                     anchor='centre', shadow=0)
    out.rects[f'slot_{i}_key'] = key
    out.texts.append((f'slot_{i}', words, r, rect))


FIRE_INK, FIRE_OUTER, FIRE_MID, FIRE_CORE = (70, 14, 0), (255, 96, 16), (255, 205, 70), (255, 252, 228)


@cached(32)
def _cell_fireball(w, h):
    """The Plasma Fireball's round, standing in its cell: a round white-hot core at the top and three
    flame tongues trailing down from it, the middle one longest, ringed in dark so it reads on the
    cell's own orange."""
    def paint(s, k):
        cx, cy, r = w / 2 * k, h * 0.32 * k, min(w * 0.42, h * 0.2) * k

        def tongue(dx, length, half):
            tip = (cx + dx * k, cy + length * k)
            return [(cx - half * k + dx * 0.3 * k, cy), (cx + half * k + dx * 0.3 * k, cy), tip]
        tongues = [tongue(-w * 0.26, h * 0.46, w * 0.22), tongue(w * 0.26, h * 0.46, w * 0.22),
                   tongue(0, h * 0.62, w * 0.3)]
        for poly in tongues:                                    # the dark rim round all of it
            pygame.draw.polygon(s, FIRE_INK, poly, round(3 * k))
        pygame.draw.circle(s, FIRE_INK, (cx, cy), r + 1.5 * k)
        for poly in tongues:
            pygame.draw.polygon(s, FIRE_OUTER, poly)
        inner = [(cx - w * 0.16 * k, cy), (cx + w * 0.16 * k, cy), (cx, cy + h * 0.42 * k)]
        pygame.draw.polygon(s, FIRE_MID, inner)
        pygame.draw.circle(s, FIRE_OUTER, (cx, cy), r)
        pygame.draw.circle(s, FIRE_MID, (cx, cy), r * 0.78)
        pygame.draw.circle(s, FIRE_CORE, (cx - r * 0.12, cy - r * 0.12), r * 0.5)
    return _canvas(w, h, paint)


@cached(32)
def _cell_bullet(w, h):
    """The Neural Bolt's round, standing in its cell: a cyan bullet -- a pointed ogive tip, a straight
    body, a magenta band at its base -- with a white glint down it, ringed in dark."""
    def paint(s, k):
        cx, half = w / 2 * k, w * 0.25 * k
        tip, shoulder, base = h * 0.08 * k, h * 0.4 * k, h * 0.9 * k
        steps = [i * math.pi / 2 / 8 for i in range(1, 8)]
        body = ([(cx - half, base), (cx - half, shoulder)]
                + [(cx - half * math.cos(a), shoulder - (shoulder - tip) * math.sin(a)) for a in steps]
                + [(cx, tip)]
                + [(cx + half * math.cos(a), shoulder - (shoulder - tip) * math.sin(a)) for a in reversed(steps)]
                + [(cx + half, shoulder), (cx + half, base)])
        pygame.draw.polygon(s, (20, 6, 30), body, round(3 * k))
        pygame.draw.polygon(s, AMMO_CORE, body)
        pygame.draw.rect(s, (255, 120, 235), (cx - half, base - h * 0.14 * k, 2 * half, h * 0.14 * k))
        pygame.draw.line(s, WHITE, (cx - half * 0.35, shoulder - h * 0.08 * k),
                         (cx - half * 0.35, base - h * 0.2 * k), max(1, round(1.6 * k)))
    return _canvas(w, h, paint)


@dataclass(frozen=True)
class AmmoSkin:
    """How a blaster skin's charges look on the HUD: its cell lit, filling, empty, and its round."""
    lit: tuple
    dim: tuple
    off: tuple          # an empty cell's rim
    socket: tuple
    icon: object        # (w, h) -> the round, cached


AMMO_SKINS = {
    'plasma': AmmoSkin((236, 112, 22), (150, 62, 14), (130, 70, 40), (44, 24, 16), _cell_fireball),
    'neural': AmmoSkin(AMMO_COLOUR, AMMO_DIM, (110, 50, 110), (36, 20, 44), _cell_bullet),
}


def _ammo(surf, x, y, w, h, ammo, mo, out):
    """The blaster's charges: a cell each.  Loaded, a cell lit in the worn skin's colour with its round
    on it; coming back, filling from the foot with a white-hot edge; empty, a dark socket.  The cell
    that just loaded goes white and glows; the one just fired bursts and drains."""
    look = AMMO_SKINS.get(ammo.skin, AMMO_SKINS['plasma'])
    gfx.rect(surf, (16, 16, 30), (x, y, w, h), border_radius=5)
    ready_age, spent_age = mo.ammo_ready_age, mo.ammo_spent_age
    for i, frac in enumerate(ammo.cells):
        r = pygame.Rect(x + AMMO_PAD + i * (AMMO_CELL_W + AMMO_CELL_GAP), y + 3, AMMO_CELL_W, h - 6)
        out.rects[f'ammo_cell_{i}'] = r
        loaded = frac >= 1.0
        fresh = ready_age is not None and ready_age < AMMO_LOAD_S and mo.ammo_ready_cell == i and loaded
        spent = spent_age is not None and spent_age < AMMO_SPENT_S and mo.ammo_spent_cell == i and not loaded
        if fresh:
            glow(surf, r, WHITE if ready_age < 0.12 else look.lit, 230 * (1 - ready_age / AMMO_LOAD_S), 8, 4)
        gfx.rect(surf, look.socket, r, border_radius=4)                     # the socket
        if loaded:
            colour = WHITE if fresh and ready_age < 0.12 else look.lit
            gfx.rect(surf, colour, r, border_radius=4)
            blit_centred(surf, look.icon(r.w - 2, min(r.h - 6, 28)), r.center)
        elif frac > 0:
            fill = max(2, round(r.h * frac))
            gfx.rect(surf, look.dim, (r.x, r.bottom - fill, r.w, fill), border_radius=3)
            gfx.rect(surf, WHITE, (r.x, r.bottom - fill, r.w, 2))           # the filling edge, white-hot
        gfx.rect(surf, look.lit if loaded else look.off, r, 2, border_radius=4)
        if spent:
            u = spent_age / AMMO_SPENT_S
            ring = r.inflate(round(10 * out_cubic(u)), round(10 * out_cubic(u)))
            halo = rounded(ring.w, ring.h, (0, 0, 0, 0), 5, (*look.lit, 255), 2)
            halo.set_alpha(int(255 * (1 - u)))
            gfx.blit(surf, halo, ring.topleft)
            halo.set_alpha(None)
    out.rects['ammo'] = pygame.Rect(x, y, w, h)


def draw_left(surf, st, mo, t, out):
    box = left_rect(st)
    out.rects['left'] = box
    hit = mo.lost_age is not None and mo.lost_age < HIT_S
    if hit:                                         # the plate answers the hit once: a red halo
        glow(surf, box, NEON_RED, 200 * (1 - mo.lost_age / HIT_S), 12, 10)
    plate(surf, box, PLATE, 10, (*NEON_RED, 255) if hit else EDGE, 3 if hit else 2)
    gfx.rect(surf, st.mode_colour, (box.x + 2, box.y + 8, 3, box.h - 16), border_radius=2)   # the mode's spine
    _pips(surf, st, mo, t, box, out)
    kw = key_width(st) if st.dash or st.bt else 0
    y = box.y + ROW_Y0
    if st.dash is not None:
        _row(surf, st, st.dash, y, kw, mo.dash_ready_age, box, out, 'dash')
        y += ROW_STEP
    if st.bt is not None:
        _row(surf, st, st.bt, y, kw, mo.bt_ready_age, box, out, 'bt')
        y += ROW_STEP
    if st.ammo is not None:                         # the blaster's ammo, at the end of the rows
        w = ammo_width(st.ammo)
        top = box.y + ROW_Y0
        _ammo(surf, box.x + PAD + PIPS_W - w, top, w, max(ROW_STEP, y - top) - ROW_STEP + KEY_H, st.ammo, mo, out)
    sx = box.x + PAD + PIPS_W + PAD
    for i, slot in enumerate(st.slots):             # the seam past the pips
        w = slot_width(slot)
        _slot(surf, sx, box.y + 10, w, box.h - 20, slot, box, out, i)
        sx += w + SLOT_GAP
    _strip(surf, st, box, out)


def _strip(surf, st, box, out):
    """The mode, the revives left and the Daily's gap to the best, in small type under the plate."""
    if not st.tags:
        return
    w = sum(ink_width(words, STRIP_SIZE) for words, _ in st.tags) + 18 * len(st.tags) + 4
    strip = pygame.Rect(box.x, box.bottom + STRIP_GAP, w, STRIP_H)
    plate(surf, strip, PLATE, 6)
    out.rects['strip'] = strip
    x = strip.x + 10
    for i, (words, colour) in enumerate(st.tags):
        r = text_ink(surf, words, STRIP_SIZE, colour, x, strip.y + STRIP_H / 2, shadow=0)
        out.texts.append((f'tag_{i}', words, r, strip))
        x = r.right + 18


# ---- the centre --------------------------------------------------------------------------------

def draw_centre(surf, st, out):
    r = text_at(surf, st.big, st.big_size, WHITE, (WIDTH // 2, 12))
    out.texts.append(('centre_big', st.big, r, surf.get_rect()))
    r = text_at(surf, st.small, 26, (208, 214, 234), (WIDTH // 2, 58))
    out.texts.append(('centre_small', st.small, r, surf.get_rect()))


# ---- the right side: the run's loot --------------------------------------------------------------

def _coins(surf, st, mo, out):
    box = RIGHT
    right, mid = box.right - 14, box.y + box.h // 2
    words = f"{st.coins:,}"
    room = box.w - 14 - 14 - COIN_ICON - 14 - 6          # both margins, the icon and the gap to it
    size = fit(words, COIN_SIZES, room)
    landed = None if mo.coin_age is None or mo.coin_age < LAND_S else mo.coin_age - LAND_S
    s = pop(landed, PULSE_S, 0.16)
    out.pulse = s
    # The count's own room, unscaled, so a pulse never pushes the coin or the "+1" about
    rest = ink(words, size)
    ix = right - rest.w - 14 - COIN_ICON // 2
    num = text_ink(surf, words, size, NEON_YELLOW, right, mid, anchor='right', scale=s)
    out.texts.append(('coins', words, num, box))
    if landed is not None and landed < PULSE_S:     # a ring flung off the coin as the "+1" lands
        u = landed / PULSE_S
        blit_centred(surf, ring(int(COIN_ICON / 2 + 12 * u), 2, 1.0, NEON_YELLOW), (ix, mid))
    blit_centred(surf, icon('coin', COIN_ICON), (ix, mid), scale=s)
    out.rects['coin_icon'] = pygame.Rect(ix - COIN_ICON // 2, mid - COIN_ICON // 2, COIN_ICON, COIN_ICON)
    if mo.coin_age is not None and mo.coin_age < FLY_S + FLY_FADE_S:
        _fly_in(surf, mo, ix, mid, box, out)


def _fly_in(surf, mo, ix, mid, box, out):
    """The "+1" flies along the plate into the coin, with a short trail, and fades as it lands."""
    words = f"+{mo.coin_gain}"
    half = ink_width(words, 26) / 2
    start = max(ix - 92, box.x + 8 + half)
    end = ix - 26
    u = clamp(mo.coin_age / FLY_S)
    e = out_cubic(u)
    x, y = start + (end - start) * e, mid - 14 * math.sin(e * math.pi)
    alpha = 255 if mo.coin_age < FLY_S else int(255 * (1 - (mo.coin_age - FLY_S) / FLY_FADE_S))
    for k in (3, 2, 1):                             # its trail
        te = out_cubic(max(0.0, u - k * 0.06))
        dot = disc(3, (*NEON_YELLOW, 255))
        dot.set_alpha(int(alpha * 0.22 * (4 - k)))
        blit_centred(surf, dot, (max(box.x + 6, start + (end - start) * te - 16), mid - 14 * math.sin(te * math.pi)))
        dot.set_alpha(None)
    img = text_surface(words, 26, WHITE)
    img.set_alpha(alpha)
    r = img.get_rect(center=(round(x), round(y)))
    gfx.blit(surf, img, r.topleft)
    img.set_alpha(None)
    b = ink(words, 26)
    out.texts.append(('plus', words, pygame.Rect(r.x + b.x, r.y + b.y, b.w, b.h), box))


def combo_colour(clock):
    """The combo's clock: orange while there is time, red as it runs out (in a few steps)."""
    if clock > 0.4:
        return NEON_ORANGE
    return mix(NEON_RED, NEON_ORANGE, round(clock / 0.4 * 8) / 8)


def _combo(surf, st, mo, t, out):
    cx, cy = COMBO_C
    r = COMBO_R
    on = st.combo > 1
    col = combo_colour(st.combo_clock) if on else (70, 70, 96)
    if on and st.combo_clock < 0.4:                 # running out: a glow breathes behind it (~1.3 Hz)
        glow_disc(surf, (cx, cy), r + 2, col, 90 + 70 * abs(math.sin(t * 4)), 10)
    blit_centred(surf, disc(r, (10, 8, 20, 235)), (cx, cy))
    blit_centred(surf, ring(r - 3, 7, 1.0, (44, 34, 56)), (cx, cy))
    if on:
        blit_centred(surf, ring(r - 3, 7, st.combo_clock, col), (cx, cy))
        if st.combo_next is not None and st.combo_next > 0:    # the way to the next multiplier
            blit_centred(surf, ring(r - 12, 2, st.combo_next, mix(col, VOID, 0.35)), (cx, cy))
    plate_r = pygame.Rect(cx - r, cy - r, 2 * r, 2 * r)
    out.rects['combo'] = plate_r
    inner = pygame.Rect(0, 0, 2 * (r - 14), 2 * (r - 14))
    inner.center = (cx, cy)
    words = f"x{st.mult}"
    size = fit(words, (34, 30, 26, 22, 18), inner.w - 2)
    s = pop(mo.combo_up_age, COMBO_UP_S, 0.3)
    text_ink(surf, words, size, WHITE if on else (110, 110, 140), cx, cy - 5, anchor='centre',
                     shadow=0, scale=s)
    out.texts.append(('combo_mult', words, text_box(words, size, cx, cy - 5), inner))
    sub = f"{st.combo}" if on else "COMBO"
    size = fit(sub, (14, 12, 11, 10), inner.w - 6)
    r2 = text_ink(surf, sub, size, mix(col, WHITE, 0.3) if on else (90, 90, 120), cx, cy + 17, anchor='centre',
                  shadow=0)
    out.texts.append(('combo_count', sub, r2, plate_r.inflate(-14, -6)))
    if mo.combo_up_age is not None and mo.combo_up_age < COMBO_UP_S:
        _combo_burst(surf, mo.combo_up_age / COMBO_UP_S, col, out)
    if mo.combo_lost_age is not None and mo.combo_lost_age < COMBO_LOST_S:
        _combo_lost(surf, mo.combo_lost_age / COMBO_LOST_S, mo.combo_lost, out)


def _combo_burst(surf, u, col, out):
    """A new tier: one ring swells out of the badge and fades.  Once, never a strobe."""
    cx, cy = COMBO_C
    r = round(COMBO_R + 4 + 22 * out_cubic(u))
    a = int(230 * (1 - u))
    img = ring(r, 4, 1.0, (*mix(col, WHITE, 0.4), 255))
    img.set_alpha(a)
    blit_centred(surf, img, (cx, cy))
    img.set_alpha(None)
    out.rects['combo_burst'] = pygame.Rect(cx - r, cy - r, 2 * r, 2 * r)


SHARDS = 8
SHARD_SHARE = 0.5              # the shards fly for this share of COMBO_LOST_S...
SHARD_END = (150, 40, 55)
LOST_HOLD = 0.45               # ...and the words hold for this share before they fade


def _combo_lost(surf, u, n, out):
    """A lost combo: the ring's pieces fly off and fall, and COMBO LOST fades under the badge."""
    cx, cy = COMBO_C
    fade = 1.0 if u < LOST_HOLD else 1 - (u - LOST_HOLD) / (1 - LOST_HOLD)   # read first, then gone
    v = u / SHARD_SHARE
    if v < 1:                                       # the ring's pieces are gone before the words
        for i in range(SHARDS):
            a = 2 * math.pi * (i + 0.5) / SHARDS
            d = COMBO_R - 3 + 24 * out_cubic(v)
            x, y = cx + d * math.cos(a), cy + d * math.sin(a) + 16 * v * v
            tx, ty = -math.sin(a + 2 * v), math.cos(a + 2 * v)
            half = 7 * (1 - 0.6 * v)
            gfx.line(surf, mix(LOST_RED, SHARD_END, v), (x - tx * half, y - ty * half),
                     (x + tx * half, y + ty * half), 4)
    words = "COMBO LOST"
    y = cy + COMBO_R + 16
    alpha = int(255 * fade)
    img = text_surface(words, 18, LOST_RED)
    img.set_alpha(alpha)
    r = img.get_rect(midtop=(cx, round(y)))
    r.right = min(r.right, WIDTH - 6)
    plate(surf, r.inflate(14, 6), (8, 8, 18, int(190 * fade)), 6)
    gfx.blit(surf, img, r.topleft)
    img.set_alpha(None)
    out.texts.append(('combo_lost', words, r, r.inflate(14, 6)))
    if n:
        count = f"{n:,}"
        img = text_surface(count, 15, WHITE)
        img.set_alpha(alpha)
        r2 = img.get_rect(midtop=(r.centerx, r.bottom + 4))
        gfx.blit(surf, img, r2.topleft)
        img.set_alpha(None)
        out.texts.append(('combo_lost_count', count, r2, r2.inflate(14, 6)))


def text_box(words, size, cx, mid_y):
    """Where text_ink puts *words* centred on (cx, mid_y), unscaled."""
    b = ink(words, size)
    return pygame.Rect(round(cx - b.w / 2), round(mid_y - b.h / 2), b.w, b.h)


THREAT_NAME_SIZE, THREAT_NAME_H = 13, 17      # a threat's name, on a tab under its ring
THREAT_CALM, THREAT_HOT = NEON_ORANGE, NEON_RED   # its ring, from just warned to about to fire


def chip_width(e):
    if not e.threat:
        return CHIP
    # Room for the widest figure, so the chip never changes width as the seconds count down
    return max(CHIP, ink_width(e.label, THREAT_NAME_SIZE) + 6 + ink_width("100%", THREAT_NAME_SIZE) + 14)


def _chip(surf, x, y, e, t, out):
    """A power-up as an icon in a ring that drains; a threat as a red chip that says what it is."""
    col = EFFECT_COLOUR[e.kind]
    w = chip_width(e)
    rect = pygame.Rect(x, y, w, CHIP)
    out.rects[f'chip_{e.kind}'] = rect
    if e.threat:
        _threat(surf, rect, e, t, out)
        return
    plate(surf, rect, PLATE, 9, mix(col, VOID, 0.55), 2)
    cx, cy = x + CHIP / 2 - 4, y + CHIP / 2 - 4
    blit_centred(surf, ring(17, 4, 1.0, (40, 40, 60)), (cx, cy))
    blit_centred(surf, ring(17, 4, e.frac, col), (cx, cy))
    blit_centred(surf, icon(e.kind, 20), (cx, cy))
    words = f"{e.secs:.0f}"
    r = text_ink(surf, words, 15, WHITE, x + CHIP - 5, y + CHIP - 9, anchor='right', shadow=200)
    out.texts.append((f'chip_{e.kind}_secs', words, r, rect))


def _threat(surf, rect, e, t, out):
    """A threat as a ring that fills as it comes -- orange when it is first warned of, red as it is
    about to fire, a white-hot head on its leading edge -- round its icon, with its name and its
    figure on a tab under it.  The edge blinks through its last seconds."""
    fill = clamp(1 - e.frac)
    out.fills[f'chip_{e.kind}'] = fill
    hot = mix(THREAT_CALM, THREAT_HOT, fill)
    on = not e.blinking() or (t * HUD_THREAT_BLINK_HZ) % 1 < 0.6
    x, y, w = rect.x, rect.y, rect.w
    plate(surf, rect, (40, 6, 12, 225), 9)
    gfx.rect(surf, hot if on else (110, 24, 30), rect, 3 if on else 2, border_radius=9)
    cx, cy, r = x + w / 2, y + CHIP / 2, 21
    if on and fill > 0.6:                           # nearly due: the ring glows
        glow(surf, (cx - r, cy - r, 2 * r, 2 * r), hot, 120 * (fill - 0.6) / 0.4, 8, r)
    blit_centred(surf, ring(r, 5, 1.0, (70, 24, 34)), (cx, cy))
    blit_centred(surf, ring(r, 5, fill, hot), (cx, cy))
    if 0 < fill < 1:                                # its leading edge, white-hot
        a = -math.pi / 2 + 2 * math.pi * fill
        blit_centred(surf, disc(3, (255, 236, 220, 255)), (cx + (r - 2.5) * math.cos(a), cy + (r - 2.5) * math.sin(a)))
    blit_centred(surf, icon(e.kind, 28), (cx, cy))
    tab = pygame.Rect(x, y + CHIP + 3, w, THREAT_NAME_H)
    plate(surf, tab, (40, 6, 12, 225), 6)
    words = e.figure()
    gap = 6 if words else 0
    span = ink_width(e.label, THREAT_NAME_SIZE) + gap + (ink_width(words, THREAT_NAME_SIZE) if words else 0)
    left = tab.centerx - span / 2
    r3 = text_ink(surf, e.label, THREAT_NAME_SIZE, hot, left, tab.centery, shadow=0)
    out.texts.append((f'chip_{e.kind}_label', e.label, r3, tab))
    if words:
        r2 = text_ink(surf, words, THREAT_NAME_SIZE, WHITE, r3.right + gap, tab.centery, shadow=0)
        out.texts.append((f'chip_{e.kind}_detail', words, r2, tab))
    out.rects[f'chip_{e.kind}_name'] = tab


def draw_right(surf, st, mo, t, out):
    if st.show_coins:
        plate(surf, RIGHT, PLATE, 10, EDGE, 2)
        gfx.rect(surf, NEON_YELLOW, (RIGHT.right - 5, RIGHT.y + 8, 3, RIGHT.h - 16), border_radius=2)
        out.rects['coins'] = RIGHT
        _coins(surf, st, mo, out)
    if st.show_combo:
        _combo(surf, st, mo, t, out)
    x = COMBO_C[0] - COMBO_R - 10                   # the chips run left from the combo...
    for e in sorted(st.effects, key=lambda e: not e.threat):   # ...a threat nearest it
        x -= chip_width(e)
        _chip(surf, x, CHIP_TOP, e, t, out)
        x -= CHIP_GAP


# ---- a HUNT's: the Phantom's moves where a chase has the droid's, and the droid where it has the loot ----------
@dataclass
class Move:
    """One of the Phantom's moves, on a slot like the trap's."""
    move: str                   # its mark (MARKS)
    name: str
    colour: tuple
    frac: float                 # back, 0..1; while it runs, what is left of it
    ready: bool
    running: bool = False
    secs: float = 0.0           # until it is back; 0 for what no clock brings back
    ready_age: float | None = None          # seconds since it came back
    tied: bool = False          # to the move after it: one meter fills both


HUNT_SLOT_W, HUNT_SLOT_H, HUNT_SLOT_GAP, HUNT_KEY_H = 56, 60, 6, 22
HUNT_NAME_SIZES = (12, 11, 10, 9)
HUNT_ICON = 28


def hunt_moves_rect(n):
    return pygame.Rect(LEFT_X, TOP, 2 * PAD + n * HUNT_SLOT_W + (n - 1) * HUNT_SLOT_GAP, 10 + HUNT_SLOT_H + 4 + HUNT_KEY_H + 8)


def draw_hunt_moves(surf, moves, spine, held, out):
    """The Phantom's moves.  *held*: stunned, none of them answers, and the plate says so as it says a hit.
    Where each one's button goes is left in *out* ('key_dash'...), for whoever knows the controls."""
    if not moves:                                   # shown elsewhere (ready.py): the tags go up to the top
        out.rects['left'] = pygame.Rect(LEFT_X, TOP - STRIP_GAP, 0, 0)
        return
    box = hunt_moves_rect(len(moves))
    out.rects['left'] = box
    plate(surf, box, PLATE, 10, (*NEON_RED, 255) if held else EDGE, 3 if held else 2)
    gfx.rect(surf, spine, (box.x + 2, box.y + 8, 3, box.h - 16), border_radius=2)
    for i, m in enumerate(moves):
        r = pygame.Rect(box.x + PAD + i * (HUNT_SLOT_W + HUNT_SLOT_GAP), box.y + 10, HUNT_SLOT_W, HUNT_SLOT_H)
        out.rects[f'move_{m.move}'] = r
        out.rects[f'key_{m.move}'] = pygame.Rect(r.x, r.bottom + 4, r.w, HUNT_KEY_H)
        if m.ready and m.ready_age is not None and m.ready_age < READY_GLOW_S:
            u = m.ready_age / READY_GLOW_S
            glow(surf, r, mix(m.colour, WHITE, 0.55), 220 * (1 - u), 6 + int(10 * u), 5)
        if m.tied:                                  # one meter fills them both: a bar joins them
            gfx.rect(surf, mix(m.colour, WHITE, 0.3), (r.right - 1, r.centery - 2, HUNT_SLOT_GAP + 2, 4))
        _hunt_slot(surf, r, m, out)


def small_slot(surf, r, m):
    """One of those moves on a VERSUS card: no room for its name or its button, so its mark alone."""
    _move_slot(surf, r, m, pygame.Rect(r.x + 3, r.y + 3, r.w - 6, r.h - 6), min(HUNT_ICON, r.w - 8), 20)


def _move_slot(surf, r, m, well, icon, secs_px):
    """A move's mark in its *well*, which fills from the bottom as the move comes back."""
    lit = m.ready or m.running
    if m.running:
        glow(surf, r, mix(m.colour, WHITE, 0.55), 170, 8, 5)
    gfx.rect(surf, (16, 16, 30), r, border_radius=5)
    fill = round(well.h * clamp(m.frac))
    if fill > 0:
        gfx.rect(surf, mix(m.colour, VOID, 0.25 if lit else 0.68), (well.x, well.bottom - fill, well.w, fill), border_radius=3)
        if not m.ready and fill < well.h:           # the filling edge, white-hot
            gfx.rect(surf, WHITE, (well.x, well.bottom - fill, well.w, 2))
    gfx.rect(surf, mix(m.colour, WHITE, 0.55) if m.running else m.colour if m.ready else (62, 62, 92), r, 2, border_radius=5)
    img = mark(m.move, icon, WHITE)
    if not lit:
        img = img.copy()
        img.set_alpha(80 if m.secs >= 1 else 130)
    blit_centred(surf, img, well.center)
    if not lit and m.secs >= 1:                     # how long, over it
        text_ink(surf, f"{math.ceil(m.secs)}", secs_px, WHITE, well.centerx, well.centery, anchor='centre', shadow=200)


def _hunt_slot(surf, r, m, out):
    name_h = 16
    _move_slot(surf, r, m, pygame.Rect(r.x + 3, r.y + 3, r.w - 6, r.h - name_h - 8), HUNT_ICON, 26)
    cap = pygame.Rect(r.x + 3, r.bottom - name_h - 3, r.w - 6, name_h)
    size = fit(m.name, HUNT_NAME_SIZES, cap.w - 4)
    if m.ready:
        plate(surf, cap, (*m.colour, 255), 4)
    words = text_ink(surf, m.name, size, VOID if m.ready else WHITE if m.running else (150, 150, 178), cap.centerx, cap.centery,
                     anchor='centre', shadow=0)
    out.texts.append((f'move_{m.move}', m.name, words, cap))


def draw_hunt_prey(surf, pips, most, charge, t, lost_age, face, out):
    """The droid, where a chase has its coins: its face, the pips it has left, and its Reversal filling."""
    box = RIGHT
    out.rects['prey'] = box
    plate(surf, box, PLATE, 10, EDGE, 2)
    gfx.rect(surf, NEON_CYAN, (box.right - 5, box.y + 8, 3, box.h - 16), border_radius=2)
    if face is not None:
        blit_centred(surf, face, (box.x + 26, box.centery))
    x0, room = box.x + 50, box.w - 50 - 14
    bw = (room - 3 * (most - 1)) / most
    for i in range(most):
        x = round(x0 + i * (bw + 3))
        r = pygame.Rect(x, box.y + 9, round(x0 + (i + 1) * (bw + 3) - 3) - x, 24)
        out.pip_rects.append(r)
        if i < pips:
            gfx.blit(surf, pip(r.w, r.h, pip_colour(pips, most, t)), r.topleft)
        else:
            gfx.blit(surf, socket(r.w, r.h), r.topleft)
            if i == pips and lost_age is not None and lost_age < PIP_FLASH_S:
                gfx.rect(surf, WHITE, r.inflate(4, 4), border_radius=4)
    full = charge >= 1
    blit_centred(surf, mark('reversal', MARK, REVERSAL_COLOUR), (x0 + MARK / 2, box.y + 47))
    bar = pygame.Rect(x0 + MARK + 6, box.y + 42, room - MARK - 6, 11)
    if full:                                        # it turns on you as soon as it can: said before it does
        glow(surf, bar, REVERSAL_COLOUR, 110 + 90 * abs(math.sin(t * 5)), 8, 4)
    gfx.rect(surf, (38, 36, 22), bar, border_radius=3)
    if charge > 0:
        gfx.rect(surf, mix(REVERSAL_COLOUR, WHITE, 0.6) if full else REVERSAL_COLOUR,
                 (bar.x, bar.y, max(4, round(bar.w * clamp(charge))), bar.h), border_radius=3)
    out.rects['prey_reversal'] = bar


def draw_hunt(surf, moves, held, prey, words, tags, effects, spine, t):
    """A HUNT's whole HUD.  *prey* is draw_hunt_prey's (pips, most, charge, lost_age, face); *words* the
    centre's (big, small)."""
    out = Layout(t=t)
    draw_hunt_moves(surf, moves, spine, held, out)
    st = State(pips=0, max_pips=0, dash=None, bt=None, tags=tags, big=words[0], small=words[1], effects=effects)
    _strip(surf, st, out.rects['left'], out)
    draw_centre(surf, st, out)
    pips, most, charge, lost_age, face = prey
    draw_hunt_prey(surf, pips, most, charge, t, lost_age, face, out)
    x = RIGHT.right
    for e in sorted(effects, key=lambda e: not e.threat):
        x -= chip_width(e)
        _chip(surf, x, CHIP_TOP, e, t, out)
        x -= CHIP_GAP
    return out


def draw(surf, st, mo, t):
    """Draw the whole HUD for *st*, with *mo*'s motion, at time *t* (seconds, for what cycles)."""
    out = Layout(moments=mo, t=t)
    draw_left(surf, st, mo, t, out)
    draw_centre(surf, st, out)
    draw_right(surf, st, mo, t, out)
    return out
