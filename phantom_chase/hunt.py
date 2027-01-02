"""The HUNT: the chase from the other side (PLAY > HUNT).  You are the Phantom, a droid runs from you,
and every rule is the chase's own, so whoever has played it knows them:

    you catch it, or your shot lands     it loses a pip and is safe while it blinks, and you are thrown back
    it dashes                            you go through it; a perfect dash staggers you
    its shot, its trap                   stun you, as yours do the Phantom
    its Reversal                         turns on you: run, or it strikes you
    a laser gate, spikes, a downdraft,
    the rubble of a bulkhead it broke,
    the Cyber Gun, a bomb                stagger you
    its pips are gone                    the hunt is over: you caught it

Nothing else is counted, and nothing here changes what a hit is worth.  The city brings all it brings in a
chase, only sooner, for a hunt is shorter.  How far it got is what a hunt is
measured by: the less, the better.

What this module holds is your hands and its head.  hands.Pad is your keys: the droid's own run, jump, dash
and HOLDBACK, the Phantom's shot, its three tricks (a PHASE SHIFT yours to steer), each on a key of its own, and
its two set pieces, the AMBUSH and the SPLIT, for a meter that pips and coins fill.  HuntBot holds the
droid's keys as a person would and rolls no dice, so what it does can be learnt.  HuntRules puts the two on
a street, watches what the sim does to each, and says so (its events); it makes no rule of its own.
"""

from collections import Counter

from phantom_chase import bots, districts, hands
from phantom_chase.hands import (COIN, KEYS, MOVES, POWER, POWERS, TRICKS, ambush_spot, answers, charges, clocks, dash_lit, free, outfit, ready,  # noqa: F401
                                 rising, under, unseen)
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (ARMOR_PIPS_PER_LEVEL, BOMB_BLAST_RADIUS, CYBER_GUN_THRESHOLD_MIN_S, DIFFICULTY,
                                  HELI_DOORS_OPEN_S, HELI_DROP_INTERVAL_MIN_S, HUNT_AIM_FRAMES, HUNT_AMBUSH_DASH_PX,
                                  HUNT_AMBUSH_JUMP_FRAMES, HUNT_AMBUSH_SEEN_FRAMES, HUNT_BOMB_SEEN_FRAMES, HUNT_CALM_FRAMES,
                                  HUNT_CAMERA_EASE_PX, HUNT_CAMERA_PX, HUNT_CUED, HUNT_DASH_AT, HUNT_DROID_AT, HUNT_GATE_CHANCE,
                                  HUNT_GATE_DASH_PX, HUNT_FEAT_COINS, HUNT_FEAT_POWER, HUNT_GATES_FROM_CHUNK, HUNT_GUN_FROM_CHUNK,
                                  HUNT_GUNS_FIRST_S, HUNT_HELI_FROM_CHUNK, HUNT_HIT_READIES_DASH, HUNT_JUMP_GUN_FRAMES,
                                  HUNT_JUMP_SHOT_FRAMES, HUNT_KIT, HUNT_LOW_PX, HUNT_LOW_TAP, HUNT_PASSED_PX, HUNT_PINNED_FRAMES,
                                  HUNT_POWER_COIN, HUNT_POWER_PIP, HUNT_RAMP, HUNT_RANKS, HUNT_REACT_FRAMES, HUNT_REVERSAL_PX,
                                  HUNT_REVERSAL_S, HUNT_REVERSAL_TELL_FRAMES, HUNT_SHOT_REACT_FRAMES, HUNT_SPIKES_FROM_CHUNK,
                                  HUNT_START_PX, HUNT_STEP_OFF_PX, HUNT_TAIL_FRAMES, HUNT_TAIL_PX, HUNT_YOU_AT, PERFECT_TELL_PX,
                                  PLAYER_PIPS, PX_PER_M, SUPER_CHARGE)

