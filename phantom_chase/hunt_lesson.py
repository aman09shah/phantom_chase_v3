"""LEARN THE PHANTOM: a hunt in which each move is met once, where it is the answer (PLAY > HUNT).

You run after the droid as in any hunt.  Something comes up, the world stops, the bars come in (cinema.py) and a
ghost of you does it, over and over, until you press the button; then it is yours to finish.  Nothing hurries you, and
nothing can be got wrong for good: a move that did not come off is set up again.  After the last one the bars shut,
and open on a real hunt with a few pips, no help but a hunt's own.

    BEATS       what is stopped for, in order: the button, the words, when, and what the ghost does
    LessonRules the street and the droid of it: a hunt's rules (hunt.HuntRules) with the droid led to where a beat
                needs it, its dash lit or spent as the beat says, and its pips given back
    build()     the game's shell: hunt_game's, with a beat in place of its rules page

It pays nothing and keeps no best: it is not a hunt.
"""

import math
from typing import NamedTuple

import pygame

from phantom_chase import cinema, hunt, hunt_game
from phantom_chase.render import text_surface
from phantom_chase.hunt_game import BODY_FEET
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import (GRAVITY, HUNT_AIM_FRAMES, HUNT_AMBUSH_AHEAD_PX, HUNT_DASH_REACH_PX, HUNT_POWER, HUNT_REVERSAL_SLOW_FRAMES,
                                  HUNT_SPLIT_PX, LESSON_HUNT_PIPS, LESSON_JUMP_FRAMES, LESSON_LEAD_PX, LESSON_LIMIT_FRAMES, LESSON_LOOK_FRAMES, LESSON_REST_FRAMES,
                                  LESSON_REVERSAL_FRAMES, LESSON_SHOT_PX, LESSON_WALL_PX, PLAYER_JUMP_POWER, REVERSAL_STRIKES, SUPER_CHARGE)

RED, CYAN, GOLD, WHITE = hunt_game.RED, hunt_game.CYAN, hunt_game.GOLD, hunt_game.WHITE
VIOLET, BLUE, ICE, ORANGE, PINK, REVERSAL_RGB = (hunt_game.VIOLET, hunt_game.BLUE, hunt_game.ICE, hunt_game.ORANGE, hunt_game.PINK,
                                                 hunt_game.REVERSAL_RGB)
PLAYING, ROUND_OVER, MATCH_OVER = hunt_game.PLAYING, hunt_game.ROUND_OVER, hunt_game.MATCH_OVER
YOU_FEET = (150, 156)                   # your feet on a surface of your own (_you)...
YOU_STRIDES = 1.6                       # ...and how many strides a second you run at there
CUT_FRAMES = 22                         # the bars shut, or open, over this many...
TITLE_FRAMES = 84                       # ...and between the two this is read: YOU ARE THE PHANTOM
RESUME_FRAMES = 34                      # the world comes back to speed over this many as you press


class Beat(NamedTuple):
    """One stop.  Beats of the same *step* are one move: all of it is set up again if it does not come off."""
    step: str
    press: str                  # the move whose button it waits for
    verb: str
    does: str                   # what it does, in four words or so
    colour: tuple
    gap: int = 0                # the droid is this far ahead of you
    lit: bool = False           # its dash is ready
    told: str = ''              # what is happening, on the top bar


