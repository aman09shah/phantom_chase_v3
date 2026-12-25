"""The HUNT's shell: you are the Phantom against one to three bot runners, for one timed round
(PLAY > HUNT).  The rules are phantom_chase/hunt.py's; this is versus's shell (versus_game.build)
with no lobby: the PLAY screen chose how many runners and how good, and a hunt starts at once.

It writes one thing to the save, the best hunt for its runner count and level (hunt.record_best),
and nothing of a run's: no coins, no high score, no distance.
"""

import random

import pygame

from phantom_chase import bots, hunt, prowl, versus, versus_game
from phantom_chase.render import alpha_rect, text_surface
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (DIFFICULTIES, DIFFICULTY, HUNT_CATCH_POINTS, HUNT_FAST_BONUS, HUNT_FAST_S,
                                  HUNT_ROUND_S, HUNT_RUNNERS, HUNT_RUNNERS_DEFAULT)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
INTRO_S = 6.0               # long enough to read the five moves; JUMP begins at once
TIME_UP_S = 1.6             # TIME! over the street as the clock ran out, before the result
SCORE_POP_S = 0.9           # a catch's points rise off where it was made this long
CATCH_HOLD_S = 0.09         # the street holds still this long on a catch
WARN_PX = 260               # a runner this near the right edge is about to get away
# Each move as the hunt's screen names it: its word, what it is on, its colour and what it does
MOVES = ((prowl.POUNCE, "POUNCE", 'dash', (255, 80, 120), "LUNGE: WHAT MAKES THE CATCH"),
         (prowl.SHOT, "SHOT", 'shoot', (255, 170, 60), "HOLD, LET GO TO FIRE: IT SLOWS WHO IT HITS"),
         (prowl.RAGE, "RAGE", 'breakthrough', (90, 130, 255), "FLAT OUT, THROUGH WALLS AND BLASTER BOLTS"),
         (prowl.DIVE, "DIVE", 'super', (120, 215, 255), "HOLD TO GO UNDER, LET GO TO COME UP INTO THEM"),
         (prowl.STEALTH, "STEALTH", 'stealth', (200, 120, 255), "THEY DO NOT RUN FROM WHAT THEY CANNOT SEE"))


def runners_of(settings):
    """How many bot runners the PLAY screen chose (HUNT_RUNNERS), from the settings."""
    n = settings.get('hunt_runners', HUNT_RUNNERS_DEFAULT)
    return n if n in HUNT_RUNNERS else HUNT_RUNNERS_DEFAULT


def level_of(settings):
    """How good they are: the PLAY screen's difficulty."""
    level = settings.get('difficulty', 'normal')
    return level if level in DIFFICULTIES else 'normal'


def scoring_words(level):
    """How a hunt scores, every figure from tuning.py."""
    return (f"{HUNT_CATCH_POINTS} A CATCH, UP TO +{HUNT_FAST_BONUS} FOR ONE INSIDE {HUNT_FAST_S:g} S"
            f"   x{DIFFICULTY[level]['score']:g} ON {level.upper()}")