# what a step had to tell: (HIT, what took the pip, x, y), (HEAL, x, y), (SHIELD, x, y), (STUN, why, x, y),
# (CLEAR, x, y): it dashed clear of you, (COIN, x, y), and (CAME, 'gun' or 'bomb', x, y): one of the city's guns is in;
# (TURNED, x, y): its Reversal has begun, (STRUCK, n, x, y): it has struck you, the nth time, and (POWER, which, x, y): yours;
# (FEAT, which ability, how many different ones in a row, the coins it paid, x, y): the pip just told of was taken out of one
HIT, HEAL, SHIELD, STUN, CLEAR, CAME = 'hit', 'heal', 'shield', 'stun', 'clear', 'came'
TURNED, STRUCK, FEAT = 'turned', 'struck', 'feat'
YOURS = ('phantom', 'phantom_shot')         # what took a pip, when it was you: caught, and shot
STUNS = ('load', 'cracked', 'perfect', 'shot', 'trap', 'gate', 'rubble', 'spikes', 'downdraft', 'gun', 'bomb', 'shield', 'reversal')     # what stuns you


# ---- what the two of you can see --------------------------------------------------------------------
def trap_lit(seat):
    """It has a trap in hand."""
    return bool(getattr(seat.player, 'can_trap', False) and seat.trap_charge is not None and seat.trap_charge.ready)


def aiming(p):
    """Frames until it shoots you for hanging on its tail, while it takes aim; else 0."""
    return getattr(p, 'aiming', 0)


def turning(p):
    """Frames until it turns on you with its Reversal, while it gathers itself; else 0."""
    return getattr(p, 'turning', 0)


def cue(e, p):
    """The one move worth making now, for who is learning: one of MOVES, 'jump' (its shot, as it takes aim)
    or None: run on."""
    if e.buried:
        return 'phase_shift' if under(e, p) and not rising(e) and not dash_lit(p) else None      # it would dash clear
    if aiming(p) and e.on_ground and free(e) and not e.pouncing and not e.ambushing:
        return 'jump'
    return next(iter(answers(e, p)), None)


# ---- the droid -------------------------------------------------------------------------------------
class _NoDice:
    """What the runner bot rolls, in a hunt: whatever it may do, it does."""
    @staticmethod
    def random():
        return 0.0


