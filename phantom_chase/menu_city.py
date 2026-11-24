"""The main menu's city: painted once (tools/make_menu_city.py), drifting past behind the list.

The run's city is built at startup out of rectangles in one purple, near and far alike, and
the menu used to show exactly that.  Here the city has depth because it has air: four bands
of towers that pale into the haze the further off they stand, under a cold sky -- the
counterweight to the magenta of the streets -- and a small, made moon with the Phantom's spire
standing black against it.

What is baked is everything that holds still relative to its band.  What is drawn here, every
frame, is what moves on it: beacons, clouds and mist, cars, a train, windows and signs that
stutter, and the billboards on which the Phantom's eyes watch the droid.  And over all of it,
the beat (``hunt``): every eight to twelve seconds the Phantom surges, its eyes flare, and on
every other surge its spire's searchlight rakes the street.

Drawn with the same call the run's ParallaxBackground has (``draw(surface, cam_x, t, ...)``),
so the menu, the screens over it and the intro's last beats all take it unchanged.
"""

import bisect
import functools
import json
import math
import random

import numpy as np
import pygame

from phantom_chase import draw as gfx
from phantom_chase import paths
from phantom_chase.render import glow_circle

# The scale each file is painted at, against the game's 1280x720: the sharp near bands at
# twice it, for the sharpest render scale there is, and the hazy far ones and the sky -- soft
# already, and a quarter of the bytes -- at less.
BAKE = {'sky': 2, 'cloud': 1, 'mist': 1, 'haze': 1, 'far': 1, 'midfar': 1.5, 'mid': 1.5, 'near': 2}
STREET_Y = 634                  # MenuSystem.MENU_STREET: where every band stands
MOON = (1072, 142, 44)          # its centre and radius: small and high, so the chase below wins the eye
# The Phantom's spire, beyond the city, standing still against the moon: its x and its lens
SPIRE = (1100, 132)
# The sky, top to bottom: (y, colour) stops.  Cold up high -- the counterweight to the city's
# magenta -- warming to the glow on the horizon where the city is
SKY_STOPS = ((0, (2, 8, 24)), (200, (6, 24, 52)), (360, (18, 40, 82)), (470, (64, 40, 108)),
             (560, (146, 50, 128)), (634, (196, 70, 140)), (720, (196, 70, 140)))
CLOUD_BAND = (2560, 112, 330)   # tile width, top and bottom of the cloud strip
MIST_BAND = (2048, 470, 610)    # ...and of the mist the near city stands in
RAIL_Y = 438                    # the elevated line's deck, on the middle band

# Each band of towers, far to near.  par: the share of the street's speed it drifts at.
BANDS = (
    dict(name='far', par=0.035, tile=1920, top=150, w=(38, 110), gap=(-10, 4), tops=(310, 420),
         tall=(196, 300), tall_p=0.2, body=(44, 70, 116), fog=(96, 118, 168), fog_from=330, fog_pow=1.1,
         fog_k=0.85, win=(1.5, 1.8, 4, 5), lit=0.42, neon=0.0, bloom=2, bloom_k=0.55, scale=0.65,
         spires=0.18),
    dict(name='midfar', par=0.1, tile=2400, top=200, w=(46, 120), gap=(-8, 8), tops=(350, 470),
         tall=(250, 340), tall_p=0.17, body=(34, 36, 86), fog=(104, 62, 140), fog_from=370, fog_pow=1.25,
         fog_k=0.78, win=(2.2, 2.6, 6, 7), lit=0.6, neon=0.35, bloom=3, bloom_k=0.7, scale=0.85,
         spires=0.12),
    dict(name='mid', par=0.24, tile=3000, top=270, w=(58, 140), gap=(2, 26), tops=(390, 520),
         tall=(300, 380), tall_p=0.14, body=(20, 17, 50), fog=(70, 28, 98), fog_from=440, fog_pow=1.4,
         fog_k=0.7, win=(3.2, 3.6, 8, 10), lit=0.72, neon=0.6, bloom=4, bloom_k=0.85, scale=1.0,
         tanks=True, rail=True, spires=0.06, roofs=0.12,
         # Billboards: x, y, w, h, frame colour, and what they show (0 the Phantom's eyes, 1 the
         # run's chevrons).  Spaced not much wider than the open city right of the list, so the
         # eyes are never off the street for more than a few seconds.
         boards=((700, 352, 92, 54, (255, 60, 90), 0), (1450, 340, 92, 54, (255, 60, 90), 0),
                 (1830, 372, 84, 50, (0, 220, 255), 1), (2200, 348, 92, 54, (255, 60, 90), 0),
                 (2900, 360, 92, 54, (255, 60, 90), 0)), flicker=0.004),
    dict(name='near', par=0.5, tile=2600, top=350, w=(80, 170), gap=(40, 170), tops=(450, 560),
         tall=(400, 440), tall_p=0.1, body=(10, 10, 26), fog=(30, 18, 58), fog_from=560, fog_pow=1.5,
         fog_k=0.5, win=(5, 6, 13, 15), lit=0.7, neon=0.85, bloom=6, bloom_k=0.95, scale=1.3,
         tanks=True, setback=0.2, ground=86, spires=0.0, roofs=0.5, flicker=0.02),
)


def _asset(name):
    return paths.resource('assets', 'menu', name)


