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

from phantom_chase.tuning import (SUPER_CHARGE, VERSUS_BLINK_COST, VERSUS_BLINK_TELL_FRAMES, VERSUS_EYE_SPEED,
                                  VERSUS_STRIKE_COST, VERSUS_STRIKE_RADIUS, VERSUS_STRIKE_TELL_FRAMES,
                                  VERSUS_WALL_COST, VERSUS_WALL_TELL_FRAMES)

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
    'easy':   dict(think=20, pounce=(80, 120), cast=0.08, aim=140, sprint_at=600),
    'normal': dict(think=7, pounce=(60, 200), cast=0.2, aim=60, sprint_at=340),
    'hard':   dict(think=2, pounce=(50, 250), cast=0.5, aim=12, sprint_at=260),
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


def wall_ahead(p, platforms, obstacles):
    """How far ahead the nearest thing is that the runner's body would run into."""
    front = p.world_x + p.width / 2
    top, bottom = p.y - p.height, p.y
    best = HORIZON
    rects = [pygame.Rect(int(r.x), int(r.y), int(r.width), int(r.height)) for r in platforms]
    rects += [o.get_rect() for o in obstacles if o.active and o.otype in ('barrier', 'hazard')]
    for r in rects:
        if front <= r.left <= front + HORIZON and r.bottom > top + 1 and r.top < bottom - 1:
            best = min(best, r.left - front)
    return best


class RunnerBot:
    """A runner played by the game: jumps what is coming, runs from the Phantom, and uses the
    whole kit -- dash, blaster, double jump and hover, the trap, the Reversal -- and, against rivals,
    shoots one behind into the Phantom's way."""

    role = 'runner'

    def __init__(self, level='normal', seed=0):
        self.level = level
        self.t = RUNNER[level]
        self.seed = seed
        self._rng = random.Random(f"runner:{level}:{seed}")
        self._fingers = _Fingers()
        self._seen = deque(maxlen=self.t['reaction'] + 1)
        self._blind = 0                     # frames it has missed what is coming
        self._bomb_wait = 0
        self._trap_frames = 0
        self._frame = None

    def _look(self, sim, seat):
        p = seat.player
        world = sim.world
        phantoms = [e for e in sim.phantoms() if e.active] if hasattr(sim, 'phantoms') else [sim.enemy]
        behind = [p.world_x - e.world_x for e in phantoms]
        chaser = min((g for g in behind if g > -60), default=9999.0)
        return {'gap': gap_ahead(p, world.platforms), 'wall': wall_ahead(p, world.platforms, world.obstacles),
                'ground': p.on_ground, 'chaser': chaser}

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
        if not p.on_ground and p.vy > 0 and nothing_under:
            if p.jumps_left > 0:
                fingers.tap(JUMP, 8)                    # the second jump, falling short
            elif getattr(p, 'jet_fuel', 0) > 0:
                held.add(JUMP)                          # and the hover after it

        # what the Phantom's player has cast: out of a strike's ring, away from a blink's outline
        for e in (sim.phantoms() if hasattr(sim, 'phantoms') else ()):
            for h in getattr(e, 'haunts', ()):
                near = abs(h['x'] - p.world_x)
                soon = h['frames'] < 10 + t['reaction']
                if h['kind'] == 'strike' and near < VERSUS_STRIKE_RADIUS + 30 and soon and rng.random() < t['kit']:
                    fingers.tap(DASH)
                elif h['kind'] == 'blink' and 0 < h['x'] - p.world_x < 160 and soon and rng.random() < t['kit']:
                    fingers.tap(JUMP, 10)

        # the Phantom, behind
        gap = seen['chaser']
        dash_ready = p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0
        shot_ready = p.can_shoot and p.fireball_cooldown == 0
        if 0 < gap < t['dash_at'] and dash_ready and rng.random() < 0.1 + 0.3 * t['kit']:
            fingers.tap(DASH)
        if 0 < gap < t['shoot_at'] and shot_ready and rng.random() < 0.04 + 0.12 * t['kit']:
            fingers.tap(SHOOT)

        # the Reversal: started with the Phantom close behind; then it is run down -- a dash to
        # catch it up, a jump when it floats out of a runner's reach
        if getattr(p, 'can_super', False):
            if seat.hunt > 0:
                prey = [e for e in sim.phantoms() if e.active and e.fleeing > 0]
                if prey:
                    e = min(prey, key=lambda e: abs(e.world_x - p.world_x))
                    ahead = e.world_x - p.world_x
                    if ahead > 140 and dash_ready and rng.random() < 0.06 + 0.2 * t['kit']:
                        fingers.tap(DASH)
                    if 0 < ahead < 110 and e.y < p.y - p.height and p.on_ground and rng.random() < 0.3 + 0.7 * t['kit']:
                        fingers.tap(JUMP, 10)
            elif (seat.super_charge >= SUPER_CHARGE and 0 < gap < 450
                    and rng.random() < 0.03 * t['kit']):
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
    FLEE_DODGE_PX = 130             # hunted: it jumps its hunter only once they are this close...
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
            if dy < -70 and body.on_ground:
                fingers.tap(JUMP)
            elif not body.on_ground and body.vy > 0 and dy < -40 and body.air_jumps > 0:
                fingers.tap(JUMP)
            if self._plan is None and not body.stunned and not body.jammed and rng.random() < t['cast']:
                can = [p for p in self.PLANS if body.dread >= p[1] and (p[0] != 'blink' or (body.blink_ready() and dx > 260))]
                if can:
                    kind, _, tell, lead, key = rng.choice(can)
                    self._plan = (kind, tell, lead, key, rng.uniform(-t['aim'], t['aim']))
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
            if not also & {EYE_LEFT, EYE_RIGHT, EYE_UP, EYE_DOWN} or not (0 < want_x < 1280):
                if fingers.free(key):
                    fingers.tap(key)
                self._plan = None
        if self._back:
            also.add(BACK)
        if self._sprint and fingers.free(DASH):
            also.add(DASH)
        return Held(fingers.held(also))


def make(role, level, seed):
    """A bot for *role* ('runner' or 'phantom') at *level*."""
    return (RunnerBot if role == 'runner' else PhantomBot)(level, seed)
