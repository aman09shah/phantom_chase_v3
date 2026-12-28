"""The runners a hunt is after (phantom_chase/hunt.py; CHECKLIST #60): what each kind is, what it
knows, and the bot that runs it.

Four kinds, each with an answer to a pounce of its own, and more than one way round it:

    runner   a dash, out of a pounce's way or a shot's, if it knows the Phantom is there
    gunner   stands its ground: aims (a line of light), then shoots, or shoots into a pounce
    shield   a pounce bounces off and breaks it
    flyer    hovers over the street, out of a dive's reach, and climbs out of a pounce's
    mark     the gold one: a runner worth six, and only here a while

A dash, a climb or a shot SPENT (being crowded, shot at, or shooting) leaves it open for
HUNT_NOW_S, and a pounce then is a feat (hunt.FEATS): so are taking one that is aiming at you, one
that has no idea, one about to get away, and two at once.

And a mood, which is what they do about it: CALM (jogging), ALERT (it knows: a "!" says so),
FEAR (it saw one of them caught: it runs, or falls over, and does nothing clever) and DOWN
(knocked over).  Out of their sight -- vanished, or under the street -- they calm down again.

They run as a pack: one who sees another down goes back to help them up, and has nothing ready
while it does; a shield keeps to the back, between the rest and the Phantom, and those who came in
together stay together.  One who has been hunted long enough makes a break for it, flat out, and gets
away if it is let.  And a pack no one is caught from turns on the Phantom, and fires together.
"""

import random

from phantom_chase import bots
from phantom_chase.tuning import (GRAVITY, HUNT_ALERT_PACE, HUNT_CLIMB_S, HUNT_CLIMB_UP, HUNT_JETS_S,
                                  HUNT_NOW_PACE, HUNT_NOW_S, HUNT_RALLY_TELL_S, HUNT_SUNK_UP, HUNT_CALM_PACE, HUNT_DOWN_FRAMES, HUNT_DOWN_PACE,
                                  HUNT_FEAR_DOWN, HUNT_FEAR_PACE, HUNT_FLYER_UP, HUNT_GUN_FAR, HUNT_GUN_NEAR,
                                  HUNT_BREAK_PACE, HUNT_GUN_RELOAD_S, HUNT_HELP_FRAMES, HUNT_HELP_PACE,
                                  HUNT_LOST_FRAMES, HUNT_PREY, HUNT_REAR_PACE, HUNT_SCATTER, HUNT_SHOT_TAG_S, HUNT_SIGHT_PX)

FPS = 60
GROUND_Y = 620.0
RUNNER, GUNNER, SHIELD, FLYER, MARK = KINDS = ('runner', 'gunner', 'shield', 'flyer', 'mark')
CALM, ALERT, FEAR, DOWN = 'calm', 'alert', 'fear', 'down'
DASHERS = (RUNNER, MARK)
PACE = {CALM: HUNT_CALM_PACE, ALERT: HUNT_ALERT_PACE, FEAR: HUNT_FEAR_PACE, DOWN: HUNT_DOWN_PACE}
SKIN = {RUNNER: 'cyan', GUNNER: 'crimson', SHIELD: 'cobalt', FLYER: 'green', MARK: 'gold'}
BUMP_GRACE = 100                # frames after it is knocked down before it can be again
BAIT_PX, BAIT_FRAMES = 150, 14  # the Phantom this near for this long: it dashes clear


def loadout(kind):
    """What a runner of *kind* is fitted with: the game's own moves, the double jump and the dash."""
    return {'double_jump': 1, 'dash': 2 if kind in DASHERS else 0}


