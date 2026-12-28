"""The HUNT's shell: you are the Phantom against a pack of runners, for one timed round (PLAY >
HUNT).  The rules are phantom_chase/hunt.py's; this is versus's shell (versus_game.build) with no
lobby: the PLAY screen chose how big the pack is and how good, and a hunt starts at once.

What it draws says a few things, and says them on the street, where the eyes are: who a pounce
would reach (brackets), who is ready for it and with what (an amber "!"), where a PERFECT is there
to be had (whatever is white), and what the chain is worth (over the Phantom's head).  It writes one thing to the save, the best hunt of this pack at this level
(hunt.record_best), and nothing of a run's: no coins, no high score, no distance.
"""

import math
import random

import pygame

from phantom_chase import bots, hunt, prey as preys, prowl, versus, versus_game
from phantom_chase.prowl import DIVE, NIGHTMARE, POUNCE, SHOT, VANISH
from phantom_chase.render import alpha_ellipse, alpha_rect, glow_circle, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (DIFFICULTIES, DIFFICULTY, HUNT_CHAIN_MAX, HUNT_CHAIN_PLAIN, HUNT_DIVE_S, HUNT_ERUPT_HALF,
                                  HUNT_ERUPT_HEIGHT, HUNT_PERFECT_POINTS, HUNT_POUNCE_REST_FRAMES, HUNT_TWIST_S,
                                  HUNT_FRENZY_S, HUNT_LANCE_HALF, HUNT_NOW_S, HUNT_SHOT_REACH, HUNT_STRIKE_PX, HUNT_MARK_LASTS_S,
                                  HUNT_NIGHTMARE_S, HUNT_POINTS, HUNT_ROUND_S, HUNT_SWIPE_FRAMES, HUNT_RUNNERS, HUNT_RUNNERS_DEFAULT)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
INTRO_S = 25.0              # the moves, to be read; any move begins the hunt
INTRO_AGAIN_S = 2.0         # ...and once they have been
TIME_UP_S = 1.6             # TIME! over the street as the clock ran out, before the result
POP_S = 0.95                # a catch's points rise off it this long
SAY_S = 1.7                 # a banner stays this long
HOLD = {'catch': 2, 'clean': 5, 'perfect': 10, 'mark': 16, 'nightmare': 20, 'bounced': 5, 'staggered': 6, 'dodged': 4}     # frames the world holds still
BURST_RGB = {preys.RUNNER: (0, 255, 255), preys.GUNNER: (255, 70, 60), preys.SHIELD: (90, 150, 255), preys.FLYER: (80, 255, 120),
             preys.MARK: (255, 215, 70)}
KILL_S = 0.45               # a catch is seen this long: the claws, and what is left of the runner
NIGHT = ((30, 4, 12), (255, 30, 60))        # the nightmare's body and edge: its own red, gone dark
NIGHT_SCALE = 2.1
GROWN = 0.5                 # how much bigger it is at a full chain: it is becoming the nightmare
LANE_Y = 628                # what went wrong is said here, under its feet: never over a runner or the chain
# Each hunt's twist: its name, and how to take it
TWIST = {'convoy': ("A GUNNER CONVOY", VANISH, "GET AHEAD OF THEM"), 'airlift': ("AN AIRLIFT", SHOT, "SHOOT THEM DOWN"),
         'wall': ("A SHIELD WALL", SHOT, "SHOOT THEM OPEN"), 'gold': ("TWO MARKS AT ONCE", VANISH, "AMBUSH THEM"),
         'rally': ("THE PACK FIGHTS BACK", DIVE, "UP THROUGH THEM AS THEY AIM")}
CALL = {hunt.GUN: ("CYBER GUN", (190, 110, 255), "DOWN THE LINE OF YOUR EYES"), hunt.BOMB: ("BOMB", (255, 150, 60), "ON THE NEXT ONE AHEAD")}
HOW = {hunt.TWO: "NO TWO AT ONCE: DIVE, AND COME UP WHERE TWO RUN TOGETHER",
       hunt.UNSEEN: "NONE TAKEN UNSEEN: VANISH, AND WAIT FOR THE BRACKETS TO TURN WHITE",
       hunt.NOW: "NO CATCH IN THE WHITE RING: MAKE ONE DASH, THEN POUNCE",
       hunt.SIGHTS: "NONE TAKEN AS IT AIMED: DIVE UNDER THE RED LINE, AND UP THROUGH THE GUNNER",
       hunt.ESCAPE: "NONE STOPPED AS IT BROKE FOR THE EDGE: POUNCE AT THE ONE WITH THE ARROWS"}
TOLD = 3                    # a thing said in the lane is said this often in a round, and then only the chain shows it
PLAIN = (150, 150, 165)     # a catch that added nothing to the chain
WHITE = (255, 255, 255)     # what is white is a PERFECT, there to be had: the ring, the brackets, the dive's box
READY, AIMS = (255, 196, 50), (255, 70, 50)     # the "!": it has something ready for a pounce; and it is taking aim
FEAT_WORD = {hunt.NOW: "NOTHING LEFT", hunt.TWO: "TWO AT ONCE", hunt.SIGHTS: "IN ITS SIGHTS", hunt.UNSEEN: "NEVER SAW YOU",
             hunt.ESCAPE: "NO ESCAPE"}
# Each move: its word, the action it is on, its colour, and what it is for
MOVES = ((POUNCE, "POUNCE", 'dash', (255, 70, 100), "LEAP AT THE ONE IN BRACKETS.  A CATCH GIVES IT BACK"),
         (SHOT, "SHOT", 'shoot', (255, 170, 60), "KNOCKS ONE DOWN, READY OR NOT.  THEN POUNCE"),
         (DIVE, "DIVE", 'dive', (90, 170, 255), "HOLD: UNDER THE STREET.  LET GO: UP THROUGH THEM"),
         (VANISH, "VANISH", 'breakthrough', (200, 110, 255), "OUT OF SIGHT, AHEAD OF THEM.  THEN POUNCE"),
         (NIGHTMARE, "NIGHTMARE", 'super', (255, 40, 60), "WHEN IT IS FULL: TWO OF YOU"))
COLOUR = {m[0]: m[3] for m in MOVES} | {hunt.AMBUSH: (200, 110, 255)}
WAY_WORD = {POUNCE: "POUNCE", SHOT: "SHOT DOWN", DIVE: "FROM BELOW", hunt.AMBUSH: "AMBUSH", NIGHTMARE: "NIGHTMARE"}
WAY_OF = {POUNCE: POUNCE, SHOT: SHOT, DIVE: DIVE, VANISH: hunt.AMBUSH, NIGHTMARE: NIGHTMARE}   # the way a move catches
CHAIN_RGB = ((235, 235, 250), (255, 230, 120), (255, 170, 60), (255, 90, 60), (255, 60, 160))
RANK_RGB = {'D': (160, 160, 180), 'C': (120, 200, 255), 'B': (110, 255, 150), 'A': (255, 210, 70), 'S': (255, 70, 110), 'S+': (255, 120, 255)}
TAUGHT = 2                  # catches made a way before its prompt on the street is not needed
INK = (12, 10, 22)


def runners_of(settings):
    """How big a pack the PLAY screen chose (HUNT_RUNNERS), from the settings."""
    n = settings.get('hunt_runners', HUNT_RUNNERS_DEFAULT)
    return n if n in HUNT_RUNNERS else HUNT_RUNNERS_DEFAULT


def level_of(settings):
    """How good they are: the PLAY screen's difficulty."""
    level = settings.get('difficulty', 'normal')
    return level if level in DIFFICULTIES else 'normal'