# ---- the hunt: the beat the whole picture keeps time to ------------------------------------------
# Every eight to twelve seconds -- never the same gap twice running -- the Phantom surges at the
# droid.  Its eyes on every billboard flare and turn on the street, the lens in its spire burns,
# and on every other surge the spire throws a red searchlight down across the city and the street,
# over the droid, past the Phantom -- whose shadow it throws up the wall behind them.
HUNT_FIRST_S = 6.0                  # the first surge, a few seconds after the list is up
HUNT_GAP_S = (8.0, 12.0)            # the time between surges, drawn afresh for each
HUNT_RISE_S = 2.2                   # how long the Phantom takes to close in...
HUNT_HOLD_S = 0.6                   # ...holds there...
HUNT_FALL_S = 2.8                   # ...and drops back
# The searchlight: it swings in from the right, finds the droid and holds on it through the
# surge, then lets it go and swings off left.  Seconds against the surge's height:
SWEEP_IN = (-1.7, -0.55)            # swinging in
SWEEP_HOLD = (-0.55, 1.0)           # on the droid
SWEEP_OUT = (1.0, 2.1)              # swinging off
SWEEP_FROM, SWEEP_TO = 1320, 560    # where its spot on the street starts and ends (game x)
SWEEP_ON = -46                      # where it holds: just behind the droid, the Phantom at its edge
BEAM_HALF = 74                      # the beam's half-width where it meets the street
BEAM_RGB = (255, 34, 64)
RUNNER_X = 947                      # where the droid runs on the menu's street (MenuSystem.MENU_RUNNER_X)


@functools.lru_cache(maxsize=1)
def _hunt_times(count=4000):
    rng = random.Random(4242)
    out, t = [], HUNT_FIRST_S
    for _ in range(count):
        out.append(t)
        t += rng.uniform(*HUNT_GAP_S)
    return tuple(out)


def hunt_near(t):
    """(index, time) of the surge nearest *t*, or None before the first is in reach."""
    times = _hunt_times()
    i = bisect.bisect_left(times, t)
    best = None
    for j in (i - 1, i):
        if 0 <= j < len(times) and (best is None or abs(times[j] - t) < abs(times[best] - t)):
            best = j
    return (best, times[best]) if best is not None else None


