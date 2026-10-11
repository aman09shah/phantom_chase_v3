"""Headless experiment harness for Phantom Chase.

The game itself still lives in ``phantoms_assasin.py``.  This package is the
part a reviewer runs: it imports the simulation without a display, drives it on
a fixed timestep, and keeps seeding and configuration in one auditable place.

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
