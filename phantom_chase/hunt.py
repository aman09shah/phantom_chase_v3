"""The HUNT: you are the Phantom, on your own, against a pack of runners (PLAY > HUNT).

Aman's list, 15 November: "play as the Phantom as a solo mode in PLAY"; and 25 December, of what
it was: "very flat and bad, does not feel like the full potential or complete use of the phantom".
So it is rebuilt round the chase through a pack, not after one runner, and judged from outside
round by round (CHECKLIST #60).

One timed round.  Every catch joins a chain, and a CLEAN one, any but the last move again at the last
kind, adds one to what the chain multiplies.  A PERFECT one adds two: it is a feat (FEATS), something
the street offers for a moment.  A move that catches no one takes one off, and a pounce into a "!",
which is a runner with its answer to one ready, halves it.  A catch gives the pounce straight back and
frightens whoever saw it, so one leads into the next, and a long chain calls in the Cyber Gun and the
helicopter for a SHOT -- and rouses the pack, who turn and fire together.  The night builds: the kinds
come in one at a time, a MARK comes and goes, the last HUNT_FRENZY_S are a FRENZY, and a chain still
on when the clock runs out plays itself out.

The Phantom's body and moves are prowl.py's, the runners prey.py's, every number tuning.py's, and
the shell that draws it HuntGame (hunt_game.py).  Here is who is caught, how, and for how much.
"""

import math
from collections import Counter, namedtuple

import pygame

from phantom_chase import prey as preys, prowl as prowls
from phantom_chase.prey import ALERT, DOWN, FLYER, GUNNER, MARK, RUNNER, SHIELD
from phantom_chase.prowl import DIVE, NIGHTMARE, POUNCE, SHOT
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (BASE_SCROLL_SPEED, DIFFICULTY, FULL_SPEED_MULT, HUNT_AWAY_PX, HUNT_BOLT_REACH, HUNT_BOWL_PX, HUNT_CALL_CHAIN,
                                  HUNT_CHAIN_BURN, HUNT_CHAIN_MAX, HUNT_CHAIN_PLAIN, HUNT_CLEAN_POINTS, HUNT_CLEAN_S, HUNT_ERUPT_HALF, HUNT_ERUPT_HEIGHT, HUNT_FEAR_CHAIN_PX,
                                  HUNT_FEAR_PX,
                                  HUNT_FRENZY_HASTE, HUNT_FRENZY_S, HUNT_FROM_S, HUNT_HELP_PX, HUNT_KINDS, HUNT_LANCE_HALF, HUNT_LAST_SHARE,
                                  HUNT_MARK_LASTS_S, HUNT_MARK_S, HUNT_MISS_S, HUNT_NIGHTMARE_REACH,
                                  HUNT_GUN_SPEED, HUNT_HASTEN_S, HUNT_HIGH_PX, HUNT_PAIR_WAIT_S, HUNT_RALLY_CHAIN, HUNT_ROUSED_S, HUNT_PARTNERS, HUNT_RALLY_MIN, HUNT_RALLY_S, HUNT_RALLY_TWIST,
                                  HUNT_PACE, HUNT_PACK_FAR, HUNT_PACK_NEAR, HUNT_PERFECT_POINTS, HUNT_PERFECT_STEPS, HUNT_PHANTOM_AT, HUNT_POINTS,
                                  HUNT_POUNCE_BACK, HUNT_POUNCE_CATCH, HUNT_POUNCE_FRAMES, HUNT_POUNCE_PACE,
                                  HUNT_POUNCE_REACH, HUNT_POUNCE_TELL_FRAMES, HUNT_POUNCE_UP, HUNT_PREY,
                                  HUNT_RESPAWN_S, HUNT_ROUND_S, HUNT_RUNNERS_DEFAULT, HUNT_SHOT_HIT, HUNT_SHOT_REACH, HUNT_SHOT_SPEED,
                                  HUNT_SLOPPY_S, HUNT_STRIKE_FALL_FRAMES, HUNT_STRIKE_PX, HUNT_SWIPE_REACH,
                                  HUNT_TERROR, HUNT_TERROR_CLEAN, HUNT_TERROR_PERFECT, HUNT_TERROR_SMASH,
                                  HUNT_TOGETHER, HUNT_TURNED_AT, HUNT_TWIN_AHEAD, HUNT_TWIN_LUNGE, HUNT_TWIST_S, HUNT_TWISTS, HUNT_VANISH_AHEAD, HUNT_WAY_POINTS,
                                  SPEED_RAMP_MAX, SPEED_RAMP_SCALE)
from phantom_chase.versus import CAUGHT, FPS, VersusRules

TIME = 'time'                       # how a hunt is over: its clock ran out
AWAY = 'away'                       # how a runner went out, besides caught: it escaped...
LEFT = 'left'                       # ...or was run past, which is nothing to it: it joins the pack again
AMBUSH = 'ambush'                   # a pounce out of a vanishing
WAYS = (POUNCE, SHOT, DIVE, AMBUSH, NIGHTMARE)      # the ways to catch one
GROUND_Y = 620.0
# What makes a catch PERFECT: a pounce as it has just spent what kept it safe, two at once from below,
# one with its sights on you, an ambush on one with no idea, and one all but away
FEATS = NOW, TWO, SIGHTS, UNSEEN, ESCAPE = ('now', 'two', 'sights', 'unseen', 'escape')
GUN, BOMB = 'gun', 'bomb'           # what a long chain calls in: the Cyber Gun, and the helicopter's bomb
CLEAN, PERFECT = 1, 2

Catch = namedtuple('Catch', 'frame seat kind way chain points clean feat')     # clean: 0, CLEAN or PERFECT; feat: which, or None


