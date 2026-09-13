"""What a difficulty controller may observe about a run (roadmap 5.1).

The skill signal was chosen from data, not intuition.  Three-minute runs of 40
scripted players, three sessions each, scored every candidate by ICC(1): the
share of its variance that lies between players rather than between one
player's own sessions.

    coins per minute        0.61
    hits taken per minute   0.47
    distance per minute     0.38
    survival time           0.26

Coins are the most repeatable and the wrong signal: they measure how a player
routes through a level, not how hard the game is pressing them.  Hits per
minute is the most repeatable signal that *is* about difficulty, and unlike
survival it is available continuously during a run rather than once at the
end -- which is what a controller needs.  The Phase 04 telemetry could not have
answered this: its 60 s cap censored 72% of sessions, and survival correlated
0.009 between a player's own sessions.
"""

from bisect import bisect_right

from phantom.players.telemetry import body_state, detect_events

FPS = 60
FRAMES_PER_MINUTE = 60 * FPS

FEATURES = ("hits_per_min", "jumps_per_min", "dashes_per_min", "shots_per_min",
            "coins_per_min", "distance_per_min", "mean_gap", "health_frac")


class RunTracker:
    """Per-frame bookkeeping for one run.

    Call :meth:`observe` once after each simulation step (or at the start of
    the next one, as a controller inside ``SimCore.step`` does).  Every call
    after the first accounts for exactly one frame, comparing the world to what
    the previous call saw.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.frames = 0
        self.hits = 0
        self.hit_frames = []
        self.jumps = self.dashes = self.shots = 0
        self.gap_total = 0.0
        self.coins = 0
        self.distance = 0.0
        self.health_frac = 1.0
        self._health = None
        self._body = None

    def observe(self, sim):
        player = sim.player
        body = body_state(player)
        if self._health is not None:
            self.frames += 1
            if player.health < self._health:           # heals raise it; only drops count
                self.hits += 1
                self.hit_frames.append(self.frames)
            jumped, dashed, shot = detect_events(self._body, body)
            self.jumps += jumped
            self.dashes += dashed
            self.shots += shot
            self.gap_total += abs(player.world_x - sim.enemy.world_x)
        self._health = player.health
        self._body = body
        self.coins = player.coins
        self.distance = player.distance
        self.health_frac = player.health / player.max_health

    @property
    def minutes(self):
        return self.frames / FRAMES_PER_MINUTE

    def hits_per_minute(self, window_seconds=None):
        """Hit rate over the whole run, or over its last ``window_seconds``."""
        span = self.frames if window_seconds is None else min(self.frames, int(window_seconds * FPS))
        if span <= 0:
            return 0.0
        recent = len(self.hit_frames) - bisect_right(self.hit_frames, self.frames - span)
        return recent / (span / FRAMES_PER_MINUTE)

    def features(self):
        """The run so far, as rates, in :data:`FEATURES` order."""
        minutes = max(self.minutes, 1e-9)
        return {
            "hits_per_min": self.hits / minutes,
            "jumps_per_min": self.jumps / minutes,
            "dashes_per_min": self.dashes / minutes,
            "shots_per_min": self.shots / minutes,
            "coins_per_min": self.coins / minutes,
            "distance_per_min": self.distance / minutes,
            "mean_gap": self.gap_total / max(1, self.frames),
            "health_frac": self.health_frac,
        }
