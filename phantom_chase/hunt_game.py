"""The HUNT's shell: you are the Phantom and a droid runs from you, as in a chase (PLAY > HUNT).  The rules are
the chase's, stepped by phantom_chase/hunt.py; this is versus's shell (versus_game.build) with no lobby, and
the street is drawn as a chase's is.

Everything that happens is said as what it is, in the chase's own words: what took a pip and how many are left,
what stunned you and for how long.  What you are after is always up: CATCH IT, its pips, and how far it has got.
It writes to the save the best hunt at this level and how many were caught (hunt.record), and its coins.
"""

import math
import random

import pygame

from phantom_chase import districts, glyphs, hud, hunt, looks, ready, versus, versus_game
from phantom_chase.hud import NEON_YELLOW
from phantom_chase.render import edge_glow, alpha_ellipse, alpha_rect, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (CATCH_STUN_FRAMES, COIN_CHAIN_FRAMES, DIFFICULTIES, HEARTBEAT_FAST_S, HEARTBEAT_SLOW_S, HUNT_AIM_FRAMES,
                                  HUNT_AMBUSH_GONE_FRAMES, HUNT_COINS, HUNT_FEAT_COINS, HUNT_KEPT_FRAMES, HUNT_RANKS, HUNT_REVERSAL_HOLD_FRAMES,
                                  HUNT_REVERSAL_SLOW_FRAMES, HUNT_REVERSAL_TELL_FRAMES, HUNT_RIFT_FRAMES, HUNT_RISE_FRAMES,
                                  PHASE_ERUPT_HEIGHT, PHASE_ERUPT_STREET_WIDTH, PROXIMITY_CLOSE_PX,
                                  PROXIMITY_GLOW_ALPHA, PROXIMITY_NEAR_PX, REVERSAL_FRAMES, REVERSAL_STRIKES, SUPER_CHARGE,
                                  TENSION_FALL, TENSION_RISE)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
INTRO_S = 40.0                          # the rules, to be read (any move begins the hunt); once they have been, straight in
PAGE_TOP, PAGE_LEFT_W = 176, 440        # the rules page: where its lists start, and how wide the one on the left is
PAGE_RIGHT, PAGE_ROW_H = 568, 58        # ...and the moves on the right, a row each
REVERSAL_SLOWEST = 0.3                  # the world comes back from its Reversal's hold at this much of its speed, easing up to all of it
CAUGHT_S = 2.0                          # YOU CAUGHT IT, and then the result
SAY_S = 1.7
CLEAR_SAID = 3                          # IT DASHED CLEAR is said this often a hunt: after that it is seen
HOLD_HIT, HOLD_CAUGHT = 5, 14           # frames the world holds as you take a pip, and the last one
WASH_RGB = (70, 46, 6)                  # light laid over the city, which it never dulls
WASH_FRAMES = 12                        # a catch gilds the screen for this long: red is for what you lose
CLAW_FRAMES = 16                        # your hands go through where it was for this long
SHATTER_FRAMES = 70                     # the droid comes apart over this long
PLUNGE_FRAMES = 10                      # going under the street in a PHASE SHIFT
TUMBLE_FRAMES = 30                      # a droid you caught goes over, once round, in this long, the hold with it
CUE_FRAMES = 27                         # a cue stays up at least this long
BODY_FEET = (130, 124)                  # a droid's feet on a surface of its own (_body)
POP_FRAMES = 70                         # what just happened stays up this long
EDGE_PX = 90                            # how far in from each side a trick's light comes
INK, WHITE = (8, 8, 20), (255, 255, 255)
RED, CYAN, GOLD, VIOLET, BLUE, ICE = ((255, 60, 90), (90, 235, 255), (255, 225, 110), (190, 110, 255), (95, 130, 255),
                                       (150, 215, 255))
ORANGE, PINK, REVERSAL_RGB = (255, 150, 60), (255, 120, 205), (255, 220, 60)      # the last is the Reversal's own, as in a chase
TURNING = "IT IS TURNING ON YOU"        # over the droid while it gathers itself for its Reversal
SAY_Y = 150                             # what is said across the middle, clear of the HUD: where a chase's banners are
RANK_RGB = {'D': (170, 170, 195), 'C': (120, 220, 160), 'B': CYAN, 'A': GOLD, 'S': (255, 90, 160), 'S+': (255, 255, 255)}
TRICKS = {'stealth': ("STEALTH", VIOLET), 'rage': ("RAGE", BLUE), 'phase_shift': ("PHASE SHIFT", ICE)}      # each the colour your body turns
POWERS = {'ambush': ("AMBUSH", ORANGE), 'split': ("SPLIT", PINK)}
# what each does, said the first time you do it; {} is the button it is on
MOVE_HOW = {'stealth': "IT CANNOT SEE YOU: RUN INTO IT", 'rage': "YOU RUN FASTER", 'phase_shift': "GET UNDER IT, THEN {} TO COME UP",
            'ambush': "RUN AT IT. IF IT JUMPS YOU, JUMP WITH IT", 'split': "A SECOND YOU, HUNTING IT WITH YOU"}

# what took one of the droid's pips: as it is said, and on the card
TOOK = {'phantom': ("CAUGHT IT", "CAUGHT"), 'phantom_shot': ("SHOT IT", "SHOT"), 'spikes': ("SPIKES GOT IT", "SPIKES"),
        'cyber_gun': ("THE CYBER GUN GOT IT", "CYBER GUN"), 'bomb': ("A BOMB GOT IT", "BOMB"),
        'laser_gate': ("A LASER GATE GOT IT", "LASER GATE"), 'pit': ("IT FELL", "FALL")}
# what stunned you (hunt.STUNS): as it is said while it holds you, on the card, and what to do about it
STUNNED = {'perfect': ("ITS PERFECT DASH", "PERFECT DASH", "ITS DASH WAS READY. SHOOT FROM CLOSE BEHIND, OR USE STEALTH"),
           'shot': ("IT SHOT YOU", "ITS SHOT", "JUMP AS IT TAKES AIM"),
           'trap': ("ITS TRAP", "ITS TRAP", "JUMP OVER THE TRAP IT DROPS"),
           'gate': ("LASER GATE", "LASER GATE", "HOLD BACK ON A LASER GATE'S STRIP, OR DASH THROUGH IT"),
           'rubble': ("BULKHEAD RUBBLE", "RUBBLE", "DOUBLE JUMP THE RUBBLE WHERE IT BREAKS A BULKHEAD"),
           'spikes': ("SPIKES", "SPIKES", "JUMP THE SPIKES"),
           'downdraft': ("DOWNDRAFT", "DOWNDRAFT", "KEEP OUT OF A VENT IT HAS JUST RIDDEN"),
           'gun': ("THE CYBER GUN", "CYBER GUN", "THE DROID JUMPS THE CYBER GUN'S SHOT: JUMP IT TOO"),
           'bomb': ("A BOMB", "BOMB", "KEEP OUT OF A BOMB'S RING ON THE STREET"),
           'reversal': ("ITS REVERSAL", "REVERSAL", "IT TURNS ON YOU ONLY IF IT SEES YOU NEAR: USE STEALTH, OR RUN AND DASH"),
           'shield': ("ITS SHIELD", "SHIELD", "SHOOT ITS SHIELD OFF: CATCHING IT SETS IT OFF")}
UNTRIED = "RUNNING INTO IT IS NOT ENOUGH: PRESS THE MOVES AT THE TOP LEFT"

# one of the city's guns comes in: its name, and what that is to you
CAME = {'gun': ("THE CYBER GUN", "IT SHOOTS AT THE DROID. JUMP WHAT MISSES"),
        'bomb': ("THE HELI BOMBER", "IT BOMBS THE DROID. KEEP OUT OF THE RINGS")}

