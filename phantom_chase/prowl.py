"""The Phantom as a person hunts with it (phantom_chase/hunt.py; CHECKLIST #60): its body and moves.

The street is the runners' to fear, not its own: it goes through walls, floats over pits, and
flows up what it cannot go through.  What it has is one button a move:

    POUNCE     (DASH)          a leap at the runner it has marked, in the air as on the ground.
                               A catch gives it straight back: a pack is caught one after another
    SHOT       (SHOOT)         a bolt that knocks a runner down, and one out of the air
    DIVE       (DOWN, held)    under the street, and up through it when let go
    VANISH     (BREAKTHROUGH)  gone, and out ahead of the next runner, unseen, facing them
    NIGHTMARE  (SUPER)         bought with the terror its catches make: huge, and two of it.
                               Whoever it touches falls, and POUNCE is a swipe, from both sides
                               at once, that has everyone in its way

A Prowl is kept on the Phantom's body (ChaserEnemy.prowl, None for every other Phantom).  It
moves the body and says what was asked of it; who is caught is the rules' (hunt.HuntRules.turn).
"""

import math

import pygame

from phantom_chase.tuning import (GRAVITY, HUNT_AIR_JUMPS, HUNT_AMBUSH_TAG_FRAMES, HUNT_DIVE_COOLDOWN_S,
                                  HUNT_DIVE_MARK_FRAMES, HUNT_DIVE_PACE, HUNT_DIVE_S, HUNT_FLOW_FRAMES,
                                  HUNT_FLOW_PACE, HUNT_HIT_GRACE_S, HUNT_HIT_STUN, HUNT_JUMP,
                                  HUNT_LEAP, HUNT_NIGHTMARE_PACE, HUNT_NIGHTMARE_S, HUNT_PACE,
                                  HUNT_POUNCE_COOLDOWN_S, HUNT_POUNCE_FRAMES, HUNT_POUNCE_PACE,
                                  HUNT_POUNCE_REST_FRAMES, HUNT_POUNCE_REST_PACE, HUNT_POUNCE_TELL_FRAMES,
                                  HUNT_SHOT_COOLDOWN_S, HUNT_SHOT_TELL_FRAMES, HUNT_SWIPE_COOLDOWN_S,
                                  HUNT_SWIPE_FRAMES, HUNT_TERROR,
                                  HUNT_VANISH_COOLDOWN_S, HUNT_VANISH_S, PHASE_ERUPT_FRAMES)

FPS = 60
GROUND_Y = 620.0
POUNCE, SHOT, DIVE, VANISH, NIGHTMARE = MOVES = ('pounce', 'shot', 'dive', 'vanish', 'nightmare')
COOLDOWN = {POUNCE: round(HUNT_POUNCE_COOLDOWN_S * FPS), SHOT: round(HUNT_SHOT_COOLDOWN_S * FPS),
            DIVE: round(HUNT_DIVE_COOLDOWN_S * FPS), VANISH: round(HUNT_VANISH_COOLDOWN_S * FPS)}
DIVE_KEY = pygame.K_k           # what the sim reads it from: the hunt's shell puts DOWN on it (hunt_game)


class ProwlPad:
    """What the hunt's player asks of the Phantom this frame."""
    __slots__ = ('back', 'jump', 'pounce', 'shot', 'dive', 'under', 'vanish', 'nightmare')
    BACK, JUMP = (pygame.K_LEFT,), (pygame.K_SPACE, pygame.K_UP)
    DASH, SHOOT = (pygame.K_LSHIFT, pygame.K_RSHIFT), (pygame.K_f,)
    BREAK, SUPER, DOWN = (pygame.K_b,), (pygame.K_q,), (DIVE_KEY,)

    def __init__(self, back=False, jump=False, pounce=False, shot=False, dive=False, under=False, vanish=False,
                 nightmare=False):
        self.back, self.under = back, under                                 # held
        self.jump, self.pounce, self.shot, self.dive = jump, pounce, shot, dive     # pressed this frame
        self.vanish, self.nightmare = vanish, nightmare

    @classmethod
    def read(cls, keys, before=None):
        def held(k, codes):
            return k is not None and any(k[code] for code in codes)

        def pressed(codes):
            return held(keys, codes) and not held(before, codes)
        return cls(back=held(keys, cls.BACK), jump=pressed(cls.JUMP), pounce=pressed(cls.DASH),
                   shot=pressed(cls.SHOOT), dive=pressed(cls.DOWN), under=held(keys, cls.DOWN),
                   vanish=pressed(cls.BREAK), nightmare=pressed(cls.SUPER))


