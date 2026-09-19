"""What the Hunter read: a run's jumps, dashes and shots, put into words.

The learned chaser's only knowledge of the player's past is how long ago they
last jumped, dashed and shot (phantom_chase/hunter.py).  This keeps the same
events for the whole run, with the gap to the Phantom when each happened and
when its catches landed, and turns the clearest patterns into a few lines for
the result card.  Every line is a count or a median from the run just played;
none claims more about the network than that it watches these three things.
"""

from itertools import pairwise

CLOSE_PX = 250            # "when it closes in": the Phantom within this many px
AFTER_JUMP_S = 0.6        # a catch this soon after a jump came "just after a jump"
DOUBLE_JUMP_S = 0.45      # a second jump this soon after the first is a double jump
PX_PER_M = 50


def _median(values):
    # Not statistics.median: pygbag mistakes `statistics` for a PyPI package and
    # stalls the browser build installing it.
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


class PlayReading:
    def __init__(self):
        self.reset()

    def reset(self):
        self.seconds = 0.0
        self.jumps = []           # time of each jump
        self.dashes = []          # gap to the Phantom at each dash, px
        self.shots = []           # gap at each shot, px
        self.catches = []         # seconds since the last jump at each catch, or None
        self.has_dash = False
        self.frames = 0
        self.frames_after_jump = 0   # how much of the run is "just after a jump" anyway

    def frame(self, t, events, gap_px, caught, has_dash=False):
        """One simulation step: *events* is (jumped, dashed, shot)."""
        jumped, dashed, shot = events
        self.seconds = t
        self.has_dash = self.has_dash or has_dash
        if jumped:
            self.jumps.append(t)
        self.frames += 1
        if self.jumps and t - self.jumps[-1] <= AFTER_JUMP_S:
            self.frames_after_jump += 1
        if dashed:
            self.dashes.append(gap_px)
        if shot:
            self.shots.append(gap_px)
        if caught:
            self.catches.append(t - self.jumps[-1] if self.jumps else None)

    # ---- the card -----------------------------------------------------------

    def lines(self, limit=3):
        """The clearest patterns first, at most *limit* of them."""
        found = [line for line in (self._catch_line(), self._jump_line(),
                                   self._dash_line(), self._shot_line()) if line]
        return found[:limit]

    def _catch_line(self):
        # Only when catches land after jumps clearly more often than chance: for
        # someone who jumps twice a second, every catch is "just after a jump".
        n = len(self.catches)
        after = sum(1 for s in self.catches if s is not None and s <= AFTER_JUMP_S)
        chance = self.frames_after_jump / self.frames if self.frames else 1.0
        if n >= 2 and after * 2 >= n and after / n >= chance + 0.25:
            return f"It caught you {after} of {n} times just after a jump."
        return None

    def _jump_line(self):
        # A double jump is one decision, not two: its second jump joins the first.
        takeoffs = [t for i, t in enumerate(self.jumps) if i == 0 or t - self.jumps[i - 1] > DOUBLE_JUMP_S]
        if len(takeoffs) >= 4:
            gaps = [b - a for a, b in pairwise(takeoffs)]
            return f"You jump about every {_median(gaps):.1f} s."
        if self.seconds >= 15 and len(self.jumps) <= 2:
            return f"You hardly jump: {len(self.jumps)} in {self.seconds:.0f} s."
        return None

    def _dash_line(self):
        n = len(self.dashes)
        if n >= 2:
            close = sum(1 for gap in self.dashes if gap < CLOSE_PX)
            if close * 10 >= n * 6:
                return f"You dash when it closes in: {close} of {n} dashes."
            if close * 10 <= n * 3:
                return f"You dash early, before it gets close: {n - close} of {n}."
            return f"You dash at any range: {n} dashes."
        if self.has_dash and n == 0 and self.seconds >= 15:
            return "You never dashed away from it."
        return None

    def _shot_line(self):
        if len(self.shots) >= 2:
            metres = _median(self.shots) / PX_PER_M
            return f"You shoot when it is about {metres:.0f} m behind you."
        return None
