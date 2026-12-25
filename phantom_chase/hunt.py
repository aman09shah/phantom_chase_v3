"""The HUNT: you are the Phantom, on your own, against bot runners (PLAY > HUNT).

Aman's list, 15 November: "play as the Phantom as a solo mode in PLAY".  Their choices, 23
November: one to three bot runners, chosen on the PLAY screen, and one timed round.  It is a
versus round (phantom_chase/versus.py) with two changes, both here:

  - a runner out of the round (caught, off the left edge, or out of pips) is back HUNT_RESPAWN_S
    later at the front of the pack, so there is always someone to hunt, and the round ends on the
    clock alone;
  - every catch scores HUNT_CATCH_POINTS, and up to HUNT_FAST_BONUS more the sooner after the
    runner came into the round it was caught; the total takes the share of the runners' level
    (DIFFICULTY's 'score', the share the PLAY screen's level buttons show).

Every number is in tuning.py.  The shell that plays it is HuntGame (phantom_chase/versus_game.py).
"""

from phantom_chase.tuning import (DIFFICULTY, HUNT_CATCH_POINTS, HUNT_FAST_BONUS, HUNT_FAST_S, HUNT_RESPAWN_S,
                                  HUNT_ROUND_S, VERSUS_SPAWN_GAP)
from phantom_chase.versus import FPS, VersusRules

TIME = 'time'                       # how a hunt is over: its clock ran out (it is never over any other way)


class HuntRules(VersusRules):
    """A versus round on your own as the Phantom: runners come back, and the clock ends it."""

    def __init__(self, round_s=HUNT_ROUND_S):
        super().__init__(round_s, teammates=True)      # bot runners never snare each other
        self.catches = []           # (seat, frames that runner had been in the round), in order
        self.back_at = {}           # seat -> the rules' frame it comes back at
        self.since = {}             # seat -> the rules' frame it came (back) into the round

    def before(self, sim):
        super().before(sim)
        for i, at in sorted(self.back_at.items()):
            if self.frames >= at:
                del self.back_at[i]
                self._bring_back(sim, i)
        if not sim.runners:
            # SimCore steps nothing, and so calls after() for nothing, with no one in the round:
            # the clock still runs, or a moment with every runner out would last for ever
            self.frames += 1
            self._clock()

    def after(self, sim, events):
        super().after(sim, events)
        respawn = max(1, round(HUNT_RESPAWN_S * FPS))
        for event in self.events:
            if event[0] == 'out':
                i = event[1]
                self.catches.append((i, self.frames - self.since.get(i, 0)))
                self.back_at[i] = self.frames + respawn - 1     # before() of the respawn'th step after this one
        self._clock()

    def _clock(self):
        self.over = TIME if self.frames >= self.round_frames else None

    def _bring_back(self, sim, i):
        """Runner *i* back in the round, fresh, a spawn gap ahead of the runner furthest on (or
        where the camera holds the lead, with no one in), and on the street, not over a pit."""
        live = [seat.player.world_x for seat in sim.runners]
        x = max(live) + VERSUS_SPAWN_GAP if live else sim.camera.x + self.lead_at
        was = sim.seat
        sim.seat = sim.seats[i]
        sim._reset_seat()
        sim._build_runner(x)
        if sim._ground_under(x, sim.player.y) is None:
            sim.respawn_past_gap()
        sim.seat = was
        self.since[i] = self.frames
        self.events.append(('back', i))
        sim.particles.emit(sim.seats[i].player.world_x, sim.seats[i].player.y - 30, 20, (0, 255, 255),
                           speed=(2, 7), life=(12, 28), size=(2, 5))


def catch_points(lasted_frames):
    """What one catch scores: HUNT_CATCH_POINTS, and the quick catch's bonus, all of it at once and
    none once the runner had lasted HUNT_FAST_S."""
    quick = max(0.0, 1.0 - lasted_frames / FPS / HUNT_FAST_S)
    return HUNT_CATCH_POINTS + round(HUNT_FAST_BONUS * quick)


def score(catches, level):
    """The hunt's score: its catches' points at the runners' level's share."""
    return round(sum(catch_points(frames) for _, frames in catches) * DIFFICULTY[level]['score'])


def _key(runners, level):
    return f"{runners}:{level}"


def best(stats, runners, level):
    """The best hunt with this many runners at this level, or None: never hunted."""
    return (stats.get('hunt_best') or {}).get(_key(runners, level))


def record_best(stats, runners, level, points):
    """Keep *points* if it is the best with this many runners at this level; True if it is a new
    best (a first hunt's best only when it scored)."""
    bests = stats.setdefault('hunt_best', {})
    before = bests.get(_key(runners, level))
    if before is None or points > before:
        bests[_key(runners, level)] = points
        return points > (before or 0)
    return False
