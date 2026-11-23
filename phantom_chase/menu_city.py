"""The main menu's city: painted once (tools/make_menu_city.py), drifting past behind the list.

The run's city is built at startup out of rectangles in one purple, near and far alike, and
the menu used to show exactly that.  Here the city has depth because it has air: four bands
of towers that pale into a magenta haze the further off they stand, under a sky that glows
toward the horizon and a big moon low over the right-hand side, where the list is not.

What is baked is everything that holds still relative to its band.  What is drawn here, every
frame, is what moves on it: the beacons on the masts, the clouds and the mist sliding across,
a train on the elevated line, cars in the lanes between the towers, and the billboards --
on which the Phantom's eyes are watching the street.

Drawn with the same call the run's ParallaxBackground has (``draw(surface, cam_x, t, ...)``),
so the menu, the screens over it and the intro's last beats all take it unchanged.
"""

import functools
import json
import math
import random

import pygame

from phantom_chase import draw as gfx
from phantom_chase import paths
from phantom_chase.render import glow_circle

# The scale each file is painted at, against the game's 1280x720: the sharp near bands at
# twice it, for the sharpest render scale there is, and the hazy far ones and the sky -- soft
# already, and a quarter of the bytes -- at less.
BAKE = {'sky': 1, 'cloud': 1, 'mist': 1, 'far': 1, 'midfar': 1.5, 'mid': 1.5, 'near': 2}
STREET_Y = 634                  # MenuSystem.MENU_STREET: where every band stands
MOON = (968, 214, 88)           # its centre and radius
# The sky, top to bottom: (y, colour) stops, glowing toward the horizon where the city is
SKY_STOPS = ((0, (3, 6, 24)), (200, (12, 18, 60)), (380, (40, 26, 92)), (520, (112, 36, 120)),
             (634, (190, 64, 138)), (720, (190, 64, 138)))
CLOUD_BAND = (2560, 112, 330)   # tile width, top and bottom of the cloud strip
MIST_BAND = (2048, 470, 610)    # ...and of the mist the near city stands in
RAIL_Y = 506                    # the elevated line's deck, on the middle band

# Each band of towers, far to near.  par: the share of the street's speed it drifts at.
BANDS = (
    dict(name='far', par=0.035, tile=1920, top=150, w=(38, 110), gap=(-10, 4), tops=(310, 420),
         tall=(196, 300), tall_p=0.2, body=(70, 52, 126), fog=(150, 66, 150), fog_from=330, fog_pow=1.1,
         fog_k=0.85, win=(1.5, 1.8, 4, 5), lit=0.42, neon=0.0, bloom=2, bloom_k=0.55, scale=0.65,
         spires=0.18),
    dict(name='midfar', par=0.1, tile=2400, top=200, w=(46, 120), gap=(-8, 8), tops=(350, 470),
         tall=(250, 340), tall_p=0.17, body=(40, 30, 86), fog=(110, 44, 128), fog_from=370, fog_pow=1.25,
         fog_k=0.78, win=(2.2, 2.6, 6, 7), lit=0.6, neon=0.35, bloom=3, bloom_k=0.7, scale=0.85,
         spires=0.12),
    dict(name='mid', par=0.24, tile=3000, top=270, w=(58, 140), gap=(2, 26), tops=(390, 520),
         tall=(300, 380), tall_p=0.14, body=(20, 17, 50), fog=(70, 28, 98), fog_from=440, fog_pow=1.4,
         fog_k=0.7, win=(3.2, 3.6, 8, 10), lit=0.72, neon=0.6, bloom=4, bloom_k=0.85, scale=1.0,
         tanks=True, rail=True, spires=0.06, roofs=0.12,
         # Billboards: x, y, w, h, frame colour, and what they show (0 the Phantom's eyes, 1 the
         # run's chevrons).  Spaced so the eyes are back over the street within a quarter-minute.
         boards=((700, 352, 92, 54, (255, 60, 90), 0), (1250, 338, 84, 50, (0, 220, 255), 1),
                 (1800, 346, 92, 54, (255, 60, 90), 0), (2550, 360, 92, 54, (255, 60, 90), 0))),
    dict(name='near', par=0.5, tile=2600, top=350, w=(80, 170), gap=(40, 170), tops=(450, 560),
         tall=(400, 440), tall_p=0.1, body=(10, 10, 26), fog=(30, 18, 58), fog_from=560, fog_pow=1.5,
         fog_k=0.5, win=(5, 6, 13, 15), lit=0.7, neon=0.85, bloom=6, bloom_k=0.95, scale=1.3,
         tanks=True, setback=0.2, ground=26, spires=0.0, roofs=0.5),
)


