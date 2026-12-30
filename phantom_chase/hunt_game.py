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

from phantom_chase import districts, hunt, versus, versus_game
from phantom_chase.hud import NEON_YELLOW, pip as hud_pip, pip_colour, socket as hud_socket
from phantom_chase.render import edge_glow, alpha_ellipse, alpha_rect, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (CATCH_STUN_FRAMES, COIN_CHAIN_FRAMES, DIFFICULTIES, HEARTBEAT_FAST_S, HEARTBEAT_SLOW_S, HELI_DRIFT_PX,
                                  HELI_SCREEN_X, HUD_HELI_MARGIN_PX, HUNT_AIM_FRAMES,
                                  HUNT_COINS, HUNT_RANKS, HUNT_RIFT_FRAMES, HUNT_RISE_FRAMES,
                                  PHASE_ERUPT_HEIGHT, PHASE_ERUPT_STREET_WIDTH, PROXIMITY_CLOSE_PX,
                                  PROXIMITY_GLOW_ALPHA, PROXIMITY_NEAR_PX, TENSION_FALL, TENSION_RISE)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
INTRO_W = 1000                          # the opening page's width, px
INTRO_S, INTRO_AGAIN_S = 40.0, 2.0      # the rules, to be read (any move begins the hunt); and once they have been
CAUGHT_S = 2.0                          # YOU CAUGHT IT, and then the result
SAY_S = 1.7
TALLIED = 5                             # causes named on a line of the card
CLEAR_SAID = 3                          # IT DASHED CLEAR is said this often a hunt: after that it is seen
HOLD_HIT, HOLD_CAUGHT = 5, 14           # frames the world holds as you take a pip, and the last one
WASH_RGB = (70, 46, 6)                  # light laid over the city, which it never dulls
WASH_FRAMES = 12                        # a catch gilds the screen for this long: red is for what you lose
CLAW_FRAMES = 16                        # your hands go through where it was for this long
SHATTER_FRAMES = 70                     # the droid comes apart over this long
PLUNGE_FRAMES = 10                      # going under the street in a PHASE SHIFT
TUMBLE_FRAMES = 30                      # a droid you caught goes over, once round, in this long, the hold with it
CUE_FRAMES = 27                         # a cue stays up at least this long
POP_FRAMES = 70                         # what just happened stays up this long
EDGE_PX = 90                            # how far in from each side a trick's light comes
INK, WHITE = (8, 8, 20), (255, 255, 255)
RED, CYAN, GOLD, VIOLET, BLUE, ICE = ((255, 60, 90), (90, 235, 255), (255, 225, 110), (190, 110, 255), (95, 130, 255),
                                       (150, 215, 255))
RANK_RGB = {'D': (170, 170, 195), 'C': (120, 220, 160), 'B': CYAN, 'A': GOLD, 'S': (255, 90, 160), 'S+': (255, 255, 255)}
TRICKS = {'stealth': ("STEALTH", VIOLET), 'rage': ("RAGE", BLUE), 'phase_shift': ("PHASE SHIFT", ICE)}      # each the colour your body turns
# what each trick does, said the first times you do it
TRICK_HOW = {'stealth': "IT CANNOT SEE YOU: RUN INTO IT", 'rage': "YOU RUN FASTER", 'phase_shift': "GET UNDER IT, THEN {} TO COME UP"}

# what took one of the droid's pips: as it is said, and on the card
TOOK = {'phantom': ("CAUGHT IT", "CAUGHT"), 'phantom_shot': ("SHOT IT", "SHOT"), 'spikes': ("SPIKES GOT IT", "SPIKES"),
        'cyber_gun': ("THE CYBER GUN GOT IT", "CYBER GUN"), 'bomb': ("A BOMB GOT IT", "BOMB"),
        'laser_gate': ("A LASER GATE GOT IT", "LASER GATE"), 'pit': ("IT FELL", "FALL")}
