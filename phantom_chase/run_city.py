"""The city a run goes through, painted (tools/make_run_city.py): for each district a sky and four bands of towers, by night
and by day.

Where two districts meet, the next one is seen before it is reached: its nearer towers come up from the right at the pace
their band drifts at, and stand against the old sky; then the sky and the far towers turn into its own over the breather.

What is painted is everything that holds still.  What is drawn here is what moves: the beacons and a few cars far off --
little, and high up, for nothing behind a run may pull the eye off the street.

Two cities are more than a frame has time to load, so what is coming is loaded ahead of need on a thread of its own, a piece
at a time, and what has gone by is let go.  Nothing on the screen depends on when that thread is done: a piece that is
needed and not there yet is waited for.
"""

import functools
import json
import math
from concurrent.futures import ThreadPoolExecutor

import pygame

from phantom_chase import districts
from phantom_chase import draw as gfx
from phantom_chase import paths
from phantom_chase.menu_city import beacon_glow, craft
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import CHUNK_WIDTH, DISTRICT_CHUNKS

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
PAR = {spec['name']: spec['par'] for spec in BANDS}
BACK, FRONT = ('sky', 'far', 'midfar'), ('mid', 'near')     # what turns into the next district's, and what gives way to it tower by tower
DISTRICT_PX = DISTRICT_CHUNKS * CHUNK_WIDTH

STEPS = 64                      # from night to day
FAR_OUT = 16                    # steps behind the sun at which a piece is mixed whole
SLICE = 480                     # real pixels of a piece's width mixed in one frame: a whole piece at once was a dropped frame
AHEAD = 2400                    # px of road before a piece is needed that it is sent for

# Cars, far off behind the middle band: (height, px a second and which way, where in its loop, its size, its lights)
LANES = ((236, -46, 0, 0, (255, 70, 110)), (262, 38, 900, 0, (0, 230, 255)), (212, 30, 1700, 0, (255, 210, 120)))


def district(n):
    """The key of the *n*-th district of a run."""
    return districts.of_chunk(n * DISTRICT_CHUNKS).key


@functools.lru_cache(maxsize=None)
def plan(key):
    """What the painter wrote down about a city: {'beacons': {band: [[x, y, phase]]}, 'gaps': {band: [x]}}."""
    with open(paths.resource('assets', 'city', key, 'city.json'), encoding='utf-8') as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def stands_at(n, name):
    """Where the *n*-th district's *name* band begins, in the band's own pixels: x on the screen is this less the camera's x times PAR.
    A band of FRONT begins in a gap between two of the towers before it, so that none is cut in two."""
    if n <= 0 or name not in FRONT:
        return 0.0
    spec = next(spec for spec in BANDS if spec['name'] == name)
    border = WIDTH / 2 + (n * DISTRICT_PX - WIDTH / 2) * spec['par']     # in the middle of the screen as the road gets there
    before = stands_at(n - 1, name)
    at = (border - before) % spec['tile']
    gaps = plan(district(n - 1))['gaps'][name]
    return border + min((gap + turn - at for gap in gaps for turn in (-spec['tile'], 0, spec['tile'])), key=abs, default=0.0)