BEATS = (
    Beat('jump', 'jump', "JUMP", "HOLD IT TO GO HIGHER", WHITE, 560),
    Beat('dash', 'dash', "DASH", "INTO THE DROID", RED, 135),
    Beat('shoot', 'shoot', "SHOOT", "FROM CLOSE BEHIND", GOLD, 112),
    Beat('its shot', 'jump', "JUMP", "OVER ITS SHOT", WHITE, 165, told="IT SHOOTS BACK"),
    Beat('stealth', 'stealth', "STEALTH", "IT CANNOT SEE YOU", VIOLET, 250, True, "IT GLOWS: ITS DASH IS READY"),
    Beat('stealth', 'dash', "DASH", "WHILE IT IS BLIND", RED, 130, True),
    Beat('rage', 'rage', "RAGE", "RUN IT DOWN", BLUE, 430, told="IT IS GETTING AWAY"),
    Beat('phase', 'phase_shift', "PHASE SHIFT", "UNDER THE STREET", ICE, 300),
    Beat('phase', 'phase_shift', "COME UP", "RIGHT UNDER IT", ICE),
    Beat('ambush', 'ambush', "AMBUSH", "COME AT IT FROM AHEAD", ORANGE, 300),
    Beat('split', 'split', "SPLIT", "A SECOND YOU", PINK, 300),
    Beat('reversal', 'dash', "DASH", "GET AWAY FROM IT", RED, 180, told="ITS REVERSAL: NOW IT HUNTS YOU"),
)
STEPS = tuple(dict.fromkeys(b.step for b in BEATS))
HUNT = 'hunt'                           # what comes after them


class LessonRules(hunt.HuntRules):
    """A hunt's rules on a plain street, with the droid led."""
    street, plain = {}, True            # SimCore._new_world: nothing in it but the road and coins

    def __init__(self, seed=0):
        super().__init__('easy', seed)
        self.lead = None                # the gap behind the droid you are being brought to, or None: you run as you run
        self.lit = False                # its dash is ready, or it has none
        self.fights = False             # it may shoot, or turn on you

    def before(self, sim):
        super().before(sim)
        p, e = sim.seats[1].player, sim.enemy
        self.calm = 0 if self.fights else 2         # it does not hit back
        p.can_dash, p.can_trap = self.lit, False
        if self.lit:
            p.dash_cooldown = 0
        self.bot._ambushed = 0                      # nor get out of an AMBUSH's way
        if not self.fights:
            sim.seats[1].super_charge = 0
        if self.lead is not None and e.active and e.stunned <= 0:
            off = p.world_x - self.lead - e.world_x     # you at its pace, and to your place: the street goes by at the droid's
            e.world_x += p.vx - e.vx + max(-LESSON_LEAD_PX, min(LESSON_LEAD_PX, off * 0.08))

    def after(self, sim, events):
        super().after(sim, events)
        p = sim.seats[1].player
        self.health = p.health = p.max_health
        self.over = None

    def _bring_city(self, sim, p):
        return None


class LastHunt(hunt.HuntRules):
    """The hunt it ends on: a few pips, on the easy droid."""
    def __init__(self, seed=0):
        super().__init__('easy', seed)

    def open(self, sim):
        super().open(sim)
        p = sim.seats[1].player
        self.health = p.health = p.max_health = LESSON_HUNT_PIPS