# what stunned you (hunt.STUNS): as it is said while it holds you, on the card, and what to do about it
STUNNED = {'perfect': ("ITS PERFECT DASH", "PERFECT DASH", "ITS DASH WAS READY. SHOOT FROM CLOSE BEHIND, OR USE A TRICK"),
           'shot': ("IT SHOT YOU", "ITS SHOT", "JUMP AS IT TAKES AIM"),
           'trap': ("ITS TRAP", "ITS TRAP", "JUMP OVER THE TRAP IT DROPS"),
           'gate': ("LASER GATE", "LASER GATE", "HOLD BACK ON A LASER GATE'S STRIP, OR DASH THROUGH IT"),
           'rubble': ("BULKHEAD RUBBLE", "RUBBLE", "DOUBLE JUMP THE RUBBLE WHERE IT BREAKS A BULKHEAD"),
           'spikes': ("SPIKES", "SPIKES", "JUMP THE SPIKES"),
           'downdraft': ("DOWNDRAFT", "DOWNDRAFT", "KEEP OUT OF A VENT IT HAS JUST RIDDEN"),
           'gun': ("THE CYBER GUN", "CYBER GUN", "THE DROID JUMPS THE CYBER GUN'S SHOT: JUMP IT TOO"),
           'bomb': ("A BOMB", "BOMB", "KEEP OUT OF A BOMB'S RING ON THE STREET"),
           'shield': ("ITS SHIELD", "SHIELD", "SHOOT ITS SHIELD OFF: CATCHING IT SETS IT OFF")}
UNTRIED = "RUNNING INTO IT IS NOT ENOUGH: DASH, SHOOT AND TRICK ARE YOURS TO PRESS"

# one of the city's guns comes in: its name, and what that is to you
CAME = {'gun': ("THE CYBER GUN", "IT SHOOTS AT THE DROID. JUMP WHAT MISSES"),
        'bomb': ("THE HELI BOMBER", "IT BOMBS THE DROID. KEEP OUT OF THE RINGS")}

# what the cue over the droid says to do (hunt.cue), after the button it is on; TRICK's is its trick's name
CUES = {'jump': ("JUMP ITS SHOT", RED), 'dash': ("DASH: CATCH IT", GOLD), 'shoot': ("SHOOT IT", GOLD)}

# (what charges() calls it, its name, the control it is on, its colour, what it does)
MOVES = (('dash', "DASH", 'dash', RED, "Lunge, and catch it"),
         ('shoot', "SHOOT", 'shoot', GOLD, "Best from close: it can jump it"),
         ('trick', "TRICK", 'super', VIOLET, "Stealth, rage, phase shift"))


def clear_of(you, plate):
    """How far down the screen *plate* goes so as not to cover *you*: over your head, or under your feet."""
    if not you.colliderect(plate):
        return plate.top
    return you.top - plate.h - 4 if you.top - plate.h - 4 >= 84 else you.bottom + 4


def level_of(settings):
    level = settings.get('difficulty', 'normal')
    return level if level in DIFFICULTIES else 'normal'


