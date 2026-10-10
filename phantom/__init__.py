"""Headless simulation support for Phantom Chase.

The game itself lives in ``phantoms_assasin.py``.  This package imports that
simulation without a display, drives it on a fixed timestep, and keeps seeding
and configuration in one place.  The game ships it because Adaptive mode runs
on ``phantom.dda``; the test suite and the tools in ``tools/`` drive the game
through it too.

    from phantom.runner import run_episode
    print(run_episode()["distance"])
"""

from phantom.config import AgentConfig, RunConfig, SimConfig
from phantom.nulls import NO_KEYS, CountingSound, Keys, NullParticles, NullSound
from phantom.seeding import set_seed, set_vfx_seed

__all__ = [
    "AgentConfig", "RunConfig", "SimConfig",
    "Keys", "NO_KEYS", "CountingSound", "NullParticles", "NullSound",
    "set_seed", "set_vfx_seed",
]
