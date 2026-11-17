"""The shared icon sheet: the coin, the revive token and each thing the shop sells, as PNGs in
assets/icons painted by tools/make_icons.py (re-run it to re-make them).

image(name, size) is the icon *size* game units square, smoothed down from its MASTER px
picture at the screen's real scale, so it is as sharp in the shop at 1080p as at 720p.
"""

import functools

import pygame

from phantom_chase import draw as gfx
from phantom_chase.paths import resource

MASTER = 64                     # the PNGs' size, px: smoothed down to wherever an icon is shown
NAMES = ('coin', 'blaster', 'dash', 'jet', 'trap', 'armor', 'potion', 'magnet', 'mult', 'spare_pip',
         'spare_revive', 'district_neon_row', 'district_stacks', 'district_foundry', 'district_skyway',
         'district_blackout')
# The shop's rows, by their save keys
SHOP = {'shoot': 'blaster', 'dash': 'dash', 'double_jump': 'jet', 'trap': 'trap', 'armor_level': 'armor',
        'revival_potion': 'potion', 'magnet_upgrade': 'magnet', 'score_mult': 'mult', 'spare_pip': 'spare_pip',
        'spare_revive': 'spare_revive'}


@functools.lru_cache(maxsize=None)
def _master(name):
    return pygame.image.load(resource('assets', 'icons', name + '.png'))


@functools.lru_cache(maxsize=256)
def image(name, size):
    """The icon *name*, *size* game units square."""
    return gfx.wrap(pygame.transform.smoothscale(_master(name), gfx.sized((size, size))))


gfx.on_scale_change(image.cache_clear)


def blit(surface, name, centre, size, alpha=255):
    """Draw the icon *name* centred on *centre*."""
    img = image(name, size)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(max(0, int(alpha)))
    gfx.blit(surface, img, (round(centre[0] - size / 2), round(centre[1] - size / 2)))
