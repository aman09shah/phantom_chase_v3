"""Bots for versus: a runner or a Phantom played by the game, in a seat a person could have had
(Aman, 11 November: "the bot will play like a normal user and change role after round end").

A bot is a policy: given the run and its seat, the keys it holds this frame, the same keys a
person's device would give.  So the sim cannot tell a bot from a person, a bot takes its turn as
the Phantom like anyone, and a round with bots in it plays out the same every time from the same
seed: a bot reads only the run and a random stream of its own, never the clock or the world's
stream.

Difficulty is the bot's own (Aman: per bot): EASY, NORMAL, HARD.  It is how late a bot sees
what is coming, how far ahead it looks, how often it fumbles, and how much of its kit it uses.
"""

import random
from collections import deque

import pygame

from phantom_chase.tuning import (HUNT_DIVE_MARK_FRAMES, HUNT_STEALTH_SEEN_PX, BLASTER_BURST_HOLD_FRAMES, BLASTER_POINT_BLANK_PX, BLASTER_ROUND_GAP_FRAMES, DASH_CHAIN_FRAMES, DOWNDRAFT_FRAMES, SUPER_CHARGE, VERSUS_BLINK_COST, VERSUS_BLINK_TELL_FRAMES, VERSUS_EYE_SPEED,
                                  VERSUS_EDGE_PX, VERSUS_STRIKE_COST, VERSUS_STRIKE_RADIUS, VERSUS_STRIKE_TELL_FRAMES,
                                  VERSUS_EYE_MARGIN, VERSUS_WALL_COST, VERSUS_WALL_TELL_FRAMES)
from phantom_chase.screen import WIDTH

LEVELS = ('easy', 'normal', 'hard')
LEVEL_NAMES = {'easy': "EASY", 'normal': "NORMAL", 'hard': "HARD"}

JUMP, BACK, DASH, SHOOT, BOMB, CALL = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f,
                                       pygame.K_q, pygame.K_b)
WALL, STRIKE, BLINK = SHOOT, CALL, BOMB             # a Phantom's casts are on those buttons
EYE_LEFT, EYE_RIGHT, EYE_UP, EYE_DOWN = pygame.K_j, pygame.K_l, pygame.K_i, pygame.K_k
TAP, REST = 2, 2                    # frames a tapped key is held, and let go after it

# ---- what a runner bot is, by level -------------------------------------------------------------
RUNNER = {
    #          sees it late  looks ahead  misses a jump  uses its kit  dashes at  fires at  (px behind)
    'easy':   dict(reaction=24, lookahead=60, miss=0.3, kit=0.1, dash_at=110, shoot_at=200),
    'normal': dict(reaction=11, lookahead=100, miss=0.1, kit=0.5, dash_at=190, shoot_at=340),
    'hard':   dict(reaction=3, lookahead=160, miss=0.0, kit=1.0, dash_at=260, shoot_at=480),
}
# ---- and a Phantom bot ----------------------------------------------------------------------------
PHANTOM = {
    #          thinks every  pounces from-to (px)  casts (a think)  aims off by (px)  sprints from (px)
    #          and, left far behind, blinks back into it (a think)
    'easy':   dict(think=20, pounce=(80, 120), cast=0.08, aim=140, sprint_at=600, catch_up=0.15),
    'normal': dict(think=7, pounce=(60, 200), cast=0.2, aim=60, sprint_at=340, catch_up=0.5),
    'hard':   dict(think=2, pounce=(50, 250), cast=0.5, aim=12, sprint_at=260, catch_up=0.9),
}


class Held:
    """A frame's keys, as the sim reads them: indexable by key code."""
    __slots__ = ('_held',)

    def __init__(self, held=()):
        self._held = frozenset(held)

    def __getitem__(self, code):
        return code in self._held


class _Fingers:
    """Keys held for a while and taps: a tap is held TAP frames, then let go REST, so the sim sees
    each press as fresh."""

    def __init__(self):
        self.hold = {}
        self.rest = {}

    def tap(self, key, frames=TAP):
        if not self.hold.get(key) and not self.rest.get(key):
            self.hold[key] = frames

    def free(self, key):
        return not self.hold.get(key) and not self.rest.get(key)

    def held(self, also=()):
        out = set(also)
        for key in list(self.hold):
            if self.hold[key] > 0:
                out.add(key)
                self.hold[key] -= 1
                if not self.hold[key]:
                    self.rest[key] = REST
        for key in list(self.rest):
            if self.rest[key] > 0 and key not in out:
                self.rest[key] -= 1
        return out