def full_speed(difficulty):
    """A runner's full speed at *difficulty*, px a frame: what every pace in a hunt is a share of."""
    return BASE_SCROLL_SPEED * FULL_SPEED_MULT * (
        1.0 + SPEED_RAMP_MAX * (1.0 - math.exp(-max(0.0, difficulty) / SPEED_RAMP_SCALE)))


def catch_points(kind, chain, level, clean=0, way=POUNCE):
    """What a catch scores: its kind's points, times the chain it is in and the level's share, and
    more for a clean one, and for the ways that take longer than a pounce."""
    return round(HUNT_POINTS[kind] * chain * HUNT_WAY_POINTS[way] * (1, HUNT_CLEAN_POINTS, HUNT_PERFECT_POINTS)[clean] * DIFFICULTY[level]['score'])


class Bolt:
    """The Phantom's shot in flight, at the runner it was fired at."""
    __slots__ = ('x', 'y', 'vx', 'vy', 'left', 'trail', 'at', 'spent')

    def __init__(self, x, y, vx, vy, at=None):
        self.x, self.y, self.vx, self.vy, self.left, self.trail, self.at = x, y, vx, vy, 60, [], at
        self.spent = None           # who used up their dash on it: not a miss, and past them

    def step(self):
        if self.at is not None and (self.at.world_x - self.x) * self.vx > 0:    # it bends after who it was fired at
            frames = max(1.0, (self.at.world_x - self.x) / (self.vx - self.at.vx))
            self.vy += max(-1.6, min(1.6, (self.at.y - self.at.height / 2 - self.y) / frames - self.vy))
        self.trail = (self.trail + [(self.x, self.y)])[-6:]
        self.x, self.y, self.left = self.x + self.vx, self.y + self.vy, self.left - 1


