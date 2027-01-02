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

from phantom_chase import bots, glyphs, hands, hands_view, hud, netplay, versus
from phantom_chase.render import alpha_rect, text_surface
from phantom_chase.screen import HEIGHT, WIDTH
from phantom_chase.tuning import maxed_loadout as maxed_loadout_of_tuning

MAX_PLAYERS = 4
COLOURS = ('cyan', 'pink', 'gold', 'green')                 # SKIN_COLOURS names, P1-P4
RGB = ((0, 255, 255), (255, 60, 200), (255, 200, 50), (57, 255, 20), (255, 60, 90))   # the 5th: the room's bot Phantom
LOBBY, INTRO, PLAYING, ROUND_OVER, MATCH_OVER = 'lobby', 'intro', 'playing', 'round_over', 'match_over'
INTRO_S = 5.0               # the round's page: who is the Phantom and what each side presses
ROUND_OVER_S = 3.5
KEYBOARD = 'keyboard'
HIT_SAID = 60               # frames a runner's tag says how many pips they have left, once one is gone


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

    def outlined(words, px, colour, alpha=None):
        """Words with a dark edge, to be read over any part of the city."""
        key = (words, px, colour)
        surf = outlined.cache.get(key)
        if surf is None:
            top, under = text_surface(words, px, colour), text_surface(words, px, (8, 8, 20))
            surf = pa.gfx.surface((top.get_width() + 4, top.get_height() + 4), pygame.SRCALPHA)
            for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4), (2, 0), (0, 2), (4, 2), (2, 4)):
                pa.gfx.blit(surf, under, (dx, dy))
            pa.gfx.blit(surf, top, (2, 2))
            if len(outlined.cache) > 400:
                outlined.cache.clear()
            outlined.cache[key] = surf
        if alpha is not None and alpha < 255:
            surf = surf.copy()
            surf.set_alpha(max(0, int(alpha)))
        return surf
    outlined.cache = {}
    pa.gfx.on_scale_change(outlined.cache.clear)

    class VersusGame(pa.Game):
        """Local versus.  Its own screens (lobby, round, result) over the Game's machinery."""

        def __init__(self):
            super().__init__()
            self._go_at, self._go_break, self._go_settled = None, None, False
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
        # The key the sim reads for each thing a player can hold, a person's Phantom's moves and all
        SIM_KEY = {**{move: codes[0] for move, codes in hands.KEYS.items()}, **pa.DEFAULT_BINDINGS}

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

        # ---- a Phantom's keys, the same in HUNT: seven moves, each on a button of its own -----
        def pad_controls(self):
            return hands_view.pad_controls(pa, self.input)

        def key_controls(self):
            return hands_view.key_controls(pa, self.input)

        def phantom_keys(self, device):
            """The sim's keys a Phantom's player holds on *device*."""
            if device == KEYBOARD:
                pressed = self.input.with_taps(pygame.key.get_pressed())
                typed = self.input.device_keys(pressed, KEYBOARD)
                return ({self.SIM_KEY[a] for a in pa.ACTIONS if typed[pa.DEFAULT_BINDINGS[a]]}
                        | {self.SIM_KEY[move] for move, k in self.key_controls().items() if pressed[k]})
            found = self.input.pad(device)

            def on(control):
                try:
                    return found is not None and found.held(control)
                except (pygame.error, KeyError, IndexError):
                    return False
            held = {move: [(device, c) for c in controls if on(c)] for move, controls in self.pad_controls().items()}
            if not self.input.jump_held(device, held['jump']):      # its jump is pressed as a droid's is
                del held['jump']
            return {self.SIM_KEY[move] for move, controls in held.items() if controls}

        def device_of(self, i):
            """What player *i* plays on; online, whatever was last touched here."""
            if getattr(self, 'net', None) is not None:
                return next(iter(self.input.joysticks), KEYBOARD) if self.input.last_device == 'pad' else KEYBOARD
            devices = self.lobby.devices
            return devices[i] if i < len(devices) else KEYBOARD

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
                    device = self.lobby.devices[i]
                    out.append(pa.ActionKeys(self.phantom_keys(device)) if seat.role == pa.Seat.PHANTOM else
                               self.input.device_keys(pressed, device))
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
                self._pad_came_or_went(event)
                return True
            if self.vs == PLAYING and not self.paused:
                self.input.note_press(event)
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

        def _pad_came_or_went(self, event):
            """A player's pad gone in a round pauses it, and a pad plugged in takes the place of one that
            went: it comes back as a new one, and its player was left with no controls.  Online the
            match goes on, and reads whatever pad is here."""
            known = set(self.input.joysticks)
            self.input.handle_device(event)
            devices, here = self.lobby.devices, self.input.joysticks
            if event.type == pygame.JOYDEVICEREMOVED:
                if self.vs == LOBBY:
                    self.lobby.leave(event.instance_id)
                elif (event.instance_id in devices and getattr(self, 'net', None) is None and not self.paused
                        and self.vs in (INTRO, PLAYING, ROUND_OVER)):
                    self.toggle_pause()
                return
            gone = [i for i, d in enumerate(devices) if d != KEYBOARD and not isinstance(d, Bot) and d not in here]
            for i, new in zip(gone, [d for d in here if d not in known]):
                devices[i] = new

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
            self.sim.rules.open(self.sim)
            self._views = [hands_view.View() for _ in hunters]      # each Phantom, as it is shown
            self._seen_frame, self._pips_seen, self._hit_at = -1, {}, {}
            self._bots = {i: bots.make(seat.role, self.slot_level(i), self.match_seed + 7 * self.match.round + i)
                          for i, seat in enumerate(seats) if self.slot_level(i) is not None}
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
            self._go_at, self._go_break, self._go_settled = None, None, False      # the match's card breaks the screen as it comes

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

        def _control(self, action):
            """The pad's button for *action*: a player's own, 'super', 'breakthrough', or one of the Phantom's moves."""
            runner = {'super': pa.SUPER_PAD, 'breakthrough': pa.pad.BREAKTHROUGH}
            return runner[action] if action in runner else self.pad_controls()[action][0]

        def _button(self, i, action):
            """What player *i* presses for *action* (or 'super', 'breakthrough', or a Phantom's move) on their own device."""
            device = self.device_of(i)
            found = None if device == KEYBOARD else self.input.pad(device)
            if found is None:
                key = {'super': pa.SUPER_KEY, 'breakthrough': pa.BREAKTHROUGH_KEY, **self.key_controls()}.get(action)
                return pa.key_label(key if key is not None else self.input.bindings[action]).upper()
            return pa.pad.label(self._control(action), found.family)

        def keys_of(self, i, action):
            """What player *i* presses for *action* (_button), as glyphs: key caps, or their own pad's buttons."""
            device = self.device_of(i)
            found = None if device == KEYBOARD else self.input.pad(device)
            return [('key', self._button(i, action))] if found is None else [('pad', self._control(action), found.family)]

        # What each of the Phantom's moves does, to people
        DOES = {'dash': "Lunge, and catch them", 'shoot': "From close: they can jump it", 'stealth': "Only your outline shows",
                'rage': "You run faster", 'phase_shift': "Under the street. Again: up", 'ambush': "Come at them from ahead",
                'split': "A second you hunts too"}
        RUNNER_MOVES = ((('super',), "REVERSAL", "Turn the hunt round"), (('holdback', 'shoot'), "TRAP", "Hold the first, press the second"),
                        (('breakthrough',), "BREAKTHROUGH", "Smash through a bulkhead"))

        def intro_rows(self):
            """The round's page: [(whose, colour, [(keys, move, what it does)], a last line)], each side's keys on
            the devices its players hold."""
            hunters, people = self.match.phantom_seats(), range(self.match.players - bool(self.bot_phantom))
            out = []

            def shown(players, *actions):
                """Their keys for *actions*: a keyboard and a pad in hand, and both are shown."""
                ways = []
                for i in players:
                    way = [token for a in actions for token in self.keys_of(i, a)]
                    if way not in ways:
                        ways.append(way)
                return [token for n, way in enumerate(ways[:2]) for token in ((["/"] if n else []) + way)]
            steered = [i for i in hunters if self.slot_level(i) is None]
            if steered:
                either = [" / ".join(dict.fromkeys(self._button(i, a) for i in steered)) for a in ('jump', 'holdback')]
                out.append(("THE PHANTOM" if len(hunters) == 1 else "THE PHANTOMS", self.colour(hunters[0]),
                            [(shown(steered, move), name, self.DOES[move]) for move, (name, _) in hands_view.NAMES.items()],
                            f"{either[0]}: JUMP     {either[1]}: HOLD BACK"))
            runners = [i for i in people if i not in hunters and self.slot_level(i) is None]
            n = self.match.players - len(hunters)
            pips = versus.pips(n, len(hunters))
            last = ("LAST UNTIL THE CLOCK RUNS OUT" if n == 1 else "EVERYONE RUNS: SURVIVE IT TOGETHER" if self.bot_phantom else "YOU ARE A TEAM" if self.teammates else
                    "SHOOT OR DASH INTO EACH OTHER TO SLOW THEM")
            rows = [(shown(runners, *actions), move, does) for actions, move, does in self.RUNNER_MOVES]
            out.append((f"THE RUNNER{'' if n == 1 else 'S'}: {pips} PIPS{'' if n == 1 else ' EACH'}", (230, 232, 245), rows if runners else [], last))
            return out

        def _phantom_names(self, seats):
            return " AND ".join(f"P{i + 1}" for i in seats)

        def _draw_round(self, screen):
            sim, t = self.sim, pygame.time.get_ticks() / 1000
            cam_x = self.camera.get_x()
            self.background.draw(screen, cam_x, t, sim.game_time)
            sim.world.draw(screen, cam_x, t)
            for field in sim.rubble:
                pa.shatter.draw_rubble(screen, cam_x, field)
            self._draw_phantoms(screen, cam_x, t)
            for ld in sim.world.loads:
                ld.draw_falling(screen, cam_x)
            if sim.cyber_gun:
                sim.cyber_gun.draw(screen, cam_x, t)
            if sim.heli_bomber:
                sim.heli_bomber.draw(screen, cam_x, t)
            for i, seat in enumerate(sim.seats):
                if seat.role == pa.Seat.RUNNER and not seat.out:
                    seat.player.draw(screen, cam_x, t, blink=self.vs == PLAYING)
            self._draw_kits(cam_x, t)
            self._draw_ready(screen, cam_x)
            self.particles.draw(screen, cam_x)
            self._draw_tags(screen, cam_x)
            self._draw_hud(screen)

        # ---- the Phantoms, drawn as HUNT draws yours (hands_view) ----------------------------
        def _phantom_seats(self):
            """(player, body, how it is shown) for each Phantom a player steers."""
            seats = [i for i, seat in enumerate(self.sim.seats) if seat.role == pa.Seat.PHANTOM]
            return list(zip(seats, self.sim.pilot_bodies(), self._views))

        def played_here(self, i):
            """Whether someone at this screen plays *i*: what only its player needs is shown to them."""
            return i == self.you if getattr(self, 'net', None) is not None else self.slot_level(i) is None

        def hidden(self, i, e):
            """In STEALTH, or vanished for an AMBUSH: nothing over its head gives it away."""
            return (hands.unseen(e) or bool(e.gone)) and not (getattr(self, 'net', None) is not None and i == self.you)

        def _watch(self):
            """What the sim's last step changed, for what is shown: once a step."""
            sim = self.sim
            if sim.frame == self._seen_frame:
                return
            self._seen_frame = sim.frame
            for _, e, view in self._phantom_seats():
                view.stepped(e, sim.frame)
            for i, seat in enumerate(sim.seats):
                if seat.role == pa.Seat.RUNNER:
                    if seat.player.health < self._pips_seen.get(i, 0):
                        self._hit_at[i] = sim.frame
                    self._pips_seen[i] = seat.player.health

        def _quarry_of(self, e):
            seat = self.sim._quarry(e) if self.sim.runners else None
            return None if seat is None else seat.player

        def _draw_phantoms(self, screen, cam_x, t):
            sim = self.sim
            tick = sim.frame
            self._watch()
            if sim.echo is not None:
                sim.echo.draw(screen, cam_x, t)     # a SPLIT's second Phantom
            for k, (i, e, view) in enumerate(self._phantom_seats()):
                p, diving = self._quarry_of(e), view.diving(tick) and e.buried
                hands_view.draw_dash(screen, e, cam_x)
                if e.buried and not diving and self.vs == PLAYING:
                    hands_view.draw_under(screen, e, cam_x, tick)
                    if p is not None and self.played_here(i):
                        hands_view.draw_aim(screen, e, p, cam_x)
                if p is not None and sim.rules.sides:
                    hands_view.draw_ambush(screen, e, sim.rules.sides[k].after_whom(sim, p), sim.world.platforms, cam_x)
                if diving:
                    hands_view.draw_plunge(pa, screen, e, view, cam_x, t, tick)
                else:
                    e.draw(screen, cam_x, t)

        def _draw_ready(self, screen, cam_x):
            """Over each Phantom someone here plays, its move for the moment, as over yours in HUNT."""
            if self.vs != PLAYING or self.paused:
                return
            tick = self.sim.frame
            for i, e, view in self._phantom_seats():
                p = self._quarry_of(e)
                if p is None or not self.played_here(i) or self.hidden(i, e) or view.diving(tick):
                    continue

                def key(move, spot, most, i=i):
                    tokens = self.keys_of(i, move)
                    h = next((n for n in range(min(most, spot.h), 11, -1) if glyphs.row_width(pa, tokens, n) <= spot.w), 11)
                    glyphs.draw_row(pa, screen, tokens, spot.x, spot.centery - h // 2, h)
                hands_view.draw_ready(screen, view.moves(e, tick), view.best(e, p, tick), view.late(e, tick), key, e, cam_x, tick)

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
                    bodies[i] = pygame.Rect(int(bx - cam_x - b.width / 2), int(by - b.drawn_h), b.width, b.drawn_h)
                elif not seat.out:
                    q = seat.player
                    bodies[i] = pygame.Rect(int(q.world_x - cam_x - q.width / 2), int(q.y - q.drawn_h), q.width, q.drawn_h)
            for i, seat in enumerate(sim.seats):
                if seat.role == pa.Seat.PHANTOM:
                    e = self.body_of(i)
                    if self.hidden(i, e):
                        continue
                    ex, ey = e.drawn_at()               # its tag goes with it when it is thrown
                    x, top = ex - cam_x, ey - e.drawn_h
                    label = f"{self.player_name(i)}  PHANTOM" + ("  (YOU)" if i == self.you else "")
                elif not seat.out:
                    p = seat.player
                    x, top = p.world_x - cam_x, p.y - p.drawn_h
                    label = self.player_name(i) + ("  (YOU)" if i == self.you else "") + ("  SLOWED" if seat.snared else "")
                    if sim.frame - self._hit_at.get(i, -HIT_SAID) < HIT_SAID:
                        label += f"  {p.health} LEFT"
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
        BOMB_RGB = (255, 220, 60)
        PHANTOM_RGB = (255, 80, 120)
        CHIP_H = 22
        POINTS_POP_S = 1.6                          # "+1" over the points as a round is scored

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

        SLOT_W, SLOT_H, SLOT_GAP = 34, 42, 5

        def _draw_card_moves(self, screen, i, e, view, x, y, room):
            """A Phantom's moves, as HUNT's HUD has them, for everyone to read: how far back each is, and whether it is ready."""
            moves = view.moves(e, self.sim.frame, self.sim.rules.over)
            w = min(self.SLOT_W, (room - self.SLOT_GAP * (len(moves) - 1)) // len(moves))
            for k, m in enumerate(moves):
                r = pygame.Rect(x + k * (w + self.SLOT_GAP), y, w, self.SLOT_H)
                if m.tied:                          # one meter fills them both: a bar joins them
                    pa.gfx.rect(screen, hud.mix(m.colour, hud.WHITE, 0.3), (r.right - 1, r.centery - 2, self.SLOT_GAP + 2, 4))
                hud.small_slot(screen, r, m)
                self._spots[(i, m.move)] = r

        def _draw_card_kit(self, screen, i, seat, x, y, t, room):
            """Under a runner's pips: each of their moves, filling as it comes back."""
            charges = self.runner_charges(seat)
            p = seat.player
            state, full = self.card_super(seat)
            px, gap = self.CARD_TEXT_PX, self.CHIP_GAP
            dots, rev = (p.charges, p.charges_max), "HUNT" if state == 'hunting' else "REVERSAL"
            wide = sum(self.chip_width(w, px) for w in ("DASH", "BLAST", "TRAP", "REVERSAL")) + 3 * gap
            if wide + dots[1] * self.DOT_STEP + 4 > room + self.CHIP_GAP:      # five cards along the top: none has room for it all
                dots, rev, gap = None, "HUNT" if state == 'hunting' else "REV", 3
            cx = x
            ready, share = charges['dash']
            cx = self._chip(screen, cx, y, "DASH", share, (0, 230, 255), ready, px).right + gap
            ready, share = charges['blast']
            cx = self._chip(screen, cx, y, "BLAST", share, (255, 150, 40), ready, px,
                            dots=dots).right + gap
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
            """Where on player *i*'s card a part was last drawn ('pips', or one of hands.MOVES)."""
            return self._spots.get((i, name))

        def points_words(self, i):
            """How player *i* scores this round, said on their card."""
            seat = self.sim.seats[i]
            if seat.role == pa.Seat.PHANTOM:
                return "+1 PT FOR EVERY RUNNER OUT"
            if seat.out:
                return "OUT: NO POINT THIS ROUND"
            return "+1 PT IF YOU HOLD OUT"

        def _draw_hud(self, screen):
            """Each player's card along the top, and the round's clock in the middle."""
            if self.vs in (INTRO, MATCH_OVER):          # its page, or the match's card
                return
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
                    role, badge = "PHANTOM", self.PHANTOM_RGB
                elif seat.out:
                    role, badge = "OUT", (140, 140, 160)
                else:
                    role, badge = "RUNNING", mine
                name_w = self._card_word(screen, self.player_name(i)[:11], x + 10, y + 7, mine, 20)
                tag = text_surface(role, 16, (12, 10, 22))
                pa.gfx.rect(screen, badge, (x + 18 + name_w, y + 9, tag.get_width() + 10, 18), border_radius=4)
                pa.gfx.blit(screen, tag, (x + 23 + name_w, y + 9 + (18 - tag.get_height()) // 2))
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
                    view = next(v for k, _, v in self._phantom_seats() if k == i)
                    self._draw_card_moves(screen, i, self.body_of(i), view, x + 10, y + 34, room)
                elif not seat.out:
                    p = seat.player
                    lw = self._card_word(screen, "PIPS", x + 10, 0, mine, mid=y + 44)
                    size = max(7, min(12, (room - lw - 60) // max(1, p.max_health) - 3))
                    px0 = x + 16 + lw
                    for k in range(p.max_health):
                        lit = k < p.health
                        pip = pygame.Rect(px0 + k * (size + 3), y + 38, size, size)      # a block lit from above, as the run's are
                        pa.gfx.rect(screen, RGB[i] if lit else (50, 50, 70), pip, border_radius=2)
                        if lit:
                            pa.gfx.rect(screen, tuple(c * 6 // 10 for c in RGB[i]), (pip.x, pip.bottom - size // 3, size, size // 3), border_radius=2)
                    end = px0 + p.max_health * (size + 3)
                    self._card_word(screen, f"{p.health}/{p.max_health}", end + 6, 0, (220, 220, 235), mid=y + 44)
                    self._spots[(i, 'pips')] = pygame.Rect(px0 - 5, y + 32, end - px0 + 8, 22)
                    self._draw_card_kit(screen, i, seat, x + 10, y + 62, t, room)
            left = max(0, rules.round_frames - rules.frames) / 60
            clock = outlined(f"{int(left // 60)}:{int(left % 60):02d}", 46, (255, 255, 255))
            pa.gfx.blit(screen, clock, (WIDTH - clock.get_width() - 24, 14))
            name = outlined(f"ROUND {match.round + (self.vs != ROUND_OVER and self.vs != MATCH_OVER)}"
                                f" OF {match.rounds()}", 20, (190, 190, 220))
            pa.gfx.blit(screen, name, (WIDTH - name.get_width() - 24, 60))

        PAGE_TOP, PAGE_ROW_H, PAGE_TEXT_PX = 190, 54, 24
        PAGE_RUNNERS_X = 700                        # the round's page: its second column

        def _draw_intro(self, screen):
            """The round's page, in the menus' style: who is the Phantom, and what each side presses."""
            gfx, menu = pa.gfx, self.menu
            hunters = self.match.phantom_seats()
            gfx.blit(screen, pa.dim_overlay(pa.MENU_DIM), (0, 0))
            named = self._phantom_names(hunters) if len(hunters) > 1 else self.player_name(hunters[0])
            menu.draw_heading(screen, f"{named} {'IS THE PHANTOM' if len(hunters) == 1 else 'ARE THE PHANTOMS'}",
                              f"ROUND {self.match.round + 1} OF {self.match.rounds()}")
            number = menu.row_text(str(max(1, int(self.timer) + 1)), 96, (255, 255, 255))
            gfx.blit(screen, number, (WIDTH - menu.MENU_LEFT - number.get_width(), 40))
            sides = self.intro_rows()
            for x, (whose, colour, rows, last) in zip((menu.MENU_LEFT, self.PAGE_RUNNERS_X), sides):
                y = self.PAGE_TOP
                gfx.blit(screen, text_surface(whose, 32, colour), (x, y))
                y += 48
                wide = max((glyphs.row_width(pa, keys, 30) for keys, _, _ in rows), default=0)
                marks = {name: (move, rgb) for move, (name, rgb) in hands_view.NAMES.items()} if x == menu.MENU_LEFT and len(sides) > 1 else {}
                for keys, move, does in rows:
                    gfx.rect(screen, colour, (x, y + 4, 4, self.PAGE_ROW_H - 12))
                    glyphs.draw_row(pa, screen, keys, x + 18, y + 8, 30)
                    at = x + 36 + wide
                    if move in marks:                   # as it is on its card, and over its head
                        hud.blit_centred(screen, hud.badge(marks[move][0], 36, marks[move][1], False), (at + 18, y + 23))
                        at += 50
                    gfx.blit(screen, text_surface(move, self.PAGE_TEXT_PX + 2, (255, 255, 255)), (at, y))
                    gfx.blit(screen, text_surface(does, TEXT_MIN_PX, (180, 186, 212)), (at, y + 25))
                    y += self.PAGE_ROW_H
                if last:
                    gfx.blit(screen, text_surface(last, TEXT_MIN_PX, (215, 215, 230)), (x, y + 10))
            self._draw_strip([("START" if self._nav != KEYBOARD else "ESC", self.PAUSE_WORD)]
                             + ([("1-6", "QUICK-CHAT")] if getattr(self, 'chat', None) is not None else []))

        PAUSE_WORD = "PAUSE"

        def _draw_round_over(self, screen):
            """How the round went, said large over it as it stood, and the points so far under it."""
            m = self.match
            m.round -= 1                                        # the round just scored
            hunters = m.phantom_seats()
            m.round += 1
            caught = self.result == 'phantom'
            word = outlined(f"{self._phantom_names(hunters)} CAUGHT EVERYONE" if caught else "THE RUNNERS HELD OUT", 78,
                            self.colour(hunters[0]) if caught else (255, 255, 255))
            pa.gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, 170))
            tags = [outlined(f"{self.player_name(i)}  {p}", 38, self.colour(i)) for i, p in enumerate(m.points)]
            x = WIDTH // 2 - (sum(t.get_width() for t in tags) + 44 * (len(tags) - 1)) // 2
            for tag in tags:
                pa.gfx.blit(screen, tag, (x, 272))
                x += tag.get_width() + 44

        # ---- the result, and its buttons ---------------------------------------------------
        RESULT_ITEMS = (('again', "PLAY AGAIN"), ('lobby', "LOBBY"))

        def _result_items(self):
            w, h, gap = 300, 56, 20
            left = WIDTH // 2 - (len(self.RESULT_ITEMS) * (w + gap) - gap) // 2
            return [(key, pygame.Rect(left + k * (w + gap), 552, w, h), True) for k, (key, _) in enumerate(self.RESULT_ITEMS)]

        def _result_pick(self, what):
            if what == 'again':
                self.start_match()
            elif what == 'lobby':
                self.to_lobby()
            elif what == 'menu':
                self.handoff = 'menu'

        def standings(self):
            """How the match ended: (who won, their colour, [(name, points, colour)] from the top)."""
            m, white = self.match, (255, 255, 255)
            if m.phantoms == 2:                                 # 2v2: the teams' points
                a, b = m.team_points()
                rows = [("P1 + P2", a, RGB[0]), ("P3 + P4", b, RGB[2])]
                won = ("P1 AND P2 WIN", RGB[0]) if a > b else ("P3 AND P4 WIN", RGB[2]) if b > a else ("A DRAW", white)
                return (*won, sorted(rows, key=lambda r: -r[1]))
            if m.fixed_phantom:                                 # together against the room's bot
                bot = m.players - 1
                saved, caught = sum(m.points[:bot]), m.points[bot]
                won = "THE RUNNERS WIN" if saved > caught else "THE BOT WINS" if caught > saved else "A DRAW"
                return (won, white, [("RUNNERS", saved, RGB[0]), ("BOT PHANTOM", caught, RGB[4])]
                        + [(self.player_name(i), m.points[i], self.colour(i)) for i in range(bot)])
            order = m.standings()
            return (f"{self.player_name(order[0])} WINS", self.colour(order[0]),
                    [(self.player_name(i), m.points[i], self.colour(i)) for i in order])

        ROWS_TOP, ROWS_H, ROWS_W = 232, 58, 620             # the standings on the match's card

        def _draw_match_over(self, screen):
            """The run's end card (Game._draw_gameover_card) for a match: the screen breaks, and the standings build."""
            gfx = pa.gfx
            if self._go_at is None and not self._go_settled:
                self._start_gameover_break()
            gfx.blit(screen, pa.dim_overlay(200), (0, 0))
            won, colour, rows = self.standings()
            title, u = self.menu.row_text(won, 74, colour), self._card_in(0)
            if u > 0:
                hud.blit_centred(screen, title if u >= 1 else self._faded(title, u), (WIDTH // 2, 126), 1.0 + 0.6 * (1 - hud.out_cubic(u)))
            high, left = max(1, *(p for _, p, _ in rows)), WIDTH // 2 - self.ROWS_W // 2
            pitch = min(self.ROWS_H, (530 - self.ROWS_TOP) // len(rows))
            for k, (name, points, rgb) in enumerate(rows):
                u, y = self._card_in(1 + k), self.ROWS_TOP + k * pitch
                if u <= 0:
                    continue
                row = gfx.surface((self.ROWS_W, pitch), pygame.SRCALPHA)
                gfx.rect(row, (*rgb, 34), (0, 0, self.ROWS_W, pitch - 8))
                gfx.rect(row, (*rgb, 90), (0, 0, max(4, int(self.ROWS_W * u * points / high)), pitch - 8))      # how far it got, of the most
                gfx.rect(row, rgb, (0, 0, 4, pitch - 8))
                for words, x in ((name, 22), (f"{points} PT{'' if points == 1 else 'S'}", None)):
                    s = text_surface(words, 30, (255, 255, 255))
                    gfx.blit(row, s, (self.ROWS_W - 18 - s.get_width() if x is None else x, (pitch - 8 - s.get_height()) // 2))
                self._card_blit(row, (left, y), u)
            if self._card_in(1 + len(rows)) > 0:
                words, n = dict(self.RESULT_ITEMS), self.nav_words()
                for key, rect, _ in self._result_items():
                    self._draw_card_action(rect, words[key], "", self.ROW_ACCENT, key == self.focus)
                self._draw_strip([(n['move'], "CHOOSE"), (n['select'], "SELECT"), (n['back'], "BACK")])
            age = self.gameover_age()
            if self._go_break is not None and age is not None:
                if self._go_break.done(age):
                    self._go_break = None
                else:
                    self._go_break.draw(screen, age)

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
            self.menu.draw_page(screen)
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

    VersusGame.outlined = staticmethod(outlined)       # the HUNT's too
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

        PAUSE_WORD = "LEAVE THE MATCH"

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
                keys = self.input.game_keys(pygame.key.get_pressed())       # (which device was used is kept, too)
                if self.sim.seats[self.net.seat].role == pa.Seat.PHANTOM:
                    keys = self._take_latched(pa.ActionKeys({k for d in self._devices() for k in self.phantom_keys(d)}))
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
                y = int(body.y - body.drawn_h - 90)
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
            self.menu.draw_page(screen)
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
            self.menu.draw_page(screen)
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