class Prey:
    """One runner in the hunt: its kind, what it knows, and what it is about to do."""

    def __init__(self, kind, level, rng):
        self.kind, self.level, self.t, self.rng = kind, level, HUNT_PREY[level], rng
        self.mood = CALM
        self.noticed = 0            # frames it has had the Phantom in sight
        self.lost = 0               # ...and that it has not
        self.left = 0               # frames of the fear or the fall left
        self.steady = 0             # frames before it can be knocked down again
        self.shield = kind == SHIELD
        self.aloft = kind == FLYER
        self.aiming = 0             # frames until a gunner shoots; 0: it is not aiming
        self.reload = 0
        self.dodge_in = None        # frames until it answers a pounce: a dash out of its way, or a shot into it
        self.pressed = 0            # frames the Phantom has been right behind it
        self.dash = False           # this frame's
        self.tagged = 0             # frames in which a catch is the shot's
        self.told = None            # what it had ready when it was shot down
        self.under = None           # ...and what it had as the Phantom went under the street, or vanished
        self.open = 0               # frames left in which what kept it safe is just spent: the time to pounce
        self.struck = False         # it is down by the Cyber Gun, a bomb, or another shot into it
        self.climb = self.jets = 0  # a flyer: frames of its climb left, and until its jets are back
        self.sights = False         # it was aiming at the Phantom as that went under, vanished or fired
        self.rallying = False       # turned on the Phantom with the rest: it fires once, whatever it is
        self.mate = None            # who it came in with: (their Prey, their body, px ahead of them)
        self.gone = False           # out of the round
        self.nerve = 0              # frames it has stood being hunted
        self.breaking = False       # it has had enough: flat out for the edge of the screen
        self.spread = 1.0           # how fast it bolts
        self.hop = False            # ...and whether it leaps as it does
        self.helping = False        # it has gone back for one who is down
        self.age = 0
        self.gait = rng.uniform(0.95, 1.05)     # no two run quite alike

    # ---- what it can do ------------------------------------------------------------------
    def answer(self, p):
        """What it has ready for a pounce it sees coming: 'dash', 'gun', or None.  Used, it is a while
        coming back, and that is when to take it."""
        if self.shield:
            return 'shield'
        if self.helping or self.breaking:
            return None
        if self.can_dodge(p):
            return 'dash'
        if self.kind == GUNNER and self.mood == ALERT and not self.reload:
            return 'gun'
        if self.aloft and self.mood == ALERT and not self.jets:
            return 'jets'
        return None

    def spend(self, open_=True):
        """What kept it safe is used up: *open_*, unless it went on getting out of a pounce's way."""
        self.open = round(HUNT_NOW_S * FPS) if open_ else 0

    def can_dodge(self, p):
        return self.kind in DASHERS and self.mood == ALERT and p.dash_cooldown <= 0 and p.dash_timer <= 0

    def sees(self, e, p):
        gone = e.prowl.hidden or e.phase_shift_active
        return not gone and abs(p.world_x - e.world_x) < HUNT_SIGHT_PX

    # ---- what happens to it --------------------------------------------------------------
    def startle(self):
        """It knows: at once."""
        if self.mood == CALM:
            self.mood, self.lost = ALERT, 0

    def frighten(self):
        """It saw one of them caught."""
        if self.mood == DOWN or self.rallying:      # it has made its stand
            return
        self.aiming, self.dodge_in, self.rallying, self.open = 0, None, False, 0
        if self.rng.random() < HUNT_FEAR_DOWN and not self.aloft:
            self.knock()
        else:
            self.mood, self.left = FEAR, round(self.t['fear_s'] * FPS)
            self.spread, self.hop = self.rng.uniform(*HUNT_SCATTER), self.rng.random() < 0.5

    def knock(self, frames=HUNT_DOWN_FRAMES):
        """Knocked off its feet, or out of the air."""
        self.mood, self.left, self.aloft = DOWN, frames, False
        self.nerve, self.breaking = 0, False
        self.steady = frames + BUMP_GRACE
        self.aiming, self.dodge_in, self.rallying, self.open, self.climb = 0, None, False, 0, 0

    def rally(self, wait):
        """Round on the Phantom with the rest of them, and fire *wait* frames after the first does."""
        self.mood, self.lost, self.rallying = ALERT, 0, True
        self.aiming = round(HUNT_RALLY_TELL_S * FPS) + wait

    def shot(self, p, struck=False):
        """The Phantom's bolt: whatever kept it safe is gone, and it is down.  What it had ready is
        remembered (told): the catch that follows is judged by it.  *struck*: by something better
        than a bolt, and that catch is clean whatever it had."""
        self.told = self.told or self.answer(p) or ('air' if self.aloft else None)
        self.sights = self.sights or self.aiming > 0
        self.struck = self.struck or struck
        self.shield = False
        self.knock()
        self.tagged = round(HUNT_SHOT_TAG_S * FPS)

    # ---- each frame ----------------------------------------------------------------------
    def update(self, e, p, over, crowded=False, friend=None, rear=False):
        """What it knows now, and what it does about it, before it moves.  *over*: is it on the
        screen?  A gunner only shoots from where it can be seen to.  *crowded*: another is just in
        front of it, and it eases off rather than run in their footprints.  *friend*: (px to one who is
        down near it, their Prey), if it can go to them.  *rear*: others are by it, for a shield to cover.
        True as it fires."""
        self.age += 1
        self.dash = False
        self.steady, self.tagged = max(0, self.steady - 1), max(0, self.tagged - 1)
        self.open, self.jets, self.climb = max(0, self.open - 1), max(0, self.jets - 1), max(0, self.climb - 1)
        self.reload = max(0, self.reload - 1)
        if not self.tagged:
            self.told, self.struck, self.sights = None, False, self.sights and self.under is not None
        if self.open < HUNT_NOW_S * FPS - 12 and self.answer(p):       # it has it back
            self.open = 0
        gap = abs(p.world_x - e.world_x)
        if self.mood in (FEAR, DOWN):
            self.left -= 1
            if self.left <= 0:
                self.mood, self.noticed, self.lost = ALERT, self.t['notice'], 0
        elif self.sees(e, p):
            self.lost = 0
            self.noticed += 1
            if self.noticed >= self.t['notice']:
                self.mood = ALERT
        else:
            self.lost += 1
            if self.lost >= HUNT_LOST_FRAMES:
                self.mood, self.noticed = CALM, 0
        if (self.nerve or self.mood == ALERT) and over and self.kind != MARK:
            self.nerve += 1
            self.breaking = self.breaking or self.nerve > self.t['nerve_s'] * FPS
        self.helping = friend is not None and self.mood in (CALM, ALERT) and not self.aloft and not self.breaking
        # a dash: out of a pounce's way, or clear of a Phantom that has been on its heels
        near = (self.can_dodge(p) or self.answer(p) == 'jets' and e.y < GROUND_Y - 40) and not self.helping and self.sees(e, p) and gap < BAIT_PX
        self.pressed = self.pressed + 1 if near else 0
        if self.dodge_in is not None:
            self.dodge_in -= 1
            if self.dodge_in <= 0:
                had, self.dodge_in = self.answer(p), None
                self.dash = had == 'dash'
                if had == 'jets':
                    self._rise()
                if had == 'gun':
                    self.aiming, self.reload = 0, round(HUNT_GUN_RELOAD_S * FPS)
                    return True                     # into it as it comes
        elif self.pressed >= BAIT_FRAMES:
            self.pressed = 0
            self.spend()
            if self.aloft:
                self._rise()
            else:
                self.dash = True
        fired = False
        if self.rallying:
            self.aiming -= 1
            if self.aiming <= 0:
                self.aiming, self.rallying, fired = 0, False, over and self.sees(e, p)
                if self.kind == GUNNER:
                    self.reload = round(HUNT_GUN_RELOAD_S * FPS)
                    self.spend()
        elif self.kind == GUNNER:
            sure = (self.mood == ALERT and not self.helping and not self.breaking and over and self.sees_far(e, p) and HUNT_GUN_NEAR < gap < HUNT_GUN_FAR)
            if self.aiming:
                self.aiming -= 1
                if not sure:
                    self.aiming = 0
                elif not self.aiming:
                    fired, self.reload = True, round(HUNT_GUN_RELOAD_S * FPS)
                    self.spend()
            elif sure and not self.reload and p.on_ground:
                self.aiming = self.t['aim']
        p.pace = PACE[self.mood] * self.gait * (0.55 if self.aiming else 1.0) * (0.85 if crowded else 1.0)
        if self.mood == FEAR:
            p.pace *= self.spread
        elif self.breaking:
            p.pace = HUNT_BREAK_PACE
        elif self.helping:                      # it waits for them to come up, or goes to them, and has them on their feet
            ahead, other = friend
            p.pace = HUNT_HELP_PACE if ahead < 40 else PACE[ALERT]
            if abs(ahead) < 60:
                other.left -= HUNT_HELP_FRAMES
        elif self.open and self.mood == ALERT:
            p.pace = HUNT_NOW_PACE
        elif rear and self.shield and self.mood == ALERT:
            p.pace *= HUNT_REAR_PACE
        if self.aloft:                          # it rides its jets at a height of its own
            up = HUNT_FLYER_UP + HUNT_CLIMB_UP if self.climb else HUNT_SUNK_UP if self.jets else HUNT_FLYER_UP
            want, quick = GROUND_Y - up + 10 * self.rng.uniform(-0.1, 0.1), 15.0 if self.climb else 7.0
            p.vy = max(-quick, min(quick, (want - p.y) * 0.16)) - GRAVITY
            p.on_ground, p.jet, p.jet_fuel, p.jet_fuel_max = False, 1.0, 60, 60
        return fired

    def _rise(self):
        """A flyer's jets, all at once: up out of reach, and then down to where it can be had."""
        self.climb, self.jets = round(HUNT_CLIMB_S * FPS), round(HUNT_JETS_S * FPS)

    def sees_far(self, e, p):
        """A gunner's aim holds further than it notices from, along its own height."""
        return not (e.prowl.hidden or e.phase_shift_active) and abs(p.y - e.y) < 260


