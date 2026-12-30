"""The HUNT: the normal chase from the other side (CHECKLIST #64).  You are the Phantom and one droid
runs from you, on the same street, by the same rules.

Your body is the chase's own Phantom (ChaserEnemy) and the droid is the chase's own runner (Player):
the same speeds, jumps, catches, stuns and tricks.  Nothing here writes either one's speed.  With
nothing held you chase flat out and settle a little way behind it, as the Rookie does; to land a hit
you have to close the rest yourself:

    DASH    the droid's dash, on your side: as long, as fast, and as long to come back.  A droid
            that has its own dashes out of it, unless you are right behind it (a perfect dash staggers you)
    SHOOT   the Phantom's shot, with its charge
    TRICK   the Phantom's tricks, in the order it uses them in the chase: STEALTH, RAGE, PHASE SHIFT;
            HOLDBACK and TRICK together pass on to the next.  Never the same one twice running.
            STEALTH: it cannot see you, until you have hit it from there once.  RAGE: speed until it lands a hit, and its blaster does nothing to you.
            PHASE SHIFT: under the street on your keys, and up when you press TRICK again
    JUMP    the droid's: held for height, and once more in the air.  You never leap by yourself
    HOLDBACK        as the droid has it

A hit takes a pip and throws you back, as in the chase.  The hunt is a duel over the droid's dash: a
DASH while it has one is dodged and costs you time, a DASH once it is spent, or from STEALTH, is a CLEAN
HIT and takes two, as a PHASE SHIFT does.  What it dodges, what its
blaster stops and a DASH at no one cost you time and your run of clean hits; a dash it spends on anything
but your DASH is a dash gone.  Only you can take its last pip, and that is a TAKEDOWN: time back on the
clock, your moves back, and the next droid, which plays better and carries one thing more -- never
one that runs faster.  The hunt is over when the clock is.

The droid is played by a bot holding a person's keys (HuntBot): it can do nothing a player cannot.
"""

import math
import random

import pygame

from phantom_chase import bots, districts
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (DASH_DURATION, DASH_SPEED_MULT, DIFFICULTY, HUNT_BLINK_FRAMES, HUNT_CAMERA_EASE_PX, HUNT_CAMERA_PX, HUNT_CATCH_STUN_FRAMES,
                                  HUNT_CHAIN_MAX, HUNT_CHAIN_S, HUNT_CLEAN_MIN_S, HUNT_CLEAN_STEP_S,
                                  HUNT_CLEAN_PIPS, HUNT_CLEAN_S, HUNT_CLOCK_S, HUNT_BLINK_LEFT, HUNT_COIN_PX, HUNT_COIN_FRAMES, LAUNCH_LOCK_FRAMES, LAUNCH_POWER, UPDRAFT_DRAG, UPDRAFT_MAX_RISE, UPDRAFT_THRUST, HUNT_RISE_REACT_FRAMES, HUNT_TRICK_TELL_FRAMES, HUNT_SHOT_DODGE_FRAMES, COYOTE_FRAMES, JUMP_BUFFER_FRAMES, PLAYER_JUMP_POWER, DOUBLE_JUMP_MULT, HUNT_DASH_AFTER_FRAMES, HUNT_DASH_COOLDOWN, HUNT_DASH_LIFT,
                                  HUNT_DASH_REACH_PX, HUNT_DASH_REACH_Y,
                                  HUNT_QUARRY_EVERY, HUNT_STAGGER_MAX, HUNT_KEPT_FRAMES, HUNT_LET_PAST_PACE, PHANTOM_DEADZONE, HUNT_ACE_EVERY, HUNT_ACE_PIPS, HUNT_ACE_SKIN, HUNT_PACE_STEP, HUNT_PACE_STEPS, HUNT_RISE_PULL_FROM_PX, HUNT_RISE_PULL_PX, HUNT_HARD_PIPS, HUNT_RAGE_PIPS, HUNT_SETTLE_FRAMES, HUNT_DOWN_FRAMES, HUNT_EASY_MARKED_DROIDS, HUNT_TRIP_FRAMES, HUNT_TRIP_PX, HUNT_RIFT_PAST_PX, HUNT_AGAIN, HUNT_PIT_DROP_PX, HUNT_TWO_HABITS_FROM, HUNT_HABITS, HUNT_HABITS_FROM, HUNT_JUMPY_PX,
                                  HUNT_BAIT_FRAMES, HUNT_BAIT_PIPS, HUNT_CLIMB_FRAMES, HUNT_CLOCK_MAX_S, HUNT_BOLT_CLIMB_PX, HUNT_BOLT_SEEK_PX,
                                  HUNT_LAST_S, HUNT_LATE_FRAMES, HUNT_SHOT_DOWN_BLINK, HUNT_SHOT_DOWN_VY, HUNT_MARKED_DROIDS, HUNT_THROW_FRAMES, HUNT_THROW_PX, HUNT_WEDGED_FRAMES, HUNT_PINNED_FRAMES,
                                  HUNT_NOW_FRAMES, HUNT_CLOSE_PX, HUNT_CLOSE_REFILL, HUNT_STUMBLE_FRAMES, HUNT_GUN_S, HUNT_GUN_DODGE_FRAMES, HUNT_HELI_FROM_DISTRICT, HUNT_COINS, HUNT_COINS_QUARRY, HUNT_COINS_ACE, CYBER_GUN_FROM_DISTRICT, HUNT_PRESS_FRAMES, HUNT_WISE_S, HUNT_VERDICT_FRAMES, HUNT_PAST_PX, HUNT_NEAR_MISS_PX,
                                  HUNT_QUICK_TAIL_FRAMES, HUNT_SOON_PX, HUNT_STREAK, HUNT_STREAK_PIPS, HUNT_WHIFF_S,
                                  HUNT_DODGED_S, HUNT_DROID_AT, HUNT_DROIDS, HUNT_DROP_PX, HUNT_DROUGHT_S,
                                  HUNT_FIRST_DROID, HUNT_LASER_GATE_CHANCE,
                                  HUNT_MISS_FRAMES, HUNT_NEXT_PX, HUNT_PIPS, HUNT_RANKS,
                                  HUNT_REACT_FRAMES, HUNT_READ_PX, HUNT_SPRINT_MULT, HUNT_STUN_SHARE, HUNT_TAKEDOWN_MIN_S, HUNT_TAKEDOWN_S, HUNT_TAKEDOWN_STEP_S,
                                  HUNT_TAIL_FRAMES, HUNT_TAIL_PX, HUNT_TRICK_FRAMES, HUNT_YOU_AT, PERFECT_READY_FRAMES, HUNT_AIM_FRAMES, HUNT_SHOT_COOLDOWN, HUNT_SPOOKED_PX, HUNT_DASH_CLIMB_PX, HUNT_HOP_RESTS, HUNT_RIFT_BACK, HUNT_RIFT_BOLT_PX, HUNT_RIFT_FRAMES, HUNT_RIFT_PACE, HUNT_RISE_FRAMES, HUNT_CLEAR_S, HUNT_REFUND, FULL_SPEED_MULT,
                                  PHASE_ERUPT_FRAMES, PHASE_ERUPT_HEIGHT, PHASE_MARK_FRAMES,
                                  HUNT_JUMP_SHOT_FRAMES, HUNT_LEDGE_DROP_PX, HUNT_PANIC_PX, HUNT_LOW_PX, HUNT_LOW_TAP, HUNT_PASSED_PX, HUNT_STEP_OFF_PX,
                                  PHASE_SHIFT_FROM_LEVEL,
                                  VERSUS_PHANTOM_AIR_JUMPS)

FPS = 60
SHOOT_KEY, TRICK_KEY = pygame.K_f, pygame.K_q
HIT, TAKEDOWN, NEXT, MISS, TRIP, SHRUG, TOOK, LAST, DOWN = 'hit', 'takedown', 'next', 'miss', 'trip', 'shrug', 'took', 'last', 'down'
COIN = 'coin'
# the seconds each thing that fails you costs; all but a shot that misses end a run of clean hits
COSTS = {'dodged': HUNT_DODGED_S, 'short': HUNT_WHIFF_S, 'close': HUNT_WHIFF_S, 'high': HUNT_WHIFF_S,
         'low': HUNT_WHIFF_S, 'blinking': HUNT_WHIFF_S, 'clear': HUNT_CLEAR_S, 'behind': HUNT_CLEAR_S, 'ahead': HUNT_CLEAR_S, 'wise': HUNT_WISE_S, 'wide': 0.0, 'jumped': 0.0}
YOURS = ('phantom', 'phantom_shot')         # what hurt it, when it was you


