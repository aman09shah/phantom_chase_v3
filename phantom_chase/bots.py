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

from phantom_chase import hands
from phantom_chase.hands import FLUSH, gap_ahead, ground_under, wall_ahead
from phantom_chase.tuning import (BLASTER_BURST_HOLD_FRAMES, BLASTER_POINT_BLANK_PX, BLASTER_ROUND_GAP_FRAMES, DASH_CHAIN_FRAMES,
                                  DOWNDRAFT_FRAMES, HUNT_DASH_REACH_PX, HUNT_RISE_FRAMES, HUNT_SHOT_CUE_PX, SUPER_CHARGE, VERSUS_EDGE_PX)

LEVELS = ('easy', 'normal', 'hard')
LEVEL_NAMES = {'easy': "EASY", 'normal': "NORMAL", 'hard': "HARD"}

JUMP, BACK, DASH, SHOOT, BOMB, CALL = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f,
                                       pygame.K_q, pygame.K_b)
KEY = {move: codes[0] for move, codes in hands.KEYS.items()}        # a Phantom's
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
    #          sees them late  between tricks  dashes at one who can dash clear (a frame)  the tricks it knows
    'easy':   dict(reaction=26, think=420, rash=0.02, knows=('rage', 'stealth')),
    'normal': dict(reaction=14, think=200, rash=0.005, knows=('rage', 'stealth', 'phase_shift', 'split')),
    'hard':   dict(reaction=7, think=70, rash=0.0, knows=('rage', 'stealth', 'phase_shift', 'split', 'ambush')),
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


