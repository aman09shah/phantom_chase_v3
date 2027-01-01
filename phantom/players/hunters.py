"""Players of the HUNT, for measuring it (tools/hunt_curve.py) and for its tests: each reads the run
and holds a person's keys, seeing what the droid does SEES_LATE frames after it does it.

    idle    holds nothing: what the Phantom does by itself
    runner  jumps what is in its way, and presses nothing else
    mash    presses everything, whenever
    dasher  DASH whenever the droid is in reach, and nothing else
    shooter SHOOT from near by, and nothing else
    lit     any move that is lit, one every 0.8 s
    cued    does what the cue over the droid says, a person's moment late
    hunter  plays it: DASH once the droid's own is spent or it cannot see you, SHOOT from too near for it to
            see the shot, the trick for the moment, and over its shot as it aims
"""

import random
from collections import deque

import pygame

from phantom_chase import bots, hands, hunt
from phantom_chase.tuning import HUNT_DASH_REACH_PX, HUNT_RISE_FRAMES, HUNT_SHOT_CUE_PX

NAMES = ('idle', 'runner', 'mash', 'dasher', 'shooter', 'lit', 'cued', 'hunter')
SEES_LATE = 14                  # frames: a person's quarter of a second
JUMP, BACK = pygame.K_SPACE, pygame.K_LEFT
KEY = {move: codes[0] for move, codes in hunt.KEYS.items()}
DASH, SHOOT = KEY['dash'], KEY['shoot']


class Hunter:
    def __init__(self, name='hunter', seed=0):
        assert name in NAMES
        self.name, self.rng, self.fingers = name, random.Random(f"{name}:{seed}"), bots._Fingers()
        self.seen = deque(maxlen=SEES_LATE + 1)
        self.clock = 0

    def __call__(self, sim):
        """The keys held this frame."""
        tap, rng = self.fingers.tap, self.rng
        if self.name == 'idle':
            return bots.Held()
        if self.name == 'mash':
            if rng.random() < 0.12:
                tap(rng.choice((JUMP, *KEY.values())))
            return bots.Held(self.fingers.held())
        e, p, world = sim.enemy, sim.seats[1].player, sim.world
        self.clock += 1
        self.seen.append((p.world_x - e.world_x, e.y - p.y, hunt.dash_lit(p), p.invincible > SEES_LATE,
                          hunt.aiming(p), hunt.cue(e, p), hunt.under(e, p)))
        gap, up, its_dash, blinking, aimed, cue, beneath = self.seen[0]
        # what is in its way: seen as it comes, and jumped
        coming = hands.wall_ahead(e, world.platforms, world.obstacles)
        field = next((f for f in sim.rubble if f.armed and 0 < f.left - e.world_x < 70), None)
        if e.on_ground and (coming < 80 or field is not None or hands.gap_ahead(e, world.platforms) < 60):
            tap(JUMP, 14)                               # held, for the height of it
        elif e.vy > 0 and e.air_jumps and coming < 40:
            tap(JUMP, 14)                               # short of the top: once more, in the air
        gate = next((g for g in world.lasers if g.can_open and g.in_zone(e.world_x + e.width / 2)), None)
        also = {BACK} if gate is not None else set()    # a laser gate: held back on its strip, it powers down
        if self.name == 'runner':
            return bots.Held(self.fingers.held(also))
        near = 30 < gap < HUNT_DASH_REACH_PX and abs(up) < 50 and not blinking
        if self.name == 'dasher':
            if near:
                tap(DASH)
        elif self.name == 'shooter':
            if near:
                tap(SHOOT)
        elif self.name == 'lit':
            lit = [KEY[move] for move in hunt.MOVES if hunt.ready(e, move)]
            if lit and self.clock % 48 == 0:
                tap(rng.choice(lit))
        elif self.name == 'cued':
            if cue:
                tap({**KEY, 'jump': JUMP}[cue])
        elif e.buried:
            if e.rise is None:
                ahead = p.world_x - e.world_x + (p.running_speed() - e.vx) * HUNT_RISE_FRAMES
                if beneath and not blinking:
                    tap(KEY['phase_shift'])
                elif ahead < 0:
                    also = {BACK}                       # past it: hung back
        else:
            busy = e.pouncing or e.telegraph or blinking
            if aimed and e.on_ground:
                tap(JUMP, 6)                            # it takes aim: over its shot
            elif e.fleeing > 0:
                if gap > -130:
                    tap(DASH)                           # its Reversal: away from it
            elif e.ambushing:
                if up > 20 and -170 < gap < 0 and e.on_ground:
                    tap(JUMP, 10)                       # it jumps you: up with it
            elif not busy and near and (not its_dash or hunt.unseen(e)):
                tap(DASH)
            elif not busy and near and gap < HUNT_SHOT_CUE_PX:
                tap(SHOOT)
            if not busy and gap > 0 and self.clock % 12 == 0:
                order = (('rage', 'split', 'phase_shift', 'stealth') if gap > 300 else ('stealth', 'split', 'rage')
                         if its_dash else ('ambush', 'phase_shift', 'rage'))
                move = next((m for m in order if hunt.ready(e, m) and (its_dash or m in hunt.answers(e, p))), None)
                if move:
                    tap(KEY[move])
        return bots.Held(self.fingers.held(also))
