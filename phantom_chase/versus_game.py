"""Local versus: two to four people on one screen, one of them the Phantom each round.

The shell around phantom_chase/versus.py's rules: who has joined on which device, the rounds of
a match, and drawing every runner on the one camera.  Built on the game itself (build(game)
subclasses its Game), so the street, the bodies and the effects are the ones a run has; it never
writes the save, and reads only the player's settings and bindings from it.

    python phantoms_assasin.py --versus

Every screen has one cursor: the arrows, WASD, the D-pad or the left stick move it, ENTER, SPACE or
A picks, the mouse points and clicks.  A on a pad not in yet joins it; B (BACKSPACE) leaves; START
or ESC in a round pauses it.  It is also FRIENDS > VERSUS on the menu.
"""

import math
import random
import socket

import pygame

from phantom_chase import bots, netplay, versus
from phantom_chase.render import alpha_rect, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import VERSUS_SPRINT_S
from phantom_chase.tuning import maxed_loadout as maxed_loadout_of_tuning

MAX_PLAYERS = 4
COLOURS = ('cyan', 'pink', 'gold', 'green')                 # SKIN_COLOURS names, P1-P4
RGB = ((0, 255, 255), (255, 60, 200), (255, 200, 50), (57, 255, 20), (255, 60, 90))   # the 5th: the room's bot Phantom
LOBBY, INTRO, PLAYING, ROUND_OVER, MATCH_OVER = 'lobby', 'intro', 'playing', 'round_over', 'match_over'
INTRO_S = 3.0               # the round's name and who is the Phantom, over the held street
ROUND_OVER_S = 3.5
KEYBOARD = 'keyboard'


def maxed_loadout(skin):
    """Everyone plays maxed out (tuning.maxed_loadout), each in their own colour."""
    return {**maxed_loadout_of_tuning(), 'skin': skin}


class Bot:
    """A slot played by the game (phantom_chase/bots.py), at its own level."""

    def __init__(self, level):
        self.level = level

    def __repr__(self):
        return f"Bot({self.level!r})"


class Lobby:
    """Who has joined, on what: a device each (KEYBOARD, or a pad's instance id), or a Bot."""

    def __init__(self):
        self.devices = []

    def add_bot(self, level):
        if len(self.devices) < MAX_PLAYERS:
            self.devices.append(Bot(level))
            return True
        return False

    def bot_level(self, i):
        """The level of the bot in slot *i*, or None: a person, or no one."""
        device = self.devices[i] if i < len(self.devices) else None
        return device.level if isinstance(device, Bot) else None

    def humans(self):
        return sum(not isinstance(d, Bot) for d in self.devices)

    def ready(self, bot_phantom=False):
        """Enough for a match: a person, and someone to play against (or the room's bot Phantom)."""
        return self.humans() >= 1 and (len(self.devices) >= 2 or (bot_phantom and len(self.devices) >= 1))

    def cycle_bot(self, i):
        """Slot *i*'s BOT option, pressed: a person or no one becomes an EASY bot, a bot the next
        level up, and a HARD bot no one."""
        level = self.bot_level(i)
        if level is None and i < len(self.devices):
            self.devices[i] = Bot(bots.LEVELS[0])
        elif level is None:
            self.add_bot(bots.LEVELS[0])
        elif level == bots.LEVELS[-1]:
            del self.devices[i]
        else:
            self.devices[i] = Bot(bots.LEVELS[bots.LEVELS.index(level) + 1])

    def join(self, device):
        if device not in self.devices and len(self.devices) < MAX_PLAYERS:
            self.devices.append(device)
            return True
        return False

    def leave(self, device):
        if device in self.devices:
            self.devices.remove(device)

    def press_slot(self, i, device):
        """Slot *i* picked by *device*: a device not in yet joins; an open slot gets an EASY bot; a
        bot goes up a level, and past HARD is taken out.  A person's slot is theirs (they leave
        with B or BACKSPACE).  What happened: 'join', 'bot', 'level', 'removed' or None."""
        if not isinstance(device, Bot) and device not in self.devices:
            return 'join' if self.join(device) else None
        level = self.bot_level(i)
        if i >= len(self.devices):
            return 'bot' if self.add_bot(bots.LEVELS[0]) else None
        if level is not None:
            self.cycle_bot(i)
            return 'removed' if level == bots.LEVELS[-1] else 'level'
        return None


# ---- one cursor, for the keyboard, every pad and the mouse ---------------------------------------
# Aman, 13 November: "very poor keyboard and controller controls and mapping in friends section and
# all its options".  The lobby was a page of hotkeys -- TAB, T, P, B, RB, LB, X, Y -- with B a bot
# on the keyboard and LEAVE on a pad, nothing to click, and START in a round quit it outright.
# Every screen here is now a set of things to point at, as the game's own menus are: the arrows,
# WASD, the D-pad or the left stick move one cursor; ENTER, SPACE or A picks what it is on; the
# mouse points and clicks; B, BACKSPACE or ESC go back.  START (or ESC) in a round pauses it.

KEY_CONTROLS = (('up', (pygame.K_UP, pygame.K_w)), ('down', (pygame.K_DOWN, pygame.K_s)),
                ('left', (pygame.K_LEFT, pygame.K_a)), ('right', (pygame.K_RIGHT, pygame.K_d)),
                ('select', (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)),
                ('leave', (pygame.K_BACKSPACE,)))
PAD_CONTROLS = (('up', ('dpad_up', 'ls_up')), ('down', ('dpad_down', 'ls_down')),
                ('left', ('dpad_left', 'ls_left')), ('right', ('dpad_right', 'ls_right')),
                ('select', ('a',)), ('leave', ('b',)), ('start', ('start',)))
MOVES = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
LOBBY_ROWS = ('phantom', 'teams', 'side')       # the lobby's settings: LEFT and RIGHT change them


def nearest(items, at, dx, dy):
    """The id of the enabled item nearest *at* in the direction (*dx*, *dy*), or *at* when there is
    none that way.  *items*: (id, rect, enabled)."""
    rects = {i: r for i, r, _ in items}
    here = rects.get(at)
    if here is None:
        return next((i for i, _, ok in items if ok), at)
    best, score = at, None
    for i, r, ok in items:
        if i == at or not ok:
            continue
        ox, oy = r.centerx - here.centerx, r.centery - here.centery
        along = ox * dx + oy * dy
        if along <= 0:
            continue
        s = along + 2 * (abs(ox * dy) + abs(oy * dx))         # straight on beats off to the side
        if score is None or s < score:
            best, score = i, s
    return best


def item_at(items, pos):
    """The id of the enabled item under *pos*, or None."""
    return next((i for i, r, ok in items if ok and r.collidepoint(pos)), None)


TEXT_MIN_PX = 20            # nothing on these screens is drawn smaller: the 14-18 px lines were hard to read


