"""Local versus: two to four people on one screen, one of them the Phantom each round.

The shell around phantom_chase/versus.py's rules: who has joined on which device, the rounds of
a match, and drawing every runner on the one camera.  Built on the game itself (build(game)
subclasses its Game), so the street, the bodies and the effects are the ones a run has; it never
writes the save, and reads only the player's settings and bindings from it.

    python phantoms_assasin.py --versus

Join with JUMP (A, or SPACE on the keyboard), leave with B (BACKSPACE), start with START (ENTER)
once two have joined.  ESC goes back to the lobby, and from the lobby to the game's menu.  It is
also FRIENDS > VERSUS on the menu.
"""

import math
import random
import socket

import pygame

from phantom_chase import bots, netplay, versus
from phantom_chase import tuning as pa_tuning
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


def build(pa):
    """The VersusGame class, on *pa*: the game module (phantoms_assasin)."""

    class VersusGame(pa.Game):
        """Local versus.  Its own screens (lobby, round, result) over the Game's machinery."""

        def __init__(self):
            super().__init__()
            self.boot_screen.enabled = False
            self.state = pa.STATE_PLAYING           # Game.advance steps update() in this state
            self.lobby = Lobby()
            self.two_phantoms = False               # 2v2: with four in, Y (TAB) chooses it
            self.teammates = False                  # runners as rivals (snares), or teammates (X / T)
            self.bot_cursor = 0                     # the slot whose BOT option LEFT / RIGHT is on
            self.bot_phantom = None                 # the room's PHANTOM: BOT setting, its level, or None
            self._bots = {}                         # slot -> its bot this round
            self.vs = LOBBY
            self.match = None
            self.match_seed = 0
            self.timer = 0.0
            self.result = None
            self._held = {}                         # device -> the controls it held last frame
            self._lobby_keys = set()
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

        def _controls(self, device):
            """What a device holds that the lobby and menus care about: join, leave, start."""
            if device == KEYBOARD:
                pressed = pygame.key.get_pressed()
                return {name for name, keys in (('join', (pygame.K_SPACE,)), ('leave', (pygame.K_BACKSPACE,)),
                                                ('start', (pygame.K_RETURN, pygame.K_KP_ENTER)),
                                                ('mode', (pygame.K_TAB,)), ('side', (pygame.K_t,)),
                                                ('bot', (pygame.K_b,)), ('room', (pygame.K_p,)),
                                                ('slot_left', (pygame.K_LEFT,)), ('slot_right', (pygame.K_RIGHT,)))
                        if any(pressed[k] for k in keys)}
            pad_device = self.input.pad(device)
            if pad_device is None:
                return set()
            out = set()
            for name, control in (('join', 'a'), ('leave', 'b'), ('start', 'start'), ('mode', 'y'), ('side', 'x'),
                                  ('left', 'dpad_left'), ('right', 'dpad_right'), ('bot', 'rb'), ('room', 'lb')):
                try:
                    if pad_device.held(control):
                        out.add(name)
                except (pygame.error, KeyError, IndexError):
                    pass
            return out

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
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                if self.vs == LOBBY:
                    self.handoff = 'menu'           # back to the game's menu, on the same window
                    return True
                self.to_lobby()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                self.toggle_fullscreen()
            return True

        def to_lobby(self):
            self.vs = LOBBY
            self.match = None
            self.sound.play_music('menu')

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
            if self.vs == LOBBY:
                for device, control in fresh:
                    if control == 'join':
                        self.lobby.join(device)
                    elif control == 'leave' and device in self.lobby.devices:
                        self.lobby.leave(device)
                    elif control == 'leave' and not self.lobby.devices:
                        self.handoff = 'menu'           # B with no one in: back to the menu, as ESC
                    elif control == 'start' and self.lobby.ready(bot_phantom=bool(self.bot_phantom)):
                        self.start_match()
                    elif control == 'mode':
                        self.two_phantoms = not self.two_phantoms
                    elif control == 'side':
                        self.teammates = not self.teammates
                    elif control in ('left', 'slot_left'):
                        self.bot_cursor = max(0, self.bot_cursor - 1)
                    elif control in ('right', 'slot_right'):
                        self.bot_cursor = min(MAX_PLAYERS - 1, self.bot_cursor + 1)
                    elif control == 'bot':
                        self.lobby.cycle_bot(min(self.bot_cursor, len(self.lobby.devices)))
                    elif control == 'room':
                        order = (None,) + bots.LEVELS
                        self.bot_phantom = order[(order.index(self.bot_phantom) + 1) % len(order)]
                return
            if self.vs in (INTRO, PLAYING, ROUND_OVER) and any(c == 'start' for _, c in fresh):
                self.to_lobby()                         # START in a round: back to the lobby, as ESC
                return
            if self.vs == INTRO:
                self.timer -= dt
                if self.timer <= 0:
                    self.vs = PLAYING
            elif self.vs == PLAYING:
                self.sim.step(dt, self._take_latched(self.seat_keys()))
                if self.sim.rules.over:
                    self.result = self.sim.rules.over
                    self.match.score_round(self.sim.rules, self.sim.seats)
                    self.vs, self.timer = ROUND_OVER, ROUND_OVER_S
            elif self.vs == ROUND_OVER:
                self.particles.update()
                self.timer -= dt
                if self.timer <= 0:
                    if self.match.done():
                        self.vs = MATCH_OVER
                        self.sound.play_music('menu')
                    else:
                        self.start_round()
            elif self.vs == MATCH_OVER:
                for device, control in fresh:
                    if control == 'start':
                        self.start_match()
                    elif control == 'leave':
                        self.to_lobby()

        # ---- drawing ---------------------------------------------------------------------
        def draw(self):
            pa.frame_surface()
            screen = pa.screen
            pa.gfx.set_clip(screen, None)
            if self.vs == LOBBY:
                self._draw_lobby(screen)
            else:
                self._draw_round(screen)
                if self.vs == INTRO:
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

        def _side_words(self):
            return (("RUNNERS ARE TEAMMATES: NO SNARING EACH OTHER" if self.teammates else
                     "RUNNERS ARE RIVALS: SHOOT OR DASH INTO EACH OTHER") + "    (X / T TO CHANGE)")

        def _phantom_names(self, seats):
            return " AND ".join(f"P{i + 1}" for i in seats)

        def _draw_round(self, screen):
            sim, t = self.sim, pygame.time.get_ticks() / 1000
            cam_x = self.camera.get_x()
            self.background.draw(screen, cam_x, t, sim.game_time, world_x=cam_x + WIDTH / 2)
            self._draw_grid(cam_x)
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
            sim = self.sim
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
                lift = 24 if seat.role == pa.Seat.PHANTOM and self.body_of(i) is sim.rival else 0   # 2v2: not on P1's
                pa.gfx.blit(screen, tag, (left, int(top - 30 - lift)))

        CARD_H = 74
        SHOW_CLOCK = True                           # the round's clock and number (not in LEARN THE PHANTOM)
        BOMB_RGB = (255, 220, 60)

        MOVE_WORDS = (('wall', "WALL"), ('strike', "STRIKE"), ('blink', "BLINK"))
        DREAD_RGB = (190, 90, 255)

        @staticmethod
        def phantom_moves(e):
            """What a person's Phantom can do now: {move: True/False}."""
            return {'pounce': e.pounce_ready(),
                    'wall': e.dread >= pa.VERSUS_WALL_COST,
                    'strike': e.dread >= pa.VERSUS_STRIKE_COST,
                    'blink': e.dread >= pa.VERSUS_BLINK_COST and e.blink_ready()}

        def _draw_card_moves(self, screen, e, x, y):
            """Under the Phantom's sprint: its Dread, and each cast lit while there is Dread for it."""
            ready = self.phantom_moves(e)
            bw = 56
            pa.gfx.rect(screen, (40, 30, 60), (x, y, bw, 10), border_radius=3)
            pa.gfx.rect(screen, self.DREAD_RGB, (x, y, max(2, int(bw * e.dread / pa.VERSUS_DREAD_MAX)), 10),
                        border_radius=3)
            x += bw + 8
            for move, word in self.MOVE_WORDS:
                lit = ready[move] and not e.jammed and not e.stunned
                surf = text_surface(word, 14, self.DREAD_RGB if lit else (90, 80, 100))
                pa.gfx.blit(screen, surf, (x, y - 1))
                x += surf.get_width() + 8

        def _draw_card_kit(self, screen, seat, x, y, t):
            """Under a runner's pips: their Reversal's meter and whether their trap is ready."""
            state, full = self.card_super(seat)
            pulse = 0.5 + 0.5 * math.sin(t * 6)
            colour = {'hunting': (255, 255, 255),
                      'ready': pa.hl.mix(self.BOMB_RGB, (255, 255, 255), pulse * 0.6)}.get(state, self.BOMB_RGB)
            word = text_surface("HUNT" if state == 'hunting' else "REVERSAL", 14,
                                colour if state != 'charging' else (200, 190, 120))
            pa.gfx.blit(screen, word, (x, y - 1))
            bx, bw = x + word.get_width() + 6, 70
            pa.gfx.rect(screen, (40, 44, 70), (bx, y, bw, 10), border_radius=3)
            if full > 0:
                pa.gfx.rect(screen, colour, (bx, y, max(2, int(bw * full)), 10), border_radius=3)
            ready = seat.trap_charge is not None and seat.trap_charge.ready and seat.player.can_trap
            trap = text_surface("TRAP", 14, pa.traps.COLOUR if ready else (90, 90, 110))
            pa.gfx.blit(screen, trap, (bx + bw + 12, y - 1))

        def _draw_hud(self, screen):
            """Each player's card along the top, and the round's clock in the middle."""
            sim, rules, match = self.sim, self.sim.rules, self.match
            t = pygame.time.get_ticks() / 1000
            w, h = min(230, (WIDTH - 200) // len(sim.seats) - 12), self.CARD_H
            for i, seat in enumerate(sim.seats):
                x, y = 16 + i * (w + 12), 12
                pa.gfx.blit(screen, alpha_rect(w, h, (10, 10, 24, 190), 8), (x, y))
                pa.gfx.rect(screen, self.colour(i), (x, y, w, h), 2, border_radius=8)
                if seat.role == pa.Seat.PHANTOM:
                    role, colour = "PHANTOM", (255, 80, 120)
                elif seat.out:
                    role, colour = "OUT", (140, 140, 160)
                else:
                    role, colour = "RUNNING", self.colour(i)
                pa.gfx.blit(screen, text_surface(f"{self.player_name(i)[:11]}  {role}", 20, colour), (x + 10, y + 7))
                pa.gfx.blit(screen, text_surface(f"{match.points[i]} PTS", 20, (230, 230, 240)), (x + w - 76, y + 8))
                if seat.role == pa.Seat.PHANTOM:
                    e = self.body_of(i)
                    full = VERSUS_SPRINT_S * 60
                    share = max(0.0, min(1.0, e.sprint_fuel / full))
                    pa.gfx.rect(screen, (60, 30, 50), (x + 10, y + 36, 120, 10), border_radius=4)
                    pa.gfx.rect(screen, (255, 80, 120), (x + 10, y + 36, int(120 * share), 10), border_radius=4)
                    ready = e.pounce_ready() and not e.jammed
                    pa.gfx.blit(screen, text_surface("POUNCE", 14, (255, 110, 150) if ready else (90, 80, 100)),
                                (x + 138, y + 34))
                    self._draw_card_moves(screen, e, x + 10, y + 52)
                elif not seat.out:
                    p = seat.player
                    for k in range(p.max_health):
                        lit = k < p.health
                        pa.gfx.rect(screen, RGB[i] if lit else (50, 50, 70), (x + 10 + k * 16, y + 34, 12, 12),
                                    border_radius=3)
                    self._draw_card_kit(screen, seat, x + 10, y + 52, t)
            if not self.SHOW_CLOCK:
                return
            left = max(0, rules.round_frames - rules.frames) / 60
            clock = text_surface(f"{int(left // 60)}:{int(left % 60):02d}", 40, (240, 240, 255))
            pa.gfx.blit(screen, clock, (WIDTH - clock.get_width() - 24, 14))
            name = text_surface(f"ROUND {match.round + (self.vs != ROUND_OVER and self.vs != MATCH_OVER)}"
                                f" OF {match.rounds()}", 18, (180, 180, 210))
            pa.gfx.blit(screen, name, (WIDTH - name.get_width() - 24, 60))

        def _panel(self, screen, lines, top=200):
            h = 70 + 46 * len(lines)
            pa.gfx.blit(screen, alpha_rect(720, h, (8, 8, 20, 215), 14), (WIDTH // 2 - 360, top))
            for k, (words, size, colour) in enumerate(lines):
                s = text_surface(words, size, colour)
                pa.gfx.blit(screen, s, (WIDTH // 2 - s.get_width() // 2, top + 30 + k * 46))

        def _draw_intro(self, screen):
            hunters = self.match.phantom_seats()
            named = (f"{self.player_name(hunters[0])} IS THE PHANTOM" if len(hunters) == 1 else
                     f"{self._phantom_names(hunters)} ARE THE PHANTOMS")
            self._panel(screen, [
                (f"ROUND {self.match.round + 1}", 30, (200, 200, 230)),
                (named, 52 if len(hunters) == 1 else 44, self.colour(hunters[0])),
            ] + ([] if self.slot_level(hunters[0]) is not None else [
                (self.phantom_controls(hunters[0]), 20, (220, 220, 235)),
                (self.phantom_tricks(hunters[0]), 20, (220, 220, 235)),
            ]) + [
                (self.runner_controls(), 20, (220, 220, 235)),
                ("EVERYONE RUNS: SURVIVE IT TOGETHER" if self.bot_phantom else
                 "RUNNERS: A TEAM. NO SNARING EACH OTHER" if self.teammates else
                 "RUNNERS: SHOOT OR DASH INTO EACH OTHER TO SLOW THEM", 20, (220, 220, 235)),
                (f"{max(1, int(self.timer) + 1)}", 44, (255, 255, 255)),
                ("START OR ESC: BACK TO THE LOBBY", 18, (170, 170, 200)),
            ] + ([("QUICK-CHAT: 1-6, OR HOLD VIEW + A B X Y", 18, (170, 170, 200))]
                 if getattr(self, 'chat', None) is not None else []))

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

        def _draw_match_over(self, screen):
            m = self.match
            if m.phantoms == 2:                                 # 2v2: the teams' points
                a, b = m.team_points()
                won = "P1 AND P2 WIN" if a > b else "P3 AND P4 WIN" if b > a else "A DRAW"
                lines = [(won, 56, RGB[0] if a > b else RGB[2] if b > a else (255, 255, 255)),
                         (f"P1 + P2   {a} PTS", 30, RGB[0]), (f"P3 + P4   {b} PTS", 30, RGB[2])]
                lines.append(("START: AGAIN    B: LOBBY", 22, (200, 200, 220)))
                self._panel(screen, lines, top=160)
                return
            order = m.standings()
            if m.fixed_phantom:                                 # together against the room's bot
                bot = m.players - 1
                saved, caught = sum(m.points[:bot]), m.points[bot]
                won = "THE RUNNERS WIN" if saved > caught else "THE BOT WINS" if caught > saved else "A DRAW"
                lines = [(won, 56, (255, 255, 255)), (f"RUNNERS   {saved} PTS", 30, RGB[0]),
                         (f"BOT PHANTOM   {caught} PTS", 30, RGB[4])]
                lines += [(f"{self.player_name(i)}   {m.points[i]} PTS", 24, self.colour(i)) for i in range(bot)]
                lines.append(("START: AGAIN    B: LOBBY", 22, (200, 200, 220)))
                self._panel(screen, lines, top=120)
                return
            lines = [(f"{self.player_name(order[0])} WINS", 60, self.colour(order[0]))]
            lines += [(f"{rank + 1}.  {self.player_name(i)}   {m.points[i]} PTS", 30, self.colour(i))
                      for rank, i in enumerate(order)]
            lines.append(("START: AGAIN    B: LOBBY", 22, (200, 200, 220)))
            self._panel(screen, lines, top=140)

        def lobby_hint(self):
            ready = self.lobby.ready(bot_phantom=bool(self.bot_phantom))
            if ready:
                return "START / ENTER: PLAY    B / BACKSPACE: LEAVE    ESC: MENU"
            if self.lobby.humans() == 0:
                return "A / SPACE TO JOIN    ESC / B: MENU"
            return "ADD A PLAYER OR A BOT, OR A BOT PHANTOM, TO START    ESC: MENU"

        def room_words(self):
            if self.bot_phantom:
                return (f"PHANTOM: A {bots.LEVEL_NAMES[self.bot_phantom]} BOT CHASES EVERYONE, "
                        f"{versus.COOP_ROUNDS} ROUNDS    (LB / P)")
            return "PHANTOM: EVERYONE TAKES A TURN    (LB / P: A BOT PHANTOM)"

        def _draw_lobby(self, screen):
            t = pygame.time.get_ticks() / 1000
            self.background.draw(screen, t * 120, t, t, world_x=t * 120 + WIDTH / 2)
            title = text_surface("VERSUS", 72, (255, 255, 255))
            pa.gfx.blit(screen, title, (WIDTH // 2 - title.get_width() // 2, 50))
            sub = text_surface("ONE SCREEN, 1-4 PLAYERS, AND BOTS", 22, (200, 200, 230))
            pa.gfx.blit(screen, sub, (WIDTH // 2 - sub.get_width() // 2, 135))
            w, h = 260, 190
            left = WIDTH // 2 - (MAX_PLAYERS * w + (MAX_PLAYERS - 1) * 16) // 2
            devices = self.lobby.devices
            for i in range(MAX_PLAYERS):
                x, y = left + i * (w + 16), 190
                joined = i < len(devices)
                level = self.lobby.bot_level(i)
                pa.gfx.blit(screen, alpha_rect(w, h, (10, 10, 24, 200), 14), (x, y))
                pa.gfx.rect(screen, RGB[i] if joined else (70, 70, 90), (x, y, w, h), 3, border_radius=14)
                name = text_surface(f"P{i + 1}", 48, RGB[i] if joined else (90, 90, 110))
                pa.gfx.blit(screen, name, (x + w // 2 - name.get_width() // 2, y + 24))
                if level is not None:
                    label = text_surface(f"BOT  -  {bots.LEVEL_NAMES[level]}", 22, (230, 230, 240))
                elif joined:
                    device = devices[i]
                    what = "KEYBOARD" if device == KEYBOARD else (self.input.pad(device).name.upper()[:18]
                                                                  if self.input.pad(device) else "CONTROLLER")
                    label = text_surface(what, 20, (230, 230, 240))
                else:
                    label = text_surface("PRESS A / SPACE", 20, (150, 150, 170))
                pa.gfx.blit(screen, label, (x + w // 2 - label.get_width() // 2, y + 120))
                # under the slot: its BOT option, which LEFT / RIGHT walks and RB / B presses
                on = i == min(self.bot_cursor, len(devices))
                bw, bh, by = w - 40, 36, y + h + 12
                pa.gfx.blit(screen, alpha_rect(bw, bh, (10, 10, 24, 200), 8), (x + 20, by))
                pa.gfx.rect(screen, (255, 220, 120) if on else (70, 70, 90), (x + 20, by, bw, bh), 2, border_radius=8)
                words = f"BOT: {bots.LEVEL_NAMES[level]}" if level else ("MAKE BOT" if joined else "ADD BOT")
                tag = text_surface(words, 18, (255, 220, 120) if on else (150, 150, 170))
                pa.gfx.blit(screen, tag, (x + 20 + bw // 2 - tag.get_width() // 2, by + bh // 2 - tag.get_height() // 2))
            how = text_surface("LEFT / RIGHT: CHOOSE A SLOT    RB / B: ITS BOT (EASY, NORMAL, HARD, OFF)", 20,
                               (180, 180, 210))
            pa.gfx.blit(screen, how, (WIDTH // 2 - how.get_width() // 2, 448))
            room = text_surface(self.room_words(), 22, (255, 120, 150) if self.bot_phantom else (255, 220, 120))
            pa.gfx.blit(screen, room, (WIDTH // 2 - room.get_width() // 2, 488))
            line = 524
            if len(devices) == 4 and not self.bot_phantom:
                mode = "2 V 2: P1 + P2 AGAINST P3 + P4" if self.two_phantoms else "ONE PHANTOM, THREE RUNNERS"
                choice = text_surface(f"{mode}    (Y / TAB TO CHANGE)", 22, (255, 220, 120))
                pa.gfx.blit(screen, choice, (WIDTH // 2 - choice.get_width() // 2, line))
                line += 34
            if len(devices) >= 3 and not self.bot_phantom:
                side = text_surface(self._side_words(), 22, (255, 220, 120))
                pa.gfx.blit(screen, side, (WIDTH // 2 - side.get_width() // 2, line))
            ready = self.lobby.ready(bot_phantom=bool(self.bot_phantom))
            hint = text_surface(self.lobby_hint(), 24, (255, 255, 255) if ready else (160, 160, 180))
            pa.gfx.blit(screen, hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 80))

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

        def handle_event(self, event):
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.handoff = 'menu'                   # the socket closes once the window is handed back
                return True
            if event.type == pygame.QUIT:
                return False
            if self.vs == ONLINE and event.type == pygame.KEYDOWN:
                self._online_key(event)
                return True
            return super().handle_event(event)

        def _online_key(self, event):
            """HOST / JOIN: LEFT and RIGHT choose, ENTER goes; on JOIN, letters type the code."""
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT) and not self.typed:
                self._switch(1 if event.key == pygame.K_RIGHT else -1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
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
            if self.vs == ONLINE:                       # a pad: A goes, the stick or D-pad chooses
                for _, control in fresh:
                    if control == 'leave':
                        self.handoff = 'menu'           # B: back, as ESC
                        return
                    if control in ('join', 'start'):
                        self._online_go()
                    elif control in ('mode', 'right'):
                        self._switch(1)
                    elif control == 'left':
                        self._switch(-1)
                return
            if self.vs == NET_LOBBY and any(c == 'leave' for _, c in fresh):
                self.handoff = 'menu'                   # B: out of the room, as ESC
                return
            if self.vs in (INTRO, PLAYING, ROUND_OVER) and self.net is not None and any(c == 'start' for _, c in fresh):
                self.handoff = 'menu'                   # START in a match: out of the room
                return
            if self.vs == NET_LOBBY:
                self.net.poll()
                hosting = self.net.host is None
                if hosting and any(c == 'mode' for _, c in fresh):
                    self.two_phantoms = not self.two_phantoms
                if hosting and any(c == 'side' for _, c in fresh):
                    self.teammates = not self.teammates
                if hosting and any(c == 'start' for _, c in fresh) and self.net.players() >= 2:
                    self.net.start(random.getrandbits(32), self.phantoms_wanted(self.net.players()), self.teammates)
                if self.net.started:
                    self._begin()
                return
            self._talk()
            if (self.session is not None and self.session.watching and self.net.round == self.match.round
                    and self.net.points and self.match.round == self.net.watch_from.get(self.net.seat)):
                self.match.points = list(self.net.points)   # come in late: the score as this round began
            if self.vs == PLAYING and self.session.watching:
                self.session.tick()                     # nothing pressed: only what the players did
                rules = self.sim.rules
                if rules.over and self.session.settled() >= self.sim.frame - 1:
                    self.result = rules.over
                    self.match.score_round(rules, self.sim.seats)
                    self.vs, self.timer = ROUND_OVER, ROUND_OVER_S
                return
            if self.vs == PLAYING:
                keys = self._take_latched(self.input.game_keys(pygame.key.get_pressed()))
                if self.sim.seats[self.net.seat].role == pa.Seat.PHANTOM:
                    keys = pa.merged_keys(keys, pa.ActionKeys(self.eye_keys(self.net.seat)))
                bits = netplay.mask(keys)
                if self._viewing():                     # VIEW held: A B X Y are chat's
                    bits &= netplay.mask(game_keys_of(netplay.KEYS[1], netplay.KEYS[2]))
                if self.session.frame + self.session.delay not in self.session.inputs[self.session.local]:
                    self.session.press(bits)
                self.session.tick()
                rules = self.sim.rules
                if rules.over and self.session.settled() >= self.sim.frame - 1:     # settled: everyone agrees
                    self.result = rules.over
                    self.match.score_round(rules, self.sim.seats)
                    self.vs, self.timer = ROUND_OVER, ROUND_OVER_S
                return
            if self.vs == MATCH_OVER:
                return                                  # ESC leaves: a rematch is hosted afresh
            super().update(dt)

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

        def _draw_online(self, screen):
            """HOST A ROOM / JOIN WITH A CODE."""
            t = pygame.time.get_ticks() / 1000
            self.background.draw(screen, t * 120, t, t, world_x=t * 120 + WIDTH / 2)
            title = text_surface("VERSUS ONLINE", 64, (255, 255, 255))
            pa.gfx.blit(screen, title, (WIDTH // 2 - title.get_width() // 2, 70))
            w, h, gap = 360, 240, 30
            for k, (key, name, lines) in enumerate((
                    ('host', "HOST A ROOM", ["You get a code to send", "to up to three friends."]),
                    ('join', "JOIN", ["Copy the code a friend sent", "(or type it), then ENTER."]),
                    ('watch', "WATCH", ["Join a room with its code", "to watch, not to play."]))):
                x, y = WIDTH // 2 - (3 * w + 2 * gap) // 2 + k * (w + gap), 190
                chosen = self.choice == key
                colour = (57, 255, 20) if chosen else (90, 110, 100)
                pa.gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 215), 14), (x, y))
                pa.gfx.rect(screen, colour, (x, y, w, h), 3 if chosen else 1, border_radius=14)
                head = text_surface(name, 40, colour)
                pa.gfx.blit(screen, head, (x + w // 2 - head.get_width() // 2, y + 30))
                for i, line in enumerate(lines):
                    surf = text_surface(line, 24, (215, 215, 230))
                    pa.gfx.blit(screen, surf, (x + w // 2 - surf.get_width() // 2, y + 100 + 32 * i))
                if key == self.choice and key != 'host' and self.typed:
                    field = text_surface(self.typed, 32, (255, 255, 255))
                    pa.gfx.blit(screen, field, (x + w // 2 - field.get_width() // 2, y + 180))
            if self.note:
                note = text_surface(self.note, 24, (255, 90, 90))
                pa.gfx.blit(screen, note, (WIDTH // 2 - note.get_width() // 2, 470))
            keys = text_surface("LEFT / RIGHT  CHOOSE     ENTER / A  GO     ESC / B  BACK", 22, (170, 170, 200))
            pa.gfx.blit(screen, keys, (WIDTH // 2 - keys.get_width() // 2, HEIGHT - 80))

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

        def _draw_net_lobby(self, screen):
            t = pygame.time.get_ticks() / 1000
            self.background.draw(screen, t * 120, t, t, world_x=t * 120 + WIDTH / 2)
            hosting = self.net.host is None
            lines = [("VERSUS ONLINE", 64, (255, 255, 255))]
            if hosting:
                lines += [("YOUR ROOM'S CODE" + ("  (COPIED: PASTE IT TO YOUR FRIENDS)" if self.copied else ""),
                           24, (200, 200, 230)),
                          (self.code or self.address, 48, (0, 255, 255)),
                          ("ON THE SAME NETWORK IT JUST WORKS; OVER THE INTERNET YOUR PORT "
                           f"{self.net.link.port} HAS TO BE OPEN", 18, (150, 150, 175))]
                for seat, address in sorted(self.net.roster.items()):
                    who = "YOU" if address is None else address[0]
                    name = self.net.names.get(seat)
                    lines.append((f"P{seat + 1}   {name + '  ' if name else ''}({who})", 28, RGB[seat]))
                if self.net.watching:
                    lines.append((f"WATCHING: {len(self.net.watching)}", 22, (180, 180, 200)))
                if self.net.players() == 4:
                    mode = "2 V 2: P1 + P2 AGAINST P3 + P4" if self.two_phantoms else "ONE PHANTOM, THREE RUNNERS"
                    lines.append((f"{mode}    (Y / TAB TO CHANGE)", 22, (255, 220, 120)))
                if self.net.players() >= 3:
                    lines.append((self._side_words(), 22, (255, 220, 120)))
                ready = self.net.players() >= 2
                lines.append(("START / ENTER TO PLAY    ESC / B TO LEAVE" if ready else "WAITING FOR A FRIEND TO JOIN    ESC / B TO LEAVE",
                              24, (255, 255, 255) if ready else (160, 160, 180)))
            else:
                host = f"{self.net.host[0]}:{self.net.host[1]}"
                if self.net.seat is None:
                    lines += [(f"LOOKING FOR {host}...", 28, (200, 200, 230)),
                              ("THE HOST HAS TO BE HOSTING, AND ITS PORT OPEN", 22, (160, 160, 180))]
                elif self.net.is_watcher:
                    lines += [("IN THE ROOM, WATCHING", 34, (200, 200, 230)),
                              ("THE MATCH SHOWS WHEN THE NEXT ROUND BEGINS", 24, (200, 200, 230))]
                else:
                    lines += [(f"IN THE ROOM AS P{self.net.seat + 1}", 34, RGB[self.net.seat]),
                              ("WAITING FOR THE HOST TO START", 24, (200, 200, 230))]
                lines.append(("ESC / B TO LEAVE", 22, (160, 160, 180)))
            surfs = [text_surface(words, size, colour) for words, size, colour in lines]
            h = sum(surf.get_height() + 22 for surf in surfs) + 40
            w = max(surf.get_width() for surf in surfs) + 80
            pa.gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 215), 14), (WIDTH // 2 - w // 2, 90))
            y = 110
            for surf in surfs:
                pa.gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, y))
                y += surf.get_height() + 22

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
# bomb would spoil a lesson), shown one move at a time, each waiting until it has been done.

PRACTICE_NICE_S = 1.0       # the NICE! between one move and the next
PRACTICE_DONE_S = 3.5       # the last card, then back to the menu


def build_practice(pa):
    """The PhantomPractice class, on *pa*: the game module."""
    VersusGame = build(pa)

    class PhantomPractice(VersusGame):
        SHOW_CLOCK = False                          # no clock and no rounds: it waits on you
        STEPS = ('back', 'sprint', 'pounce', 'air_jump', 'eye', 'wall', 'strike', 'blink', 'catch')

        def __init__(self):
            super().__init__()
            self.lobby.devices = [KEYBOARD, Bot('easy')]
            self.match = versus.Match(2)
            self.match_seed = random.getrandbits(32)
            self.step_at = 0
            self._count = 0
            self._nice = 0.0
            self._done_timer = None
            self.start_round()

        def start_round(self):
            super().start_round()
            bot = self._bots[1]
            bot.t = dict(bot.t, kit=0, shoot_at=0)      # no shot, trap, Reversal or snare: nothing stuns a lesson
            self.sim.rules.round_frames = 10 ** 9
            self.vs = PLAYING

        def player_name(self, i):
            return "YOU" if i == 0 else "BOT"

        def to_lobby(self):
            self.handoff = 'menu'                       # ESC or START: back to the game's menu

        def seat_keys(self, people_only=False):
            """You steer the Phantom on any device; the bot runs."""
            me = pa.merged_keys(self.input.game_keys(pygame.key.get_pressed()), pa.ActionKeys(self.eye_keys(0)))
            return [me, None if people_only else self._bots[1](self.sim, self.sim.seats[1])]

        def practice_step(self):
            """The move being learned, or None once they all are."""
            if self._done_timer is not None or self.step_at >= len(self.STEPS):
                return None
            return self.STEPS[self.step_at]

        # ---- the buttons, as this player has them ---------------------------------------
        def label(self, action):
            if self.input.last_device == 'pad' and any(True for _ in self.input.pads()):
                family = self.input.pad_family()
                control = {'super': pa.SUPER_PAD, 'breakthrough': pa.pad.BREAKTHROUGH}.get(action)
                return pa.pad.label(control if control else self.input.pad_bindings[action], family)
            key = {'super': pa.SUPER_KEY, 'breakthrough': pa.BREAKTHROUGH_KEY}.get(action)
            return pa.key_label(key if key else self.input.bindings[action]).upper()

        def eye_label(self):
            on_pad = self.input.last_device == 'pad' and any(True for _ in self.input.pads())
            return "THE RIGHT STICK" if on_pad else "THE MOUSE, OR I J K L"

        def cue_words(self, step=None):
            L = self.label
            step = step or self.practice_step()
            return {
                'back': f"YOU RUN ON BY YOURSELF.  HOLD {L('holdback')} TO TURN BACK",
                'sprint': f"HOLD {L('dash')} TO SPRINT.  IT RUNS ON A TANK",
                'pounce': f"TAP {L('dash')} TO POUNCE: A LUNGE THAT CATCHES",
                'air_jump': f"{L('jump')} TO JUMP, THEN {L('jump')} AGAIN IN THE AIR",
                'eye': f"YOUR EYE IS THE RETICLE.  MOVE IT WITH {self.eye_label()}",
                'wall': f"{L('shoot')}: RAISE A WALL WHERE YOUR EYE IS.  PUT IT IN THEIR WAY",
                'strike': f"{L('breakthrough')}: A STRIKE WHERE YOUR EYE IS.  AIM AHEAD OF THEM",
                'blink': f"{L('super')}: BLINK TO YOUR EYE.  ALL THREE COST DREAD, WHICH REFILLS",
                'catch': f"NOW CATCH THEM: WALL THEM IN, BLINK AHEAD, POUNCE ({L('dash')})",
            }.get(step, "YOU ARE READY TO HUNT")

        # ---- each frame ------------------------------------------------------------------
        def update(self, dt):
            fresh = self._pressed()
            if any(c == 'start' for _, c in fresh):
                self.handoff = 'menu'
                return
            self.sim.step(dt, self._take_latched(self.seat_keys()))
            if self._done_timer is not None:
                self._done_timer -= dt
                if self._done_timer <= 0:
                    self.handoff = 'menu'
                return
            step = self.practice_step()
            if self._nice > 0:
                self._nice -= dt
                if self._nice <= 0:
                    self._advance()
            elif self._done(step):
                if step == 'catch':
                    self._done_timer = PRACTICE_DONE_S
                    self.sound.play('beep_go')
                    return
                self._nice = PRACTICE_NICE_S
                self.sound.play('perfect_dash')
            self._revive()

        def _advance(self):
            """On to the next move, with every trick and the pounce ready for it."""
            self.step_at += 1
            self._count = 0
            e = self.sim.enemy
            e.pounce_cooldown = e.blink_cooldown = 0
            e.dread = float(pa.VERSUS_DREAD_MAX)
            self._eye_was = tuple(e.eye)

        def _done(self, step):
            e, rules = self.sim.enemy, self.sim.rules
            pad = e.pilot
            if pad is None:
                return False
            if step == 'back':
                self._count += 1 if pad.back else 0
                return self._count >= 20
            if step == 'sprint':
                self._count += 1 if pad.sprint and not e.pouncing and not e.pounce_tell and e.vx > e.base_speed * 1.2 else 0
                return self._count >= 30
            if step == 'pounce':
                return e.pouncing > 0
            if step == 'air_jump':
                return not e.on_ground and e.air_jumps == 0
            if step == 'eye':
                was = getattr(self, '_eye_was', None) or tuple(e.eye)
                self._count += abs(e.eye[0] - was[0]) + abs(e.eye[1] - was[1])
                self._eye_was = tuple(e.eye)
                return self._count >= 300
            if step in ('wall', 'strike'):
                return any(ev[0] == 'cast' and ev[1] == step for ev in self.sim.haunt_events)
            if step == 'blink':
                return any(ev[0] == 'land' and ev[1] == 'blink' for ev in self.sim.haunt_events)
            if step == 'catch':
                return self.sim.seats[1].out is not None
            return False

        def _revive(self):
            """A runner out before the last move is back, ahead: the lesson goes on."""
            seat = self.sim.seats[1]
            if seat.out is None or self.practice_step() == 'catch':
                return
            p, e = seat.player, self.sim.enemy
            seat.out = seat.out_at = None
            p.world_x = e.world_x + 600
            p.y, p.vy = pa.GROUND_Y - 300, 0.0
            p.health = p.max_health
            p.invincible = 90
            self.sim.rules.over = None

        # ---- drawing ---------------------------------------------------------------------
        def draw(self):
            pa.frame_surface()
            screen = pa.screen
            pa.gfx.set_clip(screen, None)
            self._draw_round(screen)
            self._draw_cue(screen)
            pa.present()

        def _draw_cue(self, screen):
            w, h, top = 900, 118, 104
            left = WIDTH // 2 - w // 2
            pa.gfx.blit(screen, alpha_rect(w, h, (8, 8, 20, 215), 12), (left, top))
            pa.gfx.rect(screen, (255, 60, 90), (left, top, w, h), 2, border_radius=12)
            done = self._done_timer is not None
            head = text_surface("LEARN THE PHANTOM" + ("" if done else f"   {self.step_at + 1} / {len(self.STEPS)}"),
                                18, (200, 180, 200))
            pa.gfx.blit(screen, head, (WIDTH // 2 - head.get_width() // 2, top + 10))
            if self._nice > 0:
                words, colour, size = "NICE!", (57, 255, 20), 40
            else:
                words, colour, size = self.cue_words(), (255, 255, 255), 28
            said = text_surface(words, size, colour)
            pa.gfx.blit(screen, said, (WIDTH // 2 - said.get_width() // 2, top + 38))
            dots = len(self.STEPS)
            x0 = WIDTH // 2 - (dots * 18) // 2
            for k in range(dots):
                lit = k < self.step_at or done
                pa.gfx.rect(screen, (255, 60, 90) if lit else (60, 50, 70), (x0 + k * 18, top + h - 20, 12, 8),
                            border_radius=3)

    return PhantomPractice
