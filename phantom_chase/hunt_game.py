"""The HUNT's shell: you are the Phantom and one droid runs from you, until your health is gone (PLAY > HUNT).
The rules are phantom_chase/hunt.py's; this is versus's shell (versus_game.build) with no lobby, and
the street is drawn as a chase's is.

What it adds to the street is little: over the droid's head its pips, its dash, its blaster and its trap, and a
mark round it while a DASH would land clean; a word where something of yours failed, and why; your health; and your three moves along the bottom, filling as they come back.  It writes one thing to
the save, the best hunt at this level (hunt.record_best) and its coins (hunt.coins): no high score, no distance.
"""

import collections
import math
import re
import random

import pygame

from phantom_chase import districts, hunt, versus, versus_game
from phantom_chase.hud import NEON_YELLOW, pip as hud_pip, pip_colour, socket as hud_socket, TRAP_COLOUR
from phantom_chase.render import edge_glow, alpha_ellipse, alpha_rect, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (HUNT_YOUR_PIPS, COIN_CHAIN_FRAMES, HUNT_SAID_TIMES, DIFFICULTIES, HUNT_AIM_FRAMES, HUNT_CATCH_STUN_FRAMES, HUNT_DROIDS, HUNT_RIFT_FRAMES, HUNT_RISE_FRAMES, HUNT_PACE_STEPS, HUNT_DASH_AFTER_FRAMES, PHASE_ERUPT_HEIGHT, PHASE_ERUPT_STREET_WIDTH, HUNT_STREAK, HUNT_STREAK_PIPS, HUNT_CLOSE_REFILL, PROXIMITY_NEAR_PX, PROXIMITY_CLOSE_PX, PROXIMITY_GLOW_ALPHA, HEARTBEAT_FAST_S, HEARTBEAT_SLOW_S, TENSION_RISE, TENSION_FALL)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
INTRO_W = 940                            # the opening page's width, px
INTRO_S, INTRO_AGAIN_S = 25.0, 2.0      # the moves, to be read (any move begins the hunt); and once they have been
DOWN_S = 1.4
SAY_S = 1.7
HOLD_HIT, HOLD_TAKEDOWN = 4, 12         # frames the world holds as one lands
WASH_RGB = (70, 46, 6)                  # light laid over the city, which it never dulls
WASH_FRAMES = 12                        # a clean hit gilds the screen for this long: red is for what you lose
CLAW_FRAMES = 16                        # your hands go through where it was for this long
SHATTER_FRAMES = 44                     # a droid taken down comes apart over this long
GHOST_FRAMES = 26                       # where a droid you missed was stays drawn this long
PLUNGE_FRAMES = 10                      # going under the street in a PHASE SHIFT
TUMBLE_FRAMES = 30                      # a droid struck clean goes over, once round, in this long, the hold with it
WAKES, WAKE_GAP = 3, 4                  # the gold shapes a run of clean hits leaves behind you, and the frames between them
TAG_FRAMES = 130                        # how a droid plays is said in words this long, and then by its sign
CUE_FRAMES = 27                         # a cue stays up at least this long, unless what it asks for would fail
STRIP_PX = 14                           # the droid's lights move at most this far a frame from where they were over it
EDGE_PX = 90                            # how far in from each side a trick's light comes
INK, WHITE = (8, 8, 20), (255, 255, 255)
RED, CYAN, GOLD, VIOLET, BLUE, ICE = ((255, 60, 90), (90, 235, 255), (255, 225, 110), (190, 110, 255), (95, 130, 255),
                                       (150, 215, 255))
RANK_RGB = {'D': (170, 170, 195), 'C': (120, 220, 160), 'B': CYAN, 'A': GOLD, 'S': (255, 90, 160), 'S+': (255, 255, 255)}
TRICKS = {'stealth': ("STEALTH", VIOLET), 'rage': ("RAGE", BLUE), 'phase_shift': ("PHASE SHIFT", ICE)}      # each the colour your body turns

# what is new about each droid (HUNT_DROIDS), as the rule to play it by
NEW = {None: "IT CAN ONLY RUN", 'DASH': "OUTLINED, IT DASHES OUT OF YOURS", 'BLASTER': "HANG ON ITS TAIL AND IT SHOOTS: JUMP AS IT AIMS",
       'FASTER DASH': "ITS DASH IS BACK SOONER", 'TRAP': "IT THROWS A TRAP IF YOU HANG ON ITS TAIL",
       'EXPERT': "IT ANSWERS FASTER", 'ARMOUR': "ONE MORE PIP"}

# ...and what its habit is (HUNT_HABITS), said under it
HABITS = {'cool': "COOL: SHOOT IT WHILE IT IS IN THE AIR", 'quick': "QUICK: IT HITS BACK SOONER ON ITS TAIL",
          'jumpy': "JUMPY: GET NEAR AND IT SPENDS ITS DASH", 'hopper': "HOPPER: IT KEEPS HOPPING, DASH AS IT LANDS"}
# ...and what to do about it, said of a droid that has two you have met
ANSWERS = {'cool': "SHOOT IT IN THE AIR", 'quick': "STAY OFF ITS TAIL", 'jumpy': "GET NEAR TO DRAW ITS DASH", 'hopper': "DASH AS IT LANDS"}
PANIC = "PANIC"                          # ...or on its last pip (hunt.panics): what its habit was, no more
HABIT_RGB = {None: (255, 200, 90), 'cool': (130, 215, 255), 'quick': (255, 150, 90), 'jumpy': (250, 240, 120), 'hopper': (150, 255, 170)}

# why something of yours failed (hunt.MISS): what is said over your head, and its colour
WHY = {'dodged': ("DODGED", RED), 'zapped': ("LASER GATE", RED),
       'gunned': ("THE CITY DREW ITS DASH OUT", GOLD),
       'baited': ("IT SPENT ITS DASH", GOLD), 'short': ("TOO FAR", WHITE), 'close': ("JUST SHORT", WHITE), 'high': ("IT WAS ABOVE YOU", WHITE),
       'low': ("IT WAS BELOW YOU", WHITE), 'blinking': ("STILL BLINKING", WHITE), 'wide': ("SHOT MISSED", WHITE), 'jumped': ("IT JUMPED YOUR SHOT", WHITE),
       'wise': ("IT KNOWS YOUR SHOT", RED), 'held': ("IT JUMPED: ITS DASH STAYS DOWN", GOLD), 'shot': ("SHOT ON ITS TAIL: JUMP AS IT AIMS", RED),
       'slammed': ("DOWNDRAFT", RED), 'spiked': ("SPIKES", RED), 'shield': ("SHIELD BROKEN: STRIKE", GOLD), 'bombed': ("THE BOMB CAUGHT YOU: HOLD BACK FROM ITS RING", RED),
       'raged': ("NOTHING STOPS A RAGE: AGAIN", BLUE), 'clear': ("IT DASHED CLEAR", RED),
       'behind': ("YOU CAME UP BEHIND IT", WHITE), 'ahead': ("YOU CAME UP AHEAD OF IT", WHITE)}

# ...and what is worth knowing next, by the rank a hunt came to, when no one thing cost it
TIPS = {'D': "OUTLINED, IT DODGES YOUR DASH: SHOOT, AND DASH ONCE IT HAS SPENT IT",
        'C': "STEALTH FOOLS EACH DROID ONCE: SAVE IT FOR ONE THAT IS OUTLINED",
        'B': f"FROM {HUNT_STREAK} CLEAN HITS IN A ROW ON, EACH TAKES {HUNT_STREAK_PIPS} PIPS",
        'A': "ITS HABIT IS TOLD AS IT COMES: EACH HAS A QUICKER WAY TO DRAW ITS DASH OUT",
        'S': "ON ITS LAST PIP IT PANICS: GET NEAR AND IT SPENDS ITS DASH",
        'S+': f"THE STREET IS AS FAST AS IT GETS AFTER {HUNT_PACE_STEPS} QUARRIES: FROM THERE IT IS ALL YOU"}
# what each trick is for, said the first time you do it
TRICK_HOW = {'stealth': "IT CANNOT SEE YOU: DASH", 'rage': "DASH: NOTHING IT DOES STOPS YOU", 'phase_shift': "GET UNDER IT, THEN {} TO COME UP"}
# ...and what hanging on is for, said the first time it does it
CLOSE_HOW = f"ON ITS TAIL: DASH COMES BACK {'TWICE' if HUNT_CLOSE_REFILL == 2 else f'{HUNT_CLOSE_REFILL} TIMES'} AS FAST"
HURT_NOW = "FROM HERE THEY CAN HURT YOU     "       # said once, as your pips come up
UNTRIED = "RUNNING INTO IT IS NOT ENOUGH: DASH, SHOOT AND TRICK ARE YOURS TO PRESS"

# what the cue over the first droids says to do (hunt.cue), after the button it is on; TRICK's is its trick's name
AIR_CUE = "SHOOT IT IN THE AIR"           # ...of one that knows your shot (hunt.shot_wise)
CUES = {'jump': ("JUMP ITS SHOT", RED), 'dash': ("DASH NOW", GOLD), 'shoot': ("SHOOT: DRAW ITS DASH OUT", GOLD)}