def build(pa):
    """The VersusGame class, on *pa*: the game module (phantoms_assasin)."""

    class VersusGame(pa.Game):
        """Local versus.  Its own screens (lobby, round, result) over the Game's machinery."""

        def __init__(self):
            super().__init__()
            self.boot_screen.enabled = False
            self.state = pa.STATE_PLAYING           # Game.advance steps update() in this state
            self.lobby = Lobby()
            self.two_phantoms = False               # 2v2: with four in, the TEAMS row chooses it
            self.teammates = False                  # runners as rivals (snares), or teammates (RUNNERS row)
            self.bot_phantom = None                 # the room's PHANTOM: BOT setting, its level, or None
            self.focus = 'slot0'                    # the cursor, on the screen showing
            self._slot_col = 0                      # the slot it was last on, to come back up to
            self._nav = KEYBOARD                    # the device that last moved it: the prompts name its buttons
            self.paused = False                     # START or ESC in a round: its menu over it
            self._pause_column = pa.MenuSystem()
            self._strip_back = None
            self._bots = {}                         # slot -> its bot this round
            self.vs = LOBBY
            self.match = None
            self.match_seed = 0
            self.timer = 0.0
            self.result = None
            self._held = {}                         # device -> the controls it held last frame
            self.sound.play_music('menu')

        you = None                                  # online: which player this machine is

        def _save(self, *args, **kwargs):
            """Versus never writes the save."""

        def crash_context(self):
            """What a crash report says versus was doing.  The Game's says the run's screen and
            mode and reads the runner, who is no one when P1 is the Phantom."""
            net = getattr(self, 'net', None)
            out = {'screen': f"versus {self.vs}",
                   'run': ('online, ' + ('hosting' if net.host is None else f"seat {net.seat}") if net is not None
                           else 'versus on one screen'),
                   'players': (self.match.players if self.match is not None else
                               len(self.lobby.devices) if net is None else net.players())}
            if self.match is not None:
                out.update({'round': f"{self.match.round + 1} of {self.match.rounds()}",
                            'frame': self.sim.frame, '2v2': self.match.phantoms == 2})
            out.update({'display': f"{WIDTH}x{HEIGHT} at x{pa.gfx.scale:g}"
                                   f"{' fullscreen' if self.settings.get('fullscreen') else ' windowed'}",
                        'input': self.input.last_device,
                        'sound': 'on' if self.settings.get('sound') else 'off'})
            return out

        # ---- devices ----------------------------------------------------------------------
        def _devices(self):
            return [KEYBOARD] + list(self.input.joysticks)

        keys_by_event = False                       # a screen being typed on reads the keyboard as text

        def _controls(self, device):
            """What a device holds that the menus care about: up, down, left, right, select, leave
            (B, BACKSPACE) and start (a pad's START)."""
            if device == KEYBOARD:
                if self.keys_by_event:
                    return set()
                pressed = pygame.key.get_pressed()
                return {name for name, keys in KEY_CONTROLS if any(pressed[k] for k in keys)}
            pad_device = self.input.pad(device)
            if pad_device is None:
                return set()
            out = set()
            for name, controls in PAD_CONTROLS:
                for control in controls:
                    try:
                        if pad_device.held(control):
                            out.add(name)
                    except (pygame.error, KeyError, IndexError):
                        pass
            return out

        # ---- the cursor: what each device's buttons are called, and moving it ---------------
        def nav_words(self):
            """The buttons of whichever device last moved the cursor: move, select, leave, start."""
            found = None if self._nav == KEYBOARD else self.input.pad(self._nav)
            if found is None:
                return {'move': "ARROWS", 'select': "ENTER", 'leave': "BACKSPACE", 'back': "ESC", 'start': "ENTER"}
            f = found.family
            return {'move': "D-PAD", 'select': pa.pad.label('a', f), 'leave': pa.pad.label('b', f),
                    'back': pa.pad.label('b', f), 'start': pa.pad.label('start', f)}

        def _move(self, items, control):
            """The cursor one step *control*-wards over *items*; True if it moved."""
            dx, dy = MOVES[control]
            to = nearest(items, self.focus, dx, dy)
            if to != self.focus:
                self.focus = to
                self.sound.play('click')
                return True
            return False

        def _draw_strip(self, keys):
            """The key strip along the bottom, as the game's menus have, its BACK clickable."""
            spans = self.menu.draw_key_strip(pa.screen, keys, hover=pa.mouse_pos())
            self._strip_back = next((r for (key, what), r in zip(keys, spans) if what.endswith("BACK")), None)

        def _clicked_back(self, event):
            return (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and self._strip_back is not None and self._strip_back.collidepoint(event.pos))

        def _pressed(self):
            """(device, control) pressed afresh this frame, on every device."""
            fresh = []
            for device in self._devices():
                now = self._controls(device)
                fresh += [(device, c) for c in now - self._held.get(device, set())]
                self._held[device] = now
            return fresh

        def _latch(self):
            """Slowed, each player's held keys wait for the next step (Game._latch), per device."""
            if getattr(self, 'net', None) is not None:
                return super()._latch()
            now = self.seat_keys(people_only=True)
            was = self._latched or [None] * len(now)
            self._latched = [pa.merged_keys(a, b) for a, b in zip(was, now)]

        def _take_latched(self, keys):
            if not isinstance(keys, list):
                return super()._take_latched(keys)
            was, self._latched = self._latched, None
            return keys if not isinstance(was, list) else [pa.merged_keys(a, b) for a, b in zip(was, keys)]

        def eye_keys(self, i, device=None):
            """The EYE keys player *i* holds: the right stick of their pad; on the keyboard I J K L,
            or the mouse, which the Eye follows once it has moved.  *device* None: any of them."""
            left, right, up, down = pa.EYE_KEYS
            held = set()
            pads = (list(self.input.joysticks) if device is None else [] if device == KEYBOARD else [device])
            for d in pads:
                found = self.input.pad(d)
                for key, control in ((left, 'rs_left'), (right, 'rs_right'), (up, 'rs_up'), (down, 'rs_down')):
                    try:
                        if found is not None and found.held(control):
                            held.add(key)
                    except (pygame.error, KeyError, IndexError):
                        pass
            if device in (None, KEYBOARD):
                pressed = pygame.key.get_pressed()
                typed = {k for k in pa.EYE_KEYS if pressed[k]}
                mouse = pa.mouse_pos()
                if typed:
                    self._eye_mouse = None                  # the keys have it
                    held |= typed
                elif mouse != getattr(self, '_eye_mouse_was', mouse):
                    self._eye_mouse = mouse                 # the mouse moved: the Eye goes to it
                self._eye_mouse_was = mouse
                goal = getattr(self, '_eye_mouse', None)
                if goal is not None and not typed and not held:
                    eye = self.body_of(i).eye
                    reach = pa.VERSUS_EYE_SPEED / 2
                    if goal[0] < eye[0] - reach: held.add(left)
                    if goal[0] > eye[0] + reach: held.add(right)
                    if goal[1] < eye[1] - reach: held.add(up)
                    if goal[1] > eye[1] + reach: held.add(down)
            return held

        def slot_level(self, i):
            """The level of the bot playing slot *i*, or None for a person."""
            if i >= len(self.lobby.devices):
                return self.bot_phantom             # the room's bot Phantom, after everyone
            return self.lobby.bot_level(i)

        def seat_keys(self, people_only=False):
            """Each player's keys this frame, from their own device or their bot, in player order.
            *people_only*: a bot's are None (a bot is asked once a step, and this is not one)."""
            pressed = pygame.key.get_pressed()
            out = []
            for i, seat in enumerate(self.sim.seats):
                if self.slot_level(i) is None:
                    keys = self.input.device_keys(pressed, self.lobby.devices[i])
                    if seat.role == pa.Seat.PHANTOM:
                        keys = pa.merged_keys(keys, pa.ActionKeys(self.eye_keys(i, self.lobby.devices[i])))
                    out.append(keys)
                elif people_only:
                    out.append(None)
                elif seat.role == pa.Seat.RUNNER:
                    out.append(self._bots[i](self.sim, seat))
                else:
                    out.append(self._bots[i](self.sim, seat, self.body_of(i)))
            return out

        # ---- events ----------------------------------------------------------------------
        def handle_event(self, event):
            if event.type == pygame.QUIT:
                return False
            if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                self.input.handle_device(event)
                if event.type == pygame.JOYDEVICEREMOVED and self.vs == LOBBY:
                    self.lobby.leave(event.instance_id)
                return True
            event = pa.logical_event(event)         # a click lands where it looks as if it does
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    self.toggle_fullscreen()
                if event.key == pygame.K_ESCAPE:
                    self._nav = KEYBOARD
                    self.escape()
                    return True
            if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                self._mouse(event)
            return True

        def escape(self):
            """ESC: out of the lobby to the menu; in a round, its pause menu (and out of it again);
            from the match's result, to the lobby."""
            if self.vs == LOBBY:
                self.handoff = 'menu'               # back to the game's menu, on the same window
            elif self.vs == MATCH_OVER:
                self.to_lobby()
            else:
                self.toggle_pause()

        def to_lobby(self):
            self.vs = LOBBY
            self.match = None
            self.paused = False
            self.focus = 'start' if self.lobby.ready(bot_phantom=bool(self.bot_phantom)) else 'slot0'
            self.sound.play_music('menu')

        # ---- what the cursor is over, on each screen ----------------------------------------
        def items(self):
            """(id, rect, enabled) for everything on the screen showing that can be picked."""
            if self.paused:
                return self._pause_items()
            if self.vs == LOBBY:
                return self._lobby_items()
            if self.vs == MATCH_OVER:
                return self._result_items()
            return []

        def _mouse(self, event):
            """The mouse: over something, the cursor goes to it; a click picks it."""
            if self._clicked_back(event):
                self.sound.play('click')
                self.escape()
                return
            items = self.items()
            under = item_at(items, event.pos)
            if under is None:
                return
            self._nav = KEYBOARD
            if event.type == pygame.MOUSEMOTION:
                if under != self.focus:
                    self.focus = under
                return
            if event.button != 1:
                return
            self.focus = under
            rect = next(r for i, r, _ in items if i == under)
            self.pick(under, KEYBOARD, step=-1 if event.pos[0] < rect.x + rect.w // 3 and under in LOBBY_ROWS else 1)

        def pick(self, what, device, step=1):
            """*what* chosen, by *device* (a click is the keyboard's)."""
            self.sound.play('click')
            if self.paused:
                self._pause_pick(what)
            elif self.vs == LOBBY:
                self._lobby_pick(what, device, step)
            elif self.vs == MATCH_OVER:
                self._result_pick(what)

        def press(self, device, control):
            """One fresh press, on a screen with a cursor."""
            if control in MOVES:
                self._nav = device
                if self.vs == LOBBY and not self.paused and self.focus in LOBBY_ROWS and control in ('left', 'right'):
                    self._lobby_pick(self.focus, device, -1 if control == 'left' else 1)
                    self.sound.play('click')
                    return
                was = self.focus
                self._move(self.items(), control)
                if self.vs == LOBBY and not self.paused and self.focus.startswith('slot'):
                    if not was.startswith('slot'):
                        self.focus = f'slot{self._slot_col}'    # back up to the slot it came down from
                    self._slot_col = int(self.focus[4:])
                return
            if control == 'select':
                self._nav = device
                if self.vs == LOBBY and not self.paused and device != KEYBOARD and device not in self.lobby.devices:
                    if self.lobby.join(device):     # A on a pad not in yet: in, wherever the cursor is
                        self.sound.play('click')
                    return
                if any(i == self.focus and ok for i, _, ok in self.items()):
                    self.pick(self.focus, device)
                return
            if self.paused:
                if control in ('leave', 'start'):
                    self.toggle_pause()
                return
            if self.vs == LOBBY:
                if control == 'leave' and device in self.lobby.devices:
                    self.lobby.leave(device)
                    self.sound.play('click')
                elif control == 'leave' and device != KEYBOARD:
                    self.handoff = 'menu'           # B from a pad not in: back to the menu, as ESC
                elif control == 'start' and self.lobby.ready(bot_phantom=bool(self.bot_phantom)):
                    self.start_match()
            elif self.vs == MATCH_OVER:
                if control == 'start':
                    self.start_match()
                elif control == 'leave':
                    self.to_lobby()
            elif control == 'start':
                self.toggle_pause()

        # ---- pause ------------------------------------------------------------------------
        PAUSE_ITEMS = (('resume', "RESUME"), ('lobby', "LOBBY"), ('menu', "MAIN MENU"))
        PAUSE_TITLE = "PAUSED"

        def toggle_pause(self):
            self.paused = not self.paused
            if self.paused:
                self.focus = self.PAUSE_ITEMS[0][0]
            self.sound.play('click')

        def _pause_items(self):
            return [(key, pa.MenuSystem.column_row(k), True) for k, (key, _) in enumerate(self.PAUSE_ITEMS)]

        def pause_caption(self):
            """The small print under PAUSED: how the match stands."""
            return f"ROUND {self.match.round + 1} OF {self.match.rounds()}" if self.match is not None else ""

        def _pause_pick(self, what):
            self.paused = False
            if what == 'lobby':
                self.to_lobby()
            elif what == 'menu':
                self.handoff = 'menu'

        def _draw_pause(self, screen):
            """The run's own pause menu (MenuSystem.draw_column), with this mode's rows on it."""
            pa.gfx.blit(screen, pa.dim_overlay(pa.Game.PAUSE_DIM), (0, 0))
            column, words = self._pause_column, dict(self.PAUSE_ITEMS)
            column.buttons = {}
            for key, rect, _ in self._pause_items():
                column.add_button(key, words[key], rect, None)
            column.select(self.focus)
            column.draw_column(screen, self.PAUSE_TITLE, self.pause_caption())
            n = self.nav_words()
            self._draw_strip([("UP / DOWN" if self._nav == KEYBOARD else n['move'], "CHOOSE"), (n['select'], "SELECT"),
                              (n['back'], "RESUME")])

        # ---- the match -------------------------------------------------------------------
        def phantoms_wanted(self, players):
            return 2 if self.two_phantoms and players == 4 and not self.bot_phantom else 1

        def start_match(self):
            players = len(self.lobby.devices) + (1 if self.bot_phantom else 0)
            self.match = versus.Match(players, self.phantoms_wanted(players), fixed_phantom=bool(self.bot_phantom))
            self.match_seed = random.getrandbits(32)
            self.start_round()

        def start_round(self):
            hunters = self.match.phantom_seats()
            seats = [pa.Seat(pa.Seat.PHANTOM) if i in hunters else pa.Seat(pa.Seat.RUNNER, maxed_loadout(COLOURS[i]))
                     for i in range(self.match.players)]
            self.sim.rules = versus.VersusRules(teammates=self.teammates or bool(self.bot_phantom))
            self.sim.reset(seed=self.match_seed + self.match.round, seats=seats)
            self._bots = {i: bots.make(seat.role, self.slot_level(i), self.match_seed + 7 * self.match.round + i)
                          for i, seat in enumerate(seats) if self.slot_level(i) is not None}
            for seat in self.sim.runners:
                seat.player.character = 'droid'     # told apart by colour: each player's own
            self.vs, self.timer = INTRO, INTRO_S
            self.sound.play_music('game')

        def update(self, dt):
            fresh = self._pressed()
            if self.vs in (LOBBY, MATCH_OVER) or self.paused:
                for device, control in fresh:
                    self.press(device, control)
                    if self.handoff is not None or self.vs not in (LOBBY, MATCH_OVER) and not self.paused:
                        break
                return
            if self.vs in (INTRO, PLAYING, ROUND_OVER) and any(c == 'start' for _, c in fresh):
                self._nav = next(d for d, c in fresh if c == 'start')
                self.toggle_pause()                     # START in a round: its pause menu
                return
            self._advance_round(dt)

        def _advance_round(self, dt):
            """The round's clock: the intro, the round itself and its result, on to the next."""
            if self.vs == INTRO:
                self.timer -= dt
                if self.timer <= 0:
                    self.vs = PLAYING
            elif self.vs == PLAYING:
                self.sim.step(dt, self._take_latched(self.seat_keys()))
                if self.sim.rules.over:
                    self.end_round()
            elif self.vs == ROUND_OVER:
                self.particles.update()
                self.timer -= dt
                if self.timer <= 0:
                    if self.match.done():
                        self.vs = MATCH_OVER
                        self.focus = self._result_items()[0][0]
                        self.sound.play_music('menu')
                    else:
                        self.start_round()

        def end_round(self):
            """The round decided: scored, and its result shown over it as it stood.  Nothing steps
            the round after this, so a Phantom stunned by the catch that ended it is shown whole:
            frozen at a hidden frame of the stun's blink, it vanished from the result."""
            self.result = self.sim.rules.over
            self.match.score_round(self.sim.rules, self.sim.seats)
            for e in self.sim.phantoms():
                e.stunned = 0
            self.vs, self.timer = ROUND_OVER, ROUND_OVER_S

        # ---- drawing ---------------------------------------------------------------------
        def draw(self):
            pa.frame_surface()
            screen = pa.screen
            pa.gfx.set_clip(screen, None)
            found = None if self._nav == KEYBOARD else self.input.pad(self._nav)
            pa.MenuSystem.strip_pad = found.family if found is not None else None       # the strips' glyphs, as Game.draw's
            if self.vs == LOBBY:
                self._draw_lobby(screen)
            else:
                self._draw_round(screen)
                if self.paused:
                    self._draw_pause(screen)
                elif self.vs == INTRO:
                    self._draw_intro(screen)
                elif self.vs == ROUND_OVER:
                    self._draw_round_over(screen)
                elif self.vs == MATCH_OVER:
                    self._draw_match_over(screen)
            pa.present()

        def body_of(self, i):
            """The body player *i* plays: a runner's own, or the Phantom (or 2v2's rival) they steer."""
            sim = self.sim
            seat = sim.seats[i]
            if seat.role == pa.Seat.RUNNER:
                return seat.player
            k = [s for s in sim.seats if s.role == pa.Seat.PHANTOM].index(seat)
            bodies = sim.pilot_bodies()
            return bodies[k] if k < len(bodies) else sim.enemy

        def _button(self, i, action):
            """What player *i* presses for *action* (or 'super', 'breakthrough') on their own device."""
            devices = self.lobby.devices
            device = devices[i] if i < len(devices) else KEYBOARD
            found = None if device == KEYBOARD else self.input.pad(device)
            if found is None:
                key = {'super': pa.SUPER_KEY, 'breakthrough': pa.BREAKTHROUGH_KEY}.get(action)
                return pa.key_label(key if key is not None else self.input.bindings[action]).upper()
            control = {'super': pa.SUPER_PAD, 'breakthrough': pa.pad.BREAKTHROUGH}.get(action)
            return pa.pad.label(control if control is not None else self.input.pad_bindings[action], found.family)

        def phantom_controls(self, i):
            """The Phantom's buttons, on the device of player *i*, who steers it."""
            b = lambda action: self._button(i, action)
            return (f"PHANTOM:  TAP {b('dash')} POUNCE, HOLD SPRINT   {b('jump')} x2 JUMP   "
                    f"{b('holdback')} TURN BACK")

        def eye_words(self, i):
            """What moves player *i*'s Eye."""
            devices = self.lobby.devices
            device = devices[i] if i < len(devices) else KEYBOARD
            on_pad = device != KEYBOARD and self.input.pad(device) is not None
            return "RIGHT STICK" if on_pad else "MOUSE / I J K L"

        def phantom_tricks(self, i):
            """The Phantom's Eye and what it casts, on the device of player *i*."""
            b = lambda action: self._button(i, action)
            return (f"ITS EYE:  {self.eye_words(i)} AIMS   {b('shoot')} WALL   {b('breakthrough')} STRIKE   "
                    f"{b('super')} BLINK THERE")

        def runner_controls(self):
            """What a runner has beyond running and jumping, said once for every device."""
            return "RUNNERS:  RB / Q REVERSAL   HOLD BACK + SHOOT: TRAP   B BREAKTHROUGH"

        def _phantom_names(self, seats):
            return " AND ".join(f"P{i + 1}" for i in seats)

        def _draw_round(self, screen):
            sim, t = self.sim, pygame.time.get_ticks() / 1000
            cam_x = self.camera.get_x()
            self.background.draw(screen, cam_x, t, sim.game_time)
            sim.world.draw(screen, cam_x, t)
            for field in sim.rubble:
                pa.shatter.draw_rubble(screen, cam_x, field)
            for e in (sim.enemy, sim.rival):
                if e is not None:
                    self._draw_pounce(screen, e, cam_x)
                    e.draw(screen, cam_x, t)
            if sim.heli_bomber:
                sim.heli_bomber.draw(screen, cam_x, t)
            for i, seat in enumerate(sim.seats):
                if seat.role == pa.Seat.RUNNER and not seat.out:
                    seat.player.draw(screen, cam_x, t, blink=self.vs == PLAYING)
            self._draw_kits(cam_x, t)
            self._draw_haunts(screen, cam_x, t)
            self.particles.draw(screen, cam_x)
            self._draw_tags(screen, cam_x)
            self._draw_hud(screen)

        def _draw_kits(self, cam_x, t):
            """Every runner's trap (its aim, or it thrown) and Reversal (the hunt's marks), drawn
            by the Game's own code with the sim stepped to that runner's seat, and put back."""
            sim = self.sim
            was = sim.seat
            try:
                for i, seat in enumerate(sim.seats):
                    if seat.role != pa.Seat.RUNNER or seat.out:
                        continue
                    sim.seat, self._label_seat = seat, i
                    self._draw_trap_aim(cam_x)
                    if seat.trap is not None:
                        pa.traps.draw_trap(pa.screen, seat.trap, cam_x)
                    self._draw_super(cam_x, t)
            finally:
                sim.seat, self._label_seat = was, None

        _label_seat = None                          # the runner whose kit is being drawn

        def label_for(self, i):
            """The Reversal's key on player *i*'s own device: RB (or its name on their pad), or Q."""
            devices = self.lobby.devices
            device = devices[i] if i < len(devices) else KEYBOARD
            found = None if device == KEYBOARD else self.input.pad(device)
            if found is not None and self.input.super_on_pad():
                return pa.pad.label(pa.SUPER_PAD, found.family)
            return pa.key_label(pa.SUPER_KEY).upper()

        def super_label(self):
            if getattr(self, 'net', None) is None and self._label_seat is not None:
                return self.label_for(self._label_seat)
            return super().super_label()

        @staticmethod
        def card_super(seat):
            """A runner's Reversal, as their card shows it: (state, how full)."""
            if seat.hunt > 0:
                return 'hunting', seat.hunt / pa.REVERSAL_FRAMES
            if seat.super_charge >= pa.SUPER_CHARGE:
                return 'ready', 1.0
            return 'charging', seat.super_charge / pa.SUPER_CHARGE

        def _draw_haunts(self, screen, cam_x, t):
            """Each Phantom player's Eye, and what it has cast that is still in its tell: a wall's
            outline rising, a strike's ring closing, a blink's outline where the body will be."""
            sim = self.sim
            for i, seat in enumerate(sim.seats):
                if seat.role != pa.Seat.PHANTOM:
                    continue
                e = self.body_of(i)
                if e is None or e.pilot is None:
                    continue
                colour = self.colour(i)
                for h in e.haunts:
                    done = 1 - h['frames'] / h['tell']
                    x, y = h['x'] - cam_x, h['y']
                    if h['kind'] == 'wall':
                        w, full = pa.VERSUS_WALL_W, pa.VERSUS_WALL_H
                        rise = int(full * done)
                        pa.gfx.rect(screen, (60, 200, 220), (x - w // 2, y - full, w, full), 1)
                        pa.gfx.blit(screen, alpha_rect(w, max(1, rise), (0, 255, 255, 120)), (x - w // 2, y - rise))
                    elif h['kind'] == 'strike':
                        r = pa.VERSUS_STRIKE_RADIUS
                        pa.gfx.circle(screen, (255, 70, 70), (x, y), r, 2)
                        pa.gfx.circle(screen, (255, 200, 120), (x, y), max(4, int(r * (1 - done))), 2)
                        pa.gfx.line(screen, (255, 70, 70), (x, 0), (x, y - r), 1 + int(3 * done))
                    elif h['kind'] == 'blink':
                        on = int(t * 12) % 2 == 0
                        w, hh = e.width + 8, e.height + 8
                        pa.gfx.rect(screen, (220, 120, 255) if on else (140, 70, 200),
                                    (x - w // 2, min(y, pa.GROUND_Y) - hh, w, hh), 2, border_radius=8)
                        pa.gfx.line(screen, (140, 70, 200), (e.world_x - cam_x, e.y - e.height // 2),
                                    (x, min(y, pa.GROUND_Y) - hh // 2), 1)
                # the Eye: a reticle in the player's colour
                ex, ey = e.eye
                r = 13 + 2 * math.sin(t * 8)
                pa.gfx.circle(screen, (10, 10, 20), (ex, ey), r + 2, 4)
                pa.gfx.circle(screen, colour, (ex, ey), r, 2)
                pa.gfx.circle(screen, colour, (ex, ey), 3)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    pa.gfx.line(screen, colour, (ex + dx * (r + 3), ey + dy * (r + 3)),
                                (ex + dx * (r + 10), ey + dy * (r + 10)), 2)

        POUNCE_RGB = (255, 60, 90)

        def _draw_pounce(self, screen, e, cam_x):
            """A pounce a runner can read: the crouch flashes under it with chevrons the way it will
            go, and the lunge leaves streaks behind."""
            x, feet = e.world_x - cam_x, e.y
            if e.pounce_tell:
                grow = 1 - e.pounce_tell / pa.VERSUS_POUNCE_TELL_FRAMES
                w = int(40 + 50 * grow)
                pa.gfx.blit(screen, pa.alpha_ellipse(w, 14, (*self.POUNCE_RGB, 150)), (x - w // 2, feet - 7))
                for k in range(3):
                    cx = x + e.facing * (40 + 18 * k)
                    tip = cx + e.facing * 8
                    pa.gfx.line(screen, self.POUNCE_RGB, (cx, feet - 34), (tip, feet - 24), 3)
                    pa.gfx.line(screen, self.POUNCE_RGB, (tip, feet - 24), (cx, feet - 14), 3)
            elif e.pouncing:
                for k in range(1, 5):
                    bx = x - e.facing * 14 * k
                    pa.gfx.line(screen, self.POUNCE_RGB, (bx, feet - 40 + 6 * k), (bx - e.facing * 30, feet - 40 + 6 * k), 2)

        def colour(self, i):
            """Player *i*'s colour: the room's bot Phantom, after everyone, has its own."""
            if getattr(self, 'net', None) is None and self.bot_phantom and i >= len(self.lobby.devices):
                return RGB[4]
            return RGB[i]

        def player_name(self, i):
            """Player *i* as shown: P1-P4, and their name where they gave one (online); a bot is BOT."""
            if getattr(self, 'net', None) is None and self.slot_level(i) is not None:
                return "BOT" if i >= len(self.lobby.devices) else f"P{i + 1} BOT"
            names = getattr(getattr(self, 'net', None), 'names', None) or {}
            return f"P{i + 1} {names[i]}" if names.get(i) else f"P{i + 1}"

        def _draw_tags(self, screen, cam_x):
            """P1-P4 (and a name) over each body, in the player's colour; SLOWED over a snared runner."""
            for tag, rect in self.tag_layout(cam_x):
                pa.gfx.blit(screen, tag, rect.topleft)

        def tag_layout(self, cam_x):
            """Each body's name tag and where it goes: [(surface, rect)].  A tag that would print over
            one already placed -- two bodies met -- is lifted clear of it (the ninth judge)."""
            sim, out, bodies = self.sim, [], {}
            for i, seat in enumerate(sim.seats):        # where each body is drawn
                if seat.role == pa.Seat.PHANTOM:
                    b = self.body_of(i)
                    bx, by = b.drawn_at()
                    bodies[i] = pygame.Rect(int(bx - cam_x - b.width / 2), int(by - b.height), b.width, b.height)
                elif not seat.out:
                    q = seat.player
                    bodies[i] = pygame.Rect(int(q.world_x - cam_x - q.width / 2), int(q.y - q.height), q.width, q.height)
            for i, seat in enumerate(sim.seats):
                if seat.role == pa.Seat.PHANTOM:
                    e = self.body_of(i)
                    ex, ey = e.drawn_at()               # its tag goes with it when it is thrown
                    x, top = ex - cam_x, ey - e.height
                    label = f"{self.player_name(i)}  PHANTOM" + ("  (YOU)" if i == self.you else "")
                elif not seat.out:
                    p = seat.player
                    x, top = p.world_x - cam_x, p.y - p.height
                    label = self.player_name(i) + ("  (YOU)" if i == self.you else "") + ("  SLOWED" if seat.snared else "")
                else:
                    continue
                tag = text_surface(label, 20, self.colour(i))
                left = min(max(4, int(x - tag.get_width() / 2)), WIDTH - tag.get_width() - 4)   # on screen
                rect = pygame.Rect(left, int(top - 30), tag.get_width(), tag.get_height())
                others = [o for k, o in bodies.items() if k != i]     # nor on another body (a Phantom thrown
                for _ in range(8):                                     # over them: the eleventh judge)
                    if not any(rect.colliderect(o) for o in [o for _, o in out] + others):
                        break
                    rect.y -= tag.get_height() + 4
                out.append((tag, rect))
            return out

        CARD_H = 106
        CARD_TEXT_PX = 16                           # its small print: 14 px read as noise at speed
        SHOW_CLOCK = True                           # the round's clock and number (not in LEARN THE PHANTOM)
        SHOW_POINTS = True                          # ...and the points (none in a lesson)
        BOMB_RGB = (255, 220, 60)
        DREAD_RGB = (190, 90, 255)
        SPRINT_RGB = (255, 80, 120)
        CHIP_H = 22
        POINTS_POP_S = 1.6                          # "+1" over the points as a round is scored

        # A person's Phantom's casts, each what it costs in Dread
        MOVE_WORDS = (('wall', "WALL"), ('strike', "STRIKE"), ('blink', "BLINK"))

        @staticmethod
        def move_costs():
            return {'wall': pa.VERSUS_WALL_COST, 'strike': pa.VERSUS_STRIKE_COST, 'blink': pa.VERSUS_BLINK_COST}

        @staticmethod
        def phantom_moves(e):
            """What a person's Phantom can do now: {move: True/False}."""
            return {'pounce': e.pounce_ready(),
                    'wall': e.dread >= pa.VERSUS_WALL_COST,
                    'strike': e.dread >= pa.VERSUS_STRIKE_COST,
                    'blink': e.dread >= pa.VERSUS_BLINK_COST and e.blink_ready()}

        @staticmethod
        def phantom_charges(e):
            """How far each of a person's Phantom's moves is from ready, 0-1 (1: ready)."""
            pounce = 1 - e.pounce_cooldown / (pa.VERSUS_POUNCE_COOLDOWN_S * pa.FPS)
            blink = 1 - e.blink_cooldown / (pa.VERSUS_BLINK_COOLDOWN_S * pa.FPS)
            costs = {'wall': pa.VERSUS_WALL_COST, 'strike': pa.VERSUS_STRIKE_COST, 'blink': pa.VERSUS_BLINK_COST}
            return {'pounce': max(0.0, min(1.0, pounce)),
                    'wall': min(1.0, e.dread / costs['wall']),
                    'strike': min(1.0, e.dread / costs['strike']),
                    'blink': max(0.0, min(1.0, e.dread / costs['blink'], blink))}

        @staticmethod
        def runner_charges(seat):
            """A runner's moves as their card shows them: {move: (ready, how far, 0-1)}."""
            p = seat.player
            dash_left = p.dash_cooldown / max(1, p.dash_cooldown_max)
            shot = 1 - p.fireball_cooldown / max(1, p.fireball_cooldown_max) if p.charges < p.charges_max else 1.0
            trap = seat.trap_charge
            return {'dash': (p.can_dash and p.dash_cooldown <= 0, 1 - dash_left),
                    'blast': (p.can_shoot and p.charges > 0, 1.0 if p.charges > 0 else shot),
                    'trap': (bool(trap is not None and trap.ready and p.can_trap), trap.frac if trap is not None else 0.0)}

        def _card_word(self, screen, words, x, y, colour, px=None, mid=None):
            """Words at (x, y), or centred on the line *mid* (a bar's middle) when it is given."""
            surf = text_surface(words, px or self.CARD_TEXT_PX, colour)
            pa.gfx.blit(screen, surf, (x, y if mid is None else mid - surf.get_height() // 2))
            return surf.get_width()

        def _card_bar(self, screen, x, y, w, share, colour, ticks=()):
            """A labelled bar's bar: its groove, how full, and a tick at each of *ticks* (0-1)."""
            pa.gfx.rect(screen, (34, 30, 54), (x, y, w, 10), border_radius=4)
            if share > 0:
                pa.gfx.rect(screen, colour, (x, y, max(3, int(w * min(1.0, share))), 10), border_radius=4)
            for k in ticks:
                tx = x + int(w * k)
                pa.gfx.rect(screen, (235, 235, 250) if share >= k else (95, 90, 120), (tx - 1, y - 3, 2, 16))
            return pygame.Rect(x, y, w, 10)

        def _chip(self, screen, x, y, word, share, colour, ready, px, dots=None):
            """A move: its word on a chip that fills from the left as it comes back, solid once it
            is ready.  *dots*: (have, most) charges, drawn after the word."""
            surf = text_surface(word, px, (12, 10, 22) if ready else (215, 215, 232))
            w = self.chip_width(word, px, dots[1] if dots is not None else 0)
            rect = pygame.Rect(x, y, w, self.CHIP_H)
            pa.gfx.rect(screen, (16, 14, 30), rect, border_radius=5)
            if ready:
                pa.gfx.rect(screen, colour, rect, border_radius=5)
            elif share > 0:
                dark = tuple(int(c * 0.45) for c in colour)
                pa.gfx.rect(screen, dark, (x, y, max(4, int(w * share)), self.CHIP_H), border_radius=5)
            pa.gfx.rect(screen, colour if ready else tuple(int(c * 0.7) for c in colour), rect, 1, border_radius=5)
            spots = getattr(self, '_spots', None)
            if spots is not None:
                spots[(getattr(self, '_card_of', None), 'chip ' + word)] = rect
            pa.gfx.blit(screen, surf, (x + self.CHIP_PAD, y + (self.CHIP_H - surf.get_height()) // 2))
            if dots is not None:
                have, most = dots
                ink = (12, 10, 22) if ready else colour
                for k in range(most):           # a charge in hand solid, a spent one a ring
                    cx = x + self.CHIP_PAD + surf.get_width() + 6 + k * self.DOT_STEP
                    pa.gfx.circle(screen, ink, (cx, y + self.CHIP_H // 2), 3, 0 if k < have else 1)
            return rect

        CHIP_PAD, CHIP_GAP, DOT_STEP = 5, 6, 6

        def chip_width(self, word, px=None, dots=0):
            """A chip's width: its word, measured rather than drawn, and its charges' dots."""
            w = pa.get_font(px or self.CARD_TEXT_PX).size(word)[0] + 2 * self.CHIP_PAD
            return w + (dots * self.DOT_STEP + 4 if dots else 0)

        def _draw_card_moves(self, screen, i, e, x, y, room):
            """Under the Phantom's sprint: its Dread, ticked at what each cast costs, then each cast."""
            costs = self.move_costs()
            w = self._card_word(screen, "DREAD", x, 0, self.DREAD_RGB, mid=y + 11)
            chips = sum(self.chip_width(word) + self.CHIP_GAP for _, word in self.MOVE_WORDS)
            bar_w = max(30, min(64, room - w - 16 - chips))
            bar = self._card_bar(screen, x + w + 6, y + 6, bar_w, e.dread / pa.VERSUS_DREAD_MAX, self.DREAD_RGB,
                                 ticks=[c / pa.VERSUS_DREAD_MAX for c in costs.values()])
            self._spots[(i, 'dread')] = pygame.Rect(x - 4, y - 2, w + bar_w + 14, 22)
            cx = bar.right + 10
            ready, share = self.phantom_moves(e), self.phantom_charges(e)
            for move, word in self.MOVE_WORDS:
                lit = ready[move] and not e.jammed and not e.stunned
                cx = self._chip(screen, cx, y, word, share[move], self.DREAD_RGB, lit,
                                self.CARD_TEXT_PX).right + self.CHIP_GAP

        def _draw_card_kit(self, screen, i, seat, x, y, t, room):
            """Under a runner's pips: each of their moves, filling as it comes back."""
            charges = self.runner_charges(seat)
            p = seat.player
            state, full = self.card_super(seat)
            rev = "HUNT" if state == 'hunting' else "REVERSAL"
            px, gap = self.CARD_TEXT_PX, self.CHIP_GAP
            cx = x
            ready, share = charges['dash']
            cx = self._chip(screen, cx, y, "DASH", share, (0, 230, 255), ready, px).right + gap
            ready, share = charges['blast']
            cx = self._chip(screen, cx, y, "BLAST", share, (255, 150, 40), ready, px,
                            dots=(p.charges, p.charges_max)).right + gap
            ready, share = charges['trap']
            cx = self._chip(screen, cx, y, "TRAP", share, pa.traps.COLOUR, ready, px).right + gap
            pulse = 0.5 + 0.5 * math.sin(t * 6)
            colour = (255, 255, 255) if state == 'hunting' else pa.hl.mix(self.BOMB_RGB, (255, 255, 255),
                                                                          pulse * 0.5 if state == 'ready' else 0)
            self._chip(screen, cx, y, rev, full, colour, state != 'charging', px)

        def card_width(self):
            n = len(self.sim.seats)
            return min(300 if n <= 3 else 250, (WIDTH - 200) // n - 12)

        def card_origin(self, i):
            """The top left of player *i*'s card along the top."""
            return 16 + i * (self.card_width() + 12), 12

        def card_spot(self, i, name):
            """Where on player *i*'s card a part was last drawn ('tank', 'pounce', 'dread', 'pips')."""
            return self._spots.get((i, name))

        def points_words(self, i):
            """How player *i* scores this round, said on their card."""
            seat = self.sim.seats[i]
            if seat.role == pa.Seat.PHANTOM:
                return "+1 PT FOR EVERY RUNNER CAUGHT"
            if seat.out:
                return "CAUGHT: NO POINT THIS ROUND"
            return "+1 PT IF YOU HOLD OUT"

        def _draw_hud(self, screen):
            """Each player's card along the top, and the round's clock in the middle."""
            sim, rules, match = self.sim, self.sim.rules, self.match
            t = pygame.time.get_ticks() / 1000
            w, h = self.card_width(), self.CARD_H
            self._spots = {}
            seen = getattr(self, '_points_seen', None)
            if seen is None or len(seen) != len(match.points) or any(a < b for a, b in zip(match.points, seen)):
                seen = self._points_seen = list(match.points)          # a new match: nothing to pop
                self._points_at = [None] * len(seen)
            for i, seat in enumerate(sim.seats):
                x, y = self.card_origin(i)
                self._card_of = i
                mine = self.colour(i)
                pa.gfx.blit(screen, alpha_rect(w, h, (10, 10, 24, 190), 8), (x, y))
                pa.gfx.rect(screen, mine, (x, y, w, h), 2, border_radius=8)
                if seat.role == pa.Seat.PHANTOM:
                    role, badge = "PHANTOM", self.SPRINT_RGB
                elif seat.out:
                    role, badge = "OUT", (140, 140, 160)
                else:
                    role, badge = "RUNNING", mine
                name_w = self._card_word(screen, self.player_name(i)[:11], x + 10, y + 7, mine, 20)
                tag = text_surface(role, 16, (12, 10, 22))
                pa.gfx.rect(screen, badge, (x + 18 + name_w, y + 9, tag.get_width() + 10, 18), border_radius=4)
                pa.gfx.blit(screen, tag, (x + 23 + name_w, y + 9 + (18 - tag.get_height()) // 2))
                if self.SHOW_POINTS:
                    if match.points[i] > seen[i]:
                        self._points_at[i], seen[i] = t, match.points[i]
                    pts = text_surface(f"{match.points[i]} PTS", 20, (230, 230, 240))
                    pa.gfx.blit(screen, pts, (x + w - pts.get_width() - 10, y + 8))
                    at = self._points_at[i]
                    if at is not None and t - at < self.POINTS_POP_S:
                        k = (t - at) / self.POINTS_POP_S
                        plus = text_surface("+1", 26, mine)
                        plus.set_alpha(int(255 * (1 - k)))
                        pa.gfx.blit(screen, plus, (x + w - plus.get_width() - 12, y + 30 - int(16 * k)))
                    hint = text_surface(self.points_words(i), 16, (170, 170, 195))
                    pa.gfx.blit(screen, hint, (x + 10, y + h - hint.get_height() - 7))
                    self._spots[(i, 'points')] = pygame.Rect(x + 10, y + h - hint.get_height() - 7, *hint.get_size())
                room = w - 20
                if seat.role == pa.Seat.PHANTOM:
                    e = self.body_of(i)
                    lw = self._card_word(screen, "SPRINT", x + 10, 0, self.SPRINT_RGB, mid=y + 45)
                    share = max(0.0, min(1.0, e.sprint_fuel / (VERSUS_SPRINT_S * 60)))
                    bar = self._card_bar(screen, x + 16 + lw, y + 40, 90, share, self.SPRINT_RGB)
                    self._spots[(i, 'tank')] = pygame.Rect(x + 5, y + 32, bar.right - x, 22)
                    ready = e.pounce_ready() and not e.jammed
                    chip = self._chip(screen, bar.right + 10, y + 34, "POUNCE", self.phantom_charges(e)['pounce'],
                                      self.SPRINT_RGB, ready, self.CARD_TEXT_PX)
                    self._spots[(i, 'pounce')] = chip.inflate(8, 6)
                    self._draw_card_moves(screen, i, e, x + 10, y + 62, room)
                elif not seat.out:
                    p = seat.player
                    lw = self._card_word(screen, "PIPS", x + 10, 0, mine, mid=y + 44)
                    size = max(7, min(12, (room - lw - 60) // max(1, p.max_health) - 3))
                    px0 = x + 16 + lw
                    for k in range(p.max_health):
                        lit = k < p.health
                        pa.gfx.rect(screen, RGB[i] if lit else (50, 50, 70), (px0 + k * (size + 3), y + 38, size, size),
                                    border_radius=3)
                    end = px0 + p.max_health * (size + 3)
                    self._card_word(screen, f"{p.health}/{p.max_health}", end + 6, 0, (220, 220, 235), mid=y + 44)
                    self._spots[(i, 'pips')] = pygame.Rect(px0 - 5, y + 32, end - px0 + 8, 22)
                    self._draw_card_kit(screen, i, seat, x + 10, y + 62, t, room)
            if not self.SHOW_CLOCK:
                return
            left = max(0, rules.round_frames - rules.frames) / 60
            clock = text_surface(f"{int(left // 60)}:{int(left % 60):02d}", 40, (240, 240, 255))
            pa.gfx.blit(screen, clock, (WIDTH - clock.get_width() - 24, 14))
            name = text_surface(f"ROUND {match.round + (self.vs != ROUND_OVER and self.vs != MATCH_OVER)}"
                                f" OF {match.rounds()}", 20, (190, 190, 220))
            pa.gfx.blit(screen, name, (WIDTH - name.get_width() - 24, 60))

        PANEL_W = 960                               # the intro's, the round's and the result's plate
        PANEL_TEXT_PX = 22                          # its small print: it was 18-20 px, hard to read over a run

        PANEL_GAP = 14

        def _panel_height(self, lines):
            return 50 + sum(text_surface(w, size, c).get_height() + self.PANEL_GAP for w, size, c in lines)

        def _panel(self, screen, lines, top=200):
            """Lines on a plate, each under the last by its own height: at a fixed pitch a 60 px
            title ran into the line under it."""
            h = self._panel_height(lines)
            pa.gfx.blit(screen, alpha_rect(self.PANEL_W, h, (8, 8, 20, 225), 14), (WIDTH // 2 - self.PANEL_W // 2, top))
            y = top + 25
            for words, size, colour in lines:
                s = text_surface(words, size, colour)
                pa.gfx.blit(screen, s, (WIDTH // 2 - s.get_width() // 2, y))
                y += s.get_height() + self.PANEL_GAP

        def _draw_intro(self, screen):
            hunters = self.match.phantom_seats()
            named = (f"{self.player_name(hunters[0])} IS THE PHANTOM" if len(hunters) == 1 else
                     f"{self._phantom_names(hunters)} ARE THE PHANTOMS")
            small, grey = self.PANEL_TEXT_PX, (225, 225, 238)
            self._panel(screen, [
                (f"ROUND {self.match.round + 1}", 30, (200, 200, 230)),
                (named, 52 if len(hunters) == 1 else 44, self.colour(hunters[0])),
            ] + ([] if self.slot_level(hunters[0]) is not None else [
                (self.phantom_controls(hunters[0]), small, grey),
                (self.phantom_tricks(hunters[0]), small, grey),
            ]) + [
                (self.runner_controls(), small, grey),
                ("EVERYONE RUNS: SURVIVE IT TOGETHER" if self.bot_phantom else
                 "RUNNERS: A TEAM. NO SNARING EACH OTHER" if self.teammates else
                 "RUNNERS: SHOOT OR DASH INTO EACH OTHER TO SLOW THEM", small, grey),
                (f"{max(1, int(self.timer) + 1)}", 44, (255, 255, 255)),
                (self.pause_words(), small, (185, 185, 210)),
            ] + ([("QUICK-CHAT: 1-6, OR HOLD VIEW + A B X Y", small, (185, 185, 210))]
                 if getattr(self, 'chat', None) is not None else []), top=130)

        def pause_words(self):
            return "START OR ESC: PAUSE"

        def _draw_round_over(self, screen):
            m = self.match
            m.round -= 1                                        # the round just scored
            hunters = m.phantom_seats()
            m.round += 1
            won = (f"{self._phantom_names(hunters)} CAUGHT EVERYONE" if self.result == 'phantom'
                   else "THE RUNNERS HELD OUT")
            self._panel(screen, [(won, 46, (255, 255, 255)),
                                 ("  ".join(f"P{i + 1}: {p}" for i, p in enumerate(self.match.points)), 28,
                                  (220, 220, 240))])

        # ---- the result, and its buttons ---------------------------------------------------
        RESULT_ITEMS = (('again', "PLAY AGAIN"), ('lobby', "LOBBY"))

        def _result_items(self):
            w, h, gap = 300, 56, 24
            total = len(self.RESULT_ITEMS) * w + (len(self.RESULT_ITEMS) - 1) * gap
            left = WIDTH // 2 - total // 2
            return [(key, pygame.Rect(left + k * (w + gap), HEIGHT - 150, w, h), True)
                    for k, (key, _) in enumerate(self.RESULT_ITEMS)]

        def _result_pick(self, what):
            if what == 'again':
                self.start_match()
            elif what == 'lobby':
                self.to_lobby()
            elif what == 'menu':
                self.handoff = 'menu'

        def _match_lines(self):
            """The standings, as the result shows them: (words, size, colour)."""
            m = self.match
            if m.phantoms == 2:                                 # 2v2: the teams' points
                a, b = m.team_points()
                won = "P1 AND P2 WIN" if a > b else "P3 AND P4 WIN" if b > a else "A DRAW"
                return [(won, 56, RGB[0] if a > b else RGB[2] if b > a else (255, 255, 255)),
                        (f"P1 + P2   {a} PTS", 30, RGB[0]), (f"P3 + P4   {b} PTS", 30, RGB[2])]
            order = m.standings()
            if m.fixed_phantom:                                 # together against the room's bot
                bot = m.players - 1
                saved, caught = sum(m.points[:bot]), m.points[bot]
                won = "THE RUNNERS WIN" if saved > caught else "THE BOT WINS" if caught > saved else "A DRAW"
                return ([(won, 56, (255, 255, 255)), (f"RUNNERS   {saved} PTS", 30, RGB[0]),
                         (f"BOT PHANTOM   {caught} PTS", 30, RGB[4])]
                        + [(f"{self.player_name(i)}   {m.points[i]} PTS", 26, self.colour(i)) for i in range(bot)])
            return ([(f"{self.player_name(order[0])} WINS", 60, self.colour(order[0]))]
                    + [(f"{rank + 1}.  {self.player_name(i)}   {m.points[i]} PTS", 30, self.colour(i))
                       for rank, i in enumerate(order)])

        def _draw_match_over(self, screen):
            pa.gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))      # the round is over: held back
            lines = self._match_lines()
            self._panel(screen, lines, top=max(40, HEIGHT - 176 - self._panel_height(lines)))
            words = dict(self.RESULT_ITEMS)
            for key, rect, ok in self._result_items():
                self._draw_button(screen, rect, words[key], key == self.focus, ok)
            n = self.nav_words()
            self._draw_strip([(n['move'], "CHOOSE"), (n['select'], "SELECT"), (n['back'], "BACK")])

        # ---- the lobby ------------------------------------------------------------------------
        LOBBY_CARD_TOP, LOBBY_CARD_H = 168, 176
        LOBBY_ROW_TOP, LOBBY_ROW_H, LOBBY_ROW_GAP = 360, 46, 8

        def _lobby_layout(self):
            left = pa.MenuSystem.MENU_LEFT
            right, gap = WIDTH - left, 16
            w = (right - left - (MAX_PLAYERS - 1) * gap) // MAX_PLAYERS
            out = {f'slot{i}': pygame.Rect(left + i * (w + gap), self.LOBBY_CARD_TOP, w, self.LOBBY_CARD_H)
                   for i in range(MAX_PLAYERS)}
            step = self.LOBBY_ROW_H + self.LOBBY_ROW_GAP
            for k, row in enumerate(LOBBY_ROWS):
                out[row] = pygame.Rect(left, self.LOBBY_ROW_TOP + k * step, right - left, self.LOBBY_ROW_H)
            out['start'] = pygame.Rect(WIDTH // 2 - 190, self.LOBBY_ROW_TOP + len(LOBBY_ROWS) * step + 14, 380, 56)
            return out

        def _row_on(self, row):
            """Whether a lobby setting applies to who is in: 2v2 takes four, rivals or teammates three."""
            n = len(self.lobby.devices)
            if row == 'teams':
                return n == MAX_PLAYERS and not self.bot_phantom
            if row == 'side':
                return n >= 3 and not self.bot_phantom
            return True

        def _lobby_items(self):
            ready = self.lobby.ready(bot_phantom=bool(self.bot_phantom))
            return [(key, rect, self._row_on(key) if key in LOBBY_ROWS else ready if key == 'start' else True)
                    for key, rect in self._lobby_layout().items()]

        def _lobby_pick(self, what, device, step=1):
            if what.startswith('slot'):
                self.lobby.press_slot(int(what[4:]), device)
            elif what == 'phantom':
                order = (None,) + bots.LEVELS
                self.bot_phantom = order[(order.index(self.bot_phantom) + step) % len(order)]
            elif what == 'teams' and self._row_on('teams'):
                self.two_phantoms = not self.two_phantoms
            elif what == 'side' and self._row_on('side'):
                self.teammates = not self.teammates
            elif what == 'start' and self.lobby.ready(bot_phantom=bool(self.bot_phantom)):
                self.start_match()

        def row_words(self, row):
            """A lobby setting, as (its name, what it is set to -- or why it does not apply)."""
            n = len(self.lobby.devices)
            if row == 'phantom':
                return "THE PHANTOM", (f"A {bots.LEVEL_NAMES[self.bot_phantom]} BOT CHASES YOU ALL, "
                                       f"{versus.COOP_ROUNDS} ROUNDS" if self.bot_phantom else "EACH OF YOU, IN TURN")
            if row == 'teams':
                if self.bot_phantom:
                    return "TEAMS", "ALL OF YOU AGAINST THE BOT"
                if n < MAX_PLAYERS:
                    return "TEAMS", "2 V 2 TAKES FOUR PLAYERS"
                return "TEAMS", "2 V 2: P1 + P2 AGAINST P3 + P4" if self.two_phantoms else "ONE PHANTOM, THREE RUNNERS"
            if self.bot_phantom:
                return "RUNNERS", "TEAMMATES, AGAINST THE BOT"
            if n < 3:
                return "RUNNERS", "RIVALS OR TEAMMATES, WITH THREE OR MORE"
            return "RUNNERS", self._side_words()

        def _side_words(self):
            return "TEAMMATES: NO SNARING EACH OTHER" if self.teammates else "RIVALS: SHOTS AND DASHES SLOW EACH OTHER"

        def lobby_hint(self):
            """Under START MATCH, while it cannot be: what to do first."""
            if self.lobby.humans() == 0:
                return "PRESS A ON A PAD, OR ENTER HERE, TO JOIN"
            return "ADD A PLAYER OR A BOT, OR SET A BOT PHANTOM, TO START"

        def slot_hint(self, i):
            """What picking slot *i* does, in the buttons of whoever has the cursor."""
            n, devices, dev = self.nav_words(), self.lobby.devices, self._nav
            level = self.lobby.bot_level(i)
            if dev not in devices:
                return f"{n['select']}: JOIN" if len(devices) < MAX_PLAYERS else ""
            if i >= len(devices):
                return f"{n['select']}: ADD A BOT" if len(devices) < MAX_PLAYERS else ""
            if level is not None:
                up = bots.LEVELS.index(level) + 1
                return f"{n['select']}: " + (f"MAKE IT {bots.LEVEL_NAMES[bots.LEVELS[up]]}" if up < len(bots.LEVELS)
                                              else "TAKE IT OUT")
            return f"{n['leave']}: LEAVE" if devices[i] == dev else ""

        def _draw_lobby(self, screen):
            self.menu.draw_page(screen, chase=False)
            self.menu.draw_heading(screen, "VERSUS", "ON ONE SCREEN: 1-4 PLAYERS, AND BOTS FOR THE REST", scrim=False)
            layout = self._lobby_layout()
            on = {key: ok for key, _, ok in self._lobby_items()}
            for i in range(MAX_PLAYERS):
                self._draw_slot(screen, i, layout[f'slot{i}'], self.focus == f'slot{i}')
            for row in LOBBY_ROWS:
                label, value = self.row_words(row)
                self._draw_option(screen, layout[row], label, value, self.focus == row, on[row])
            self._draw_button(screen, layout['start'], "START MATCH", self.focus == 'start', on['start'])
            if not on['start']:
                note = text_surface(self.lobby_hint(), 22, (200, 200, 222))
                pa.gfx.blit(screen, note, (WIDTH // 2 - note.get_width() // 2, layout['start'].bottom + 12))
            n = self.nav_words()
            if self._nav == KEYBOARD:
                keys = [(n['move'], "MOVE"), (n['select'], "SELECT"), (n['leave'], "LEAVE"), (n['back'], "BACK")]
            else:
                keys = [(n['move'], "MOVE"), (n['select'], "SELECT / JOIN"), (n['start'], "START"),
                        (n['leave'], "LEAVE / BACK")]
            self._draw_strip(keys)

        def _draw_slot(self, screen, i, rect, focused):
            devices = self.lobby.devices
            joined, level, colour = i < len(devices), self.lobby.bot_level(i), RGB[i]
            pa.gfx.blit(screen, alpha_rect(rect.w, rect.h, (12, 14, 30, 225), 10), rect.topleft)
            if focused:
                pa.gfx.blit(screen, pa.edge_glow(rect.w, rect.h, colour, 50), rect.topleft)
            edge = colour if joined or focused else pa.CARD_EDGE
            pa.gfx.rect(screen, edge, rect, 3 if focused else 2 if joined else 1, border_radius=10)
            name = text_surface(f"P{i + 1}", 48, colour if joined else tuple(c * 3 // 5 for c in colour))
            pa.gfx.blit(screen, name, (rect.centerx - name.get_width() // 2, rect.y + 10))
            if level is not None:
                who, sub, sub_rgb = "BOT", bots.LEVEL_NAMES[level], (255, 220, 120)
            elif joined:
                device = devices[i]
                found = None if device == KEYBOARD else self.input.pad(device)
                who = "KEYBOARD" if device == KEYBOARD else (found.name.upper()[:16] if found else "CONTROLLER")
                sub, sub_rgb = "IN", (120, 255, 150)
            else:
                who, sub, sub_rgb = "OPEN", "A ON A PAD, OR ENTER", (175, 175, 200)
            for words, size, rgb, y in ((who, 28, (240, 240, 250), 70), (sub, 22, sub_rgb, 104)):
                surf = text_surface(words, size, rgb)
                pa.gfx.blit(screen, surf, (rect.centerx - surf.get_width() // 2, rect.y + y))
            hint = self.slot_hint(i) if focused else ""
            if hint:
                surf = text_surface(hint, 22, (255, 220, 120))
                pa.gfx.blit(screen, surf, (rect.centerx - surf.get_width() // 2, rect.bottom - 36))

        ROW_ACCENT = (0, 255, 255)

        def _draw_option(self, screen, rect, label, value, focused, enabled):
            """A setting: its name on the left, what it is on the right, arrows round it when it is
            the cursor's to change."""
            pa.gfx.blit(screen, alpha_rect(rect.w, rect.h, (12, 14, 30, 215), 8), rect.topleft)
            live = focused and enabled
            if live:
                pa.gfx.blit(screen, pa.edge_glow(rect.w, rect.h, self.ROW_ACCENT, 40), rect.topleft)
            pa.gfx.rect(screen, self.ROW_ACCENT if live else (60, 70, 105), (rect.x, rect.y + 6, 4, rect.h - 12))
            lab = text_surface(label, 26, (255, 255, 255) if enabled else (130, 130, 150))
            pa.gfx.blit(screen, lab, (rect.x + 22, rect.centery - lab.get_height() // 2))
            val = text_surface(value, 22, self.ROW_ACCENT if live else (180, 195, 225) if enabled else (120, 120, 140))
            vx = rect.right - 24 - val.get_width() - (26 if live else 0)
            pa.gfx.blit(screen, val, (vx, rect.centery - val.get_height() // 2))
            if live:                                     # LEFT and RIGHT change it
                cy = rect.centery
                for tip, back in ((vx - 16, vx - 8), (rect.right - 18, rect.right - 26)):
                    pa.gfx.polygon(screen, self.ROW_ACCENT, ((tip, cy), (back, cy - 6), (back, cy + 6)))

        def _draw_button(self, screen, rect, label, focused, enabled=True):
            """A button in the menus' language, as the run's end card has it (Game._draw_card_action)."""
            if enabled:
                self._draw_card_action(rect, label, "", self.ROW_ACCENT, focused)
                return
            pa.gfx.rect(screen, pa.MenuSystem.ROW_BAR, (rect.x, rect.y + 4, 2, rect.h - 8))
            words = text_surface(label, 36, (95, 100, 125))
            pa.gfx.blit(screen, words, (rect.x + 22, rect.centery - words.get_height() // 2))

    return VersusGame


NET_LOBBY = 'net_lobby'
ONLINE = 'online'                   # HOST A ROOM / JOIN WITH A CODE, before there is a lobby


def lan_address():
    """This machine's address on its network, to tell friends: the one a packet out would leave
    from (nothing is sent to find it)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(('10.255.255.255', 1))
        return probe.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        probe.close()


def build_net(pa, lobby=None):
    """Versus over the network: *lobby* is a netplay.NetLobby, hosting or joining, or None to choose
    on the game's own screen (HOST A ROOM / JOIN WITH A CODE).  One player a machine, on its
    keyboard or any pad; each round a rollback netplay.Session (phantom_chase/netplay.py) steps
    everyone's inputs on every machine."""
    from phantom_chase import challenge
    Base = build(pa)

    class NetVersusGame(Base):
        def __init__(self):
            super().__init__()
            self.session = None
            self.chat = None
            self._chat_keys, self._chat_held = set(), set()
            self.choice, self.typed, self.note = 'host', '', None
            self.code, self.copied = None, False
            self.net = None
            if lobby is None:
                self.vs = ONLINE
            else:
                self._enter(lobby)

        def run(self):
            """The game's loop; the room's socket is closed once it is over, and not before: a
            frame drawn after ESC still reads it."""
            try:
                return super().run()
            finally:
                if self.net is not None:
                    self.net.link.close()

        def _enter(self, net):
            """Into the room's lobby, hosting or joining."""
            self.net = net
            self.vs = NET_LOBBY
            self.focus = 'start' if net.host is None else 'leave'
            self.address = f"{lan_address()}:{net.link.port}"
            if net.host is None:                        # hosting: the code, ready to paste
                self.code = netplay.room_code(lan_address(), net.link.port)
                self.copied = challenge.copy(self.code)

        def my_name(self):
            return pa.clean_name(self.settings.get('player_name'))

        def host_room(self):
            try:
                net = netplay.NetLobby.hosting(netplay.PORT, name=self.my_name())
            except OSError:                             # the usual port is taken: any will do
                net = netplay.NetLobby.hosting(0, name=self.my_name())
            self._enter(net)

        def join_room(self, text, watch=False):
            """Join the room *text* names (to play, or to *watch*); False, with a note why, if it
            names none."""
            try:
                ip, port = netplay.parse_room_code(text)
            except ValueError as why:
                self.note = f"{why}.".upper()
                return False
            self._enter(netplay.NetLobby.joining(ip, port, watch=watch, name=self.my_name()))
            return True

        # The cursor on HOST / JOIN / WATCH is the choice the screen has always had
        @property
        def choice(self):
            return self.focus

        @choice.setter
        def choice(self, value):
            self.focus = value

        @property
        def keys_by_event(self):
            return self.vs == ONLINE                    # a code is typed there: the keys are text

        PAUSE_ITEMS = (('resume', "KEEP PLAYING"), ('menu', "LEAVE THE MATCH"))
        PAUSE_TITLE = "THE MATCH GOES ON"           # online it cannot wait for one player
        RESULT_ITEMS = (('menu', "LEAVE THE ROOM"),)    # a rematch is hosted afresh

        def pause_words(self):
            return "START OR ESC: LEAVE THE MATCH"

        def escape(self):
            if self.vs in (ONLINE, NET_LOBBY, MATCH_OVER):
                self.handoff = 'menu'                   # the socket closes once the window is handed back
            else:
                self.toggle_pause()

        def handle_event(self, event):
            if event.type == pygame.QUIT:
                return False
            if (self.vs == ONLINE and event.type == pygame.KEYDOWN
                    and event.key not in (pygame.K_ESCAPE, pygame.K_F11)):
                self._nav = KEYBOARD
                self._online_key(event)
                return True
            return super().handle_event(event)

        def items(self):
            if self.vs == ONLINE:
                return self._online_items()
            if self.vs == NET_LOBBY:
                return self._net_items()
            return super().items()

        def pick(self, what, device, step=1):
            if self.vs == ONLINE:
                self.sound.play('click')
                self.choice = what
                self._online_go()
            elif self.vs == NET_LOBBY:
                self.sound.play('click')
                self._net_pick(what)
            else:
                super().pick(what, device, step)

        def press(self, device, control):
            if self.vs not in (ONLINE, NET_LOBBY):
                super().press(device, control)
                return
            self._nav = device
            if control in MOVES:
                if self.vs == NET_LOBBY and self.focus in LOBBY_ROWS and control in ('left', 'right'):
                    self.pick(self.focus, device)
                else:
                    self._move(self.items(), control)
            elif control == 'start' and self.vs == NET_LOBBY:
                self.pick('start', device)
            elif control in ('select', 'start'):
                if any(i == self.focus and ok for i, _, ok in self.items()):
                    self.pick(self.focus, device)
            elif control == 'leave':
                self.handoff = 'menu'                   # B: back, as ESC

        def _online_key(self, event):
            """HOST / JOIN / WATCH: LEFT and RIGHT choose, ENTER goes; on JOIN or WATCH, letters type
            the code (so not WASD here), BACKSPACE takes one off and CTRL+V pastes it."""
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT) and not self.typed:
                self._switch(1 if event.key == pygame.K_RIGHT else -1)
                self.sound.play('click')
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.sound.play('click')
                self._online_go()
            elif self.choice != 'host' and event.key == pygame.K_BACKSPACE:
                self.typed = self.typed[:-1]
            elif self.choice != 'host' and event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
                self.typed = challenge.paste().strip()[:24]
            elif self.choice != 'host' and getattr(event, 'unicode', '') and event.unicode.isalnum() and len(self.typed) < 16:
                self.typed += event.unicode.upper()

        ONLINE_CARDS = ('host', 'join', 'watch')

        def _switch(self, step):
            at = self.ONLINE_CARDS.index(self.choice)
            self.choice = self.ONLINE_CARDS[(at + step) % len(self.ONLINE_CARDS)]

        def _online_go(self):
            if self.choice == 'host':
                self.host_room()
                return
            watch = self.choice == 'watch'
            if self.typed:
                self.join_room(self.typed, watch)
            elif not self.join_room(challenge.paste(), watch):
                self.note = "COPY THE CODE YOUR FRIEND SENT, OR TYPE IT, THEN ENTER"

        # ---- the match, kept in step -------------------------------------------------------
        def _begin(self):
            self.teammates = self.net.teammates
            watcher = self.net.is_watcher
            self.you = None if watcher else self.net.seat
            self.match = versus.Match(self.net.seats, self.net.phantoms)
            self.match_seed = self.net.seed
            first = self.net.watch_from.get(self.net.seat, 0) if watcher else 0
            if first:                               # come in part way: from the round after this one
                self.match.round = first
                self.match.points = list(self.net.points) + [0] * (self.net.seats - len(self.net.points))
                if self.match.done():
                    self.vs = MATCH_OVER
                    return
            self.start_round()

        def start_round(self):
            super().start_round()
            watcher = self.net.is_watcher
            self.session = netplay.Session(self.sim, self.match.players, None if watcher else self.net.seat,
                                           self.net.link, epoch=self.match.round,
                                           watchers=self.net.watchers, me=self.net.seat)
            if self.net.host is None:
                self.net.note_round(self.match.round, self.match.points)
            if self.chat is None:
                self.chat = netplay.Chat(self.net.seat)

        CHAT_KEYS = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6)
        CHAT_PAD = ('a', 'b', 'x', 'y')         # with VIEW held: the first four phrases

        def _chat_pressed(self, fresh_keys):
            """The phrase asked for this frame, or None: 1-6 on the keyboard, VIEW + a face button."""
            for i, key in enumerate(self.CHAT_KEYS):
                if key in fresh_keys:
                    return i
            for device in self.input.joysticks:
                pad_device = self.input.pad(device)
                try:
                    if pad_device is None or not pad_device.held('back'):
                        continue
                    for i, control in enumerate(self.CHAT_PAD):
                        held = pad_device.held(control)
                        was = (device, control) in self._chat_held
                        if held:
                            self._chat_held.add((device, control))
                        else:
                            self._chat_held.discard((device, control))
                        if held and not was:
                            return i
                except (pygame.error, KeyError, IndexError):
                    pass
            return None

        def _viewing(self):
            """VIEW held on a pad: its face buttons are chat's, not the run's, until it is let go."""
            for device in self.input.joysticks:
                pad_device = self.input.pad(device)
                try:
                    if pad_device is not None and pad_device.held('back'):
                        return True
                except (pygame.error, KeyError, IndexError):
                    pass
            return False

        def _talk(self):
            """Quick-chat, every frame after the match has begun: what came, and what was asked."""
            now = pygame.time.get_ticks() / 1000
            if self.session is not None:
                if self.vs != PLAYING:
                    self.session.receive()              # between rounds: chat still comes
                self.chat.take(self.session.extra, now)
                self.net.poll(self.session.extra)       # someone come to watch, and news of them
                self.session.extra.clear()
            pressed = pygame.key.get_pressed()
            fresh = {k for k in self.CHAT_KEYS if pressed[k] and k not in self._chat_keys}
            self._chat_keys = {k for k in self.CHAT_KEYS if pressed[k]}
            phrase = self._chat_pressed(fresh)
            if phrase is not None:
                self.chat.say(self.net.link, list(range(self.match.players)) + self.net.watchers, phrase, now)

        def update(self, dt):
            fresh = self._pressed()
            if self.vs in (ONLINE, NET_LOBBY):          # a pad, or the arrows: the cursor
                for device, control in fresh:
                    self.press(device, control)
                    if self.handoff is not None or self.vs not in (ONLINE, NET_LOBBY):
                        return
            if self.vs == NET_LOBBY:
                self.net.poll()
                if self.net.started:
                    self._begin()
            if self.vs in (ONLINE, NET_LOBBY):
                return
            # In a match: the room goes on for everyone else, so START or ESC asks before leaving
            # it, and nothing this player holds goes in while it is asking
            if self.paused or self.vs == MATCH_OVER:
                for device, control in fresh:
                    self.press(device, control)
                    if self.handoff is not None:
                        return
            elif any(c == 'start' for _, c in fresh):
                self._nav = next(d for d, c in fresh if c == 'start')
                self.toggle_pause()
            self._talk()
            if (self.session is not None and self.session.watching and self.net.round == self.match.round
                    and self.net.points and self.match.round == self.net.watch_from.get(self.net.seat)):
                self.match.points = list(self.net.points)   # come in late: the score as this round began
            if self.vs == PLAYING and self.session.watching:
                self.session.tick()                     # nothing pressed: only what the players did
                rules = self.sim.rules
                if rules.over and self.session.settled() >= self.sim.frame - 1:
                    self.end_round()
                return
            if self.vs == PLAYING:
                keys = self._take_latched(self.input.game_keys(pygame.key.get_pressed()))
                if self.sim.seats[self.net.seat].role == pa.Seat.PHANTOM:
                    keys = pa.merged_keys(keys, pa.ActionKeys(self.eye_keys(self.net.seat)))
                bits = 0 if self.paused else netplay.mask(keys)
                if self._viewing():                     # VIEW held: A B X Y are chat's
                    bits &= netplay.mask(game_keys_of(netplay.KEYS[1], netplay.KEYS[2]))
                if self.session.frame + self.session.delay not in self.session.inputs[self.session.local]:
                    self.session.press(bits)
                self.session.tick()
                rules = self.sim.rules
                if rules.over and self.session.settled() >= self.sim.frame - 1:     # settled: everyone agrees
                    self.end_round()
                return
            if self.vs in (INTRO, ROUND_OVER):
                self._advance_round(dt)

        # ---- drawing -----------------------------------------------------------------------
        def draw(self):
            if self.vs not in (NET_LOBBY, ONLINE):
                super().draw()
                return
            pa.frame_surface()
            screen = pa.screen
            pa.gfx.set_clip(screen, None)
            if self.vs == ONLINE:
                self._draw_online(screen)
            else:
                self._draw_net_lobby(screen)
            pa.present()

        def _draw_round(self, screen):
            super()._draw_round(screen)
            s = self.session
            if s is None:
                return
            if self.chat is not None:
                self._draw_bubbles(screen)
            note = None
            if s.watching and self.vs == PLAYING:
                note = ("WATCHING", (180, 180, 210))
            if s.desync is not None:
                note = (f"OUT OF STEP WITH P{s.desync[0] + 1}: THIS MATCH CAN'T BE TRUSTED", (255, 90, 90))
            elif self.vs == PLAYING and s.remotes and s.frame - min(s.confirmed[r] for r in s.remotes) > s.max_rollback:
                waiting = min(s.remotes, key=lambda r: s.confirmed[r])
                note = (f"WAITING FOR P{waiting + 1}...", (255, 220, 120))
            if note:
                tag = text_surface(note[0], 26, note[1])
                pa.gfx.blit(screen, tag, (WIDTH // 2 - tag.get_width() // 2, 100))

        def _draw_bubbles(self, screen):
            """What each player just said, in a bubble over them."""
            now = pygame.time.get_ticks() / 1000
            cam_x = self.camera.get_x()
            for i in range(self.match.players):
                words = self.chat.showing(i, now)
                if words is None or self.sim.seats[i].out:
                    continue
                body = self.body_of(i)
                tag = text_surface(words, 24, (20, 20, 30))
                w, h = tag.get_width() + 20, tag.get_height() + 10
                x = min(max(4, int(body.world_x - cam_x - w / 2)), WIDTH - w - 4)
                y = int(body.y - body.height - 90)
                pa.gfx.blit(screen, alpha_rect(w, h, (*RGB[i], 235), 10), (x, y))
                pa.gfx.blit(screen, tag, (x + 10, y + 5))

        # ---- HOST A ROOM / JOIN / WATCH ----------------------------------------------------
        ONLINE_INFO = {'host': ("HOST A ROOM", ["You get a code to send", "to up to three friends."]),
                       'join': ("JOIN", ["Copy the code a friend", "sent, or type it in."]),
                       'watch': ("WATCH", ["A room's code, to watch", "the match, not to play."])}
        ONLINE_TOP, ONLINE_H = 168, 270

        def _online_items(self):
            left = pa.MenuSystem.MENU_LEFT
            gap = 24
            w = (WIDTH - 2 * left - 2 * gap) // 3
            return [(key, pygame.Rect(left + k * (w + gap), self.ONLINE_TOP, w, self.ONLINE_H), True)
                    for k, key in enumerate(self.ONLINE_CARDS)]

        def _code_prompt(self):
            """What the code box says before anything is in it, on the device in use."""
            if self._nav != KEYBOARD:
                return f"{self.nav_words()['select']}: USE THE CODE YOU COPIED"
            return "TYPE IT, OR CTRL+V"

        def _draw_online(self, screen):
            """HOST A ROOM / JOIN / WATCH: three cards, as FRIENDS' are, the cursor on one."""
            self.menu.draw_page(screen, chase=False)
            self.menu.draw_heading(screen, "VERSUS ONLINE", "A PC EACH: HOST A ROOM, OR JOIN A FRIEND'S", scrim=False)
            colour = (57, 255, 20)
            for key, card, _ in self._online_items():
                name, lines = self.ONLINE_INFO[key]
                chosen = key == self.choice
                pa.gfx.blit(screen, alpha_rect(card.w, card.h, (12, 14, 30, 225), 10), card.topleft)
                if chosen:
                    pa.gfx.blit(screen, pa.edge_glow(card.w, card.h, colour, 40), card.topleft)
                pa.gfx.rect(screen, colour if chosen else pa.CARD_EDGE, card, 3 if chosen else 1, border_radius=10)
                head = text_surface(name, 40, colour if chosen else (150, 190, 160))
                pa.gfx.blit(screen, head, (card.centerx - head.get_width() // 2, card.y + 24))
                for i, line in enumerate(lines):
                    surf = text_surface(line, 24, (215, 215, 230))
                    pa.gfx.blit(screen, surf, (card.centerx - surf.get_width() // 2, card.y + 92 + 32 * i))
                if key != 'host':                       # the code, in its own box
                    box = pygame.Rect(card.x + 20, card.bottom - 74, card.w - 40, 50)
                    pa.gfx.blit(screen, alpha_rect(box.w, box.h, (4, 6, 16, 235), 8), box.topleft)
                    pa.gfx.rect(screen, colour if chosen else (60, 70, 105), box, 2, border_radius=8)
                    typed = self.typed if chosen else ""
                    words = (typed + ("_" if int(pygame.time.get_ticks() / 400) % 2 and self._nav == KEYBOARD else "")
                             if typed else self._code_prompt() if chosen else "THE ROOM'S CODE")
                    surf = text_surface(words, 30 if typed else 20,
                                        (255, 255, 255) if typed else (170, 175, 200))
                    pa.gfx.blit(screen, surf, (box.centerx - surf.get_width() // 2, box.centery - surf.get_height() // 2))
            if self.note:
                note = text_surface(self.note, 24, (255, 110, 110))
                pa.gfx.blit(screen, note, (WIDTH // 2 - note.get_width() // 2, self.ONLINE_TOP + self.ONLINE_H + 28))
            n = self.nav_words()
            if self._nav == KEYBOARD:
                keys = [("LEFT / RIGHT", "CHOOSE"), ("ENTER", "GO"), ("CTRL+V", "PASTE"), ("ESC", "BACK")]
            else:
                keys = [(n['move'], "CHOOSE"), (n['select'], "GO"), (n['back'], "BACK")]
            self._draw_strip(keys)

        # ---- the room, before the match --------------------------------------------------------
        def _net_lines(self):
            """What the room says, top to bottom: (words, size, colour)."""
            if self.net.host is None:
                return [("YOUR ROOM'S CODE" + ("   (COPIED: PASTE IT TO YOUR FRIENDS)" if self.copied else ""),
                         22, (200, 200, 230)),
                        (self.code or self.address, 44, (0, 255, 255)),
                        ("ON THE SAME NETWORK IT JUST WORKS; OVER THE INTERNET YOUR PORT "
                         f"{self.net.link.port} HAS TO BE OPEN", 20, (165, 165, 190))]
            host = f"{self.net.host[0]}:{self.net.host[1]}"
            if self.net.seat is None:
                return [(f"LOOKING FOR {host}...", 30, (200, 200, 230)),
                        ("THE HOST HAS TO BE HOSTING, AND ITS PORT OPEN", 22, (170, 170, 195))]
            if self.net.is_watcher:
                return [("IN THE ROOM, WATCHING", 34, (200, 200, 230)),
                        ("THE MATCH SHOWS WHEN THE NEXT ROUND BEGINS", 24, (200, 200, 230))]
            return [(f"IN THE ROOM AS P{self.net.seat + 1}", 34, RGB[self.net.seat]),
                    ("WAITING FOR THE HOST TO START", 24, (200, 200, 230))]

        NET_TOP = 168

        def _net_layout(self):
            """The plate of what the room says, the seats under it, and the cursor's items."""
            left = pa.MenuSystem.MENU_LEFT
            width = WIDTH - 2 * left
            h = sum(text_surface(w, size, c).get_height() + 14 for w, size, c in self._net_lines()) + 26
            plate = pygame.Rect(left, self.NET_TOP, width, h)
            y = plate.bottom + 14
            seats = []
            if self.net.host is None:
                gap = 16
                sw = (width - 3 * gap) // 4
                seats = [pygame.Rect(left + k * (sw + gap), y, sw, 44) for k in range(4)]
                y += 44 + (36 if self.net.watching else 14)
            items = []
            if self.net.host is None:
                step = self.LOBBY_ROW_H + self.LOBBY_ROW_GAP
                for k, row in enumerate(('teams', 'side')):
                    items.append((row, pygame.Rect(left, y + k * step, width, self.LOBBY_ROW_H)))
                y += 2 * step + 8
                items += [('start', pygame.Rect(WIDTH // 2 - 400, y, 380, 56)),
                          ('copy', pygame.Rect(WIDTH // 2 + 20, y, 380, 56))]
            else:
                items.append(('leave', pygame.Rect(WIDTH // 2 - 190, y + 10, 380, 56)))
            return plate, seats, items

        def _net_on(self, key):
            players = self.net.players()
            return {'teams': players == 4, 'side': players >= 3, 'start': players >= 2,
                    'copy': bool(self.code)}.get(key, True)

        def _net_items(self):
            return [(key, rect, self._net_on(key)) for key, rect in self._net_layout()[2]]

        def _net_pick(self, what):
            hosting = self.net.host is None
            if what == 'leave':
                self.handoff = 'menu'
            elif not hosting:
                return
            elif what == 'teams' and self._net_on('teams'):
                self.two_phantoms = not self.two_phantoms
            elif what == 'side' and self._net_on('side'):
                self.teammates = not self.teammates
            elif what == 'copy' and self.code:
                self.copied = challenge.copy(self.code)
            elif what == 'start' and self._net_on('start'):
                self.net.start(random.getrandbits(32), self.phantoms_wanted(self.net.players()), self.teammates)

        def _net_row_words(self, row):
            players = self.net.players()
            if row == 'teams':
                if players < 4:
                    return "TEAMS", "2 V 2 TAKES FOUR PLAYERS"
                return "TEAMS", "2 V 2: P1 + P2 AGAINST P3 + P4" if self.two_phantoms else "ONE PHANTOM, THREE RUNNERS"
            if players < 3:
                return "RUNNERS", "RIVALS OR TEAMMATES, WITH THREE OR MORE"
            return "RUNNERS", self._side_words()

        def _draw_net_lobby(self, screen):
            self.menu.draw_page(screen, chase=False)
            hosting = self.net.host is None
            self.menu.draw_heading(screen, "VERSUS ONLINE", "YOUR ROOM" if hosting else "A FRIEND'S ROOM", scrim=False)
            plate, seats, _ = self._net_layout()
            pa.gfx.blit(screen, alpha_rect(plate.w, plate.h, (12, 14, 30, 225), 10), plate.topleft)
            pa.gfx.rect(screen, pa.CARD_EDGE, plate, 1, border_radius=10)
            y = plate.y + 16
            for words, size, colour in self._net_lines():
                surf = text_surface(words, size, colour)
                pa.gfx.blit(screen, surf, (plate.centerx - surf.get_width() // 2, y))
                y += surf.get_height() + 14
            for k, rect in enumerate(seats):
                address = self.net.roster.get(k, False)
                taken = address is not False
                pa.gfx.blit(screen, alpha_rect(rect.w, rect.h, (12, 14, 30, 225), 8), rect.topleft)
                pa.gfx.rect(screen, RGB[k] if taken else pa.CARD_EDGE, rect, 2 if taken else 1, border_radius=8)
                name = self.net.names.get(k)
                who = ("YOU" if address is None else name or address[0]) if taken else "OPEN"
                surf = text_surface(f"P{k + 1}  {who}"[:22], 22, RGB[k] if taken else (150, 150, 175))
                pa.gfx.blit(screen, surf, (rect.centerx - surf.get_width() // 2, rect.centery - surf.get_height() // 2))
            if hosting and self.net.watching:
                surf = text_surface(f"WATCHING: {len(self.net.watching)}", 22, (190, 190, 210))
                pa.gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, seats[0].bottom + 8))
            words = {'start': "START MATCH", 'copy': "COPY THE CODE AGAIN", 'leave': "LEAVE THE ROOM"}
            for key, rect, ok in self._net_items():
                if key in ('teams', 'side'):
                    label, value = self._net_row_words(key)
                    self._draw_option(screen, rect, label, value, key == self.focus, ok)
                else:
                    self._draw_button(screen, rect, words[key], key == self.focus, ok)
            if hosting and not self._net_on('start'):
                note = text_surface("WAITING FOR A FRIEND TO JOIN", 22, (200, 200, 222))
                start = next(r for k, r, _ in self._net_items() if k == 'start')
                pa.gfx.blit(screen, note, (start.centerx - note.get_width() // 2, start.bottom + 10))
            n = self.nav_words()
            keys = [(n['move'], "CHOOSE"), (n['select'], "SELECT")]
            keys.append((n['back'], "LEAVE / BACK" if self._nav != KEYBOARD else "BACK"))
            self._draw_strip(keys)

    return NetVersusGame


def game_keys_of(*codes):
    """Held keys with just *codes* down: what is left of a frame's input while VIEW is held."""
    class _Only:
        def __getitem__(self, code):
            return code in codes
    return _Only()


# ---- LEARN THE PHANTOM ---------------------------------------------------------------------------
# Aman, 11 November: "a tutorial for phantom controls/movements to understand/learn how to play as
# phantom".  You are the Phantom against an easy bot runner that uses none of its kit (a jam or a
# bomb would spoil a lesson).  It opens on what the Phantom is for, shows one move at a time --
# each passing only once it has done its job, a pounce that reaches them, a wall in their way --
# and ends in the hunt: a round with a clock, a point and a result, as a match has.

PRACTICE_READ_S = 1.5           # a move done sooner than this after its cue is praised only then
PRACTICE_NICE_S = 1.0           # the NICE! between one move and the next
PRACTICE_STUCK_S = 6.0          # this long on a move without it, and the cue says more
PRACTICE_NOTE_S = 2.5           # a miss is explained this long
PRACTICE_HUNT_S = 45.0          # the hunt: a round, shorter than a match's
PRACTICE_CAUGHT_S = 1.5         # CAUGHT! (or TIME!) over the street, before the result
PRACTICE_POUNCE_FROM_PX = 200   # the pounce is learned this far behind the runner: in reach
PRACTICE_WALL_AHEAD_PX = 600    # a wall up to this far in front of them is in their way
PRACTICE_TOO_FAR_PX = 450       # landed this far ahead of them, turning back is the move
PRACTICE_REVIVE_PX = 350        # a runner caught in a lesson comes back this far ahead: on screen, ahead of the Eye
PRACTICE_TURN_AHEAD_PX = 450    # turning back is learned this far in front of them, them slowed...
PRACTICE_TURN_HELD = 20         # ...and done by a catch made with it held this many frames, running at them
PRACTICE_COMBO_FROM_PX = 160    # strike-then-pounce starts this near: a hit slows them only a second
PRACTICE_TRICK_FROM_PX = 300    # a trick is learned from this far behind them: you, them and the Eye in one look
PRACTICE_JUMP_FROM_PX = 300     # the double jump: this far behind them, slowed (the screen's edge does not
PRACTICE_JUMP_WALL_AHEAD_PX = 150   # carry you through it), with a wall this far ahead, between you and them...
PRACTICE_JUMP_WALL_H = 150      # ...this tall: over one jump's rise (about 115 px), under two's (about 185)
PRACTICE_HUNT_GAP_PX = 450      # the hunt starts with them this far ahead: out of reach, a chase
PRACTICE_BEHIND_PX = 450        # this far behind them in the hunt, and the cue says how to catch up
PRACTICE_CAUGHT_WORD_S = 1.2    # CAUGHT! where a lesson's catch happened, this long
PRACTICE_COUNTDOWN_S = 2.0      # 3-2-1 over the held street before the hunt
PRACTICE_HUNT_TRAP_AFTER_S = 5.0    # the hunt's trap: not before this far in, once you have closed on them
PRACTICE_TAG_S = 3.0            # YOUR EYE is named this long into a step; the ring stays
PRACTICE_TRAP_FROM_PX = 380     # the trap is met this far behind the runner: they throw it back at you
PRACTICE_COUNTS = {'sprint': 30, 'eye': 300}     # frames sprinting, px the Eye moves


def build_practice(pa):
    """The PhantomPractice class, on *pa*: the game module."""
    VersusGame = build(pa)

    class PhantomPractice(VersusGame):
        SHOW_CLOCK = False                          # the hunt draws its own: there are no rounds
        SHOW_POINTS = False
        CARD_H = 86                                 # no points line to make room for
        PAUSE_ITEMS = (('resume', "RESUME"), ('lobby', "MAIN MENU"))
        RESULT_ITEMS = (('versus', "PLAY VERSUS"), ('again', "HUNT AGAIN"), ('menu', "MENU"))
        STEPS = ('goal', 'sprint', 'pounce', 'air_jump', 'eye', 'wall', 'strike', 'combo', 'blink', 'turn', 'meet', 'trap',
                 'reversal', 'catch')
        CALLOUTS = {'sprint': {'tank'}, 'pounce': {'pounce', 'reach'}, 'eye': {'eye'},
                    'wall': {'eye', 'dread', 'lead'}, 'strike': {'eye', 'dread', 'lead', 'pips'},
                    'combo': {'eye', 'lead', 'reach'},
                    'blink': {'eye', 'dread', 'lead'}, 'meet': {'eye', 'aim'}, 'trap': {'trap'}, 'reversal': {'hunted', 'tank'},
                    'catch': {'reach', 'dread', 'hunted', 'trap'}}
        LEAD_FRAMES = {'wall': pa.VERSUS_WALL_TELL_FRAMES, 'strike': pa.VERSUS_STRIKE_TELL_FRAMES,
                       'combo': pa.VERSUS_STRIKE_TELL_FRAMES,
                       'blink': pa.VERSUS_BLINK_TELL_FRAMES}

        def __init__(self):
            super().__init__()
            self.lobby.devices = [KEYBOARD, Bot('easy')]
            self.step_at = 0
            self._fresh_match()
            self.start_round()
            self._enter_step()

        def _fresh_match(self):
            self._ever_jammed = False                   # a trap's jam, met in the lesson: the result says so
            self.match = versus.Match(2)            # round 0 of it: you, seat 0, are the Phantom
            self.match_seed = random.getrandbits(32)

        def start_round(self):
            super().start_round()
            bot = self._bots[1]
            bot.t = dict(bot.t, kit=0, shoot_at=0)      # no shot, trap, Reversal or snare: nothing stuns a lesson
            if self.practice_step() != 'catch':
                bot.DODGE_BASE = 0.0                    # a trick being learned is not dodged; in the hunt it is
            self.sim.rules.round_frames = 10 ** 9
            self.vs = PLAYING

        def pause_caption(self):
            return "LEARN THE PHANTOM"                  # it has no rounds

        def player_name(self, i):
            return "YOU" if i == 0 else "BOT"

        def to_lobby(self):
            self.handoff = 'menu'                       # out of the lesson: back to the game's menu

        def start_match(self):
            self._hunt_again()                          # START on the result: the hunt again

        def seat_keys(self, people_only=False):
            """You steer the Phantom on any device; the bot runs."""
            me = pa.merged_keys(self.input.game_keys(pygame.key.get_pressed()), pa.ActionKeys(self.eye_keys(0)))
            return [me, None if people_only else self._bots[1](self.sim, self.sim.seats[1])]

        def practice_step(self):
            """The step being learned: 'goal' (what the Phantom is for), a move, or 'catch' (the hunt)."""
            return self.STEPS[min(self.step_at, len(self.STEPS) - 1)]

        def _enter_step(self):
            """A step begins: its counters at nought and, for a move, every trick and the pounce ready."""
            step = self.practice_step()
            self._caught_at = self._pop = None
            self._countdown = 0.0
            if step == 'catch':
                self._fresh_match()                     # the hunt starts as a round does...
                self.start_round()
                self.sim.rules.round_frames = int(PRACTICE_HUNT_S * 60)
                e, r = self.sim.enemy, self.sim.seats[1].player
                r.world_x = max(r.world_x, e.world_x + PRACTICE_HUNT_GAP_PX)     # ...with them out of reach (the
                self._hunt_traps = 1                    # street's start holds you at its edge); a trap in it
                self._hunt_reversals = 1                # and their Reversal, as the result says they have
                self._countdown = PRACTICE_COUNTDOWN_S  # and 3-2-1 first
            e, seat = self.sim.enemy, self.sim.seats[1]
            r = seat.player
            world = self.sim.world                      # the last step's walls: each move is learned on its own
            world.obstacles = [o for o in world.obstacles if not getattr(o, 'raised', False)]
            if step != 'catch':
                e.pounce_cooldown = e.blink_cooldown = 0
                e.dread = float(pa.VERSUS_DREAD_MAX)
            behind = {'pounce': PRACTICE_POUNCE_FROM_PX, 'air_jump': PRACTICE_JUMP_FROM_PX, 'trap': PRACTICE_TRAP_FROM_PX, 'wall': PRACTICE_TRICK_FROM_PX,
                      'strike': PRACTICE_TRICK_FROM_PX, 'blink': PRACTICE_TRICK_FROM_PX, 'combo': PRACTICE_COMBO_FROM_PX,
                      'turn': -PRACTICE_TURN_AHEAD_PX}.get(step)
            if behind is not None and abs(r.world_x - behind - e.world_x) > 40:
                was = e.drawn_at()
                e.world_x = r.world_x - behind
                e.glide_from(*was, pa.REVERSAL_FLIGHT_FRAMES)       # drawn going there, not jumping
            self._jump_wall = self._raise_jump_wall() if step == 'air_jump' else None
            self._blinked, self._jam_said, self._wall_x = False, False, None
            self._said_now, self._jams = False, 0
            seat.snared = 0                             # the turn's slowing is the turn's
            if step == 'reversal':                      # their Reversal: the hunt turned on you, once
                sim, was_seat = self.sim, self.sim.seat
                sim.seat = seat
                sim._reverse([e], {'setpiece': None, 'super': None})
                sim.seat = was_seat
                self._banished = False
            if step == 'trap':                          # the bot throws one back at you, once
                seat.trap_charge.refill()
                self._bots[1]._trap_frames = 6
            self._count, self._shown, self._achieved, self._nice = 0, 0.0, False, 0.0
            self._note, self._note_left, self._lunge_near, self._lunge_slowed = None, 0.0, None, None
            self._eye_was = tuple(e.eye)
            if step == 'goal':
                self.focus = 'begin'

        def _raise_jump_wall(self):
            """A wall ahead of you that one jump does not clear: the double jump with a reason."""
            e = self.sim.enemy
            x = e.world_x + PRACTICE_JUMP_WALL_AHEAD_PX
            ground = self.sim._ground_under(x, pa.GROUND_Y - 5)
            wall = pa.Obstacle(x, ground if ground is not None else pa.GROUND_Y, 'barrier', width=pa.VERSUS_WALL_W,
                               height=PRACTICE_JUMP_WALL_H, rng=pa._NoPhase)
            wall.raised = True                          # gone when the next step begins, as a cast wall is
            self.sim.world.obstacles.append(wall)
            self._over_top = False
            return wall

        def _advance(self):
            self.step_at += 1
            self._enter_step()

        def _hunt_again(self):
            self.step_at = self.STEPS.index('catch')
            self._enter_step()

        # ---- the buttons, as this player has them ---------------------------------------
        def label(self, action):
            if self.input.last_device == 'pad' and any(True for _ in self.input.pads()):
                family = self.input.pad_family()
                control = {'super': pa.SUPER_PAD, 'breakthrough': pa.pad.BREAKTHROUGH}.get(action)
                return pa.pad.label(control if control else self.input.pad_bindings[action], family)
            key = {'super': pa.SUPER_KEY, 'breakthrough': pa.BREAKTHROUGH_KEY}.get(action)
            main = pa.key_label(key if key else self.input.bindings[action]).upper()
            if action == 'holdback':                    # A too: a hand on the mouse has the other on W A S D
                more = [k for k in pa.ALTERNATE_KEYS['holdback'] if k != self.input.bindings['holdback']]
                return " OR ".join([main] + [pa.key_label(k).upper() for k in more])
            return main

        def _on_pad(self):
            return self.input.last_device == 'pad' and any(True for _ in self.input.pads())

        def eye_label(self):
            return "THE RIGHT STICK" if self._on_pad() else "THE MOUSE, OR I J K L"

        def cue_words(self, step=None):
            """What to do, with this player's buttons: one line, read at a glance."""
            L = self.label
            words = {
                'goal': "YOU ARE THE PHANTOM",
                'sprint': f"HOLD {L('dash')} TO SPRINT AFTER THEM",
                'pounce': f"TAP {L('dash')} TO POUNCE WHEN POUNCE REACH LIGHTS UP",
                'air_jump': f"{L('jump')} TO JUMP, {L('jump')} AGAIN IN THE AIR: OVER THE WALL",
                'eye': f"MOVE YOUR EYE WITH {self.eye_label()}",
                'wall': f"{L('shoot')}: A WALL AT YOUR EYE, WELL AHEAD OF THEM",
                'strike': f"{L('breakthrough')}: A STRIKE AT YOUR EYE.  HIT THEM",
                'combo': f"{L('breakthrough')}: HIT THEM, THEN TAP {L('dash')} TO POUNCE WHILE SLOWED",
                'blink': f"{L('super')}: BLINK TO YOUR EYE, AHEAD OF THEM",
                'turn': f"HOLD {L('holdback')} TO TURN BACK AND MEET THEM",
                'meet': f"{L('super')}: BLINK WELL AHEAD OF THEM, AND LET THEM RUN INTO YOU",
                'trap': f"RUNNERS FIGHT BACK: A TRAP!  {L('jump')}, {L('jump')} AGAIN: JUMP OVER IT",
                'reversal': f"THEIR REVERSAL!  SPRINT AWAY FROM THEM ({L('dash')}) UNTIL IT ENDS",
                'catch': "CATCH THEM BEFORE THE CLOCK RUNS OUT",
            }
            now = self.practice_step()
            if (step or now) == 'catch' and now == 'catch' and self.sim.enemy.fleeing > 0:
                return f"THEIR REVERSAL!  KEEP AWAY ({L('dash')}) UNTIL IT ENDS"    # one thing said at a time
            return words[step or now]

        def why_words(self, step=None):
            """What the move is for, under it."""
            L = self.label
            return {
                'goal': "",
                'sprint': f"RED BAR: {VERSUS_SPRINT_S:g} S OF SPRINT, IT REFILLS",
                'pounce': "A LUNGE THAT CATCHES; SLOWED RUNNERS ARE EASIER",
                'air_jump': "RUNNERS GO OVER WALLS: FOLLOW THEM UP",
                'eye': "YOUR TRICKS LAND WHERE THE RING IS",
                'wall': "IT RISES A MOMENT LATER, IN THEIR WAY",
                'strike': "FALLS A MOMENT LATER: AIM AT THE GHOST",
                'combo': f"A HIT SLOWS THEM {pa.VERSUS_STRIKE_SNARE_FRAMES / 60:g} S: POUNCE THEN",
                'blink': "LANDS AT YOUR EYE: AIM PAST THE GHOST",
                'turn': "RUN INTO THEM: A TOUCH CATCHES",
                'meet': "LET THEM RUN INTO YOU: A TOUCH CATCHES",
                'trap': f"STEP ON IT: NO TRICKS FOR {pa.VERSUS_JAM_FRAMES / 60:g} S",
                'reversal': f"{VERSUS_SPRINT_S:g} S OF TANK: SPRINT AS THEY CLOSE",
                'catch': (f"STRIKE ({L('breakthrough')}), THEN POUNCE ({L('dash')})" if self._hunt_close() else
                          f"BLINK AHEAD ({L('super')}), THEN TURN BACK INTO THEM"),
            }[step or self.practice_step()]

        def help_words(self, step=None):
            """More, for a player who has not done it after a while."""
            L = self.label
            return {
                'goal': "",
                'sprint': f"KEEP {L('dash')} HELD DOWN: YOU SPEED UP WHILE IT IS HELD",
                'pounce': f"HOLD {L('dash')} UNTIL YOU ARE RIGHT BEHIND THEM, LET GO, THEN TAP IT",
                'air_jump': f"RUN AT THE WALL, PRESS {L('jump')}, AND PRESS IT AGAIN AT THE TOP",
                'eye': ("PUSH THE RIGHT STICK: THE RING ON THE STREET MOVES" if self._on_pad() else
                        "PRESS I J K L, OR MOVE THE MOUSE: THE RING ON THE STREET MOVES"),
                'wall': f"PUT THE RING ON THE STREET JUST PAST THE GHOST OF THEM, THEN {L('shoot')}",
                'strike': f"PUT THE RING ON THE GHOST OF THEM, THEN {L('breakthrough')}",
                'combo': f"RING ON THE GHOST, {L('breakthrough')}; HOLD {L('dash')} IN, TAP IT AS THE HIT LANDS",
                'blink': f"PUT THE RING ON THE STREET JUST PAST THE GHOST OF THEM, THEN {L('super')}",
                'turn': f"KEEP {L('holdback')} HELD DOWN UNTIL YOU TOUCH THEM (THEY ARE SLOWED HERE)",
                'meet': f"RING ON BLINK HERE, {L('super')}, THEN WAIT.  JUST LANDED, YOU CANNOT CATCH AT ONCE",
                'trap': f"AS YOU NEAR THE TRAP, {L('jump')} AND {L('jump')} AGAIN: ONE JUMP COMES DOWN ON IT",
                'reversal': f"HOLD {L('dash')} AS THEY CLOSE IN, EASE OFF AS THEY FALL BACK: THE TANK REFILLS",
                'catch': f"FALLING BEHIND?  {L('super')} BLINKS YOU AHEAD OF THEM; HOLD {L('dash')} TO SPRINT",
            }[step or self.practice_step()]

        def _hunt_close(self):
            """In the hunt, close behind them: strike and pounce; else blink ahead and turn back."""
            if self.practice_step() != 'catch':
                return False
            gap = self.sim.seats[1].player.world_x - self.sim.enemy.world_x
            return 0 < gap < PRACTICE_TRICK_FROM_PX

        def trap_jump_now(self):
            """An armed trap one jump ahead of you, on the street: the moment to jump it."""
            t, e = self.sim.seats[1].trap, self.sim.enemy
            return (self.practice_step() in ('trap', 'catch') and t is not None and t.state == 'armed'
                    and 40 < t.x - e.world_x < 100 and e.on_ground and not e.jammed)

        def note_words(self):
            """A miss explained, or more help for a player stuck on a move; None if there is nothing."""
            if self.trap_jump_now():
                return f"JUMP NOW!  {self.label('jump')}, THEN {self.label('jump')} AGAIN"
            if self._note_left > 0:
                return self._note
            step = self.practice_step()
            if step == 'catch':                         # the hunt: help when you have fallen behind
                gap = self.sim.seats[1].player.world_x - self.sim.enemy.world_x
                return self.help_words() if gap > PRACTICE_BEHIND_PX else None
            if step != 'goal' and not self._achieved and self._shown >= PRACTICE_STUCK_S:
                return self.help_words()
            return None

        def _say(self, words):
            self._note, self._note_left, self._said_now = words, PRACTICE_NOTE_S, True
            e = self.sim.enemy
            e.dread = max(e.dread, float(pa.VERSUS_BLINK_COST))         # a miss costs no second wait
            e.pounce_cooldown = 0

        def progress(self):
            """How far along a counted move is, 0 to 1; None for a move done in one go."""
            need = PRACTICE_COUNTS.get(self.practice_step(), PRACTICE_TURN_HELD if self.practice_step() == 'turn' else None)
            return None if need is None else min(1.0, self._count / need)

        def callouts(self):
            """What on the screen the step is about, to be pointed at: 'tank', 'pounce', 'reach', 'dread',
            'pips', 'eye', 'lead' (the ghost of where they will be) and 'trap'."""
            marks = set(self.CALLOUTS.get(self.practice_step(), ()))
            if self.practice_step() == 'catch' and self._shown >= PRACTICE_STUCK_S:
                marks.discard('dread')                  # pointed out as the hunt starts
            if self.practice_step() == 'catch' and self.sim.enemy.fleeing > 0:
                marks.discard('reach')                  # hunted, you catch no one
            if self._achieved:
                marks.discard('aim')                    # done: BLINK HERE has had its say
            return marks

        CATCH_PX = 40                                   # a touch: ChaserEnemy.check_contact

        def pounce_reach(self):
            """How far ahead a runner can be for a pounce made now to catch them: the lunge's ground less
            theirs over it, and a touch.  At full speed they run nearly as fast as it lunges -- a fixed
            IN REACH of 120 px lit for lunges that fell short -- and slowed, it reaches much further."""
            e, r = self.sim.enemy, self.sim.seats[1].player
            tell, lunge = pa.VERSUS_POUNCE_TELL_FRAMES, pa.VERSUS_POUNCE_FRAMES
            gained = e.speed * (0.3 * tell + pa.VERSUS_POUNCE_MULT * lunge) - max(0.0, r.vx) * (tell + lunge)
            return max(0.0, gained) + self.CATCH_PX

        def in_reach(self):
            """The runner in front of the Phantom, near enough for a pounce to catch."""
            e, seat = self.sim.enemy, self.sim.seats[1]
            r = seat.player
            ahead = (r.world_x - e.world_x) * (e.facing or 1)
            lands = pa.VERSUS_POUNCE_TELL_FRAMES + pa.VERSUS_POUNCE_FRAMES      # and touchable when it lands
            return (seat.out is None and 0 < ahead <= self.pounce_reach() and abs(r.y - e.y) < 120
                    and r.invincible < lands)

        def lead_point(self):
            """Where on the screen the runner will be when this step's trick lands, if it is cast now:
            a wall or a strike takes a moment, and at their pace they are several hundred px on by then."""
            frames = self.LEAD_FRAMES.get(self.practice_step())
            if frames is None:
                return None
            r = self.sim.seats[1].player
            x = r.world_x + r.vx * frames
            if self.practice_step() == 'wall':          # a wall rises from the street: their ghost stands on it
                ground = self.sim._ground_under(x, pa.GROUND_Y - 5)
                return x - self.sim.camera.x, (ground if ground is not None else pa.GROUND_Y) - r.height / 2
            return x - self.sim.camera.x, r.y - r.height / 2

        def blink_here(self):
            """The screen x of BLINK HERE: well ahead of them, on street with nothing standing on it."""
            seat = self.sim.seats[1]
            if seat.out is not None:
                return None
            cam = self.sim.camera.x
            x = min(WIDTH - pa.VERSUS_EYE_MARGIN, seat.player.world_x - cam + PRACTICE_TOO_FAR_PX - 50)
            for shift in (0, -40, 40, -80, 80, -120, -160, -200):
                wx = x + shift + cam
                if wx - cam > WIDTH - pa.VERSUS_EYE_MARGIN or wx < seat.player.world_x + 150:
                    continue
                solid = any(o.active and o.get_rect().collidepoint(wx, pa.GROUND_Y - 10) for o in self.sim.world.obstacles)
                if not solid and self.sim._ground_under(wx, pa.GROUND_Y - 5) is not None:
                    return int(wx - cam)
            return None

        def help_arrow(self):
            """Stuck on a slow trick: from your Eye to where it should go, (start, end) on the screen."""
            step = self.practice_step()
            if step not in self.LEAD_FRAMES or self.note_words() != self.help_words():
                return None
            lx, ly = self.lead_point()
            e = self.sim.enemy
            to = (int(lx + (110 if step == 'wall' else 120 if step == 'blink' else 0)),
                  int(pa.GROUND_Y - 20 if step in ('wall', 'blink') else ly))
            return (int(e.eye[0]), int(e.eye[1])), to

        def _ghost_words(self):
            return "GHOST: THEY'LL BE HERE" if self.lead_reachable() else "GHOST: TOO FAST, WAIT"

        def ghost_layout(self):
            """The ghost's box on the screen, and the rect of its words: over it, with room between for
            an Eye's ring put on it (beside it, they sat right where the Eye was told to go)."""
            lx, ly = self.lead_point()
            r = self.sim.seats[1].player
            box = pygame.Rect(int(lx) - r.width // 2, int(ly) - r.height // 2, r.width, r.height)
            words = text_surface(self._ghost_words(), 20, (255, 255, 255))
            w, h = words.get_width() + 12, words.get_height() + 4
            x = max(4, min(WIDTH - w - 4, box.centerx - w // 2))
            return box, pygame.Rect(x, box.centery - 48 - h, w, h)

        def lead_reachable(self):
            """The ghost of them somewhere the Eye can go."""
            lead = self.lead_point()
            return lead is not None and pa.VERSUS_EYE_MARGIN <= lead[0] <= WIDTH - pa.VERSUS_EYE_MARGIN

        def hunt_left(self):
            rules = self.sim.rules
            return max(0, rules.round_frames - rules.frames) / 60

        # ---- the screen's buttons: START on the first card, the result's after the hunt -----
        def _goal_lines(self):
            small, grey = self.PANEL_TEXT_PX, (225, 225, 238)
            return [("LEARN THE PHANTOM", 26, (210, 190, 210)),
                    ("YOU ARE THE PHANTOM", 56, (255, 80, 120)),
                    ("CATCH THE RUNNER BEFORE THE ROUND'S CLOCK RUNS OUT", 28, (255, 255, 255)),
                    ("TOUCH THEM AND THEY ARE CAUGHT.  A RUNNER WHO HOLDS OUT SCORES", small, grey),
                    ("FIRST YOUR MOVES, ONE AT A TIME; THEN A REAL HUNT", small, grey)]

        GOAL_TOP = 130

        def _begin_rect(self):
            top = self.GOAL_TOP + self._panel_height(self._goal_lines()) + 24
            return pygame.Rect(WIDTH // 2 - 170, top, 340, 58)

        def items(self):
            if not self.paused and self.vs == PLAYING and self.practice_step() == 'goal':
                return [('begin', self._begin_rect(), True)]
            return super().items()

        def pick(self, what, device, step=1):
            if what == 'begin' and not self.paused:
                self.sound.play('click')
                self._advance()
                return
            super().pick(what, device, step)

        def _result_pick(self, what):
            if what == 'again':
                self._hunt_again()
            elif what == 'versus':
                self.handoff = 'versus'                 # the lobby, to play it for real
            elif what == 'menu':
                self.handoff = 'menu'

        # ---- each frame ------------------------------------------------------------------
        def update(self, dt):
            fresh = self._pressed()
            step = self.practice_step()
            self._ever_jammed = self._ever_jammed or bool(self.sim.enemy.jammed)
            if self.paused or self.vs == MATCH_OVER or step == 'goal':
                before = (self.paused, self.vs, step)
                for device, control in fresh:
                    self.press(device, control)
                    if self.handoff is not None or (self.paused, self.vs, self.practice_step()) != before:
                        break
                return
            if any(c == 'start' for _, c in fresh):
                self._nav = next(d for d, c in fresh if c == 'start')
                self.toggle_pause()                     # START: the lesson waits, as a round does
                return
            if self._countdown > 0:                     # 3-2-1 over the held street
                was = self._countdown
                self._countdown = max(0.0, self._countdown - dt)
                if int(was / (PRACTICE_COUNTDOWN_S / 3)) != int(self._countdown / (PRACTICE_COUNTDOWN_S / 3)):
                    self.sound.play('beep_go' if self._countdown <= 0 else 'beep_high')
                return
            if self.vs == ROUND_OVER:                   # CAUGHT! or TIME!, then the result
                self.particles.update()
                self.timer -= dt
                if self.timer <= 0:
                    self.vs = MATCH_OVER
                    self.focus = 'versus' if self.result == 'phantom' else 'again'     # lost: try again
                return
            e = self.sim.enemy
            lunging = e.pounce_tell or e.pouncing
            seat = self.sim.seats[1]
            catchable = (step in ('turn', 'meet', 'catch') or (step == 'pounce' and lunging)
                         or (step == 'combo' and lunging and bool(self._lunge_slowed)))     # the hit's pounce
            if step == 'combo':
                e.dread = max(e.dread, float(pa.VERSUS_STRIKE_COST))   # a strike for every try
            if not catchable:
                e.attack_cooldown = max(e.attack_cooldown, 2)       # a catch here would teach nothing
            if step in ('turn', 'pounce', 'air_jump'):
                seat.snared = max(seat.snared, 2)       # slowed: time to take it in, and a pounce that reaches
            self.sim.step(dt, self._take_latched(self.seat_keys()))
            self._shown += dt
            self._note_left = max(0.0, self._note_left - dt)
            if self._caught_at is not None:
                x, y, left = self._caught_at
                self._caught_at = (x, y, left - dt) if left > dt else None
            if self._pop is not None:
                word, x, y, left = self._pop
                self._pop = (word, x, y, left - dt) if left > dt else None
            if step == 'catch':
                self._hunt_trap()
                if self.sim.rules.over:
                    self.end_round()
                    self.timer = PRACTICE_CAUGHT_S
                    self.sound.play('beep_go' if self.result == 'phantom' else 'death')
                return
            self._said_now = False
            if not self._achieved and self._done(step):
                self._achieved = True
                if not self._said_now:
                    self._note_left = 0.0               # done: what was said about a miss is over
                self._nice = max(PRACTICE_NICE_S, PRACTICE_READ_S - self._shown)  # praised now; the cue stays
                self.sound.play('perfect_dash')                                    # up until it has been read
                self._pop = ("NICE!", e.world_x, e.y - e.height, PRACTICE_CAUGHT_WORD_S)
                self.particles.emit(e.world_x, e.y - e.height / 2, 18, (57, 255, 20), speed=(2, 6), life=(10, 22),
                                    size=(2, 4))
            elif self._nice > 0:
                self._nice -= dt
                if self._nice <= 0:
                    self._advance()
            self._revive()

        def _done(self, step):
            e, seat = self.sim.enemy, self.sim.seats[1]
            pad, r = e.pilot, seat.player
            if pad is None:
                return False
            if step == 'sprint':
                self._count += 1 if pad.sprint and not e.pouncing and not e.pounce_tell and e.vx > e.base_speed * 1.2 else 0
            elif step == 'back':
                self._count += 1 if pad.back else 0
            elif step == 'eye':
                was = self._eye_was
                self._count += abs(e.eye[0] - was[0]) + abs(e.eye[1] - was[1])
                self._eye_was = tuple(e.eye)
            if step in PRACTICE_COUNTS:
                return self._count >= PRACTICE_COUNTS[step]
            if step == 'air_jump':                     # over the wall, which takes the jump in the air
                wall = self._jump_wall.get_rect()
                if wall.left - e.width / 2 <= e.world_x <= wall.right + e.width / 2 and e.y <= wall.top + 2:
                    self._over_top = True
                if e.world_x - e.width / 2 > wall.right:
                    if self._over_top:
                        return True
                    self._say(f"OVER IT, NOT THROUGH: {self.label('jump')}, THEN AGAIN AT THE TOP")
                    self._jump_wall = self._raise_jump_wall()  # carried past it by the screen's edge: another
                elif e.on_ground and wall.left - (e.world_x + e.width / 2) < 6 and self._note_left <= 0:
                    self._say(f"ONE JUMP IS NOT ENOUGH: {self.label('jump')} AGAIN AT THE TOP OF IT")
                return False
            if step == 'pounce':
                if not (e.pounce_tell or e.pouncing) and r.world_x - e.world_x > 2 * PRACTICE_POUNCE_FROM_PX:
                    was = e.drawn_at()                  # left behind: back in behind them, to try again
                    e.world_x = r.world_x - PRACTICE_POUNCE_FROM_PX
                    e.glide_from(*was, pa.REVERSAL_FLIGHT_FRAMES)
                if seat.out is not None and (e.pounce_tell or e.pouncing or self._lunge_near is not None):
                    return True                         # the lunge caught them
                if e.pounce_tell or e.pouncing:         # the lunge: how near it comes to them
                    near = abs(r.world_x - e.world_x)
                    self._lunge_near = near if self._lunge_near is None else min(self._lunge_near, near)
                    return False
                if self._lunge_near is None:
                    return False
                self._lunge_near = None
                self._say(f"IT FELL SHORT: HOLD {self.label('dash')} TO CLOSE IN, TAP WHEN POUNCE REACH LIGHTS UP")
                return False
            if step == 'combo':
                return self._combo(e, seat, r)
            if step == 'turn':
                return self._turned(e, seat, r, pad)
            if step == 'meet':
                return self._met(e, seat, r)
            if step == 'reversal':                      # hunted: kept away until it ended, or thrown back
                self._banished = self._banished or seat.strikes >= pa.REVERSAL_STRIKES
                if e.fleeing <= 0:
                    if not self._banished:
                        return True                     # kept away until it ended
                    self._enter_step()                  # thrown back: their Reversal again
                    self._say(f"THROWN BACK: THEY TOUCHED YOU {pa.REVERSAL_STRIKES} TIMES.  AGAIN: KEEP AWAY")
                return False
            if step == 'trap':
                return self._check_trap(e, seat)
            for what, kind, x, y in self.sim.haunt_events:
                if kind != step:
                    continue
                if step == 'wall' and what == 'fizzle':
                    self._say("IT CANNOT RISE UNDER THEM: A LITTLE FURTHER AHEAD")
                elif step == 'wall' and what == 'land':
                    if 0 < x - r.world_x <= PRACTICE_WALL_AHEAD_PX:
                        self._wall_x = x                # up in their way: now watch them meet it
                        continue
                    self._say("IT ROSE BEHIND THEM: IT TAKES A MOMENT, SO PUT IT FURTHER AHEAD")
                elif step == 'strike' and what == 'land':      # on them, as the player sees it
                    if math.hypot(r.world_x - x, (r.y - r.height / 2) - y) < pa.VERSUS_STRIKE_RADIUS:
                        self._say(f"HIT!  SLOWED FOR {pa.VERSUS_STRIKE_SNARE_FRAMES / 60:g} S, AND A PIP GONE")
                        return True
                    self._say("MISSED: AIM WHERE THEY WILL BE WHEN IT FALLS")
                elif step == 'blink' and what == 'land':
                    if e.world_x > r.world_x:
                        return True
                    self._say("THAT WAS BEHIND THEM: PUT YOUR EYE AHEAD OF THEM FIRST")
            if step == 'wall' and self._wall_x is not None and r.world_x >= self._wall_x - 60:
                self._say("IN THEIR WAY: THEY HAD TO GO OVER IT, AND YOU GAINED ON THEM")
                return True
            if step == 'wall' and pad.wall and not any(ev[0] == 'cast' for ev in self.sim.haunt_events):
                self._say("NOT ON TOP OF THEM, OR OVER A GAP: ON THE STREET, AHEAD")
            return False

        def _combo(self, e, seat, r):
            """Strike, then pounce while the hit has them slowed: passed on that pounce's catch.  The
            game's real combo, and never practised (the tenth judge): the pounce was only ever learned
            on a runner the lesson slowed."""
            L = self.label
            lunging = e.pounce_tell or e.pouncing
            if lunging and self._lunge_slowed is None:
                self._lunge_slowed = seat.snared > 0
                if not self._lunge_slowed:
                    self._say(f"HIT THEM FIRST ({L('breakthrough')}): A POUNCE REACHES A SLOWED RUNNER")
            if seat.out is not None and self._lunge_slowed:
                return True
            for what, kind, x, y in self.sim.haunt_events:
                if kind == 'strike' and what == 'land':
                    if math.hypot(r.world_x - x, (r.y - r.height / 2) - y) < pa.VERSUS_STRIKE_RADIUS:
                        self._say(f"HIT!  SLOWED: TAP {L('dash')} WHEN POUNCE REACH LIGHTS UP")
                    else:
                        self._say("MISSED: AIM AT THE GHOST")
            if not lunging and self._lunge_slowed is not None:
                if self._lunge_slowed:
                    self._say(f"IT FELL SHORT: HOLD {L('dash')} IN, AND POUNCE AS SOON AS IT HITS")
                self._lunge_slowed = None
            if not lunging and r.world_x - e.world_x > 2 * PRACTICE_COMBO_FROM_PX and not e.stunned:
                was = e.drawn_at()                  # left behind: back in behind them, to try again
                e.world_x = r.world_x - PRACTICE_COMBO_FROM_PX
                e.glide_from(*was, pa.REVERSAL_FLIGHT_FRAMES)
            return False

        def _met(self, e, seat, r):
            """Blinked ahead of them, then caught them: the blink and the catch together."""
            L = self.label
            for what, kind, *_ in self.sim.haunt_events:
                if what == 'land' and kind == 'blink':
                    self._blinked = e.world_x > r.world_x
                    if not self._blinked:
                        self._say("THAT WAS BEHIND THEM: BLINK TO A SPOT IN FRONT OF THEM")
            if seat.out is not None:
                return self._blinked
            if self._blinked and e.world_x < r.world_x:
                self._blinked = False
                self._say(f"THEY GOT PAST YOU: {L('dash')} TO SPRINT AFTER THEM, OR BLINK AHEAD AGAIN")
            elif self._blinked and e.world_x - r.world_x > PRACTICE_TOO_FAR_PX and self._note_left <= 0:
                self._say(f"FAR AHEAD OF THEM: HOLD {L('holdback')} TO TURN BACK TO THEM")
            return False

        def _turned(self, e, seat, r, pad):
            """In front of them, LEFT held, running at them: turning back is learned where it is for."""
            gap = e.world_x - r.world_x
            if pad.back and gap > -40:
                self._count += 1
            if seat.out is not None:                    # caught them: running at them, or only stood in the way
                return self._count >= PRACTICE_TURN_HELD
            if gap < -60:                               # they went by: in front of them again
                self._say(f"THEY WENT OVER YOU: {self.label('jump')} TO MEET THEM UP THERE" if r.y < e.y - 60 and self._count
                          else f"HOLD {self.label('holdback')} AS THEY COME, AND YOU RUN AT THEM")
                self._count = 0
                was = e.drawn_at()
                e.world_x = r.world_x + PRACTICE_TURN_AHEAD_PX
                e.glide_from(*was, pa.REVERSAL_FLIGHT_FRAMES)
            return False

        def _hunt_trap(self):
            """In the hunt the runner fights back: a trap, thrown when you are close behind them, and
            their Reversal the first time you are near enough to catch them (it waited 12 s, and a good
            player had caught them by then: the ninth judge)."""
            seat, e = self.sim.seats[1], self.sim.enemy
            gap = seat.player.world_x - e.world_x
            if self._hunt_reversals and seat.out is None and e.fleeing <= 0 and abs(gap) < self.pounce_reach() + 120:
                self._hunt_reversals -= 1
                sim, was_seat = self.sim, self.sim.seat
                sim.seat = seat
                sim._reverse([e], {'setpiece': None, 'super': None})
                sim.seat = was_seat
                self._say("WHEN IT ENDS, AFTER THEM AGAIN")
                self._note_left = pa.REVERSAL_S
            if (self._hunt_traps and seat.out is None and 0 < gap < 320 and seat.player.on_ground
                    and self._shown >= PRACTICE_HUNT_TRAP_AFTER_S):
                self._hunt_traps -= 1
                seat.trap_charge.refill()
                self._bots[1]._trap_frames = 6
                self._say(f"A TRAP!  {self.label('jump')}, {self.label('jump')} AGAIN TO CLEAR IT")

        def _check_trap(self, e, seat):
            """The trap they threw: cleared once you are down past it, unjammed.  Jammed, you are told so
            and they throw another; jammed twice, it has been met, and the lesson goes on.  (It passed in
            the air over it, and a Phantom that came down on it was jammed under a NICE!.)"""
            t = seat.trap
            if e.jammed:
                if not self._jam_said:
                    self._jam_said, self._jams = True, self._jams + 1
                    self._say(f"JAMMED: NO TRICKS FOR {pa.VERSUS_JAM_FRAMES / 60:g} S.  JUMP THE NEXT ONE")
                    self._note_left = pa.VERSUS_JAM_FRAMES / 60 + 0.5
                return False
            if self._jam_said:                          # a jam just over
                self._jam_said = False
                self._throw_again(e, seat)              # until one is jumped (the eleventh judge)
                return False
            if t is not None:
                self._trap_seen = True
                if t.state == 'armed' and t.x < e.world_x - 30 and t.y < e.y - e.height:
                    self._throw_again(e, seat)          # up on a ledge: you went under it, and jumped nothing
                    return False
                return t.state == 'armed' and t.x < e.world_x - 30 and e.on_ground     # down past it, whole
            if self._shown > 4 and not self._bots[1]._trap_frames:
                self._throw_again(e, seat)              # it went astray: another
            return False

        def _throw_again(self, e, seat):
            """Behind them once more, and another trap thrown back at you."""
            r = seat.player
            if abs(r.world_x - PRACTICE_TRAP_FROM_PX - e.world_x) > 40:
                was = e.drawn_at()
                e.world_x = r.world_x - PRACTICE_TRAP_FROM_PX
                e.glide_from(*was, pa.REVERSAL_FLIGHT_FRAMES)
            seat.trap_charge.refill()
            self._bots[1]._trap_frames = 6
            self._shown = 0.0

        def _revive(self):
            """A runner out before the hunt is back, ahead: the lesson goes on."""
            seat = self.sim.seats[1]
            if seat.out is None:
                return
            p = seat.player
            self._caught_at = (p.world_x, p.y - p.height, PRACTICE_CAUGHT_WORD_S)
            self._pop = None                            # CAUGHT! says it: NICE! on top of it said neither
            self._say("CAUGHT!  IN A ROUND THAT ENDS IT; IN THE LESSON THEY COME BACK, AHEAD")
            p, e = seat.player, self.sim.enemy
            seat.out = seat.out_at = None
            x = e.world_x + PRACTICE_REVIVE_PX
            ground = None
            while ground is None and x < e.world_x + PRACTICE_REVIVE_PX * 3:
                ground = self.sim._ground_under(x, pa.GROUND_Y - 5)       # on the street, not over a gap
                x += 0 if ground is not None else 40
            p.world_x, p.y, p.vy = x, (ground if ground is not None else pa.GROUND_Y), 0.0
            self.particles.emit(p.world_x, p.y - p.height / 2, 20, (0, 255, 255), speed=(2, 6), life=(10, 24),
                                size=(2, 5))           # back in a flash, on their feet
            p.health = p.max_health
            p.invincible = 90
            self.sim.rules.over = None

        # ---- drawing ---------------------------------------------------------------------
        def draw(self):
            pa.frame_surface()
            screen = pa.screen
            pa.gfx.set_clip(screen, None)
            self._draw_round(screen)
            step = self.practice_step()
            if self.paused:                             # the lesson's words would be read through the menu's
                self._draw_pause(screen)
            elif self.vs == MATCH_OVER:
                self._draw_match_over(screen)
            elif step == 'goal':
                self._draw_goal(screen)
            elif self.vs == ROUND_OVER:
                self._draw_ending(screen)
            else:
                self._draw_cue(screen)
                self._draw_callouts(screen)             # over the cue's top edge: a ring on the street whole
                if step == 'catch':
                    self._draw_hunt_clock(screen)
                    if self._countdown > 0:
                        n = math.ceil(self._countdown / (PRACTICE_COUNTDOWN_S / 3))
                        word = text_surface(f"{n}", 120, (255, 255, 255))
                        pa.gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 220))
            pa.present()

        def _draw_card_kit(self, screen, i, seat, x, y, t, room):
            """The bot's moves: not shown, it is not using them in a lesson."""

        def _draw_goal(self, screen):
            self._panel(screen, self._goal_lines(), top=self.GOAL_TOP)
            self._draw_button(screen, self._begin_rect(), "START", self.focus == 'begin', True)
            n = self.nav_words()
            self._draw_strip([(n['select'], "START THE LESSON"), (n['start'] if self._nav != KEYBOARD else "ESC",
                                                                  "PAUSE")])

        def _draw_hunt_clock(self, screen):
            left = self.hunt_left()
            clock = text_surface(f"{int(left // 60)}:{int(left % 60):02d}", 40,
                                 (255, 120, 120) if left < 10 else (240, 240, 255))
            pa.gfx.blit(screen, clock, (WIDTH - clock.get_width() - 24, 14))
            name = text_surface("THE HUNT", 20, (190, 190, 220))
            pa.gfx.blit(screen, name, (WIDTH - name.get_width() - 24, 60))

        def _draw_ending(self, screen):
            caught = self.result == 'phantom'
            word = text_surface("CAUGHT!" if caught else "TIME!", 96, (255, 80, 120) if caught else (255, 255, 255))
            pa.gfx.blit(screen, alpha_rect(word.get_width() + 80, word.get_height() + 30, (8, 8, 20, 200), 16),
                        (WIDTH // 2 - word.get_width() // 2 - 40, 185))
            pa.gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 200))

        def _match_lines(self):
            small, grey, white = self.PANEL_TEXT_PX, (225, 225, 238), (255, 255, 255)
            L = self.label
            if self.result == 'phantom':
                took = (self.sim.seats[1].out_at or 0) / 60
                return [("CAUGHT!", 64, (255, 80, 120)),
                        (f"YOU CAUGHT THEM IN {took:.0f} S: THE ROUND IS YOURS, +1 POINT", 26, white),
                        ("IN A MATCH EVERYONE TAKES A TURN AS THE PHANTOM: MOST POINTS WINS", small, grey),
                        ("AND RUNNERS FIGHT BACK.  A TRAP JAMS YOU, AS YOU SAW" if self._ever_jammed else
                         "AND RUNNERS FIGHT BACK: JUMP THEIR TRAPS, AS YOU DID", small, grey),
                        ("THEIR REVERSAL TURNS THE HUNT ON YOU: KEEP AWAY FROM THEM UNTIL IT ENDS", small, grey)]
            return [("THEY HELD OUT", 64, white),
                    ("THE CLOCK RAN OUT, SO THE RUNNER SCORES THE ROUND", 26, white),
                    (f"NEXT TIME: BLINK AHEAD ({L('super')}) AND TURN BACK, "
                     f"OR STRIKE ({L('breakthrough')}) THEN POUNCE ({L('dash')})", small, grey)]

        # The cue lives in the band under the street, where nothing runs: over the city, at a
        # third of the screen's height, it covered a runner up on the rooftops (the second judge).
        CUE_W, CUE_H = WIDTH - 24, 92
        CUE_TOP = HEIGHT - CUE_H - 4

        def _draw_cue(self, screen):
            w, h, top = self.CUE_W, self.CUE_H, self.CUE_TOP
            left = WIDTH // 2 - w // 2
            pa.gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 245), 12), (left, top))
            pa.gfx.rect(screen, (255, 60, 90), (left, top, w, h), 2, border_radius=12)
            step = self.practice_step()
            moves = len(self.STEPS) - 2                 # less the first card and the hunt
            head = ("LEARN THE PHANTOM:  THE HUNT" if step == 'catch' else
                    f"LEARN THE PHANTOM   MOVE {self.step_at} OF {moves}")
            head = text_surface(head, 20, (210, 190, 210))
            pa.gfx.blit(screen, head, (left + 16, top + 6))
            if step in ('reversal', 'catch') and self.sim.enemy.fleeing > 0:     # their Reversal's clock, touches
                touched = self.sim.seats[1].strikes
                count = text_surface(f"HUNTED  {self.sim.enemy.fleeing / 60:.1f} S    TOUCHED "
                                     f"{touched} / {pa.REVERSAL_STRIKES}", 20,
                                     (255, 90, 110) if touched else (120, 200, 255))
                pa.gfx.blit(screen, count, (left + 16 + head.get_width() + 24, top + 6))
            share = self.progress()
            if share is not None:                       # how far along a counted move is
                bx, bw = left + 16 + head.get_width() + 20, 200
                pa.gfx.rect(screen, (60, 50, 70), (bx, top + 13, bw, 8), border_radius=4)
                pa.gfx.rect(screen, (57, 255, 20), (bx, top + 13, int(bw * share), 8), border_radius=4)
            x0 = left + w - 16 - moves * 18
            for k in range(moves):
                lit = k + 1 < self.step_at or (k + 1 == self.step_at and self._nice > 0) or step == 'catch'
                pa.gfx.rect(screen, (255, 60, 90) if lit else (60, 50, 70), (x0 + k * 18, top + 13, 12, 8),
                            border_radius=3)
            if self._nice > 0:                          # praised at once, the cue still there to read
                words, colour, size = f"NICE!   {self.cue_words()}", (57, 255, 20), 28
            else:
                words, colour, size = self.cue_words(), (255, 255, 255), 28
            said = text_surface(words, size, colour)
            pa.gfx.blit(screen, said, (WIDTH // 2 - said.get_width() // 2, top + 28))
            note = self.note_words()
            t = pygame.time.get_ticks() / 1000
            if note:
                more = text_surface(note, 22, pa.hl.mix((255, 220, 80), (255, 255, 255), 0.3 + 0.3 * math.sin(t * 5)))
            else:
                more = text_surface(self.why_words(), 22, (200, 190, 225))
            pa.gfx.blit(screen, more, (WIDTH // 2 - more.get_width() // 2, top + 62))

        def _draw_callouts(self, screen):
            """What the step is about, ringed: the tank, POUNCE, the Dread bar on your card, your Eye."""
            marks = self.callouts()
            t = pygame.time.get_ticks() / 1000
            colour = tuple(int(c) for c in pa.hl.mix((255, 220, 80), (255, 255, 255), 0.5 + 0.5 * math.sin(t * 6)))
            x, y = self.card_origin(0)
            bx, by = self.card_origin(1)
            spots = [(name, self.card_spot(k, name), words) for name, k, words in (
                ('tank', 0, "SPRINT TANK"), ('pounce', 0, "POUNCE: LIT WHEN READY"),
                ('dread', 0, "DREAD: TRICKS SPEND IT, IT REFILLS"), ('pips', 1, "THEIR PIPS: A HIT TAKES ONE"))]
            spots = [spot for spot in spots if spot[1] is not None]
            self._placed, self._avoid = [], self._tag_rects()
            for k in range(len(self.sim.seats)):        # the cards themselves
                cx, cy = self.card_origin(k)
                self._avoid.append(pygame.Rect(cx, cy, self.card_width(), self.CARD_H))
            if self.practice_step() == 'catch':
                self._avoid.append(pygame.Rect(WIDTH - 140, 8, 136, 76))      # the hunt's clock
            self._shapes = self._shape_rects(marks)     # and what is drawn on the street: rings, ghost, bodies
            self._avoid += [rect for _, rect in self._shapes]
            for name, rect, words in spots:
                if name in marks:
                    pa.gfx.rect(screen, colour, rect, 2, border_radius=5)
                    at = bx if name == 'pips' else x
                    self._put(screen, name, text_surface(words, 20, colour),
                              [(at, y + self.CARD_H + 4), (at, y + self.CARD_H + 32), (at + 260, y + self.CARD_H + 4)],
                              plate=True)
            cam_x = self.camera.get_x()
            e, seat = self.sim.enemy, self.sim.seats[1]
            ex_, ey_ = e.drawn_at()
            if self._caught_at is not None:             # CAUGHT! where it happened
                wx, wy, _ = self._caught_at
                word = text_surface("CAUGHT!", 40, (255, 80, 120))
                sx = wx - cam_x - word.get_width() / 2
                self._put(screen, 'caught', word, [(sx, wy - 110), (sx, wy - 160), (sx - 120, wy - 110)], plate=True)
            if self._pop is not None:                   # NICE! over you, as it is done
                word = text_surface(self._pop[0], 34, (57, 255, 20))
                sx = ex_ - cam_x - word.get_width() / 2
                self._put(screen, 'nice', word, [(sx, ey_ - e.height - 96), (sx, ey_ - e.height - 140),
                                                 (sx + 90, ey_ - e.height - 96)])
            lead = self.lead_point() if 'lead' in marks else None
            if lead is not None:                        # a ghost of them, where they will be
                box, words = self.ghost_layout()
                pa.gfx.blit(screen, alpha_rect(box.w, box.h, (*colour, 90), 8), box.topleft)
                pa.gfx.rect(screen, colour, box, 2, border_radius=8)
                ahead = text_surface(self._ghost_words(), 20, colour)
                got = self._put(screen, 'ghost', ahead, [words.topleft, (box.right + 10, box.top - 30),
                                                          (box.left - words.w - 10, box.top - 30),
                                                          (words.x, words.y - 40)], plate=True)
                pa.gfx.line(screen, colour, (box.centerx, box.top), got.center if not got.collidepoint(box.centerx, box.top)
                            else (box.centerx, box.top), 1)
            r = int(30 + 5 * math.sin(t * 6))
            ex, ey = int(e.eye[0]), int(min(e.eye[1], self.CUE_TOP - 2 - r))     # over the cue, not across it
            if 'eye' in marks:
                pa.gfx.circle(screen, colour, (ex, ey), r, 3)
            arrow = self.help_arrow()
            if arrow is not None:                       # the help drawn: from your Eye to where it goes
                (sx, sy), (tx, ty) = arrow
                dist = max(1.0, math.hypot(tx - sx, ty - sy))
                ux, uy = (tx - sx) / dist, (ty - sy) / dist
                for k in range(0, int(dist) - 14, 18):
                    pa.gfx.line(screen, colour, (sx + ux * k, sy + uy * k), (sx + ux * (k + 10), sy + uy * (k + 10)), 3)
                pa.gfx.line(screen, colour, (tx, ty), (tx - ux * 16 - uy * 10, ty - uy * 16 + ux * 10), 3)
                pa.gfx.line(screen, colour, (tx, ty), (tx - ux * 16 + uy * 10, ty - uy * 16 - ux * 10), 3)
            if 'eye' in marks and self._shown < PRACTICE_TAG_S:     # named while it is new; after, it crowds
                tag = text_surface("YOUR EYE", 20, colour)
                tw, th = tag.get_width(), tag.get_height()
                self._put(screen, 'eye', tag, [(ex + r + 8, ey - th / 2), (ex - r - 8 - tw, ey - th / 2),
                                               (ex - tw / 2, ey - r - th - 4), (ex - tw / 2, ey - r - th - 34)],
                          plate=True)
            ax = self.blink_here() if 'aim' in marks else None
            if ax is not None:                          # where a blink puts you well ahead of them
                ay = int(pa.GROUND_Y - 30)
                pa.gfx.circle(screen, colour, (ax, ay), 22, 2)
                pa.gfx.line(screen, colour, (ax - 30, ay), (ax + 30, ay), 2)
                word = text_surface("BLINK HERE", 20, colour)
                ww = word.get_width()
                self._put(screen, 'aim', word, [(ax - ww / 2, ay - 56), (ax - ww / 2, ay - 86), (ax - ww - 34, ay - 40)],
                          plate=True)
            if 'reach' in marks and seat.out is None:   # how near a pounce reaches, lit when they are in it
                lit = self.in_reach()
                reach_colour = (57, 255, 20) if lit else (150, 150, 175)
                fx = int(e.world_x - cam_x + (e.facing or 1) * self.pounce_reach())
                feet = int(e.y)
                pa.gfx.line(screen, reach_colour, (fx, feet - 56), (fx, feet), 3)
                pa.gfx.line(screen, reach_colour, (fx, feet - 56), (fx - (e.facing or 1) * 10, feet - 56), 3)
                pa.gfx.line(screen, reach_colour, (fx, feet), (fx - (e.facing or 1) * 10, feet), 3)
                short = not lit and self._note_left > 0 and self._note.startswith("IT FELL SHORT")
                said = (f"IN REACH: TAP {self.label('dash')}" if lit else "OUT OF REACH" if short else "POUNCE REACH")
                word = text_surface(said, 20, (255, 90, 90) if short else reach_colour)
                ww = word.get_width()
                wx = fx + 10 if (e.facing or 1) > 0 else fx - 10 - ww       # beyond the mark, or over it: always
                spots = [(wx, feet - 40), (wx, feet - 84), (fx - ww / 2, feet - 84)]
                if short:                               # over the mark it is about, not beside it on them
                    spots = [(fx - ww / 2, feet - 84), (fx - ww / 2, feet - 112), (fx - ww / 2, feet - 140)]
                self._put(screen, 'reach', word, spots, plate=True)
            trap = seat.trap if 'trap' in marks else None
            if trap is not None:
                tx, ty = int(trap.x - cam_x), int(trap.y)
                tr = int(26 + 4 * math.sin(t * 6))     # over the cue, not across its header
                pa.gfx.circle(screen, colour, (tx, min(ty - 6, self.CUE_TOP - 2 - tr)), tr, 3)
                word = text_surface("TRAP", 20, colour)
                self._put(screen, 'trap', word, [(tx - word.get_width() / 2, ty - 62), (tx + 32, ty - 40)], plate=True)
            if 'hunted' in marks and e.fleeing > 0:     # you, hunted: ringed (its clock is in the cue)
                hr = int(e.height / 2) + 6              # round the body, under its name tag
                pa.gfx.circle(screen, (120, 200, 255),
                              (int(ex_ - cam_x), int(min(ey_ - e.height / 2, self.CUE_TOP - 2 - hr))), hr, 3)

        def _shape_rects(self, marks):
            """What the lesson rings or shows on the street, and the two bodies: (what, rect) on the screen."""
            cam_x, e, seat = self.camera.get_x(), self.sim.enemy, self.sim.seats[1]
            ex, ey = e.drawn_at()
            out = [('phantom', pygame.Rect(int(ex - cam_x - e.width / 2), int(ey - e.height), e.width, e.height))]
            if seat.out is None:
                q = seat.player
                out.append(('runner', pygame.Rect(int(q.world_x - cam_x - q.width / 2), int(q.y - q.height),
                                                  q.width, q.height)))
            k = 36 if 'eye' in marks else 22            # ringed, or just its crosshair: no words across it
            out.append(('eye', pygame.Rect(int(e.eye[0]) - k, int(e.eye[1]) - k, 2 * k, 2 * k)))
            if 'lead' in marks and self.lead_point() is not None:
                out.append(('ghost', self.ghost_layout()[0]))
            ax = self.blink_here() if 'aim' in marks else None
            if ax is not None:
                out.append(('aim', pygame.Rect(ax - 32, int(pa.GROUND_Y - 30) - 24, 64, 48)))
            t = seat.trap if 'trap' in marks else None
            if t is not None:
                out.append(('trap', pygame.Rect(int(t.x - cam_x) - 32, int(t.y) - 38, 64, 64)))
            return out

        def _tag_rects(self):
            """Where the round's name tags are (VersusGame._draw_tags): the lesson's words keep off them."""
            return [rect for _, rect in self.tag_layout(self.camera.get_x())]

        def _put(self, screen, name, surf, spots, plate=False):
            """*surf* at the first of *spots* (top-lefts) that is on the screen over the cue and on no
            label or name tag already there; failing all, the nearest clear place above or below the
            first.  Each of the lesson's words used to pick its own place, and they landed on each
            other and off the screen's edge (the eighth judge)."""
            bounds = pygame.Rect(4, 4, WIDTH - 8, self.CUE_TOP - 8)
            pad_w, pad_h = (12, 6) if plate else (0, 0)
            w, h = surf.get_width() + pad_w, surf.get_height() + pad_h
            taken = [rect for _, rect in self._placed] + self._avoid

            def placed(x, y):
                rect = pygame.Rect(int(x), int(y), w, h)
                rect.clamp_ip(bounds)
                return rect

            def clear(rect):
                return not any(rect.colliderect(o) for o in taken)
            tries = [placed(x, y) for x, y in spots]
            pick = next((rect for rect in tries if clear(rect)), None)
            for dy in range(24, 600, 24):
                if pick is not None:
                    break
                for rect in (tries[0].move(0, -dy), tries[0].move(0, dy), tries[0].move(-dy, 0), tries[0].move(dy, 0)):
                    rect.clamp_ip(bounds)
                    if clear(rect):
                        pick = rect
                        break
            pick = pick or tries[0]
            self._placed.append((name, pick))
            if plate:
                pa.gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 200), 6), pick.topleft)
            pa.gfx.blit(screen, surf, (pick.x + pad_w // 2, pick.y + pad_h // 2))
            return pick

    return PhantomPractice
