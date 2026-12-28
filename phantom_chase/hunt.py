"""The HUNT: the normal chase from the other side (CHECKLIST #64).  You are the Phantom and one droid
runs from you, on the same street, by the same rules.

Your body is the chase's own Phantom (ChaserEnemy) and the droid is the chase's own runner (Player):
the same speeds, jumps, catches, stuns and tricks.  Nothing here writes either one's speed.  With
nothing held you chase flat out and settle a little way behind it, as the Rookie does; to land a hit
you have to close the rest yourself:

    DASH    the droid's dash, on your side: as long, as fast, and as long to come back.  Coil first,
            and a droid that reads it dashes out of it (a perfect dash staggers you)
    SHOOT   the Phantom's shot, with its charge
    TRICK   the Phantom's tricks, in the order it uses them in the chase: STEALTH, RAGE, PHASE SHIFT
    JUMP, HOLDBACK  as the droid has them

A hit takes a pip and throws you back, as in the chase.  Its last pip is a TAKEDOWN: time back on the
clock, your moves back, and the next droid, which plays better and carries one thing more -- never
one that runs faster.  The hunt is over when the clock is.

The droid is played by a bot holding a person's keys (HuntBot): it can do nothing a player cannot.
"""

import pygame

from phantom_chase import bots
from phantom_chase.tuning import (DASH_DURATION, DASH_SPEED_MULT, DIFFICULTY, HUNT_CATCH_STUN_FRAMES, HUNT_CLOCK_S, HUNT_COIL_FRAMES, HUNT_FIRES_S,
                                  HUNT_DASH_COOLDOWN, HUNT_DROID_AT, HUNT_DROIDS, HUNT_FIRST_DROID, HUNT_HIT_S,
                                  HUNT_MISS_FRAMES, HUNT_NEXT_PX, HUNT_PANIC_PX, HUNT_PIPS, HUNT_RANKS,
                                  HUNT_REACT_FRAMES, HUNT_READ_PX, HUNT_SPRINT_MULT, HUNT_STUN_SHARE, HUNT_TAKEDOWN_MIN_S, HUNT_TAKEDOWN_S, HUNT_TAKEDOWN_STEP_S,
                                  HUNT_TRICK_FRAMES, HUNT_YOU_AT, PHANTOM_SHOT_COOLDOWN, PHASE_SHIFT_FROM_LEVEL,
                                  VERSUS_PHANTOM_AIR_JUMPS)

FPS = 60
SHOOT_KEY, TRICK_KEY = pygame.K_f, pygame.K_q
HIT, TAKEDOWN, NEXT = 'hit', 'takedown', 'next'
YOURS = ('phantom', 'phantom_shot')         # what hurt it, when it was you


class HuntPad:
    """What you ask of the Phantom this frame, on the keys a runner plays with."""
    __slots__ = ('back', 'dash', 'jump', 'shoot', 'trick')
    eye, wall, strike, blink = (0, 0), False, False, False      # it has no Eye: its moves are its body's

    def __init__(self, back=False, jump=False, dash=False, shoot=False, trick=False):
        self.back, self.jump, self.dash, self.shoot, self.trick = back, jump, dash, shoot, trick

    @classmethod
    def read(cls, keys, before=None):
        def held(k, codes):
            return k is not None and any(k[c] for c in codes)

        def pressed(*codes):
            return held(keys, codes) and not held(before, codes)
        return cls(held(keys, (pygame.K_LEFT,)), pressed(pygame.K_SPACE, pygame.K_UP),
                   pressed(pygame.K_LSHIFT, pygame.K_RSHIFT), pressed(SHOOT_KEY), pressed(TRICK_KEY))

    def drive(self, e, street):
        """One frame of *e* on these keys; *street* is the street's pace, which HOLDBACK drops to, as the
        droid's does.  Everything it runs at is the chase's own (ChaserEnemy._apply)."""
        e.current_action = 'pilot'
        if e.on_ground:
            e.air_jumps = VERSUS_PHANTOM_AIR_JUMPS
        if self.dash and dash_ready(e):
            e.pounce_tell = HUNT_COIL_FRAMES
            e.pounce_cooldown = HUNT_DASH_COOLDOWN      # from the press: spoiled, it is still spent
        if e.pouncing:
            e.pouncing -= 1
            e.vx = e.target_vx = e.facing * street * DASH_SPEED_MULT
            e.vy = min(0.0, e.vy)
            if not e.pouncing:
                e.getup = max(e.getup, HUNT_MISS_FRAMES)    # it met no one: out of breath, as a tired dash is
        else:
            e._apply('sprint')
            if self.back:
                e.target_vx = max(-street, min(street, e.target_vx))
            if e.getup > 0:
                e.target_vx *= e._getup_pace()
            if e.pounce_tell:
                e.pounce_tell -= 1
                if not e.pounce_tell:
                    e.pouncing = DASH_DURATION
        e._pilot_jump(self)
        if self.shoot and shot_ready(e):
            e._charge_shot(PHANTOM_SHOT_COOLDOWN)
        if self.trick and trick_ready(e):
            e.ability_cycle_timer = 0
            e.telegraph = e.tell_started = e._next_trick(PHASE_SHIFT_FROM_LEVEL + 1, None)
            e.telegraph_timer = e.tell_frames


