"""Versus: the rules of a round with people on both sides (multiplayer design, 11 November).

Everything here is the world's, stepped inside SimCore (sim.rules), so a round plays out the same
on every machine in a room from the same seed and the same inputs.  The shell that draws it and
reads the pads is VersusGame (phantoms_assasin.py); the order of rounds, who is the Phantom in
each and the points are the Match below, which is the shell's too.

One screen for everyone.  The camera follows the runner furthest on, with the pack in front of
it; the left edge of the screen is the Phantom's.  A runner who drops off it is caught, and the
Phantom can never be left behind it.  The win rules wait on a play-test (Aman, 22 October): these
are a first guess and every number is a setting in tuning.py.
"""

from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (VERSUS_CALL_COOLDOWN_S, VERSUS_CALL_S, VERSUS_COOP_ROUNDS, VERSUS_EDGE_PX,
                                  VERSUS_LEAD_AT,
                                  VERSUS_PHANTOM_EDGE_PX, VERSUS_ROUND_S, VERSUS_SNARE_FRAMES,
                                  VERSUS_SNARE_PACE)

FPS = 60
COOP_ROUNDS = VERSUS_COOP_ROUNDS
CAUGHT, EDGE, DOWN = 'caught', 'edge', 'down'      # how a runner went out: the Phantom, the edge, pips


