"""The HUNT: you are the Phantom, on your own, against bot runners (PLAY > HUNT).

Aman's list, 15 November: "play as the Phantom as a solo mode in PLAY".  Their choices, 23
November: one to three bot runners, chosen on the PLAY screen, and one timed round.  Rebuilt in
December (CHECKLIST #42), because playing it was a runner's round seen from behind.  Now:

  - the camera is the Phantom's: it is held near the left with the street ahead of it, and a runner
    who gets off the screen has got away;
  - its moves are its own (phantom_chase/prowl.py), one button each, and a catch brings them all back;
  - only a catch scores: HUNT_CATCH_POINTS, and up to HUNT_FAST_BONUS more the sooner after the
    runner came in it was made; the total takes the share of the runners' level (DIFFICULTY's
    'score', the share the PLAY screen's level buttons show);
  - another runner is in the street a moment after one is out of it, so there is always someone to
    hunt, and the round ends on the clock alone.

Every number is in tuning.py.  The shell that plays it is HuntGame (phantom_chase/hunt_game.py).
"""

import math

from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (BASE_SCROLL_SPEED, DIFFICULTY, FULL_SPEED_MULT, HUNT_AHEAD_PX, HUNT_AWAY_AHEAD_PX,
                                  HUNT_AWAY_PX, HUNT_CATCH_POINTS, HUNT_FAST_BONUS, HUNT_FAST_S, HUNT_PHANTOM_AT,
                                  HUNT_RESPAWN_S, HUNT_ROUND_S, HUNT_SHOT_REACH, HUNT_SHOT_SLOW_S, HUNT_SPREAD_PX,
                                  SPEED_RAMP_MAX, SPEED_RAMP_SCALE)
from phantom_chase.versus import CAUGHT, DOWN, FPS, VersusRules

TIME = 'time'                       # how a hunt is over: its clock ran out (it is never over any other way)
AWAY = 'away'                       # how a runner went out, besides caught or out of pips: off the screen


def full_speed(difficulty):
    """A runner's full speed at *difficulty*, px a frame: what the Phantom's paces are shares of."""
    return BASE_SCROLL_SPEED * FULL_SPEED_MULT * (
        1.0 + SPEED_RAMP_MAX * (1.0 - math.exp(-max(0.0, difficulty) / SPEED_RAMP_SCALE)))


class HuntRules(VersusRules):
    """A round on your own as the Phantom: runners come back, and the clock ends it."""

    SOUNDS = {'pounce': 'dash', 'rage': 'phantom_tell', 'bump': 'land', 'fell': 'damage', 'spiked': 'damage'}
    prowls = True                   # SimCore gives the Phantom its hunting moves (prowl.Prowl)

    def __init__(self, round_s=HUNT_ROUND_S):
        super().__init__(round_s, teammates=True)      # bot runners never snare each other
        self.catches = []           # (seat, frames that runner had been in the round), in order
        self.away = 0               # how many got away
        self.back_at = {}           # seat -> the rules' frame another is in at
        self.since = {}             # seat -> the rules' frame it came (back) into the round

    def look(self, sim):
        return sim.enemy.world_x, HUNT_PHANTOM_AT

    def open(self, sim):
        """The round as it opens: on a chase, the runners on the street ahead and not on top of you."""
        for i, seat in enumerate(sim.seats):
            if seat.role == seat.RUNNER:
                self._bring_in(sim, i, HUNT_AHEAD_PX)
                p = seat.player
                p.y = float(sim._ground_under(p.world_x, p.y) or p.y)
        self.events = []

    # ---- each step -----------------------------------------------------------------------
    def before(self, sim):
        super().before(sim)
        if not self.since:
            self.open(sim)
        for i, at in sorted(self.back_at.items()):
            # nobody in: the next comes at once, for a street with no one to hunt stands still (SimCore)
            if self.frames >= at or not sim.runners:
                del self.back_at[i]
                self._bring_in(sim, i, HUNT_AHEAD_PX if sim.seats[i].out == CAUGHT else HUNT_AWAY_AHEAD_PX)
        e = sim.enemy
        e.prowl.full = full_speed(sim.difficulty)
        if e.rage_active:
            self._break_walls(sim, e)

    def after(self, sim, events):
        self.frames += 1
        cam, e = sim.camera, sim.enemy
        cam.x = max(0.0, cam.x)
        e.world_x = max(e.world_x, cam.x + e.width)
        for what in e.prowl.events:
            if what in self.SOUNDS:
                sim.sound.play(self.SOUNDS[what])
        self._shots_land(sim, e)
        for seat in sim.runners:
            p = seat.player
            x = p.world_x - cam.x
            how = (CAUGHT if events[seat]['caught'] else
                   DOWN if p.health <= 0 else
                   AWAY if x > WIDTH + HUNT_AWAY_PX or x < -HUNT_AWAY_PX else None)
            if how is not None:
                self._out(sim, seat, how)
        self.over = TIME if self.frames >= self.round_frames else None

    def _out(self, sim, seat, how):
        i, p, e = sim.seats.index(seat), seat.player, sim.enemy
        self._put_out(sim, seat, how)
        self.back_at[i] = self.frames + max(1, round(HUNT_RESPAWN_S * FPS)) - 1     # before() of that step
        if how != CAUGHT:
            self.away += 1
            return
        self.catches.append((i, self.frames - self.since.get(i, 0)))
        # Caught, a runner is out: there is no blast to throw it back, as one they live through does,
        # and it has every move again for the next
        e.stunned, e.knockback, e.attack_cooldown = 0, 0.0, 0
        e.prowl.refresh()
        sim.sound.play('death')
        sim.particles.emit(p.world_x, p.y - p.height // 2, 34, (255, 60, 110), speed=(3, 10), life=(15, 35),
                           size=(2, 7))

    def _shots_land(self, sim, e):
        """Its shot slows whoever it reaches: a gift of ground, not a pip."""
        for fb in e.fireballs:
            for seat in sim.runners:
                p = seat.player
                if (fb.active and p.invincible == 0 and p.dash_timer <= 0
                        and math.hypot(fb.x - p.world_x, fb.y - (p.y - p.height / 2)) < HUNT_SHOT_REACH):
                    fb.active = False
                    seat.snared = round(HUNT_SHOT_SLOW_S * FPS)
                    self.events.append(('slow', sim.seats.index(seat)))
                    sim.sound.play('enemy_hit')
                    sim.particles.emit(fb.x, fb.y, 16, (255, 200, 60), speed=(2, 7), life=(10, 24), size=(2, 5))

    def _break_walls(self, sim, e):
        """In its rage it goes through a street wall it would have run into this step."""
        left = e.world_x - e.width / 2 + min(0.0, 3 * e.vx)
        right = e.world_x + e.width / 2 + max(0.0, 3 * e.vx)
        for wall in sim.world.obstacles:
            if wall.active and wall.otype == 'barrier' and not wall.breakable:
                r = wall.get_rect()
                if r.left < right and r.right > left and r.top < e.y - 1 and r.bottom > e.y - e.height:
                    sim._smash_wall(wall)

    def _bring_in(self, sim, i, ahead):
        """Runner *i* in the round, fresh, *ahead* of the Phantom (further on than one already about
        there), and on the street, not over a pit."""
        x = sim.enemy.world_x + ahead
        for at in sorted(seat.player.world_x for k, seat in enumerate(sim.seats)
                         if k != i and seat in sim.runners and k in self.since):
            if abs(at - x) < HUNT_SPREAD_PX:
                x = at + HUNT_SPREAD_PX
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
