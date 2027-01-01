"""A person's hands on the Phantom, the same in every mode: HUNT, and VERSUS's Phantoms.

*Pad* is your keys: the droid's own run, jump, dash and HOLDBACK, the Phantom's shot, its three tricks (a PHASE
SHIFT yours to steer), each on a key of its own, and its two set pieces, the AMBUSH and the SPLIT, for a meter that
pips and coins fill.  *Side* is what the street and those moves do to you, stepped by the mode's rules.  What is
ready, how far back each move is and which beats what a runner can do now are here too, for whoever draws it or
plays it (hunt_game.py, versus_game.py, bots.py).  The modes differ in who you are after and when it is over.
"""

import math

import pygame

from phantom_chase.tuning import (COYOTE_FRAMES, DASH_DURATION, DASH_SPEED_MULT, DOUBLE_JUMP_MULT, FULL_SPEED_MULT,
                                  HUNT_AMBUSH_AHEAD_PX, HUNT_AMBUSH_FRAMES, HUNT_AMBUSH_GONE_FRAMES, HUNT_ANSWER_FRAMES,
                                  HUNT_CLIMB_FRAMES, HUNT_COIN_PX, HUNT_CUE_BLINK, HUNT_CUE_PX, HUNT_DASH_COOLDOWN,
                                  HUNT_DASH_REACH_PX, HUNT_FEAT_BACK_FRAMES, HUNT_FEAT_FRAMES, HUNT_KEPT_FRAMES,
                                  HUNT_LET_PAST_PACE, HUNT_POWER, HUNT_REVERSAL_GAIN_PX, HUNT_RIFT_BACK, HUNT_RIFT_FRAMES,
                                  HUNT_RIFT_PACE, HUNT_RIFT_PAST_PX, HUNT_RISE_FRAMES, HUNT_RISE_PULL_FROM_PX, HUNT_RISE_PULL_PX,
                                  HUNT_SHOT_COOLDOWN, HUNT_SHOT_CUE_PX, HUNT_SPLIT_FIRST_FRAMES, HUNT_SPLIT_HOP_FRAMES,
                                  HUNT_SPLIT_JUMP_PX, HUNT_SPLIT_PX, HUNT_STEADY_FRAMES, HUNT_TRICK_COOLDOWN,
                                  HUNT_TRICK_TELL_FRAMES, HUNT_WEDGED_FRAMES, JUMP_BUFFER_FRAMES, LAUNCH_LOCK_FRAMES,
                                  LAUNCH_POWER, PHANTOM_AIR_JUMPS, PHANTOM_DEADZONE, PHASE_ERUPT_FRAMES, PHASE_ERUPT_HEIGHT,
                                  PHASE_MARK_FRAMES, PLAYER_JUMP_POWER, UPDRAFT_DRAG, UPDRAFT_MAX_RISE, UPDRAFT_THRUST)

FPS = 60
TRICKS, POWERS = ('stealth', 'rage', 'phase_shift'), ('ambush', 'split')
KEYS = {'dash': (pygame.K_LSHIFT, pygame.K_RSHIFT), 'shoot': (pygame.K_f,), 'stealth': (pygame.K_q,), 'rage': (pygame.K_e,),
        'phase_shift': (pygame.K_r,), 'ambush': (pygame.K_c,), 'split': (pygame.K_v,)}      # each move's, as the sim reads it
MOVES = tuple(KEYS)
POWER, COIN = 'power', 'coin'               # what a step had to tell of you: (POWER, which, x, y), (COIN, x, y)


# ---- what is in the way of a body, a runner's or yours -----------------------------------------------
HORIZON = 400.0


def ground_under(platforms, x, y, below=900):
    return any(p.x <= x <= p.x + p.width and y - 1 <= p.top_at(x) <= y + below for p in platforms)