# what the cue over the droid says to do (hunt.cue), after the button it is on
CUES = {'jump': ("JUMP ITS SHOT", RED), 'dash': ("DASH: CATCH IT", GOLD), 'shoot': ("SHOOT IT", GOLD), **TRICKS, **POWERS}

# (a move of hunt.MOVES, its name, its colour, what it does)
MOVES = (('dash', "DASH", hud.DASH_COLOUR, "Lunge, and catch it"),
         ('shoot', "SHOOT", GOLD, "From close: it can jump it"),
         ('stealth', *TRICKS['stealth'], "It cannot see you"),
         ('rage', *TRICKS['rage'], "You run faster"),
         ('phase_shift', *TRICKS['phase_shift'], "Under the street, and up"),
         ('ambush', *POWERS['ambush'], "Come at it from ahead"),
         ('split', *POWERS['split'], "A second you hunts it too"))
BEST_HELD, BEST_STAYS = 70, 150          # frames the move that stands out stays so while it is ready: before a better one takes its
                                        # place, and with nothing better.  Half a second was gone before it was read
SLOT_NAMES = {'phase_shift': "PHASE"}    # on its slot in the HUD, which is narrow
# The keys and the pad's controls a move takes when its own is the player's for something else
SPARE_KEYS = (pygame.K_q, pygame.K_e, pygame.K_r, pygame.K_c, pygame.K_v, pygame.K_z, pygame.K_x, pygame.K_t, pygame.K_g)
PAD_OWN = {'stealth': 'lb', 'rage': 'rb', 'phase_shift': 'y', 'ambush': 'b', 'split': 'lt'}
PAD_SPARE = ('lb', 'rb', 'y', 'b', 'lt', 'rt', 'x', 'a', 'rs', 'ls', 'back')


def clear_of(you, plate):
    """How far down the screen *plate* goes so as not to cover *you*: over your head, or under your feet."""
    if not you.colliderect(plate):
        return plate.top
    return you.top - plate.h - 4 if you.top - plate.h - 4 >= 84 else you.bottom + 4