class HuntBot(bots.RunnerBot):
    """The droid's player: versus's runner bot, with a person's hands and no dice.  The same move in the same
    place gets the same answer, so it can be learnt:

        you come near           it dashes clear, if its dash is ready (HUNT_DASH_AT)
        you DASH, or come up    ...and from those too, HUNT_REACT_FRAMES after it sees them begin: from right
        out of a PHASE SHIFT    behind it, that is too late
        you SHOOT               it jumps the shot, if it has the time to see it
        you hang on its tail    it takes aim and shoots you, or holds back and throws its trap -- never in your
                                RAGE: what answers that is its dash, as in a chase
        the Cyber Gun's shot    it jumps it, and the shot flies on at you
        a bomb's ring           it holds back, short of it
        a pip gone, or a stun   it only runs, for a moment (HuntRules._rest)
        your AMBUSH             it dashes through you, or with that spent jumps you
        its Reversal is full    once you are near and it sees you, it gathers itself (HUNT_REVERSAL_TELL_FRAMES) and turns
        a laser gate            it holds back on the strip, or with you behind it dashes through, if it can
        a bulkhead              it breaks it, and the rubble is in your way

    In STEALTH you are not there, to it."""
    TRAP_CHANCE = 0                     # never by itself: see __call__
    EDGE_DANGER_PX = EDGE_LAST_PX = -9999       # no one's screen to stay on

    def __init__(self, level='normal', seed=0):
        super().__init__(level, seed)
        self.t = dict(self.t, miss=0.0, kit=1.0, shoot_at=0, dash_at=HUNT_DASH_AT[level])
        self._rng = _NoDice()
        self._aim = 0                   # frames left of taking aim at you on its tail
        self._turn = 0                  # frames left of gathering itself for its Reversal
        self._ambushed = 0              # frames you have been coming at it from ahead
        self._told = self._tail = 0     # frames since what you are doing began; and spent on its tail

    def _look(self, sim, seat):
        seen = super()._look(sim, seat)
        if unseen(sim.enemy):
            seen['chaser'] = 9999.0
        elif sim.echo is not None:                  # a SPLIT: it watches you, and cannot watch the second you as well
            seen['chaser'] = gap if (gap := seat.player.world_x - sim.enemy.world_x) > -60 and sim.enemy.active else 9999.0
        p, solid = seat.player, sim.world.platforms
        seen['low'] = hands.HORIZON
        if p.on_ground and seen['gap'] < seen['wall'] and self._street_below(p, seen['gap'], solid):
            seen['gap'] = hands.HORIZON              # only the end of a ledge: it runs off it, as a person does
        elif p.on_ground and seen['wall'] < seen['gap']:
            front, feet = p.world_x + p.width / 2 + seen['wall'], p.y
            tops = [r.top for r in [f.get_rect() for f in solid] + [
                o.get_rect() for o in sim.world.obstacles if o.active and o.otype in ('barrier', 'hazard')]
                if r.left - 2 <= front + 4 <= r.right + 2 and r.top < feet - 1 and r.bottom > feet - p.height]
            if tops and feet - min(tops) <= HUNT_LOW_PX:
                seen['low'], seen['wall'] = seen['wall'], hands.HORIZON      # hopped by __call__, not leapt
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
        gap, sees, rest = p.world_x - e.world_x, e.active and not unseen(e), sim.rules.calm > 0
        coming = e.pouncing > 0 or rising(e)
        self._told = self._told + 1 if coming else 0
        if (sees and self._told >= HUNT_REACT_FRAMES[self.level] and dash_lit(p)
                and (-HUNT_TAIL_PX if rising(e) else 0) < gap < PERFECT_TELL_PX):
            self._fingers.tap(bots.DASH)
        self._tail = (self._tail + 1 if sees and 0 < gap < HUNT_TAIL_PX and e.stunned <= 0 and not e.buried
                      and not e.rage_active and not rest else 0)
        if self._tail >= HUNT_TAIL_FRAMES and not coming and p.on_ground:
            if trap_lit(seat):
                self._trap_frames, self._tail = 6, 0        # held back a moment, and thrown
            elif p.can_shoot and p.shot_ready and not self._aim:
                self._aim, self._tail = HUNT_AIM_FRAMES + 1, 0
        if self._aim:                               # seen to aim, and then it shoots, from the street
            if not sees or not p.shot_ready or e.stunned > 0 or e.rage_active:
                self._aim = 0
            elif self._aim > 1:
                self._aim -= 1
            elif p.on_ground:
                self._fingers.tap(bots.SHOOT)
                self._aim = self._tail = 0
        p.aiming = self._aim
        for bolt in e.fireballs:                    # jumped as you jump the Phantom's, once it has been seen
            if not bolt.active or not sees:
                continue
            bolt.seen = getattr(bolt, 'seen', 0) + 1
            if (bolt.seen >= HUNT_SHOT_REACT_FRAMES[self.level] and p.on_ground
                    and 0 < p.world_x - bolt.x < (bolt.vx - p.vx) * HUNT_JUMP_SHOT_FRAMES):
                self._fingers.tap(bots.JUMP, 10)
        held = {bots.BACK} if self._bombed(sim, p) else set()
        mid = p.y - p.height / 2
        if p.on_ground and any(0 < s['wx'] - p.world_x < (p.vx - s['vx']) * HUNT_JUMP_GUN_FRAMES and abs(s['y'] - mid) < p.height
                               for s in (sim.cyber_gun.projectiles if sim.cyber_gun is not None else ())):
            self._fingers.tap(bots.JUMP, 10)
        if e.ambushing and e.active:                # from ahead: it dashes through you, or jumps you
            self._ambushed += 1
            ahead = e.world_x - p.world_x
            if self._ambushed >= HUNT_AMBUSH_SEEN_FRAMES[self.level] and ahead > 0:
                if dash_lit(p) and ahead < HUNT_AMBUSH_DASH_PX:
                    self._fingers.tap(bots.DASH)
                elif not dash_lit(p) and p.dash_timer <= 0 and p.on_ground and ahead < (p.vx - e.vx) * HUNT_AMBUSH_JUMP_FRAMES:
                    self._fingers.tap(bots.JUMP, 10)
        else:
            self._ambushed = 0
        if rising(e):
            self._reads[('mark', round(e.erupt_x), 0)] = False      # it does not brake for one: it dashes, above
        late = self._seen[0] if self._seen else None        # as it sees it, a person's moment late
        if late and p.on_ground and late['low'] < self.t['lookahead']:
            self._fingers.tap(bots.JUMP, HUNT_LOW_TAP)
        gates = [g for g in sim.world.lasers if g.can_open and g.x > p.world_x]
        if dash_lit(p) and any(g.x - p.world_x < HUNT_GATE_DASH_PX for g in gates):
            self._fingers.tap(bots.DASH)            # not held back for, and here: through it
        through = sees and dash_lit(p) and 0 < gap < HUNT_TAIL_PX * 2
        keys = super().__call__(sim, seat)
        # its Reversal: once you are near, and seen (_look), and never without a sign of it first
        due = (sees and not rest and 0 < gap < HUNT_REVERSAL_PX and seat.super_charge >= SUPER_CHARGE and seat.hunt <= 0 and e.stunned <= 0)
        self._turn = 0 if not due else self._turn - 1 if self._turn > 1 else self._turn or HUNT_REVERSAL_TELL_FRAMES
        p.turning = self._turn
        drop = set() if self._turn == 1 else {bots.BOMB}
        if through and not held and not self._trap_frames and any(g.in_zone(p.world_x + p.width / 2) for g in gates):
            drop.add(bots.BACK)
        return bots.Held(keys._held - drop | held)

    @staticmethod
    def _bombed(sim, p):
        """Running on, it would be in a bomb's blast as it lands: seen by its ring, a person's moment late."""
        return any(b.falling and b.frame >= HUNT_BOMB_SEEN_FRAMES
                   and -BOMB_BLAST_RADIUS < b.target_x - p.world_x
                   and p.world_x + p.running_speed() * (b.FALL_FRAMES - b.frame) > b.target_x - BOMB_BLAST_RADIUS - p.width
                   for b in (sim.heli_bomber.bombs if sim.heli_bomber is not None else ()))


