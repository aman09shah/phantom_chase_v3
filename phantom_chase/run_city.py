"""The city a run goes through, painted (tools/make_run_city.py): four bands of towers under a sky, by night and by day.

Each district has a look of its own in CITIES.  One that has none yet is drawn as it always was
(ParallaxBackground), and the two dissolve into each other where the districts meet.

What is painted is everything that holds still.  What is drawn here is what moves: the cloud, the beacons and a few cars
far off -- little, and high up, for nothing behind a run may pull the eye off the street.
"""

import functools
import json
import math
import os

import pygame

from phantom_chase import districts
from phantom_chase import draw as gfx
from phantom_chase import paths, skyline
from phantom_chase.menu_city import beacon_glow, craft
from phantom_chase.screen import WIDTH

FOOT = 622                      # where every band stands: behind the edge of the street
SKY_BAKE = 1                    # the scale each piece is painted at, against 1280x720: the softer, the less
BAKE = {'far': 1, 'midfar': 1.5, 'mid': 1.5, 'near': 1.5}

# The bands, far to near: how the towers stand.  par: the share of the street's speed each drifts at
BANDS = (
    dict(name='far', par=0.04, tile=1920, top=140, w=(34, 100), gap=(-12, 2), tops=(300, 420), tall=(185, 290), tall_p=0.24,
         win=(1.5, 1.8, 4, 5), lit=0.42, neon=0.0, bloom=2, scale=0.65, spires=0.18, side=0.3),
    dict(name='midfar', par=0.10, tile=2300, top=190, w=(48, 116), gap=(-8, 10), tops=(350, 470), tall=(250, 335), tall_p=0.2,
         win=(2.2, 2.6, 6, 7), lit=0.6, neon=0.3, bloom=3, scale=0.85, spires=0.1, side=0.3),
    dict(name='mid', par=0.20, tile=2700, top=230, w=(66, 150), gap=(6, 46), tops=(410, 530), tall=(300, 385), tall_p=0.2,
         win=(3.2, 3.6, 8, 10), lit=0.62, neon=0.55, bloom=4, scale=1.0, tanks=True, spires=0.04, roofs=0.22, side=0.26, board_from=92),
    dict(name='near', par=0.36, tile=3100, top=400, w=(90, 190), gap=(60, 260), tops=(500, 575), tall=(455, 490), tall_p=0.16,
         win=(4.5, 5, 13, 15), lit=0.2, neon=0.0, bloom=5, scale=1.3, tanks=True, setback=0.3, spires=0.0, side=0.24),
)


# Each sky's (y, colour) stops go dark under FOOT: it is what a pit in the street is seen to be full of
def _air(wall, fog, k, start, rim, rim_k, bloom, power=1.2):
    """How a band looks at an hour: its walls, the mist at its feet and from where, the light on its edges, and its glow."""
    return dict(wall=wall, fog=fog, fog_k=k, fog_from=start, fog_pow=power, rim=rim, rim_k=rim_k, bloom_k=bloom)