class HuntPad:
    """What you ask of the Phantom this frame, on the keys a runner plays with."""
    __slots__ = ('back', 'dash', 'jump', 'rising', 'shoot', 'trick')
    eye, wall, strike, blink = (0, 0), False, False, False      # it has no Eye: its moves are its body's

    def __init__(self, back=False, jump=False, dash=False, shoot=False, trick=False, rising=False):
        self.back, self.jump, self.dash, self.shoot, self.trick, self.rising = back, jump, dash, shoot, trick, rising

    @classmethod
    def read(cls, keys, before=None):
        def held(k, codes):
            return k is not None and any(k[c] for c in codes)

        def pressed(*codes):
            return held(keys, codes) and not held(before, codes)
        return cls(held(keys, (pygame.K_LEFT,)), pressed(pygame.K_SPACE, pygame.K_UP),
                   pressed(pygame.K_LSHIFT, pygame.K_RSHIFT), pressed(SHOOT_KEY), pressed(TRICK_KEY), held(keys, (pygame.K_SPACE, pygame.K_UP)))

    def drive(self, e, street):
        """One frame of *e* on these keys; *street* is the street's pace, which HOLDBACK drops to, as the
        droid's does.  Everything it runs at is the chase's own (ChaserEnemy._apply)."""
        e.current_action = 'pilot'
        if e.on_ground:
            e.air_jumps = VERSUS_PHANTOM_AIR_JUMPS
        if getattr(e, 'settling', 0):               # pressed for the droid that has just gone down: not spent
            self.dash = self.shoot = self.trick = False
            e.kept = {}
        e.asked = getattr(e, 'asked', 0) + (self.dash or self.shoot or self.trick)
        kept = e.__dict__.setdefault('kept', {})
        for move, ready in (('dash', dash_ready), ('shoot', shot_ready), ('trick', trick_ready)):
            if move == 'trick' and self.back:
                continue                            # passing on to the next one
            if ready(e) and kept.pop(move, 0) > 0:
                setattr(self, move, True)
            elif getattr(self, move) and not ready(e):
                kept[move] = HUNT_KEPT_FRAMES
        if self.dash and dash_ready(e):
            e.pouncing, e.dash_began = DASH_DURATION, True
            e.pounce_cooldown = HUNT_DASH_COOLDOWN      # from the press: spoiled, it is still spent
        if e.pouncing:
            e.pouncing -= 1
            e.vx = e.target_vx = e.facing * street * DASH_SPEED_MULT
            up = e.dash_up                          # how far over you, or under (-), a droid open to it is (HuntRules.before)
            e.vy = max(-HUNT_DASH_LIFT, min(HUNT_DASH_LIFT, -up)) if up else min(0.0, e.vy)
            if not e.pouncing:
                e.vx = min(e.vx, street * FULL_SPEED_MULT)      # and out of it at a run
                e.getup = max(e.getup, HUNT_MISS_FRAMES)    # it met no one: out of breath, as a tired dash is
        else:
            e._apply('sprint')
            if e._last_dx < -PHANTOM_DEADZONE:
                e.target_vx = street * HUNT_LET_PAST_PACE
            if self.back:
                e.target_vx = max(-street, min(street, e.target_vx))
            if e.getup > 0:
                e.target_vx *= e._getup_pace()
        self._leap(e)
        if self.shoot and shot_ready(e):
            e._charge_shot(HUNT_SHOT_COOLDOWN)
            e.shot_charge = 1                       # it leaves now
            e.shot_charge_started = False
        if self.trick and self.back:
            if e.current_ability is None and e.telegraph is None:
                pass_on(e)
        elif self.trick and trick_ready(e):
            e.ability_cycle_timer = 0
            e.telegraph = e.tell_started = e._next_trick(PHASE_SHIFT_FROM_LEVEL + 1, None)
            e.telegraph_timer = HUNT_TRICK_TELL_FRAMES
            e.last_trick = e.telegraph

    def _leap(self, e):
        """The droid's own jump (Player.update): as high as it is held, once more in the air, and forgiven a moment
        early or late.  Nothing else takes you off the street."""
        e.coyote = COYOTE_FRAMES if e.on_ground else max(0, getattr(e, 'coyote', 0) - 1)
        e.leapt = getattr(e, 'leapt', False) and not e.on_ground
        e.jump_kept = JUMP_BUFFER_FRAMES if self.jump else max(0, getattr(e, 'jump_kept', 0) - 1)
        lift, e.launch_lock = getattr(e, 'lift', 0.0), max(0, getattr(e, 'launch_lock', 0) - 1)
        if lift and self.rising:                    # in a vent the key is the vent's, as it is for a droid
            e.vy, e.on_ground, e.leapt = max(e.vy - UPDRAFT_THRUST * lift, -UPDRAFT_MAX_RISE * lift), False, False
            e.air_jumps, e.jump_kept = VERSUS_PHANTOM_AIR_JUMPS, 0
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
        yourself, HOLDBACK hangs back, and TRICK or DASH brings you up where you are HUNT_RISE_FRAMES on."""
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
            if self.trick or self.dash or e.rift_left <= 0:
                e.rise, e.rise_pace, e.phase_event = HUNT_RISE_FRAMES, p.vx, 'mark'      # that is the place, and it is kept
        else:
            e.rise -= 1
            off = p.world_x + p.vx * e.rise - e.rise_at
            if exposed(e, p) and abs(off) < HUNT_RISE_PULL_FROM_PX:         # read right, it lands: as far as the street is open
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
def dash_ready(e):
    return e.pounce_ready() and e.telegraph is None and not e.phase_shift_active and e.stunned <= 0


def shot_ready(e):
    return (e.fireball_cooldown <= 0 and not e.shot_charge and e.telegraph is None and not e.phase_shift_active
            and e.stunned <= 0 and not e.jammed)


def trick_ready(e):
    return (e.ability_cycle_timer >= HUNT_TRICK_FRAMES and e.ability_cooldown <= 0 and e.current_ability is None
            and e.telegraph is None and e.stunned <= 0 and not e.jammed)


def aiming(p):
    """Frames until it shoots you for hanging on its tail, while it takes aim; else 0."""
    return getattr(p, 'aiming', 0)


def shot_wise(p):
    """A shot of yours draws nothing out of it on its feet: it is a COOL one, or has fallen for one before.  A trick
    does, and a shot at it off its feet, which it cannot jump, brings it down with its dash gone."""
    return getattr(p, 'wise', False) or 'cool' in getattr(p, 'habit', '')


def dash_lit(p):
    """Its dash is back, and long enough ago for it to dash out of a DASH you begin now: what its outline says."""
    return bool(p.can_dash and p.dash_cooldown <= 0 and p._since_ready >= PERFECT_READY_FRAMES + HUNT_LATE_FRAMES)


def trap_lit(seat):
    """It has a trap in hand."""
    return bool(getattr(seat.player, 'can_trap', False) and seat.trap_charge is not None and seat.trap_charge.ready)


def unseen(e, p):
    """You are in STEALTH, and this droid has not been hit from it before: each is fooled once."""
    return e.current_ability == 'stealth' and not getattr(p, 'wary', False)


def exposed(e, p):
    """A DASH that lands on *p* now is a CLEAN HIT: its dash is spent, or it cannot see you."""
    return unseen(e, p) or (not dash_lit(p) and p.dash_timer <= 0)


def rising(e):
    """You are on your way up out of a PHASE SHIFT: what a droid hears."""
    return e.erupt_due is not None


def under(e, p):
    """Coming up now would come up under *p*, if you both ran on."""
    ahead = p.world_x - e.world_x + (p.vx - e.vx) * HUNT_RISE_FRAMES - getattr(e, 'rift_off', 0.0)
    return abs(ahead) < 40 and 0 <= e.y - p.y < PHASE_ERUPT_HEIGHT and p.invincible <= HUNT_RISE_FRAMES


def _level(e, p):
    """A DASH gets to its height: it goes up or down after a droid that is open, through the ledges."""
    return abs(e.y - p.y) < (HUNT_DASH_CLIMB_PX if exposed(e, p) else HUNT_DASH_REACH_Y)


def in_reach(e, p):
    """A DASH begun now would get to *p*, if they both ran on."""
    return 0 < p.world_x - e.world_x < HUNT_DASH_REACH_PX and _level(e, p) and p.invincible <= HUNT_BLINK_LEFT


def close_on(e, p):
    """You are hard on its tail, where it sees you: your DASH comes back HUNT_CLOSE_REFILL times as fast."""
    return (0 < p.world_x - e.world_x < HUNT_CLOSE_PX and abs(e.y - p.y) < HUNT_DASH_REACH_Y and e.stunned <= 0
            and not e.buried and not e.pouncing and not e.pounce_tell and not unseen(e, p))


def off_level(e, p):
    """It is open and near, and a DASH from here would miss by height: 1 it is above you, -1 below, else 0."""
    if not exposed(e, p) or not 0 < p.world_x - e.world_x < HUNT_SOON_PX or _level(e, p):
        return 0
    return 1 if p.y < e.y else -1


def _stays_open(p):
    """Frames until a droid whose dash is spent can dash out of a move of yours again."""
    if not p.can_dash:
        return 9999
    return p.dash_cooldown + max(0, PERFECT_READY_FRAMES + HUNT_LATE_FRAMES - (p._since_ready if p.dash_cooldown <= 0 else 0))


def _runs_on(p):
    """It has nothing to jump until a DASH you press as you read of it has landed."""
    return getattr(p, 'leap', bots.HORIZON) > p.vx * HUNT_PRESS_FRAMES


def opening(e, p):
    """'now' if a DASH begun within HUNT_NOW_FRAMES lands clean, 'soon' if you have only to get nearer, or None."""
    if e.buried and not rising(e) and exposed(e, p):
        return 'now' if under(e, p) and _stays_open(p) > HUNT_RISE_FRAMES + 2 * HUNT_LATE_FRAMES else 'soon'     # TRICK again
    if not dash_ready(e) or not exposed(e, p) or p.invincible > HUNT_BLINK_LEFT:
        return None
    if unseen(e, p):
        left = e.ability_timer
    else:
        left = _stays_open(p)
    if left < HUNT_NOW_FRAMES or not 0 < p.world_x - e.world_x < HUNT_SOON_PX:
        return None
    if not p.on_ground and e.y - p.y >= HUNT_DASH_REACH_Y:
        return 'soon'                               # high over you: it may come down on a ledge, out of reach
    later = p.world_x - e.world_x + (p.vx - e.vx) * HUNT_PRESS_FRAMES       # as you will be once you have read it, and pressed
    steady = (e.on_ground and p.on_ground or p.vy > 0 and _level(e, p) and e.on_ground) and _runs_on(p) and (
        not e.shot_charge and not aiming(p) and not any(b.active and b.x < p.world_x for b in e.fireballs))   # else where you would meet is anyone's guess, or a shot would spoil it
    return 'now' if steady and in_reach(e, p) and p.dash_timer <= 0 and 0 < later < HUNT_DASH_REACH_PX else 'soon'


def cue(e, p):
    """The one move to make now, for who is learning: 'dash', 'shoot', 'trick', 'jump' (its shot, as it takes aim), or None: wait, or get nearer."""
    mark, gap = opening(e, p), p.world_x - e.world_x
    if e.buried:
        return 'trick' if mark == 'now' and not rising(e) else None
    if mark == 'now':
        return 'dash'
    if aiming(p) and e.on_ground and not e.pouncing:
        return 'jump' if aiming(p) <= HUNT_AIM_FRAMES - 4 else None
    if e.pounce_tell or e.pouncing or e.telegraph or e.shot_charge or any(b.active for b in e.fireballs) or p.invincible > HUNT_BLINK_LEFT:
        return None
    busy = e.current_ability is not None
    if busy:                                        # RAGE goes through a dodge: from the DASH's own reach
        return 'dash' if e.rage_active and dash_ready(e) and 20 < gap < 130 and abs(e.y - p.y) < HUNT_DASH_REACH_Y else None
    if not 40 < gap < HUNT_SOON_PX or any(b.active for b in p.fireballs):       # one is on its way to you
        return None
    lit = dash_lit(p)
    if shot_ready(e) and charges(e)['dash'] > 0.8 and (lit and (not shot_wise(p) or not p.on_ground) or not lit and off_level(e, p) == 1):
        return 'shoot'                              # it spends its dash on it, or is brought down
    if lit and trick_ready(e) and not (next_trick(e) == 'stealth' and getattr(p, 'wary', False)):
        return 'trick'
    return None


def cue_wrong(e, p, move):
    """The cue to *move* has gone wrong while it was being read: what it asks for would now fail."""
    gap = p.world_x - e.world_x
    if e.stunned > 0 or e.buried != (move == 'come up'):
        return True
    if move == 'come up':
        return rising(e) or not exposed(e, p)
    if move == 'jump':
        return not aiming(p) or not e.on_ground
    if aiming(p) and move != 'dash' or move == 'shoot' and shot_wise(p) and p.on_ground:
        return True
    ready = {'dash': dash_ready, 'shoot': shot_ready, 'trick': trick_ready}[move](e)
    return not ready or gap <= 20 or p.invincible > HUNT_BLINK_LEFT or (
        not exposed(e, p) and not e.rage_active if move == 'dash' else False)


def next_trick(e):
    """The trick it is doing or winding up to, or the one TRICK does next."""
    return e.current_ability or e.telegraph or e.ABILITY_CYCLE[e.ability_cycle_index % len(e.ABILITY_CYCLE)]


def pass_on(e):
    """TRICK passed on to the next one, whether or not it is ready, but never round to the one done last."""
    e.ability_cycle_index += 1
    if next_trick(e) == getattr(e, 'last_trick', None):
        e.ability_cycle_index += 1


def charges(e):
    """How far back each move is, 0 to 1: {'dash', 'shoot', 'trick'}."""
    trick = min(e.ability_cycle_timer / HUNT_TRICK_FRAMES, 1.0 - min(1.0, e.ability_cooldown / HUNT_TRICK_FRAMES))
    return {'dash': 1.0 - min(1.0, e.pounce_cooldown / HUNT_DASH_COOLDOWN),
            'shoot': 1.0 - min(1.0, e.fireball_cooldown / HUNT_SHOT_COOLDOWN),
            'trick': 0.0 if e.current_ability or e.telegraph else max(0.0, trick)}


def panics(p):
    """On its last pip: it spends its dash on you coming near, and hits back sooner."""
    return p.health == 1


def on_ledge(e, p):
    """It is up on a ledge over you, where only your shot gets to it."""
    return p.on_ground and e.y - p.y >= HUNT_DASH_REACH_Y


def refill(e):
    e.pounce_cooldown = e.fireball_cooldown = e.ability_cooldown = 0
    e.ability_cycle_timer = HUNT_TRICK_FRAMES


# ---- the droid -------------------------------------------------------------------------------------
class _NoDice:
    """What the runner bot rolls, in a hunt: whatever it may do, it does."""
    @staticmethod
    def random():
        return 0.0


class HuntBot(bots.RunnerBot):
    """The droid's player: versus's runner bot, with a person's hands and no dice.  The same move in the
    same place gets the same answer, so it can be learnt, and what it can do is lit over its head:

        its dash is lit         it dashes out of your DASH, from your shot and from a PHASE SHIFT coming
                                up.  In RAGE a dodged DASH costs you nothing
                                You under the street, right beneath it, it bolts
        its blaster is lit      it shoots you once you have hung on its tail for HUNT_TAIL_FRAMES
        its trap is lit         it throws that instead, once you have hung on its tail
        neither                 it can only run, and jump your shot as you jump the Phantom's in a chase
                                (the first droids do not)

    It answers HUNT_REACT_FRAMES after you begin, and never to STEALTH: it cannot see
    you, and vanishing is no threat yet.  Hit from it, it listens for you: STEALTH fools each droid once.  It does not fumble its jumps."""
    TRAP_CHANCE = 0                     # never by itself: see __call__
    EDGE_DANGER_PX = EDGE_LAST_PX = -9999       # no one's screen to stay on

    def __init__(self, level='normal', seed=0, habit=None):
        super().__init__(level, seed)
        self.change(habit)              # one of HUNT_HABITS, or two: 'cool+hopper'
        self.spooked = False            # an EASY hunt's: it dashes with you right behind it
        self.t = dict(self.t, miss=0.0, kit=1.0, shoot_at=0)
        self._rng = _NoDice()
        self._could = False
        self._aim = 0                   # frames left of taking aim at you on its tail
        self.gunned = False             # its last dash was through the city's gun's shot
        self._stumble = 0               # frames left of a panicked landing
        self.downed = 0                 # frames left of being shot down: it cannot jump
        self._stood = self._hops = 0    # frames its feet have been on the ground, and hops it has made
        self._told = self._tail = 0     # frames since what you are doing began; and spent on its tail

    def trip(self):
        self._stumble = HUNT_TRIP_FRAMES

    def change(self, habit):
        self.habit = habit
        self.patience = HUNT_QUICK_TAIL_FRAMES if self.has('quick') else HUNT_TAIL_FRAMES

    def has(self, habit):
        return habit in (self.habit or '').split('+')

    def _look(self, sim, seat):
        seen = super()._look(sim, seat)
        if unseen(sim.enemy, seat.player):
            seen['chaser'] = 9999.0
        p, solid = seat.player, sim.world.platforms
        seen['low'] = bots.HORIZON
        if p.on_ground and seen['gap'] < seen['wall'] and self._street_below(p, seen['gap'], solid):
            seen['gap'] = bots.HORIZON              # only the end of a ledge: it runs off it, as a person does
        elif p.on_ground and seen['wall'] < seen['gap']:
            front, feet = p.world_x + p.width / 2 + seen['wall'], p.y
            tops = [r.top for r in [f.get_rect() for f in solid] + [
                o.get_rect() for o in sim.world.obstacles if o.active and o.otype in ('barrier', 'hazard')]
                if r.left - 2 <= front + 4 <= r.right + 2 and r.top < feet - 1 and r.bottom > feet - p.height]
            if tops and feet - min(tops) <= HUNT_LOW_PX:
                seen['low'], seen['wall'] = seen['wall'], bots.HORIZON      # hopped by __call__, not leapt
        p.leap = min(seen['gap'], seen['wall'], seen['low'], *(        # how far off the next thing that takes it off its feet is
            pad.x - p.world_x for pad in sim.world.pads if pad.x > p.world_x - 20))
        for old in self._seen:                      # what it has since passed, or saw from the air, is not jumped at
            for thing in ('gap', 'wall', 'low'):
                if seen[thing] > old[thing] + HUNT_PASSED_PX:
                    old[thing] = seen[thing]
        return seen

    @staticmethod
    def _street_below(p, edge, platforms):
        """Past the edge *edge* px ahead there is street to land on, and no pit for a while."""
        return all(any(f.x <= x <= f.x + f.width and f.y > p.y + 4 and f.height >= 100 for f in platforms)
                   for x in (p.world_x + edge + d for d in range(-20, HUNT_STEP_OFF_PX + 1, 20)))

    def __call__(self, sim, seat):
        e, p = sim.enemy, seat.player
        p.habit = self.habit or ''              # an ACE's changes
        gap = p.world_x - e.world_x
        sees = not unseen(e, p)
        dash, winding = e.pouncing > 0 or rising(e), e.telegraph not in (None, 'stealth')
        shot = any(b.active and 0 < p.world_x - b.x < (b.vx - p.vx) * HUNT_SHOT_DODGE_FRAMES for b in e.fireballs)
        self._told = self._told + 1 if dash or winding else 0
        if self._told <= 1:                     # as its light was when you began, and could have been seen by you
            self._could = dash_lit(p)
        self._tail = self._tail + 1 if sees and 0 < gap < HUNT_TAIL_PX and e.stunned <= 0 else 0
        can_dash = sees and dash_lit(p) and self._could
        can_shoot = sees and p.can_shoot and p.shot_ready
        if self._told >= (HUNT_RISE_REACT_FRAMES if rising(e) else HUNT_REACT_FRAMES)[self.level] and (-HUNT_TAIL_PX if rising(e) else 0) < gap < HUNT_READ_PX:
            if can_dash and dash:
                self._fingers.tap(bots.DASH)
        elif shot and dash_lit(p) and not shot_wise(p):
            self._fingers.tap(bots.DASH)
        elif (e.buried and not rising(e) and abs(gap) < HUNT_RIFT_BOLT_PX and not self.has('cool')
              and sees and dash_lit(p)):
            self._fingers.tap(bots.DASH)
        elif self._tail >= (min(self.patience, HUNT_QUICK_TAIL_FRAMES) if panics(p) else self.patience) and not dash:
            if trap_lit(seat):
                if p.on_ground:
                    self._trap_frames, self._tail = 6, 0        # held back a moment, and thrown
            elif can_shoot and not self._aim:
                self._aim, self._tail = HUNT_AIM_FRAMES + 1, 0
        if self._aim:                               # seen to aim, and then it shoots, from the street
            if not can_shoot or e.stunned > 0:
                self._aim = 0
            elif self._aim > 1:
                self._aim -= 1
            elif p.on_ground:
                self._fingers.tap(bots.SHOOT)
                self._aim = self._tail = 0
        p.aiming = self._aim
        if sees and p.on_ground and self.level != 'easy' and (not can_dash or shot_wise(p)) and not on_ledge(e, p):
            for bolt in e.fireballs:
                if bolt.active and not getattr(bolt, 'caught', False) and 0 < p.world_x - bolt.x < (bolt.vx - p.vx) * HUNT_JUMP_SHOT_FRAMES:
                    bolt.read = True            # it passes under, and does not climb after it
                    self._fingers.tap(bots.JUMP, 10)
        gun = sim.cyber_gun
        coming = gun is not None and any(
            0 < s['wx'] - p.world_x < (p.vx - s['vx']) * HUNT_GUN_DODGE_FRAMES and abs(s['y'] - p.y + p.height / 2) < p.height for s in gun.projectiles)
        heli = sim.heli_bomber
        coming = coming or heli is not None and any(
            b.falling and b.FALL_FRAMES - b.frame == HUNT_GUN_DODGE_FRAMES // 2 and abs(b.target_x - p.world_x) < b.blast_radius + 60 for b in heli.bombs)
        self.gunned = coming and dash_lit(p) or self.gunned and p.dash_timer > 0
        if coming and dash_lit(p):
            self._fingers.tap(bots.DASH)
        if panics(p) and p.on_ground and not self._stood:
            self._stumble = max(self._stumble, HUNT_STUMBLE_FRAMES)
        self._stumble = max(0, self._stumble - 1)
        if rising(e):
            self._reads[('mark', round(e.erupt_x), 0)] = False      # it does not brake for one: it dashes, above
        near = HUNT_JUMPY_PX if self.has('jumpy') else HUNT_PANIC_PX if panics(p) else HUNT_SPOOKED_PX if self.spooked else 0
        self.t['dash_at'] = near if can_dash and not dash else 0
        self._stood = self._stood + 1 if p.on_ground else 0
        if self.has('hopper') and self._stood > HUNT_HOP_RESTS[self._hops % len(HUNT_HOP_RESTS)] and not self._stumble:
            self._fingers.tap(bots.JUMP, 10)
            self._hops, self._stood = self._hops + 1, 0
        late = self._seen[0] if self._seen else None        # as it sees it, a person's moment late
        if late and p.on_ground and late['low'] < self.t['lookahead']:
            self._fingers.tap(bots.JUMP, HUNT_LOW_TAP)
        keys = super().__call__(sim, seat)
        if self._stumble and p.on_ground and p.dash_timer <= 0:
            keys = bots.Held({k for k in (bots.JUMP, bots.DASH, bots.SHOOT, bots.CALL) if keys[k]} | {bots.BACK})
        self.downed = max(0, self.downed - 1)
        return bots.Held({k for k in (bots.DASH, bots.SHOOT, bots.BACK, bots.CALL) if keys[k]}) if self.downed else keys


def droid(n, level):
    """The *n*th droid of a hunt at *level* (0 the first): {'new', 'plays', 'kit', 'pips'}."""
    kind = HUNT_DROIDS[min(len(HUNT_DROIDS) - 1, HUNT_FIRST_DROID[level] + n)]
    return dict(kind, pips=kind['pips'] + HUNT_HARD_PIPS * (level == 'hard'))


def habit(n, level, seed):
    """The habit of the *n*th droid of the hunt of this *seed*, or None: each of HUNT_HABITS comes once
    before any comes again, and later droids have the next as well ('cool+hopper')."""
    k = HUNT_FIRST_DROID[level] + n - HUNT_HABITS_FROM
    if k < 0:
        return None
    order = list(HUNT_HABITS)
    random.Random(f"habits:{seed}").shuffle(order)
    two = HUNT_FIRST_DROID[level] + n >= HUNT_TWO_HABITS_FROM[level]
    return '+'.join(order[(k + i) % len(order)] for i in range(1 + two))


def quarry(n):
    """The *n*th droid of a hunt (0 the first) is a QUARRY: tougher, and worth double time."""
    return n % HUNT_QUARRY_EVERY == HUNT_QUARRY_EVERY - 1 and not ace(n)


def ace(n):
    """The *n*th droid of a hunt (0 the first) is the ACE."""
    return n % HUNT_ACE_EVERY == HUNT_ACE_EVERY - 1


def pace(n):
    """How much faster than at first the street runs with *n* droids down: a step for each quarry."""
    return 1.0 + HUNT_PACE_STEP * min(HUNT_PACE_STEPS, n // HUNT_QUARRY_EVERY)


def takedown_s(n):
    """The seconds the *n*th takedown (1 the first) gives back: a little less each time, so a hunt ends."""
    return max(HUNT_TAKEDOWN_MIN_S, HUNT_TAKEDOWN_S - HUNT_TAKEDOWN_STEP_S * (n - 1))


def clean_s(n, droids=0):
    """The seconds the *n*th clean hit in a row gives, with *droids* already down: whole ones, as the clock shows."""
    given = HUNT_CLEAN_S + HUNT_CHAIN_S * (min(n, HUNT_CHAIN_MAX) - 1) - HUNT_CLEAN_STEP_S * droids
    return max(HUNT_CLEAN_MIN_S, float(int(given + 0.5)))


class HuntRules:
    """A hunt's rules, stepped inside SimCore (sim.rules) as versus's are."""
    pad = HuntPad

    def __init__(self, level='normal', seed=0):
        self.level, self.seed = level, seed
        self.left = round(HUNT_CLOCK_S * FPS)       # frames on the clock
        self.frames = 0
        self.droids = 0                             # taken down
        self.hits = 0                               # landed by you...
        self.clean = 0                              # ...of them for HUNT_CLEAN_PIPS...
        self.chain = self.best_chain = 0            # ...and of those in a row, until one of your moves is answered
        self.dodged = 0                             # times its perfect dash left you staggering
        self.baited = 0                             # ...and times it was spent on a shot
        self.events = []
        self.over = None
        self.bot = None
        self.since = 0                              # frames since anything of yours landed
        self.fresh = 0                              # frames left of a droid's arrival
        self._answered = False                      # the dash it is in has been called what it was
        self._pan = 0.0                             # px the camera is moving a frame
        self.took_down = []                         # the skin of each one taken down
        self.fallen = None                          # the last one taken down, as it was
        self._was = {}                              # your body as the frame began
        self._dash = 0                              # frames left in which what you meet, your dash hit
        self._watch = 0                             # frames until a DASH that has met no one is called that
        self._air = False                           # it was in the air as the frame began
        self._near = None                           # the nearest your dash has come: (px off, how far above you, blinking, where it was)
        self._called = False                        # the dash you are in has been told what it missed
        self.missed_at = None                       # (x, y) of the droid as the last one came nearest
        self.health = HUNT_PIPS
        self.met = set()                            # the habits of the droids already down
        self.erred = set()                          # what you have got wrong with this droid...
        self.again = False                          # ...and whether the last of it was for a second time
        self.gave = True                            # the last clean hit was earned, and paid time
        self.given, self.paid = 0, False            # what the last clean hit gave, and whether it was a bait's
        self._pinned = (None, 0.0, 0)               # the droid, where it is, and frames it has hung there
        self._still, self._x = 0, None              # frames you have been stopped, and where
        self._owed = 0                              # a dodged DASH's stagger, served once its lunge has been seen
        self._drew = HUNT_BAIT_PIPS                 # what drawing its dash out is worth
        self._bait = 0                              # frames left in which a clean DASH is paid for the bait
        self._drop_at = 0.0
        self._drop_to = None                        # how far down a droid shot off its ledge must come to be clear of it
        self.gift = False                           # its dash is spent by a trip of its own: a hit then pays no time
        self._trips = False                         # it is about to, at the next clear stretch of street
        self._caught = False                        # a shot of yours on its way caught it off its feet...
        self._throw = 0                             # frames a clean hit has yet to throw the droid on
        self.coins = 0                              # picked up by you
        self.held = 0                               # shots that kept a spent dash down...
        self.kept = False                           # ...and whether the last hit was one
        self.took = 0                               # the pips the last hit took
        self.late = False                           # the last hit was a DASH its dash had come back for
        self.struck = False                         # this droid has been hit by you
        self.last = None                            # frames left to finish it in, the clock out (HUNT_LAST_S)

    @property
    def marked(self):
        """The marks round the droid are shown: for the first few of a hunt, to learn by, more of an EASY one."""
        return self.droids < self._to_mark or self.new_habit

    @property
    def new_habit(self):
        """This droid plays in a way none before it in this hunt did, and you have not hit it yet."""
        return not self.struck and bool(set(filter(None, (self.kind['habit'] or '').split('+'))) - self.met)

    @property
    def _to_mark(self):
        return HUNT_EASY_MARKED_DROIDS if self.level == 'easy' else HUNT_MARKED_DROIDS

    def _give(self, seconds, whole=False):
        """Time back, as much as the clock has room for, or the *whole* of it: the whole seconds it took."""
        given = int(seconds) if whole else max(0, min(int(seconds), int(HUNT_CLOCK_MAX_S - self.left / FPS)))
        self.left += given * FPS
        return given

    @property
    def clock(self):
        """Frames left, as the clock shows them."""
        return self.left if self.last is None else self.last

    # ---- the droid in front of you -----------------------------------------------------------
    @property
    def kind(self):
        kind, big, top = droid(self.droids, self.level), quarry(self.droids), ace(self.droids)
        plays = habit(self.droids, self.level, self.seed)
        if big and 'cool' not in (plays or '').split('+'):     # no shot draws a QUARRY's dash out: your tricks have to
            plays = '+'.join(['cool'] + (plays or '').split('+')[:1]).strip('+')
        return dict(kind, habit=plays, quarry=big, ace=top, skin=HUNT_ACE_SKIN if top else kind['skin'],
                    unmarked=self.droids == self._to_mark,
                    pips=kind['pips'] + HUNT_ACE_PIPS * top)

    def open(self, sim):
        """The first droid, where a chase begins: just in front of you."""
        e = sim.enemy
        e.sprint_mult, e.stun_scale, e.catch_stun = HUNT_SPRINT_MULT, HUNT_STUN_SHARE, HUNT_CATCH_STUN_FRAMES
        refill(e)
        e.ability_cycle_timer = 0               # a trick is earned: none to open every hunt with
        sim.world.laser_gate_chance = HUNT_LASER_GATE_CHANCE
        self._bring(sim, sim.enemy.world_x + HUNT_NEXT_PX)
        self.events = []

    def _bring(self, sim, x, drop=0):
        """The next droid, fresh, at *x* or the first street after it, running."""
        kind, seat = self.kind, sim.seats[1]
        seat.owned_abilities = dict(kind['kit'], skin=kind['skin'])
        was, sim.seat = sim.seat, seat
        sim._reset_seat()
        sim._build_runner(x)
        p = seat.player
        if sim._ground_under(x, p.y) is None:
            sim.respawn_past_gap()
        top = sim._ground_under(p.world_x, p.y)
        if top is not None:
            p.y, p.vy, p.on_ground = float(top - drop), 0.0, not drop
        p.distance = p.world_x - 300.0
        p.health = p.max_health = self.health = kind['pips']
        p.invincible = self.fresh = FPS         # a moment to see it before it can be hit
        sim.seat = was
        self.bot = HuntBot(kind['plays'], f"{self.seed}:{self.droids}", kind['habit'])
        self.bot.spooked = self.level == 'easy'
        p.habit = kind['habit'] or ''
        p.pace = pace(self.droids)
        p.wise, p.aiming = False, 0
        p.wary = kind['quarry'] or kind['ace']  # a QUARRY listens for you from the first
        if p.wary and next_trick(sim.enemy) == 'stealth' and sim.enemy.current_ability is None and sim.enemy.telegraph is None:
            pass_on(sim.enemy)                  # of no use on this one
        self.since, self.struck, self._trips, self.gift = 0, False, False, False
        self.events.append((NEXT, self.droids))

    def keys(self, sim):
        """The keys the droid holds this frame."""
        return self.bot(sim, sim.seats[1])

    # ---- each step ------------------------------------------------------------------------------
    def look(self, sim):
        """The camera: on the droid, as in a chase, further right to leave you room behind it -- but
        never so far on that you are off the screen, nor faster than a chase's."""
        x = min(sim.player.world_x - HUNT_DROID_AT, sim.enemy.world_x - HUNT_YOU_AT)
        x = max(x, sim.enemy.world_x - WIDTH + HUNT_YOU_AT)         # and past it, you are still on it
        step = (x - sim.camera.x) * 0.12            # Camera.follow closes this share of what is left
        step = max(self._pan - HUNT_CAMERA_EASE_PX, min(self._pan + HUNT_CAMERA_EASE_PX, step))
        self._pan = max(-HUNT_CAMERA_PX, min(HUNT_CAMERA_PX, step))
        return sim.camera.x + self._pan / 0.12 + HUNT_DROID_AT, HUNT_DROID_AT

    def before(self, sim):
        self.events, self.missed_at = [], None
        if self.bot is None:
            self.open(sim)
        e, p = sim.enemy, sim.seats[1].player
        self.gift = self.gift and not dash_lit(p)
        if self.since and self.since % round(HUNT_DROUGHT_S * FPS) == 0:
            self._trips = True
        if self._trips and 0 < p.world_x - e.world_x < HUNT_TRIP_PX and abs(e.y - p.y) < HUNT_DASH_CLIMB_PX and p.on_ground and _runs_on(p) and p.dash_timer <= 0 and p.invincible <= 0:
            self._trips, self.gift = False, True        # a mistake of its own, seen: its dash is spent, and it is held back
            self.bot.trip()
            self._shake(p)
            self.events.append((TRIP, p.world_x, p.y))
        e.stunned = min(e.stunned, HUNT_STAGGER_MAX)
        kept, pad = e.__dict__.setdefault('kept', {}), e.pilot
        for move in list(kept):
            kept[move] -= 1
        if e.stunned > 0 and isinstance(pad, HuntPad):          # pressed in a stagger: made as it ends
            if pad.jump:
                e.jump_kept = HUNT_KEPT_FRAMES
            for move in ('dash', 'shoot', 'trick'):
                if getattr(pad, move) and not (move == 'trick' and pad.back):
                    kept[move] = HUNT_KEPT_FRAMES
        up = e.y - p.y
        e.dash_up = up if e.pouncing and 6 < abs(up) < HUNT_DASH_CLIMB_PX and exposed(e, p) else 0.0
        if self._owed and not e.pouncing:
            e.stunned, self._owed = max(e.stunned, self._owed), 0
        yours = e.pouncing and not self._owed and not self._called      # a DASH that may still land
        self._dash = HUNT_DASH_AFTER_FRAMES if yours else max(0, self._dash - 1)
        self._watch = HUNT_VERDICT_FRAMES if yours else max(0, self._watch - 1)
        for field in sim.rubble:                    # its walls break as it goes by: you could not see one coming
            field.armed = False
        self._bring_gun(sim, p)
        if e.rage_active and not e.buried:          # nothing stops you: what stands in your way comes down
            self._break_out(sim, pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height + 4, e.width + 40, e.height - 8))
        self._unwedge(sim, e)
        self._street(sim, e)
        self._thrown(sim, p)
        self._unpin(sim, p)
        self._bolts(e, p)
        self._air = not p.on_ground
        if e.rage_active:                           # nothing its blaster has stops you
            for shot in p.fireballs:
                if shot.active and abs(shot.x - e.world_x) < 60 and abs(shot.y - e.y + e.height / 2) < 50:
                    shot.active = False
                    self.events.append((SHRUG, e.world_x, e.y))
        self._ledged = on_ledge(e, p)
        self._was = dict(dash=self._dash, clean=exposed(e, p), open=p.can_dash and not dash_lit(p),
                         tell=(e.telegraph, e.telegraph_timer), pounce=bool(e.pouncing or e.pounce_tell), dashing=p.dash_timer > 0,
                         shot=e.shot_charge > 0 or any(b.active for b in e.fireballs),
                         winding=any(b.active and not getattr(b, 'told', False) for b in e.fireballs) or e.telegraph not in (None, 'stealth'),
                         phase=e.phase_shift_active, rising=rising(e) or e.erupting, zaps=sim.laser_zaps,
                         shield=p.shield_timer, buried=e.buried, stunned=e.stunned, blast=e.blast_fx[1], slams=sim.downdrafts, spikes=sim.spike_staggers, cooldown=e.attack_cooldown)

    def _city(self, sim, e, p):
        """A bomb that goes off by you staggers you, unless you are in a RAGE or under the street."""
        for b in sim.heli_bomber.bombs if sim.heli_bomber is not None else ():
            if b.exploded and b.explosion_timer <= 1 and not getattr(b, 'seen', False):
                b.seen = True
                if math.hypot(e.world_x - b.world_x, e.y - e.height / 2 - b.y) < b.blast_radius and not e.buried and not e.rage_active:
                    e.stunned = max(e.stunned, HUNT_STAGGER_MAX)
                    self.events.append((MISS, 'bombed', e.world_x, e.y))

    @staticmethod
    def _bring_gun(sim, p):
        """The city's gun comes in where a chase's does.  It fires at the droid, never at you.  The bomber
        comes a district after: at the droid too, but a blast takes whoever is in it."""
        gun, heli = sim.cyber_gun, sim.heli_bomber
        if heli is not None and heli.appear_time == float('inf') and (
                districts.chunk_at(p.world_x) >= HUNT_HELI_FROM_DISTRICT * districts.DISTRICT_CHUNKS + districts.BREATHER_CHUNKS):
            heli.appear_time = sim.game_time
        if gun is not None and gun.appear_time == float('inf') and (
                districts.chunk_at(p.world_x) >= CYBER_GUN_FROM_DISTRICT * districts.DISTRICT_CHUNKS + districts.BREATHER_CHUNKS):
            gun.appear_time, gun.base_threshold = sim.game_time, HUNT_GUN_S

    def _street(self, sim, e):
        """The street is yours as it is the droid's: its pads throw you, its vents lift you, and its coins are
        yours alone, each bringing your moves back sooner."""
        body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
        up = e.stunned <= 0 and not e.buried
        e.lift = max((v.lift_for(body) for v in sim.world.vents), default=0.0) if up else 0.0
        pad = next((q for q in sim.world.pads if up and not e.pouncing and q.catches(body, e.vy)), None)
        if pad is not None:
            pad.fire()
            e.vy, e.on_ground, e.leapt, e.coyote, e.launch_lock = LAUNCH_POWER, False, True, 0, LAUNCH_LOCK_FRAMES
            e.air_jumps, e.pad_fired = VERSUS_PHANTOM_AIR_JUMPS, pad
        for coin in sim.world.coins:
            if up and not coin.collected and math.hypot(coin.x - e.world_x, coin.y - e.y + e.height / 2) < HUNT_COIN_PX:
                coin.collected = True
                e.pounce_cooldown = max(0, e.pounce_cooldown - HUNT_COIN_FRAMES)
                e.fireball_cooldown = max(0, e.fireball_cooldown - HUNT_COIN_FRAMES)
                e.ability_cooldown = max(0, e.ability_cooldown - HUNT_COIN_FRAMES)
                e.ability_cycle_timer += HUNT_COIN_FRAMES
                self.coins += 1
                self.events.append((COIN, coin.x, coin.y))

    def _unwedge(self, sim, e):
        """Under the end of one ledge and against the side of the next, there is room to stand and none to
        hop: a droid is thin enough for the way up between them and you are not.  You climb onto it."""
        stopped = self._x is not None and abs(e.world_x - self._x) < 1 and e.stunned <= 0 and not e.buried
        self._still, self._x = self._still + 1 if stopped else 0, e.world_x
        if self._still < HUNT_WEDGED_FRAMES or not e.pilot.rising:
            return
        half, solid = e.width // 2, self._solids(sim)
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

    def _unpin(self, sim, p):
        """A droid thrown or shot down in among a flight of walls can end with its feet inside one, and
        hang there: stopped so, it is put up on the lowest it is in, a step, and runs on."""
        held = self._pinned[0] is p and abs(p.world_x - self._pinned[1]) < 1 and not p.on_ground
        self._pinned = (p, p.world_x, self._pinned[2] + 1 if held else 0)
        if self._pinned[2] >= HUNT_PINNED_FRAMES:
            body = p.get_rect().inflate(12, 0)
            tops = [r.top for r in self._solids(sim) if r.colliderect(body)]
            if tops:
                p.y, p.vy, p.on_ground = float(max(tops)), 0.0, True

    @staticmethod
    def _solids(sim):
        return [f.get_rect() for f in sim.world.platforms] + [
            o.get_rect() for o in sim.world.obstacles if o.active and o.otype == 'barrier']

    def _bolts(self, e, p):
        """Your shot goes up or down after a droid in the air, or up to one on a ledge."""
        reach = not p.on_ground or on_ledge(e, p)
        for bolt in e.fireballs:
            bolt.vx = abs(bolt.vx)                  # never back the way you came
            if not hasattr(bolt, 'caught'):
                bolt.caught = not p.on_ground       # so it will not jump this one
            self._caught = bolt.active and bolt.caught
            if (reach or bolt.caught) and bolt.active and not bolt.read and 0 < p.world_x - bolt.x < HUNT_BOLT_SEEK_PX:
                off, bolt.climbs = p.y - p.height // 2 - bolt.y, True
                left = max(1.0, (p.world_x - bolt.x) / max(1.0, bolt.vx - p.vx) - 1)       # frames until it is there
                climb = max(HUNT_BOLT_CLIMB_PX, abs(off) / left)
                bolt.y += max(-climb, min(climb, off))

    def _thrown(self, sim, p):
        """A clean hit's droid, thrown on ahead of you, as far as the street is clear."""
        if self._throw <= 0:
            return
        self._throw -= 1
        far = HUNT_THROW_PX * (self._throw + 1) / HUNT_THROW_FRAMES
        body = p.get_rect().move(round(far + max(0.0, p.vx)) + 2, -2)       # and where it runs to by itself this frame
        if body.collidelist(self._solids(sim)) < 0:
            p.world_x += far
        else:
            self._throw = 0

    @staticmethod
    def _under_ledge(sim, p):
        """Where its feet are once it is clear below the ledge it stands on, or None: that is the street."""
        under = [r for r in (f.get_rect() for f in sim.world.platforms if not f.is_ground)
                 if r.left - p.width < p.world_x < r.right + p.width and abs(r.top - p.y) < 6]
        return max(r.bottom for r in under) + p.height + 2 if under else None

    def _fall(self, p):
        """Shot off its ledge, it comes down through it."""
        if self._drop_to is not None:
            self._drop_at = min(self._drop_to, self._drop_at + HUNT_LEDGE_DROP_PX)      # its own: the ledge would put it back up
            p.y, p.vy, p.on_ground = self._drop_at, HUNT_SHOT_DOWN_VY, False
            if p.y >= self._drop_to:
                self._drop_to = None

    def after(self, sim, events):
        self.frames += 1
        self.left -= 1
        if self.last is not None:
            self.left, self.last = 0, self.last - 1
        sim.camera.x = max(0.0, sim.camera.x)
        e, p = sim.enemy, sim.seats[1].player
        e.settling = max(0, getattr(e, 'settling', 0) - 1)
        if getattr(e, 'dash_began', False):         # this frame, and it may have landed in it
            e.dash_began, self._called = False, False
            self._dash, self._watch = HUNT_DASH_AFTER_FRAMES, HUNT_VERDICT_FRAMES
            self._was['dash'] = self._dash
        e.announce_timer = 0                        # the banner that warns a runner: you know what you did
        self.since += 1
        if close_on(e, p) and e.pounce_cooldown > 0:
            e.pounce_cooldown = max(0, e.pounce_cooldown - (HUNT_CLOSE_REFILL - 1))
        self._bait = max(0, self._bait - 1)
        self.fresh = max(0, self.fresh - 1)
        perfect = events[sim.seats[1]]['perfect']
        self._answered = self._answered and p.dash_timer > 0
        self._fall(p)
        if perfect and not self._was['pounce']:
            e.stunned = e.getup = 0                 # it dashed, but not from your DASH: nothing lost by you,
            if e.current_ability is None:           # and the trick you were winding up still comes
                e.telegraph, e.telegraph_timer = self._was['tell']
        if self.bot.gunned and p.dash_timer > 0 and not self._was['dashing'] and not self._was['pounce']:
            self._answered = True
            self._missed('gunned', e)
        elif not self._answered and not self._was['pounce'] and not self._was['rising'] and (
                perfect or p.dash_timer > 0 and not self._was['dashing'] and (
                    self._was['winding'] or self._was['phase'] or self.bot.has('jumpy'))):
            self._answered = True
            self.baited += 1
            self._bait, self._drew = HUNT_BAIT_FRAMES, HUNT_BAIT_PIPS
            p.wise = p.wise or self._was['shot']            # once: it knows your shot now
            for bolt in e.fireballs:
                bolt.told = True                    # that shot has done its work...
            self._missed('baited', e)
        elif perfect and self._was['pounce'] and e.rage_active:
            e.stunned = e.pounce_tell = e.pouncing = e.pounce_cooldown = 0      # nothing stops a RAGE: again, at once
            self._answered = True
            self.baited += 1
            self._missed('raged', e)
        elif perfect and self._was['pounce']:
            self.dodged += 1
            self._owed, e.stunned, e.pounce_tell = e.stunned, 0, 0      # it lunges at where the droid was, and staggers
            e.pouncing = e.pouncing or DASH_DURATION
            e.attack_cooldown = max(e.attack_cooldown, e.pouncing + 2)
            self._missed('dodged', e)
        elif sim.laser_zaps > self._was['zaps']:
            self._missed('zapped', e)
        elif self._was['phase'] and not e.phase_shift_active and p.health >= self.health:
            off = p.world_x - e.erupt_x
            if (p.dash_timer > 0 or self._was['dashing']) and shot_wise(p):       # no shot does it: this is how
                self.baited += 1
                self._bait, self._drew = HUNT_BAIT_FRAMES, HUNT_BAIT_PIPS
                e.stunned = 0                   # it spent its dash on it: yours to strike, not a miss
                self._missed('baited', e)
            else:
                self._missed('clear' if p.dash_timer > 0 or self._was['dashing'] else 'high' if e.erupt_y - p.y >= PHASE_ERUPT_HEIGHT
                             else 'behind' if off > 0 else 'ahead', e)
        elif p.health >= self.health:
            self._whiff(e, p)
        for power in sim.world.powerups:            # yours if you get to it first: every move back
            if not power.collected and abs(power.x - e.world_x) < 45 and abs(power.y - e.y + e.height / 2) < 55 and not e.buried:
                power.collected = True
                refill(e)
                self.events.append((TOOK, e.world_x, e.y))
        if e.erupting and self._was['buried']:
            self._break_out(sim, e.erupt_rect().inflate(e.width, 0))
        for bolt in e.fireballs:                    # your shot, gone past it
            if bolt.active and bolt.x - p.world_x > 25 and not getattr(bolt, 'told', False):
                bolt.told = True
                if not self._answered:
                    held = bolt.read and p.can_dash and not dash_lit(p)
                    if held:                    # busy jumping it: a spent dash starts over, as when one lands
                        p.dash_cooldown = p.dash_cooldown_now = p.dash_cooldown_max
                    if bolt.read and not held and shot_wise(p) and dash_lit(p):
                        self._missed('wise', e)
                        continue
                    self.events.append((MISS, 'held' if held else 'jumped' if bolt.read else 'wide', e.world_x, e.y))
        self._city(sim, e, p)
        if self._was['shield'] > 1 and p.shield_timer <= 0 and (self._was['dash'] or e.rage_active) and p.health >= self.health:
            # your DASH broke its shield: nothing missed, and it is shaken out of its dash, yours to strike
            self._near, self._watch, self._dash, self._called = None, 0, 0, True
            p.invincible = min(p.invincible, HUNT_BLINK_LEFT)
            self._shake(p)
            e.pouncing = e.pounce_cooldown = 0      # and at once, as it is told to you
            self.events = [ev for ev in self.events if ev[0] != MISS] + [(MISS, 'shield', e.world_x, e.y)]
        if e.stunned > self._was['stunned'] + 1 and p.health >= self.health and not any(ev[0] == MISS for ev in self.events):
            why = ('shot' if e.blast_fx[1] > self._was['blast'] else 'slammed' if sim.downdrafts > self._was['slams']
                   else 'spiked' if sim.spike_staggers > self._was['spikes'] else 'shield' if e.attack_cooldown > self._was['cooldown'] else None)
            if why:                                 # nothing holds you that is not said
                self.events.append((MISS, why, e.world_x, e.y))
        if p.health < self.health:
            yours, clean, bonus, down = p.last_hurt_by in YOURS, False, 0, None
            if p.last_hurt_by == 'phantom_shot' and (self._air or self._ledged or self._caught):
                p.health += 1                       # brought down and opened, not worn down: that is for a DASH
            if yours:
                clean = p.last_hurt_by == 'phantom' and (self._was['phase'] or bool(self._was['dash'] and self._was['clean']))
                if clean:
                    self.paid = bool(self._bait and self._was['dash'])
                    p.health -= (HUNT_STREAK_PIPS if self.chain + 1 >= HUNT_STREAK else HUNT_CLEAN_PIPS) - 1
                    p.health -= self._drew * self.paid
                    self._bait = 0
                if not clean and e.rage_active and p.last_hurt_by == 'phantom':       # nothing stops a RAGE
                    p.health -= HUNT_RAGE_PIPS - 1
                self.took = self.health - max(0, p.health)      # what is said of it
                self.hits += 1
                if ace(self.droids) and p.health > 0:           # another habit with every hit
                    now = HUNT_HABITS.index(self.bot.habit.split('+')[0]) if self.bot.habit else -1
                    self.bot.change(HUNT_HABITS[(now + 1) % len(HUNT_HABITS)])
                self.struck = True
                self.clean += clean
                if e.current_ability == 'stealth':
                    p.wary = True               # fooled once: it listens for you from now on
                self.late = bool(self._was['dash']) and not clean
                if clean and self._was['dash']:
                    e.pounce_cooldown = min(e.pounce_cooldown, round(HUNT_DASH_COOLDOWN * (1 - HUNT_REFUND)))
                if clean:
                    self.chain += not self.gift
                    self.best_chain = max(self.chain, self.best_chain)
                    bonus = self.given = 0 if self.gift else self._give(clean_s(self.chain, self.droids))
                    self.gave = not self.gift
                    if self.gave:
                        self._shake(p)
                    elif p.can_dash:
                        p.dash_cooldown = 0         # a trip is one hit: it is up, and outlined again
                self.since, self._near, self._dash, self._watch, self._trips, self.gift = 0, None, 0, 0, False, False
                p.invincible = min(p.invincible, HUNT_BLINK_FRAMES)
                if p.last_hurt_by == 'phantom_shot' and (self._air or self._ledged) and p.health > 0:
                    self._drop_to = self._under_ledge(sim, p) if self._ledged else None
                    self._drop_at = p.y
                    p.vy, p.invincible = HUNT_SHOT_DOWN_VY, HUNT_SHOT_DOWN_BLINK
                    self.bot.downed = HUNT_DOWN_FRAMES
                    self._shake(p)              # caught in the air, whatever it knows: its dash is gone
                    down = DOWN
                elif p.last_hurt_by == 'phantom_shot' and self._caught and p.health > 0:
                    self._shake(p)              # it had just come down: it trips on it
                    self.bot.trip()
                    down = TRIP
                self.kept = p.last_hurt_by == 'phantom_shot' and self._was['open'] and p.health > 0
                if self.kept:
                    self.held += 1                  # shot with its dash spent: it stays spent, and pays as a bait does
                    p.dash_cooldown = p.dash_cooldown_now = p.dash_cooldown_max
                    self._bait, self._drew = HUNT_BAIT_FRAMES, HUNT_BAIT_PIPS
            if p.last_hurt_by in ('cyber_gun', 'bomb'):
                p.invincible = min(p.invincible, HUNT_BLINK_LEFT)          # no shield against a DASH
            if not yours and p.health <= 0:
                p.health = 1                                    # the street wears it down: only you finish it
                if p.last_hurt_by == 'pit':
                    was, sim.seat = sim.seat, sim.seats[1]
                    sim.respawn_past_gap()
                    p.y, p.on_ground = p.y - HUNT_PIT_DROP_PX, False        # dropped back in, not there from one frame to the next
                    sim.seat = was
            if p.last_hurt_by == 'phantom' and e.rage_active:
                e.interrupt()                                   # a RAGE is good for one hit
            if p.last_hurt_by == 'phantom':
                e.pouncing = e.pounce_tell = e.getup = 0        # the dash found it: no breath lost
            if clean:
                e.stunned = e.knockback = 0
                e.world_x = max(e.world_x, self._x)             # you keep your ground, and it is thrown on
                e.vx = min(e.vx, max(0.0, p.vx))                # ...and your burst goes into it, not after it
                self._throw = HUNT_THROW_FRAMES
            elif yours:
                self._throw = HUNT_THROW_FRAMES // 3            # a plain one: it flinches
            if p.health <= 0:
                self._takedown(sim, e, p, clean, bonus)
            else:
                self.events.append((HIT, p.last_hurt_by, p.world_x, p.y, clean))
                if down:
                    self.events.append((down, p.world_x, p.y))      # said last, so that it is what is read
        if self.fallen is not p:
            self.health = sim.seats[1].player.health
        if self.last is not None:
            self.left = 0
            if self.last <= 0:
                self.last, self.over = 0, 'time'
        elif self.left <= 0:
            self.left = 0
            if self.struck:
                self.last = round(HUNT_LAST_S * FPS)            # one more chance, at this one, and nothing holding you from it
                self._owed = e.stunned = e.knockback = e.getup = 0
                refill(e)
                self.events.append((LAST, self.droids))
            else:
                self.over = 'time'

    @staticmethod
    def _shake(p):
        """Whatever dash it had, or was getting back, starts over."""
        if p.can_dash:
            p.dash_cooldown = p.dash_cooldown_now = p.dash_cooldown_max

    def _missed(self, why, e):
        self._near, self._dash, self._watch = None, 0, 0
        if why in COSTS:
            self.chain, self.again = 0, why in self.erred
            self.erred.add(why)
            self.left -= round(COSTS[why] * (HUNT_AGAIN if self.again else 1) * FPS)
            if self.last is not None:
                self.last = 0                       # the last chance is one chance
        self.events.append((MISS, why, e.world_x, e.y))

    @staticmethod
    def _break_out(sim, column):
        """You, up through the street or in a RAGE, through whatever stands in *column*."""
        for o in list(sim.world.obstacles):
            if o.active and column.colliderect(o.get_rect()):
                if o.group is not None:
                    sim._shatter_bulkhead(o.group)
                elif o.otype == 'barrier':
                    sim._smash_wall(o)
                else:
                    o.active = False

    def _whiff(self, e, p):
        """Your dash, followed to its end: what it came nearest to, if it met no one."""
        if self._watch > HUNT_VERDICT_FRAMES - HUNT_DASH_AFTER_FRAMES:
            off, up = p.world_x - e.world_x, e.y - p.y
            if self._near is None or abs(off) < abs(self._near[0]):
                self._near = (off, up, p.invincible > 0, (p.world_x, p.y))
        if self._near is None:
            return
        off = p.world_x - e.world_x
        past = abs(off) > max(40, abs(self._near[0]) + HUNT_PAST_PX) and (off < 0 or not e.pouncing)       # not while it is over you: it may come down
        if (past and self._watch or self._watch == 1) and e.rage_active:
            self._near, self._watch, self._called, e.pounce_cooldown = None, 0, True, 0      # nothing stops a RAGE, a miss least of all
        elif past and self._watch or self._watch == 1:
            off, up, safe, self.missed_at = self._near
            self._called = True
            why = ('high' if up >= HUNT_DASH_CLIMB_PX else 'short' if abs(off) >= HUNT_NEAR_MISS_PX else 'close' if abs(off) >= 40 else 'high' if up >= HUNT_DASH_REACH_Y else 'low' if up <= -HUNT_DASH_REACH_Y
                   else 'blinking' if safe else 'close')
            self._missed(why, e)

    def _takedown(self, sim, e, p, clean, bonus):
        """Its last pip: time back, your moves back, and the next one ahead."""
        self.took_down.append(self.kind['skin'])
        self.met |= set(filter(None, (self.kind['habit'] or '').split('+')))
        self.erred = set()
        self.droids += 1
        e.settling = HUNT_SETTLE_FRAMES
        if self.last is not None:
            self.last = 0
        self._throw, self._owed, self._drop_to = 0, 0, None
        big = quarry(self.droids - 1) or ace(self.droids - 1)               # all of it, past the most the clock holds
        given = self._give(takedown_s(self.droids) * (1 + big), whole=big)
        self.events.append((TAKEDOWN, p.last_hurt_by, p.world_x, p.y, given + bonus, clean))      # all it gave: what is said
        self.fallen = p
        sim.sound.play('explosion')
        e.interrupt()
        e.stunned = e.knockback = e.getup = e.jammed = 0        # nothing holds you from the next chase
        refill(e)
        self._bring(sim, max(p.world_x, e.world_x) + HUNT_NEXT_PX, HUNT_DROP_PX)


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


