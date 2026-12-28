"""Players of the HUNT, for measuring it (tools/hunt_curve.py) and for its tests: each reads the run
and holds a person's keys.

    idle    holds nothing: what the chase does by itself
    mash    presses everything, whenever
    dasher  DASH the moment it is back and the droid is in reach, and nothing else
    hunter  plays it: draws out the droid's dash with a shot, dashes once it is spent, winds up out of its range
"""

import random

import pygame

from phantom_chase import bots, hunt

NAMES = ('idle', 'mash', 'dasher', 'hunter')
JUMP, BACK, DASH, SHOOT, TRICK = pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, hunt.SHOOT_KEY, hunt.TRICK_KEY


class Hunter:
    def __init__(self, name='hunter', seed=0):
        assert name in NAMES
        self.name, self.rng, self.fingers = name, random.Random(f"{name}:{seed}"), bots._Fingers()
        self.waited = 0             # frames in reach of a droid that has kept its dash

    def __call__(self, sim):
        """The keys held this frame."""
        tap, rng = self.fingers.tap, self.rng
        if self.name == 'idle':
            return bots.Held()
        if self.name == 'mash':
            if rng.random() < 0.12:
                tap(rng.choice((JUMP, DASH, SHOOT, TRICK)))
            return bots.Held(self.fingers.held())
        e, p = sim.enemy, sim.seats[1].player
        gap, level = p.world_x - e.world_x, abs(p.y - e.y) < 45
        world = sim.world
        if e.on_ground and e.vx > 1 and min(bots.gap_ahead(e, world.platforms),
                                            bots.wall_ahead(e, world.platforms, world.obstacles)) < 80:
            tap(JUMP, 6)
        open_ = p.invincible < 10
        reach = 30 < gap < 200
        if self.name == 'dasher':
            if reach:
                tap(DASH)
            return bots.Held(self.fingers.held())
        if p.y < e.y - 60 and 0 < gap < 160 and e.vy > -1 and p.on_ground:
            tap(JUMP, 6)                                # it is up on a ledge: after it
        if e.on_ground and any(0 < f.x - e.world_x < 110 and f.vx < 0 and abs(f.y - e.y + 22) < 40 for f in p.fireballs):
            tap(JUMP, 6)                                # its shot, jumped
        gate = next((g for g in world.lasers if g.can_open and g.in_zone(e.world_x + e.width / 2)), None)
        also = {BACK} if gate is not None else set()    # a laser gate: held back on its strip, it powers down
        armed = p.can_shoot and p.shot_ready
        no_dash = not p.can_dash or p.dash_cooldown > 20 or e.current_ability == 'stealth'
        self.waited = 0 if no_dash or not reach else self.waited + 1
        if open_ and reach and level and (no_dash or self.waited > 90):
            tap(DASH)
        bait = not no_dash and reach                    # its dash is ready: a shot from close makes it spend it
        if open_ and (300 if armed and not bait else 0) < gap < 600 and level and not e.pounce_tell and not e.pouncing:
            tap(SHOOT)
        if (240 if armed else 0) < gap < 700:           # wound up where its blaster cannot counter it
            tap(TRICK)
        return bots.Held(self.fingers.held(also))