CITIES = {
    # Where a run starts: a city selling something.  Teal over magenta by night, a low gold sun by day
    'neon_row': dict(
        seed=7,
        neon=((0, 240, 255), (255, 50, 200), (255, 180, 60), (180, 90, 255), (255, 60, 110)),
        boards=((255, 50, 200), (180, 90, 255), (255, 60, 110), (60, 150, 255)),       # none gold: a coin is
        windows=((255, 200, 140), (150, 225, 255), (255, 150, 215), (230, 230, 255), (255, 214, 160)),
        night=dict(
            stops=((0, (6, 10, 40)), (170, (16, 30, 82)), (330, (44, 52, 126)), (450, (112, 62, 150)), (560, (206, 84, 160)), (620, (220, 98, 160)), (626, (26, 16, 46)), (720, (12, 8, 26))),
            orb=(968, 176, 40), face=(232, 240, 255), marks=0.13, halo=((9, 0.35, (150, 205, 255)), (70, 0.16, (110, 120, 220))), stars=130,
            cloud_y=250, cloud_h=95, cloud_k=0.5, cloud=(38, 44, 104), belly=(134, 84, 168),
            bands=dict(far=_air((62, 84, 148), (150, 104, 184), 0.8, 300, (150, 180, 235), 0.35, 0.5),
                       midfar=_air((46, 48, 112), (142, 70, 160), 0.75, 350, (150, 140, 230), 0.4, 0.65),
                       mid=_air((28, 26, 70), (92, 42, 122), 0.7, 420, (110, 110, 210), 0.45, 0.75),
                       near=_air((15, 15, 40), (40, 26, 76), 0.6, 520, (60, 70, 140), 0.5, 0.4))),
        day=dict(
            stops=((0, (58, 118, 186)), (170, (98, 158, 208)), (320, (168, 196, 212)), (430, (244, 206, 176)), (540, (255, 178, 140)), (620, (252, 166, 140)), (626, (50, 38, 72)), (720, (20, 15, 34))),
            orb=(968, 330, 62), face=(255, 250, 226), marks=0.0, halo=((26, 0.2, (255, 190, 110)), (150, 0.2, (255, 150, 80))), stars=0,
            cloud_y=215, cloud_h=105, cloud_k=0.75, cloud=(214, 222, 236), belly=(255, 226, 200),
            bands=dict(far=_air((150, 164, 200), (240, 198, 184), 0.8, 300, (255, 232, 208), 0.6, 0.15),
                       midfar=_air((112, 118, 172), (214, 158, 168), 0.75, 350, (255, 214, 184), 0.6, 0.2),
                       mid=_air((70, 72, 128), (142, 106, 148), 0.7, 420, (236, 178, 168), 0.6, 0.3),
                       near=_air((36, 38, 78), (74, 60, 104), 0.6, 520, (150, 120, 160), 0.55, 0.15))),
    ),
}

STEPS = 64                      # from night to day
FAR_OUT = 8                     # steps behind the sun at which a piece is mixed whole
SLICE = 480                     # real pixels of a piece's width mixed in one frame: a whole piece at once was a dropped frame

# Cars, far off behind the middle band: (height, px a second and which way, where in its loop, its size, its lights)
LANES = ((236, -46, 0, 0, (255, 70, 110)), (262, 38, 900, 0, (0, 230, 255)), (212, 30, 1700, 0, (255, 210, 120)))


def share(world_x):
    """(the painted city at *world_x*, how much of it shows: 1 in it, 0 out of it, between as districts meet), or (None, 0)."""
    here, before, t = districts.palette_at(world_x)
    if here.key in CITIES:
        return here.key, 1.0 if before is None or before.key in CITIES else t
    if before is not None and before.key in CITIES:
        return before.key, 1.0 - t
    return None, 0.0


@functools.lru_cache(maxsize=2)
def city(key):
    return RunCity(key)


