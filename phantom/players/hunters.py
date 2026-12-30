"""Players of the HUNT, for measuring it (tools/hunt_curve.py) and for its tests: each reads the run
and holds a person's keys, seeing what the droid does SEES_LATE frames after it does it.

    idle    holds nothing: what the chase does by itself
    mash    presses everything, whenever
    dasher  DASH the moment it is back and the droid is in reach, and nothing else
    cycle   DASH, SHOOT and TRICK in turn, never looking, jumping what is in its way
    lit     any move that is lit, one every 0.8 s, jumping what is in its way
    marks   does what the cue over the first droids says, and what it taught once it is gone: SHOOT at a lit dash,
            DASH at a spent one near by, TRICK when neither will do
    reader  DASH whenever one would land clean, TRICK whenever it is full, never SHOOT
    stealth STEALTH whenever it can have it, and DASH from it, and nothing else
    bait    SHOOT while its dash is lit and DASH once it is not, and nothing else
    hunter  plays it: draws out the droid's dash, dashes once it is spent or from STEALTH, winds up out
            of its blaster's range and picks the trick for the moment
"""

import random
from collections import deque

import pygame

from phantom_chase import bots, hunt
from phantom_chase.tuning import HUNT_DASH_CLIMB_PX, HUNT_DASH_REACH_Y, HUNT_RISE_FRAMES

NAMES = ('idle', 'mash', 'dasher', 'cycle', 'lit', 'marks', 'reader', 'stealth', 'bait', 'hunter')
SEES_LATE = 14                  # frames: a person's quarter of a second
JUMP, BACK, DASH, SHOOT, TRICK = pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, hunt.SHOOT_KEY, hunt.TRICK_KEY


