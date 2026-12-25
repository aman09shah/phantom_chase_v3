"""The Phantom as a person plays it in the HUNT: its moves (CHECKLIST #42).

Playing it was a runner's game seen from behind: pinned at the left edge, with a second cursor to
steer.  Here the screen is the Phantom's and the moves are the ones a runner already knows from
running from it, one button each, all of them going the way it faces:

    POUNCE   (DASH)          a lunge: what makes the catch.  Missed, it is a beat slower
    SHOT     (SHOOT)         held to charge, let go to fire: whoever it hits is slowed
    RAGE     (BREAKTHROUGH)  flat out for a while, and through the street's walls
    DIVE     (SUPER)         under the street while it is held, up through it when let go
    STEALTH  (DOWN)          unseen: a runner does not run from what they cannot see

Each comes back on its own clock, and a catch brings them all back at once: a hunt played well
runs from one catch into the next.  The street is as real for it as for a runner: a wall stops it,
a pit and spikes cost it time.

A Prowl is the state of it, kept on the Phantom's body (ChaserEnemy.prowl, None for every other
Phantom); ChaserEnemy.update calls it where a pilot's turn comes.  Every number is in tuning.py.
"""

import math

import pygame

from phantom_chase import blaster_art
from phantom_chase.tuning import (BASE_SCROLL_SPEED, FULL_SPEED_MULT, HUNT_AIR_JUMPS, HUNT_BUMP_FRAMES,
                                  HUNT_BUMP_PACE, HUNT_DIVE_COOLDOWN_S, HUNT_DIVE_MARK_FRAMES, HUNT_DIVE_PACE,
                                  HUNT_DIVE_S, HUNT_DIVE_SPENT_FRAMES, HUNT_FALL_STUN, HUNT_HIT_GRACE_S,
                                  HUNT_HIT_STUN, HUNT_PACE,
                                  HUNT_POUNCE_COOLDOWN_S, HUNT_POUNCE_FRAMES, HUNT_POUNCE_PACE,
                                  HUNT_POUNCE_REST_FRAMES, HUNT_POUNCE_REST_PACE, HUNT_RAGE_COOLDOWN_S, HUNT_RAGE_PACE,
                                  HUNT_RAGE_S, HUNT_SHOT_COOLDOWN_S, HUNT_SPIKE_STUN, HUNT_STEALTH_COOLDOWN_S,
                                  HUNT_STEALTH_S, HUNT_TURN_PACE, PHANTOM_SHOT_TELL_FRAMES, PHASE_ERUPT_FRAMES, PHASE_ERUPT_STREET_WIDTH,
                                  PIT_RESPAWN_IN, VERSUS_POUNCE_HOP, VERSUS_POUNCE_TELL_FRAMES)

FPS = 60
PHANTOM_REACH_PX = 40           # it catches whoever is this near (ChaserEnemy.check_contact)
POUNCE, SHOT, RAGE, DIVE, STEALTH = MOVES = ('pounce', 'shot', 'rage', 'dive', 'stealth')
COOLDOWN_S = {POUNCE: HUNT_POUNCE_COOLDOWN_S, SHOT: HUNT_SHOT_COOLDOWN_S, RAGE: HUNT_RAGE_COOLDOWN_S,
              DIVE: HUNT_DIVE_COOLDOWN_S, STEALTH: HUNT_STEALTH_COOLDOWN_S}
STEALTH_KEY = pygame.K_k        # what the sim reads it from: the hunt's shell puts DOWN on it (hunt_game)