# ---- your moves: whether each is ready, and how far back it is ----------------------------------
def dash_ready(e):
    return e.pounce_ready() and e.telegraph is None and not e.phase_shift_active and e.stunned <= 0


def shot_ready(e):
    return e.fireball_cooldown <= 0 and not e.shot_charge and e.telegraph is None and e.stunned <= 0 and not e.jammed


def trick_ready(e):
    return (e.ability_cycle_timer >= HUNT_TRICK_FRAMES and e.ability_cooldown <= 0 and e.current_ability is None
            and e.telegraph is None and e.stunned <= 0 and not e.jammed)


def next_trick(e):
    """The trick it is doing or winding up to, or the one TRICK does next."""
    return e.current_ability or e.telegraph or e.ABILITY_CYCLE[e.ability_cycle_index % len(e.ABILITY_CYCLE)]


def charges(e):
    """How far back each move is, 0 to 1: {'dash', 'shoot', 'trick'}."""
    trick = min(e.ability_cycle_timer / HUNT_TRICK_FRAMES, 1.0 - min(1.0, e.ability_cooldown / HUNT_TRICK_FRAMES))
    return {'dash': 1.0 - min(1.0, e.pounce_cooldown / HUNT_DASH_COOLDOWN),
            'shoot': 1.0 - min(1.0, e.fireball_cooldown / PHANTOM_SHOT_COOLDOWN),
            'trick': 0.0 if e.current_ability or e.telegraph else max(0.0, trick)}


def refill(e):
    e.pounce_cooldown = e.fireball_cooldown = e.ability_cooldown = 0
    e.ability_cycle_timer = HUNT_TRICK_FRAMES


# ---- the droid -------------------------------------------------------------------------------------
class HuntBot(bots.RunnerBot):
    """The droid's player: versus's runner bot, with a person's hands.  It keeps its dash and its blaster
    for when they matter, and gives each thing you do one answer, read or not once (as often as it uses
    its kit) and no sooner than a person could (HUNT_REACT_FRAMES):

        your dash               it dashes out of it
        a trick, or a charge    it dashes, or shoots you out of the wind-up as a counter

    Between them it fires now and then, and dashes clear once you are right on it.  Versus's bot may
    fire on any frame: from the second droid on, that stopped every dash 3 to 5 frames after its coil
    began.  In STEALTH it cannot see you."""

    def __init__(self, level='normal', seed=0):
        super().__init__(level, seed)
        self.t = dict(self.t)
        self.reach = self.t['shoot_at']
        self._tell = None               # [frames since what you are doing began, whether it reads it]
        self._fire = 0                  # frames left in which it means to shoot

    def _look(self, sim, seat):
        seen = super()._look(sim, seat)
        if sim.enemy.current_ability == 'stealth':
            seen['chaser'] = 9999.0
        return seen

    def __call__(self, sim, seat):
        e, p, t = sim.enemy, seat.player, self.t
        dash = e.pounce_tell > 0 or e.pouncing > 0
        if dash or e.telegraph or e.shot_charge:
            if self._tell is None:
                self._tell = [0, self._rng.random() < 0.15 + 0.75 * t['kit']]
            self._tell[0] += 1
        else:
            self._tell = None
        near = 0 < p.world_x - e.world_x < HUNT_READ_PX
        reads = (near and self._tell is not None and self._tell[1] and self._tell[0] >= HUNT_REACT_FRAMES[self.level]
                 and e.current_ability != 'stealth')
        if reads and p.can_dash and p.dash_cooldown <= 0:
            self._fingers.tap(bots.DASH)
        elif reads and not dash:
            self._fire = 2
        elif self._rng.random() < t['kit'] / (HUNT_FIRES_S * FPS):
            self._fire = 20
        t['dash_at'] = HUNT_PANIC_PX if not dash else 0
        t['shoot_at'] = self.reach if self._fire and not dash else 0
        self._fire = max(0, self._fire - 1)
        return super().__call__(sim, seat)


def droid(n, level):
    """The *n*th droid of a hunt at *level* (0 the first): {'new', 'plays', 'kit', 'pips'}."""
    return HUNT_DROIDS[min(len(HUNT_DROIDS) - 1, HUNT_FIRST_DROID[level] + n)]


def takedown_s(n):
    """The seconds the *n*th takedown (1 the first) gives back: a little less each time, so a hunt ends."""
    return max(HUNT_TAKEDOWN_MIN_S, HUNT_TAKEDOWN_S - HUNT_TAKEDOWN_STEP_S * (n - 1))