class Hunter:
    def __init__(self, name='hunter', seed=0):
        assert name in NAMES
        self.shoots = True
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
                tap(rng.choice((JUMP, DASH, SHOOT, TRICK)))
            return bots.Held(self.fingers.held())
        e, p, world = sim.enemy, sim.seats[1].player, sim.world
        self.clock += 1
        self.seen.append((p.world_x - e.world_x, e.y - p.y, p.can_dash and p.dash_cooldown <= 0, p.invincible > SEES_LATE,
                          p.can_shoot and p.shot_ready, p.on_ground, hunt.opening(e, p), p.dash_cooldown, e.buried, hunt.cue(e, p), hunt.aiming(p)))
        gap, up, its_dash, blinking, armed, standing, mark, bar, dived, cue, aimed = self.seen[0]
        if e.on_ground and e.vx > 1 and min(bots.gap_ahead(e, world.platforms),
                                            bots.wall_ahead(e, world.platforms, world.obstacles)) < 80:
            tap(JUMP, 6)
        if self.name == 'cycle':
            if self.clock % 40 == 0:
                tap((DASH, SHOOT, TRICK)[self.clock // 40 % 3])
            return bots.Held(self.fingers.held())
        if e.buried and self.name in ('marks', 'reader', 'stealth', 'hunter'):      # under the street: up again, under it
            if e.rise is not None:
                return bots.Held(self.fingers.held())
            if self.name != 'hunter':
                if mark == 'now':
                    tap(TRICK)
                return bots.Held(self.fingers.held())
            if mark == 'now':
                tap(TRICK)
            ahead = gap + (p.running_speed() - e.vx) * HUNT_RISE_FRAMES
            return bots.Held(self.fingers.held({BACK} if ahead < 0 else set()))         # past it: hung back
        reach = 30 < gap < 200
        if self.name == 'dasher':
            if reach:
                tap(DASH)
            return bots.Held(self.fingers.held())
        back = hunt.charges(e)
        if self.name == 'lit':
            lit = [k for k, share in zip((DASH, SHOOT, TRICK), (back['dash'], back['shoot'], back['trick'])) if share >= 1]
            if lit and self.clock % 48 == 0:
                tap(rng.choice(lit))
            return bots.Held(self.fingers.held())
        if self.name == 'marks':                        # the cue over the first droids, and then what it taught
            if sim.rules.marked:
                if cue:
                    tap({'dash': DASH, 'shoot': SHOOT, 'trick': TRICK, 'jump': JUMP}[cue])
            elif aimed and e.on_ground:
                tap(JUMP, 6)                            # as it was told to
            elif not its_dash and 30 < gap < 150 and abs(up) < HUNT_DASH_REACH_Y and not blinking:
                tap(DASH)
            elif its_dash and 60 < gap < 300 and back['shoot'] >= 1 and back['dash'] > 0.8:
                tap(SHOOT)
            elif back['trick'] >= 1 and self.clock % 12 == 0:
                tap(TRICK)
            return bots.Held(self.fingers.held())
        if self.name == 'reader':
            if mark == 'now':
                tap(DASH)
            elif back['trick'] >= 1 and self.clock % 12 == 0:
                tap(TRICK)
            return bots.Held(self.fingers.held())
        if self.name == 'bait':
            if 20 < gap < 260 and abs(up) < 50 and not blinking:
                tap(SHOOT if its_dash else DASH) if its_dash or gap < 140 else None
            return bots.Held(self.fingers.held())
        if self.name == 'stealth':
            if e.current_ability == 'stealth':
                if 20 < gap < 140 and abs(up) < 50:
                    tap(DASH)
            elif back['trick'] >= 1 and self.clock % 12 == 0:
                if hunt.next_trick(e) != 'stealth' and getattr(e, 'last_trick', None) != 'stealth':
                    return bots.Held({BACK, TRICK})
                tap(TRICK)
            return bots.Held(self.fingers.held())
        if up > 60 and 0 < gap < 160 and e.vy > -1 and standing:
            tap(JUMP, 6)                                # it is up on a ledge: after it
        if e.on_ground and any(0 < f.x - e.world_x < 110 and f.vx < 0 and abs(f.y - e.y + 22) < 40 for f in p.fireballs):
            tap(JUMP, 6)                                # its shot, jumped
        gate = next((g for g in world.lasers if g.can_open and g.in_zone(e.world_x + e.width / 2)), None)
        also = {BACK} if gate is not None else set()    # a laser gate: held back on its strip, it powers down
        blind = hunt.unseen(e, p)
        raging = e.rage_active and 20 < gap < 130 and abs(up) < 50 and not blinking     # nothing stops you in one
        if mark == 'now' or raging:                     # the marks round it: a DASH lands clean
            tap(DASH)
        busy = e.pounce_tell or e.pouncing or blinking or e.telegraph
        safe = not armed or gap > hunt.HUNT_COUNTER_PX + 20      # out of its blaster's way
        cool = hunt.shot_wise(p)                # said as it arrived, or as it learnt it: no shot draws its dash
        if aimed and e.on_ground and e.pounce_tell == 0 and not e.pouncing:
            tap(JUMP, 6)                                # it takes aim: over its shot
        if its_dash and not blind and not busy and not cool and safe and back['dash'] > 0.85 and 60 < gap < 300 \
                and abs(up) < 45 and e.current_ability is None and self.clock % 10 == 0:
            tap(SHOOT)                                  # yours is back and its is lit: a shot makes it spend it
        elif cool and its_dash and not standing and safe and not blinking and not busy and 40 < gap < 260 and self.shoots:
            tap(SHOOT)                                  # it knows your shot, but not in the air: down it comes, its dash gone
        elif not its_dash and up > HUNT_DASH_CLIMB_PX and safe and not blinking and not busy and 40 < gap < 300 and self.shoots:
            tap(SHOOT)                                  # it cannot dash, and is too high for yours: shot down, it is in reach
        elif not its_dash and p.can_dash and 25 < bar < 110 and 90 < gap < 420 and safe and not blind and not blinking and not busy \
                and back['dash'] < 1 and e.current_ability is None and self.shoots:
            tap(SHOOT)                                  # its dash is coming back before yours is: a shot holds it down
        spent = not its_dash and bar > 150              # its dash bar is low enough to be under it before it is back
        order = (('rage', 'stealth', 'phase_shift') if gap > 420 else ('stealth', 'rage', 'phase_shift') if (its_dash or armed) and not getattr(p, 'wary', False)
                 else ('rage', 'phase_shift', 'stealth') if its_dash else ('phase_shift', 'rage', 'stealth'))
        trick = next(k for k in order if k != getattr(e, 'last_trick', None))
        if back['trick'] >= 1 and not busy and self.clock % 12 == 0 and (safe or trick == 'stealth'):
            if hunt.next_trick(e) != trick:
                return bots.Held({BACK, TRICK})         # on to the one for the moment
            if trick != 'stealth' or back['dash'] > 0.7:
                tap(TRICK)
        return bots.Held(self.fingers.held(also))
