"""The developer panel's settings: F10, for trying anything in the game without earning it.

Run from the code it is always there; a packaged build (the Store's, the installer's) never
opens it unless PHANTOM_CHASE_DEV=1 is set.  What it does lives on Game (the _dev_ methods),
since every row reaches into the save, the shop or a run; this is what it offers.
"""

import os
import sys

ENV = 'PHANTOM_CHASE_DEV'
COINS = 10_000                                   # one press: more than every upgrade bar the multiplier
RUNS = (0, 1, 3, 5, 9, 10, 25, 50)               # runs played, round the newcomer ease (NEWCOMER_RUNS)
SPEEDS = (0.25, 0.5, 1.0, 2.0)                   # the game's speed: slow to watch, fast to get somewhere
SPAWNS = ('LASER GATE', 'CYBER GUN', 'HELI BOMBER', 'RAGE BURST', 'STEALTH', 'PHASE SHIFT', 'SHIELD BREAK')
GATE_AHEAD = 700                                 # a spawned laser gate stands this far in front


def available():
    """True run from the code, or with PHANTOM_CHASE_DEV=1: never in a player's packaged game."""
    return not getattr(sys, 'frozen', False) or os.environ.get(ENV) == '1'


def speed_text(speed):
    return f'{speed:g}x'


def step(values, now, by):
    """The value *by* places along *values* from *now*, stopping at either end."""
    at = values.index(now) if now in values else 0
    return values[max(0, min(len(values) - 1, at + by))]