def chain_rgb(chain):
    return CHAIN_RGB[min(len(CHAIN_RGB) - 1, max(0, chain - 1) * len(CHAIN_RGB) // HUNT_CHAIN_MAX)]


def build_hunt(pa):
    """The HuntGame class, on *pa*: the game module (phantoms_assasin)."""
    VersusGame = versus_game.build(pa)
    gfx = pa.gfx

    def outlined(words, px, colour, edge=INK, alpha=None):
        """Words with a dark edge, to be read over any part of the city."""
        key = (words, px, colour, edge)
        surf = outlined.cache.get(key)
        if surf is None:
            top, under = text_surface(words, px, colour), text_surface(words, px, edge)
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

        def __init__(self):
            self._stale = None                      # keys down since a menu: not moves until let go
            self.read = False                       # the moves have been read once this sitting
            super().__init__()
            self.runners = runners_of(self.settings)
            self.level = level_of(self.settings)
            self.lobby.devices = [KEYBOARD] + [Bot(self.level) for _ in range(self.runners)]
            self.start_match()

        # ---- the hunt ------------------------------------------------------------------
        def start_match(self):
            self.match = versus.Match(1 + self.runners)     # round 0 of it: you, seat 0, are the Phantom
            self.match_seed = random.getrandbits(32)
            self.start_round()

        def start_round(self):
            seats = [pa.Seat(pa.Seat.PHANTOM)] + [pa.Seat(pa.Seat.RUNNER, {}) for _ in range(self.runners)]
            self.sim.rules = hunt.HuntRules(level=self.level, seed=self.match_seed)
            self.sim.reset(seed=self.match_seed, seats=seats)
            self.sim.rules.open(self.sim)
            self._bots = {}
            self.new_best = False
            self.taught = dict(self.stats.get('hunt_taught') or {})      # way -> catches made so, ever
            self._pops, self._rings, self._says, self._gone, self._kills, self._bursts = [], [], [], [], [], []
            self._told, self._said, self._steps, self._chain_was = None, {}, None, 0
            self._broke, self._blurs = None, []     # (when, what the chain was) as it broke; runners' shapes, dashing
            self._hold, self._tick, self._full = 0, 0, 0
            self.vs, self.timer = INTRO, INTRO_AGAIN_S if self.read else INTRO_S
            self.paused = False
            self.sound.play_music('game')

        @property
        def points(self):
            return self.sim.rules.points

        def pad_controls(self):
            """What each move is on, on a pad: {action: its controls, the one it is named by first}.
            The four a player can bind stay where they put them; DIVE is the stick or the pad pushed
            down, and Y, and NIGHTMARE is RB, or the next one free, so no control does two things."""
            bound = self.input.pad_bindings
            taken = {*bound.values(), *pa.pad.RESERVED}
            own = {'breakthrough': (pa.pad.BREAKTHROUGH,)}
            own['super'] = (next(c for c in ('rb', 'lb', 'rs', 'ls', 'back') if c not in taken),)
            taken.add(own['super'][0])
            own['dive'] = tuple(c for c in ('ls_down', 'dpad_down', 'y') if c not in taken) or ('rs_down',)
            taken.update(own['dive'])
            for action in pa.ACTIONS:
                own[action] = (bound[action],) + tuple(c for c in pa.pad.PAD_EXTRAS[action] if c not in taken)
            return own

        def dive_key(self):
            """DIVE on the keyboard: DOWN, or the next key no move is bound to."""
            taken = {k for action in pa.ACTIONS for k in self.input.keys_for(action)}
            return next(k for k in (pygame.K_DOWN, pygame.K_s, pygame.K_e, pygame.K_r, pygame.K_c) if k not in taken)

        SIM_KEY = {**pa.DEFAULT_BINDINGS, 'breakthrough': pa.BREAKTHROUGH_KEY, 'super': pa.SUPER_KEY,
                   'dive': prowl.DIVE_KEY}

        def held_keys(self):
            """The sim's keys you hold, on the keyboard and every pad; the prompts follow the one used."""
            pressed = pygame.key.get_pressed()
            typed = self.input.device_keys(pressed, KEYBOARD)
            on_keys = {k for k in self.SIM_KEY.values() if typed[k]}
            if pressed[self.dive_key()]:
                on_keys.add(prowl.DIVE_KEY)
            on_pad = {self.SIM_KEY[action] for action, controls in self.pad_controls().items()
                      if any(self.input._pad_any(c) for c in controls)}
            if on_pad or on_keys:
                self.input.last_device = 'pad' if on_pad else 'keyboard'
            return on_keys | on_pad

        def seat_keys(self, people_only=False):
            """You steer the Phantom on any device; the bots run.  A button still down from a menu -- the
            A or B that resumed the hunt -- is not a move until it has been let go."""
            held = self.held_keys()
            self._stale = (self._stale or set()) & held
            return [pa.ActionKeys(held - self._stale)] + [
                None if people_only else self.sim.rules.keys(self.sim, i) for i, _ in enumerate(self.sim.seats) if i]

        def _button(self, i, action):
            if self.lobby.devices[0] == KEYBOARD:
                return pa.key_label(self.dive_key()).upper() if action == 'dive' else super()._button(i, action)
            return pa.pad.label(self.pad_controls()[action][0], self.input.pad(self.lobby.devices[0]).family)

        def pause_words(self):
            if self.lobby.devices[0] == KEYBOARD:
                return "ESC: PAUSE"
            return f"{pa.pad.label('start', self.input.pad(self.lobby.devices[0]).family)}: PAUSE"

        def update(self, dt):
            # the prompts name the buttons of whatever you last touched
            pad_id = next(iter(self.input.joysticks), None)
            self.lobby.devices[0] = pad_id if self.input.last_device == 'pad' and pad_id is not None else KEYBOARD
            if self.paused or self.vs != PLAYING:
                held = self.held_keys()
                if self.vs == INTRO and not self.paused and self._stale is not None \
                        and held - self._stale and self.timer < (INTRO_AGAIN_S if self.read else INTRO_S) - 0.5:
                    self.timer = 0.0                # a move, pressed afresh: begin
                self._stale = held
            self._tick += 1
            for at, x, y, rgb in self._bursts:
                if at == self._tick:
                    self.particles.emit(x, y, 30, rgb, speed=(4, 13), life=(14, 32), size=(3, 8))
            self._bursts = [b for b in self._bursts if b[0] > self._tick]
            super().update(dt)

        def _advance_round(self, dt):
            if self.vs == ROUND_OVER:               # TIME!, then the result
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
                if self._hold < 3:                          # what bursts, bursts as it lets go
                    self.particles.update()
                return
            was = self.vs
            super()._advance_round(dt)
            if was == INTRO and self.vs == PLAYING:
                self.read = True
            if was == PLAYING:
                self._news(self.sim.rules.events, self.sim.enemy.prowl.events)
                rules = self.sim.rules
                if rules.chain != self._chain_was and rules.chain_left:
                    self._steps = (self._tick, rules.chain - self._chain_was)
                    if rules.chain < self._chain_was - 1:
                        self._broke = (self._tick, self._chain_was)
                self._chain_was = rules.chain

        # ---- what just happened, seen and heard ------------------------------------------------
        ACTION = {m[0]: m[2] for m in MOVES}

        def _say(self, words, colour, px=46, under=None):
            self._says = [(self._tick, words, colour, px, under)]

        def _pop(self, x, y, lines, after=0):
            """Words rising off a place on the street, *after* frames from now; clear of any already there."""
            x -= self.camera.get_x()                # a place on the screen: the street would carry them off its edge
            x = max(120, min(WIDTH - 120, x))
            for at, ox, oy, before in self._pops:
                if self._tick - at < 34 and abs(ox - x) < 170 and abs(oy - y) < 24 + 26 * len(before):
                    y = min(y, oy - 14 - 26 * len(lines))
            self._pops.append((self._tick + after, x, y, lines))

        def _tell(self, words, colour):
            """What just went wrong, or was not worth much: said in the lane under the Phantom's feet, and
            only the first TOLD times.  After that you know, and the number over your head says it."""
            what = words.split(':')[0]
            self._said[what] = self._said.get(what, 0) + 1
            if self._said[what] <= TOLD:
                self._told = (self._tick, words, colour)

        def _kill(self, i, kind, way, chain, x, y, clean):
            """What is left of the runner to be drawn as it is caught: its own sprite, taken now."""
            p = self.sim.seats[i].player
            art = gfx.surface((120, 120), pygame.SRCALPHA)
            at, keep = (p.world_x, p.y), p.invincible
            p.world_x, p.y, p.invincible = 60.0, 95.0, 0
            try:
                p.draw(art, 0.0, 0.0, blink=False)
            finally:
                (p.world_x, p.y), p.invincible = at, keep
            self._kills.append((self._tick, x, y, way, art, self._hold, 1.0 + 0.05 * chain + 0.35 * (kind == preys.MARK),
                                self.sim.enemy.prowl.way, clean or 2 * (kind == preys.MARK or way == NIGHTMARE)))

        def _news(self, events, moves):
            rules = self.sim.rules
            for what, *rest in events:
                if what == 'catch':
                    i, kind, way, chain, points, x, y, clean, feat = rest
                    self._hold = max(self._hold, HOLD['mark' if kind == preys.MARK else 'perfect' if clean == hunt.PERFECT else
                                                       'clean' if clean else 'catch'])
                    self._kill(i, kind, way, chain, x, y, clean)
                    good = clean or way == NIGHTMARE or kind == preys.MARK
                    if good:                        # it comes apart as the hold ends; a poor one is only a puff
                        self._bursts.append((self._tick + self._hold, x, y, BURST_RGB[kind]))
                    else:
                        self.particles.emit(x, y, 8, PLAIN, speed=(1, 4), life=(10, 18), size=(2, 4))
                    self._rings.append((self._tick + self._hold - 2, x, y, COLOUR[way] if good else PLAIN, kind == preys.MARK))
                    if clean == hunt.PERFECT:
                        self._rings.append((self._tick + self._hold + 2, x, y, (255, 255, 255), True))
                        if feat == hunt.NOW:
                            self.taught['now'] = self.taught.get('now', 0) + 1
                    self.sound.play('coin', min(7, chain - 1))
                    self.taught[way] = self.taught.get(way, 0) + 1
                    lines = [(f"+{points:,}", 46 if kind == preys.MARK or clean == hunt.PERFECT else 36 if clean else 26,
                              (255, 235, 130))]
                    if feat:
                        lines += [("PERFECT", 30, WHITE), (FEAT_WORD[feat], 24, COLOUR[way])]
                    elif clean:
                        lines.append((WAY_WORD[way], 22, COLOUR[way]))
                    elif way != NIGHTMARE:
                        self._tell("SAME MOVE, SAME KIND: THE CHAIN HOLDS", (210, 210, 228))
                    self._pop(x - 84 * self.sim.enemy.prowl.way, y - 60, lines, self._hold - 1)     # behind it: it is off ahead
                    if kind == preys.MARK:
                        self._say("THE MARK IS YOURS", (255, 220, 80))
                    elif chain == HUNT_CHAIN_MAX and clean and self._full != self.sim.rules.best_chain:
                        self._full = chain
                        self._say(f"x{chain}  FULL CHAIN", chain_rgb(chain))
                elif what == 'dodged':
                    self._hold = max(self._hold, HOLD['dodged'])
                    self._pop(rest[1], rest[2] - 70, [("DODGED", 34, READY)], 2)
                    self._rings.append((self._tick, rest[1], rest[2] - 30, READY, False))
                    self._ready_told(rules)
                elif what == 'bounced':
                    self._hold = max(self._hold, HOLD['bounced'])
                    self._pop(rest[1], rest[2] - 70, [("SHIELD", 34, READY)], 2)
                    self._ready_told(rules)
                elif what == 'spent':
                    self._tell("IT DASHED CLEAR: POUNCE BEFORE THE RING RUNS OUT", (150, 235, 255))
                elif what == 'rally':
                    self._say("THEY TURN ON YOU", (255, 90, 60), 52, "TAKE ONE AS IT AIMS, OR GET OUT OF SIGHT")
                elif what == 'call':
                    name, colour, where = CALL[rest[0]]
                    self._say(f"x{rules.chain}  THE {'CYBER GUN' if rest[0] == hunt.GUN else 'HELICOPTER'} IS YOURS", colour, 46,
                              f"{self._button(0, 'shoot')}: {name}, {where}")
                    self.sound.play('level_up')
                elif what == 'lance':
                    self._hold = max(self._hold, HOLD['perfect'])
                elif what == 'knocked':
                    if self.taught.get(POUNCE, 0) < 8 and not self.sim.enemy.prowl.nightmare:
                        self._pop(rest[1], rest[2] - 62, [("KNOCKED DOWN: POUNCE", 22, (255, 240, 200))])
                elif what == 'miss':
                    if self._told is None or self._told[0] != self._tick:       # a dodge or a shield has said why
                        self._tell("MISSED: CHAIN DOWN" if rest[2] else "MISSED", (255, 130, 110))
                elif what == 'overtime':
                    self._say("LAST CHAIN", (255, 220, 80), 72, "THE CLOCK IS OUT: IT ENDS WHEN YOUR CHAIN BREAKS")
                    self.sound.play('level_up')
                elif what == 'staggered':
                    self._hold = max(self._hold, HOLD['staggered'])
                    self._tell("SHOT!  CHAIN HALVED" if rest[2] else "SHOT!", (255, 120, 90))
                elif what == 'chain_over':
                    self._tell(f"x{rest[0]} CHAIN OVER", (210, 210, 228))
                elif what == 'away':
                    if rest[1] == preys.MARK:
                        self._say("THE MARK GOT AWAY", (190, 190, 210), 36)
                    else:
                        self._tell("ONE ESCAPED" + (": CHAIN DOWN" if rules.chain else ""), (255, 200, 90))
                    self.sound.play('static_click')
                elif what == 'twist':
                    name, move, does = TWIST[rest[0]]
                    self._say(name, COLOUR[move], 60, f"{self._button(0, self.ACTION[move])}: {does}")
                    self.sound.play('phantom_tell')
                elif what == 'mark_in':
                    self._say("A MARK", (255, 220, 80), 56, f"GOLD, WORTH {HUNT_POINTS[preys.MARK]}, AND GONE IN {HUNT_MARK_LASTS_S:g} S")
                    self.sound.play('level_up')
                elif what == 'frenzy':
                    self._say("FRENZY", (255, 60, 90), 72, f"EVERY MOVE COMES BACK FASTER, AND {self._button(0, 'shoot')} IS A BOMB")
                    self.sound.play('level_up')
            for what, *rest in moves:
                if what == 'gone':
                    self._gone.append((self._tick, rest[0], rest[1]))
                elif what == 'nightmare':
                    self._hold = max(self._hold, HOLD['nightmare'])
                    self._say("NIGHTMARE", (255, 40, 60), 76, f"{self._button(0, 'dash')}: SWIPE FROM BOTH SIDES")
                    e = self.sim.enemy
                    self._rings.append((self._tick, e.world_x, e.y - 30, (255, 40, 60), True))

        def _ready_told(self, rules):
            self._tell("IT HAD A !" + (": CHAIN BROKEN" if self._chain_was > 1 and rules.chain == 1 else ""), READY)

        def end_round(self):
            """The clock ran out: the score kept if it is the best of this pack at this level, and the
            save written with it."""
            rules = self.sim.rules
            self.result = rules.over
            self.before = hunt.best(self.stats, self.runners, self.level)
            self.new_best = hunt.record_best(self.stats, self.runners, self.level, rules.points)
            self.stats['hunt_taught'] = self.taught
            pa.Game._save(self, bank_coins=False)   # versus never saves; the hunt keeps its best
            self.sim.enemy.stunned = 0
            self._says, self._told = [], None       # TIME! has the screen to itself
            self.vs, self.timer = ROUND_OVER, TIME_UP_S
            self.sound.play('explosion')

        def to_lobby(self):
            self.handoff = 'menu'                   # no lobby: back to the game's menu

        def _pause_pick(self, what):
            if what == 'again':
                self.paused = False
                self.start_match()
                return
            super()._pause_pick(what)

        def player_name(self, i):
            return "YOU" if i == 0 else f"RUNNER {i}"

        # ---- the street ------------------------------------------------------------------------
        def _draw_round(self, screen):
            sim, rules, t = self.sim, self.sim.rules, pygame.time.get_ticks() / 1000
            e, w, cam_x = sim.enemy, sim.enemy.prowl, self.camera.get_x()
            self.background.draw(screen, cam_x, t, sim.game_time, world_x=cam_x + WIDTH / 2)
            self._draw_grid(cam_x)
            sim.world.draw(screen, cam_x, t)
            for field in sim.rubble:
                pa.shatter.draw_rubble(screen, cam_x, field)
            self._blurs = [b for b in self._blurs if self._tick - b[0] < 16]
            for at, bx, by, art in self._blurs:
                art.set_alpha(int(170 * (1 - (self._tick - at) / 16)))
                gfx.blit(screen, art, (bx - cam_x - 60, by - 95))
            for i, seat in rules._running(sim):
                self._draw_prey(screen, rules.prey[i], seat.player, cam_x, t)
            self._draw_ghosts(screen, cam_x)
            if rules.twin is not None:
                self._draw_big(screen, rules.twin, cam_x, t, NIGHT_SCALE * 0.8)
            self._draw_kills(screen, cam_x, under=True)
            self._draw_phantom(screen, e, w, cam_x, t)
            self._draw_kills(screen, cam_x)
            if sim.heli_bomber:
                sim.heli_bomber.draw(screen, cam_x, t)
            self._draw_calls(screen, rules, e, w, cam_x, t)
            self._draw_shots(screen, rules, cam_x)
            self.particles.draw(screen, cam_x)
            if self.vs == PLAYING:
                self._draw_marks(screen, rules, e, w, cam_x, t)
            self._draw_rings(screen, cam_x)
            if self.vs == PLAYING:
                self._draw_chain(screen, rules, e, cam_x)
            self._draw_pops(screen, cam_x)
            self._draw_hud(screen)

        def _draw_prey(self, screen, prey, p, cam_x, t):
            """A runner, in its kind's colour whatever else is on: knocked down, it is on its back."""
            keep, p.invincible = p.invincible, 0
            try:
                x = p.world_x - cam_x
                if p.dash_timer > 0 and not self._hold and self._tick % 2:     # it dashes: where it just was, still there
                    art, at = gfx.surface((120, 120), pygame.SRCALPHA), (p.world_x, p.y)
                    p.world_x, p.y = 60.0, 95.0
                    try:
                        p.draw(art, 0.0, t, blink=False)
                    finally:
                        p.world_x, p.y = at
                    self._blurs.append((self._tick, *at, art))
                if prey.breaking:                   # flat out for the edge: a streak behind it, and where it is going
                    for k in range(3):
                        gfx.line(screen, (255, 200, 90), (x - 26 - 12 * k, p.y - 14 - 13 * k), (x - 70 - 18 * k, p.y - 14 - 13 * k), 3)
                    for k in range(3):
                        ax, ay = x + 26 + 13 * k + 5 * math.sin(t * 14), p.y - p.height / 2
                        gfx.lines(screen, INK, False, [(ax, ay - 10), (ax + 9, ay), (ax, ay + 10)], 7)
                        gfx.lines(screen, (255, 200, 90), False, [(ax, ay - 10), (ax + 9, ay), (ax, ay + 10)], 4)
                if prey.kind == preys.MARK:
                    r = 46 + 5 * math.sin(t * 7)
                    gfx.blit(screen, glow_circle(120, int(r), (255, 210, 60, 70)), (x - 60, p.y - 85))
                if prey.mood == preys.DOWN and p.on_ground:
                    squash, p.land_squash = p.land_squash, 8
                    p.draw(screen, cam_x, t, blink=False)
                    p.land_squash = squash
                    for k in range(3):
                        a = t * 6 + k * 2.1
                        gfx.circle(screen, (255, 235, 120), (x + math.cos(a) * 20, p.y - p.height - 6 + math.sin(a) * 6), 3)
                elif prey.mood == preys.FEAR:       # it runs looking over its shoulder, and drops what it carried
                    art = gfx.surface((120, 120), pygame.SRCALPHA)
                    at = p.world_x, p.y
                    p.world_x, p.y = 60.0, 95.0
                    try:
                        p.draw(art, 0.0, t, blink=False)
                    finally:
                        p.world_x, p.y = at
                    if (self._tick + int(prey.spread * 100)) % 40 < 18:
                        art = pygame.transform.flip(art, True, False)
                    gfx.blit(screen, art, (x - 60 + 1.5 * math.sin(self._tick * 1.3 + p.world_x), p.y - 95))
                    if self.vs == PLAYING and not self._hold and self._tick % 7 == int(prey.spread * 10) % 7:
                        self.particles.emit(p.world_x - 8, p.y - 34, 1, (255, 235, 130), speed=(2, 5), life=(18, 30), size=(3, 5),
                                            angles=(-150, -100))
                    for k in (-1, 0, 1):            # it is screaming
                        a = -math.pi / 2 + 0.55 * k
                        gfx.line(screen, (255, 255, 255), (x + math.cos(a) * 9, p.y - p.height - 8 + math.sin(a) * 6),
                                 (x + math.cos(a) * 18, p.y - p.height - 8 + math.sin(a) * 17), 3)
                elif prey.rallying:                 # it has turned round
                    art = gfx.surface((120, 120), pygame.SRCALPHA)
                    at = p.world_x, p.y
                    p.world_x, p.y = 60.0, 95.0
                    try:
                        p.draw(art, 0.0, t, blink=False)
                    finally:
                        p.world_x, p.y = at
                    gfx.blit(screen, pygame.transform.flip(art, True, False) if p.world_x > self.sim.enemy.world_x else art, (x - 60, p.y - 95))
                else:
                    p.draw(screen, cam_x, t, blink=False)
            finally:
                p.invincible = keep

        def _draw_ghosts(self, screen, cam_x):
            """Where it vanished from: a shape of smoke, fading."""
            self._gone = [g for g in self._gone if self._tick - g[0] < 26]
            for at, x, y in self._gone:
                k = (self._tick - at) / 26
                w = int(44 + 50 * k)
                gfx.blit(screen, alpha_ellipse(w, 74, (170, 70, 240, int(130 * (1 - k)))),
                         (x - cam_x - w // 2, y - 66 - 20 * k))

        def _claws(self, screen, x, y, size, k, colour, flip, n=3):
            """*n* claw marks torn across a place, *k* of the way through: each a blade, white in its colour."""
            d = -1 if flip else 1
            for c in range(n):
                off = (c - (n - 1) / 2) * 17 * size
                a, b = (x - d * 58 * size, y - 34 * size + off), (x + d * 58 * size, y + 30 * size + off)
                head = min(1.0, k * 1.6 - 0.12 * c)
                tail = max(0.0, k * 1.6 - 0.75)
                if head <= tail:
                    continue
                at = lambda u: (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u + 16 * size * math.sin(math.pi * u))
                line = [at(tail + (head - tail) * j / 6) for j in range(7)]
                for wide, ink in ((13, INK), (9, colour), (4, (255, 255, 255))):
                    edge = [(px, py - wide * size / 2 * math.sin(math.pi * j / 6)) for j, (px, py) in enumerate(line)]
                    back = [(px, py + wide * size / 2 * math.sin(math.pi * j / 6)) for j, (px, py) in enumerate(line)]
                    gfx.polygon(screen, ink, edge + back[::-1])

        def _draw_kills(self, screen, cam_x, under=False):
            """Each catch, seen: the claws through the runner and what is left of it coming apart.  Taken
            from below it is hauled down through the street, and an ambush is a shape in the dark."""
            life = int(KILL_S * 60)
            self._kills = [k for k in self._kills if self._tick - k[0] < life]
            for at, x, y, way, art, hold, size, facing, good in self._kills:
                age, sx = self._tick - at, x - cam_x
                held, after = min(1.0, (age + 1) / max(1, hold)), max(0, age - hold)
                if under:
                    if way == hunt.AMBUSH and good and age <= hold + 4:      # the light goes, but for its own
                        r = int(150 * size * (0.6 + 0.4 * held) * (1.0 if not after else 1 - after / 5))
                        gfx.circle(screen, (28, 6, 44), (sx, y), r)
                        gfx.circle(screen, COLOUR[way], (sx, y), r, 5)
                    continue
                shown = art
                if good and (age < 3 or way == hunt.AMBUSH):
                    shown = pygame.mask.from_surface(art).to_surface(
                        setcolor=(255, 255, 255, 255) if age < 3 else (0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
                w, h = pygame.Surface.get_size(art)
                left, top = sx - w / 2, y - 78
                if way == DIVE:                                    # down through the street, by the feet
                    sink = int(12 * held * held + 13 * after)
                    show = int(prowl.GROUND_Y - top - sink)
                    if show > 8:
                        part = pygame.transform.smoothscale(shown, (max(8, int(w * (1 - 0.25 * held))), h))
                        gfx.blit(screen, part, (sx - part.get_width() / 2, top + sink), (0, 0, part.get_width(), min(h, show)))
                    for side in (-1, 1):                           # its hands, up out of it
                        hx, hy = sx + side * 24, prowl.GROUND_Y - 34 * (1 - after / max(1, life - hold)) + 4
                        for f in range(3):
                            tip = (hx - side * (4 + 6 * f), hy - 14 + 3 * f)
                            gfx.line(screen, INK, (hx, prowl.GROUND_Y), tip, 7)
                            gfx.line(screen, (255, 60, 90), (hx, prowl.GROUND_Y), tip, 4)
                    continue
                apart = 3 * held + 6.5 * after
                fade = 255 if not after else max(0, 255 - 14 * after)
                for half, dx, dy in (((0, 0, w, 72), 1, -0.7), ((0, 72, w, h - 72), -1, 0.4)):
                    part = shown.subsurface(half).copy()
                    if fade < 255:
                        part.set_alpha(fade)
                    jolt = 2 * math.sin(age * 2.4) if not after else 0
                    gfx.blit(screen, part, (left + facing * dx * apart + jolt, top + half[1] + dy * apart + 0.35 * after * after * (dy > 0)))
                if age < hold + 7:                                 # one poor swipe, or claws right through it
                    self._claws(screen, sx, y, size * (1.5 if way == NIGHTMARE else 1.25 if good == hunt.PERFECT else 1.0 if good else 0.6),
                                (age + 1) / (hold + 7), COLOUR[way] if good else PLAIN, facing < 0,
                                4 if way == NIGHTMARE else 3 if good else 1)

        def _draw_big(self, screen, body, cam_x, t, scale, night=1.0):
            """The nightmare, and what a chain makes of it on the way there: a Phantom drawn *scale* times
            its size, its feet where they are, in the dark of its own red (*night* of it, 0-1)."""
            half, high = 90, 130
            art = gfx.surface((half * 2, high), pygame.SRCALPHA)
            at, x, y = (body.world_x, body.y), body.world_x, body.y
            keep = body.rage_active, body.current_ability, body.surge
            body.world_x, body.y = float(half), float(high - 12)
            now = (min(255, 100 + int(body.difficulty) * 20), 40, 40)
            body.paint = (tuple(int(a + (b - a) * night) for a, b in zip(now, NIGHT[0])), NIGHT[1])
            body.rage_active, body.current_ability, body.surge = False, None, 0.0
            try:
                body._draw_body(art, 0.0, t)
            finally:
                body.world_x, body.y = at
                body.paint, (body.rage_active, body.current_ability, body.surge) = None, keep
            size = pygame.Surface.get_size(art)
            big = pygame.transform.smoothscale(art, (int(size[0] * scale), int(size[1] * scale)))
            gfx.blit(screen, big, (x - cam_x - half * scale, y - (high - 12) * scale))

        def _draw_phantom(self, screen, e, w, cam_x, t):
            x, feet = e.world_x - cam_x, e.y
            for k, (tx, ty) in enumerate(w.trail):              # the shape of its speed, behind it
                share = (k + 1) / (len(w.trail) + 1)
                colour, big = ((60, 0, 14), NIGHT_SCALE) if w.nightmare else ((255, 50, 90), 1.0)
                wide, tall = int((26 + 18 * share) * big), int(52 * big)
                gfx.blit(screen, alpha_ellipse(wide, tall, (*colour, int((150 if w.nightmare else 95) * share))),
                         (tx - cam_x - wide // 2, ty - tall - 2))
            if w.nightmare:
                left = w.nightmare / (HUNT_NIGHTMARE_S * 60)
                r = 96 + 9 * math.sin(t * 12)
                for much, dark in ((1.0, 34), (0.78, 40), (0.55, 46)):
                    gfx.blit(screen, glow_circle(280, int(r * much), (150, 0, 30, dark)), (x - 140, feet - 200))
                self._draw_big(screen, e, cam_x, t, NIGHT_SCALE)
                if e.pouncing and w.swipe:                  # both of them, at once, towards each other
                    k = 1 - e.pouncing / HUNT_SWIPE_FRAMES
                    self._claws(screen, x + 70 * w.way, feet - 60, 1.7, k, COLOUR[NIGHTMARE], w.way < 0, 4)
                    twin = self.sim.rules.twin
                    if twin is not None:
                        self._claws(screen, twin.world_x - cam_x - 60, twin.y - 50, 1.5, k, COLOUR[NIGHTMARE], True, 4)
                gfx.rect(screen, INK, (x - 52, feet - 172, 104, 10), border_radius=4)      # how long it has left
                gfx.rect(screen, (255, 60, 80), (x - 50, feet - 170, 100 * left, 6), border_radius=3)
                return
            if e.phase_shift_active and not w.under_for:    # coming up: as wide as it catches
                half = HUNT_ERUPT_HALF[self.level]
                gfx.blit(screen, alpha_rect(half * 2, HUNT_ERUPT_HEIGHT, (*COLOUR[DIVE], 120 if e.erupting else 70)),
                         (e.erupt_x - cam_x - half, prowl.GROUND_Y - HUNT_ERUPT_HEIGHT))
                for side in (-half, half):
                    gfx.line(screen, (220, 240, 255), (e.erupt_x - cam_x + side, prowl.GROUND_Y),
                             (e.erupt_x - cam_x + side, prowl.GROUND_Y - HUNT_ERUPT_HEIGHT), 4)
                e._draw_crack(screen, int(e.erupt_x - cam_x), int(prowl.GROUND_Y), -half, half)
            if e.prowl.rest and e.on_ground and not e.phase_shift_active:      # it went past: its claws in the street
                k = e.prowl.rest / HUNT_POUNCE_REST_FRAMES
                for off in (-7, 0, 7):
                    gfx.line(screen, (255, 210, 150), (x - w.way * (14 + 90 * k), feet - 1 + off / 7), (x - w.way * 6 + off, feet - 1), 3)
                if self._tick % 2 and not self._hold:
                    self.particles.emit(e.world_x - 10 * w.way, feet - 3, 2, (255, 200, 130), speed=(2, 6), life=(8, 16), size=(2, 4),
                                        angles=(-160, -110) if w.way > 0 else (-70, -20))
            self._draw_pounce(screen, e, cam_x)
            grown = min(1.0, max(0, self.sim.rules.chain - 2) / (HUNT_CHAIN_MAX - 2))
            if grown and not (e.phase_shift_active or w.hidden or e.stunned):
                self._draw_big(screen, e, cam_x, t, 1.0 + GROWN * grown, grown)
            else:
                e.draw(screen, cam_x, t)

        def _draw_calls(self, screen, rules, e, w, cam_x, t):
            """The Cyber Gun and the helicopter, called in: where the next SHOT would land, and it landing."""
            sim, x, eye = self.sim, e.world_x - cam_x, e.y - e.height / 2
            gun = sim.cyber_gun
            if gun is not None and (rules.call == hunt.GUN or rules.lance):
                gun.draw(screen, cam_x, t)
                gx, violet = WIDTH - 60, CALL[hunt.GUN][1]
                if rules.lance:
                    k = rules.lance / 14
                    for much, ink in ((1.0, (*violet, 90)), (0.6, (*violet, 170)), (0.28, (255, 255, 255, 240))):
                        half = max(1, int(HUNT_LANCE_HALF * much * min(1.0, k * 1.6)))
                        gfx.blit(screen, alpha_rect(max(1, int(gx - x)), half * 2, ink), (x, rules.lance_y - half))
                elif not e.phase_shift_active:      # its line runs through your eyes, whatever height they are at
                    for k in range(int(x) + 40, gx, 44):
                        gfx.line(screen, violet, (k, eye), (k + 20, eye), 2)
                    for side in (-1, 1):
                        gfx.line(screen, violet, (gx - 70, eye + side * HUNT_LANCE_HALF), (gx, eye + side * HUNT_LANCE_HALF), 2)
            if (rules.call == hunt.BOMB or rules.frenzied and rules.call is None) and w.ready(e, SHOT) and not w.nightmare:
                ahead = [s.player for _, s in rules._running(sim) if 0 < (s.player.world_x - e.world_x) * w.way < HUNT_SHOT_REACH]
                if ahead:
                    p = min(ahead, key=lambda p: abs(p.world_x - e.world_x))
                    r = HUNT_STRIKE_PX
                    gfx.ellipse(screen, CALL[hunt.BOMB][1], (p.world_x - cam_x - r, p.y - 14, 2 * r, 28), 3)
            for b in (sim.heli_bomber.bombs if sim.heli_bomber else ()):
                if b.exploded and getattr(b, 'at', None) is not None:       # as wide as it reaches
                    k = b.explosion_timer / b.explosion_max
                    bx, r = b.world_x - cam_x, HUNT_STRIKE_PX * min(1.0, 0.45 + 2.2 * k)
                    fade = 1 - k
                    for much, ink in ((1.0, (255, 90, 30, 150)), (0.75, (255, 170, 50, 190)), (0.45, (255, 245, 200, 235))):
                        size = int(r * much * (1 if k < 0.4 else 1 - 0.5 * (k - 0.4)))
                        gfx.blit(screen, alpha_ellipse(size * 2, size * 2, (*ink[:3], int(ink[3] * fade))), (bx - size, b.y - size))
                    gfx.circle(screen, (255, 230, 170), (bx, b.y), int(r), max(1, int(8 * fade)))
                    for n in range(9):              # and what it threw up
                        a = math.pi * (1 + n / 8)
                        d = HUNT_STRIKE_PX * (0.4 + 1.1 * k)
                        gfx.circle(screen, (60, 40, 50), (bx + math.cos(a) * d, b.y + math.sin(a) * d * 0.9 + 60 * k * k), max(1, int(9 * fade)))

        def _draw_shots(self, screen, rules, cam_x):
            for b in rules.bolts:
                for k, (x, y) in enumerate(b.trail):
                    gfx.circle(screen, (150 + 15 * k, 40, 60 + 8 * k), (x - cam_x, y), 3 + k)
                gfx.blit(screen, glow_circle(60, 24, (255, 80, 110, 110)), (b.x - cam_x - 30, b.y - 30))
                gfx.circle(screen, (255, 90, 120), (b.x - cam_x, b.y), 11)
                gfx.circle(screen, (255, 255, 255), (b.x - cam_x, b.y), 6)
            for x, y, vx, _, vy in rules.shots:
                far = max(1.0, math.hypot(vx, vy))
                dx, dy, sx = vx / far, vy / far, x - cam_x
                gfx.line(screen, (255, 120, 40), (sx - 34 * dx, y - 34 * dy), (sx, y), 6)
                gfx.line(screen, (255, 240, 200), (sx - 18 * dx, y - 18 * dy), (sx + 4 * dx, y + 4 * dy), 3)

        def _bracket(self, screen, box, colour, wide=3):
            for cx, dx in ((box.left, 12), (box.right, -12)):
                for cy, dy in ((box.top, 12), (box.bottom, -12)):
                    for ink, px in ((INK, wide + 2), (colour, wide)):
                        gfx.line(screen, ink, (cx, cy), (cx + dx, cy), px)
                        gfx.line(screen, ink, (cx, cy), (cx, cy + dy), px)

        def _bang(self, screen, x, y, what, aims):
            """The "!" over a runner: on an amber plate, red as it takes aim, and beside it what it has
            ready: a dash, a gun, a shield or its jets."""
            rgb, box = AIMS if aims else READY, pygame.Rect(int(x) - 24, int(y) - 14, 48, 28)
            gfx.rect(screen, INK, box.inflate(6, 6), border_radius=9)
            gfx.rect(screen, rgb, box, border_radius=7)
            word = text_surface("!", 30, INK)
            gfx.blit(screen, word, (box.x + 12 - word.get_width() / 2, box.centery - word.get_height() / 2))
            cx, cy = box.x + 33, box.centery
            if what == 'dash':
                for k in (-6, 2):
                    gfx.lines(screen, INK, False, [(cx + k, cy - 6), (cx + k + 6, cy), (cx + k, cy + 6)], 3)
            elif what == 'gun':
                gfx.circle(screen, INK, (cx, cy), 7, 2)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    gfx.line(screen, INK, (cx + 4 * dx, cy + 4 * dy), (cx + 10 * dx, cy + 10 * dy), 2)
            elif what == 'shield':
                gfx.polygon(screen, INK, [(cx - 8, cy - 8), (cx + 8, cy - 8), (cx + 7, cy + 3), (cx, cy + 10), (cx - 7, cy + 3)])
            else:
                for k in (-6, 1):
                    gfx.lines(screen, INK, False, [(cx - 6, cy + k + 6), (cx, cy + k), (cx + 6, cy + k + 6)], 3)

        def _draw_marks(self, screen, rules, e, w, cam_x, t):
            """On the street: who a pounce would go for and whether they are ready for it, a gunner's
            aim, where a dive would come up."""
            near = None
            for i, seat in rules._running(self.sim):
                p, prey = seat.player, rules.prey[i]
                x = p.world_x - cam_x
                if not -30 < x < WIDTH + 30:
                    continue
                ready = prey.under or prey.answer(p)
                if prey.helping:                    # gone back for one who is down: nothing ready
                    top = p.y - p.height - 30
                    for ink, px in ((INK, 9), ((120, 255, 160), 5)):
                        gfx.line(screen, ink, (x - 8, top), (x + 8, top), px)
                        gfx.line(screen, ink, (x, top - 8), (x, top + 8), px)
                if prey.aiming:                     # a line of light at it, closing as the time runs out
                    k = max(0.0, 1 - prey.aiming / prey.t['aim'])
                    y, to = p.y - p.height / 2, e.world_x - cam_x
                    end = y if prey.kind == preys.GUNNER else e.y - e.height / 2       # the rest of a pack that turns aim right at you
                    gfx.line(screen, (255, 60, 40), (x, y), (to, end), 1 + int(3 * k))
                    gfx.circle(screen, (255, 210, 120), (x + (12 if to > x else -12), y), 4 + int(9 * k), 2)
                if ready and (prey.under or prey.shield or prey.mood != preys.CALM):
                    self._bang(screen, x, p.y - p.height - 30 + 2 * math.sin(t * 9 + i), ready, prey.aiming)
                elif prey.open and prey.mood == preys.ALERT:        # it has just spent it: the ring runs out, and so does the chance
                    share, mid = prey.open / (HUNT_NOW_S * 60), p.y - p.height / 2
                    gfx.circle(screen, INK, (x, mid), 41, 7)
                    gfx.arc(screen, WHITE, (x - 40, mid - 40, 80, 80), math.pi / 2, math.pi / 2 + 2 * math.pi * share, 5)
                    word = outlined("NOW", 26, WHITE)
                    gfx.blit(screen, word, (x - word.get_width() / 2, mid - 68))
                elif prey.aloft:                    # nothing ready, but up there: a pounce from the air
                    top = p.y - p.height - 30
                    for ink, px in ((INK, 8), (COLOUR[POUNCE], 4)):
                        gfx.lines(screen, ink, False, [(x - 10, top + 8), (x, top - 2), (x + 10, top + 8)], px)
                gap = p.world_x - e.world_x
                if gap > 30 and (near is None or gap < near[0]):
                    near = (gap, i, prey, p)
                if w.lock is p and w.ready(e, POUNCE):
                    box = pygame.Rect(0, 0, p.width + 26, p.height + 22)
                    box.center = (int(x), int(p.y - p.height / 2))
                    unseen = w.hidden or w.ambush
                    if ready and not unseen:
                        self._bracket(screen, box, READY, 2)
                    else:
                        perfect = rules.feat(prey, hunt.AMBUSH if unseen else SHOT if prey.tagged else POUNCE)
                        self._bracket(screen, box, WHITE if perfect else COLOUR[POUNCE], 6 if perfect else 4)
            if e.phase_shift_active and w.under_for:
                half = HUNT_ERUPT_HALF[self.level]
                ahead = e.world_x
                over = [rules.prey[i] for i, s in rules._running(self.sim)
                        if abs(s.player.world_x + s.player.vx * 10 - ahead) < half and not rules.prey[i].aloft]
                perfect = len(over) > 1 or any(rules.feat(prey, DIVE) for prey in over)
                x, y = ahead - cam_x, int(prowl.GROUND_Y)
                gfx.blit(screen, alpha_rect(half * 2, HUNT_ERUPT_HEIGHT, (*COLOUR[DIVE], 120 if over else 30)),
                         (x - half, y - HUNT_ERUPT_HEIGHT))
                gfx.rect(screen, WHITE if perfect else COLOUR[DIVE], (x - half, y - HUNT_ERUPT_HEIGHT, half * 2, HUNT_ERUPT_HEIGHT),
                         6 if perfect else 4 if over else 1)
                left = w.under_for / (HUNT_DIVE_S * 60)
                gfx.line(screen, (255, 255, 255), (x - half * left, y + 6), (x + half * left, y + 6), 4)
                if self.taught.get(DIVE, 0) < TAUGHT:
                    self._prompt(screen, x, y - HUNT_ERUPT_HEIGHT - 34, "LET GO: UP THROUGH THEM" if over else "GET UNDER ONE", COLOUR[DIVE])
                return
            if near is not None and not w.nightmare and not e.phase_shift_active:
                self._teach(screen, rules, e, w, near, cam_x)

        def _teach(self, screen, rules, e, w, near, cam_x):
            """The move for the next runner, by its button, until you have caught a few that way."""
            gap, i, prey, p = near
            b = lambda action: self._button(0, action)
            new = lambda way: self.taught.get(way, 0) < TAUGHT
            x, y = p.world_x - cam_x, p.y - p.height - 72
            if x > WIDTH - 60:
                return
            if gap < 170:                           # clear of the chain over your own head
                y = min(y, e.y - 190)
            if new(NIGHTMARE) and w.ready(e, NIGHTMARE):
                self._prompt(screen, e.world_x - cam_x, e.y - 178, f"{b('super')}: NIGHTMARE", COLOUR[NIGHTMARE])
            elif w.hidden and new(hunt.AMBUSH):
                if w.lock is not None:
                    self._prompt(screen, e.world_x - cam_x, e.y - 178, f"{b('dash')}: AMBUSH", COLOUR[hunt.AMBUSH])
            elif rules.call and new(rules.call) and w.ready(e, SHOT):
                self._prompt(screen, e.world_x - cam_x, e.y - 178, f"{b('shoot')}: {CALL[rules.call][0]}", CALL[rules.call][1])
            elif new('now') and w.lock is not None and w.ready(e, POUNCE) and rules.prey_of(self.sim, w.lock).open:
                self._prompt(screen, w.lock.world_x - cam_x, y, f"{b('dash')}: IT HAS NOTHING LEFT", COLOUR[POUNCE])
            elif new(POUNCE) and w.lock is p and w.ready(e, POUNCE) and not prey.answer(p) and not prey.shield:
                self._prompt(screen, x, y, f"{b('dash')}: POUNCE", COLOUR[POUNCE])
            elif prey.answer(p) and (prey.shield or prey.aloft) and new(SHOT) and w.ready(e, SHOT):
                self._prompt(screen, x, y, f"{b('shoot')}: SHOOT IT {'DOWN' if prey.aloft else 'OPEN'}", COLOUR[SHOT])
            elif prey.answer(p) and not prey.aloft and new(DIVE) and not new(POUNCE) and w.ready(e, DIVE) and gap < 640:
                self._prompt(screen, x, y, f"HOLD {b('dive')}: GO UNDER IT", COLOUR[DIVE])
            elif prey.answer(p) and not prey.aloft and new(hunt.AMBUSH) and not new(DIVE) and w.ready(e, VANISH):
                self._prompt(screen, x, y, f"{b('breakthrough')}: VANISH AHEAD OF IT", COLOUR[VANISH])
            elif prey.tagged and new(SHOT) and w.lock is p and w.ready(e, POUNCE):
                self._prompt(screen, x, y, f"{b('dash')}: TAKE IT", COLOUR[SHOT])

        def _prompt(self, screen, x, y, words, colour):
            word = text_surface(words, 24, (255, 255, 255))
            w = word.get_width() + 22
            x = max(8, min(WIDTH - w - 8, x - w / 2))
            y = max(110, y)
            gfx.blit(screen, alpha_rect(w, 32, (10, 10, 24, 225), 7), (x, y))
            gfx.rect(screen, colour, (x, y, w, 32), 2, border_radius=7)
            gfx.blit(screen, word, (x + 11, y + 16 - word.get_height() / 2))

        def _draw_chain(self, screen, rules, e, cam_x):
            """What the next catch is worth, over its head, and the time left to make it."""
            if self._broke is not None and self._tick - self._broke[0] < 34:       # what it was, in two
                k = (self._tick - self._broke[0]) / 34
                was = outlined(f"x{self._broke[1]}", 44, (255, 70, 60), alpha=255 * min(1.0, 2.2 - 2.2 * k))
                w, h = pygame.Surface.get_size(was)
                bx, by = e.world_x - cam_x - 92, max(150.0, e.y - e.height - 78)
                for part, side in (((0, 0, w // 2, h), -1), ((w // 2, 0, w - w // 2, h), 1)):
                    gfx.blit(screen, was, (bx - w / 2 + part[0] + side * (3 + 16 * k), by + 70 * k * k + (4 * side)), part)
            if rules.chain < 1 or not rules.chain_left:
                return
            banner = any(s[4] for s in self._says)      # clear of what is being said up there
            x, y = e.world_x - cam_x, max(262.0 if banner else 120.0, e.y - (186 if e.prowl.nightmare else e.height * (1 + GROWN * rules.chain / HUNT_CHAIN_MAX) + 44))
            share, colour = min(1.0, rules.chain_left / rules.chain_for), chain_rgb(rules.chain)
            word = outlined(f"x{rules.chain}", 26 + 2 * rules.chain + 14 * rules.overtime, colour)
            gfx.blit(screen, word, (x - word.get_width() / 2, y - word.get_height()))
            gfx.rect(screen, INK, (x - 32, y - 1, 64, 9), border_radius=4)
            if self._steps and self._tick - self._steps[0] < 36 and self._steps[1]:      # what the last one did to it
                up = self._steps[1]
                word = outlined(f"{up:+d}", 28, (120, 255, 160) if up > 0 else (255, 90, 80))
                gfx.blit(screen, word, (x + 38, y - 24 - 0.5 * (self._tick - self._steps[0])))
            low = share < 0.35 and self._tick % 12 < 6
            gfx.rect(screen, (255, 255, 255) if low else colour, (x - 30, y + 1, max(2, 60 * share), 5), border_radius=2)

        def _draw_rings(self, screen, cam_x):
            """A catch bursts: a ring thrown out from it."""
            self._rings = [r for r in self._rings if self._tick - r[0] < 20]
            for at, x, y, colour, big in self._rings:
                if self._tick < at:
                    continue
                k = (self._tick - at + 1) / 20
                sx, r = x - cam_x, (190 if big else 105) * (1 - (1 - k) ** 3)
                gfx.circle(screen, colour, (sx, y), max(2, r), max(1, int(9 * (1 - k))))

        def _draw_pops(self, screen, cam_x):
            life = int(POP_S * 60)
            self._pops = [p for p in self._pops if self._tick - p[0] < life]
            for at, x, y, lines in self._pops:
                if self._tick < at:
                    continue
                k = (self._tick - at) / life
                yy = max(104.0, y - 46 * (1 - (1 - k) ** 2))
                for words, px, colour in lines:
                    surf = outlined(words, px, colour, alpha=255 if k < 0.6 else 255 * (1 - k) / 0.4)
                    gfx.blit(screen, surf, (max(6, min(WIDTH - surf.get_width() - 6, x - surf.get_width() / 2)), yy))
                    yy += surf.get_height()

        # ---- round the edges: the moves, the clock, the score ------------------------------------
        TILE_W, TILE_H, TILE_GAP = 172, 46, 8

        def move_tiles(self):
            """Where each move's tile is, along the bottom, under the street: {move: rect}."""
            n = len(MOVES)
            left = (WIDTH - n * self.TILE_W - (n - 1) * self.TILE_GAP) // 2
            return {m[0]: pygame.Rect(left + i * (self.TILE_W + self.TILE_GAP), HEIGHT - self.TILE_H - 10,
                                      self.TILE_W, self.TILE_H) for i, m in enumerate(MOVES)}

        def _draw_moves(self, screen):
            """Your moves: each fills as it comes back and is lit once it is ready, its button on it.
            The one just used says so: it cannot raise the chain."""
            e, rules = self.sim.enemy, self.sim.rules
            w = e.prowl
            for (move, word, action, colour, _), rect in zip(MOVES, self.move_tiles().values()):
                if move == SHOT and (rules.call or rules.frenzied):
                    word = CALL[rules.call or hunt.BOMB][0]
                elif w.nightmare and move == POUNCE:
                    word = "SWIPE"
                ready, share = w.ready(e, move), max(0.0, min(1.0, w.share(move)))
                gfx.blit(screen, alpha_rect(rect.w, rect.h, (10, 10, 24, 215), 8), rect.topleft)
                lit = ready or (move == NIGHTMARE and w.nightmare)
                if lit:
                    beat = 0.8 + 0.2 * math.sin(self._tick * 0.2) if move == NIGHTMARE else 0.92
                    gfx.rect(screen, tuple(int(c * beat) for c in colour), rect, border_radius=8)
                elif share > 0:
                    gfx.rect(screen, tuple(int(c * 0.4) for c in colour), (rect.x, rect.y, max(10, int(rect.w * share)), rect.h),
                             border_radius=8)
                gfx.rect(screen, colour, rect, 2, border_radius=8)
                ink = INK if lit else (225, 225, 238)
                key = text_surface(self._button(0, action).replace("LEFT ", "L ").replace("RIGHT ", "R "), 20, (255, 255, 255))
                kw = max(26, key.get_width() + 12)
                gfx.rect(screen, INK, (rect.x + 7, rect.centery - 13, kw, 26), border_radius=5)
                gfx.blit(screen, key, (rect.x + 7 + (kw - key.get_width()) / 2, rect.centery - key.get_height() / 2))
                room = rect.w - kw - 16
                px = 24
                while px > 14 and text_surface(word, px, ink).get_width() > room:
                    px -= 1
                name = text_surface(word, px, ink)
                gfx.blit(screen, name, (rect.x + kw + 11 + (room - name.get_width()) / 2, rect.centery - name.get_height() / 2))
                if rules.chain_left and WAY_OF[move] == rules.last_way and not w.nightmare:
                    tag = text_surface("JUST USED", 16, INK)
                    at = pygame.Rect(0, 0, tag.get_width() + 10, 15)
                    at.midbottom = (rect.centerx, rect.bottom + 8)
                    gfx.rect(screen, (170, 170, 190), at, border_radius=4)
                    gfx.blit(screen, tag, (at.x + 5, at.centery - tag.get_height() / 2))

        def _draw_hud(self, screen):
            rules = self.sim.rules
            if self.vs != MATCH_OVER:
                self._draw_moves(screen)
            if self._told and self._tick - self._told[0] < 60 and self.vs == PLAYING:
                words = outlined(self._told[1], 24, self._told[2], alpha=255 if self._tick - self._told[0] < 44 else 120)
                x = self.sim.enemy.world_x - self.camera.get_x()
                gfx.blit(screen, words, (max(10, min(WIDTH - words.get_width() - 10, x - words.get_width() / 2)), LANE_Y))
            left = math.ceil(max(0, rules.round_frames - rules.frames) / 60)
            hot = left <= HUNT_FRENZY_S
            clock = outlined("LAST CHAIN" if rules.overtime else f"{left // 60}:{left % 60:02d}", 46, (255, 110, 120) if hot else (245, 245, 255))
            gfx.blit(screen, clock, (WIDTH / 2 - clock.get_width() / 2, 12))
            if hot and self.vs == PLAYING:
                word = outlined("FRENZY", 24, (255, 90, 120))
                gfx.blit(screen, word, (WIDTH / 2 - word.get_width() / 2, 56))
            # the score, and how far it is from the next rank
            score = outlined(f"{rules.points:,}", 46, (255, 235, 130))
            gfx.blit(screen, score, (WIDTH - 24 - score.get_width(), 12))
            now, up = hunt.rank(rules.points, self.runners, self.level), hunt.next_rank(rules.points, self.runners, self.level)
            letter = outlined(now, 46, RANK_RGB[now])
            gfx.blit(screen, letter, (24, 12))
            if up is not None:
                floor = dict(hunt.rank_marks(self.runners, self.level))[now]
                share = (rules.points - floor) / max(1, up[1] - floor)
                x, w = 62, 170
                gfx.rect(screen, INK, (x, 24, w, 16), border_radius=7)
                gfx.rect(screen, RANK_RGB[up[0]], (x + 2, 26, max(4, (w - 4) * share), 12), border_radius=5)
                to = outlined(f"{up[0]}  {up[1]:,}", 24, RANK_RGB[up[0]])
                gfx.blit(screen, to, (x + w + 8, 32 - to.get_height() / 2))
            self._says = [s for s in self._says if self._tick - s[0] < SAY_S * 60]
            for at, words, colour, px, under in self._says:
                k = (self._tick - at) / (SAY_S * 60)
                size = int(px * (1 + 0.6 * max(0.0, 1 - k * 9)))
                alpha = 255 if k < 0.75 else 255 * (1 - k) / 0.25
                surf = outlined(words, size, colour, alpha=alpha)
                gfx.blit(screen, surf, (WIDTH / 2 - surf.get_width() / 2, 122 - (size - px) / 2))
                if under:
                    small = outlined(under, 24, (240, 240, 250), alpha=alpha)
                    gfx.blit(screen, small, (WIDTH / 2 - small.get_width() / 2, 126 + px))

        # ---- before and after ----------------------------------------------------------------------
        def _draw_intro(self, screen):
            """The moves, a row each in its colour, and the two signs to know."""
            w, h = 980, 496
            x, y = WIDTH // 2 - w // 2, 96
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 235), 14), (x, y))
            head = text_surface("YOU ARE THE PHANTOM", 52, (255, 80, 120))
            gfx.blit(screen, head, (WIDTH // 2 - head.get_width() // 2, y + 20))
            name, move, does = TWIST[self.sim.rules.twist]
            at = HUNT_ROUND_S - HUNT_TWIST_S[0]
            sub = text_surface(f"{HUNT_ROUND_S:g} SECONDS, A PACK OF {self.runners}.  TONIGHT, AT 0:{at:02.0f}: {name}.  {does}", 24, COLOUR[move])
            gfx.blit(screen, sub, (WIDTH // 2 - sub.get_width() // 2, y + 74))
            for k, (_, word, action, colour, does) in enumerate(MOVES):
                yy = y + 116 + k * 48
                key = text_surface(self._button(0, action), 24, (255, 255, 255))
                kw = max(40, key.get_width() + 18)
                gfx.rect(screen, (34, 32, 56), (x + 146 - kw, yy, kw, 34), border_radius=6)
                gfx.rect(screen, colour, (x + 146 - kw, yy, kw, 34), 2, border_radius=6)
                gfx.blit(screen, key, (x + 146 - kw + (kw - key.get_width()) / 2, yy + 17 - key.get_height() / 2))
                name = text_surface(word, 28, colour)
                gfx.blit(screen, name, (x + 164, yy + 17 - name.get_height() / 2))
                line = text_surface(does, 22, (225, 225, 238))
                gfx.blit(screen, line, (x + 322, yy + 17 - line.get_height() / 2))
            for k, (words, colour) in enumerate((
                    ("IT IS READY FOR A POUNCE, AND ONE BREAKS YOUR CHAIN.  USE ANY OTHER MOVE", READY),
                    (f"A PERFECT CATCH IS THERE: x{HUNT_PERFECT_POINTS} POINTS, AND THE ONLY WAY PAST CHAIN x{HUNT_CHAIN_PLAIN}", WHITE))):
                yy = y + 382 + k * 36
                if k:
                    self._bracket(screen, pygame.Rect(x + 98, yy - 13, 36, 26), WHITE, 4)
                else:
                    self._bang(screen, x + 116, yy, 'dash', False)
                line = text_surface(words, 23, colour)
                gfx.blit(screen, line, (x + 164, yy - line.get_height() / 2))
            foot = text_surface(f"{self._button(0, 'jump')}: JUMP     {self._button(0, 'holdback')}: TURN BACK     {self.pause_words()}", 22,
                                (170, 170, 195))
            gfx.blit(screen, foot, (WIDTH // 2 - foot.get_width() // 2, y + 440))
            go = text_surface(f"PRESS ANY MOVE TO BEGIN   {max(1, int(self.timer) + 1)}", 22, (255, 255, 255))
            gfx.blit(screen, go, (WIDTH // 2 - go.get_width() // 2, y + 466))

        def _draw_round_over(self, screen):
            word = outlined("TIME!", 110, (255, 255, 255))
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 200))

        def advice(self):
            """One thing that would have scored more, from how this round went."""
            rules = self.sim.rules
            made, b = hunt.ways_made(rules.catches), lambda action: self._button(0, action)
            if not rules.catches:
                return f"GET CLOSE UNTIL THE BRACKETS ARE ON ONE, THEN {b('dash')}"
            cost = rules.lost.most_common(1)
            if len(made) == 1:
                return "EVERY CATCH WAS THE SAME MOVE: THE CHAIN CLIMBS WHEN YOU CHANGE IT"
            if cost and cost[0][1] >= 6:            # what took most off the chain
                why, n = cost[0]
                return {'ready': f"POUNCES INTO A ! COST THE CHAIN {n} STEPS: USE ANY OTHER MOVE ON IT",
                        'miss': f"MISSES COST THE CHAIN {n} STEPS: WAIT FOR THE BRACKETS, AND FOR THE BOX TO FILL",
                        'shot': f"GUNFIRE COST THE CHAIN {n} STEPS: JUMP IT, OR VANISH FROM IT",
                        'away': f"RUNNERS WHO ESCAPED COST THE CHAIN {n} STEPS: TAKE THE ONE WITH THE ARROWS FIRST"}[why]
            missing = next((m for m in MOVES if not made.get(WAY_OF[m[0]])), None)
            if missing is not None:
                return f"NO CATCH BY {missing[1]} ({b(missing[2])}): ONE MORE WAY TO RAISE THE CHAIN"
            if rules.staggers >= 3:
                return f"SHOT {rules.staggers} TIMES: VANISH FROM A GUNNER, OR TAKE IT WHILE IT RELOADS"
            best = sum(c.clean == hunt.PERFECT for c in rules.catches)
            if best * 2 < len(rules.catches):
                done = {c.feat for c in rules.catches}
                left = next((f for f in (hunt.TWO, hunt.UNSEEN, hunt.NOW, hunt.SIGHTS, hunt.ESCAPE) if f not in done), None)
                return HOW[left] if left else f"{best} OF {len(rules.catches)} WERE PERFECT: GO WHERE THE WHITE IS"
            return "HALF OF THEM PERFECT: THE STREET IS YOURS"

        def _draw_match_over(self, screen):
            gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))
            rules = self.sim.rules
            points, n = rules.points, self.runners
            w, h, x, y = 980, 452, WIDTH // 2 - 490, 74
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 232), 14), (x, y))
            got, up = hunt.rank(points, n, self.level), hunt.next_rank(points, n, self.level)
            gfx.blit(screen, glow_circle(260, 120, (*RANK_RGB[got], 60)), (x + 20, y + 40))
            letter = outlined(got, 220 if len(got) == 1 else 160, RANK_RGB[got])
            gfx.blit(screen, letter, (x + 150 - letter.get_width() / 2, y + 170 - letter.get_height() / 2))
            word = text_surface("NEW BEST" if self.new_best else "RANK", 26, (255, 230, 120) if self.new_best else (190, 190, 215))
            gfx.blit(screen, word, (x + 150 - word.get_width() / 2, y + 24))
            total = text_surface(f"{points:,}", 78, (255, 235, 130))
            gfx.blit(screen, total, (x + 300, y + 24))
            best = hunt.best(self.stats, n, self.level) or 0
            line = (f"BEST {best:,}" + (f"   BEFORE {self.before:,}" if self.new_best and self.before else "")
                    + f"   PACK OF {n}, {self.level.upper()}")
            gfx.blit(screen, text_surface(line, 24, (200, 200, 222)), (x + 302, y + 98))
            for k, (label, value) in enumerate((("CAUGHT", len(rules.catches)),
                                                ("PERFECT", sum(c.clean == hunt.PERFECT for c in rules.catches)),
                                                ("BEST CHAIN", f"x{rules.best_chain}"), ("ESCAPED", rules.away))):
                xx = x + 302 + k * 158
                gfx.blit(screen, text_surface(str(value), 48, (255, 255, 255)), (xx, y + 136))
                gfx.blit(screen, text_surface(label, 22, (170, 170, 195)), (xx, y + 182))
            made = hunt.ways_made(rules.catches)
            most = max([1, *made.values()])
            for k, (move, name, _, colour, _) in enumerate(MOVES):
                way = WAY_OF[move]
                yy, count = y + 218 + k * 27, made.get(way, 0)
                gfx.blit(screen, text_surface(WAY_WORD[way], 22, colour), (x + 302, yy))
                gfx.rect(screen, (30, 30, 50), (x + 442, yy + 3, 170, 13), border_radius=5)
                if count:
                    gfx.rect(screen, colour, (x + 442, yy + 3, max(8, 170 * count / most), 13), border_radius=5)
                gfx.blit(screen, text_surface(str(count), 22, (235, 235, 245)), (x + 624, yy))
            for k, feat in enumerate(hunt.FEATS):       # ...and the PERFECT ones, by what was perfect
                yy, count = y + 218 + k * 27, sum(c.feat == feat for c in rules.catches)
                ink = WHITE if count else (120, 120, 145)
                gfx.blit(screen, text_surface(FEAT_WORD[feat], 22, ink), (x + 716, yy))
                gfx.blit(screen, text_surface(str(count), 22, ink), (x + 896, yy))
            goal = (f"{up[1] - points:,} MORE FOR RANK {up[0]}" if up is not None else "THE TOP RANK.  NOW BEAT YOURSELF")
            word = text_surface(goal, 28, RANK_RGB[up[0]] if up is not None else (255, 235, 130))
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, y + 368))
            word = text_surface(self.advice(), 22, (225, 225, 238))
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, y + 408))
            words = dict(self.RESULT_ITEMS)
            for key, rect, ok in self._result_items():
                self._draw_button(screen, rect, words[key], key == self.focus, ok)
            nav = self.nav_words()
            self._draw_strip([(nav['move'], "CHOOSE"), (nav['select'], "SELECT"), (nav['back'], "BACK")])

    return HuntGame


assert set(COLOUR) >= set(hunt.WAYS) and bots.LEVELS == tuple(DIFFICULTY)
