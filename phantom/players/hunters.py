"""Players of the HUNT, for measuring it (tools/hunt_curve.py) and for its tests: each reads the
run as a person reads the screen, a few frames late, and holds the hunt's keys.

    idle      nothing at all                 mash     every button, at random
    pouncer   a pounce whenever it is ready  aimed    ...only at a runner it has marked
    shooter   shots, and a pounce at who they knock down          diver    dives alone
    vanisher  vanishes, and a pounce at who comes
    beginner  one move at a time, slowly, the wrong one a third of the time
    hunter    the move each runner is weak to, changing how it catches while a chain is on
"""

import random
from collections import deque

import pygame

from phantom_chase import prowl
from phantom_chase.prey import ALERT, FLYER, GUNNER, SHIELD
from phantom_chase.tuning import HUNT_ERUPT_HALF

JUMP, BACK, DASH, SHOT, VANISH, SUPER, DIVE = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f,
                                               pygame.K_b, pygame.K_q, prowl.DIVE_KEY)
NAMES = ('idle', 'mash', 'pouncer', 'aimed', 'shooter', 'diver', 'vanisher', 'beginner', 'hunter')
LATE = {'beginner': 22, 'hunter': 11}


class Hunter:
    """One of NAMES: called each step with the sim, it answers with the keys it holds."""

    def __init__(self, name, seed=0, late=None):
        self.name, self.rng = name, random.Random(f"hunter:{name}:{seed}")
        self.seen = deque(maxlen=(late if late is not None else LATE.get(name, 12)) + 1)
        self.hold, self.quiet, self.diving = {}, 0, 0

    def tap(self, key, frames=3):
        self.hold[key] = frames

    def _look(self, sim):
        e, rules = sim.enemy, sim.rules
        return [(i, rules.prey[i].kind, rules.prey[i].mood, rules.prey[i].shield, rules.prey[i].aiming,
                 bool(rules.prey[i].answer(s.player)), s.player.world_x - e.world_x, s.player.y - e.y, rules.prey[i].aloft)
                for i, s in enumerate(sim.seats) if i in rules.prey and not s.out]

    def __call__(self, sim):
        e, w = sim.enemy, sim.enemy.prowl
        self.seen.append(self._look(sim))
        held = {k for k, n in self.hold.items() if n > 0}
        self.hold = {k: n - 1 for k, n in self.hold.items() if n > 0}
        self.quiet = max(0, self.quiet - 1)
        if self.name == 'idle':
            return set()
        if self.name == 'mash':
            for key in (JUMP, DASH, SHOT, VANISH, SUPER, DIVE, BACK):
                if key not in self.hold and self.rng.random() < 0.07:
                    self.tap(key, self.rng.randint(2, 10))
            return held
        if self.name == 'pouncer':
            if w.ready(e, prowl.POUNCE) and DASH not in self.hold:
                self.tap(DASH)
            return held
        return held | (getattr(self, '_' + self.name)(sim, e, w, self.seen[0]) or set())

    # ---- single moves --------------------------------------------------------------------
    def _aimed(self, sim, e, w, seen):
        if w.lock is not None and w.ready(e, prowl.POUNCE) and not self.quiet:
            self.tap(DASH)
            self.quiet = 14

    def _shooter(self, sim, e, w, seen):
        if any(0 < x < 600 for *_, x, _, _ in seen) and w.ready(e, prowl.SHOT):
            self.tap(SHOT)
        if any(r[2] == 'down' and abs(r[6]) < 330 for r in seen):
            self._aimed(sim, e, w, seen)

    def _diver(self, sim, e, w, seen):
        return self._dive(sim, e, w, [r for r in seen if r[1] != FLYER])

    def _vanisher(self, sim, e, w, seen):
        if w.ready(e, prowl.VANISH) and any(0 < x < 900 for *_, x, _, _ in seen):
            self.tap(VANISH)
        if w.hidden:
            self._aimed(sim, e, w, seen)

    # ---- a dive, begun at someone and let go of under them ---------------------------------
    def _dive(self, sim, e, w, wanted):
        if e.phase_shift_active:
            half = HUNT_ERUPT_HALF[sim.rules.level]
            close = [x for *_, x, _, _ in self._look(sim) if abs(x + 10) < half * 0.8]
            return set() if close and w.under_for < 70 else {DIVE}
        if w.ready(e, prowl.DIVE) and any(120 < r[6] < 620 for r in wanted) and not self.quiet:
            self.quiet = 6
            return {DIVE}
        return None

    # ---- people --------------------------------------------------------------------------
    def _beginner(self, sim, e, w, seen):
        if e.phase_shift_active:
            return self._dive(sim, e, w, seen)
        if self.quiet or not seen:
            return None
        self.quiet = self.rng.randint(25, 60)
        if w.lock is not None and self.rng.random() < 0.65:
            self.tap(DASH)
        else:
            self.tap(self.rng.choice((DASH, SHOT, JUMP, VANISH, SUPER, DIVE)), 20)
        return None

    def _hunter(self, sim, e, w, seen):
        rules = sim.rules
        if e.phase_shift_active:
            return self._dive(sim, e, w, seen)
        if e.stunned or self.quiet:
            return None
        if w.ready(e, prowl.NIGHTMARE) and len(seen) >= 2:
            self.tap(SUPER)
            return None
        if w.nightmare:
            return None
        if any(aim and 0 < aim < 14 and abs(x) < 520 and abs(y) < 60 for _, _, _, _, aim, _, x, y, _ in seen) and e.on_ground:
            self.tap(JUMP)
            self.quiet = 6
            return None
        near = sorted((r for r in seen if r[6] > -60), key=lambda r: r[6])
        lock = next((r for r in seen if w.lock is not None and rules.prey_of(sim, w.lock) is rules.prey.get(r[0])), None)
        last = rules.last_way if rules.chain_left else None
        if lock is not None and w.ready(e, prowl.POUNCE):
            i, kind, mood, shield, aim, dodge, x, y, aloft = lock
            if not shield and not dodge and not (last == 'pounce' and w.ready(e, prowl.DIVE) and kind != FLYER
                                                 and rules.chain_left > 120 and 120 < x):
                self.tap(DASH)
                self.quiet = 12
                return None
        if not near:
            behind = [r for r in seen if r[6] > -280 and r[2] == 'down']
            return {BACK} if behind and w.ready(e, prowl.POUNCE) else None
        i, kind, mood, shield, aim, dodge, x, y, aloft = near[0]
        if aloft and x < 420:
            if w.ready(e, prowl.SHOT):
                self.tap(SHOT)
                self.quiet = 14
            elif x < 330 and e.on_ground:
                self.tap(JUMP)
                self.quiet = 8
            return None
        if (shield or dodge or kind == GUNNER or last == 'pounce') and not aloft and 120 < x < 620 and w.ready(e, prowl.DIVE):
            self.quiet = 4
            return {DIVE}
        if (shield or dodge or kind == SHIELD) and x < 620 and w.ready(e, prowl.SHOT):
            self.tap(SHOT)
            self.quiet = 14
            return None
        if (x > 420 or mood == ALERT) and w.ready(e, prowl.VANISH):
            self.tap(VANISH)
            self.quiet = 18
        return None
