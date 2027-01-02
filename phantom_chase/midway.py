"""The middle level: a second street half way up, in stretches, with walls and spikes of its own.

Decks, haulers and rails stood here before it and were taken out: nothing happened on them, so there was no reason to be up
there.  Here a hazard is always on one floor and never on both at once, and the floor it is on keeps changing, so the better
way is a thing to be read and chosen (Aman, 2 January 2027).

This is where everything in a stretch goes; the generator builds it (InfiniteWorldGenerator._lay_middle).  Every distance is in
jumps at the speed it will be run at, so a stretch is the same to play early in a run and deep in one.
"""
from phantom_chase.tuning import (MID_DROP_REACH, MID_GAP, MID_SIGHT, MID_STEP_W)

WIDE = {'barrier': 50, 'hazard': 35}        # Obstacle.TYPES' widths (tests/test_midway.py)


class Stretch:
    """Where a stretch's pieces go: *steps* and *decks* as (x, width), *groups* of hazards as ((left, right, 'deck' or
    'street'), type, [centres])."""

    def __init__(self, x, reach, pieces, rng, pick, twins=0.0):
        self.left, self.steps, self.decks, self.groups = x, [], [], []
        self._reach, self._rng, self._pick, self._twins = reach, rng, pick, twins
        at, left = self._step(x), None
        for i in range(pieces):
            left = at + 30 if left is None else left
            if i:
                # Over the gap and down again, at the longest, and then time to see it
                right = self._hazard(left + reach + MID_SIGHT, 'deck')
                at = self._step(right + 30)             # the way up, for whoever stayed on the street
            right = self._hazard(at + int(reach * 0.75), 'street')
            end = right + reach // 2
            self.decks.append((left, end - left))
            self.end, left = end, end + int(rng.randint(*MID_GAP) * reach / 236)
        self.right = self.end + int(reach * MID_DROP_REACH) + MID_SIGHT     # a leap off its end is down by here

    def _step(self, x):
        self.steps.append((x, MID_STEP_W))
        return x + MID_STEP_W

    def _hazard(self, left, floor):
        """A wall or a bed of spikes, or two of them side by side, from *left*; where it ends."""
        kind = self._pick()
        n = 1 + (self._rng.random() < self._twins)
        wide = WIDE[kind]
        self.groups.append(((left, left + n * wide, floor), kind, [left + wide // 2 + k * wide for k in range(n)]))
        return left + n * wide