def build(pa):
    """The HuntLesson class, on *pa*: the game module (phantoms_assasin)."""
    HuntGame, gfx = hunt_game.build_hunt(pa), pa.gfx

    class HuntLesson(HuntGame):
        RESULT_ITEMS = (('hunt', "HUNT"), ('again', "LEARN AGAIN"), ('menu', "MAIN MENU"))

        def __init__(self):
            self.at = 0                             # which of BEATS is next; len(BEATS): the last hunt
            super().__init__()
            self.level = 'easy'

        # ---- the street of it ------------------------------------------------------------------
        @property
        def step(self):
            return BEATS[self.at].step if self.at < len(BEATS) else HUNT

        @property
        def lesson(self):
            """Still being shown moves: the last hunt has begun if not."""
            return self.at < len(BEATS)

        def start_match(self):
            self.at = 0
            super().start_match()

        def start_round(self):
            self.read = True
            super().start_round()                   # its own state, and a hunt's street...
            rules = LessonRules if self.lesson else LastHunt
            self.sim.rules = rules(self.match_seed)
            self.sim.reset(seed=self.match_seed, seats=[pa.Seat(pa.Seat.PHANTOM), pa.Seat(pa.Seat.RUNNER, {})])
            self.sim.rules.open(self.sim)           # ...and this one's
            self.learning, self.before = not self.lesson, None
            self.vs = PLAYING
            self.held = None                        # frames the world has been stopped for the beat, or None: it runs
            self._bars = 0.0                        # how far in they are, 0 to 1
            self._out = None                        # the beat they are going out on
            self._cut = CUT_FRAMES + TITLE_FRAMES   # frames until the bars have opened on this street
            self._shutting = 0                      # frames until they have shut on it
            self._since = 0                         # frames since the last beat was pressed, or its step set up
            self._wall = None
            self._photo = None                      # the street as it stopped
            self._carried = 0                       # a jump asked for is held for you this long: a tap clears what it is for
            self._down = set()                      # the keys down as the world stopped: not its answer
            if self.lesson:
                self._set_up()

        def _set_up(self):
            """The step the beat is of, from its beginning: everything back, and the droid led to its place."""
            self.at = next(k for k, b in enumerate(BEATS) if b.step == self.step)
            sim, beat = self.sim, BEATS[self.at]
            e, rules = sim.enemy, sim.rules
            e.cool, e.power = dict.fromkeys(e.cool, 0), HUNT_POWER
            e.pounce_cooldown = e.fireball_cooldown = 0
            e.kept = {}
            if e.current_ability:                   # the last move's is over: a RAGE ran on into the next one's street
                e._end_ability()
            sim.echo = None
            rules.lead, rules.lit, rules.fights = beat.gap, beat.lit, False
            self._since, self._acting, self._asked, self._carried = 0, False, True, 0
            if beat.step == 'jump' and (self._wall is None or self._wall.x < e.world_x):
                self._wall = pa.Obstacle(e.world_x + LESSON_WALL_PX, pa.GROUND_Y, 'barrier', rng=pa._NoPhase)
                sim.world.obstacles.append(self._wall)

        def next_step(self):
            """On to the next move, or the hunt it all ends in."""
            self.at = next((k for k, b in enumerate(BEATS) if k > self.at and b.step != self.step), len(BEATS))
            if self.lesson:
                self._set_up()
            else:
                self._shutting = CUT_FRAMES

        # ---- when, and whether it came off ---------------------------------------------------------
        def _due(self):
            """The moment for the beat: what it is the answer to is there, now."""
            beat, e, p = BEATS[self.at], self.sim.enemy, self.sim.seats[1].player
            gap = p.world_x - e.world_x
            if e.stunned > 0 or not e.active or e.gone:
                return False
            if beat.verb == "COME UP":
                return e.buried and not hunt.rising(e) and hunt.under(e, p, 14)
            if beat.press == 'jump':
                if self.step == 'jump':
                    return e.on_ground and 0 < self._wall.x - e.world_x < LESSON_SHOT_PX
                return e.on_ground and any(b.active and 0 < b.x - e.world_x < LESSON_SHOT_PX for b in p.fireballs)
            if self.step == 'reversal':
                return e.fleeing > 0 and not self._slow
            return (p.invincible <= 0 and p.on_ground and e.on_ground and hunt.ready(e, beat.press) and abs(e.y - p.y) < 4
                    and (gap < beat.gap + 14 if self._acting else self._since > LESSON_REST_FRAMES and abs(gap - beat.gap) < 14))

        def _came_off(self):
            """The step is done: what it was for has happened."""
            e, events = self.sim.enemy, self.sim.rules.events
            if self.step == 'jump':
                return e.world_x > self._wall.x + self._wall.width
            if self.step == 'its shot':
                return self._acting and e.on_ground and not any(b.active and b.x > e.world_x - 40 for b in self.sim.seats[1].player.fireballs)
            if self.step == 'reversal':
                return self._acting and e.fleeing <= 0
            return any(what == hunt.HIT for what, *_ in events)

        def _stopped(self):
            """The jump was short: you are up against the wall."""
            e = self.sim.enemy
            return self.step == 'jump' and e.on_ground and self._wall.x > e.world_x

        def _last_beat(self):
            return self.at + 1 >= len(BEATS) or BEATS[self.at + 1].step != self.step

        # ---- each frame -------------------------------------------------------------------------
        def seat_keys(self, people_only=False):
            """Until a move has been met its button does nothing; and on the way to the next stop, none does: a leap at the
            wrong moment was past what it was for before it could be shown."""
            me, droid = super().seat_keys(people_only)
            if self.lesson:
                met = ('jump', 'holdback', *(b.press for b in BEATS[:self.at])) if self._acting else ()
                may = {self.SIM_KEY[m] for m in met}
                me = pa.ActionKeys(k for k in self.SIM_KEY.values()
                                   if me[k] and k in may or k == self.SIM_KEY['jump'] and self._since < self._carried)
            return [me, droid]

        def _advance_round(self, dt):
            if self._cut > 0:                       # opening on it: the street waits
                self._cut -= 1
                return
            if self._shutting > 0:
                self._shutting -= 1
                if not self._shutting:
                    self.start_round()
                return
            if self.held is not None:
                self._wait()
                return
            self._bars = max(0.0, self._bars - 1 / cinema.OUT_FRAMES)
            super()._advance_round(dt)
            if self.vs != PLAYING or not self.lesson or self._hold:
                return
            self._since += 1
            if not self._asked and self._came_off():
                if self.step == 'reversal':         # got away from, however it ended
                    self.sim.enemy.stunned, self._why = 0, None
                self.next_step()
            elif self._acting and self._since > (LESSON_REST_FRAMES if self._stopped() else LESSON_LIMIT_FRAMES) and self.sim.enemy.fleeing <= 0:
                self._set_up()                      # it did not come off: again
            elif self._asked and self._due():
                self.held, self._out, self._photo = 0, BEATS[self.at], None
                self._down = self.held_keys()
            elif self.step in ('its shot', 'reversal') and not self._acting:
                self._provoke()

        def _provoke(self):
            """The droid, near enough, does what the beat is about: shoots, or turns on you."""
            rules, seat, e = self.sim.rules, self.sim.seats[1], self.sim.enemy
            p = seat.player
            if self._since < LESSON_REST_FRAMES or p.invincible > 0 or abs(p.world_x - e.world_x - BEATS[self.at].gap) > 14:
                return
            rules.fights = True
            if self.step == 'reversal':
                seat.super_charge = SUPER_CHARGE
            elif not rules.bot._aim and p.shot_ready and not p.fireballs:
                rules.bot._aim = HUNT_AIM_FRAMES + 1

        def _wait(self):
            """The world is stopped: for the one button, however long it takes."""
            self.held += 1
            self._bars = min(1.0, self._bars + 1 / cinema.IN_FRAMES)
            beat, down = BEATS[self.at], self.held_keys()
            key = self.SIM_KEY[beat.press]
            self._down &= down
            if self.held < LESSON_LOOK_FRAMES or key not in down or key in self._down:
                return
            seat, rules = self.sim.seats[0], self.sim.rules
            seat.keys = None                        # pressed afresh, whatever was down as it stopped
            self._latched = [pa.ActionKeys([key]), None]
            self._stale = None
            self.held, self._acting, self._since = None, True, 0
            self._asked, self._carried = not self._last_beat(), LESSON_JUMP_FRAMES if beat.press == 'jump' else 0
            self._slow, self._beats = min(RESUME_FRAMES, HUNT_REVERSAL_SLOW_FRAMES), 0.0
            rules.lead = None
            if self.step == 'reversal':
                left = min(self.sim.enemy.fleeing, LESSON_REVERSAL_FRAMES)
                self.sim.enemy.fleeing = self.sim.seats[1].hunt = self.sim.seats[1].player.hunting = left
            if self._asked:
                self.at += 1
                rules.lead = BEATS[self.at].gap or None
            self.sound.play('click')

        # ---- its menus and its end ---------------------------------------------------------------
        @property
        def PAUSE_ITEMS(self):
            skip = (('skip', "SKIP THIS MOVE"),) if self.lesson else ()
            return (('resume', "RESUME"), *skip, ('again', "START AGAIN"), ('moves', "MOVE LIST"), ('settings', "SETTINGS"), ('menu', "MAIN MENU"))

        def _pause_pick(self, what):
            if what == 'skip':
                self.paused = False
                if self.held is not None:
                    self.held = None
                self.next_step()
                return
            super()._pause_pick(what)

        def pause_caption(self):
            return f"LEARN THE PHANTOM   {STEPS.index(self.step) + 1} OF {len(STEPS) + 1}" if self.lesson else "LEARN THE PHANTOM   THE LAST HUNT"

        def end_round(self):
            """Caught: nothing is kept or paid, for it was not a hunt."""
            kept = self.total_coins, dict(self.stats), self._save
            self._save = lambda *a, **k: None
            try:
                super().end_round()
            finally:
                self.total_coins, self._save = kept[0], kept[2]
                self.stats.clear()
                self.stats.update(kept[1])
            self.paid, self.new_best, self._pour = 0, False, None

        def _result_pick(self, what):
            if what == 'hunt':
                self.handoff = 'hunt'
                return
            super()._result_pick(what)

        def _result_items(self):
            w, gap = 290, 20
            left = WIDTH // 2 - (len(self.RESULT_ITEMS) * (w + gap) - gap) // 2
            return [(key, pygame.Rect(left + i * (w + gap), 500, w, 56), True) for i, (key, _) in enumerate(self.RESULT_ITEMS)]

        # ---- what is said in a hunt is not said in a lesson -------------------------------------------
        def _say(self, *args, **kwargs):
            if not self.lesson:
                super()._say(*args, **kwargs)

        def _pop(self, *args):
            if not self.lesson:
                super()._pop(*args)

        def _draw_ready(self, *args):
            if not self.lesson:
                super()._draw_ready(*args)

        def _draw_hud(self, screen):
            if not self.lesson:
                super()._draw_hud(screen)

        # ---- the picture ------------------------------------------------------------------------
        def _draw_round(self, screen):
            size = pygame.Surface.get_size(screen)
            if self.held is None or self._photo is None or pygame.Surface.get_size(self._photo) != size:
                super()._draw_round(screen)
                self._photo = None if self.held is None else screen.copy()
            else:
                pygame.Surface.blit(screen, self._photo, (0, 0))        # the world is stopped: all of it
            if self.paused:
                return
            if self.held is not None and self._bars > 0.5:
                self._draw_demo(screen)
            if self._bars > 0:
                beat = self._out
                cinema.push_in(screen, self._bars, *self._framed(), pa.GROUND_Y + 2)
                cinema.bars(screen, self._bars)
                cinema.told(screen, beat.told, beat.colour if beat.colour != RED else REVERSAL_RGB, self._bars)
                cinema.ask(pa, screen, self._key_tokens(beat.press), beat.verb, beat.does, beat.colour, self._bars, self.held or 0)
            self._draw_cut(screen)

        def _framed(self):
            """From where to where on the screen the stop is about: you, and what the move is for."""
            e, p, cam_x = self.sim.enemy, self.sim.seats[1].player, self.camera.get_x()
            at = [e.world_x - cam_x, p.world_x - cam_x]
            if self._out.step == 'jump':
                at[1] = self._wall.x - cam_x + 180
            elif self._out.step == 'ambush':
                at[1] += HUNT_AMBUSH_AHEAD_PX
            elif self._out.step == 'reversal':
                at[1] = at[0] + 330
            return max(0, min(at)), min(WIDTH, max(at))

        def _draw_cut(self, screen):
            """One street to the next: the bars meet, a few words, and they open."""
            if self._shutting:
                cinema.shut(screen, 1 - self._shutting / CUT_FRAMES)
            elif self._cut:
                cinema.shut(screen, self._cut / CUT_FRAMES)
                k = (CUT_FRAMES + TITLE_FRAMES - self._cut) / TITLE_FRAMES
                if k < 1:
                    self._draw_title(screen, k)

        def _draw_title(self, screen, k):
            p = self.sim.seats[1].player
            alpha = int(255 * min(1.0, k * 5, (1 - k) * 5))
            first = self.lesson
            word = text_surface("YOU ARE THE PHANTOM" if first else f"CATCH IT {LESSON_HUNT_PIPS} TIMES", 72, RED if first else GOLD).copy()
            word.set_alpha(alpha)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, HEIGHT // 2 - 78))
            you, it = self._you(), self._body(p, standing=True)
            run = 18 * k
            for body, x, feet in ((you, WIDTH // 2 - 70 - YOU_FEET[0] + run, YOU_FEET[1]), (it, WIDTH // 2 + 90 - BODY_FEET[0] + run / 2, BODY_FEET[1])):
                body.set_alpha(alpha)
                gfx.blit(screen, body, (x, HEIGHT // 2 + 120 - feet))

        # ---- the ghost --------------------------------------------------------------------------
        def _you(self, facing=1):
            """You, on a surface of your own: feet at YOU_FEET."""
            e = self.sim.enemy
            body = gfx.surface((2 * YOU_FEET[0], YOU_FEET[1] + 40), pygame.SRCALPHA)
            names = ('world_x', 'y', 'facing', 'glide', 'stealth_alpha', 'stunned', 'pouncing', 'fleeing', 'ability_timer', 'phase_shift_active',
                     'telegraph', 'invincible')
            was = {n: getattr(e, n) for n in names if hasattr(e, n)}
            e.world_x, e.y, e.facing, e.glide, e.stealth_alpha, e.stunned, e.phase_shift_active = *map(float, YOU_FEET), facing, None, 255, 0, False
            e.shown_running = YOU_STRIDES
            try:
                e.draw(body, 0, self._tick / 60)
            finally:
                e.shown_running = None
                for n, v in was.items():
                    setattr(e, n, v)
            return body

        def _ghost(self, screen, x, feet, alpha=170, tint=None, facing=1):
            body = self._you(facing)
            if tint is not None:
                shape = gfx.wrap(pygame.mask.from_surface(body, 60).to_surface(setcolor=(*tint, 90), unsetcolor=(0, 0, 0, 0)))
                gfx.blit(body, shape, (0, 0))
            body.set_alpha(int(alpha))
            gfx.blit(screen, body, (round(x - YOU_FEET[0]), round(feet - YOU_FEET[1])))

        def _draw_demo(self, screen):
            """What the button does: a ghost of you doing it, in the street as it stands, over and over."""
            beat, sim, cam_x = self._out, self.sim, self.camera.get_x()
            e, p = sim.enemy, sim.seats[1].player
            f = self.held % cinema.DEMO_FRAMES
            k = min(1.0, f / (cinema.DEMO_FRAMES * 0.72))       # ...and a rest at the end of each
            fade = 1.0 if f < cinema.DEMO_FRAMES - 12 else (cinema.DEMO_FRAMES - f) / 12
            you, feet, it, top = e.world_x - cam_x, e.y, p.world_x - cam_x, p.y - p.height / 2
            args = screen, you, feet, it, top, cinema.ease(k), k, fade
            body = pygame.Rect(int(it - 38), int(p.y - p.drawn_h - 6), 76, p.drawn_h + 10)
            if self.step == 'jump':
                w = self._wall
                body = pygame.Rect(int(w.x - cam_x - w.width / 2), int(w.y - w.height), w.width, w.height)
            elif self.step == 'its shot':
                bolt = next((b for b in p.fireballs if b.active), None)
                body = pygame.Rect(int((bolt.x if bolt else p.world_x) - cam_x) - 18, int(bolt.y if bolt else top) - 18, 36, 36)
            cinema.corners(screen, body, beat.colour, self.held)
            getattr(self, '_show_' + {"COME UP": 'rise', "JUMP": 'jump'}.get(beat.verb, 'flee' if self.step == 'reversal' else beat.press))(*args)

        def _burst(self, screen, x, y, k, colour):
            """What it was for: it landed."""
            if k > 0:
                gfx.circle(screen, colour, (round(x), round(y)), round(20 + 46 * k), max(1, round(8 * (1 - k))))

        def _show_jump(self, screen, you, feet, it, top, s, k, fade):
            over = LESSON_SHOT_PX + 150 if self.step == 'jump' else 0
            n = -2 * PLAYER_JUMP_POWER / GRAVITY    # frames a held jump is in the air
            at = [(you + over * i / 14, feet + PLAYER_JUMP_POWER * (n * i / 14) + GRAVITY * (n * i / 14) ** 2 / 2) for i in range(15)]
            for x, y in at[1:-1]:
                gfx.circle(screen, WHITE, (round(x), round(y - 30)), 3)
            i = n * k
            if self.step != 'jump':                 # and the shot goes by under it
                gfx.circle(screen, GOLD, (round(you + LESSON_SHOT_PX * (1 - 2.2 * k)), round(top)), 9)
            self._ghost(screen, you + over * k, feet + PLAYER_JUMP_POWER * i + GRAVITY * i * i / 2, 190 * fade)

        def _show_dash(self, screen, you, feet, it, top, s, k, fade):
            x = you + (it - 26 - you) * min(1.0, s * 1.5)
            for i in range(5):
                gfx.line(screen, RED, (max(you, x - 80 - 14 * (i % 3)), feet - 46 + 10 * i), (max(you, x - 24), feet - 46 + 10 * i), 3)
            self._ghost(screen, x, feet, 200 * fade)
            self._burst(screen, it, top, max(0.0, s * 3 - 2) * (fade == 1), GOLD)

        def _show_shoot(self, screen, you, feet, it, top, s, k, fade):
            x = you + 24 + (it - you - 24) * min(1.0, s * 1.5)
            for i in range(4):
                gfx.circle(screen, RED, (round(max(you + 24, x - 16 * i)), round(feet - 34)), 9 - 2 * i)
            self._burst(screen, it, top, max(0.0, s * 3 - 2) * (fade == 1), GOLD)

        def _show_stealth(self, screen, you, feet, it, top, s, k, fade):
            """You go, and it does not know where."""
            self._ghost(screen, you + (it - 90 - you) * s, feet, (200 - 130 * min(1.0, 3 * k)) * fade, VIOLET)
            if k > 0.3:
                word = text_surface("?", 54, VIOLET)
                gfx.blit(screen, word, (round(it - word.get_width() / 2), round(top - 88 + 4 * math.sin(self.held / 6))))

        def _show_rage(self, screen, you, feet, it, top, s, k, fade):
            x = you + (it - 30 - you) * s
            for i in range(3):
                self._ghost(screen, max(you, x - 34 * (i + 1)), feet, (90 - 26 * i) * fade, BLUE)
            self._ghost(screen, x, feet, 210 * fade, BLUE)
            self._burst(screen, it, top, max(0.0, s * 4 - 3) * (fade == 1), GOLD)

        def _show_phase_shift(self, screen, you, feet, it, top, s, k, fade):
            """Down, along under the street, and up under it."""
            down, along, up = min(1.0, k * 4), max(0.0, min(1.0, (k - 0.25) * 2.2)), max(0.0, (k - 0.75) * 4)
            x = you + (it - you) * cinema.ease(along)
            gfx.set_clip(screen, pygame.Rect(0, 0, WIDTH, round(feet)))
            self._ghost(screen, x, feet + 80 * (down if up <= 0 else 1 - up), 210 * fade, ICE)
            gfx.set_clip(screen, None)
            if down >= 1 and up <= 0:
                gfx.blit(screen, pa.alpha_ellipse(120, 26, (*ICE, 170)), (round(x - 60), round(feet - 13)))
            self._burst(screen, it, top, (up if up < 1 else 0) * (fade == 1), GOLD)

        def _show_rise(self, screen, you, feet, it, top, s, k, fade):
            up = min(1.0, s * 1.4)
            gfx.set_clip(screen, pygame.Rect(0, 0, WIDTH, round(feet)))
            self._ghost(screen, it, feet + 80 - 110 * up, 210 * fade, ICE)
            gfx.set_clip(screen, None)
            self._burst(screen, it, top, max(0.0, s * 3 - 2) * (fade == 1), GOLD)

        def _show_ambush(self, screen, you, feet, it, top, s, k, fade):
            """Gone from behind it, there in front of it, and at it."""
            ahead = min(WIDTH - 60, it + HUNT_AMBUSH_AHEAD_PX)
            if k < 0.3:
                self._ghost(screen, you, feet, 210 * (1 - k / 0.3) * fade, ORANGE)
                gfx.circle(screen, ORANGE, (round(ahead), round(feet - 30)), round(90 - 200 * k), 4)
            else:
                u = (k - 0.3) / 0.7
                self._ghost(screen, ahead + (it + 28 - ahead) * u, feet, 210 * fade, ORANGE, facing=-1)
                self._burst(screen, it, top, max(0.0, u * 6 - 5) * (fade == 1), GOLD)

        def _show_split(self, screen, you, feet, it, top, s, k, fade):
            """One of you stays, and another is at its heels."""
            x = you + (it - HUNT_SPLIT_PX - you) * min(1.0, 2 * s)
            self._ghost(screen, x + (HUNT_SPLIT_PX - 28) * max(0.0, 2 * s - 1), feet, 220 * fade, PINK)
            self._burst(screen, it, top, max(0.0, s * 4 - 3) * (fade == 1), GOLD)

        def _show_flee(self, screen, you, feet, it, top, s, k, fade):
            """On, and away from it."""
            x = you + (WIDTH + 60 - you) * s
            for i in range(5):
                gfx.line(screen, RED, (max(you, x - 80 - 14 * (i % 3)), feet - 46 + 10 * i), (max(you, x - 24), feet - 46 + 10 * i), 3)
            self._ghost(screen, x, feet, 200 * fade)

        # ---- the end ----------------------------------------------------------------------------
        def _draw_match_over(self, screen):
            gfx.blit(screen, pa.dim_overlay(200), (0, 0))
            word = pa.MenuSystem.row_text("YOU KNOW THE PHANTOM", 64, GOLD)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 190))
            moves = hunt_game.MOVES
            left = WIDTH // 2 - (len(moves) * 118 - 18) // 2
            for i, (move, _, colour, _) in enumerate(moves):       # each on its button, once more
                x = left + 118 * i + 50
                hunt_game.hud.blit_centred(screen, hunt_game.hud.badge(move, 56, colour, True), (x, 330))
                self._draw_key(screen, move, pygame.Rect(x - 50, 372, 100, 32), 32)
            on_pad, family, names = self.lobby.devices[0] != hunt_game.KEYBOARD, self.input.pad_family(), dict(self.RESULT_ITEMS)
            for key, rect, _ in self._result_items():
                hint = {'hunt': pa.pad.label('a', family) if on_pad else "ENTER", 'menu': pa.pad.label('b', family) if on_pad else "ESC"}.get(key, "")
                self._draw_card_action(rect, names[key], hint, self.ROW_ACCENT, key == self.focus)

    return HuntLesson


assert LESSON_SHOT_PX < HUNT_DASH_REACH_PX and REVERSAL_STRIKES > 1