def coins(droids):
    """What a hunt that took *droids* down pays."""
    return sum(HUNT_COINS * (HUNT_COINS_ACE if ace(n) else HUNT_COINS_QUARRY if quarry(n) else 1) for n in range(droids))


WALL = tuple(d['skin'] for d in HUNT_DROIDS) + (HUNT_ACE_SKIN,)     # one of each to take, over every hunt played


def taken(stats):
    """How many of each of WALL you have ever taken down: {skin: n}."""
    kept = stats.get('hunt_taken') or {}
    return {skin: int(kept.get(skin, 0)) for skin in WALL}


def record_taken(stats, skins):
    """Add a hunt's takedowns; the ones never taken before it."""
    before, kept = taken(stats), stats.setdefault('hunt_taken', {})
    for skin in skins:
        kept[skin] = kept.get(skin, 0) + 1
    return {skin for skin in skins if not before[skin]}


def record_best(stats, level, droids, hits):
    """Keep it if it is the best at this level -- the droids, then the hits; True if it is a new best."""
    before = best(stats, level)
    if (droids, hits) <= (before or (0, 0)):
        return False
    stats.setdefault('hunt_droids', {})[level] = [droids, hits]
    return True


assert set(HUNT_FIRST_DROID) == set(DIFFICULTY)
assert all(k['plays'] in bots.LEVELS for k in HUNT_DROIDS)
