"""One place to seed everything, so a run can be reproduced from its config.

Every experiment records the seed it was given; calling :func:`set_seed` with
that value is the whole of what reproduction requires.
"""

import random

import numpy as np


def set_seed(seed):
    """Seed every RNG the *simulation* draws from.

    Deliberately does **not** seed ``phantoms_assasin.VFX_RNG``.  Visual effects
    were split onto their own stream precisely so that drawing cannot perturb
    the world, which is what lets a headless run and a rendered run of the same
    seed agree.  Use :func:`set_vfx_seed` if you want reproducible *video*.

    Returns the seed, so it can be logged inline.
    """
    random.seed(seed)
    np.random.seed(seed)
    return seed


def set_vfx_seed(seed):
    """Seed the visual-effects stream.  Only needed for reproducible recordings."""
    from phantom.headless import game

    game.VFX_RNG.seed(seed)
    return seed