class Piece:
    """One of a city's pictures, by night and by day, and as it is at this hour."""

    def __init__(self, key, name, step):
        k, shown = gfx.scale / BAKE.get(name, SKY_BAKE), pygame.display.get_surface() is not None
        self.name, self.hours = name, {}
        for when in ('night', 'day'):
            img = pygame.image.load(paths.resource('assets', 'city', key, f'{name}_{when}.webp'))
            w, h = img.get_size()
            img = pygame.transform.smoothscale(img, (max(1, round(w * k)), max(1, round(h * k))))
            if shown:
                img = img.convert() if name == 'sky' else img.convert_alpha()
            self.hours[when] = img
        self.width = self.hours['night'].get_width()
        self.slices = -(-self.width // SLICE)
        self.show(step)

    def show(self, step):
        """All of it as it is *step* of the way from night to day, at once."""
        self.step, self.now, self.next = step, [self._mixed(step, i) for i in range(self.slices)], None

    def mix(self, step):
        """One slice more toward *step*; it is shown when all of them are done."""
        if self.next is None:
            self.next = step, []
        step, done = self.next
        done.append(self._mixed(step, len(done)))
        if len(done) == self.slices:
            self.step, self.now, self.next = step, done, None

    def _mixed(self, step, i):
        night, day = self.hours['night'], self.hours['day']
        area = (i * SLICE, 0, min(SLICE, self.width - i * SLICE), night.get_height())
        if step in (0, STEPS):
            return (day if step else night).subsurface(area)
        mixed = night.subsurface(area).copy()
        day.set_alpha(round(255 * step / STEPS))
        pygame.Surface.blit(mixed, day, (0, 0), area)
        day.set_alpha(None if self.name == 'sky' else 255)
        return mixed

    def draw(self, surface, x, y, left=0, right=None):
        """Side by side from *x*, all in real pixels, between *left* and *right*."""
        right = pygame.Surface.get_width(surface) if right is None else right
        if x < left:                                    # the first copy that reaches *left*
            x += (left - x) // self.width * self.width
        while x < right:
            for img in self.now:
                w = img.get_width()
                if x + w > left and x < right:
                    a, b = max(0, left - x), min(w, right - x)
                    pygame.Surface.blit(surface, img, (x + a, y), (a, 0, b - a, img.get_height()))
                x += w


class RunCity:
    """The whole road's city, seen from wherever the camera is."""

    def __init__(self):
        self.pieces = {}                # {(district's key, name): a Piece, or the promise of one}
        self._thread = None
        self._scale = gfx.scale
        self._over = None

    # ---- what is needed, and when ---------------------------------------------------------------------
    @staticmethod
    def _seen(cam_x):
        """[(n, name, left, right)]: the FRONT bands in view, each district's between two edges in game pixels."""
        n, out = max(0, int((cam_x + WIDTH / 2) // DISTRICT_PX)), []
        for name in FRONT:
            for m in range(max(0, n - 1), n + 2):
                left = stands_at(m, name) - cam_x * PAR[name] if m else 0
                right = stands_at(m + 1, name) - cam_x * PAR[name]
                if left < WIDTH and right > 0:
                    out.append((m, name, max(0, left), min(WIDTH, right)))
        return out

    @staticmethod
    def _back(cam_x):
        """(n, the one before it if that still shows or None, how much of n's shows): the sky and the far towers."""
        here, before, k = districts.palette_at(cam_x + WIDTH / 2)
        n = max(0, int((cam_x + WIDTH / 2) // DISTRICT_PX))
        return n, n - 1 if before is not None and k < 1 else None, k

    def _needs(self, cam_x):
        n, before, _ = self._back(cam_x)
        return {(district(m), name) for m in (n, before) if m is not None for name in BACK} \
            | {(district(m), name) for m, name, _, _ in self._seen(cam_x)}

    def _tend(self, cam_x, step):
        """Everything needed is here, what will be soon is sent for, and what has gone by is let go."""
        if self._scale != gfx.scale:
            self.pieces, self._scale, self._over = {}, gfx.scale, None
        needs = self._needs(cam_x)
        soon = self._needs(cam_x + AHEAD) - needs
        for one in [one for one in self.pieces if one not in needs and one not in soon]:
            del self.pieces[one]
        for one in needs:
            piece = self.pieces.get(one)
            if piece is None:
                self.pieces[one] = Piece(*one, step)
            elif not isinstance(piece, Piece):
                self.pieces[one] = piece.result()
        for one in sorted(soon - set(self.pieces)):
            if self._thread is None:
                self._thread = ThreadPoolExecutor(1, 'city')
            self.pieces[one] = self._thread.submit(Piece, *one, step)
        for one in soon:
            if not isinstance(self.pieces[one], Piece) and self.pieces[one].done():
                self.pieces[one] = self.pieces[one].result()

    def _hour(self, step):
        """Night and day are mixed a slice a frame: both cities drawn over each other on every frame took three times as long."""
        here = [piece for piece in self.pieces.values() if isinstance(piece, Piece)]
        for piece in here:                              # another run, at another hour: all of it at once
            if abs(piece.step - step) > FAR_OUT:
                piece.show(step)
        piece = next((piece for piece in here if piece.next is not None), None) or max(here, key=lambda piece: abs(piece.step - step))
        if piece.next is not None or piece.step != step:
            piece.mix(step)

    # ---- drawing it -------------------------------------------------------------------------------------
    def draw(self, surface, cam_x, t, day):
        """The city from *cam_x* at time *t*; *day*, 0 to 1: how far the sun is up."""
        s, step = gfx.scale, round(STEPS * max(0.0, min(1.0, day)))
        self._tend(cam_x, step)
        self._hour(step)
        n, before, k = self._back(cam_x)
        if before is None:
            self._over = None
            self._draw_back(surface, n, cam_x, t, day)
        else:
            self._draw_back(surface, before, cam_x, t, day)
            if self._over is None:
                self._over = gfx.surface((WIDTH, FOOT + 98))
            self._draw_back(self._over, n, cam_x, t, day)
            self._over.set_alpha(round(255 * k))
            gfx.blit(surface, self._over, (0, 0))
        self._draw_cars(surface, t)
        for m, name, left, right in self._seen(cam_x):
            spec = next(spec for spec in BANDS if spec['name'] == name)
            at = stands_at(m, name) - cam_x * spec['par']
            self.pieces[district(m), name].draw(surface, round(at * s), round(spec['top'] * s), round(left * s), round(right * s))
            self._draw_beacons(surface, m, spec, cam_x, t, day, left, right)

    def _draw_back(self, surface, n, cam_x, t, day):
        s = gfx.scale
        self.pieces[district(n), 'sky'].draw(surface, 0, 0)
        for spec in BANDS:
            if spec['name'] in BACK:
                self.pieces[district(n), spec['name']].draw(surface, round(-cam_x * spec['par'] * s), round(spec['top'] * s))
                self._draw_beacons(surface, n, spec, cam_x, t, day, 0, WIDTH)

    @staticmethod
    def _draw_beacons(surface, n, spec, cam_x, t, day, left, right):
        if day >= 0.6:
            return
        for bx, by, phase in plan(district(n))['beacons'][spec['name']]:
            on = (t + phase) % 2.4
            x = left + (bx + stands_at(n, spec['name']) - cam_x * spec['par'] - left) % spec['tile']
            if on < 0.9 and x < right:
                gfx.blit(surface, beacon_glow(round((1 - on / 0.9 * 0.4) * 8)), (x - 6, by - 6), special_flags=pygame.BLEND_RGB_ADD)

    @staticmethod
    def _draw_cars(surface, t):
        loop = WIDTH + 700
        for y, speed, start, near, trail in LANES:
            x = (start + t * abs(speed)) % loop - 350
            art = craft(near, speed > 0, trail)
            w, h = art.get_size()
            gfx.blit(surface, art, ((x if speed > 0 else WIDTH - x) - w / 2, y + math.sin(t * 1.3 + start) - h / 2))