# ---- what a runner can see ------------------------------------------------------------------------
HORIZON = 400.0


def _ground_under(platforms, x, y, below=900):
    return any(p.x <= x <= p.x + p.width and y - 1 <= p.y <= y + below for p in platforms)


def gap_ahead(p, platforms):
    """How far ahead the footing at the runner's height runs out (HORIZON: it does not)."""
    x = p.world_x
    tops = [r for r in platforms if r.x + r.width >= x and r.x <= x + HORIZON and p.y - 40 <= r.y <= p.y + 120]
    d = 20.0
    while d <= HORIZON:
        if not any(r.x <= x + d <= r.x + r.width for r in tops):
            return d
        d += 20.0
    return HORIZON


FLUSH = 6.0                         # a face this far behind the runner's front is one they are pressed on


def wall_ahead(p, platforms, obstacles):
    """How far ahead the nearest thing is that the runner's body would run into: 0 for one it is
    already pressed against, which the collision leaves a fraction of a pixel behind its front --
    unseen, a bot stood at a bulkhead's step with both its jumps until the screen left it."""
    front = p.world_x + p.width / 2
    top, bottom = p.y - p.height, p.y
    best = HORIZON
    rects = [pygame.Rect(int(r.x), int(r.y), int(r.width), int(r.height)) for r in platforms]
    rects += [o.get_rect() for o in obstacles if o.active and o.otype in ('barrier', 'hazard')]
    for r in rects:
        if front - FLUSH <= r.left <= front + HORIZON and r.bottom > top + 1 and r.top < bottom - 1:
            best = min(best, max(0.0, r.left - front))
    return best


def bulkhead_ahead(p, obstacles, within):
    """A bulkhead's step (a barrier Breakthrough smashes) at most *within* ahead, in the runner's way."""
    front = p.world_x + p.width / 2
    top, bottom = p.y - p.height, p.y
    for o in obstacles:
        if o.active and o.otype == 'barrier' and getattr(o, 'breakable', False):
            r = o.get_rect()
            if front - FLUSH <= r.left <= front + within and r.bottom > top + 1 and r.top < bottom - 1:
                return o
    return None