def _asset(name):
    return paths.resource('assets', 'menu', name)


class MenuCity:
    """The menu's city, loaded from assets/menu and scaled once for the render scale."""

    def __init__(self, images=None, meta=None):
        if images is None:
            images = {'sky': pygame.image.load(_asset('sky.png')),
                      'cloud': pygame.image.load(_asset('cloud.png')),
                      'mist': pygame.image.load(_asset('mist.png'))}
            for spec in BANDS:
                images[spec['name']] = pygame.image.load(_asset(f"band_{spec['name']}.png"))
        if meta is None:
            with open(_asset('city.json'), encoding='utf-8') as f:
                meta = json.load(f)
        self._source = images
        self.meta = meta
        self._scaled = None
        self._scaled_at = None
        self.day = 0.0                  # what ParallaxBackground answers; the menu is always at night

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
            self._scaled, self._scaled_at = out, s
        return self._scaled

    def prepare(self):
        """Scale the art now, on a black screen, rather than on the first frame it is seen in."""
        self._art()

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
        top, bottom = CLOUD_BAND[1], CLOUD_BAND[2]
        self._tiled(surface, art['cloud'], (t * 7 + cam_x * 0.02) * s, round(top * s))
        for spec in BANDS:
            name = spec['name']
            img = art[name]
            off = cam_x * spec['par'] * s
            self._tiled(surface, img, off, round(spec['top'] * s))
            band = self.meta['bands'][name]
            self._draw_beacons(surface, band['beacons'], spec, cam_x, t)
            if name == 'midfar':
                self._tiled(surface, art['mist'], (t * 11 + cam_x * 0.16) * s, round(MIST_BAND[1] * s) - round(60 * s))
                self._draw_traffic(surface, t)
            if name == 'mid':
                self._draw_boards(surface, band['signs'], spec, cam_x, t)
                self._draw_train(surface, spec, cam_x, t)
                self._tiled(surface, art['mist'], (t * 18 + cam_x * 0.36) * s + 700 * s, round(MIST_BAND[1] * s))

    # ---- what moves on it ---------------------------------------------------------------------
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

    def _draw_boards(self, surface, boards, spec, cam_x, t):
        for i, b in enumerate(boards):
            for sx in self._band_x(b['x'], spec, cam_x):
                if sx + b['w'] < 0 or sx > 1280:
                    continue
                art = board_frame(b['kind'], b['w'], b['h'], board_state(t, i))
                gfx.blit(surface, art, (sx, b['y']))

    # The lanes between the towers: (height, px a second -- its sign the way it flies --, where
    # along its loop it starts, how near it is, the colour its lights trail).  Drawn behind the
    # middle band, so the nearer towers pass in front of them.
    LANES = ((286, -64, 0, 0, (255, 60, 90)), (306, 48, 700, 0, (0, 220, 255)),
             (330, -96, 300, 1, (255, 60, 90)), (352, 80, 1100, 1, (255, 200, 80)),
             (378, -128, 900, 1, (255, 60, 90)), (270, 36, 1500, 0, (0, 220, 255)))
    SKY_FROM = 560                  # left of this the air belongs to the title and the list

    def _draw_traffic(self, surface, t):
        """Cars crossing the lanes, their lights trailing behind them."""
        loop = 1280 + 600
        for lane_y, speed, start, near, trail in self.LANES:
            x = (start + t * speed) % loop - 300
            if speed < 0:
                x = 1280 - x
            clear = max(0.0, min(1.0, (x - self.SKY_FROM) / 220))
            if clear <= 0:
                continue
            art = craft(near, speed > 0, trail)
            if clear < 1:
                art = art.copy()                # the cached one is shared: fade a copy
                art.set_alpha(int(255 * clear))
            w, h = art.get_size()
            bob = math.sin(t * 1.3 + start) * (1 + near)
            gfx.blit(surface, art, (x - w / 2, lane_y + bob - h / 2))
            if int(t * 2 + start) % 2 == 0:     # the nav light, once a second
                tip = x + (w / 2 - 4 if speed > 0 else -w / 2 + 4)
                gfx.circle(surface, (255, 70, 70), (tip, lane_y + bob - 2 - near), 1)

    TRAIN_EVERY_S = 19.0            # a train along the line this often...
    TRAIN_SPEED = 520               # ...this fast, in game px a second, against the scroll
    TRAIN_CARS = 5

    def _draw_train(self, surface, spec, cam_x, t):
        """A train along the elevated line, crossing left to right every TRAIN_EVERY_S."""
        length = self.TRAIN_CARS * 74
        cycle = t % self.TRAIN_EVERY_S
        head = -60 + cycle * self.TRAIN_SPEED            # its nose, on the screen
        if head - length > 1280 + 100:
            return
        gfx.blit(surface, train_art(self.TRAIN_CARS), (head - length, RAIL_Y - 17))
        gfx.blit(surface, headlight(), (head - 4, RAIL_Y - 25), special_flags=pygame.BLEND_RGB_ADD)