# (what charges() calls it, its name, the control it is on, its colour, what it does)
MOVES = (('dash', "DASH", 'dash', RED, "Your strike. Lands clean in gold brackets."),
         ('shoot', "SHOOT", 'shoot', GOLD, "Draws its dash out, once for each droid."),
         ('trick', "TRICK", 'super', VIOLET, "A different one each time, told as you use it."))


def clear_of(you, plate):
    """How far down the screen *plate* goes so as not to cover *you*: over your head, or under your feet."""
    if not you.colliderect(plate):
        return plate.top
    return you.top - plate.h - 4 if you.top - plate.h - 4 >= 84 else you.bottom + 4


def habits(kind):
    return kind['habit'].split('+') if kind['habit'] else []


def next_words(kind, met=()):
    """The one thing to be told of a droid (HuntRules.kind) as it comes, its habits in *met* told of already."""
    new = [HABITS[h] for h in habits(kind) if h not in met]
    kit = [NEW[kind['new']]] * (kind['new'] in ('BLASTER', 'TRAP') or not kind['habit'])        # a light to be told of
    quarry = ["QUARRY: SHOOT IT IN THE AIR. DOUBLE COINS"] * kind['quarry']
    known = [f"{' + '.join(habits(kind)).upper()}: {', AND '.join(ANSWERS[h] for h in habits(kind))}"] * bool(habits(kind))
    top = ["THE ACE: EVERY HIT CHANGES ITS HABIT"] * kind['ace']
    return (top + quarry + new + ["NO MORE HINTS: WATCH ITS OUTLINE"] * kind['unmarked'] + kit + known)[0]


def level_of(settings):
    level = settings.get('difficulty', 'normal')
    return level if level in DIFFICULTIES else 'normal'


def droids_words(n):
    return f"{n} DROID{'' if n == 1 else 'S'}"