class RunnerBot:
    """A runner played by the game: jumps what is coming, runs from the Phantom, and uses the
    whole kit -- dash, blaster, double jump and hover, the trap, the Reversal -- and, against rivals,
    shoots one behind into the Phantom's way."""

    role = 'runner'
    EDGE_DANGER_PX = 140            # this near the left edge of a shared screen, it dashes clear...
    EDGE_LAST_PX = 50               # ...and this near, tired or not
    CAUGHT_PX = 90                  # the Phantom this close behind: the Reversal, if it is full
    SMASH_PX = 70                   # a bulkhead this near: Breakthrough
    DODGE_BASE, DODGE_KIT = 0.25, 0.6   # a cast it reads is dodged this often, and more with its kit
    VENT_BASE = 0.3                     # a vent that would turn on the Phantom is ridden this often, all of them with all its kit

    def __init__(self, level='normal', seed=0):
        self.level = level
        self.t = RUNNER[level]
        self.seed = seed
        self._rng = random.Random(f"runner:{level}:{seed}")
        self._fingers = _Fingers()
        self._seen = deque(maxlen=self.t['reaction'] + 1)
        self._blind = 0                     # frames it has missed what is coming
        self._trap_frames = 0
        self._reads = {}                    # a Phantom's cast seen: whether this bot dodges it
        self._vents = {}                    # a vent come to (by its x): whether this bot rides it
        self._frame = None

    def _look(self, sim, seat):
        p = seat.player
        world = sim.world
        phantoms = [e for e in sim.phantoms() if e.active] if hasattr(sim, 'phantoms') else [sim.enemy]
        behind = [p.world_x - e.world_x for e in phantoms if not self._unseen(p, e)]
        chaser = min((g for g in behind if g > -60), default=9999.0)
        return {'gap': gap_ahead(p, world.platforms), 'wall': wall_ahead(p, world.platforms, world.obstacles),
                'ground': p.on_ground, 'chaser': chaser}

    @staticmethod
    def _unseen(p, e):
        """A hunting Phantom in its stealth: nothing to run from until it is right there."""
        prowl = getattr(e, 'prowl', None)
        return prowl is not None and prowl.hidden(e) and abs(p.world_x - e.world_x) > HUNT_STEALTH_SEEN_PX

    SHOT_READ_PX = 260              # a hunting Phantom's shot this near is jumped, if it is read

    def __call__(self, sim, seat):
        if self._frame is not None and sim.frame < self._frame:
            self.__init__(self.level, self.seed)        # a new round: start afresh
        self._frame = sim.frame
        p, t, rng, fingers = seat.player, self.t, self._rng, self._fingers
        if p is None or seat.out:
            return Held()
        self._seen.append(self._look(sim, seat))
        seen = self._seen[0]                            # seen `reaction` frames late
        held = set()

        # a laser gate: hold back on its strip, which powers it down
        front = p.world_x + p.width / 2
        if any(gate.can_open and gate.in_zone(front) for gate in sim.world.lasers):
            held.add(BACK)

        # the street: jump what is coming, unless this is one it fumbles
        coming = min(seen['gap'], seen['wall'])
        if self._blind:
            self._blind -= 1
        elif p.on_ground and coming < t['lookahead']:
            if rng.random() < t['miss']:
                self._blind = 20
            else:
                fingers.tap(JUMP, 10)
        nothing_under = not _ground_under(sim.world.platforms, p.world_x, p.y)
        pressed_on = wall_ahead(p, sim.world.platforms, sim.world.obstacles) < 2
        if not p.on_ground and p.vy > 0 and nothing_under:
            if p.jumps_left > 0:
                fingers.tap(JUMP, 8)                    # the second jump, falling short
            elif getattr(p, 'jet_fuel', 0) > 0:
                held.add(JUMP)                          # and the hover after it
        elif not p.on_ground and pressed_on and p.vy > -2 and p.jumps_left > 0:
            fingers.tap(JUMP, 8)                        # the second jump, up a face it is pressed on

        # a bulkhead in the way: smashed with Breakthrough, as much as the kit is used
        if (getattr(p, 'breakthrough_cooldown', 1) <= 0 and p.breakthrough_timer <= 0
                and bulkhead_ahead(p, sim.world.obstacles, self.SMASH_PX) is not None
                and rng.random() < t['kit']):
            fingers.tap(CALL)

        # what the Phantom's player has cast: out of a strike's ring, away from a blink's outline
        # -- each read once: whether it is dodged is decided when it is first seen, not rolled
        # every frame, which made a NORMAL bot dodge all but 4 of 28 strikes
        for e in (sim.phantoms() if hasattr(sim, 'phantoms') else ()):
            for h in getattr(e, 'haunts', ()):
                key = (h['kind'], round(h['x']), round(h['y']))
                if key not in self._reads:
                    self._reads[key] = rng.random() < self.DODGE_BASE + self.DODGE_KIT * t['kit']
                if not self._reads[key]:
                    continue
                near = abs(h['x'] - p.world_x)
                soon = h['frames'] < 10 + t['reaction']
                if h['kind'] == 'strike' and near < VERSUS_STRIKE_RADIUS + 30 and soon:
                    fingers.tap(DASH)
                elif h['kind'] == 'blink' and 0 < h['x'] - p.world_x < 160 and soon:
                    fingers.tap(JUMP, 10)
            # a Phase Shift's mark ahead: read once like a cast, and held back short of.  Read from
            # a stream of its own, so a round without one plays out as it always did
            due = getattr(e, 'erupt_due', None)
            if due is not None:
                key = ('mark', round(e.erupt_x), 0)
                if key not in self._reads:
                    read = random.Random(f"mark:{self.level}:{self.seed}:{key[1]}").random()
                    self._reads[key] = read < self.DODGE_BASE + self.DODGE_KIT * t['kit']
                if self._reads[key] and e.erupt_x > p.world_x:
                    held.add(BACK)
            # a hunting Phantom's shot, coming along the street: jumped, if this bot reads it.  Its level
            # is the share it reads: EASY few, HARD most
            if getattr(e, 'prowl', None) is not None:
                for fb in e.fireballs:
                    away = (p.world_x - fb.x) * (1 if fb.vx > 0 else -1)
                    key = ('shot', getattr(fb, 'number', 0), 0)
                    if not fb.active or not 0 < away < self.SHOT_READ_PX or abs(fb.y - (p.y - p.height / 2)) > 40:
                        continue
                    if key not in self._reads:
                        read = random.Random(f"shot:{self.level}:{self.seed}:{key[1]}").random()
                        self._reads[key] = read < self.DODGE_KIT * t['kit']
                    if self._reads[key] and p.on_ground:
                        fingers.tap(JUMP, 10)
        if len(self._reads) > 64:
            self._reads.clear()

        # the Phantom, behind.  A dash taken within DASH_CHAIN_FRAMES of the last coming back is a
        # tired one that leaves the runner winded at 60% pace: the bots pressed it the moment it
        # was ready, every time, and wore themselves out until a shared screen left them behind.
        # So they wait for it to be fresh, as a player who knows it does -- unless it is now or never.
        gap = seen['chaser']

        # a vent: ridden out, it turns into a downdraft for DOWNDRAFT_FRAMES and slams the Phantom
        # following the runner up it -- which pays only with the Phantom close enough to be in the
        # column by then (at the runner's pace: within the column's width and that much running)
        # and on the screen, which is all it catches.  So with it that near a vent is ridden, as
        # much as the kit is used, and held until out of it.  Read once a vent, from a stream of
        # its own, so a run without one plays as it did
        body = p.get_rect()
        vent = next((v for v in sim.world.vents if not v.spent and body.colliderect(v.get_rect())), None)
        if vent is not None:
            x = round(vent.x)
            if x not in self._vents:
                reach = min(vent.width + DOWNDRAFT_FRAMES * max(1.0, p.vx), p.world_x - sim.camera.x)
                self._vents[x] = (0 < gap < reach and random.Random(f"vent:{self.level}:{self.seed}:{x}").random()
                                  < self.VENT_BASE + (1 - self.VENT_BASE) * t['kit'])
            if self._vents[x]:
                held.add(JUMP)

        dash_ready = p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0
        fresh = dash_ready and getattr(p, '_since_ready', DASH_CHAIN_FRAMES + 1) > DASH_CHAIN_FRAMES
        shot_ready = p.shot_ready
        if 0 < gap < t['dash_at'] and (fresh or (dash_ready and gap < self.CAUGHT_PX)) \
                and rng.random() < 0.1 + 0.3 * t['kit']:
            fingers.tap(DASH)
        # slipping off the back of a shared screen, which is out: the dash forward
        edge = p.world_x - sim.camera.x - VERSUS_EDGE_PX
        if getattr(sim, 'rules', None) is not None and (
                (fresh and edge < self.EDGE_DANGER_PX) or (dash_ready and edge < self.EDGE_LAST_PX)):
            fingers.tap(DASH)
        # the blaster stuns point blank or on a wind-up: one who knows the kit holds its charges for
        # that (and takes a counter at once), where a beginner fires whenever the Phantom is near.
        # With charges to spare on an earned moment it holds the key down for a burst, and a stun
        # the blaster already holds it stacks on with a charge, as far back as it fires
        chaser = getattr(sim, 'enemy', None)
        counter = getattr(chaser, 'winding_up', False)
        stacking = getattr(chaser, 'blast_stack', 0) > 0 and getattr(chaser, 'stunned', 0) > 0
        earned = counter or gap < BLASTER_POINT_BLANK_PX
        placed = t['kit'] < 0.5 or earned or stacking
        if 0 < gap < t['shoot_at'] and shot_ready and placed and rng.random() < (
                0.5 * t['kit'] if (counter or stacking) and t['kit'] >= 0.5 else 0.04 + 0.12 * t['kit']):
            burst = earned and t['kit'] >= 0.5 and p.charges > 1
            fingers.tap(SHOOT, BLASTER_BURST_HOLD_FRAMES + BLASTER_ROUND_GAP_FRAMES * (p.charges - 1) if burst else TAP)

        # the Reversal: started with the Phantom close behind; then it is run down -- a dash to
        # catch it up, a jump when it floats out of a runner's reach
        if getattr(p, 'can_super', False):
            if seat.hunt > 0:
                prey = [e for e in sim.phantoms() if e.active and e.fleeing > 0]
                if prey:
                    e = min(prey, key=lambda e: abs(e.world_x - p.world_x))
                    ahead = e.world_x - p.world_x
                    if ahead > 140 and fresh and rng.random() < 0.06 + 0.2 * t['kit']:
                        fingers.tap(DASH)
                    if 0 < ahead < 110 and e.y < p.y - p.height and p.on_ground and rng.random() < 0.3 + 0.7 * t['kit']:
                        fingers.tap(JUMP, 10)
            elif seat.super_charge >= SUPER_CHARGE and (
                    (0 < gap < 450 and rng.random() < 0.03 * t['kit'])
                    or (0 < gap < self.CAUGHT_PX and rng.random() < t['kit'])):   # about to be caught: now
                fingers.tap(BOMB)

        # the trap: hold back a moment and throw it, with the Phantom near
        if self._trap_frames:
            self._trap_frames -= 1
            held.add(BACK)
            if self._trap_frames == 2:
                fingers.tap(SHOOT)
        elif (getattr(p, 'can_trap', False) and seat.trap_charge is not None and seat.trap_charge.ready
              and p.on_ground and 0 < gap < 320 and rng.random() < 0.03 * t['kit']):
            self._trap_frames = 6

        # rivals: one close behind, with the Phantom further back, gets a shot (it fires backward)
        rules = getattr(sim, 'rules', None)
        if rules is not None and not getattr(rules, 'teammates', True) and shot_ready and gap > 350:
            for other in sim.runners:
                if other is not seat and 0 < p.world_x - other.player.world_x < 220 and rng.random() < 0.05 * t['kit']:
                    fingers.tap(SHOOT)
                    break
        return Held(fingers.held(held))