class HuntRules(VersusRules):
    """A round on your own as the Phantom."""

    prowls = True                   # SimCore gives the Phantom its hunting moves (prowl.Prowl)

    def __init__(self, round_s=HUNT_ROUND_S, level='normal', seed=0, twist=None):
        super().__init__(round_s, teammates=True)
        self.level = level
        self.rng = preys.stream(seed)
        self.catches = []           # every Catch, in order
        self.points = 0
        self.away = 0               # how many escaped
        self.prey = {}              # seat number -> its Prey
        self.bots = {}              # ...and its bot
        self.back_at = {}           # seat number -> the frame another comes in at
        self.taken = {}             # who went out this step, and how: out of the run as it ends (after)
        self.chain, self.chain_left, self.last_way = 0, 0, None
        self.best_chain = 0
        self.bolts = []
        self.twin = None            # the nightmare's second body
        # This round's own: its twist, when its marks come, and the order the kinds first come in
        self.twist = twist or self.rng.choice(sorted(HUNT_TWISTS))
        marks = [HUNT_TWIST_S[0]] * 2 if self.twist == 'gold' else [self.rng.uniform(*span) for span in HUNT_MARK_S]
        self.marks_due = [round(s * FPS) for s in marks]
        others = [GUNNER, SHIELD, FLYER]
        if level != 'easy':
            self.rng.shuffle(others)
        self.starts = dict(zip(others, HUNT_FROM_S))
        self.twisted = False
        self.frenzied = False
        self.overtime = False       # the clock is out, and a chain is still on
        self.late = 0               # catches since it ran out
        self.dive_took = 0          # caught by the dive now coming up
        self.misses = 0
        self.nightmares = self.staggers = 0
        self.lost = Counter()       # steps of the chain lost, and to what
        self.call = None            # what the next SHOT is, besides a bolt: GUN or BOMB
        self.calls = 0              # how many have been called in...
        self.called_at = 0          # ...and the highest of HUNT_CALL_CHAIN this chain has been given
        self.lance = 0              # frames the Cyber Gun's line is still seen
        self.lance_y = 0.0
        self.idle = 0               # frames with no catch, and a pack on the screen
        self.roused = 0             # ...and of a chain that is rousing them
        self.rallies = 0

    # ---- the round -----------------------------------------------------------------------
    def seconds(self):
        return self.frames / FPS

    @property
    def frenzy(self):
        return self.round_frames - self.frames <= HUNT_FRENZY_S * FPS

    @property
    def twisting(self):
        return HUNT_TWIST_S[0] <= self.seconds() < HUNT_TWIST_S[1]

    @property
    def chain_for(self):
        """How long the chain lasts from its last catch, frames: less, the longer it is."""
        return round(HUNT_PREY[self.level]['chain_s'] * FPS * (1.0 - HUNT_CHAIN_BURN * max(0, self.chain - 1)))

    def look(self, sim):
        """What the camera follows and where it is held: the Phantom, with its street in front of it."""
        e = sim.enemy
        return e.world_x, HUNT_TURNED_AT if e.prowl.way < 0 else HUNT_PHANTOM_AT

    def open(self, sim):
        """The pack as the round opens: the first of it in front of you, unawares."""
        e = sim.enemy
        for i, seat in enumerate(sim.seats):
            if seat.role == seat.RUNNER:
                at = [(seat.player.world_x, k) for k, seat in enumerate(sim.seats) if k in self.prey]
                near = bool(at) and self.rng.random() < HUNT_TOGETHER
                x = max(at)[0] + self.rng.uniform(*(HUNT_PACK_NEAR if near else HUNT_PACK_FAR)) if at else e.world_x + 430
                self._bring_in(sim, i, x, mate=max(at)[1] if near else None)
        self.events = []
        sim.world.coins, sim.world.powerups = [], []

    def _bring_in(self, sim, i, x, kind=None, mate=None):
        """Runner *i* in the round, fresh, at *x* or the first street after it, *mate* the one it comes in ahead of."""
        if kind is None:
            now = self.twisting and HUNT_TWISTS[self.twist]
            weights, starts = now or HUNT_KINDS[self.level], {} if now else self.starts
            kind = preys.kind_for(self.seconds(), self.rng, weights, starts)
            beside = HUNT_PARTNERS.get(self.prey[mate].kind) if mate is not None and not now else None
            if beside and starts.get(beside, 0.0) <= self.seconds() and self.rng.random() < HUNT_TOGETHER:
                kind = beside
        was, seat = sim.seat, sim.seats[i]
        seat.owned_abilities = preys.loadout(kind)
        sim.seat = seat
        sim._reset_seat()
        sim._build_runner(x)
        p = seat.player
        if sim._ground_under(x, p.y) is None:
            sim.respawn_past_gap()
        p.y, p.vy, p.on_ground = float(sim._ground_under(p.world_x, p.y) or GROUND_Y), 0.0, True
        p.skin_color, p.character = preys.SKIN[kind], 'droid'
        p.dash_cooldown_max = round(HUNT_PREY[self.level]['dash_s'] * FPS)
        sim.seat = was
        self.prey[i], self.bots[i] = preys.Prey(kind, self.level, self.rng), preys.PreyBot()
        if self.prey[i].aloft:
            p.y = GROUND_Y - 150
        if mate is not None and kind != MARK:
            self.prey[i].mate = (self.prey[mate], sim.seats[mate].player, self.rng.uniform(*HUNT_PACK_NEAR) if FLYER not in (kind, self.prey[mate].kind) else 20)
        self.events.append(('back', i))

    def keys(self, sim, i):
        """The keys runner *i* holds this frame."""
        return self.bots[i](sim, sim.seats[i], self.prey[i]) if i in self.bots else None

    # ---- each step -----------------------------------------------------------------------
    def before(self, sim):
        self.events = []
        if not self.prey:
            self.open(sim)
        e, prowl = sim.enemy, sim.enemy.prowl
        prowl.full = full_speed(sim.difficulty)
        prowl.haste = HUNT_FRENZY_HASTE if self.frenzy else 1.0
        if self.twisting and not self.twisted:
            self.twisted = True
            self.events.append(('twist', self.twist))
        self._come_in(sim)
        # The street is the hunter's: nothing on it for anyone to pick up, and the city's guns wait
        sim.world.coins, sim.world.powerups = [], []
        self._keep_low(sim)
        for threat in (sim.cyber_gun, sim.heli_bomber):
            if threat is not None and not self._ours(sim, threat):
                threat.active, threat.appear_time = False, float('inf')
        if not (e.phase_shift_active or prowl.hidden or prowl.ambush or prowl.ambushing and (e.pounce_tell or e.pouncing)):
            for prey in self.prey.values():         # they have it in sight again
                prey.under, prey.sights = None, prey.sights and prey.tagged > 0
        self._rally(sim)
        for i, seat in enumerate(sim.seats):
            if seat.role != seat.RUNNER or seat.out:
                continue
            p, prey = seat.player, self.prey[i]
            if p.health < p.max_health:             # the street got it, or a bomb: down it goes
                p.health = p.max_health
                prey.knock()
            p.dash_fatigue, p.winded = 0, 0
            p.shield_timer = 60 if prey.shield else 0
            crowded = any(0 < s.player.world_x - p.world_x < HUNT_PACK_NEAR[0] or s.player.world_x == p.world_x and k > i
                          for k, s in self._running(sim) if k != i)
            fallen = [(s.player.world_x - p.world_x, self.prey[k]) for k, s in self._running(sim)
                      if k != i and self.prey[k].mood == DOWN and abs(s.player.world_x - p.world_x) < HUNT_HELP_PX]
            rear = any(0 < s.player.world_x - p.world_x < HUNT_HELP_PX for k, s in self._running(sim) if k != i)
            if prey.update(e, p, 0 < p.world_x - sim.camera.x < WIDTH, crowded,
                           min(fallen, key=lambda f: abs(f[0])) if fallen else None, rear):
                self._gun(sim, p, at=prey.kind != GUNNER)
            if prey.mate is not None:                   # those who came in together keep together, until one is had
                other, q, ahead = prey.mate
                if other.gone or prey.mood not in (preys.CALM, ALERT) or other.mood not in (preys.CALM, ALERT) or prey.breaking or other.breaking:
                    prey.mate = None if other.gone else prey.mate
                elif not (prey.open or other.open or other.helping or prey.helping):
                    p.pace = q.pace * (1.0 + max(-0.25, min(0.25, (q.world_x + ahead - p.world_x) / 160)))

    @staticmethod
    def _keep_low(sim):
        """The hunt is on the street: what the city would put high over it is left out before it is seen."""
        world, edge = sim.world, sim.camera.x + WIDTH + 40
        high = [p for p in world.platforms if p.x > edge and not p.is_ground and p.y < GROUND_Y - HUNT_HIGH_PX]
        if not high:
            return
        out = {id(p) for p in high}
        world.platforms = [p for p in world.platforms if id(p) not in out]
        world.obstacles = [o for o in world.obstacles if not any(
            p.x - 10 <= o.get_rect().centerx <= p.x + p.width + 10 and o.get_rect().bottom <= p.y + 12 for p in high)]

    def _ours(self, sim, threat):
        """Is the Cyber Gun, or the helicopter, here on the Phantom's side?"""
        if threat is sim.cyber_gun:
            return self.call == GUN or self.lance > 0
        return self.frenzied or self.call == BOMB or any(not b.exploded for b in threat.bombs)

    def _rally(self, sim):
        """The pack turns on the Phantom, together: when no one has been caught for a while, and when a
        long chain has gone on long enough."""
        e = sim.enemy
        on = [(i, s) for i, s in self._running(sim) if 60 < s.player.world_x - sim.camera.x < WIDTH - 40
              and self.prey[i].mood != DOWN and not self.prey[i].breaking]
        calm = e.prowl.nightmare or e.prowl.hidden or e.phase_shift_active or self.overtime or any(self.prey[i].rallying for i, _ in on)
        if calm:
            return
        now = self.twisting and self.twist == 'rally'
        self.idle += 1
        self.roused += now or self.chain >= HUNT_RALLY_CHAIN
        due = self.idle >= HUNT_RALLY_S[self.level] * FPS or self.roused >= HUNT_ROUSED_S[self.level] * (HUNT_RALLY_TWIST if now else 1.0) * FPS
        if not due or len(on) < HUNT_RALLY_MIN:
            return
        self.roused = 0
        self.rallies += 1
        self.idle = 0
        for k, (i, s) in enumerate(sorted(on, key=lambda o: abs(o[1].player.world_x - e.world_x))):
            self.prey[i].rally(16 * k)
        self.events.append(('rally', len(on)))
        sim.sound.play('phantom_tell')

    def _come_in(self, sim):
        """Whoever is due back, and a MARK."""
        ahead = [s.player.world_x for s in sim.runners]
        last = None                                     # who has just come in, for the next to come in with
        for i, at in sorted(self.back_at.items(), key=lambda b: (b[1], b[0])):
            # nobody in: the next comes at once, for a street with no one on it stands still (SimCore)
            if self.frames < at and ahead and (last is None or at - self.frames > HUNT_PAIR_WAIT_S * FPS):
                continue
            if last is None and len(ahead) > 2 and len(self.back_at) < 2 and self.frames < at + HUNT_PAIR_WAIT_S * FPS:
                continue                                # it waits a little, for another to come in with
            del self.back_at[i]
            edge = sim.camera.x + WIDTH + 50            # in from the edge, by whoever else is just coming in
            near = [a for a in ahead if a > edge - HUNT_PACK_NEAR[1]]
            mate = last if last is not None and near and self.rng.random() < HUNT_TOGETHER + 0.2 else None
            x = max([edge] + [a + self.rng.uniform(*(HUNT_PACK_NEAR if mate is not None else HUNT_PACK_FAR)) for a in near])
            kind = None
            if self.marks_due and self.frames >= self.marks_due[0]:
                self.marks_due.pop(0)
                kind, x, mate = MARK, sim.camera.x + WIDTH + 50, None
                self.events.append(('mark_in', i))
            self._bring_in(sim, i, x, kind, mate)
            ahead.append(sim.seats[i].player.world_x)
            last = i if kind != MARK else None

    def after(self, sim, events):
        self.frames += 1
        cam = sim.camera
        cam.x = max(0.0, cam.x)
        e = sim.enemy
        e.world_x = max(e.world_x, cam.x + e.width)
        for i, seat in enumerate(sim.seats):
            if seat.role != seat.RUNNER or seat.out or i in self.taken:
                continue
            prey = self.prey[i]
            if seat.player.world_x < cam.x - HUNT_AWAY_PX:
                self._put_out(seat, LEFT, i)
                continue
            late = prey.kind == MARK and prey.age > HUNT_MARK_LASTS_S * FPS and prey.mood != DOWN
            if late or prey.breaking and seat.player.world_x > cam.x + WIDTH + 30:
                self._put_out(seat, AWAY, i)
                self.away += 1
                self._down('away', 1)
                p = seat.player
                self.events.append(('away', i, prey.kind, p.world_x, p.y))
                if late:
                    sim.particles.emit(p.world_x, p.y - 30, 24, (255, 220, 80), speed=(2, 8), life=(12, 26), size=(2, 5))
        for i, how in self.taken.items():
            sim.seats[i].out, sim.seats[i].out_at = how, self.frames
        self.taken = {}
        if e.prowl.lock is not None and self.prey_of(sim, e.prowl.lock) is None:
            e.prowl.lock = None                     # out, and so in no one's reach: what draws the street asks of it
        if self.chain_left and not e.prowl.nightmare:    # a nightmare holds it
            self.chain_left -= 1
            if not self.chain_left:
                if self.chain > 1:
                    self.events.append(('chain_over', self.chain))
                self.chain, self.last_way, self.called_at = 0, None, 0
        if self.frenzy and not self.frenzied:
            self.frenzied = True
            self.events.append(('frenzy',))
            sim.sound.play('phantom_tell')
        self._fly(sim)
        self._aim_gun(sim)
        if self.frames >= self.round_frames:
            if self.chain_left and not self.overtime:
                self.overtime = True
                self.events.append(('overtime', self.chain))
            self.over = None if self.chain_left else TIME

    def _put_out(self, seat, how, i):
        self.taken[i] = how
        self.prey[i].gone = True
        self.back_at[i] = self.frames + max(1, round(HUNT_RESPAWN_S * FPS))

    def _down(self, why, steps):
        """*steps* off the chain, for *why*: how many it was."""
        was, self.chain = self.chain, max(1, self.chain - steps) if self.chain_left else 0
        self.lost[why] += was - self.chain
        return was - self.chain

    # ---- the Phantom's turn (SimCore._hunt) ------------------------------------------------
    def turn(self, sim, e):
        """Its body moves, and what it does to whoever it reaches."""
        prowl = e.prowl
        prowl.lock = self._mark_one(sim, e)
        took = len(self.catches)
        was = e.phase_shift_active
        prowl.turn(e, sim.world.platforms, sim.particles)
        self.up_through = [s.player for i, s in self._running(sim) if self._over(e, s.player)] if e.erupting else []
        for event in list(prowl.events):
            getattr(self, '_on_' + event[0], lambda *_: None)(sim, e, *event[1:])
        self._walls(sim, e)
        self._bolts(sim, e)
        self._gunfire(sim, e)
        for i, seat in self._running(sim):
            self._meet(sim, e, i, seat)
        self._twin(sim, e)
        if was and e.erupting:
            self.dive_took += len(self.catches) - took

    def _running(self, sim):
        return [(i, s) for i, s in enumerate(sim.seats) if s.role == s.RUNNER and not s.out and i not in self.taken]

    def prey_of(self, sim, player):
        return next((self.prey[i] for i, s in self._running(sim) if s.player is player), None)

    def pounce_reach(self, p):
        """How far off *p* can be, as they run now, and a pounce still get there."""
        leap = HUNT_POUNCE_FRAMES * (HUNT_POUNCE_PACE * self._full - p.vx)
        return min(HUNT_POUNCE_REACH, HUNT_POUNCE_CATCH - 8 + leap)

    _full = 5.25

    def _mark_one(self, sim, e):
        """The runner a pounce now would go for: the nearest the way it faces, or, with no one
        there, the nearest behind it."""
        self._full = e.prowl.full
        way = e.prowl.way
        front = back = None
        for _, seat in self._running(sim):
            p = seat.player
            if abs(p.y - e.y) > HUNT_POUNCE_UP:
                continue
            gap = (p.world_x - e.world_x) * way
            if -20 <= gap <= self.pounce_reach(p) and (front is None or gap < front[0]):
                front = (gap, p)
            elif -HUNT_POUNCE_BACK <= gap < -20 and (back is None or gap > back[0]):
                back = (gap, p)
        return (front or back or (0, None))[1]

    def _on_pounce(self, sim, e):
        """It is seen to crouch: a runner who knows it is there, with a dash to spare, answers."""
        sim.sound.play('dash')
        prowl = e.prowl
        prey = self.prey_of(sim, prowl.prey) if prowl.prey is not None else None
        if prey is not None and not prowl.ambushing and prey.answer(prowl.prey):
            prey.dodge_in = prey.t['dodge']

    def _on_fire(self, sim, e):
        """The shot: at the nearest runner ahead on the screen, where they will be."""
        x, y = e.world_x + 24 * e.prowl.way, e.y - e.height / 2
        if self.call == GUN:
            self._lance(sim, e)
            return
        if (self.frenzied or self.call == BOMB) and self._strike(sim, e):
            self.call = None
            return
        best = None
        for _, seat in self._running(sim):
            p = seat.player
            gap = (p.world_x - e.world_x) * e.prowl.way
            if 0 < gap < HUNT_SHOT_REACH and (best is None or gap < best[0]):
                best = (gap, p)
        vx, vy = HUNT_SHOT_SPEED * e.prowl.way, 0.0
        if best is not None:
            p = best[1]
            frames = best[0] / max(1.0, HUNT_SHOT_SPEED - p.vx * e.prowl.way)
            vy = max(-14.0, min(14.0, (p.y - p.height / 2 - y) / max(1.0, frames)))
        self.bolts.append(Bolt(x, y, vx, vy, best and best[1]))
        sim.sound.play('shoot')

    def _on_missed(self, sim, e):
        if not self.foiled:                         # it has paid for that already
            self.miss(e.world_x, e.y)
        self.foiled = False

    foiled = False                  # the pounce now ending was into a "!"

    def _foil(self, sim, e):
        """A pounce into a "!": the one wrong move there is."""
        self.misses += 1
        self.foiled = True
        self._down('ready', self.chain - 1)
        if self.chain_left:
            self.chain_left = max(1, self.chain_left - round(HUNT_MISS_S * self.chain_for))

    def miss(self, x, y):
        """A move that caught no one: it costs the chain time."""
        self.misses += 1
        if self.chain_left:
            self.chain_left = max(1, self.chain_left - round(HUNT_MISS_S * self.chain_for))
            self.events.append(('miss', x, y, self._down('miss', 1) > 0))
        else:
            self.events.append(('miss', x, y, False))

    def _on_dive(self, sim, e):
        self.dive_took = 0
        for i, seat in self._running(sim):          # what each has ready as it goes is what the catch is judged by
            prey = self.prey[i]
            prey.under, prey.sights = prey.answer(seat.player), prey.aiming > 0
        sim.sound.play('stealth')

    def _on_risen(self, sim, e):
        if not self.dive_took:
            self.miss(e.world_x, e.y)
        for prey in self.prey.values():
            prey.under, prey.sights = None, False

    def _on_mark(self, sim, e):
        sim.sound.play('phantom_tell')

    def _on_erupt(self, sim, e):
        sim.sound.play('smash')
        sim.particles.emit(e.world_x, GROUND_Y - 4, 30, (120, 190, 255), speed=(4, 12), life=(12, 28), size=(2, 6),
                           angles=(-150, -30))

    def _on_vanish(self, sim, e):
        """Out ahead of the next runner in front of it, turned to meet them; or, with no one
        there, just on ahead."""
        ahead = [p for _, s in self._running(sim) for p in (s.player,) if 40 < p.world_x - e.world_x < WIDTH]
        x = (min(p.world_x for p in ahead) + HUNT_VANISH_AHEAD) if ahead else e.world_x + 1.5 * HUNT_VANISH_AHEAD
        for at in (e.world_x, x):
            sim.particles.emit(at, e.y - 30, 20, (190, 90, 255), speed=(2, 7), life=(12, 26), size=(2, 5))
        for i, seat in self._running(sim):          # as with a dive: judged by what each had ready as it went
            self.prey[i].under, self.prey[i].sights = self.prey[i].answer(seat.player), self.prey[i].aiming > 0
        e.prowl.vanish_to(e, x, GROUND_Y, bool(ahead))
        sim.sound.play('stealth')

    def _on_nightmare(self, sim, e):
        self.nightmares += 1
        self.twin = type(e)(e.world_x + HUNT_TWIN_AHEAD, GROUND_Y, e.difficulty, eid=1)
        self.twin.facing = -1
        for _, seat in self._running(sim):
            if abs(seat.player.world_x - e.world_x) < WIDTH:
                self.prey_of(sim, seat.player).frighten()
        sim.sound.play('explosion')
        sim.particles.emit(e.world_x, e.y - 30, 50, (255, 40, 80), speed=(4, 14), life=(14, 34), size=(3, 8))

    def _on_nightmare_over(self, sim, e):
        if self.twin is not None:
            sim.particles.emit(self.twin.world_x, self.twin.y - 30, 20, (255, 40, 80), speed=(2, 6), life=(12, 26),
                               size=(2, 5))
        self.twin = None

    up_through = ()

    def _over(self, e, p):
        """Is *p* where a dive is coming up?"""
        return abs(p.world_x - e.erupt_x) <= HUNT_ERUPT_HALF[self.level] and p.y > GROUND_Y - HUNT_ERUPT_HEIGHT

    # ---- it, and each of them --------------------------------------------------------------
    def _meet(self, sim, e, i, seat):
        prowl, p, prey = e.prowl, seat.player, self.prey[i]
        dx, dy = abs(p.world_x - e.world_x), abs((p.y - p.height / 2) - (e.y - e.height / 2))
        if e.phase_shift_active:
            if e.erupting and self._over(e, p):
                self.catch(sim, e, i, DIVE)
            return
        if e.stunned > 0:
            return
        if prowl.nightmare:
            if e.pouncing and max(dx, dy) < HUNT_SWIPE_REACH:
                self.catch(sim, e, i, NIGHTMARE)
            elif max(dx, dy) < HUNT_NIGHTMARE_REACH and (prey.mood != DOWN or prey.shield):
                prey.shield = False
                prey.knock()
                self.events.append(('knocked', i, p.world_x, p.y))
                sim.sound.play('land')
            return
        if e.pouncing:
            if p.dash_timer > 0 or prey.climb:
                if prowl.prey is p:                     # out of its way: the leap goes on past
                    prowl.prey = None
                    self._foil(sim, e)
                    self.events.append(('dodged', i, p.world_x, p.y))
                    sim.sound.play('static_click')
                return
            if max(dx, dy) < HUNT_POUNCE_CATCH:
                if prey.shield and not prowl.ambushing:
                    prey.shield = False
                    prey.knock(34)
                    self._foil(sim, e)
                    self.foiled = False
                    prowl.bounced(e)
                    self.events.append(('bounced', i, p.world_x, p.y))
                    sim.sound.play('smash')
                    sim.particles.emit(p.world_x, p.y - 26, 22, (110, 170, 255), speed=(3, 9), life=(10, 24), size=(2, 5))
                    return
                way = SHOT if prey.tagged else AMBUSH if prowl.ambushing else POUNCE
                self.catch(sim, e, i, way)
            return
        if dx < 30 and dy < 40 and not prey.steady and p.dash_timer <= 0:
            # run into, not caught: knocked down, and there for the taking
            prey.knock()
            self.events.append(('knocked', i, p.world_x, p.y))
            sim.sound.play('land')

    last_kind = None

    def again(self, prey, way):
        """Is *way* at this runner only what the last catch was: the same move, at the same kind?"""
        return bool(self.chain_left and way == self.last_way and prey.kind == self.last_kind)

    def feat(self, prey, way):
        """What was perfect about this catch: one of FEATS, or None."""
        if way == NIGHTMARE:
            return None
        if way == DIVE and len(self.up_through) + self.dive_took > 1:
            return TWO
        if prey.aiming or prey.sights:
            return SIGHTS
        if way == POUNCE and prey.open:
            return NOW
        if prey.breaking:
            return ESCAPE
        return UNSEEN if way == AMBUSH and prey.mood == preys.CALM else None

    def catch(self, sim, e, i, way):
        """It has runner *i*, this *way*."""
        seat, prey, prowl = sim.seats[i], self.prey[i], e.prowl
        p = seat.player
        feat = self.feat(prey, way)
        again = self.again(prey, way)
        clean = 0 if way == NIGHTMARE else PERFECT if feat else 0 if again else CLEAN
        if not self.chain_left:
            self.chain = 1
        elif clean == PERFECT:
            self.chain = min(HUNT_CHAIN_MAX, self.chain + HUNT_PERFECT_STEPS)
        elif clean and self.chain < HUNT_CHAIN_PLAIN:   # any catch builds a chain; past here, only a feat
            self.chain += 1
        self.idle = 0
        self.best_chain = max(self.best_chain, self.chain)
        full = self.chain_for * HUNT_LAST_SHARE ** self.late
        self.late += self.overtime
        back = (HUNT_SLOPPY_S, HUNT_CLEAN_S, 1.0)[clean]
        self.chain_left = round(min(full, self.chain_left + back * full) if self.chain_left else full)
        points = catch_points(prey.kind, self.chain, self.level, clean, way)
        self.points += points
        self.catches.append(Catch(self.frames, i, prey.kind, way, self.chain, points, clean, feat))
        self.events.append(('catch', i, prey.kind, way, self.chain, points, p.world_x, p.y - p.height / 2, clean, feat))
        self.last_way, self.last_kind = way, prey.kind
        for move in prowl.wait:
            prowl.wait[move] = max(0.0, prowl.wait[move] - clean * HUNT_HASTEN_S * FPS)
        prowl.scare((0, HUNT_TERROR_CLEAN, HUNT_TERROR_PERFECT)[clean] + (HUNT_TERROR // 2 if prey.kind == MARK else 0))
        self._put_out(seat, CAUGHT, i)
        if way in (POUNCE, SHOT, AMBUSH):
            prowl.caught(e)
        elif way == DIVE:
            prowl.wait[POUNCE] = 0.0
        fear = HUNT_FEAR_PX + HUNT_FEAR_CHAIN_PX * self.chain
        for k, other in self._running(sim):         # everyone who saw it
            if k != i and abs(other.player.world_x - p.world_x) < fear:
                self.prey[k].frighten()
        due = [c for c in HUNT_CALL_CHAIN if self.called_at < c <= self.chain]
        if due and self.call is None:
            self.called_at = due[-1]
            self.call = (GUN, BOMB)[self.calls % 2]
            self.calls += 1
            prowl.wait[SHOT] = 0.0
            for threat in (sim.cyber_gun, sim.heli_bomber):
                if threat is not None and self._ours(sim, threat):
                    threat.appear_time = min(threat.appear_time, sim.game_time)
            self.events.append(('call', self.call))
        sim.sound.play('death' if prey.kind == MARK else 'enemy_hit')

    # ---- its bolts, theirs, the walls, the twin, the helicopter ------------------------------
    def _bolts(self, sim, e):
        for b in self.bolts:
            b.step()
            for i, seat in self._running(sim):
                p, prey = seat.player, self.prey[i]
                if b.at is p and abs(b.x - p.world_x) < 120 and not prey.shield and prey.answer(p) == 'dash':
                    prey.dodge_in, b.at, b.spent = 1, None, p           # one with a dash is out of a bolt's way too...
                    prey.spend()                            # ...and has none left
                    self.events.append(('spent', i, p.world_x, p.y))
                if (b.left > 0 and p.dash_timer <= 0 and b.spent is not p
                        and math.hypot(b.x - p.world_x, b.y - (p.y - p.height / 2)) < HUNT_SHOT_HIT):
                    b.left = -1
                    self._bowl(sim, i, p)
                    self.events.append(('shot', i, p.world_x, p.y))
                    sim.sound.play('enemy_hit')
                    sim.particles.emit(b.x, b.y, 20, (255, 90, 130), speed=(3, 9), life=(10, 24), size=(2, 6))
        for b in self.bolts:
            if b.left == 0 and not b.spent:
                self.miss(e.world_x, e.y)
        self.bolts = [b for b in self.bolts if b.left > 0]

    def _bowl(self, sim, i, p):
        """Runner *i* is hit, and goes over into whoever is beside them on the street."""
        prey = self.prey[i]
        beside = [] if prey.aloft else [
            (k, s.player) for k, s in self._running(sim) if k != i and abs(s.player.world_x - p.world_x) < HUNT_BOWL_PX
            and abs(s.player.y - p.y) < 60 and self.prey[k].mood != DOWN and not self.prey[k].aloft]
        prey.shot(p, struck=bool(beside))
        for k, q in beside:
            self.prey[k].shot(q, struck=True)
            self.events.append(('bowled', k, q.world_x, q.y))

    def _lance(self, sim, e):
        """The Cyber Gun, down the line the Phantom's eyes are on: everyone in it falls."""
        self.call, self.lance, self.lance_y = None, 14, e.y - e.height / 2
        hit = [(i, s.player) for i, s in self._running(sim) if 0 < s.player.world_x - e.world_x and s.player.world_x < sim.camera.x + WIDTH
               and abs(s.player.y - s.player.height / 2 - self.lance_y) < HUNT_LANCE_HALF]
        for i, p in hit:
            self.prey[i].shot(p, struck=True)
            self.events.append(('shot', i, p.world_x, p.y))
        self.events.append(('lance', len(hit)))
        if not hit:
            self.miss(e.world_x, e.y)
        sim.sound.play('explosion')

    def _gun(self, sim, p, at=False):
        """A gunner fires, the way it stands to the Phantom; one of a pack that has turned, right *at* it."""
        e = sim.enemy
        way = 1 if e.world_x > p.world_x else -1
        x, y, vx, vy = p.world_x + 18 * way, p.y - p.height / 2, way * HUNT_GUN_SPEED, 0.0
        if at:
            dx, dy = e.world_x - x, e.y - e.height / 2 - y
            far = max(1.0, math.hypot(dx, dy))
            vx, vy = dx / far * HUNT_GUN_SPEED, dy / far * HUNT_GUN_SPEED
        self.shots = getattr(self, 'shots', [])
        self.shots.append([x, y, vx, 70, vy])
        sim.sound.play('shoot')

    shots = ()

    def _gunfire(self, sim, e):
        """The gunners' bolts, and what one does to it: staggered, and the chain halved."""
        left = []
        for s in self.shots:
            s[0], s[1] = s[0] + s[2], s[1] + s[4]
            s[3] -= 1
            hit = math.hypot(s[0] - e.world_x, s[1] - (e.y - e.height / 2)) < HUNT_BOLT_REACH
            if hit and not e.phase_shift_active:
                if e.prowl.shot_down(e):
                    self.staggers += 1
                    self.events.append(('staggered', e.world_x, e.y, self._down('shot', self.chain // 2) > 0))
                    sim.sound.play('damage')
                sim.particles.emit(s[0], s[1], 14, (255, 170, 60), speed=(3, 8), life=(10, 22), size=(2, 5))
            elif s[3] > 0:
                left.append(s)
        self.shots = left

    def _walls(self, sim, e):
        """Whatever stands in its way it goes through."""
        if e.phase_shift_active or e.stunned > 0:
            return
        body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
        for wall in sim.world.obstacles:
            if wall.active and wall.otype == 'barrier' and wall.get_rect().colliderect(body):
                if wall.breakable:
                    sim._shatter_bulkhead(wall.group)
                else:
                    sim._smash_wall(wall)
                e.prowl.scare(HUNT_TERROR_SMASH)
                self.events.append(('smash', e.world_x, e.y))

    def _twin(self, sim, e):
        """The nightmare's second body: out ahead of the first and facing it, the pack between the
        two.  It swipes when the first does."""
        t = self.twin
        if t is None:
            return
        want = min(e.world_x + HUNT_TWIN_AHEAD, sim.camera.x + WIDTH - 60)
        if e.pouncing and e.prowl.swipe:
            t.world_x = max(e.world_x + 70, t.world_x - e.prowl.full * HUNT_TWIN_LUNGE)     # they meet in the middle
            for i, s in self._running(sim):
                p = s.player
                if max(abs(p.world_x - t.world_x), abs(p.y - t.y)) < HUNT_SWIPE_REACH:
                    self.catch(sim, e, i, NIGHTMARE)
        else:
            t.world_x += max(-26.0, min(26.0, want - t.world_x))
            near = min((s.player for _, s in self._running(sim)), key=lambda p: abs(p.world_x - t.world_x), default=None)
            y = near.y if near is not None and abs(near.world_x - t.world_x) < 260 else GROUND_Y
            t.y += max(-10.0, min(10.0, y - t.y))
        t.facing, t.vx = -1, e.vx
        t.on_ground = t.y >= GROUND_Y - 2

    def _aim_gun(self, sim):
        """The Cyber Gun, called in: at the edge of the screen, its eye along the Phantom's own height."""
        gun = sim.cyber_gun
        self.lance = max(0, self.lance - 1)
        if gun is None or not self._ours(sim, gun):
            return
        if not gun.active:
            gun.active, gun.appear_anim = True, 0.0
        gun.appear_time, gun.last_damage_time, gun.charge_timer = sim.game_time, sim.game_time, 0       # it fires when it is told to
        gun.appear_anim = min(1.0, gun.appear_anim + 0.05)
        gun.y = self.lance_y if self.lance else sim.enemy.y - sim.enemy.height / 2

    # ---- the frenzy's helicopter: on its side, and SHOT calls its bombs down ----------------------
    def _fly(self, sim):
        heli = sim.heli_bomber
        if heli is None or not self._ours(sim, heli):
            return
        heli.appear_time = min(heli.appear_time, sim.game_time)
        heli.drop_timer = sim.game_time             # it drops when it is told to, not on its own clock
        for bomb in heli.bombs:
            bomb.crossed = True                     # nothing of its own side's hurts it
            p = getattr(bomb, 'at', None)
            if p is not None and bomb.falling:      # it follows who it was dropped on, to where they will be
                bomb.target_x = p.world_x + p.vx * (bomb.FALL_FRAMES - bomb.frame)
                bomb.target_y = p.y
            if bomb.exploded and not getattr(bomb, 'felt', False):
                bomb.felt, hit = True, False
                for i, seat in self._running(sim):
                    p = seat.player
                    if math.hypot(p.world_x - bomb.world_x, p.y - 25 - bomb.y) < HUNT_STRIKE_PX:
                        self.prey[i].shot(p, struck=True)
                        self.events.append(('shot', i, p.world_x, p.y))
                        hit = True
                if not hit:
                    self.miss(sim.enemy.world_x, sim.enemy.y)

    def _strike(self, sim, e):
        """The bomb, on the nearest runner ahead, where they will be when it lands."""
        heli = sim.heli_bomber
        ahead = [s.player for _, s in self._running(sim) if 0 < (s.player.world_x - e.world_x) * e.prowl.way < HUNT_SHOT_REACH]
        if heli is None or not heli.active or not ahead:
            return False
        p = min(ahead, key=lambda p: abs(p.world_x - e.world_x))
        heli._drop_bomb(p, sim.camera.x, sim.sound, sim.particles, sim.world.platforms)
        bomb = heli.bombs[-1]
        bomb.FALL_FRAMES, bomb.blast_radius = HUNT_STRIKE_FALL_FRAMES, HUNT_STRIKE_PX
        bomb.at = p
        return True


# ---- a round's marks, and the best -------------------------------------------------------------

RANKS = ('D', 'C', 'B', 'A', 'S', 'S+')
RANK_AT = (0, 10000, 25000, 48000, 72000, 105000)      # points on NORMAL with the pack the game starts with


def rank_marks(runners, level):
    """What each rank takes with this pack at this level: [(rank, points)], the lowest first."""
    share = DIFFICULTY[level]['score'] * (1.0 + 0.12 * (runners - HUNT_RUNNERS_DEFAULT))
    return [(rank, int(round(at * share, -2))) for rank, at in zip(RANKS, RANK_AT)]


def rank(points, runners, level):
    return [r for r, at in rank_marks(runners, level) if points >= at][-1]


def next_rank(points, runners, level):
    """(the next rank up, the points it takes), or None at the top."""
    return next(((r, at) for r, at in rank_marks(runners, level) if points < at), None)


def ways_made(catches):
    """How many of the catches were made each way."""
    return Counter(c.way for c in catches)


def _key(runners, level):
    return f"pack{runners}:{level}"             # the hunt before #60 scored otherwise, and kept its own


def best(stats, runners, level):
    """The best hunt of this pack at this level, or None: never hunted."""
    return (stats.get('hunt_best') or {}).get(_key(runners, level))


def record_best(stats, runners, level, points):
    """Keep *points* if it is the best of this pack at this level; True if it is a new best (a
    first hunt's best only when it scored)."""
    bests = stats.setdefault('hunt_best', {})
    before = bests.get(_key(runners, level))
    if before is None or points > before:
        bests[_key(runners, level)] = points
        return points > (before or 0)
    return False


assert HUNT_PACE < HUNT_POUNCE_PACE and HUNT_POUNCE_TELL_FRAMES > 0
assert set(HUNT_POINTS) == set(preys.KINDS) and prowls.MOVES[-1] == NIGHTMARE