def gap_ahead(p, platforms):
    """How far ahead the footing at the runner's height runs out (HORIZON: it does not)."""
    x = p.world_x
    tops = [r for r in platforms if r.x + r.width >= x and r.x <= x + HORIZON and p.y - 40 <= r.top_at(x) <= p.y + 120]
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
    rects = [pygame.Rect(int(r.x), int(r.y), int(r.width), int(r.height)) for r in platforms if not r.thin]
    rects += [o.get_rect() for o in obstacles if o.active and o.otype in ('barrier', 'hazard')]
    for r in rects:
        if front - FLUSH <= r.left <= front + HORIZON and r.bottom > top + 1 and r.top < bottom - 1:
            best = min(best, max(0.0, r.left - front))
    return best


# ---- your keys -------------------------------------------------------------------------------------------
class Pad:
    """What you ask of the Phantom this frame: *asked* holds the MOVES pressed, afresh."""
    __slots__ = ('asked', 'back', 'jump', 'rising')

    def __init__(self, back=False, jump=False, rising=False, asked=()):
        self.back, self.jump, self.rising, self.asked = back, jump, rising, set(asked)

    @classmethod
    def read(cls, keys, before=None):
        def held(k, codes):
            return k is not None and any(k[c] for c in codes)

        def pressed(*codes):
            return held(keys, codes) and not held(before, codes)
        return cls(held(keys, (pygame.K_LEFT,)), pressed(pygame.K_SPACE, pygame.K_UP), held(keys, (pygame.K_SPACE, pygame.K_UP)),
                   [move for move, codes in KEYS.items() if pressed(*codes)])

    def drive(self, e, street):
        """One frame of *e* on these keys; *street* is the street's pace, which HOLDBACK drops to, as the
        droid's does.  Everything it runs at is the chase's own (ChaserEnemy._apply)."""
        e.current_action = 'pilot'
        if e.on_ground:
            e.air_jumps = PHANTOM_AIR_JUMPS
        e.asked = getattr(e, 'asked', 0) + bool(self.asked)
        kept = e.__dict__.setdefault('kept', {})
        for move in MOVES:                          # pressed a moment early, it is made as soon as it can be
            if ready(e, move) and kept.pop(move, 0) > 0:
                self.asked.add(move)
            elif move in self.asked and not ready(e, move):
                kept[move] = HUNT_KEPT_FRAMES
        if e.ambushing and (e._last_dx > 0 or e.fleeing > 0):
            e.ambushing = 0                         # it is past you: a chase again
        e.ambushing = max(0, e.ambushing - 1)
        e.facing = -1 if e.ambushing else 1
        if 'dash' in self.asked and ready(e, 'dash'):
            e.pouncing = DASH_DURATION
            e.pounce_cooldown = HUNT_DASH_COOLDOWN      # from the press: spoiled, it is still spent
        if e.pouncing:
            e.pouncing -= 1
            e.vx = e.target_vx = e.facing * street * DASH_SPEED_MULT
            e.vy = min(0.0, e.vy)
            if not e.pouncing:
                e.vx = max(-street * FULL_SPEED_MULT, min(e.vx, street * FULL_SPEED_MULT))      # and out of it at a run
        else:
            e._apply('sprint')
            if e.fleeing > 0:                       # its Reversal: away from it, as the Phantom of a chase flees
                e.target_vx = street * FULL_SPEED_MULT - HUNT_REVERSAL_GAIN_PX
            elif e.ambushing:
                e.target_vx = -street * FULL_SPEED_MULT
            elif e._last_dx < -PHANTOM_DEADZONE:
                e.target_vx = street * HUNT_LET_PAST_PACE
            if self.back:
                e.target_vx = max(-street, min(street, e.target_vx))
            if e.getup > 0:
                e.target_vx *= e._getup_pace()
        self._leap(e)
        if 'shoot' in self.asked and ready(e, 'shoot'):
            e._charge_shot(HUNT_SHOT_COOLDOWN)
            e.shot_charge = 1                       # it leaves now
            e.shot_charge_started = False
        for move in (*TRICKS, *POWERS):             # one at a time
            if move in self.asked and ready(e, move):
                if move in TRICKS:
                    e.cool[move] = HUNT_TRICK_COOLDOWN[move]
                    e.telegraph = e.tell_started = move
                    e.telegraph_timer = HUNT_TRICK_TELL_FRAMES
                else:
                    e.power, e.wants = 0, move      # HuntRules does it: it is the street's to do
                break

    def _leap(self, e):
        """The droid's own jump (Player.update): as high as it is held, once more in the air, and forgiven a moment
        early or late.  Nothing else takes you off the street."""
        e.coyote = COYOTE_FRAMES if e.on_ground else max(0, getattr(e, 'coyote', 0) - 1)
        e.leapt = getattr(e, 'leapt', False) and not e.on_ground
        e.jump_kept = JUMP_BUFFER_FRAMES if self.jump else max(0, getattr(e, 'jump_kept', 0) - 1)
        lift, e.launch_lock = getattr(e, 'lift', 0.0), max(0, getattr(e, 'launch_lock', 0) - 1)
        if lift and self.rising:                    # in a vent the key is the vent's, as it is for a droid
            e.vy, e.on_ground, e.leapt = max(e.vy - UPDRAFT_THRUST * lift, -UPDRAFT_MAX_RISE * lift), False, False
            e.air_jumps, e.jump_kept = PHANTOM_AIR_JUMPS, 0
            return
        if lift and e.vy > 0:
            e.vy *= UPDRAFT_DRAG
        if e.jump_kept and e.coyote:
            e.vy, e.on_ground, e.leapt, e.coyote, e.jump_kept = PLAYER_JUMP_POWER, False, True, 0, 0
        elif e.jump_kept and e.air_jumps > 0 and e.vy > PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT:
            e.vy, e.leapt, e.jump_kept = PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT, True, 0
            e.air_jumps -= 1
        elif e.leapt and not self.rising and not e.launch_lock and e.vy < -5 and not e.pouncing:
            e.vy *= 0.7

    def rift(self, e, p, platforms, obstacles, particles):
        """One frame of a PHASE SHIFT (ChaserEnemy.update), under the street on these keys: you run on by
        yourself, HOLDBACK hangs back, and PHASE SHIFT or DASH brings you up where you are HUNT_RISE_FRAMES on."""
        if e._rift_from is None:
            e._rift_from, e.rift_path, e.rift_left, e.rise = 0.0, [], HUNT_RIFT_FRAMES, None
        if e.ability_timer <= PHASE_ERUPT_FRAMES:
            e._ride_rift(p, platforms, particles, obstacles)        # up through the street, as in a chase
            return
        e.vy, e.on_ground, e._stood_on, e.facing = 0.0, True, None, 1
        if e.rise is None:
            e.vx = p.scroll_speed * FULL_SPEED_MULT * (HUNT_RIFT_BACK if self.back else HUNT_RIFT_PACE)
            if e.world_x > p.world_x + HUNT_RIFT_PAST_PX:
                e.vx = min(e.vx, max(0.0, p.vx))        # ahead of it, and no further
            e.world_x += e.vx
            e.rift_left -= 1
            e.ability_timer = PHASE_ERUPT_FRAMES + PHASE_MARK_FRAMES + 2        # not yet: rift_left is its clock
            # Where you would come up, were you to begin now: anywhere there is street, for a wall over you breaks
            due = e.world_x + e.vx * HUNT_RISE_FRAMES
            e.rise_at = e._street_near(due, platforms)[0]
            e.rift_off = e.rise_at - due
            if self.asked & {'phase_shift', 'dash'} or e.rift_left <= 0:
                e.rise, e.rise_pace, e.phase_event = HUNT_RISE_FRAMES, p.vx, 'mark'      # that is the place, and it is kept
        else:
            e.rise -= 1
            off = p.world_x + p.vx * e.rise - e.rise_at
            if abs(off) < HUNT_RISE_PULL_FROM_PX:           # drawn a little to it, as far as the street is open
                to = e.rise_at + max(-HUNT_RISE_PULL_PX, min(HUNT_RISE_PULL_PX, off))
                if e._street_near(to, platforms)[0] == to:
                    e.rise_at = to
            e.world_x += (e.rise_at - e.world_x) / (e.rise + 1)
            e.ability_timer = PHASE_ERUPT_FRAMES + 1 + round((PHASE_MARK_FRAMES - 1) * e.rise / HUNT_RISE_FRAMES)
        # ...drawn as the droid sees it, running on: the street goes by under it
        e.mark_at = None if e.rise is None else e.rise_at - e.rise_pace * e.rise
        e.y = e._street_near(e.world_x, platforms)[1]
        e.rift_path.append((e.world_x, e.y))
        particles.emit_trail(e.world_x, e.y - 2, (0, 150, 255), 1, 3)
        e.erupt_x, e.erupt_y = e.world_x, e.y


