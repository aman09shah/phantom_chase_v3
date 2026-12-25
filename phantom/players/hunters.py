"""Players of the HUNT, for measuring it (tools/hunt_curve.py) and for its tests: each reads the
run as a person reads the screen, a few frames late, and holds the hunt's keys.

    idle      nothing at all                 mash     every button, at random
    pouncer   a pounce whenever it is ready  aimed    ...only at a runner it has marked
    shooter   shots, and a pounce at who they knock down          diver    dives alone
    vanisher  vanishes, and a pounce at who comes
    cycler    whichever move is back, never looking at the street
    beginner  one move at a time, slowly, the wrong one a third of the time
    backward  the hunter, taking every "!" for its opposite
    hunter    the right move for each runner, and not the last one used
"""

import random
from collections import deque, namedtuple

import pygame

from phantom_chase import prowl
from phantom_chase.prey import FLYER, GUNNER, MARK, RUNNER, SHIELD
from phantom_chase.tuning import HUNT_ERUPT_HALF

JUMP, BACK, DASH, SHOT, VANISH, SUPER, DIVE = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f,
                                               pygame.K_b, pygame.K_q, prowl.DIVE_KEY)
NAMES = ('idle', 'mash', 'pouncer', 'aimed', 'shooter', 'diver', 'vanisher', 'cycler', 'beginner', 'backward', 'hunter')
LATE = {'beginner': 22, 'hunter': 11, 'backward': 11}


# One runner as the screen shows it: x and y from the Phantom, *ready* its "!", *now* its ring
Seen = namedtuple('Seen', 'i kind mood shield aiming ready x y aloft now down')


