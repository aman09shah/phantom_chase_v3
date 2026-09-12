"""Import shim that makes the game module importable with no display or mixer.

``phantoms_assasin.py`` calls ``pygame.init()`` and ``pygame.display.set_mode()``
at import time, so on a machine with no display it cannot be imported *at all* —
not even to reach a class definition.  Importing this module first points SDL at
its dummy drivers, after which the whole module imports cleanly and every class
in it is available for headless use.

Always import the game through here, never directly::

    from phantom.headless import game
    sim = game.SimCore(...)
"""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import phantoms_assasin as game  # noqa: E402  (must follow the env setup)

__all__ = ["game"]