class HuntRules:
    """A hunt, stepped inside SimCore (sim.rules) as versus's rounds are.  It makes no rule: it puts the droid on
    the street, lets the sim's own rules run, and tells what they did."""
    pad = hands.Pad
    street = {'spikes_from': HUNT_SPIKES_FROM_CHUNK, 'gates_from': HUNT_GATES_FROM_CHUNK, 'laser_gate_chance': HUNT_GATE_CHANCE}     # SimCore._new_world

    def __init__(self, level='normal', seed=0):
        self.level, self.seed = level, seed
        self.frames = 0
        self.events = []
        self.over = None
        self.bot = None
        self.took = Counter()                       # its pips, by what took them...
        self.stuns = Counter()                      # ...and the times you were stunned, by what stunned you
        self.you = hands.Side()                     # what the street and your moves do to you
        self.feats = Counter()                      # pips taken out of an ability, by which...
        self.bonus = 0                              # ...and what they have all paid
        self.since = 0                              # frames since you last took a pip
        self.start = 0.0                            # where it began
        self.health = pips(level)
        self.ramp = HUNT_RAMP[level]                # SimCore._distance_difficulty
        self.calm = 0                               # frames left of the rest after a pip or a stun
        self._pan = 0.0                             # px the camera is moving a frame
        self._pinned = (None, 0.0, 0)               # the droid, where it is, and frames it has hung there
        self._was = {}                              # both bodies as the frame began

    @property
    def coins(self):
        """Picked up by you."""
        return self.you.coins

    @property
    def hits(self):
        """The pips you took yourself."""
        return sum(self.took[by] for by in YOURS)

    def got(self, sim):
        """How far the droid has got, in metres: the less, the better the hunt."""
        return max(0, int((sim.seats[1].player.world_x - self.start) / PX_PER_M))

    def open(self, sim):
        """The droid in front of you, as a chase begins, with the pips and the moves you have in one."""
        e, seat = sim.enemy, sim.seats[1]
        outfit(e)
        seat.owned_abilities = dict(HUNT_KIT[self.level])
        was, sim.seat = sim.seat, seat
        sim._reset_seat()
        sim._build_runner(e.world_x + HUNT_START_PX)
        p = seat.player
        if sim._ground_under(p.world_x, p.y) is None:
            sim.respawn_past_gap()
        p.y, p.vy, p.on_ground = float(sim._ground_under(p.world_x, p.y) or p.y), 0.0, True
        sim.seat = was
        p.distance = p.world_x - 300.0
        self.start, self.health = p.world_x, p.health
        self.bot = HuntBot(self.level, self.seed)
        self.events = []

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
        self.events = []
        if self.bot is None:
            self.open(sim)
        e, p = sim.enemy, sim.seats[1].player
        came = self._bring_city(sim, p)
        self.you.before(sim, e, p, self.frames, self.events)
        self._unpin(sim, p)
        self._rest(sim, e, came)
        hands.second(sim, p)
        self._was = dict(stunned=e.stunned, jammed=e.jammed, dashing=p.dash_timer > 0, shield=p.shield_timer, came=came, strikes=sim.seats[1].strikes,
                         gun_clock=sim.cyber_gun.last_damage_time if sim.cyber_gun is not None else 0,
                         counts=self._counts(sim), buried=e.buried)

    def _rest(self, sim, e, came):
        """After a pip you took, a stun or something new in the street, a rest: the droid does not hit back
        (HuntBot) and a shot or a bomb due in it waits for its end."""
        if e.stunned > 0 or came:
            self.calm = HUNT_CALM_FRAMES[self.level]
            return
        if self.calm <= 0:
            return
        self.calm -= 1
        gun, heli = sim.cyber_gun, sim.heli_bomber
        if gun is not None and gun.active and not gun.charge_timer and not gun.volley_left:     # one begun is seen through
            gun.last_damage_time = max(gun.last_damage_time, sim.game_time - CYBER_GUN_THRESHOLD_MIN_S + 0.1)
        if heli is not None and heli.active:
            # held with its belly shut: it opens once the rest is over, and not all through it
            heli.drop_timer = max(heli.drop_timer, sim.game_time - HELI_DROP_INTERVAL_MIN_S + HELI_DOORS_OPEN_S)

    @staticmethod
    def _counts(sim):
        """What the sim counts of what has stunned the Phantom, by its name in STUNS."""
        return {'load': sim.loads_landed, 'cracked': sim.cracked_taken, 'gate': sim.laser_zaps, 'spikes': sim.spike_staggers, 'downdraft': sim.downdrafts, 'city': sim.crossfires,        # 'gun' or 'bomb'
                'rubble': sum(not field.armed for field in sim.rubble if field.kind == 'bulkhead')}

    @staticmethod
    def _bring_city(sim, p):
        """The city's guns fire at the droid, as they do in a chase at the runner, and whoever is in the way of a
        shot or a bomb is hit by it.  Which of them came in this step, or None."""
        came, chunk = None, districts.chunk_at(p.world_x)
        for what, gun, first in (('gun', sim.cyber_gun, HUNT_GUN_FROM_CHUNK), ('bomb', sim.heli_bomber, HUNT_HELI_FROM_CHUNK)):
            if gun is not None and gun.appear_time == float('inf') and chunk >= first and not turning(p):     # one thing at a time
                gun.appear_time, came = sim.game_time, what
                if what == 'gun':
                    gun.base_threshold = CYBER_GUN_THRESHOLD_MIN_S
                else:
                    gun.base_drop_interval = HELI_DROP_INTERVAL_MIN_S
        return came

    @staticmethod
    def _set_guns(sim, p, came, hurt, clock):
        """The guns' clocks, once they have had their step: the first shot soon after each comes, and a pip lost
        does not put the Cyber Gun's off all over again: the rest after it is enough (_rest).  *clock* is where its own stood as the step began."""
        now, gun = sim.game_time, sim.cyber_gun
        if came == 'gun':
            gun.last_damage_time = now - CYBER_GUN_THRESHOLD_MIN_S + HUNT_GUNS_FIRST_S
        elif came == 'bomb':
            sim.heli_bomber.drop_timer = now - HELI_DROP_INTERVAL_MIN_S + HUNT_GUNS_FIRST_S
        if hurt and gun is not None and gun.active:
            left = max(0.0, min(CYBER_GUN_THRESHOLD_MIN_S, clock + CYBER_GUN_THRESHOLD_MIN_S - now))
            gun.last_damage_time, gun.last_player_health = now - CYBER_GUN_THRESHOLD_MIN_S + left, p.health
            gun.charge_timer, gun.volley_left, gun.lock_y = 0, 0, None

    def _unpin(self, sim, p):
        """A droid thrown or shot down in among a flight of walls can end with its feet inside one, and
        hang there: stopped so, it is put up on the lowest it is in, a step, and runs on."""
        held = self._pinned[0] is p and abs(p.world_x - self._pinned[1]) < 1 and not p.on_ground
        self._pinned = (p, p.world_x, self._pinned[2] + 1 if held else 0)
        if self._pinned[2] >= HUNT_PINNED_FRAMES:
            body = p.get_rect().inflate(12, 0)
            tops = [r.top for r in hands.solids(sim) if r.colliderect(body)]
            if tops:
                p.y, p.vy, p.on_ground = float(max(tops)), 0.0, True

    def after(self, sim, events):
        """What the sim's own rules did this step, told."""
        self.frames += 1
        self.since += 1
        sim.camera.x = max(0.0, sim.camera.x)
        seat, e = sim.seats[1], sim.enemy
        p, was, told = seat.player, self._was, self.events
        why = self._stunned_by(sim, events[seat])
        if events[seat]['super'] == 'reversal':
            e.ambushing, e.wants = 0, None
            told.append((TURNED, p.world_x, p.y))
        elif seat.strikes > was['strikes']:
            told.append((STRUCK, seat.strikes, e.world_x, e.y))
        if why:
            self.you.chain = []
            self.stuns[why] += 1
            told.append((STUN, why, e.world_x, e.y))
        elif p.dash_timer > 0 and not was['dashing'] and 0 < p.world_x - e.world_x < PERFECT_TELL_PX and not e.buried:
            told.append((CLEAR, p.world_x, p.y))
        if was['shield'] > 0 and p.shield_timer <= 0 and events[seat]['shield'] and not why:
            told.append((SHIELD, p.world_x, p.y))
        if was['came']:
            told.append((CAME, was['came'], p.world_x, p.y))
        self._set_guns(sim, p, was['came'], p.health < self.health, was['gun_clock'])
        if p.health < self.health:
            self.took[p.last_hurt_by] += self.health - p.health
            if p.last_hurt_by in YOURS:
                self.since = 0
                if self.level in HUNT_HIT_READIES_DASH and p.health > 0:
                    p.ready_dash()
            told.append((HIT, p.last_hurt_by, p.world_x, p.y))
            if p.last_hurt_by in YOURS:
                self._feat(sim, e, p, told)
        elif p.health > self.health:
            told.append((HEAL, p.world_x, p.y))
        self.health = p.health
        self.you.after(sim, e, p, was['buried'])
        if p.health <= 0:
            self.over = 'caught'
        worth = {HIT: HUNT_POWER_PIP if p.last_hurt_by in YOURS else 0, COIN: HUNT_POWER_COIN, FEAT: HUNT_FEAT_POWER - HUNT_POWER_PIP}
        for what, *_ in told:
            self.you.earn(e, worth.get(what, 0))
        if seat.hunt <= 0:                          # and the droid's: by the time it has run
            seat.super_charge = min(SUPER_CHARGE, seat.super_charge + SUPER_CHARGE / (60 * HUNT_REVERSAL_S[self.level]))
        self.you.asked(sim, e, p, told)

    def _feat(self, sim, e, p, told):
        """A pip you took: if it was out of an ability, that is told and paid for (HUNT_FEAT_COINS)."""
        done = self.you.feat(sim, e, p, self.frames)
        if done is None:
            return
        move, n = done
        self.feats[move] += 1
        paid = HUNT_FEAT_COINS[min(n, len(HUNT_FEAT_COINS)) - 1]
        self.bonus += paid
        told.append((FEAT, move, n, paid, p.world_x, p.y))

    def _stunned_by(self, sim, news):
        """Which of STUNS stunned you this step, or None.  Your own catch's recoil is none of them."""
        e, was = sim.enemy, self._was
        if news['super'] in ('banished', 'escaped'):
            return 'reversal'
        if e.stunned <= was['stunned'] and e.jammed <= was['jammed']:
            return None                             # nothing took: you were steady
        if news['perfect']:
            return 'perfect'
        if e.jammed > was['jammed']:
            return 'trap'
        now = self._counts(sim)
        for why, n in was['counts'].items():
            if now[why] > n:
                return why if why != 'city' else news['crossfire']
        if news['shield'] == 'blast':
            return 'shield'
        if news['blaster'] and news['blaster'] != 'flinch':
            return 'shot'
        return None