def build_hunt(pa):
    """The HuntGame class, on *pa*: the game module (phantoms_assasin)."""
    VersusGame = versus_game.build(pa)
    gfx = pa.gfx

    def outlined(words, px, colour, alpha=None):
        """Words with a dark edge, to be read over any part of the city."""
        key = (words, px, colour)
        surf = outlined.cache.get(key)
        if surf is None:
            top, under = text_surface(words, px, colour), text_surface(words, px, INK)
            surf = gfx.surface((top.get_width() + 4, top.get_height() + 4), pygame.SRCALPHA)
            for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4), (2, 0), (0, 2), (4, 2), (2, 4)):
                gfx.blit(surf, under, (dx, dy))
            gfx.blit(surf, top, (2, 2))
            if len(outlined.cache) > 400:
                outlined.cache.clear()
            outlined.cache[key] = surf
        if alpha is not None and alpha < 255:
            surf = surf.copy()
            surf.set_alpha(max(0, int(alpha)))
        return surf
    outlined.cache = {}
    gfx.on_scale_change(outlined.cache.clear)

    class HuntGame(VersusGame):
        PAUSE_ITEMS = (('resume', "RESUME"), ('again', "HUNT AGAIN"), ('menu', "QUIT TO THE MENU"))
        RESULT_ITEMS = (('again', "HUNT AGAIN"), ('menu', "MENU"))
        SIM_KEY = {**pa.DEFAULT_BINDINGS, 'super': hunt.TRICK_KEY}

        def __init__(self):
            self._stale = None                      # keys down since a menu: not moves until let go
            self.shown = set()                      # the tricks told of this sitting
            self._said = collections.Counter()      # ...and how often each hit and miss has been, in words
            self._coin_at, self._coin_step = -99, 0
            self._lost = -99                        # when a pip of yours last went
            self.read = False                       # the moves have been read once this sitting
            super().__init__()
            self.level = level_of(self.settings)
            self.lobby.devices = [KEYBOARD, Bot(self.level)]
            self.start_match()

        # ---- the hunt ------------------------------------------------------------------
        def start_match(self):
            self.match = versus.Match(2)            # round 0 of it: you, seat 0, are the Phantom
            self.match_seed = random.getrandbits(32)
            self.start_round()

        def start_round(self):
            self.sim.rules = hunt.HuntRules(self.level, self.match_seed)
            self.sim.reset(seed=self.match_seed, seats=[pa.Seat(pa.Seat.PHANTOM), pa.Seat(pa.Seat.RUNNER, {})])
            self.sim.rules.open(self.sim)
            self._bots, self.new_best = {}, False
            self._says, self._pops, self._rings, self._wrecks = [], [], [], []
            self._tick = self._hold = self._district = 0
            self._trick_ran, self._trick_on = (None, 0), None
            self._wash = 0
            self._hurt = -99                        # the tick of your last clean hit: it tumbles from it
            self._tag = (None, 0)                   # what is said of how it plays, and since when
            self._skid = 0                          # the tick a droid last dashed out of your DASH, while you skid from it
            self._stag = 0                          # the longest left of the stagger you are in
            self._cue, self._cue_from = (-99, 'dash'), -99      # when a cue was last up, and which; and since when
            self._dive, self._feet = None, 0.0      # (tick, from how high): on your way under the street
            self._arts, self.first_taken = {}, set()
            self._ghosts = []                       # (tick, x, y, outline): where a droid your DASH missed was
            self._wake = []                         # (x, y): where you were, these last frames
            self._claws = []                        # (tick, x, y): where it was, clawed at
            self._beat = -99                        # the tick its heart last beat, in your ears
            self._gun_told = self._heli_told = False
            self._met = set()                       # the habits told of this hunt
            self._strip_off, self._strip_low = -80.0, False
            self.vs, self.timer = INTRO, INTRO_AGAIN_S if self.read else INTRO_S
            self.paused = False
            self.sound.play_music('game')

        # ---- your keys -----------------------------------------------------------------------
        def pad_controls(self):
            """What each move is on, on a pad: {action: its controls, the one it is named by first}.  The
            four a player can bind stay where they put them; TRICK is RB, or the next one free."""
            bound = self.input.pad_bindings
            taken = {*bound.values(), *pa.pad.RESERVED}
            own = {'super': (next(c for c in ('rb', 'lb', 'rs', 'ls', 'back') if c not in taken),)}
            taken.add(own['super'][0])
            for action in pa.ACTIONS:
                own[action] = (bound[action],) + tuple(c for c in pa.pad.PAD_EXTRAS[action] if c not in taken)
            return own

        def held_keys(self):
            """The sim's keys you hold, on the keyboard and every pad; the prompts follow the one used."""
            typed = self.input.device_keys(pygame.key.get_pressed(), KEYBOARD)
            on_keys = {k for k in self.SIM_KEY.values() if typed[k]}
            on_pad = {self.SIM_KEY[action] for action, controls in self.pad_controls().items()
                      if any(self.input._pad_any(c) for c in controls)}
            if on_pad or on_keys:
                self.input.last_device = 'pad' if on_pad else 'keyboard'
            return on_keys | on_pad

        def seat_keys(self, people_only=False):
            """You steer the Phantom on any device; the bot runs.  A button still down from a menu -- the
            A or B that resumed the hunt -- is not a move until it has been let go."""
            held = self.held_keys()
            self._stale = (self._stale or set()) & held
            return [pa.ActionKeys(held - self._stale), None if people_only else self.sim.rules.keys(self.sim)]

        def _button(self, i, action):
            if self.lobby.devices[0] == KEYBOARD:
                return super()._button(i, action)
            return pa.pad.label(self.pad_controls()[action][0], self.input.pad(self.lobby.devices[0]).family)

        def pause_words(self):
            if self.lobby.devices[0] == KEYBOARD:
                return "ESC: PAUSE"
            return f"{pa.pad.label('start', self.input.pad(self.lobby.devices[0]).family)}: PAUSE"

        # ---- each frame ------------------------------------------------------------------------
        def update(self, dt):
            pad_id = next(iter(self.input.joysticks), None)         # the prompts name what you last touched
            self.lobby.devices[0] = pad_id if self.input.last_device == 'pad' and pad_id is not None else KEYBOARD
            if self.paused or self.vs != PLAYING:
                held = self.held_keys()
                if self.vs == INTRO and not self.paused and self._stale is not None \
                        and held - self._stale and self.timer < (INTRO_AGAIN_S if self.read else INTRO_S) - 0.5:
                    self.timer = 0.0                # a move, pressed afresh: begin
                self._stale = held
            self._tick += 1
            self._wake = (self._wake + [(self.sim.enemy.world_x, self.sim.enemy.y)] * (self.sim.enemy is not None))[-WAKE_GAP * WAKES - 1:]
            self._wash = max(0, self._wash - 1)
            super().update(dt)
            self._move_strip()

        def _advance_round(self, dt):
            if self.vs == ROUND_OVER:               # YOU ARE DOWN, then the result
                self.particles.update()
                self.timer -= dt
                if self.timer <= 0:
                    self.vs = MATCH_OVER
                    self.focus = self._result_items()[0][0]
                    self.sound.play_music('menu')
                return
            if self.vs == PLAYING and self._hold > 0:       # something landed: the world holds a beat
                self._hold -= 1
                self._latch()
                self.particles.update()
                return
            was, self._feet, under = self.vs, self.sim.enemy.y, self.sim.enemy.buried
            super()._advance_round(dt)
            if self.sim.enemy.buried and not under:
                self._dive = (self._tick, self._feet)
            if was == INTRO and self.vs == PLAYING:
                self.read = True
                self._say("HUNT", RED, 64, self._told())
            if was == PLAYING:
                e = self.sim.enemy
                if e.current_ability != self._trick_on and e.current_ability == 'stealth' and not hunt.unseen(e, self.sim.seats[1].player):
                    self._pops = [(self._tick, e.world_x, e.y - 150, "IT HEARS YOU NOW", WHITE)]
                if e.current_ability not in (self._trick_on, None) and not self._says and self.sim.seats[1].player.y > 330:
                    self._say(*TRICKS[e.current_ability], 48, None if e.current_ability in self.shown else
                              TRICK_HOW[e.current_ability].format(self._button(0, 'super')))        # named as it begins, as the chase names one
                    self.shown.add(e.current_ability)
                self._trick_on = e.current_ability
                if 'close' not in self.shown and not self._says and e.pounce_cooldown > 30 and self.sim.rules.since > 60 and hunt.close_on(e, self.sim.seats[1].player):
                    self._say(CLOSE_HOW, RED, 34)
                    self.shown.add('close')
                self._news(self.sim.rules.events)
                self._hear()
                gun = self.sim.cyber_gun
                if gun is not None and gun.active and not self._gun_told and not self._says:
                    self._gun_told = True
                    self._say("THE CYBER GUN", GOLD, 54, "IT FIRES AT THE DROID, NOT AT YOU: STRIKE AS IT DODGES")
                heli = self.sim.heli_bomber
                if heli is not None and heli.active and not self._heli_told and not self._says:
                    self._heli_told = True
                    self._say("THE HELI BOMBER", RED, 54, "IT BOMBS THE DROID: KEEP OUT OF THE RING")
                if self.sim.rules.fresh == 1 and self.sim.rules.kind['ace']:       # down on the street, and itself
                    self._say("THE ACE", RED, 72, "EVERY HIT CHANGES ITS HABIT")
                    self.sound.play('phantom_tell')
                self._shaken()
                if getattr(self.sim, 'district', 0) != self._district:
                    self._enter(self.sim.district)

        def fear(self):
            """How frightened the droid is, 0 to 1: by how near you are, and how much of it is left."""
            e, p = self.sim.enemy, self.sim.seats[1].player
            near = (PROXIMITY_NEAR_PX - abs(p.world_x - e.world_x)) / (PROXIMITY_NEAR_PX - PROXIMITY_CLOSE_PX)
            if self.sim.rules.fresh or self.vs != PLAYING or hunt.unseen(e, p):
                return 0.0
            return max(0.0, min(1.0, near)) * (0.3 + 0.7 * (1 - (p.health - 1) / max(1, p.max_health - 1)))

        def _hear(self):
            """The chase's heartbeat and the strain in its music, from the other side: it is the droid's heart."""
            fear, now = self.fear(), getattr(self.sound, 'tension', 0.0)
            if hasattr(self.sound, 'set_tension'):
                self.sound.set_tension(min(fear, now + TENSION_RISE) if fear > now else max(fear, now - TENSION_FALL))
            if fear > 0 and self._tick - self._beat >= 60 * (HEARTBEAT_SLOW_S + (HEARTBEAT_FAST_S - HEARTBEAT_SLOW_S) * fear):
                self._beat = self._tick
                self.sound.play('heartbeat')

        def _shaken(self):
            """What a dodge does to you and the last pip to a droid, in sparks: your feet skid, and it smokes."""
            e, p = self.sim.enemy, self.sim.seats[1].player
            if self._skid and e.stunned > 0 and e.on_ground and self._tick % 2 == 0:
                self.particles.emit(e.world_x + 16, e.y - 3, 2, RED, speed=(2, 7), life=(8, 18), size=(2, 4))
            elif self._skid and e.stunned <= 0 and self._tick - self._skid > 30:
                self._skid = 0
            if hunt.panics(p) and self._tick % 4 == 0:
                self.particles.emit(p.world_x - 8, p.y - 40, 3, HABIT_RGB[None], speed=(2, 6), life=(14, 28), size=(3, 6))

        def _enter(self, n):
            """A new district, as the chase marks one: its own music, and its name unless a takedown is up."""
            self._district = n
            d = districts.of_chunk(n * districts.DISTRICT_CHUNKS)
            self.sound.play_music(d.music, fade_ms=1500)
            if not self._says:
                self._say(d.name, d.accent, 54)

        def _say(self, words, colour, px=46, under=None, left=False):
            self._says = [(self._tick, words, colour, px, under, left)]

        def _news(self, events):
            """What the step landed: held for a beat, and seen where it landed."""
            for what, *rest in events:
                if what == hunt.HIT:
                    by, x, y, clean = rest
                    if by in ('cyber_gun', 'bomb'):
                        self._rings.append((self._tick, x, y - 24, VIOLET, 46))
                        self._pop(by, 'droid', y - 152, f"THE {'GUN' if by == 'cyber_gun' else 'BOMB'} HIT IT: 1 PIP", GOLD)
                    if by in hunt.YOURS:
                        self._says = []             # whatever was up is over
                        self._hold = max(self._hold, HOLD_HIT + 3 * clean)
                        self._rings.append((self._tick, x, y - 24, GOLD if clean else WHITE, 70 if clean else 46))
                        if clean:
                            self._hurt = self._tick
                            self._claws.append((self._tick, y))
                        if clean:                   # as hard as the chase's own hit lands
                            self._wash = WASH_FRAMES
                            self.particles.emit(x, y - 28, 22, GOLD, speed=(4, 11), life=(12, 26), size=(3, 7))
                            self.particles.emit(x, y - 28, 10, WHITE, speed=(3, 8), life=(8, 16), size=(2, 4))
                        words = self.hit_words(clean)
                        self._pop(words.split(':')[0], x, y - 152, words, GOLD if clean else WHITE)
                elif what == hunt.HURT:             # one of yours gone: seen on you and on your pips
                    x, y = rest
                    self._lost = self._tick
                    self._rings.append((self._tick, x, y - 28, RED, 60))
                    self.sound.play('damage')
                elif what == hunt.TRIP:             # over it goes, as from a hit, without the flash of one
                    x, y = rest
                    self._hurt = self._tick - HOLD_HIT - 6
                    self.particles.emit(x + 10, y - 4, 14, (255, 200, 120), speed=(2, 6), life=(10, 20), size=(2, 4), angles=(-170, -100))
                    self._pop(what, 'droid', y - 152, "IT TRIPPED" + self._now(), GOLD)
                elif what == hunt.DOWN:
                    x, y = rest
                    self._pop(what, x, y - 152, "SHOT DOWN" + self._now(), GOLD)
                elif what == hunt.TOOK:
                    x, y = rest
                    self._rings.append((self._tick, x, y - 28, GOLD, 60))
                    self._pop(what, x, y - 150, "YOURS: EVERY MOVE BACK", GOLD)
                    self.sound.play('powerup')
                elif what == hunt.COIN:             # heard climbing, as in the chase
                    x, y = rest
                    self._coin_step = self._coin_step + 1 if self._tick - self._coin_at <= COIN_CHAIN_FRAMES else 0
                    self._coin_at = self._tick
                    self.sound.play('coin', self._coin_step)
                    self.particles.emit(x, y, 6, NEON_YELLOW, speed=(2, 5), life=(10, 20), size=(2, 5))
                elif what == hunt.SHRUG:
                    x, y = rest
                    self._rings.append((self._tick, x, y - 28, BLUE, 40))
                    self._pop(what, x - 40, y - 150, "SHRUGGED OFF", BLUE)
                elif what == hunt.MISS:
                    why, x, y = rest
                    if self.sim.seats[1].player.y < 0 and why == 'baited':
                        continue                    # over the top of the screen: nothing you saw
                    near = why in ('short', 'close', 'high', 'low', 'blinking') and not self.sim.enemy.phase_shift_active and self.sim.rules.missed_at
                    if near:
                        self._ghosts = [(self._tick, *near, self._outline(self.sim.seats[1].player))]
                    if why == 'dodged':
                        self._says = []
                        self._skid = self._tick
                        self._claws.append((self._tick + HUNT_DASH_AFTER_FRAMES, y))
                    if why not in ('short', 'wide', 'jumped', 'wise') or all(self._tick - m[0] >= 34 for m in self._pops):
                        words, colour = WHY[why]
                        self._pop(why, 'droid' if near else None, y - 150, words, colour)      # it stays over you, or by the one you missed
                elif what == hunt.TAKEDOWN:
                    by, x, y, given, clean = rest
                    self._hold, self._wash = max(self._hold, HOLD_TAKEDOWN), WASH_FRAMES
                    self._pops = []
                    self._rings.append((self._tick, x, y - 24, GOLD, 80))
                    self._wrecks.append((self._tick, x, y, self._pieces(self.sim.rules.fallen)))
                    self.particles.emit(x, y - 24, 12, WHITE, speed=(3, 9), life=(10, 20), size=(2, 4))
                    down = self.sim.rules.droids - 1
                    self._say("ACE DOWN" if hunt.ace(down) else "QUARRY DOWN" if hunt.quarry(down) else "TAKEDOWN", GOLD, 64,
                              f"{f'+{given} HEALTH     ' * bool(given)}{HURT_NOW * (self.sim.rules.droids == self.sim.rules.to_mark)}NEXT\n{self._told()}{self.best_words()}", left=True)

        def _pop(self, what, x, y, words, colour):
            """*words* over the street where it happened: HUNT_SAID_TIMES a sitting, and after that it is only seen."""
            self._said[what] += 1
            if self._said[what] > HUNT_SAID_TIMES:
                words = None
            self._pops = [(self._tick, x, y, words, colour)] if words else []

        def _now(self):
            """NOW, only if a DASH pressed now would get there."""
            e, p = self.sim.enemy, self.sim.seats[1].player
            return ": NOW" if hunt.dash_ready(e) and hunt.in_reach(e, p) else ""

        def _told(self):
            """What is said of the droid that comes, and it is not said again this hunt."""
            kind = self.sim.rules.kind
            words = next_words(kind, self._met)
            self._met |= {h for h in habits(kind) if HABITS[h] == words}
            return words

        def best_words(self):
            """Said as a droid goes down, with your best in reach or just beaten."""
            top, now = (hunt.best(self.stats, self.level) or (0,))[0], self.sim.rules.droids
            said = {top: "\nONE MORE BEATS YOUR BEST", top + 1: "\nA NEW BEST"}.get(now, "") if top else ""
            return said or "\nTHE STREET RUNS FASTER NOW" * (hunt.pace(now) > hunt.pace(now - 1))

        def hit_words(self, clean):
            """What a hit was, what it took and what it gave."""
            rules = self.sim.rules
            what = "BAITED" if rules.paid and clean else "HIT AS IT TRIPPED" if clean and not rules.gave else "CLEAN HIT" if clean else "HIT, ITS DASH WAS BACK" if rules.late and rules.took < 2 else "SHOT, ITS DASH STAYS DOWN" if rules.kept else "HIT"
            said = f"{what}: {rules.took} PIP{'' if rules.took == 1 else 'S'}"
            if clean and rules.gave:
                said += f"  {rules.chain} IN A ROW" * (rules.chain > 1)
            return said

        def _outline(self, p):
            """A droid's edge as it is now, as points about its feet."""
            body = gfx.surface((96, 96), pygame.SRCALPHA)
            was = p.y, p.invincible
            p.y, p.invincible = 90, 0
            p.draw(body, p.world_x - 48, 0, blink=False)
            p.y, p.invincible = was
            return [(x - 48, y - 90) for x, y in pygame.mask.from_surface(body).outline(3)]

        def _body(self, p, t=0.0, standing=False):
            """A droid as it stands, on a surface of its own: its feet at (64, 100)."""
            body = gfx.surface((128, 128), pygame.SRCALPHA)
            was = p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle
            p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle = 100, 0, standing and p.on_ground, [], 0
            try:
                p.draw(body, p.world_x - 64, t, blink=False)
            finally:
                p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle = was
            return body

        def _draw_edge(self, screen, p, cam_x, rgb):
            """Its dash is ready, worn where you look: a bright line round it, RAGE's blue while one goes
            through it.  None, and it is yours to strike."""
            half = p.width // 2 + 7
            box = pygame.Rect(int(p.world_x - cam_x) - half, int(p.y) - p.height - 9, 2 * half, p.height + 14)
            gfx.rect(screen, INK, box.inflate(4, 4), 6, border_radius=16)
            gfx.rect(screen, rgb, box, 3, border_radius=14)

        def _draw_tumble(self, screen, p, cam_x, t):
            """Struck clean: white as the world holds, then thrown over, once round."""
            k = max(0.0, (self._tick - self._hurt - HOLD_HIT - 3) / (TUMBLE_FRAMES - HOLD_HIT - 3))
            body = self._body(p, t)
            if self._hold or k <= 0.1:
                body = gfx.wrap(pygame.mask.from_surface(body, 60).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)))
            turned = gfx.wrap(pygame.transform.rotozoom(body, -360 * (1 - (1 - k) ** 2), 1.0))
            mid = p.y - p.height / 2 - 26 * math.sin(math.pi * k)
            # its middle, 28 above its feet, is not the surface's own: turned about it
            a = math.radians(360 * (1 - (1 - k) ** 2))
            off = 100 - p.height / 2 - 64
            gfx.blit(screen, turned, (p.world_x - cam_x + off * math.sin(a) - turned.get_width() / 2,
                                      mid - off * math.cos(a) - turned.get_height() / 2))
            p._draw_shots(screen, cam_x, p.world_x - cam_x)

        def _draw_ghosts(self, screen, cam_x):
            """Where it was as your DASH came nearest: its outline, left behind and fading."""
            self._ghosts = [g for g in self._ghosts if self._tick - g[0] < GHOST_FRAMES]
            for at, x, y, edge in self._ghosts:
                if len(edge) > 2:
                    k = 1 - (self._tick - at) / GHOST_FRAMES
                    gfx.lines(screen, tuple(int(90 + 165 * k) for _ in range(3)), True, [(x - cam_x + dx, y + dy) for dx, dy in edge], 3 if k > 0.5 else 2)

        def _draw_wake(self, screen, e, cam_x, t):
            """A run of clean hits, worn: from one before HUNT_STREAK on, when the next takes the most, you
            leave yourself behind you in gold.  Gone with the run."""
            if self.sim.rules.chain < HUNT_STREAK - 1 or e.buried or e.current_ability == 'stealth' or self.vs != PLAYING:
                return
            shape = pygame.mask.from_surface(pa.phantom_frame(*e._palette(t), int(t * pa.PHANTOM_FPS) % pa.PHANTOM_FRAMES, 0, 0, False), 60)
            for k in range(WAKES, 0, -1):
                if len(self._wake) > k * WAKE_GAP:
                    x, y = self._wake[-1 - k * WAKE_GAP]
                    ghost = gfx.wrap(shape.to_surface(setcolor=(255, 205, 70, 235 - 50 * k), unsetcolor=(0, 0, 0, 0)))
                    e._blit_sprite(screen, (int(x - cam_x), int(y)), ghost)

        def _draw_plunge(self, screen, e, cam_x, t):
            """Going under: down from where you were and into the street, light streaming off you."""
            at, high = self._dive
            k = (self._tick - at + 1) / PLUNGE_FRAMES
            x, y = e.world_x - cam_x, high + (e.y + e.height + 8 - high) * k * k
            clip = screen.get_clip()
            screen.set_clip(pygame.Rect(0, 0, WIDTH, int(e.y) + 2))
            for i in range(5):
                sx, up = x - 20 + 10 * i, 50 + 22 * (i % 3)
                gfx.line(screen, ICE if i % 2 else WHITE, (sx, max(high - e.height, y - e.height - up * k)), (sx, y - 12), 3)
            fill, edge = e._palette(t)
            e._blit_sprite(screen, (int(x), int(y)), pa.phantom_frame(fill, edge, int(t * pa.PHANTOM_FPS) % pa.PHANTOM_FRAMES, 0, 0, False))
            screen.set_clip(clip)
            w = int(40 + 70 * k)
            gfx.blit(screen, alpha_ellipse(w // 4 * 4, 18, (*ICE, 150)), (x - w // 8 * 4, e.y - 9))

        def _pieces(self, p):
            """A droid as it was when it was taken down, cut into plates: [(plate, x, y, vx, vy, spin)],
            each thrown on, the way it was running."""
            half, tall, n = 28, 64, 4
            body = gfx.surface((half * 2, tall + 12), pygame.SRCALPHA)
            was = p.y, p.invincible, p.dash_timer
            p.y, p.invincible, p.dash_timer = tall, 0, 0
            p.draw(body, p.world_x - half, 0, blink=False)
            p.y, p.invincible, p.dash_timer = was
            rng, w, h, out = random.Random(int(p.world_x)), half * 2 / n, tall / n, []
            for i in range(n):
                for j in range(n):
                    plate = gfx.surface((w, h), pygame.SRCALPHA)
                    gfx.blit(plate, body, (-i * w, -j * h))
                    if plate.get_bounding_rect().w:
                        out.append((plate, (i + 0.5) * w - half, (j + 0.5) * h - tall, rng.uniform(1, 6) + 1.5 * (i - n / 2),
                                    rng.uniform(-8, -3) + 1.5 * (j - n / 2), rng.uniform(-14, 14)))
            return out

        def end_round(self):
            """Your last pip is gone: the hunt kept if it is the best at this level, and the save written."""
            rules = self.sim.rules
            self.result, self.before = rules.over, hunt.best(self.stats, self.level)
            played = getattr(self.sim.enemy, 'asked', 0) > 0           # a best is played for
            self.new_best = played and hunt.record_best(self.stats, self.level, rules.droids, rules.hits)
            self.first_taken = hunt.record_taken(self.stats, rules.took_down)
            self.paid = hunt.coins(rules.droids)
            self.total_coins += self.paid
            pa.Game._save(self, bank_coins=False)   # versus never saves; the hunt keeps its best
            self.sim.enemy.stunned = 0
            self._says = []
            self.vs, self.timer = ROUND_OVER, DOWN_S
            self.sound.play('phantom_tell')

        def to_lobby(self):
            self.handoff = 'menu'                   # no lobby: back to the game's menu

        def _pause_pick(self, what):
            if what == 'again':
                self.paused = False
                self.start_match()
                return
            super()._pause_pick(what)

        def player_name(self, i):
            return "YOU" if i == 0 else "DROID"

        # ---- the street ------------------------------------------------------------------------
        def _draw_round(self, screen):
            sim, t = self.sim, pygame.time.get_ticks() / 1000
            cam_x, e, p = self.camera.get_x(), sim.enemy, sim.seats[1].player
            self.background.draw(screen, cam_x, t, sim.game_time, world_x=cam_x + WIDTH / 2)
            self._draw_grid(cam_x)
            sim.world.draw(screen, cam_x, t)
            for field in sim.rubble:
                pa.shatter.draw_rubble(screen, cam_x, field)
            self._draw_dash(screen, e, cam_x)
            self._draw_aim(screen, e, p, cam_x)
            self._draw_wake(screen, e, cam_x, t)
            alpha, e.stealth_alpha = e.stealth_alpha, max(e.stealth_alpha, 80)     # unseen by it, not by you
            stunned = e.stunned
            if self._hold or sim.rules.since <= HUNT_CATCH_STUN_FRAMES:
                e.stunned = 0                       # its own catch's recoil: thrown back, and seen
            elif e.stunned > 0:
                e.stunned = e.stunned // 6 * 6 + 3  # held in its stun, not blinked out in it: it is you
            diving = self._dive is not None and e.buried and self._tick - self._dive[0] < PLUNGE_FRAMES
            try:
                if diving:
                    self._draw_plunge(screen, e, cam_x, t)
                else:
                    e.draw(screen, cam_x, t)
            finally:
                e.stealth_alpha, e.stunned = alpha, stunned
            # Its blink never falls together with your stagger's, which left neither on the screen; and
            # one just arrived, or just hit, is solid
            safe, new = p.invincible, sim.rules.fresh > 0
            if new:
                p.invincible = 0
            tumbling = self._tick - self._hurt < TUMBLE_FRAMES
            if tumbling:
                self._draw_tumble(screen, p, cam_x, t)
            else:
                blinks = self.vs == PLAYING and not new and e.stunned <= 0 and sim.rules.since > TUMBLE_FRAMES
                if blinks and p.invincible % 4 < 2 and p.invincible > 0 and p.dash_timer <= 0:
                    body = self._body(p, t, standing=True)       # faded, never gone: it is what you are looking at
                    body.set_alpha(120)
                    gfx.blit(screen, body, (p.world_x - cam_x - 64, p.y - 100))
                p.draw(screen, cam_x, t, blink=blinks)
            p.invincible = safe
            if self.vs == PLAYING and p.can_dash and hunt.dash_lit(p) and not hunt.unseen(e, p) and not tumbling:
                self._draw_edge(screen, p, cam_x, BLUE if e.rage_active else CYAN)
            self._draw_wrecks(screen, cam_x)
            self._draw_ghosts(screen, cam_x)
            self._draw_claws(screen, e, cam_x)
            self._draw_kits(cam_x, t)
            self.particles.draw(screen, cam_x)
            if self._wash:
                k = math.ceil(4 * self._wash / WASH_FRAMES) / 4      # in four steps: a sheet is kept for each
                gfx.blit(screen, self._flash(tuple(int(c * k) for c in WASH_RGB), 255), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            if e.current_ability and self.vs == PLAYING:        # your trick, as the chase's is felt: at the screen's edges
                glow = edge_glow(EDGE_PX, HEIGHT, TRICKS[e.current_ability][1], 90)
                gfx.blit(screen, glow, (0, 0))
                gfx.blit(screen, gfx.wrap(pygame.transform.flip(glow, True, False)), (WIDTH - EDGE_PX, 0))
            else:                                   # the chase's red edge, with its heart: you are what is closing in
                beat = math.exp(-(self._tick - self._beat) / 10)
                alpha = int(PROXIMITY_GLOW_ALPHA * self.fear() * (0.55 + 0.45 * beat)) // 16 * 16
                if alpha > 0:
                    gfx.blit(screen, edge_glow(EDGE_PX, HEIGHT, RED, alpha), (0, 0))
            if sim.cyber_gun is not None:
                sim.cyber_gun.draw(screen, cam_x, t)
            if sim.heli_bomber is not None:
                sim.heli_bomber.draw(screen, cam_x, t)
            self._draw_marks(screen, cam_x)
            self._draw_droid(screen, p, cam_x)
            self._draw_hud(screen)

        def _draw_wrecks(self, screen, cam_x):
            """The last droid, coming apart: its plates thrown, falling, down on the street and gone."""
            self._wrecks = [w for w in self._wrecks if self._tick - w[0] < SHATTER_FRAMES]
            for at, x, y, plates in self._wrecks:
                f = self._tick - at
                for plate, dx, dy, vx, vy, spin in plates:
                    px, py = x + dx + vx * f, min(y + dy + vy * f + 0.3 * f * f, max(y, pa.GROUND_Y) - 5)
                    turned = gfx.wrap(pygame.transform.rotozoom(plate, spin * f, 1.3))
                    turned.set_alpha(int(255 * min(1.0, 2.2 * (1 - f / SHATTER_FRAMES))))
                    gfx.blit(screen, turned, (px - cam_x - turned.get_width() / 2, py - turned.get_height() / 2))

        def _draw_claws(self, screen, e, cam_x):
            """Your hands through where it was: three cuts in the air in front of you, opening and gone."""
            self._claws = [c for c in self._claws if self._tick - c[0] < CLAW_FRAMES]
            for at, y in self._claws:
                k = (self._tick - at) / CLAW_FRAMES
                if k < 0:
                    continue
                x, grown = e.world_x - cam_x + 34, min(1.0, k * 3)
                for i in range(3):
                    arc = [(x + 16 * i + 44 * math.sin(math.pi * s * grown), e.y - 88 + 12 * i + 58 * s * grown) for s in (0, .25, .5, .75, 1)]
                    gfx.lines(screen, WHITE if k < 0.35 else RED, False, arc, max(1, round(5 * (1 - k))))

        def _draw_dash(self, screen, e, cam_x):
            """The streaks of your dash."""
            x, feet = e.world_x - cam_x, e.y
            if e.pouncing:
                for k in range(5):
                    y = feet - 42 + 9 * k
                    gfx.line(screen, RED, (x - e.facing * (22 + 6 * (k % 2)), y), (x - e.facing * (70 + 16 * (k % 3)), y), 3)

        def _draw_under(self, screen, e, cam_x):
            """You, under the street: your shadow and your eyes through it, and your claws cutting along the top."""
            x, y, t = e.world_x - cam_x, e.y, self._tick
            for w, h, a in ((190, 40, 90), (130, 30, 150)):
                gfx.blit(screen, alpha_ellipse(w, h, (70, 20, 130, a)), (x - w / 2, y + 4))
            for side in (-1, 1):
                gfx.circle(screen, WHITE, (int(x + 12 + 9 * side), int(y + 17)), 4)
            for k in range(4):                      # four talons, one behind the other, never all up together
                up = 16 + 9 * math.sin(t / 4 + k * 1.7)
                cx = x + 44 - 17 * k
                gfx.polygon(screen, INK, [(cx - 12, y + 1), (cx + 4, y - up - 5), (cx + 9, y + 1)])
                gfx.polygon(screen, ICE, [(cx - 8, y), (cx + 3, y - up), (cx + 6, y)])
            for k in range(6):                      # the street torn open behind you
                far = 40 + 26 * k + t * 5 % 26
                gfx.line(screen, ICE, (x - far, y - 2), (x - far - 12, y - 2 - (14 - 2 * k) * abs(math.sin(k * 2.1 + t / 7))), 3)

        def _draw_aim(self, screen, e, p, cam_x):
            """Under the street: where you would be, against the droid as it runs, if you came up now."""
            if not e.buried or self.vs != PLAYING:
                return
            if self._dive is None or self._tick - self._dive[0] >= PLUNGE_FRAMES:
                self._draw_under(screen, e, cam_x)
            if hunt.rising(e):
                return
            x = e.world_x + (e.vx - p.vx) * HUNT_RISE_FRAMES + getattr(e, 'rift_off', 0.0) - cam_x
            on, half = hunt.opening(e, p) == 'now', PHASE_ERUPT_STREET_WIDTH // 2
            gfx.blit(screen, alpha_rect(2 * half, PHASE_ERUPT_HEIGHT, (*(WHITE if on else ICE), 70 if on else 40), 6), (x - half, e.y - PHASE_ERUPT_HEIGHT))
            for side in (-half, half):
                gfx.line(screen, WHITE if on else ICE, (x + side, e.y - PHASE_ERUPT_HEIGHT), (x + side, e.y), 4 if on else 2)

        def _draw_droid(self, screen, p, cam_x):
            """Over the droid's head: its pips and, once it has one, its dash -- lit while it is ready to
            dash out of yours, and refilling while it is not.  Off the screen, an arrow says how far."""
            x, y = p.world_x - cam_x, self._strip_y(p)
            if x > WIDTH - 20 or x < 20:
                right = x > WIDTH - 20
                at = WIDTH - 34 if right else 34
                tip = 20 if right else -20
                gfx.polygon(screen, CYAN, [(at + tip, p.y - 40), (at, p.y - 54), (at, p.y - 26)])
                return
            if self.vs in (ROUND_OVER, MATCH_OVER):
                return                              # YOU ARE DOWN, and the card after it
            if p.y < 0:                             # over the top of the screen: where it will come down
                gfx.polygon(screen, CYAN, [(x, 84), (x - 14, 104), (x + 14, 104)])
            if self.sim.rules.fresh and p.y < 400:
                return                              # on its way down, faster than its lights could follow
            n, w, colour = p.max_health, 18, pa.SKIN_COLOURS.get(p.skin_color, CYAN)
            e = self.sim.enemy
            if not e.buried and e.y < p.y - 20 and pygame.Rect(int(x) - 50, int(y) - 40, 100, 60).colliderect((e.world_x - cam_x - e.width / 2, e.y - e.height, e.width, e.height)):
                return                              # you are over it: they would be drawn across you
            left = x - (n * w + (n - 1) * 4) / 2
            for k in range(n):
                rect = pygame.Rect(int(left + k * (w + 4)), int(y), w, 9)
                gfx.rect(screen, INK, rect.inflate(4, 4), border_radius=4)
                gfx.rect(screen, colour if k < p.health else (70, 40, 60), rect, border_radius=3)
            habit = self.sim.rules.bot.habit
            down = self.sim.rules.droids
            top = "ACE: " * hunt.ace(down) + "QUARRY: " * hunt.quarry(down)
            if self.vs == PLAYING and p.can_dash:       # how it plays: named as it comes or changes, then its sign
                scared = hunt.panics(p)
                kinds = ['panic'] if scared else ['ace'] * hunt.ace(down) + ['quarry'] * hunt.quarry(down) + (habit.split('+') if habit else [])
                if self._tag[0] != (down, *kinds):
                    self._tag = ((down, *kinds), self._tick)
                if self.sim.rules.fresh:
                    self._tag = (self._tag[0], self._tick)
                if hunt.unseen(e, p):               # it has lost you
                    word = outlined("?", 46 + int(5 * math.sin(self._tick / 5)), VIOLET)
                    gfx.blit(screen, word, (x - word.get_width() / 2, y - 14 - word.get_height()))
                elif kinds and (self._tick - self._tag[1] < TAG_FRAMES or self.sim.rules.new_habit and not scared):
                    words = PANIC if scared else top + (habit or '').upper().replace('+', ' + ')
                    tag = outlined(words.strip(' :'), 26, HABIT_RGB[None if scared or not habit else habit.split('+')[0]])
                    gfx.blit(screen, tag, (x - tag.get_width() / 2, y - 38))
                else:
                    for k, kind in enumerate(kinds):
                        self._draw_sign(screen, kind, x + (k - (len(kinds) - 1) / 2) * 30, y - 24)
            if p.can_dash:
                share = 1.0 - min(1.0, p.dash_cooldown / max(1, p.dash_cooldown_now)) if p.dash_cooldown > 0 else 1.0
                share = 1.0 if hunt.dash_lit(p) else min(share, 0.95)
                if share < 1:                     # spent: how long until its outline is back
                    bar = pygame.Rect(int(x - 34), int(y + 13), 68, 7)
                    gfx.rect(screen, INK, bar.inflate(4, 4), border_radius=4)
                    gfx.rect(screen, CYAN, (bar.x, bar.y, int(68 * share), 7), border_radius=3)
                way = hunt.off_level(e, p)
                if way and self.vs == PLAYING:      # open, but a DASH from here goes under it, or over
                    cx, cy, d = int(x + 48), int(y - 10), 8 * way
                    gfx.polygon(screen, INK, [(cx - 13, cy + d + 2 * way), (cx + 13, cy + d + 2 * way), (cx, cy - d - 6 * way)])
                    gfx.polygon(screen, GOLD, [(cx - 9, cy + d), (cx + 9, cy + d), (cx, cy - d)])
            if p.can_shoot:                         # its blaster: a gold round, filled while one is loaded
                at = (int(left + n * (w + 4) + 7), int(y + 4))
                gfx.circle(screen, INK, at, 8)
                gfx.circle(screen, GOLD if p.shot_ready else (110, 100, 70), at, 5, 0 if p.shot_ready else 2)
            if p.can_trap:                          # ...and its trap: a lime one, on the other side
                at, lit = (int(left - 11), int(y + 4)), hunt.trap_lit(self.sim.seats[1])
                gfx.circle(screen, INK, at, 8)
                gfx.circle(screen, TRAP_COLOUR if lit else (80, 95, 60), at, 5, 0 if lit else 2)
            self._draw_cue(screen, x, y, e, p)
            if hunt.aiming(p) and self.vs == PLAYING:
                self._draw_aimed(screen, x, e, p, cam_x)
            mark = hunt.opening(e, p) if self.vs == PLAYING else None
            if mark == 'now' or mark and self.sim.rules.marked:
                box = pygame.Rect(int(x - 34), int(p.y - p.height - 10), 68, p.height + 18)     # bright: now, and it lands clean
                self._draw_brackets(screen, box, *((GOLD, 4) if mark == 'now' else ((150, 132, 70), 2)))

        @staticmethod
        def _draw_brackets(screen, box, rgb=GOLD, thick=4):
            for cx, sx in ((box.left, 1), (box.right, -1)):
                for cy, sy in ((box.top, 1), (box.bottom, -1)):
                    gfx.lines(screen, rgb, False, [(cx + 14 * sx, cy), (cx, cy), (cx, cy + 14 * sy)], thick)

        def _draw_sign(self, screen, kind, x, y):
            """How a droid plays, as a sign over it."""
            x, y, rgb = int(x), int(y), GOLD if kind == 'quarry' else RED if kind == 'ace' else HABIT_RGB[None if kind == 'panic' else kind]
            gfx.circle(screen, INK, (x, y), 14)
            gfx.circle(screen, rgb, (x, y), 13, 2)
            if kind in ('quarry', 'ace'):           # a crown
                gfx.polygon(screen, rgb, [(x - 7, y + 5), (x - 8, y - 5), (x - 3, y - 1), (x, y - 7), (x + 3, y - 1), (x + 8, y - 5), (x + 7, y + 5)])
            elif kind == 'cool':                    # a snowflake
                for a in (0, 60, 120):
                    dx, dy = 8 * math.cos(math.radians(a)), 8 * math.sin(math.radians(a))
                    gfx.line(screen, rgb, (x - dx, y - dy), (x + dx, y + dy), 3)
            elif kind == 'quick':                   # a bolt
                gfx.polygon(screen, rgb, [(x + 2, y - 9), (x - 6, y + 2), (x - 1, y + 2), (x - 2, y + 9), (x + 6, y - 2), (x + 1, y - 2)])
            elif kind == 'hopper':                  # up, and up
                for dy in (-4, 3):
                    gfx.lines(screen, rgb, False, [(x - 6, y + dy + 3), (x, y + dy - 3), (x + 6, y + dy + 3)], 3)
            else:                                   # jumpy, and in a panic: startled
                gfx.rect(screen, rgb, (x - 2, y - 8, 4, 10))
                gfx.rect(screen, rgb, (x - 2, y + 4, 4, 4))

        def _draw_aimed(self, screen, x, e, p, cam_x):
            """It has turned to shoot you: a line from its blaster to you, closing up as the shot comes."""
            k = 1 - hunt.aiming(p) / (HUNT_AIM_FRAMES + 1)
            gun, you = (x - 22, p.y - p.height // 2), (e.world_x - cam_x + 18, p.y - p.height // 2)
            for side in (-1, 1):
                off = side * 22 * (1 - k)
                gfx.line(screen, RED, gun, (you[0], you[1] + off), 2 + (k > 0.7))
            gfx.circle(screen, GOLD, gun, int(4 + 7 * k))
            gfx.circle(screen, WHITE, gun, int(2 + 4 * k))

        def _draw_cue(self, screen, x, y, e, p):
            """For the first droids, the button to press now, over its lights: held a moment, so it can be read."""
            move = hunt.cue(e, p) if self.vs == PLAYING and self.sim.rules.marked else None
            if self._pops and move in ('shoot', 'trick') and self._tick - self._pops[-1][0] < 20:
                move = None                         # what you just did is being said: these can wait
            last, shown = self._cue
            kept = self.vs == PLAYING and self._tick - last <= 2 and not hunt.cue_wrong(e, p, 'come up' if e.buried else shown)
            if kept and (move is None or move != shown) and self._tick - self._cue_from < CUE_FRAMES:
                move = shown                        # up long enough to be read
            if not move or e.stunned > 0:
                return
            if move != shown or self._tick - last > 2:
                self._cue_from = self._tick
            self._cue = (self._tick, move)
            word, action, colour = next(((w, a, c) for m, w, a, c, _ in MOVES if m == move), (None, 'jump', RED))
            said, colour = CUES[move] if move != 'trick' else self.move_word(move, word, colour)
            if move == 'shoot' and hunt.shot_wise(p):
                said = AIR_CUE
            key, words = text_surface(self._button(0, action), 24, WHITE), text_surface(said, 26, colour)
            w = key.get_width() + words.get_width() + 34
            left, top = max(12, min(WIDTH - 12 - w, x - w / 2)), max(84, y - 84 - 16 * hunt.panics(p))
            you = pygame.Rect(int(e.world_x - self.camera.get_x()) - 40, int(e.y) - e.height - 26, 80, e.height + 30)
            top = clear_of(you, pygame.Rect(left, top, w, 34))
            gfx.blit(screen, alpha_rect(int(w), 34, (8, 8, 20, 220), 8), (left, top))
            gfx.rect(screen, colour, (left + 4, top + 4, key.get_width() + 12, 26), 2, border_radius=5)
            gfx.blit(screen, key, (left + 10, top + 17 - key.get_height() / 2))
            gfx.blit(screen, words, (left + key.get_width() + 26, top + 17 - words.get_height() / 2))

        def _strip_y(self, p):
            """How far down the screen the droid's pips are: over its head, or over yours if you are in the way."""
            return 170 if p.y < 0 else max(p.y + self._strip_off, 62 if self._strip_off < 0 else 170)

        def _move_strip(self):
            """Where it should be, gone to a few px a frame, and stayed at a while: it does not flit."""
            e, p = self.sim.enemy, self.sim.seats[1].player
            over, off = -p.height - 34, -p.height - 34
            if abs(e.world_x - p.world_x) < 75 and over - 40 < e.y - p.y < e.height + 26 + over + 14:
                off = e.y - p.y - e.height - 34
            banner = any(not s[5] for s in self._says) and abs(p.world_x - self.camera.get_x() - WIDTH / 2) < 340
            top = p.y < 140 + (30 if self._strip_low else 0)           # so high that its lights would be on it
            self._strip_low = top or banner and p.y + over < 240 + (40 if self._strip_low else 0)
            if self._strip_low:
                off = 44                            # up by a banner: under its feet
            if self.sim.rules.fresh == hunt.FPS - 1:
                self._strip_off = off
            self._strip_off += max(-STRIP_PX, min(STRIP_PX, off - self._strip_off))

        def _draw_marks(self, screen, cam_x):
            self._rings = [r for r in self._rings if self._tick - r[0] < 18]
            for at, x, y, colour, size in self._rings:
                k = (self._tick - at) / 18
                if k >= 0:
                    gfx.circle(screen, colour, (int(x - cam_x), int(y)), int(14 + size * (1 - (1 - k) ** 3)),
                               max(1, int(7 * (1 - k))))
            self._pops = [m for m in self._pops if self._tick - m[0] < 34]
            for at, x, y, words, colour in self._pops * (self._tick - self._cue[0] > 1):        # one thing said at a time: what to press, first
                x = self.sim.enemy.world_x if x is None else self.sim.seats[1].player.world_x if x == 'droid' else x
                k = (self._tick - at) / 34
                surf = outlined(words, 34, colour, alpha=255 if k < 0.6 else 255 * (1 - k) / 0.4)
                p, left, top = self.sim.seats[1].player, x - cam_x - surf.get_width() / 2, y - 26 * k
                strip = self._strip_y(p) - 48      # clear of the droid's pips and its signs
                if left - 60 < p.world_x - cam_x < left + surf.get_width() + 60 and top + surf.get_height() > strip and top < max(strip + 60, p.y):
                    top = strip - surf.get_height()
                left = max(12, min(WIDTH - 12 - surf.get_width(), left))
                banner = any(not s[5] for s in self._says) and left < WIDTH / 2 + 300 and left + surf.get_width() > WIDTH / 2 - 300
                top = max(top, 192 if banner else 84)       # never behind your health or a banner, nor off the side
                shade = int(150 * (1 if k < 0.6 else (1 - k) / 0.4)) // 15 * 15          # over a billboard's lines: on a plate
                gfx.blit(screen, alpha_rect(surf.get_width() + 14, surf.get_height() - 2, (8, 8, 20, shade), 8), (left - 7, top + 1))
                gfx.blit(screen, surf, (left, top))

        # ---- the HUD ---------------------------------------------------------------------------
        TILE_W, TILE_H, TILE_GAP = 236, 46, 16

        def move_tiles(self):
            """Where each move's tile is, along the bottom, under the street: {move: rect}."""
            left = (WIDTH - len(MOVES) * self.TILE_W - (len(MOVES) - 1) * self.TILE_GAP) // 2
            return {m[0]: pygame.Rect(left + i * (self.TILE_W + self.TILE_GAP), HEIGHT - self.TILE_H - 14,
                                      self.TILE_W, self.TILE_H) for i, m in enumerate(MOVES)}

        def move_word(self, move, word, colour):
            """A move's name and colour as they are now: TRICK is named by the one it would do."""
            if move == 'trick' and self.sim.enemy.buried:
                return "COME UP" if self.sim.enemy.rise is None else "COMING UP", ICE
            return TRICKS[hunt.next_trick(self.sim.enemy)] if move == 'trick' else (word, colour)

        def _trick_whole(self, e):
            """How long the trick running lasts, in frames."""
            if self._trick_ran[0] != e.current_ability or e.ability_timer > self._trick_ran[1]:
                self._trick_ran = (e.current_ability, e.ability_timer)
            return self._trick_ran[1]

        def _draw_moves(self, screen):
            """Your moves: each fills as it comes back and is lit once it is ready, its button on it."""
            if self.sim.enemy.stunned <= 0:
                self._stag = 0
            e, back = self.sim.enemy, hunt.charges(self.sim.enemy)
            for (move, word, action, colour, _), rect in zip(MOVES, self.move_tiles().values()):
                word, colour = self.move_word(move, word, colour)
                share = back[move]
                on = move == 'trick' and e.current_ability is not None      # running: what is left of it, draining
                if on:
                    share = 0.98 * min(1.0, e.ability_timer / max(1, self._trick_whole(e)))
                if on and e.buried:                 # yours to end: lit, and how long you have
                    share = 0.98 * getattr(e, 'rift_left', 0) / HUNT_RIFT_FRAMES if e.rise is None else 0.0
                elif e.buried or e.phase_shift_active:
                    share = 0.0                     # of no use down there, nor on the way up
                if self.sim.rules.over:
                    share = min(share, 0.95)        # it is done: none of them answers
                if e.stunned > 0:                   # held: none of them answers, and they fill as it lets you go
                    self._stag = max(self._stag, e.stunned)
                    share = min(share, 0.95 * (1 - e.stunned / (self._stag + 1)))
                lit = share >= 1
                fast = move == 'dash' and not lit and self.vs == PLAYING and hunt.close_on(e, self.sim.seats[1].player)
                word += f" x{HUNT_CLOSE_REFILL}" * fast      # on its tail: coming back faster, and seen to
                gfx.blit(screen, alpha_rect(rect.w, rect.h, (10, 10, 24, 215), 8), rect.topleft)
                if lit:
                    gfx.rect(screen, tuple(int(c * 0.92) for c in colour), rect, border_radius=8)
                elif share > 0:
                    gfx.rect(screen, tuple(int(c * (0.7 if fast or on and e.buried else 0.4)) for c in colour),
                             (rect.x, rect.y, max(10, int(rect.w * share)), rect.h), border_radius=8)
                gfx.rect(screen, colour, rect, 2, border_radius=8)
                key = text_surface(self._button(0, action).replace("LEFT ", "L ").replace("RIGHT ", "R "), 22, WHITE)
                kw = max(30, key.get_width() + 14)
                gfx.rect(screen, INK, (rect.x + 8, rect.centery - 15, kw, 30), border_radius=6)
                gfx.blit(screen, key, (rect.x + 8 + (kw - key.get_width()) / 2, rect.centery - key.get_height() / 2))
                room = rect.w - kw - 22
                name = text_surface(word, 28, INK if lit else (225, 225, 238))
                gfx.blit(screen, name, (rect.x + kw + 14 + (room - name.get_width()) / 2,
                                        rect.centery - name.get_height() / 2))

        PIP_W, PIP_H, PIP_GAP = 44, 22, 6

        def _draw_health(self, screen):
            """Your pips, as the chase draws the droid's: a lost one flashes.  Not there while nothing can take one."""
            rules, w = self.sim.rules, self.PIP_W
            if rules.learning:
                return
            left = WIDTH / 2 - (HUNT_YOUR_PIPS * (w + self.PIP_GAP) - self.PIP_GAP) / 2
            gfx.blit(screen, alpha_rect(HUNT_YOUR_PIPS * (w + self.PIP_GAP) + 14, self.PIP_H + 20, (8, 8, 20, 170), 10), (left - 10, 12))
            for i in range(HUNT_YOUR_PIPS):
                box = pygame.Rect(left + i * (w + self.PIP_GAP), 22, w, self.PIP_H)
                on = i < rules.pips
                gfx.blit(screen, hud_pip(w, self.PIP_H, pip_colour(rules.pips, HUNT_YOUR_PIPS, self._tick / 60)) if on else hud_socket(w, self.PIP_H), box.topleft)
                if i == rules.pips and self._tick - self._lost < 12:
                    gfx.rect(screen, WHITE, box.inflate(6, 6), border_radius=4)

        def _draw_hud(self, screen):
            rules = self.sim.rules
            if self.vs == MATCH_OVER:
                return
            self._draw_moves(screen)
            self._draw_health(screen)
            gfx.blit(screen, outlined(droids_words(rules.droids), 44, GOLD), (24, 14))
            self._says = [s for s in self._says if self._tick - s[0] < SAY_S * 60]
            for at, words, colour, px, under, left in self._says:
                k = (self._tick - at) / (SAY_S * 60)
                size = int(px * (1 + 0.6 * max(0.0, 1 - k * 9)))
                alpha = 255 if k < 0.75 else 255 * (1 - k) / 0.25
                surf = outlined(words, size, colour, alpha=alpha)
                gfx.blit(screen, surf, (24 if left else WIDTH / 2 - surf.get_width() / 2, 104 - (size - px) / 2))
                if left and under:                  # over the street's own lights: on a plate
                    wide = max(outlined(line, 30, WHITE).get_width() for line in under.split('\n'))
                    gfx.blit(screen, alpha_rect(wide + 16, 32 * len(under.split('\n')) + 4, (8, 8, 20, int(alpha * 0.6)), 8), (16, 110 + px))
                for i, line in enumerate((under or '').split('\n')):
                    small = outlined(line, 30, (240, 240, 250) if i < 2 and left or not i else GOLD, alpha=alpha)
                    gfx.blit(screen, small, (24 if left else WIDTH / 2 - small.get_width() / 2, 112 + px + 32 * i))

        # ---- before and after ----------------------------------------------------------------------
        def _draw_intro(self, screen):
            """The whole of it: what you are, what it takes, and three moves."""
            w, h = INTRO_W, 400
            x, y = WIDTH // 2 - w // 2, 90
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 235), 14), (x, y))

            def centred(words, px, colour, yy):
                s = text_surface(words, px, colour)
                gfx.blit(screen, s, (WIDTH // 2 - s.get_width() // 2, yy))
            centred(f"YOU ARE THE PHANTOM: {self.level.upper()}", 54, (255, 80, 120), y + 22)
            centred("Take down as many droids as you can before your health is gone.", 28, (235, 235, 245), y + 76)
            centred("At first nothing can hurt you: try everything. Coins bring your moves back.", 24, (190, 230, 200), y + 106)
            for k, (_, word, action, colour, does) in enumerate(MOVES):
                yy = y + 134 + k * 48
                key = text_surface(self._button(0, action), 24, WHITE)
                kw = max(44, key.get_width() + 18)
                gfx.rect(screen, (34, 32, 56), (x + 130 - kw, yy, kw, 36), border_radius=6)
                gfx.rect(screen, colour, (x + 130 - kw, yy, kw, 36), 2, border_radius=6)
                gfx.blit(screen, key, (x + 130 - kw + (kw - key.get_width()) / 2, yy + 18 - key.get_height() / 2))
                name = text_surface(word, 30, colour)
                gfx.blit(screen, name, (x + 150, yy + 18 - name.get_height() / 2))
                line = text_surface(does, 24, (225, 225, 238))
                gfx.blit(screen, line, (x + 250, yy + 18 - line.get_height() / 2))
            for left, words, lit in ((x + 190, "OUTLINED: IT DODGES", True), (x + 560, "GOLD BRACKETS: DASH", False)):
                art = self._droid_art(hunt.WALL[1], True)
                gfx.blit(screen, art, (left - 32, y + 282))
                if lit:
                    gfx.rect(screen, CYAN, (left - 22, y + 292, 44, 66), 3, border_radius=14)
                else:
                    self._draw_brackets(screen, pygame.Rect(left - 27, y + 290, 54, 68))
                word = text_surface(words, 32, CYAN if lit else GOLD)
                gfx.blit(screen, word, (left + 40, y + 324 - word.get_height() // 2))
            centred(f"{self._button(0, 'jump')}: JUMP     {self._button(0, 'holdback')}: HOLD BACK     {self.pause_words()}     PRESS ANY MOVE TO BEGIN   {max(1, int(self.timer) + 1)}", 22, (190, 190, 212), y + 368)

        def _draw_round_over(self, screen):
            if self._says:
                return                              # a takedown at the last says it better
            word = outlined("YOU ARE DOWN", 110, RED)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 130))

        def advice(self):
            """The one thing that cost this hunt most, and its answer."""
            rules, sim = self.sim.rules, self.sim
            cost = {f"IT DASHED OUT OF YOUR DASH {rules.dodged} TIMES: MAKE IT SPEND ITS OWN FIRST": rules.dodged,
                    f"LASER GATES CAUGHT YOU {sim.laser_zaps} TIMES: DASH THROUGH THEM": sim.laser_zaps}
            if not getattr(sim.enemy, 'asked', 0):
                return UNTRIED
            words = max(cost, key=cost.get)
            return words if cost[words] >= 3 else TIPS[hunt.rank(rules.droids)]

        def _droid_art(self, skin, known):
            """A droid standing, in *skin*'s colours, or only its shape while it has never been taken."""
            key = (skin, known)
            if key not in self._arts:
                p, art = self.sim.seats[1].player, gfx.surface((64, 76), pygame.SRCALPHA)
                was = p.y, p.invincible, p.dash_timer, p.skin_color, p.shield_timer, p.boost, p.fireballs, p.muzzle
                p.y, p.invincible, p.dash_timer, p.skin_color, p.shield_timer, p.boost, p.fireballs, p.muzzle = 70, 0, 0, skin, 0, 0.0, [], 0
                p.draw(art, p.world_x - 32, 0, blink=False)
                p.y, p.invincible, p.dash_timer, p.skin_color, p.shield_timer, p.boost, p.fireballs, p.muzzle = was
                if not known:
                    art = pygame.mask.from_surface(art).to_surface(setcolor=(52, 50, 78, 255), unsetcolor=(0, 0, 0, 0))
                self._arts[key] = art
            return self._arts[key]

        def _draw_wall(self, screen, y):
            """One of each droid there is, over every hunt played: taken, how often; or still to take."""
            all_of, n = hunt.taken(self.stats), len(hunt.WALL)
            for k, skin in enumerate(hunt.WALL):
                x = WIDTH / 2 + (k - (n - 1) / 2) * 96
                art = self._droid_art(skin, bool(all_of[skin]))
                gfx.blit(screen, art, (x - 44, y - 42))
                new = skin in self.first_taken
                word = text_surface("NEW" if new else str(all_of[skin]) if all_of[skin] else "?", 26, GOLD if new else (225, 225, 238) if all_of[skin] else (110, 108, 140))
                gfx.blit(screen, word, (x + 14, y - word.get_height() / 2))

        def _draw_match_over(self, screen):
            gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))
            rules = self.sim.rules
            w, h = 860, 474
            x, y = WIDTH // 2 - w // 2, 66
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 232), 14), (x, y))
            got, up = hunt.rank(rules.droids), hunt.next_rank(rules.droids)
            letter = outlined(got, 220, RANK_RGB[got])
            gfx.blit(screen, letter, (x + 150 - letter.get_width() / 2, y + 170 - letter.get_height() / 2))
            word = text_surface("NEW BEST" if self.new_best else "RANK", 28, GOLD if self.new_best else (190, 190, 215))
            gfx.blit(screen, word, (x + 150 - word.get_width() / 2, y + 30))
            gfx.blit(screen, text_surface(droids_words(rules.droids), 78, GOLD), (x + 300, y + 36))
            for k, (label, value) in enumerate((("HITS", rules.hits), ("SECONDS", rules.frames // 60), ("COINS", f"+{self.paid}"))):
                gfx.blit(screen, text_surface(str(value), 52, GOLD if label == 'COINS' else WHITE), (x + 302 + k * 160, y + 130))
                gfx.blit(screen, text_surface(label, 24, (170, 170, 195)), (x + 302 + k * 160, y + 178))
            best = hunt.best(self.stats, self.level)
            if best:
                words = f"BEST ON {self.level.upper()}: {droids_words(best[0])}"
                if self.new_best and self.before:
                    words += f"   (IT WAS {self.before[0]})"
                gfx.blit(screen, text_surface(words, 26, (200, 200, 222)), (x + 302, y + 226))
            goal = f"{droids_words(up[1] - rules.droids)} MORE FOR RANK {up[0]}{': THE LAST IS THE ACE' * hunt.ace(up[1] - 1)}" if up else "THE TOP RANK. NOW BEAT YOURSELF"
            word = text_surface(goal, 34, RANK_RGB[up[0]] if up else GOLD)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, y + 296))
            word = text_surface(self.advice(), 24, (225, 225, 238))
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, y + 352))
            self._draw_wall(screen, y + 432)
            words = dict(self.RESULT_ITEMS)
            for key, rect, ok in self._result_items():
                self._draw_button(screen, rect, words[key], key == self.focus, ok)
            nav = self.nav_words()
            self._draw_strip([(nav['move'], "CHOOSE"), (nav['select'], "SELECT"), (nav['back'], "BACK")])

    return HuntGame


assert set(NEW) == {d['new'] for d in HUNT_DROIDS}
assert set(RANK_RGB) == {hunt.rank(n) for n in range(40)}