class HuntRules:
    """A hunt's rules, stepped inside SimCore (sim.rules) as versus's are."""
    pad = HuntPad

    def __init__(self, level='normal', seed=0):
        self.level, self.seed = level, seed
        self.left = round(HUNT_CLOCK_S * FPS)       # frames on the clock
        self.frames = 0
        self.droids = 0                             # taken down
        self.hits = 0                               # landed by you
        self.dodged = 0                             # times its perfect dash left you staggering
        self.events = []
        self.over = None
        self.bot = None
        self.health = HUNT_PIPS

    # ---- the droid in front of you -----------------------------------------------------------
    @property
    def kind(self):
        return droid(self.droids, self.level)

    def open(self, sim):
        """The first droid, where a chase begins: just in front of you."""
        e = sim.enemy
        e.sprint_mult, e.stun_scale, e.catch_stun = HUNT_SPRINT_MULT, HUNT_STUN_SHARE, HUNT_CATCH_STUN_FRAMES
        self._bring(sim, sim.enemy.world_x + HUNT_NEXT_PX)
        self.events = []

    def _bring(self, sim, x):
        """The next droid, fresh, at *x* or the first street after it, running."""
        kind, seat = self.kind, sim.seats[1]
        seat.owned_abilities = dict(kind['kit'])
        was, sim.seat = sim.seat, seat
        sim._reset_seat()
        sim._build_runner(x)
        p = seat.player
        if sim._ground_under(x, p.y) is None:
            sim.respawn_past_gap()
        top = sim._ground_under(p.world_x, p.y)
        if top is not None:
            p.y, p.vy, p.on_ground = float(top), 0.0, True
        p.distance = p.world_x - 300.0
        p.health = p.max_health = self.health = kind['pips']
        p.invincible = FPS                      # a moment to see it before it can be hit
        sim.seat = was
        self.bot = HuntBot(kind['plays'], f"{self.seed}:{self.droids}")
        self.events.append((NEXT, self.droids))

    def keys(self, sim):
        """The keys the droid holds this frame."""
        return self.bot(sim, sim.seats[1])

    # ---- each step ------------------------------------------------------------------------------
    def look(self, sim):
        """The camera: on the droid, as in a chase, further right to leave you room behind it -- but
        never so far on that you are off the screen."""
        x = min(sim.player.world_x - HUNT_DROID_AT, sim.enemy.world_x - HUNT_YOU_AT)
        return x + HUNT_DROID_AT, HUNT_DROID_AT

    def before(self, sim):
        self.events = []
        if self.bot is None:
            self.open(sim)

    def after(self, sim, events):
        self.frames += 1
        self.left -= 1
        sim.camera.x = max(0.0, sim.camera.x)
        e, p = sim.enemy, sim.seats[1].player
        e.announce_timer = 0                        # the banner that warns a runner: you know what you did
        self.dodged += events[sim.seats[1]]['perfect']
        if p.health < self.health:
            yours = p.last_hurt_by in YOURS
            self.health = p.health
            if yours:
                self.hits += 1
                self.left += round(HUNT_HIT_S * FPS)
            if p.last_hurt_by == 'phantom':
                e.pouncing = e.pounce_tell = e.getup = 0        # the dash found it: no breath lost
            if p.health <= 0:
                self._takedown(sim, e, p, yours)
            else:
                self.events.append((HIT, p.last_hurt_by, p.world_x, p.y, p.health))
        self.health = p.health if p.health > 0 else self.health
        if self.left <= 0:
            self.left, self.over = 0, 'time'

    def _takedown(self, sim, e, p, yours):
        """Its last pip: time back, your moves back, and the next one ahead."""
        self.droids += 1
        given = takedown_s(self.droids)
        self.left += round(given * FPS)
        self.events.append((TAKEDOWN, p.last_hurt_by, p.world_x, p.y, given))
        sim.sound.play('explosion')
        e.interrupt()
        e.stunned = e.knockback = e.getup = e.jammed = 0        # nothing holds you from the next chase
        refill(e)
        self._bring(sim, max(p.world_x, e.world_x) + HUNT_NEXT_PX)


# ---- how good it was ----------------------------------------------------------------------------------
def rank(droids):
    """D to S, for the droids taken down."""
    return next(name for need, name in reversed(HUNT_RANKS) if droids >= need)


def next_rank(droids):
    """(its letter, the droids it takes) of the next rank up, or None at the top."""
    return next(((name, need) for need, name in HUNT_RANKS if need > droids), None)


def best(stats, level):
    """The best hunt at this level, (droids, hits), or None: never hunted."""
    found = (stats.get('hunt_droids') or {}).get(level)
    return tuple(found) if found else None


def record_best(stats, level, droids, hits):
    """Keep it if it is the best at this level -- the droids, then the hits; True if it is a new best."""
    before = best(stats, level)
    if (droids, hits) <= (before or (0, 0)):
        return False
    stats.setdefault('hunt_droids', {})[level] = [droids, hits]
    return True


assert set(HUNT_FIRST_DROID) == set(DIFFICULTY)
assert all(k['plays'] in bots.LEVELS for k in HUNT_DROIDS)
