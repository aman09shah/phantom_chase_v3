"""Import shim that makes the game module importable with no display or mixer.

``phantoms_assasin.py`` calls ``pygame.init()`` and ``pygame.display.set_mode()``
at import time, so on a machine with no display it cannot be imported *at all* —
not even to reach a class definition.  Importing this module first points SDL at
its dummy drivers, after which the whole module imports cleanly and every class
in it is available for headless use.

Always import the game through here, never directly::

    from phantom.headless import game
    sim = game.SimCore(...)

When the game is *running* -- started as a script, so it lives under ``__main__``
-- that copy is handed back instead.  Importing the file again would load a
second copy of it, whose own start-up would point SDL at the dummy driver and
re-open the display: the player's window would be resized and the frame would
come out laid out at one scale inside art of another.  Anything loaded into a
running game that imports it -- a scripted player or telemetry driven from a
tool that started the game -- gets the game that is already playing.
"""

import os
import sys

_running = sys.modules.get("__main__")
if getattr(_running, "__file__", None) and os.path.basename(_running.__file__) == "phantoms_assasin.py":
    game = _running                     # already running, with a real window: use it as it is
else:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    import phantoms_assasin as game  # noqa: E402  (must follow the env setup)

__all__ = ["game"]