def pips(level):
    """The droid's pips at *level*: a runner's, and what its armour from the shop adds."""
    return PLAYER_PIPS + ARMOR_PIPS_PER_LEVEL * HUNT_KIT[level].get('armor_level', 0)


# ---- how good it was ----------------------------------------------------------------------------------
def rank(metres):
    """D to S+, for how far the droid got: the less, the better."""
    return next(name for most, name in HUNT_RANKS if metres <= most)


def next_rank(metres):
    """(its letter, the metres it is within) of the next rank up, or None at the top."""
    better = [(name, most) for most, name in HUNT_RANKS if most < metres and name != rank(metres)]
    return better[-1] if better else None


def best(stats, level):
    """The best hunt at this level, in metres, or None: none caught yet.  (Those of 'hunt_caught' were of a droid
    with six pips at every level and no Reversal: not this hunt.)"""
    return (stats.get('hunt_nearest') or {}).get(level)


def record(stats, level, metres):
    """A droid caught at *metres*: counted, and kept if it is the best at this level.  True if it is."""
    stats['hunts_caught'] = stats.get('hunts_caught', 0) + 1
    before = best(stats, level)
    if before is not None and metres >= before:
        return False
    stats.setdefault('hunt_nearest', {})[level] = metres
    return True


def learning(stats):
    """The first few hunts of all: the button for the moment is shown over the droid."""
    return stats.get('hunts_caught', 0) < HUNT_CUED


assert set(HUNT_KIT) == set(DIFFICULTY)