class PreyBot:
    """The keys a runner in the hunt holds: over what is coming, and its dash when Prey says so."""

    LOOK = {'easy': 95, 'normal': 100, 'hard': 105}     # px ahead it jumps from, at the street's first pace

    def __init__(self):
        self._fingers = bots._Fingers()

    def __call__(self, sim, seat, prey):
        p, fingers = seat.player, self._fingers
        if p is None or seat.out:
            return bots.Held()
        if prey.aloft:
            return bots.Held()
        world, held = sim.world, set()
        front = p.world_x + p.width / 2
        if any(gate.can_open and gate.in_zone(front) for gate in world.lasers):
            held.add(bots.BACK)
        look = self.LOOK[prey.level] * max(0.7, p.vx / 6.0)
        if p.on_ground:
            if min(bots.gap_ahead(p, world.platforms), bots.wall_ahead(p, world.platforms, world.obstacles)) < look:
                fingers.tap(bots.JUMP, 12)
        elif p.jumps_left > 0:
            falling = p.vy > 0 and not bots._ground_under(world.platforms, p.world_x, p.y)
            if falling or (p.vy > -2 and bots.wall_ahead(p, world.platforms, world.obstacles) < 4):
                fingers.tap(bots.JUMP, 10)
        if prey.dash:
            fingers.tap(bots.DASH)
        if prey.hop:                            # it bolts, over nothing at all
            prey.hop = False
            if p.on_ground:
                fingers.tap(bots.JUMP, 12)
        return bots.Held(fingers.held(held))


def kind_for(seconds, rng, weights, starts):
    """A kind for a runner who comes in *seconds* into the round: the ones that have come in by
    then (*starts*), as often as *weights* has them."""
    pool = [k for k in weights if starts.get(k, 0.0) <= seconds]
    return rng.choices(pool, [weights[k] for k in pool])[0]


def stream(seed):
    return random.Random(f"prey:{seed}")