class PhantomBot:
    """A Phantom played by the game, with a person's Phantom's moves.  Its body goes on after the
    nearest runner, back when they are behind it, sprinting from far off, pouncing when it is
    close, jumping twice to reach them.  Its Eye it keeps ahead of them, where they will be when
    a cast lands, and casts what its Dread buys: a wall in their way, a strike on them, a blink
    to just ahead of them."""

    role = 'phantom'
    PLANS = (('wall', VERSUS_WALL_COST, VERSUS_WALL_TELL_FRAMES, 150, WALL),
             ('strike', VERSUS_STRIKE_COST, VERSUS_STRIKE_TELL_FRAMES, 0, STRIKE),
             ('blink', VERSUS_BLINK_COST, VERSUS_BLINK_TELL_FRAMES, 70, BLINK))
    FAR_PX = 480                    # this far behind the runner it is after, it wants to blink back in
    JUMP_NEAR_PX = 260              # it jumps up to a runner above it only from this near
    STRIKE_FROM_PX = 360            # nearer than this, a strike to slow them comes before a wall
    AIM_GIVE_UP = 90               # frames it will wait for a spot to aim at to come on screen
    FLEE_DODGE_PX = 130            # hunted: it jumps its hunter only once they are this close...
    FLEE_HOP_GAP = 90               # ...and not again for this many frames

    def __init__(self, level='normal', seed=0):
        self.level = level
        self.t = PHANTOM[level]
        self.seed = seed
        self._rng = random.Random(f"phantom:{level}:{seed}")
        self._fingers = _Fingers()
        self._think = 0
        self._sprint = False
        self._back = False
        self._plan = None                   # (kind, tell, lead px, key, aim error) it is lining up
        self._flee_hop = 0                  # hunted: frames before it will jump its hunter again
        self._aiming = 0                    # frames spent lining up the plan
        self._frame = None

    def __call__(self, sim, seat, body):
        if self._frame is not None and sim.frame < self._frame:
            self.__init__(self.level, self.seed)
        self._frame = sim.frame
        t, rng, fingers = self.t, self._rng, self._fingers
        runners = [s.player for s in sim.runners if s.player is not None]
        if body is None or not runners:
            return Held(fingers.held())
        target = min(runners, key=lambda q: abs(q.world_x - body.world_x))
        if body.fleeing > 0:
            # hunted, in a runner's Reversal: away from them at a sprint, and one late jump to dodge
            # a hunter right on it -- it jumped whenever they were within 170 px and bounced the
            # whole six seconds
            hunter = body.hunter
            self._flee_hop = max(0, self._flee_hop - 1)
            if (hunter is not None and 0 < body.world_x - hunter.world_x < self.FLEE_DODGE_PX and body.on_ground
                    and not self._flee_hop):
                fingers.tap(JUMP)
                self._flee_hop = self.FLEE_HOP_GAP
            self._plan = None
            return Held(fingers.held({DASH}))
        dx, dy = target.world_x - body.world_x, target.y - body.y
        if self._think > 0:
            self._think -= 1
        else:
            self._think = t['think']
            self._back = dx < -40
            self._sprint = dx > t['sprint_at']
            lo, hi = t['pounce']
            if (lo < dx < hi and abs(dy) < 50 and body.pounce_ready() and not target.invincible
                    and fingers.free(DASH)):
                fingers.tap(DASH)
            # up to a runner above it, only once it is near them: it jumped at every runner on a
            # ledge anywhere ahead, 40 times a round, and bounced along the street
            near = abs(dx) < self.JUMP_NEAR_PX
            if dy < -70 and body.on_ground and near:
                fingers.tap(JUMP)
            elif not body.on_ground and body.vy > 0 and dy < -40 and body.air_jumps > 0 and near:
                fingers.tap(JUMP)
            if self._plan is None and not body.stunned and not body.jammed:
                self._plan = self._choose(body, dx, rng, t)
        # the Eye: to where the runner will be when the cast lands, and cast once it is there
        also = set()
        if self._plan is not None:
            kind, tell, lead, key, error = self._plan
            cam = sim.camera.x
            want_x = target.world_x + target.vx * tell + lead + error - cam
            want_y = target.y - (target.height / 2 if kind == 'strike' else 0)
            ex, ey = body.eye
            reach = VERSUS_EYE_SPEED
            if want_x < ex - reach: also.add(EYE_LEFT)
            if want_x > ex + reach: also.add(EYE_RIGHT)
            if want_y < ey - reach: also.add(EYE_UP)
            if want_y > ey + reach: also.add(EYE_DOWN)
            # cast once the Eye is there.  A spot off the screen it waits on, and gives up after a
            # while: it cast wherever the Eye happened to be, and five strikes in six hit no one
            reachable = VERSUS_EYE_MARGIN < want_x < WIDTH - VERSUS_EYE_MARGIN
            self._aiming += 1
            if reachable and not also & {EYE_LEFT, EYE_RIGHT, EYE_UP, EYE_DOWN}:
                if fingers.free(key):
                    fingers.tap(key)
                self._plan = None
            elif self._aiming > self.AIM_GIVE_UP:
                self._plan = None
        if self._back:
            also.add(BACK)
        if self._sprint and fingers.free(DASH):
            also.add(DASH)
        return Held(fingers.held(also))

    def _choose(self, body, dx, rng, t):
        """What to line up this think, or None.  Left far behind -- held at the screen's edge,
        where it spent a third of every round out of the chase -- it blinks back in, and saves its
        Dread for that rather than spend it on walls it is too far back to use."""
        can_blink = body.dread >= VERSUS_BLINK_COST and body.blink_ready()
        if dx > self.FAR_PX:
            if can_blink and rng.random() < t['catch_up']:
                return self._plan_of('blink', rng, t)
            if body.blink_ready():
                return None                                 # saving up for it
        if rng.random() >= t['cast']:
            return None
        # By how far off it is, as a player plays it: in reach of a strike, the strike, which slows
        # them for the pounce; further, a wall in their way to make up the ground; a blink once
        # it is far enough to be worth one.  It picked one of the three at random.
        if dx <= 0:
            return None
        order = ('strike', 'wall') if dx < self.STRIKE_FROM_PX else ('wall', 'strike')
        if can_blink and dx > 260:
            order = ('blink',) + order
        for kind in order:
            cost = next(p[1] for p in self.PLANS if p[0] == kind)
            if body.dread >= cost:
                return self._plan_of(kind, rng, t)
        return None

    def _plan_of(self, kind, rng, t):
        _, _, tell, lead, key = next(p for p in self.PLANS if p[0] == kind)
        self._aiming = 0
        return (kind, tell, lead, key, rng.uniform(-t['aim'], t['aim']))