def tally(counts, names):
    """*counts* in words, the most first, as many as fit the card: "PERFECT DASH 3, LASER GATE 1"."""
    return ",  ".join(f"{names[k]} {n}" for k, n in counts.most_common(TALLIED) if n)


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
            self._coin_at, self._coin_step = -99, 0
            self.read = False                       # the rules have been read once this sitting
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
            self.sim.rules = hunt.HuntRules(self.level, self.match_seed, self.owned_abilities.get('skin') or 'cyan')
            self.sim.reset(seed=self.match_seed, seats=[pa.Seat(pa.Seat.PHANTOM), pa.Seat(pa.Seat.RUNNER, {})])
            self.sim.rules.open(self.sim)
            self._bots, self.new_best = {}, False
            self._says, self._pops, self._rings, self._wrecks = [], [], [], []
            self._tick = self._hold = self._district = 0
            self._trick_ran, self._trick_on = (None, 0), None
            self._wash = self._cleared = 0
            self._hurt = -99                        # the tick you last caught it: it tumbles from it
            self._lost = -99                        # the tick a pip of its last went
            self._stag, self._why = 0, None         # the longest left of the stun you are in, and what it was
            self._cue, self._cue_from = (-99, 'dash'), -99      # when a cue was last up, and which; and since when
            self._dive, self._feet = None, 0.0      # (tick, from how high): on your way under the street
            self._claws = []                        # (tick, y): where it was, clawed at
            self._beat = -99                        # the tick its heart last beat, in your ears
            self._past_best = False
            self.before, self.paid = hunt.best(self.stats, self.level), 0
            self.learning = hunt.learning(self.stats)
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
            self._wash = max(0, self._wash - 1)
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
                    self._say(*TRICKS[e.current_ability], 48, None if e.current_ability in self.shown else
                              TRICK_HOW[e.current_ability].format(self._button(0, 'super')))        # named as it begins, as the chase names one
                    self.shown.add(e.current_ability)
                self._trick_on = e.current_ability
                if e.stunned <= 0:
                    self._why = None
                self._news(self.sim.rules.events)
                self._hear()
                got = self.sim.rules.got(self.sim)
                if self.before is not None and got > self.before and not self._past_best and not self._says:
                    self._past_best = True
                    self._say(f"PAST YOUR BEST: {self.before:,} m", WHITE, 40)
                if getattr(self.sim, 'district', 0) != self._district:
                    self._enter(self.sim.district)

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
                        self.particles.emit(x, y - 28, 22, GOLD, speed=(4, 11), life=(12, 26), size=(3, 7))
                        self.particles.emit(x, y - 28, 10, WHITE, speed=(3, 8), life=(8, 16), size=(2, 4))
                        if by == 'phantom':
                            self._claws.append((self._tick, y))
                    self._pop('droid', y - 130, f"{TOOK.get(by, TOOK['phantom'])[0]}: {left} LEFT", GOLD if yours else VIOLET)
                elif what == hunt.HEAL:
                    self._pop('droid', y - 130, f"IT TOOK A HEAL: {left} LEFT", (120, 235, 150))
                elif what == hunt.SHIELD:
                    self._pop('droid', y - 130, "ITS SHIELD TOOK IT", CYAN)
                elif what == hunt.STUN:
                    self._why, self._stag = rest[0], self.sim.enemy.stunned
                    self._pops = [q for q in self._pops if q[1] != 'you']
                    self._rings.append((self._tick, x, y - 28, RED, 60))
                elif what == hunt.CLEAR and self._cleared < CLEAR_SAID:
                    self._cleared += 1
                    self._pop('droid', y - 130, "IT DASHED CLEAR", CYAN)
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
            off = 100 - p.height / 2 - 64
            gfx.blit(screen, turned, (p.world_x - cam_x + off * math.sin(a) - turned.get_width() / 2,
                                      mid - off * math.cos(a) - turned.get_height() / 2))
            p._draw_shots(screen, cam_x, p.world_x - cam_x)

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
            """The droid as its last pip went, cut into plates: [(plate, x, y, vx, vy, spin)],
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
            """Its last pip is gone: the hunt kept if it is the best at this level, and the save written."""
            sim, rules = self.sim, self.sim.rules
            p = sim.seats[1].player
            self.result, self.got, self.last = rules.over, rules.got(sim), p.last_hurt_by
            self.new_best = hunt.record(self.stats, self.level, self.got)
            self.paid = HUNT_COINS + rules.coins
            self.total_coins += self.paid
            pa.Game._save(self, bank_coins=False)   # versus never saves; the hunt keeps its best
            sim.enemy.stunned, self._why = 0, None
            self._says, self._pops = [], []
            self._wash = WASH_FRAMES
            self._rings.append((self._tick, p.world_x, p.y - 24, GOLD, 120))
            self._wrecks.append((self._tick, p.world_x, p.y, self._pieces(p)))
            self.particles.emit(p.world_x, p.y - 24, 30, WHITE, speed=(3, 11), life=(12, 30), size=(2, 6))
            self.vs, self.timer = ROUND_OVER, CAUGHT_S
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
            alpha, e.stealth_alpha = e.stealth_alpha, max(e.stealth_alpha, 80)     # unseen by it, not by you
            stunned = e.stunned
            if self._hold or sim.rules.since <= CATCH_STUN_FRAMES:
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
                    gfx.blit(screen, body, (p.world_x - cam_x - 64, p.y - 100))
                p.draw(screen, cam_x, t, blink=blinks)
            if self.vs == PLAYING and hunt.dash_lit(p) and not hunt.unseen(e) and not tumbling:
                self._draw_edge(screen, p, cam_x, CYAN)
            self._draw_wrecks(screen, cam_x)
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
            """The droid, coming apart: its plates thrown, falling, down on the street and gone."""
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
            if hunt.unseen(e) and self.vs == PLAYING:       # it has lost you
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
            action = {'jump': 'jump', 'dash': 'dash', 'shoot': 'shoot'}.get(move, 'super')
            said, colour = CUES[move] if move in CUES else self.move_word('trick', None, None)
            key, words = text_surface(self._button(0, action), 24, WHITE), text_surface(said, 26, colour)
            w = key.get_width() + words.get_width() + 34
            left, top = max(12, min(WIDTH - 12 - w, x - w / 2)), max(130, y - 34)
            you = pygame.Rect(int(e.world_x - self.camera.get_x()) - 40, int(e.y) - e.height - 26, 80, e.height + 30)
            top = clear_of(you, pygame.Rect(left, top, w, 34))
            gfx.blit(screen, alpha_rect(int(w), 34, (8, 8, 20, 220), 8), (left, top))
            gfx.rect(screen, colour, (left + 4, top + 4, key.get_width() + 12, 26), 2, border_radius=5)
            gfx.blit(screen, key, (left + 10, top + 17 - key.get_height() / 2))
            gfx.blit(screen, words, (left + key.get_width() + 26, top + 17 - words.get_height() / 2))

        def _draw_marks(self, screen, cam_x):
            e, p = self.sim.enemy, self.sim.seats[1].player
            self._rings = [r for r in self._rings if self._tick - r[0] < 18]
            for at, x, y, colour, size in self._rings:
                k = (self._tick - at) / 18
                gfx.circle(screen, colour, (int(x - cam_x), int(y)), int(14 + size * (1 - (1 - k) ** 3)),
                           max(1, int(7 * (1 - k))))
            self._pops = [q for q in self._pops if self._tick - q[0] < POP_FRAMES]
            for at, _, y, words, colour in self._pops:
                k = (self._tick - at) / POP_FRAMES
                self._plate(screen, p.world_x - cam_x, max(150, min(y, self._over(p) - 30) - 18 * min(1.0, k * 4)), words, 34, colour,
                            1.0 if k < 0.75 else (1 - k) / 0.25)
            if self._why and e.stunned > 0 and self.vs == PLAYING:      # what holds you, and for how long
                x, top = e.world_x - cam_x, max(150, e.y - e.height - 74)
                box = self._plate(screen, x, top, f"STUNNED: {STUNNED[self._why][0]}", 32, RED, 1.0)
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
                gfx.blit(screen, alpha_rect(rect.w, rect.h, (10, 10, 24, 215), 8), rect.topleft)
                if lit:
                    gfx.rect(screen, tuple(int(c * 0.92) for c in colour), rect, border_radius=8)
                elif share > 0:
                    gfx.rect(screen, tuple(int(c * (0.7 if on and e.buried else 0.4)) for c in colour),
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

        def _draw_goal(self, screen):
            """What you are after, always up: CATCH IT, the pips it has left, and how far it has got."""
            p, w, n = self.sim.seats[1].player, self.PIP_W, self.sim.seats[1].player.max_health
            head = text_surface("CATCH IT", 32, RED)
            far = text_surface(f"RAN {self.sim.rules.got(self.sim):,} m", 32, WHITE)
            pips = n * (w + self.PIP_GAP) - self.PIP_GAP
            wide = head.get_width() + pips + 160 + 48
            left = min((WIDTH - wide) / 2, HELI_SCREEN_X - HELI_DRIFT_PX - HUD_HELI_MARGIN_PX - wide)      # never over the Heli Bomber
            self.goal_at = pygame.Rect(left, 10, wide, self.PIP_H + 24)
            gfx.blit(screen, alpha_rect(int(wide), self.PIP_H + 24, (8, 8, 20, 190), 10), (left, 10))
            mid = 10 + (self.PIP_H + 24) / 2
            gfx.blit(screen, head, (left + 14, mid - head.get_height() / 2))
            at = left + 14 + head.get_width() + 14
            for i in range(n):
                box = pygame.Rect(at + i * (w + self.PIP_GAP), mid - self.PIP_H / 2, w, self.PIP_H)
                on = i < p.health
                gfx.blit(screen, hud_pip(w, self.PIP_H, pip_colour(p.health, n, self._tick / 60)) if on else hud_socket(w, self.PIP_H), box.topleft)
                if i == p.health and self._tick - self._lost < 14:
                    gfx.rect(screen, WHITE, box.inflate(6, 6), border_radius=4)
            gfx.blit(screen, far, (left + wide - 14 - far.get_width(), mid - far.get_height() / 2))

        def _draw_hud(self, screen):
            if self.vs == MATCH_OVER:
                return
            self._draw_moves(screen)
            if self.vs != INTRO:
                self._draw_goal(screen)
            self._says = [s for s in self._says if self._tick - s[0] < SAY_S * 60]
            for at, words, colour, px, under, _ in self._says:
                k = (self._tick - at) / (SAY_S * 60)
                size = int(px * (1 + 0.6 * max(0.0, 1 - k * 9)))
                alpha = 255 if k < 0.75 else 255 * (1 - k) / 0.25
                surf = outlined(words, size, colour, alpha=alpha)
                gfx.blit(screen, surf, (WIDTH / 2 - surf.get_width() / 2, 74 - (size - px) / 2))
                if under:
                    small = outlined(under, 30, (240, 240, 250), alpha=alpha)
                    gfx.blit(screen, small, (WIDTH / 2 - small.get_width() / 2, 80 + px))

        # ---- before and after ----------------------------------------------------------------------
        def rules_page(self):
            """The rules, in the chase's words: (heading, its colour, its lines)."""
            return ((f"CATCH IT {self.sim.rules.health} TIMES", GOLD,
                     ("Run or dash into it: it loses a pip.", "Shoot it: it loses a pip.", "Spikes, gates, pits, guns and bombs do too.",
                      "No pips left ends the hunt: be quick.")),
                    ("WHAT STUNS YOU", RED,
                     ("Its dash, ready while it is outlined.", "Its shot, and its trap.",
                      "Laser gates, spikes and rubble.", "The Cyber Gun and the Heli Bomber.")))

        def _draw_intro(self, screen):
            """The whole of it: it is the chase you know, and you are the other one."""
            w, h = INTRO_W, 470
            x, y = WIDTH // 2 - w // 2, 70
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 238), 14), (x, y))

            def centred(words, px, colour, yy, mid=WIDTH // 2):
                s = text_surface(words, px, colour)
                gfx.blit(screen, s, (mid - s.get_width() // 2, yy))
            centred("YOU ARE THE PHANTOM", 54, (255, 80, 120), y + 18)
            centred("The chase you know, with the same rules. This time you do the chasing.", 28, (235, 235, 245), y + 74)
            for k, (head, colour, lines) in enumerate(self.rules_page()):
                left = x + 30 + k * (w - 60) // 2
                gfx.rect(screen, (22, 22, 42), (left + 6, y + 118, (w - 60) // 2 - 12, 186), border_radius=10)
                gfx.rect(screen, colour, (left + 6, y + 118, (w - 60) // 2 - 12, 186), 2, border_radius=10)
                centred(head, 34, colour, y + 130, left + (w - 60) // 4)
                for j, line in enumerate(lines):
                    gfx.circle(screen, colour, (left + 30, y + 186 + j * 29), 4)
                    gfx.blit(screen, text_surface(line, 25, (228, 228, 240)), (left + 44, y + 174 + j * 29))
            wide = (w - 60) // len(MOVES)
            for k, (_, word, action, colour, does) in enumerate(MOVES):
                mid = x + 30 + k * wide + wide // 2
                key, name = text_surface(self._button(0, action), 24, WHITE), text_surface(word, 32, colour)
                kw = max(40, key.get_width() + 18)
                left = mid - (kw + 12 + name.get_width()) // 2
                gfx.rect(screen, (34, 32, 56), (left, y + 322, kw, 34), border_radius=6)
                gfx.rect(screen, colour, (left, y + 322, kw, 34), 2, border_radius=6)
                gfx.blit(screen, key, (left + (kw - key.get_width()) / 2, y + 339 - key.get_height() / 2))
                gfx.blit(screen, name, (left + kw + 12, y + 339 - name.get_height() / 2))
                centred(does, 23, (215, 215, 230), y + 364, mid)
            centred(f"You run by yourself.     {self._button(0, 'jump')}: JUMP     {self._button(0, 'holdback')}: HOLD BACK", 24, (215, 215, 230), y + 402)
            centred(f"PRESS ANY MOVE TO BEGIN   {max(1, math.ceil(self.timer))}          {self.pause_words()}", 22, (190, 190, 212), y + 436)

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

        def _draw_match_over(self, screen):
            gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))
            rules, got = self.sim.rules, self.got
            w, h = 900, 474
            x, y = WIDTH // 2 - w // 2, 66
            gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 232), 14), (x, y))
            letter = outlined(hunt.rank(got), 200, RANK_RGB[hunt.rank(got)])
            gfx.blit(screen, letter, (x + 140 - letter.get_width() / 2, y + 150 - letter.get_height() / 2))
            word = text_surface("NEW BEST" if self.new_best else "RANK", 28, GOLD if self.new_best else (190, 190, 215))
            gfx.blit(screen, word, (x + 140 - word.get_width() / 2, y + 24))
            gfx.blit(screen, text_surface("IT RAN", 28, (190, 190, 215)), (x + 290, y + 28))
            gfx.blit(screen, text_surface(f"{got:,} m", 84, GOLD), (x + 290, y + 54))
            best = f"BEST ON {self.level.upper()}: {hunt.best(self.stats, self.level):,} m"
            if self.new_best and self.before is not None:
                best += f"   (IT WAS {self.before:,} m)"
            gfx.blit(screen, text_surface(best, 26, (200, 200, 222)), (x + 290, y + 142))
            gfx.blit(screen, text_surface(f"{rules.frames // 60} SECONDS     +{self.paid} COINS", 26, (200, 200, 222)), (x + 290, y + 176))
            for k, (head, colour, words) in enumerate((
                    ("WHAT TOOK ITS PIPS", GOLD, tally(rules.took, {by: names[1] for by, names in TOOK.items()})),
                    ("WHAT STUNNED YOU", RED, tally(rules.stuns, {why: names[1] for why, names in STUNNED.items()}) or "NOTHING"))):
                gfx.blit(screen, text_surface(head, 26, colour), (x + 50, y + 236 + k * 62))
                gfx.blit(screen, text_surface(words, 26, WHITE), (x + 50, y + 264 + k * 62))
            tip = text_surface(self.advice(), 26, (225, 225, 238))
            gfx.blit(screen, tip, (WIDTH // 2 - tip.get_width() // 2, y + 382))
            up = hunt.next_rank(got)
            goal = f"CATCH IT WITHIN {up[1]:,} m FOR RANK {up[0]}" if up else "THE TOP RANK. NOW BEAT YOURSELF"
            word = text_surface(goal, 34, RANK_RGB[up[0]] if up else GOLD)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, y + 422))
            words = dict(self.RESULT_ITEMS)
            for key, rect, ok in self._result_items():
                self._draw_button(screen, rect, words[key], key == self.focus, ok)
            nav = self.nav_words()
            self._draw_strip([(nav['move'], "CHOOSE"), (nav['select'], "SELECT"), (nav['back'], "BACK")])

    return HuntGame


assert set(STUNNED) == set(hunt.STUNS)
assert set(RANK_RGB) == {name for _, name in HUNT_RANKS}