class Prowl:
    """What a hunting Phantom is doing beyond standing somewhere."""

    def __init__(self):
        self.full = 5.25                        # a runner's full speed now (HuntRules sets it)
        self.haste = 1.0                        # how fast its moves come back: faster in the frenzy
        self.wait = dict.fromkeys(COOLDOWN, 0.0)
        self.terror = 0.0
        self.lock = None                        # the runner a pounce would go for now (HuntRules keeps it)
        self.prey = None                        # ...and the one this pounce is going for
        self.way = 1                            # the way it is going
        self.rest = self.flow = 0
        self.hidden = 0                         # frames left unseen
        self.ambush = 0                         # frames in which a pounce is still an ambush
        self.ambushing = False                  # ...this one was
        self.lurking = False                    # stood ahead of them, waiting
        self.under_for = 0                      # frames of the dive it can still stay under
        self.nightmare = 0                      # frames of it left
        self.swipe = False                      # this pounce is the nightmare's
        self.grace = 0
        self.dived_from = 0.0
        self.trail = []                         # where it has just been, while it is quick: (x, y)
        self.events = []                        # this step's: (what, ...) for the rules and the shell

    # ---- the moves' clocks ---------------------------------------------------------------
    @staticmethod
    def busy(e):
        return e.stunned > 0 or e.phase_shift_active

    def ready(self, e, move):
        """Can it use *move* now?"""
        if self.busy(e):
            return False
        if move == NIGHTMARE:
            return self.terror >= HUNT_TERROR and not self.nightmare
        return self.wait[move] <= 0 and not (move == POUNCE and (e.pounce_tell or e.pouncing))

    def share(self, move):
        """How far *move* is back, 0-1."""
        if move == NIGHTMARE:
            return min(1.0, self.terror / HUNT_TERROR)
        return 1.0 - max(0.0, self.wait[move]) / COOLDOWN[move]

    def scare(self, much):
        if not self.nightmare:
            self.terror = min(float(HUNT_TERROR), self.terror + much)

    # ---- its turn ------------------------------------------------------------------------
    def turn(self, e, platforms, particles):
        """One frame of it: what was asked, then its body."""
        self.events = []
        pad = e.pilot
        for move in self.wait:
            self.wait[move] = max(0.0, self.wait[move] - self.haste)
        self.grace, self.ambush, self.flow = max(0, self.grace - 1), max(0, self.ambush - 1), max(0, self.flow - 1)
        if self.hidden:
            self.hidden -= 1
            if not self.hidden:
                self._show(e)
        if self.nightmare:
            self.nightmare -= 1
            if not self.nightmare:
                e.rage_active, e.current_ability, e.ability_timer = False, None, 0
                self.events.append(('nightmare_over',))
        if e.stunned > 0:
            e.stunned -= 1
            e.vx *= 0.8
            self._fall(e, platforms)
            return
        if e.phase_shift_active:
            self._under(e, pad, platforms, particles)
            return
        if pad.nightmare and self.ready(e, NIGHTMARE):
            self._wake(e)
        if pad.vanish and self.ready(e, VANISH):
            self.wait[VANISH] = COOLDOWN[VANISH]
            self.events.append(('vanish',))             # where to is the rules': they know who is ahead
        if pad.dive and self.ready(e, DIVE):
            self._go_under(e)
            return
        if pad.shot and self.ready(e, SHOT):
            self.wait[SHOT] = COOLDOWN[SHOT]
            e.shot_charge = HUNT_SHOT_TELL_FRAMES + 1
        if e.shot_charge:
            e.shot_charge -= 1
            if not e.shot_charge:
                self.events.append(('fire',))
        self._go(e, pad)
        self._fall(e, platforms, floats=bool(e.pouncing))
        quick = e.pouncing or self.nightmare or self.flow
        self.trail = (self.trail + [(e.world_x, e.y)])[-7:] if quick else self.trail[1:]
        e.surge = 1.2 if quick and not e.pouncing else 0.0

    def _go(self, e, pad):
        """Its feet, or the leap that takes their place."""
        if not (e.pounce_tell or e.pouncing):
            if self.lurking and self.hidden and not pad.jump:
                self.way = -1
            else:
                self.lurking = False
                self.way = -1 if pad.back else 1
        if pad.pounce and self.ready(e, POUNCE):
            self.prey = self.lock
            self.ambushing = bool(self.hidden or self.ambush)
            if self.prey is not None:
                self.way = 1 if self.prey.world_x >= e.world_x else -1
            self.swipe = bool(self.nightmare)
            self.wait[POUNCE] = HUNT_SWIPE_COOLDOWN_S * FPS if self.swipe else COOLDOWN[POUNCE]
            e.pounce_tell = HUNT_POUNCE_TELL_FRAMES
            self.lurking = False
            self.events.append(('pounce',))
        e.facing = self.way
        if pad.jump and not e.pouncing and (e.on_ground or e.air_jumps > 0):
            if not e.on_ground:
                e.air_jumps -= 1
            e.vy, e.on_ground = HUNT_JUMP, False
            self.events.append(('jump',))
        pace = HUNT_NIGHTMARE_PACE if self.nightmare else HUNT_PACE
        if self.flow:
            pace *= HUNT_FLOW_PACE
        if self.rest:
            self.rest -= 1
            pace *= HUNT_POUNCE_REST_PACE
        if e.pounce_tell:
            e.pounce_tell -= 1
            if not e.pounce_tell:
                e.pouncing = HUNT_SWIPE_FRAMES if self.swipe else HUNT_POUNCE_FRAMES
                self._show(e)
        elif e.pouncing:
            e.pouncing -= 1
            self._leap(e)
            if not e.pouncing:
                self.missed(e)
            return
        want = 0.0 if self.lurking else self.way * self.full * pace
        e.vx += max(-2.2, min(2.2, want - e.vx))

    def _leap(self, e):
        """Straight at the runner it marked, and past where they were if they are gone."""
        speed = self.full * HUNT_POUNCE_PACE * (0.75 if self.swipe else 1.0)
        prey = self.prey
        if prey is None:
            e.vx, e.vy = self.way * speed, 0.0 if e.on_ground else e.vy * 0.6
            return
        dx, dy = prey.world_x - e.world_x, prey.y - e.y
        far = max(1.0, math.hypot(dx, dy))
        if dx * self.way < -30:                 # it has gone by them
            self.prey = None
            return
        step = min(speed, far)
        e.vx, e.vy = dx / far * step, dy / far * step
        if dy < 0 or e.y < GROUND_Y - 2:
            e.on_ground = False

    def missed(self, e):
        e.pouncing = 0
        e.vx = self.way * self.full * HUNT_PACE
        self.prey = None
        if self.swipe:
            self.swipe = False
            return
        self.rest = HUNT_POUNCE_REST_FRAMES
        self.events.append(('missed',))

    def caught(self, e, leap=True):
        """It has one: the pounce is back at once, and it springs on from there."""
        self.wait[POUNCE] = 0.0
        self.ambush = 0                         # one ambush, not one after another
        self.rest, self.flow, self.prey, self.swipe = 0, HUNT_FLOW_FRAMES, None, False
        if e.pouncing or e.pounce_tell:
            e.pouncing = e.pounce_tell = 0
            e.vx = self.way * self.full * HUNT_PACE * HUNT_FLOW_PACE
        if leap:
            e.vy, e.on_ground, e.air_jumps = HUNT_LEAP, False, HUNT_AIR_JUMPS

    def bounced(self, e):
        """Off a shield: thrown back a little, and the pounce soon back."""
        e.pouncing = 0
        self.prey = None
        self.wait[POUNCE] = COOLDOWN[POUNCE] * 0.25
        e.vx, e.vy, e.on_ground = -self.way * self.full * 0.5, HUNT_LEAP * 0.8, False

    # ---- the body ------------------------------------------------------------------------
    @staticmethod
    def _fall(e, platforms, floats=False):
        """Its place, and what is under it.  The street holds it up over a pit; a roof or a ledge
        is a floor from above, and from below or the side it flows up over the edge."""
        before = e.y
        if not floats:
            e.vy += GRAVITY
        e.world_x += e.vx
        e.y += e.vy
        e.on_ground = False
        for p in platforms:
            if p.is_ground or not p.x - 12 <= e.world_x <= p.x + p.width + 12:
                continue
            if before <= p.y + 2 and e.y >= p.y and e.vy >= 0:
                e.y, e.vy, e.on_ground = float(p.y), 0.0, True
            elif p.y < e.y and e.y - e.height < p.y + p.height and p.y > e.y - 150 and not floats:
                e.y = max(float(p.y), min(e.y, before) - 17.0)
                e.vy = 0.0
                e.on_ground = e.y <= p.y
        if e.y >= GROUND_Y:
            e.y, e.vy, e.on_ground = GROUND_Y, 0.0, True
        if e.on_ground:
            e.air_jumps = HUNT_AIR_JUMPS

    # ---- the dive ------------------------------------------------------------------------
    def _go_under(self, e):
        self.wait[DIVE] = COOLDOWN[DIVE]
        self._show(e)
        e.pounce_tell = e.pouncing = e.shot_charge = 0
        e.phase_shift_active, e.mark_frames = True, HUNT_DIVE_MARK_FRAMES
        e.rift_path = []
        self.under_for = round(HUNT_DIVE_S * FPS)
        self.dived_from = e.world_x
        e.ability_timer = PHASE_ERUPT_FRAMES + HUNT_DIVE_MARK_FRAMES + 2       # short of its mark
        e.y, e.vy, e.on_ground = GROUND_Y, 0.0, True
        self.events.append(('dive',))

    def _under(self, e, pad, platforms, particles):
        """One frame under the street: on while DOWN is held, then its mark, then up."""
        if self.under_for:
            self.under_for -= 1
            self.way = e.facing = -1 if pad.back else 1
            e.vx = self.way * self.full * HUNT_DIVE_PACE
            e.world_x += e.vx
            e.rift_path = (e.rift_path + [(e.world_x, e.y)])[-90:]
            particles.emit_trail(e.world_x, e.y - 2, (0, 150, 255), 1, 3)
            if pad.under and self.under_for:
                return
            self.under_for = 0
            e.erupt_x, e.erupt_y = e.world_x, GROUND_Y
            e.ability_timer = PHASE_ERUPT_FRAMES + HUNT_DIVE_MARK_FRAMES
            self.events.append(('mark',))
            return
        e.ability_timer -= 1
        if e.ability_timer <= 0:
            e.phase_shift_active, e.ability_timer = False, 0
            e.vx, e.vy = self.way * self.full * HUNT_PACE, HUNT_LEAP
            e.on_ground, e.air_jumps = False, HUNT_AIR_JUMPS
            self.events.append(('risen',))
            return
        if e.ability_timer == PHASE_ERUPT_FRAMES:
            self.events.append(('erupt',))
        if e.ability_timer <= PHASE_ERUPT_FRAMES:
            e.y = GROUND_Y - 105 * (1.0 - (e.ability_timer - 1) / PHASE_ERUPT_FRAMES)
            e.on_ground = False

    # ---- vanishing, and the nightmare ----------------------------------------------------
    def vanish_to(self, e, x, y, turned):
        """Gone from here, and there: *turned* to face who is coming."""
        self.events.append(('gone', e.world_x, e.y))
        e.world_x, e.y, e.vx, e.vy = float(x), float(y), 0.0, 0.0
        e.pounce_tell = e.pouncing = e.shot_charge = 0
        self.wait[POUNCE] = 0.0
        self.rest = 0
        self.hidden, self.lurking = round(HUNT_VANISH_S * FPS), turned
        self.way = e.facing = -1 if turned else 1
        e.current_ability, e.ability_timer, e.stealth_alpha = 'stealth', self.hidden, 38
        self.trail = []

    def _show(self, e):
        """Seen again."""
        if e.current_ability == 'stealth':
            e.current_ability, e.ability_timer, e.stealth_alpha = None, 0, 255
            self.ambush = HUNT_AMBUSH_TAG_FRAMES
        self.hidden, self.lurking = 0, False

    def _wake(self, e):
        self.terror, self.nightmare = 0.0, round(HUNT_NIGHTMARE_S * FPS)
        self._show(e)
        e.current_ability, e.ability_timer, e.rage_active = 'rage', self.nightmare, True
        self.events.append(('nightmare',))

    def shot_down(self, e):
        """A gunner's bolt: staggered, unless it is what nothing stops.  True if it was."""
        if self.nightmare or self.grace or e.phase_shift_active:
            return False
        self._show(e)
        e.stunned = HUNT_HIT_STUN
        self.grace = HUNT_HIT_STUN + round(HUNT_HIT_GRACE_S * FPS)
        e.pounce_tell = e.pouncing = e.shot_charge = 0
        self.prey = None
        e.vx, e.vy = -self.way * 5.0, -5.0
        return True
