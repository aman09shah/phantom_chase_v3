"""Versus: the rules of a round with people on both sides (multiplayer design, 11 November).

Everything here is the world's, stepped inside SimCore (sim.rules), so a round plays out the same
on every machine in a room from the same seed and the same inputs.  The shell that draws it and
reads the pads is VersusGame (phantoms_assasin.py); the order of rounds, who is the Phantom in
each and the points are the Match below, which is the shell's too.

One screen for everyone.  The camera follows the runner furthest on, with the pack in front of
it; the left edge of the screen is the Phantom's.  A runner who drops off it is caught, and the
Phantom can never be left behind it.  The Phantom is the HUNT's, move for move (hands.py), and a
catch is a catch there: a pip, and the runner is out once their last is gone.  The win rules wait on a
play-test (Aman, 22 October): these are a first guess and every number is a setting in tuning.py.
"""

from phantom_chase import hands
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (HUNT_FEAT_POWER, HUNT_POWER_COIN, HUNT_POWER_PIP, VERSUS_COOP_ROUNDS, VERSUS_EDGE_PX,
                                  VERSUS_LEAD_AT, VERSUS_PHANTOM_EDGE_PX, VERSUS_PIPS, VERSUS_PIPS_TEAMS,
                                  VERSUS_ROUND_S, VERSUS_SNARE_FRAMES, VERSUS_SNARE_PACE)

FPS = 60
COOP_ROUNDS = VERSUS_COOP_ROUNDS
CAUGHT, EDGE, DOWN = 'caught', 'edge', 'down'      # how a runner went out: their last pip to the Phantom, the edge, or the street
YOURS = ('phantom', 'phantom_shot')                # what took a pip, when it was the Phantom


def pips(runners, phantoms):
    """How many each runner starts a round with."""
    return VERSUS_PIPS_TEAMS if phantoms > 1 else VERSUS_PIPS[max(1, min(max(VERSUS_PIPS), runners))]


class VersusRules:
    """One round's rules.  SimCore calls before() at the start of each step and after() once the
    camera has moved; what happened is in .events for the shell, and .over once it is decided."""

    lead_at = VERSUS_LEAD_AT        # where on the screen the runner furthest on is held

    def __init__(self, round_s=VERSUS_ROUND_S, teammates=False):
        self.round_frames = int(round_s * FPS)
        self.teammates = teammates  # the room's setting: runners as teammates cannot snare each other
        self.frames = 0
        self.events = []            # this step's: ('snare', seat), ('out', seat, how)
        self.over = None            # 'phantom' (every runner out) or 'runners' (the clock ran out)
        self.sides = []             # one for each Phantom in the room, in seat order (hands.Side)
        self._was = []              # (the runner each is after, whether it was under the street), as the frame began
        self._pips = {}             # each runner's, as the frame began

    def open(self, sim):
        """The round begins, its bodies built: every runner has the same pips, whatever armour their kit has."""
        for seat in sim.runners:
            seat.player.max_health = seat.player.health = pips(len(sim.runners), len(sim.pilot_bodies()) or 1)

    def look(self, sim):
        """What the camera follows, and how far from the screen's left it is held: the runner furthest on."""
        return sim.player.world_x, self.lead_at

    # ---- each step -----------------------------------------------------------------------
    def before(self, sim):
        self.events = []
        for seat in sim.runners:
            p = seat.player
            if seat.snared > 0:
                seat.snared -= 1
            p.pace = VERSUS_SNARE_PACE if seat.snared > 0 else 1.0
        bodies = sim.pilot_bodies()
        if len(self.sides) != len(bodies):
            self.sides = [hands.Side() for _ in bodies]
        self._pips = {i: seat.player.health for i, seat in enumerate(sim.seats) if seat in sim.runners}
        self._was = []
        for e, side in zip(bodies, self.sides):
            if self._pips:
                p = sim._quarry(e).player
                side.before(sim, e, p, self.frames, self.events)
                self._was.append((p, e.buried))
        if sim.echo is not None and self._pips:
            hands.second(sim, sim._quarry(sim.echo).player)

    def _phantoms(self, sim):
        """What each Phantom's frame did for it: its meter, filled by the pips it took and its coins, and the
        AMBUSH or SPLIT it asked for."""
        bodies = sim.pilot_bodies()
        for e, side, (p, buried) in zip(bodies, self.sides, self._was):
            side.after(sim, e, p, buried)
            side.asked(sim, e, p, self.events)
        for i, had in self._pips.items():
            p = sim.seats[i].player
            if p.health < had and p.last_hurt_by in YOURS and bodies:
                e = min(bodies, key=lambda e: abs(e.world_x - p.world_x))     # of two, the nearer took it
                side = self.sides[bodies.index(e)]
                side.earn(e, HUNT_FEAT_POWER if side.feat(sim, e, p, self.frames) else HUNT_POWER_PIP)
                self.events.append(('hit', i))
        for e, side in zip(bodies, self.sides):
            side.earn(e, HUNT_POWER_COIN * (side.coins - side.counted))
            side.counted = side.coins

    def after(self, sim, events):
        self.frames += 1
        cam = sim.camera
        cam.x = max(0.0, cam.x)                 # the street starts at 0: nothing to see before it
        runners = sim.runners
        self._phantoms(sim)
        self._runners_meet(sim, runners)
        for e in (sim.enemy, sim.rival):
            if e is not None:
                e.world_x = max(e.world_x, cam.x + VERSUS_PHANTOM_EDGE_PX)    # the edge is theirs
        for seat in runners:
            p = seat.player
            how = (None if p.health > 0 else CAUGHT if p.last_hurt_by in YOURS else DOWN) or (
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
                        # a bolt spent on a runner already snared does not begin it again: a
                        # burst of the blaster's charges is one snare, as the dash's is
                        if other.snared <= 0:
                            self._snare(sim, other, fb.x, fb.y)
                if p.dash_timer > 0 and other.snared <= 0 and p.get_rect().colliderect(body):
                    self._snare(sim, other, q.world_x, q.y - q.height // 2)

    def _snare(self, sim, seat, x, y):
        seat.snared = VERSUS_SNARE_FRAMES
        self.events.append(('snare', sim.seats.index(seat)))
        sim.sound.play('enemy_hit')
        sim.particles.emit(x, y, 12, (255, 200, 60), speed=(2, 6), life=(10, 22), size=(2, 4))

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