def build_hunt(pa):
    """The HuntGame class, on *pa*: the game module (phantoms_assasin)."""
    VersusGame = versus_game.build(pa)

    class HuntGame(VersusGame):
        PAUSE_ITEMS = (('resume', "RESUME"), ('again', "HUNT AGAIN"), ('menu', "QUIT TO THE MENU"))
        RESULT_ITEMS = (('again', "HUNT AGAIN"), ('menu', "MENU"))

        def __init__(self):
            self._stale = None                      # keys down since a menu: not moves until let go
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
            seats = [pa.Seat(pa.Seat.PHANTOM)] + [pa.Seat(pa.Seat.RUNNER, {**versus_game.maxed_loadout(c), 'super': 0})     # no Reversal: you hunt
                                                  for c in versus_game.COLOURS[1:1 + self.runners]]
            self.sim.rules = hunt.HuntRules()
            self.sim.reset(seed=self.match_seed, seats=seats)
            self.sim.rules.open(self.sim)
            self._bots = {i: bots.make(pa.Seat.RUNNER, self.level, self.match_seed + i)
                          for i in range(1, len(seats))}
            self.points = 0
            self.new_best = False
            self._pops = []                         # (when, points, where) of each catch
            self._hold = 0.0                        # s left of the hold on a catch
            self.vs, self.timer = INTRO, INTRO_S
            self.paused = False
            self.sound.play_music('game')

        def pad_controls(self):
            """What each move is on, on a pad: {action: its controls, the one it is named by first}.
            The four a player can bind stay where they put them; DIVE has RB and STEALTH has Y (in a run
            a second SHOOT), or the next one free, so no control ever does two things."""
            bound = self.input.pad_bindings
            taken = {*bound.values(), *pa.pad.RESERVED}
            own = {'breakthrough': (pa.pad.BREAKTHROUGH,)}
            for action, wanted in (('super', ('rb', 'lb', 'dpad_down', 'rs', 'ls')),
                                   ('stealth', ('y', 'dpad_down', 'lb', 'rs', 'ls', 'back'))):
                own[action] = (next(c for c in wanted if c not in taken),)
                taken.add(own[action][0])
            for action in pa.ACTIONS:
                own[action] = (bound[action],) + tuple(c for c in pa.pad.PAD_EXTRAS[action] if c not in taken)
            return own

        def stealth_key(self):
            """STEALTH on the keyboard: DOWN, or the next key no move is bound to."""
            taken = {k for action in pa.ACTIONS for k in self.input.keys_for(action)}
            return next(k for k in (pygame.K_DOWN, pygame.K_s, pygame.K_e, pygame.K_r, pygame.K_c) if k not in taken)

        SIM_KEY = {**pa.DEFAULT_BINDINGS, 'breakthrough': pa.BREAKTHROUGH_KEY, 'super': pa.SUPER_KEY,
                   'stealth': prowl.STEALTH_KEY}

        def held_keys(self):
            """The sim's keys you hold, on the keyboard and every pad; the prompts follow the one used."""
            pressed = pygame.key.get_pressed()
            typed = self.input.device_keys(pressed, KEYBOARD)
            on_keys = {k for k in self.SIM_KEY.values() if typed[k]}
            if pressed[self.stealth_key()]:
                on_keys.add(prowl.STEALTH_KEY)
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
                None if people_only else self._bots[i](self.sim, seat) for i, seat in enumerate(self.sim.seats) if i]

        def _button(self, i, action):
            if self.lobby.devices[0] == KEYBOARD:
                return pa.key_label(self.stealth_key()).upper() if action == 'stealth' else super()._button(i, action)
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
                        and pygame.K_SPACE in held - self._stale:
                    self.timer = 0.0                # JUMP, pressed afresh: begin
                self._stale = held
            caught = len(self.sim.rules.catches)
            super().update(dt)
            rules = self.sim.rules
            for _, frames in rules.catches[caught:]:
                gained = round(hunt.catch_points(frames) * DIFFICULTY[self.level]['score'])
                e = self.sim.enemy
                self._pops.append((pygame.time.get_ticks() / 1000, gained, e.world_x, e.y - e.height - 40))
                self._hold = CATCH_HOLD_S
            self.points = hunt.score(rules.catches, self.level)

        def _advance_round(self, dt):
            if self.vs == ROUND_OVER:               # TIME!, then the result
                self.particles.update()
                self.timer -= dt
                if self.timer <= 0:
                    self.vs = MATCH_OVER
                    self.focus = self._result_items()[0][0]
                    self.sound.play_music('menu')
                return
            if self.vs == PLAYING and self._hold > 0:       # the catch lands
                self._hold -= dt
                self._latch()
                self.particles.update()
                return
            super()._advance_round(dt)

        def end_round(self):
            """The clock ran out: the score kept if it is the best for this many runners at this
            level, and the save written with it."""
            self.result = self.sim.rules.over
            self.points = hunt.score(self.sim.rules.catches, self.level)
            self.new_best = hunt.record_best(self.stats, self.runners, self.level, self.points)
            pa.Game._save(self, bank_coins=False)   # versus never saves; the hunt keeps its best
            for e in self.sim.phantoms():
                e.stunned = 0
            self.vs, self.timer = ROUND_OVER, TIME_UP_S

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

        # ---- drawing ---------------------------------------------------------------------
        TILE_W, TILE_H, TILE_GAP = 112, 50, 6

        def move_tiles(self):
            """Where each move's tile is, along the top left: {move: rect}."""
            return {m[0]: pygame.Rect(16 + i * (self.TILE_W + self.TILE_GAP), 12, self.TILE_W, self.TILE_H)
                    for i, m in enumerate(MOVES)}

        def _draw_moves(self, screen):
            """Your moves: each fills as it comes back and is lit once it is ready, its button under it."""
            e = self.sim.enemy
            for (move, word, action, colour, _), rect in zip(MOVES, self.move_tiles().values()):
                ready, share = e.prowl.ready(e, move), max(0.0, min(1.0, e.prowl.share(move)))
                pa.gfx.blit(screen, alpha_rect(rect.w, rect.h, (10, 10, 24, 200), 7), rect.topleft)
                dark = tuple(int(c * 0.42) for c in colour)
                if ready:
                    pa.gfx.rect(screen, colour, rect, border_radius=7)
                elif share > 0:
                    pa.gfx.rect(screen, dark, (rect.x, rect.y, max(8, int(rect.w * share)), rect.h), border_radius=7)
                pa.gfx.rect(screen, colour, rect, 2, border_radius=7)
                ink = (12, 10, 22) if ready else (225, 225, 238)
                name = text_surface(word, 24, ink)
                pa.gfx.blit(screen, name, (rect.centerx - name.get_width() // 2, rect.y + 7))
                key = text_surface(self._button(0, action), 18, ink)
                pa.gfx.blit(screen, key, (rect.centerx - key.get_width() // 2, rect.y + 29))

        def _draw_haunts(self, screen, cam_x, t):
            """On the street: who a pounce would reach, where a dive would come up, who is getting away."""
            sim, e = self.sim, self.sim.enemy
            if self.vs != PLAYING:
                return
            for seat in sim.runners:
                p = seat.player
                x, gap = p.world_x - cam_x, p.world_x - e.world_x
                if e.prowl.ready(e, prowl.POUNCE) and abs(p.y - e.y) < 60 and 0 < gap < e.prowl.pounce_reach(p.vx):
                    w, h, arm = p.width + 22, p.height + 18, 10
                    box = pygame.Rect(int(x - w / 2), int(p.y - p.height - 9), w, h)
                    for cx, dx in ((box.left, arm), (box.right, -arm)):
                        for cy, dy in ((box.top, arm), (box.bottom, -arm)):
                            pa.gfx.line(screen, (12, 10, 22), (cx, cy), (cx + dx, cy), 5)
                            pa.gfx.line(screen, (12, 10, 22), (cx, cy), (cx, cy + dy), 5)
                            pa.gfx.line(screen, MOVES[0][3], (cx, cy), (cx + dx, cy), 3)
                            pa.gfx.line(screen, MOVES[0][3], (cx, cy), (cx, cy + dy), 3)
                if WIDTH - WARN_PX < x < WIDTH + hunt.HUNT_AWAY_PX:
                    word = text_surface("GETTING AWAY", 22, (255, 230, 120))
                    at = min(WIDTH - word.get_width() - 14, int(x - word.get_width() / 2))
                    pa.gfx.blit(screen, alpha_rect(word.get_width() + 12, word.get_height() + 6, (10, 10, 24, 200), 5),
                                (at - 6, int(p.y) + 9))
                    pa.gfx.blit(screen, word, (at, int(p.y) + 12))
            if e.phase_shift_active and e.prowl.diving:
                on = any(e.prowl.comes_up_under(e, seat.player) for seat in sim.runners)
                w, h = pa.PHASE_ERUPT_STREET_WIDTH, pa.PHASE_ERUPT_HEIGHT
                x, y = int(e.world_x - cam_x), int(e.y)
                pa.gfx.blit(screen, alpha_rect(w, h, (*MOVES[3][3], 130 if on else 36)), (x - w // 2, y - h))
                pa.gfx.rect(screen, (255, 255, 255) if on else MOVES[3][3], (x - w // 2, y - h, w, h), 3 if on else 1)
            now = pygame.time.get_ticks() / 1000
            self._pops = [pop for pop in self._pops if now - pop[0] < SCORE_POP_S]
            for at, n, wx, y in self._pops:
                k = (now - at) / SCORE_POP_S
                plus = text_surface(f"+{n}", 38, (255, 230, 120))
                plus.set_alpha(int(255 * (1 - k * k)))
                pa.gfx.blit(screen, plus, (int(wx - cam_x - plus.get_width() / 2), int(y - 34 * k)))

        def tag_layout(self, cam_x):
            """No names over the bodies: there is one Phantom, and it is you.  Only who is slowed."""
            out = []
            for seat in self.sim.runners:
                if seat.snared:
                    p = seat.player
                    tag = text_surface("SLOWED", 20, (255, 210, 80))
                    out.append((tag, tag.get_rect(midbottom=(int(p.world_x - cam_x), int(p.y - p.height - 14)))))
            return out

        def _draw_hud(self, screen):
            rules = self.sim.rules
            self._draw_moves(screen)
            left = max(0, rules.round_frames - rules.frames) / 60
            clock = text_surface(f"{int(left // 60)}:{int(left % 60):02d}", 40,
                                 (255, 120, 120) if left < 10 else (240, 240, 255))
            caught = text_surface(f"{len(rules.catches)} CAUGHT", 26, (255, 140, 170))
            score = text_surface(f"{self.points:,} PTS", 26, (255, 230, 120))
            right = WIDTH - 28
            w = max(clock.get_width(), caught.get_width(), score.get_width()) + 28
            pa.gfx.blit(screen, alpha_rect(w, 110, (10, 10, 24, 170), 8), (right + 12 - w, 8))
            for surf, y in ((clock, 14), (caught, 56), (score, 84)):
                pa.gfx.blit(screen, surf, (right - surf.get_width(), y))

        def _draw_intro(self, screen):
            small, grey, n = self.PANEL_TEXT_PX, (225, 225, 238), self.runners
            b = self._button
            self._panel(screen, [
                ("YOU ARE THE PHANTOM", 48, (255, 80, 120)),
                (f"CATCH ALL YOU CAN IN {HUNT_ROUND_S:g} S.  A RUNNER WHO LEAVES THE SCREEN HAS GOT AWAY", small, grey),
                (f"{b(0, 'jump')} x2 JUMP     {b(0, 'holdback')} TURN BACK     WALLS, PITS AND SPIKES SLOW YOU", small, grey),
            ] + [(f"{self._button(0, action)}   {word}:  {does}", small, colour)
                 for _, word, action, colour, does in MOVES] + [
                ("EVERY CATCH BRINGS ALL YOUR MOVES BACK", small, (255, 255, 255)),
                (f"{max(1, int(self.timer) + 1)}", 40, (255, 255, 255)),
                (f"{b(0, 'jump')}: START NOW     {self.pause_words()}", small, (185, 185, 210)),
            ], top=96)

        def _draw_round_over(self, screen):
            word = text_surface("TIME!", 96, (255, 255, 255))
            pa.gfx.blit(screen, versus_game.alpha_rect(word.get_width() + 80, word.get_height() + 30,
                                                       (8, 8, 20, 200), 16),
                        (WIDTH // 2 - word.get_width() // 2 - 40, 185))
            pa.gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 200))

        def _match_lines(self):
            small, grey = self.PANEL_TEXT_PX, (225, 225, 238)
            catches = self.sim.rules.catches
            quickest = min((frames for _, frames in catches), default=None)
            best = hunt.best(self.stats, self.runners, self.level)
            n = self.runners
            lines = [("NEW BEST!" if self.new_best else "THE HUNT IS OVER", 56,
                      (255, 230, 120) if self.new_best else (255, 255, 255)),
                     (f"{len(catches)} CAUGHT   {self.points:,} PTS", 40, self.colour(0))]
            if quickest is not None:
                lines.append((f"QUICKEST CATCH: {quickest / 60:.1f} S     GOT AWAY: {self.sim.rules.away}", small, grey))
            lines += [(f"BEST WITH {n} RUNNER{'S' if n > 1 else ''} ON {self.level.upper()}: "
                       f"{(best or 0):,} PTS", 26, (255, 230, 120)),
                      (scoring_words(self.level), small, grey)]
            return lines

    return HuntGame
