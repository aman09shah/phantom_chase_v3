"""Turn the Cyber Gun's and the Heli Bomber's pictures out of violet, in place: what hunts you is lit red (hardlight.DANGER).

models.py made them violet.  Run it once, on fresh renders: python tools/threats/repaint.py
"""
import os

import numpy as np
import pygame

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets', 'threats')
VIOLET = (0.67, 0.99)           # the hues turned, of a wheel of 1: the hull's violet to the gun's rose, not a cockpit's blue
LIT = (0.70, 0.82)              # from here to here in brightness, a part goes from metal to light
RED = np.array((1.0, 0.16, 0.22))               # a light, at its brightest
METAL = np.array((0.60, 0.63, 0.78))            # the hull


def repaint(rgb):
    """*rgb* (wide, high, 3; 0-1): its violet lights red, and its violet metal dark steel."""
    top, low = rgb.max(2), rgb.min(2)
    d = np.where(top > low, top - low, 1)
    r, g, b = (rgb[..., i] for i in range(3))
    hue = np.where(top == r, (g - b) / d % 6, np.where(top == g, (b - r) / d + 2, (r - g) / d + 4)) / 6
    sat = (top - low) / np.where(top > 0, top, 1)
    turn = (sat > 0.2) & (hue > VIOLET[0]) & (hue < VIOLET[1])
    lit = np.clip((top - LIT[0]) / (LIT[1] - LIT[0]), 0, 1)[..., None]
    pale = np.clip(1 - sat / 0.6, 0, 1)[..., None]                  # a light's white glint stays white
    red = (RED + (1 - RED) * pale) * top[..., None]
    return np.where(turn[..., None], red * lit + METAL * top[..., None] * (1 - lit), rgb)


if __name__ == '__main__':
    for name in ('gun', 'heli', 'rotor', 'bomb'):
        path = os.path.join(HERE, name + '.png')
        art = pygame.image.load(path)
        px = pygame.surfarray.pixels3d(art)
        px[:] = np.rint(repaint(px / 255) * 255).astype('uint8')
        del px
        pygame.image.save(art, path)