def level_of(settings):
    level = settings.get('difficulty', 'normal')
    return level if level in DIFFICULTIES else 'normal'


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
        # The run's own pause menu and end card, row for row
        @property
        def PAUSE_ITEMS(self):
            return (('resume', "RESUME"), ('again', "RESTART"), ('moves', "MOVE LIST"), ('ready', f"ABILITIES: {dict(ready.LOOKS)[self.ready_look]}"),
                    ('settings', "SETTINGS"), ('menu', "MAIN MENU"))

        RESULT_ITEMS = (('again', "HUNT AGAIN"), ('menu', "MAIN MENU"))
        SIM_KEY = {**{move: codes[0] for move, codes in hunt.KEYS.items()}, **pa.DEFAULT_BINDINGS}

        def __init__(self):
            self._stale = None                      # keys down since a menu: not moves until let go
            self.shown = set()                      # the moves and the guns told of this sitting
            self._coin_at, self._coin_step = -99, 0
            self.read = False                       # the rules have been read once this sitting
            self.page_up = False                    # MOVE LIST, over the pause menu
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
            self._slow, self._beats = 0, 0.0        # frames left of the world coming back to speed; and the share of a step owed
            self._turning = 0                       # its Reversal, gathering, as it was a frame ago
            self._ready_at = {}                     # move: the tick it came back
            self._was_ready = set(hunt.MOVES)
            self._not_yet = {}                      # move: the tick it was last pressed too soon
            self._stood_out = None, 0, 0            # the move that stands out, since when, and when it was last the best
            self._face = None
            self._trick_ran, self._trick_on = (None, 0), None
            self._wash = self._cleared = 0
            self._wash_rgb = WASH_RGB
            self._hurt = -99                        # the tick you last caught it: it tumbles from it
            self._lost = -99                        # the tick a pip of its last went
            self._stag, self._why = 0, None         # the longest left of the stun you are in, and what it was
            self._cue, self._cue_from = (-99, 'dash'), -99      # when a cue was last up, and which; and since when
            self._dive, self._feet = None, 0.0      # (tick, from how high): on your way under the street
            self._claws = []                        # (tick, y): where it was, clawed at
            self._beat = -99                        # the tick its heart last beat, in your ears
            self._past_best = self._full = False    # _full: its Reversal has been told of as ready
            self.before, self.paid = hunt.best(self.stats, self.level), 0
            self.learning = hunt.learning(self.stats)
            self.vs, self.timer = INTRO, 0.0 if self.read else INTRO_S
            self.paused = self.page_up = False
            self.sound.play_music('game')

        # ---- your keys -----------------------------------------------------------------------
        def pad_controls(self):
            """What each move is on, on a pad: {move: its controls, the one it is named by first}.  The four a
            player can bind stay where they put them; the others are on PAD_OWN, or the next one free.  (B is
            the chase's Breakthrough: there is none here.)"""
            bound = self.input.pad_bindings
            own = self._dealt(PAD_OWN, PAD_SPARE, set(bound.values()))
            taken = {*bound.values(), *own.values(), 'start'}
            return {**{move: (c,) for move, c in own.items()},
                    **{action: (bound[action],) + tuple(c for c in pa.pad.PAD_EXTRAS[action] if c not in taken) for action in pa.ACTIONS}}

        def key_controls(self):
            """The keys the moves a player cannot bind are on: their own, or the next one free: {move: key}."""
            return self._dealt({move: hunt.KEYS[move][0] for move in PAD_OWN}, SPARE_KEYS,
                               {k for action in pa.ACTIONS for k in self.input.keys_for(action)})

        @staticmethod
        def _dealt(own, spare, taken):
            """*own*, {move: control}, with each that is *taken* given the first of *spare* nothing else is on."""
            out = {move: c for move, c in own.items() if c not in taken}
            for move in own:
                if move not in out:
                    out[move] = next(c for c in spare if c not in taken and c not in out.values())
            return out

        def held_keys(self):
            """The sim's keys you hold, on the keyboard and every pad; the prompts follow the one used."""
            pressed = pygame.key.get_pressed()
            typed = self.input.device_keys(pressed, KEYBOARD)
            on_keys = ({self.SIM_KEY[a] for a in pa.ACTIONS if typed[pa.DEFAULT_BINDINGS[a]]}
                       | {self.SIM_KEY[move] for move, k in self.key_controls().items() if pressed[k]})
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

        def _latch(self):
            """A move pressed while the world holds a beat waits for its next step: every one of a HUNT's keys,
            where versus keeps only a chase's (merged_keys)."""
            now, was = self.seat_keys(people_only=True)[0], (self._latched or [None])[0]
            self._latched = [self._both(was, now), None]

        def _take_latched(self, keys):
            was, self._latched = self._latched, None
            return [self._both(was[0], keys[0]), keys[1]] if was else keys

        def _both(self, a, b):
            return b if a is None else pa.ActionKeys(k for k in self.SIM_KEY.values() if a[k] or b[k])

        def _button(self, i, action):
            if self.lobby.devices[0] == KEYBOARD:
                key = self.key_controls().get(action)
                return super()._button(i, action) if key is None else pa.key_label(key).upper()
            return pa.pad.label(self.pad_controls()[action][0], self.input.pad(self.lobby.devices[0]).family)

        def pause_words(self):
            if self.lobby.devices[0] == KEYBOARD:
                return "ESC: PAUSE"
            return f"{pa.pad.label('start', self.input.pad(self.lobby.devices[0]).family)}: PAUSE"

        # ---- each frame ------------------------------------------------------------------------
        def update(self, dt):
            if self.state != pa.STATE_PLAYING:      # SETTINGS and its pages, over the pause: the game's own
                pa.Game.update(self, dt)
                self._back_from_settings()
                return
            pad_id = next(iter(self.input.joysticks), None)         # the prompts name what you last touched
            self.lobby.devices[0] = pad_id if self.input.last_device == 'pad' and pad_id is not None else KEYBOARD
            if self.paused or self.vs != PLAYING:
                held = self.held_keys()
                if self.vs == INTRO and not self.paused and self._stale is not None \
                        and held - self._stale and self.timer < INTRO_S - 0.5:
                    self.timer = 0.0                # a move, pressed afresh: begin
                self._stale = held
            self._tick += 1
            self._wash = max(0, self._wash - 1)         # (it fades through a hold)
            super().update(dt)

        def _advance_round(self, dt):
            if self.vs == ROUND_OVER:               # YOU CAUGHT IT, then the result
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
            if self.vs == PLAYING and self._slow > 0:       # ...or is coming back to speed
                self._slow -= 1
                self._beats += 1 - (1 - REVERSAL_SLOWEST) * self._slow / HUNT_REVERSAL_SLOW_FRAMES
                if self._beats < 1:
                    self._latch()
                    return
                self._beats -= 1
            was, self._feet, under = self.vs, self.sim.enemy.y, self.sim.enemy.buried
            super()._advance_round(dt)
            if self.sim.enemy.buried and not under:
                self._dive = (self._tick, self._feet)
            if was == INTRO and self.vs == PLAYING:
                self.read = True
                self._say("CATCH THE DROID", RED, 64, f"{self.sim.rules.health} TIMES, AND IT IS OVER")
            if was == PLAYING:
                e = self.sim.enemy
                if e.current_ability not in (self._trick_on, None):
                    self._name(e.current_ability)       # named as it begins, as the chase names one
                self._trick_on = e.current_ability
                if e.stunned <= 0:
                    self._why = None
                self._news(self.sim.rules.events)
                self._hear()
                full = self.sim.seats[1].super_charge >= SUPER_CHARGE
                if full and not self._full:
                    self._pop('droid', self.sim.seats[1].player.y - 130, "ITS REVERSAL IS READY", REVERSAL_RGB)
                self._full = full
                turning = hunt.turning(self.sim.seats[1].player)
                if turning and not self._turning:
                    self._pop('droid', self.sim.seats[1].player.y - 130, TURNING, REVERSAL_RGB)
                    self.sound.play('phantom_charge')
                elif self._turning and not turning and self.sim.seats[1].hunt <= 0:      # it has thought better of it
                    self._pops = [q for q in self._pops if q[3] != TURNING]
                    if hunt.unseen(e):
                        self._pop('droid', self.sim.seats[1].player.y - 130, "IT LOST YOU", GOLD)
                self._turning = turning
                now = {move for move in hunt.MOVES if hunt.ready(e, move)}
                fresh = now - self._was_ready
                self._ready_at.update(dict.fromkeys(fresh, self._tick))
                if fresh & set(MOVE_HOW):           # heard as well as seen: an ability is back
                    self.sound.play('beep_high')
                self._not_yet.update(dict.fromkeys(self._too_soon(e), self._tick))
                self._was_ready = now
                got = self.sim.rules.got(self.sim)
                if self.before is not None and got > self.before and not self._past_best and not self._says:
                    self._past_best = True
                    self._say(f"PAST YOUR BEST: {self.before:,} m", WHITE, 40)
                if getattr(self.sim, 'district', 0) != self._district:
                    self._enter(self.sim.district)

        def _too_soon(self, e):
            """The abilities you pressed this step that were not back, nor about to be."""
            left, back = hunt.clocks(e), hunt.charges(e)
            return [move for move in MOVE_HOW if move in getattr(e.pilot, 'asked', ()) and e.current_ability is None
                    and move not in self._was_ready and (left[move] > HUNT_KEPT_FRAMES or move in POWERS and back[move] < 1)]

        def fear(self):
            """How frightened the droid is, 0 to 1: by how near you are, and how much of it is left."""
            e, p = self.sim.enemy, self.sim.seats[1].player
            near = (PROXIMITY_NEAR_PX - abs(p.world_x - e.world_x)) / (PROXIMITY_NEAR_PX - PROXIMITY_CLOSE_PX)
            if self.vs != PLAYING or hunt.unseen(e):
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

        def _enter(self, n):
            """A new district, as the chase marks one: its own music, and its name unless something is being said."""
            self._district = n
            d = districts.of_chunk(n * districts.DISTRICT_CHUNKS)
            self.sound.play_music(d.music, fade_ms=1500)
            if not self._says:
                self._say(d.name, d.accent, 54)

        def _name(self, move):
            """A move of yours named, and what it does, the first time you make it.  From then on its slot lights and you
            see it: said every time, there was something new to read every two seconds (31 Dec)."""
            if move not in self.shown:
                self._say(*{**TRICKS, **POWERS}[move], 48, MOVE_HOW[move].format(self._button(0, move)))
                self.shown.add(move)

        def _say(self, words, colour, px=46, under=None, left=False):
            self._says = [(self._tick, words, colour, px, under, left)]

        def _news(self, events):
            """What the step did, as what it was: seen where it happened, and said."""
            left = self.sim.seats[1].player.health
            for what, *rest in events if not self.sim.rules.over else ():       # over: said large (_draw_round_over)
                x, y = rest[-2:]
                if what == hunt.HIT:
                    by = rest[0]
                    self._lost, yours = self._tick, by in hunt.YOURS
                    self._rings.append((self._tick, x, y - 24, GOLD if yours else VIOLET, 70 if yours else 46))
                    if yours:
                        self._says = []             # whatever was up is over
                        self._hold, self._wash, self._hurt = max(self._hold, HOLD_HIT), WASH_FRAMES, self._tick
                        self._wash_rgb = WASH_RGB
                        self.particles.emit(x, y - 28, 22, GOLD, speed=(4, 11), life=(12, 26), size=(3, 7))
                        self.particles.emit(x, y - 28, 10, WHITE, speed=(3, 8), life=(8, 16), size=(2, 4))
                        if by == 'phantom':
                            self._claws.append((self._tick, y))
                    self._pop('droid', y - 130, f"{TOOK.get(by, TOOK['phantom'])[0]}: {left} LEFT", GOLD if yours else VIOLET)
                elif what == hunt.FEAT:             # out of an ability: its name, what it paid, and the light its own colour
                    move, chain, paid = rest[:3]
                    name, colour = {**TRICKS, **POWERS}[move]
                    how = "SHOT" if self.sim.seats[1].player.last_hurt_by == 'phantom_shot' else "CATCH"
                    self._pop('droid', y - 130, f"{name} {how}{f' x{chain}' if chain > 1 else ''}  +{paid}   {left} LEFT", colour)
                    self._wash_rgb = tuple(int(c * 0.34) for c in colour)
                    self._rings.append((self._tick, x, y - 24, colour, 110 + 40 * min(chain, 3)))
                    self.particles.emit(x, y - 28, 12 + 8 * min(chain, 3), colour, speed=(4, 12), life=(16, 32), size=(3, 7))
                    self.sound.play('coin', min(7, 1 + 2 * chain))
                elif what == hunt.HEAL:
                    self._pop('droid', y - 130, f"IT TOOK A HEAL: {left} LEFT", (120, 235, 150))
                elif what == hunt.SHIELD:
                    self._pop('droid', y - 130, "ITS SHIELD TOOK IT", CYAN)
                elif what == hunt.STUN:
                    self._why, self._stag = rest[0], self.sim.enemy.stunned
                    self._pops = [q for q in self._pops if q[1] != 'you']
                    if self._why == 'reversal' and self.sim.seats[1].strikes < REVERSAL_STRIKES:
                        self._pop('droid', self.sim.seats[1].player.y - 130, "YOU GOT AWAY FROM IT", GOLD)
                    self._rings.append((self._tick, x, y - 28, RED, 60))
                elif what == hunt.CLEAR and self._cleared < CLEAR_SAID:
                    self._cleared += 1
                    self._pop('droid', y - 130, "IT DASHED CLEAR", CYAN)
                elif what == hunt.POWER:
                    self._name(rest[0])
                elif what == hunt.TURNED:           # it has turned on you
                    self._say("REVERSAL", REVERSAL_RGB, 64, "IT HUNTS YOU NOW: RUN, AND DASH AWAY")
                    self._pops = []
                    self._hold, self._slow, self._beats = HUNT_REVERSAL_HOLD_FRAMES, HUNT_REVERSAL_SLOW_FRAMES, 0.0
                    self._wash, self._wash_rgb = WASH_FRAMES, WASH_RGB
                    self._rings.append((self._tick, x, y - 28, REVERSAL_RGB, 150))
                elif what == hunt.STRUCK and rest[0] < REVERSAL_STRIKES:
                    self._pop('you', y - 130, f"IT STRUCK YOU: {rest[0]} OF {REVERSAL_STRIKES}", RED)
                    self._rings.append((self._tick, x, y - 28, RED, 60))
                elif what == hunt.CAME:             # named as it comes, as a chase names what a district brings
                    self._say(CAME[rest[0]][0], VIOLET, 48, None if rest[0] in self.shown else CAME[rest[0]][1])
                    self.shown.add(rest[0])
                elif what == hunt.COIN:             # heard climbing, as in the chase
                    self._coin_step = self._coin_step + 1 if self._tick - self._coin_at <= COIN_CHAIN_FRAMES else 0
                    self._coin_at = self._tick
                    self.sound.play('coin', self._coin_step)
                    self.particles.emit(x, y, 6, NEON_YELLOW, speed=(2, 5), life=(10, 20), size=(2, 5))

        def _pop(self, over, y, words, colour):
            """*words* over the droid or over you, as it happens: one thing at a time over each."""
            self._pops = [q for q in self._pops if q[1] != over] + [(self._tick, over, y, words, colour)]

        def _body(self, p, t=0.0, standing=False):
            """A droid as it stands, on a surface of its own, room for its scarf all round: its feet at BODY_FEET."""
            body = gfx.surface((2 * BODY_FEET[0], BODY_FEET[1] + 30), pygame.SRCALPHA)
            was = p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle
            p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle = BODY_FEET[1], 0, standing and p.on_ground, [], 0
            try:
                p.draw(body, p.world_x - BODY_FEET[0], t, blink=False)
            finally:
                p.y, p.invincible, p.on_ground, p.fireballs, p.muzzle = was
            return body

        @property
        def ready_look(self):
            """How what is ready is shown (ready.LOOKS)."""
            look = self.settings.get('hunt_ready')
            return look if look in dict(ready.LOOKS) else ready.LOOKS[0][0]

        def _best(self, e, p):
            """The one move to stand out: what best beats the droid now, not changing its mind every frame."""
            best = next(iter(hunt.answers(e, p)), None)
            move, since, right = self._stood_out        # which, since when, and when it was last the best
            if best == move:
                right = self._tick
            elif move is None or not hunt.ready(e, move) or self._tick - (since if best else right) > (BEST_HELD if best else BEST_STAYS):
                move, since, right = best, self._tick, self._tick
            self._stood_out = move, since, right
            return move

        def _draw_ready(self, screen, e, p, cam_x):
            """What you can do now, where you look: see ready.py."""
            if self.vs != PLAYING or self._dive is not None and self._tick - self._dive[0] < PLUNGE_FRAMES:
                return
            look, moves, best = self.ready_look, self.hud_moves(), self._best(e, p)
            late = {move: self._tick - at for move, at in self._not_yet.items() if not hunt.ready(e, move)}
            if look == 'hand':                      # it never goes: that is what makes it a place to glance at
                ready.draw_hand(screen, moves, best, late, self._key_at(screen, True), self._places())
            if e.buried or e.stunned > 0 or e.gone or e.fleeing > 0:
                return
            x, y = (e.drawn_at() if e.glide is not None else (e.world_x, e.y))
            x, y = x - cam_x, y - e.height / 2
            if hunt.ready(e, 'dash'):               # a line round you, as the droid has one for its own
                box = pygame.Rect(int(x) - 31, int(y) - 36, 62, 66)
                gfx.rect(screen, INK, box.inflate(4, 4), 6, border_radius=16)
                gfx.rect(screen, WHITE if best == 'dash' and self._tick // 5 % 2 else RED, box, 3, border_radius=14)
            ready.draw_mark(screen, moves, best, late, self._key_at(screen), (x, y))

        def _places(self):
            """Where each move's button is drawn: as it lies on the pad or the keyboard in hand."""
            if self.lobby.devices[0] == KEYBOARD:
                return ready.key_places({move: self._button(0, move) for move in hunt.MOVES})
            controls = self.pad_controls()
            return ready.pad_places({move: controls[move][0] for move in hunt.MOVES})

        def _key_at(self, screen, always=False):
            """How ready.py draws a move's button: not under the pause menu's own, nor when the plate over the droid has it."""
            def draw(move, spot, most):
                cued = not always and self._cue[1] == move and self._tick - self._cue[0] <= 2
                if not self.paused and not cued:
                    self._draw_key(screen, move, spot, most)
            return draw

        def _draw_edge(self, screen, p, cam_x, rgb):
            """Its dash is ready, worn where you look: a bright line round it.  None, and it cannot dash clear."""
            half = p.width // 2 + 7
            box = pygame.Rect(int(p.world_x - cam_x) - half, int(p.y) - p.height - 9, 2 * half, p.height + 14)
            gfx.rect(screen, INK, box.inflate(4, 4), 6, border_radius=16)
            gfx.rect(screen, rgb, box, 3, border_radius=14)

        def _draw_tumble(self, screen, p, cam_x, t):
            """Caught: white as the world holds, then thrown over, once round."""
            k = max(0.0, (self._tick - self._hurt - HOLD_HIT) / (TUMBLE_FRAMES - HOLD_HIT))
            body = self._body(p, t)
            if self._hold or k <= 0.1:
                body = gfx.wrap(pygame.mask.from_surface(body, 60).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)))
            turned = gfx.wrap(pygame.transform.rotozoom(body, -360 * (1 - (1 - k) ** 2), 1.0))
            mid = p.y - p.height / 2 - 26 * math.sin(math.pi * k)
            # its middle, 28 above its feet, is not the surface's own: turned about it
            a = math.radians(360 * (1 - (1 - k) ** 2))
            off = BODY_FEET[1] - p.height / 2 - (BODY_FEET[1] + 30) / 2
            gfx.blit(screen, turned, (p.world_x - cam_x + off * math.sin(a) - turned.get_width() / 2,
                                      mid - off * math.cos(a) - turned.get_height() / 2))
            p._draw_shots(screen, cam_x, p.world_x - cam_x)

        def _draw_plunge(self, screen, e, cam_x, t):
            """Going under: down from where you were and into the street, light streaming off you."""
            at, high = self._dive
            k = (self._tick - at + 1) / PLUNGE_FRAMES
            x, y = e.world_x - cam_x, high + (e.y + e.height + 8 - high) * k * k
            gfx.set_clip(screen, pygame.Rect(0, 0, WIDTH, int(e.y) + 2))
            for i in range(5):
                sx, up = x - 20 + 10 * i, 50 + 22 * (i % 3)
                gfx.line(screen, ICE if i % 2 else WHITE, (sx, max(high - e.height, y - e.height - up * k)), (sx, y - 12), 3)
            if looks.phantom():
                looks.draw_rising(screen, (int(x), int(y)), 0.0, eye=False)
            else:
                fill, edge = e._palette(t)
                e._blit_sprite(screen, (int(x), int(y)), pa.phantom_frame(fill, edge, int(t * pa.PHANTOM_FPS) % pa.PHANTOM_FRAMES, 0, 0, False))
            gfx.set_clip(screen, None)
            w = int(40 + 70 * k)
            gfx.blit(screen, alpha_ellipse(w // 4 * 4, 18, (*ICE, 150)), (x - w // 8 * 4, e.y - 9))

        def _pieces(self, p):
            """The droid as its last pip went, cut into plates: [(plate, x, y, vx, vy, spin)],
            each thrown on, the way it was running."""
            half, tall, n = (34, 68, 4) if looks.runner() else (28, 64, 4)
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
            """Its last pip is gone: the hunt kept if it is the best at this level, and the save written."""
            sim, rules = self.sim, self.sim.rules
            p = sim.seats[1].player
            self.result, self.got, self.last = rules.over, rules.got(sim), p.last_hurt_by
            self.new_best = hunt.record(self.stats, self.level, self.got)
            self.paid = HUNT_COINS + rules.coins + rules.bonus
            self._pour = [self.total_coins, self.total_coins + self.paid, None]      # the card pours them into the bank
            self.total_coins += self.paid
            self._save()
            sim.enemy.stunned, self._why = 0, None
            self._says, self._pops = [], []
            self._wash = WASH_FRAMES
            self._rings.append((self._tick, p.world_x, p.y - 24, GOLD, 120))
            self._wrecks.append((self._tick, p.world_x, p.y, self._pieces(p)))
            self.particles.emit(p.world_x, p.y - 24, 30, WHITE, speed=(3, 11), life=(12, 30), size=(2, 6))
            self.vs, self.timer = ROUND_OVER, CAUGHT_S
            self._death_at = (p.world_x, p.y - p.height // 2)       # where the screen breaks from, as a run's does
            self._go_at, self._go_break, self._go_settled = None, None, False
            self.sound.play('explosion')

        def to_lobby(self):
            self.handoff = 'menu'                   # no lobby: back to the game's menu

        # ---- the pause, and what opens from it ---------------------------------------------------
        def _pause_pick(self, what):
            if what == 'again':
                self.start_match()
            elif what == 'moves':
                self.page_up = True
            elif what == 'ready':                   # the next way of showing them, seen behind the menu at once
                looks = [look for look, _ in ready.LOOKS]
                self.settings['hunt_ready'] = looks[(looks.index(self.ready_look) + 1) % len(looks)]
                self._save()
            elif what == 'settings':
                self.open_settings(pa.STATE_PAUSED)
            else:
                super()._pause_pick(what)

        def pause_caption(self):
            return f"IT HAS RUN {self.sim.rules.got(self.sim):,} m   {self.sim.seats[1].player.health} PIPS LEFT"

        def toggle_pause(self):
            if self.page_up:                        # back to the pause menu it was opened from
                self.page_up = False
                self.sound.play('click')
                return
            super().toggle_pause()

        def items(self):
            return [] if self.page_up else super().items()

        def _save(self, *args, **kwargs):
            pa.Game._save(self, bank_coins=False)   # versus never saves; a hunt keeps its best, and what SETTINGS changes

        def handle_event(self, event):
            if self.state == pa.STATE_PLAYING:
                return super().handle_event(event)
            running = pa.Game.handle_event(self, event)
            self._back_from_settings()
            return running

        def _back_from_settings(self):
            """SETTINGS closes on a paused run: here, on this pause menu."""
            if self.state == pa.STATE_PAUSED:
                self.state, self.focus = pa.STATE_PLAYING, 'settings'
                self._pressed()                     # what closed it is not pressed afresh here

        def _draw_paused_world(self):
            self._draw_round(pa.screen)
            gfx.blit(pa.screen, pa.dim_overlay(self.PAUSE_DIM), (0, 0))

        def draw(self):
            if self.state != pa.STATE_PLAYING:
                pa.Game.draw(self)
                return
            super().draw()

        def _draw_pause(self, screen):
            if self.page_up:
                self._draw_page(screen, "MOVE LIST", [(self.nav_words()['back'], "BACK")])
                return
            super()._draw_pause(screen)

        def player_name(self, i):
            return "YOU" if i == 0 else "DROID"

        # ---- the street ------------------------------------------------------------------------
        def _draw_round(self, screen):
            sim, t = self.sim, pygame.time.get_ticks() / 1000
            cam_x, e, p = self.camera.get_x(), sim.enemy, sim.seats[1].player
            self.background.draw(screen, cam_x, t, sim.game_time)
            sim.world.draw(screen, cam_x, t)
            for field in sim.rubble:
                pa.shatter.draw_rubble(screen, cam_x, field)
            self._draw_dash(screen, e, cam_x)
            self._draw_aim(screen, e, p, cam_x)
            alpha, e.stealth_alpha = e.stealth_alpha, max(e.stealth_alpha, 80)     # unseen by it, not by you
            if e.steady > 0 and e.stunned <= 0 and e.steady // 5 % 2:
                e.stealth_alpha = min(e.stealth_alpha, 120)     # just out of a stun, nothing stuns you: blinking, as a runner does
            stunned = e.stunned
            if self._hold or sim.rules.since <= CATCH_STUN_FRAMES:
                e.stunned = 0                       # its own catch's recoil: thrown back, and seen
            elif e.stunned > 0:
                e.stunned = e.stunned // 6 * 6 + 3  # held in its stun, not blinked out in it: it is you
            if sim.echo is not None:
                sim.echo.draw(screen, cam_x, t)     # the second you
            self._draw_ambush(screen, e, p, cam_x)
            diving = self._dive is not None and e.buried and self._tick - self._dive[0] < PLUNGE_FRAMES
            try:
                if diving:
                    self._draw_plunge(screen, e, cam_x, t)
                else:
                    e.draw(screen, cam_x, t)
            finally:
                e.stealth_alpha, e.stunned = alpha, stunned
            tumbling = self._tick - self._hurt < TUMBLE_FRAMES
            if self.sim.rules.over:
                pass                                # it has come apart (_draw_wrecks)
            elif tumbling:
                self._draw_tumble(screen, p, cam_x, t)
            else:
                blinks = self.vs == PLAYING and e.stunned <= 0
                if blinks and p.invincible % 4 < 2 and p.invincible > 0 and p.dash_timer <= 0:
                    body = self._body(p, t, standing=True)       # faded, never gone: it is what you are looking at
                    body.set_alpha(120)
                    gfx.blit(screen, body, (p.world_x - cam_x - BODY_FEET[0], p.y - BODY_FEET[1]))
                p.draw(screen, cam_x, t, blink=blinks)
            if self.vs == PLAYING and hunt.turning(p):
                self._draw_gathering(screen, p, cam_x)
            elif self.vs == PLAYING and hunt.dash_lit(p) and not hunt.unseen(e) and not tumbling:
                self._draw_edge(screen, p, cam_x, CYAN)
            self._draw_wrecks(screen, cam_x)
            self._draw_claws(screen, e, cam_x)
            self._draw_kits(cam_x, t)
            self.particles.draw(screen, cam_x)
            if self._wash:
                k = math.ceil(4 * self._wash / WASH_FRAMES) / 4      # in four steps: a sheet is kept for each
                gfx.blit(screen, self._flash(tuple(int(c * k) for c in self._wash_rgb), 255), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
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
            self._draw_ready(screen, e, p, cam_x)
            if not self.paused:                     # its words would be read through the menu's
                self._draw_marks(screen, cam_x)
            self._draw_droid(screen, p, cam_x)
            self._draw_hud(screen)

        def _draw_gathering(self, screen, p, cam_x):
            """Its Reversal, about to come: rings drawing in on it, faster as it nears."""
            k = 1 - hunt.turning(p) / HUNT_REVERSAL_TELL_FRAMES
            at = (int(p.world_x - cam_x), int(p.y - p.height / 2))
            for lag in (0.0, 0.5):
                u = (k * 2 + lag) % 1.0
                gfx.circle(screen, REVERSAL_RGB, at, int(92 - 62 * u), 2 + int(4 * u))
            self._draw_edge(screen, p, cam_x, REVERSAL_RGB)

        def _draw_wrecks(self, screen, cam_x):
            """The droid, coming apart: its plates thrown, falling, down on the street and gone."""
            self._wrecks = [w for w in self._wrecks if self._tick - w[0] < SHATTER_FRAMES]
            for at, x, y, plates in self._wrecks:
                f = self._tick - at
                for plate, dx, dy, vx, vy, spin in plates:
                    px, py = x + dx + vx * f, min(y + dy + vy * f + 0.3 * f * f, max(y, pa.GROUND_Y) - 5)
                    turned = gfx.wrap(pygame.transform.rotozoom(plate, spin * f, 1.3))
                    turned.set_alpha(int(255 * min(1.0, 2.2 * (1 - f / SHATTER_FRAMES))))
                    gfx.blit(screen, turned, (px - cam_x - turned.get_width() / 2, py - turned.get_height() / 2))

        def _draw_ambush(self, screen, e, p, cam_x):
            """Vanished for an AMBUSH: where you will be, drawing in on itself."""
            if not e.gone:
                return
            k = e.gone / HUNT_AMBUSH_GONE_FRAMES
            x, top = hunt.ambush_spot(e, p, self.sim.world.platforms)
            x -= p.vx * e.gone                      # as it stands to the droid: the street goes by under it
            for size in (30, 74):
                gfx.circle(screen, ORANGE, (int(x - cam_x), int(top - e.height / 2)), int(22 + size * k), 4)
            gfx.line(screen, ORANGE, (x - cam_x - 40, top), (x - cam_x + 40, top), 4)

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
            on, half = hunt.under(e, p), PHASE_ERUPT_STREET_WIDTH // 2
            gfx.blit(screen, alpha_rect(2 * half, PHASE_ERUPT_HEIGHT, (*(WHITE if on else ICE), 70 if on else 40), 6), (x - half, e.y - PHASE_ERUPT_HEIGHT))
            for side in (-half, half):
                gfx.line(screen, WHITE if on else ICE, (x + side, e.y - PHASE_ERUPT_HEIGHT), (x + side, e.y), 4 if on else 2)

        def _draw_droid(self, screen, p, cam_x):
            """Off the screen, an arrow to it.  On it, over its head, only how long until its dash is back."""
            if self.vs in (ROUND_OVER, MATCH_OVER):
                return
            e, x, y = self.sim.enemy, p.world_x - cam_x, self._over(p)
            if x > WIDTH - 20 or x < 20:
                right = x > WIDTH - 20
                at, tip = (WIDTH - 34, 20) if right else (34, -20)
                gfx.polygon(screen, CYAN, [(at + tip, p.y - 40), (at, p.y - 54), (at, p.y - 26)])
                return
            if p.y < 0:                             # over the top of the screen: where it will come down
                gfx.polygon(screen, CYAN, [(x, 104), (x - 14, 124), (x + 14, 124)])
            if hunt.unseen(e) and self.vs == PLAYING and not any(q[1] == 'droid' for q in self._pops):      # it has lost you
                word = outlined("?", 46 + int(5 * math.sin(self._tick / 5)), VIOLET)
                gfx.blit(screen, word, (x - word.get_width() / 2, y - 14 - word.get_height() / 2))
            elif p.can_dash and p.dash_cooldown > 0 and not any(q[1] == 'droid' for q in self._pops):
                bar = pygame.Rect(int(x - 34), int(y + 13), 68, 7)
                gfx.rect(screen, INK, bar.inflate(4, 4), border_radius=4)
                gfx.rect(screen, CYAN, (bar.x, bar.y, int(68 * (1 - min(1.0, p.dash_cooldown / max(1, p.dash_cooldown_now)))), 7), border_radius=3)
            self._draw_cue(screen, x, y, e, p)
            if hunt.aiming(p) and self.vs == PLAYING:
                self._draw_aimed(screen, x, e, p, cam_x)

        @staticmethod
        def _over(p):
            """How far down the screen what is said of the droid goes: over its head, under the goal."""
            return max(p.y - p.height - 34, 130)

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
            """In your first hunts, the button for the moment, over the droid: held a moment, so it can be read."""
            if not self.learning or self.vs != PLAYING or e.stunned > 0:
                return
            move, (last, shown) = hunt.cue(e, p), self._cue
            if move != shown and self._tick - last <= 2 and self._tick - self._cue_from < CUE_FRAMES and move != 'jump' \
                    and (shown != 'jump' or hunt.aiming(p)) and e.buried == (shown == 'come up'):
                move = shown                        # up long enough to be read
            elif move and e.buried:
                move = 'come up'
            if not move:
                return
            if move != shown or self._tick - last > 2:
                self._cue_from = self._tick
            self._cue = (self._tick, move)
            action = 'phase_shift' if move == 'come up' else move
            said, colour = CUES[move] if move in CUES else ("COME UP", ICE)
            key, words = text_surface(self._button(0, action), 24, WHITE), text_surface(said, 26, colour)
            w = key.get_width() + words.get_width() + 34
            left, top = max(12, min(WIDTH - 12 - w, x - w / 2)), max(130, y - 34)
            far = ready.MARK_UP + ready.MARK_PX     # clear of the mark over your head, too
            you = pygame.Rect(int(e.world_x - self.camera.get_x()) - far, int(e.y) - e.height // 2 - far, 2 * far, far + e.height // 2 + 4)
            top = clear_of(you, pygame.Rect(left, top, w, 34))
            gfx.blit(screen, alpha_rect(int(w), 34, (8, 8, 20, 220), 8), (left, top))
            gfx.rect(screen, colour, (left + 4, top + 4, key.get_width() + 12, 26), 2, border_radius=5)
            gfx.blit(screen, key, (left + 10, top + 17 - key.get_height() / 2))
            gfx.blit(screen, words, (left + key.get_width() + 26, top + 17 - words.get_height() / 2))

        def _draw_marks(self, screen, cam_x):
            e, p = self.sim.enemy, self.sim.seats[1].player
            you = (e.drawn_at() if e.glide is not None else (e.world_x, e.y))[0] - cam_x      # thrown, it is drawn on its way
            self._rings = [r for r in self._rings if self._tick - r[0] < 18]
            for at, x, y, colour, size in self._rings:
                k = (self._tick - at) / 18
                gfx.circle(screen, colour, (int(x - cam_x), int(y)), int(14 + size * (1 - (1 - k) ** 3)),
                           max(1, int(7 * (1 - k))))
            self._pops = [q for q in self._pops if self._tick - q[0] < POP_FRAMES]
            for at, over, y, words, colour in self._pops:
                k, who = (self._tick - at) / POP_FRAMES, e if over == 'you' else p
                self._plate(screen, you if who is e else p.world_x - cam_x, max(150, min(y, self._over(who) - 30) - 18 * min(1.0, k * 4)), words, 34, colour,
                            1.0 if k < 0.75 else (1 - k) / 0.25)
            if e.fleeing > 0 and self.vs == PLAYING and not any(q[1] == 'you' for q in self._pops):     # how long it hunts you
                box = self._plate(screen, you, max(150, e.y - e.height - 74), "RUN", 34, REVERSAL_RGB, 1.0)
                box = pygame.Rect(box.centerx - 50, box.bottom + 2, 100, 9)
                gfx.rect(screen, INK, box, border_radius=4)
                gfx.rect(screen, REVERSAL_RGB, (box.x + 2, box.y + 2, int(96 * min(1.0, e.fleeing / REVERSAL_FRAMES)), 5), border_radius=3)
            if self._why and e.stunned > 0 and self.vs == PLAYING:      # what holds you, and for how long
                box = self._plate(screen, you, max(150, e.y - e.height - 74), f"STUNNED: {STUNNED[self._why][0]}", 32, RED, 1.0)
                self._stag = max(self._stag, e.stunned)
                gfx.rect(screen, INK, (box.x, box.bottom + 2, box.w, 9), border_radius=4)
                gfx.rect(screen, RED, (box.x + 2, box.bottom + 4, int((box.w - 4) * e.stunned / self._stag), 5), border_radius=3)

        def _plate(self, screen, x, top, words, px, colour, alpha):
            """*words* centred on *x*, kept on the screen, on a dark plate: where it went."""
            surf = outlined(words, px, colour, alpha=255 * alpha)
            left = max(12, min(WIDTH - 12 - surf.get_width(), x - surf.get_width() / 2))
            gfx.blit(screen, alpha_rect(surf.get_width() + 14, surf.get_height() - 2, (8, 8, 20, int(170 * alpha) // 15 * 15), 8), (left - 7, top + 1))
            gfx.blit(screen, surf, (left, top))
            return pygame.Rect(left - 7, top + 1, surf.get_width() + 14, surf.get_height() - 2)

        # ---- the HUD: a chase's, with your moves where the droid's are and the droid where the coins are -----------
        def _trick_whole(self, e):
            """How long the trick running lasts, in frames."""
            if self._trick_ran[0] != e.current_ability or e.ability_timer > self._trick_ran[1]:
                self._trick_ran = (e.current_ability, e.ability_timer)
            return self._trick_ran[1]

        def hud_moves(self):
            """Your moves as the HUD shows them (hud.Move): how far back each is, and whether it answers now."""
            e, over = self.sim.enemy, self.sim.rules.over
            back, left, out = hunt.charges(e), hunt.clocks(e), []
            for move, name, colour, _ in MOVES:
                name, share, running = SLOT_NAMES.get(move, name), back[move], move == e.current_ability and not over
                ready = hunt.ready(e, move) and not over
                if running:                         # what is left of it, draining
                    share = min(1.0, e.ability_timer / max(1, self._trick_whole(e)))
                    if e.buried:                    # yours to end, and how long you have
                        name = "COME UP" if e.rise is None else "COMING UP"
                        share = getattr(e, 'rift_left', 0) / HUNT_RIFT_FRAMES if e.rise is None else 0.0
                at = self._ready_at.get(move)
                out.append(hud.Move(move, name, colour, share, ready, running, left[move] / 60,
                                    None if at is None or not ready else (self._tick - at) / 60, tied=move == 'ambush'))
            return out

        def _key_tokens(self, move):
            """The button a move is on, as glyphs.py draws it."""
            pad = None if self.lobby.devices[0] == KEYBOARD else self.input.pad(self.lobby.devices[0])
            if pad is None:
                return [('key', self._button(0, move).replace("LEFT ", "L ").replace("RIGHT ", "R "))]
            return self.menu.strip_tokens(self._button(0, move), pad.family)

        def _draw_key(self, screen, move, spot, most=24):
            """That button, centred in *spot* and no wider."""
            tokens = self._key_tokens(move)
            h = next((n for n in range(min(most, spot.h), 11, -1) if glyphs.row_width(pa, tokens, n) <= spot.w), 11)
            glyphs.draw_row(pa, screen, tokens, spot.centerx - glyphs.row_width(pa, tokens, h) // 2, spot.centery - h // 2, h)

        def _droid_face(self, p):
            """Its face, for its plate: the droid you are after, in its colours."""
            if self._face is None:
                body = self._body(p, standing=True)
                head = gfx.surface((44, 44), pygame.SRCALPHA)
                gfx.blit(head, body, (18 - BODY_FEET[0], 56 - BODY_FEET[1]))
                self._face = head
            return self._face

        def rank_words(self):
            """The rank a catch here would be, and how far it lasts: what every metre it runs costs you."""
            got = self.sim.rules.got(self.sim)
            most = next(most for most, name in HUNT_RANKS if name == hunt.rank(got))
            return f"RANK {hunt.rank(got)}" + (f" UNTIL {most:,} m" if most != float('inf') else "")

        def _draw_hud(self, screen):
            if self.vs in (INTRO, MATCH_OVER):
                return
            sim, seat = self.sim, self.sim.seats[1]
            p, t = seat.player, self._tick / 60
            lost = (self._tick - self._lost) / 60
            tags = (("HUNT", RED), (self.level.upper(), self.DIFFICULTY_RGB.get(self.level, CYAN)))
            effects = self._hud_threats() if self.vs == PLAYING else []
            self._hud_layout = hud.draw_hunt(
                screen, self.hud_moves() if self.ready_look != 'hand' else (), sim.enemy.stunned > 0 and not self._hold and self._why is not None,
                (max(0, p.health), p.max_health, min(1.0, seat.super_charge / SUPER_CHARGE), lost if lost < 1 else None, self._droid_face(p)),
                (f"{sim.rules.got(sim):,} m", self.rank_words()), tags, effects, RED, t)
            for move in hunt.MOVES if self.ready_look != 'hand' else ():
                self._draw_key(screen, move, self._hud_layout.rects[f'key_{move}'])
            self._says = [s for s in self._says if self._tick - s[0] < SAY_S * 60]
            for at, words, colour, px, under, _ in self._says if not self.paused else ():
                k = (self._tick - at) / (SAY_S * 60)
                size = int(px * (1 + 0.6 * max(0.0, 1 - k * 9)))
                alpha = 255 if k < 0.75 else 255 * (1 - k) / 0.25
                surf = outlined(words, size, colour, alpha=alpha)
                gfx.blit(screen, surf, (WIDTH / 2 - surf.get_width() / 2, SAY_Y - (size - px) / 2))
                if under:
                    small = outlined(under, 30, (240, 240, 250), alpha=alpha)
                    gfx.blit(screen, small, (WIDTH / 2 - small.get_width() / 2, SAY_Y + 6 + px))

        # ---- before and after ----------------------------------------------------------------------
        def rules_page(self):
            """The rules, in the chase's words: (heading, its colour, its lines)."""
            return ((f"CATCH IT {hunt.pips(self.level)} TIMES", GOLD,
                     ("Run or dash into it, or shoot it.", "Spikes, gates, pits, guns and bombs",
                      "take its pips too.", "The sooner it is caught, the better.")),
                    ("WHAT STUNS YOU", RED,
                     ("Its dash, ready while it is outlined.", "Its shot, its trap, and its Reversal.",
                      "Laser gates, spikes and rubble.", "The Cyber Gun and the Heli Bomber.")))

        def _draw_page(self, screen, title, strip):
            """The rules and the moves: the page before a first hunt, and MOVE LIST in its pause."""
            gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))
            self.menu.draw_heading(screen, title, "THE CHASE, FROM THE OTHER SIDE")
            x, y = self.menu.MENU_LEFT, PAGE_TOP
            for head, colour, lines in self.rules_page():
                gfx.rect(screen, colour, (x, y + 4, 4, 34 + 30 * len(lines)))
                gfx.blit(screen, text_surface(head, 30, colour), (x + 20, y))
                for j, line in enumerate(lines):
                    gfx.blit(screen, text_surface(line, 25, (215, 215, 230)), (x + 20, y + 38 + 30 * j))
                y += 34 + 30 * len(lines) + 34
            keys = "     ".join(f"{self._button(0, a)}: {does}" for a, does in (('jump', "JUMP"), ('holdback', "HOLD BACK")))
            gfx.blit(screen, text_surface("You run by yourself.", 25, (215, 215, 230)), (x + 20, y))
            gfx.blit(screen, text_surface(keys, 25, WHITE), (x + 20, y + 30))
            right = WIDTH - self.menu.MENU_LEFT
            for k, (move, word, colour, does) in enumerate(MOVES):
                row = pygame.Rect(PAGE_RIGHT, PAGE_TOP + k * PAGE_ROW_H, right - PAGE_RIGHT, PAGE_ROW_H - 8)
                gfx.rect(screen, colour, (row.x, row.y + 4, 4, row.h - 8))
                hud.blit_centred(screen, hud.mark(move, 30, WHITE), (row.x + 36, row.centery))
                gfx.blit(screen, text_surface(word, 28, colour), (row.x + 68, row.y + 1))
                gfx.blit(screen, text_surface(does, 22, (190, 195, 215)), (row.x + 68, row.y + 28))
                self._draw_key(screen, move, pygame.Rect(row.right - 96, row.y, 96, row.h), 32)
            for k, line in enumerate(("What is ready is over your head. The largest beats what it can do now.",
                                      f"A pip out of an ability pays +{HUNT_FEAT_COINS[0]}, up to +{HUNT_FEAT_COINS[-1]} for different ones in a row,",
                                      "brings your others back sooner, and fills the AMBUSH and SPLIT meter.")):
                gfx.blit(screen, text_surface(line, 22, (190, 195, 215)), (PAGE_RIGHT, PAGE_TOP + len(MOVES) * PAGE_ROW_H + 2 + 24 * k))
            self._draw_strip(strip)

        def _draw_intro(self, screen):
            if not self.read:
                start = "ESC" if self.lobby.devices[0] == KEYBOARD else pa.pad.label('start', self.input.pad(self.lobby.devices[0]).family)
                self._draw_page(screen, "YOU ARE THE PHANTOM", [("ANY MOVE", f"BEGIN  {max(1, math.ceil(self.timer))}"), (start, "PAUSE")])

        def _draw_round_over(self, screen):
            word = outlined("YOU CAUGHT IT" if self.last in hunt.YOURS else TOOK.get(self.last, TOOK['phantom'])[0], 110, GOLD)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 130))
            under = outlined(f"NO PIPS LEFT: IT RAN {self.got:,} m", 44, WHITE)
            gfx.blit(screen, under, (WIDTH // 2 - under.get_width() // 2, 250))

        def advice(self):
            """What stunned you most, and what to do about it."""
            if not getattr(self.sim.enemy, 'asked', 0):
                return UNTRIED
            stuns = self.sim.rules.stuns
            return STUNNED[stuns.most_common(1)[0][0]][2] if stuns else "NOTHING STUNNED YOU: NOW CATCH IT SOONER"

        def gameover_terms(self):
            """The hunt in figures, on the row a run's score has its sum on (Game._draw_gameover_terms)."""
            took = self.sim.rules.took
            yours = sum(n for by, n in took.items() if by in hunt.YOURS)
            return [(hunt.rank(self.got), "rank", ''), (f"+{self.paid}", "coins", ''), (f"{self.sim.rules.frames // 60} s", "time", ''),
                    (f"{yours}", "pips by you", ''), (f"{sum(self.sim.rules.feats.values())}", "with abilities", ''), (f"{sum(took.values()) - yours}", "by the city", '')]

        def card_lines(self):
            """(words, colour) for what to take from it: what stunned you most, what to do about it, the next rank."""
            stuns, up = self.sim.rules.stuns, hunt.next_rank(self.got)
            why, n = stuns.most_common(1)[0] if stuns else (None, 0)
            times = sum(stuns.values())
            held = (f"STUNNED {times} TIMES, {'ALL' if n == times else n} BY {STUNNED[why][0]}" if times > 1
                    else f"STUNNED ONCE, BY {STUNNED[why][0]}" if times else "NEVER STUNNED")
            return ((held, (170, 170, 190)), (self.advice(), WHITE),
                    (f"CATCH IT WITHIN {up[1]:,} m FOR RANK {up[0]}" if up else "THE TOP RANK. NOW BEAT YOURSELF", RANK_RGB[up[0]] if up else GOLD))

        CARD_LINES_Y = (326, 360, 408)

        def _result_items(self):
            return [(key, pygame.Rect(WIDTH // 2 - 310 + i * 320, 490, 300, 56), True) for i, (key, _) in enumerate(self.RESULT_ITEMS)]

        def _draw_match_over(self, screen):
            """The run's end card (Game._draw_gameover_card), saying how a hunt went: the screen breaks, and it builds."""
            if self._go_at is None and not self._go_settled:
                self._start_gameover_break()
            gfx.blit(screen, pa.dim_overlay(200), (0, 0))
            cx, turn = WIDTH // 2, iter(range(100))
            art, u = pa.MenuSystem.row_text("CAUGHT", 74, GOLD), self._card_in(next(turn))
            if u > 0:
                hud.blit_centred(screen, art if u >= 1 else self._faded(art, u), (cx, 70 + art.get_height() // 2), 1.0 + 0.6 * (1 - hud.out_cubic(u)))
            u = self._card_in(next(turn))
            level = self.level.upper()
            tag, rgb = ((f"NEW BEST ON {level}" + (f"   IT WAS {self.before:,} m" if self.before is not None else ""), self.DIFFICULTY_RGB.get(self.level, GOLD))
                        if self.new_best else (f"BEST ON {level}  {hunt.best(self.stats, self.level):,} m", (150, 150, 172)))
            for words, px, colour, y in ((f"{self.got:,} m", 72, NEON_YELLOW, self.GO_SCORE_Y), (tag, 24, rgb, self.GO_SCORE_Y - 26)):
                surf = text_surface(words, px, colour)
                self._card_blit(surf, (cx - surf.get_width() // 2, y), u)
            source = self._draw_gameover_terms(cx, self._card_in(next(turn)))
            for (words, colour), y in zip(self.card_lines(), self.CARD_LINES_Y):
                surf = text_surface(words, 26, colour)
                self._card_blit(surf, (cx - surf.get_width() // 2, y), self._card_in(next(turn)))
            if self._card_in(next(turn)) > 0:
                on_pad = self.lobby.devices[0] != KEYBOARD
                family, names = self.input.pad_family(), dict(self.RESULT_ITEMS)
                for key, rect, _ in self._result_items():
                    hint = pa.pad.label('a' if key == 'again' else 'b', family) if on_pad else {'again': "ENTER", 'menu': "ESC"}[key]
                    self._draw_card_action(rect, names[key], hint, self.ROW_ACCENT, key == self.focus)
                self._draw_coin_pour(source)
            age = self.gameover_age()
            if self._go_break is not None and age is not None:
                if self._go_break.done(age):
                    self._go_break = None
                else:
                    self._go_break.draw(screen, age)

    return HuntGame


assert set(STUNNED) == set(hunt.STUNS)
assert set(RANK_RGB) == {name for _, name in HUNT_RANKS}