class ProwlPad:
    """What the hunt's player asks of the Phantom this frame, from the buttons a runner plays with."""
    __slots__ = ('back', 'lift', 'jump', 'pounce', 'shot', 'charge', 'rage', 'dive', 'down', 'stealth')
    BACK, JUMP = (pygame.K_LEFT,), (pygame.K_SPACE, pygame.K_UP)
    DASH, SHOOT = (pygame.K_LSHIFT, pygame.K_RSHIFT), (pygame.K_f,)
    BREAK, SUPER, HIDE = (pygame.K_b,), (pygame.K_q,), (STEALTH_KEY,)

    def __init__(self, back=False, lift=False, jump=False, pounce=False, shot=False, charge=False, rage=False,
                 dive=False, down=False, stealth=False):
        self.back, self.lift, self.charge, self.down = back, lift, charge, down     # held
        self.jump, self.pounce, self.shot = jump, pounce, shot                      # pressed this frame
        self.rage, self.dive, self.stealth = rage, dive, stealth

    @classmethod
    def read(cls, keys, before=None):
        def held(k, codes):
            return k is not None and any(k[code] for code in codes)

        def pressed(codes):
            return held(keys, codes) and not held(before, codes)
        return cls(back=held(keys, cls.BACK), lift=held(keys, cls.JUMP), jump=pressed(cls.JUMP),
                   pounce=pressed(cls.DASH), shot=pressed(cls.SHOOT), charge=held(keys, cls.SHOOT),
                   rage=pressed(cls.BREAK), dive=pressed(cls.SUPER), down=held(keys, cls.SUPER),
                   stealth=pressed(cls.HIDE))