class Hunter:
    """One of NAMES: called each step with the sim, it answers with the keys it holds."""

    def __init__(self, name, seed=0, late=None):
        self.name, self.rng = name, random.Random(f"hunter:{name}:{seed}")
        self.seen = deque(maxlen=(late if late is not None else LATE.get(name, 12)) + 1)
        self.hold, self.quiet, self.held_down = {}, 0, 0

    def tap(self, key, frames=3):
        self.hold[key] = frames

    def _look(self, sim):
        e, rules = sim.enemy, sim.rules
        return [Seen(i, prey.kind, prey.mood, prey.shield, prey.aiming, bool(prey.answer(p)), p.world_x - e.world_x,
                     p.y - e.y, prey.aloft, prey.open > 12, prey.tagged > 0)
                for i, seat in enumerate(sim.seats) if i in rules.prey and not seat.out
                for prey, p in ((rules.prey[i], seat.player),)]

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
        if any(0 < r.x < 600 for r in seen) and w.ready(e, prowl.SHOT):
            self.tap(SHOT)
        if any(r.mood == 'down' and abs(r.x) < 330 for r in seen):
            self._aimed(sim, e, w, seen)

    def _diver(self, sim, e, w, seen):
        return self._dive(sim, e, w, [r for r in seen if r.kind != FLYER])

    def _vanisher(self, sim, e, w, seen):
        if w.ready(e, prowl.VANISH) and any(0 < r.x < 900 for r in seen):
            self.tap(VANISH)
        if w.hidden:
            self._aimed(sim, e, w, seen)

    # ---- a dive, begun at someone and let go of under them ---------------------------------
    def _dive(self, sim, e, w, wanted):
        if e.phase_shift_active:
            half = HUNT_ERUPT_HALF[sim.rules.level]
            prey = sim.rules.prey
            on = [(s.player.world_x + s.player.vx * 10 - e.world_x, bool(prey[i].under)) for i, s in sim.rules._running(sim) if not prey[i].aloft]
            close = [x for x, _ in on if abs(x) < half * 0.8]                   # the box turned white
            deep = [x for x, _ in on if abs(x) < half * 0.65]
            if self.name == 'hunter' and close and len(deep) < 2 and not any(ready for x, ready in on if x in close):
                return {DIVE}                                                   # ...over one it is wasted on: under and past
            on = [x for x, _ in on]
            more = self.name == 'hunter' and len(close) == 1 and any(half * 0.8 < x < half * 2.2 for x in on) and close[0] > -half * 0.4
            return set() if close and w.under_for < 70 and not (more and w.under_for > 6) else {DIVE}
        if w.ready(e, prowl.DIVE) and any(120 < r.x < 620 for r in wanted) and not self.quiet:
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

    def _cycler(self, sim, e, w, seen):
        """Whichever tile is lit, never looking at the street."""
        if self.held_down:
            self.held_down -= 1
            return {DIVE}
        if self.quiet:
            return None
        for move, key in ((prowl.POUNCE, DASH), (prowl.SHOT, SHOT), (prowl.VANISH, VANISH), (prowl.DIVE, DIVE),
                          (prowl.NIGHTMARE, SUPER)):
            if w.ready(e, move):
                self.quiet = 7
                if move == prowl.DIVE:
                    self.held_down, self.quiet = 30, 4
                else:
                    self.tap(key)
                return None
        return None

    def _backward(self, sim, e, w, seen):
        return self._hunter(sim, e, w, [r if r.mood == 'down' else r._replace(shield=False, ready=not r.ready, now=False) for r in seen])

    def _hunter(self, sim, e, w, seen):
        """The best catch there is to be made; when the chain is running out, any."""
        rules = sim.rules
        if e.phase_shift_active:
            return self._dive(sim, e, w, seen)
        if e.stunned or self.quiet:
            return None
        if w.nightmare:
            if w.ready(e, prowl.POUNCE) and any(-60 < r.x < 300 for r in seen):
                self.tap(DASH)
                self.quiet = 10
            return None
        if w.ready(e, prowl.NIGHTMARE) and len(seen) >= 3 and not w.hidden:
            self.tap(SUPER)
            return None
        if any(0 < r.aiming < 14 and abs(r.x) < 520 and abs(r.y) < 60 for r in seen) and e.on_ground:
            self.tap(JUMP)
            self.quiet = 6
            return None
        lock = next((r for r in seen if w.lock is not None and rules.prey_of(sim, w.lock) is rules.prey.get(r.i)), None)
        stale = lambda way, r: rules.again(rules.prey[r.i], way)
        short = rules.chain_left < 100                  # the bar is nearly out: anyone will do
        if lock is not None and w.ready(e, prowl.POUNCE) and (
                w.hidden or w.ambush or lock.down or lock.now or not lock.ready and not lock.shield and (not stale(prowl.POUNCE, lock) or short)):
            self.tap(DASH)
            self.quiet = 12
            return None
        if w.hidden:
            return None
        near = sorted((r for r in seen if r.x > 0), key=lambda r: r.x)
        if not near:
            return {BACK} if any(r.x > -280 for r in seen) and w.ready(e, prowl.POUNCE) else None
        level = [r for r in near if r.x < 900 and abs(r.y) < 60]
        if rules.call == 'gun' and len(level) > 1 or rules.call == 'bomb' and near[0].x < 700:
            if w.ready(e, prowl.SHOT):
                self.tap(SHOT)
                self.quiet = 14
                return None
        r, x = near[0], near[0].x
        if any(n.now and n.x < 480 for n in near):                              # after one who has just spent it
            return None
        ground = [n for n in near if not n.aloft and 100 < n.x < 460]          # as far as it can get under the street
        pair = any(b.x - a.x < 110 and a.mood == b.mood != 'fear' for a, b in zip(ground, ground[1:]))
        dives = w.ready(e, prowl.DIVE) and ground
        shoots = w.ready(e, prowl.SHOT) and x < 560
        vanishes = w.ready(e, prowl.VANISH) and not r.shield and not r.aloft
        best = {RUNNER: dives and DIVE, GUNNER: vanishes and VANISH, SHIELD: shoots and SHOT, FLYER: shoots and SHOT,
                MARK: vanishes and VANISH}[r.kind]
        move = best if (r.ready or r.shield) and best else DIVE if dives and pair else None
        if move is None and (r.ready or r.shield):
            move = (DIVE if dives and ground[0] is r and not stale(prowl.DIVE, r) else
                    SHOT if shoots and (r.kind == RUNNER and x < 420 or not stale(prowl.SHOT, r)) and r.kind != MARK else
                    VANISH if vanishes and not stale('ambush', r) else None)
        if move == DIVE:
            self.quiet = 4
            return {DIVE}
        if move:
            self.tap(move)
            self.quiet = 18 if move == VANISH else 14
        elif r.aloft and x < 200 and e.on_ground and w.ready(e, prowl.POUNCE):  # up at it, and it climbs, and comes down
            self.tap(JUMP)
            self.quiet = 8
        return None