@functools.lru_cache(maxsize=16)
def craft(near, rightward, trail):
    """A flying car seen from across the city: a dark hull, a headlight, a smeared trail of light."""
    size = (1.0, 1.5, 2.2)[near]
    body_w, body_h, tail = 14 * size, 4 * size, 70 * size
    w, h = int(body_w + tail + 8), int(body_h * 3 + 6)
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    cy = h / 2
    for i in range(int(tail)):                          # the trail first, fading away behind it
        k = 1 - i / tail
        x = (w - body_w - 4 - i) if rightward else (body_w + 4 + i)
        gfx.rect(surf, (*trail, int(185 * k ** 2)), (x, cy - 0.5 * size, 1, max(1, size)))
    hull = pygame.Rect(0, 0, body_w, body_h)
    hull.center = ((w - body_w / 2 - 4) if rightward else (body_w / 2 + 4), cy)
    gfx.rect(surf, (28, 30, 48, 255), hull, border_radius=int(2 * size))
    gfx.line(surf, (90, 100, 140, 255), (hull.x + 2, hull.y), (hull.right - 2, hull.y), 1)
    nose = (hull.right, cy) if rightward else (hull.x, cy)
    gfx.blit(surf, glow_circle(int(10 * size), 4 * size, (220, 240, 255, 90)),
             (nose[0] - 5 * size, nose[1] - 5 * size))
    gfx.circle(surf, (255, 255, 255, 255), nose, max(1, size * 0.9))
    back = (hull.x, cy) if rightward else (hull.right, cy)
    gfx.circle(surf, (*trail, 255), back, max(1, size * 0.8))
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


@functools.lru_cache(maxsize=32)
def board_frame(kind, w, h, state):
    """A billboard's picture: the Phantom's eyes over the street, or the run's own cyan chevrons."""
    surf = gfx.surface((w, h), pygame.SRCALPHA)
    if kind == 0:
        gfx.rect(surf, (40, 4, 14, 235), (0, 0, w, h))
        for y in range(0, h, 3):
            gfx.line(surf, (70, 10, 24, 255), (0, y), (w, y), 1)
        cx, cy = w / 2, h * 0.52
        # a hood's outline, and the eyes in it
        gfx.polygon(surf, (120, 16, 40, 255), [(cx - 26, h), (cx - 18, cy - 18), (cx, cy - 27),
                                                (cx + 18, cy - 18), (cx + 26, h)])
        gfx.polygon(surf, (20, 2, 8, 255), [(cx - 18, h), (cx - 13, cy - 12), (cx, cy - 19),
                                             (cx + 13, cy - 12), (cx + 18, h)])
        open_k = (1.0, 0.45, 0.08, 1.0)[state]
        for ex in (-6.5, 6.5):
            eh = max(1, 5 * open_k)
            gfx.ellipse(surf, (255, 150, 40, 120), (cx + ex - 6, cy - eh, 12, eh * 2))
            gfx.ellipse(surf, (255, 210, 80, 255), (cx + ex - 3.5, cy - eh / 2, 7, eh))
        edge = (255, 50, 80, 255)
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
    return surf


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
    surf = gfx.surface((90, 30))
    for i in range(30):
        k = (1 - i / 30) ** 2
        gfx.ellipse(surf, (int(8 * k), int(8 * k), int(7 * k)), (i * 1.5, 15 - (30 - i) * 0.35, 90 - i * 2.8, (30 - i) * 0.7))
    for i in range(10):
        gfx.ellipse(surf, (14, 14, 12), (0, 11, 12 + i * 3, 8))
    return surf


def compose_preview(sky, bands, strips, cam, scale, t=0.0):
    """The city alone at *scale*, from surfaces just baked: for the bake tool's --preview."""
    gfx.set_scale(scale)
    meta = {'bands': {spec['name']: {'beacons': [], 'signs': []} for spec in BANDS}}
    images = dict(bands)
    images['sky'] = sky
    images.update(strips)
    city = MenuCity(images, meta)
    frame = gfx.surface((1280, 720))
    city.draw(frame, cam, t)
    return frame