class Prowl:
    """What a hunting Phantom has beyond its body: its moves' clocks and what the street did to it."""

    def __init__(self):
        self.full = BASE_SCROLL_SPEED * FULL_SPEED_MULT     # a runner's full speed now (HuntRules sets it)
        self.wait = dict.fromkeys(MOVES, 0)                 # frames until each can be used again
        self.way = 1                # the way its pounce goes: settled as it crouches
        self.rest = 0               # frames left of the beat after a pounce
        self.bumped = 0             # frames left slowed by a wall it ran into
        self.grace = 0              # frames until a runner's bolt can stagger it again
        self.diving = 0             # frames of a dive it can still stay under
        self.shots = 0              # how many it has fired: a bot reads each once
        self.events = []            # this step's: 'bump', 'fell', a move's name as it is used

    # ---- the moves' clocks ---------------------------------------------------------------
    def ready(self, e, move):
        """Can it use *move* now?"""
        return (self.wait[move] <= 0 and e.stunned <= 0 and e.jammed <= 0 and not e.phase_shift_active
                and not (move == RAGE and e.rage_active) and not (move == STEALTH and self.hidden(e))
                and not (move == POUNCE and (e.pounce_tell or e.pouncing))
                and not (move == SHOT and e.shot_charge))

    def share(self, move):
        """How far *move* is back, 0-1."""
        return 1.0 - self.wait[move] / (COOLDOWN_S[move] * FPS)

    def _use(self, e, move):
        if move in (RAGE, STEALTH, DIVE) and e.current_ability is not None:
            e._end_ability()                    # one of these at a time: the new one takes over
        self.wait[move] = round(COOLDOWN_S[move] * FPS)
        self.events.append(move)

    def refresh(self):
        """A catch: every move is back."""
        self.wait = dict.fromkeys(MOVES, 0)
        self.rest = self.bumped = 0

    # ---- its turn ------------------------------------------------------------------------
    def tick(self, e):
        """The start of its turn, whatever holds it: the clocks run, and a move asked for begins."""
        self.events = []
        self.grace = max(0, self.grace - 1)
        for move in MOVES:
            self.wait[move] = max(0, self.wait[move] - 1)
        pad = e.pilot
        if pad.rage and self.ready(e, RAGE):
            self._use(e, RAGE)
            e.current_ability, e.ability_timer, e.rage_active = 'rage', round(HUNT_RAGE_S * FPS), True
            e.ability_started = 'rage'
        elif pad.stealth and self.ready(e, STEALTH):
            self._use(e, STEALTH)
            e.current_ability, e.ability_timer = 'stealth', round(HUNT_STEALTH_S * FPS)
            e.ability_started = 'stealth'
        elif pad.dive and self.ready(e, DIVE):
            self._use(e, DIVE)
            e.pounce_tell = e.pouncing = e.shot_charge = 0
            e.current_ability, e.phase_shift_active, e.ability_started = 'phase_shift', True, 'phase_shift'
            e.mark_frames, e.spent_frames = HUNT_DIVE_MARK_FRAMES, HUNT_DIVE_SPENT_FRAMES
            e.rift_path, e.seized = [], None
            self.diving = round(HUNT_DIVE_S * FPS)
            self._stay_under(e)

    @staticmethod
    def _stay_under(e):
        """Held short of its mark: the ability's clock takes a frame off before each turn of a dive."""
        e.ability_timer = e.mark_frames + PHASE_ERUPT_FRAMES + 2

    def steer(self, e):
        """Its feet: on at its pace, back with HOLDBACK, and the pounce over both."""
        pad, full = e.pilot, self.full
        e.current_action = 'pilot'
        e.facing = self.way if e.pounce_tell or e.pouncing else -1 if pad.back else 1
        if e.on_ground:
            e.air_jumps = HUNT_AIR_JUMPS
        if pad.pounce and self.ready(e, POUNCE):
            self._use(e, POUNCE)
            e.pounce_tell, self.way = VERSUS_POUNCE_TELL_FRAMES, e.facing
        if e.pounce_tell:                   # crouched, still going: what a runner reads
            e.pounce_tell -= 1
            if not e.pounce_tell:
                e.pouncing = HUNT_POUNCE_FRAMES
                if e.on_ground:
                    e.vy, e.on_ground = VERSUS_POUNCE_HOP, False
        elif e.pouncing:
            e.pouncing -= 1
            if not e.pouncing:
                self.rest = HUNT_POUNCE_REST_FRAMES
        pace = HUNT_RAGE_PACE if e.rage_active else HUNT_PACE
        if self.rest:
            self.rest -= 1
            pace *= HUNT_POUNCE_REST_PACE
        if self.bumped:
            self.bumped -= 1
            pace *= HUNT_BUMP_PACE
        if e.facing < 0:
            pace *= HUNT_TURN_PACE
        e.target_vx = e.facing * full * pace
        if e.pouncing:
            e.vx = e.target_vx = e.facing * full * HUNT_POUNCE_PACE
        if pad.jump and (e.on_ground or e.air_jumps > 0):
            if not e.on_ground:
                e.air_jumps -= 1
            e.vy, e.on_ground = e.jump_power * (1.0 if e.on_ground else 0.85), False

    def aim(self, e, fire):
        """The shot: charging from the press, and gone once it is charged and SHOOT is let go."""
        if e.shot_charge:
            if e.shot_charge > 1:
                e.shot_charge -= 1
            elif not e.pilot.charge:
                e.shot_charge = 0
                self.shots += 1
                fire(e.facing).number = self.shots
        elif e.pilot.shot and self.ready(e, SHOT):
            self._use(e, SHOT)
            e.shot_charge, e.shot_charge_started = PHANTOM_SHOT_TELL_FRAMES, True

    def dive(self, e, platforms, obstacles, particles):
        """One frame under the street: on while SUPER is held, then its mark, then up."""
        e.vx = e.vy = 0.0
        e.on_ground, e._stood_on = True, None
        if self.diving:
            self.diving -= 1
            e.facing = -1 if e.pilot.back else 1
            e.world_x += e.facing * self.full * HUNT_DIVE_PACE
            e.y = e._street_near(e.world_x, platforms)[1]
            e.rift_path = (e.rift_path + [(e.world_x, e.y)])[-90:]
            particles.emit_trail(e.world_x, e.y - 2, (0, 150, 255), 1, 3)
            if e.pilot.down and self.diving:
                self._stay_under(e)
                return
            self.diving = 0
            e.world_x, e.y = e._street_near(e.world_x, platforms, obstacles)
            e.erupt_x, e.erupt_y = e.world_x, e.y
            e.ability_timer = e.mark_frames + PHASE_ERUPT_FRAMES
            e.phase_event = 'mark'
            return
        e.rise()

    def hit(self, e, bolts, particles, sound):
        """A runner's bolts: one staggers it, briefly, and then it has a moment's grace.  Held as long as
        the game's Phantom is, a hunt was spent stood still (ten seconds of a 75 s round)."""
        for fb in bolts:
            if not fb.active or math.hypot(fb.x - e.world_x, fb.y - (e.y - e.height // 2)) >= 35:
                continue
            fb.active = False
            particles.emit(fb.x, fb.y, 8, blaster_art.spark_colour(getattr(fb.owner, 'blaster_skin', None)),
                           speed=(2, 6), life=(8, 18), size=(2, 5))
            if e.rage_active or self.grace:
                sound.play('static_click')
                continue
            self.grace = HUNT_HIT_STUN + round(HUNT_HIT_GRACE_S * FPS)
            e.stunned = max(e.stunned, HUNT_HIT_STUN)
            e.stun_count += 1
            e.shot_charge = e.pounce_tell = e.pouncing = 0
            e.blast_fx = ('flinch', blaster_art.IMPACT_FRAMES['flinch'])
            sound.play('enemy_hit')
            self.events.append('hit')
            return True
        return False

    # ---- the street, to it ---------------------------------------------------------------
    def bump(self, e, speed):
        """It ran into a wall's face at *speed*: stopped, and slow to get going."""
        if abs(speed) > self.full * 0.5 and not self.bumped:
            self.bumped = HUNT_BUMP_FRAMES
            e.pouncing = 0
            self.events.append('bump')
        e.vx = 0.0

    def fell(self, e, platforms):
        """Down a pit: it climbs out past it, and has lost the time that takes."""
        ahead = [p for p in platforms if p.is_ground and p.x + p.width > e.world_x]
        if ahead:
            street = min(ahead, key=lambda p: p.x)
            e.world_x = float(max(e.world_x, street.x + e.width / 2 + PIT_RESPAWN_IN))
            e.y = float(street.y)
        else:
            e.y = float(e.erupt_y)
        e.vx = e.vy = 0.0
        e.on_ground = True
        e.interrupt()
        e.stunned = max(e.stunned, HUNT_FALL_STUN)
        self.events.append('fell')

    def spiked(self, e):
        """Onto spikes: staggered."""
        e.stunned = max(e.stunned, HUNT_SPIKE_STUN)
        self.events.append('spiked')

    def pounce_reach(self, runner_vx):
        """How far ahead a runner at *runner_vx* can be and still be caught by a pounce begun now."""
        gained = (VERSUS_POUNCE_TELL_FRAMES * HUNT_PACE + HUNT_POUNCE_FRAMES * HUNT_POUNCE_PACE) * self.full
        return PHANTOM_REACH_PX + gained - (VERSUS_POUNCE_TELL_FRAMES + HUNT_POUNCE_FRAMES) * runner_vx

    def comes_up_under(self, e, runner):
        """Let go of a dive now, would it come up into *runner* as they are running?"""
        there = runner.world_x + runner.vx * (HUNT_DIVE_MARK_FRAMES + PHASE_ERUPT_FRAMES / 2)
        return abs(there - e.world_x) < (PHASE_ERUPT_STREET_WIDTH + runner.width) / 2

    # ---- what a runner sees of it --------------------------------------------------------
    @staticmethod
    def hidden(e):
        return e.current_ability == 'stealth' and e.ability_timer > 0 and not e.shot_charge

    @staticmethod
    def untouchable(e):
        """Through spikes and a laser's beam, as a runner's dash is."""
        return e.pouncing > 0 or e.buried
