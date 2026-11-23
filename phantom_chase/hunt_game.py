"""The HUNT's shell: you are the Phantom against one to three bot runners, for one timed round
(PLAY > HUNT).  The rules are phantom_chase/hunt.py's; this is versus's shell (versus_game.build)
with no lobby: the PLAY screen chose how many runners and how good, and a hunt starts at once.

It writes one thing to the save, the best hunt for its runner count and level (hunt.record_best),
and nothing of a run's: no coins, no high score, no distance.
"""

import random

import pygame

from phantom_chase import bots, hunt, versus, versus_game
from phantom_chase.render import text_surface
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (DIFFICULTIES, DIFFICULTY, HUNT_CATCH_POINTS, HUNT_FAST_BONUS, HUNT_FAST_S,
                                  HUNT_ROUND_S, HUNT_RUNNERS, HUNT_RUNNERS_DEFAULT)

KEYBOARD, Bot = versus_game.KEYBOARD, versus_game.Bot
INTRO, PLAYING, ROUND_OVER, MATCH_OVER = (versus_game.INTRO, versus_game.PLAYING, versus_game.ROUND_OVER,
                                          versus_game.MATCH_OVER)
TIME_UP_S = 1.6             # TIME! over the street as the clock ran out, before the result
SCORE_POP_S = 0.9           # a catch's points rise off the score this long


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
        SHOW_CLOCK = False                          # its own: the clock, the catches and the score
        SHOW_POINTS = False                         # versus's points mean nothing on your own
        CARD_H = 86
        PAUSE_ITEMS = (('resume', "RESUME"), ('again', "HUNT AGAIN"), ('menu', "QUIT TO THE MENU"))
        RESULT_ITEMS = (('again', "HUNT AGAIN"), ('menu', "MENU"))

        def __init__(self):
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
            seats = [pa.Seat(pa.Seat.PHANTOM)] + [pa.Seat(pa.Seat.RUNNER, versus_game.maxed_loadout(c))
                                                  for c in versus_game.COLOURS[1:1 + self.runners]]
            self.sim.rules = hunt.HuntRules()
            self.sim.reset(seed=self.match_seed, seats=seats)
            self._bots = {i: bots.make(pa.Seat.RUNNER, self.level, self.match_seed + i)
                          for i in range(1, len(seats))}
            self.points = 0
            self.new_best = False
            self._pops = []                         # (when, points) of each catch, rising off the score
            self.vs, self.timer = INTRO, versus_game.INTRO_S
            self.paused = False
            self.sound.play_music('game')

        def seat_keys(self, people_only=False):
            """You steer the Phantom on any device; the bots run."""
            me = pa.merged_keys(self.input.game_keys(pygame.key.get_pressed()), pa.ActionKeys(self.eye_keys(0)))
            return [me] + [None if people_only else self._bots[i](self.sim, seat)
                           for i, seat in enumerate(self.sim.seats) if i]

        def update(self, dt):
            # the prompts name the buttons of whatever you last touched
            pad_id = next(iter(self.input.joysticks), None)
            self.lobby.devices[0] = pad_id if self.input.last_device == 'pad' and pad_id is not None else KEYBOARD
            caught = len(self.sim.rules.catches)
            super().update(dt)
            rules = self.sim.rules
            for _, frames in rules.catches[caught:]:
                gained = round(hunt.catch_points(frames) * DIFFICULTY[self.level]['score'])
                self._pops.append((pygame.time.get_ticks() / 1000, gained))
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
        def _draw_hud(self, screen):
            super()._draw_hud(screen)
            rules = self.sim.rules
            left = max(0, rules.round_frames - rules.frames) / 60
            clock = text_surface(f"{int(left // 60)}:{int(left % 60):02d}", 40,
                                 (255, 120, 120) if left < 10 else (240, 240, 255))
            right = WIDTH - 24
            pa.gfx.blit(screen, clock, (right - clock.get_width(), 10))
            caught = text_surface(f"CAUGHT {len(rules.catches)}", 22, (255, 140, 170))
            pa.gfx.blit(screen, caught, (right - caught.get_width(), 56))
            score = text_surface(f"{self.points:,} PTS", 26, (255, 230, 120))
            pa.gfx.blit(screen, score, (right - score.get_width(), 82))
            now = pygame.time.get_ticks() / 1000
            self._pops = [(at, n) for at, n in self._pops if now - at < SCORE_POP_S]
            for at, n in self._pops:
                k = (now - at) / SCORE_POP_S
                plus = text_surface(f"+{n}", 26, (255, 230, 120))
                plus.set_alpha(int(255 * (1 - k)))
                pa.gfx.blit(screen, plus, (right - score.get_width() - plus.get_width() - 10, 82 - int(22 * k)))

        def _draw_intro(self, screen):
            small, grey = self.PANEL_TEXT_PX, (225, 225, 238)
            n = self.runners
            self._panel(screen, [
                ("THE HUNT", 30, (200, 200, 230)),
                ("YOU ARE THE PHANTOM", 52, self.colour(0)),
                (f"CATCH ALL YOU CAN IN {HUNT_ROUND_S:g} S: {n} {self.level.upper()} BOT "
                 f"RUNNER{'S' if n > 1 else ''}, EACH BACK AFTER A CATCH", small, grey),
                (self.phantom_controls(0), small, grey),
                (self.phantom_tricks(0), small, grey),
                (scoring_words(self.level), small, grey),
                (f"{max(1, int(self.timer) + 1)}", 44, (255, 255, 255)),
                (self.pause_words(), small, (185, 185, 210)),
            ], top=130)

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
                lines.append((f"QUICKEST CATCH: {quickest / 60:.1f} S", small, grey))
            lines += [(f"BEST WITH {n} RUNNER{'S' if n > 1 else ''} ON {self.level.upper()}: "
                       f"{(best or 0):,} PTS", 26, (255, 230, 120)),
                      (scoring_words(self.level), small, grey)]
            return lines

    return HuntGame