def _smooth(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def closeness(t):
    """How close the Phantom is to the droid, 0 (as far back as it drops) to 1 (on its heels).

    A slow sway, and over it the surges: closing in, holding, falling back.
    """
    base = 0.22 + 0.14 * math.sin(t * 0.41) + 0.06 * math.sin(t * 1.07 + 1.3)
    near = hunt_near(t)
    if near is None:
        return base
    d = t - near[1]
    if d < -HUNT_RISE_S or d > HUNT_HOLD_S + HUNT_FALL_S:
        surge = 0.0
    elif d < 0:
        surge = _smooth(1 + d / HUNT_RISE_S)
    elif d < HUNT_HOLD_S:
        surge = 1.0
    else:
        surge = 1 - _smooth((d - HUNT_HOLD_S) / HUNT_FALL_S)
    return max(base, surge)


def flare(t):
    """How hard the Phantom's eyes and its spire burn: 0 at rest, 1 at the height of a surge."""
    near = hunt_near(t)
    if near is None:
        return 0.0
    d = t - near[1]
    if -1.0 < d < 0:
        return _smooth(1 + d)
    if 0 <= d < 1.6:
        return 1 - _smooth((d - 0.4) / 1.2) if d > 0.4 else 1.0
    return 0.0


def sweep(t):
    """The searchlight now: (its spot's x on the street, its strength 0..1), or None.

    Every other surge, from the second: a launch's intro runs about eleven seconds, so the first
    searchlight comes some six seconds after the menu is up.
    """
    near = hunt_near(t)
    if near is None or not near[0] % 2:
        return None
    d = t - near[1]
    on = RUNNER_X + SWEEP_ON
    if d < SWEEP_IN[0] or d > SWEEP_OUT[1]:
        return None
    if d < SWEEP_IN[1]:
        u = (d - SWEEP_IN[0]) / (SWEEP_IN[1] - SWEEP_IN[0])
        x = SWEEP_FROM + (on - SWEEP_FROM) * (1 - (1 - u) ** 3)            # easing to a stop on it
    elif d < SWEEP_HOLD[1]:
        x = on + 6 * math.sin((d - SWEEP_HOLD[0]) * 7.0)                     # held, tracking
    else:
        u = (d - SWEEP_OUT[0]) / (SWEEP_OUT[1] - SWEEP_OUT[0])
        x = on + (SWEEP_TO - on) * u ** 2.2                                  # letting go
    strength = min(1.0, (d - SWEEP_IN[0]) / 0.3, (SWEEP_OUT[1] - d) / 0.45)
    return x, max(0.0, strength)


def light_on(x, t):
    """How much of the searchlight falls on something standing on the street at *x*: 0..1."""
    now = sweep(t)
    if now is None:
        return 0.0
    spot, k = now
    return k * math.exp(-((x - spot) / (BEAM_HALF * 1.1)) ** 2)


class MenuCity:
    """The menu's city, loaded from assets/menu and scaled once for the render scale."""

    def __init__(self, images=None, meta=None):
        if images is None:
            images = {name: pygame.image.load(_asset(f'{name}.png')) for name in ('sky', 'cloud', 'mist', 'haze')}
            for spec in BANDS:
                images[spec['name']] = pygame.image.load(_asset(f"band_{spec['name']}.png"))
        if meta is None:
            with open(_asset('city.json'), encoding='utf-8') as f:
                meta = json.load(f)
        self._source = images
        self.meta = meta
        self._scaled = None
        self._scaled_at = None
        self._unlit = {}
        self.day = 0.0                  # what ParallaxBackground answers; the menu is always at night
        self.boards_alpha = 1.0         # the intro hides the billboards while its title is centred
        self.poked = -9.0               # when the menu's choice last moved: the eyes twitch at it
        self.quiet = False              # behind a page: no front cars, train, flicker, flares or searchlight

    # ---- the art, at the scale it is drawn at -------------------------------------------------
    def _art(self):
        s = gfx.scale
        if self._scaled is None or self._scaled_at != s:
            shown = pygame.display.get_surface() is not None
            out = {}
            for name, src in self._source.items():
                k = s / BAKE[name]
                w, h = src.get_size()
                img = pygame.transform.smoothscale(src, (max(1, round(w * k)), max(1, round(h * k))))
                if shown:
                    img = img.convert() if name == 'sky' else img.convert_alpha()
                if name != 'sky':
                    img.set_alpha(255, pygame.RLEACCEL)
                out[name] = img
            # Behind a page the towers are held back a little further: pale, with their lit windows
            # and signs, they showed through the page's dim behind the edges and lines of its cards
            for name in ('far', 'midfar', 'mid', 'near'):
                quiet = out[name].copy()
                quiet.fill((160, 160, 172), special_flags=pygame.BLEND_RGB_MULT)
                quiet.set_alpha(255, pygame.RLEACCEL)
                out[name + '_quiet'] = quiet
            self._scaled, self._scaled_at = out, s
            self._unlit = {}
        return self._scaled

    def prepare(self):
        """Scale the art, and make the glows the beat uses, now, on a black screen: made on the
        first frame of the first surge, they were a stall right on the moment that matters."""
        self._art()
        for w, h, rgb in ((60, 60, (150, 16, 30)), (int(BEAM_HALF * 4.2), 30, (230, 40, 70)),
                          (int(BEAM_HALF * 5.4), 110, (170, 22, 50)), (int(BEAM_HALF * 2.2), 14, (255, 120, 140)),
                          (192, 64, (255, 44, 76)), (192, 64, (255, 170, 190))):
            for step in range(13):
                _glow_step(w, h, rgb, step)

    @staticmethod
    def _tiled(surface, img, offset, y):
        """*img* across the screen, scrolled *offset* real pixels, wrapping round."""
        w = img.get_width()
        sw = pygame.Surface.get_width(surface)
        x = -(offset % w)
        while x < sw:
            pygame.Surface.blit(surface, img, (round(x), y))
            x += w

    def draw(self, surface, cam_x, t, game_time=0, world_x=None):
        s = gfx.scale
        art = self._art()
        pygame.Surface.blit(surface, art['sky'], (0, 0))
        self._tiled(surface, art['cloud'], (t * 7 + cam_x * 0.02) * s, round(CLOUD_BAND[1] * s))
        self._draw_veil(surface, t)
        self._draw_lens(surface, t)
        if not self.quiet:
            self._draw_ping(surface, t)
        for spec in BANDS:
            name = spec['name']
            img = art.get(name + '_quiet', art[name]) if self.quiet else art[name]
            self._tiled(surface, img, cam_x * spec['par'] * s, round(spec['top'] * s))
            band = self.meta['bands'][name]
            self._draw_beacons(surface, band['beacons'], spec, cam_x, t)
            if not self.quiet:
                self._draw_flicker(surface, name, band.get('flicker', ()), spec, cam_x, t)
            if name == 'midfar':
                self._tiled(surface, art['haze'], (t * 11 + cam_x * 0.16) * s, round((MIST_BAND[1] - 70) * s))
                self._draw_traffic(surface, t, self.LANES)
            if name == 'mid':
                self._draw_boards(surface, band['signs'], spec, cam_x, t)
                if not self.quiet:                       # it crossed the cards' edges on the PLAY page
                    self._draw_train(surface, t)
                self._tiled(surface, art['mist'], (t * 18 + cam_x * 0.36) * s + 700 * s, round(MIST_BAND[1] * s))
                if not self.quiet:
                    self._draw_traffic(surface, t, self.FRONT_LANES)
                    self._draw_beam(surface, t)          # behind the near towers, which block it

    # ---- the spire, and its searchlight ---------------------------------------------------------
    def _draw_lens(self, surface, t):
        """The lens in the Phantom's spire: a dull ember, burning up as the Phantom surges."""
        x, y = SPIRE[0], SPIRE[1] + 4
        k = 0.35 + 0.65 * flare(t)
        gfx.blit(surface, glow_at(60, 60, (150, 16, 30), k), (x - 30, y - 30),
                 special_flags=pygame.BLEND_RGB_ADD)
        gfx.circle(surface, (255, int(60 + 150 * k), int(40 + 60 * k)), (x, y), 2.2 + 1.2 * k)

    VEIL = 0.82                     # how thickly the cloud lies over the moon between surges

    def _draw_veil(self, surface, t):
        """Cloud over the moon between surges, drawing off it as the Phantom surges: the moon and
        the spire against it are the payoff of the beat, not a standing feature of the sky."""
        clear = flare(t)
        now = sweep(t)
        if now is not None:
            clear = max(clear, now[1])
        k = self.VEIL * (1 - _smooth(clear))
        if k <= 0.02:
            return
        veil = moon_veil(round(k * 12))
        w, h = veil.get_size()
        drift = 6 * math.sin(t * 0.13) + 70 * _smooth(clear)       # it slides off as it thins
        gfx.blit(surface, veil, (MOON[0] - w / 2 + drift, MOON[1] - h / 2 + 4))

    PING_S = 1.6                    # how long a ripple from the lens takes to spread and fade
    PING_R = 300                    # ...and how far it gets

    def _draw_ping(self, surface, t):
        """On each surge the lens sends red ripples out across the sky, behind the towers: the
        spire answering the Phantom, high in the frame where the hunt is otherwise not."""
        near = hunt_near(t)
        if near is None:
            return
        s = gfx.scale
        x, y = SPIRE[0], SPIRE[1] + 4
        for lag in (0.0, 0.3):
            d = (t - near[1] + 0.25 - lag) / self.PING_S
            if not 0 < d < 1:
                continue
            r = 8 + self.PING_R * (1 - (1 - d) ** 2)
            k = (1 - d) ** 1.5
            # Straight onto the sky, which the towers are then drawn over: the night blue there
            # with the red added in, rather than a ring surface the size of the sky made each frame
            for width, level in ((7, 0.25), (3, 0.6), (1, 1.0)):
                c = (min(255, 8 + int(255 * k * level)), 14 + int(30 * k * level), 40 + int(50 * k * level))
                pygame.draw.circle(surface, c, (round(x * s), round(y * s)), round(r * s), max(1, round(width * s)))

    def beam_now(self, t):
        """The searchlight's shape now -- (origin, spot on the street, half-width there, strength)
        -- or None.  None behind a page."""
        now = None if self.quiet else sweep(t)
        if now is None:
            return None
        x, k = now
        return (SPIRE[0], SPIRE[1] + 4), (x, STREET_Y + 2), BEAM_HALF, k

    def _draw_beam(self, surface, t):
        """The searchlight's shaft: one soft beam, bright down its middle and soft at its edges,
        fading as it falls -- worked out at a quarter of the frame's pixels and smoothed up."""
        geo = self.beam_now(t)
        if geo is None:
            return
        (ox, oy), (sx, gy), half, k = geo
        s = gfx.scale
        q = 4                                                    # real pixels to one worked out
        left, right = min(ox, sx - half * 1.6) - 6, max(ox, sx + half * 1.6) + 6
        top, bottom = oy, gy
        w, h = max(2, int((right - left) * s / q)), max(2, int((bottom - top) * s / q))
        gx = left + (np.arange(w) + 0.5) * (right - left) / w
        gy_ = top + (np.arange(h) + 0.5) * (bottom - top) / h
        u = (gy_ - oy) / (gy - oy)
        cx = ox + (sx - ox) * u
        hw = 2.5 + (half - 2.5) * u
        d = (gx[:, None] - cx[None, :]) / hw[None, :]
        across = np.exp(-2.4 * d * d)
        along = (0.32 + 0.5 * (1 - u) ** 1.4)[None, :]
        lum = across * along * k
        rgb = (lum[..., None] * np.array(BEAM_RGB, np.float32) * 0.8).clip(0, 255).astype(np.uint8)
        small = pygame.surfarray.make_surface(rgb)
        big = pygame.transform.smoothscale(small, (round((right - left) * s), round((bottom - top) * s)))
        pygame.Surface.blit(surface, big, (round(left * s), round(top * s)), special_flags=pygame.BLEND_RGB_ADD)

    def draw_sweep(self, surface, t, cam_x):
        """Where the searchlight lands: its pool on the wet street, spilling down the road toward us.
        Drawn by the menu after the street and before the two of them, who stand in it."""
        geo = self.beam_now(t)
        if geo is None:
            return None
        (ox, oy), (sx, gy), half, k = geo
        s = gfx.scale
        gfx.blit(surface, glow_at(int(half * 4.2), 30, (230, 40, 70), k), (sx - half * 2.1, gy - 16),
                 special_flags=pygame.BLEND_RGB_ADD)
        # and spilling forward down the wet road toward us, where the two of them throw their shadows
        gfx.blit(surface, glow_at(int(half * 5.4), 110, (170, 22, 50), k), (sx - half * 2.7, gy - 18),
                 special_flags=pygame.BLEND_RGB_ADD)
        gfx.blit(surface, glow_at(int(half * 2.2), 14, (255, 120, 140), k), (sx - half * 1.1, gy - 8),
                 special_flags=pygame.BLEND_RGB_ADD)
        return sx, k

    # ---- what moves on the bands ----------------------------------------------------------------
    @staticmethod
    def _band_x(x, spec, cam_x):
        """The screen x's (in game coordinates) a band's *x* shows at: one, or two near the wrap."""
        tile = spec['tile']
        sx = (x - cam_x * spec['par']) % tile
        out = [sx]
        if sx + tile < 1280 + 60:
            out.append(sx + tile)
        if sx > tile - 60:
            out.append(sx - tile)
        return out

    def _draw_beacons(self, surface, beacons, spec, cam_x, t):
        r = 1.2 if spec['name'] == 'far' else 1.6
        for bx, by, phase in beacons:
            on = ((t + phase) % 2.4) < 0.9
            if not on:
                continue
            k = 1.0 - ((t + phase) % 2.4) / 0.9 * 0.4
            for sx in self._band_x(bx, spec, cam_x):
                if self.SKY_FROM < sx < 1290:          # none blinking beside the title
                    gfx.blit(surface, beacon_glow(round(k * 8)), (sx - 6, by - 6), special_flags=pygame.BLEND_RGB_ADD)
                    gfx.circle(surface, (255, 90, 90), (sx, by), r)

    def _unlit_colour(self, name, x, y):
        """The wall beside a window or sign, read off the painted band: what it is when it is off."""
        key = (name, x, y)
        colour = self._unlit.get(key)
        if colour is None:
            img = self._art()[name]
            spec = next(b for b in BANDS if b['name'] == name)
            s = gfx.scale
            px = round(((x - 1.5) % spec['tile']) * s) % img.get_width()
            py = min(img.get_height() - 1, max(0, round((y - spec['top']) * s)))
            colour = self._unlit[key] = tuple(img.get_at((px, py)))[:3]
        return colour

    def _draw_flicker(self, surface, name, points, spec, cam_x, t):
        """A few windows going dark and coming back, and a few signs with a bad tube buzzing."""
        for i, (kind, x, y, w, h, colour) in enumerate(points):
            on = flicker_on(kind, i, t)
            if on is None:
                continue
            for sx in self._band_x(x, spec, cam_x):
                if not self.SKY_FROM - 40 < sx < 1280:
                    continue
                if on:                                  # a surge: the tube flaring
                    gfx.blit(surface, soft_glow(int(w + 16), int(h + 16), tuple(int(c * 0.35) for c in colour)),
                             (sx - 8, y - 8), special_flags=pygame.BLEND_RGB_ADD)
                elif kind == 'win':
                    gfx.rect(surface, self._unlit_colour(name, x, y + 1), (sx, y, w, h))
                else:                                   # the tube out: its light gone for a moment
                    gfx.fill(surface, (70, 60, 96), (sx, y, w, h), pygame.BLEND_RGB_MULT)

    def _draw_boards(self, surface, boards, spec, cam_x, t):
        """The billboards: the Phantom's eyes watching the droid, flaring when it surges.

        They fade out into the shade over the list, as the cars do, so nothing lit sits behind
        a label; and the intro holds them back while its title is in the middle of the screen.
        """
        heat = 0.0 if self.quiet else max(flare(t), 0.6 * max(0.0, 1 - (t - self.poked) / 0.35) if t >= self.poked else 0.0)
        level = round(heat * 4)
        for i, b in enumerate(boards):
            for sx in self._band_x(b['x'], spec, cam_x):
                if sx + b['w'] < 0 or sx > 1280:
                    continue
                clear = max(0.0, min(1.0, (sx - self.SKY_FROM) / 160)) * self.boards_alpha
                if clear <= 0:
                    continue
                look = 0
                if b['kind'] == 0:
                    look = max(-3, min(3, round((RUNNER_X - (sx + b['w'] / 2)) / 120)))
                state = board_state(t, i)
                if level >= 3 and state in (1, 2):
                    state = 0                           # mid-surge it does not blink
                art = board_frame(b['kind'], b['w'], b['h'], state, look, level if b['kind'] == 0 else 0)
                if level and b['kind'] == 0:
                    glow = glow_at(int(b['w'] + 60), int(b['h'] + 60), (120, 0, 30), heat * clear)
                    gfx.blit(surface, glow, (sx - 30, b['y'] - 30), special_flags=pygame.BLEND_RGB_ADD)
                if clear < 1:
                    art = art.copy()
                    art.set_alpha(int(255 * clear))
                gfx.blit(surface, art, (sx - 2, b['y'] - 2))

    # The lanes: (height, px a second -- its sign the way it flies --, where along its loop it
    # starts, its size, the colour its lights trail).  LANES fly behind the middle band, between
    # the towers; FRONT_LANES in front of it, so the near towers pass in front of those alone.
    LANES = ((292, -70, 0, 0, (255, 70, 110)), (316, 54, 700, 0, (0, 230, 255)),
             (346, -104, 300, 1, (255, 70, 110)), (268, 40, 1500, 0, (255, 210, 120)))
    FRONT_LANES = ((404, 150, 200, 2, (0, 230, 255)), (424, -190, 1100, 2, (255, 70, 110)),
                   (392, 120, 1700, 1, (255, 210, 120)))
    SKY_FROM = 560                  # left of this the air belongs to the title and the list

    def _draw_traffic(self, surface, t, lanes):
        """Cars crossing the lanes, their lights trailing behind them."""
        loop = 1280 + 700
        for lane_y, speed, start, near, trail in lanes:
            x = (start + t * speed) % loop - 350
            if speed < 0:
                x = 1280 - x
            clear = max(0.0, min(1.0, (x - self.SKY_FROM) / 220))
            if clear <= 0:
                continue
            art = craft(near, speed > 0, trail)
            w, h = art.get_size()
            bob = math.sin(t * 1.3 + start) * (1 + near)
            nose = x + (w / 2 - 10 if speed > 0 else -w / 2 + 10)
            beam = headbeam(near, speed > 0)
            bw, bh = beam.get_size()
            if clear < 1:
                art = art.copy()                # the cached one is shared: fade a copy
                art.set_alpha(int(255 * clear))
            gfx.blit(surface, beam, (nose if speed > 0 else nose - bw, lane_y + bob - bh / 2),
                     special_flags=pygame.BLEND_RGB_ADD)
            gfx.blit(surface, art, (x - w / 2, lane_y + bob - h / 2))
            if int(t * 2 + start) % 2 == 0:     # the nav light, once a second
                tip = x + (-w / 2 + 6 if speed > 0 else w / 2 - 6)
                gfx.circle(surface, (255, 70, 70), (tip, lane_y + bob - 3 - near), 1 + (near == 2))

    TRAIN_GAP_S = (12.0, 20.0)      # a train along the line every so often, never on a beat...
    TRAIN_SPEED = 560               # ...this fast, in game px a second
    TRAIN_CARS = 5

    def _draw_train(self, surface, t):
        """A train along the elevated line, left to right, its windows lighting the towers it passes."""
        start = train_start(t)
        if start is None:
            return
        length = self.TRAIN_CARS * 74
        head = -60 + (t - start) * self.TRAIN_SPEED            # its nose, on the screen
        if head - length > 1280 + 100:
            return
        mid = head - length / 2
        if not self.quiet:
            gfx.blit(surface, soft_glow(int(length + 220), 120, (70, 60, 44)), (mid - length / 2 - 110, RAIL_Y - 70),
                     special_flags=pygame.BLEND_RGB_ADD)
        gfx.blit(surface, train_art(self.TRAIN_CARS), (head - length, RAIL_Y - 17))
        gfx.blit(surface, headlight(), (head - 4, RAIL_Y - 25), special_flags=pygame.BLEND_RGB_ADD)


TRAIN_CROSSING_S = (1280 + 60 + 5 * 74 + 100) / 560     # how long a train is on the screen


@functools.lru_cache(maxsize=1)
def _train_times(count=3000):
    """When each train sets off: every 12-20 s, but never while the searchlight is sweeping --
    a train through the beam was two events at once, and neither read."""
    rng = random.Random(77)
    sweeps = [(at + SWEEP_IN[0] - 0.6, at + SWEEP_OUT[1] + 0.6) for i, at in enumerate(_hunt_times()) if i % 2]
    out, t, j = [], 1.0, 0
    for _ in range(count):
        while j < len(sweeps) and sweeps[j][1] < t:
            j += 1
        if j < len(sweeps) and t < sweeps[j][1] and t + TRAIN_CROSSING_S > sweeps[j][0]:
            early = sweeps[j][0] - TRAIN_CROSSING_S          # through before it, if there is room,
            if (not out or early - out[-1] >= 9.0) and rng.random() < 0.5:
                t = early
            else:                                            # or held at the station till it is over
                t = sweeps[j][1] + rng.uniform(0.5, 3.0)
        out.append(t)
        t += rng.uniform(*MenuCity.TRAIN_GAP_S)
    return tuple(out)


def train_start(t):
    """When the train now on (or last on) the line set off."""
    times = _train_times()
    i = bisect.bisect_right(times, t) - 1
    return times[i] if i >= 0 else None


def flicker_on(kind, i, t):
    """None when a flickering point is as it was painted, else True (flaring) or False (out).

    Most of them never do anything.  A window goes out now and then for a few seconds; a sign
    with a bad tube stutters in short bursts.  All of it from *t* alone, on its own seeds.
    """
    if kind == 'win':
        slot = int((t + i * 3.7) // 6.0)
        rng = random.Random(slot * 7919 + i * 31)
        if rng.random() < 0.25:
            at = rng.uniform(0, 4.0)
            if at <= (t + i * 3.7) % 6.0 < at + rng.uniform(0.8, 2.0):
                return False
        return None
    if i % 3:                                   # one sign in three has a bad tube
        return None
    slot = int(t / 1.6 + i)
    rng = random.Random(slot * 104729 + i)
    if rng.random() > 0.35:
        return None
    burst = rng.uniform(0, 1.2)
    phase = (t / 1.6 + i) % 1 * 1.6
    if not burst <= phase < burst + 0.35:
        return None
    tick = int(t * 24)
    return random.Random(tick * 131 + i).random() < 0.4


def blit_glow(surface, rect, rgb, k):
    """A soft glow *k* strong, added over *rect* (game units): one glow made once, stretched to fit,
    for glows whose size changes every frame."""
    x, y, w, h = rect
    if k <= 0.01 or w < 2 or h < 2:
        return
    base = glow_at(192, 64, rgb, k)
    big = pygame.transform.smoothscale(base, gfx.sized((w, h)))
    pygame.Surface.blit(surface, big, gfx.pt((x, y)), special_flags=pygame.BLEND_RGB_ADD)


def glow_at(w, h, rgb, k):
    """soft_glow at strength *k* 0..1, in twelve steps: each made once, not every frame."""
    return _glow_step(w, h, rgb, round(max(0.0, min(1.0, k)) * 12))


@functools.lru_cache(maxsize=160)
def _glow_step(w, h, rgb, step):
    """The full-strength glow turned down to *step* twelfths: a copy and one multiply."""
    glow = soft_glow(w, h, rgb).copy()
    v = round(255 * step / 12)
    glow.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    return glow


@functools.lru_cache(maxsize=48)
def soft_glow(w, h, rgb):
    """A soft ellipse of light, black where it is dark, for adding on."""
    surf = gfx.surface((w, h))
    steps = max(12, min(48, int(max(w, h) * gfx.scale / 6)))   # fine enough steps that no ring shows
    for i in range(steps):
        k = 1 - i / steps
        layer = gfx.surface((w, h))
        gfx.ellipse(layer, tuple(round(c / steps) for c in rgb), ((w - w * k) / 2, (h - h * k) / 2, w * k, h * k))
        gfx.blit(surf, layer, special_flags=pygame.BLEND_RGB_ADD)
    return surf


@functools.lru_cache(maxsize=13)
def moon_veil(level):
    """A drift of cloud the size of the moon and its halo, *level* 0-12 thick."""
    w, h = MOON[2] * 5, MOON[2] * 2.6
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    rng = random.Random(9)
    for _ in range(26):                                    # overlapping puffs, thickest in the middle
        cx, cy = rng.gauss(w / 2, w / 7), rng.gauss(h / 2, h / 9)
        rw, rh = rng.uniform(0.25, 0.5) * w, rng.uniform(0.25, 0.45) * h
        layer = gfx.surface((w, h), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        for i in range(6):
            k = 1 - i / 6
            gfx.ellipse(layer, (40, 48, 90, int(24 * level / 12)), (cx - rw * k / 2, cy - rh * k / 2, rw * k, rh * k))
        pygame.Surface.blit(surf, layer, (0, 0))
    return surf


@functools.lru_cache(maxsize=16)
def craft(near, rightward, trail):
    """A flying car crossing the city: a hull with a lit cabin, a white headlight, a red tail-light,
    and its light smeared out behind it."""
    size = (1.6, 2.2, 3.0)[near]
    body_w, body_h, tail = 16 * size, 4.5 * size, 64 * size
    w, h = int(body_w + tail + 12), int(body_h * 3 + 8)
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    cy = h / 2
    for i in range(int(tail)):                          # the trail: a bright core in a softer smear
        k = 1 - i / tail
        x = (w - body_w - 6 - i) if rightward else (body_w + 6 + i)
        gfx.rect(surf, (*trail, int(120 * k ** 1.6)), (x, cy - 0.9 * size, 1, 1.8 * size))
        gfx.rect(surf, (*[min(255, c + 90) for c in trail], int(255 * k ** 2.2)), (x, cy - 0.3 * size, 1, 0.6 * size + 0.4))
    hull = pygame.Rect(0, 0, body_w, body_h)
    hull.center = ((w - body_w / 2 - 6) if rightward else (body_w / 2 + 6), cy)
    gfx.rect(surf, (34, 36, 60, 255), hull, border_radius=int(2 * size))
    gfx.line(surf, (120, 130, 180, 255), (hull.x + 2, hull.y), (hull.right - 2, hull.y), 1)
    cab = pygame.Rect(0, 0, body_w * 0.45, body_h * 0.4)
    cab.center = (hull.centerx + (body_w * 0.12 if rightward else -body_w * 0.12), hull.y + body_h * 0.42)
    gfx.rect(surf, (*[min(255, c + 60) for c in trail], 255), cab)
    nose = (hull.right, cy) if rightward else (hull.x, cy)
    gfx.blit(surf, glow_circle(int(12 * size), 5 * size, (230, 245, 255, 110)), (nose[0] - 6 * size, nose[1] - 6 * size))
    gfx.circle(surf, (255, 255, 255, 255), nose, max(1, size * 1.1))
    back = (hull.x, cy) if rightward else (hull.right, cy)
    gfx.circle(surf, (255, 50, 70, 255), back, max(1, size * 0.9))
    return surf


@functools.lru_cache(maxsize=8)
def headbeam(near, rightward):
    """The cone of a car's headlight ahead of it, for adding on."""
    size = (1.6, 2.2, 3.0)[near]
    w, h = int(70 * size), int(14 * size)
    surf = gfx.surface((w, h))
    for i in range(w):
        k = (1 - i / w) ** 1.8
        half = 1 + (h / 2 - 1) * i / w
        x = i if rightward else w - 1 - i
        c = (int(70 * k), int(78 * k), int(90 * k))
        gfx.rect(surf, c, (x, h / 2 - half, 1, half * 2))
    return surf


@functools.lru_cache(maxsize=24)
def beacon_glow(level):
    surf = gfx.surface((12, 12))
    for i in range(6, 0, -1):
        k = level / 8 * (1 - i / 7)
        gfx.circle(surf, (int(120 * k), int(20 * k), int(20 * k)), (6, 6), i)
    return surf


def board_state(t, i):
    """What a billboard shows at *t*: 0 its eyes open, 1 half shut, 2 shut, 3 torn by static."""
    period = 6.3 + i * 1.7
    c = (t + i * 2.1) % period
    if c < 0.08 or 0.16 <= c < 0.22:
        return 1
    if 0.08 <= c < 0.16:
        return 2
    rng = random.Random(int(t * 12) * 31 + i)
    if rng.random() < 0.015:
        return 3
    return 0


@functools.lru_cache(maxsize=256)
def board_frame(kind, w, h, state, look=0, heat=0):
    """A billboard's picture: the Phantom's eyes over the street, or the run's own cyan chevrons.

    *look* -3..3 turns the eyes toward the droid; *heat* 0..4 is how hard they burn in a surge.
    """
    board = gfx.surface((w + 4, h + 30), pygame.SRCALPHA)
    board.fill((0, 0, 0, 0))
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    if kind == 0:
        hot = heat / 4
        gfx.rect(surf, (int(40 + 60 * hot), 4, int(14 + 10 * hot), 235), (0, 0, w, h))
        for y in range(0, h, 3):
            gfx.line(surf, (int(70 + 70 * hot), int(10 + 10 * hot), 24, 255), (0, y), (w, y), 1)
        cx, cy = w / 2 + look * 0.8, h * 0.52
        # a hood's outline, and the eyes in it
        gfx.polygon(surf, (int(120 + 100 * hot), 16, 40, 255), [(cx - 26, h), (cx - 18, cy - 18), (cx, cy - 27),
                                                                 (cx + 18, cy - 18), (cx + 26, h)])
        gfx.polygon(surf, (20, 2, 8, 255), [(cx - 18, h), (cx - 13, cy - 12), (cx, cy - 19),
                                             (cx + 13, cy - 12), (cx + 18, h)])
        open_k = (1.0, 0.45, 0.08, 1.0)[state] * (1 + 0.25 * hot)
        for ex in (-6.5, 6.5):
            eh = max(1, 5 * open_k)
            ex2 = cx + ex + look * 0.9
            gfx.ellipse(surf, (255, int(150 - 60 * hot), 40, int(120 + 100 * hot)), (ex2 - 6 - hot * 2, cy - eh - hot, 12 + hot * 4, eh * 2 + hot * 2))
            gfx.ellipse(surf, (255, int(210 + 45 * hot), int(80 + 140 * hot), 255), (ex2 - 3.5, cy - eh / 2, 7, eh))
        edge = (255, int(50 + 120 * hot), int(80 + 100 * hot), 255)
    else:
        gfx.rect(surf, (2, 22, 34, 235), (0, 0, w, h))
        for y in range(0, h, 3):
            gfx.line(surf, (4, 36, 54, 255), (0, y), (w, y), 1)
        for i in range(3):
            x = w * 0.22 + i * 16
            gfx.lines(surf, (0, 230, 255, 255), False, [(x, h * 0.25), (x + 12, h * 0.5), (x, h * 0.75)], 3)
        edge = (0, 220, 255, 255)
    gfx.rect(surf, edge, (0, 0, w, h), 1)
    if state == 3:                                          # static: a band shoved sideways
        rng = random.Random(w * 7 + h)
        for _ in range(3):
            y = rng.uniform(0, h - 6)
            band = surf.subsurface(gfx.area((0, y, w, 5))).copy()
            pygame.Surface.blit(surf, band, gfx.pt((rng.choice((-6, 6)), y)))
    # Its housing and the two posts it stands on, drawn with it so that they fade with it
    frame = (8, 6, 16, 255)
    for px in (6, w - 6):
        gfx.rect(board, frame, (px, h + 4, 2.4, 26))
    gfx.rect(board, frame, (0, 0, w + 4, h + 4))
    trim = (*[int(c * 0.6) for c in edge[:3]], 255)
    gfx.rect(board, trim, (0, 0, w + 4, 1.2))
    gfx.rect(board, trim, (0, h + 2.8, w + 4, 1.2))
    gfx.blit(board, surf, (2, 2))
    return board


@functools.lru_cache(maxsize=4)
def train_art(cars):
    """A train seen side on from across the city: dark cars, a strip of lit windows, a red tail."""
    car_w, gap, h = 70, 4, 16
    w = cars * (car_w + gap)
    surf = gfx.surface((w + 6, h + 2), pygame.SRCALPHA)
    for c in range(cars):
        x = c * (car_w + gap)
        nose = c == cars - 1
        pts = [(x, 2), (x + car_w - (10 if nose else 0), 2), (x + car_w, h * 0.72), (x + car_w, h), (x, h)]
        gfx.polygon(surf, (26, 24, 48, 255), pts)
        gfx.line(surf, (96, 96, 140, 255), (x + 1, 2), (x + car_w - (11 if nose else 1), 2), 1)
        gfx.rect(surf, (255, 214, 150, 90), (x + 3, 5, car_w - (16 if nose else 6), 6))
        for i in range(9):
            wx = x + 5 + i * 7
            if wx > x + car_w - (16 if nose else 7):
                break
            lit = (255, 232, 180, 255) if (i * 7 + c * 3) % 5 else (160, 236, 255, 255)
            gfx.rect(surf, lit, (wx, 6, 4.5, 4))
        gfx.line(surf, (0, 220, 255, 255), (x + 1, h - 3), (x + car_w - 1, h - 3), 1)
    gfx.rect(surf, (255, 40, 60, 255), (0, 5, 2, 5))
    return surf


@functools.lru_cache(maxsize=2)
def headlight():
    """The light ahead of the train: a soft cone along the deck."""
    surf = gfx.surface((140, 36))
    for i in range(140):
        k = (1 - i / 140) ** 1.6
        half = 3 + 15 * i / 140
        gfx.rect(surf, (int(110 * k), int(104 * k), int(84 * k)), (i, 18 - half, 1, half * 2))
    return surf


def compose_preview(sky, bands, strips, cam, scale, t=0.0):
    """The city alone at *scale*, from surfaces just baked: for the bake tool's --preview."""
    gfx.set_scale(scale)
    meta = {'bands': {spec['name']: {'beacons': [], 'signs': [], 'flicker': []} for spec in BANDS}}
    images = dict(bands)
    images['sky'] = sky
    images.update(strips)
    city = MenuCity(images, meta)
    frame = gfx.surface((1280, 720))
    city.draw(frame, cam, t)
    return frame