PROWLER = {
    #          thinks every  misses a jump  pounces from up to (px)  uses a move that would help (a think)
    'easy':   dict(think=24, miss=0.35, pounce=230, use=0.05),
    'normal': dict(think=10, miss=0.12, pounce=170, use=0.25),
    'hard':   dict(think=3, miss=0.0, pounce=135, use=0.9),
}


class ProwlerBot:
    """The hunt's Phantom played by the game: what measures whether playing it better catches more
    (tools and tests; in the hunt itself a person plays it).  It reads the run as a player sees it:
    jumps what the street puts in its way, and uses each move where it would pay."""

    role = 'phantom'

    def __init__(self, level='normal', seed=0):
        self.level, self.seed, self.t = level, seed, PROWLER[level]
        self._rng = random.Random(f"prowler:{level}:{seed}")
        self._fingers = _Fingers()
        self._think = self._blind = 0
        self._met = False                   # what is ahead has been judged once: jumped or fumbled

    def __call__(self, sim, seat, body):
        t, rng, fingers, e = self.t, self._rng, self._fingers, body
        ahead = [s.player for s in sim.runners if s.player.world_x > e.world_x - 20]
        held = set()
        if e.phase_shift_active:
            # under the street until it is ahead of one by what they run while it comes up
            due = any(-15 < e.world_x - (q.world_x + q.vx * (HUNT_DIVE_MARK_FRAMES + 3)) < 60 for q in ahead)
            if e.prowl.diving and not (due and (self.level != 'easy' or rng.random() < 0.3)):
                held.add(BOMB)
            return Held(fingers.held(held))
        spikes = min((o.get_rect().left - e.world_x for o in sim.world.obstacles
                      if o.active and o.otype == 'hazard' and o.get_rect().right > e.world_x), default=HORIZON)
        spikes = min([spikes] + [f.left - e.world_x for f in sim.rubble if f.armed and f.right > e.world_x])
        coming = min(gap_ahead(e, sim.world.platforms), wall_ahead(e, sim.world.platforms, sim.world.obstacles),
                     spikes)
        near = 40 + 7 * abs(e.vx)
        if self._blind:
            self._blind -= 1
        elif coming < near and e.on_ground:
            if rng.random() < t['miss']:
                self._blind = 30
            else:
                fingers.tap(JUMP)
        elif not e.on_ground and e.vy > 2 and e.air_jumps and coming < 30:
            fingers.tap(JUMP)
        if self._think:
            self._think -= 1
        elif ahead:
            self._think = t['think']
            q = min(ahead, key=lambda q: q.world_x)
            gap, level = q.world_x - e.world_x, abs(q.y - e.y) < 60
            clear = coming > min(gap, 200)
            ready = lambda move: e.prowl.ready(e, move)
            if 30 < gap < t['pounce'] and level and clear and ready('pounce'):
                fingers.tap(DASH)
            elif rng.random() < t['use']:
                if gap > 300 and ready('rage'):
                    fingers.tap(CALL)
                elif 60 < gap < 260 and ready('dive') and e.current_ability is None:
                    fingers.tap(BOMB, 4)
                elif 90 < gap < 600 and level and clear and ready('shot'):
                    fingers.tap(SHOOT)
                elif gap < 260 and ready('stealth') and e.current_ability is None:
                    fingers.tap(EYE_DOWN)
        return Held(fingers.held(held))


def make(role, level, seed):
    """A bot for *role* ('runner' or 'phantom') at *level*."""
    return (RunnerBot if role == 'runner' else PhantomBot)(level, seed)