# ---- what a runner can see (and hands.py: gap_ahead, wall_ahead) ----------------------------------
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
    DODGE_BASE, DODGE_KIT = 0.25, 0.6   # a mark it reads is dodged this often, and more with its kit
    TRAP_CHANCE = 0.03                  # a trap in hand is thrown this often a frame, with all its kit
    LOAD_BASE, LOAD_DASH_PX = 0.3, 70   # a lit crate is dropped this often, as with vents; its cord dashed through from this near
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
        self._reads = {}                    # a Phase Shift's mark seen: whether this bot dodges it
        self._loads = {}                    # a crate come to: (whether this bot drops it, the frame it is ready to)
        self._vents = {}                    # a vent come to (by its x): whether this bot rides it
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
        nothing_under = not ground_under(sim.world.platforms, p.world_x, p.y)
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

        for e in (sim.phantoms() if hasattr(sim, 'phantoms') else ()):
            # a Phase Shift's mark ahead: held back short of.  Read once -- whether it is dodged is decided
            # as it is first seen -- and from a stream of its own, so a round without one plays out as it did
            due = getattr(e, 'erupt_due', None)
            if due is not None:
                key = ('mark', round(e.erupt_x), 0)
                if key not in self._reads:
                    read = random.Random(f"mark:{self.level}:{self.seed}:{key[1]}").random()
                    self._reads[key] = read < self.DODGE_BASE + self.DODGE_KIT * t['kit']
                if self._reads[key] and e.erupt_x > p.world_x:
                    held.add(BACK)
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

        # a crate whose cord is lit: shot, or dashed through just short of it.  Read once a crate, from a stream of its
        # own, as the vents are; how late it acts is its own reaction
        for ld in sim.world.loads:
            if ld.fell is not None or not ld.ripe or abs(ld.x - p.world_x) > 400:
                continue
            x = round(ld.x)
            if x not in self._loads:
                self._loads[x] = (random.Random(f"load:{self.level}:{self.seed}:{x}").random() < self.LOAD_BASE + (1 - self.LOAD_BASE) * t['kit'],
                                  sim.frame + t['reaction'])
            takes, since = self._loads[x]
            if takes and sim.frame >= since:
                if p.world_x > ld.x and shot_ready:
                    fingers.tap(SHOOT)
                elif 0 <= ld.x - p.world_x < self.LOAD_DASH_PX and dash_ready:
                    fingers.tap(DASH)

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
              and p.on_ground and 0 < gap < 320 and rng.random() < self.TRAP_CHANCE * t['kit']):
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
    """A Phantom played by the game, on a person's keys (hands.py).  It goes for the nearest runner as a good player
    of the HUNT does: DASH once their own is spent or they cannot see it, SHOOT from too near for them to see the
    shot, the trick for the moment, and up under them out of a PHASE SHIFT.  What is in its way it jumps, and on a
    laser gate's strip it holds back.  Its level is how late it sees them, how long it thinks between moves, and
    which of its moves it knows."""

    role = 'phantom'
    JUMP_AT_PX, EDGE_AT_PX = 80, 60     # a wall, and a pit, this near: it jumps
    FLEE_PX = 130                       # hunted, a runner this near behind: it dashes away

    def __init__(self, level='normal', seed=0):
        self.level, self.seed = level, seed
        self.t = PHANTOM[level]
        self._rng = random.Random(f"phantom:{level}:{seed}")
        self._fingers = _Fingers()
        self._seen = deque(maxlen=self.t['reaction'] + 1)
        self._after = None                  # the runner it is after: what it saw of another is no use
        self._wait = 0                      # frames before its next trick
        self._frame = None

    def __call__(self, sim, seat, body):
        if self._frame is not None and sim.frame < self._frame:
            self.__init__(self.level, self.seed)
        self._frame = sim.frame
        t, tap, runners, e = self.t, self._fingers.tap, sim.runners, body
        if e is None or not runners:
            return Held(self._fingers.held())
        p = min((s.player for s in runners), key=lambda q: abs(q.world_x - e.world_x))
        if p is not self._after:
            self._after = p
            self._seen.clear()
        self._seen.append((p.world_x - e.world_x, e.y - p.y, hands.dash_lit(p), p.invincible > t['reaction'], hands.under(e, p)))
        gap, up, its_dash, blinking, beneath = self._seen[0]        # seen `reaction` frames late
        world, also = sim.world, set()
        coming, edge = wall_ahead(e, world.platforms, world.obstacles), gap_ahead(e, world.platforms)
        rubble = any(f.armed and 0 < f.left - e.world_x < self.JUMP_AT_PX for f in sim.rubble)
        if e.on_ground and (coming < self.JUMP_AT_PX or edge < self.EDGE_AT_PX or rubble):
            tap(JUMP, 14)                           # held, for the height of it
        elif e.vy > 0 and e.air_jumps and coming < 40:
            tap(JUMP, 14)                           # short of the top: once more, in the air
        if any(g.can_open and g.in_zone(e.world_x + e.width / 2) for g in world.lasers):
            also.add(BACK)
        self._wait = max(0, self._wait - 1)
        if e.buried:
            if e.rise is None:
                ahead = p.world_x - e.world_x + (p.running_speed() - e.vx) * HUNT_RISE_FRAMES
                if beneath and not blinking:
                    tap(KEY['phase_shift'])
                elif ahead < 0:
                    also.add(BACK)                  # past them: hung back
            return Held(self._fingers.held(also))
        if e.fleeing > 0:
            if gap > -self.FLEE_PX:
                tap(KEY['dash'])                    # their Reversal: away from it
        elif e.ambushing:
            if up > 20 and -170 < gap < 0 and e.on_ground:
                tap(JUMP, 10)                       # they jump it: up with them
        elif not e.pouncing and not e.telegraph and not blinking and gap > 0:
            self._strike(e, p, gap, up, its_dash, tap)
        return Held(self._fingers.held(also))

    def _strike(self, e, p, gap, up, its_dash, tap):
        """Something to do to the runner it is after, *gap* ahead."""
        t, rng = self.t, self._rng
        level = abs(up) < 50
        if level and 30 < gap < HUNT_DASH_REACH_PX and (not its_dash or hands.unseen(e) or rng.random() < t['rash']):
            tap(KEY['dash'])
        elif level and 30 < gap < HUNT_SHOT_CUE_PX:
            tap(KEY['shoot'])
        if self._wait:
            return
        order = (('rage', 'split', 'phase_shift', 'stealth') if gap > 300 else ('stealth', 'split', 'rage') if its_dash
                 else ('ambush', 'phase_shift', 'rage'))
        move = next((m for m in order if m in t['knows'] and hands.ready(e, m)), None)
        if move is not None:
            tap(KEY[move])
            self._wait = round(t['think'] * rng.uniform(0.6, 1.4))


def make(role, level, seed):
    """A bot for *role* ('runner' or 'phantom') at *level*."""
    return (RunnerBot if role == 'runner' else PhantomBot)(level, seed)