class RunCity:
    """One district's city, at the scale it is drawn at."""

    def __init__(self, key, folder=None):
        self.key = key
        self._folder = folder or paths.resource('assets', 'city', key)
        with open(self._path('city.json'), encoding='utf-8') as f:
            self.beacons = json.load(f)
        self._made, self._at = None, None
        self._now = {}                  # each piece as it is at this hour: (which of STEPS, its slices left to right)
        self._next = None               # the piece being mixed for the hour to come: (its name, which step, slices so far)

    def _path(self, name):
        return os.path.join(self._folder, name)

    def prepare(self):
        self._art()

    def _art(self):
        s = gfx.scale
        if self._made is None or self._at != s:
            shown, out = pygame.display.get_surface() is not None, {}
            for name in ('sky', *BAKE):
                k = s / BAKE.get(name, SKY_BAKE)
                for when in ('night', 'day'):
                    img = pygame.image.load(self._path(f'{name}_{when}.webp'))
                    w, h = img.get_size()
                    img = pygame.transform.smoothscale(img, (max(1, round(w * k)), max(1, round(h * k))))
                    if shown:
                        img = img.convert() if name == 'sky' else img.convert_alpha()
                    out[name, when] = img
            self._made, self._at, self._now, self._next = out, s, {}, None
        return self._made

    def _hour(self, day):
        """Every piece as it is with the sun *day* of the way up.  Night and day are mixed a slice a frame, and a piece is
        shown when all of it is done: both cities drawn over each other on every frame took three times as long."""
        self._art()
        at = round(STEPS * max(0.0, min(1.0, day)))
        for name in ('sky', *BAKE):                     # the first frame, or another run at another hour: all of it at once
            if name not in self._now or abs(self._now[name][0] - at) > FAR_OUT:
                self._now[name] = at, [self._mixed(name, at, i) for i in range(self._slices(name))]
                self._next = None
        if self._next is None:
            late = min(self._now, key=lambda name: (-abs(self._now[name][0] - at), name))
            if self._now[late][0] != at:
                self._next = late, at, []
        if self._next is not None:
            name, step, done = self._next
            done.append(self._mixed(name, step, len(done)))
            if len(done) == self._slices(name):
                self._now[name], self._next = (step, done), None
        return {name: slices for name, (_, slices) in self._now.items()}

    def _slices(self, name):
        return -(-self._made[name, 'night'].get_width() // SLICE)

    def _mixed(self, name, step, i):
        """Slice *i* of a piece, *step* of the way from night to day."""
        night, day = self._made[name, 'night'], self._made[name, 'day']
        w, h = night.get_size()
        area = (i * SLICE, 0, min(SLICE, w - i * SLICE), h)
        if step in (0, STEPS):
            return (day if step else night).subsurface(area)
        mixed = night.subsurface(area).copy()
        day.set_alpha(round(255 * step / STEPS))
        pygame.Surface.blit(mixed, day, (0, 0), area)
        day.set_alpha(None if name == 'sky' else 255)
        return mixed

    def draw(self, surface, cam_x, t, day, world_x=0):
        """The city from *cam_x* at time *t*; *day*, 0 to 1: how far the sun is up.  The next district's landmarks come up
        behind the near towers, for the road ahead is seen before it is reached."""
        s, art = gfx.scale, self._hour(day)
        self._tiled(surface, art['sky'], 0, 0)
        for spec in BANDS:
            name = spec['name']
            if name == 'near':
                skyline.draw(surface, cam_x, world_x, t, without=self.key)
            self._tiled(surface, art[name], cam_x * spec['par'] * s, round(spec['top'] * s))
            if day < 0.6:
                self._draw_beacons(surface, name, spec, cam_x, t)
            if name == 'midfar':
                self._draw_cars(surface, t)

    @staticmethod
    def _tiled(surface, slices, offset, y):
        wide, right = sum(img.get_width() for img in slices), pygame.Surface.get_width(surface)
        x = round(-(offset % wide))
        while x < right:
            for img in slices:
                if x + img.get_width() > 0 and x < right:
                    pygame.Surface.blit(surface, img, (x, y))
                x += img.get_width()

    def _draw_beacons(self, surface, name, spec, cam_x, t):
        for bx, by, phase in self.beacons[name]:
            on = (t + phase) % 2.4
            x = (bx - cam_x * spec['par']) % spec['tile']
            if on < 0.9 and x < WIDTH + 6:
                gfx.blit(surface, beacon_glow(round((1 - on / 0.9 * 0.4) * 8)), (x - 6, by - 6), special_flags=pygame.BLEND_RGB_ADD)

    @staticmethod
    def _draw_cars(surface, t):
        loop = WIDTH + 700
        for y, speed, start, near, trail in LANES:
            x = (start + t * abs(speed)) % loop - 350
            art = craft(near, speed > 0, trail)
            w, h = art.get_size()
            gfx.blit(surface, art, ((x if speed > 0 else WIDTH - x) - w / 2, y + math.sin(t * 1.3 + start) - h / 2))