# ---- your moves: whether each is ready, and how far back it is ----------------------------------
def outfit(e):
    """What a HUNT's Phantom has that a chase's does not need: its clocks and its meter, as a hunt begins."""
    e.cool = {k: n // 2 for k, n in HUNT_TRICK_COOLDOWN.items()}       # none to open every hunt with
    e.power, e.wants, e.gone = 0, None, 0           # the meter; which power was asked for; frames left vanished
    e.ambushing = 0


def free(e):
    """Nothing is keeping you from a trick, a shot or a power."""
    return (e.active and e.stunned <= 0 and e.telegraph is None and not e.phase_shift_active and e.fleeing <= 0
            and not e.jammed)


def ready(e, move):
    if move == 'dash':
        return e.active and e.pounce_ready() and e.telegraph is None and not e.phase_shift_active and e.stunned <= 0
    if move == 'shoot':
        return free(e) and e.fireball_cooldown <= 0 and not e.shot_charge
    if move in POWERS:
        return free(e) and e.power >= HUNT_POWER and e.current_ability is None and not e.ambushing
    return free(e) and e.cool[move] <= 0 and e.current_ability is None


def charges(e):
    """How far back each move is, 0 to 1."""
    return {'dash': 1.0 - min(1.0, e.pounce_cooldown / HUNT_DASH_COOLDOWN),
            'shoot': 1.0 - min(1.0, e.fireball_cooldown / HUNT_SHOT_COOLDOWN),
            **{k: 1.0 - e.cool[k] / n for k, n in HUNT_TRICK_COOLDOWN.items()},
            **dict.fromkeys(POWERS, min(1.0, e.power / HUNT_POWER))}


def clocks(e):
    """Frames until each move is back; 0 for what no clock brings back."""
    return {'dash': max(0, e.pounce_cooldown), 'shoot': max(0, e.fireball_cooldown), **{k: e.cool[k] for k in HUNT_TRICK_COOLDOWN},
            **dict.fromkeys(POWERS, 0)}


def dash_lit(p):
    """Its dash is ready: what its outline says."""
    return bool(p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0)


def unseen(e):
    """You are in STEALTH: it does not know you are there."""
    return e.current_ability == 'stealth'


def rising(e):
    """You are on your way up out of a PHASE SHIFT: what a droid hears."""
    return e.erupt_due is not None


def under(e, p, near=40):
    """Coming up now would come up under *p*, or within *near* px of it, if you both ran on."""
    ahead = p.world_x - e.world_x + (p.vx - e.vx) * HUNT_RISE_FRAMES - getattr(e, 'rift_off', 0.0)
    return abs(ahead) < near and 0 <= e.y - p.y < PHASE_ERUPT_HEIGHT and p.invincible <= HUNT_RISE_FRAMES


def ambush_spot(e, p, platforms):
    """(x, top) of where an AMBUSH puts you: ahead of the droid, on the street or the ledge over it that it is level with."""
    x, top = e._street_near(p.world_x + HUNT_AMBUSH_AHEAD_PX + p.vx * e.gone, platforms)
    tops = [r.top for r in (f.get_rect() for f in platforms) if r.left + e.width / 2 <= x <= r.right - e.width / 2]
    return x, float(min([top, *tops], key=lambda y: abs(y - p.y)))


def answers(e, p):
    """The moves that beat what the droid can do now, the best first: what is lit brighter over your head."""
    gap, level = p.world_x - e.world_x, abs(e.y - p.y) < 40
    if e.stunned > 0 or e.telegraph or e.pouncing or not e.active or e.buried or e.fleeing > 0 or e.ambushing:
        return []
    if p.invincible > HUNT_CUE_BLINK or not 0 < gap < HUNT_CUE_PX:
        return []
    out = []
    if level and gap < HUNT_DASH_REACH_PX and (unseen(e) or not dash_lit(p)):
        out.append('dash')                          # it cannot dash clear
    if level and gap < HUNT_SHOT_CUE_PX:
        out.append('shoot')                         # too near for it to jump it
    if dash_lit(p):
        out += ['stealth', 'split']                 # hidden from its dash, or two of you to spend it on
    else:                                           # it is spent: be on it before it is back
        back = p.dash_cooldown if p.can_dash else math.inf
        out += [move for move, takes in HUNT_ANSWER_FRAMES.items() if back > takes]
    return [move for move in out if ready(e, move)]


# ---- what the street and your moves do to you ---------------------------------------------------------
class Side:
    """One Phantom a person plays, as its rules step it each frame: its clocks, its pads, vents and coins, and its
    two set pieces.  HuntRules has one; VERSUS has one for each Phantom in the room."""

    def __init__(self):
        self.coins = self.counted = 0               # picked up by you; of them, those the meter has had (VERSUS)
        self.chain = []                             # the different abilities pips were taken out of, in a row
        self._doing = (None, -99)                   # the ability you were last in, and the frame
        self._still, self._x = 0, None              # frames you have been stopped, and where
        self._mark = None                           # who an AMBUSH was called on

    def before(self, sim, e, p, frame, told):
        """As the frame begins; *p* is the runner you are after."""
        kept, pad = e.__dict__.setdefault('kept', {}), e.pilot
        for move in list(kept):
            kept[move] -= 1
        if e.stunned > 0 and isinstance(pad, Pad):              # pressed in a stagger: made as it ends
            if pad.jump:
                e.jump_kept = HUNT_KEPT_FRAMES
            kept.update(dict.fromkeys(pad.asked, HUNT_KEPT_FRAMES))
        for trick, left in e.cool.items():
            e.cool[trick] = max(0, left - 1)
        if e.current_ability or e.ambushing:
            self._doing = (e.current_ability or 'ambush', frame)
        self._vanished(sim, e, p)
        if e.ambushing and e.stunned <= 0:          # it comes through what is between you
            break_out(sim, pygame.Rect(int(e.world_x) - e.width // 2 - 24, int(e.y) - e.height, e.width, e.height - 1))
        self._unwedge(sim, e)
        self._street(sim, e, told)
        e.steady = HUNT_STEADY_FRAMES if e.stunned > 0 else max(0, e.steady - 1)       # after a stun nothing stuns you, while you blink

    def after(self, sim, e, p, was_buried):
        """Once the sim's own rules have had the frame."""
        e.announce_timer = 0                        # the banner that warns a runner: you know what you did
        if e.erupting and was_buried:               # up through the street, and whatever stood on it
            break_out(sim, e.erupt_rect().inflate(e.width, 0))

    def after_whom(self, sim, p):
        """Who an AMBUSH comes out ahead of: whoever it was called on, while they run; else *p*."""
        return self._mark if any(seat.player is self._mark for seat in sim.runners) else p

    @staticmethod
    def earn(e, power):
        """The meter AMBUSH and SPLIT are on."""
        if e.fleeing <= 0:
            e.power = min(HUNT_POWER, e.power + power)

    def asked(self, sim, e, p, told):
        """AMBUSH or SPLIT, asked for: the chase's own set pieces, on your word."""
        which, e.wants = e.wants, None
        if which is None:
            return
        if which == 'split' and sim.echo is not None and sim.echo.split_from is not e:
            e.power = HUNT_POWER                    # the other Phantom's is out: yours waits
            return
        told.append((POWER, which, e.world_x, e.y))
        if which == 'split':                        # the second you is out in front, at the droid's heels: in a chase it
            sim._split(e)                           # starts behind the Phantom, and in a hunt it never got there
            echo = sim.echo
            x, top = echo._street_near(max(e.world_x, p.world_x - HUNT_SPLIT_PX), sim.world.platforms)
            echo.world_x, echo.y, echo.vx, echo.on_ground, echo.stunned = x, top, p.vx, True, 0
            outfit(echo)
            echo.pounce_cooldown, echo.hop = HUNT_SPLIT_FIRST_FRAMES, 0
            break_out(sim, pygame.Rect(int(x) - echo.width, int(top) - echo.height, 2 * echo.width, echo.height - 1))
            sim.particles.emit(x, top - echo.height // 2, 22, (255, 120, 205), speed=(2, 7), life=(12, 26), size=(2, 5))
            return
        e.interrupt()
        e.gone, e.active, self._mark = HUNT_AMBUSH_GONE_FRAMES, False, p
        sim.particles.emit(e.world_x, e.y - e.height // 2, 22, (190, 110, 255), speed=(2, 7), life=(12, 26), size=(2, 5))
        sim.sound.play('stealth')

    def feat(self, sim, e, p, frame):
        """A pip you took: if it was out of an ability, (which, how many different ones in a row), and it brings your
        others back sooner."""
        echo, (move, at) = sim.echo, self._doing
        if (echo is not None and echo.split_from is e and p.last_hurt_by == 'phantom'
                and abs(echo.world_x - p.world_x) < abs(e.world_x - p.world_x)):
            move, at = 'split', frame
        if move is None or frame - at > HUNT_FEAT_FRAMES:
            return None
        self.chain = self.chain + [move] if move not in self.chain else [move]
        for trick in e.cool:
            if trick != move:
                e.cool[trick] = max(0, e.cool[trick] - HUNT_FEAT_BACK_FRAMES)
        return move, len(self.chain)

    def _vanished(self, sim, e, p):
        """The frames of an AMBUSH between where you were and ahead of it."""
        if not e.gone:
            return
        p = self.after_whom(sim, p)
        e.gone -= 1
        x, top = ambush_spot(e, p, sim.world.platforms)
        e.world_x += (x - e.world_x) / (e.gone + 1)
        if e.gone:
            return
        e.active, e.ambushing, e.facing = True, HUNT_AMBUSH_FRAMES, -1
        e.world_x, e.y, e.vx, e.vy, e.on_ground, e._last_dx = x, top, 0.0, 0.0, True, -1.0
        break_out(sim, pygame.Rect(int(x) - e.width, int(top) - e.height, 2 * e.width, e.height - 1))
        sim.particles.emit(x, top - e.height // 2, 22, (255, 60, 90), speed=(2, 7), life=(12, 26), size=(2, 5))
        sim.sound.play('phantom_near')

    def _street(self, sim, e, told):
        """The street is yours as it is the droid's: its pads throw you, its vents lift you, and its coins are
        yours to keep, as they are whoever's you play."""
        body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
        up = e.stunned <= 0 and not e.buried
        e.lift = max((v.lift_for(body) for v in sim.world.vents), default=0.0) if up else 0.0
        pad = next((q for q in sim.world.pads if up and not e.pouncing and q.catches(body, e.vy)), None)
        if pad is not None:
            pad.fire()
            e.vy, e.on_ground, e.leapt, e.coyote, e.launch_lock = LAUNCH_POWER, False, True, 0, LAUNCH_LOCK_FRAMES
            e.air_jumps, e.pad_fired = PHANTOM_AIR_JUMPS, pad
        for coin in sim.world.coins:
            if up and not coin.collected and math.hypot(coin.x - e.world_x, coin.y - e.y + e.height / 2) < HUNT_COIN_PX:
                coin.collected = True
                self.coins += 1
                told.append((COIN, coin.x, coin.y))

    def _unwedge(self, sim, e):
        """Under the end of one ledge and against the side of the next, there is room to stand and none to
        hop: a droid is thin enough for the way up between them and you are not.  You climb onto it."""
        stopped = self._x is not None and abs(e.world_x - self._x) < 1 and e.stunned <= 0 and not e.buried
        self._still, self._x = self._still + 1 if stopped else 0, e.world_x
        if self._still < HUNT_WEDGED_FRAMES or not e.pilot.rising:
            return
        half, solid = e.width // 2, solids(sim)
        side = next((r for r in solid if abs(r.left - half - e.world_x) <= 3 and r.top < e.y - 1 and r.bottom > e.y - e.height), None)
        if side is None or pygame.Rect(int(e.world_x) - half, side.top - e.height, e.width, int(e.y) - side.top).collidelist(solid) < 0:
            return                                      # nothing beside you, or room over you: you hop it
        for x in range(side.left + half, side.left + 400, 8):
            body = pygame.Rect(x - half, side.top - e.height, e.width, e.height)
            if body.collidelist(solid) < 0:
                was = e.world_x, e.y
                e.world_x, e.y, e.vy, e.on_ground = float(x), float(side.top), 0.0, True
                e.glide_from(*was, HUNT_CLIMB_FRAMES, arc=20.0)
                self._still = 0
                return


def second(sim, p):
    """A SPLIT's second you, on a pad of its own: your pace, your lunge and your leap, and a runner bot's eyes
    for what to leap.  (A chase's only runs, and waits for a runner to slip, which this one does not: over 25
    splits it never took a pip, 31 Dec.)"""
    e = sim.echo
    if e is None:
        return
    gap, solid = p.world_x - e.world_x, sim.world.platforms
    wall, edge = wall_ahead(e, solid, sim.world.obstacles), gap_ahead(e, solid)
    e.hop = max(0, e.hop - 1)
    jump = (wall < HUNT_SPLIT_JUMP_PX or edge < HUNT_SPLIT_JUMP_PX / 2) and (e.on_ground or e.vy > 2) and not e.hop
    if jump:
        e.hop = HUNT_SPLIT_HOP_FRAMES
    lunge = (30 < gap < HUNT_DASH_REACH_PX and wall > gap and edge > gap and abs(p.y - e.y) < 40
             and p.invincible <= DASH_DURATION // 2)
    e.pilot = Pad(jump=jump, rising=e.hop > 0, asked=('dash',) if lunge else ())
    if e.pouncing:
        sim.particles.emit_trail(e.world_x, e.y - e.height // 2, (255, 120, 205), 2, 4)


def solids(sim):
    return [f.get_rect() for f in sim.world.platforms if not f.thin] + [
        o.get_rect() for o in sim.world.obstacles if o.active and o.otype == 'barrier']


def break_out(sim, body):
    """Whatever stands where you come up is broken."""
    for o in list(sim.world.obstacles):
        if o.active and o.otype == 'barrier' and body.colliderect(o.get_rect()):
            if o.group is not None:
                sim._shatter_bulkhead(o.group)
            else:
                sim._smash_wall(o)