class VersusRules:
    """One round's rules.  SimCore calls before() at the start of each step and after() once the
    camera has moved; what happened is in .events for the shell, and .over once it is decided."""

    lead_at = VERSUS_LEAD_AT        # where on the screen the runner furthest on is held

    def __init__(self, round_s=VERSUS_ROUND_S, teammates=False):
        self.round_frames = int(round_s * FPS)
        self.teammates = teammates  # the room's setting: runners as teammates cannot snare each other
        self.frames = 0
        self.events = []            # this step's: ('snare', seat), ('out', seat, how), ('call', kind)
        self.over = None            # 'phantom' (every runner out) or 'runners' (the clock ran out)
        self.call_ready_at = 0      # the frame the Phantom may call in the Heli again
        self.call_ends_at = None

    # ---- each step -----------------------------------------------------------------------
    def before(self, sim):
        self.events = []
        for seat in sim.runners:
            p = seat.player
            if seat.snared > 0:
                seat.snared -= 1
            p.pace = VERSUS_SNARE_PACE if seat.snared > 0 else 1.0

    def after(self, sim, events):
        self.frames += 1
        cam = sim.camera
        cam.x = max(0.0, cam.x)                 # the street starts at 0: nothing to see before it
        runners = sim.runners
        self._runners_meet(sim, runners)
        for e in (sim.enemy, sim.rival):
            if e is not None:
                e.world_x = max(e.world_x, cam.x + VERSUS_PHANTOM_EDGE_PX)    # the edge is theirs
        self._call_in(sim)
        for seat in runners:
            p = seat.player
            how = (CAUGHT if events[seat]['caught'] else
                   DOWN if p.health <= 0 else
                   EDGE if p.world_x + p.width / 2 < cam.x + VERSUS_EDGE_PX else None)
            if how is not None:
                seat.out = how
                seat.out_at = self.frames
                self.events.append(('out', sim.seats.index(seat), how))
                sim.sound.play('death')
                sim.particles.emit(p.world_x, p.y - p.height // 2, 24, (255, 60, 110),
                                   speed=(2, 8), life=(15, 35), size=(2, 6))
        if not sim.runners:
            self.over = 'phantom'
        elif self.frames >= self.round_frames:
            self.over = 'runners'

    # ---- runners on one another ----------------------------------------------------------
    def _runners_meet(self, sim, runners):
        """A runner's shot, or a runner dashing through another, snares whoever it meets: slowed
        to VERSUS_SNARE_PACE for a while, a gift to the Phantom behind.  Racers bait each other
        into it (Aman's idea, 22 October)."""
        if self.teammates:
            return                  # on one side: no friendly fire
        for seat in runners:
            p = seat.player
            for other in runners:
                if other is seat:
                    continue
                q = other.player
                body = q.get_rect()
                for fb in p.fireballs:
                    if fb.active and body.collidepoint(fb.x, fb.y):
                        fb.active = False
                        self._snare(sim, other, fb.x, fb.y)
                if p.dash_timer > 0 and other.snared <= 0 and p.get_rect().colliderect(body):
                    self._snare(sim, other, q.world_x, q.y - q.height // 2)

    def _snare(self, sim, seat, x, y):
        seat.snared = VERSUS_SNARE_FRAMES
        self.events.append(('snare', sim.seats.index(seat)))
        sim.sound.play('enemy_hit')
        sim.particles.emit(x, y, 12, (255, 200, 60), speed=(2, 6), life=(10, 22), size=(2, 4))

    # ---- the Phantom's call ----------------------------------------------------------------
    def call_ready(self):
        return self.frames >= self.call_ready_at

    def _call_in(self, sim):
        """The Phantom's player calls in the Heli: it flies over for VERSUS_CALL_S, bombing the
        runner nearest the Phantom, and leaves.  In a room the threats come only when called."""
        heli = sim.heli_bomber
        called = any(e.pilot.call_in for e in sim.pilot_bodies())     # either Phantom's player, one Heli
        if called and self.call_ready():
            heli.appear_time = sim.game_time
            heli.drop_timer = sim.game_time - heli.drop_interval(sim.difficulty)   # its first bomb at once
            self.call_ready_at = self.frames + int(VERSUS_CALL_COOLDOWN_S * FPS)
            self.call_ends_at = self.frames + int(VERSUS_CALL_S * FPS)
            self.events.append(('call', 'heli'))
            sim.sound.play('phantom_tell')
        if self.call_ends_at is not None and self.frames >= self.call_ends_at:
            heli.active, heli.appear_time = False, float('inf')
            self.call_ends_at = None


# ---- the match: rounds, who is the Phantom, points ------------------------------------------

class Match:
    """Rounds until everyone has been the Phantom once.  With one Phantom, player k is it in round
    k.  In 2v2 (*phantoms* 2, four players) the teams are P1 and P2 against P3 and P4, the
    Phantoms first, and they swap for the second round.  A catch is a point for the
    Phantom; lasting the round is a point for each runner who did; a
    draw on points goes to whoever caught fastest.  A first guess, for the play-test to settle."""

    def __init__(self, players, phantoms=1, fixed_phantom=False):
        assert phantoms == 1 or (phantoms == 2 and players == 4), '2v2 is four players'
        self.players = players          # how many are playing, 2-4 (5 with the room's bot Phantom)
        self.phantoms = phantoms
        # The room's setting PHANTOM: BOT -- the last player is a bot that is the Phantom in every
        # round, and everyone else runs in every round, together against it
        self.fixed_phantom = fixed_phantom
        self.round = 0
        self.points = [0] * players
        self.catch_frames = [[] for _ in range(players)]    # how long each catch took, per Phantom

    def phantom_seats(self):
        """Who is the Phantom this round: (k,), or a team of two in 2v2."""
        if self.fixed_phantom:
            return (self.players - 1,)
        if self.phantoms == 2:
            return self.teams()[self.round % 2]
        return (self.round % self.players,)

    def phantom(self):
        """The (first) Phantom this round."""
        return self.phantom_seats()[0]

    def teams(self):
        return ((0, 1), (2, 3)) if self.phantoms == 2 else tuple((i,) for i in range(self.players))

    def rounds(self):
        if self.fixed_phantom:
            return COOP_ROUNDS
        return 2 if self.phantoms == 2 else self.players

    def done(self):
        return self.round >= self.rounds()

    def score_round(self, rules, seats):
        """Points for the round just played (*seats* in player order), and on to the next.  In
        2v2 a catch is the first Phantom's point: the team's either way."""
        hunters = self.phantom_seats()
        for i, seat in enumerate(seats):
            if i in hunters:
                continue
            if seat.out in (CAUGHT, EDGE, DOWN):
                self.points[hunters[0]] += 1
                self.catch_frames[hunters[0]].append(seat.out_at)
            else:
                self.points[i] += 1
        self.round += 1

    def team_points(self):
        return tuple(sum(self.points[i] for i in team) for team in self.teams())

    def standings(self):
        """Player indices, best first."""
        def speed(i):
            caught = self.catch_frames[i]
            return sum(caught) / len(caught) if caught else float('inf')
        return sorted(range(self.players), key=lambda i: (-self.points[i], speed(i)))


assert 0 < VERSUS_LEAD_AT < WIDTH
