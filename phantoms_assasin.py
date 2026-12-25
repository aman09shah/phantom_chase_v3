# ============================================================================
# Phantom Chase: Neural Hunter
# ============================================================================

import os
# NumPy's maths library reserves memory for every thread it might use: about 640 MB on an
# 8-core laptop, for a game that needs 150, and a run died of "Out of memory".  One thread is
# all the game's small sums want.  It only counts if set before anything loads NumPy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import datetime
import zlib
import pygame
try:
    import numpy as np      # only to synthesise audio when the baked files are missing
except ImportError:         # a build without numpy plays the baked files instead
    np = None
import random
import math
import pickle
import time
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import ClassVar, List
import collections
import functools
import json
import sys

# Windows with display scaling (125% on a 1080p laptop) told an unaware game its
# screen was 1536x864: SDL stretched 1280x720 to that, then Windows stretched the
# result again to 1920x1080 -- two blurry scalings.  Declaring the game aware of
# the real resolution leaves one.  Set before pygame opens the display.
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")

try:
    pygame.mixer.pre_init(44100, -16, 2, 512)
except Exception:
    pass
pygame.init()

# Every gameplay number worth balancing lives in phantom_chase/tuning.py.
from phantom_chase.tuning import *  # noqa: E402,F403
from phantom_chase.screen import FPS, HEIGHT, WIDTH  # noqa: E402
from phantom_chase.audio import (AUDIO_DIR, INTRO_SOUND_NAMES, MUSIC_NAMES, SFX_NAMES,  # noqa: E402,F401
                                 SoundManager, load_baked_sounds)
from phantom_chase.render import (BEAM_STEPS, CachedFont, LabelFont, alpha_ellipse, alpha_rect,  # noqa: E402
                                  dim_overlay, edge_glow, get_font, get_font_sized, glow_circle,
                                  launch_beam, sun_glow, text_surface)
from phantom_chase import districts, draw as gfx, history, loadout, missions, pad, paths, saveguard, shatter, skyline
from phantom_chase import devmode, effects, hud, hunt, skins, stats_view, unlocks
from phantom_chase import blaster_art, coin_art, glyphs, icons, impact, movelist, neon_sign, powerup_art
from phantom_chase import play_cards, screen_break
from phantom_chase import trap as traps
from phantom_chase import fx as senses
from phantom_chase import challenge as challenges
from phantom_chase import SUPPORT_EMAIL, VERSION, crash
from phantom_chase import hardlight as hl
from phantom_chase import tutorial as tut
from phantom_chase import menu_city
from phantom_chase.menu_city import MenuCity
from phantom_chase.hunter import HunterController, body_state as hunter_body_state
from phantom_chase.hunter import detect_events as hunter_events
from phantom_chase.reading import PlayReading
from phantom_chase.sprites import (RUNNER_AX, RUNNER_AY, RUNNER_FRAMES, RUNNER_H, RUNNER_STRIDE_PX,
                                   RUNNER_W, runner_joints, runner_frame, runner_pose)
from phantom_chase.sprites import (ANCHOR_X, ANCHOR_Y, FACE_CENTRE, FACE_SIZE, PHANTOM_FPS, PHANTOM_FRAMES,
                                   SPRITE_H, SPRITE_W, VOID as PHANTOM_VOID, crouch_scale, crouch_step, eye_positions,
                                   phantom_frame, phantom_parts)
from phantom_chase.anim import (Track, in_cubic, in_out_cubic, in_quad, out_back, out_cubic, out_expo,  # noqa: E402
                                out_quad, window)

# ============================================================================
# CONSTANTS
# ============================================================================



WINDOW_SIZE = (1600, 900)        # the window the game asks for, where the screen has room

# Everything the game writes lives in the per-user data folder, not next to the
# game: an installed copy sits somewhere read-only, and a relative name follows
# whatever folder the game was started from.  See phantom_chase/paths.py.
SAVE_FILE = paths.resolve("phantom_chase_save.json")
RUNS_FILE = paths.resolve(history.FILE)   # one line per finished run, for reading play back
LOG_FILE = paths.resolve("phantom_chase_display.log")
BACKUP_SUFFIX = ".bak"                    # the save before this one, if this one will not load

# A save written by an earlier build is beside the game; bring it across before
# anything reads a setting out of it, which the display does on the next page.
_MIGRATED = [] if os.environ.get('SDL_VIDEODRIVER') == 'dummy' else paths.migrate(
    ["phantom_chase_save.json", history.FILE])


_display = None                 # (fullscreen, sharp) as the display is now set up
_window = None                  # what SDL shows; the game draws on `screen` instead
_sharp = True                   # how a window smaller than the frame has it fitted
_vsync_spent = False            # whether this process has already opened a vsync display

# The game is written on a 1280x720 screen and drawn at whatever the real screen
# is: on a 1080p monitor every line, letter and sprite is built one and a half
# times bigger, so fullscreen shows real detail instead of a 720p picture pulled
# to fit.  Above twice the size there is nothing left to see and the frame costs
# more than it is worth, so that is the ceiling.
MAX_RENDER_SCALE = 2.0

# Drawing at twice the size measured 46-50 fps where one and a half times holds
# 60, so the sharpest setting is the wrong default and the choice is the
# player's.  Each is a share of the way from 1280x720 to everything the screen
# has: SHARP draws the screen's own resolution, PERFORMANCE 1280x720, and
# BALANCED halfway.  They were ceilings (1, 1.5 and 2 times), which on a 1080p
# screen made BALANCED and SHARP the same 1.5 -- a choice that changed nothing
# on the most common screen there is.
QUALITY_SHARE = {'performance': 0.0, 'balanced': 0.5, 'sharp': 1.0}
QUALITY_ORDER = ('performance', 'balanced', 'sharp')


def work_area():
    """How big a window the desktop has room for, with the taskbar out of the way."""
    try:
        screen_w, screen_h = pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError):
        return WINDOW_SIZE
    width, height = screen_w, round(screen_h * 0.92)   # room for a title bar and a taskbar
    if os.name == 'nt':
        try:
            import ctypes
            import ctypes.wintypes
            box = ctypes.wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(box), 0):
                width, height = box.right - box.left, box.bottom - box.top
        except Exception:                   # any platform that is not the one above
            pass
    # Windows answers that question in whatever units the process is aware of,
    # which is not always the units SDL reports the screen in; a window larger
    # than the screen is the failure that guards against.
    return (min(width, screen_w), min(height, screen_h))


def window_room():
    """The largest window the game would like, that the desktop has room for."""
    width, height = work_area()
    return (min(WINDOW_SIZE[0], width), min(WINDOW_SIZE[1], height))


def saved_quality():
    """The quality setting, read before the game itself has loaded it."""
    quality = _saved_setting('render_quality', None)
    if quality in QUALITY_SHARE:
        return quality
    # Before there were three of these there was one switch, and off meant 1x.
    return 'balanced' if _saved_setting('full_resolution', True) else 'performance'


def native_scale(fullscreen):
    """The scale that fills the window: every pixel it has, up to MAX_RENDER_SCALE."""
    try:
        desktop = pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError):
        return 1.0
    width, height = desktop if fullscreen else window_room()
    return max(1.0, min(MAX_RENDER_SCALE, width / WIDTH, height / HEIGHT))


def quality_scale(quality, fullscreen):
    """The scale *quality* draws at, shown *fullscreen* or not."""
    return 1.0 + (native_scale(fullscreen) - 1.0) * QUALITY_SHARE[quality]


def quality_size(quality, fullscreen):
    """The frame *quality* draws, in real pixels: what the settings row says it is."""
    scale = quality_scale(quality, fullscreen)
    return (round(WIDTH * scale), round(HEIGHT * scale))


def window_size(fullscreen):
    """The window: the room there is, whatever the quality.

    PERFORMANCE used to open a 1280x720 window instead of drawing 1280x720 and
    stretching it, so lowering the quality also shrank the game on the screen.
    """
    scale = native_scale(fullscreen)
    return (round(WIDTH * scale), round(HEIGHT * scale))


def choose_render_scale(fullscreen=None):
    """How big to draw: the player's quality setting, against where it will be shown.

    At SHARP the window is the size of the frame (see set_display_mode), so the
    finished picture reaches the screen without being resampled; below it the
    frame is drawn smaller and present() stretches it, which costs one resample
    and buys back far more drawing time than that.
    """
    override = os.environ.get('PHANTOM_RENDER_SCALE')
    if override:
        return max(1.0, min(MAX_RENDER_SCALE, float(override)))
    if os.environ.get('SDL_VIDEODRIVER') == 'dummy':
        return 1.0                  # headless: nothing is shown, so draw at 1x
    if fullscreen is None:
        fullscreen = True                   # always (Aman, 15 November: no windowed mode)
    return quality_scale(saved_quality(), fullscreen)


def _open_display(size, flags=0):
    """Open the display, asking for vsync once and never a second time.

    On pygame-ce 2.5.8 / SDL 2.32.10, a display that was opened with vsync and is
    then opened again asking for vsync comes back alive but blank: the window
    responds, the loop runs, flip() returns, and nothing it draws ever reaches the
    screen.  It is not raised as an error and the surface still reports the size
    that was asked for, so there is nothing to catch and nothing to notice --
    which is exactly how it shipped.  Laundering the handle through a window with
    no vsync in between does not clear it either; once a process has had one, the
    second request is fatal however it is spelled.  So the first window gets
    vsync and every window after it goes without, which costs tearing on a
    display mode the player changed by hand and keeps the game visible.
    """
    global _vsync_spent
    if not _vsync_spent:
        try:
            surface = pygame.display.set_mode(size, flags, vsync=1)
            _vsync_spent = True
            return surface
        except pygame.error:
            _vsync_spent = True                 # refused, but never ask twice
    return pygame.display.set_mode(size, flags)


def _saved_setting(key, default):
    """One setting, read from the save file before the game itself has loaded it."""
    try:
        with open(SAVE_FILE) as f:
            return json.load(f).get('settings', {}).get(key, default)
    except (OSError, ValueError):
        return default


def set_display_mode(fullscreen=False, sharp=None):
    """Open the window, or switch it to or from fullscreen.

    The game draws a frame the size of the screen (see choose_render_scale) onto
    `screen`, and present() puts it on the window, fitting it if the window is
    smaller.  The fitting is ours rather than SDL's: SDL's SCALED display will
    not present into a window smaller than the picture -- it showed nothing at
    all -- and re-opening a SCALED display mid-game crashes pygame-ce 2.5.8.  A
    plain window has neither problem, and switching one in and out of fullscreen
    is steady.

    *sharp* chooses how a window smaller than the frame has it fitted; None reads
    the player's saved choice, because the display is opened before the game has
    loaded it.
    """
    global screen, _display, _window
    if sharp is None:
        sharp = _saved_setting('sharp_scaling', True)
    set_scaling(sharp)
    if os.environ.get('SDL_VIDEODRIVER') == 'dummy':
        # Headless (tests, training workers): nothing to present to.  A real window
        # that is already open belongs to a running game, and neither it nor the
        # scale its art was built at is ours to disturb.
        if pygame.display.get_surface() is None:
            gfx.set_scale(choose_render_scale())     # 1, unless asked for otherwise
            pygame.display.set_mode((WIDTH, HEIGHT))
        screen = gfx.surface((WIDTH, HEIGHT))
        _window = None
        return screen
    if _display is None:
        # Once, before anything is drawn or cached, and for the mode the game is
        # starting in: art built at one scale cannot be re-made at another while
        # a run is going (the parallax, the grid and the glitch layers all hold
        # surfaces of real pixels), so F11 moves the window and leaves the scale.
        gfx.set_scale(choose_render_scale(fullscreen))
    if _display is None or _display[0] != fullscreen:
        if fullscreen:
            # The desktop's own size: the frame was built for it, so it arrives pixel for pixel
            try:
                size = pygame.display.get_desktop_sizes()[0]
            except (pygame.error, IndexError):
                size = gfx.sized((WIDTH, HEIGHT))
            _window = _open_display(size, pygame.FULLSCREEN)
        else:
            # The room there is: at SHARP that is the frame's own size, so present()
            # blits instead of resampling; below it, present() stretches the frame
            _window = _open_display(window_size(False))
    _display = (fullscreen, sharp)
    _window = pygame.display.get_surface()
    # The game draws on its own surface, in the 1280x720 the code is written in
    screen = gfx.surface((WIDTH, HEIGHT)).convert()
    _note_display(f"{'fullscreen' if fullscreen else 'windowed'}: scale {gfx.scale}, "
                  f"frame {pygame.Surface.get_size(screen)}, window {pygame.Surface.get_size(_window)}, "
                  f"sharp {sharp}, quality {saved_quality()}")
    return screen


def frame_surface():
    """The surface the game draws on, rebuilt if it no longer matches the render scale.

    Drawing is in the game's 1280x720 and the frame holds however many real pixels
    that is; if the two ever disagree -- a scale settled after the frame was made --
    the picture comes out laid out at one size inside a frame of another, which is
    the bug this forecloses.  Normally this compares two pairs of numbers and returns.
    """
    global screen
    want = gfx.sized((WIDTH, HEIGHT))
    if screen is None or pygame.Surface.get_size(screen) != want:
        _note_display(f"frame rebuilt at {want} (was {pygame.Surface.get_size(screen) if screen else None})")
        fresh = gfx.surface((WIDTH, HEIGHT))
        screen = fresh.convert() if pygame.display.get_surface() is not None else fresh
    return screen


def set_scaling(sharp):
    """How a window smaller than the frame has it fitted: smoothly, or crisply."""
    global _sharp
    _sharp = bool(sharp)


def _note_display(what):
    """Write one line about the display, so a screen that came out wrong can be explained."""
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {what}\n")
    except OSError:                             # a read-only folder is no reason to stop
        pass


CRASH_DIR = paths.resolve("crash_reports")


def report_crash(exc_type, exc, tb):
    """Write a crash down as a report of its own, and tell the player where it went.

    A windowed build has no console: an unhandled error closed the window with
    nothing said and nothing kept.  So it goes into a report with what the game was
    doing (phantom_chase/crash.py), and the player is told in a dialog that offers
    to open the folder -- after the display is torn down, because a fullscreen
    window sits on top of one.  The next launch asks for it again, on the menu.
    """
    import traceback
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        report = crash.write_report(CRASH_DIR, exc_type, exc, tb, VERSION, LOG_FILE)
        where = str(paths.shown(report))
    except Exception:                       # noqa: BLE001 - a report that fails must not hide the error
        report = where = None
    if sys.stderr is not None:              # a windowed build has none: writing to it raised here,
        sys.stderr.write(text)              # before the dialog, so the dialog never came up
    try:                                    # so a dialog is not behind a fullscreen window
        pygame.display.quit()
    except Exception:
        pass
    line = f"{exc_type.__name__}: {exc}"
    message = ("Phantom Chase has stopped.\n\n"
               f"{line}\n\n"
               "Your progress up to the last save is safe.\n\n"
               + (f"A crash report was saved to:\n{where}\n\n"
                  "Would you send it to us, so it can be fixed?\n\n"
                  "Yes:  email it (it is copied for you: paste it into the email)\n"
                  "No:  open the folder it is in\n"
                  "Cancel:  close" if where else "No crash report could be written."))
    print(message, file=sys.stderr)
    answer = crash_dialog(message, ask=bool(where))
    if answer == 'email':
        crash.send_report(report, VERSION, SUPPORT_EMAIL)
    elif answer == 'folder':
        crash.open_folder(Path(CRASH_DIR))


def crash_dialog(message, ask):
    """Say it in a dialog on Windows: 'email' or 'folder' for what the player chose, else None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        MB_YESNOCANCEL, MB_ICONERROR, IDYES, IDNO = 0x3, 0x10, 6, 7
        answer = ctypes.windll.user32.MessageBoxW(None, message, "Phantom Chase",
                                                  MB_ICONERROR | (MB_YESNOCANCEL if ask else 0))
        return {IDYES: 'email', IDNO: 'folder'}.get(answer) if ask else None
    except Exception:                       # noqa: BLE001 - no dialog: the console has it
        return None


def present():
    """Put the frame the game just drew on the screen, fitted to the window."""
    if _window is not None and screen is not _window:
        size = pygame.Surface.get_size(_window)
        if size == pygame.Surface.get_size(screen):
            pygame.Surface.blit(_window, screen, (0, 0))
        elif _sharp:
            pygame.transform.smoothscale(screen, size, _window)
        else:
            pygame.transform.scale(screen, size, _window)
    pygame.display.flip()


def mouse_pos(pos=None):
    """Where the mouse is in the game's own coordinates, whatever size the window is."""
    x, y = pygame.mouse.get_pos() if pos is None else pos
    if _window is None:
        return (x, y)
    width, height = pygame.Surface.get_size(_window)
    return (round(x * WIDTH / width), round(y * HEIGHT / height))


def logical_event(event):
    """The same event with its mouse position in the game's coordinates."""
    if _window is None or not hasattr(event, 'pos'):
        return event
    width, _ = pygame.Surface.get_size(_window)
    fields = dict(event.dict)
    fields['pos'] = mouse_pos(event.pos)
    if 'rel' in fields:
        across = WIDTH / width
        fields['rel'] = (fields['rel'][0] * across, fields['rel'][1] * across)
    return pygame.event.Event(event.type, fields)


def set_window_icon():
    """The window, taskbar and alt-tab icon: the game's own droid, not pygame's snake.

    Before the display is opened, which is where SDL takes it for every window.
    tools/make_icon.py draws assets/icon.png from the runner sprite.
    """
    if os.environ.get('SDL_VIDEODRIVER') == 'dummy':
        return
    try:
        pygame.display.set_icon(pygame.image.load(paths.resource('assets', 'icon.png')))
    except (pygame.error, OSError) as exc:
        _note_display(f"no window icon: {exc}")


set_window_icon()
# In the mode the player left it in, rather than windowed and then switched a
# moment later: re-opening the display is what the vsync bug above is about, and
# the render scale is chosen once, for the window that is actually going to be
# used.  Opening windowed first picked a scale for a window the game never had.
screen = set_display_mode(True)        # fullscreen, always: there is no windowed mode (Aman, 15 November)
# What the game is actually drawing at, as against what the settings now say: the
# render scale is fixed before any art is built and cannot be changed under a
# running game, so a changed quality is marked as waiting for a restart.
RUNNING_QUALITY = saved_quality()
pygame.display.set_caption("Phantom Chase: Neural Hunter")
clock = pygame.time.Clock()

VOID = (8, 8, 18)
NEON_CYAN = (0, 255, 255)
NEON_PINK = (255, 0, 128)
NEON_PURPLE = (180, 0, 255)
NEON_GREEN = (0, 255, 100)
NEON_YELLOW = (255, 255, 0)
NEON_RED = (255, 50, 50)
NEON_ORANGE = (255, 100, 0)
NEON_BLUE = (0, 120, 255)
WHITE = (255, 255, 255)
DARK_GRID = (18, 18, 35)
# The colour each skin draws the runner in.  It was a dict literal inside the drawing
# code, where a skin added to the roster fell back to cyan with nothing saying so.
SKIN_COLOURS = {'cyan': NEON_CYAN, 'pink': NEON_PINK, 'green': NEON_GREEN,
                'gold': (255, 200, 50), 'crimson': (200, 30, 30),
                'ice': (130, 200, 255), 'shadow': (140, 50, 200),
                'acid': (190, 255, 60), 'cobalt': (70, 130, 255), 'chrome': (205, 220, 240)}
PLATFORM_SIDE = (55, 55, 75)
MENU_BG = (12, 12, 25)

SPAWN_X = 300
SPAWN_Y = HEIGHT - 150
GROUND_Y = HEIGHT - 100

STATE_MENU = 0
STATE_PLAYING = 1
STATE_PAUSED = 2
STATE_SHOP = 3
STATE_GAME_OVER = 4
STATE_CONTINUE = 5
STATE_COUNTDOWN = 6
STATE_BOOT_SCREEN = 7
STATE_GUIDE = 8
STATE_SETTINGS = 9
STATE_STATS = 10
STATE_CONTROLS = 11
STATE_MODES = 12
STATE_TUTORIAL_END = 13
STATE_DEV = 14             # the developer panel: F10, run from the code (devmode)
STATE_FRIENDS = 15         # FRIENDS: a challenge for a friend, theirs to answer, local versus
STATE_MOVES = 16           # THE MOVE LIST: every move, its input, it happening, when to use it (movelist.py)
STATE_CHALLENGES = 17      # CHALLENGES: the missions, the daily streak and the feats, each with its reward


# Player settings, persisted in the save file (Settings menu).
DEFAULT_SETTINGS = {'sound': True, 'music_volume': 100, 'sfx_volume': 100,
                    'flash_effects': True, 'controls_hint': 'auto', 'sharp_scaling': True,
                    'debug_readouts': False, 'render_quality': 'balanced', 'mode': 'rookie',
                    'character': 'droid', 'player_name': '', 'difficulty': 'normal',
                    'play_tab': 'run', 'hunt_runners': HUNT_RUNNERS_DEFAULT}   # PLAY's RUN / HUNT, and the hunt's runners
NAME_MAX = 12               # a player's name: on their friend challenges and in online rooms
NAME_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ')


def clean_name(text):
    """A name as the game keeps it: capitals, digits and single spaces, NAME_MAX at most."""
    name = ''.join(ch for ch in str(text or '').upper() if ch in NAME_CHARS)
    return ' '.join(name.split())[:NAME_MAX]


# Who is chasing: the scripted rules, or the learned history chaser.
MODES = ('rookie', 'hunter')
# Name, colour, what it is in a few words, and what that means for the player.
MODE_INFO = {
    'rookie': ('ROOKIE', (0, 255, 255), "Fixed rules",
               ["The same chase every run:", "learn it, then beat it."]),
    'hunter': ('HUNTER', (255, 50, 80), "Trained on runners",
               ["Reads your jumps, dashes", "and shots, then says so."]),
}
# Modes that have left the game, and the colour the runs played in them keep on the Stats
# chart: Adaptive went in 1.9.0, and its runs are still in the player's history.
RETIRED_MODE_COLOURS = {'adaptive': (180, 0, 255)}
SETTING_LABELS = {'sound': 'SOUND',                                       # on / off
                  'flash_effects': 'FLASH EFFECTS', 'sharp_scaling': 'SCALING'}
RETIRED_SETTINGS = ('fullscreen', 'screen_shake')   # gone (Aman, 15 November): dropped from old saves
# What an on/off setting says it is, where ON and OFF would not say: SHARP SCALING: ON
# meant smooth, which is the opposite of what it read as.
SETTING_WORDS = {'sharp_scaling': ('SMOOTH', 'CRISP')}
# Settings that are a choice from a list rather than on or off.
CHOICE_LABELS = {'render_quality': 'QUALITY', 'controls_hint': 'CONTROLS HINT'}
CHOICE_VALUES = {'render_quality': QUALITY_ORDER, 'controls_hint': ('auto', 'on', 'off')}
# Shown beside the settings menu for the selected row (render quality's is worked out
# for this screen by Game._quality_help_lines).
SETTING_HELP = {
    'player_name': "Your name, on the friend challenges you send and in online rooms, and nowhere "
                   "else. ENTER, type it, ENTER again. Letters, numbers and spaces, up to 12.",
    'sound': "All sound and music. M toggles it during play.",
    'music_volume': "LEFT / RIGHT change it; ENTER steps it up.",
    'sfx_volume': "LEFT / RIGHT change it; ENTER steps it up.",
    'flash_effects': "The red flash when you are hit, and the flash when shooting unlocks.",
    'controls_hint': "The key reminder along the bottom of the screen. AUTO shows it at the "
                     "start of your first few runs and while you aim a trap; ON and OFF keep it.",
    'sharp_scaling': "How the picture is stretched to fill the screen when it is drawn with fewer "
                     "pixels than the screen has: at PERFORMANCE and BALANCED. SMOOTH blends "
                     "the pixels together. CRISP keeps their hard edges, a little unevenly.",
    'controls': "Move jump, holdback, dash and shoot to other keys.",
    'guide': "How the chase works: every rule, threat, power-up and shop item, and the MOVE LIST, "
             "every move shown happening.",
    'reset': "Erase coins, purchases, high scores and stats. Press twice; settings stay.",
}
VOLUME_LABELS = {'music_volume': 'MUSIC', 'sfx_volume': 'EFFECTS'}        # percent
VOLUME_STEP = 25
# Lifetime stats, persisted in the save file (Stats menu), updated when a run ends.
DEFAULT_STATS = {'runs': 0, 'best_distance_m': 0, 'total_distance_m': 0, 'coins_collected': 0,
                 'time_played_s': 0, 'longest_run_s': 0, 'continues_used': 0, 'best_combo': 0,
                 'perfect_dashes': 0, 'best_perfect_run': 0,
                 'best_district': 0, 'smashes': 0}     # ...and what the characters are earned by (unlocks)

# ---- scoring ------------------------------------------------------------------
# Distance is the score; coins add to it, and more when collected in a row.
# Scores used to add 500 for every coin still held at death, which was worth
# three times the run itself and made the high score a count of coins not
# spent.  Saves scored that way have no score_version (see Game.__init__).
# Version 3: the combo breaks on a hit and pays in COMBO_TIERS, up to x5, where it never broke
# and paid x3 from 20 coins on -- so a version 2 high score is kept apart as well.
# Version 4: each difficulty scores the share of a run measured to keep it fair (DIFFICULTY's
# 'score', x0.8 / x1 / x1.2), where version 3 had x0.75 / x1 / x1.5 for a day and none before.
SCORE_VERSION = 4
# How a save numbers its levels.  Version 2: every move owned from the first run, with a weaker
# level 1 for the dash, the blaster and the trap, so a version 1 save's levels of those move up
# by one (Game._migrate_to_starter_levels).  A save with no version is version 1.
LOADOUT_VERSION = 2


def combo_multiplier(streak):
    """What a coin is worth, in COIN_POINTS, when it makes the streak *streak* long."""
    return 1 + sum(streak >= at for at in COMBO_TIERS)


def combo_progress(streak):
    """How far *streak* is from the tier it is in to the next, 0..1; None at the top."""
    tier = combo_multiplier(streak) - 1
    if tier >= len(COMBO_TIERS):
        return None
    lo = COMBO_TIERS[tier - 1] if tier else 0
    return (streak - lo) / (COMBO_TIERS[tier] - lo)


def score_breakdown(player, owned_abilities, level='normal'):
    """How a run's score is made up: one formula for the HUD and the game-over sum, at the
    difficulty *level* it was played on (its 'score' share: NORMAL is 1).

    Coins count when collected, never from the wallet, so spending coins on a
    continue or in the shop can never take points away.
    """
    # Whole metres, as the HUD and the result card show them: from fractional metres the
    # card read "502 m x 10" beside 5,024.
    distance = int(player.distance / PX_PER_M) * POINTS_PER_M
    rank_bonus = getattr(player, 'rank_bonus', 0.0)     # missions: 10% a rank, never in a Daily Run
    share = DIFFICULTY.get(level, DIFFICULTY['normal'])['score']
    return {'distance': distance, 'coins': player.coin_points, 'rank_bonus': rank_bonus,
            'level': share, 'level_name': level if level in DIFFICULTY else 'normal',
            'total': int(int((distance + player.coin_points) * (1 + rank_bonus)) * share)}

# ---- shop -------------------------------------------------------------------
# (save key, name, category, levels).  Each level is (price, what it adds).  The
# save stores the level reached under the key; saves from before levels stored
# True, which reads as level 1.  Every ability and upgrade used to cost 795
# coins in all -- about five runs -- and did not help anyone survive longer.
# Laid out in the menus' column (MenuSystem): the heading, its rule and the coins at the top
# left, the tabs under them, the list down the left and the preview on the right.
SHOP_LIST_TOP, SHOP_ROW_H, SHOP_LIST_BOTTOM = 210, 56, HEIGHT - 90   # ...ending above the menu's street
# The shop is three tabs, so a player looking for a move does not scroll past twelve colours.
SHOP_TABS = (('abilities', 'ABILITIES'), ('upgrades', 'UPGRADES'))
# The LOCKER: the shop's list, for looks -- who you are, your colour, and how your blaster's shots look
LOCKER_TABS = (('characters', 'CHARACTERS'), ('skins', 'SKINS'), ('blasters', 'BLASTERS'))
SHOP_TAB_Y, SHOP_TAB_H, SHOP_TAB_GAP = 168, 30, 34
SHOP_MOVES = ('shoot', 'dash', 'double_jump', 'trap')  # the ABILITIES tab; the rest of SHOP_ITEMS are upgrades
# The list sits to the left so the preview can have the other half: the row text is written
# to fit 420px, after the marker's 34.
SHOP_LIST_X, SHOP_LIST_W = 84, 590            # 84: the menus' column, MenuSystem.MENU_LEFT
SHOP_PANEL_X, SHOP_PANEL_W = 700, 530
# The screens opened from the menu darken the whole city behind them evenly, exactly as the
# pause darkens the run: one layer over the page, not a plate under each list -- plates of
# different sizes over the city read as patches.
# The shop alone is opaque: its lists and preview on a page of its own, shading from the
# night sky's indigo down to the plum of the street's glow, as the menu's city does.
SHOP_BG_TOP, SHOP_BG_BOTTOM = (18, 24, 50), (34, 20, 52)
MENU_DIM = 185          # of 255: at 120 the city still overpowered the lists over it
CARD_EDGE = (58, 66, 104)            # a card or panel on the dimmed page: its outline, not a fill
# The guide: its sections listed down the column, the page on a plate beside them
GUIDE_PLATE = pygame.Rect(440, 170, 1280 - 84 - 440, 720 - 62 - 170)
GUIDE_PAD = 24                      # the page's text from the plate's left edge (and its right)
GUIDE_LINE_PX, GUIDE_LINE_H = 22, 26
GUIDE_HEAD_PX, GUIDE_HEAD_H = 26, 40
GUIDE_GAP_H, GUIDE_SECTION_GAP = 10, 18
GUIDE_INDEX_W, GUIDE_INDEX_H, GUIDE_INDEX_GAP = 330, 30, 4
SHOP_PANEL_TOP = 128                  # level with the heading's rule (MenuSystem.COL_RULE_Y): the right is open
# What the preview figure does, and for how long: the moves a level changes are worth
# seeing rather than reading, and a skin standing still is not what it looks like.
PREVIEW_POSES = (('run', 1.7), ('jump', 0.65), ('dash', 0.65))
# What each thing in the shop is, in the preview's own words.  No numbers: the stat rows under
# them are derived from the constants, and a number written into a sentence drifts the
# first time one is retuned.  A move's levels each have their own, since each adds
# something different; (key, level) is the level the row is selling, 1 for the first.  A move's
# level 1 is every player's from the start, so it is never on sale and has none.
SHOP_BLURBS = {
    ('shoot', 2): "A blaster that comes back sooner and holds the Phantom for longer: the stun "
                  "becomes a real gap, and a miss costs you less.",
    ('shoot', 3): "A second charge: tap twice for two shots when you choose, or hold for a burst. "
                  "One landing on a Phantom the blaster holds cages it, its stun stacked on.",
    ('shoot', 4): "A third charge: hold for a burst of three point blank and the third locks the "
                  "Phantom still, overloaded. The longest the blaster holds it.",
    ('dash', 2): "The dash comes back much sooner: one for the spikes and another for the "
                 "Phantom, where before you had to choose.",
    ('dash', 3): "Aero Dash: a dash in mid-air holds your height, so a pit too wide to jump "
                 "can still be crossed.",
    ('dash', 4): "Wall Breaker: a dash that meets a wall in the street smashes straight "
                 "through it and runs on. And the dash recharges faster. A bulkhead still "
                 "takes Breakthrough.",
    ('double_jump', 2): "Jet Boots: with both jumps spent, hold jump as you fall and the boots hold "
                        "you up on a small tank of fuel. Let go and you drop. It refuels on landing.",
    ('double_jump', 3): "A bigger tank for the Jet Boots: a longer hover, to carry a jump over a "
                        "wider gap or to hang back in the air while something passes.",
    ('trap', 2): "The trap comes back much sooner, so there is one in hand for every stretch "
                 "where the Phantom is pressing.",
    ('trap', 3): "A jammed Phantom stays jammed for longer: more ground, and more time to "
                 "line up the perfect dash it is open to.",
    ('armor_level', 1): "Plating that takes one more hit before a run ends. Every hit costs a "
                        "pip, whatever landed it, so each one is a mistake you can afford.",
    ('revival_potion', 1): "A revive token at the start of every run. When a run ends, spend it "
                           "to carry on from where you fell. Your coins are never touched.",
    ('magnet_upgrade', 1): "Coins come to you from further off, and the magnet power-up pulls "
                           "them in from wider still.",
    ('spare_pip', 1): "One more pip, for the next run only. It waits on the shelf until a run "
                      "uses it, and can be bought again.",
    ('spare_revive', 1): "One more revive token, for the next run only. It waits on the shelf "
                         "until a run uses it, and can be bought again.",
    ('pink', 1): "Hot pink plating with a white-hot visor. Every skin plays exactly the same: "
                 "this one is just louder about it.",
    ('green', 1): "A toxic green glow, as if the droid had been left too long in the Foundry. "
                  "A look, and nothing else.",
    ('gold', 1): "A gold finish for a droid that has been around. A look, and nothing else: "
                 "it plays like every other skin.",
    ('crimson', 1): "Blood-red plating, the Phantom's own colour turned back on it. A look, "
                    "and nothing else.",
    ('ice', 1): "Pale crystal blue, cold against the neon. A look, and nothing else: every "
                "skin plays the same.",
    ('shadow', 1): "Deep violet, the colour of the city after the lights go. A look, and "
                   "nothing else.",
    ('acid', 1): "A corrosive lime that burns through the dark. A look, and nothing else: "
                 "every skin plays the same.",
    ('cobalt', 1): "Deep electric blue, like a live wire. A look, and nothing else: every "
                   "skin plays the same.",
    ('chrome', 1): "Polished steel that throws the city's light back at it. A look, and "
                   "nothing else.",
}
SHOP_SUMMARIES = {  # one line per item for the Game Guide; prices are added from SHOP_ITEMS
    'shoot': 'shoot at the Phantom, then a quicker, longer stun, then a second and a third charge to burst and stack',
    'dash': 'invincible dash, then faster recharge, then Aero Dash over pits, then Wall Breaker and faster still',
    'double_jump': 'jump again in mid-air, then Jet Boots to hover, then more fuel',
    'trap': 'throw a trap that jams the Phantom, then faster recharge, then a longer jam',
    'armor_level': f'+{ARMOR_PIPS_PER_LEVEL} integrity pip per level',
    'revival_potion': '+1 revive token each run per level',
    'magnet_upgrade': 'wider coin collection range',
}

# ---- speed ------------------------------------------------------------------
# The world speeds up towards a ceiling instead of without limit.  At the old
# +8% per difficulty level a long run passed 2.7x its starting speed and kept
# going (one test run reached 8.8x).  Pressure keeps rising after the ceiling
# through the threats: see HeliBomber.drop_interval and the spike hazard.


def speed_factor(difficulty):
    """How much faster than at the start everything moves, at *difficulty*."""
    return 1.0 + SPEED_RAMP_MAX * (1.0 - math.exp(-max(0.0, difficulty) / SPEED_RAMP_SCALE))


def smoothstep(t):
    """0 to 1 as *t* goes 0 to 1, starting and finishing gently: 3t^2 - 2t^3, clamped."""
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_towards(amount, on, rise_s, fall_s):
    """One frame of an amount easing to 1 over *rise_s* seconds while *on*, back to 0
    over *fall_s* otherwise (a frame is a sixtieth of a second, as the sim steps)."""
    if on:
        return min(1.0, amount + 1.0 / (rise_s * 60))
    return max(0.0, amount - 1.0 / (fall_s * 60))


def hover_px(travelled):
    """How far along its hover cycle the runner moves for *travelled* px of ground.

    One for one up to full speed at the starting speed; beyond it, easing towards a
    ceiling.  The cycle was tied to distance alone, one frame per 12 px, so late in a
    run -- boosted, at full speed, dashing -- the runner covered more than a frame a tick
    and the cycle strobed through itself four times a second.
    """
    full = BASE_SCROLL_SPEED * FULL_SPEED_MULT
    top = HOVER_MAX_FRAMES * RUNNER_STRIDE_PX
    if travelled <= full:
        return travelled
    return full + (top - full) * (1.0 - math.exp(-(travelled - full) / (top - full)))


# ---- input -------------------------------------------------------------------
# Rebindable actions (Settings > Controls).  Each has one bound key, plus fixed
# alternates that keep working unless another action is bound to them.
ACTIONS = ('jump', 'holdback', 'dash', 'shoot')
ACTION_LABELS = {'jump': 'JUMP', 'holdback': 'HOLDBACK', 'dash': 'DASH', 'shoot': 'SHOOT'}
DEFAULT_BINDINGS = {'jump': pygame.K_SPACE, 'holdback': pygame.K_LEFT,
                    'dash': pygame.K_LSHIFT, 'shoot': pygame.K_f}
# Breakthrough is not in ACTIONS yet (it cannot be rebound while it is being tried out), but
# what names it reads this, so nothing types its key in
BREAKTHROUGH_KEY = pygame.K_b
SUPER_KEY = pygame.K_q          # the Reversal, as fixed as Breakthrough's for now
SUPER_PAD = pad.SUPER           # ...and RB on a pad, unless the player has given RB to a move
ALTERNATE_KEYS = {'jump': (pygame.K_w, pygame.K_UP), 'holdback': (pygame.K_a,),
                  'dash': (pygame.K_RSHIFT,), 'shoot': ()}
RESERVED_KEYS = (pygame.K_ESCAPE, pygame.K_p, pygame.K_m, pygame.K_F11, pygame.K_RETURN)
# Where an action goes when a save made before it existed has given its key and its
# alternates to other actions: one of these is always free, with only three others to take them
SPARE_KEYS = (pygame.K_DOWN, pygame.K_s)


def wrap_text(font, text, width):
    """Split *text* into lines no wider than *width* pixels in *font*."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if not line or font.size(trial)[0] <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def key_label(key):
    return pygame.key.name(key).upper() or f"KEY {key}"


_SHOP_VALUE_FONT = []


def shop_value_surface(text, colour):
    """A figure in the shop's preview (2.5 s, 1.7 s), in the labels' face: at 20 px the UI
    font tucks a full stop under the next digit, so 1.7 read as 17.  The labels' point is narrow
    too, so a decimal point is set with SHOP_POINT_GAP either side of it."""
    if not _SHOP_VALUE_FONT:
        _SHOP_VALUE_FONT.append(LabelFont(20))
    font = _SHOP_VALUE_FONT[0]
    if '.' not in text:
        return font.render(text, True, colour)
    pieces = []                                     # (surface, is the point)
    for i, part in enumerate(text.split('.')):
        if i:
            pieces.append((font.render('.', True, colour), True))
        if part:
            pieces.append((font.render(part, True, colour), False))
    width = sum(p.get_width() + (2 * SHOP_POINT_GAP if point else 0) for p, point in pieces)
    out = gfx.surface((width, max(p.get_height() for p, _ in pieces)), pygame.SRCALPHA)
    x = 0
    for piece, point in pieces:
        x += SHOP_POINT_GAP if point else 0
        gfx.blit(out, piece, (x, 0))
        x += piece.get_width() + (SHOP_POINT_GAP if point else 0)
    return out


SHOP_POINT_GAP = 2          # px either side of a decimal point in the shop's figures


def short_key_label(key):
    """A key as its keycap prints it, for the HUD: LEFT SHIFT is SHIFT, RIGHT SHIFT is R SHIFT,
    RETURN is ENTER.  Arrow keys keep their names (they have no LEFT/RIGHT twin to tell apart)."""
    name = key_label(key)
    if name.startswith("LEFT ") and len(name) > 5:
        return name[5:]
    if name.startswith("RIGHT ") and len(name) > 6:
        return "R " + name[6:]
    return "ENTER" if name == "RETURN" else name


# How the runner moves, for the Daily Run's ghost: a ghost run under other movement is
# not a run this one could match.  1 (never stored) was sprint on Right; 2 is full
# speed with Holdback.  A version, like SCORE_VERSION, not a balance number.
MOVEMENT_VERSION = 2


def daily_date():
    """Today, as the Daily Run counts days: the player's local date."""
    return datetime.datetime.now().astimezone().date().isoformat()


def daily_seed(date=None):
    """The level seed for a day: the same on every machine for the same date."""
    return zlib.crc32(f"phantom-chase-daily-{date or daily_date()}".encode())


class ActionKeys:
    """Held keys as the simulation reads them: indexable by pygame key code."""
    __slots__ = ('_held',)

    def __init__(self, held=()):
        self._held = frozenset(held)

    def __getitem__(self, code):
        return code in self._held


# Every key code the simulation reads: a frame's input is all of these and nothing else
EYE_KEYS = (pygame.K_j, pygame.K_l, pygame.K_i, pygame.K_k)     # the Phantom's Eye: left, right, up, down
SIM_KEYS = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f, pygame.K_b, pygame.K_q) + EYE_KEYS


def merged_keys(a, b):
    """The keys held in either *a* or *b* (None is nothing held)."""
    if a is None:
        return b
    if b is None:
        return a
    return ActionKeys(k for k in SIM_KEYS if a[k] or b[k])


class InputState:
    """The keyboard, with the player's bindings, and any gamepads.

    SimCore reads fixed key codes -- K_SPACE to jump, K_LEFT to hold back -- and so
    do the telemetry recorder and every scripted player.  Rather than teach all
    of them about bindings, this answers for those codes: "is K_SPACE held"
    means "is whatever jumps held", on the keyboard or a gamepad.
    """
    DEADZONE = 0.5
    # Raw joysticks (pads SDL does not know as game controllers) use Xbox numbering:
    # A 0, B 1, START 7.  Known pads go through SDL's standard mapping (phantom_chase/pad.py).
    PAD_BACK, PAD_START = 1, 7

    def __init__(self, bindings=None, pad_bindings=None):
        self.bindings = dict(DEFAULT_BINDINGS)
        chosen = set()
        for action, key in (bindings or {}).items():
            if action in self.bindings and isinstance(key, int):
                self.bindings[action] = key
                chosen.add(action)
        # A save from before Holdback may have given Left to another action: that action
        # keeps it, and Holdback takes the first key nobody has (A, then the spares).  A
        # hand-edited save can take those too: then any letter nobody has will do.
        for action in (a for a in ACTIONS if a not in chosen):
            taken = {key for other, key in self.bindings.items() if other != action}
            if self.bindings[action] in taken:
                candidates = (*ALTERNATE_KEYS[action], *SPARE_KEYS, *range(pygame.K_a, pygame.K_z + 1))
                self.bindings[action] = next(k for k in candidates
                                             if k not in taken and k not in RESERVED_KEYS)
        self.pad_bindings = pad.clean_bindings(pad_bindings)
        self.joysticks = {}             # instance id -> a pad (PadDevice, or a raw joystick)
        self._wrapped = {}
        self._axis_side = {}
        self.last_device = 'keyboard'   # what the player last used, for the prompts on screen
        self._capture_prev = None

    # ---- keyboard ----------------------------------------------------------
    def keys_for(self, action):
        taken = {key for other, key in self.bindings.items() if other != action}
        return (self.bindings[action],) + tuple(k for k in ALTERNATE_KEYS[action] if k not in taken)

    def rebind(self, action, key):
        """Bind *key* to *action*; an action already on that key swaps to this one's."""
        if key in RESERVED_KEYS:
            return False
        for other, bound in self.bindings.items():
            if other != action and bound == key:
                self.bindings[other] = self.bindings[action]
        self.bindings[action] = key
        return True

    def game_keys(self, pressed):
        """The keys to hand the simulation this frame."""
        held = []
        for action in ACTIONS:
            on_keys = any(pressed[k] for k in self.keys_for(action))
            on_pad = self._pad_held(action)
            if on_pad:
                self.last_device = 'pad'
            elif on_keys:
                self.last_device = 'keyboard'
            if on_keys or on_pad:
                held.append(DEFAULT_BINDINGS[action])
        # Breakthrough (experimental): B on the keyboard, B (Circle) on a pad.  It is not in
        # ACTIONS yet, so it cannot be rebound while it is being tried out: the pad's B is kept
        # for it (pad.RESERVED).  It was both triggers together, which the dash is on as well.
        on_pad = self._pad_any(pad.BREAKTHROUGH)
        if on_pad:
            self.last_device = 'pad'
        if pressed[BREAKTHROUGH_KEY] or on_pad:
            held.append(pygame.K_b)
        on_pad = self.super_on_pad() and self._pad_any(SUPER_PAD)
        if on_pad:
            self.last_device = 'pad'
        if pressed[SUPER_KEY] or on_pad:
            held.append(SUPER_KEY)
        return ActionKeys(held)

    def device_keys(self, pressed, device='keyboard'):
        """The keys one device holds, on its own: the keyboard (with the player's bindings), or
        the pad with that instance id.  Local versus gives every player a device of their own,
        where game_keys() reads them all as one."""
        held = []
        if device == 'keyboard':
            for action in ACTIONS:
                if any(pressed[k] for k in self.keys_for(action)):
                    held.append(DEFAULT_BINDINGS[action])
            held += [k for k in (BREAKTHROUGH_KEY, SUPER_KEY) if pressed[k]]
            return ActionKeys(held)
        device = self.pad(device)
        if device is None:
            return ActionKeys(())

        def on(control):
            try:
                return device.held(control)
            except (pygame.error, KeyError, IndexError):
                return False
        for action in ACTIONS:
            if any(on(c) for c in pad.controls_for(self.pad_bindings, action)):
                held.append(DEFAULT_BINDINGS[action])
        if on(pad.BREAKTHROUGH):
            held.append(BREAKTHROUGH_KEY)
        if self.super_on_pad() and on(SUPER_PAD):
            held.append(SUPER_KEY)
        return ActionKeys(held)

    def pad(self, instance_id):
        """The connected pad with *instance_id*, as a PadDevice; None if it is not connected."""
        device = self.joysticks.get(instance_id)
        if device is None or isinstance(device, pad.PadDevice):
            return device
        wrapped = self._wrapped.get(instance_id)
        if wrapped is None or wrapped.device is not device:
            wrapped = self._wrapped[instance_id] = pad.PadDevice(device)
        return wrapped

    def adopt(self, other):
        """Take over the pads *other* has open.  SDL says a pad is plugged in once, when the game
        starts: a game handed the window later (FRIENDS > VERSUS, and back) has to be given them."""
        self.joysticks = dict(other.joysticks)
        self._wrapped = dict(other._wrapped)
        self.last_device = other.last_device

    def super_on_pad(self):
        """RB is the Reversal's, unless a move has been bound to it."""
        return not any(SUPER_PAD in pad.controls_for(self.pad_bindings, a) for a in ACTIONS)

    def _pad_any(self, control):
        for device in self.pads():
            try:
                if device.held(control):
                    return True
            except pygame.error:
                pass
        return False

    # ---- gamepads ----------------------------------------------------------
    def handle_device(self, event):
        if event.type == pygame.JOYDEVICEADDED:
            try:
                instance_id, device = pad.open_pad(event.device_index)
                self.joysticks[instance_id] = device
                self.last_device = 'pad'        # plugged in to be played with
            except pygame.error:
                pass
        elif event.type == pygame.JOYDEVICEREMOVED:
            self.joysticks.pop(event.instance_id, None)

    def pads(self):
        """Every connected pad, as a PadDevice."""
        for key, device in list(self.joysticks.items()):
            if not isinstance(device, pad.PadDevice):
                wrapped = self._wrapped.get(key)
                if wrapped is None or wrapped.device is not device:
                    wrapped = self._wrapped[key] = pad.PadDevice(device)
                device = wrapped
            yield device

    def _pad_held(self, action):
        controls = pad.controls_for(self.pad_bindings, action)
        for device in self.pads():
            try:
                if any(device.held(c) for c in controls):
                    return True
            except pygame.error:
                pass
        return False

    def aim_stick(self):
        """The right stick, (x, y), on the first pad where it is pushed past the trap's deadzone;
        None where it is not."""
        for device in self.pads():
            try:
                x, y = device.stick(pad.AIM_STICK)
            except (pygame.error, IndexError):
                continue
            if math.hypot(x, y) >= traps.STICK_DEADZONE:
                return x, y
        return None

    def pad_family(self):
        return next((d.family for d in self.pads()), 'xbox')

    def pad_name(self):
        return next((d.name for d in self.pads()), None)

    def pad_label(self, action):
        return pad.label(self.pad_bindings[action], self.pad_family())

    def rebind_pad(self, action, control):
        return pad.rebind(self.pad_bindings, action, control)

    def _held_controls(self):
        found = set()
        for device in self.pads():
            found |= device.held_controls()
        return found

    def begin_capture(self):
        """Start listening for a control to bind: whatever is held now does not count."""
        self._capture_prev = self._held_controls()

    def capture(self):
        """The control pressed since the last call, or None."""
        now = self._held_controls()
        new = now - (self._capture_prev or set())
        self._capture_prev = now
        return next((c for c in pad.CONTROLS if c in new), None)

    # One press, one step.  A press can reach the game by more than one way at once -- the controller
    # API and the raw joystick, or a pad and the arrow key something on the PC turns it into -- and on
    # Aman's PC a D-pad press moved the menu two rows while the arrow keys moved it one.  A move that
    # comes again within TWIN_S by another way is that same press.
    TWIN_S = 0.12
    NAV_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_RETURN,
                pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_SPACE)
    now = staticmethod(time.perf_counter)

    def twin(self, key, way):
        """True if *key*, come by *way* (the event type it came from), is a press already counted."""
        if key not in self.NAV_KEYS:
            return False
        now = self.now()
        last = getattr(self, '_last_move', None)
        self._last_move = (key, way, now)
        if last is not None and last[0] == key and last[1] != way and now - last[2] < self.TWIN_S:
            self._last_move = last              # the press keeps its first way: a third is a twin too
            return True
        return False

    def _standard(self, instance_id):
        device = self.joysticks.get(instance_id)
        return isinstance(device, pad.PadDevice) and device.standard

    def menu_key(self, event, playing=False):
        """The key a gamepad event stands for, so no menu needs gamepad code.

        A pad driving the menus is the pad the player is using: the prompts name its
        buttons from then on, the tutorial's first one included.
        """
        key = self._menu_key(event, playing)
        if key is not None:
            self.last_device = 'pad'
        return key

    def _menu_key(self, event, playing):
        if event.type in (pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERAXISMOTION):
            return self._controller_menu_key(event, playing)
        if (event.type in (pygame.JOYBUTTONDOWN, pygame.JOYHATMOTION, pygame.JOYAXISMOTION)
                and self._standard(getattr(event, 'instance_id', None))):
            return None                           # read through its standard mapping instead
        if event.type == pygame.JOYBUTTONDOWN:
            if event.button == self.PAD_START:
                return pygame.K_ESCAPE            # pause and resume
            if playing:
                return None                       # in play, buttons are held actions
            return {0: pygame.K_RETURN, self.PAD_BACK: pygame.K_ESCAPE}.get(event.button)
        if playing:
            return None
        if event.type == pygame.JOYHATMOTION:
            x, y = event.value
            return (pygame.K_UP if y > 0 else pygame.K_DOWN if y < 0
                    else pygame.K_LEFT if x < 0 else pygame.K_RIGHT if x > 0 else None)
        if event.type == pygame.JOYAXISMOTION and event.axis in (0, 1):
            return self._stick_step((getattr(event, 'instance_id', 0), event.axis), event.axis == 0, event.value)
        return None

    def _stick_step(self, slot, horizontal, value):
        """One menu step per push of a stick, not one a frame."""
        side = 0 if abs(value) < 0.6 else (1 if value > 0 else -1)
        if side == self._axis_side.get(slot, 0):
            return None
        self._axis_side[slot] = side
        if side == 0:
            return None
        if horizontal:
            return pygame.K_RIGHT if side > 0 else pygame.K_LEFT
        return pygame.K_DOWN if side > 0 else pygame.K_UP

    def _controller_menu_key(self, event, playing):
        if event.type == pygame.CONTROLLERBUTTONDOWN:
            if event.button == pygame.CONTROLLER_BUTTON_START:
                return pygame.K_ESCAPE
            if playing:
                return None
            return {pygame.CONTROLLER_BUTTON_A: pygame.K_RETURN, pygame.CONTROLLER_BUTTON_B: pygame.K_ESCAPE,
                    pygame.CONTROLLER_BUTTON_DPAD_UP: pygame.K_UP, pygame.CONTROLLER_BUTTON_DPAD_DOWN: pygame.K_DOWN,
                    pygame.CONTROLLER_BUTTON_DPAD_LEFT: pygame.K_LEFT,
                    pygame.CONTROLLER_BUTTON_DPAD_RIGHT: pygame.K_RIGHT}.get(event.button)
        if playing or event.axis not in (pygame.CONTROLLER_AXIS_LEFTX, pygame.CONTROLLER_AXIS_LEFTY):
            return None
        return self._stick_step((getattr(event, 'instance_id', 0), 'c', event.axis),
                                event.axis == pygame.CONTROLLER_AXIS_LEFTX, event.value / 32767)


# ============================================================================
# CAMERA — Forward-scrolling
# ============================================================================

# Visual effects draw from their own RNG stream so that particle counts --
# which exist only for the renderer -- can never perturb the
# simulated world.  Seeding `random` therefore reproduces a run regardless of
# whether anything was drawn.  See phantom/seeding.py.
VFX_RNG = random.Random()


class Camera:
    """Where the screen looks.  It never shakes: Aman had screen shake taken out (15 November)."""

    def __init__(self):
        self.x = 0.0

    def update(self, player_x, scroll_speed):
        self.follow(player_x, scroll_speed)

    def follow(self, player_x, scroll_speed, at=SPAWN_X):
        """Where it looks, with *player_x* *at* that far from the screen's left: the world
        reads this (SimCore), so it is the world's to move."""
        target = player_x - at
        self.x += (target - self.x) * 0.12

    def get_x(self):
        return self.x

# ============================================================================
# PARTICLES
# ============================================================================

@dataclass
class Particle:
    x: float; y: float; vx: float; vy: float
    life: float; max_life: float; color: tuple; size: float
    gravity: float = 0.3; shrink: bool = True

class ParticleSystem:
    def __init__(self):
        self.particles: List[Particle] = []

    def emit(self, x, y, count, color, speed=(1,5), life=(15,30),
             size=(2,6), gravity=0.3, angles=(0,360)):
        for _ in range(count):
            a = math.radians(VFX_RNG.uniform(*angles))
            s = VFX_RNG.uniform(*speed)
            lf = VFX_RNG.uniform(*life)
            self.particles.append(Particle(
                x, y, math.cos(a)*s, math.sin(a)*s,
                lf, lf, color, VFX_RNG.uniform(*size), gravity))

    def emit_trail(self, x, y, color, count=1, sz=3):
        for _ in range(count):
            self.particles.append(Particle(
                x+VFX_RNG.uniform(-3,3), y+VFX_RNG.uniform(-3,3),
                VFX_RNG.uniform(-0.5,0.5), VFX_RNG.uniform(-1,0),
                15, 15, color, sz, 0))

    def update(self):
        alive = []
        for p in self.particles:
            p.x += p.vx; p.y += p.vy; p.vy += p.gravity; p.life -= 1
            if p.life > 0: alive.append(p)
        self.particles = alive

    def draw(self, surface, cam_x):
        for p in self.particles:
            a = max(0, p.life / p.max_life)
            sz = max(1, int(p.size * a)) if p.shrink else max(1, int(p.size))
            col = tuple(max(0, min(255, int(c * a))) for c in p.color)
            sx = p.x - cam_x
            if -10 < sx < WIDTH + 10:
                gfx.circle(surface, col, (int(sx), int(p.y)), sz)

    def clear(self):
        self.particles.clear()

# ============================================================================
# PARALLAX BACKGROUND
# ============================================================================

SUN_X = int(WIDTH * 0.7)          # clear of the HUD in the top-right corner


class ParallaxBackground:
    # The district's cast fades in over this many bands above the buildings, one
    # cached strip blitted at rising alpha, rather than as a gradient surface: a
    # per-pixel-alpha blit this wide is exactly what the layers below avoid.  Fine
    # bands, because the sky behind them is a smooth gradient: six were enough to
    # cover the landmarks and drew six visible mach bands across the Foundry's sky.
    HAZE_STEPS, HAZE_STEP = 14, 8

    def __init__(self):
        self.stars = [(random.randint(0, WIDTH), random.randint(0, int(HEIGHT*0.6)),
                       random.uniform(0.5, 2.0), random.uniform(0, 6.28))
                      for _ in range(100)]
        self.layers = []
        self._build()

    def _build(self):
        cfgs = [
            (0.05, (18,14,35), (60,40,100), 220, 80, 200, 50, 120, 3, 10),
            (0.15, (24,18,45), (50,70,130), 160, 50, 150, 35, 90, 5, 18),
            (0.30, (32,24,52), (40,90,160), 110, 30, 110, 25, 70, 8, 25),
        ]
        for par, col, glow, base_y, minh, maxh, minw, maxw, ming, maxg in cfgs:
            lw = WIDTH * 3
            surf = gfx.surface((lw, HEIGHT), pygame.SRCALPHA)
            x = 0
            while x < lw:
                w = random.randint(minw, maxw)
                h = random.randint(minh, maxh)
                by = HEIGHT - base_y
                gfx.rect(surf, col, (x, by-h, w, h+base_y))
                gfx.line(surf, (col[0]+15, col[1]+10, col[2]+20),
                                (x, by-h), (x+w, by-h), 2)
                for wy in range(by-h+10, by, 16):
                    for wx in range(x+4, x+w-4, 12):
                        if random.random() > 0.4:
                            gfx.rect(surf, (*glow, 50), (wx, wy, 5, 7))
                x += w + random.randint(ming, maxg)
            # Only the band the buildings occupy is blitted each frame (a full
            # 720px-tall alpha layer was most of the gameplay draw time), in the
            # display's own pixel format.
            band = surf.get_bounding_rect()
            band = pygame.Rect(0, band.y, lw, band.height)
            layer = gfx.subsurface(surf, band).copy()
            if pygame.display.get_surface() is not None:
                layer = layer.convert_alpha()
            # Run-length encoded, so a blit skips the empty sky between buildings
            # and copies solid walls outright.  Where alpha blending has no SIMD
            # each layer blit became about 12x faster.
            layer.set_alpha(255, pygame.RLEACCEL)
            self.layers.append((layer, par, lw, band.y))

    def draw(self, surface, cam_x, t, game_time=0, world_x=None):
        # Day/night cycle: alternate every 45 seconds
        cycle_period = 45.0
        cycle_pos = (game_time % (cycle_period * 2)) / cycle_period  # 0..2
        if cycle_pos < 1.0:
            blend = min(1.0, cycle_pos * 2) if cycle_pos < 0.5 else 1.0
        else:
            cp = cycle_pos - 1.0
            blend = 1.0 - min(1.0, cp * 2) if cp < 0.5 else 0.0
        # blend: 0 = full night, 1 = full day
        blend = (math.sin((blend - 0.5) * math.pi) + 1) / 2
        self.day = blend                # 0 night .. 1 day, for what is drawn over the sky

        # Sky gradient: blend between night and day, in the district's colours
        wx = world_x if world_x is not None else 0
        (ntop, nbot), (dtop, dbot) = districts.sky(wx)
        for y in range(0, HEIGHT, 4):
            frac = y / HEIGHT
            nr, ng, nb = (int(a + (z - a) * frac) for a, z in zip(ntop, nbot))
            dr, dg, db = (int(a + (z - a) * frac) for a, z in zip(dtop, dbot))
            r = int(nr + (dr - nr) * blend)
            g = int(ng + (dg - ng) * blend)
            b = int(nb + (db - nb) * blend)
            gfx.fill(surface, (r, g, b), (0, y, WIDTH, 4))

        # Stars: fade out during day
        star_alpha = 1.0 - blend
        if star_alpha > 0.05:
            for sx, sy, br, phase in self.stars:
                tw = 0.5 + 0.5 * abs(math.sin(t * 1.5 + phase))
                c = int(min(255, 150 * tw * br * star_alpha))
                if c > 5:
                    gfx.circle(surface, (c, c, min(255, c + 50)), (sx, sy), max(1, int(br)))

        # Parallax building layers with day tint
        for i, (surf, par, lw, top) in enumerate(self.layers):
            if i == len(self.layers) - 1:
                # The district's own landmarks stand between the middle distance and
                # the near buildings, which are drawn next and hide their feet.
                skyline.draw(surface, cam_x, wx, t)
            off = int(cam_x * par) % lw
            gfx.blit(surface, surf, (-off, top))
            if lw - off < WIDTH:
                gfx.blit(surface, surf, (lw - off, top))
        # The district's cast over the buildings: one surface-alpha fill, cheap anywhere
        tr, tg, tb, ta = districts.tint(wx)
        if ta > 0:
            band_top = min(top for _, _, _, top in self.layers)
            cast = getattr(self, '_cast', None)
            if cast is None:
                cast = self._cast = gfx.surface((WIDTH, HEIGHT - band_top))
            cast.fill((tr, tg, tb))
            cast.set_alpha(ta)
            gfx.blit(surface, cast, (0, band_top))
            # The landmarks stand above the buildings, and the cast has to reach them
            # or a chimney in clear sky is the only thing in the district not wearing
            # its colour.  Squaring it off at their ceiling drew a hard line across
            # open sky, so it thickens into the band instead, the way smog does.
            haze = getattr(self, '_haze', None)
            if haze is None:
                haze = self._haze = gfx.surface((WIDTH, self.HAZE_STEP))
            haze.fill((tr, tg, tb))
            for step in range(self.HAZE_STEPS):
                haze.set_alpha(ta * (step + 1) // (self.HAZE_STEPS + 1))
                gfx.blit(surface, haze, (0, band_top - (self.HAZE_STEPS - step) * self.HAZE_STEP))
        if blend > 0.1:
            tint = getattr(self, '_tint', None)
            if tint is None:
                tint = self._tint = gfx.surface((WIDTH, HEIGHT))
                tint.fill((80, 100, 140))
            tint.set_alpha(int(blend * 40))
            gfx.blit(surface, tint, (0, 0))

        # Sun during day
        if blend > 0.3:
            sun_y = int(80 + (1 - blend) * 100)
            sun_r = int(20 + blend * 15)
            gs = sun_glow(sun_r, int(40 * blend), int(80 * blend))
            gfx.blit(surface, gs, (SUN_X - sun_r * 2, sun_y - sun_r * 2))
            gfx.circle(surface, (255, 230, 120), (SUN_X, sun_y), int(sun_r * 0.7))


# ============================================================================
# FIREBALL
# ============================================================================

class Fireball:
    BASE_SPEED = 14

    def __init__(self, x, y, direction, is_player=True, speed_mult=1.0):
        self.x = x; self.y = y
        self.vx = direction * (self.BASE_SPEED * speed_mult); self.vy = 0
        self.radius = 8; self.is_player = is_player
        self.life = 90; self.active = True
        self.stun = FIREBALL_STUN   # how long a player's fireball stuns the Phantom
        self.read = False           # a Phantom has seen it coming (ChaserEnemy._read_shots)...
        self.dodged = False         # ...and hopped it: it passes under
        self.owner = None           # the runner who fired it: how near they are when it lands is what it does
        self.trail = deque(maxlen=8)

    def update(self):
        self.trail.append((self.x, self.y))
        self.x += self.vx; self.life -= 1
        if self.life <= 0: self.active = False

    # The tail's colour at the ball and at its far end: the shop preview's comet
    TAIL = {True: ((255, 170, 40), (255, 60, 40)), False: ((255, 70, 110), (170, 0, 50))}
    TAIL_SPACING = 4

    def _draw_tail(self, surface, cam_x):
        """A comet behind the ball, as the shop's Neural Blaster preview draws it.

        The trail is the ball's last positions, a whole move (14 px) apart, and it was
        drawn as dots there at most 4 px across: you saw the ball, not a shot.  Filled
        in between, tapering and cooling away from the ball.
        """
        points = list(self.trail) + [(self.x, self.y)]
        if len(points) < 2:
            return
        hot, cold = self.TAIL[self.is_player]
        samples = []
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / self.TAIL_SPACING))
            samples += [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n)]
        last = len(samples) - 1
        for i, (tx, ty) in enumerate(samples):          # far end first, so the hot end lies on top
            f = i / last if last else 1.0               # 0 at the far end, 1 at the ball
            colour = tuple(int(c + (h - c) * f) for h, c in zip(hot, cold))
            gfx.circle(surface, colour, (int(tx - cam_x), int(ty)), max(2, round(2 + (self.radius - 2) * f)))

    def draw(self, surface, cam_x):
        sx = self.x - cam_x
        if self.is_player and -80 < sx < WIDTH + 80:
            d = 1 if self.vx >= 0 else -1
            trail = [(x - cam_x, y) for x, y in self.trail]
            blaster_art.bolt(surface, sx, self.y, d, trail, 90 - self.life,
                             skin=getattr(self.owner, 'blaster_skin', None))
            return
        if -50 < sx < WIDTH + 50:
            self._draw_tail(surface, cam_x)
            col = NEON_ORANGE if self.is_player else NEON_RED
            gfx.circle(surface, col, (int(sx), int(self.y)), self.radius)
            gfx.circle(surface, WHITE, (int(sx), int(self.y)), self.radius, 2)
            gfx.circle(surface, WHITE, (int(sx), int(self.y)), 3)


# ============================================================================
# PLATFORM — No wrapping, absolute world coordinates
# ============================================================================

class Platform:
    edge = NEON_CYAN            # its district's neon, set by the generator
    accent = NEON_PURPLE
    route = False               # part of a rooftop run: its coins replace the grid's
    sky = False                 # part of the skyline, up where only a launch reaches
    open_left = open_right = False   # a piece of road whose end drops into a pit (mark_pit_edges)

    def __init__(self, x, y, width, height, chunk_id=0, moving=False, move_range=0, rng=random):
        self.x = x; self.y = y
        self.width = width; self.height = height
        self.chunk_id = chunk_id
        self.moving = moving; self.move_range = move_range
        self.start_y = y
        self.time_offset = rng.random() * 6.28

    def update(self, t):
        if self.moving:
            self.y = self.start_y + math.sin(t * 0.5 + self.time_offset) * self.move_range

    def get_rect(self):
        return pygame.Rect(self.x, int(self.y), self.width, self.height)

    @property
    def is_ground(self):
        """A piece of the road rather than something standing over it."""
        return self.y >= GROUND_Y - 1 and self.height >= 100

    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if not -self.width - 40 < sx < WIDTH + 60:
            return
        if self.is_ground:
            self._draw_road(surface, sx, cam_x, t)
        else:
            self._draw_rail(surface, sx, t)

    def _draw_rail(self, surface, sx, t):
        """A dark slab under a rail of its district's neon, lit from beneath.

        It was a mid-grey slab, as light as the city behind it.  Now it is the darkest
        thing on the screen with the brightest edge, and the light it throws down makes it
        read as something in the air -- without dimming any of the city.
        """
        w, h, y = self.width, self.height, self.y
        edge, acc = self.edge, self.accent
        pulse = 0.75 + 0.25 * math.sin(t * 2 + self.time_offset) if self.moving else 1.0
        hl.add(surface, hl.fade_down(max(8, w - 16), 54, hl.mul(edge, 0.42 * pulse)), (sx + 8, y + h - 2))
        gfx.polygon(surface, (20, 16, 38), [(sx, y), (sx + w, y), (sx + w - 7, y + h), (sx + 7, y + h)])
        gfx.line(surface, hl.mul(acc, 0.55), (sx + 10, y + h - 6), (sx + w - 10, y + h - 6), 1)
        for ex in (sx + 16, sx + w - 16):               # an emitter pod under each end
            gfx.rect(surface, (34, 28, 60), (ex - 7, y + h - 1, 14, 5), border_radius=2)
            hl.add(surface, hl.soft_dot(9, hl.mul(acc, 0.9 * pulse)), (ex - 9, y + h - 6))
            gfx.circle(surface, hl.mix(acc, WHITE, 0.4), (ex, y + h + 2), 2)
        hl.add(surface, hl.fade_up(w, 10, hl.mul(edge, 0.55)), (sx, y - 10))
        gfx.rect(surface, edge, (sx, y, w, 4))
        gfx.line(surface, hl.mix(edge, WHITE, 0.7), (sx + 2, y + 1), (sx + w - 3, y + 1), 1)
        run = (t * 300 + self.x * 0.37) % (w + 80) - 40    # a packet of light along the rail
        if 0 < run < w - 26:
            gfx.rect(surface, WHITE, (sx + run, y, 26, 3))

    def _draw_road(self, surface, sx, cam_x, t):
        """A circuit floor under a hard bright edge, with data running along it.

        Only the ends that drop into a pit are marked: the road is laid in pieces, and a
        lit edge at every join read as a gap that was not there.
        """
        w, y = self.width, self.y
        edge = self.edge
        left, right = max(0, sx), min(WIDTH, sx + w)
        if right <= left:
            return
        tile = hl.circuit_tile(self.accent)
        old = pygame.Surface.get_clip(surface)
        gfx.set_clip(surface, (left, y, right - left, HEIGHT - y))
        x = -(cam_x % tile.get_width())
        while x < WIDTH:
            gfx.blit(surface, tile, (x, y + 4))
            x += tile.get_width()
        pygame.Surface.set_clip(surface, old)
        # Glows cut from screen-wide ones: the visible width changes every frame as it scrolls
        hl.add(surface, hl.fade_down(WIDTH, 50, hl.mul(edge, 0.25)), (left, y + 4), (0, 0, right - left, 50))
        gfx.rect(surface, (26, 22, 46), (left, y, right - left, 5))
        hl.add(surface, hl.fade_up(WIDTH, 12, hl.mul(edge, 0.5)), (left, y - 12), (0, 0, right - left, 12))
        gfx.line(surface, hl.mix(edge, WHITE, 0.6), (left, y), (right, y), 2)
        for k in range(3):
            px = self.x + (t * 420 + k * 557) % max(1, w) - cam_x
            if left < px < right - 40:
                gfx.rect(surface, WHITE, (px, y - 1, 40, 3))
                hl.add(surface, hl.soft_dot(10, hl.mul(edge, 0.7)), (px + 30, y - 10))
        for ex, side, is_open in ((sx, -1, self.open_left), (sx + w, 1, self.open_right)):
            if is_open and 0 <= ex <= WIDTH:
                gfx.line(surface, hl.PIT, (ex - (side > 0), y), (ex - (side > 0), HEIGHT), 2)
                gfx.lines(surface, WHITE, False, [(ex - side * 8, y + 2), (ex, y + 2), (ex, y + 14)], 2)


def mark_pit_edges(platforms):
    """Mark which ends of the road drop into a pit, rather than meeting the next piece."""
    road = [p for p in platforms if p.is_ground]
    for p in road:
        p.open_left = not any(o is not p and o.x - 3 <= p.x <= o.x + o.width + 3 for o in road)
        end = p.x + p.width
        p.open_right = not any(o is not p and o.x - 3 <= end <= o.x + o.width + 3 for o in road)


# ============================================================================
# LAUNCH PAD
# ============================================================================

class LaunchPad:
    """A pad on the street that throws whoever steps on it up to the skyline.

    It is the only way into the top half of the screen, so it has to read as a
    way up the moment it is seen and take no skill to use: you run onto it and
    it fires.  Nothing about it can hurt you -- it is the one piece of the level
    that is purely an opportunity, which is what makes going high a choice
    rather than a dodge.
    """

    HEIGHT = PAD_H

    def __init__(self, x, y, chunk_id=0):
        self.x = x                  # centre
        self.y = y                  # the surface it sits on
        self.chunk_id = chunk_id
        self.fired = 0              # frames of the compress-and-pop animation left
        self.phase = (x * 0.011) % 6.283

    def get_rect(self):
        """The band that triggers it: the pad's top face, a little above the surface."""
        return pygame.Rect(int(self.x) - PAD_W // 2, int(self.y) - self.HEIGHT,
                           PAD_W, self.HEIGHT)

    def catches(self, body_rect, vy):
        """Does a body falling or running across the pad set it off?

        Only from above and only while not rising, so a launch that clips the
        pad's box on the way back down is the pad working, but one on the way
        up is not a second free launch.
        """
        return vy >= 0 and body_rect.colliderect(self.get_rect()) and body_rect.bottom <= self.y + 20

    def fire(self):
        self.fired = 12

    def update(self):
        if self.fired > 0:
            self.fired -= 1

    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if not -PAD_W < sx < WIDTH + PAD_W:
            return
        squash = self.fired / 12.0                      # 1 just fired, 0 at rest
        top = self.y - self.HEIGHT + squash * (self.HEIGHT - 4)
        pulse = 0.55 + 0.45 * abs(math.sin(t * 3 + self.phase))
        base = (int(30 + 40 * pulse), int(90 + 110 * pulse), int(70 + 90 * pulse))
        # The column of light over it: what tells you it throws you upwards.  One
        # cached shaft at a quantised brightness, added rather than blended, in
        # place of stacked glow discs -- those read as three circles with the
        # lowest one sitting through the road.
        step = max(1, min(BEAM_STEPS, round((0.35 + 0.5 * squash + 0.15 * pulse) * BEAM_STEPS)))
        beam = launch_beam(PAD_W, 260, (0, 255, 170), step)
        gfx.blit(surface, beam, (int(sx - PAD_W // 2), int(top - 260)), None, pygame.BLEND_RGB_ADD)
        gfx.rect(surface, (14, 20, 26), (sx - PAD_W // 2, top, PAD_W, self.HEIGHT - squash * (self.HEIGHT - 4)))
        gfx.rect(surface, base, (sx - PAD_W // 2, top, PAD_W, 5))
        gfx.line(surface, (140, 255, 220), (sx - PAD_W // 2, top), (sx + PAD_W // 2, top), 2)
        # Chevrons pointing up: the arrow reads before the colour does
        for i in range(2):
            cy = top - 6 - i * 9 + squash * 8
            lift = 4 + 3 * math.sin(t * 4 + self.phase + i)
            col = (0, int(200 + 55 * pulse), int(150 + 60 * pulse))
            gfx.line(surface, col, (sx - 14, cy + lift), (sx, cy + lift - 8), 3)
            gfx.line(surface, col, (sx + 14, cy + lift), (sx, cy + lift - 8), 3)
        # Feet either side, so it looks bolted down rather than floating
        for side in (-1, 1):
            gfx.rect(surface, (40, 60, 70), (sx + side * (PAD_W // 2 - 6) - 3, top + 4, 6, self.y - top - 4))


# ============================================================================
# UPDRAFT VENT
# ============================================================================

class Updraft:
    """A column of rising air.  Hold the jump key inside it and you climb.

    The pad is a decision you make once, at the moment you touch it.  This is one
    you keep making: every frame you hold the key is height you chose, and letting
    go drops you out.  It is the only place in the game where the jump key does
    something other than jump, so the column has to be unmistakable -- hence the
    width, the draught inside it and the chevrons climbing it.
    """

    def __init__(self, x, top, width=UPDRAFT_W, chunk_id=0):
        self.x = x                  # centre
        self.top = top              # it lifts no higher than this
        self.width = width          # set from the speed it will be crossed at
        self.chunk_id = chunk_id
        self.phase = (x * 0.013) % 6.283
        # Ridden out, it turns: a downdraft for DOWNDRAFT_FRAMES behind its rider, once
        # (SimCore._ride_vents and _downdrafts)
        self.ridden = 0             # frames its rider has lifted in it
        self.rider = None           # the seat riding it
        self.downdraft = 0          # frames it has still to run the other way
        self.spent = False          # it has turned, and will not again
        self.slammed = set()        # the Phantoms (by eid) it has thrown down

    def get_rect(self):
        return pygame.Rect(int(self.x) - self.width // 2, int(self.top),
                           self.width, int(GROUND_Y - self.top))

    def lift_for(self, body_rect):
        """How much of the draught reaches a body here: 1 in the column, 0 at its top.

        It thins towards the top rather than stopping dead, and what it scales is the
        climb *rate*, not the pull.  Thinning the pull alone did nothing: a climb at
        full rate still carried 11px a frame of momentum into the last of the column
        and coasted 60px out of the top of it.  Turned, it lifts nobody.
        """
        if self.downdraft or not body_rect.colliderect(self.get_rect()):
            return 0.0
        below = body_rect.bottom - self.top       # how far into the column, from its top
        return max(0.0, min(1.0, below / UPDRAFT_TAPER))

    def draw(self, surface, cam_x, t):
        sx = self.x - cam_x
        if not -self.width < sx < WIDTH + self.width:
            return
        height = int(GROUND_Y - self.top)
        if self.downdraft:
            self._draw_downdraft(surface, sx, height, t)
            return
        pulse = 0.6 + 0.4 * abs(math.sin(t * 2 + self.phase))
        column = launch_beam(self.width, height, (0, 130, 235),
                             max(2, min(BEAM_STEPS, round(0.4 * pulse * BEAM_STEPS))))
        gfx.blit(surface, column, (int(sx - self.width // 2), int(self.top)),
                 None, pygame.BLEND_RGB_ADD)
        # Chevrons riding the draught upwards, so the direction reads without colour
        for i in range(7):
            cy = GROUND_Y - ((t * 95 + i * height / 7 + self.phase * 20) % height)
            if cy < self.top:
                continue
            fade = (cy - self.top) / max(1, height)     # brightest low down
            col = (0, int(120 + 100 * fade), int(180 + 60 * fade))
            wide = int(self.width * 0.22)
            gfx.line(surface, col, (sx - wide, cy), (sx, cy - 9), 2)
            gfx.line(surface, col, (sx + wide, cy), (sx, cy - 9), 2)
        # Its edges, so it is plainly a place and not a haze
        for side in (-1, 1):
            gfx.line(surface, (0, int(90 * pulse), int(140 * pulse)),
                     (sx + side * self.width // 2, GROUND_Y),
                     (sx + side * self.width // 2, self.top), 1)

    def _draw_downdraft(self, surface, sx, height, t):
        """Turned: the column whitened and fading as the gust passes, chevrons pouring down it
        where they climbed, and the gust spreading along the street at its foot."""
        k = self.downdraft / DOWNDRAFT_FRAMES          # 1 as it turns, down to 0 as it passes
        column = launch_beam(self.width, height, (150, 200, 255),
                             max(2, min(BEAM_STEPS, round(k * BEAM_STEPS))))
        gfx.blit(surface, column, (int(sx - self.width // 2), int(self.top)),
                 None, pygame.BLEND_RGB_ADD)
        wide = int(self.width * 0.3)
        col = (int(55 + 200 * k), int(25 + 230 * k), 255)
        for i in range(7):
            cy = self.top + ((t * 420 + i * height / 7 + self.phase * 20) % height)
            gfx.line(surface, col, (sx - wide, cy), (sx, cy + 20), 3)
            gfx.line(surface, col, (sx + wide, cy), (sx, cy + 20), 3)
        spread = int(self.width * (0.5 + 0.8 * (1.0 - k)))
        gfx.line(surface, col, (sx - spread, GROUND_Y - 3), (sx + spread, GROUND_Y - 3), 3)
        for side in (-1, 1):
            gfx.line(surface, col, (sx + side * self.width // 2, GROUND_Y),
                     (sx + side * self.width // 2, self.top), 2)


# ============================================================================
# COIN
# ============================================================================

class Coin:
    def __init__(self, x, y, chunk_id=0, kind='grid'):
        self.x = x; self.y = y
        self.chunk_id = chunk_id; self.collected = False
        self.kind = kind      # 'grid' (every 400px), 'roof' (a rooftop run) or 'trail' (over a gap)
        self.missed = False   # passed without being collected: breaks the combo
        # From position rather than the world RNG, so placing coins can never
        # shift how the rest of the level is generated; neighbours bob as a
        # gentle wave along the grid.
        self.phase = (x * 0.0157) % 6.283

    def draw(self, surface, cam_x, t):
        if self.collected: return
        sx = self.x - cam_x
        if -30 < sx < WIDTH + 30:
            fy = self.y + math.sin(t*3+self.phase)*5
            coin_art.draw(surface, int(sx), int(fy), spin=coin_art.spin_at(t, self.phase))


# ============================================================================
# POWER-UP
# ============================================================================

class PowerUp:
    TYPES = {
        'shield': {'color': NEON_BLUE, 'duration': SHIELD_FRAMES},
        'speed': {'color': NEON_YELLOW, 'duration': SPEED_BOOST_FRAMES},
        'magnet': {'color': NEON_PINK, 'duration': MAGNET_FRAMES},
        'heal': {'color': NEON_GREEN, 'duration': 0, 'heal_amount': HEAL_PIPS},
        'surge': {'color': (255, 220, 60), 'duration': 0},     # a bulkhead ledge's charge cell
    }

    def __init__(self, x, y, ptype, chunk_id=0, rng=random):
        self.x = x; self.y = y
        self.ptype = ptype; self.chunk_id = chunk_id
        self.collected = False
        self.phase = rng.random() * 6.28
        self.info = self.TYPES[ptype]

    def draw(self, surface, cam_x, t):
        if self.collected: return
        sx = self.x - cam_x
        if -30 < sx < WIDTH + 30:
            fy = self.y + math.sin(t*2+self.phase)*8
            # A hex capsule with its own picture on it (phantom_chase/powerup_art.py): shield,
            # speed and magnet were one diamond in three colours
            powerup_art.draw(surface, int(sx), int(fy), self.ptype)


# ============================================================================
# OBSTACLE — Two types: Barrier (blocks, no damage) and Hazard (damage)
# ============================================================================

class Obstacle:
    # Type 1: 'barrier' — blocks path for player & enemy, no damage, cyan box
    # Type 2: 'hazard'  — damages player on contact, enemy ignores it, red spikes
    TYPES = {
        'barrier': {'width': 50, 'height': 50, 'color': NEON_CYAN, 'damage': 0},
        'hazard':  {'width': 35, 'height': 45, 'color': NEON_RED,  'damage': SPIKE_DAMAGE},
    }

    def __init__(self, x, y, otype='barrier', chunk_id=0, width=None, height=None, group=None, rng=random):
        self.x = x
        self.y = y
        self.otype = otype
        self.chunk_id = chunk_id
        self.info = self.TYPES[otype]
        self.width = width or self.info['width']
        self.height = height or self.info['height']
        self.active = True
        self.phase = rng.random() * 6.28
        # A bulkhead piece: still a barrier to stand on and run into, but Breakthrough
        # smashes every piece sharing its group, and the Phantom passes through them.
        self.group = group
        self.breakable = group is not None
        # A run's spike bed keeps a beat (spike_beat): where in it the bed is at frame 0.  None,
        # as one built by hand is (the tutorial's), and it is always up.  *now* is the run's
        # frame, kept by SimCore for drawing; *spiked*, the Phantoms (by eid) it has staggered.
        self.beat = None
        self.now = 0
        self.spiked = set()

    def extension(self, frame):
        """How far out its spikes are on *frame*: 1 up, 0 sunk into the street."""
        if self.beat is None:
            return 1.0
        k = (frame + self.beat) % SPIKE_CYCLE_FRAMES
        if k < SPIKE_UP_FRAMES:
            return 1.0
        k -= SPIKE_UP_FRAMES
        if k < SPIKE_MOVE_FRAMES:                       # sinking
            return 1.0 - (k + 1) / SPIKE_MOVE_FRAMES
        k -= SPIKE_MOVE_FRAMES
        if k < SPIKE_DOWN_FRAMES:
            return 0.0
        return (k - SPIKE_DOWN_FRAMES + 1) / SPIKE_MOVE_FRAMES     # springing up

    def live(self, frame):
        """Do its spikes hurt on *frame*: out at least half way."""
        return self.extension(frame) >= 0.5

    def warning(self, frame):
        """Is it about to spring: the last SPIKE_WARN_FRAMES of its time down."""
        if self.beat is None:
            return False
        k = (frame + self.beat) % SPIKE_CYCLE_FRAMES - SPIKE_UP_FRAMES - SPIKE_MOVE_FRAMES
        return SPIKE_DOWN_FRAMES - SPIKE_WARN_FRAMES <= k < SPIKE_DOWN_FRAMES

    def get_rect(self):
        return pygame.Rect(self.x - self.width // 2, self.y - self.height,
                           self.width, self.height)

    def draw(self, surface, cam_x, t):
        if not self.active:
            return
        sx = self.x - cam_x
        if -self.width < sx < WIDTH + self.width:
            r = pygame.Rect(int(sx - self.width // 2), int(self.y - self.height), self.width, self.height)
            if self.breakable:
                self._draw_bulkhead(surface, sx, t)
            elif self.otype == 'barrier':
                self._draw_wall(surface, r, t)
            elif self.otype == 'hazard':
                self._draw_spikes(surface, r, t)

    def _draw_wall(self, surface, r, t):
        """Solid, in a frame of light: an opaque face, so it never reads as something you can
        pass through, the menu's corner brackets, and a scan line running down it."""
        gfx.blit(surface, hl.scan_block(r.w, r.h, hl.WALL), r.topleft)
        gfx.rect(surface, hl.mul(hl.WALL, 0.8), r, 2)
        hl.add(surface, hl.fade_up(r.w, 10, hl.mul(hl.WALL, 0.5)), (r.x, r.y - 10))
        gfx.line(surface, hl.mix(hl.WALL, WHITE, 0.6), (r.x, r.y), (r.right, r.y), 2)
        sweep = (t * 60 + self.phase * 40) % (r.h + 30) - 15
        if 0 < sweep < r.h:
            gfx.line(surface, hl.mix(hl.WALL, WHITE, 0.4), (r.x + 2, r.y + sweep), (r.right - 3, r.y + sweep), 1)
        hl.brackets(surface, r, WHITE)

    SPIKES = 3
    SPIKE_BASE_H = 7
    SPIKE_NUB = 0.15                # sunk, its tips still stand this far out: a bed, not bare street...
    SPIKE_PEEK = 0.45               # ...and creep out to this, sparking, as it is about to spring

    def _draw_spikes(self, surface, r, t):
        """Spikes that are live: red, white-hot at the points, with current coursing up through
        them and jumping between their tips, on a striped base.

        The path of the current changes many times a second, from the clock and the spike's
        position, so it crackles rather than sits still -- and is the same in every replay.

        A run's bed sinks and springs up on its beat (extension), and is drawn as far out as it
        is.  Sunk, its tips are dark nubs with no current in them; as it is about to spring
        (warning) they creep out, white-hot at the points and sparking, and its glow comes up.
        Only out at least half way, which is when they hurt, does the current run through them.
        """
        live = self.live(self.now)
        out, tell = self.extension(self.now), 0.0
        if not live:
            out = max(out, self.SPIKE_NUB)
            if self.warning(self.now):
                k = (self.now + self.beat) % SPIKE_CYCLE_FRAMES - SPIKE_UP_FRAMES - SPIKE_MOVE_FRAMES
                tell = (k - (SPIKE_DOWN_FRAMES - SPIKE_WARN_FRAMES) + 1) / SPIKE_WARN_FRAMES
                out = self.SPIKE_NUB + (self.SPIKE_PEEK - self.SPIKE_NUB) * tell
        pulse = 0.6 + 0.4 * abs(math.sin(t * 5 + self.phase))
        glow = 0.35 * pulse * (1.0 if live else tell)
        if glow > 0:
            hl.add(surface, hl.fade_up(r.w + 20, r.h + 10, hl.mul(hl.DANGER, glow), 1.6), (r.x - 10, r.y - 10))
        base = r.bottom - self.SPIKE_BASE_H
        sw = r.w / self.SPIKES
        rng = random.Random(int(t * 45) * 7919 + int(self.x))
        tips = []
        for i in range(self.SPIKES):
            lx, rx = r.x + i * sw, r.x + (i + 1) * sw
            mx, tip = (lx + rx) / 2, r.y + (0 if i == self.SPIKES // 2 else 4)
            tip = base - (base - tip) * out
            tips.append((mx, tip))
            gfx.polygon(surface, (70, 8, 18), [(lx, base), (mx, tip), (rx, base)])
            if not live:
                gfx.polygon(surface, hl.mul(hl.DANGER, 0.45 + 0.55 * tell), [(lx, base), (mx, tip), (rx, base)], 1)
                if tell:
                    gfx.line(surface, (255, 235, 235), (mx, tip), (mx, tip + 3), 2)    # white-hot already
                    if rng.random() < 0.5:                                      # and sparking
                        gfx.line(surface, (255, 200, 210), (mx, tip - 1),
                                 (mx + rng.uniform(-5, 5), tip - rng.uniform(3, 8)), 1)
                continue
            # The current, up the spike from its base: a red halo round a white core
            bolt = [(mx, base - 1)]
            for k in range(1, 5):
                y = base + (tip + 7 - base) * k / 5
                half = (sw / 2) * (y - tip) / (base - tip) * 0.55     # inside the spike
                bolt.append((mx + rng.uniform(-half, half), y))
            gfx.lines(surface, (255, 90, 120), False, bolt, 3)
            gfx.lines(surface, WHITE, False, bolt, 1)
            gfx.polygon(surface, hl.DANGER, [(lx, base), (mx, tip), (rx, base)], 2)
            gfx.line(surface, (255, 235, 235), (mx, tip), (mx, tip + 7), 2)     # white-hot
        for (ax, ay), (bx, by) in ([] if not live else zip(tips, tips[1:])):    # arcs between tips
            if rng.random() < 0.55:
                arc = [(ax, ay + 3)] + [(ax + (bx - ax) * k / 3, ay + 3 + (by - ay) * k / 3 + rng.uniform(-5, 5))
                                        for k in (1, 2)] + [(bx, by + 3)]
                gfx.lines(surface, (255, 120, 150), False, arc, 2)
                gfx.lines(surface, WHITE, False, arc, 1)
        gfx.rect(surface, (24, 18, 30), (r.x - 3, base, r.w + 6, self.SPIKE_BASE_H))
        for k in range(0, r.w + 6, 8):                                          # hazard stripes
            gfx.line(surface, (255, 200, 40), (r.x - 3 + k, r.bottom - 1), (r.x + 2 + k, base + 1), 2)
        gfx.line(surface, hl.DANGER, (r.x - 3, base), (r.right + 3, base), 2)

    BULKHEAD_FACE = shatter.FACE
    BULKHEAD_PANEL = shatter.PLATING

    def _draw_bulkhead(self, surface, sx, t):
        """Armour framed in amber, cracked.

        The cracks are each step's own (shatter.step_cracks): a few, irregular, running in
        from its edges.  Two designs were turned down on the way here -- a random squiggle
        per step, which read as scribbles, and one fracture across all four steps, which
        read as a pattern.  What made a crack read as a crack was drawing it as one: a dark
        gap, light leaking out of it, thinning to nothing.
        """
        r = pygame.Rect(int(sx - self.width // 2), int(self.y - self.height), self.width, self.height)
        left = round(self.x - BULKHEAD_STEP_W // 2)
        gfx.rect(surface, self.BULKHEAD_FACE, r)
        inset = r.inflate(-14, -14)
        gfx.rect(surface, self.BULKHEAD_PANEL, inset)
        gfx.rect(surface, hl.mul(shatter.BREAKS, 0.35), inset, 1)
        glow = int(2 + 1.99 * math.sin(t * 3 + left * 0.01))           # it leaks light, breathing
        gfx.blit(surface, shatter.crack_layer(left, self.height, glow, gfx.scale), (r.x + 2, r.y + 2),
                 (2, 2, r.w - 4, r.h - 4))
        gfx.rect(surface, hl.mul(shatter.BREAKS, 0.95), r, 2)
        hl.add(surface, hl.fade_up(r.w, 12, hl.mul(shatter.BREAKS, 0.55)), (r.x, r.y - 12))
        gfx.rect(surface, shatter.BREAKS, (r.x, r.y, r.w, 4))
        gfx.line(surface, hl.mix(shatter.BREAKS, WHITE, 0.7), (r.x + 2, r.y + 1), (r.right - 3, r.y + 1), 1)


def spike_beat(x):
    """Where in its beat a run's spike bed at *x* starts: from a stream of its own, not the
    world's, so giving beds a beat moved nothing in a level -- and the same bed keeps the same
    beat in every replay."""
    return random.Random(f"spike:{x}").randrange(SPIKE_CYCLE_FRAMES)


def bulkhead(x0, chunk_id, group, rng=random):
    """One bulkhead standing from *x0*: (its steps, the ledge off the top one).

    The steps are what Breakthrough smashes.  The ledge is a platform and stays: out of
    reach from the street, it is what the climb is for.
    """
    steps = [Obstacle(x0 + i * BULKHEAD_STEP_W + BULKHEAD_STEP_W // 2, GROUND_Y, 'barrier', chunk_id,
                      width=BULKHEAD_STEP_W, height=(i + 1) * BULKHEAD_STEP_RISE, group=group, rng=rng)
             for i in range(BULKHEAD_STEPS)]
    ledge = Platform(x0 + BULKHEAD_STEPS * BULKHEAD_STEP_W, GROUND_Y - BULKHEAD_STEPS * BULKHEAD_STEP_RISE,
                     BULKHEAD_LEDGE_W, 25, chunk_id, rng=rng)
    ledge.lure = True               # the climb's pay is up here: coins, and a charge cell
    return steps, ledge


class LaserGate:
    """Two pylons across the street with a beam between them, too tall to jump: the obstacle
    that asks for Holdback.

    It is ARMED from the start -- live, flickering to say so -- and stays armed on its own:
    there is no rhythm, so a runner who reaches it armed meets a live beam every time.  Holding
    back in its trigger zone (zone(): where the runner's front has to be, a strip lit on the
    street) powers it down (power_down) over LASER_GATE_POWER_DOWN_FRAMES, and it stays off
    until the runner is past; then SimCore re-arms it (rearm), for the Phantom behind.  *now*
    is the run's frame and *runner_in_zone* whether the runner is on the strip, both kept up
    to date by SimCore: drawing reads them, never the clock.
    """

    PYLON_W = 8                     # each pylon's width
    DEPTH = 18                      # the far pylon stands this far right of the near one...
    RISE = 12                       # ...and this far up: the far kerb, across the street
    BEAM_HALF = 6                   # what a live beam hits: this far either side of x
    NODES = 7                       # emitter nodes up each pylon
    CAP = 14                        # the pylons stand this far above the top of the beam
    CHEVRON_EVERY = 44              # the strip's chevrons, pointing back: ease off
    OPEN_RGB = (70, 255, 190)       # the strip once Holdback has opened the gate
    rearm_px = LASER_GATE_REARM_PX  # re-armed once the runner's back is this far past the beam
    zone_far = None                 # its strip reaches this far in front of the beam (None: LASER_ZONE_FAR)
    STRIP_H = 18                    # how high the strip's light rises off the street

    def __init__(self, x, chunk_id=0, span=None):
        self.x = x
        self.chunk_id = chunk_id
        self.span = span or (x, x)  # (left, right): the street it keeps clear (its run-up, and past it)
        self.now = 0
        self.opened_at = None       # the frame Holdback powered it down
        self.rearmed_at = None      # ...and the frame it re-armed behind the runner
        self.passed = False         # the runner is past it, opened or not
        self.runner_in_zone = False
        self.zapped = set()         # the Phantoms it has zapped: each once

    @property
    def rearmed(self):
        return self.rearmed_at is not None

    @property
    def can_open(self):
        """Still waiting for a runner to hold back for it."""
        return self.opened_at is None and not self.passed

    def state(self, frame):
        """'armed' (live), 'down' (powering down: off) or 'open' (off until the runner is past)."""
        if self.opened_at is None or self.rearmed_at is not None:
            return 'armed'
        return 'down' if frame - self.opened_at < LASER_GATE_POWER_DOWN_FRAMES else 'open'

    def live(self, frame):
        return self.state(frame) == 'armed'

    def flicker_lit(self, frame):
        """The armed flicker: a beat lit, a beat dark, at HUD_MAX_FLASH_HZ flashes a second."""
        beat = 60 / HUD_MAX_FLASH_HZ / 2
        return int(frame // beat) % 2 == 0

    def power_down(self, frame):
        self.opened_at = frame

    def rearm(self, frame):
        self.rearmed_at = frame
        self.passed = True

    def zone(self):
        """(left, right): where the runner's front has to be, holding back, to open it."""
        beam = self.x - self.BEAM_HALF
        return beam - (self.zone_far or LASER_ZONE_FAR), beam - LASER_GATE_ZONE_NEAR

    def in_zone(self, front):
        left, right = self.zone()
        return left <= front <= right

    def beam_rect(self):
        return pygame.Rect(int(self.x) - self.BEAM_HALF, GROUND_Y - LASER_GATE_HEIGHT,
                           2 * self.BEAM_HALF, LASER_GATE_HEIGHT)

    def draw(self, surface, cam_x, t):
        self._draw_zone(surface, cam_x)
        sx = self.x - cam_x
        if not -80 < sx < WIDTH + 80:
            return
        frame, top = self.now, GROUND_Y - LASER_GATE_HEIGHT
        state = self.state(frame)
        near, far = int(sx - self.DEPTH // 2), int(sx + self.DEPTH // 2)
        # The beam's plane, seen a little from the side: a band from the near pylon's inner
        # edge up and across to the far one's.
        band = [(near + self.PYLON_W // 2, GROUND_Y), (near + self.PYLON_W // 2, top),
                (far - self.PYLON_W // 2, top - self.RISE), (far - self.PYLON_W // 2, GROUND_Y - self.RISE)]
        lit, power = False, 1.0     # power: how much of each pylon, from the ground up, still has it
        if state == 'armed':
            lit = self.flicker_lit(frame)
            surge = 0.0
            if self.rearmed_at is not None and frame - self.rearmed_at < LASER_GATE_REARM_FRAMES:
                surge, lit = 1 - (frame - self.rearmed_at) / LASER_GATE_REARM_FRAMES, True
            self._draw_live(surface, sx, top, band, frame, lit, surge)
        else:                       # off: no beam and no red, only the pylons, in the strip's mint
            power = 0.0
            if state == 'down':
                power = 1 - (frame - self.opened_at) / LASER_GATE_POWER_DOWN_FRAMES
                self._draw_power_down(surface, sx, top, band, power)
        self._draw_pylon(surface, far, top - self.RISE, GROUND_Y - self.RISE, 0.55, lit, power, state == 'armed')
        self._draw_pylon(surface, near, top, GROUND_Y + 2, 1.0, lit, power, state == 'armed')

    def _draw_zone(self, surface, cam_x):
        """The trigger zone: a strip of light along the street before the gate, chevrons in it
        pointing back.  Dim while it waits, bright with the runner on it; mint, its chevrons
        pointing on, once Holdback has opened the gate; gone once the runner is past."""
        if self.passed:
            return
        left, right = self.zone()
        sl, sr = int(left - cam_x), int(right - cam_x)
        if sr < 0 or sl > WIDTH:
            return
        if self.opened_at is not None:
            rgb, k = self.OPEN_RGB, 0.8
        elif self.runner_in_zone:
            rgb, k = hl.mix(hl.DANGER, WHITE, 0.25), 1.0
        else:
            rgb, k = hl.DANGER, 0.45
        w, h = sr - sl, self.STRIP_H
        hl.add(surface, hl.fade_up(w, h, hl.mul(rgb, 0.55 * k)), (sl, GROUND_Y - h))
        gfx.line(surface, hl.mul(rgb, k), (sl, GROUND_Y - 1), (sr, GROUND_Y - 1), 2)
        tip, tail = (5, -3) if self.opened_at is not None else (-3, 5)      # on, or back: ease off
        for cx in range(sl + self.CHEVRON_EVERY // 2, sr - 6, self.CHEVRON_EVERY):
            gfx.lines(surface, hl.mul(rgb, k), False,
                      [(cx + tail, GROUND_Y - 13), (cx + tip, GROUND_Y - 8), (cx + tail, GROUND_Y - 3)], 2)

    def _draw_live(self, surface, sx, top, band, frame, lit, surge=0.0):
        """Live: a sheet of light between the pylons, a white-hot core crackling down it.  The
        armed flicker brightens it on its lit beats and dims it on its dark ones, but it is a
        filled sheet on every frame: a live beam is never drawn as anything but one."""
        h = LASER_GATE_HEIGHT + self.RISE
        hl.add(surface, hl.side_glow(72, h, hl.mul(hl.DANGER, (0.8 if lit else 0.45) + 0.2 * surge), 1.6),
               (int(sx) - 36, top - self.RISE))
        gfx.polygon(surface, hl.mix((255, 70, 100), WHITE, 0.6 * surge) if lit else (200, 45, 75), band)
        hl.add(surface, hl.fade_up(90, 26, hl.mul(hl.DANGER, 0.9 if lit else 0.55)), (int(sx) - 45, GROUND_Y - 22))
        rng = random.Random((frame // 3) * 7919 + int(self.x))
        for _ in range(2):
            bolt, y = [], top - self.RISE // 2
            while y < GROUND_Y - self.RISE // 2:
                bolt.append((sx + rng.uniform(-5, 5), y))
                y += rng.randint(14, 30)
            bolt.append((sx + rng.uniform(-3, 3), GROUND_Y - self.RISE // 2))
            gfx.lines(surface, (255, 150, 170), False, bolt, 3)
            gfx.lines(surface, WHITE, False, bolt, 1)
        for i in range(self.NODES):                           # a rung of light at every node
            k = (i + 0.5) / self.NODES
            y = GROUND_Y - (LASER_GATE_HEIGHT - 6) * k
            gfx.line(surface, WHITE if lit else (255, 160, 175), (band[0][0], y), (band[3][0], y - self.RISE),
                     2 if lit else 1)
        if lit:                                               # its edges in hard light, on the lit beat
            gfx.line(surface, (255, 220, 228), band[0], band[1], 2)
            gfx.line(surface, (255, 220, 228), band[3], band[2], 2)
        if surge > 0:                                         # re-armed: a flash the height of it
            hl.add(surface, hl.side_glow(120, h, hl.mul(WHITE, 0.6 * surge), 2.0), (int(sx) - 60, top - self.RISE))

    def _draw_power_down(self, surface, sx, top, band, power):
        """Powering down: the beam cannot hurt from the first frame of it, so it never looks live.
        What is left is a thin mist sinking into the street, a mint line on top of it, the nodes
        above that line gone mint.  (It was a white flash the height of the gate over a filled
        sheet: brighter than the live beam at the moment it went off.)"""
        if power <= 0:
            return
        edge = GROUND_Y - (GROUND_Y - top) * power ** 1.5
        if GROUND_Y - edge > 2:
            hl.add(surface, hl.side_glow(44, int(GROUND_Y - edge) + self.RISE, hl.mul(self.OPEN_RGB, 0.3 * power), 1.6),
                   (int(sx) - 22, int(edge) - self.RISE))
        gfx.line(surface, hl.mul(self.OPEN_RGB, 0.4 + 0.6 * power), (band[0][0], edge), (band[3][0], edge - self.RISE), 2)

    def _draw_pylon(self, surface, cx, top, bottom, k, lit, power, armed):
        """A pylon: a dark mast in a frame of light, with an emitter node at each rung and a cap.
        *power*: how much of it, from the ground up, still has power (1 armed, 0 off).  Not *armed*,
        it is the mint of an open gate, not the red of a live one."""
        w = self.PYLON_W
        r = pygame.Rect(cx - w // 2, top - self.CAP, w, bottom - top + self.CAP)
        gfx.rect(surface, hl.mix((16, 14, 30), (0, 0, 0), 1 - k), r)
        off = hl.mul(self.OPEN_RGB, 0.6)
        gfx.rect(surface, hl.mul(hl.mul(hl.DANGER, 0.95 if lit else 0.55) if armed else off, k), r, 1)
        on = hl.mix(hl.DANGER, WHITE, 0.6) if lit else hl.mul(hl.DANGER, 0.7)
        for i in range(self.NODES):
            f = (i + 0.5) / self.NODES
            y = bottom - (LASER_GATE_HEIGHT - 6) * f
            node = on if armed else (40, 40, 50) if f < power else self.OPEN_RGB
            gfx.rect(surface, hl.mul(node, k), (cx - 2, int(y) - 2, 4, 4))
        cap = pygame.Rect(cx - w // 2 - 2, top - self.CAP - 6, w + 4, 6)
        gfx.rect(surface, hl.mul((255, 220, 225) if lit else hl.DANGER if armed else self.OPEN_RGB, k), cap)
        if lit:
            hl.add(surface, hl.soft_dot(10, hl.mul(hl.DANGER, 0.8 * k)), (cx - 10, top - self.CAP - 13))


# The camera keeps the runner SPAWN_X from the screen's left edge, so a gate comes on screen --
# its pylons just past the right edge -- this far ahead of the runner.
LASER_SEEN_PX = WIDTH - SPAWN_X + 2 * LaserGate.DEPTH
# Its trigger zone starts where a runner at the top pace is LASER_GATE_REACT_S after that: time to
# see it and press at the fastest a run goes, and the strip is on screen well before it is reached.
LASER_ZONE_FAR = LASER_SEEN_PX - LASER_GATE_TOP_PACE * 60 * LASER_GATE_REACT_S


# ============================================================================
# PLAYER — Forward-only endless runner
# ============================================================================

def jet_flames(surface, cx, top, strength, low, colour, scale=1.0, spread=7):
    """Jet Boots' thrust: a flame under each boot, *top* the soles, as long as *strength* (0-1, the
    eased thrust) -- ragged, and all but cutting out now and then as *low* (0-1, how near empty the
    tank is) rises.  The run's droid and the shop's scene both draw it."""
    if strength <= 0:
        return
    # The light it throws, added rather than laid over: over a dark sky a laid-on glow read as a
    # dull maroon disc wherever the flames were short
    k = int(strength * 10) / 10 * 0.45
    gfx.blit(surface, glow_circle(int(40 * scale), int(13 * scale), tuple(int(c * k) for c in colour[:3]) + (255,)),
             (int(cx - 20 * scale), int(top - 8 * scale)), special_flags=pygame.BLEND_RGB_ADD)
    for side in (-1, 1):
        flick = VFX_RNG.uniform(0.75, 1.0)
        if low > 0 and VFX_RNG.random() < 0.45 * low:
            flick *= VFX_RNG.uniform(0.15, 0.45)        # a sputter: the flame all but goes out
        length = (10 + 16 * flick) * strength * scale
        half, x = 4.5 * scale, cx + side * spread * scale
        gfx.polygon(surface, colour, [(x - half, top), (x + half, top), (x, top + length)])
        gfx.polygon(surface, hl.mix(colour, WHITE, 0.55), [(x - half * 0.6, top), (x + half * 0.6, top),
                                                           (x, top + length * 0.7)])
        gfx.polygon(surface, WHITE, [(x - half * 0.3, top), (x + half * 0.3, top), (x, top + length * 0.4)])

class Player:
    # Each earnable move, as the flag the movement code reads
    MOVE_FLAGS: ClassVar[dict] = {'double_jump': 'can_double_jump', 'dash': 'can_dash', 'shoot': 'can_shoot',
                                  'trap': 'can_trap'}

    HUNT_RGB = (255, 220, 60)       # the Reversal's gold: its meter, the hunter's aura, its words

    def has_move(self, move):
        return getattr(self, self.MOVE_FLAGS[move])

    def fit_boots(self, level):
        """Anti-Grav Boots of *level*: the double jump from level 1, and Jet Boots' tank of fuel
        from JET_BOOTS_LEVEL (none below it).  A save from before levels stored True: level 1."""
        level = int(level or 0)
        self.can_double_jump = level >= 1
        self.jet_fuel_max = self.jet_fuel = jet_fuel_frames(level)

    def __init__(self, x=SPAWN_X, y=SPAWN_Y):
        self.world_x = float(x); self.y = float(y)
        self.vx = 0.0; self.vy = 0.0
        self.width = 30; self.height = 50
        self.scroll_speed = BASE_SCROLL_SPEED
        self.pace = 1.0                 # a share of the street's pace: the tutorial's lessons run slower
        self.on_ground = False
        # Integrity, in pips: a hit costs one, and the research code reads it as a fraction
        self.health = PLAYER_PIPS; self.max_health = PLAYER_PIPS
        self.coins = 0
        self.coins_collected = 0   # every coin picked up this run; spending never lowers it
        self.invincible = 0
        self.can_shoot = False; self.can_dash = False; self.can_double_jump = False
        self.can_trap = False           # the thrown trap (SimCore aims, throws and springs it)
        self.can_super = False          # the Reversal (SimCore charges and runs it)
        self.hunting = 0                # frames of a Reversal's hunt left: SimCore's, here for the drawing
        self.last_hurt_by = None   # 'phantom', 'pit', 'spikes'...: at death, the cause of it
        self.fireball_cooldown = 0; self.fireballs = []
        self.dash_cooldown = 0; self.dash_timer = 0; self.dash_ease = 0
        self.dash_fatigue = 0           # back-to-back dashes: each one recharges slower
        self.dash_cooldown_now = DASH_COOLDOWN   # the recharge of the dash just taken, for the HUD
        self._dash_held = False; self._since_ready = DASH_REST_FRAMES + 1   # the first dash is fresh
        self.winded = 0                 # frames of slow recovery after a tired dash...
        self.windedness = 0.0           # ...and how winded, 1 through them, easing to 0 after
        self.breakthrough_timer = 0; self.breakthrough_cooldown = 0
        self.breakthrough_ease = 0      # frames left of easing out of a charge, as out of a dash
        self._breakthrough_held = False
        self.aim = -1                   # which way the blaster fires: at the Phantom (SimCore sets it)
        # Shop levels (SimCore.init_world): recharge, stun and Aero Dash
        self.fireball_cooldown_max = FIREBALL_COOLDOWN_MAX; self.fireball_stun = FIREBALL_STUN
        # The blaster's ammo (BLASTER_CHARGES_BY_LEVEL): fireball_cooldown is the time to the next
        # charge, running while one is missing.  A press fires one; held, the rest go as a burst
        self.charges_max = self.charges = 1
        self._shoot_held = 0            # frames the shoot key has been down
        self._burst_wait = 0            # frames before a held key fires the next of a burst
        self.shots_fired = 0            # every bolt this run: a shot, as the player model reads it
        self.muzzle = 0                 # frames of the muzzle flash left
        self.dash_cooldown_max = DASH_COOLDOWN; self.aero_dash = False
        self.wall_breaker = False       # Phase Dash's top level: a dash smashes a street wall
        self.jumps_left = 1
        self.jump_count = 0             # every jump taken this run, for the player model
        self.launch_lock = 0            # frames a launch is protected from the jump-key cut
        self.lift = 0.0                 # an updraft's pull this frame; SimCore sets it
        self.lifting = False            # ...and whether the player is actually riding it
        self.coyote_timer = 0; self.jump_buffer = 0; self.prev_on_ground = False
        self._jump_consumed = False
        # Jet Boots (fit_boots): a tank of hover, in frames, and how far the thrust is eased in
        self.jet_fuel_max = 0; self.jet_fuel = 0
        self.jet = 0.0                  # 0-1, eased: the thrust is smoothstep(jet) of a full one
        self.jetting = False            # hovering this frame, burning fuel
        self._jet_held = False          # the jump key has been the hover's since it was last let go
        self.land_squash = 0; self.state = "run"
        self.hover_phase = 0.0          # frames into the hover cycle (see hover_px)
        self.stride = 0.0               # frames into a character's run loop (skins.stride_step)
        self.top_rise = 0.0             # the fastest it has risen since it left the ground
        self.shield_timer = 0; self.speed_boost_timer = 0; self.magnet_timer = 0
        self.holdback = 0.0             # 0 at full speed, 1 held back to the street's pace...
        self.boost = 0.0                # ...and how far the speed power-up has eased in
        self.catching_breath = 0.0      # how far Holdback is speeding the dash's and charge's recharge, 0-1
        self.combo = 0; self.best_combo = 0   # coins collected in a row...
        self.combo_grace = 0                  # ...and, after a miss, frames left to collect the next
        self.combo_broke = None               # (why, how long) when it ended this frame, for SimCore
        self.shield_broke = False             # the shield took a hit this frame, for SimCore
        self.pad_flight = False               # in the air off a launch pad, until landing: style
        self.rank_bonus = 0.0                 # the missions' rank, as a share more score (Game.start_game)
        self.coin_points = 0                   # points from coins, at the combo value of each pickup
        self.distance = 0.0
        self.skin_color = 'cyan'  # Default skin
        self.character = 'droid'  # ...on the droid, or one of skins.SKINS
        self.blaster_skin = DEFAULT_BLASTER_SKIN    # how its shots look (tuning.BLASTER_SKINS)

    def get_rect(self):
        return pygame.Rect(int(self.world_x) - self.width//2,
                           int(self.y) - self.height, self.width, self.height)

    def absorb(self):
        """A hit is on its way: True if the shield took it.  It takes one and breaks, leaving a
        moment to get clear of whatever it was."""
        if self.shield_timer <= 0:
            return False
        self.shield_timer = 0
        self.shield_broke = True
        self.invincible = max(self.invincible, HIT_INVINCIBLE_FRAMES)
        return True

    def take_hit(self, damage, cause):
        """Every hit that costs a pip comes through here, and it ends the combo.  A hit the shield
        takes or the dash goes through never gets here: it costs nothing."""
        self.health -= damage
        self.last_hurt_by = cause
        self.break_combo('hit')

    def break_combo(self, why):
        if self.combo:
            self.combo_broke = (why, self.combo)
        self.combo, self.combo_grace = 0, 0

    def launch(self, power=LAUNCH_POWER):
        """Thrown upwards by a pad.

        The air moves are given back, so a launch is the start of a route rather
        than the end of one: the height is the pad's, what you do with it is yours.
        """
        self.vy = power
        self.on_ground = False
        self.launch_lock = LAUNCH_LOCK_FRAMES
        self.pad_flight = True
        self.jumps_left = 2 if self.can_double_jump else 1
        self.coyote_timer = 0
        self.state = "jump"

    @property
    def shot_ready(self):
        """The blaster has a charge loaded: a press now fires."""
        return self.can_shoot and self.charges > 0

    def jet_thrust(self):
        """Jet Boots' push up this frame: at full thrust it cancels gravity and takes JET_BRAKE of
        the fall above JET_SINK, so the fall eases to JET_SINK and is never turned into a climb."""
        if self.jet <= 0:
            return 0.0
        return smoothstep(self.jet) * max(0.0, GRAVITY + JET_BRAKE * (self.vy - JET_SINK))

    def ready_dash(self):
        """The dash ready at once, and rested: the next one is not a tired one."""
        self.dash_cooldown, self.dash_fatigue = 0, 0
        self._since_ready = DASH_REST_FRAMES + 1

    def running_speed(self):
        """What the runner runs at with no dash, charge or winded spell: full speed, eased
        down towards the street's pace by Holdback.  A dash holds holdback where it was, so
        this is still the runner's own pace on the frame a dash starts."""
        return self.scroll_speed * (1 + (FULL_SPEED_MULT - 1) * (1 - smoothstep(self.holdback)))

    def update(self, keys, platforms, difficulty, dt, particles, sound):
        self.dash_started = False       # SimCore judges a dash that starts this frame
        # The speed power-up eases in and out rather than switching: it jumped by half the
        # runner's speed in one frame each way.
        boosted = self.speed_boost_timer > 0
        if boosted:
            self.speed_boost_timer -= 1
        self.boost = _ease_towards(self.boost, boosted, SPEED_BOOST_EASE_S, SPEED_BOOST_EASE_S)
        speed_mult = speed_factor(difficulty) * (1 + (SPEED_BOOST_MULT - 1) * smoothstep(self.boost))
        self.scroll_speed = BASE_SCROLL_SPEED * speed_mult * self.pace

        # Full speed with nothing held; Holdback eases down to the street's pace, on the
        # ground or in the air, and letting go eases back up.  A dash holds it where it is.
        holdback_before = self.holdback
        if self.dash_timer <= 0:
            self.holdback = _ease_towards(self.holdback, keys[pygame.K_LEFT],
                                          HOLDBACK_EASE_DOWN_S, HOLDBACK_EASE_UP_S)
        # Winded after a tired dash: a share of that running speed, and eased back out of,
        # where it used to end in one frame and the runner lurched forward.
        if self.winded > 0 and self.dash_timer <= 0:
            self.windedness = 1.0
            self.winded -= 1
            particles.emit_trail(self.world_x, self.y - self.height//2, NEON_CYAN, 2)
        else:
            self.windedness = _ease_towards(self.windedness, False, DASH_WINDED_EASE_S, DASH_WINDED_EASE_S)
        self.vx = self.running_speed() * (1 - (1 - DASH_WINDED_SPEED) * smoothstep(self.windedness))
        # No backward movement at all

        # Dash: on a fresh press.  Holding the key gives one dash, not one every recharge.
        held = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        pressed, self._dash_held = held and not self._dash_held, held
        ready = self.dash_cooldown <= 0 and self.dash_timer <= 0
        if ready:
            self._since_ready += 1
            if self._since_ready > DASH_REST_FRAMES:
                self.dash_fatigue = 0               # rested
        if self.can_dash and pressed and ready:
            self.dash_started, self._fatigue_before = True, self.dash_fatigue
            self._ready_for = self._since_ready     # how long it was held in reserve
            # Straight away again: it tires, and the next recharge is longer -- not in OVERDRIVE
            if self.speed_boost_timer > 0:
                self.dash_fatigue = 0
            elif self._since_ready <= DASH_CHAIN_FRAMES:
                self.dash_fatigue = min(DASH_FATIGUE_MAX, self.dash_fatigue + 1)
            elif self._since_ready > DASH_REST_FRAMES:
                self.dash_fatigue = 0
            self.dash_timer = DASH_DURATION
            self.dash_cooldown_now = int(self.dash_cooldown_max * (1 + DASH_FATIGUE_STEP * self.dash_fatigue))
            self.dash_cooldown = self.dash_cooldown_now
            self.invincible = max(self.invincible, DASH_DURATION)
            self._since_ready = 0
            self.holdback = holdback_before         # the dash's first frame is the dash's
            sound.play('dash')
        # Catch your breath: easing off recharges the dash and Breakthrough faster, by the same
        # eased amount the speed follows, so it ramps in and out.  Not during a dash or a charge.
        extra = (HOLDBACK_RECHARGE_MULT - 1) * smoothstep(self.holdback)
        dashing = self.dash_timer > 0
        if self.dash_timer > 0:
            # For the whole dash.  The burst was applied on the frame the dash
            # started and nowhere else, so a dash moved the player about 9px.
            self.vx = self.scroll_speed * DASH_SPEED_MULT
            self.dash_timer -= 1; self.state = "dash"
            if self.dash_timer == 0:
                self.dash_ease = DASH_EASE_FRAMES
                if self.dash_fatigue:
                    self.winded = DASH_WINDED_FRAMES    # a tired dash: catch your breath
        if self.dash_timer == 0 and self.dash_ease > 0:
            # Out of a dash over a few frames, down to whatever the runner is doing now:
            # it dropped from 3.5x to 1x in one frame, and read as running into a wall.
            k = (self.dash_ease / (DASH_EASE_FRAMES + 1)) ** 2
            self.vx += (self.scroll_speed * DASH_SPEED_MULT - self.vx) * k
            if self.dash_ease == 1 and self.on_ground:
                self._pick_up_stride('dash')
            self.dash_ease -= 1
        if self.dash_cooldown > 0:
            bursting = dashing or self.breakthrough_timer > 0
            self.dash_cooldown = max(0, self.dash_cooldown - (1 if bursting else 1 + extra))

        # Breakthrough: a shoulder charge on a fresh press of B.  It does not phase like
        # the dash: it only smashes bulkheads (SimCore), and spikes still hurt during it.
        held = keys[pygame.K_b]
        pressed, self._breakthrough_held = held and not self._breakthrough_held, held
        if pressed and self.breakthrough_cooldown <= 0 and self.breakthrough_timer <= 0:
            self.breakthrough_timer = BREAKTHROUGH_DURATION
            self.breakthrough_cooldown = BREAKTHROUGH_COOLDOWN
            sound.play('dash')
        charge = self.scroll_speed * BREAKTHROUGH_SPEED_MULT
        charging = self.breakthrough_timer > 0
        if self.breakthrough_timer > 0:
            self.vx = max(self.vx, charge)
            self.breakthrough_timer -= 1
            if self.breakthrough_timer == 0:
                self.breakthrough_ease = DASH_EASE_FRAMES
            particles.emit_trail(self.world_x, self.y - self.height // 2, NEON_ORANGE, 3)
        if self.breakthrough_timer == 0 and self.breakthrough_ease > 0:
            # Out of a charge as out of a dash: it dropped to running speed in one frame.
            k = (self.breakthrough_ease / (DASH_EASE_FRAMES + 1)) ** 2
            if charge > self.vx:
                self.vx += (charge - self.vx) * k
            self.breakthrough_ease -= 1
        if self.breakthrough_cooldown > 0:
            self.breakthrough_cooldown = max(0, self.breakthrough_cooldown
                                             - (1 if dashing or charging else 1 + extra))
        # How far that is in, 0 to 1, for the HUD's recharge bars to light up by
        self.catching_breath = 0.0 if dashing or charging else smoothstep(self.holdback)

        # Coyote time
        jump_pressed = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
        if not jump_pressed:
            self._jet_held = False
        if self.on_ground:
            self.coyote_timer = COYOTE_FRAMES
            self.jumps_left = 2 if self.can_double_jump else 1
            # Allow new jumps from ground -- but a hover held all the way down to a landing does
            # not bounce straight back up: that key was the hover's, so let go first
            self._jump_consumed = self._jet_held
            # Jet Boots refuel on the ground, quickly rather than at once
            self.jet_fuel = min(self.jet_fuel_max, self.jet_fuel + self.jet_fuel_max / (JET_REFILL_S * 60))
        elif self.coyote_timer > 0:
            self.coyote_timer -= 1

        # Jump buffer
        if jump_pressed and not self._jump_consumed:
            self.jump_buffer = JUMP_BUFFER_FRAMES
        elif not jump_pressed:
            if self.jump_buffer > 0: self.jump_buffer -= 1
            self._jump_consumed = False  # Allow next press after key release

        # Jump logic
        if self.jump_buffer > 0:
            if self.coyote_timer > 0 and self.jumps_left > 0:
                self.vy = PLAYER_JUMP_POWER; self.on_ground = False
                self.jump_count += 1
                self.coyote_timer = 0; self.jump_buffer = 0; self.jumps_left -= 1
                self._jump_consumed = True  # Must release key before next jump
                sound.play('jump')
                particles.emit(self.world_x, self.y, 6, NEON_CYAN,
                              speed=(1,3), life=(10,20), size=(2,4), angles=(200,340))
            elif self.lift and not self.on_ground:
                pass            # in a vent the key is the vent's, not a second jump
            elif self.can_double_jump and self.jumps_left > 0 and not self.on_ground:
                # A double jump sets your upward speed rather than adding to it, so
                # taken off the top of a launch -- which throws you at 26.5 against
                # the jump's 12.75 -- it used to *slow the climb down* and spend the
                # move doing it.  Held back instead until it would actually lift:
                # the buffer is left standing, so it fires of its own accord at the
                # moment it helps, which is the point in the arc a player means.
                power = PLAYER_JUMP_POWER * DOUBLE_JUMP_MULT
                if self.vy > power:
                    self.vy = power
                    self.jump_count += 1
                    self.jumps_left -= 1; self.jump_buffer = 0
                    self._jump_consumed = True
                    sound.play('double_jump')
                    particles.emit(self.world_x, self.y, 8, NEON_GREEN,
                                  speed=(2,4), life=(10,18), size=(2,5), angles=(0,360))

        # The draught.  Held, it lifts; unheld, it only breaks the fall, which is
        # what makes a vent somewhere to be caught as well as somewhere to climb.
        self.lifting = bool(self.lift) and jump_pressed
        if self.lifting:
            self.vy = max(self.vy - UPDRAFT_THRUST * self.lift, -UPDRAFT_MAX_RISE * self.lift)
            self.on_ground = False
            self.jumps_left = 2 if self.can_double_jump else 1
        elif self.lift and self.vy > 0:
            self.vy *= UPDRAFT_DRAG

        # Jet Boots.  With the jumps spent, the jump key held while falling hovers on the tank:
        # never in a dash (its frames are the dash's) or a vent (holding the key there is riding
        # it), and only falling, so the thrust that holds the fall at JET_SINK never climbs.
        self.jetting = (self.jet_fuel > 0 and jump_pressed and not self.on_ground and self.jumps_left == 0
                        and not dashing and self.dash_timer <= 0 and not self.lift and self.vy >= 0)
        if self.jetting:
            self.jet_fuel -= 1
            self._jet_held = True
            if self.jet_fuel < self.jet_fuel_max * JET_LOW and VFX_RNG.random() < 0.3:
                particles.emit_trail(self.world_x, self.y + 4, (120, 120, 140), 1, 4)   # it sputters
        if self.on_ground or dashing or self.dash_timer > 0:
            self.jet = 0.0              # landed, or dashing: the thrust is off with the stop
        else:
            self.jet = _ease_towards(self.jet, self.jetting, JET_EASE_IN_S, JET_EASE_OUT_S)

        if self.launch_lock > 0:
            # A pad's throw is not a jump and the player did not ask for it, so the
            # variable-height cut below must not apply: without this, a player who
            # was not holding the jump key had 439px of launch scaled by 0.7 every
            # frame and went nowhere.
            self.launch_lock -= 1
        elif not jump_pressed and self.vy < -5:
            self.vy *= 0.7

        # The blaster -- at the Phantom: backward as it chases, forward when it ambushes from ahead.
        # A press fires one bolt if a charge is loaded; held past BLASTER_BURST_HOLD_FRAMES, every
        # other loaded charge goes after it as a burst, BLASTER_ROUND_GAP_FRAMES apart
        held = self.can_shoot and keys[pygame.K_f]
        self._shoot_held = self._shoot_held + 1 if held else 0
        if self._burst_wait > 0:
            self._burst_wait -= 1
        if self.muzzle > 0:
            self.muzzle -= 1
        if held and self.charges > 0 and (self._shoot_held == 1 or (
                self._shoot_held >= BLASTER_BURST_HOLD_FRAMES and self._burst_wait == 0)):
            self.charges -= 1
            self.shots_fired += 1
            self._burst_wait = BLASTER_ROUND_GAP_FRAMES
            self.muzzle = blaster_art.MUZZLE_FRAMES
            if self.fireball_cooldown == 0:
                self.fireball_cooldown = self.fireball_cooldown_max     # the spent charge starts back
            fireball = Fireball(self.world_x + 20 * self.aim, self.y - self.height//2, self.aim, True, speed_mult)
            fireball.stun, fireball.owner = self.fireball_stun, self
            self.fireballs.append(fireball)
            sound.play('shoot')
        if self.fireball_cooldown > 0:
            self.fireball_cooldown -= 1
            if self.fireball_cooldown == 0:             # a charge back, one at a time
                self.charges = min(self.charges_max, self.charges + 1)
                if self.charges < self.charges_max:
                    self.fireball_cooldown = self.fireball_cooldown_max
        for fb in self.fireballs[:]:
            fb.update()
            if not fb.active: self.fireballs.remove(fb)

        # Physics — sub-step collision to prevent tunneling at high speed
        if self.aero_dash and self.dash_timer > 0 and not self.on_ground:
            self.vy = 0.0   # Aero Dash: a dash in mid-air holds its height, across a pit
        else:
            self.vy += GRAVITY - self.jet_thrust()
        # Break movement into sub-steps so we never move more than MAX_STEP pixels
        # per step. This prevents the player from phasing through platform edges.
        MAX_STEP = 4.0
        total_dx = self.vx
        total_dy = self.vy
        steps = max(1, int(max(abs(total_dx), abs(total_dy)) / MAX_STEP) + 1)
        step_dx = total_dx / steps
        step_dy = total_dy / steps

        # Collision
        was_on_ground = self.on_ground
        self.on_ground = False

        for _step in range(steps):
            self.world_x += step_dx
            self.y += step_dy

            pr = self.get_rect()
            for plat in platforms:
                plr = plat.get_rect()
                if pr.colliderect(plr):
                    # Calculate overlap on each axis
                    overlap_left = pr.right - plr.left
                    overlap_right = plr.right - pr.left
                    overlap_top = pr.bottom - plr.top
                    overlap_bottom = plr.bottom - pr.top

                    # Find the smallest overlap to determine push direction
                    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)

                    if min_overlap == overlap_top and self.vy >= 0:
                        # Landing on top
                        self.y = plr.top; self.vy = 0; self.on_ground = True
                        step_dy = 0  # Stop vertical movement for remaining steps
                    elif min_overlap == overlap_bottom and self.vy < 0:
                        # Hitting head on bottom
                        self.y = plr.bottom + self.height; self.vy = 0
                        step_dy = 0
                    elif min_overlap == overlap_left and self.vx > 0:
                        # Running into left side of platform
                        self.world_x = plr.left - self.width // 2; self.vx = 0
                        step_dx = 0  # Stop horizontal movement for remaining steps
                    elif min_overlap == overlap_right and self.vx < 0:
                        # Running into right side of platform
                        self.world_x = plr.right + self.width // 2; self.vx = 0
                        step_dx = 0

                    # Refresh rect after correction
                    pr = self.get_rect()

        # Standing still, but not reported as standing on anything.  get_rect truncates
        # y to a whole pixel and a frame of gravity is 0.8 of one, so a resting frame
        # moves the player down without moving its rect: nothing overlaps, on_ground is
        # left False, and the frame after that accumulates enough to land all over
        # again.  The player vibrated a pixel and flipped grounded about fifty times a
        # second, which strobed the sprite between its ground and air poses at thirty --
        # every character design this game has had looked cheap for this reason.
        # Probe a little way down and settle onto whatever is holding it up.
        if not self.on_ground and self.vy >= 0:
            probe = self.get_rect()
            probe.height += GROUND_SNAP
            for plat in platforms:
                plr = plat.get_rect()
                if probe.colliderect(plr) and plr.top >= self.y - 1:
                    self.y = plr.top; self.vy = 0; self.on_ground = True
                    break

        self.top_rise = 0.0 if self.on_ground else min(self.top_rise, self.vy)
        travelled = abs(self.world_x - SPAWN_X - self.distance)
        self.hover_phase += hover_px(travelled) / RUNNER_STRIDE_PX
        self.stride += skins.stride_step(travelled)
        self.distance = self.world_x - SPAWN_X

        if self.on_ground and not was_on_ground and not self.prev_on_ground:
            self.land_squash = 8; sound.play('land')
            particles.emit(self.world_x, self.y, 4, (150,150,180),
                          speed=(1,3), life=(8,15), size=(1,3), angles=(200,340))
        self.prev_on_ground = was_on_ground
        if self.land_squash == 1 and self.on_ground:
            self._pick_up_stride('land')
        if self.land_squash > 0: self.land_squash -= 1

        if self.invincible > 0: self.invincible -= 1
        if self.shield_timer > 0: self.shield_timer -= 1
        if self.magnet_timer > 0: self.magnet_timer -= 1

        if self.dash_timer > 0: self.state = "dash"
        elif not self.on_ground: self.state = "jump" if self.vy < 0 else "fall"
        else: self.state = "run"

    def _pick_up_stride(self, after):
        """A character's legs carry on from the landing or the dash they come out of."""
        if self.character in skins.SKINS[1:]:
            self.stride = skins.resume_frame(self.character, after)

    def _skin_cell(self):
        return skins.skin_cell(self.on_ground, self.vy, self.dash_timer, self.dash_ease, self.land_squash, self.stride,
                               self.top_rise)

    def draw(self, surface, cam_x, game_time, blink=True):
        """*blink* False while the world is held (a countdown): frozen on the blink's
        hidden half, a revived runner was missing for the whole 3-2-1."""
        sx = self.world_x - cam_x
        if -100 < sx < WIDTH + 100:
            # The blink says you were hit; a dash's own invincibility is not a hit, and blinking
            # through it took the droid off the screen for half of every dash
            if blink and self.invincible > 0 and self.dash_timer <= 0 and not self.hunting and self.invincible % 4 < 2:
                self._draw_shots(surface, cam_x, sx)    # the body blinks; its bolts in flight do not
                return
            dw, dh = self.width, self.height
            if self.state == "jump" and self.vy < -5:
                dw = int(self.width * 0.85); dh = int(self.height * 1.12)
            elif self.land_squash > 0:
                s = self.land_squash / 8
                dw = int(self.width * (1 + 0.2 * s)); dh = int(self.height * (1 - 0.15 * s))

            by = self.y - dh
            color = SKIN_COLOURS.get(self.skin_color, NEON_CYAN)
            accent = NEON_PINK
            body_fill = (18, 18, 30)
            if self.shield_timer > 0: color = (100, 200, 255); accent = (180, 230, 255)
            # The power-up's look comes and goes with its speed, eased, not with its timer
            boosted = smoothstep(self.boost)
            if boosted > 0:
                color, accent = hl.mix(color, NEON_YELLOW, boosted), hl.mix(accent, (255, 180, 0), boosted)
            if self.invincible > 0: color = WHITE; accent = NEON_CYAN
            if self.hunting > 0: accent = Player.HUNT_RGB

            cx = int(sx)
            btm = int(self.y)
            gt = game_time
            pulse = abs(math.sin(gt * 3))

            # ─── GROUND SHADOW ───
            # Tight and dark, directly under the bot.  A wide soft smear let it drift
            # free of the road; a small hard one nails it to a spot on the ground.
            if self.on_ground:
                gfx.blit(surface, alpha_ellipse(dw + 10, 7, (0, 0, 0, 55)), (cx - (dw + 10) // 2, btm - 4))
                gfx.blit(surface, alpha_ellipse(dw - 6, 5, (0, 0, 0, 90)), (cx - (dw - 6) // 2, btm - 3))

            # ─── HOVER WASH ───
            # Thrust hitting the road: the droid's half of the gap it is holding open.
            # Live rather than baked, so it keeps breathing while the droid is held
            # still on the countdown.  A character with feet has no thrust to wash the road.
            body = self.character if self.character in skins.SKINS[1:] else None
            if self.on_ground and body is None:
                heat = 0.6 + 0.4 * math.sin(gt * 7)
                # Scaled RGB, not alpha: BLEND_RGB_ADD ignores a surface's alpha, so
                # the brightness has to live in the colour (as launch_beam does).
                def lit(k):
                    return tuple(int(c * k) for c in accent[:3]) + (255,)

                wash = gfx.surface((44, 8), pygame.SRCALPHA)
                gfx.ellipse(wash, lit(0.055 + 0.035 * heat), (0, 0, 44, 8))
                for side in (-11, 8):
                    gfx.ellipse(wash, lit(0.11 + 0.07 * heat), (22 + side - 5, 2, 11, 4))
                gfx.blit(surface, wash, (cx - 22, btm - 5), special_flags=pygame.BLEND_RGB_ADD)

            # ─── DASH AFTERIMAGES ───
            if self.state == "dash":
                for i in range(1, 5):
                    if body:
                        ghost = skins.skin_frame(body, *self._skin_cell(), ghost=max(20, 100 - i * 20))
                        gfx.blit(surface, ghost, (cx - i * 14 - skins.SKIN_AX, btm - skins.SKIN_AY))
                        continue
                    ghost = runner_frame(color, body_fill, accent, 'dash', 0, max(20, 100 - i * 20))
                    gfx.blit(surface, ghost, (cx - i * 14 - RUNNER_AX, btm - RUNNER_AY))

            # ─── JET BOOTS: the hover's thrust, sputtering as the tank runs dry ───
            if self.jet > 0:
                fuel = self.jet_fuel / self.jet_fuel_max if self.jet_fuel_max else 0.0
                low = 1.0 if fuel <= 0 else max(0.0, 1.0 - fuel / JET_LOW)
                jet_flames(surface, cx, btm + 1, smoothstep(self.jet), low, accent, spread=max(5, dw // 4))
            # ─── JET EXHAUST (when falling): the droid's; a character has nothing to fire ───
            elif not self.on_ground and self.vy > 0 and body is None:
                for side in [-1, 1]:
                    jx = cx + side * (dw // 4)
                    jy = btm + 1
                    flicker = VFX_RNG.uniform(0.5, 1.0)
                    jet_h = int(4 + flicker * 6 + abs(self.vy) * 0.3)
                    jet_s = gfx.surface((8, jet_h + 4), pygame.SRCALPHA)
                    for jj in range(jet_h):
                        ja = max(0, int(180 * (1 - jj / jet_h) * flicker))
                        jr = int(3 * (1 - jj / jet_h))
                        if jr > 0:
                            gfx.circle(jet_s, (*accent[:3], ja), (4, jj + 2), jr)
                    gfx.blit(surface, jet_s, (jx - 4, jy))

            # ─── THE DROID: a pre-drawn figure, its pose from what it is doing ───
            # The frame comes from distance travelled in every pose, not just 'run',
            # so the hover keeps breathing through a jump and a dash.
            if body:
                gfx.blit(surface, skins.skin_frame(body, *self._skin_cell()),
                         (cx - skins.SKIN_AX, btm - skins.SKIN_AY))
            else:
                pose = runner_pose(self.on_ground, self.vy, self.dash_timer > 0, self.land_squash > 0)
                frame = int(self.hover_phase) % RUNNER_FRAMES
                gfx.blit(surface, runner_frame(color, body_fill, accent, pose, frame), (cx - RUNNER_AX, btm - RUNNER_AY))
                # a live glow on the visor's eye, pulsing: the core's one focal feature,
                # kept alive between the baked frames
                hx, hy = runner_joints(pose, frame).eye
                gfx.blit(surface, glow_circle(16, 6, (*accent[:3], int(40 + pulse * 40) // 10 * 10)),
                         (cx + int(hx) - 8, btm + int(hy) - 8))

            # ─── THE HUNT: a Reversal's aura, thinning as its time runs out ───
            if self.hunting > 0:
                left = min(1.0, self.hunting / 90)
                rad = int(max(dw, dh) * 0.72)
                hs = gfx.surface((rad * 2 + 12, rad * 2 + 12), pygame.SRCALPHA)
                hc = rad + 6
                beat = abs(math.sin(gt * 6))
                r, g, b = Player.HUNT_RGB
                gfx.circle(hs, (r, g, b, int((26 + 20 * beat) * left)), (hc, hc), rad)
                gfx.circle(hs, (r, g, b, int((120 + 90 * beat) * left)), (hc, hc), rad, 3)
                gfx.circle(hs, (255, 255, 255, int(90 * left)), (hc, hc), rad - 5, 1)
                gfx.blit(surface, hs, (cx - hc, btm - dh // 2 - hc))

            # ─── SHIELD BUBBLE ───
            if self.shield_timer > 0:
                rad = int(max(dw, dh) * 0.8)
                ss = gfx.surface((rad * 2 + 10, rad * 2 + 10), pygame.SRCALPHA)
                sc = rad + 5
                p = abs(math.sin(gt * 3))
                gfx.circle(ss, (100, 200, 255, int(20 + p * 15)), (sc, sc), rad)
                gfx.circle(ss, (180, 240, 255, int(40 + p * 25)), (sc, sc), rad, 2)
                for a_i in range(6):
                    a1 = math.radians(a_i * 60 + gt * 40)
                    a2 = math.radians((a_i + 1) * 60 + gt * 40)
                    x1 = int(sc + math.cos(a1) * rad * 0.85)
                    y1 = int(sc + math.sin(a1) * rad * 0.85)
                    x2 = int(sc + math.cos(a2) * rad * 0.85)
                    y2 = int(sc + math.sin(a2) * rad * 0.85)
                    gfx.line(ss, (150, 220, 255, int(40 + p * 30)), (x1, y1), (x2, y2), 1)
                gfx.blit(surface, ss, (int(sx - rad - 5), int(by + dh // 2 - rad - 5)))

            # ─── SPEED BOOST LINES ───
            if boosted > 0:
                for _ in range(4):
                    # Visual stream: drawing must never move the world's RNG.
                    lx = cx - VFX_RNG.randint(15, 40)
                    ly = int(by + VFX_RNG.randint(5, dh - 5))
                    ll = VFX_RNG.randint(8, 22)
                    la = int(VFX_RNG.randint(100, 200) * boosted)
                    line_s = gfx.surface((ll, 2), pygame.SRCALPHA)
                    line_s.fill((*NEON_YELLOW[:3], la))
                    gfx.blit(surface, line_s, (lx - ll, ly))

        self._draw_shots(surface, cam_x, sx)

    def _draw_shots(self, surface, cam_x, sx):
        """The blaster's bolts in flight, and the flash on the droid as one leaves."""
        for fb in self.fireballs:
            fb.draw(surface, cam_x)
        if self.muzzle > 0 and -100 < sx < WIDTH + 100:
            u = 1 - self.muzzle / blaster_art.MUZZLE_FRAMES
            blaster_art.muzzle(surface, sx + 20 * self.aim, self.y - self.height // 2, self.aim, u,
                               skin=self.blaster_skin)


# ============================================================================
# CHASE CONTROL — observation, action space and the scripted baseline policy
# ============================================================================

@dataclass
class ChaseObs:
    """What the chaser can see when it decides what to do.

    Every policy — scripted or learned — receives exactly this and nothing
    more.  Keeping the observation shared is what makes the comparison in the
    evaluation honest: a baseline that could peek at extra state, or a learner
    that could, would not be measuring the same thing.

    ``closure`` is expressed in the player's reference frame: the gap change
    per unit of player movement, rather than raw pixels per frame.  Raw pixel
    closure is dominated by the world's auto-scroll, which the chaser does not
    control, so it says very little about how well the chaser is doing.
    """

    dx: float             # player.world_x - enemy.world_x (signed; >0 = player ahead)
    dy: float             # player.y - enemy.y (negative = player is above)
    dist: float           # abs(dx)
    closure: float        # gap closed per unit of player movement (+ = gaining)
    player_speed: float   # the player's current scroll speed
    ground_ahead: bool    # solid ground in the direction of the player
    barrier_ahead: bool   # a barrier obstacle within stopping distance
    on_ground: bool
    ability_ready: bool   # an ability could be triggered this frame
    grace: float          # 1.0 at spawn, 0.0 once the opening grace expires

    # --- continuous detail, for policies that can use it ------------------
    # A table has to bucket everything, so the fields above are all a tabular
    # agent can act on.  These carry the same situation at full resolution:
    # velocities instead of a closure bucket, distances instead of a flag,
    # cooldowns instead of "ready or not".  Defaults keep every existing
    # caller and test working, and keep the tabular agent's input identical
    # so that comparing the two measures the method rather than the features.
    enemy_vx: float = 0.0
    enemy_vy: float = 0.0
    player_vx: float = 0.0
    player_vy: float = 0.0
    ground_ahead_near: bool = False   # raycast at ~1 body width
    ground_ahead_far: bool = False    # raycast at ~3 body widths
    barrier_distance: float = 1e4     # px to the next barrier ahead; large if none
    ability_cooldown: float = 0.0     # frames until an ability may fire again
    ability_active: bool = False
    stunned: float = 0.0              # frames of stun remaining
    player_health_frac: float = 1.0
    player_shielded: bool = False
    player_invincible: bool = False
    player_dashing: bool = False
    player_on_ground: bool = False    # standing on something, not mid-jump


class ChaseController:
    """Decides what the chaser does.

    The chaser applies the returned action directly and nothing downstream
    overwrites it.  That rule is the whole point: previously the learned action
    was a multiplier on a rule-based chase whose result was then reassigned by
    catch-up logic, so the policy had no effect whenever it mattered most.
    """

    def act(self, obs):
        """Return an index into ``ChaserEnemy.ACTIONS``."""
        raise NotImplementedError

    def reset(self):
        """Called when a new run starts."""


class ScriptedChaser(ChaseController):
    """Hand-written pursuit rules expressed in the shared action space.

    This is what the game ships with, and the baseline a learned policy has to
    beat.  It gets no privileged controls and no extra observations — the same
    six actions, the same ``ChaseObs``.  If learning cannot beat this, that is
    a real result and worth reporting rather than hiding.
    """

    def __init__(self, catchup_distance=200.0, ability_range=420.0, climb_threshold=-40.0):
        self.catchup_distance = catchup_distance
        self.ability_range = ability_range
        self.climb_threshold = climb_threshold
        self.sprinting = False

    def reset(self):
        self.sprinting = False

    def act(self, obs):
        A = ChaserEnemy.ACTIONS
        # Trailing badly: close the gap.  Two thresholds, not one: with a single line a
        # gap sitting on it switched sprint and run every decision, every four frames.
        # It starts where it always did -- any later and the opening gap is off screen --
        # and once going it stays on the pace: the sprint eases itself down as it closes
        # (ChaserEnemy.apply_action), so it settles behind a runner rather than surging
        # past where it should be, dropping to a run, falling back and surging again.
        gap = self.catchup_distance + 200 * obs.grace
        if self.sprinting:
            self.sprinting = obs.dist > gap - PHANTOM_SPRINT_HYSTERESIS
        else:
            self.sprinting = obs.dist > gap
        if obs.dist > gap:
            return A.index('sprint')
        # The runner is standing on something above, within a jump: go up after them.
        # Not when they are only in the air -- it hopped in step with every jump they made
        # on the flat -- and not to a rooftop it cannot reach: it does not fly, so it runs
        # the street beneath them and is there when they come down.
        if (obs.on_ground and obs.player_on_ground
                and -ChaserEnemy.JUMP_REACH < obs.dy < self.climb_threshold):
            return A.index('jump')
        # In range with an ability off cooldown: use it.
        if obs.ability_ready and obs.dist < self.ability_range:
            return A.index('ability')
        # A barrier is about to be run into: jump it rather than grind on it -- unless the
        # player is this side of it.  Jumping then sailed over them onto the wall's top, and
        # with the runner pinned against it that was out of reach for as long as they stayed.
        if obs.barrier_ahead and obs.on_ground and obs.dist >= obs.barrier_distance:
            return A.index('jump')
        return A.index('sprint' if self.sprinting else 'advance')


# ============================================================================
# ENEMY — Single persistent chaser with special abilities
# ============================================================================

class ChaserEnemy:
    # Abilities cycle in a fixed, predictable order
    ABILITY_CYCLE = ['stealth', 'rage', 'phase_shift']

    # The chaser's controls.  Every one of these does something distinct and
    # observable — the previous set had two actions ('chase', 'use_ability')
    # that changed nothing at all, so two fifths of the policy was inert.
    ACTIONS = ('advance', 'sprint', 'hold', 'retreat', 'jump', 'ability')

    # Sprint has to be able to *recover* a gap, not merely shrink it slowly.
    # During the 15s opening grace the chaser runs at 55% speed while the player
    # moves at ~5.5px/frame, so the gap reaches ~900px before grace ends.  At
    # 2.2x the chaser regained only ~1px/frame and stayed off screen until t=30s
    # — the old catch-up ladder (which reached 5x) had been hiding that.  A
    # sweep over seeds 0-4 with a player holding forward:
    #
    #     2.2x -> on screen 63% of frames, mean gap 303px, worst seed 36%
    #     3.0x -> on screen  100%,         mean gap 169px
    #     5.0x -> on screen  100%,         mean gap 154px
    #
    # Above ~3.0x the binding constraint stops being speed, so 3.0 is the knee:
    # the lowest value that keeps the chase visible, which leaves sprinting a
    # real cost (barriers) rather than a free win.
    SPRINT_MULT = 3.0
    RETREAT_MULT = 0.8

    # A standing jump reaches jump_power**2 / (2 * GRAVITY) = 14**2/1.6 =
    # ~122px.  Hop a step up to this height on contact; above it the jump
    # would not clear anyway, so the chaser is genuinely walled in and the
    # policy has to route around.
    CLIMB_REACH = 100.0
    # How far above it a runner can stand and still be jumped up to: a jump's height
    # (jump_power**2 / 2g, ~122px), less the margin its feet need to clear the edge.
    JUMP_REACH = 14 ** 2 / (2 * GRAVITY) * 0.9

    # Frames a chosen action is held for.  At 60fps a fresh decision every
    # frame gives a discount horizon of 1/(1-gamma) decisions — with gamma=0.9
    # that was 10 frames, about 0.17s, shorter than anything in this game.
    # Holding an action for several frames buys real horizon without pushing
    # gamma to 0.999, and stops 'jump' being resampled 60 times a second.
    ACTION_REPEAT = 4

    def __init__(self, x, y, difficulty=0, eid=0, controller=None, auto_traverse=True):
        self.world_x = float(x); self.y = float(y)
        self.vx = 0.0; self.vy = 0.0
        self.width = 40; self.height = 45
        self.difficulty = difficulty; self.eid = eid
        self.base_speed = PHANTOM_BASE_SPEED
        self.speed = self.base_speed
        self.jump_power = -14; self.on_ground = False
        self.stunned = 0; self.active = True
        self.can_shoot = False
        self.fireball_cooldown = 0; self.fireballs = []
        self.attack_cooldown = 0
        # Ability system — deterministic cycle
        self.current_ability = None
        self.ability_timer = 0
        self.ability_cooldown = 0
        self.stealth_alpha = 255  # For stealth fade
        self.rage_active = False
        self.phase_shift_active = False
        self.erupt_x = 0.0              # where a Phase Shift comes up: a place in the street...
        self.erupt_y = float(GROUND_Y)  # ...and the street's top there
        self._rift_from = None          # how far the rift had to run when it went under, and in how long
        self._rift_frames = 1
        self.rift_path = []             # where the rift has run, a point a frame: drawn as its trail
        self.seized = False             # caught as its eruption came up: the hit lands as it tops out
        self._rift_trail = deque()      # where the runner has been, its last frames: their pace sets the mark's lead
        self.phase_event = None         # 'mark', 'erupt', 'caught' or 'dodged', for the sim to pass on
        self.shield_blasted = False     # a catch just went off on the runner's shield, for the sim
        self.blast_event = None         # what a runner's shot just did: 'counter', 'point_blank' or 'flinch'
        self.blast_kind = None          # what the blaster shot that began this stun was: 'counter', 'point_blank', 'flinch'...
        self.blast_stack = 0            # ...and how many shots are stacked in the stun it is in now
        self.blast_hold = 0             # the stun as the last of them left it, for the ring that counts it down
        self.blast_fx = (None, 0)       # the impact the last shot left: (kind, frames to go)
        self.blast_skin = None          # ...drawn in the blaster skin of the runner who fired it
        self.ability_announce = ""; self.announce_timer = 0
        # Cycle-based activation: fixed interval, cycles through abilities in order
        self.ability_cycle_index = 0  # Index into the cycle
        self.ability_cycle_timer = 0  # Counts up each frame
        self.ability_cycle_interval = PHANTOM_ABILITY_INTERVAL  # decreases with difficulty
        self.ability_requested = False  # raised by the 'ability' action
        self.ability_started = None     # the ability that fired this frame, for SimCore's sound cue
        self.telegraph = None           # the ability it is winding up to, if any
        self.telegraph_timer = 0
        # A person's Phantom's own moves (PhantomPad): the pounce, the air jump, tricks chosen
        self.pounce_tell = 0            # frames of the crouch before a pounce
        self.pouncing = 0               # frames of the lunge left
        self.pounce_cooldown = 0
        self.air_jumps = 0
        # ...and its Eye (screen x, y), its Dread, and what it has cast that is still in its tell
        self.eye = [WIDTH * 0.6, GROUND_Y - 40.0]
        self.dread = float(VERSUS_DREAD_START)
        self.haunts = []                # {'kind': 'wall' | 'strike' | 'blink', 'x', 'y', 'frames'}
        self.blink_cooldown = 0
        self.tell_started = None        # the wind-up that began this frame, for the sound cue
        self.shot_charge = 0            # frames until a charging shot leaves; 0: not charging
        self.shot_charge_started = False    # ...it began this frame, for the sound cue
        self.shot_landed = False        # a shot hit the runner this frame, for the sim's feedback
        self.grace = 1.0
        # A newcomer's Rookie (ease_for_newcomer): how much it eases off, 0-1, and the share of
        # its shots it still takes
        self.newcomer = 0.0
        self.shot_share = 1.0
        # the player's difficulty (DIFFICULTY): shares of its pace, its time between tricks, its shots
        self.pace_scale = self.trick_scale = self.shot_scale = self.catchup_scale = 1.0
        self.tell_frames = PHANTOM_TELL_FRAMES      # ...how long its tricks wind up for
        self.chain_chance = 0.0         # ...and the chance a trick that runs its course is followed by the next
        self.chain_wait = 0             # frames until a chained trick begins its wind-up...
        self.chain_next = None          # ...and which trick it is
        self._chaining = False          # the wind-up running is a chained trick's
        self.chained = False            # the trick running is the second of a chain: none follows it
        self.chains = 0
        self.stun_scale = 1.0           # ...and the share of a stun it serves
        self.dodge_chance = 0.0         # ...and the chance it hops a bolt fired at it
        self.dodge_bolt = None          # the bolt it means to hop
        self.dodge_cooldown = 0         # frames until it can dodge again
        self.dodging = 0                # frames left drawn dodging...
        self.dodge_from = None          # ...with an afterimage where it left the ground
        self.dodges = self.dodge_reads = 0
        self.leashed = 0                # frames it was carried along out of sight
        self.getup = 0                  # frames left getting up after a stun: slower, stumbling
        self._held = 0                  # frames the stun that holds it has run
        self._given = False             # ...and whether it was given it (stun()), not a catch's own stagger
        self.fatigue = 0                # frames left in which a new stun is RESISTED
        self.resisted = False           # a stun was resisted since the step last said so
        self.resisted_count = 0
        self.surge = 0.0                # times its own sprint it is going: streaks above PHANTOM_STREAK_SURGE
        self.unseen = 0                 # frames it has been out of sight behind the screen (SimCore)
        # A trap sprung on it: frames left JAMMED (no tricks at all), and EXPOSED (the runner's
        # next dash into it is a perfect one) until that dash is spent or the jam runs out
        self.jammed = 0
        self.exposed = False

        # --- control ------------------------------------------------------
        # Whoever is driving.  Defaults to the scripted rules so the game plays
        # the same with no policy file present; training injects its own.
        self.controller = controller if controller is not None else ScriptedChaser()
        self.sprint_mult = self.SPRINT_MULT
        self.pace_near, self.pace_ramp = PHANTOM_PACE_NEAR, PHANTOM_PACE_RAMP   # where its sprint eases
        self._runner_untouchable = False    # invincible after a hit: nothing to close in for
        self.catch_stun = CATCH_STUN_FRAMES
        self.knockback = 0.0            # px still to be thrown back by a catch's blast
        # A runner's Reversal (SimCore._reverse): frames left in flight from them, how far ahead
        # of the hunter it is and how far a strike has still to knock it, where in its bob it
        # is, the footing it last stood on, and frames until it can be struck again
        self.fleeing = 0
        self.hunter = None
        self.flee_lead = 0.0
        self.flee_push = 0.0
        self.flee_floor = float(y)
        # Drawn only: where it was before the sim moved it at a stroke (thrown out ahead, banished,
        # slipped back), as [dx, dy, frames left, frames, arc].  It is drawn flying from there.
        self.glide = None
        self.struck = 0
        self._hunter_x = 0.0
        self.action_repeat = self.ACTION_REPEAT
        self.auto_traverse = auto_traverse
        self.current_action = 'advance'
        self.target_vx = 0.0            # the speed it wants; vx is steered toward it
        self.facing = 1                 # which way it looks: turns only once the player is clear
        self._stood_on = None           # the top it landed on last frame, if it is standing on one
        self._pending_action = self.ACTIONS.index('advance')
        self._decision_timer = 0
        self._last_dx = 0.0
        self._last_dy = 0.0
        self._runner_vx = 0.0           # how fast the runner is going, px a frame, as it saw them go
        self._runner_x = None
        self._prev_dist = None
        self._prev_player_x = None

        # --- cumulative event counters -------------------------------------
        # Monotonic, never cleared by the enemy.  The Hunter's trainer diffs
        # them across a step to build its reward, which keeps reward shaping
        # out of the game code entirely.
        self.contact_count = 0
        self.stun_count = 0
        self.launches = 0               # pads it has been thrown up by
        self.pad_fired = None           # ...the one this frame, for the sim's sound and sparks

    def get_dist(self, player):
        dx = player.world_x - self.world_x
        dy = player.y - self.y
        return math.hypot(dx, dy), dx, dy

    # ---- sensing ---------------------------------------------------------

    def _ground_at(self, x, platforms, tol=30):
        """Is there a platform top to stand on near *x*, at roughly our height?"""
        for p in platforms:
            pr = p.get_rect()
            if pr.left < x < pr.right and abs(pr.top - self.y) < tol:
                return True
        return False

    def _barrier_ahead(self, obstacles, toward, reach=90.0):
        """Is a barrier within stopping distance in the direction of travel?

        The old reward charged -2 for hitting a barrier while the state vector
        carried no terrain feature at all, so the penalty was unattributable:
        the agent could not tell which situations caused it and could only
        absorb it as noise.  Anything the reward responds to has to be visible
        here, or it is variance rather than signal.
        """
        if not obstacles:
            return False
        if toward >= 0:
            lo, hi = self.world_x, self.world_x + reach
        else:
            lo, hi = self.world_x - reach, self.world_x
        for obs in obstacles:
            if not obs.active or obs.otype != 'barrier' or obs.breakable:
                continue
            r = obs.get_rect()
            if r.right > lo and r.left < hi and abs(r.bottom - self.y) < 120:
                return True
        return False

    def _barrier_distance(self, obstacles, toward, horizon=600.0):
        """Distance to the next barrier in the direction of travel.

        The boolean ``barrier_ahead`` is all a bucketed state can carry, but a
        policy with real-valued inputs can act on *how far* — braking early
        versus jumping late are different decisions.  Returns ``horizon`` when
        nothing is in range, so the value stays bounded and comparable.
        """
        if not obstacles:
            return horizon
        best = horizon
        for obs in obstacles:
            if not obs.active or obs.otype != 'barrier' or obs.breakable:
                continue
            r = obs.get_rect()
            if abs(r.bottom - self.y) >= 120:
                continue
            gap = (r.left - self.world_x) if toward >= 0 else (self.world_x - r.right)
            if 0.0 <= gap < best:
                best = gap
        return best

    def ability_ready(self):
        """Could an ability be triggered right now?"""
        return (self.ability_cooldown <= 0 and self.stunned <= 0 and self.jammed <= 0
                and self.current_ability is None
                and self.ability_cycle_timer >= self.ability_cycle_interval)

    def observe(self, player, platforms, obstacles=None, grace=0.0):
        """Build the observation handed to the controller."""
        _, dx, dy = self.get_dist(player)
        dist = abs(dx)
        toward = 1.0 if dx >= 0 else -1.0
        # Closure in the player's reference frame: how much of the gap we closed
        # per unit of ground the player actually covered.  0 means keeping pace,
        # +1 would mean closing the gap as fast as the player is running away.
        # Normalising by the player's own displacement is what removes the world
        # auto-scroll from the signal; raw pixels-per-frame is mostly scroll.
        if self._prev_dist is None or self._prev_player_x is None:
            closure = 0.0
        else:
            moved = abs(float(player.world_x) - self._prev_player_x)
            closure = (self._prev_dist - dist) / max(moved, 1e-6)
        return ChaseObs(
            dx=dx, dy=dy, dist=dist, closure=closure,
            player_speed=float(player.scroll_speed),
            ground_ahead=self._ground_at(self.world_x + 60.0 * toward, platforms),
            barrier_ahead=self._barrier_ahead(obstacles, toward),
            on_ground=self.on_ground,
            ability_ready=self.ability_ready(),
            grace=grace,

            enemy_vx=float(self.vx), enemy_vy=float(self.vy),
            player_vx=float(player.vx), player_vy=float(player.vy),
            ground_ahead_near=self._ground_at(self.world_x + 40.0 * toward, platforms),
            ground_ahead_far=self._ground_at(self.world_x + 120.0 * toward, platforms),
            barrier_distance=self._barrier_distance(obstacles, toward),
            ability_cooldown=float(self.ability_cooldown),
            ability_active=self.current_ability is not None,
            stunned=float(self.stunned),
            player_health_frac=(float(player.health) / player.max_health
                                if player.max_health else 0.0),
            player_shielded=player.shield_timer > 0,
            player_invincible=player.invincible > 0,
            player_dashing=player.dash_timer > 0,
            player_on_ground=bool(player.on_ground),
        )

    # ---- acting ----------------------------------------------------------

    def apply_action(self, action_idx):
        """Turn an action index into movement and ability intent.

        This is the only place the chaser's horizontal intent is set, and
        nothing after it may reassign it.  The intent is ``target_vx``: the body
        steers ``vx`` toward it (``_steer``), as a runner's legs do.  The catch-up ladder that used to
        follow it overwrote the chosen action outright whenever the player got
        more than ~200px ahead — which, since the chaser is slower than the
        world scroll, was most of the time.  Staying on screen is now the
        policy's problem, shaped through reward, not a post-hoc correction.
        """
        name = self.ACTIONS[action_idx]
        self.current_action = name
        self._apply(name)
        if self.getup > 0:                  # getting up: slower, easing back to its pace
            self.target_vx *= self._getup_pace()

    def _apply(self, name):
        # How hard to go at the player: less the nearer it is to on top of them, down to
        # nothing.  Full speed one way or the other turned it round every frame and it
        # shivered.  On their level the easing is short enough to sit inside the catch
        # range -- easing off sooner would be easing off the catch -- and it only shows
        # once it cannot catch them, when it shadows them instead of running through.
        arrive = PHANTOM_ARRIVE if self._last_dy < -PHANTOM_OVERHEAD else PHANTOM_ARRIVE_LEVEL
        reach = abs(self._last_dx) - PHANTOM_DEADZONE
        toward = math.copysign(min(1.0, max(0.0, reach / arrive)), self._last_dx)

        if name == 'advance':
            self.target_vx = self._arrive(toward * self.speed)
        elif name == 'sprint':
            # Flat out from far back, easing toward a run as it closes, so behind a
            # steady runner it settles where its speed matches theirs.  A sprint that
            # was all or nothing surged 100px past that and fell back, every 2s: the
            # chase swung forward and back like a yo-yo.
            near, ramp = ((self.pace_near, self.pace_ramp) if not self._runner_untouchable
                          else (PHANTOM_PACE_NEAR, PHANTOM_PACE_RAMP))
            pace = (abs(self._last_dx) - near) / ramp
            boost = 1 + (self.sprint_mult - 1) * min(1.0, max(0.0, pace))
            self.target_vx = self._arrive(toward * self.speed * boost * self._catch_up())
        elif name == 'hold':
            self.target_vx = 0.0
        elif name == 'retreat':
            self.target_vx = -self.facing * self.speed * self.RETREAT_MULT
        elif name == 'jump':
            self.target_vx = toward * self.speed
            if self.on_ground:
                self.vy = self.jump_power
                self.on_ground = False
        elif name == 'ability':
            self.target_vx = toward * self.speed
            self.ability_requested = True

    def _catch_up(self):
        """How many times its sprint it makes off the screen behind the runner (1 on it): the
        chase is what is seen, so ground lost out of sight is made up fast.  Not in a rage,
        which is its own pace, and not on a newcomer."""
        if self.rage_active or self.getup > 0:
            return 1.0
        off = min(1.0, max(0.0, (self._last_dx - SPAWN_X) / PHANTOM_CATCHUP_RAMP))
        return 1.0 + (PHANTOM_CATCHUP_MULT - 1.0) * self.catchup_scale * (1.0 - self.newcomer) * off

    def pounce_ready(self):
        return self.pounce_cooldown <= 0 and not self.pounce_tell and not self.pouncing

    def blink_ready(self):
        return self.blink_cooldown <= 0 and not any(h['kind'] == 'blink' for h in self.haunts)

    def _fly(self, pad):
        """A person's turn at the Phantom (PhantomPad): on at its pace, back with HOLDBACK, flat
        out with DASH held, a pounce on a tap of it, a jump and one more in the air.  (Its Eye and
        what is cast there are the run's: SimCore._haunt.)  It faces where it is going, not the runner."""
        self.current_action = 'pilot'
        steer = -1 if pad.back else 1
        self.facing = steer
        if self.on_ground:
            self.air_jumps = VERSUS_PHANTOM_AIR_JUMPS
        if pad.pounce and self.pounce_ready() and not self.jammed:
            self.pounce_tell = VERSUS_POUNCE_TELL_FRAMES
        if self.pounce_tell:                # crouched: the tell
            self.pounce_tell -= 1
            self.target_vx = steer * self.speed * 0.3
            if not self.pounce_tell:
                self.pouncing = VERSUS_POUNCE_FRAMES
                if self.on_ground:
                    self.vy, self.on_ground = VERSUS_POUNCE_HOP, False
            self._pilot_jump(pad)
            return
        if self.pouncing:                   # the lunge: flat out, past what steering allows
            self.pouncing -= 1
            self.vx = self.target_vx = self.facing * self.speed * VERSUS_POUNCE_MULT
            if not self.pouncing:
                self.pounce_cooldown = int(VERSUS_POUNCE_COOLDOWN_S * FPS)
            self._pilot_jump(pad)
            return
        if not pad.sprint:
            self.sprint_dry = False     # run dry, it sprints again once DASH is let go
        sprinting = pad.sprint and steer > 0 and self.sprint_fuel > 0 and not self.sprint_dry
        if sprinting:                   # on a tank: held for good it caught everyone in seconds
            self.sprint_fuel -= 1
            self.sprint_dry = self.sprint_fuel <= 0
        else:
            self.sprint_fuel = min(VERSUS_SPRINT_S * FPS, self.sprint_fuel + VERSUS_SPRINT_S / VERSUS_SPRINT_RECHARGE_S)
        pace = self.RETREAT_MULT if steer < 0 else (self.sprint_mult if sprinting else 1.0)
        self.target_vx = steer * self.speed * pace
        self._pilot_jump(pad)

    def _pilot_jump(self, pad):
        if not pad.jump:
            return
        if self.on_ground:
            self.vy = self.jump_power
            self.on_ground = False
        elif self.air_jumps > 0:
            self.air_jumps -= 1
            self.vy = self.jump_power * 0.85

    def _arrive(self, want):
        """With the runner overhead, out of its reach, no faster than it can still brake to.

        Up on the high road they cannot be caught, only shadowed, and it sprints the street
        to get beneath them.  It eased off only in the last 48px, but from 24px a frame it
        takes ~360px to shed that: it ran past them, turned, and came back, a swing back and
        forth under them.  So it closes no faster than it could still slow to their pace by
        the time it is level with a point a little behind them (v^2 = 2 * brake * distance):
        PHANTOM_SHADOW back, so a runner who lands up there and slows is not overrun either.
        On their level it is meant to run into them, and this leaves that alone.
        """
        if self._last_dy >= -PHANTOM_OVERHEAD or want == 0:
            return want
        side = math.copysign(1.0, self._last_dx)
        dist = abs(self._last_dx)
        pace = self._runner_vx * side                # how fast they are getting away from it
        if dist <= PHANTOM_SHADOW:
            limit = max(0.0, pace) * dist / PHANTOM_SHADOW
        else:
            limit = max(0.0, pace) + math.sqrt(2 * PHANTOM_BRAKE * (dist - PHANTOM_SHADOW))
        return math.copysign(min(abs(want), limit), want) if want * side > 0 else want

    def _steer(self):
        """Bring vx toward what it wants, at the rate a body can: push off, dig in."""
        want = self.target_vx
        speeding_up = want * self.vx >= 0 and abs(want) > abs(self.vx)
        rate = PHANTOM_ACCEL if speeding_up else PHANTOM_BRAKE
        self.vx += max(-rate, min(rate, want - self.vx))

    def _traverse_terrain(self, platforms, player=None):
        """Body-level gap clearing: jump a pit we are about to walk into.

        This is locomotion, not a second opinion about where to go — it never
        changes the direction or speed the policy chose, only whether we are
        airborne while doing it.  Pass ``auto_traverse=False`` to hand pit
        avoidance to the policy as well; that is a worthwhile ablation, but it
        makes early exploration much harder.
        """
        if not self.on_ground or abs(self.vx) <= 1:
            return
        # The runner is below it: the edge of what it stands on is the way down, not a pit.
        # Stepping off a ledge over a runner pinned against a wall (_step_off), it jumped
        # the "gap" at the ledge's end, landed back on the ledge and did it again, for as
        # long as they stood there -- which was safe for good, until the Cyber Gun came.
        if player is not None and player.y - self.y > PHANTOM_OVERHEAD and self.y < GROUND_Y:
            return
        probe = self.world_x + (50 if self.vx > 0 else -50)
        if not self._ground_at(probe, platforms, tol=20):
            self.vy = self.jump_power * 0.85
            self.on_ground = False

    def _step_off(self, player):
        """Stood on something straight over the player, come down off its nearer end.

        Locomotion again, like the climb.  With the runner directly beneath, the deadzone
        meant for a player overhead read them as "there", and it stood on a wall over their
        head, out of reach, for as long as they stayed under it.
        """
        support = self._stood_on
        if support is None or not self.on_ground or player.y - self.y <= PHANTOM_OVERHEAD:
            return
        if abs(player.world_x - self.world_x) >= (self.width + player.width) / 2:
            return
        left, right = support.left - self.width / 2 - 2, support.right + self.width / 2 + 2
        end = left if self.world_x - left < right - self.world_x else right
        self.target_vx = math.copysign(self.speed, end - self.world_x)

    def _activate_ability(self, difficulty, allow_activation=True, player=None):
        """Fire an ability when the policy asks for one and the cooldown allows.

        The cycle timer still ticks every frame and still gates how often an
        ability may be used, but which frame it actually fires on is now the
        policy's decision rather than the timer's.  The master ABILITY_CYCLE
        list is walked in order; abilities not yet unlocked at the current
        difficulty are skipped.
        """
        # The interval is now a floor on how often an ability *can* fire, not a
        # schedule that fires them on the policy's behalf.  Triggering is an
        # action: previously 'use_ability' was in the action list but did
        # nothing, because abilities came out on a timer regardless.
        self.ability_cycle_interval = max(PHANTOM_ABILITY_INTERVAL_MIN, PHANTOM_ABILITY_INTERVAL
                                          - int(difficulty * PHANTOM_ABILITY_INTERVAL_PER_LEVEL))
        if self.newcomer:
            self.ability_cycle_interval = int(self.ability_cycle_interval
                                              * (1.0 + self.newcomer * (NEWCOMER_ABILITY_MULT - 1.0)))
        if self.trick_scale != 1.0:
            self.ability_cycle_interval = int(self.ability_cycle_interval * self.trick_scale)
        requested = self.ability_requested
        self.ability_requested = False
        if self.pilot is not None:
            self._cool_pilot()
            return
        if self.jammed > 0:
            # Jammed, its clock is held at the start, so nothing fires the moment the jam ends
            self.ability_cycle_timer = 0
            return
        self.ability_cycle_timer += 1
        if self.chain_wait > 0:
            self._chain_tick()
            return

        # Can't fire during grace period, and an echo never does
        if not allow_activation or self.is_echo:
            return
        # Can't fire during cooldown, stun, or while an ability is active
        if self.ability_cooldown > 0 or self.stunned > 0 or self.current_ability is not None:
            return
        if self.ability_cycle_timer < self.ability_cycle_interval:
            return
        if not requested:
            return

        # --- the policy asked and the cooldown allows it ----------------------
        self.ability_cycle_timer = 0
        chosen = self._next_trick(difficulty, player)
        if chosen is None:
            return  # No unlocked ability found (should not happen)

        # It gathers itself first.  The wind-up is the tell: stun it here and the
        # ability never comes out.
        self.telegraph = chosen
        self.telegraph_timer = self.tell_frames
        self.tell_started = chosen

    def _next_trick(self, difficulty, player):
        """The next trick in ABILITY_CYCLE it has at *difficulty*.  Rage waits for the dash, which
        is its answer: at 2.5x it outruns a runner at full speed, and before the dash a first run's
        opening was rage after rage, every hit in it the Phantom's."""
        available = {'stealth'}
        if player is None or player.can_dash:
            available.add('rage')
        if difficulty > PHASE_SHIFT_FROM_LEVEL:
            available.add('phase_shift')
        for _ in range(len(self.ABILITY_CYCLE)):
            candidate = self.ABILITY_CYCLE[self.ability_cycle_index % len(self.ABILITY_CYCLE)]
            self.ability_cycle_index += 1
            if candidate in available:
                return candidate
        return None

    def _chain_tick(self):
        """A frame of the gap before a chained trick: its wind-up begins as the gap ends, the shorter
        tell its difficulty gives and all.  A stun spoils it."""
        if self.stunned > 0 or self.current_ability is not None or self.telegraph is not None:
            self.chain_wait, self.chain_next = 0, None
            return
        self.chain_wait -= 1
        if self.chain_wait:
            return
        if self._last_dx > SPAWN_X:             # out of sight behind the runner: a rage from there was
            self.chain_next = None              # the catch-up's cheat again, and its tell unseen
            return
        self.telegraph, self.telegraph_timer = self.chain_next, self.tell_frames
        self.tell_started, self.chain_next = self.chain_next, None
        self._chaining = True
        self.ability_cycle_timer = 0
        self.chains += 1

    def _spoil_chain(self):
        self.chain_wait, self.chain_next, self._chaining = 0, None, False

    def _cool_pilot(self):
        """A person's Phantom's cooldowns, a frame each."""
        if self.pounce_cooldown > 0:
            self.pounce_cooldown -= 1
        if self.blink_cooldown > 0:
            self.blink_cooldown -= 1

    def _charge_shot(self, cooldown):
        """Begin charging a shot: it leaves PHANTOM_SHOT_TELL_FRAMES from now."""
        self.shot_charge = PHANTOM_SHOT_TELL_FRAMES + 1     # it counts down this frame too
        self.shot_charge_started = True
        self.fireball_cooldown = cooldown + PHANTOM_SHOT_TELL_FRAMES

    def _begin_ability(self, chosen):
        """The ability itself, once the wind-up has run its course."""
        self.current_ability = chosen
        self.ability_started = chosen
        self.chained, self._chaining = self._chaining, False
        if chosen == 'stealth':
            self.ability_timer = STEALTH_FRAMES
            self.ability_announce = "STEALTH MODE!"
        elif chosen == 'rage':
            self.ability_timer = RAGE_FRAMES
            self.rage_active = True
            self.ability_announce = "RAGE BURST!"
        elif chosen == 'phase_shift':
            self.ability_timer = PHASE_DIVE_FRAMES + PHASE_MARK_FRAMES + PHASE_ERUPT_FRAMES
            self.phase_shift_active = True
            self._rift_from, self.erupt_y, self.seized = None, float(GROUND_Y), False
            self.ability_announce = "PHASE SHIFT!"
        self.ability_cooldown = PHANTOM_ABILITY_COOLDOWN  # after each ability ends
        self.announce_timer = 90

    def _update_ability(self, player, particles):
        if self.telegraph_timer > 0:
            self.telegraph_timer -= 1
            self.speed = self.base_speed * PHANTOM_TELL_SLOWDOWN
            if self.telegraph_timer <= 0:
                chosen, self.telegraph = self.telegraph, None
                self.speed = self.base_speed
                if chosen is not None:
                    self._begin_ability(chosen)
        if self.ability_timer > 0:
            self.ability_timer -= 1
            if self.current_ability == 'stealth':
                self.stealth_alpha = max(25, int(255 * (1 - 0.85)))  # Nearly invisible
                particles.emit_trail(self.world_x, self.y - self.height//2,
                                    (100, 0, 150), 1, 2)
                # Shoot while in stealth mode -- once its shots have started (can_shoot), like
                # every other shot it fires: this one used to skip that, 11 s into a first run
                d, dx, dy = self.get_dist(player)
                if (self.pilot is None and self.can_shoot and d < STEALTH_SHOT_RANGE and self.fireball_cooldown <= 0
                        and not self.shot_charge
                        and self.rng.random() < STEALTH_SHOT_CHANCE * self.shot_share * self.shot_scale):
                    self._charge_shot(STEALTH_SHOT_COOLDOWN)
            elif self.current_ability == 'rage':
                self.speed = self.base_speed * RAGE_SPEED_MULT
                particles.emit_trail(self.world_x, self.y - self.height//2,
                                    NEON_RED, 2, 4)

            if self.ability_timer <= 0:
                if self.current_ability == 'phase_shift':
                    # Up through its mark and it caught no one: spent, and theirs to run past
                    self.stunned = max(self.stunned, PHASE_SPENT_FRAMES)
                    self.stun_count += 1
                    self.phase_event = 'dodged'
                elif (self.chain_chance > 0 and not self.chained and self.pilot is None and not self.is_echo
                        and self.rng.random() < self.chain_chance * (1.0 - self.newcomer)):
                    # run its course: on HARD, now and then the next one follows hard on its heels
                    self.chain_next = self._next_trick(self.difficulty, player)
                    self.chain_wait = PHANTOM_CHAIN_GAP_FRAMES if self.chain_next else 0
                self._end_ability()
        if self.ability_cooldown > 0: self.ability_cooldown -= 1
        if self.announce_timer > 0: self.announce_timer -= 1

    def _end_ability(self):
        """Whatever ability is running stops: stealth shows it, rage drops back to its pace."""
        self.current_ability = None
        self.ability_timer = 0
        self.stealth_alpha = 255
        self.rage_active = False
        self.phase_shift_active = False
        self.speed = self.base_speed

    def interrupt(self):
        """Whatever it was doing is over: a trick running, one being wound up, a shot charging."""
        self.telegraph, self.telegraph_timer, self.shot_charge = None, 0, 0
        self.tell_started, self.shot_charge_started = None, False
        self.current_ability, self.stealth_alpha = None, 255
        self.rage_active = self.phase_shift_active = False
        self.speed = self.base_speed
        self.announce_timer = 0                         # ...and so is the banner that named it
        self._spoil_chain()
        self.pounce_tell = self.pouncing = 0
        self.haunts = []

    # ---- Phase Shift: under the street, then up through it --------------------------------
    @property
    def buried(self):
        """Under the street in a Phase Shift: nothing touches it, and it catches no one."""
        return self.phase_shift_active and self.ability_timer > PHASE_ERUPT_FRAMES

    @property
    def erupting(self):
        """Coming up through its mark: what is in the column over it is caught."""
        return self.phase_shift_active and 0 < self.ability_timer <= PHASE_ERUPT_FRAMES

    @property
    def marking(self):
        """Stopped under its mark, about to come up: 0 as the mark appears, 1 as it erupts."""
        left = self.ability_timer - PHASE_ERUPT_FRAMES
        return 1.0 - left / PHASE_MARK_FRAMES if self.buried and left <= PHASE_MARK_FRAMES else None

    @property
    def erupt_due(self):
        """Frames until it comes up through its mark, while the mark is showing; else None."""
        return self.ability_timer - PHASE_ERUPT_FRAMES if self.marking is not None else None

    def erupt_rect(self, player=None):
        """What the eruption catches: a column over its mark, wider round *player* if they are on
        the street it comes up through."""
        w = PHASE_ERUPT_STREET_WIDTH if self._on_its_street(player) else PHASE_ERUPT_WIDTH
        return pygame.Rect(int(self.erupt_x) - w // 2, int(self.erupt_y) - PHASE_ERUPT_HEIGHT, w, PHASE_ERUPT_HEIGHT)

    def _on_its_street(self, player):
        return player is not None and player.on_ground and abs(player.y - self.erupt_y) <= 4

    @staticmethod
    def _street_near(x, platforms, obstacles=()):
        """(x, top) of the open street nearest *x* with room for an eruption -- not over a pit,
        and not inside a wall, a bulkhead or spikes: *x* itself if it can be."""
        half = PHASE_ERUPT_STREET_WIDTH // 2
        street = [p.get_rect() for p in platforms if p.height >= 100]
        blocked = [o.get_rect() for o in obstacles or () if o.active]
        for d in range(0, PHASE_STREET_SEARCH_PX + 1, 20):
            for at in (x + d, x - d):
                under = next((r for r in street if r.left + half <= at <= r.right - half), None)
                if under is not None and not any(r.left - half - 8 < at < r.right + half + 8
                                                 and r.bottom > under.top - PHASE_ERUPT_HEIGHT for r in blocked):
                    return at, float(under.top)
        return x, float(GROUND_Y)

    def _ride_rift(self, player, platforms, particles, obstacles=()):
        """One frame of a Phase Shift.  The rift runs to a mark PHASE_MARK_FRAMES of the runner's
        full speed ahead of them, arriving as the dive ends; the mark is a place in the street
        from then on, and it comes up through it."""
        self.vx = self.vy = 0.0
        self.on_ground, self._stood_on = True, None
        left = self.ability_timer - PHASE_MARK_FRAMES - PHASE_ERUPT_FRAMES     # of the dive
        if left >= 0:
            full = player.scroll_speed * FULL_SPEED_MULT
            if self._rift_from is None:
                self._rift_trail = deque(maxlen=PHASE_PACE_FRAMES + 1)
                self.rift_path = []
            self._rift_trail.append(player.world_x)
            pace = full
            # As they are going now, a dash's burst not counted -- unless they are holding back,
            # which is an answer whenever it is begun: held back, they are short of a full-speed mark
            if len(self._rift_trail) > PHASE_PACE_FRAMES and player.holdback <= 0:
                ran = (self._rift_trail[-1] - self._rift_trail[0]) / PHASE_PACE_FRAMES
                pace = max(PHASE_PACE_FLOOR * full, min(full, ran))
            mark = player.world_x + PHASE_MARK_FRAMES * pace
            if self._rift_from is None:
                self._rift_from, self._rift_frames = mark - self.world_x, left + 1
            self.world_x = mark - self._rift_from * left / self._rift_frames
            self.y = self._street_near(self.world_x, platforms)[1]
            self.rift_path.append((self.world_x, self.y))
            if left == 0:
                self.world_x, self.y = self._street_near(self.world_x, platforms, obstacles)
                self.erupt_x, self.erupt_y = self.world_x, self.y
                self.phase_event = 'mark'
            particles.emit_trail(self.world_x, self.y - 2, (0, 150, 255), 1, 3)
        else:
            self.world_x = self.erupt_x
            if self.ability_timer == PHASE_ERUPT_FRAMES:
                self.phase_event = 'erupt'
            if self.ability_timer <= PHASE_ERUPT_FRAMES:    # thrown up its pillar: it falls from the top
                up = 1.0 - (self.ability_timer - 1) / PHASE_ERUPT_FRAMES
                self.y = self.erupt_y - (PHASE_ERUPT_HEIGHT - self.height) * up
                self.on_ground = False
        self.facing = 1

    def flee(self, hunter, platforms=(), obstacles=()):
        """One frame of flight from *hunter*, for a Phantom the game plays: it keeps flee_lead
        ahead of them, on its feet on whatever is under it.  Running flat out gains
        REVERSAL_GAIN_PX on it (less, held up); what they make over that pace, a burst, in full."""
        ran = max(0.0, hunter.world_x - self._hunter_x)
        self._hunter_x = hunter.world_x
        full = max(1e-6, hunter.scroll_speed * FULL_SPEED_MULT)
        self.flee_lead -= REVERSAL_GAIN_PX * min(1.0, ran / full) + max(0.0, ran - full)
        if self.flee_push > 0:                      # knocked or slipping ahead: a sprint, not a leap
            move = min(self.flee_push, REVERSAL_SPRINT_PX, max(1.0, self.flee_push * KNOCKBACK_SHARE))
            self.flee_lead += move
            self.flee_push -= move
        was = self.world_x
        self.world_x = hunter.world_x + self.flee_lead
        self._flee_footing(platforms, obstacles, self.world_x - was)
        self.vx = self.target_vx = 0.0
        self.facing = 1

    def _flee_top(self, x0, x1, platforms, obstacles):
        """The highest top across x0..x1 it could stand on: a platform or a wall no more than
        REVERSAL_CLIMB_PX over its feet (a rooftop far overhead is not its footing).  None over a pit."""
        reach = self.y - REVERSAL_CLIMB_PX
        tops = [p.y for p in platforms if p.x < x1 and p.x + p.width > x0 and p.y >= reach]
        for o in obstacles:
            if o.active and o.otype == 'barrier':
                r = o.get_rect()
                if r.left < x1 and r.right > x0 and r.top >= reach:
                    tops.append(r.top)
        return min(tops) if tops else None

    def _flee_footing(self, platforms, obstacles, step):
        """Its feet, as it runs: up onto what is ahead with a hop, off an edge under gravity, and
        level across a pit (it leaps it)."""
        half = self.width / 2
        under = self._flee_top(self.world_x - half, self.world_x + half, platforms, obstacles)
        look = max(24.0, abs(step) * 12)
        ahead = self._flee_top(self.world_x - half, self.world_x + half + look, platforms, obstacles)
        if self.on_ground:
            if ahead is not None and ahead < self.y - 2:            # something in its way: hop it
                self.vy = -math.sqrt(2 * GRAVITY * (self.y - ahead + REVERSAL_HOP_CLEAR_PX))
                self.on_ground = False
            elif under is not None and under > self.y + 2:          # off an edge
                self.vy, self.on_ground = 0.0, False
        if not self.on_ground:
            self.vy += GRAVITY
            self.y += self.vy
            floor = under if under is not None else self.flee_floor
            if self.vy >= 0 and self.y >= floor:
                self.y, self.vy, self.on_ground = floor, 0.0, True
        elif under is not None:
            self.y = under
        if under is not None and self.y > under:    # never drawn inside what it stands on
            self.y, self.vy, self.on_ground = under, 0.0, True
        if self.on_ground:
            self.flee_floor = self.y

    def glide_from(self, x, y, frames, arc=0.0):
        """The sim has just moved it at a stroke from (*x*, *y*): it is drawn flying from there to
        where it is now over *frames*, rising *arc* px at the middle of the flight."""
        self.glide = [x - self.world_x, y - self.y, frames, frames, arc]

    def tick_glide(self):
        if self.glide is not None:
            self.glide[2] -= 1
            if self.glide[2] <= 0:
                self.glide = None

    def drawn_at(self):
        """Where it is drawn: where it is, or on its way there from where the sim moved it from."""
        if self.glide is None:
            return self.world_x, self.y
        dx, dy, left, total, arc = self.glide
        s = left / total                        # 1 as it sets off, 0 as it arrives
        ease = s * s * (3 - 2 * s)
        return self.world_x + dx * ease, self.y + dy * ease - arc * math.sin(math.pi * s)

    def stun(self, frames, weaken=True):
        """Stunned *frames* by something the runner did, or the city: RESISTED (STUN_FATIGUE_MULT as
        long) if it starts within STUN_FATIGUE_WINDOW of the last such stun ending, or while one holds
        it.  *weaken* False for the stuns set up on purpose -- the trap's blast, a perfect dash -- which
        are never cut but open the window all the same.  Its difficulty's 'stun' share of it, first.
        Returns the frames it was given."""
        frames = max(1, round(frames * self.stun_scale))
        if weaken and self.fatigue > 0:
            frames = max(1, round(frames * STUN_FATIGUE_MULT))
            self.resisted = True
            self.resisted_count += 1
        self.stunned = max(self.stunned, frames)
        self.fatigue = max(self.fatigue, self.stunned + STUN_FATIGUE_WINDOW)
        self._spoil_chain()
        self.dodge_bolt = None
        self.getup = 0
        self._given = True
        return frames

    def _stun_tick(self):
        """A frame of a stun served: one it was given (not a catch's own stagger) and long enough
        to go down for ends in getting up."""
        self._held += 1
        if self.stunned <= 0:
            if self._held >= PHANTOM_GETUP_MIN and self._given and self.pilot is None:
                self.getup = PHANTOM_GETUP_FRAMES
            self._held, self._given = 0, False

    def _getup_pace(self):
        """The share of its pace it has getting up: PHANTOM_GETUP_SLOW at first, easing to all of it."""
        return PHANTOM_GETUP_SLOW + (1.0 - PHANTOM_GETUP_SLOW) * (1.0 - self.getup / PHANTOM_GETUP_FRAMES)

    def jam(self, frames):
        """A trap sprung: JAMMED for *frames*, and EXPOSED.  It keeps chasing at full pace, but
        every trick it has stops at once -- the ability running ends (its banner with it), a
        wind-up or a charging shot is spoiled -- and none starts again until the jam is over."""
        if self.pilot is not None:
            # A person's Phantom: what it is casting is spoiled and Dread is lost, but it is kept
            # from casting only briefly -- a full jam locked its player out of playing
            frames = min(frames, VERSUS_JAM_FRAMES)
            self.haunts = []
            self.dread = max(0.0, self.dread - VERSUS_JAM_DREAD)
        self.jammed = max(self.jammed, frames)
        self.exposed = True
        self._spoil_chain()
        self.telegraph, self.telegraph_timer, self.tell_started = None, 0, None
        self.shot_charge, self.shot_charge_started = 0, False
        self.ability_cycle_timer, self.ability_requested = 0, False
        if self.current_ability is not None:
            self._end_ability()
            self.announce_timer = 0

    def _wants_up(self, player):
        """The runner is above it, further than a jump reaches: worth a pad or a vent."""
        return player.y < self.y - self.JUMP_REACH

    def _ride_vent(self, player, vents):
        """A vent, used as the runner uses one: held, it lifts; unheld, it breaks the fall.

        It holds on only while it needs the height, and lets go once what it is still
        carrying will coast it the rest of the way (v^2 = 2*g*h) -- held to the top it
        flew past the runner and came back down to them.
        """
        if not vents:
            return
        body = pygame.Rect(int(self.world_x) - self.width // 2, int(self.y) - self.height,
                           self.width, self.height)
        lift = max((v.lift_for(body) for v in vents), default=0.0)
        if not lift:
            return
        still = self.y - player.y                          # how far below them it is
        coast = min(self.vy, 0.0) ** 2 / (2 * GRAVITY)     # how far it would rise letting go now
        if self._wants_up(player) or (not self.on_ground and still > coast + 4 and still > 0):
            self.vy = max(self.vy - UPDRAFT_THRUST * lift, -UPDRAFT_MAX_RISE * lift)
            self.on_ground = False
        elif self.vy > 0:
            self.vy *= UPDRAFT_DRAG

    def _take_pad(self, player, pads):
        """Thrown up by a pad it runs over, as the runner is -- only when it wants the height."""
        if not pads or not self._wants_up(player):
            return
        body = pygame.Rect(int(self.world_x) - self.width // 2, int(self.y) - self.height,
                           self.width, self.height)
        for pad in pads:
            if pad.catches(body, self.vy):
                pad.fire()
                self.vy = LAUNCH_POWER
                self.on_ground = False
                self.launches += 1
                self.pad_fired = pad
                return

    def set_difficulty(self, level):
        """Play at the player's difficulty (tuning.DIFFICULTY): NORMAL is the game as it was."""
        d = DIFFICULTY[level]
        self.pace_scale, self.trick_scale, self.shot_scale = d['pace'], d['tricks'], d['shots']
        self.catchup_scale = d['catchup']
        self.tell_frames = max(PHANTOM_TELL_MIN_FRAMES, round(PHANTOM_TELL_FRAMES * d['tell']))
        self.chain_chance = d['chain']
        self.stun_scale = d['stun']
        self.dodge_chance = d['dodge']

    def ease_for_newcomer(self, ease):
        """Ease off by *ease* (newcomer_ease: 1 on a player's first run, 0 from their
        NEWCOMER_RUNS-th): slower, a longer slow start, longer between tricks, fewer shots."""
        self.newcomer = float(ease)
        self.shot_share = 1.0 - self.newcomer

    def _leash(self, player, platforms, obstacles):
        """Never further off the screen behind the runner than PHANTOM_LEASH_PX: carried along the open
        street out of sight only past that, where stun on stun or a long lock would leave the street
        empty for good.  (A person's Phantom is theirs to keep up with, and one under the street is
        where its rift is.)"""
        back = player.world_x - SPAWN_X - PHANTOM_LEASH_PX
        if self.pilot is not None or self.phase_shift_active or self.world_x >= back:
            return
        self.world_x, self.y = self._street_near(back, platforms, obstacles)
        self.vy, self.knockback = 0.0, 0
        self.leashed += 1

    def update(self, player, platforms, particles, difficulty, game_time=0, obstacles=None,
               pads=None, vents=None):
        self.difficulty = difficulty
        self._leash(player, platforms, obstacles)

        # --- Grace period: less hostile for first 15 seconds (longer for a newcomer) ---
        grace_s = PHANTOM_GRACE_S * (1.0 + self.newcomer * (NEWCOMER_GRACE_MULT - 1.0))
        grace = max(0.0, 1.0 - game_time / grace_s)  # 1.0 at the start, 0 once it has passed
        if self.pilot is not None:
            grace = 0.0                 # a person's Phantom: no slow start, no waiting on tricks
        self.grace = grace   # exposed so the training env can build the same observation
        speed_mult = 1.0 - grace * PHANTOM_GRACE_SLOWDOWN  # slow at first, ramping to full speed
        speed_mult *= 1.0 - self.newcomer * NEWCOMER_SPEED_CUT

        # In proportion to the player's speed, so sprint out-paces a running
        # player at every difficulty (the old +0.2/level fell behind +8%/level).
        self.base_speed = PHANTOM_BASE_SPEED * speed_factor(difficulty) * speed_mult * self.pace_scale
        if not self.rage_active:
            self.speed = self.base_speed
        self.can_shoot = (difficulty >= PHANTOM_SHOOTS_FROM_LEVEL or self.pilot is not None) and not self.is_echo

        # Ability cycling: timer always ticks; activation gated by grace
        self._activate_ability(difficulty, allow_activation=grace < 0.3, player=player)
        self._update_ability(player, particles)
        if self.phase_shift_active:         # under the street: the rift is all that moves it
            self._ride_rift(player, platforms, particles, obstacles)
            self._after_move(player)
            return

        if self.blast_fx[1] > 0:
            self.blast_fx = (self.blast_fx[0], self.blast_fx[1] - 1)
        if self.stunned <= 0:
            self.blast_stack = 0            # the stun the blaster stacked is over
            if self.blast_kind == 'flinch':
                self.blast_kind = None
        if self.stunned > 0 and self.locked:
            self.stunned -= 1; self.vx = 0.0    # the lock: held still on its own...
            self._stun_tick()
            self.pounce_tell = self.pouncing = 0
            self.shot_charge = 0
            if self.knockback > 0:              # ...but a trap's blast still throws it (Aman, 16 November)
                self._knock()
        elif self.stunned > 0:
            self.stunned -= 1; self.vx *= 0.3
            self._stun_tick()
            self.pounce_tell = self.pouncing = 0    # a stun spoils a pounce
            self.shot_charge = 0            # a stun spoils a charging shot, as it does a tell
            if self.knockback > 0:
                self._knock()
            # Knockback still applies, but there is no longer a recovery mode
            # that sprints back at 4x speed with the policy switched off.  Being
            # knocked back is a situation the policy has to handle, which is
            # only true if the policy is still the one driving.
        else:
            d, dx, dy = self.get_dist(player)
            self._last_dx, self._last_dy = dx, dy
            self._runner_untouchable = player.invincible > 0
            if self._runner_x is not None:
                self._runner_vx = player.world_x - self._runner_x
            self._runner_x = player.world_x
            self._read_shots(player)
            # It turns to face the player only once they are clearly on the other side.
            if abs(dx) > PHANTOM_DEADZONE:
                self.facing = 1 if dx > 0 else -1

            # --- decide -------------------------------------------------------
            # One action, chosen by the controller and applied directly.  Every
            # line below this point may read vx but none may reassign it.
            if self.pilot is not None:
                self._fly(self.pilot)
            else:
                if self._decision_timer <= 0:
                    obs = self.observe(player, platforms, obstacles, grace)
                    self._pending_action = self.controller.act(obs)
                    self._decision_timer = self.action_repeat
                    self._prev_dist = obs.dist
                    self._prev_player_x = float(player.world_x)
                self._decision_timer -= 1
                self.apply_action(self._pending_action)
            if self.auto_traverse:
                self._step_off(player)
            self._steer()
            if self.auto_traverse:
                self._traverse_terrain(platforms, player)
                self._ride_vent(player, vents)

            # Shooting: decided now, fired once the charge has run (the tell).  Not while jammed.
            if (self.can_shoot and not self.jammed and self.fireball_cooldown <= 0 and not self.shot_charge
                    and (False if self.pilot is not None else       # a person's Phantom casts, it does not fire
                         d < PHANTOM_SHOT_RANGE and self.rng.random() < PHANTOM_SHOT_CHANCE * self.shot_share * self.shot_scale)):
                self._charge_shot(PHANTOM_SHOT_COOLDOWN)
            if self.shot_charge:
                self.shot_charge -= 1
                if not self.shot_charge:
                    # Aimed when it leaves, not when it was decided: the tell is a promise
                    # about when, and the runner answers it by moving
                    direction = 1 if player.world_x > self.world_x else -1
                    self.fireballs.append(Fireball(self.world_x, self.y - self.height//2, direction, False,
                                                   speed_factor(self.difficulty)))
            if self.fireball_cooldown > 0: self.fireball_cooldown -= 1

        # Physics — sub-step collision to prevent tunneling at high speed
        self.vy += GRAVITY
        total_dx = self.vx
        total_dy = self.vy
        MAX_STEP = 5.0
        steps = max(1, int(max(abs(total_dx), abs(total_dy)) / MAX_STEP) + 1)
        step_dx = total_dx / steps
        step_dy = total_dy / steps

        self.on_ground = False

        # A barrier counts against the chaser only when it actually blocks
        # horizontal movement.  Landing on one, or standing on top of one, is
        # ordinary locomotion — but the penalty used to fire on any overlap, so
        # a chaser resting on a barrier was charged every frame for as long as
        # it stood there.  That punishes something that is not a mistake, and
        # teaches nothing: every action is penalised equally, so there is no
        # gradient to act on.  Counted once per frame rather than once per
        # collision sub-step, so the magnitude does not depend on how finely
        # the physics happens to be stepped at that speed.
        stood = None         # the top it lands on
        ledge_top = None     # top of a climbable platform edge we walked into
        ledge_edge = None    # and the x of the face that stopped us

        for _step in range(steps):
            self.world_x += step_dx
            self.y += step_dy

            er = pygame.Rect(int(self.world_x) - self.width // 2,
                             int(self.y) - self.height, self.width, self.height)

            # --- Platform collision ---
            for p in platforms:
                pr = p.get_rect()
                # It hits ledges like the runner does: a jump that comes up under one bumps its head.
                if er.colliderect(pr):
                    # 4-axis overlap resolution (same as player)
                    overlap_left = er.right - pr.left
                    overlap_right = pr.right - er.left
                    overlap_top = er.bottom - pr.top
                    overlap_bottom = pr.bottom - er.top
                    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)

                    if min_overlap == overlap_top and self.vy >= 0:
                        self.y = pr.top; self.vy = 0; self.on_ground = True
                        step_dy = 0
                        stood = pr
                    elif min_overlap == overlap_bottom and self.vy < 0:
                        self.y = pr.bottom + self.height; self.vy = 0
                        step_dy = 0
                    elif min_overlap == overlap_left and self.vx > 0:
                        # Walking into the side of a platform.  Barriers below
                        # get an auto-hop here and platforms did not, so a
                        # raised ledge was an unclimbable wall: vx was zeroed
                        # every frame, apply_action set it again, and the chaser
                        # ground against the edge forever while the player ran
                        # off.  Nothing in the policy could recover it either —
                        # _traverse_terrain only jumps *pits*, and the climb rule
                        # needs the player overhead, which a player running away
                        # on the flat never is.  Recorded here, hopped after the
                        # loop: on_ground is cleared before it and only set
                        # again when the ground platform is processed, so an
                        # in-loop check fails whenever the ledge comes first.
                        self.world_x = pr.left - self.width // 2; self.vx = 0
                        step_dx = 0
                        if 0 < self.y - pr.top <= self.CLIMB_REACH:
                            ledge_top, ledge_edge = pr.top, pr.left
                    elif min_overlap == overlap_right and self.vx < 0:
                        self.world_x = pr.right + self.width // 2; self.vx = 0
                        step_dx = 0
                        if 0 < self.y - pr.top <= self.CLIMB_REACH:
                            ledge_top, ledge_edge = pr.top, pr.right

                    er = pygame.Rect(int(self.world_x) - self.width // 2,
                                     int(self.y) - self.height, self.width, self.height)

            # --- Obstacle (barrier) collision — sub-step safe ---
            if obstacles:
                for obs in obstacles:
                    if not obs.active or obs.otype != 'barrier' or obs.breakable:
                        continue
                    obs_r = obs.get_rect()
                    if er.colliderect(obs_r):
                        overlap_left = er.right - obs_r.left
                        overlap_right = obs_r.right - er.left
                        overlap_top = er.bottom - obs_r.top
                        overlap_bottom = obs_r.bottom - er.top
                        min_overlap = min(overlap_left, overlap_right,
                                          overlap_top, overlap_bottom)

                        if min_overlap == overlap_top and self.vy >= 0:
                            self.y = obs_r.top; self.vy = 0; self.on_ground = True
                            step_dy = 0
                            stood = obs_r
                        elif min_overlap == overlap_bottom and self.vy < 0:
                            self.y = obs_r.bottom + self.height; self.vy = 0
                            step_dy = 0
                        elif min_overlap == overlap_left and self.vx > 0:
                            # Side collision: push out AND auto-jump over
                            # Hop it after the loop, like a platform edge.  This
                            # used to jump right here "if self.on_ground", which
                            # on flat ground is never true inside the loop: int(y)
                            # truncation keeps the ground rect from registering a
                            # collision, so on_ground is only restored by the hard
                            # floor below.  The hop never fired, and a barrier on
                            # the flat trapped the chaser for good.
                            self.world_x = obs_r.left - self.width // 2
                            step_dx = 0
                            ledge_top, ledge_edge = obs_r.top, obs_r.left
                        elif min_overlap == overlap_right and self.vx < 0:
                            self.world_x = obs_r.right + self.width // 2
                            step_dx = 0
                            ledge_top, ledge_edge = obs_r.top, obs_r.right

                        er = pygame.Rect(int(self.world_x) - self.width // 2,
                                         int(self.y) - self.height,
                                         self.width, self.height)

        # Standing still, but not reported as standing: the runner's probe (Player.update).
        # int() on y keeps a resting frame's 0.8px of gravity from overlapping anything,
        # so without it the Phantom flickered between standing and falling on every slab.
        if not self.on_ground and self.vy >= 0:
            probe = pygame.Rect(int(self.world_x) - self.width // 2, int(self.y) - self.height,
                                self.width, self.height + GROUND_SNAP)
            solids = [p.get_rect() for p in platforms]
            if obstacles:
                solids += [o.get_rect() for o in obstacles if o.active and o.otype == 'barrier']
            for r in solids:
                if probe.colliderect(r) and r.top >= self.y - 1:
                    self.y = r.top; self.vy = 0; self.on_ground = True
                    stood = r
                    break
        self._stood_on = stood if self.on_ground else None

        # Hard floor — never fall below ground regardless of state
        if self.y > GROUND_Y:
            self.y = GROUND_Y; self.vy = 0; self.on_ground = True
        if self.y > HEIGHT + 200:
            self.y = GROUND_Y - 50; self.vy = 0

        if self.auto_traverse and self.stunned <= 0:
            self._take_pad(player, pads)

        # Hop only when the player is on the far side of what stopped us.  A
        # player pinned against the near face of a low ledge is right here; a
        # hop puts the chaser on the ledge directly overhead, 60px up and out
        # of contact range, where it stays for the rest of the run.
        if ledge_top is not None and self.on_ground:
            player_beyond = (player.world_x > ledge_edge if ledge_edge >= self.world_x
                             else player.world_x < ledge_edge)
            if player_beyond:
                self.vy = self.jump_power
                self.on_ground = False

        self._after_move(player)

    def _after_move(self, player):
        """The end of its turn, however it moved: its shots fly, and its clocks run."""
        for fb in self.fireballs[:]:
            fb.update()
            pdx = fb.x - player.world_x
            pdy = fb.y - (player.y - player.height//2)
            if fb.active and math.hypot(pdx, pdy) < 25 and player.invincible == 0:
                if not player.absorb():
                    player.take_hit(PHANTOM_FIREBALL_DAMAGE, 'phantom_shot'); player.invincible = SHOT_INVINCIBLE_FRAMES
                    self.shot_landed = True
                fb.active = False
            if not fb.active: self.fireballs.remove(fb)
        if self.attack_cooldown > 0: self.attack_cooldown -= 1
        # how many times its own sprint it is going: above PHANTOM_STREAK_SURGE, flat out, as it comes
        # back from out of sight, it trails streaks
        self.surge = 0.0 if self.stunned > 0 else abs(self.vx) / max(0.1, self.speed * self.sprint_mult)
        if self.fatigue > 0: self.fatigue -= 1
        if self.getup > 0 and self.stunned <= 0:
            self.getup -= 1
        if self.jammed > 0:
            self.jammed -= 1
            if not self.jammed:
                self.exposed = False        # the jam is over, and its perfect dash with it

    def _read_shots(self, player):
        """HARD: a blaster bolt fired at it is seen as it leaves, and the difficulty's 'dodge' share of
        them it hops, PHANTOM_DODGE_LEAD_FRAMES before it would land: the bolt passes under it.  Not in
        its wind-up (a counter always lands), not off its feet, not from too near, not twice running."""
        if self.dodge_cooldown > 0:
            self.dodge_cooldown -= 1
        if self.dodging > 0:
            self.dodging -= 1
        if self.dodge_chance <= 0 or self.pilot is not None or self.is_echo:
            return
        mid = self.y - self.height / 2
        for fb in player.fireballs:
            ahead = (self.world_x - fb.x) * math.copysign(1.0, fb.vx)     # how far it has to fly to it
            if fb.read or not fb.active or not fb.vx or ahead <= 0 or abs(fb.y - mid) > 35:
                continue
            fb.read = True
            self.dodge_reads += 1
            if (self.on_ground and not self.winding_up and self.dodge_cooldown <= 0 and self.dodge_bolt is None
                    and ahead >= PHANTOM_DODGE_MIN_PX
                    and self.rng.random() < self.dodge_chance * (1.0 - self.newcomer)):
                self.dodge_bolt = fb
                self.dodge_cooldown = PHANTOM_DODGE_COOLDOWN
        fb = self.dodge_bolt
        if fb is None:
            return
        ahead = (self.world_x - fb.x) * math.copysign(1.0, fb.vx)
        if not fb.active or ahead <= 0 or self.winding_up:
            self.dodge_bolt = None              # gone, past, or it is gathering itself: the counter lands
            return
        closing = abs(fb.vx) - self.vx * math.copysign(1.0, fb.vx)
        if self.on_ground and ahead <= max(1.0, closing) * PHANTOM_DODGE_LEAD_FRAMES:
            self.vy, self.on_ground = self.jump_power, False
            fb.dodged = True
            self.dodge_bolt = None
            self.dodging = PHANTOM_DODGE_FRAMES
            self.dodge_from = (self.world_x, self.y)
            self.dodges += 1

    def _knock(self):
        """One frame of being thrown back: most of it at once, easing to a stop."""
        move = min(self.knockback, max(1.0, self.knockback * KNOCKBACK_SHARE))
        self.world_x -= move
        self.knockback -= move

    def check_contact(self, player, sound, particles, camera):
        """Catch the player if close enough.  True if it did."""
        if self.stunned > 0 or self.attack_cooldown > 0 or self.buried: return False
        if self.erupting:       # what is in its column on any frame it rises: it is past them after that
            if (not self.seized and player.invincible == 0
                    and self.erupt_rect(player).colliderect(player.get_rect())):
                self.seized = True      # thrown up with the pillar: the hit lands as it tops out
                player.vy, player.on_ground = min(player.vy, PHASE_THROW_VY), False
            if not self.seized or self.ability_timer > 1:
                return False
            reached, player.invincible = True, 0
        else:
            reached = self.get_dist(player)[0] < 40
        if reached and player.invincible == 0:
            self.contact_count += 1   # reward signal (env diffs this)
            if self.erupting:           # it came up into them: the Phase Shift is over, and no miss
                self.seized = False
                self._end_ability()
                self.phase_event = 'caught'
            shielded = player.absorb()
            if not shielded:
                player.take_hit(PHANTOM_CONTACT_DAMAGE, 'phantom')
                sound.play('damage')
                particles.emit(player.world_x, player.y - player.height//2, 8, NEON_RED,
                              speed=(2,5), life=(10,20), size=(2,5))
            player.invincible = HIT_INVINCIBLE_FRAMES
            self.attack_cooldown = PHANTOM_ATTACK_COOLDOWN
            if shielded and self.pilot is None and not self.is_echo:
                # Caught on a shield, it goes off in its face: thrown back and down like a
                # trap's blast.  (A person's Phantom, and an echo, take the catch's own stagger.)
                self.shield_blasted = True
                self.stun_count += 1
                self.knockback = SHIELD_BLAST_PX
                self.stun(SHIELD_BLAST_STUN)
                self._knock()
                return True
            # The catch sets off an Adrenaline Rush around the runner (SimCore.adrenaline),
            # which throws it back: a moment to recover from rather than the first of a
            # run of catches.  It used to stagger from its own hit, for no reason anyone
            # could see, and jump the whole distance in a single frame.
            self.knockback = CATCH_PUSHBACK_PX
            self.stunned = max(self.stunned, self.catch_stun)
            self._knock()
            return True
        return False

    @property
    def winding_up(self):
        """Gathering itself for a trick, a shot or a pounce: the moment a blaster shot counters."""
        return self.telegraph is not None or self.shot_charge > 0 or self.pounce_tell > 0

    @property
    def locked(self):
        """Held still by a full stack of blaster shots (BLASTER_LOCK_STACK) for what is left of the stun."""
        return self.stunned > 0 and self.blast_stack >= BLASTER_LOCK_STACK

    @property
    def stack_tier(self):
        """How the stun the blaster holds it in is drawn: 1 the stars, 2 the cage, 3 the lock; 0 none."""
        return min(BLASTER_LOCK_STACK, self.blast_stack) if self.stunned > 0 else 0

    def _stack_hit(self, particles, sound, push=-8.0):
        """A shot landing on a Phantom the blaster already holds: its stun is added, up to the cap,
        and each stack hits heavier -- the cage at the second, the lock at the third."""
        self.stunned = min(round(BLASTER_STUN_CAP * self.stun_scale),
                           self.stunned + round(FIREBALL_STUN_BURST * self.stun_scale))
        self.blast_hold = self.stunned
        self.fatigue = max(self.fatigue, self.stunned + STUN_FATIGUE_WINDOW)    # one stun: never cut
        self.blast_stack += 1
        self.blast_event = self.blast_kind
        lock = self.blast_stack >= BLASTER_LOCK_STACK
        kind = 'stack3' if lock else 'stack2'
        self.blast_fx = (kind, blaster_art.IMPACT_FRAMES[kind])
        self.vx = 0.0 if lock else push        # rocked the way the shot flew, never on toward the runner
        sound.play('stun_lock' if lock else 'stun_stack')
        particles.emit(self.world_x, self.y - self.height//2, 28 if lock else 20,
                       blaster_art.MAGENTA if lock else blaster_art.spark_colour(self.blast_skin),
                       speed=(3, 9), life=(15, 35), size=(3, 8))

    def check_hit(self, player_fbs, particles, sound):
        if self.buried: return False
        for fb in player_fbs[:]:
            if not fb.active or fb.dodged: continue
            # Stunned by the blaster, a shot stacks; in a blaster flinch, it is judged afresh.  Any
            # other stun (a perfect dash, a spike bed, ...) lets it pass through, as it always did
            stacking = self.stunned > 0 and self.blast_stack > 0
            if self.stunned > 0 and not stacking and self.blast_kind != 'flinch': continue
            dx = fb.x - self.world_x
            dy = fb.y - (self.y - self.height//2)
            if math.hypot(dx, dy) < 35:
                fb.active = False
                self.blast_skin = getattr(fb.owner, 'blaster_skin', None)
                push = math.copysign(8.0, fb.vx) if fb.vx else -8.0     # the way the shot flew
                if stacking:
                    self._stack_hit(particles, sound, push)
                    return True
                # It stuns when it is earned: on its wind-up (a counter), or with it right behind
                # the runner.  From further off, only running, it flinches and runs on.
                if self.winding_up:
                    self.blast_event = 'counter'
                elif fb.owner is None or abs(fb.owner.world_x - self.world_x) <= BLASTER_POINT_BLANK_PX:
                    self.blast_event = 'point_blank' if fb.owner is not None else None
                else:
                    self.blast_event = self.blast_kind = 'flinch'
                    self.blast_stack = 0
                    self.stunned = BLASTER_FLINCH_FRAMES
                    self.blast_fx = ('flinch', blaster_art.IMPACT_FRAMES['flinch'])
                    sound.play('enemy_hit')
                    particles.emit(self.world_x, self.y - self.height//2, 5, blaster_art.spark_colour(self.blast_skin),
                                   speed=(2, 5), life=(8, 16), size=(2, 4))
                    return True
                if fb.owner is not None:            # a runner's earned stun: the stack can begin on it
                    self.blast_kind, self.blast_stack = self.blast_event, 1
                else:
                    self.blast_kind, self.blast_stack = None, 0
                self.stun(fb.stun)
                self.blast_hold = self.stunned
                self.blast_fx = ('stun', blaster_art.IMPACT_FRAMES['stun'])
                self.shot_charge = 0
                self.telegraph = None       # read the tell, stop the ability
                self.telegraph_timer = 0
                self.speed = self.base_speed
                self.stun_count += 1   # reward signal (env diffs this)
                fb.active = False
                # Moderate knockback (stays on-screen), the way the shot flew: it was pushed on toward
                # the runner whenever it stood still or backed off
                self.vx = push
                sound.play('enemy_hit')
                particles.emit(self.world_x, self.y - self.height//2, 15, blaster_art.spark_colour(self.blast_skin),
                               speed=(3, 8), life=(15, 35), size=(3, 8))
                # Cancel any active ability on hit
                self.current_ability = None
                self.stealth_alpha = 255
                self.rage_active = False
                self.phase_shift_active = False
                self.speed = self.base_speed
                return True
        return False

    def draw(self, surface, cam_x, t):
        if not self.active: return
        # Banner and fireballs first.  The body below returns early (the stunned
        # blink, stealth), which used to hide the STEALTH MODE banner and every
        # fireball the Phantom fired while stealthed.
        self._draw_announcement(surface)
        for fb in self.fireballs:
            fb.draw(surface, cam_x)
        if self.glide is not None:
            # On its way from where the sim moved it from: drawn there, and put back exactly
            # (a run is the same on every machine, so a draw must not leave a rounding in it)
            here = self.world_x, self.y
            self.world_x, self.y = self.drawn_at()
            try:
                self._draw_body(surface, cam_x, t)
            finally:
                self.world_x, self.y = here
            return
        sx = self.world_x - cam_x
        kind, left = self.blast_fx
        if kind and left > 0 and -120 < sx < WIDTH + 120:  # the impact behind it: its body stays readable
            blaster_art.impact(surface, sx, self.y - self.height / 2, kind, left, skin=self.blast_skin)
        self._draw_body(surface, cam_x, t)
        if self.jammed > 0 and -100 < sx < WIDTH + 100:     # a trap sprung on it: torn by static
            traps.draw_static(surface, int(sx), int(self.y), self.width, self.height, int(t * 60))
        if -120 < sx < WIDTH + 120:
            self._draw_blaster_hold(surface, sx, t)

    def stun_ring_at(self):
        """Where the ring counting down a blaster stun sits over its head (screen y), and its radius."""
        tier = max(1, self.stack_tier)
        r = blaster_art.ring_radius(tier)
        return self.y - self.height - 24 - r, r

    def _draw_blaster_hold(self, surface, sx, t):
        """What the blaster is doing to it: the cage or the lock round it, and the ring over its
        head counting down the stun."""
        tick = int(t * 60)
        tier = self.stack_tier
        if not tier:
            return
        blaster_art.cage(surface, sx, self.y - self.height / 2, self.width, self.height, tier, tick)
        frac = min(1.0, self.stunned / max(1, self.blast_hold))
        blaster_art.stun_ring(surface, sx, self.stun_ring_at()[0], frac, tier, self.blast_stack, tick)

    def _draw_streaks(self, surface, feet, t, flip):
        """Speed lines trailing it while it sprints flat out, longer up to its catch-up."""
        reach = min(1.0, max(0.0, (self.surge - PHANTOM_STREAK_SURGE) / max(0.01, PHANTOM_CATCHUP_MULT - PHANTOM_STREAK_SURGE)))
        back = 1 if flip else -1                # behind it: the side it is running from
        for i, up in enumerate((20, 35, 50)):
            wob = (int(t * 60) + i * 5) % 10
            length = int((50 + 40 * reach) * (0.75 + 0.05 * wob))
            x0 = feet[0] + back * (self.width // 2 + 2 + (i % 2) * 6)
            y = feet[1] - up
            gfx.line(surface, (255, 70, 100), (x0, y), (x0 + back * length, y), 3)
            gfx.line(surface, (255, 220, 225), (x0, y), (x0 + back * length // 2, y), 1)

    def _draw_body(self, surface, cam_x, t):
        sx = self.world_x - cam_x
        if -100 < sx < WIDTH + 100:
            # Stunned blink -- not while it is flung through the air, which is the thing to see, and
            # not while a blaster stack holds it: the cage and the lock are what is to be seen
            tier = self.stack_tier
            if self.stunned > 0 and tier < 2 and self.stunned % 6 < 3 and self.glide is None: return

            frame = int(t * PHANTOM_FPS) % PHANTOM_FRAMES
            feet = (int(sx), int(self.y))
            flip = self.facing < 0              # coming at the runner from ahead
            if tier >= 3:
                # locked: frozen in its pose, flickering between white-hot and its overload magenta
                hot = (int(t * 60) // 3) % 2 == 0
                fill, edge_col = ((200, 250, 255), (255, 255, 255)) if hot else ((255, 60, 220), (40, 235, 255))
                self._blit_sprite(surface, feet, phantom_frame(fill, edge_col, 0, 0, 0, flip), flip)
                self._draw_eyes(surface, feet, 0, (255, 255, 255), 6, 200, flip)
                return

            if self.phase_shift_active:
                self._draw_phase(surface, feet, frame)
                return

            if self.is_echo:
                # The split's echo: a ghost of it, solid enough to see coming
                self._blit_sprite(surface, feet, phantom_frame((180, 30, 60), NEON_RED, frame, 0, 170, flip), flip)
                self._draw_eyes(surface, feet, 0, NEON_PINK, 3, 120, flip)
                return

            if self.fleeing > 0:
                # Hunted: turned pale, its eyes wide and white; with the time nearly out it
                # flickers back to its own red, no faster than HUD_MAX_FLASH_HZ.  It shook from side
                # to side 2 px every other frame, which read as a mess, not as fear (Aman)
                ending = self.fleeing < 90 and (self.fleeing // 10) % 2 == 0
                fill, edge_col = ((230, 60, 60), NEON_RED) if ending else ((60, 120, 255), (190, 230, 255))
                if self.on_ground:                  # running the street, as it chases: its shadow under it
                    gfx.blit(surface, alpha_ellipse(self.width + 16, 6, (0, 0, 0, 60)),
                             (feet[0] - (self.width + 16) // 2, feet[1] - 2))
                self._blit_sprite(surface, feet, phantom_frame(fill, edge_col, frame, 0, 0, flip), flip)
                self._draw_eyes(surface, feet, 0, WHITE, 5, 160, flip)
                return

            # Stealth rendering
            alpha = self.stealth_alpha
            if self.current_ability == 'stealth' and alpha < 50:
                # Hard to see, never gone: a shimmering outline and eyes.  At
                # 20-40 alpha it vanished for about a quarter of all play, which
                # read as the enemy disappearing rather than as a threat.
                shimmer = abs(math.sin(t * 5))
                ghost = 90 + 20 * round(shimmer * 3.5)        # four baked shimmer levels
                self._blit_sprite(surface, feet,
                                  phantom_frame((180, 0, 255), (200, 120, 255), frame, 0, ghost, flip), flip)
                self._draw_eyes(surface, feet, 0, (220, 90, 255), 3, int(140 + 100 * shimmer), flip)
                self._draw_shot_charge(surface, feet)
                return

            fill, edge_col = self._palette(t)
            if self.surge > PHANTOM_STREAK_SURGE and self.stunned <= 0:
                self._draw_streaks(surface, feet, t, flip)
            dodge = self.dodging / PHANTOM_DODGE_FRAMES if self.dodging > 0 and self.dodge_from else 0.0
            if dodge:                           # a dodge: an afterimage left where it stood, fading
                ghost = 40 + 30 * round(3 * dodge)
                at = (int(self.dodge_from[0] - cam_x), int(self.dodge_from[1]))
                self._blit_sprite(surface, at, phantom_frame((255, 235, 245), (255, 120, 170), 0, 0, ghost, flip), flip)

            # Winding up: it crouches and its eyes flare, for as long as the tell lasts
            tell = 1 - self.telegraph_timer / self.tell_frames if self.telegraph_timer > 0 else 0.0
            step = crouch_step(tell)
            rising = self.getup / PHANTOM_GETUP_FRAMES if self.getup > 0 and self.stunned <= 0 else 0.0
            if rising and not tell:             # getting up: hunched, straightening as it finds its feet
                step = crouch_step(0.75 * rising)
                if self.on_ground and int(t * 60) % 14 < 7 and rising > 0.25:
                    feet = (feet[0] + (-2 if flip else 2), feet[1])     # a stumbling step forward
            if self.on_ground:
                gfx.blit(surface, alpha_ellipse(self.width + 16, 6, (0, 0, 0, 60)),
                             (feet[0] - (self.width + 16) // 2, feet[1] - 2))
            self._blit_sprite(surface, feet, phantom_frame(fill, edge_col, frame, step, 0, flip), flip)
            if tell:
                gather = int(70 * (1 - tell)) + 20
                body_h = self.height * crouch_scale(step)[1]
                gfx.circle(surface, (255, 190, 120), (feet[0], int(self.y - body_h // 2)), gather, 2)

            # Eyes — color varies by mode
            pulse = abs(math.sin(t * 3))
            if self.rage_active:
                eye_col = (100, 200, 255)  # Bright ice-blue eyes in rage
            elif self.phase_shift_active:
                eye_col = (220, 100, 255)  # Violet eyes in phase shift
            else:
                eye_col = NEON_PINK
            if tell:
                eye_col = tuple(min(255, int(c + (255 - c) * tell)) for c in eye_col)
            if dodge:                           # ...and its eyes flare white
                eye_col = tuple(min(255, int(c + (255 - c) * dodge)) for c in eye_col)
            self._draw_eyes(surface, feet, step, eye_col, int(3 + pulse * 1.5 + 3 * max(tell, dodge)),
                            int(60 + 60 * pulse), flip)
            self._draw_shot_charge(surface, feet)

            # Getting up: the last of the stars, fewer and fading as it finds its feet
            if rising > 0.4:
                for i in range(2):
                    star_x = sx + math.sin(t * 6 + i * 3.1) * 16
                    star_y = self.y - self.height * crouch_scale(step)[1] - 12 + math.cos(t * 6 + i * 3.1) * 4
                    gfx.circle(surface, NEON_YELLOW, (int(star_x), int(star_y)), 2)

            # Stunned stars: a stun's, the blaster's first among them (a stack is caged instead)
            if self.stunned > 0 and tier < 2:
                for i in range(3):
                    star_x = sx + math.sin(t * 8 + i * 2.1) * 20
                    star_y = self.y - self.height - 15 + math.cos(t * 8 + i * 2.1) * 5
                    gfx.circle(surface, NEON_YELLOW, (int(star_x), int(star_y)), 3)

            # Ability indicator above head
            if self.current_ability and self.ability_timer > 0:
                indicator_col = {'stealth': NEON_PURPLE, 'rage': NEON_RED,
                                'teleport': NEON_PURPLE,
                                'phase_shift': NEON_BLUE}.get(self.current_ability, WHITE)
                gfx.circle(surface, indicator_col, (int(sx), int(self.y - self.height - 12)), 6)
                gfx.circle(surface, WHITE, (int(sx), int(self.y - self.height - 12)), 6, 2)

            if self.can_shoot:
                gfx.circle(surface, NEON_ORANGE, (int(sx), int(self.y-self.height-22)), 4)

    # ---- Phase Shift, drawn: a rift in the street, its mark, and it coming up ---------------
    RIFT_GLOW = (150, 215, 255)
    RIFT_DARK = (6, 8, 30)
    RIFT_EYES = (230, 120, 255)
    RIFT_ZIGZAG = (0, 5, -4, 6, -5, 3, -6, 4, -3, 5, -4, 2, 0)

    def _draw_crack(self, surface, x, y, left, right):
        """A jagged crack along the street from *left* to *right* of *x*: dark, with a lit core."""
        n = len(self.RIFT_ZIGZAG) - 1
        points = [(x + left + (right - left) * i / n, y + 5 + dy) for i, dy in enumerate(self.RIFT_ZIGZAG)]
        gfx.lines(surface, self.RIFT_DARK, False, points, 9)
        gfx.lines(surface, self.RIFT_GLOW, False, points, 5)
        gfx.lines(surface, WHITE, False, points, 2)

    RIFT_DUST = (235, 228, 214)
    RIFT_DEPTH = 13                 # the rift's crack runs this far under the street's edge...
    RIFT_JAG = 3                    # ...zigzagging this far either side, a tear and not a neon line
    RIFT_DUST_EVERY = 6             # a spray of grit thrown up every this many frames of the dive...
    RIFT_DUST_LIFE = 14             # ...settling in this many

    def _draw_rift_trail(self, surface, off, fade=1.0):
        """The rift from where it went under to where it is: a jagged bright crack with a white core
        down in the street, under its edge, edged dark so it holds on a bright street, newest
        brightest.  (Along the edge itself it was lost in SKYWAY's and NEON ROW's cyan edge line.)"""
        path = self.rift_path
        if len(path) < 2:
            return
        d, j = self.RIFT_DEPTH, self.RIFT_JAG
        pts = ([(wx + off, wy + d + (j if i % 2 else -j)) for i, (wx, wy) in enumerate(path[::2])]
               + [(path[-1][0] + off, path[-1][1] + d)])
        n = len(pts) - 1
        for i in range(n):
            a, b = pts[i], pts[i + 1]
            if abs(a[1] - b[1]) > 20:                   # over a pit, or up a step: no line through the air
                continue
            k = fade * (0.45 + 0.55 * (i + 1) / n)      # the old end dimmer
            if k < 0.25:
                continue
            core = 2 if k > 0.5 else 1
            gfx.line(surface, self.RIFT_DARK, a, b, 8)
            gfx.line(surface, tuple(int(c * k) for c in self.RIFT_GLOW), a, b, 5)
            gfx.line(surface, WHITE, a, b, core)

    def _draw_rift_dust(self, surface, off):
        """Grit thrown up out of the street behind it as it runs."""
        path = self.rift_path
        now = len(path) - 1
        for born in range(0, len(path), self.RIFT_DUST_EVERY):
            age = now - born
            if not 0 <= age < self.RIFT_DUST_LIFE:
                continue
            wx, wy = path[born]
            u = age / self.RIFT_DUST_LIFE
            for i in range(5):
                ang = math.radians(-160 + 28 * i + 7 * (born % 3))
                dist = 6 + 30 * u * (0.7 + 0.15 * i)
                px = wx + off + math.cos(ang) * dist
                py = wy + math.sin(ang) * dist * 0.9 + 40 * u * u
                size = max(1, round(4 * (1 - u)))
                gfx.rect(surface, self.RIFT_DARK, (px - size - 1, py - size - 1, 2 * size + 2, 2 * size + 2))
                gfx.rect(surface, self.RIFT_DUST if i % 2 else self.RIFT_GLOW, (px - size, py - size, 2 * size, 2 * size))

    def _draw_rift_bulge(self, surface, x, y, frame):
        """The street lifting over its head: a hump of broken road, lit from under."""
        lift = 4 + (frame % 2)
        hump = [(x - 26, y)] + [(x + dx, y - lift * math.cos(dx / 26 * math.pi / 2) ** 2)
                                for dx in range(-24, 25, 4)] + [(x + 26, y)]
        gfx.polygon(surface, self.RIFT_DARK, hump + [(x + 26, y + 6), (x - 26, y + 6)])
        gfx.lines(surface, self.RIFT_GLOW, False, hump, 3)
        gfx.lines(surface, WHITE, False, hump[3:-3], 1)

    def _draw_rift_eyes(self, surface, x, y):
        for ex in (x - 7, x + 7):
            gfx.circle(surface, self.RIFT_DARK, (ex, y + 15), 6)
            gfx.circle(surface, self.RIFT_EYES, (ex, y + 15), 4)
            gfx.circle(surface, WHITE, (ex, y + 15), 2)

    def _draw_phase(self, surface, feet, frame):
        """Under the street it is a crack that runs with it, its eyes in it; stopped, the crack
        spreads under a column of light that fills to the height it will reach; then it comes
        up through the street, out of that column."""
        x, y = feet
        w, h = PHASE_ERUPT_WIDTH, PHASE_ERUPT_HEIGHT
        mark = self.marking
        off = x - self.world_x
        if self.buried and mark is None:
            gfx.blit(surface, alpha_ellipse(96, 22, (*self.RIFT_GLOW, 110)), (x - 48, y - 8))
            self._draw_rift_trail(surface, off)
            self._draw_rift_dust(surface, off)
            self._draw_rift_bulge(surface, x, y, frame)
            self._draw_rift_eyes(surface, x, y)
            return
        if self.buried:
            if mark < 0.4:                              # the line it ran by, fading as the mark fills
                self._draw_rift_trail(surface, off, 1.0 - mark / 0.4)
            # The mark: where it will come up, how wide and how high, filling as the time runs out
            spread = w // 2 + int(26 * mark)
            self._draw_crack(surface, x, y, -spread, spread)
            for side in (-1, 1):                        # ...the cracks breaking up out of the street
                gfx.line(surface, self.RIFT_DARK, (x + side * 8, y + 4), (x + side * (14 + int(10 * mark)), y - 8), 5)
                gfx.line(surface, self.RIFT_GLOW, (x + side * 8, y + 4), (x + side * (14 + int(10 * mark)), y - 8), 2)
            full = max(4, int(h * mark) // 4 * 4)
            # ...in its own violet and without a frame: outlined in the street's cyan it was a crate
            gfx.blit(surface, alpha_rect(w, h, (*self.RIFT_EYES, 60)), (x - w // 2, y - h))
            gfx.blit(surface, alpha_rect(w, full, (*self.RIFT_EYES, 150)), (x - w // 2, y - full))
            gfx.line(surface, WHITE, (x - w // 2, y - full), (x + w // 2, y - full), 2)
            for i in range(2):                          # two chevrons over it, pointing up
                top = y - h - 14 - 12 * i - int(6 * mark)
                tips = [(x - 12, top + 8), (x, top), (x + 12, top + 8)]
                gfx.lines(surface, self.RIFT_DARK, False, tips, 6)
                gfx.lines(surface, WHITE if i == 0 else self.RIFT_EYES, False, tips, 3)
            self._draw_rift_eyes(surface, x, y)
            return
        # Coming up: thrown up a pillar of its own light, the street thrown up with it
        up = 1.0 - (self.ability_timer - 1) / PHASE_ERUPT_FRAMES
        y = int(self.erupt_y)                           # the street: its feet are on their way up
        gfx.blit(surface, alpha_rect(w, h, (*self.RIFT_EYES, 120)), (x - w // 2, y - h))
        gfx.blit(surface, alpha_rect(w // 3, h, (255, 255, 255, 130)), (x - w // 6, y - h))
        fill, edge_col = self._palette(0.0)
        self._blit_sprite(surface, feet, phantom_frame(fill, edge_col, frame, 0, 0, False))
        self._draw_eyes(surface, feet, 0, WHITE, 4, 160, False)
        self._draw_crack(surface, x, y, -w // 2 - 26, w // 2 + 26)
        for side in (-1, 1):                            # the street thrown up either side of it
            for i in range(3):
                reach = 14 + 9 * i + int(18 * up)
                gfx.line(surface, self.RIFT_GLOW, (x + side * (10 + 6 * i), y), (x + side * reach, y - int((34 - 8 * i) * up)), 3)

    # Pulsing colours are stepped, so the baked frames stay a small, fixed set.
    PULSE_STEPS = 6
    is_echo = False     # the split's second Phantom: it chases and catches, nothing more

    def _palette(self, t):
        """(body, edge) colours for its current state — distinct per mode."""
        def stepped(speed):
            return round(abs(math.sin(t * speed)) * self.PULSE_STEPS) / self.PULSE_STEPS
        if self.rage_active:
            # Rage mode: pulsing electric blue/black to contrast base red
            return (10, 10, min(255, 80 + int(stepped(12) * 175))), (50, 50, 255)
        if self.phase_shift_active:
            # Phase shift: ghostly purple
            pulse = stepped(6)
            return (min(255, 120 + int(pulse * 135)), 20, min(255, 180 + int(pulse * 75))), NEON_PURPLE
        if self.current_ability == 'stealth':
            return (50, 20, 70), (100, 50, 150)          # fading in or out: dark shadow
        if self.stunned > 0:
            return (80, 80, 80), NEON_RED                  # grey when stunned
        return (min(255, 100 + int(self.difficulty) * 20), 40, 40), NEON_RED

    @staticmethod
    def _blit_sprite(surface, feet, sprite, flip=False):
        anchor = SPRITE_W - ANCHOR_X if flip else ANCHOR_X
        gfx.blit(surface, sprite, (feet[0] - anchor, feet[1] - ANCHOR_Y))

    @staticmethod
    def _draw_eyes(surface, feet, step, colour, radius, glow_alpha, flip=False):
        """Two eyes burning out of the hood, with a glow around each."""
        for ex, ey in eye_positions(step):
            x, y = feet[0] + (-ex if flip else ex), feet[1] + ey
            box = radius * 4
            glow_alpha = glow_alpha // 20 * 20          # stepped, so the glows stay cached
            gfx.blit(surface, glow_circle(box, radius * 2, (*colour, glow_alpha)), (x - box // 2, y - box // 2))
            gfx.circle(surface, colour, (x, y), radius)
            gfx.circle(surface, WHITE, (x, y), max(1, radius // 2))

    SHOT_CHARGE_STEPS = 8           # sizes the charging ball is drawn at, so its glows stay cached

    def _draw_shot_charge(self, surface, feet):
        """A charging shot: a ball swelling at its front, the air around it drawn in.

        Drawn the colour of the shot it becomes, at the height it leaves from, on the
        side it will leave by -- so the tell says what, where and when.  Drawn in stealth
        too: a charging shot is the one time a stealthed Phantom shows itself plainly.
        """
        if not self.shot_charge:
            return
        k = 1 - self.shot_charge / PHANTOM_SHOT_TELL_FRAMES          # 0 -> 1 over the wind-up
        k = round(k * self.SHOT_CHARGE_STEPS) / self.SHOT_CHARGE_STEPS
        colour = Fireball.TAIL[False][0]
        side = 1 if self.facing > 0 else -1
        x, y = feet[0] + side * (self.width // 2 + 8), int(self.y - self.height // 2)
        radius = int(3 + 7 * k)
        box = radius * 6
        gfx.blit(surface, glow_circle(box, radius * 3, (*colour, int(40 + 90 * k))), (x - box // 2, y - box // 2))
        reach = 10 + 34 * (1 - k)                                      # the sparks close in as it fills
        for i in range(4):
            a = i * math.pi / 2 + k * 2.4
            gfx.circle(surface, colour, (int(x + math.cos(a) * reach), int(y + math.sin(a) * reach)), 2)
        gfx.circle(surface, colour, (x, y), radius)
        gfx.circle(surface, WHITE, (x, y), max(1, int(radius * 0.55)))

    show_announcement = True        # the Game clears this when another banner has the slot
    BANNER_Y, BANNER_H = 75, 70     # the band across the top it is drawn in; tips keep out of it
    BANNER_SIZES = (52, 28)         # its two lines: the ability, and what it means
    BANNER_LINE_Y = (8, 44)         # where each starts, down from the band's top
    BANNER_MIN_SIZE = 14
    BANNER_SHRINK = 0.94            # a step down in size, taken until the words fit
    banner_span = None              # (left, right) the HUD leaves free across the band; the Game sets it
    rng = random                    # where its shots are rolled: SimCore hands it the run's own stream
    pilot = None                    # a person's PhantomPad when a person plays it (SimCore._build_phantom)
    sprint_fuel = VERSUS_SPRINT_S * 60      # frames of sprint left in a person's Phantom's tank
    sprint_dry = False              # ...run dry with DASH still held

    @staticmethod
    def ability_text(announce):
        """(colour, what it means) for an ability's banner, its numbers from the tuning."""
        return {
            'STEALTH MODE!': (NEON_PURPLE, 'PHANTOM FADES OUT: WATCH AND LISTEN!'),
            'RAGE BURST!': (NEON_RED, f'PHANTOM SPEED x{RAGE_SPEED_MULT:g}!'),
            'PHASE SHIFT!': (NEON_BLUE, "IT'S UNDER THE STREET: STAY OFF ITS MARK!"),
        }.get(announce, (NEON_RED, ''))

    @classmethod
    def banner_lines(cls, announce):
        """The banner's lines of words: the ability, and what it means if it has a meaning."""
        return [words for words in (f"!!  {announce}  !!", cls.ability_text(announce)[1]) if words]

    @classmethod
    def banner_fit(cls, announce, span=None):
        """(centre x, [each line's size]) for an ability's banner.  It is written at full size
        across the middle of the screen where the HUD leaves that free; with the power-up chips
        up it is centred in the *span* they leave and made as small as fits it, because the
        chips sit in the band's own rows and the words used to be written through them."""
        lines, sizes = cls.banner_lines(announce), list(cls.BANNER_SIZES)
        widest = lambda: max(get_font(size).size(words)[0] for words, size in zip(lines, sizes))
        left, right = span or (0, WIDTH)
        if WIDTH // 2 - widest() / 2 >= left and WIDTH // 2 + widest() / 2 <= right:
            return WIDTH // 2, sizes[:len(lines)]
        while widest() > right - left and min(sizes) > cls.BANNER_MIN_SIZE:
            sizes = [max(cls.BANNER_MIN_SIZE, int(size * cls.BANNER_SHRINK)) for size in sizes]
        return (left + right) // 2, sizes[:len(lines)]

    @classmethod
    def banner_box(cls, announce, span=None):
        """The rect an ability's banner writes its words in."""
        cx, sizes = cls.banner_fit(announce, span)
        boxes = [pygame.Rect((0, 0), get_font(size).size(words))
                 for words, size in zip(cls.banner_lines(announce), sizes)]
        for box, dy in zip(boxes, cls.BANNER_LINE_Y):
            box.midtop = (cx, cls.BANNER_Y + dy)
        return boxes[0].unionall(boxes[1:])

    def _draw_announcement(self, surface):
        """Full-width banner naming the ability the Phantom just used."""
        if self.announce_timer > 0 and self.show_announcement:
            frac = self.announce_timer / 90.0  # 1.0 at start, 0 at end
            alpha = min(255, int(frac * 400))  # quick fade-in, slow fade-out

            ab_col, _ = self.ability_text(self.ability_announce)

            # Full-width banner background
            banner_h, banner_y = self.BANNER_H, self.BANNER_Y
            banner_s = gfx.surface((WIDTH, banner_h), pygame.SRCALPHA)
            # Dark tinted background strip
            gfx.rect(banner_s, (0, 0, 0, min(255, int(180 * frac))),
                             (0, 0, WIDTH, banner_h))
            # Colored accent lines top and bottom
            line_alpha = min(255, int(255 * frac))
            gfx.line(banner_s, (*ab_col, line_alpha), (0, 0), (WIDTH, 0), 3)
            gfx.line(banner_s, (*ab_col, line_alpha), (0, banner_h - 1), (WIDTH, banner_h - 1), 3)
            # Pulsing glow strip
            t_now = pygame.time.get_ticks() / 1000
            pulse = abs(math.sin(t_now * 6)) * 0.5 + 0.5
            glow_strip = gfx.surface((WIDTH, banner_h), pygame.SRCALPHA)
            glow_strip.fill((*ab_col, int(15 * pulse * frac)))
            gfx.blit(banner_s, glow_strip, (0, 0))
            gfx.blit(surface, banner_s, (0, banner_y))

            # The ability, large, and what it means under it: fitted clear of the HUD (banner_fit)
            cx, sizes = self.banner_fit(self.ability_announce, self.banner_span)
            inks = ((ab_col, alpha), (WHITE, min(255, int(alpha * 0.85))))
            for words, size, dy, (colour, a) in zip(self.banner_lines(self.ability_announce), sizes,
                                                    self.BANNER_LINE_Y, inks):
                txt = get_font(size).render(words, True, colour)
                txt.set_alpha(a)
                gfx.blit(surface, txt, (cx - txt.get_width() // 2, banner_y + dy))


# ============================================================================
# CYBER GUN — Enemy turret that appears at 30s, tracks player, shoots after
#              a decreasing no-damage window (20s -> 15s -> 10s with difficulty)
# ============================================================================

class CyberGun:
    """A high-tech turret on the right edge of the screen.
    - Appears after 30 seconds of game time.
    - Moves along Y axis, constantly matching the player's height.
    - Fire threshold scales: 20s at diff 0, down to 10s at diff 8+.
    """
    GUN_SCREEN_X = WIDTH - 40  # Body center X on screen when fully visible

    def __init__(self):
        self.active = False
        self.y = HEIGHT // 2
        self.target_y = HEIGHT // 2
        self.width = 50
        self.height = 60
        self.projectiles = []  # its shots, in the world (see shot())
        self.appear_time = float('inf')     # the run's clock when it comes: set by whoever brings it (SimCore._bring_threats)
        self.base_threshold = CYBER_GUN_THRESHOLD_S
        self.no_damage_threshold = CYBER_GUN_THRESHOLD_S
        self.last_damage_time = 0.0
        self.last_player_health = 100
        self.charge_timer = 0
        self.charge_max = CYBER_GUN_CHARGE_FRAMES
        self.appear_anim = 0.0
        self.lock_y = None              # the height it will fire along, from the frame its charge begins
        self.volley_left = 0            # shots still to come in this volley, after the one charging

    def update(self, game_time, player, cam_x, particles, sound, difficulty=0):
        self._difficulty = difficulty  # Store for _fire speed scaling
        # Scale threshold: 20s at diff 0 -> 10s at diff 8
        self.no_damage_threshold = max(CYBER_GUN_THRESHOLD_MIN_S,
                                       self.base_threshold - difficulty * CYBER_GUN_THRESHOLD_PER_LEVEL)

        if not self.active:
            if game_time >= self.appear_time:
                self.active = True
                self.last_damage_time = game_time
                self.last_player_health = player.health
                self.appear_anim = 0.0
            else:
                return

        # Slide-in animation
        if self.appear_anim < 1.0:
            self.appear_anim = min(1.0, self.appear_anim + 0.02)

        # Where you are on the screen, for the reticle it puts on you as it charges
        self._player_at = (player.world_x - cam_x, player.y - player.height // 2)
        # It follows the runner's height while it watches; charging, it is locked on a line
        self.target_y = player.y - player.height // 2
        if self.lock_y is None:
            self.y += (self.target_y - self.y) * 0.08
        else:
            self.y += (self.lock_y - self.y) * CYBER_GUN_LOCK_EASE
        self.y = max(60, min(HEIGHT - 80, self.y))

        # Detect damage — if player health decreased, reset timer, and a volley is called off
        if player.health < self.last_player_health:
            self.last_damage_time = game_time
            self.charge_timer, self.volley_left, self.lock_y = 0, 0, None
        self.last_player_health = player.health

        # Fire logic
        time_since_damage = game_time - self.last_damage_time
        if time_since_damage >= self.no_damage_threshold:
            if self.charge_timer == 0:      # the charge begins: locked where the runner is now
                self._lock()
                self.volley_left = 1 if difficulty >= CYBER_GUN_VOLLEY_FROM_LEVEL else 0
            if self.charge_timer < self.charge_max:
                self.charge_timer += 1
            else:
                self.y = self.lock_y
                self._fire(player, cam_x, sound, particles)
                if self.volley_left > 0:    # the next of the volley: locked afresh, and soon
                    self.volley_left -= 1
                    self._lock()
                    self.charge_timer = self.charge_max - CYBER_GUN_VOLLEY_GAP_FRAMES + 1
                else:
                    self.last_damage_time = game_time
                    self.charge_timer, self.lock_y = 0, None
        else:
            self.charge_timer, self.lock_y = 0, None

        # The shots fly through the world at the pace they were fired at.  They used to live
        # on the screen, so a dash that threw the camera forward carried them with it and
        # they looked to fly backwards.
        for proj in self.projectiles[:]:
            ahead = proj['wx'] - player.world_x
            proj['wx'] += proj['vx']
            proj['life'] -= 1
            dx = proj['wx'] - player.world_x
            dy = proj['y'] - (player.y - player.height // 2)
            crossed = ahead > 0 >= dx           # went through the runner between two frames
            if (abs(dx) < 25 or crossed) and abs(dy) < 30 and player.invincible == 0:
                if not player.absorb():
                    player.take_hit(CYBER_GUN_DAMAGE, 'cyber_gun')
                    player.invincible = SHOT_INVINCIBLE_FRAMES
                    sound.play('damage')
                    particles.emit(player.world_x, player.y - player.height // 2,
                                   10, (255, 0, 80), speed=(2, 6), life=(10, 25), size=(2, 6))
                self.projectiles.remove(proj)
                continue
            if proj['life'] <= 0 or proj['wx'] - cam_x < -100:
                self.projectiles.remove(proj)

    def _lock(self):
        """Lock the line it will fire along: the runner's height now, as far as it can turn."""
        self.lock_y = max(60, min(HEIGHT - 80, self.target_y))

    def sight_line(self):
        """The height of the line it is locked on, while it charges; else None."""
        return self.lock_y if self.active and self.charge_timer > 0 else None

    def _fire(self, player, cam_x, sound, particles):
        """Fire a projectile from the barrel tip."""
        # Barrel tip screen X
        gun_x = WIDTH + 50 - int((WIDTH + 50 - self.GUN_SCREEN_X) * self.appear_anim)
        barrel_tip_x = gun_x - 35
        # Scale projectile speed with difficulty (matches game speed scaling).  Its pace
        # through the world is set against the street's: a runner held back to the street's
        # pace sees it cross the screen at CYBER_GUN_SHOT_SPEED, as it always did, and a
        # runner at full speed meets it faster, by the gap between full speed and the street.
        speed_mult = speed_factor(self._difficulty)
        street = getattr(player, 'scroll_speed', BASE_SCROLL_SPEED * speed_mult)
        self.projectiles.append(self.shot(barrel_tip_x + cam_x, self.y, street - CYBER_GUN_SHOT_SPEED * speed_mult))
        sound.play('shoot')
        particles.emit(barrel_tip_x + cam_x, self.y, 10, (255, 0, 100),
                       speed=(3, 7), life=(8, 18), size=(2, 6), angles=(150, 210))

    @staticmethod
    def shot(wx, y, vx, life=200):
        """A shot at world x *wx*, moving *vx* px a frame through the world."""
        return {'wx': float(wx), 'y': y, 'vx': vx, 'life': life}

    @staticmethod
    def world_x(proj):
        return proj['wx']

    def charge(self):
        """How far into its charge it is: 0 idle, 1 about to fire."""
        return self.charge_timer / self.charge_max if self.charge_timer > 0 else 0.0

    def lock_on(self):
        """The reticle it puts on its line while it charges, as (x, y, radius) on the screen, or None.

        Its only warning used to be its own barrel tip glowing at the edge of the screen, out
        of the way of where you are looking.  This one is where you are looking -- at the
        runner's place on the screen, on the line it is locked on -- and closes as the shot comes.
        """
        if not self.active or self.charge_timer <= 0 or not hasattr(self, '_player_at') or self.lock_y is None:
            return None
        return self._player_at[0], self.lock_y, int(46 - 26 * self.charge())

    def draw(self, surface, cam_x, t):
        """A sentinel eye in a broken ring of light, turning faster as it charges."""
        if not self.active:
            return
        charge = self.charge()
        gx = WIDTH + 50 - int((WIDTH + 50 - self.GUN_SCREEN_X) * self.appear_anim) - 6
        gy = int(self.y + math.sin(t * 2.2) * 3)
        locked = hl.mix(hl.VIOLET, hl.LOCKED, charge)
        reticle = self.lock_on()
        if reticle is not None:
            px, py, r = reticle
            # Its sight line, from the eye to the far edge: thin at first, solid as the shot comes
            for x in range(0, gx - 24, 28):
                gfx.line(surface, locked, (x, py), (x + 8 + int(18 * charge), py), 1 + int(2 * charge))
            spin = t * (2 + 6 * charge)
            for q in range(4):
                a0 = spin + q * math.pi / 2
                gfx.arc(surface, locked, (px - r, py - r, 2 * r, 2 * r), a0, a0 + 0.8, 2)
            gfx.line(surface, locked, (px - r - 8, py), (px - r + 4, py), 2)
            gfx.line(surface, locked, (px + r - 4, py), (px + r + 8, py), 2)
        hl.add(surface, hl.soft_dot(44, hl.mul(hl.VIOLET, 0.25 + 0.3 * charge)), (gx - 44, gy - 44))
        spin = t * (1.2 + 5 * charge)
        for q in range(3):
            a0 = spin + q * 2 * math.pi / 3
            gfx.arc(surface, hl.VIOLET, (gx - 30, gy - 30, 60, 60), a0, a0 + 1.5, 3)
        for q in range(6):
            a = -spin * 0.7 + q * math.pi / 3
            gfx.line(surface, hl.mul(hl.VIOLET, 0.8), (gx + math.cos(a) * 36, gy + math.sin(a) * 36),
                     (gx + math.cos(a) * 41, gy + math.sin(a) * 41), 2)
        gfx.circle(surface, (22, 10, 36), (gx, gy), 19)
        gfx.circle(surface, locked, (gx - 3, gy), 11 - int(4 * charge))     # the pupil narrows
        gfx.circle(surface, (255, 235, 255), (gx - 5, gy - 2), 3)
        gfx.circle(surface, (120, 60, 180), (gx, gy), 19, 1)
        # Its shots: rings of light, with the ghosts of where they were behind them
        for proj in self.projectiles:
            px, py = proj['wx'] - cam_x, proj['y']
            if not -60 < px < WIDTH + 200:
                continue
            for g in range(1, 5):
                gfx.circle(surface, hl.mul(hl.VIOLET, 0.8 - g * 0.17), (px + g * 22, py), 10 - g, 1)
            hl.add(surface, hl.soft_dot(18, hl.mul(hl.VIOLET, 0.8)), (px - 18, py - 18))
            gfx.circle(surface, (255, 220, 255), (px, py), 10, 3)
            gfx.circle(surface, WHITE, (px, py), 3)


# ============================================================================
# HELI-BOMBER — Helicopter that tracks player and drops bombs
# ============================================================================

class HeliBomb:
    """A bomb aimed at where the player will be when it lands.

    It falls for exactly FALL_FRAMES onto a marked spot and explodes on impact.
    The old bomb aimed roughly ahead, sat on a 0.9 s fuse and exploded for a
    single frame: it hit a careful test player once in 80 runs.  Now the marker
    says where, the fall says when, and the answer is to change speed or jump.
    """
    FALL_FRAMES = BOMB_FALL_FRAMES

    def __init__(self, start_x, start_y, target_x, target_y):
        self.start_x, self.start_y = float(start_x), float(start_y)
        self.world_x, self.y = self.start_x, self.start_y
        self.target_x, self.target_y = float(target_x), float(target_y)
        self.frame = 0
        self.falling = True
        self.exploded = False
        self.active = True
        self.blast_radius = BOMB_BLAST_RADIUS
        self.damage = BOMB_DAMAGE
        self.crossed = False            # its blast has been looked at for a Phantom in it (SimCore._crossfire)
        self.explosion_timer = 0
        self.explosion_max = 30  # 0.5 second explosion visual

    def update(self, player, particles, sound, cam_x):
        if not self.active:
            return
        if self.falling:
            self.frame += 1
            f = self.frame / self.FALL_FRAMES
            self.world_x = self.start_x + (self.target_x - self.start_x) * f
            self.y = self.start_y + (self.target_y - self.start_y) * f * f   # accelerating
            if self.frame >= self.FALL_FRAMES:
                self.falling = False
                self._explode(player, particles, sound)
        else:
            self.explosion_timer += 1
            if self.explosion_timer >= self.explosion_max:
                self.active = False

    def _explode(self, player, particles, sound):
        self.exploded = True
        self.explosion_timer = 0
        sound.play('explosion')
        particles.emit(self.world_x, self.y, 25, NEON_ORANGE,
                      speed=(3, 9), life=(15, 35), size=(3, 10), angles=(0, 360))
        particles.emit(self.world_x, self.y, 15, NEON_RED,
                      speed=(2, 6), life=(10, 25), size=(2, 7), angles=(0, 360))
        particles.emit(self.world_x, self.y, 10, NEON_YELLOW,
                      speed=(1, 4), life=(8, 18), size=(1, 4), angles=(0, 360))
        dx = player.world_x - self.world_x
        dy = (player.y - player.height // 2) - self.y
        if math.hypot(dx, dy) < self.blast_radius and player.invincible == 0:
            if not player.absorb():
                player.take_hit(self.damage, 'bomb')
                player.invincible = SHOT_INVINCIBLE_FRAMES
                sound.play('damage')

    def draw(self, surface, cam_x, t):
        if not self.active:
            return
        if self.falling:
            # The landing spot: a ring projected on the road, filling in as the bomb comes down
            f = self.frame / self.FALL_FRAMES
            tx, ty = int(self.target_x - cam_x), int(self.target_y)
            r = self.blast_radius
            if -2 * r < tx < WIDTH + 2 * r:
                step = min(8, int(f * 8))
                ring = hl.marker_ring(r, hl.mix(hl.VIOLET, hl.LOCKED, step / 8), step)
                gfx.blit(surface, ring, (tx - r - 2, ty - r // 4 - 2))
            sx = self.world_x - cam_x
            if -50 < sx < WIDTH + 50:
                y = self.y - 10
                hl.add(surface, hl.soft_dot(14, hl.mul(hl.VIOLET, 0.6)), (sx - 14, y - 14))
                gfx.circle(surface, (30, 22, 50), (sx, y), 8)
                gfx.ellipse(surface, (255, 220, 255), (sx - 12, y - 3 + math.sin(t * 8) * 2, 24, 6), 1)
                gfx.circle(surface, (255, 60, 140), (sx, y), 3)
        else:
            sx = self.world_x - cam_x
            exp_frac = self.explosion_timer / self.explosion_max
            ring_r = int(self.blast_radius * exp_frac)
            ring_alpha = int(200 * (1 - exp_frac))
            if ring_r > 0 and ring_alpha > 0 and -ring_r < sx < WIDTH + ring_r:
                exp_s = gfx.surface((ring_r * 2, ring_r * 2), pygame.SRCALPHA)
                gfx.circle(exp_s, (*NEON_ORANGE, ring_alpha), (ring_r, ring_r), ring_r)
                gfx.circle(exp_s, (*NEON_YELLOW, min(255, ring_alpha + 30)),
                                   (ring_r, ring_r), max(1, ring_r // 2))
                gfx.blit(surface, exp_s, (int(sx - ring_r), int(self.y - ring_r)))
            core_r = int(20 * (1 - exp_frac))
            if core_r > 0:
                gfx.circle(surface, WHITE, (int(sx), int(self.y)), core_r)


class HeliBomber:
    """Helicopter that appears above the player and drops bombs periodically.
    - Appears 30 seconds after CyberGun activates.
    - Tracks player X position at the top of the screen.
    - Drops bombs every 20s, down to 10s by difficulty 8 and 6s by difficulty 24.
    """
    def __init__(self):
        self.active = False
        self.world_x = 0.0
        self.y = 55.0  # Near top of screen
        self.appear_time = float('inf')     # as the Cyber Gun's
        self.bombs = []
        self.drop_timer = 0.0
        self.base_drop_interval = HELI_DROP_INTERVAL_S
        self.appear_anim = 0.0
        self.body_bob = 0.0
        self._difficulty = 0
        self.screen_x = float(HELI_SCREEN_X)   # where it flies on the screen; world_x follows (place)

    def update(self, game_time, player, cam_x, particles, sound, difficulty=0, platforms=()):
        self._difficulty = difficulty

        if not self.active:
            if game_time >= self.appear_time:
                self.active = True
                self.screen_x = float(HELI_SCREEN_X)
                self.world_x = cam_x + self.screen_x
                self.drop_timer = game_time
                self.appear_anim = 0.0
            else:
                # Still update any existing bombs
                for bomb in self.bombs[:]:
                    bomb.update(player, particles, sound, cam_x)
                    if not bomb.active:
                        self.bombs.remove(bomb)
                return

        # Slide-in animation
        if self.appear_anim < 1.0:
            self.appear_anim = min(1.0, self.appear_anim + 0.015)

        # Hold a place on the screen ahead of the player, drifting slowly about it.  The
        # camera already follows smoothly, so a dash carries the drone with the street
        # instead of flinging it after the player.  Its bombs are aimed where the player
        # will be, wherever it is (_drop_bomb).
        drift = HELI_DRIFT_PX * math.sin(2 * math.pi * game_time / HELI_DRIFT_PERIOD_S)
        self.screen_x += (HELI_SCREEN_X + drift - self.screen_x) * 0.02   # eased: never a jump
        self.body_bob += 0.08

        drop_interval = self.drop_interval(difficulty)

        # Drop bomb
        time_since_drop = game_time - self.drop_timer
        if time_since_drop >= drop_interval:
            self._drop_bomb(player, cam_x, sound, particles, platforms)
            self.drop_timer = game_time

        # Update bombs
        for bomb in self.bombs[:]:
            bomb.update(player, particles, sound, cam_x)
            if not bomb.active:
                self.bombs.remove(bomb)

    def place(self, cam_x):
        """Put it in the world where it flies on the screen, once the camera has moved this
        frame: placed before, it was a frame behind the camera, and a dash showed it."""
        if self.active:
            self.world_x = cam_x + self.screen_x

    def drop_interval(self, difficulty):
        """Seconds between bombs.  Keeps shortening after difficulty 8, when
        everything else has levelled off, until it reaches 6s."""
        return max(HELI_DROP_INTERVAL_MIN_S, self.base_drop_interval - HELI_DROP_FASTER_PER_LEVEL * min(difficulty, 8.0)
                   - HELI_DROP_LATE_PER_LEVEL * max(0.0, difficulty - 8.0))

    def next_drop_in(self, game_time, difficulty):
        """Seconds until it lets go of its next bomb; inf while it is not up."""
        if not self.active:
            return float('inf')
        return self.drop_interval(difficulty) - (game_time - self.drop_timer)

    def _drop_bomb(self, player, cam_x, sound, particles, platforms=()):
        """Bomb the spot the player will reach in HeliBomb.FALL_FRAMES at their current
        speed, on the highest surface there that is not above their feet."""
        speed = max(player.vx, player.scroll_speed)   # vx is 0 for a frame against a wall
        target_x = player.world_x + speed * HeliBomb.FALL_FRAMES
        tops = [pl.y for pl in platforms
                if pl.x <= target_x <= pl.x + pl.width and pl.y >= player.y - 40]
        target_y = min(tops) if tops else GROUND_Y
        self.bombs.append(HeliBomb(self.world_x, self.y + 15, target_x, target_y))
        sound.play('shoot')
        particles.emit(self.world_x, self.y + 15, 6, NEON_ORANGE,
                       speed=(1, 3), life=(8, 15), size=(2, 4), angles=(60, 120))

    def draw(self, surface, cam_x, t):
        # Always draw bombs even if heli isn't active yet
        for bomb in self.bombs:
            bomb.draw(surface, cam_x, t)

        if not self.active:
            return

        sx = self.world_x - cam_x
        # Slide in from the top, with a gentle hover
        x = sx
        y = -80 + int((80 + self.y) * self.appear_anim) + math.sin(self.body_bob) * 4
        if not -160 < sx < WIDTH + 160:
            return
        k = 1.35                                # the drone's scale

        def at(dx, dy):
            return (x + dx * k, y + dy * k)
        # A quad-rotor drone in the sentinel's violet: it was a cyan helicopter, the
        # player's own colour, and nothing tied it to its bombs.  Four arms, two rotors
        # near you and two beyond, each a disc of blur with a glint going round it.
        for rdx, rdy, near in ((-46, -10, False), (46, -12, False), (-54, -4, True), (54, -6, True)):
            rx, ry = at(rdx, rdy)
            col = (90, 84, 130) if near else (60, 54, 90)
            gfx.line(surface, col, (x, y), (rx, ry + 4), 5 if near else 4)
            gfx.rect(surface, col, (rx - 5, ry, 10, 10), border_radius=2)
            hl.add(surface, hl.soft_dot(7, hl.mul(hl.VIOLET, 0.9)), (rx - 7, ry + 3))
            w = int((52 if near else 44) * k)
            gfx.blit(surface, hl.rotor_disc(w, 70 if near else 45), (rx - w / 2, ry - 7))
            g = math.cos(t * 30 + rdx) * w / 2.2
            gfx.line(surface, (230, 240, 255), (rx + g - 5, ry - 1), (rx + g + 5, ry - 1), 2)
        # The pod, and the eye scanning under it
        pod = [at(-22, -8), at(22, -8), at(28, 2), at(16, 14), at(-16, 14), at(-28, 2)]
        gfx.polygon(surface, (30, 22, 50), pod)
        gfx.polygon(surface, hl.VIOLET, pod, 2)
        gfx.rect(surface, (14, 8, 24), (*at(-14, 2), 28 * k, 7 * k), border_radius=3)
        ex, ey = at(math.sin(t * 1.7) * 9, 5.5)
        hl.add(surface, hl.soft_dot(11, (255, 60, 120)), (ex - 11, ey - 11))
        gfx.circle(surface, (255, 200, 220), (ex, ey), 2)
        # Its next bomb, held in a cradle of light until it lets go
        if not any(b.falling and b.frame < 10 for b in self.bombs):
            bx, by = at(0, 22)
            gfx.circle(surface, hl.mul(hl.VIOLET, 0.8), (bx, by), 9, 1)
            gfx.circle(surface, (40, 30, 60), (bx, by), 6)



# ============================================================================
# INFINITE WORLD GENERATOR — Reachable platforms, uniform coins
# ============================================================================

# Physics-based jump height calculation
_MAX_JUMP_HEIGHT = int((PLAYER_JUMP_POWER ** 2) / (2 * GRAVITY))  # ~140 pixels
_SAFE_JUMP_HEIGHT = int(_MAX_JUMP_HEIGHT * 0.70)  # ~98 pixels — comfortable margin
_PLATFORM_CEILING = GROUND_Y - _SAFE_JUMP_HEIGHT * 2  # Absolute highest any platform can be

# The player's body, for the level-safety rules below.  Must match Player
# (tests/test_level_generation.py checks it).
_PLAYER_W, _PLAYER_H = 30, 50
# Clear floor the player needs beside anything that forces a jump: their own
# width plus a margin.  With less, a player can end up standing under the end
# of a ledge with a wall in front -- every jump hits the ledge, the wall cannot
# be passed, and there is no way back.
_JUMP_CLEARANCE = _PLAYER_W + 20

# Frames a full jump spends in the air, and how far past a wall a full-speed
# jump over it can come down (with a margin), at the starting speed.
_JUMP_AIRTIME = 2 * abs(PLAYER_JUMP_POWER) / GRAVITY
_LANDING_REACH = _JUMP_AIRTIME * BASE_SCROLL_SPEED * FULL_SPEED_MULT * 1.2

# Coins sit on one grid anchored to the world: exactly this far apart
# everywhere, across chunk boundaries and whatever the layout below them.
# 400px keeps the coin rate close to the old layout's ~2.2 per 800px chunk.
_COIN_Y_ABOVE_SURFACE = 45  # Coins float this many pixels above their surface
_COIN_AIR_LIFT = 60         # ...and this much higher again over a gap, on a jump's path
_COIN_CLEARANCE = 20        # a coin this near a wall or ledge edge sits on top of it, not beside it
_ARC_OVERHANG = 45          # a gap's arc of coins starts and ends this far past its edges


class InfiniteWorldGenerator:
    def __init__(self, rng=None):
        # Every draw it makes is from *rng*: a run's own stream, which SimCore hands it, so nothing
        # else in the process (drawing, another run) can change the street.  Built alone, as the
        # tests build it, it draws from Python's.
        self.rng = random if rng is None else rng
        self.platforms = []; self.coins = []; self.powerups = []
        self.obstacles = []
        self.pads = []                  # launch pads: the way up to the skyline
        self.vents = []                 # updraft vents: the other way up, at your own pace
        self.columns = []               # (left, right) over each: kept clear of ledges
        self.generated_chunks = set()
        self.allowed_obstacle_types = []  # What a chunk may hold; the calendar's by chunk when it is on
        self.calendar = False           # Set by SimCore: walls and spikes start by distance (WALLS_FROM_CHUNK)
        self.player_health_ratio = 1.0  # Set by Game; used for heal powerup spawning
        self.heal_wait = 0              # chunks made since the runner was hurt without a heal in them
        self.speed_factor = 1.0         # Set by SimCore: speed_factor() the next chunks will be played at
        self.gaps = []                  # (left, right) of each gap in the ground, for spacing obstacles
        self.routes = []                # (left, right) of each rooftop run: its coins replace the grid's
        self.trails = []                # (left, right) of each coin trail over a gap: likewise
        self.lures = []                 # (left, right) of each bulkhead: its ledge's reward will replace the grid's
        self.keep_clear = []            # (left, right) of street that stays whole and empty: a bulkhead and its drop
        self.lasers = []                # laser gates: the street's, from the second district
        self.since_bulkhead = 0         # chunks since the last one: past BULKHEAD_EVERY_MAX, room is made for one
        self.fixed = None               # a seeded level's own stream (the Daily Run); None as usual

    def seed_level(self, seed):
        """Make this a fixed level: the same chunks for everyone, however they play.

        Generation draws from its own random stream, and hazards unlock by how far
        into the level a chunk is rather than by when it is reached.  Otherwise the
        Phantom's shots, which share the global stream, and the player's pace
        would reshape the level from one attempt to the next.
        """
        self.fixed = random.Random(seed)

    def landing_reach(self):
        """How far past a wall a jump over it can land, at the speed being played."""
        return int(_LANDING_REACH * self.speed_factor)

    # Two of the places Holdback pays (tests/test_holdback_worth.py measures them, and the
    # in-run Holdback tip fires before them): one definition of each, read by both.
    def rooftop_runs(self):
        """Each rooftop run, its roofs left to right: the roofs a full-speed jump overshoots.
        Not the skyline past a pad or a vent, which is laid out for a full-speed throw."""
        runs = {}
        for roof in sorted((p for p in self.platforms if p.route), key=lambda p: p.x):
            runs.setdefault(roof.chunk_id, []).append(roof)
        return list(runs.values())

    def coin_arcs(self):
        """Each gap's arc of coins, as ((left, right) of the arc, (left, right) of its gap):
        a jump flatter and shorter than a full-speed one, traced in coins."""
        out = []
        for left, right in self.trails:
            coins = [c for c in self.coins if c.kind == 'trail' and left <= c.x <= right]
            gap = next(((l, r) for l, r in self.gaps if left <= l and r <= right), None)
            if coins and gap:
                out.append(((left, right), gap))
        return out

    def _clear_of_gaps(self, x, otype='barrier'):
        """Can an obstacle of this type, centred on x, sit on the ground here?

        Before a gap it must leave a jump's landing clear of it: every pit death
        of a careful test player was a jump over a wall landing in a gap just
        behind it, and the faster the run, the further out that landing is.
        After a gap it must leave room to land -- a whole jump, for spikes.
        Measured from the obstacle's own rect, as it is drawn and collided with.
        """
        reach = self.landing_reach()
        after = reach if otype == 'hazard' else _JUMP_CLEARANCE
        width = Obstacle.TYPES[otype]['width']
        left_edge = x - width // 2
        right_edge = left_edge + width
        for left, right in self.gaps:
            if right_edge <= left:
                if left - right_edge < reach:
                    return False
            elif left_edge - right < after:
                return False
        return True

    def _spacing_ok(self, x, otype):
        """Ground obstacles at least 100px apart, and nothing just before spikes,
        where a jump over it would come down on them."""
        reach = self.landing_reach()
        if any(left <= x <= right for left, right in self.keep_clear):
            return False
        half = Obstacle.TYPES[otype]['width'] // 2
        if any(g.span[0] < x + half and x - half < g.span[1] for g in self.lasers):
            return False                # the whole of it off a laser gate's street, not just its middle
        for o in self.obstacles:
            if not o.active or o.y != GROUND_Y:
                continue
            if abs(o.x - x) < 100:
                return False
            if otype == 'hazard' and 0 < x - o.x < reach:
                return False
            if o.otype == 'hazard' and 0 < o.x - x < reach:
                return False
        return True

    def _ground_obstacle_type(self, allowed_types, diff, spike_mult=1.0):
        """A wall; once spikes are allowed, spikes for a share rising from 15% to 45%
        (more in the Foundry)."""
        if 'hazard' in allowed_types and 'barrier' in allowed_types:
            share = min(0.7, min(0.45, 0.15 + 0.04 * diff) * spike_mult)
            return 'hazard' if self.rng.random() < share else 'barrier'
        return self.rng.choice(allowed_types)

    def get_difficulty(self, chunk_id):
        # Distance sets a chunk's difficulty.  Past the knee it goes on climbing at a
        # quarter speed rather than stopping, so a long run is not generated from
        # the same frozen odds as the kilometre mark.
        raw = max(0.0, chunk_id / 8.0)
        if raw > LEVEL_DIFFICULTY_KNEE:
            raw = LEVEL_DIFFICULTY_KNEE + (raw - LEVEL_DIFFICULTY_KNEE) * LEVEL_DIFFICULTY_LATE
        return min(raw, LEVEL_DIFFICULTY_MAX)

    def _jumpable_y(self, from_y):
        """Return a Y position reachable from from_y based on actual jump physics.
        Never goes more than _SAFE_JUMP_HEIGHT above from_y, and hard-clamps
        to _PLATFORM_CEILING so platforms can't drift out of reach."""
        direction = self.rng.choice(['up', 'down', 'same'])
        if direction == 'up':
            lift = self.rng.randint(30, _SAFE_JUMP_HEIGHT)
            target = from_y - lift
        elif direction == 'down':
            drop = self.rng.randint(30, _SAFE_JUMP_HEIGHT)
            target = min(GROUND_Y - 60, from_y + drop)
        else:
            target = from_y + self.rng.randint(-10, 10)
        return max(_PLATFORM_CEILING, min(GROUND_Y - 60, target))

    def _jumpable_gap(self, diff):
        """Return a gap width the player can actually cross."""
        max_gap = int(abs(PLAYER_JUMP_POWER / GRAVITY) * BASE_SCROLL_SPEED * 2 * 0.7)
        return self.rng.randint(30, min(max_gap, 60 + int(diff * 10)))

    def generate_chunk(self, chunk_id):
        if chunk_id in self.generated_chunks: return
        if self.calendar or self.fixed is not None:
            self.allowed_obstacle_types = (['barrier'] * (chunk_id >= WALLS_FROM_CHUNK)
                                           + ['hazard'] * (chunk_id >= SPIKES_FROM_CHUNK))
        if self.fixed is None:
            return self._generate_chunk(chunk_id)
        outer, self.rng = self.rng, self.fixed
        allowed, speed = self.allowed_obstacle_types, self.speed_factor
        ahead = max(0.0, (chunk_id * CHUNK_WIDTH - 2 * WIDTH - SPAWN_X) / DIFFICULTY_STEP_PX)
        self.speed_factor = speed_factor(ahead + 1.0)
        try:
            self._generate_chunk(chunk_id)
        finally:
            self.rng = outer
            self.allowed_obstacle_types, self.speed_factor = allowed, speed

    def _generate_chunk(self, chunk_id):
        self.generated_chunks.add(chunk_id)
        self.since_bulkhead += 1
        cs = chunk_id * CHUNK_WIDTH
        diff = self.get_difficulty(chunk_id)
        district = districts.of_chunk(chunk_id)
        breather = districts.in_breather(chunk_id)      # a new district opens on clear street

        # === GROUND — always present for first 3 chunks, then occasional gaps ===
        gap_chance = min(GAP_CHANCE_MAX, diff * 0.04) * district.gap_mult
        overdue = (self.since_bulkhead >= BULKHEAD_EVERY_MAX and 'barrier' in self.allowed_obstacle_types
                   and (BULKHEAD_DISTRICTS is None or district.key in BULKHEAD_DISTRICTS))
        # A laser gate wants a chunk of plain street to itself, as an overdue bulkhead does: whole
        # ground, nothing overhead, no pad or vent.  Drawn from the level's stream only from its
        # district on, so the first district is built exactly as it was; and only where its run-up
        # fits on what the chunks before have laid down, so a chunk does not give up its rooftops
        # and its pads for a gate that then finds no room.
        gate_due = (districts.number(chunk_id) >= LASER_GATE_FROM_DISTRICT and not breather and not overdue
                    and self.rng.random() < LASER_GATE_CHANCE and bool(self._laser_gate_spots(chunk_id, True)))
        has_full_ground = chunk_id < 3 or breather or overdue or gate_due or self.rng.random() > gap_chance
        gap_span = None
        if not has_full_ground:
            gap_x = cs + self.rng.randint(250, CHUNK_WIDTH - 350)
            # Walls from the chunk before are already placed: move the gap past
            # where a jump over one of them lands, or leave this ground whole.
            for o in self.obstacles:
                if o.y == GROUND_Y and o.x < gap_x:
                    gap_x = max(gap_x, o.get_rect().right + self.landing_reach())
            for left, right in self.keep_clear:
                if left < gap_x + CHUNK_WIDTH and right > gap_x - CHUNK_WIDTH:
                    gap_x = max(gap_x, right)
            has_full_ground = gap_x > cs + CHUNK_WIDTH - 350
        if has_full_ground:
            self.platforms.append(Platform(cs, GROUND_Y, CHUNK_WIDTH + 50, 150, chunk_id, rng=self.rng))
        else:
            # Ground with a jumpable gap
            gap_w = self._jumpable_gap(diff)
            gap_span = (gap_x, gap_x + gap_w)
            self.gaps.append(gap_span)
            self.platforms.append(Platform(cs, GROUND_Y, gap_x - cs, 150, chunk_id, rng=self.rng))
            self.platforms.append(Platform(gap_x + gap_w, GROUND_Y,
                                          cs + CHUNK_WIDTH - gap_x - gap_w + 50, 150, chunk_id, rng=self.rng))

        # === ELEVATED PLATFORMS — skip for spawn chunks (0-1) for clean runway ===
        # === ROUTE CHOICE — now and then, rooftops over clear street ===
        # A bulkhead overdue: keep this chunk's air clear for one (it needs nothing
        # overhead), or a run through busy streets could go half a kilometre without.
        bulkhead_due = overdue and gap_span is None and not breather and chunk_id >= 3
        rooftops = []
        if chunk_id >= 3 and not breather and gap_span is None and not bulkhead_due and not gate_due:
            chance = ROOFTOP_CHANCE_STACKS if district.ledges else ROOFTOP_CHANCE
            if self.rng.random() < chance:
                rooftops = self._rooftops(chunk_id)

        if chunk_id < 2 or breather or rooftops or bulkhead_due or gate_due:
            num_plats = 0
        else:
            num_plats = self.rng.randint(0, max(1, min(int(diff), 2)) + district.ledges)
            # Sometimes skip elevated platforms entirely (rarely in the Stacks)
            if self.rng.random() < (0.15 if district.ledges else 0.35):
                num_plats = 0
        px = cs + self.rng.randint(150, 300)
        py = GROUND_Y

        for i in range(num_plats):
            if px > cs + CHUNK_WIDTH - 200: break
            w = self.rng.randint(120, max(140, 280 - int(diff * 10)))
            gap = self._jumpable_gap(diff)

            new_y = self._jumpable_y(py)
            new_y = max(_PLATFORM_CEILING, min(GROUND_Y - 60, new_y))
            new_y = max(new_y, py - _SAFE_JUMP_HEIGHT)

            moving = diff > 3 and self.rng.random() < 0.12
            mr = self.rng.randint(20, 40) if moving else 0
            # A ledge the player can walk under must not reach a gap in the
            # ground: standing under it, every jump hits its underside, so the
            # player falls in.  Make it a step instead -- jumped onto, not walked
            # under -- and hold it still.  Judged at the lowest point it moves to.
            for cl, cr in self.columns:     # a pad launches through here: step past it
                if cl < px + gap + w and cr > px + gap:
                    px = cr + 10 - gap
            plat_left, plat_right = px + gap, px + gap + w
            walk_under = new_y + mr + 25 <= GROUND_Y - _PLAYER_H
            if (walk_under and gap_span is not None
                    and plat_left - _JUMP_CLEARANCE < gap_span[1]
                    and plat_right + _JUMP_CLEARANCE > gap_span[0]):
                new_y, moving, mr = GROUND_Y - 60, False, 0
            self.platforms.append(Platform(px + gap, new_y, w, 25, chunk_id, moving, mr, rng=self.rng))

            py = new_y
            px += gap + w

        # === THE WAY UP — a launch pad, and the skyline run it reaches ===
        # Before the obstacles, so a wall is never placed where it would block
        # the run onto a pad or stand in the column a launch rises through.
        if chunk_id >= PAD_FROM_CHUNK and not breather and not bulkhead_due and not gate_due:
            chance = PAD_CHANCE_STACKS if district.ledges else PAD_CHANCE
            placed_pad = self.rng.random() < chance and self._launch_route(chunk_id, district)
            if (not placed_pad and chunk_id >= UPDRAFT_FROM_CHUNK
                    and self.rng.random() < UPDRAFT_CHANCE):
                self._vent_route(chunk_id, district)

        # === GROUND OBSTACLES — generated AFTER elevated platforms so we can
        #     avoid placing walls directly below them ===
        if ((BULKHEAD_DISTRICTS is None or district.key in BULKHEAD_DISTRICTS)
                and 'barrier' in self.allowed_obstacle_types
                and chunk_id >= 2 and not breather and not gate_due
                and (bulkhead_due or self.rng.random() < BULKHEAD_CHANCE)):
            self._place_bulkhead(chunk_id)
        if gate_due:                    # before the walls and spikes, so they keep off its run-up
            self._place_laser_gate(chunk_id)
        if self.allowed_obstacle_types and chunk_id >= 2 and not breather:
            self.generate_obstacles(chunk_id, self.allowed_obstacle_types, diff, district)

        if district.edge != Platform.edge:
            for p in self.platforms:
                if p.chunk_id == chunk_id:
                    p.edge, p.accent = district.edge, district.accent

        # === POWER-UPS — skip for spawn chunks ===
        if chunk_id >= 2 and self.rng.random() < 0.09 + diff * 0.01:
            self._place_powerup(chunk_id, self.rng.choice(['shield', 'speed', 'magnet']))

        # === HEAL POWER-UP — once the runner is a pip down, every HEAL_EVERY_CHUNKS ===
        if chunk_id >= 2 and self.fixed is None and self.player_health_ratio < 1:
            self.heal_wait += 1
            if self.heal_wait >= HEAL_EVERY_CHUNKS and self._place_powerup(chunk_id, 'heal'):
                self.heal_wait = 0
        else:
            self.heal_wait = 0

        # === COINS — last, once everything they sit above exists ===
        self._place_coins(chunk_id)

    def _launch_route(self, chunk_id, district):
        """A pad on the street and a run of skyline platforms for it to reach.

        The high road, in the Sonic sense: harder to get onto and harder to
        stay on, and it pays better -- a denser coin line and no walls up
        there.  The street underneath is left exactly as it was, so taking the
        pad is always a choice and never the only way through.
        """
        pad_x = self._clear_spot(chunk_id, PAD_COLUMN)
        if pad_x is None:
            return False
        roofs = self._skyline(chunk_id, pad_x)
        if not roofs:
            return False                            # nowhere to land: no pad either
        self.pads.append(LaunchPad(pad_x, GROUND_Y, chunk_id))
        # Nothing solid may be placed in the column the launch rises through
        self.columns.append((pad_x - PAD_COLUMN, pad_x + PAD_COLUMN))
        for roof in roofs:
            roof.sky = True
            roof.edge, roof.accent = district.accent, district.edge
        self.platforms.extend(roofs)
        self.routes.append((roofs[0].x - _COIN_CLEARANCE,
                            roofs[-1].x + roofs[-1].width + _COIN_CLEARANCE))
        return True

    def _vent_route(self, chunk_id, district):
        """A vent, the ledges you can step off onto part way up, and a skyline over it.

        A pad flies straight through the middle of the screen; a vent is the reason
        to stop there, so this is where the band between the ledges and the skyline
        gets filled in.
        """
        width = int(UPDRAFT_W * self.speed_factor)
        x = self._clear_spot(chunk_id, width // 2 + 10)
        if x is None:
            return False
        top = SKYLINE_TOP - 20
        # The run starts where the column ends, which is where the climb puts you out
        roofs = self._skyline(chunk_id, x + width // 2, lead=(30, 130))
        if not roofs:
            return False
        self.vents.append(Updraft(x, top, width, chunk_id))
        self.columns.append((x - width // 2, x + width // 2))
        # Somewhere to get off part way: a landing either side, in the band a
        # launch passes straight through.
        steps = []
        for side in (-1, 1):
            if self.rng.random() >= 0.6:
                continue
            w = self.rng.randint(90, 140)
            ledge_x = (x - width // 2 - 20 - w) if side < 0 else (x + width // 2 + 20)
            if ledge_x - _COIN_CLEARANCE < chunk_id * CHUNK_WIDTH:
                continue                    # it would reach back over street already laid with coins
            # Clear of the run overhead by a full jump.  Without this a step could
            # come to rest 40px under a skyline platform, where standing on it means
            # hitting your head on every jump.
            over = [r.y for r in roofs + [p for p in self.platforms if p.sky]
                    if r.x < ledge_x + w and r.x + r.width > ledge_x]
            floor = max(SKYLINE_FLOOR + 40, min(over) + _SAFE_JUMP_HEIGHT if over else 0)
            if floor > _PLATFORM_CEILING - 30:
                continue                    # no room between the run and the street's ceiling
            step = Platform(ledge_x, self.rng.randint(floor, _PLATFORM_CEILING - 30),
                            w, 22, chunk_id, rng=self.rng)
            step.sky = True                 # a tier the street cannot reach: not a trap below
            steps.append(step)
        for roof in roofs:
            roof.sky = True
            roof.edge, roof.accent = district.accent, district.edge
        self.platforms.extend(roofs)
        self.platforms.extend(steps)
        here = steps + roofs
        self.routes.append((min(p.x for p in here) - _COIN_CLEARANCE,
                            max(p.x + p.width for p in here) + _COIN_CLEARANCE))
        # Coins climbing the column: what says "this goes up" before you try it
        for cy in range(int(GROUND_Y) - COIN_LINE_SPACING, int(top) + 40, -COIN_LINE_SPACING):
            self._add_coin(int(x), cy, chunk_id, 'sky')
        return True

    def _clear_spot(self, chunk_id, column):
        """Somewhere on this chunk's street a way up can stand, or None.

        It needs whole ground under it, clear air overhead for the climb, and
        room to run onto it -- one tucked against a wall would be a trap rather
        than an opportunity.  *column* is the half-width that has to stay open.
        """
        cs = chunk_id * CHUNK_WIDTH
        ground = [p for p in self.platforms if p.chunk_id == chunk_id and p.height >= 100]
        overhead = [p for p in self.platforms if p.height < 100
                    and p.x < cs + CHUNK_WIDTH + 500 and p.x + p.width > cs - 500]
        for _ in range(12):
            x = cs + self.rng.randint(150, CHUNK_WIDTH - 250)
            half = column + _JUMP_CLEARANCE
            if not any(p.x <= x - half and x + half <= p.x + p.width for p in ground):
                continue                            # a gap under it, or its edge too near
            if any(left - half < x < right + half for left, right in self.gaps + self.keep_clear):
                continue
            if any(p.x < x + column and p.x + p.width > x - column for p in overhead):
                continue            # anything in the column: the climb passes the whole way up
            if any(abs(p.x - x) < PAD_W * 3 for p in self.pads):
                continue
            if any(abs(v.x - x) < v.width + column for v in self.vents):
                continue
            return x
        return None

    def _skyline(self, chunk_id, pad_x, lead=SKYLINE_LEAD):
        """The run of platforms a launch from *pad_x* can reach, or [] if it does not fit.

        Laid out along the arc the throw actually follows, so the first one is
        where the player is near the top of it rather than wherever looked
        tidy: SKYLINE_LEAD is measured from the pad at running speed.
        """
        cs = chunk_id * CHUNK_WIDTH
        # Where the throw tops out, at the speed this chunk will be played at: the
        # player carries their running speed into it and cannot steer in the air, so
        # a lead fixed in pixels put the landing under them at the start of a run and
        # well behind them by the end, when everything moves nearly twice as fast.
        x = pad_x + int(self.rng.randint(*lead) * self.speed_factor)
        y = self.rng.randint(SKYLINE_TOP, SKYLINE_FLOOR)
        # A run may overhang well past its own chunk, so the next chunk's run can
        # start inside it.  Two crossing runs put one run's coins inside the other's
        # platforms, and left a step that appears out of nowhere at head height.
        taken = [(p.x, p.x + p.width) for p in self.platforms if p.sky]

        def clear(left, right):
            c = _COIN_CLEARANCE + 24        # the coin line needs room either side too
            return not any(a - c < right and b + c > left for a, b in taken)

        roofs = []
        want = self.rng.randint(*SKYLINE_RUN)
        while len(roofs) < want:
            # The first is wide enough to catch a launch however fast it was taken;
            # after that the gaps are the point, and missing one drops you to the street.
            w = int(SKYLINE_W[1] * 1.3) if not roofs else self.rng.randint(*SKYLINE_W)
            if x + w > cs + CHUNK_WIDTH + 500:      # a run may overhang, but not indefinitely
                break
            if not clear(x, x + w):
                break
            taken.append((x, x + w))
            roofs.append(Platform(x, y, w, 22, chunk_id, rng=self.rng))
            x += w + self.rng.randint(*SKYLINE_GAP)
            # Steps between them stay inside a single jump, so once you are up
            # there the run itself needs no second pad
            y = max(SKYLINE_TOP, min(SKYLINE_FLOOR, y + self.rng.choice((-40, -20, 0, 20, 40))))
        return roofs if len(roofs) >= SKYLINE_RUN[0] else []

    def _rooftops(self, chunk_id):
        """A run of three or four rooftops across the chunk, with jumpable gaps between.

        One safe jump up from the street, and high enough to walk under: the
        street below keeps no walls (none is ever placed under a ledge) and no
        coins, so the choice is a coin line up top against a clear road below.
        """
        cs = chunk_id * CHUNK_WIDTH
        x, y = cs + self.rng.randint(100, 140), GROUND_Y - _SAFE_JUMP_HEIGHT
        roofs = []
        while len(roofs) < 4:
            w = self.rng.randint(110, 150)
            if x + w > cs + CHUNK_WIDTH - 80:
                break
            roofs.append(Platform(x, y, w, 25, chunk_id, rng=self.rng))
            x += w + self.rng.randint(60, 90)
            y = max(_PLATFORM_CEILING, min(GROUND_Y - _SAFE_JUMP_HEIGHT + 10, y + self.rng.choice((-20, 0, 20))))
        if len(roofs) < 3:
            return []
        for roof in roofs:
            roof.route = True
        self.platforms.extend(roofs)
        self.routes.append((roofs[0].x - _COIN_CLEARANCE, roofs[-1].x + roofs[-1].width + _COIN_CLEARANCE))
        return roofs

    def _place_powerup(self, chunk_id, ptype):
        """A power-up on one of this chunk's ledges, or on its street, where it is safe to take.

        Clear of walls, spikes, gaps, launch pads and vents by POWERUP_CLEAR_PX -- one in six stood against
        one, so taking it meant a hit -- and off the coins, at the height a coin floats
        there, so it is run through like one.  It hung 80 px over the street, out of
        reach without a jump, while the coins beside it were not.
        """
        cs = chunk_id * CHUNK_WIDTH
        # The same draw from the world's random stream as ever, so the rest of the
        # level is generated exactly as it was; the spots tried after it are fixed.
        ledges = [p for p in self.platforms if p.chunk_id == chunk_id and p.height < 30
                  and p.y >= _PLATFORM_CEILING]
        target = self.rng.choice(ledges) if ledges else None
        spots = []
        if target is not None and not (target.route or target.sky):    # a run's line is its own
            spots.append(int(target.x + target.width / 2))
        spots += [cs + int(CHUNK_WIDTH * f) for f in (0.5, 0.35, 0.65, 0.2, 0.8, 0.42, 0.58, 0.27, 0.73, 0.12, 0.88,
                                                       0.05, 0.95, 0.31, 0.69, 0.16, 0.84, 0.46, 0.54)]
        clear = POWERUP_CLEAR_PX
        for x in spots:
            y = self._coin_height(x)
            if any(o.get_rect().inflate(2 * clear, 2 * clear).collidepoint(x, y) for o in self.obstacles):
                continue
            if any(abs(g.x - x) <= clear for g in self.lasers):
                continue                    # nor in a laser gate's beam
            # the arc over a gap reaches _ARC_OVERHANG past it, and a run's span is its own
            if any(a - clear - _ARC_OVERHANG < x < b + clear + _ARC_OVERHANG for a, b in self.gaps):
                continue
            if any(a <= x <= b for a, b in self.routes):
                continue
            # nor over a launch pad or in a vent: taking it meant being thrown to the rooftops
            if any(a - clear < x < b + clear for a, b in self.columns):
                continue
            if not all((c.x - x) ** 2 + (c.y - y) ** 2 >= POWERUP_COIN_GAP ** 2 for c in self.coins):
                continue
            self.powerups.append(PowerUp(x, y, ptype, chunk_id, rng=self.rng))
            return True
        return False

    def _arc(self, left, right, surface_y, chunk_id):
        """Coins tracing a jump across (left, right), from *surface_y* and back to it.

        Where a step stands on the way the line lifts over it, onto it: the
        landing it traces.  A wall on the way and the ordinary coins stay instead.
        """
        half = (right - left) / 2 + _ARC_OVERHANG
        mid = (left + right) / 2
        rise = min(_SAFE_JUMP_HEIGHT * 0.75, 30 + (right - left) * 0.6)
        n = max(3, round(2 * half / COIN_LINE_SPACING) + 1)
        xs = [mid - half + 2 * half * i / (n - 1) for i in range(n)]
        c = _COIN_CLEARANCE
        if any(o.active and abs(o.x - x) <= o.width // 2 + c for o in self.obstacles for x in xs):
            return
        for x in xs:
            u = (x - mid) / half
            y = surface_y - _COIN_Y_ABOVE_SURFACE - rise * (1 - u * u)
            if self._solid_near(int(x)):
                y = min(y, self._coin_height(int(x)))
            self._add_coin(int(x), int(y), chunk_id, 'trail')
        self.trails.append((mid - half - _COIN_CLEARANCE, mid + half + _COIN_CLEARANCE))

    def _solid_near(self, x):
        """A ledge or wall at *x* that a trail could run into (the rooftops a trail joins aside)."""
        c = _COIN_CLEARANCE
        return (any(p.x - c <= x <= p.x + p.width + c and p.height < 100
                    and not p.route and not p.sky
                    for p in self.platforms)
                or any(o.active and abs(o.x - x) <= o.width // 2 + c for o in self.obstacles))

    def _place_route_coins(self, chunk_id):
        """The coin lines along this chunk's rooftops and skyline, then the arcs.

        Lines first: an arc ran from one rooftop to the next straight through both
        rooftops' own lines, two rows of coins on top of each other.  Laid after, an
        arc gives way (_add_coin) where it meets one.
        """
        cs = chunk_id * CHUNK_WIDTH
        roofs = sorted((p for p in self.platforms if p.chunk_id == chunk_id and p.route),
                       key=lambda p: p.x)
        sky = sorted((p for p in self.platforms if p.chunk_id == chunk_id and p.sky),
                     key=lambda p: p.x)
        for roof, kind in [(r, 'roof') for r in roofs] + [(r, 'sky') for r in sky]:
            self._line_on(roof, kind, chunk_id)
        for left, right in self.gaps:
            if cs <= left < cs + CHUNK_WIDTH:
                self._arc(left, right, GROUND_Y, chunk_id)
        for a, b in pairwise(roofs):
            self._arc(a.x + a.width, b.x, max(a.y, b.y), chunk_id)

    def _line_on(self, plat, kind, chunk_id):
        """A line of coins along a platform, at the one line spacing, centred on it."""
        room = int(plat.width) - 2 * COIN_EDGE_INSET
        if room < 0:
            return
        n = room // COIN_LINE_SPACING + 1
        x0 = int(plat.x + plat.width / 2 - (n - 1) * COIN_LINE_SPACING / 2)
        for i in range(n):
            self._add_coin(x0 + i * COIN_LINE_SPACING, int(plat.y) - _COIN_Y_ABOVE_SURFACE, chunk_id, kind)

    def _coin_free(self, x, y):
        """Nothing here a coin would sit on top of: another coin, or a power-up."""
        return (all((c.x - x) ** 2 + (c.y - y) ** 2 >= COIN_MIN_GAP ** 2
                    for c in self.coins if abs(c.x - x) < COIN_MIN_GAP)
                and all((pu.x - x) ** 2 + (pu.y - y) ** 2 >= POWERUP_COIN_GAP ** 2
                        for pu in self.powerups if abs(pu.x - x) < POWERUP_COIN_GAP))

    def _add_coin(self, x, y, chunk_id, kind='grid'):
        """Every coin comes in through here, and none lands on another or on a power-up."""
        if self._coin_free(x, y):
            self.coins.append(Coin(x, y, chunk_id, kind))

    def _place_coins(self, chunk_id):
        """The street's coins: a short line on each of the world's slots, and the routes'.

        They were lone coins 400 px apart, against lines 90-100 apart on the rooftops:
        an empty-looking street beside a crowded sky.  Now a line of STREET_LINE_COINS
        every STREET_LINE_EVERY px -- the same coins a metre, gathered into something
        that reads as a path.  The slots are anchored to world x, so the rhythm is the
        same across chunks and layouts; a line moves along its slot (STREET_LINE_SHIFTS)
        to find level ground, and is left out rather than broken where it cannot.
        Each coin floats a fixed height over what is under it, as before.
        """
        cs = chunk_id * CHUNK_WIDTH
        self._place_route_coins(chunk_id)
        first = STREET_LINE_EVERY // 2
        k = max(0, -(-(cs - first - max(STREET_LINE_SHIFTS)) // STREET_LINE_EVERY))
        slot = first + k * STREET_LINE_EVERY
        while slot < cs + CHUNK_WIDTH:
            self._street_line(slot, cs, chunk_id)
            slot += STREET_LINE_EVERY

    def _street_line(self, slot, cs, chunk_id):
        fallback = None
        for shift in STREET_LINE_SHIFTS:
            xs = [slot + shift + i * COIN_LINE_SPACING for i in range(STREET_LINE_COINS)]
            if xs[0] < cs or xs[-1] >= cs + CHUNK_WIDTH:
                continue                        # the next chunk is not built: nothing to measure on
            if chunk_id == 0 and xs[0] < SPAWN_X + 50:
                continue
            if any(left <= x <= right for x in xs for left, right in self.routes + self.trails + self.lures):
                continue
            ys = [self._coin_height(x) for x in xs]
            if not all(self._coin_free(x, y) for x, y in zip(xs, ys)):
                continue
            if len(set(ys)) == 1:
                for x, y in zip(xs, ys):
                    self._add_coin(x, y, chunk_id)
                return
            fallback = fallback or (xs, ys)     # over a wall: it rises onto it, if nowhere is level
        if fallback:
            for x, y in zip(*fallback):
                self._add_coin(x, y, chunk_id)

    def _coin_height(self, x):
        # Within _COIN_CLEARANCE of a wall or ledge edge counts as above it, so
        # a coin sits on top rather than hugging the side of it.
        c = _COIN_CLEARANCE
        # The skyline is a tier of its own with its own coins: a platform 300px
        # overhead is not what a coin down on the street sits on.
        tops = [p.y for p in self.platforms
                if p.x - c <= x <= p.x + p.width + c and not p.sky]
        tops += [o.get_rect().top for o in self.obstacles
                 if o.active and abs(o.x - x) <= o.width // 2 + c]
        if not tops:
            return GROUND_Y - _COIN_AIR_LIFT - _COIN_Y_ABOVE_SURFACE
        return min(tops) - _COIN_Y_ABOVE_SURFACE

    def update(self, cam_x, player_x):
        rightmost = int((player_x + WIDTH * 2) / CHUNK_WIDTH) + 1
        leftmost = int((cam_x - WIDTH) / CHUNK_WIDTH)
        for cid in range(max(0, leftmost), rightmost + 1):
            self.generate_chunk(cid)
        cull_x = cam_x - WIDTH
        self.platforms = [p for p in self.platforms if p.x + p.width > cull_x]
        self.coins = [c for c in self.coins if c.x > cull_x or c.collected]
        self.powerups = [p for p in self.powerups if p.x > cull_x or p.collected]
        self.obstacles = [o for o in self.obstacles if o.x + o.width > cull_x and o.active]
        self.pads = [p for p in self.pads if p.x + PAD_W > cull_x]
        self.vents = [v for v in self.vents if v.x + v.width > cull_x]
        self.columns = [c for c in self.columns if c[1] > cull_x]
        self.gaps = [g for g in self.gaps if g[1] > cull_x]
        self.routes = [r for r in self.routes if r[1] > cull_x]
        self.trails = [r for r in self.trails if r[1] > cull_x]
        self.lures = [r for r in self.lures if r[1] > cull_x]
        self.keep_clear = [r for r in self.keep_clear if r[1] > cull_x]
        self.lasers = [g for g in self.lasers if g.x + 80 > cull_x]
        self.generated_chunks = {c for c in self.generated_chunks if c * CHUNK_WIDTH + CHUNK_WIDTH > cull_x}

    def update_platforms(self, t):
        for p in self.platforms: p.update(t)
        for p in self.pads: p.update()

    def _place_bulkhead(self, chunk_id):
        """Four steps and the ledge off the top one, on a clear stretch of flat ground.

        Only somewhere with nothing over it and nothing round it: a ledge above a
        step could leave the player with no room to jump, which is the softlock the
        wall rules elsewhere in this class exist to prevent.  It has to fit in this
        chunk's ground with room to land past the ledge: the next chunk's ground is
        not made yet, so a gap there could open right where the drop comes down.
        """
        cs = chunk_id * CHUNK_WIDTH
        span = BULKHEAD_STEPS * BULKHEAD_STEP_W + BULKHEAD_LEDGE_W
        # It stands on this chunk's ground; the drop off its ledge may land in the next
        # chunk's, which keeps that stretch whole and clear (keep_clear).  Fitting the
        # landing into this chunk too stopped them altogether past difficulty 6: the
        # landing grows with the speed, and a chunk does not.
        lo, hi = _JUMP_CLEARANCE + 10, CHUNK_WIDTH + 50 - span - 10
        ground = [p for p in self.platforms if p.chunk_id == chunk_id and p.height >= 100]
        for _ in range(8):
            x0 = cs + self.rng.randint(lo, hi)
            left, right = x0 - _JUMP_CLEARANCE, x0 + span + self.landing_reach()
            if not any(p.x <= left and x0 + span <= p.x + p.width for p in ground):
                continue
            # The skyline counts here, unlike for a wall: the top step and the ledge stand
            # 280 px up, which is in among the rooftops.
            if any(p.x < x0 + span and p.x + p.width > left for p in self.platforms if p.height < 100):
                continue        # over the drop is fine: something to land on is not a trap
            if (any(p.x - PAD_COLUMN < right and p.x + PAD_COLUMN > left for p in self.pads)
                    or any(v.x - v.width // 2 < right and v.x + v.width // 2 > left for v in self.vents)
                    or any(cl < right and cr > left for cl, cr in self.columns)
                    or any(gl < right and gr > left for gl, gr in self.gaps)
                    or any(g.span[0] < right and g.span[1] > left for g in self.lasers)
                    or any(o.active and o.x + o.width // 2 > left and o.x - o.width // 2 < right
                           for o in self.obstacles)):
                continue
            steps, ledge = bulkhead(x0, chunk_id, ('bulkhead', chunk_id), rng=self.rng)
            self.obstacles.extend(steps)
            self.platforms.append(ledge)
            self.lures.append((x0 - _COIN_CLEARANCE, x0 + span + _COIN_CLEARANCE))
            # The climb's pay: a coin over every step and one at each end of the ledge.
            # Smashing through gives it up for the time it saves -- and it is what the
            # street's coins, kept off the bulkhead and its landing, would otherwise
            # have paid.  The ledge's middle stays clear: it is where a power-up goes.
            for step in steps:
                self._add_coin(int(step.x), GROUND_Y - step.height - _COIN_Y_ABOVE_SURFACE, chunk_id, 'roof')
            for x in (ledge.x + COIN_EDGE_INSET, ledge.x + ledge.width - COIN_EDGE_INSET):
                self._add_coin(int(x), int(ledge.y) - _COIN_Y_ABOVE_SURFACE, chunk_id, 'roof')
            # ...and the cell in its middle, which takes nothing from the random stream
            self.powerups.append(PowerUp(int(ledge.x + ledge.width / 2), int(ledge.y) - _COIN_Y_ABOVE_SURFACE,
                                         'surge', chunk_id, rng=_NoPhase))
            self.keep_clear.append((left, right))
            self.since_bulkhead = 0
            return True
        return False

    def _laser_gate_run_up(self):
        """(before, after): how much street a gate keeps clear either side of it."""
        reach, clear = self.landing_reach(), _JUMP_CLEARANCE
        return max(reach + clear, math.ceil(LASER_ZONE_FAR + LaserGate.BEAM_HALF + clear)), reach

    def _laser_gate_spots(self, chunk_id, planned=False):
        """Where on this chunk's street a laser gate could stand, every LASER_GATE_SPOT_STEP px.

        Before it, its run-up: the whole of its trigger zone and a jump's clearance before that
        (never less than a landing reach and a clearance) of whole, empty street, where the
        runner sees it coming and eases off -- so nothing lands a jump into it (a pit, a wall, a
        coin arc), nothing hangs over the strip, and no pad or vent is on the way.  Past it, a
        landing reach with no gap, pad or vent.  One gate is passed before the next comes on
        screen, so its strip is never taken for another's.  *planned*: asked before the chunk
        is built, as the whole, empty street a gate's chunk is given.
        """
        cs = chunk_id * CHUNK_WIDTH
        clear = _JUMP_CLEARANCE
        before, after = self._laser_gate_run_up()
        road = [(p.x, p.x + p.width) for p in self.platforms if p.is_ground]
        if planned:
            road.append((cs, cs + CHUNK_WIDTH + 50))
            ground = [(cs, cs + CHUNK_WIDTH + 50)]
        else:
            ground = [(p.x, p.x + p.width) for p in self.platforms if p.chunk_id == chunk_id and p.height >= 100]
        arc = _ARC_OVERHANG + _COIN_CLEARANCE           # a gap's arc of coins reaches this far past it
        spots = []
        for x in range(cs + 150, cs + CHUNK_WIDTH - clear - 10 + 1, LASER_GATE_SPOT_STEP):
            left, right = x - before, x + after
            if not any(a <= x - clear and x + clear <= b for a, b in ground):
                continue                                # the gate itself on whole ground...
            if not all(any(a <= at <= b for a, b in road) for at in range(int(left), x + clear, 10)):
                continue                                # ...and its run-up too
            if (any(a - arc < right and b + arc > left for a, b in self.gaps)
                    or any(a < right and b > left for a, b in self.trails + self.routes + self.keep_clear)
                    or any(a - PAD_COLUMN < right and b + PAD_COLUMN > left for a, b in self.columns)
                    or any(p.x - PAD_COLUMN < right and p.x + PAD_COLUMN > left for p in self.pads)
                    or any(abs(g.x - x) < LASER_SEEN_PX + before for g in self.lasers)
                    or any(abs(pu.x - x) <= POWERUP_CLEAR_PX for pu in self.powerups)):
                continue
            if any(o.active and o.get_rect().left < right and o.get_rect().right > left for o in self.obstacles):
                continue
            if any(p.height < 100 and p.x < right and p.x + p.width > left for p in self.platforms):
                continue                                # a ledge or a roof over it: off the street
            spots.append(x)
        return spots

    def _place_laser_gate(self, chunk_id):
        """A laser gate on this chunk's street, alone on it (_laser_gate_spots), or nothing.  Its
        span is kept clear (keep_clear) for what the chunks after it lay down."""
        spots = self._laser_gate_spots(chunk_id)
        if not spots:
            return False
        x = self.rng.choice(spots)
        before, after = self._laser_gate_run_up()
        self.lasers.append(LaserGate(x, chunk_id, (x - before, x + after)))
        self.keep_clear.append((x - before, x + after))
        return True

    def generate_obstacles(self, chunk_id, allowed_types, diff, district=None):
        """Generate obstacles for a chunk, only the allowed types.
        Obstacles can spawn on ground AND on elevated platforms."""
        if not allowed_types:
            return
        district = district or districts.DISTRICTS[0]
        cs = chunk_id * CHUNK_WIDTH

        # Collect ground platforms for this chunk
        ground_plats = [p for p in self.platforms
                        if p.chunk_id == chunk_id and p.height >= 100]

        # Every elevated platform near this chunk, whichever chunk made it: a
        # platform can overhang a chunk boundary.
        elevated_plats_for_check = [p for p in self.platforms
                                     if p.height < 100 and p.x < cs + CHUNK_WIDTH + 200
                                     and p.x + p.width > cs - 200]

        def _is_below_platform(x):
            """True if a wall at x would sit under, or crowd, an elevated platform.

            Measured from the wall's edges, not its centre.  The old rule kept
            the centre 40px from a ledge, which let a 50px wall end 15px from
            it -- narrower than the player, who could then be left standing
            under the ledge's end with the wall in front and no jump possible.

            The skyline does not count: it is a tier of its own, 300px up and
            out of every trajectory the street has, so a wall under it crowds
            nothing.  Counting it emptied the road of walls wherever a launch
            route ran overhead.
            """
            half = Obstacle.TYPES['barrier']['width'] // 2
            left, right = x - half - _JUMP_CLEARANCE, x + half + _JUMP_CLEARANCE
            return any(ep.x < right and ep.x + ep.width > left
                       for ep in elevated_plats_for_check if not ep.sky)

        def _crowds_a_pad(x):
            """True if a wall at x would block the run onto a pad, or the launch itself."""
            half = Obstacle.TYPES['barrier']['width'] // 2
            left, right = x - half - _JUMP_CLEARANCE, x + half + _JUMP_CLEARANCE
            return (any(p.x - PAD_COLUMN < right and p.x + PAD_COLUMN > left for p in self.pads)
                    or any(v.x - v.width // 2 < right and v.x + v.width // 2 > left
                           for v in self.vents)
                    or any(cl < right and cr > left for cl, cr in self.columns))

        # --- Ground obstacles (increased frequency, with retries) ---
        num_ground_obs = self.rng.randint(1, min(3, 1 + int(diff * 0.3)) + district.walls)
        placed = 0
        # Enough retries that a pad's clearance moves an obstacle along rather than
        # costing the chunk one: at 4 tries a chunk with a pad came up short.
        max_attempts = num_ground_obs * 8
        attempts = 0
        while placed < num_ground_obs and attempts < max_attempts:
            attempts += 1
            ox = cs + self.rng.randint(80, CHUNK_WIDTH - 80)
            otype = self._ground_obstacle_type(allowed_types, diff, district.spike_mult)
            if not self._spacing_ok(ox, otype):
                continue
            # Check that there's ground at this position
            has_ground = any(p.x <= ox <= p.x + p.width for p in ground_plats)
            if not has_ground:
                continue
            # Skip if directly below an elevated platform
            if _is_below_platform(ox):
                continue
            if _crowds_a_pad(ox):
                continue
            if not self._clear_of_gaps(ox, otype):
                continue
            obs = Obstacle(ox, GROUND_Y, otype, chunk_id, rng=self.rng)
            if otype == 'hazard':
                obs.beat = spike_beat(ox)
            self.obstacles.append(obs)
            placed += 1

        # --- Fallback: if no ground obstacles placed, force one on valid ground ---
        if placed == 0 and ground_plats:
            plat = ground_plats[0]
            safe_left = int(plat.x + 80)
            safe_right = int(plat.x + plat.width - 80)
            if safe_right > safe_left:
                ox = self.rng.randint(safe_left, safe_right)
                # Even in fallback, avoid placing below elevated platforms
                if ('barrier' in allowed_types and not _is_below_platform(ox)
                        and not _crowds_a_pad(ox)
                        and self._clear_of_gaps(ox)
                        and self._spacing_ok(ox, 'barrier')):
                    obs = Obstacle(ox, GROUND_Y, 'barrier', chunk_id, rng=self.rng)
                    self.obstacles.append(obs)

        # --- Elevated platform obstacles (random chance per platform) ---
        elevated_plats = [p for p in self.platforms
                          if p.chunk_id == chunk_id and p.height < 30
                          and p.width >= 100  # Only on platforms wide enough
                          and not p.route     # a rooftop run's risk is its gaps...
                          and not p.sky       # ...and the skyline's is the height
                          and not getattr(p, 'lure', False)]   # a bulkhead's ledge is the climb's pay
        for plat in elevated_plats:
            if self.rng.random() < 0.25:  # 25% chance to place obstacle on a platform
                ox = plat.x + self.rng.randint(30, max(31, plat.width - 30))
                # Don't stack on existing obstacles
                too_close = any(abs(ob.x - ox) < 80 for ob in self.obstacles
                                if ob.chunk_id == chunk_id)
                if too_close or 'barrier' not in allowed_types:
                    continue
                # Walls only up here: spikes stay on the ground, where there is a run-up
                obs = Obstacle(ox, int(plat.y), 'barrier', chunk_id, rng=self.rng)
                self.obstacles.append(obs)

    def draw(self, surface, cam_x, t):
        for v in self.vents: v.draw(surface, cam_x, t)   # behind everything it lifts you to
        mark_pit_edges(self.platforms)
        for p in self.platforms: p.draw(surface, cam_x, t)
        for p in self.pads: p.draw(surface, cam_x, t)
        for o in self.obstacles: o.draw(surface, cam_x, t)
        for g in self.lasers: g.draw(surface, cam_x, t)
        for c in self.coins: c.draw(surface, cam_x, t)
        for p in self.powerups: p.draw(surface, cam_x, t)


class TutorialWorld(InfiniteWorldGenerator):
    """The tutorial's street: the course's pieces, handed out a chunk at a time, nothing generated.

    Built for one section onwards: the street the runner is put down on, and all of it after.
    """

    RUN_ON = 4000                   # plain street past the last gate

    def __init__(self, from_section=0, rng=None):
        super().__init__(rng)
        self._chunks = {}           # chunk -> [(list name, object)]
        self.triggers = []          # [x, kind, arg]: the Phantom's scripted moments
        self._lay_out(from_section)

    def _put(self, where, obj, x):
        self._chunks.setdefault(max(0, int(x // CHUNK_WIDTH)), []).append((where, obj))

    def _lay_out(self, from_section):
        gaps = []
        for i, s in enumerate(tut.COURSE):
            if i < from_section:
                continue            # behind the start: THE CHASE's Phantom stood in the trap lesson's laser
            x0 = tut.section_start(i)
            for kind, off, *args in s.pieces:
                x = x0 + off
                if kind == 'wall':
                    self._put('obstacles', Obstacle(x, GROUND_Y, 'barrier', rng=self.rng), x)
                elif kind == 'block':
                    # A wall, drawn and solid like every other: as a platform it was a
                    # dark slab the colour of the buildings behind it.
                    w, h = tut.across(i, args[0]), args[1]
                    self._put('obstacles', Obstacle(x + w // 2, GROUND_Y, 'barrier', width=w, height=h, rng=self.rng), x)
                elif kind == 'bulkhead':
                    steps, ledge = bulkhead(x, 0, ('bulkhead', 'tutorial', x), rng=self.rng)
                    for step in steps:
                        self._put('obstacles', step, x)
                        self._put('coins', Coin(int(step.x), GROUND_Y - step.height - _COIN_Y_ABOVE_SURFACE), x)
                    self._put('platforms', ledge, x)
                    for cx in (ledge.x + COIN_EDGE_INSET, ledge.x + ledge.width - COIN_EDGE_INSET):
                        self._put('coins', Coin(int(cx), int(ledge.y) - _COIN_Y_ABOVE_SURFACE), x)
                elif kind == 'gap':
                    gaps.append((x, x + tut.across(i, args[0])))
                elif kind == 'spikes':
                    for k in range(tut.spikes_in(i, args[0])):
                        self._put('obstacles', Obstacle(x + k * Obstacle.TYPES['hazard']['width'], GROUND_Y, 'hazard', rng=self.rng), x)
                elif kind == 'laser':
                    # the real one, its strip and all: slowing down switches it off
                    lead = TutorialSim.LASER_ZONE_PX
                    gate = LaserGate(x, int(x // CHUNK_WIDTH), (x - lead - 40, x + 60))
                    gate.rearm_px, gate.zone_far = TutorialSim.LASER_REARM_PX, lead
                    self._put('lasers', gate, x - lead - 40)
                elif kind == 'pad':
                    self._put('pads', LaunchPad(x, GROUND_Y), x)
                elif kind == 'coins':
                    n, step, height = args
                    for k in range(n):
                        self._put('coins', Coin(x + k * step, GROUND_Y - height), x + k * step)
                elif kind == 'powerup':
                    self._put('powerups', PowerUp(x, GROUND_Y - _COIN_Y_ABOVE_SURFACE, args[0], rng=self.rng), x)   # as in a run
                elif kind == 'tell':
                    self.triggers.append([x, kind, args[0]])
        # The ground, a chunk at a time like the generator's, with the course's gaps cut out
        for cid in range(0, (tut.course_end() + self.RUN_ON) // CHUNK_WIDTH + 1):
            left, right = cid * CHUNK_WIDTH, (cid + 1) * CHUNK_WIDTH + 50
            for g0, g1 in sorted(gaps):
                if g1 <= left or g0 >= right:
                    continue
                if g0 > left:
                    self._put('platforms', Platform(left, GROUND_Y, g0 - left, 150, cid, rng=self.rng), left)
                left = max(left, g1)
            if left < right:
                self._put('platforms', Platform(left, GROUND_Y, right - left, 150, cid, rng=self.rng), cid * CHUNK_WIDTH)
        self.gaps = sorted(gaps)

    def generate_chunk(self, chunk_id):
        if chunk_id in self.generated_chunks:
            return
        self.generated_chunks.add(chunk_id)
        for where, obj in self._chunks.pop(chunk_id, ()):
            getattr(self, where).append(obj)


# ============================================================================
# MENU SYSTEM
# ============================================================================

@functools.lru_cache(maxsize=16)
def rain_streak(near, level):
    """One drop of the menu's rain: *near* 0-2 for its depth, *level* 0-4 for how strong."""
    length = (10, 16, 26)[near]
    slant = 0.18 * length
    colour = ((120, 160, 230), (150, 190, 245), (190, 220, 255))[near]
    alpha = (70, 95, 120)[near] * (0.22 + 0.78 * level / 4)
    surf = gfx.surface((slant + 3, length), pygame.SRCALPHA)
    gfx.line(surf, (*colour, int(alpha)), (slant + 1, 0), (1, length), 1 + (near == 2))
    return surf


@functools.lru_cache(maxsize=16)
def rain_lit(near, level):
    """A drop of the menu's rain caught in the searchlight, for adding over it: *level* 1-4."""
    if level <= 0:
        return None
    length = (10, 16, 26)[near]
    slant = 0.18 * length
    k = level / 4
    surf = gfx.surface((slant + 3, length))
    gfx.line(surf, (int(255 * k), int(90 * k), int(120 * k)), (slant + 1, 0), (1, length), 1 + (near == 2))
    return surf


@functools.lru_cache(maxsize=8)
def rain_splash(step):
    """A drop landing on the wet road, *step* 0-5 of the ring spreading and fading."""
    k = step / 5
    surf = gfx.surface((22, 7), pygame.SRCALPHA)
    w, h = 4 + 14 * k, 3 + 2 * k
    gfx.ellipse(surf, (180, 220, 255, int(110 * (1 - k))), (11 - w / 2, 1, w, h), 1)
    return surf


TitleGlitch = collections.namedtuple('TitleGlitch', 'line slices split')

GLITCH_WINDOW_S = 0.5           # time is cut into windows; a few of them hold a burst
GLITCH_CHANCE = 0.1             # ...so one every five seconds or so, never on a beat
GLITCH_FRAMES = (2, 9)          # a burst is this many frames long
GLITCH_RESHUFFLE_S = 1 / 30     # and its tear changes this often while it lasts


def title_glitch(t):
    """The title's glitch at time *t*: None, nearly always, or the tear to draw.

    A function of the time alone, on its own seeded generators -- never the world's
    RNG -- so the same moment always tears the same way and the menu stays testable.
    It used to slide the whole title sideways on a fixed beat, every 4.3s: that is a
    shake, and a regular one.  A glitch is rare, short, uneven, and only ever part
    of the thing.
    """
    window = int(t // GLITCH_WINDOW_S)
    rng = random.Random(window * 2654435761 % 4294967296)
    if rng.random() >= GLITCH_CHANCE:
        return None
    length = rng.randint(*GLITCH_FRAMES) / 60
    start = window * GLITCH_WINDOW_S + rng.uniform(0, GLITCH_WINDOW_S - length)
    if not start <= t < start + length:
        return None
    line = rng.randrange(2)
    tear = random.Random(window * 7919 + int((t - start) / GLITCH_RESHUFFLE_S))
    slices = [(tear.uniform(0.12, 0.8), tear.uniform(0.05, 0.16),
               tear.choice((-1, 1)) * tear.randint(3, 10)) for _ in range(tear.randint(1, 2))]
    return TitleGlitch(line, slices, tear.choice((0, 2, 3)))


@functools.lru_cache(maxsize=16)
def ground_pool(width, height, rgb):
    """Light thrown on the road: brightest under its source, fading to nothing at its edge.

    Black where it is dark, so it is added rather than blended.
    """
    surf = gfx.surface((width, height))
    steps = 14
    for i in range(steps):              # nested ellipses, each adding a little: brightest inside them all
        k = 1 - i / steps
        w, h = width * k, height * k
        layer = gfx.surface((width, height))
        gfx.ellipse(layer, tuple(int(c / steps) for c in rgb), ((width - w) / 2, (height - h) / 2, w, h))
        gfx.blit(surf, layer, special_flags=pygame.BLEND_RGB_ADD)
    return surf


class MenuSystem:
    def __init__(self):
        self.buttons = {}
        self.selected = None   # keyboard focus: a button name
        self.last_used = None  # ...and what it was on when you left
        self.font_lg = get_font(74)
        self.font_sm = get_font(36)
        # The rows and the headings, in the face the title's PHANTOM is set in
        self.row_md, self.row_sm = get_font(48, self.ROW_FACE), get_font(36, self.ROW_FACE)
        self.column = False    # drawn as a column in the main menu's language (draw_column)

    def add_button(self, name, text, rect, callback, adjust=None, note=None):
        """*adjust*, if given, is called with -1 / +1 for LEFT / RIGHT while selected; *note*
        is small print after the label, on the main menu."""
        self.buttons[name] = {'text': text, 'rect': rect, 'callback': callback, 'hover': False,
                              'adjust': adjust, 'hidden': False, 'note': note}

    def reset_hover(self):
        """Reset all button hover states."""
        self.selected = None
        for btn in self.buttons.values():
            btn['hover'] = False

    def select_first(self):
        """Point at the first row showing, so ENTER takes it."""
        self.select(next(name for name, btn in self.buttons.items() if not btn['hidden']))

    def restore(self):
        """Come back pointing at the row you left from.

        Clearing the selection on the way back sent the next arrow key to the top of
        the list again: choose SHOP, come back, press down, and you are on DAILY RUN
        rather than on STATS.  This still clears every stale hover, which is what it
        replaces -- it just leaves the marker on the one you actually chose.
        """
        if self.last_used in self.buttons and not self.buttons[self.last_used]['hidden']:
            self.select(self.last_used)
        else:
            self.select_first()

    def draw(self, surface, title="", high_score=0, total_coins=0, is_main_menu=False, menu_elapsed=0.0,
             caption="", keys=(), scrim=True):
        t = pygame.time.get_ticks() / 1000

        if is_main_menu:
            self._draw_main_menu(surface, title, t, high_score, total_coins, menu_elapsed)
        else:
            # Every other menu is the column.  The boxed buttons over a flat grid under a
            # centred title, which the pause, settings, stats and the rest used to be, are gone.
            self.draw_column(surface, title, caption, keys, t, scrim)

    # ---- the overlay menus: pause, settings, controls, the tutorial's end card ------------
    # They were stacks of identical outlined boxes down the middle of the screen -- the look
    # the main menu left behind -- so stepping from the menu into SETTINGS, or pausing a
    # run, felt like stepping into another game.  They speak the main menu's language now:
    # a heading over the same rule with a line of small print, the list as labels with a
    # bar and a marker that glides between them, a strip of keys along the bottom, and the
    # world -- the run that is paused, or the city -- left alone on the right.
    COL_HEAD_Y = 58
    COL_RULE_Y = 128
    COL_TOP = 170                       # the first row
    COL_TIGHT_H, COL_TIGHT_GAP = 31, 5  # settings: fourteen rows, ending above the menu's street
    ROW_IDLE = (150, 162, 196)          # the main menu's own colours for a row at rest...
    ROW_BAR = (46, 58, 84)              # ...and the bar beside it
    STRIP_WHAT = (74, 86, 120)

    @classmethod
    def column_row(cls, i, tight=False, width=None):
        """Row *i* of an overlay's list: the main menu's rows, or tighter ones for long lists."""
        h, gap = (cls.COL_TIGHT_H, cls.COL_TIGHT_GAP) if tight else (cls.MENU_ROW_H, cls.MENU_ROW_GAP)
        return pygame.Rect(cls.MENU_LEFT, cls.COL_TOP + (h + gap) * i, width or cls.MENU_COL_W, h)

    @classmethod
    def label_px(cls, rect):
        """What a row's label is lettered at: smaller in the tight rows of a long list."""
        return 27 if rect.height < cls.MENU_ROW_H else 36

    ROW_FACE = 'menu'                   # Audiowide, as the title: render.FACES

    @classmethod
    def row_text(cls, label, px, colour):
        """A row's label or a heading, lettered as the menus letter them."""
        return text_surface(label, px, colour, face=cls.ROW_FACE)

    @staticmethod
    def split_label(text):
        """'SOUND: ON' as ('SOUND', 'ON'): a setting reads as a name and its value."""
        name, sep, value = text.partition(': ')
        return (name, value) if sep else (text, None)

    def draw_column(self, surface, title, caption="", keys=(), t=None, scrim=True):
        """The overlay over whatever is already drawn: scrim, heading, list, keys."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        self.draw_heading(surface, title, caption, scrim)
        self._draw_column_rows(surface, t, self._menu_cache())
        self.draw_key_strip(surface, keys)

    def draw_heading(self, surface, title, caption="", scrim=True):
        """The scrim and the column's heading, rule and small print -- and none of this menu's
        own rows, for a screen with a list of its own (the shop) under the heading.  *scrim*
        False on a page already darkened evenly (draw_page): the scrim would darken it again,
        down the left only."""
        cache = self._menu_cache()
        if scrim:
            gfx.blit(surface, cache['scrim'], (0, 0))
        x = self.MENU_LEFT
        head = self.row_text(title, 58, WHITE)
        gfx.blit(surface, head, (x, self.COL_HEAD_Y))
        gfx.line(surface, (0, 70, 95), (x, self.COL_RULE_Y), (x + self.MENU_COL_W, self.COL_RULE_Y), 2)
        if caption:
            gfx.blit(surface, cache['label'].render(caption, True, (120, 132, 170)), (x + 3, self.COL_RULE_Y + 12))

    def _draw_column_rows(self, surface, t, cache):
        sel_y = self._ease_selector(t)
        chosen = self.buttons.get(self.selected)
        if sel_y is not None:
            r = chosen['rect']
            gfx.blit(surface, edge_glow(r.width, r.height, NEON_CYAN, 60), (r.x, sel_y))
            gfx.rect(surface, NEON_CYAN, (r.x, sel_y + 4, 4, r.height - 8))
        for name, btn in self.buttons.items():
            if btn['hidden']:
                continue
            r = btn['rect']
            hot = name == self.selected or btn['hover']
            if not (hot and sel_y is not None):
                gfx.rect(surface, NEON_CYAN if hot else self.ROW_BAR, (r.x, r.y + 4, 4 if hot else 2, r.height - 8))
            label, value = self.split_label(btn['text'])
            warn = name == 'reset' and btn['text'] != "RESET PROGRESS"   # armed, or done
            if warn:
                label, value = btn['text'], None
            colour = NEON_RED if warn else WHITE if hot else self.ROW_IDLE
            words = self.row_text(label, self.label_px(r), colour)
            gfx.blit(surface, words, (r.x + 34, r.y + (r.height - words.get_height()) // 2))
            if value is not None:
                vs = cache['label'].render(value, True, NEON_CYAN if hot else (110, 150, 185))
                vx = r.right - 14 - vs.get_width() - (18 if btn['adjust'] else 0)
                vy = r.y + (r.height - vs.get_height()) // 2
                gfx.blit(surface, vs, (vx, vy))
                if btn['adjust'] and hot:                      # it moves with LEFT and RIGHT
                    cy = r.y + r.height // 2
                    for tip, back in ((vx - 14, vx - 7), (r.right - 14, r.right - 21)):
                        gfx.polygon(surface, NEON_CYAN, ((tip, cy), (back, cy - 5), (back, cy + 5)))
            if hot:
                my = (sel_y if sel_y is not None else r.y) + r.height // 2
                mx = r.x + 14
                gfx.polygon(surface, NEON_CYAN, ((mx, my - 6), (mx + 10, my), (mx, my + 6)))

    # The pad family whose buttons the key strips show, or None for the keyboard's keys: set by
    # the game each frame from the device last used (Game.draw), so every strip follows it.
    strip_pad = None
    STRIP_GLYPH_H = 24
    _STRIP_ARROWS = {'LEFT': 'left', 'RIGHT': 'right', 'UP': 'up', 'DOWN': 'down'}

    @classmethod
    def strip_tokens(cls, key, family):
        """A strip's key label ("LEFT / RIGHT", "ENTER", or a pad's "A") as the glyphs to draw:
        key caps on a keyboard, the pad's own buttons when *family* names one."""
        out = []
        for part in key.split(' / '):
            part = part.strip()
            if family is None:
                out.append(('key', part))
            elif part == 'D-PAD':
                out.append(('pad', 'dpad', family))
            elif part in cls._STRIP_ARROWS:
                out.append(('pad', 'dpad_' + cls._STRIP_ARROWS[part], family))
            else:
                names = {pad.label(c, family): c for c in ('a', 'b', 'x', 'y', 'lb', 'rb', 'lt', 'rt', 'start')}
                out.append(('pad', names[part], family) if part in names else ('key', part))
        return out

    def draw_key_strip(self, surface, keys, hover=None):
        """The strip along the bottom, as the main menu's: what to press, drawn as the key or the
        pad's button it is (glyphs.py, as the move list draws them), and what it does.

        Returns where each pair went, so a screen can let one of them be clicked; *hover*
        lights the pair under the mouse.
        """
        spans = []
        if not keys:
            return spans
        mono, y = self._menu_cache()['label'], HEIGHT - 34
        gfx.line(surface, (26, 32, 50), (self.MENU_LEFT, y - 14), (WIDTH - self.MENU_LEFT, y - 14), 1)
        x, h = self.MENU_LEFT, self.STRIP_GLYPH_H
        pa = sys.modules[__name__]
        for key, what in keys:
            tokens = self.strip_tokens(key, self.strip_pad)
            key_w = glyphs.row_width(pa, tokens, h)
            width = key_w + 10 + mono.size(what)[0]
            span = pygame.Rect(x - 6, y - 8, width + 12, 34)
            lit = hover is not None and what == "BACK" and span.collidepoint(hover)
            glyphs.draw_row(pa, surface, tokens, x, y + mono.get_height() // 2 - h // 2, h)
            x += key_w + 10
            does = mono.render(what, True, WHITE if lit else self.STRIP_WHAT)
            gfx.blit(surface, does, (x, y))
            x += does.get_width() + 30
            spans.append(span)
        return spans

    def draw_page(self, surface, chase=True):
        """The city, darkened evenly all over: what every screen opened from the menu sits on.

        Held calm behind a page: the cars in front of the towers, the train's light and the
        billboards would cross the edges of its plates and its lines of type."""
        city = self._menu_scene()
        city.quiet, city.boards_alpha = True, 0.25      # the billboards too: one sat under HUNTER's lines
        self.draw_city(surface, chase=chase)
        city.quiet, city.boards_alpha = False, 1.0
        gfx.blit(surface, dim_overlay(MENU_DIM), (0, 0))

    def draw_city(self, surface, t=None, chase=True):
        """The main menu's city and its chase on their own, for the screens opened from it.

        *chase* False leaves the street empty, for a screen whose plates reach down over it."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        cache = self._menu_cache()
        cam = t * self.MENU_SCROLL
        lean = self._mouse_lean(t)
        self._menu_scene().draw(surface, cam + lean, t, game_time=self.MENU_NIGHT,
                                world_x=self.MENU_DISTRICT_X)
        self._draw_menu_haze(surface, cache)
        self._draw_menu_street(surface, cam, t)
        if chase:
            self._menu_scene().draw_sweep(surface, t, cam + lean)
            self._draw_menu_chase(surface, cam, t)
        self._draw_menu_reflection(surface, t)
        if chase:
            self._draw_menu_shadows(surface, t)
        self._draw_menu_rain(surface, cache, t, cam)

    # ---- the main menu ---------------------------------------------------------------
    # The menu is the game, running, with a terminal laid over it.
    #
    # What used to be here -- digital rain, a synthwave grid, searchlights, arcs
    # between buildings, drifting particles -- all competed with seven identical
    # buttons stacked down the middle, and the buttons won.  The city behind them
    # was a wall of confetti windows nobody could see, and the chase the whole game
    # is about was a stick figure an inch tall, hidden in a corner.  So: one idea,
    # and the room to read it.  The city is the same ParallaxBackground a run is
    # played in, drifting past; the runner and the Phantom are the same sprites the
    # run uses, at the same size; and the menu itself moves left, off the art, where
    # a scrim gives the type something to sit on.
    MENU_LEFT = 84                  # the column the title and the list share
    MENU_COL_W = 430
    MENU_ROW_H = 46
    MENU_ROW_GAP = 9
    MAIN_ROW_GAP = 5                # the main menu's own: its eight rows clear the stats bar
    MENU_TOP = 262                  # the first row
    MENU_SCROLL = 105.0             # px a second the city drifts past
    MENU_NIGHT = 80.0               # a game_time the day/night cycle is fully night at
    MENU_STREET = HEIGHT - 86       # the road the two of them run along
    MENU_RUNNER_X = menu_city.RUNNER_X  # ...and where the droid runs on it: the city's eyes watch here
    MENU_GAP_PX = 112               # how far the Phantom trails the droid at the height of a surge: a body's length
    # A run is played with the camera close, so the sprites are sized for that.  The
    # menu is a wider shot of the same street, so they are set a little larger than
    # life -- but only a little: at 1.8x they filled the corner, and the cycle,
    # ticked over by a scroll five times slower than the game's own, crawled.
    MENU_SPRITE = 1.5
    # The droid is a smaller sprite than the Phantom -- 32 x 46 against 60 x 53 -- so
    # at one shared scale the pursuer covered better than twice its area and the two
    # did not read as a chase between equals.  Sized to match the Phantom's HEIGHT
    # rather than its area: any larger and the player stands taller than the thing
    # hunting it, which is the wrong story for a title screen.
    MENU_PLAYER_SPRITE = 1.75
    # Which stretch of city is on show.  Skyway's cast is cool enough to leave the
    # runner's cyan alone and throw the Phantom's red forward.
    MENU_DISTRICT_X = 63 * CHUNK_WIDTH
    # The list flickers in, then settles: it takes clicks from BUTTONS_AT_S
    TEASER_AT_S = 2.0
    BUTTONS_AT_S = 2.5
    BUTTON_GLITCH_S = 1.5
    # The street is wet.  What is lit above it shows in it, upside down, squashed, rippling
    # and fainter the further down it goes: the neon twice over, never dimmed.
    MENU_REFLECT_SRC = 150          # px of the scene above the street that it mirrors
    MENU_REFLECT_GAIN = 0.72        # how much of that light comes back at the street's edge
    MENU_RAIN = 150                 # drops in flight, over three depths
    MENU_LEAN_PX = 26               # how far the city leans toward the mouse, at the window's edge
    SCRIM_ALPHA = 200               # the shade under the list, of 255, where it is deepest
    SELECTOR_RATE = 18.0            # how quickly the highlight closes on the row it is moving to (per s)
    SHINE_EVERY_S = 7.0             # a light runs across the title this often...
    SHINE_S = 0.7                   # ...taking this long

    def _menu_cache(self):
        """Everything about the main menu that does not change, built once."""
        cache = getattr(self, '_menu_cache_data', None)
        if cache is not None:
            return cache

        # A scrim down the left so white type reads over whatever is beneath it.  The
        # overlays' is light and squared off: under PAUSED it lies over the run, and the
        # droid stands in it.
        edge = self.MENU_LEFT + self.MENU_COL_W + 150
        scrim = gfx.surface((edge, HEIGHT), pygame.SRCALPHA)
        for x in range(0, edge, 2):
            gfx.rect(scrim, (3, 4, 12, int(240 * (1 - x / edge) ** 3.4)), (x, 0, 2, HEIGHT))
        # The main menu's is deeper: its city is lit right across, under the list too.  It
        # holds under the list's longest row and then lets go, so the city to the right of
        # it is at its full light -- a shade reaching the middle of the screen would dim the
        # one thing the screen is for.
        hold, edge = self.MENU_LEFT + self.MENU_COL_W * 0.5, self.MENU_LEFT + self.MENU_COL_W + 190
        menu_scrim = gfx.surface((edge, HEIGHT), pygame.SRCALPHA)
        for x in range(0, edge, 2):
            k = 1.0 if x < hold else 1 - (x - hold) / (edge - hold)
            k = k * k * (3 - 2 * k)
            gfx.rect(menu_scrim, (4, 3, 14, int(self.SCRIM_ALPHA * k)), (x, 0, 2, HEIGHT))

        vignette = gfx.surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        vw, vh = pygame.Surface.get_size(vignette)
        for edge_px, across in ((gfx.px(40), True), (gfx.px(50), False)):
            for i in range(edge_px):
                a = int(30 * (1 - i / edge_px) ** 2)
                if a <= 0:
                    continue
                if across:              # top and bottom
                    pygame.draw.line(vignette, (0, 0, 0, a), (0, i), (vw, i))
                    pygame.draw.line(vignette, (0, 0, 0, a), (0, vh - 1 - i), (vw, vh - 1 - i))
                else:                   # left and right
                    pygame.draw.line(vignette, (0, 0, 0, a), (i, 0), (i, vh))
                    pygame.draw.line(vignette, (0, 0, 0, a), (vw - 1 - i, 0), (vw - 1 - i, vh))

        # Blitted whole every frame and never drawn on again: run-length encoded, so
        # the blit skips their transparent pixels.
        for static in (scrim, menu_scrim, vignette):
            static.set_alpha(255, pygame.RLEACCEL)

        cache = self._menu_cache_data = {
            'scrim': scrim, 'menu_scrim': menu_scrim, 'vignette': vignette,
            # The labels' face, for the small print: the key strips, captions and setting
            # values.  20 sets it as 24 (LABEL_SCALE): larger than the 22 it was, and the
            # longest setting value still fits beside its row.
            'label': LabelFont(20),
            'title': {},
        }
        return cache

    def _menu_scene(self):
        """The menu's own city (phantom_chase/menu_city.py), loaded once and drifting past."""
        scene = getattr(self, '_menu_scene_data', None)
        if scene is None:
            scene = self._menu_scene_data = MenuCity()
        return scene

    def _draw_main_menu(self, surface, title, t, high_score, total_coins, menu_elapsed=0.0):
        cache = self._menu_cache()
        # === THE CITY, THE STREET AND THE CHASE, AND THE CITY AGAIN IN THE WET ROAD ===
        # Held at night: the neon is the point, and it reads against nothing else.  It
        # leans a little toward the mouse, the near buildings more than the far ones.
        self.draw_city(surface, t)
        # === SCRIM AND TITLE ===
        gfx.blit(surface, cache['menu_scrim'], (0, 0))
        self._draw_menu_title(surface, title, t, cache)
        # === THE LIST ===
        if menu_elapsed > self.BUTTONS_AT_S:
            glitch = max(0.0, 1.0 - (menu_elapsed - self.BUTTONS_AT_S) / self.BUTTON_GLITCH_S)
            self._draw_menu_items(surface, t, cache, glitch)
        elif menu_elapsed > self.TEASER_AT_S:
            # Teaser: brief flashes before the list materialises
            if random.random() < 0.75 * (menu_elapsed - self.TEASER_AT_S) / (self.BUTTONS_AT_S - self.TEASER_AT_S):
                self._draw_menu_items(surface, t, cache, 0.9)
        # === VIGNETTE ===
        gfx.blit(surface, cache['vignette'], (0, 0))

    def _mouse_lean(self, t):
        """How far the city leans toward the mouse, eased: nothing while it is elsewhere."""
        last = getattr(self, '_lean_t', None)
        self._lean_t = t
        target = 0.0
        if pygame.mouse.get_focused():
            target = (mouse_pos()[0] / WIDTH - 0.5) * 2 * self.MENU_LEAN_PX
        # From where it was -- none, on the intro's frames -- never snapped to the mouse: the
        # first frame after the intro used to jump the near buildings 13 px at the cut
        lean = getattr(self, '_lean', 0.0)
        dt = 1 / 60 if last is None else max(0.0, t - last)
        lean += (target - lean) * min(1.0, 4.0 * dt)
        self._lean = lean
        return lean

    def _draw_menu_haze(self, surface, cache):
        """Neon light hanging in the air over the street: added, never a shade laid over."""
        haze = cache.get('haze')
        if haze is None:
            h = 170
            haze = cache['haze'] = gfx.surface((WIDTH, h))
            for y in range(0, h, 2):
                k = (y / h) ** 2.2
                gfx.rect(haze, (int(46 * k), int(10 * k), int(58 * k)), (0, y, WIDTH, 2))
        gfx.blit(surface, haze, (0, self.MENU_STREET - pygame.Surface.get_height(haze) / gfx.scale),
                 special_flags=pygame.BLEND_RGB_ADD)

    def _draw_menu_reflection(self, surface, t):
        """The scene above the street, mirrored in it: squashed, rippling, fading with depth.

        Added on rather than laid over, so only what is lit comes back -- the neon, the
        windows, the two of them -- and the dark stays the street's own.
        """
        s = gfx.scale
        y = self.MENU_STREET
        depth = HEIGHT - y
        w = pygame.Surface.get_width(surface)
        top, rows = round((y - self.MENU_REFLECT_SRC) * s), round(self.MENU_REFLECT_SRC * s)
        out_h, street = round(depth * s), round(y * s)
        source = pygame.Surface.subsurface(surface, (0, top, w, rows))
        mirror = pygame.transform.smoothscale(pygame.transform.flip(source, False, True), (w, out_h))
        mirror.blit(self._reflection_falloff(w, out_h), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        band = max(1, round(2 * s))
        for row in range(0, out_h, band):
            # Ripples: each band of it pushed sideways, more the further from the edge
            sway = math.sin(t * 2.6 + row * 0.35 / s) * (0.5 + 2.5 * row / out_h) * s
            pygame.Surface.blit(surface, mirror, (round(sway), street + row), (0, row, w, band),
                                special_flags=pygame.BLEND_RGB_ADD)

    @functools.lru_cache(maxsize=4)
    def _reflection_falloff(self, w, h):
        """How much of the light comes back at each depth of the street: most at its edge."""
        ramp = pygame.Surface((w, h))
        for row in range(h):
            k = self.MENU_REFLECT_GAIN * (1 - row / h) ** 1.6
            ramp.fill((int(255 * k), int(255 * k), int(255 * k * 1.08) if k < 0.9 else 255), (0, row, w, 1))
        return ramp

    def _menu_rain(self, cache):
        drops = cache.get('rain')
        if drops is None:
            rng = random.Random(1906)
            drops = cache['rain'] = []
            for i in range(self.MENU_RAIN):
                near = i % 3                            # 0 far, 1 middle, 2 near
                drops.append((rng.uniform(0, WIDTH + 200), rng.uniform(0, 1000), near,
                              (520, 760, 1050)[near] * rng.uniform(0.9, 1.1)))
        return drops

    def _draw_menu_rain(self, surface, cache, t, cam):
        """Thin rain at three depths, slanting as the street runs past under it.

        Each drop is a small streak drawn once and blitted, thinner over the list so it
        never stands between a player and a label.  A full-screen layer cleared and
        laid down every frame cost 2.5 ms of it.
        """
        floor = self.MENU_STREET
        beam = self._menu_scene().beam_now(t)       # drops crossing the searchlight catch its red
        for x0, y0, near, speed in self._menu_rain(cache):
            length = (10, 16, 26)[near]
            fall = (y0 + t * speed) % (floor + 60) - 60
            drift = (0.25, 0.5, 0.9)[near] * cam + 0.18 * t * speed
            x = (x0 - drift) % (WIDTH + 200) - 100
            thin = 0.22 + 0.78 * max(0.0, min(1.0, (x - 470) / 300))
            streak = rain_streak(near, round(thin * 4))
            visible = min(length, floor - fall)
            if visible > 0:
                w = streak.get_width()
                gfx.blit(surface, streak, (x - w, fall), (0, 0, w, visible))
                if beam is not None:
                    (ox, oy), (sx, gy), half, k = beam
                    u = (fall + visible / 2 - oy) / (gy - oy)
                    if 0 < u < 1:
                        off = abs(x - w / 2 - (ox + (sx - ox) * u)) / (2.5 + (half - 2.5) * u)
                        if off < 1:
                            lit = rain_lit(near, round(4 * k * (1 - off * off)))
                            if lit is not None:
                                gfx.blit(surface, lit, (x - w, fall), (0, 0, w, visible),
                                         special_flags=pygame.BLEND_RGB_ADD)
            if near and floor - 4 < fall + length < floor + 18:     # it lands: a splash on the road
                k = (fall + length - floor + 4) / 22
                splash = rain_splash(min(5, int(k * 6)))
                gfx.blit(surface, splash, (x - splash.get_width() / 2, floor + 1))

    def _ease_selector(self, t):
        """Move the highlight toward the row that is chosen, closing most of the gap fast."""
        chosen = self.buttons.get(self.selected)
        if chosen is None or chosen['hidden']:
            return None
        target = chosen['rect'].y
        if getattr(self, '_selector_to', target) != target:
            scene = getattr(self, '_menu_scene_data', None)
            if scene is not None:                       # only the main menu has a city: never load one for this
                scene.poked = t                         # the Phantom's eyes twitch at the move
        self._selector_to = target
        last = getattr(self, '_selector_t', None)
        y = getattr(self, '_selector_y', None)
        if y is None or last is None or t - last > 0.5:
            y = target                                  # first sight of it: no glide in from nowhere
        else:
            y += (target - y) * (1 - math.exp(-self.SELECTOR_RATE * max(0.0, t - last)))
            if abs(target - y) < 0.5:
                y = target
        self._selector_y, self._selector_t = y, t
        return y

    def _draw_menu_street(self, surface, cam, t=None):
        """The road they are running on: a run's road edge, wet, under its reflection.

        The cyan edge, and the light running along it, are the run's own road; the road
        itself is dark, because what lights it is the city coming back off the water.
        """
        t = cam / self.MENU_SCROLL if t is None else t
        y = self.MENU_STREET
        gfx.rect(surface, (13, 11, 27), (0, y, WIDTH, HEIGHT - y))
        gfx.rect(surface, (30, 26, 54), (0, y, WIDTH, 5))
        hl.add(surface, hl.fade_up(WIDTH, 12, hl.mul(NEON_CYAN, 0.45)), (0, y - 12))
        gfx.line(surface, hl.mix(NEON_CYAN, WHITE, 0.35), (0, y), (WIDTH, y), 2)
        for k in range(3):                              # data running along the edge, as in a run
            px = (k * 557 + t * 420 - cam) % (WIDTH + 300) - 150
            gfx.rect(surface, WHITE, (px, y - 1, 40, 3))
            hl.add(surface, hl.soft_dot(10, hl.mul(NEON_CYAN, 0.7)), (px + 30, y - 10))
        lane = y + 46                                   # the lane's dashes, going by at the street's pace
        for i in range(WIDTH // 150 + 2):
            gfx.rect(surface, (44, 40, 72), (i * 150 - cam % 150, lane, 64, 3))

    @staticmethod
    @functools.lru_cache(maxsize=64)
    def _menu_sprite(sprite, scale):
        """*sprite* blown up for the menu's wider shot, built once per frame of the cycle."""
        size = pygame.Surface.get_size(sprite)
        big = pygame.transform.smoothscale(sprite, (round(size[0] * scale), round(size[1] * scale)))
        return gfx.wrap(big)

    def _blit_menu_sprite(self, surface, sprite, feet, anchor_x, anchor_y, scale=None):
        scale = self.MENU_SPRITE if scale is None else scale
        gfx.blit(surface, self._menu_sprite(sprite, scale),
                 (feet[0] - anchor_x * scale, feet[1] - anchor_y * scale))

    def _draw_menu_chase(self, surface, cam, t):
        """The droid, and the Phantom closing on it: the game, in one picture."""
        y, scale = self.MENU_STREET, self.MENU_SPRITE
        me = self.MENU_PLAYER_SPRITE
        rx = self.MENU_RUNNER_X
        city = self._menu_scene()
        # The Phantom drifts in and out of range, and every eight to twelve seconds it surges
        # (menu_city.hunt) to within a body's length of the droid: the beat the whole city keeps
        # time to.  It winds up for it -- leaning in, its eyes burning, its wake torn longer --
        # and the street flashes red under it as it lands.
        close = menu_city.closeness(t)
        px = self._phantom_x(t)
        wind = max(0.0, min(1.0, (close - 0.45) / 0.55))
        wind = wind * wind * (3 - 2 * wind)
        frame = int(t * PHANTOM_FPS) % PHANTOM_FRAMES
        step = int(cam / RUNNER_STRIDE_PX) % RUNNER_FRAMES
        lit_p = 0.0 if city.quiet else self._black('phantom', t)
        lit_r = 0.0 if city.quiet else self._black('droid', t)
        self._menu_chase_now = (px, frame, step, lit_p, lit_r)
        self._menu_lights_later = []              # what is drawn after the wet road mirrors the scene
        # The droid's wake first, under the Phantom: drawn after it, at the height of a surge it
        # tore across the Phantom's face
        self._draw_menu_streaks(surface, t, rx - RUNNER_AX * me + 10, y - 92, y - 30, NEON_CYAN, 4)

        self._draw_menu_streaks(surface, t, px - ANCHOR_X * scale + 14, y - 100, y - 26, NEON_RED,
                                5 + round(5 * wind), 1 + 0.9 * wind)
        # Each throws its own colour on the wet road beneath it; the Phantom's flares as it lands
        pool = ground_pool(int(170 * scale), 30, (150, 12, 40))
        gfx.blit(surface, pool, (px - 85 * scale, y - 15), special_flags=pygame.BLEND_RGB_ADD)
        near = menu_city.hunt_near(t)
        if near is not None and 0 <= t - near[1] < self.SURGE_PULSE_S and not city.quiet:
            # It lands: red light slams out along the street and down the wet road from its feet,
            # and its wake tears out behind it
            d = (t - near[1]) / self.SURGE_PULSE_S
            spread = 1 - (1 - d) ** 3
            w = 220 + 760 * spread
            for _ in range(2):                      # twice over: it has to carry at a glance
                menu_city.blit_glow(surface, (px + 30 - w / 2, y - 26, w, 70 + 60 * d), (255, 44, 76), (1 - d) ** 1.1)
            menu_city.blit_glow(surface, (px + 30 - w * 0.4, y - 6, w * 0.8, 12), (255, 170, 190), (1 - d) ** 1.8)
            if d < 0.5:
                burst = d / 0.5
                for i in range(9):
                    length = (90 + 280 * burst) * (0.55 + 0.45 * ((i * 37) % 10) / 10)
                    sy = y - 18 - i * 8.5
                    gfx.blit(surface, alpha_rect(int(length), 2, (255, 60, 90, int(230 * (1 - burst)))),
                             (px - 34 - 110 * burst - length, sy))
        if lit_p < 1:                               # its contact shadow: none with the light behind it
            gfx.blit(surface, menu_city.contact_shadow(round(56 * scale), 10, round(90 * (1 - lit_p))), (px - 28 * scale, y - 4))
        lean = round(wind * self.LEAN_STEPS)
        self._draw_backlit(surface, lambda tone: self._leaning_phantom(frame, lean, tone), (px, y), lit_p)
        # The eyes are drawn over the sprite rather than baked into it, so without them the hood
        # has two empty sockets.  The game's lidded slits with a hot core, their light shaped like
        # them, opening and burning hotter as it surges; still burning when it is a black shape.
        # With the light behind it they are drawn after the wet road has mirrored the scene: a
        # black figure mirrors black, and its eyes burning in the water inside its shadow did not
        eyes = (self._draw_phantom_eyes, (px, y, lean, wind))
        if lit_p > 0:
            self._menu_lights_later.append(eyes)
        else:
            eyes[0](surface, *eyes[1])

        # Its hover is tied to the scroll, so the cycle keeps step with the street.
        pool = ground_pool(int(130 * me), 26, (0, 95, 110))
        gfx.blit(surface, pool, (rx - 65 * me, y - 13), special_flags=pygame.BLEND_RGB_ADD)
        if lit_r < 1:
            gfx.blit(surface, menu_city.contact_shadow(round(46 * me), 10, round(85 * (1 - lit_r))), (rx - 23 * me, y - 4))
        self._draw_backlit(surface, lambda tone: self._droid_tone(step, tone), (rx, y), lit_r)
        if lit_r > 0:                               # caught in it from behind: its visor still burning
            self._menu_lights_later.append((self._draw_visor, (rx, y, lit_r)))

    def _draw_phantom_eyes(self, surface, px, y, lean, wind):
        scale = self.MENU_SPRITE
        angle = -self.LEAN_DEG * lean / self.LEAN_STEPS
        for (ex, ey), brow in zip(eye_positions(0), (1, -1)):
            ox, oy = self._lean_point(ex * scale, ey * scale, angle)
            slit_eye(surface, (px + ox, y + oy), 2.3 * scale * (1 + 0.25 * wind), brow, wind)

    @staticmethod
    def _draw_visor(surface, rx, y, k):
        vx, vy = rx + 4, y - 61
        gfx.blit(surface, menu_city.glow_at(20, 10, (220, 50, 140), k), (vx - 10, vy - 5),
                 special_flags=pygame.BLEND_RGB_ADD)
        gfx.line(surface, (255, 200, 235), (vx - 6, vy), (vx + 8, vy), 2)

    MENU_SURGE_PX = 250             # how much nearer the Phantom is on the droid's heels than at its furthest
    SURGE_PULSE_S = 1.0             # the red flash across the street as it lands
    LEAN_DEG = 13                   # how far it leans into the surge...
    LEAN_STEPS = 5                  # ...in this many steps, each drawn once

    @staticmethod
    def _lean_point(x, y, angle):
        """(x, y) from the feet, turned with a sprite leaning *angle* degrees about them."""
        a = math.radians(angle)
        return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)

    BLACK = (10, 6, 14)             # a figure with the searchlight behind it
    RIM = (255, 56, 84)             # ...and the light catching its top and back edges
    RIM_PX = 1.6                    # how thick that edge is, in the game's pixels

    BLACK_STEPS = 6                 # the figure's colour, lit to black, in this many steps

    @staticmethod
    def _tone(big, tone):
        """*big* as it is (0), its colour taken *tone* steps of BLACK_STEPS toward black -- one
        opaque figure, its own alpha kept, never two laid one over the other -- or 'rim', the flat
        red of the light round its edge."""
        if not tone:
            return big
        out = big.copy()
        if tone == 'rim':
            out.fill((0, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
            out.fill(MenuSystem.RIM, special_flags=pygame.BLEND_RGB_ADD)
            return out
        k = tone / MenuSystem.BLACK_STEPS
        keep = round(255 * (1 - k))
        out.fill((keep, keep, keep), special_flags=pygame.BLEND_RGB_MULT)
        out.fill(tuple(round(c * k) for c in MenuSystem.BLACK), special_flags=pygame.BLEND_RGB_ADD)
        return out

    PHANTOM_SS = 2                  # the menu's Phantom is drawn this many times over size and brought down
    PHANTOM_EDGE = 2.2              # ...with its neon edge this many game px wide: the run frame's weight

    @functools.lru_cache(maxsize=320)
    def _leaning_phantom(self, frame, lean, tone=0):
        """The Phantom at the menu's size, leaning *lean* steps, in *tone*: _phantom_shape in a tone."""
        art, at = self._phantom_shape(frame, lean)
        return self._tone(art, tone), at

    def prepare_chase(self):
        """Make the Phantom's shapes now, on a black screen: each is drawn at twice the size and
        brought down, and made in the middle of its first surge they were a stall."""
        for frame in range(PHANTOM_FRAMES):
            for lean in range(self.LEAN_STEPS + 1):
                self._phantom_shape(frame, lean)

    @functools.lru_cache(maxsize=96)
    def _phantom_shape(self, frame, lean):
        """The Phantom at the menu's size, leaning forward *lean* steps about its feet.  Returns it
        and where its feet are in it.  Made once for each frame and lean.

        Drawn from its own shapes (phantom_big) at twice the size and brought down, with the lean,
        in one filtered step: the run's 1x frame blown up half again was soft, and turned with
        transform.rotate, which does not filter, its outline went to steps."""
        k = self.MENU_SPRITE * self.PHANTOM_SS
        pad = 12 * k
        canvas = gfx.surface((SPRITE_W * k + 2 * pad, SPRITE_H * k + 2 * pad), pygame.SRCALPHA)
        canvas.fill((0, 0, 0, 0))
        feet = (ANCHOR_X * k + pad, ANCHOR_Y * k + pad)
        phantom_big(canvas, feet, k, frame, eyes=0, body=PHANTOM_BODY)
        # phantom_big's lines are weighed for close-ups; at this size its neon edge came out half
        # the weight of the run's own frame and the figure read thin.  Stroked again at that weight,
        # with the joints filled round so the thick line has no notches at its corners.
        outline, arm, claws, _ = phantom_parts(frame)
        def at(p):
            return (feet[0] + p[0] * k, feet[1] + p[1] * k)
        w = self.PHANTOM_EDGE * self.PHANTOM_SS
        for shape, closed in ((outline, True), (arm, True)) + tuple((c, False) for c in claws):
            pts = [at(p) for p in shape]
            gfx.lines(canvas, NEON_RED, closed, pts, round(w))
            for pt in pts:
                gfx.circle(canvas, NEON_RED, pt, w / 2)
        for y in (-16, -10):
            gfx.line(canvas, (200, 40, 60), at((-13, y)), at((8, y)), round(w * 0.6))
        angle = -self.LEAN_DEG * lean / self.LEAN_STEPS
        s = gfx.scale
        w, h = pygame.Surface.get_size(canvas)
        if lean:
            small = pygame.transform.rotozoom(canvas, angle, 1 / self.PHANTOM_SS)
        else:
            small = pygame.transform.smoothscale(canvas, (round(w / self.PHANTOM_SS), round(h / self.PHANTOM_SS)))
        tw, th = small.get_size()
        vx, vy = self._lean_point(feet[0] * s - w / 2, feet[1] * s - h / 2, angle)
        at = ((tw / 2 + vx / self.PHANTOM_SS) / s, (th / 2 + vy / self.PHANTOM_SS) / s)
        return gfx.wrap(small), at

    @functools.lru_cache(maxsize=96)
    def _droid_tone(self, step, tone=0):
        """The droid at the menu's size in *tone*, and where its feet are in it.  Asked of
        runner_frame at that size -- it is drawn four times over and brought down -- rather than
        the run's 72x76 frame blown up, which was a thumbnail scaled up, and looked it."""
        me = self.MENU_PLAYER_SPRITE
        big = runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, 'run', step,
                           out=(round(RUNNER_W * me), round(RUNNER_H * me)))
        return self._tone(big, tone), (RUNNER_AX * me * round(RUNNER_W * me) / (RUNNER_W * me),
                                       RUNNER_AY * me * round(RUNNER_H * me) / (RUNNER_H * me))

    BLACK_AT = 0.36                 # the searchlight's light on a figure where it turns black

    def _phantom_x(self, t):
        """Where the Phantom is on the street at *t*: drifting, and surging to a body's length."""
        return self.MENU_RUNNER_X - self.MENU_GAP_PX - int(self.MENU_SURGE_PX * (1 - menu_city.closeness(t)))

    def _black(self, who, t):
        """How far into a black shape *who* ('phantom' or 'droid') is at *t*: 0, 1/3, 2/3 or 1.

        Once a searchlight beat: from the first frame the light behind it passes BLACK_AT to the
        last, it is black, with two frames between on the way in and on the way out.  Read off the
        light frame by frame, the Phantom -- falling back faster than the beam swung after it --
        came out of it and went back in, and flickered four times a beat."""
        near = menu_city.hunt_near(t)
        if near is None or not near[0] % 2:
            return 0.0
        start, end = self._black_span(who, near[0])
        if start is None:
            return 0.0
        return sum(start <= t + d / 60 <= end for d in (-1, 0, 1)) / 3

    @functools.lru_cache(maxsize=64)
    def _black_span(self, who, beat):
        """(first, last) moment of searchlight beat *beat* that *who* has the light behind it."""
        at = menu_city._hunt_times()[beat]
        x = self._phantom_x if who == 'phantom' else (lambda _: self.MENU_RUNNER_X)
        inside = [at + f / 60 for f in range(round(menu_city.SWEEP_IN[0] * 60), round(menu_city.SWEEP_OUT[1] * 60) + 1)
                  if menu_city.light_on(x(at + f / 60), at + f / 60) >= self.BLACK_AT]
        return (inside[0], inside[-1]) if inside else (None, None)

    def _draw_backlit(self, surface, art, feet, light):
        # *light* here is how black the figure is, 0..1 (_black)
        """A figure, lit as it is or with the searchlight behind it: then a thin red edge along its
        top and back where the light comes round it, and the figure itself one opaque shape whose
        colour has gone toward black."""
        tone = round(light * self.BLACK_STEPS)
        figure, at = art(tone)
        gfx.blit(surface, figure, (feet[0] - at[0], feet[1] - at[1]))
        if tone:
            # The rim of light round its edge, drawn after the wet road has mirrored the scene --
            # mirrored, it ringed the figure's shadow in pink -- and only where it shows past the figure
            edge, pad = self._rim_edge(art('rim')[0], figure)
            self._menu_lights_later.append((self._blit_rim, (edge, (feet[0] - at[0] - pad, feet[1] - at[1] - pad),
                                                              round(255 * tone / self.BLACK_STEPS))))

    @functools.lru_cache(maxsize=96)
    def _rim_edge(self, rim, figure):
        """The red rim's three offset copies with the figure's own shape taken out of them: the edge
        alone.  Returns it and its margin, in game px."""
        r = self.RIM_PX
        pad = r + 1
        w, h = figure.get_size()
        edge = gfx.surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
        edge.fill((0, 0, 0, 0))
        for dx, dy in ((-r, -r), (0, -r), (-r, 0)):
            gfx.blit(edge, rim, (pad + dx, pad + dy))
        hole = figure.copy()
        hole.fill((0, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
        gfx.blit(edge, hole, (pad, pad), special_flags=pygame.BLEND_RGBA_SUB)
        return edge, pad

    @staticmethod
    def _blit_rim(surface, edge, at, alpha):
        edge.set_alpha(alpha)
        gfx.blit(surface, edge, at)
        edge.set_alpha(255)

    SHADOW_STRETCH = 2.4            # how far down the road a shadow reaches, against the figure's height
    SHADOW_WIDTH = 1.0              # how wide it is at the feet, against the figure: over its own dark reflection
    SHADOW_SPREAD = 0.35            # how much wider it is where it reaches us
    SHADOW_FADE = 0.7               # ...and how much fainter
    SHADOW_SHEAR_PER_PX = 1 / 640   # its lean away from the spire, per px the figure stands from it

    SHADOW_MERGE = 14               # how far apart (game px) parts of a figure may be and still merge in its shadow

    @functools.lru_cache(maxsize=160)
    def _road_shadow(self, kind, frame, scale, shear):
        """A figure's shadow down the wet road toward us, from the searchlight behind it: a hard
        light's, so sharp and dark where it leaves the feet, softening and fading as it comes nearer,
        narrow and long, and leaning *shear* px across for each px down, away from the light.
        Returns it and, in game units, where the feet are in it.

        Worked out per pixel: every pixel of it looks up where on the figure it falls and samples
        it between pixels, so its edges are smooth at any lean -- laid down row by row, they stepped.
        Further from the feet its legs, claws and hem merge into one soft form: carried all the way
        down they read as fingers, and the shadow as a clawed hand."""
        sprite, feet = self._phantom_shape(frame, 0) if kind == 'phantom' else self._droid_tone(frame, 0)
        s = gfx.scale
        body = pygame.Surface.get_bounding_rect(sprite)
        plain = pygame.Surface(body.size, pygame.SRCALPHA)           # a plain surface, for surfarray
        plain.fill((0, 0, 0, 0))
        pygame.Surface.blit(plain, sprite, (0, 0), body)
        A = pygame.surfarray.array_alpha(plain).astype(np.float32) / 255
        A = A[:, ::-1]                                          # flipped: its feet first
        w, h = A.shape
        # the figure closed up: gaps narrower than SHADOW_MERGE filled across
        r = max(1, round(self.SHADOW_MERGE * s / 2))
        pad_a = np.pad(A, ((r, r), (r, r)))
        grown = np.max([pad_a[i:i + w, r:r + h] for i in range(2 * r + 1)], axis=0)
        grown = np.max([np.pad(grown, ((0, 0), (r, r)))[:, j:j + h] for j in range(2 * r + 1)], axis=0)
        pad_g = np.pad(grown, ((r, r), (r, r)), constant_values=1)
        closed = np.min([pad_g[i:i + w, r:r + h] for i in range(2 * r + 1)], axis=0)
        closed = np.min([np.pad(closed, ((0, 0), (r, r)), constant_values=1)[:, j:j + h] for j in range(2 * r + 1)], axis=0)
        L = max(2, round(h * self.SHADOW_STRETCH))
        sw = w * self.SHADOW_WIDTH
        spread_w = sw * (1 + self.SHADOW_SPREAD)
        reach = abs(shear) * L
        pad = round(12 * s)
        W, H = round(spread_w + reach + 2 * pad), L + 2 * pad
        X0 = pad + (reach if shear < 0 else 0) + spread_w / 2      # where the feet's middle falls, on the first row
        yo = np.arange(L, dtype=np.float32)
        u = yo / (L - 1)
        xo = np.arange(W, dtype=np.float32)[:, None]
        widen = self.SHADOW_WIDTH * (1 + self.SHADOW_SPREAD * u)[None, :]
        sc = (xo - (X0 + shear * yo)[None, :]) / widen + w / 2 - 0.5
        sr = np.broadcast_to((u * (h - 1))[None, :], sc.shape)
        merge = np.clip(u / 0.12, 0, 1)[None, :]           # one form almost from the feet

        def sample(img):
            x0 = np.floor(sc).astype(int)
            y0 = np.floor(sr).astype(int)
            fx, fy = sc - x0, sr - y0
            out = np.zeros(sc.shape, np.float32)
            for dx, dy, wt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                xi, yi = x0 + dx, y0 + dy
                ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
                out += np.where(ok, img[np.clip(xi, 0, w - 1), np.clip(yi, 0, h - 1)], 0) * wt
            return out

        a = (sample(A) * (1 - merge) + sample(closed) * merge) * (1 - self.SHADOW_FADE * u)[None, :]
        full = np.zeros((W, H), np.float32)
        full[:, pad:pad + L] = a
        # sharp at the feet, softening down its length: blended row by row with a blurred copy
        k = max(1, round(4 * s))
        soft = full
        for _ in range(2):
            for axis in (0, 1):
                widths = [(k + 1, k), (0, 0)] if axis == 0 else [(0, 0), (k + 1, k)]
                c = np.cumsum(np.pad(soft, widths), axis=axis)
                n = soft.shape[axis]
                hi = np.take(c, range(2 * k + 1, 2 * k + 1 + n), axis=axis)
                lo = np.take(c, range(0, n), axis=axis)
                soft = (hi - lo) / (2 * k + 1)
        blend = np.zeros(H, np.float32)
        blend[pad:pad + L] = np.clip(u / 0.7, 0, 1)
        blend[pad + L:] = 1
        out_a = full * (1 - blend[None, :]) + soft * blend[None, :]
        surf = pygame.Surface((W, H), pygame.SRCALPHA)
        surf.fill((8, 3, 12, 0))
        pa = pygame.surfarray.pixels_alpha(surf)
        pa[:] = np.clip(out_a * 255, 0, 255).astype(np.uint8)
        del pa
        centre = body.centerx / s - feet[0]
        return gfx.wrap(surf), (X0 / s - centre * self.SHADOW_WIDTH, pad / s)

    def _draw_menu_shadows(self, surface, t):
        """The two of them, when the searchlight is behind them: their shadows down the road at us.

        Drawn over the street's reflection, which a shadow on wet tarmac takes the light out of --
        and then the lights on the figures that were held back from the reflection."""
        later, self._menu_lights_later = getattr(self, '_menu_lights_later', []), []
        for draw, args in later:
            draw(surface, *args)
        now = getattr(self, '_menu_chase_now', None)
        geo = None if now is None else self._menu_scene().beam_now(t)
        if geo is None:
            return
        px, frame, step, lit_p, lit_r = now
        y = self.MENU_STREET
        for kind, x, f, k, scale in (('phantom', px, frame, lit_p, self.MENU_SPRITE),
                                     ('droid', self.MENU_RUNNER_X, step, lit_r, self.MENU_PLAYER_SPRITE)):
            black = k
            if black <= 0:
                continue
            shear = round((x - menu_city.SPIRE[0]) * self.SHADOW_SHEAR_PER_PX * 20) / 20
            shadow, feet = self._road_shadow(kind, f, scale, shear)
            shadow.set_alpha(round(240 * black))
            gfx.blit(surface, shadow, (x - feet[0], y - feet[1] + 1))
            shadow.set_alpha(255)

    @staticmethod
    def _draw_menu_streaks(surface, t, back, top, bottom, colour, count, reach=1.0):
        """Air torn open behind something moving.

        They leave the body's trailing edge and fade as they fall behind it.  Started
        anywhere else they read as loose debris near the figure rather than as its wake.
        """
        span = bottom - top
        for i in range(count):
            phase = (t * 2.3 + i * 0.41) % 1.0
            length = int((18 + 46 * phase) * reach)
            sx = int(back - phase * 62 * reach)
            sy = int(top + span * ((i + 0.5) / count) + math.sin(t * 3 + i) * 3)
            alpha = int(170 * (1 - phase) ** 1.4)
            if alpha < 10:
                continue
            gfx.blit(surface, alpha_rect(length, 2, (*colour, alpha)), (sx - length, sy))

    # The logo (tools/make_logo.py) where the title was set in type.  The intro lands it
    # here, so this is the one place its size and position are decided.
    MENU_LOGO = (72, 62, 470)       # x, y and width it is drawn at
    LOGO_SIZES_KEPT = 24            # sizes kept scaled: the intro's slam and glide ask for a new one a frame

    def _logo_mips(self):
        """The logo file, and halvings of it: each size is scaled from the nearest one above it."""
        mips = getattr(self, '_logo_mip_data', None)
        if mips is None:
            art = pygame.image.load(paths.resource('assets', 'logo.png'))
            if pygame.display.get_surface() is not None:
                art = art.convert_alpha()
            mips = [art]
            while pygame.Surface.get_width(mips[-1]) > 400:
                w, h = pygame.Surface.get_size(mips[-1])
                mips.append(pygame.transform.smoothscale(mips[-1], (w // 2, h // 2)))
            self._logo_mip_data = mips
        return mips

    def logo_at(self, width):
        """The logo *width* wide (in the game's coordinates), sharp at the render scale.  Shared:
        never draw on it."""
        key = (max(8, round(width / 2) * 2), gfx.scale)     # built at a scale, kept for it
        sizes = self.__dict__.setdefault('_logo_sizes', OrderedDict())
        art = sizes.get(key)
        if art is not None:
            sizes.move_to_end(key)
            return art
        mips = self._logo_mips()
        w0, h0 = pygame.Surface.get_size(mips[0])
        real = (max(1, round(key[0] * gfx.scale)), max(1, round(key[0] * h0 / w0 * gfx.scale)))
        source = next((m for m in reversed(mips) if pygame.Surface.get_width(m) >= real[0]), mips[0])
        art = sizes[key] = gfx.wrap(pygame.transform.smoothscale(source, real))
        if len(sizes) > self.LOGO_SIZES_KEPT:
            sizes.popitem(last=False)
        return art

    def logo_rect(self):
        x, y, w = self.MENU_LOGO
        w0, h0 = pygame.Surface.get_size(self._logo_mips()[0])
        return (x, y, w, w * h0 / w0)

    def _draw_menu_title(self, surface, title, t, cache):
        x, y, w, h = self.logo_rect()
        art = self.logo_at(w)
        glitch = title_glitch(t)
        if glitch is not None:
            self._draw_title_torn(surface, cache, art, (x, y), glitch)
        else:
            gfx.blit(surface, art, (x, y))
        self._draw_title_shine(surface, cache, art, (x, y), t)
        self._draw_title_rule(surface, cache)

    def _draw_title_rule(self, surface, cache, alpha=1.0):
        """The rule under the title and the line under that; the intro fades them in as it lands."""
        x = self.MENU_LEFT
        rule_y = self.logo_rect()[1] + self.logo_rect()[3] + 8
        k = max(0.0, min(1.0, alpha))
        if k <= 0:
            return
        # Faded in by its alpha: darkened in its colour instead, it was a dark ghost of itself
        # sitting behind the title as that flew in over it
        line = gfx.surface((self.MENU_COL_W, 2), pygame.SRCALPHA)
        line.fill((0, 70, 95, round(255 * k)))
        gfx.blit(surface, line, (x, rule_y - 1))
        label = cache['label'].render("OUTRUN THE PHANTOM", True, (120, 132, 170))
        if k < 1:
            label = label.copy()
            label.set_alpha(round(255 * k))
        gfx.blit(surface, label, (x + 3, rule_y + 12))

    def _draw_title_torn(self, surface, cache, art, at, glitch):
        """The title mid-glitch: a slice or two of it shoved sideways, and its colours
        pulled apart for those few frames."""
        w, h = art.get_size()
        cuts = sorted((int(fy * h), max(2, int(fh * h)), dx) for fy, fh, dx in glitch.slices)
        if glitch.split:                                 # under the face: fringes, not a wash
            splits = cache.setdefault('title_split', {})
            if splits.get('art') is not art:
                splits['art'] = art
                splits['faces'] = []
                for c in ((255, 0, 90), (0, 120, 255)):
                    face = art.copy()
                    face.fill((*c, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    face.set_alpha(150)
                    splits['faces'].append(face)
            for face, sign in zip(splits['faces'], (-1, 1)):
                gfx.blit(surface, face, (at[0] + sign * glitch.split, at[1]))
        y0 = 0
        for top, height, dx in cuts:                     # the untorn bands, where they are
            if top > y0:
                gfx.blit(surface, art, (at[0], at[1] + y0), (0, y0, w, top - y0))
            y0 = max(y0, top + height)
        if y0 < h:
            gfx.blit(surface, art, (at[0], at[1] + y0), (0, y0, w, h - y0))
        for top, height, dx in cuts:                     # and the torn ones, shoved over
            gfx.blit(surface, art, (at[0] + dx, at[1] + top), (0, top, w, height))

    def _draw_title_shine(self, surface, cache, art, at, t):
        """Every SHINE_EVERY_S a band of light runs across the letters, and only the letters."""
        phase = (t % self.SHINE_EVERY_S) / self.SHINE_S
        if phase >= 1.0:
            return
        shines = cache.setdefault('title_shine', {})
        if shines.get('art') is not art:
            shines.clear()
            shines['art'] = art
            face = art.copy()                           # the logo in white, its own alpha kept
            face.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)
            shines['face'] = face
        face = shines['face']
        w, h = face.get_size()
        step = int(phase * 24)                          # 24 positions, each built once
        lit = shines.get(step)
        if lit is None:
            band = gfx.surface((w, h), pygame.SRCALPHA)
            cx = -60 + (w + 120) * step / 23
            for i, alpha in enumerate((40, 90, 170, 90, 40)):
                off = (i - 2) * 9
                gfx.polygon(band, (255, 255, 255, alpha),
                            [(cx + off - 6, 0), (cx + off + 6, 0), (cx + off - 16, h), (cx + off - 28, h)])
            letters = face.copy()
            pygame.Surface.blit(letters, band, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            # Laid on black first, so the light is only where the letters are: an added
            # surface's alpha is ignored, and its clear pixels are white underneath
            lit = gfx.surface((w, h))
            gfx.blit(lit, letters)
            shines[step] = lit
        gfx.blit(surface, lit, at, special_flags=pygame.BLEND_RGB_ADD)

    def _draw_menu_items(self, surface, t, cache, glitch=0.0):
        """The list: a rule, a label and a marker, rather than seven identical boxes.

        Nothing here is a box.  Seven of those, all the same weight, said every
        choice mattered equally and hid the screen behind them; a list says PLAY
        first and lets the city through between the rows.
        """
        # The highlight is one thing that travels between rows rather than a light that
        # goes off in one and on in the next: drawn first, under every label.
        sel_y = self._ease_selector(t)
        chosen = self.buttons.get(self.selected)
        if sel_y is not None and glitch <= 0.1:
            rect = chosen['rect']
            lead = self.selected == 'play'
            gfx.blit(surface, edge_glow(rect.width, rect.height,
                                        NEON_CYAN if not lead else (120, 255, 235), 60), (rect.x, sel_y))
            gfx.rect(surface, NEON_CYAN, (rect.x, sel_y + 4, 4, rect.height - 8))
        for name, btn in self.buttons.items():
            if btn['hidden']:
                continue
            if glitch > 0.1 and random.random() < glitch * 0.25:
                continue                            # a row that has not settled yet
            rect = btn['rect']
            hot = btn['hover']
            lead = name == 'play'                   # the one thing the screen is for
            slide = int(glitch * random.uniform(-26, 26)) if glitch > 0 else 0
            x, y = rect.x + slide, rect.y
            font = self.row_md if lead else self.row_sm
            colour = WHITE if hot or lead else (150, 162, 196)
            if hot and (sel_y is None or glitch > 0.1):
                gfx.blit(surface, edge_glow(rect.width, rect.height,
                                            NEON_CYAN if not lead else (120, 255, 235), 60), (x, y))
            if not (hot and sel_y is not None and glitch <= 0.1):
                bar = NEON_CYAN if hot else ((0, 130, 150) if lead else (46, 58, 84))
                gfx.rect(surface, bar, (x, y + 4, 4 if hot or lead else 2, rect.height - 8))
            # The label always starts at the same place, hovered or not, with the
            # marker sitting in the gap: a marker that pushed the text along made
            # the whole list twitch as the selection moved down it.
            text_x = x + 34
            label = font.render(btn['text'], True, colour)
            if glitch > 0.25:
                for split, off in (((255, 40, 70), -3), ((0, 120, 255), 3)):
                    torn = font.render(btn['text'], True, split)
                    torn.set_alpha(110)
                    gfx.blit(surface, torn, (text_x + off, y + (rect.height - label.get_height()) // 2))
            gfx.blit(surface, label, (text_x, y + (rect.height - label.get_height()) // 2))
            if btn['note']:
                note = text_surface(btn['note'], 22, (115, 125, 158))
                gfx.blit(surface, note, (text_x + label.get_width() + 12,
                                         y + (rect.height - note.get_height()) // 2 + 2))
            if hot:
                # Drawn rather than typed, so it matches the bar it rides with
                mx, my = x + 14, (sel_y if sel_y is not None and glitch <= 0.1 else y) + rect.height // 2
                gfx.polygon(surface, NEON_CYAN, ((mx, my - 6), (mx + 10, my), (mx, my + 6)))

    def handle_event(self, event, sound=None, menu_elapsed=999.0):
        # Don't process clicks until buttons are visible
        if menu_elapsed < self.BUTTONS_AT_S:
            return None
        shown = {name: btn for name, btn in self.buttons.items() if not btn['hidden']}
        if event.type == pygame.MOUSEMOTION:
            for name, btn in shown.items():
                btn['hover'] = btn['rect'].collidepoint(event.pos)
                if btn['hover']:
                    self.selected = name
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for name, btn in shown.items():
                if btn['rect'].collidepoint(event.pos):
                    return self.activate(name, sound)
        if event.type == pygame.KEYDOWN:
            # The game is played on the keyboard; its menus should be too.
            names = list(shown)
            if names and event.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                step = -1 if event.key in (pygame.K_UP, pygame.K_w) else 1
                if self.selected in names:
                    index = (names.index(self.selected) + step) % len(names)
                else:
                    index = 0 if step > 0 else len(names) - 1
                self.select(names[index])
                if sound: sound.play('click')
            elif (event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d)
                  and self.selected in shown and shown[self.selected]['adjust']):
                shown[self.selected]['adjust'](-1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1)
                if sound: sound.play('click')
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.selected in shown:
                return self.activate(self.selected, sound)
        return None

    def select(self, name):
        self.selected = name
        for other, btn in self.buttons.items():
            btn['hover'] = other == name

    def activate(self, name, sound=None):
        if sound: sound.play('static_click')
        self.last_used = name
        callback = self.buttons[name]['callback']
        if callback: callback()
        return name


# ============================================================================
# THE INTRO — THE HUNT: the Phantom finds the droid, the droid runs, the title lands.
# ============================================================================

PHANTOM_BODY = (150, 30, 45)        # the Phantom's fill, as the menu and the run draw it
EYE_AMBER = (255, 176, 40)


def burning_eye(surf, at, r, brow=0):
    """One of the Phantom's eyes: a hot core in an amber glow, the glow wider than the eye.

    *brow* -1 or 1 flattens its top along a slanted lid that slopes down toward the
    other eye.  At the size of a close-up a round eye reads as a goggle; the lid makes
    it a stare.
    """
    if r < 0.5:
        return
    x, y = at
    box = int(r * 7) + 2
    gfx.blit(surf, glow_circle(box, box // 2, (255, 120, 20, 34)), (x - box / 2, y - box / 2))
    box2 = int(r * 4) + 2
    gfx.blit(surf, glow_circle(box2, box2 // 2, (255, 170, 50, 70)), (x - box2 / 2, y - box2 / 2))
    if not brow:
        gfx.circle(surf, EYE_AMBER, at, max(1, int(r)))
        gfx.circle(surf, (255, 250, 215), at, max(1, int(r * 0.45)))
        return
    inner, outer = (x + brow * r, y - r * 0.05), (x - brow * r, y - r * 0.8)
    slope = (outer[1] - inner[1]) / (outer[0] - inner[0])

    def lidded(cx, cy, rad):
        pts = []
        for i in range(36):
            a = 2 * math.pi * i / 36
            px, py = cx + math.cos(a) * rad, cy + math.sin(a) * rad
            pts.append((px, max(py, inner[1] + (px - inner[0]) * slope)))
        return pts

    gfx.polygon(surf, EYE_AMBER, lidded(x, y, r))
    gfx.polygon(surf, (255, 250, 215), lidded(x, y + r * 0.18, r * 0.5))


def slit_eye(surf, at, r, brow, heat=0.0):
    """One of the Phantom's eyes at a figure's size: the lidded slit of burning_eye, with its light
    shaped like the slit -- wide and flat, falling off softly -- where burning_eye's round glows,
    made for close-ups, read at this size as two orange discs.  *heat* 0..1 burns it hotter."""
    x, y = at
    gw, gh = r * (5 + 2 * heat), r * (1.4 + 0.5 * heat)
    gfx.blit(surf, menu_city.glow_at(round(gw), max(2, round(gh)), (255, 96, 24), 0.55 + 0.45 * heat),
             (x - gw / 2, y - gh / 2), special_flags=pygame.BLEND_RGB_ADD)
    inner, outer = (x + brow * r, y - r * 0.05), (x - brow * r, y - r * 0.8)
    slope = (outer[1] - inner[1]) / (outer[0] - inner[0])

    def lidded(cx, cy, rx, ry):
        pts = []
        for i in range(36):
            a = 2 * math.pi * i / 36
            px, py = cx + math.cos(a) * rx, cy + math.sin(a) * ry
            pts.append((px, max(py, inner[1] + (px - inner[0]) * slope)))
        return pts

    # Long and low, so at the figure's own size it reads as a slit under a lid, not a bead
    gfx.polygon(surf, EYE_AMBER, lidded(x, y + r * 0.15, r * 1.35, r * 0.62))
    core = (255, 250, 215) if heat < 0.5 else (255, 255, 245)
    gfx.polygon(surf, core, lidded(x + brow * r * 0.2, y + r * 0.3, r * 0.7, r * 0.28))


def phantom_big(surf, feet, k, frame, step=0, stretch=(1.0, 1.0), eyes=1.0, body=None, edge=None):
    """The Phantom drawn at *k* times its size from its own shapes: sharp, where blowing up
    a baked frame would be a thumbnail scaled up.  The intro's close-ups are seven times over.
    *body* and *edge* are its colours where they are not its own red (hunted, in the move list)."""
    PHANTOM_BODY, NEON_RED = body or globals()['PHANTOM_BODY'], edge or globals()['NEON_RED']
    outline, arm, claws, wisps = phantom_parts(frame)
    cx, cy = crouch_scale(step)
    sx, sy = cx * stretch[0], cy * stretch[1]
    fx, fy = feet

    def at(p):
        return (fx + p[0] * sx * k, fy + p[1] * sy * k)

    for x, y, r, fade in wisps:
        px, py = at((x, y))
        gfx.blit(surf, glow_circle(int(r * k * 2 + 2), int(r * k * sy), (*NEON_RED, int(130 * fade))),
                 (px - r * k - 1, py - r * k - 1))
    body = [at(p) for p in outline]
    arm = [at(p) for p in arm]
    # The neon halo, on a layer only as big as the body, for its alpha
    xs, ys = [p[0] for p in body + arm], [p[1] for p in body + arm]
    m = 5 * k
    x0, y0 = min(xs) - m, min(ys) - m
    halo = gfx.surface((max(xs) - x0 + m, max(ys) - y0 + m), pygame.SRCALPHA)
    for width, a in ((int(4.5 * k), 34), (int(2.5 * k), 70)):
        for shape in (body, arm):
            gfx.polygon(halo, (*NEON_RED, a), [(px - x0, py - y0) for px, py in shape], max(1, width))
    gfx.blit(surf, halo, (x0, y0))
    gfx.polygon(surf, PHANTOM_BODY, body)
    gfx.polygon(surf, PHANTOM_BODY, arm)
    fw, fh = FACE_SIZE[0] * sx * k, FACE_SIZE[1] * sy * k
    fcx, fcy = at(FACE_CENTRE)
    gfx.ellipse(surf, PHANTOM_VOID, (fcx - fw / 2, fcy - fh / 2, fw, fh))
    lw = max(2, int(k * 0.9))
    gfx.polygon(surf, NEON_RED, body, lw)
    gfx.polygon(surf, NEON_RED, arm, lw)
    for claw in claws:
        gfx.lines(surf, NEON_RED, False, [at(p) for p in claw], lw)
    for y in (-16, -10):
        gfx.line(surf, (200, 40, 60), at((-13, y)), at((8, y)), max(1, lw // 2))
    (bx, by), (ex, ey) = eye_positions(step)
    burning_eye(surf, at((bx, by)), 1.7 * k * eyes, brow=1)
    burning_eye(surf, at((ex, ey)), 1.7 * k * eyes, brow=-1)


class IntroScreen:
    """The cinematic that plays before the menu.

        0.00  dark.  Two eyes open in it.
        1.70  the Phantom's sight: the city in red, a reticle hunting across it
        2.50  ...a false lock, released
        3.28  ...it finds the droid, the only colour in the frame, and locks on
        4.25  the droid bolts: the red tears away and the city floods back in colour
        5.00  the chase, cut on a heartbeat that quickens: wide, its eyes, the droid...
        7.83  it winds up, 8.10 lunges, and time slows
        8.45  three claw marks rip the frame; 8.70 black, and silence
        9.36  the title slams in; the city comes up behind it, the chase still on
       10.35  the title glides to where the menu keeps it, and the menu is there

    Everything is the game's own: the run's city and street, the sprites, the Phantom's
    crouch -- the tell it gives before it lunges in a run.  Drawn live, at the screen's
    own resolution, like the rest of the game.

    The whole of it plays on every launch.  The first time through it cannot be skipped;
    after that ENTER or SPACE skips it (A or START on a pad), and a note says so.
    """

    EYES_OPEN = 0.55
    POV = 1.70
    FALSE_LOCK, FALSE_FREE = 2.50, 2.90
    FIND = 3.28
    LOCK = 3.50
    ZOOM2 = 3.72
    NOTICE = 3.98
    BOLT = 4.25
    PHANTOM_IN = 4.95
    # The heartbeat, quickening; the chase cuts on it
    BEATS = (5.00, 5.60, 6.12, 6.58, 6.98, 7.32, 7.60, 7.83)
    CUTS = ((BOLT, 'wide'), (5.60, 'cu_phantom'), (6.12, 'wide'), (6.58, 'cu_runner'),
            (6.98, 'wide'), (7.32, 'cu_phantom'), (7.60, 'cu_runner'), (7.83, 'wide'))
    WINDUP = 7.83
    LUNGE = 8.10
    SLASH = 8.45
    BLACKOUT = 8.70
    SLAM = 9.25                     # the title comes in from too close...
    HIT = SLAM + 0.11               # ...and lands
    CITY_UP = (9.45, 10.2)
    TAGLINE = 9.75
    HANDOFF = (10.35, 11.05)
    TRANSITION = 11.15
    HINT_AT = 0.5                   # the skip note, once it can be skipped: up from here to the glide
    # Every sound, and when it plays.  The black between the claws and the inhale is silent.
    CUES = {'ambience': (0.0,), 'eyes': (EYES_OPEN,), 'sight': (POV,),
            'tick': (1.95, 2.25, FALSE_LOCK - 0.1, 3.05), 'deny': (FALSE_LOCK + 0.12,),
            'lock': (LOCK,), 'zoom': (ZOOM2,), 'notice': (NOTICE,), 'bolt': (BOLT,),
            'heart': BEATS, 'swish': tuple(at for at, _ in CUTS[1:]), 'riser': (BEATS[0],),
            'windup': (WINDUP,), 'slash': (SLASH,), 'tear': (SLASH + 0.1,),
            'suck': (HIT - 0.39,), 'slam': (HIT,), 'tag': (TAGLINE,)}
    MUSIC_FADE_MS = 1200            # the menu's music rises under the slam
    LATE_S = 0.25                   # a cue later than this is not played

    RUN_SPEED = 1150.0              # px a second the street goes by at full tilt
    STAND_X = 790                   # where the droid stands when it is found
    RUN_X = 0.60                    # ...and where the camera holds it once it runs
    WIDE_ZOOM = 1.75                # the chase is shot closer than the menu: the street fills the frame
    PILLAR_GAP = 3600
    LOGO_W = 780                    # the title's width when it lands, centred
    LOGO_C = (WIDTH // 2, 300)
    CLAW_LINES = (((1010, -60), (300, 780)), ((1150, -60), (440, 780)), ((1290, -60), (580, 780)))

    def __init__(self, menu, audio_dir=AUDIO_DIR):
        self.menu = menu
        self.start_time = None
        self.finished = False
        self.skippable = False          # not the first time through: the game says when
        self.skip_keys = ("ENTER", "SPACE")     # what the note names: the game says, by device
        self._hint_rect = None
        self.enabled = True             # the game's sound setting
        self.volume = 1.0
        self._fired = set()
        self._channels = []
        self._music_due = False
        self.mono = LabelFont(19)
        self.mono_lg = LabelFont(30)
        self.tag_font = LabelFont(24)
        self._scene = gfx.surface((WIDTH, HEIGHT))
        # Two frames drawn into rather than made: a zoom or a grade of the whole screen
        # allocated a frame each time, and at 1080p that was a third of the chase's budget
        self._buffers = [gfx.surface((WIDTH, HEIGHT)) for _ in range(2)]
        self._next_buffer = 0
        self._prepared = False
        self._cam_table = None
        rng = random.Random(7)          # its own, so it never draws on the world's
        self._sparks = [(rng.uniform(0, 2 * math.pi), rng.uniform(380, 1300), rng.uniform(1.5, 3.5),
                         rng.choice((NEON_CYAN, WHITE, NEON_RED, EYE_AMBER))) for _ in range(70)]
        self._lines = [(rng.uniform(0, HEIGHT), rng.uniform(0, WIDTH * 2), rng.uniform(60, 260),
                        rng.uniform(1, 3), rng.uniform(0.5, 1.0)) for _ in range(46)]
        street = menu.MENU_STREET
        self.reticle = Track((self.POV, (330.0, 250.0)), (2.05, (560.0, 330.0), in_out_cubic),
                             (self.FALSE_LOCK, (985.0, 268.0), in_out_cubic),
                             (self.FALSE_FREE, (985.0, 268.0)),
                             (self.FIND, (self.STAND_X + 2.0, street - 52.0), in_out_cubic))
        self.sounds = {}
        try:
            baked = load_baked_sounds(audio_dir and os.path.join(audio_dir, 'intro'), INTRO_SOUND_NAMES)
            self.sounds = baked if baked is not None else self._synthesise()
        except Exception:
            pass

    @staticmethod
    def _synthesise():
        from phantom_chase import intro_sound
        out = {}
        for name, wave in intro_sound.sounds().items():
            pcm = (np.clip(wave, -1, 1) * 32767).astype(np.int16)
            out[name] = pygame.sndarray.make_sound(np.column_stack((pcm, pcm)))
        return out

    # ---- the clock, and the sound on it ----------------------------------------------------
    def start(self):
        # The city is built now, on the black before anything shows, rather than on the
        # frame it first appears in: built there, it was a stall of a tenth of a second
        # right on the cut into its sight
        self.menu._menu_scene().prepare()
        self.menu.prepare_chase()
        self.menu._menu_cache()
        self.start_time = time.time()

    def elapsed(self):
        return 0.0 if self.start_time is None else time.time() - self.start_time

    def update(self, dt):
        if self.start_time is None:
            self.start()
        el = self.elapsed()
        for name, times in self.CUES.items():
            for at in times:
                if el >= at and (name, at) not in self._fired:
                    self._fired.add((name, at))
                    # A cue a stall made late is out of step with the picture, and a
                    # pile of them at once is noise: it is dropped, not caught up
                    if self.enabled and el - at < self.LATE_S:
                        self._play(name)
        if el >= self.HIT and 'music' not in self._fired:
            self._fired.add('music')
            self._music_due = True
        if el >= self.TRANSITION:
            self.finished = True

    def _play(self, name):
        snd = self.sounds.get(name)
        if snd is None:
            return
        try:
            snd.set_volume(self.volume)
            channel = snd.play()
        except Exception:
            return
        if channel is not None:
            self._channels.append((channel, snd))

    def take_music(self):
        """True once, at the slam: when the menu's music should start under it."""
        due, self._music_due = self._music_due, False
        return due

    def stop(self):
        """Cut everything it is playing: skipped, the rain and the riser do not play on.

        Only a channel still playing the intro's own sound: one whose sound has ended is
        free, and the menu's music, started on the slam, can be on it -- stopping every
        channel the intro had ever used cut the music as the menu came up.
        """
        for channel, sound in self._channels:
            try:
                if channel.get_sound() is sound:
                    channel.stop()
            except Exception:
                pass
        self._channels = []

    def _speed(self, t):
        """How fast the street goes by: still, then a bolt to full tilt, then time slowing."""
        if t < self.BOLT:
            return 22.0
        v = self.RUN_SPEED * in_quad(window(t, self.BOLT, self.BOLT + 0.55)) + 22
        if t > self.LUNGE + 0.06:
            v *= 0.14
        return v

    def _cam(self, t):
        """The distance the street has gone by, integrated, so the slow-down never jumps."""
        if self._cam_table is None:
            step, cam, table = 1 / 240, 0.0, []
            for i in range(int(self.TRANSITION / step) + 2):
                table.append(cam)
                cam += self._speed(i * step) * step
            self._cam_table = (step, table)
        step, table = self._cam_table
        return table[max(0, min(len(table) - 1, int(t / step)))]

    # ---- drawing ------------------------------------------------------------------------
    def _buffer(self):
        out = self._buffers[self._next_buffer]
        self._next_buffer ^= 1
        return out

    def _prepare_title(self):
        """What the title needs, built in the half second of black before it, where a
        frame has nothing else to do, rather than in the frames it slams in."""
        self._prepared = True
        for h, col in self.STREAKS:
            self._streak_art(h, col)
        art = self.menu.logo_at(self.LOGO_W)
        self._ghosts = []
        for col in ((255, 0, 70), (0, 200, 255)):
            ghost = art.copy()
            ghost.fill((*col, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._ghosts.append(ghost)

    def draw(self, surface):
        if self.start_time is None:
            return
        t = self.elapsed()
        if t >= self.BLACKOUT and not self._prepared:
            self._prepare_title()
        if t < self.EYES_OPEN and not getattr(self, '_warm', False):
            # The city and its grade once, under the black before the eyes: their first
            # frame cost three, and it fell on the cut into its sight
            self._warm = True
            self._street_scene(surface, t, 400)
            pygame.transform.grayscale(surface, self._buffer())
        gfx.fill(surface, (0, 0, 0))
        if t < self.POV:
            self._draw_eyes(surface, t)
        elif t < self.BOLT:
            self._draw_sight(surface, t)
        elif t < self.BLACKOUT:
            self._draw_chase(surface, t)
        elif t >= self.SLAM:
            self._draw_title(surface, t)
        # (between the claws and the slam: nothing at all, the reason the title lands)
        self._hint_rect = None
        if self.skippable and self.HINT_AT < t < self.HANDOFF[0]:
            self._draw_hint(surface, min(1.0, (t - self.HINT_AT) / 0.3))

    def hint_rect(self):
        """Where the skip note was drawn on the last frame, or None."""
        return self._hint_rect

    def _hint_art(self, keys):
        """The note: each key in a cap, then TO SKIP, light on a dark plate.

        It was grey type a fifth the brightness of the city it sat on.  On a plate it
        reads the same over the black, the red sight, the chase and the title's flash.
        """
        cache = self.__dict__.setdefault('_hint_cache', {})
        art = cache.get(keys)
        if art is None:
            font = LabelFont(20)
            parts = []
            for i, key in enumerate(keys):
                if i:
                    parts.append(('sep', font.render("/", True, (150, 160, 190))))
                parts.append(('cap', font.render(key, True, WHITE)))
            parts.append(('text', font.render("TO SKIP", True, (225, 230, 245))))
            pad_x, gap, cap_pad = 16, 10, 8
            h = font.get_height() + 22
            w = pad_x * 2 + sum(p.get_width() + (cap_pad * 2 if kind == 'cap' else 0) for kind, p in parts)                 + gap * (len(parts) - 1)
            art = gfx.surface((w, h), pygame.SRCALPHA)
            gfx.rect(art, (6, 6, 14, 225), (0, 0, w, h), border_radius=8)
            gfx.rect(art, (70, 80, 115), (0, 0, w, h), 1, border_radius=8)
            x = pad_x
            for kind, part in parts:
                ty = (h - part.get_height()) // 2
                if kind == 'cap':
                    cw = part.get_width() + cap_pad * 2
                    gfx.rect(art, (40, 46, 70), (x, 6, cw, h - 12), border_radius=5)
                    gfx.rect(art, (210, 220, 240), (x, 6, cw, h - 12), 2, border_radius=5)
                    gfx.blit(art, part, (x + cap_pad, ty))
                    x += cw + gap
                else:
                    gfx.blit(art, part, (x, ty))
                    x += part.get_width() + gap
            art = cache[keys] = art
        return art

    def _draw_hint(self, surface, fade):
        art = self._hint_art(tuple(self.skip_keys))
        w, h = art.get_size()
        x, y = WIDTH - w - 84, HEIGHT - h - 34          # clear of the corner brackets of its sight
        if fade < 1:
            art = art.copy()
            art.set_alpha(int(255 * fade))
        gfx.blit(surface, art, (x, y))
        self._hint_rect = (x, y, w, h)

    # 0: the dark, and something in it
    def _draw_eyes(self, surface, t):
        opened = out_back(window(t, self.EYES_OPEN, self.EYES_OPEN + 0.3))
        blink = 1 - 0.95 * math.sin(math.pi * window(t, 1.16, 1.30))
        narrow = 1 - 0.35 * out_cubic(window(t, 1.42, 1.55))
        open_k = opened * blink * narrow
        k = 12.0
        cx, cy = WIDTH // 2 + 40, HEIGHT // 2 + 10
        feet = (cx - eye_positions(0)[0][0] * k - 4.5 * k, cy + 33 * k)
        # The hood, barely: a rim of red light over the eyes, from its back over the crown
        rim = window(t, self.EYES_OPEN + 0.15, 1.4) * (0.75 + 0.25 * math.sin(t * 3))
        if rim > 0:
            outline = phantom_parts(0)[0]
            arc = [(feet[0] + x * k, feet[1] + y * k) for x, y in outline[-2:] + outline[:7]]
            layer = gfx.surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            gfx.lines(layer, (*NEON_RED, int(40 * rim)), False, arc, 22)
            gfx.lines(layer, (*NEON_RED, int(120 * rim)), False, arc, 4)
            gfx.blit(surface, layer, (0, 0))
        for (ex, ey), brow in zip(eye_positions(0), (1, -1)):
            self._eye_opening(surface, (feet[0] + ex * k, feet[1] + ey * k), 1.6 * k, open_k, brow)
        for i, (at, line) in enumerate(((0.95, "> HUNT PROTOCOL"), (1.25, "> SEEKING"))):
            shown = line[:int(max(0.0, t - at) / 0.025)]
            if shown:
                gfx.blit(surface, self.mono_lg.render(shown, True, (200, 30, 50)), (60, 52 + i * 40))

    def _eye_opening(self, surface, at, r, open_k, brow):
        """An eye squashed flat and opening out."""
        if open_k <= 0.02:
            return
        side = int(r * 8)
        eye = gfx.surface((side, side), pygame.SRCALPHA)
        burning_eye(eye, (side / 2, side / 2), r, brow)
        w, h = pygame.Surface.get_size(eye)
        squashed = gfx.wrap(pygame.transform.smoothscale(eye, (w, max(1, round(h * open_k)))))
        gfx.blit(surface, squashed, (at[0] - side / 2, at[1] - side * open_k / 2))

    # 1: its sight
    def _street_scene(self, surf, t, cam):
        """The run's city and the menu's street, drawn onto the frame itself.

        Always the frame, never a surface of its own: the city's layers are encoded for the
        surface they are drawn onto, and moving them from one to another cost 60 ms --
        a stall on whatever frame first did it, which was the one the menu takes over on.
        """
        m = self.menu
        m._menu_scene().draw(surf, cam, t, game_time=m.MENU_NIGHT, world_x=m.MENU_DISTRICT_X)
        m._draw_menu_haze(surf, m._menu_cache())
        m._draw_menu_street(surf, cam, t)

    def _draw_sight(self, surface, t):
        m = self.menu
        cam = 400 + (t - self.POV) * 22
        self._street_scene(surface, t, cam)
        # In its eyes the city is one colour, and only the droid is not
        sight = self._buffer()
        pygame.transform.grayscale(surface, sight)
        sight.fill((255, 70, 82), special_flags=pygame.BLEND_RGB_MULT)
        m._draw_menu_rain(sight, m._menu_cache(), t, cam)
        me, y = m.MENU_PLAYER_SPRITE, m.MENU_STREET
        gfx.blit(sight, ground_pool(int(130 * me), 26, (0, 95, 110)), (self.STAND_X - 65 * me, y - 13),
                 special_flags=pygame.BLEND_RGB_ADD)
        step = int(cam / RUNNER_STRIDE_PX) % RUNNER_FRAMES
        bot = runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, 'run', step,
                           out=(round(RUNNER_W * me), round(RUNNER_H * me)))
        gfx.blit(sight, bot, (self.STAND_X - RUNNER_AX * me, y - RUNNER_AY * me))
        notice = window(t, self.NOTICE, self.NOTICE + 0.1)
        if notice > 0:                                          # its visor flares: it knows
            vx, vy = self.STAND_X + 4, y - 61
            gfx.blit(sight, glow_circle(30, int(12 * notice), (255, 60, 160, 255)), (vx - 15, vy - 15),
                     special_flags=pygame.BLEND_RGB_ADD)
            gfx.line(sight, (255, 200, 235), (vx - 16 * notice, vy), (vx + 16 * notice, vy), 1)
        zoom = 1.0 if t < self.LOCK else (1.7 if t < self.ZOOM2 else 2.6)
        if zoom > 1:
            sight = self._zoomed(sight, (self.STAND_X + 2, y - 52), zoom)
        gfx.blit(surface, sight, (0, 0))
        self._hud(surface, t, zoom)

    def _zoomed(self, surf, centre, z, smooth=False, anchor=None):
        """A digital zoom on *centre* -- or holding *anchor* where it is on screen.

        Chunky for its sight, a machine's zoom stepping in; smooth for the chase camera.
        """
        w, h = WIDTH / z, HEIGHT / z
        if anchor is not None:
            x, y = anchor[0] - anchor[0] / z, anchor[1] - anchor[1] / z
        else:
            x, y = centre[0] - w * 0.5, centre[1] - h * 0.62
        x, y = max(0, min(WIDTH - w, x)), max(0, min(HEIGHT - h, y))
        s = gfx.scale
        part = pygame.Surface.subsurface(surf, (round(x * s), round(y * s), round(w * s), round(h * s)))
        out = self._buffer()
        (pygame.transform.smoothscale if smooth else pygame.transform.scale)(part, pygame.Surface.get_size(out), out)
        return out

    def _hud(self, surface, t, zoom):
        red, hot = (255, 50, 70), (255, 220, 225)
        for cx, cy, dx, dy in ((30, 30, 1, 1), (WIDTH - 30, 30, -1, 1), (30, HEIGHT - 30, 1, -1),
                               (WIDTH - 30, HEIGHT - 30, -1, -1)):
            gfx.line(surface, red, (cx, cy), (cx + 40 * dx, cy), 2)
            gfx.line(surface, red, (cx, cy), (cx, cy + 40 * dy), 2)
        gfx.blit(surface, self.mono.render("PHANTOM // SIGHT", True, red), (48, 44))
        rng = random.Random(int(t * 30))
        gfx.blit(surface, self.mono.render(f"RNG {rng.randint(300, 999):04d}m   ZOOM x{zoom:.1f}", True,
                                           (200, 40, 60)), (48, HEIGHT - 62))
        for i in range(24):                                     # the bearing ruler, sliding
            y = 120 + (i * 20 + int(t * 90)) % 480
            gfx.line(surface, (160, 30, 45), (WIDTH - 52, y), (WIDTH - 40 - (8 if i % 4 == 0 else 0), y), 1)
        if t < self.LOCK:
            rx, ry = self.reticle(t)
            false_lock = self.FALSE_LOCK - 0.1 < t < self.FALSE_FREE
            close = 0.5 * out_cubic(window(t, self.FALSE_LOCK - 0.1, self.FALSE_LOCK + 0.08)) if false_lock else 0
            if t > self.FIND - 0.05:
                close = out_expo(window(t, self.FIND - 0.05, self.LOCK))
            self._brackets(surface, (rx, ry), 70 - 34 * close, red if close < 0.95 else hot, 2)
            gfx.line(surface, red, (rx - 10, ry), (rx + 10, ry), 1)
            gfx.line(surface, red, (rx, ry - 10), (rx, ry + 10), 1)
            if false_lock and t > self.FALSE_LOCK and int(t * 14) % 2 == 0:
                gfx.blit(surface, self.mono.render("NO MATCH", True, red), (rx + 46, ry - 8))
            return
        # Locked: the brackets tight round the droid, wherever the zoom has put it
        sx, sy = WIDTH * 0.5, HEIGHT * 0.62
        size = 34 * zoom * 0.9
        self._brackets(surface, (sx, sy), size, hot if math.sin(t * 40) > -0.4 else red, 3)
        ts = self.mono_lg.render("TARGET ACQUIRED", True, hot)
        x, y = WIDTH // 2 - ts.get_width() // 2, int(sy - size - 70)
        gfx.blit(surface, alpha_rect(ts.get_width() + 28, ts.get_height() + 12, (200, 10, 40, 200)), (x - 14, y - 6))
        gfx.blit(surface, ts, (x, y))

    @staticmethod
    def _brackets(surface, c, half, colour, w):
        x, y = c
        arm = max(10, half * 0.45)
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            px, py = x + dx * half, y + dy * half
            gfx.line(surface, colour, (px, py), (px - dx * arm, py), w)
            gfx.line(surface, colour, (px, py), (px, py - dy * arm), w)

    # 2: the chase
    def _shot(self, t):
        shot, since = 'wide', self.BOLT
        for start, name in self.CUTS:
            if t >= start:
                shot, since = name, start
        return shot, since

    def _draw_chase(self, surface, t):
        shot, since = self._shot(t)
        cam = 400 + (self.BOLT - self.POV) * 22 + self._cam(t) - self._cam(self.BOLT)
        if shot == 'wide':
            frame = self._wide(surface, t, cam)
        else:
            frame = self._closeup(t, since, cam, phantom=shot == 'cu_phantom')
        if t > self.SLASH:
            frame = self._torn(frame, t)
        gfx.fill(surface, (0, 0, 0))
        gfx.blit(surface, frame, (0, 0))            # still: no shake (Aman, 15 November)
        flood = window(t, self.BOLT, self.BOLT + 0.32)
        if flood < 1:
            self._bolt_tear(surface, t, flood)
        # A cut lands with a flash of the shot's own colour
        k = 1 - window(t, since, since + 0.08)
        if k > 0 and since != self.BOLT:
            col = NEON_RED if shot == 'cu_phantom' else NEON_CYAN if shot == 'cu_runner' else WHITE
            gfx.fill(surface, tuple(int(c * 0.27 * k) for c in col), None, pygame.BLEND_RGB_ADD)
        if t > self.SLASH:
            self._claws(surface, t)

    def _wide(self, surface, t, cam):
        m = self.menu
        scene = surface                 # the city on the frame itself, then zoomed off it: see _street_scene
        self._street_scene(scene, t, cam)
        m._draw_menu_reflection(scene, t)
        m._draw_menu_rain(scene, m._menu_cache(), t, cam)
        y = m.MENU_STREET
        z = self.WIDE_ZOOM
        frame = self._zoomed(scene, (WIDTH * 0.5, y), z, smooth=True, anchor=(WIDTH * 0.5, y))
        y += 16
        # The droid: kicked forward by the bolt, the camera catching it up
        rx = Track((self.BOLT, 760.0), (self.BOLT + 0.28, 960.0, out_expo),
                   (self.BOLT + 1.2, WIDTH * self.RUN_X, in_out_cubic))(t)
        # It: in from the left, closing in steps, then the lunge
        px = Track((self.PHANTOM_IN, -200.0), (5.35, rx - 520, out_cubic), (6.4, rx - 400, in_out_cubic),
                   (7.3, rx - 290, in_out_cubic), (self.WINDUP, rx - 235, in_out_cubic),
                   (self.LUNGE, rx - 245), (self.SLASH, rx - 80, out_expo))(t)
        px += math.sin(t * 5) * 8
        step = crouch_step(window(t, self.WINDUP, self.LUNGE - 0.05)) if self.WINDUP <= t < self.LUNGE else 0
        lunge = window(t, self.LUNGE, self.SLASH)
        lift = -math.sin(math.pi * min(1.0, lunge * 1.2)) * 90 if lunge > 0 else 0.0
        pk, rk = m.MENU_SPRITE * z, m.MENU_PLAYER_SPRITE * z
        if t > self.PHANTOM_IN:
            m._draw_menu_streaks(frame, t * 2.5, px - ANCHOR_X * pk + 30, y - 150, y - 40, NEON_RED, 8)
            gfx.blit(frame, ground_pool(int(170 * pk), 40, (150, 12, 40)), (px - 85 * pk, y - 20),
                     special_flags=pygame.BLEND_RGB_ADD)
            stretch = (1 + 0.45 * lunge, 1 - 0.15 * lunge)
            phantom_big(frame, (px, y + lift), pk, int(t * PHANTOM_FPS * 2) % PHANTOM_FRAMES,
                        step, stretch, eyes=1.0 + 0.8 * lunge)
        m._draw_menu_streaks(frame, t * 2.5, rx - RUNNER_AX * rk + 16, y - 130, y - 40, NEON_CYAN, 7)
        gfx.blit(frame, ground_pool(int(130 * rk), 34, (0, 95, 110)), (rx - 65 * rk, y - 17),
                 special_flags=pygame.BLEND_RGB_ADD)
        stride = int(cam / RUNNER_STRIDE_PX) % RUNNER_FRAMES
        pose = 'dash' if t < self.BOLT + 0.5 or lunge > 0 else 'run'
        bot = runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, pose, stride,
                           out=(round(RUNNER_W * rk), round(RUNNER_H * rk)))
        gfx.blit(frame, bot, (rx - RUNNER_AX * rk, y - RUNNER_AY * rk))
        self._pillars(frame, cam)
        # Time slows as it leaps: the camera pushes in on the two of them
        push = in_out_cubic(window(t, self.LUNGE, self.SLASH))
        if push > 0:
            return self._zoomed(frame, ((px + rx) / 2, y - 70), 1 + 0.4 * push, smooth=True)
        return frame

    def _pillars(self, frame, cam):
        """Supports of an overpass whipping by in front: the speed, said by something near."""
        near = cam * 4.2
        for i in range(-1, 3):
            x = i * self.PILLAR_GAP - near % self.PILLAR_GAP + 300
            if x < -400 or x > WIDTH + 200:
                continue
            for smear, a in ((150, 40), (90, 80), (40, 150), (0, 255)):
                gfx.blit(frame, alpha_rect(130, HEIGHT, (6, 5, 14, a)), (x + smear, 0))
            edge = NEON_PINK if int((near + 300 - x) // self.PILLAR_GAP) % 2 else NEON_CYAN
            gfx.rect(frame, edge, (x, 0, 4, HEIGHT))
            gfx.blit(frame, alpha_rect(18, HEIGHT, (*edge, 50)), (x - 7, 0))

    def _closeup(self, t, since, cam, phantom):
        surf = self._scene
        col = NEON_RED if phantom else NEON_CYAN
        gfx.fill(surf, (24, 4, 12) if phantom else (2, 14, 24))
        # Speed lines streaming past behind the face: the only background a close-up needs
        for y, x0, ln, w, a in self._lines:
            x = WIDTH - ((x0 + t * 2600 * a) % (WIDTH + 600)) + 300
            gfx.line(surf, tuple(int(v * (0.25 + 0.5 * a)) for v in col), (x, y), (x + ln * (1 + a), y), int(w))
        push = 1 + 0.10 * window(t, since, since + 0.45)
        if phantom:
            k = 7.2 * push
            phantom_big(surf, (WIDTH * 0.48 - 8 * k, HEIGHT * 0.5 + 34 * k), k,
                        int(t * PHANTOM_FPS * 2) % PHANTOM_FRAMES, eyes=1.0 + 0.5 * math.sin(t * 30) ** 2)
            return surf
        # The droid, its own afterimages streaming off it
        k = 4.0 * push
        step = int(cam / RUNNER_STRIDE_PX) % RUNNER_FRAMES
        size = (round(RUNNER_W * k), round(RUNNER_H * k))
        x, y = WIDTH * 0.55 - RUNNER_AX * k, HEIGHT * 0.5 + 34 * k - RUNNER_AY * k
        for i, a in ((4, 30), (3, 50), (2, 80), (1, 120)):
            gfx.blit(surf, runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, 'dash', step, ghost=a, out=size),
                     (x - i * 46, y))
        gfx.blit(surf, runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, 'dash', step, out=size), (x, y))
        return surf

    def _bolt_tear(self, surface, t, flood):
        """Its red sight, ripped away in strips as the droid kicks off."""
        rng = random.Random(int(t * 120))
        for _ in range(int(14 * (1 - flood))):
            gfx.blit(surface, alpha_rect(rng.randint(300, WIDTH), rng.randint(6, 40),
                                         (255, 40, 60, int(150 * (1 - flood)))),
                     (rng.randint(-200, WIDTH - 200), rng.randint(0, HEIGHT - 30)))
        if flood < 0.25:
            k = 0.55 * (1 - flood * 4)
            gfx.fill(surface, (int(60 * k), int(255 * k), int(255 * k)), None, pygame.BLEND_RGB_ADD)

    @staticmethod
    def _gouge(a, b, k, width):
        """A tapered, slightly bowed claw mark from *a* toward *b*, drawn as far as *k*."""
        left, right = [], []
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln
        for i in range(25):
            u = i / 24 * k
            bow = math.sin(math.pi * u) * 12
            cx, cy = a[0] + dx * u + nx * bow, a[1] + dy * u + ny * bow
            w = width * math.sin(math.pi * min(1.0, u / max(k, 1e-3))) ** 1.4
            left.append((cx + nx * w, cy + ny * w))
            right.append((cx - nx * w, cy - ny * w))
        return left + right[::-1]

    def _claws(self, surface, t):
        """Three marks raked across the frame, one after another, white-hot inside."""
        layer = None
        for i, (a, b) in enumerate(self.CLAW_LINES):
            k = out_expo(window(t, self.SLASH + i * 0.035, self.SLASH + i * 0.035 + 0.08))
            if k <= 0:
                continue
            if layer is None:                          # the glow, all three on one layer
                layer = gfx.surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            for w, c in ((54, (255, 20, 60, 40)), (30, (255, 30, 70, 100))):
                gfx.polygon(layer, c, self._gouge(a, b, k, w))
        if layer is not None:
            gfx.blit(surface, layer, (0, 0))
        for i, (a, b) in enumerate(self.CLAW_LINES):  # and the marks themselves, solid, over it
            k = out_expo(window(t, self.SLASH + i * 0.035, self.SLASH + i * 0.035 + 0.08))
            if k > 0:
                for w, c in ((17, (255, 50, 90)), (10, (255, 190, 205)), (5, WHITE)):
                    gfx.polygon(surface, c, self._gouge(a, b, k, w))

    TEAR_BAND = 3                   # rows of the torn frame moved together

    def _torn(self, frame, t):
        """After the marks, the frame comes apart along them: each piece between two marks
        shoved along its cut.  Moved a band of rows at a time, span by span -- one frame's
        worth of pixels, where a masked copy of the frame per piece was four."""
        k = out_cubic(window(t, self.SLASH + 0.1, self.BLACKOUT))
        if k <= 0:
            return frame
        out = self._buffer()
        gfx.fill(out, (0, 0, 0))
        s = gfx.scale
        shifts = [(round((i - 1.5) * 26 * k * 0.68 * s), round(-(i - 1.5) * 26 * k * 0.73 * s))
                  for i in range(len(self.CLAW_LINES) + 1)]
        band = max(1, round(self.TEAR_BAND * s))
        width, height = pygame.Surface.get_size(out)
        lines = [(a[0] * s, a[1] * s, (b[0] - a[0]) / (b[1] - a[1])) for a, b in self.CLAW_LINES]
        blit = pygame.Surface.blit
        for y in range(0, height, band):
            yc = y + band / 2
            xs = [0] + [min(width, max(0, round(ax + (yc - ay) * slope))) for ax, ay, slope in lines] + [width]
            for x0, x1, (dx, dy) in zip(xs, xs[1:], shifts):
                if x1 > x0:
                    blit(out, frame, (x0 + dx, y + dy), (x0, y, x1 - x0 + 1, band))
        return out

    # 3: the title
    def logo_rect(self, t):
        """Where the title is at *t*: centred as it lands, then gliding to the menu's place for it."""
        scale = Track((self.SLAM, 2.6), (self.HIT, 1.0, in_cubic), (self.HIT + 0.09, 1.035, out_quad),
                      (self.HIT + 0.3, 1.0, in_out_cubic))(t)
        hand = in_out_cubic(window(t, *self.HANDOFF))
        mx, my, mw, mh = self.menu.logo_rect()
        lw = self.LOGO_W * scale
        lh = mh * lw / mw
        w = lw + (mw - lw) * hand
        h = lh + (mh - lh) * hand
        cx = self.LOGO_C[0] + (mx + mw / 2 - self.LOGO_C[0]) * hand
        cy = self.LOGO_C[1] + (my + mh / 2 - self.LOGO_C[1]) * hand
        return (cx - w / 2, cy - h / 2, w, h)

    @functools.lru_cache(maxsize=17)
    def _title_shade(self, level):
        """A soft oval of shade, *level* 0-16 of its full depth: under the title while it is centred,
        where the city's lit signs would otherwise sit behind its letters and its line."""
        surf = gfx.surface((860, 380), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))
        steps = 20
        for i in range(steps):                  # each oval laid on the last, so the middle is deepest
            k = 1 - i / steps
            layer = gfx.surface((860, 380), pygame.SRCALPHA)
            layer.fill((0, 0, 0, 0))
            gfx.ellipse(layer, (4, 3, 14, int(13 * level / 16)), (430 - 430 * k, 190 - 190 * k, 860 * k, 380 * k))
            pygame.Surface.blit(surf, layer, (0, 0))
        return surf

    def _draw_title(self, surface, t):
        m = self.menu
        hand = in_out_cubic(window(t, *self.HANDOFF))
        # The city comes up behind the title, the chase still going on in it: the menu's
        # own scene on the menu's own clock, so the menu takes over without a jump
        up = in_out_cubic(window(t, *self.CITY_UP))
        if up > 0:
            scene = surface
            mt = pygame.time.get_ticks() / 1000
            cam = mt * m.MENU_SCROLL
            cache = m._menu_cache()
            city = m._menu_scene()
            city.boards_alpha = hand                    # no lit billboard behind the centred title
            city.draw(scene, cam, mt, game_time=m.MENU_NIGHT, world_x=m.MENU_DISTRICT_X)
            city.boards_alpha = 1.0
            m._draw_menu_haze(scene, cache)
            m._draw_menu_street(scene, cam, mt)
            city.draw_sweep(scene, mt, cam)
            m._draw_menu_chase(scene, cam, mt)
            m._draw_menu_reflection(scene, mt)
            m._draw_menu_shadows(scene, mt)
            m._draw_menu_rain(scene, cache, mt, cam)
            if hand > 0:
                cache['menu_scrim'].set_alpha(int(255 * hand))
                gfx.blit(scene, cache['menu_scrim'], (0, 0))
                cache['menu_scrim'].set_alpha(255, pygame.RLEACCEL)
                m._draw_title_rule(scene, cache, (hand - 0.85) / 0.15)   # not till the title has landed
            if hand < 1:                                # a soft shade under the centred title and its line
                lx, ly, lw, lh = self.logo_rect(t)
                shade = self._title_shade(round(16 * (1 - hand)))
                sw, sh = shade.get_size()
                gfx.blit(scene, shade, (lx + lw / 2 - sw / 2, ly + lh * 0.7 - sh / 2))
            if up < 1:                                  # rising out of the black
                v = int(255 * up)
                gfx.fill(surface, (v, v, v), None, pygame.BLEND_RGB_MULT)
        x, y, w, h = self.logo_rect(t)
        art = m.logo_at(w)
        hit = t >= self.HIT
        pos = (x, y)                                # the title lands still: no shake
        fade_in = window(t, self.SLAM, self.SLAM + 0.05)
        # Its colours pulled apart as it comes in, snapping together as it lands
        split = 16 * (1 - out_cubic(window(t, self.HIT, self.HIT + 0.3)))
        if hit and split > 0.5:
            gx = self.LOGO_C[0] - self.LOGO_W / 2 + pos[0] - x
            gy = pos[1] + h / 2 - self._ghosts[0].get_height() / 2
            for ghost, sgn in zip(self._ghosts, (-1, 1)):
                gfx.blit(surface, ghost, (gx + sgn * split, gy), special_flags=pygame.BLEND_RGB_ADD)
        if fade_in < 1:
            art = art.copy()
            art.set_alpha(int(255 * fade_in))
        gfx.blit(surface, art, pos)
        if hit:
            self._impact(surface, t, self.LOGO_C)
        self._tagline(surface, t, y + h + 26, hand)

    def _impact(self, surface, t, c):
        k = window(t, self.HIT, self.HIT + 0.16)
        if k < 1:
            v = int(85 * (1 - k) ** 3)
            gfx.fill(surface, (v, v, v), None, pygame.BLEND_RGB_ADD)
        # An anamorphic streak through the title: the lens catching the hit
        f = window(t, self.HIT, self.HIT + 0.7)
        if f < 1:
            reach = 200 + 900 * out_expo(f)
            fade = (1 - f) ** 1.5
            v = int(255 * fade)
            for h, col in self.STREAKS:
                base = self._streak_art(h, col)
                st = pygame.transform.smoothscale(base, (gfx.px(reach * 2), pygame.Surface.get_height(base)))
                st.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
                gfx.blit(surface, st, (c[0] - reach, c[1] - h / 2 - 8), special_flags=pygame.BLEND_RGB_ADD)
        ring = window(t, self.HIT, self.HIT + 0.5)
        if ring < 1:
            r = 60 + 620 * out_cubic(ring)
            layer = gfx.surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            gfx.circle(layer, (120, 255, 255, int(160 * (1 - ring) ** 2)), c, r, 3)
            gfx.blit(surface, layer, (0, 0))
        dt = t - self.HIT
        if dt < 0.9:
            fade = 1 - dt / 0.9
            for ang, v, size, col in self._sparks:
                d = v * dt * (1 - dt * 0.45)
                x, y = c[0] + math.cos(ang) * d, c[1] + math.sin(ang) * d * 0.6 + 260 * dt * dt
                tail = (x - math.cos(ang) * 22 * fade, y - math.sin(ang) * 13 * fade)
                gfx.line(surface, tuple(int(cc * fade) for cc in col), tail, (x, y), max(1, int(size * fade)))

    STREAKS = ((26, (0, 60, 90)), (10, (0, 160, 220)), (3, (200, 255, 255)))   # (height, colour) of each layer

    @staticmethod
    @functools.lru_cache(maxsize=8)
    def _streak_art(h, col):
        """A lens streak 128 across at full strength: brightest at its middle, stretched when used."""
        w = 128
        s = gfx.surface((w, h))
        gfx.fill(s, (0, 0, 0))
        for x in range(0, w, 2):
            k = (1 - abs(x / w * 2 - 1)) ** 2.2
            for y in range(h):
                v = (1 - abs(y / max(1, h - 1) * 2 - 1)) ** 1.2 * k if h > 1 else k
                gfx.rect(s, tuple(int(c * v) for c in col), (x, y, 2, 1))
        return s

    def _tagline(self, surface, t, y, hand):
        """OUTRUN THE PHANTOM, decoding under the title, gone by the time it reaches the menu."""
        fade = 1 - hand
        if t < self.TAGLINE or fade <= 0.02:
            return
        text = "OUTRUN  THE  PHANTOM"
        n = (t - self.TAGLINE) / 0.03
        rng = random.Random(int(t * 24))
        shown = ''.join(ch if i < n - 6 else (rng.choice('#%&@*/\\') if i < n and ch != ' ' else ' ')
                        for i, ch in enumerate(text))
        ts = self.tag_font.render(' '.join(shown), True, (140, 220, 235))
        if fade < 1:            # faded out, not darkened: dimmed in its colour it was a dark ghost over the city
            ts = ts.copy()
            ts.set_alpha(round(255 * max(0.0, fade * 2 - 1)))
        gfx.blit(surface, ts, (WIDTH // 2 - ts.get_width() // 2, y))


# ============================================================================
# GAME — Main controller
# ============================================================================

# ============================================================================
# SIMULATION CORE — renderer-free, wall-clock-free world step
# ============================================================================

def _sim_proxy(name):
    """Property forwarding Game.<name> to Game.sim.<name>."""
    return property(lambda self: getattr(self.sim, name),
                    lambda self, value: setattr(self.sim, name, value))


class Blast:
    """One Adrenaline Rush, where it went off and how many frames ago."""
    __slots__ = ('x', 'y', 'age')

    def __init__(self, x, y):
        self.x, self.y, self.age = x, y, 0


class _Masked:
    """Held keys with some hidden: the throw keys while they are the trap's."""
    __slots__ = ('keys', 'hidden')

    def __init__(self, keys, hidden):
        self.keys, self.hidden = keys, hidden

    def __getitem__(self, code):
        return code not in self.hidden and self.keys[code]


class PhantomPad:
    """What a person playing the Phantom asks of it this frame, read from the same buttons a
    runner plays with.  Its body runs on by itself: HOLDBACK turns it back, DASH held is its
    sprint and tapped its pounce, JUMP jumps (and once more in the air).  Its Eye moves on the
    EYE keys (the right stick, the mouse, I J K L), and where it is SHOOT raises a wall,
    BREAKTHROUGH (B) calls a strike and SUPER blinks the body there.  One control scheme for both
    roles, so swapping who is the Phantom each round asks no one to learn another."""
    __slots__ = ('back', 'sprint', 'jump', 'pounce', 'eye', 'wall', 'strike', 'blink')
    BACK, SPRINT = (pygame.K_LEFT,), (pygame.K_LSHIFT, pygame.K_RSHIFT)
    JUMP, BLINK, WALL = (pygame.K_SPACE, pygame.K_UP), (SUPER_KEY,), (pygame.K_f,)
    STRIKE = (BREAKTHROUGH_KEY,)

    def __init__(self, back=False, sprint=False, jump=False, pounce=False, eye=(0, 0), wall=False,
                 strike=False, blink=False):
        self.back, self.sprint = back, sprint
        self.jump, self.pounce = jump, pounce                           # fresh presses, as are the casts
        self.eye = eye                  # (dx, dy), each -1, 0 or 1: the way the Eye is pushed
        self.wall, self.strike, self.blink = wall, strike, blink

    @classmethod
    def read(cls, keys, before=None):
        """From this frame's keys, and last frame's for what was pressed afresh."""
        def held(k, codes):
            return k is not None and any(k[code] for code in codes)

        def pressed(codes):
            return held(keys, codes) and not held(before, codes)
        left, right, up, down = (bool(keys is not None and keys[k]) for k in EYE_KEYS)
        return cls(back=held(keys, cls.BACK), sprint=held(keys, cls.SPRINT), jump=pressed(cls.JUMP),
                   pounce=pressed(cls.SPRINT), eye=(right - left, down - up), wall=pressed(cls.WALL),
                   strike=pressed(cls.STRIKE), blink=pressed(cls.BLINK))


class _NoPhase:
    """A wall raised by the Phantom takes nothing from any random stream."""
    @staticmethod
    def random():
        return 0.0


class Seat:
    """One player's place in a run.  A runner's seat holds everything of the run that is that
    runner's own -- their body, their trap and super, their coins' scale, their score and their
    tallies -- and SimCore reads them as its own attributes (sim.player, sim.trap, ...) for the
    seat it is stepping (sim.seat), so the rules are written once, for a runner.  A run on your
    own has the one seat; a room has a seat for each player, a Phantom's among them."""

    RUNNER, PHANTOM = 'runner', 'phantom'
    # SimCore's attributes that are the stepped seat's (SimCore reads them through properties)
    STATE = ('player', 'owned_abilities', 'blasts', 'score', 'ran_from',
             'trap', 'trap_charge', 'trap_jam_frames', 'trap_aim', 'trap_aiming', '_trap_keys',
             '_trap_swallowed', 'traps_thrown', 'jams',
             'super_charge', 'hunt', 'strikes', '_super_held', 'reversals', 'banishes',
             '_coin_step', '_coin_frame', 'pads_taken', 'powerups_taken', 'vent_frames',
             'bulkheads_broken', 'walls_smashed')

    def __init__(self, role=RUNNER, owned_abilities=None):
        self.role = role
        self.keys = None                # a Phantom seat's keys this frame
        self.owned_abilities = {} if owned_abilities is None else owned_abilities
        self.player = None
        self.ran_from = 0.0
        self.out = None                 # how a runner went out of the round, if they have
        self.out_at = None              # ...and when (the rules' frame)
        self.snared = 0                 # frames left slowed by another runner (versus)


def _seat_state(name):
    return property(lambda sim: getattr(sim.seat, name), lambda sim, value: setattr(sim.seat, name, value))


class SimCore:
    """The simulated world, with no rendering and no wall-clock reads.

    Owns the world generator, the player, the chaser and the airborne hazards,
    and advances all of them one fixed timestep at a time.  ``Game`` drives it
    at 60fps alongside a real renderer; ``phantom.runner`` drives it headlessly
    as fast as the CPU allows.  Given the same seed and the same input sequence
    the two produce identical trajectories, which is what makes experiments
    reproducible.

    Anything that reads the wall clock, the keyboard or the screen stays in
    ``Game``.  Time here is derived from :attr:`frame`, never from
    ``pygame.time.get_ticks()``.
    """

    # Its devices, each behind an outlet: what it asks of them is played, held or dropped by
    # fx_mode (phantom_chase/fx.py), so rollback can step a frame twice and be heard once.
    sound = senses.Senses()
    particles = senses.Senses()
    camera = senses.Senses()
    fx_mode = senses.LIVE
    rules = None                    # a room's rules (phantom_chase/versus.py); None on your own
    play_level = 'normal'           # the player's difficulty (tuning.DIFFICULTY): the shell sets it
    blaster_skin = None             # the runner's blaster skin (tuning.BLASTER_SKINS), looks only: the shell sets it

    def __init__(self, particles, sound, camera, owned_abilities=None,
                 controller_factory=None, runs_played=None):
        self.fx = []                    # effects held (fx_mode HOLD), in the order asked for
        self.seats = [Seat()]           # one runner: a run on your own
        self.seat = self.seats[0]       # the one being stepped, whose state sim.player etc. are
        self.particles = particles
        # How many runs the player has behind them, for the Rookie's newcomer ease
        # (newcomer_ease).  The shell passes it from the save; None, the default, is no
        # ease at all, so a measurement plays the Phantom as shipped.  Never read from the save here.
        self.runs_played = runs_played
        self.god = False                # the developer panel's god mode: a run that cannot end
        self.sound = sound
        self.camera = camera
        self.owned_abilities = {} if owned_abilities is None else owned_abilities
        # Builds the chaser's controller for each new run.  None means the
        # scripted rules, which is what the game ships with; training and
        # --policy runs inject their own.  A factory rather than an instance so
        # every run starts the controller fresh.
        self.controller_factory = controller_factory
        # A stand-in stream until the run's own reset takes one: building a sim must not move
        # Python's, or the run a seed names would depend on how many sims were built after it
        self.reset_world_state(seed=0)

    # ---- lifecycle -------------------------------------------------------

    def reset_world_state(self, seed=None):
        """Clear the run.  The simulation half of the old Game.reset_game()."""
        self.frame = 0
        self.rng = self._stream(seed)
        self.world = self._new_world()
        self.enemy = None
        self.cyber_gun = CyberGun()
        self.heli_bomber = HeliBomber()
        self.game_time = 0; self.difficulty = 0
        self.district = 0               # which district of the run the player is in
        self.echo = None                # the split's second Phantom, while it lasts
        self.rival = None               # 2v2's second Phantom, the second Phantom seat's to steer
        self.setpiece = None            # [kind, frames of warning left] while one is coming
        self.setpieces_done = set()     # districts whose set piece has been played
        self.laser_zaps = 0             # times a laser gate zapped a Phantom
        self.crossfires = 0             # times a Cyber Gun shot or a bomb landed on one
        self.spike_staggers = 0         # times a spike bed sprang on one
        self.downdrafts = 0             # times a vent ridden out slammed one back down
        self.slips = 0                  # Phase Shift eruptions got out of the way of
        self.counters = 0               # blaster shots landed on the Phantom's wind-up
        self.rubble = []                # the shards of smashed bulkheads, lying in the street
        self.world_ready = False
        for seat in self.seats:
            self.seat = seat
            self._reset_seat()
        self.seat = self.seats[0]

    def _reset_seat(self):
        """Clear the stepped seat's part of the run."""
        self.seat.out = self.seat.out_at = None
        self.seat.snared = 0
        self.score = 0
        self.player = None
        self.blasts = []                # Adrenaline Rush: the blasts of catches lived through
        self.bulkheads_broken = 0
        self.walls_smashed = 0          # street walls a Wall Breaker dash went through
        self._coin_step, self._coin_frame = 0, -10_000      # the coin's sound: where a run of coins is on its scale
        self.pads_taken = 0             # launch pads fired, power-ups picked up, frames riding a vent:
        self.powerups_taken = 0         # for the missions
        self.vent_frames = 0
        # The trap: the one in the world (flying or armed), the one held, and how it is aimed.
        # trap_aim is the shell's to set before each step (phantom_chase/trap.py says what it
        # holds); trap_aiming is the sim's answer, for the shell to draw the arc by.
        self.trap = None
        self.trap_charge = traps.Charge(TRAP_COOLDOWN)
        self.trap_jam_frames = TRAP_JAM_FRAMES     # init_world sets both from the trap's level
        self.trap_aim = None
        self.trap_aiming = False
        self._trap_keys = frozenset()   # the throw keys held last frame, to find a fresh press
        self._trap_swallowed = set()    # ...and those held while aiming, kept from the dash and blaster
        self.traps_thrown = 0
        self.jams = 0                   # times a trap jammed a Phantom
        # The super (tuning: the Reversal): its charge, the frames of the hunt left, the
        # strikes landed in it, and how many were started and how many ended in a banishing
        self.super_charge = 0
        self.hunt = 0
        self.strikes = 0
        self._super_held = False
        self.reversals = 0
        self.banishes = 0

    # The threat calendar (tuning): walls and spikes by chunk, the Cyber Gun and the Heli Bomber
    # by district.  Off, nothing arrives that is not brought: the tutorial brings its own.
    calendar = True

    @staticmethod
    def _stream(seed=None):
        """The run's own random stream: the street and the Phantom's shots are drawn from it and
        nothing else is, so drawing code, or anything else that draws from Python's stream, can
        never change what is played (two machines in a room draw at different frame rates).

        Given a *seed*, the run is the one that seed names, whatever the process has drawn.
        Without one it takes up Python's stream where it stands, so a seed set with set_seed
        names the same run it always did, and moves Python's on to a new place of its own, so
        the run after is another street rather than this one again."""
        if seed is not None:
            return random.Random(seed)
        rng = random.Random()
        rng.setstate(random.getstate())
        random.seed(random.getrandbits(64))
        return rng

    def _new_world(self):
        """The street a run is built on: generated, for every run but the tutorial's."""
        world = InfiniteWorldGenerator(self.rng)
        world.calendar = self.calendar
        return world

    def _bring_threats(self):
        """The calendar's arrivals: each comes once the runner is past the clear street that
        opens its district, and stays for the rest of the run."""
        if not self.calendar or self.rules is not None:     # in a room, none: the Phantom's own casts are the threats
            return
        chunk = districts.chunk_at(self.player.world_x)
        for threat, district in ((self.cyber_gun, CYBER_GUN_FROM_DISTRICT), (self.heli_bomber, HELI_FROM_DISTRICT)):
            if (threat is not None and not threat.active and threat.appear_time == float('inf')
                    and chunk >= district * districts.DISTRICT_CHUNKS + districts.BREATHER_CHUNKS):
                threat.appear_time = self.game_time

    def _distance_difficulty(self):
        """How hard the level and the player's speed are from distance alone."""
        return self.player.distance / DIFFICULTY_STEP_PX

    def init_world(self):
        """Build the opening chunks, the player and the chaser."""
        self.world = self._new_world()
        if getattr(self, 'world_seed', None) is not None:
            self.world.seed_level(self.world_seed)
        for i in range(5):
            self.world.generate_chunk(i)
        for i, seat in enumerate(self.runners):
            self.seat = seat
            self._build_runner(SPAWN_X + i * VERSUS_SPAWN_GAP)
        self.seat = self.seats[0]
        self.camera.x = 0
        self._build_phantom()
        self.particles.clear()
        self.world_ready = True

    def _build_runner(self, x):
        """The stepped seat's runner, at *x*, fitted out from its loadout."""
        self.player = Player(x, SPAWN_Y)
        # Each move's numbers at its level (the *_BY_LEVEL tables, which the shop reads too).
        # A move not owned keeps the body's defaults: it cannot be used anyway.
        blaster = int(self.owned_abilities.get('shoot', 0) or 0)
        dash = int(self.owned_abilities.get('dash', 0) or 0)
        trap = int(self.owned_abilities.get('trap', 0) or 0)
        self.player.can_shoot = blaster >= 1
        if blaster >= 1:
            self.player.fireball_cooldown_max = at_level(FIREBALL_COOLDOWN_BY_LEVEL, blaster)
            self.player.fireball_stun = at_level(FIREBALL_STUN_BY_LEVEL, blaster)
            self.player.charges_max = self.player.charges = at_level(BLASTER_CHARGES_BY_LEVEL, blaster)
        self.player.can_dash = dash >= 1
        self.player.aero_dash = dash >= DASH_AERO_LEVEL
        self.player.wall_breaker = dash >= DASH_WALL_BREAK_LEVEL
        if dash >= 1:
            self.player.dash_cooldown_max = at_level(DASH_COOLDOWN_BY_LEVEL, dash)
        self.player.fit_boots(self.owned_abilities.get('double_jump', 0))   # the double jump, and Jet Boots
        self.player.can_trap = trap >= 1
        self.player.can_super = int(self.owned_abilities.get('super', 0) or 0) >= 1
        if trap >= 1:
            self.trap_charge = traps.Charge(at_level(TRAP_COOLDOWN_BY_LEVEL, trap))
            self.trap_jam_frames = at_level(TRAP_JAM_BY_LEVEL, trap)
        self.player.max_health += self.owned_abilities.get('armor_level', 0) * ARMOR_PIPS_PER_LEVEL
        self.player.health = self.player.max_health
        # Apply skin color
        self.player.skin_color = self.owned_abilities.get('skin', 'cyan')
        self.player.blaster_skin = self.blaster_skin or DEFAULT_BLASTER_SKIN     # looks only, in every mode

    def _build_phantom(self):
        """The Phantom, right behind the runners (immediately visible): a person's to steer when
        a seat is the Phantom's, the controller's otherwise.  A second Phantom seat (2v2) steers
        the rival, a second Phantom further back."""
        piloted = self._pilot_seat() is not None
        self.enemy = ChaserEnemy(SPAWN_X - 120, GROUND_Y, 0, 0, auto_traverse=not piloted)
        self.enemy.rng = self.rng
        self.rival = None
        if piloted:
            self.enemy.pilot = PhantomPad()
            self.enemy.ease_for_newcomer(0.0)
            if sum(seat.role == Seat.PHANTOM for seat in self.seats) > 1:
                self.rival = ChaserEnemy(SPAWN_X - 230, GROUND_Y, 0, eid=2, auto_traverse=False)   # in from the edge
                self.rival.rng = self.rng
                self.rival.pilot = PhantomPad()
                self.rival.ease_for_newcomer(0.0)
            return
        if self.controller_factory is not None:
            self.enemy.controller = self.controller_factory()
            if getattr(self.enemy.controller, 'is_hunter', False):
                self.enemy.sprint_mult = HUNTER_SPRINT_MULT
                self.enemy.catch_stun = HUNTER_CATCH_STUN_FRAMES
                self.enemy.pace_near, self.enemy.pace_ramp = (
                    (HUNTER_EASY_PACE_NEAR, HUNTER_EASY_PACE_RAMP) if self.play_level == 'easy'
                    else (HUNTER_PACE_NEAR, HUNTER_PACE_RAMP))
        # A newcomer's Rookie eases off; the Hunter never does
        hunter = getattr(self.enemy.controller, 'is_hunter', False)
        self.enemy.ease_for_newcomer(0.0 if hunter else newcomer_ease(self.runs_played))
        self.enemy.set_difficulty(self.play_level)

    def _update_setpiece(self, events):
        """Once per district, well into it: warned like a tell, then an ambush or a split.  The
        scripted Phantom's alone: one a person steers (versus, the HUNT) is never thrown ahead or split."""
        e = self.enemy
        if e is not None and e.pilot is not None:
            return
        if self.setpiece is not None:
            self.setpiece[1] -= 1
            if self.setpiece[1] <= 0:
                kind = self.setpiece[0]
                self.setpiece = None
                (self._ambush if kind == 'ambush' else self._split)()
                events['setpiece'] = ('start', kind)
            return
        chunk = districts.chunk_at(self.player.world_x)
        n = districts.number(chunk)
        at = n * districts.DISTRICT_CHUNKS + (SETPIECE_FIRST_CHUNK if n == 0 else SETPIECE_AT_CHUNK)
        if (n in self.setpieces_done or chunk < at or e is None or not e.active
                or e.stunned > 0 or e.jammed > 0 or e.fleeing > 0 or self.echo is not None):
            return
        self.setpieces_done.add(n)
        kind = districts.setpiece_at(chunk)
        self.setpiece = [kind, SETPIECE_WARN_FRAMES]
        events['setpiece'] = ('warn', kind)
        self.sound.play('phantom_tell')

    def _ambush(self):
        """It vanishes from behind and comes at the runner from ahead: jump it, dash through, or shoot."""
        e = self.enemy
        self.particles.emit(e.world_x, e.y - e.height // 2, 18, NEON_PURPLE, speed=(2, 6), life=(12, 26), size=(2, 5))
        e.world_x = self.player.world_x + AMBUSH_AHEAD_PX
        e.y, e.vy, e.vx = float(GROUND_Y), 0.0, 0.0
        e.telegraph, e.telegraph_timer = None, 0
        e._last_dx, e.facing = -1.0, -1             # facing the runner
        e._decision_timer = 0
        self.particles.emit(e.world_x, e.y - e.height // 2, 18, NEON_RED, speed=(2, 6), life=(12, 26), size=(2, 5))
        self.sound.play('stealth')

    def _split(self):
        """It splits in two: an echo without abilities or a gun chases alongside for a while."""
        e = self.enemy
        echo = ChaserEnemy(e.world_x - 140, e.y, e.difficulty, eid=1, controller=ScriptedChaser())
        echo.rng = self.rng
        echo.is_echo = True
        echo.ease_for_newcomer(e.newcomer)          # as gentle as the Phantom it split from
        echo.life = SPLIT_FRAMES
        echo.stunned = 20                           # a beat to separate before it runs
        self.echo = echo
        self.particles.emit(e.world_x, e.y - e.height // 2, 22, NEON_RED, speed=(2, 7), life=(12, 26), size=(2, 5))
        self.sound.play('phantom_near')

    def _perfect_dash(self):
        """A dash timed as the Phantom closes in, or as it winds up close by: it staggers."""
        p, e = self.player, self.enemy
        if e is None or not e.active or e.stunned > 0 or p._ready_for < PERFECT_READY_FRAMES:
            return False
        behind = p.world_x - e.world_x
        level = abs(p.y - e.y) < PERFECT_DASH_DY
        lunging = 0 < behind < PERFECT_DASH_PX and level and e.vx > p.running_speed()
        reading = bool(e.telegraph) and 0 < behind < PERFECT_TELL_PX
        if not (lunging or reading):
            return False
        self._stagger_perfect(e)
        return True

    def _stagger_perfect(self, e):
        """The perfect dash lands on *e*: it staggers, and the dash never tires."""
        p = self.player
        e.stun(PERFECT_DASH_STUN, weaken=False)
        e.stun_count += 1                       # a stun like any other, to whoever counts them
        e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
        # Timing, not spamming: a perfect dash never tires
        p.dash_fatigue = p._fatigue_before
        p.dash_cooldown = p.dash_cooldown_now = int(p.dash_cooldown_max * (1 + DASH_FATIGUE_STEP * p.dash_fatigue))
        self.sound.play('perfect')
        self.particles.emit(e.world_x, e.y - e.height // 2, 14, NEON_CYAN, speed=(3, 7), life=(12, 24), size=(2, 5))

    def _exposed_perfect(self, events):
        """A dash that meets a jammed, EXPOSED Phantom -- or comes within PERFECT_TELL_PX of it --
        is a perfect dash whatever its timing, and pays: TRAP_PAYOUT_COINS, and the dash and
        Breakthrough recharged.  Once: it is spent by the dash that lands it."""
        p = self.player
        if p.dash_timer <= 0 and not p.dash_started:
            return False
        for e in (self.enemy, self.echo):
            if (e is None or not e.active or not e.exposed or e.jammed <= 0 or e.stunned > 0
                    or math.hypot(p.world_x - e.world_x, p.y - e.y) >= PERFECT_TELL_PX):
                continue
            self._stagger_perfect(e)
            e.exposed = False
            p.dash_cooldown = p.breakthrough_cooldown = 0
            p.coins += TRAP_PAYOUT_COINS
            self.sound.play('coin')
            self.particles.emit(p.world_x, p.y - p.height, 12, NEON_YELLOW, speed=(2, 6), life=(14, 28),
                                size=(2, 4), angles=(200, 340))
            events['trap_payout'] += TRAP_PAYOUT_COINS
            return True
        return False

    # ---- the trap ----------------------------------------------------------------------

    THROW_KEYS = (pygame.K_f, pygame.K_LSHIFT, pygame.K_RSHIFT)   # the shoot and dash inputs

    def trap_origin(self):
        """Where a trap leaves the runner's hand."""
        p = self.player
        return float(p.world_x), float(p.y - TRAP_HAND_PX)

    def _trap_solids(self):
        """What a trap can land on or hit: every platform, the street's pieces, and walls."""
        out = [(pl.get_rect(), pl) for pl in self.world.platforms]
        out += [(o.get_rect(), o) for o in self.world.obstacles if o.active and o.otype == 'barrier']
        return out

    def trap_preview(self):
        """Where a throw on the current aim would go: (its points, the trap as it ends up)."""
        x, y = self.trap_origin()
        return traps.flight(x, y, *traps.aim_velocity(self.trap_aim), self._trap_solids())

    def _charge_trap(self):
        """The trap's charge, from its timer (a new combo tier refills it: _feed_combo)."""
        if self.player.can_trap:
            self.trap_charge.tick()

    def _trap_input(self, keys, events):
        """Aiming is Holdback held with a trap ready and the trap earned; then a fresh press of the
        shoot or dash input throws it, and neither the dash nor the blaster sees it.  A throw key
        held while aiming stays the trap's until it is let go, so it cannot fire either of them
        the moment Holdback is.  Returns the keys the runner gets."""
        p = self.player
        self._charge_trap()
        held = frozenset(k for k in self.THROW_KEYS if keys[k])
        fresh, self._trap_keys = held - self._trap_keys, held
        self._trap_swallowed &= held
        self.trap_aiming = bool(keys[pygame.K_LEFT]) and p.can_trap and self.trap_charge.ready
        if self.trap_aiming:
            self._trap_swallowed |= held
            if fresh:
                self._throw_trap(events)
        if not self._trap_swallowed:
            return keys
        return _Masked(keys, frozenset(self._trap_swallowed))

    def _throw_trap(self, events):
        x, y = self.trap_origin()
        if self.trap is not None:                   # one in the world at a time: the old one goes
            self.particles.emit(self.trap.x, self.trap.y - 4, 8, traps.COLOUR, speed=(1, 3), life=(8, 16), size=(1, 3))
        self.trap = traps.Trap(x, y, *traps.aim_velocity(self.trap_aim))
        self.trap_charge.spend()
        self.trap_aiming = False
        self.traps_thrown += 1
        events['trap'] = 'thrown'
        self.sound.play('shoot')

    def _update_trap(self, events):
        """Fly the trap; once it is armed, the first Phantom or echo whose body touches it is
        jammed, and it is gone.  The runner never sets it off."""
        t = self.trap
        if t is None:
            return
        if t.state == traps.FLYING:
            t.step(self._trap_solids())
            for e in self.phantoms():               # thrown straight into one: it goes off at once
                if e.active and e.fleeing <= 0 and not e.buried and pygame.Rect(
                        int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height).collidepoint(t.x, t.y):
                    self._jam(e, events, at=(t.x, t.y))
                    self.trap = None
                    return
            if t.state == traps.LOST:
                self.trap, events['trap'] = None, 'lost'
                return
            if t.state == traps.ARMED:
                events['trap'] = 'landed'
                self.sound.play('static_click')
                self.particles.emit(t.x, t.y - 2, 10, traps.COLOUR, speed=(1, 4), life=(8, 18), size=(1, 3),
                                    angles=(190, 350))
        else:
            t.age += 1
            support = t.support
            if isinstance(support, Obstacle) and not support.active:
                self.trap, events['trap'] = None, 'lost'       # its wall was smashed from under it
                return
            if isinstance(support, Platform) and support.moving:
                t.y = float(support.get_rect().top)            # it rides a moving platform
            zone = pygame.Rect(*(int(v) for v in t.trigger_rect()))
            for e in self.phantoms():
                if not e.active or e.fleeing > 0 or e.buried:
                    continue
                body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
                if body.colliderect(zone):
                    self._jam(e, events)
                    self.trap = None
                    return
        if t.x < self.camera.x - WIDTH:
            self.trap = None                            # far behind: the chase has left it

    def _feed_combo(self, n, events):
        """*n* more on the combo -- a coin, or a move with style -- and its clock stopped.  A new
        tier is an event, and refills the trap at once."""
        p = self.player
        before = combo_multiplier(p.combo)
        p.combo += n
        p.combo_grace = 0
        p.best_combo = max(p.best_combo, p.combo)
        after = combo_multiplier(p.combo)
        if after > before:
            events['combo'] = ('tier', after)
            self.trap_charge.refill()
        if p.can_super and not self.hunt:
            self.super_charge = min(SUPER_CHARGE, self.super_charge + n)   # a hunt's own style is not charge

    # ---- the super: the Reversal ----------------------------------------------------------

    time_scale = 1.0        # how fast the world runs for the shell: nothing slows it now

    def _super_input(self, keys, events):
        """The super's key: full, with a Phantom to turn on, it starts the hunt.  And the hunt's
        own clock: nothing hurts the hunter while it runs."""
        held = bool(keys[SUPER_KEY])
        fresh, self._super_held = held and not self._super_held, held
        p = self.player
        if self.hunt > 0:
            self.hunt -= 1
            p.invincible = max(p.invincible, 2)
            p.hunting = self.hunt
            return
        p.hunting = 0
        if not (fresh and p.can_super and self.super_charge >= SUPER_CHARGE):
            return
        prey = [e for e in (self.enemy, self.rival) if e is not None and e.active and e.fleeing <= 0]
        if prey:
            self._reverse(prey, events)

    def _reverse(self, prey, events):
        """The chase turns round: every Phantom in *prey* is thrown out ahead of this runner
        and flees, an echo bursts, and a set piece being warned is called off."""
        p = self.player
        self.super_charge, self.hunt, self.strikes = 0, REVERSAL_FRAMES, 0
        p.hunting = self.hunt
        self.reversals += 1
        p.invincible = max(p.invincible, 2)
        if self.echo is not None:
            echo = self.echo
            self.particles.emit(echo.world_x, echo.y - echo.height // 2, 18, NEON_CYAN, speed=(2, 7),
                                life=(12, 26), size=(2, 5))
            self.echo = None
        if self.setpiece is not None:
            kind = self.setpiece[0]
            self.setpiece = None
            self.setpieces_done.discard(self.district)
            events['setpiece'] = ('cancel', kind)
        for k, e in enumerate(prey):
            self.particles.emit(e.world_x, e.y - e.height // 2, 18, NEON_PURPLE, speed=(2, 6), life=(12, 26), size=(2, 5))
            was = e.drawn_at()
            e.interrupt()
            e.stunned, e.knockback, e.jammed, e.exposed = 0, 0.0, 0, False
            e.fleeing, e.hunter, e.struck = REVERSAL_FRAMES, p, 0
            e.flee_lead, e.flee_push = float(REVERSAL_AHEAD_PX + 90 * k), 0.0
            e.flee_floor = float(p.y if p.on_ground else (self._ground_under(p.world_x, p.y) or GROUND_Y))
            e._hunter_x = p.world_x
            e.world_x = p.world_x + e.flee_lead
            if e.pilot is None:                     # landing where it is thrown, on its feet
                e.y, e.on_ground = e.flee_floor, False
            else:
                e.y = min(e.y, e.flee_floor)
            e.vx = e.vy = 0.0
            e.glide_from(*was, REVERSAL_FLIGHT_FRAMES, REVERSAL_THROW_ARC_PX)     # thrown out over the runner
        p.ready_dash()                              # what runs it down, ready for the hunt
        p.breakthrough_cooldown = 0
        events['super'] = 'reversal'
        self.sound.play('powerup')
        self.sound.play('perfect')

    def _flee(self, e, events, runners):
        """A hunted Phantom's turn: it flees (one the game plays), or flies itself (a person's),
        catches no one, and any runner on a hunt who touches it has struck it."""
        e.fleeing -= 1
        e.struck = max(0, e.struck - 1)
        hunter = e.hunter
        if e.pilot is None:
            e.flee(hunter, self.world.platforms, self.world.obstacles)
            if e.flee_lead < -REVERSAL_SLIP_PX and not e.struck:     # run past, and no strike: it slips ahead
                e.flee_push += REVERSAL_SLIP_AHEAD_PX - e.flee_lead
                # ...through the runner, which is no strike: not for as long as the slip carries it
                e.struck = REVERSAL_STRIKE_FRAMES + math.ceil(e.flee_push / REVERSAL_SPRINT_PX)
        else:
            self.seat = self._quarry(e)
            e.update(self.player, self.world.platforms, self.particles, int(self.difficulty),
                     self.game_time, self.world.obstacles, pads=self.world.pads, vents=self.world.vents)
            e.pad_fired = e.ability_started = e.tell_started = None
            if e.flee_push > 0:
                move = min(e.flee_push, max(1.0, e.flee_push * KNOCKBACK_SHARE))
                e.world_x += move
                e.flee_push -= move
        if self.frame % 3 == 0:
            self.particles.emit_trail(e.world_x, e.y - e.height // 2, NEON_CYAN)
        body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
        body.inflate_ip(2 * REVERSAL_REACH_PX, 2 * REVERSAL_REACH_PX)
        for seat in runners:
            self.seat = seat
            # A knock still carrying it is no bar: a dash readied by the strike catches it as it
            # sprints off (barred, the runner went straight through it).  A slip is barred by struck.
            if self.hunt > 0 and not e.struck and e.fleeing > 0 and body.colliderect(self.player.get_rect()):
                self._strike(e, events[seat])
        if e.fleeing <= 0 and e.hunter is not None:
            self._escape(e, events, runners)

    def _strike(self, e, events):
        """The hunter has caught the Phantom up: it pays, and knocks it on -- or, the last of
        them, banishes it."""
        p = self.player
        self.strikes += 1
        n = self.strikes
        p.coins += REVERSAL_STRIKE_COINS[min(n, len(REVERSAL_STRIKE_COINS)) - 1]
        p.ready_dash()                              # ...to run it down again
        self._feed_combo(COMBO_STYLE_STRIKE, events)
        events['strike'] = n
        e.struck = REVERSAL_STRIKE_FRAMES
        e.stun_count += 1                       # a strike is a hit on it, to whoever counts them
        if e.pilot is not None:
            e.dread = max(0.0, e.dread - VERSUS_REVERSAL_DREAD)
            e.haunts = []
        x, y = e.world_x, e.y - e.height / 2
        self.blasts.append(Blast(x, y))
        self.sound.play('enemy_hit')
        self.sound.play('coin')
        self.particles.emit(x, y, 20, NEON_CYAN, speed=(4, 10), life=(12, 26), size=(2, 5), gravity=0)
        self.particles.emit(x, y, 12, NEON_YELLOW, speed=(2, 7), life=(14, 28), size=(2, 4), angles=(200, 340))
        if n >= REVERSAL_STRIKES:
            self._banish(e, events)
        else:
            e.flee_push += REVERSAL_KNOCK_PX

    def _put_behind(self, e, gap, stun, arc):
        """*e* is back behind this runner, on the street, *gap* away and stunned *stun* frames;
        drawn flying there, *arc* px high."""
        p = self.player
        was = e.drawn_at()
        e.fleeing, e.hunter, e.flee_push, e.struck = 0, None, 0.0, 0
        e.world_x = p.world_x - gap
        e.y = float(self._ground_under(e.world_x, GROUND_Y - 200) or GROUND_Y)
        e.vx = e.vy = e.target_vx = 0.0
        e.knockback = 0.0
        e.stunned = max(e.stunned, stun)
        e._last_dx, e.facing = 1.0, 1
        e._decision_timer = 0
        e.glide_from(*was, REVERSAL_FLIGHT_FRAMES, arc)

    def _banish(self, e, events):
        """The last strike: the hunt is over, the Phantom is thrown far behind, and the trap, the
        dash and Breakthrough are ready again."""
        p = self.player
        self.hunt = p.hunting = 0
        self.banishes += 1
        p.invincible = max(p.invincible, HIT_INVINCIBLE_FRAMES)       # a moment to land the hunt in
        p.dash_cooldown = p.breakthrough_cooldown = 0
        self.trap_charge.refill()
        self._put_behind(e, REVERSAL_BANISH_PX, REVERSAL_BANISH_STUN, REVERSAL_BANISH_ARC_PX)
        events['super'] = 'banished'
        self.sound.play('damage')
        self.sound.play('powerup')

    def _escape(self, e, events, runners):
        """Out of time.  One the game plays slips back behind its hunter; a person's stays where
        its player has taken it, and can catch again after a moment."""
        seat = next((s for s in runners if s.player is e.hunter), None)
        if e.pilot is not None or seat is None:
            e.fleeing, e.hunter, e.flee_push = 0, None, 0.0
            e.attack_cooldown = max(e.attack_cooldown, VERSUS_BLINK_ARRIVE_FRAMES)
            return
        self.seat = seat
        self._put_behind(e, REVERSAL_ESCAPE_PX, REVERSAL_ESCAPE_STUN, REVERSAL_ESCAPE_ARC_PX)
        events[seat]['super'] = 'escaped'

    def _jam(self, e, events, at=None):
        """A trap sprung on *e*: it goes off.  The Phantom is thrown back, stunned and jammed;
        an echo is burst; a person's Phantom is only jammed (ChaserEnemy.jam).  A set piece
        being warned is called off, and can come again in this district once the jam is over."""
        e.jam(self.trap_jam_frames)
        x, y = at if at is not None else (self.trap.x if self.trap is not None else e.world_x, e.y - e.height / 2)
        self.blasts.append(Blast(x, y))
        if e.is_echo:
            e.life = 0                              # it bursts: gone on its next turn
        elif e.pilot is None:
            e.stun(TRAP_BLAST_STUN, weaken=False)
            e.stun_count += 1
            e.knockback = max(e.knockback, TRAP_BLAST_PX)
        self.jams += 1
        self._feed_combo(COMBO_STYLE_JAM, events)
        events['jammed'] = 'echo' if e.is_echo else 'phantom'
        if e is self.enemy and self.setpiece is not None:
            kind = self.setpiece[0]
            self.setpiece = None
            self.setpieces_done.discard(self.district)
            events['setpiece'] = ('cancel', kind)
        self.sound.play('enemy_hit')
        self.particles.emit(e.world_x, e.y - e.height // 2, 22, traps.COLOUR, speed=(2, 7), life=(12, 26),
                            size=(2, 5))
        self.particles.emit(e.world_x, e.y - e.height // 2, 10, WHITE, speed=(3, 8), life=(8, 16), size=(1, 3))

    def reset(self, seed=None, seats=None):
        """Full reset — the headless entry point.  *seed*: the run's (SimCore._stream).
        *seats*: who plays, a Seat each in the order their keys are given (on your own, the one
        runner).  One of them may be the Phantom's: its player steers it (PhantomPad)."""
        if seats is not None:
            assert any(seat.role == Seat.RUNNER for seat in seats), 'a run needs a runner'
            assert sum(seat.role == Seat.PHANTOM for seat in seats) <= 2, 'two Phantoms at most (2v2)'
            self.seats = list(seats)
            self.seat = self.seats[0]
        self.reset_world_state(seed)
        self.init_world()
        return self

    # ---- simulation ------------------------------------------------------

    @property
    def sim_time(self):
        """Seconds elapsed, derived from the frame counter rather than wall time."""
        return self.frame / FPS

    def _shatter_bulkhead(self, group):
        """Every piece of one bulkhead goes at once: half a staircase left standing is a trap.

        It shatters into shards that land in the street (phantom_chase/shatter.py), and
        those are what stop the Phantom: it trips on them when it gets there.  It used to
        be staggered on the spot if it happened to be close behind, by debris nobody saw.
        """
        spans = []
        for piece in self.world.obstacles:
            if piece.active and piece.group == group:
                piece.active = False
                r = piece.get_rect()
                spans.append((r.left, r.right))
                self.particles.emit(r.centerx, r.centery, 10, NEON_ORANGE,
                                    speed=(3, 8), life=(15, 30), size=(3, 7))
        if spans:
            left, right = min(a for a, _ in spans), max(b for _, b in spans)
            self.rubble.append(shatter.Rubble.from_wall(left, right, seed=self.bulkheads_broken))
            self.particles.emit((left + right) / 2, GROUND_Y - 120, 24, (255, 190, 90),
                                speed=(4, 11), life=(10, 22), size=(1, 3), angles=(-80, 20), gravity=0.25)
        self.bulkheads_broken += 1
        self.sound.play('smash')

    def _smash_wall(self, wall):
        """A Wall Breaker dash goes through a street wall: it bursts into shards in its own cyan,
        thrown on the way the runner went.  They trip nothing: the dash is a way through, not
        one more stun to chain on the Phantom (a bulkhead's rubble is the one that trips it)."""
        wall.active = False
        r = wall.get_rect()
        if r.bottom >= GROUND_Y - 1:                # the shards lie in the street: up on a roof, only the burst
            self.rubble.append(shatter.Rubble.from_block(r.left, r.right, r.height, seed=self.walls_smashed))
        self.particles.emit(r.centerx, r.centery, 16 if r.bottom >= GROUND_Y - 1 else 30, NEON_CYAN, speed=(3, 9), life=(12, 26), size=(2, 6),
                            angles=(-70, 40))
        self.walls_smashed += 1
        self.sound.play('smash')

    def _update_lasers(self, events):
        """The laser gates.  Each is armed until the runner holds back on its strip (Holdback
        eased in to LASER_GATE_TRIGGER with the runner's front in its zone), which powers it
        down until the runner is past; then it re-arms.  Armed, its beam costs the runner a pip
        as spikes do (the dash's invincibility goes through it, a shield takes it) and zaps a
        Phantom that runs into it, once a gate."""
        p, frame = self.player, self.frame
        front, back = p.world_x + p.width / 2, p.world_x - p.width / 2
        pr = p.get_rect()
        for gate in self.world.lasers:
            gate.now = frame
            beam = gate.beam_rect()
            gate.runner_in_zone = gate.can_open and gate.in_zone(front)
            if gate.runner_in_zone and p.holdback >= LASER_GATE_TRIGGER:
                gate.power_down(frame)
                self.sound.play('static_click')
                self.particles.emit(gate.x, GROUND_Y - LASER_GATE_HEIGHT // 2, 14, (255, 200, 210),
                                    speed=(1, 4), life=(8, 18), size=(1, 3))
            if not gate.passed and back > beam.right + gate.rearm_px:
                if gate.opened_at is None:
                    gate.passed = True          # went through it armed: nothing to re-arm
                else:
                    gate.rearm(frame)           # past: armed again, for the Phantom behind
                    self.sound.play('static_click')
                    self._feed_combo(COMBO_STYLE_GATE, events)  # got through by holding back
            if not gate.live(frame):
                continue
            if pr.colliderect(beam) and p.invincible == 0:
                if not p.absorb():
                    p.take_hit(LASER_GATE_DAMAGE, 'laser_gate')
                    self.sound.play('damage')
                    self.particles.emit(p.world_x, p.y - p.height // 2, 12, (255, 90, 120),
                                        speed=(2, 6), life=(10, 20), size=(2, 4))
                p.invincible = HIT_INVINCIBLE_FRAMES
            for e in self.phantoms():
                if (not e.active or e.stunned > 0 or e.buried or e.eid in gate.zapped
                        or not beam.colliderect(pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height,
                                                            e.width, e.height))):
                    continue
                gate.zapped.add(e.eid)         # by its number: an id() is gone once a run is put back
                e.stun(LASER_GATE_STAGGER)
                e.stun_count += 1
                e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
                self.laser_zaps += 1
                self.sound.play('enemy_hit')
                self.particles.emit(gate.x, e.y - e.height // 2, 18, (255, 120, 150),
                                    speed=(2, 7), life=(12, 26), size=(2, 5))

    def _crossfire(self, events):
        """The city's guns hit whoever is in the way: a Cyber Gun shot that reaches a Phantom, or a
        bomb that goes off on one, stuns it, and the runner it was meant for has the style.  One
        hunted in a Reversal is the runner's to strike, and a person's Phantom is a player."""
        gun, heli = self.cyber_gun, self.heli_bomber
        blasts = [b for b in (heli.bombs if heli is not None else ()) if b.exploded and not b.crossed]
        for e in self.phantoms():
            if not e.active or e.pilot is not None or e.fleeing > 0 or e.stunned > 0 or e.buried:
                continue
            body = pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
            shot = next((s for s in (gun.projectiles if gun is not None else ())
                         if body.inflate(12, 8).collidepoint(s['wx'], s['y'])), None)
            what = None
            if shot is not None:
                gun.projectiles.remove(shot)
                what = 'gun'
            elif any(math.hypot(e.world_x - b.world_x, body.centery - b.y) < b.blast_radius for b in blasts):
                what = 'bomb'
            if what is None:
                continue
            e.stun(CROSSFIRE_STUN)
            e.stun_count += 1
            e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
            self.crossfires += 1
            events['crossfire'] = what
            self._feed_combo(COMBO_STYLE_CROSSFIRE, events)
            self.sound.play('enemy_hit')
            self.particles.emit(e.world_x, body.centery, 18, (255, 120, 150),
                                speed=(2, 7), life=(12, 26), size=(2, 5))
        for b in blasts:
            b.crossed = True

    def _spike_beds(self, events):
        """The spike beds' beat, and what it does to the Phantom.  It runs over a bed as it always
        did; but one that springs up under it, or that it is thrown down onto while it is up,
        staggers it (SPIKE_STAGGER) -- once a bed.  A bed with no beat is left to the runner, and
        one hunted in a Reversal is the runner's to strike, as with the city's guns."""
        frame = self.frame
        for bed in self.world.obstacles:
            if bed.otype != 'hazard' or bed.beat is None or not bed.active:
                continue
            bed.now = frame
            if not bed.live(frame):
                continue
            sprang = not bed.live(frame - 1)
            hurts = bed.get_rect().inflate(-10, -8)
            for e in self.phantoms():
                if (not e.active or e.buried or e.fleeing > 0 or e.eid in bed.spiked or not (sprang or e.stunned > 0)
                        or not hurts.colliderect(pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height,
                                                             e.width, e.height))):
                    continue
                bed.spiked.add(e.eid)
                e.stunned += SPIKE_STAGGER
                e.stun_count += 1
                e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
                self.spike_staggers += 1
                events['crossfire'] = events['crossfire'] or 'spikes'
                self.sound.play('enemy_hit')
                self.particles.emit(bed.x, hurts.top, 18, (255, 90, 120),
                                    speed=(2, 7), life=(12, 26), size=(2, 5), angles=(-160, -20))

    def _ride_vents(self):
        """The stepped runner's rides: a vent lifted in for DOWNDRAFT_RIDE_FRAMES has been ridden,
        and turns the moment its rider is out of it -- out of the top or off its side."""
        p = self.player
        body = p.get_rect()
        for v in self.world.vents:
            if v.spent or v.rider not in (None, self.seat):
                continue
            if body.colliderect(v.get_rect()):
                if p.lifting:
                    v.rider = self.seat
                    v.ridden += 1
            elif v.rider is self.seat and v.ridden >= DOWNDRAFT_RIDE_FRAMES:
                v.downdraft, v.spent = DOWNDRAFT_FRAMES, True
                self.sound.play('launch')
                self.particles.emit(v.x, GROUND_Y - 6, 16, (150, 200, 255),
                                    speed=(3, 8), life=(10, 22), size=(2, 5), angles=(150, 210))
                self.particles.emit(v.x, GROUND_Y - 6, 16, (150, 200, 255),
                                    speed=(3, 8), life=(10, 22), size=(2, 5), angles=(-30, 30))

    def _downdrafts(self, events):
        """A turned vent's downdraft, and what it does to the Phantom: one in the column -- following
        its rider up it, as it does whenever the runner is overhead -- is slammed down to the street
        and staggered (DOWNDRAFT_STAGGER), once a vent, and the rider has the style.  Only one on the
        screen: the column is mostly behind the runner by then, and a slam in its part off the left
        edge was a word at the edge with nothing seen.  One hunted in a Reversal is the runner's to
        strike, as with the city's guns and the spike beds."""
        quarry = self.seat
        for v in self.world.vents:
            if not v.downdraft:
                continue
            column = v.get_rect()
            for e in self.phantoms():
                if (not e.active or e.buried or e.fleeing > 0 or e.eid in v.slammed
                        or e.world_x - e.width // 2 < self.camera.x
                        or not column.colliderect(pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height,
                                                              e.width, e.height))):
                    continue
                v.slammed.add(e.eid)
                e.stunned += DOWNDRAFT_STAGGER
                e.stun_count += 1
                e.vy = max(e.vy, DOWNDRAFT_SLAM_VY)
                e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
                self.downdrafts += 1
                self.seat = v.rider if v.rider in events else quarry
                ev = events[self.seat]
                ev['crossfire'] = ev['crossfire'] or 'vent'
                self._feed_combo(COMBO_STYLE_DOWNDRAFT, ev)
                self.sound.play('enemy_hit')
                self.particles.emit(e.world_x, e.y - e.height // 2, 18, (150, 200, 255),
                                    speed=(3, 8), life=(12, 26), size=(2, 5), angles=(30, 150))
                self.seat = quarry
            v.downdraft -= 1

    def _trip_on_rubble(self, e):
        """A Phantom running through a field of shards trips and goes down: once per field."""
        if e is None or not e.active or e.stunned > 0 or e.buried or e.y < GROUND_Y - 6:
            return
        for field in self.rubble:
            if field.armed and field.covers(e.world_x):
                field.armed = False
                e.stun(BULKHEAD_STAGGER)
                e.stun_count += 1
                e.telegraph, e.telegraph_timer, e.speed = None, 0, e.base_speed
                self.sound.play('perfect')
                self.particles.emit(e.world_x, GROUND_Y - 6, 18, (255, 160, 70),
                                    speed=(2, 7), life=(12, 26), size=(2, 5), angles=(-160, -20))
                return

    def _update_rubble(self):
        for field in self.rubble:
            field.age += 1
        for e in self.phantoms():
            self._trip_on_rubble(e)
        behind = self.camera.x - WIDTH
        self.rubble = [f for f in self.rubble if f.right > behind]

    def _fell(self):
        """Down a pit: a pip, like any hit, and back on the street past it -- or, on the last
        pip, the end of the run.  It used to be the end of the run whatever was left."""
        p = self.player
        p.take_hit(PIT_DAMAGE, 'pit')
        self.sound.play('damage')
        if p.health > 0:
            self.respawn_past_gap()
            p.invincible = HIT_INVINCIBLE_FRAMES
            self.particles.emit(p.world_x, p.y - p.height // 2, 14, NEON_CYAN,
                                speed=(2, 6), life=(10, 22), size=(2, 4))

    def respawn_past_gap(self):
        """Stand the runner on the street just past the pit they went down."""
        p = self.player
        ahead = [pl for pl in self.world.platforms if pl.is_ground and pl.x + pl.width > p.world_x]
        if ahead:
            ground = min(ahead, key=lambda pl: pl.x)
            p.world_x = float(max(p.world_x, ground.x + p.width / 2 + PIT_RESPAWN_IN))
        p.y, p.vy, p.on_ground = float(GROUND_Y), 0.0, True

    def adrenaline(self, events):
        """A catch the runner lives through goes off around it: the Adrenaline Rush.

        The Phantom is already thrown back and stunned by the catch (check_contact);
        this is the blast that does it, for the shell to draw.  A catch that ends the
        run sets off nothing -- the run is over.
        """
        p = self.player
        if p.health <= 0:
            return
        x, y = p.world_x, p.y - p.height / 2
        self.blasts.append(Blast(x, y))
        events['adrenaline'] = True
        self.sound.play('enemy_hit')
        self.particles.emit(x, y, 18, NEON_CYAN, speed=(4, 10), life=(12, 26), size=(2, 5), gravity=0)
        self.particles.emit(x, y, 10, WHITE, speed=(6, 12), life=(8, 16), size=(1, 3), gravity=0)
        self.particles.emit(x, y, 8, NEON_PINK, speed=(2, 6), life=(14, 28), size=(2, 4), gravity=0.1)

    @staticmethod
    def _events():
        """What a step has to tell the shell, nothing yet."""
        return {'died': False, 'district': None, 'district_reward': None, 'perfect': False, 'setpiece': None,
                'adrenaline': False, 'trap': None, 'jammed': None, 'trap_payout': 0,
                'super': None,     # 'reversal', 'banished' or 'escaped'
                'crossfire': None, # 'gun' or 'bomb': one of the city's landed on a Phantom ('spikes', 'vent')
                'phase': None,     # a Phase Shift's 'mark', 'erupt', and then 'caught' or 'dodged'
                'shield': None,    # the shield took a hit: 'broke', or 'blast' on the Phantom's catch
                'blaster': None,   # a runner's shot landed on the Phantom: 'counter', 'point_blank' or 'flinch'
                'blaster_stack': 0,  # ...and, of an earned stun, how many of the round's shots are now in it
                'strike': None,    # which strike of the hunt just landed: 1, 2, ...
                'caught': False,   # the Phantom caught them and it cost them (a shield takes it)
                'resisted': False, # a stun landed on the Phantom soon after the last: RESISTED, cut short
                'returning': False,  # it is back on the screen from out of sight (PHANTOM_RETURN_UNSEEN_FRAMES)
                'combo': None}     # ('tier', multiplier) reached, or ('lost', 'hit' or 'clock', length)

    def step(self, dt, keys):
        """Advance the world by one tick.

        *keys* is anything indexable by a pygame key constant — the real
        ``pygame.key.get_pressed()`` sequence, or a scripted stand-in.  With more than one
        seat it is a list of them, one for each seat in order, and what comes back is a
        list of event dicts in the same order.

        Returns an event dict for the shell to react to.  The simulation never
        changes game state and never touches the save file.

        The step is in phases, the world's and each runner's, run in the order they always
        ran in, so with one seat a run is exactly what it was before there were seats.
        """
        seats = self.seats
        keyset = keys if len(seats) > 1 else (keys,)
        events = {seat: self._events() for seat in seats}
        if self.rules is not None:
            self.rules.before(self)
        runners = self.runners
        if not runners:                         # everyone is out: the round is over
            self.frame += 1
            return [events[seat] for seat in seats]
        for seat in runners:
            self.seat = seat
            for blast in self.blasts:
                blast.age += 1
            self.blasts = [b for b in self.blasts if b.age < ADRENALINE_FRAMES]
        self.seat = seats[0]
        # A chaser that reads the player's history watches every frame (Hunter mode)
        watch = getattr(self.enemy.controller, 'watch', None) if self.enemy is not None else None
        body_before = hunter_body_state(self.player) if watch else None
        self.seat = self._lead()
        self._begin(dt, events)
        for seat, keys in zip(seats, keyset):
            if seat.role == Seat.RUNNER:
                if seat.out:                    # out is out: one caught over a pit fell for good, a pip
                    continue                    # and the hit's sound every frame of it
                self.seat = seat
                self._move(dt, keys, events[seat])
            else:
                bodies = self.pilot_bodies()
                k = [s for s in seats if s.role == Seat.PHANTOM].index(seat)
                if k < len(bodies):
                    bodies[k].pilot = PhantomPad.read(keys, seat.keys)
                seat.keys = keys
        self._chase(events)
        self._haunt()
        for seat in runners:
            self.seat = seat
            self._update_trap(events[seat])
        self.seat = self._quarry()
        self._shots()
        self._crossfire(events[self.seat])
        self._spike_beds(events[self.seat])
        self._downdrafts(events)
        for seat in runners:
            self.seat = seat
            self._pickups(events[seat])
        self.seat = self._lead()
        self._settle()
        if self.rules is not None:
            self.rules.after(self, events)
            runners = self.runners
        for seat in runners:
            self.seat = seat
            self._end(events[seat], watch, body_before)
        self.seat = seats[0]
        if len(seats) == 1:
            return events[seats[0]]
        return [events[seat] for seat in seats]

    def _begin(self, dt, events):
        """The world's turn to begin a frame: time, difficulty and the district by the
        runner furthest on, and the street built ahead of them."""
        self.frame += 1
        self.game_time += dt
        t = self.sim_time

        # Difficulty scales with distance (slower)
        self.difficulty = self._distance_difficulty()

        here = districts.number(districts.chunk_at(self.player.world_x))      # where the lead is
        if here != getattr(self, 'district', 0):
            self.district = here
            lead = self.seat
            for seat in self.runners:             # every runner is rewarded for it
                self.seat, ev = seat, events[seat]
                ev['district'] = here             # the shell names it and changes the music
                if here > 0 and self.calendar:    # a run's districts: the tutorial's course has none
                    self.player.coins += district_coins(here)
                    ev['district_reward'] = district_coins(here)
            self.seat = lead
        self._update_setpiece(events[self.seats[0]])

        self._bring_threats()

        self.world.player_health_ratio = self.player.health / self.player.max_health
        # Chunks are built a screen or two ahead; allow for the speed by then.
        self.world.speed_factor = speed_factor(self.difficulty + 1.0)
        self.world.update(self.camera.x, self.player.world_x)
        self.world.update_platforms(t)

    def _move(self, dt, keys, events):
        """A runner's own move: their keys, their body, their tools."""
        # Which vent the player is standing in, if any, before they move: the lift is
        # theirs to use or not, so the player reads it rather than the world applying it.
        body = self.player.get_rect()
        self.player.lift = max((v.lift_for(body) for v in self.world.vents), default=0.0)
        if self.enemy is not None and self.enemy.active:
            self.player.aim = 1 if self.enemy.world_x > self.player.world_x else -1
        self.seat.ran_from = self.player.world_x         # how far the runner goes this frame: the magnet's pull follows it
        keys = self._trap_input(keys, events)
        self._super_input(keys, events)
        self.player.update(keys, self.world.platforms, self.difficulty, dt, self.particles, self.sound)
        self._ride_vents()
        if self._exposed_perfect(events):
            events['perfect'] = True
        if self.player.dash_started and self._perfect_dash():
            events['perfect'] = True
        if events['perfect']:
            self._feed_combo(COMBO_STYLE_PERFECT, events)
        if self.player.y > HEIGHT + PIT_FALL_PX:
            self._fell()


    def _chase(self, events):
        """The Phantoms' turn.  Each runs at its quarry (the runner it is after: the only one,
        on your own), and what it and the runners do to one another is checked for each runner."""
        lead, quarry = self.seat, self._quarry()
        runners = self.runners
        for e in (self.enemy, self.rival):
            if e is not None and e.active:
                self._hunt(e, events, runners)
        if self.echo is not None:
            echo = self.echo
            self.seat = quarry
            echo.update(self.player, self.world.platforms, self.particles, int(self.difficulty),
                        self.game_time, self.world.obstacles, pads=self.world.pads, vents=self.world.vents)
            echo.pad_fired = None
            for seat in runners:
                self.seat = seat
                echo.check_hit(self.player.fireballs, self.particles, self.sound)
                if echo.check_contact(self.player, self.sound, self.particles, self.camera):
                    self.adrenaline(events[seat])
            echo.life -= 1
            if echo.life <= 0:                      # it fades back into the one that made it
                self.particles.emit(echo.world_x, echo.y - echo.height // 2, 16, NEON_RED,
                                    speed=(1, 4), life=(15, 30), size=(2, 4))
                self.echo = None
        self.seat = lead

    def _shots(self):
        """Every shot in flight against the street, and the threats at the quarry."""
        # Fireball vs obstacle/platform collision (both player and enemy fireballs)
        all_fireballs = [fb for seat in self.runners for fb in seat.player.fireballs]
        for e in (self.enemy, self.rival):
            if e is not None and e.active:
                all_fireballs += list(e.fireballs)
        for fb in all_fireballs:
            if not fb.active:
                continue
            fb_r = pygame.Rect(fb.x - fb.radius, fb.y - fb.radius, fb.radius * 2, fb.radius * 2)
            # Check barrier obstacles
            for obs in self.world.obstacles:
                if obs.active and obs.otype == 'barrier':
                    if fb_r.colliderect(obs.get_rect()):
                        fb.active = False
                        col = NEON_ORANGE if fb.is_player else NEON_RED
                        self.particles.emit(fb.x, fb.y, 6, col,
                                           speed=(2, 5), life=(8, 15), size=(2, 4))
                        break
            if not fb.active:
                continue
            # Check solid platforms
            for plat in self.world.platforms:
                plat_r = pygame.Rect(plat.x, plat.y, plat.width, plat.height)
                if fb_r.colliderect(plat_r):
                    fb.active = False
                    col = NEON_ORANGE if fb.is_player else NEON_RED
                    self.particles.emit(fb.x, fb.y, 4, col,
                                       speed=(1, 3), life=(6, 12), size=(1, 3))
                    break

        # Cyber Gun update
        if self.cyber_gun:
            self.cyber_gun.update(self.game_time, self.player, self.camera.x,        # not shaken
                                 self.particles, self.sound, self.difficulty)

        # Heli Bomber update
        if self.heli_bomber:
            self.heli_bomber.update(self.game_time, self.player, self.camera.x,      # not shaken
                                   self.particles, self.sound, self.difficulty,
                                   platforms=self.world.platforms)




    def _pickups(self, events):
        """A runner's coins, pads, power-ups, walls, spikes and gates."""
        # Coin collection
        if self.player.on_ground:
            self.player.pad_flight = False      # landed: the flight off a pad is over
        base_collect = COIN_PICKUP_RADIUS_UPGRADED if self.owned_abilities.get('magnet_upgrade') else COIN_PICKUP_RADIUS
        ran = max(0.0, self.player.world_x - self.seat.ran_from)
        for coin in self.world.coins:
            if not coin.collected:
                dx = coin.x - self.player.world_x
                dy = coin.y - (self.player.y - self.player.height//2)
                collect_range = base_collect * 2 if self.player.magnet_timer > 0 else base_collect
                magnet_pull = MAGNET_PULL_RADIUS_UPGRADED if self.owned_abilities.get('magnet_upgrade') else MAGNET_PULL_RADIUS
                if self.player.magnet_timer > 0 and math.hypot(dx, dy) < magnet_pull:
                    # A tenth of the way in, each frame -- in the runner's frame for a coin behind
                    # it, so it comes along as far as the runner went as well.  Pulled in the world
                    # alone it closed only while a tenth of its distance beat the runner's speed,
                    # and at the speed power-up or in a dash it hung 100-150 px behind, in the
                    # pull and out of reach, and floated along through the chase.
                    if dx < 0:
                        coin.x = min(coin.x + ran - dx * 0.1, self.player.world_x)
                    else:
                        coin.x -= dx * 0.1
                    coin.y += (-dy * 0.1)
                if math.hypot(dx, dy) < collect_range:
                    coin.collected = True; self.player.coins += 1
                    self.player.coins_collected += 1
                    # In the air over a gap, or in the flight off a pad, a coin is style
                    air = not self.player.on_ground and (coin.kind == 'trail' or self.player.pad_flight)
                    worth = MAGNET_COMBO_MULT if self.player.magnet_timer > 0 else 1   # the magnet: each counts more
                    self._feed_combo((COMBO_STYLE_AIR if air else 1) * worth, events)
                    self.player.coin_points += COIN_POINTS * combo_multiplier(self.player.combo)
                    # a run of coins climbs the coin's scale; a pause starts it over
                    chained = self.frame - self._coin_frame <= COIN_CHAIN_FRAMES
                    self._coin_step = self._coin_step + 1 if chained else 0
                    self._coin_frame = self.frame
                    self.sound.play('coin', self._coin_step)
                    self.particles.emit(coin.x, coin.y, 6, NEON_YELLOW,
                                       speed=(2,5), life=(10,20), size=(2,5))
                elif not coin.missed and coin.x < self.player.world_x - COMBO_MISS_PX:
                    # A miss starts the combo's clock rather than ending it: one coin
                    # out of reach used to throw away a run of fifty.
                    coin.missed = True
                    if self.player.combo and not self.player.combo_grace:
                        self.player.combo_grace = COMBO_GRACE_FRAMES

        if self.player.combo_grace:             # the clock a miss started
            self.player.combo_grace -= 1
            if not self.player.combo_grace:
                self.player.break_combo('clock')

        # Launch pads — checked before the power-ups so a pad under one still fires
        body = self.player.get_rect()
        if self.player.lifting:
            self.vent_frames += 1
        if self.player.lifting and self.frame % 4 == 0:
            self.particles.emit(self.player.world_x, self.player.y, 2, (0, 170, 255),
                                speed=(1, 3), life=(10, 20), size=(2, 4), angles=(240, 300))
        for padd in self.world.pads:
            if padd.catches(body, self.player.vy):
                padd.fire()
                self.player.launch()
                self.pads_taken += 1
                self.sound.play('launch')
                self.particles.emit(padd.x, padd.y, 14, (0, 255, 170),
                                    speed=(3, 8), life=(12, 26), size=(2, 6), angles=(240, 300))
                break

        # Power-up collection
        for pu in self.world.powerups:
            if not pu.collected:
                dx = pu.x - self.player.world_x
                dy = pu.y - (self.player.y - self.player.height//2)
                if math.hypot(dx, dy) < 40:
                    pu.collected = True; self.sound.play('powerup')
                    self.powerups_taken += 1
                    self.particles.emit(pu.x, pu.y, 12, pu.info['color'],
                                       speed=(3,7), life=(15,30), size=(3,8))
                    if pu.ptype == 'shield': self.player.shield_timer = pu.info['duration']
                    elif pu.ptype == 'speed': self.player.speed_boost_timer = pu.info['duration']
                    elif pu.ptype == 'magnet': self.player.magnet_timer = pu.info['duration']
                    elif pu.ptype == 'heal':
                        self.player.health = min(self.player.max_health,
                                                 self.player.health + pu.info['heal_amount'])
                    elif pu.ptype == 'surge':
                        if self.player.can_super and not self.hunt:
                            self.super_charge = min(SUPER_CHARGE, self.super_charge + BULKHEAD_SURGE)
                        else:
                            self.player.coins += TRAP_PAYOUT_COINS

        # Obstacle collision
        pr = self.player.get_rect()
        for obs in self.world.obstacles:
            if not obs.active:
                continue
            obs_r = obs.get_rect()
            if obs.otype == 'hazard':
                # Spikes hurt and bounce the player off; they block nothing, and sunk into the
                # street on their beat they are run over
                if (pr.colliderect(obs_r.inflate(-10, -8)) and self.player.invincible == 0
                        and obs.live(self.frame)):
                    if not self.player.absorb():
                        self.player.take_hit(obs.info['damage'], 'spikes')
                        self.sound.play('damage')
                        self.particles.emit(self.player.world_x, self.player.y, 8, NEON_RED,
                                            speed=(2, 5), life=(10, 20), size=(2, 5))
                    self.player.invincible = HIT_INVINCIBLE_FRAMES
                    self.player.vy = PLAYER_JUMP_POWER * SPIKE_BOUNCE_MULT
                    self.player.on_ground = False
                continue
            if obs.breakable and self.player.breakthrough_timer > 0 and pr.colliderect(obs_r.inflate(8, 0)):
                self._shatter_bulkhead(obs.group)
                continue
            if (self.player.wall_breaker and self.player.dash_timer > 0 and not obs.breakable
                    and not getattr(obs, 'raised', False) and obs.otype == 'barrier'
                    and pr.colliderect(obs_r.inflate(8, 0)) and pr.bottom > obs_r.top + 4):
                self._smash_wall(obs)
                continue
            if obs.otype == 'barrier':
                # Barrier: solid like a platform — stand on top, block from sides
                if pr.colliderect(obs_r):
                    overlap_left = pr.right - obs_r.left
                    overlap_right = obs_r.right - pr.left
                    overlap_top = pr.bottom - obs_r.top
                    overlap_bottom = obs_r.bottom - pr.top
                    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)

                    if min_overlap == overlap_top and self.player.vy >= 0:
                        # Landing on top
                        self.player.y = obs_r.top; self.player.vy = 0
                        self.player.on_ground = True
                    elif min_overlap == overlap_bottom and self.player.vy < 0:
                        # Hitting head on bottom
                        self.player.y = obs_r.bottom + self.player.height; self.player.vy = 0
                    elif min_overlap == overlap_left and self.player.vx > 0:
                        # Running into left side
                        self.player.world_x = obs_r.left - self.player.width // 2
                        self.player.vx = 0
                    elif min_overlap == overlap_right and self.player.vx < 0:
                        # Running into right side
                        self.player.world_x = obs_r.right + self.player.width // 2
                        self.player.vx = 0


        self._update_lasers(events)


    def _settle(self):
        """The camera on the runner furthest on -- or, while a Reversal has the Phantom fleeing a runner
        alone, on the Phantom, so it holds its place on the screen and the hunter is seen to close
        on it -- and the street behind tidied."""
        e = self.enemy
        if self.rules is None and e is not None and e.fleeing > 0 and e.pilot is None and e.hunter is self.player:
            self.camera.follow(e.world_x, self.player.scroll_speed, REVERSAL_HOLD_AT)
        else:
            self.camera.follow(self.player.world_x, self.player.scroll_speed,
                               SPAWN_X if self.rules is None else self.rules.lead_at)
        if self.heli_bomber:
            self.heli_bomber.place(self.camera.x)
        self._update_rubble()
        self.particles.update()


    def _end(self, events, watch, body_before):
        """A runner's score, and whether this frame ended their run."""
        self.score = score_breakdown(self.player, self.owned_abilities, self.play_level)['total']
        if watch and self.seat is self.seats[0]:
            watch(body_before, hunter_body_state(self.player))
        e = self.enemy
        if e is not None and self.seat is self.seats[0]:
            events['resisted'], e.resisted = e.resisted, False

        if self.player.shield_broke:            # it took a hit and broke: heard and seen
            p = self.player
            p.shield_broke = False
            events['shield'] = events['shield'] or 'broke'
            self.sound.play('smash')
            self.particles.emit(p.world_x, p.y - p.height // 2, 16, (100, 200, 255), speed=(3, 8),
                                life=(10, 22), size=(2, 5))
        if self.player.combo_broke is not None:  # a hit or the clock ended it this frame
            events['combo'] = ('lost', *self.player.combo_broke)
            self.player.combo_broke = None
        if self.god and self.player.health <= 0:
            self.player.health = self.player.max_health
            if self.player.last_hurt_by == 'pit':        # out of the hole, to land past it
                self.player.launch()
        events['died'] = self.player.health <= 0
        return events

    def _lead(self):
        """The runner furthest on: the street is built ahead of them and the camera follows them."""
        runners = self.runners
        if len(runners) == 1:
            return runners[0]
        return max(runners, key=lambda seat: seat.player.world_x)

    def _hunt(self, e, events, runners):
        """One Phantom's turn: at the runner nearest it, then each runner checked against it."""
        e.tick_glide()
        if e.fleeing > 0:
            self._flee(e, events, runners)
            return
        self.seat = self._quarry(e)
        e.update(self.player, self.world.platforms, self.particles, int(self.difficulty),
                 self.game_time, self.world.obstacles, pads=self.world.pads, vents=self.world.vents)
        if e.getup > PHANTOM_GETUP_FRAMES // 4 and e.getup % 14 == 0 and e.on_ground and e.stunned <= 0:
            self.particles.emit(e.world_x, e.y - 4, 5, (150, 140, 160), speed=(1, 3), life=(10, 20),
                                size=(2, 4), angles=(200, 340))     # the dust of its stumbling steps
        if e is self.enemy and e.pilot is None:     # back on the screen from out of sight: told
            if e.world_x + e.width / 2 >= self.camera.get_x():
                if e.unseen >= PHANTOM_RETURN_UNSEEN_FRAMES and not e.buried and not e.phase_shift_active:
                    events[self.seat]['returning'] = True
                e.unseen = 0
            else:
                e.unseen += 1
                e.getup = 0         # its stumble is for the runner to see: out of sight it chases (capped)
        if e.pad_fired is not None:     # it took a pad: heard and seen as the runner's is
            pad = e.pad_fired
            self.sound.play('launch')
            self.particles.emit(pad.x, pad.y, 14, (255, 60, 110),
                                speed=(3, 8), life=(12, 26), size=(2, 6), angles=(240, 300))
            e.pad_fired = None
        if e.ability_started in ('stealth', 'phase_shift'):
            self.sound.play('stealth')          # heard when it can't be seen
        e.ability_started = None
        self._phase_news(e, events[self.seat])
        if e.tell_started:
            self.sound.play('phantom_tell')     # it is gathering itself: a tell you can hear
            e.tell_started = None
        if e.shot_charge_started:
            self.sound.play('phantom_charge')   # a shot is coming: heard as well as seen
            e.shot_charge_started = False
        if e.shot_landed:              # landed as every other hit does
            self.sound.play('damage')
            self.particles.emit(self.player.world_x, self.player.y - self.player.height // 2, 8,
                                NEON_RED, speed=(2, 5), life=(10, 20), size=(2, 5))
            e.shot_landed = False
        if (e.current_ability == 'stealth' and self.frame % 30 == 0
                and abs(e.world_x - self.player.world_x) < 300):
            self.sound.play('phantom_near')
        for seat in runners:
            self.seat = seat
            e.check_hit(self.player.fireballs, self.particles, self.sound)
            self._blaster_news(e, events[seat])
            health = self.player.health
            if e.check_contact(self.player, self.sound, self.particles, self.camera):
                events[seat]['caught'] = self.player.health < health
                self.adrenaline(events[seat])
                if e.shield_blasted:
                    e.shield_blasted = False
                    events[seat]['shield'] = 'blast'
            self._phase_news(e, events[seat])

    def _blaster_news(self, e, events):
        """What a runner's shot just did to it, passed on: a counter and a point-blank stun are style."""
        what, e.blast_event = e.blast_event, None
        if what is None:
            return
        events['blaster'] = what
        events['blaster_stack'] = e.blast_stack
        if e.blast_stack > 1:
            return                      # a stack is style once, as the shot that earned the stun lands
        if what == 'counter':
            self.counters += 1
            self._feed_combo(COMBO_STYLE_COUNTER, events)
        elif what == 'point_blank':
            self._feed_combo(COMBO_STYLE_POINT_BLANK, events)

    def _phase_news(self, e, events):
        """What a Phase Shift just did, heard and passed on: its mark, its eruption, and whether
        that caught the runner or they got out of its way (which is style)."""
        what, e.phase_event = e.phase_event, None
        if what is None:
            return
        events['phase'] = what
        if what == 'mark':
            self.sound.play('phantom_tell')
        elif what == 'erupt':
            self.sound.play('smash')
            self.particles.emit(e.world_x, e.y - 4, 22, (120, 190, 255), speed=(3, 9), life=(12, 26),
                                size=(2, 5), angles=(-150, -30))
        elif what == 'dodged':
            self.slips += 1
            self._feed_combo(COMBO_STYLE_SLIP, events)
            self.sound.play('perfect')

    def _quarry(self, e=None):
        """The runner a Phantom (*e*, the Phantom itself if not given) is after: the one nearest
        it, of those still running."""
        e = self.enemy if e is None else e
        runners = self.runners
        if len(runners) == 1 or e is None:
            return runners[0]
        alive = [seat for seat in runners if seat.player.health > 0] or runners
        return min(alive, key=lambda seat: abs(seat.player.world_x - e.world_x))

    # ---- a person's Phantom: its Eye, its Dread, and what it casts ---------------------------
    haunt_events = ()               # this step's, for the shell: (what, kind, x, y)

    def _ground_under(self, x, y):
        """The top of the ground under the point (*x*, *y*): the highest platform top at or below
        it, or None over a pit."""
        tops = [p.y for p in self.world.platforms if p.x <= x <= p.x + p.width and p.y >= y - 12]
        return min(tops) if tops else None

    def _haunt(self):
        """Move each piloted Phantom's Eye, fill its Dread, take what its player casts and bring
        what has run its tell to pass."""
        self.haunt_events = []
        for e in self.pilot_bodies():
            pad = e.pilot
            lo, hi = VERSUS_EYE_MARGIN, WIDTH - VERSUS_EYE_MARGIN
            e.eye[0] = max(lo, min(hi, e.eye[0] + pad.eye[0] * VERSUS_EYE_SPEED))
            e.eye[1] = max(VERSUS_EYE_TOP, min(GROUND_Y, e.eye[1] + pad.eye[1] * VERSUS_EYE_SPEED))
            e.dread = min(float(VERSUS_DREAD_MAX), e.dread + VERSUS_DREAD_PER_S / FPS)
            x, y = self.camera.x + e.eye[0], e.eye[1]
            if not e.stunned and not e.jammed:
                if pad.wall:
                    self._cast_wall(e, x, y)
                if pad.strike and e.dread >= VERSUS_STRIKE_COST:
                    self._cast(e, 'strike', x, y, VERSUS_STRIKE_COST, VERSUS_STRIKE_TELL_FRAMES)
                if pad.blink and e.dread >= VERSUS_BLINK_COST and e.blink_ready():
                    self._cast(e, 'blink', x, y, VERSUS_BLINK_COST, VERSUS_BLINK_TELL_FRAMES)
            for h in e.haunts:
                h['frames'] -= 1
                if h['frames'] <= 0:
                    getattr(self, '_land_' + h['kind'])(e, h)
            e.haunts = [h for h in e.haunts if h['frames'] > 0]

    def _cast(self, e, kind, x, y, cost, tell):
        e.dread -= cost
        e.haunts.append({'kind': kind, 'x': float(x), 'y': float(y), 'frames': tell, 'tell': tell})
        self.haunt_events.append(('cast', kind, x, y))
        self.sound.play('phantom_tell')

    def _cast_wall(self, e, x, y):
        """A wall where the Eye is: on ground, and not on a runner."""
        ground = self._ground_under(x, y)
        if e.dread < VERSUS_WALL_COST or ground is None:
            return
        if any(abs(seat.player.world_x - x) < VERSUS_WALL_CLEAR_PX and abs(seat.player.y - ground) < 200
               for seat in self.runners):
            return
        self._cast(e, 'wall', x, ground, VERSUS_WALL_COST, VERSUS_WALL_TELL_FRAMES)

    def _land_wall(self, e, h):
        wall = Obstacle(h['x'], h['y'], 'barrier', width=VERSUS_WALL_W, height=VERSUS_WALL_H, rng=_NoPhase)
        wall.raised = True
        if any(wall.get_rect().colliderect(seat.player.get_rect()) for seat in self.runners):
            self.haunt_events.append(('fizzle', 'wall', h['x'], h['y']))
            return                      # someone is stood in it: it does not rise through them
        self.world.obstacles.append(wall)
        self.haunt_events.append(('land', 'wall', h['x'], h['y']))
        self.sound.play('land')
        self.particles.emit(h['x'], h['y'], 14, NEON_CYAN, speed=(2, 6), life=(10, 22), size=(2, 5))

    def _land_strike(self, e, h):
        self.haunt_events.append(('land', 'strike', h['x'], h['y']))
        self.sound.play('explosion')
        self.particles.emit(h['x'], h['y'], 26, NEON_RED, speed=(3, 9), life=(12, 30), size=(3, 8), angles=(0, 360))
        for seat in self.runners:
            p = seat.player
            if math.hypot(p.world_x - h['x'], (p.y - p.height / 2) - h['y']) >= VERSUS_STRIKE_RADIUS:
                continue
            if p.invincible > 0 or p.dash_timer > 0:
                continue                # dashed through, or still blinking from the last hit
            if not p.absorb():
                if not self.god:
                    p.take_hit(VERSUS_STRIKE_DAMAGE, 'bomb')
                self.sound.play('damage')
            p.invincible = SHOT_INVINCIBLE_FRAMES
            seat.snared = max(seat.snared, VERSUS_STRIKE_SNARE_FRAMES)
            e.dread = min(float(VERSUS_DREAD_MAX), e.dread + VERSUS_DREAD_HIT)

    def _land_blink(self, e, h):
        self.particles.emit(e.world_x, e.y - e.height / 2, 16, NEON_PURPLE, speed=(2, 6), life=(10, 22), size=(2, 5))
        e.world_x, e.y = h['x'], min(float(GROUND_Y), h['y'])
        e.vx = e.vy = 0.0
        e.pounce_tell = e.pouncing = 0
        e.blink_cooldown = int(VERSUS_BLINK_COOLDOWN_S * FPS)
        e.attack_cooldown = max(e.attack_cooldown, VERSUS_BLINK_ARRIVE_FRAMES)     # there, but the catch is still to make
        self.haunt_events.append(('land', 'blink', h['x'], h['y']))
        self.sound.play('dash')
        self.particles.emit(e.world_x, e.y - e.height / 2, 16, NEON_PURPLE, speed=(2, 6), life=(10, 22), size=(2, 5))

    def phantoms(self):
        """Every Phantom in the run: the Phantom, 2v2's second, and the split's echo, as are there."""
        return [e for e in (self.enemy, self.rival, self.echo) if e is not None]

    def pilot_bodies(self):
        """The Phantom seats' bodies, in seat order: the first steers the Phantom, a second the rival."""
        return [e for e in (self.enemy, self.rival) if e is not None and e.pilot is not None]

    # ---- rollback --------------------------------------------------------------------------
    # What a snapshot leaves out: the devices (the senses' outlets, and whatever effects are
    # held for them) are the machine's, not the run's, and the mode they are in is the owner's.
    NOT_THE_RUN = ('_outlet_sound', '_outlet_particles', '_outlet_camera', 'fx', 'fx_mode',
                   'controller_factory')

    def snapshot(self):
        """The whole run as it stands, as bytes: restore() puts it back exactly.  The camera's
        position is in it (the world reads it)."""
        state = {k: v for k, v in self.__dict__.items() if k not in self.NOT_THE_RUN}
        return pickle.dumps((state, self.camera.x), pickle.HIGHEST_PROTOCOL)

    def restore(self, snapshot):
        """Put the run back as snapshot() saved it, keeping this machine's devices."""
        state, camera_x = pickle.loads(snapshot)
        kept = {k: self.__dict__[k] for k in self.NOT_THE_RUN if k in self.__dict__}
        self.__dict__.clear()
        self.__dict__.update(state)
        self.__dict__.update(kept)
        self.camera.x = camera_x

    def _pilot_seat(self):
        """The seat whose player steers the Phantom, or None: the controller has it."""
        return next((seat for seat in self.seats if seat.role == Seat.PHANTOM), None)

    @property
    def runners(self):
        """The runners still in the run."""
        return [seat for seat in self.seats if seat.role == Seat.RUNNER and not seat.out]


for _name in Seat.STATE:
    setattr(SimCore, _name, _seat_state(_name))
del _name


class TutorialSim(SimCore):
    """The real simulation, run on the tutorial's course.

    What it changes and nothing else: a hand-built street (TutorialWorld), a new player's loadout
    and the street's pace, threats only in their own sections, cues that stop the world until
    their key is pressed, holds that say when to let go, and a checkpoint instead of a death.  A
    section is over once its last obstacle is behind you with everything it teaches done; reach
    its end without that and you go back to the beat you missed.  The last section, THE CHASE, is
    played by a run's rules against the clock.
    """

    calendar = False                # its sections bring their own threats
    RESPAWN_AT = tut.RESPAWN_AT
    PHANTOM_BEHIND_PX = 300
    # Never further back than this, so it is always on the screen (the runner stands at
    # x=300 on it): a player who ran from it used to learn to shoot something 20 m away.
    PHANTOM_LEASH_PX = 220
    # ...and in THE PHANTOM, where a shot is point blank: that is what its blaster lesson teaches
    BLASTER_LESSON_LEASH_PX = BLASTER_POINT_BLANK_PX - 20
    # The gun and the bomber wait 10s and 6s at the least between shots in a run.
    # Here they come sooner, or a player running straight through would never see one;
    # the first of each sooner still, so the line naming it is not said over an empty sky.
    GUN_EVERY_S = 1.5
    GUN_FIRST_S = 0.2
    HELI_EVERY_S = 1.8
    HELI_FIRST_S = 0.8
    # THE CHASE's, among everything else at once: still sooner than a run's
    CHASE_GUN_EVERY_S = 4.0
    CHASE_HELI_EVERY_S = 4.0
    CHASE_RUN_IN_PX = 900           # nothing new is fired this close to THE CHASE's line
    # A lesson's bombs fall this long, not a run's BOMB_FALL_FRAMES: slowing down then lands
    # one well in front -- about 150 px, where a run's lands just clear, the blast drawn on
    # your feet as IT MISSED was said.  THE CHASE's are a run's.
    LESSON_BOMB_FALL_FRAMES = 130
    # A bomb is got by only with this much clear road between its blast and you
    BOMB_CLEAR_PX = 40
    # Held this long counts as having held back, for the in-run tip, which reads it from here:
    # a teaching measure, not a balance number, so not in tuning.py.
    HOLDBACK_FRAMES = 20
    CUE_PHANTOM_PX = 420            # 'phantom': it is this close behind
    CUE_SHOT_PX = (100, 150)        # 'shot': a shot this far in front, where a jump now clears it
    # 'phantom' for the trap: a lob takes TRAP_LOB_FRAMES to come down, and a Phantom closer than
    # this has run past where it lands by then.  Coming up to that cue it hangs back to the leash,
    # TRAP_DRIFT_PX a frame, so the throw it teaches lands in its path.
    CUE_TRAP_BEHIND_PX = 200
    TRAP_DRIFT_PX = 3.0
    # 'bomb': one just dropped, aimed this near, with the runner at full speed -- aimed while
    # already slowed, it is aimed at the slower runner, and slowing down then does nothing
    CUE_BOMB_PX = 800               # a lesson's bomb is aimed about 680 px ahead (LESSON_BOMB_FALL_FRAMES)
    CUE_BOMB_FRAMES = 6
    FULL_SPEED = 0.05               # Player.holdback under this is full speed
    # A scripted wind-up puts the Phantom this far behind: inside PERFECT_TELL_PX, or the dash
    # it teaches could not be a perfect one
    TELL_AT_PX = PERFECT_TELL_PX - 70
    # A failure holds the moment this long before you are put back: what happened, seen
    FAIL_FRAMES = 40
    # A laser gate behind you switches back on only this far behind: on your back, it looked as
    # if it had zapped you just after you were told it was off
    LASER_REARM_PX = 360            # ...off the screen: the runner stands 300 px from its left edge
    # A line to slow down for a laser is said from this far before its strip: on the empty
    # street before, it read as an order to crawl
    STRIP_NEAR_PX = 250
    # A tutorial laser's strip: the run's LASER_ZONE_FAR is sized for reacting at a run's top pace,
    # and here it left 2-3 s of running under a dark beam after each one switched off
    LASER_ZONE_PX = 350
    # A wind-up comes once the dash has been ready this long: long enough that the dash on it is
    # a perfect one (PERFECT_READY_FRAMES), and to read WHEN IT WINDS UP, DASH
    TELL_READY_FRAMES = 60
    TELL_CLEAR_PX = 300             # ...and only on street this clear either side (_street_clear)
    # The trap's mark: put this far ahead of the runner, landed this near it counts, and moved on
    # ahead again once this far behind
    MARK_AHEAD_PX = 420
    MARK_PX = 40
    MARK_LOST_PX = 150
    # Put back for spikes met with the dash recharging, it is still recharging -- no more than this
    # much, so holding back from the checkpoint refills it in time
    TIRED_RESPAWN_COOLDOWN = 120
    # Where holding back while the dash recharges shows the hold's meter, unasked
    DASH_METER_SECTIONS = frozenset({'dash', 'phantom'})
    CLOSE_CUE_PX = 70               # 'close': the Phantom this near behind, about to catch you
    # The trap lesson's last wait, the dash pressed with LEFT still held: what that did
    THREW_WORDS = "THAT THREW A TRAP: LET GO OF {hold} FIRST"
    CUE_KEYS: ClassVar[dict] = {'jump': (pygame.K_SPACE, pygame.K_w, pygame.K_UP),
                                'dash': (pygame.K_LSHIFT, pygame.K_RSHIFT), 'shoot': (pygame.K_f,),
                                'breakthrough': (pygame.K_b,), 'holdback': (), 'trap': SimCore.THROW_KEYS}
    _ALL_CUE_KEYS = frozenset(k for keys in CUE_KEYS.values() for k in keys)
    # Which HUD gauge a cue is about: lit up while the world waits on it, so the bar is learned too
    SPOTLIGHT: ClassVar[dict] = {'dash': 'dash_gauge', 'breakthrough': 'bt_gauge', 'trap': 'trap'}

    def __init__(self, particles, sound, camera, skin=None):
        self.skin = skin
        super().__init__(particles, sound, camera, dict(tut.LOADOUT))

    def reset_world_state(self, seed=None):
        self.section, self.done, self.finished = 0, Counter(), False
        self.fell = None                # (what went wrong, offset it happened at) since being sent back
        self._start_at = tut.RESPAWN_AT
        self.frozen = None              # the Cue the world is waiting on, or None
        self.frozen_frames = 0          # ...and for how long
        self._fired = set()             # this section's cues met already
        self._held_at_freeze = frozenset()
        self._held_keys = frozenset()   # the cue keys held last step, to tell a fresh press
        self._pressed_at = {}           # action -> the frame its key was last pressed afresh
        self.holding = None             # a hold under way: ('gate', gate), ('dash', None) or ('bomb', bomb)
        self.failing = None             # [what went wrong, offset, world x, y, frames left] before going back
        self.met_at = None              # the offset everything the section asks for was done at
        self.chase_frames, self.chase_time = 0, None
        self.chase_penalty_s = 0.0      # THE CHASE's clock: the pips lost, in seconds
        self.chase_leash = tut.CHASE_LEASH_PX
        self.chase_tells = 0            # THE CHASE's wind-ups so far: the first is bracketed
        self.first_tell_at = None       # ...from this frame
        self.mark_x = None              # the trap lesson's mark on the street, world x
        self._took_off = False          # jumped since last on the ground: a fall is short or over
        self._pit = False               # fallen into a pit in a lesson
        self._tell_live = None          # the wind-up under way, its trigger kept to come again
        self._flight = None             # a jump under way: [where it left the ground, the jumps in it]
        self._fail_cooldown = 0         # the dash's recharge when it went wrong
        self._gun_fired = self._heli_dropped = False
        super().reset_world_state(seed)

    def _new_world(self):
        return TutorialWorld(self.section, self.rng)

    def _distance_difficulty(self):
        return 0.0                  # the same pace from the first section to the last

    def _update_setpiece(self, events):
        pass                        # the course scripts its own (the 'tell' pieces)

    def _fell(self):
        """In a lesson a fall puts you back before the pit, as a run's death does: it is what it
        teaches.  In THE CHASE it is a run's fall: a pip, and back on the street past it."""
        if self.section < len(tut.COURSE) and tut.COURSE[self.section].chase:
            super()._fell()
            return
        self._pit, self.player.last_hurt_by = True, 'pit'     # no pip: it is not a death

    def init_world(self):
        """The world built for the current section, and the runner at its start (or the
        checkpoint it is being put back at) with full pips."""
        super().init_world()
        p = self.player
        if self.skin:
            p.skin_color = self.skin            # the look is theirs; the traits are not
        s = tut.COURSE[min(self.section, len(tut.COURSE) - 1)]
        # Only where it is taught and after: before, holding back is only slowing down.  In hand from
        # the trap lesson's start, where its line says how to throw it before it is met.
        p.can_trap = s.trap
        p.can_super = False                 # not taught here yet: nothing to charge or press
        p.world_x = float(tut.section_start(self.section) + self._start_at)
        p.y, p.on_ground = float(GROUND_Y), True
        p.distance = p.world_x - SPAWN_X
        self.camera.x = p.world_x - SPAWN_X
        self._stood_at = p.world_x      # where the runner last had ground under it
        for trigger in self.world.triggers:
            if trigger[0] is not None and trigger[0] < p.world_x:
                trigger[0] = None           # behind a checkpoint: met already, not to fire on arrival
        self._apply_threats()
        self._health_last = p.health
        # SimCore built chunks 0-4; from section 3 on the runner is past them, and the
        # 3-2-1 after RESTART or SKIP draws the world before any step builds the rest.
        self.world.update(self.camera.x, p.world_x)

    def _enter(self, section, at=None):
        """Section *section* from its start, or from *at* (a checkpoint in it: what was done
        before it stays done, and the clock keeps running)."""
        if at is None or section != self.section:
            self.done, self.chase_frames, at, self.met_at = Counter(), 0, tut.RESPAWN_AT, None
            self._fired = set()
            self.chase_penalty_s, self.chase_tells = 0.0, 0
            self._gun_fired = self._heli_dropped = False
        else:
            self._fired = {c for c in self._fired if c.at < at}     # those ahead are to meet again
        self.section, self._start_at = section, at
        self.fell = self.frozen = self.holding = self.failing = self._tell_live = self.mark_x = self._flight = None
        self._took_off = self._pit = False
        self.chase_leash = tut.CHASE_LEASH_PX
        self.init_world()

    def restart_section(self):
        self._enter(self.section)

    def skip_section(self):
        if self.section + 1 >= len(tut.COURSE):
            self.finished = True
        else:
            self._enter(self.section + 1)

    def _apply_threats(self):
        s = tut.COURSE[self.section] if self.section < len(tut.COURSE) else None
        threats = s.threats if s else frozenset()
        for name, threat in (('gun', self.cyber_gun), ('heli', self.heli_bomber)):
            if name in threats and self._start_at >= s.threat_from.get(name, 0):
                if not threat.active:
                    threat.appear_time = self.game_time
            else:
                threat.active, threat.appear_time = False, float('inf')
                if name == 'gun':
                    threat.projectiles.clear()
                else:
                    threat.bombs.clear()
        e = self.enemy
        e.active = 'phantom' in threats
        if e.active:
            e.world_x = self.player.world_x - self.PHANTOM_BEHIND_PX
            e.y, e.vx, e.vy, e.stunned = float(GROUND_Y), 0.0, 0.0, 0

    def _bring_in_threats(self, at):
        """A threat that comes in partway through its section, as the runner reaches it."""
        s = tut.COURSE[self.section]
        for name, threat in (('gun', self.cyber_gun), ('heli', self.heli_bomber)):
            if name in s.threats and not threat.active and threat.appear_time == float('inf') \
                    and at >= s.threat_from.get(name, 0):
                threat.appear_time = self.game_time

    def _hurry_threats(self):
        gun, heli, t = self.cyber_gun, self.heli_bomber, self.game_time
        self._gun_fired |= bool(gun.projectiles)
        self._heli_dropped |= bool(heli.bombs)
        chase = tut.COURSE[self.section].chase
        # THE CHASE's run-in to its line is clear: shot as it landed over the last pit, a runner
        # who had done it all lost gold two frames short of FINISH
        run_in = chase and self.finish_x() - self.player.world_x < self.CHASE_RUN_IN_PX
        if gun.active and (run_in or not chase and self.done['dodge_shot'] >= self.required('dodge_shot') > 0):
            gun.last_damage_time, gun.charge_timer = t, 0     # its lesson done: one lesson scored at a time
        elif gun.active:
            every = (self.CHASE_GUN_EVERY_S if chase else self.GUN_EVERY_S) if self._gun_fired else self.GUN_FIRST_S
            gun.last_damage_time = min(gun.last_damage_time, t - gun.no_damage_threshold + every)
        if heli.active:
            every = (self.CHASE_HELI_EVERY_S if chase else self.HELI_EVERY_S) if self._heli_dropped else self.HELI_FIRST_S
            interval = heli.drop_interval(self.difficulty)
            heli.drop_timer = min(heli.drop_timer, t - interval + every)
            if run_in or not self._bomb_can_be_dodged(chase):
                heli.drop_timer = max(heli.drop_timer, t - interval + 1 / 30)     # not yet

    BOMB_CLEAR_AHEAD_PX = 450       # no pit this near ahead when a bomb drops

    def _bomb_can_be_dodged(self, chase):
        """Is now a moment slowing down can answer a bomb?  The runner on the ground with no pit
        just ahead -- dropped as it jumped one, it came down where it landed, whatever it did --
        and, in a lesson, at full speed: aimed at a runner already slowed, it lands on you however
        long you hold, and the rule taught is false."""
        p = self.player
        if not p.on_ground or any(-20 < g0 - p.world_x < self.BOMB_CLEAR_AHEAD_PX for g0, _ in self.world.gaps):
            return False
        return chase or p.holdback < self.FULL_SPEED

    def _slow_lesson_bombs(self):
        """A lesson's bombs, as they drop: falling for LESSON_BOMB_FALL_FRAMES, aimed where a
        runner at full speed would be by then."""
        p, extra = self.player, self.LESSON_BOMB_FALL_FRAMES - HeliBomb.FALL_FRAMES
        for b in self.heli_bomber.bombs:
            if b.falling and b.frame <= 1 and b.FALL_FRAMES == HeliBomb.FALL_FRAMES:
                b.FALL_FRAMES = self.LESSON_BOMB_FALL_FRAMES
                b.target_x += max(p.vx, p.scroll_speed) * extra

    def required(self, need):
        return dict(tut.COURSE[self.section].needs).get(need, 0)

    def needs_met(self):
        return all(self.done[k] >= n for k, n in tut.COURSE[self.section].needs)

    def tracker(self):
        """((name, done, of), ...) for each thing the section asks for: the HUD's ticks."""
        if self.finished or self.section >= len(tut.COURSE):
            return ()
        return tuple((tut.NEED_NAMES[k], min(self.done[k], n), n) for k, n in tut.COURSE[self.section].needs)

    def prompt(self):
        """What to do here, as (action or None, words); None when there is nothing to say."""
        if self.finished or self.section >= len(tut.COURSE) or self.failing is not None:
            return None
        if self.frozen is not None:
            return self.frozen.action, self.frozen.words
        if self.holding is not None:
            return 'holdback', "KEEP HOLDING"
        s = tut.COURSE[self.section]
        at = self.player.world_x - tut.section_start(self.section)
        back = self.fell is not None and self.fell[0] == 'spikes_tired' and self._dash_ready()   # true no longer
        if self.fell is not None and at <= self.fell[1] and not back:
            return self._hint(self.fell[0])             # what went wrong, until you are back there
        cue = self.preview()
        situational = [pr for pr in s.prompts if pr[0] <= max(0, at) and tut.prompt_when(pr) is not None
                       and pr[2] is not None and self._applies(tut.prompt_when(pr))
                       and not (tut.prompt_need(pr) and self.done[tut.prompt_need(pr)] >= self.required(tut.prompt_need(pr)))]
        if cue is not None and not situational:
            # the move, said before it is met (its key too, unless it is for when something comes)
            return None if cue.when in tut.PREVIEW_WORDS_ONLY else cue.action, cue.ahead or cue.words
        said = [pr for pr in s.prompts if pr[0] <= max(0, at) and self._applies(tut.prompt_when(pr))
                and not (pr is s.prompts[0] and self._fired)]     # the opening line: over once a wait is met
        if not said:
            return None
        shown = said[-1]
        need = tut.prompt_need(shown)
        if shown[2] is None or (need is not None and self.done[need] >= self.required(need)):
            return None                                 # the test beat, or done: no help
        return shown[1], shown[2]

    def _applies(self, when):
        """Does a prompt's condition (tut.PROMPT_WHENS) hold now?"""
        p = self.player
        if when is None:
            return True
        return {'strip': lambda: self._strip_near() is not None,
                'dash_recharging': lambda: p.dash_cooldown > 0,
                'dash_ready': self._dash_ready,
                'blaster_ready': lambda: p.shot_ready,
                'trap_ready': lambda: p.can_trap and self.trap_charge.ready,
                'on_strip': self._on_strip}[when]()

    def _on_strip(self):
        front = self.player.world_x + self.player.width / 2
        return any(g.in_zone(front) for g in self.world.lasers)

    def _dash_ready(self):
        p = self.player
        return p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0

    def _strip_near(self):
        """A laser still on whose strip is under the runner or just ahead, or None."""
        front = self.player.world_x + self.player.width / 2
        for g in self.world.lasers:
            left, right = g.zone()
            if g.can_open and left - self.STRIP_NEAR_PX <= front <= right:
                return g
        return None

    def _hint(self, kind):
        s = tut.COURSE[self.section]
        if kind == 'missed':
            need = self.fell[2]
            line = next((pr for pr in s.prompts if tut.prompt_need(pr) == need), None)
            action = line[1] if line else None
            return action, f"NOT YET: {tut.NEED_NAMES[need]} {self.done[need]}/{self.required(need)}"
        return s.hints[kind]

    # ---- the world waits ----------------------------------------------------------------

    def _cue_due(self):
        """The cue to stop the world for now, or None."""
        if self.section >= len(tut.COURSE) or self.failing is not None:
            return None
        s = tut.COURSE[self.section]
        at = self.player.world_x - tut.section_start(self.section)
        for cue in s.cues:
            if cue in self._fired:
                continue
            if cue.at <= at < tut.cue_until(self.section, cue) and self._cue_moment(cue):
                return cue
        return None

    def _cue_moment(self, cue):
        p, e = self.player, self.enemy
        # a jump is cued from the street: stood on the wall it was for, it is behind you
        ready = {'jump': (p.on_ground and p.y >= GROUND_Y - 1) or cue.when == 'apex',
                 'dash': p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0,
                 'shoot': p.shot_ready,
                 'breakthrough': p.breakthrough_cooldown <= 0 and p.breakthrough_timer <= 0,
                 'trap': tut.COURSE[self.section].trap and self.trap_charge.ready,   # in hand as it is taught
                 'holdback': p.holdback < LASER_GATE_TRIGGER}[cue.action]
        if not ready:
            return False
        behind = p.world_x - e.world_x if e is not None and e.active else float('inf')
        if cue.when == 'here':
            return True
        if cue.when == 'apex':
            return not p.on_ground and p.can_double_jump and p.jumps_left > 0 and p.vy >= -2
        if cue.when == 'strip':
            return self._gate_in_zone() is not None
        if cue.when == 'phantom':
            near = self.CUE_TRAP_BEHIND_PX if cue.action == 'trap' else 0     # a lob lands in front of it
            return e.stunned <= 0 and e.jammed <= 0 and near < behind < self.CUE_PHANTOM_PX
        if cue.when == 'tell':
            return (bool(e.telegraph) and 0 < behind < PERFECT_TELL_PX
                    and p._since_ready >= PERFECT_READY_FRAMES)
        if cue.when == 'bomb':
            return p.holdback < self.FULL_SPEED and self._bomb_coming() is not None
        if cue.when == 'shot':
            return self._shot_coming() is not None
        if cue.when == 'mark':
            return self.mark_x is not None and 150 < self.mark_x - self.trap_origin()[0] < 400
        if cue.when == 'held':
            return p.holdback >= 0.5 and self._on_strip()
        if cue.when == 'close':
            return e.stunned <= 0 and e.jammed <= 0 and 0 < behind < self.CLOSE_CUE_PX
        return False

    def _gate_in_zone(self):
        front = self.player.world_x + self.player.width / 2
        return next((g for g in self.world.lasers if g.can_open and g.in_zone(front)), None)

    def _bomb_coming(self):
        """A bomb just dropped and aimed near the runner, or None."""
        p = self.player
        return next((b for b in self.heli_bomber.bombs
                     if b.falling and b.frame < self.CUE_BOMB_FRAMES and abs(b.target_x - p.world_x) < self.CUE_BOMB_PX),
                    None)

    def _shot_coming(self):
        p = self.player
        lo, hi = self.CUE_SHOT_PX
        if not p.on_ground:
            return None
        return next((pr for pr in self.cyber_gun.projectiles
                     if lo < pr['wx'] - p.world_x < hi and not pr.get('counted')), None)

    def cue_target(self):
        """What the waiting cue is about, as a world rect to mark, or None."""
        cue, p = self.frozen, self.player
        if cue is None:
            return None
        if cue.when == 'strip':
            g = self._gate_in_zone()
            if g is not None:
                left, right = g.zone()
                return pygame.Rect(int(left), GROUND_Y - 24, int(right - left), 30)
        if cue.when == 'mark' and self.mark_x is not None:
            r = self.MARK_PX
            return pygame.Rect(int(self.mark_x) - r, GROUND_Y - 24, 2 * r, 30)
        if cue.when in ('phantom', 'tell'):
            e = self.enemy
            return pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)
        if cue.when == 'shot':
            shot = self._shot_coming()
            if shot is not None:
                return pygame.Rect(int(shot['wx']) - 12, int(shot['y']) - 12, 24, 24)
        if cue.when == 'bomb':
            b = self._bomb_coming()
            if b is not None:
                r = int(b.blast_radius)
                return pygame.Rect(int(b.target_x) - r, GROUND_Y - 24, 2 * r, 30)
        if cue.action in ('jump', 'dash', 'breakthrough'):
            front = p.world_x + p.width / 2
            ahead = [o.get_rect() for o in self.world.obstacles if o.active and o.get_rect().right > front]
            if ahead:
                first = min(ahead, key=lambda r: r.left)
                if cue.action == 'breakthrough':        # the whole bulkhead, every step of it
                    first = first.unionall([r for r in ahead if r.left - first.left < BULKHEAD_STEPS * BULKHEAD_STEP_W])
                return first
        return None

    def spotlight(self):
        """The HUD gauge the waiting cue, or the hold under way, is about: lit up so it is learned."""
        if self.frozen is not None:
            if self.frozen.action == 'holdback' and tut.COURSE[self.section].key == 'dash':
                return 'dash_gauge'
            return self.SPOTLIGHT.get(self.frozen.action)
        if self.holding is not None and self.holding[0] == 'dash':
            return 'dash_gauge'
        return None

    EARLY_FRAMES = 12               # a cue's key pressed this near before its point: already doing it

    def _note_presses(self, keys):
        held = frozenset(k for k in self._ALL_CUE_KEYS if keys[k])
        fresh = held - self._held_keys
        self._held_keys = held
        for action, ks in self.CUE_KEYS.items():
            if fresh & set(ks):
                self._pressed_at[action] = self.frame

    def _already_doing(self, cue, keys):
        """Is the move a cue waits for under way as its point comes?  Then it need not stop the
        world: the line said it before, and the player has done it.  The pause is the safety net."""
        p = self.player
        if cue.when == 'apex':
            return False                    # the first jump's press is not the second: done, it never comes
        if self.frame - self._pressed_at.get(cue.action, -999) <= self.EARLY_FRAMES:
            return cue.action != 'trap' or bool(keys[pygame.K_LEFT])
        if cue.action == 'jump':
            return not p.on_ground
        if cue.action == 'holdback':
            return bool(keys[pygame.K_LEFT])
        if cue.action == 'dash':
            return p.dash_timer > 0
        if cue.action == 'trap':
            return cue.when == 'mark' and self.trap_aiming
        return False

    def preview(self):
        """The cue whose move is said ahead now, or None: the section's first from its start, a
        later one from PREVIEW_PX before its point, until it comes."""
        if self.section >= len(tut.COURSE) or tut.COURSE[self.section].chase:
            return None
        at = self.player.world_x - tut.section_start(self.section)
        for k, cue in enumerate(tut.COURSE[self.section].cues):
            if cue in self._fired or at >= tut.cue_until(self.section, cue):
                continue                            # met, or behind you: not said ahead any more
            if cue.when in tut.UNPREVIEWED or not (k == 0 or at >= cue.at - tut.PREVIEW_PX):
                return None
            return cue
        return None

    def prompt_why(self):
        """The smaller line under the prompt: the waiting cue's reason, or the previewed one's."""
        if self.frozen is not None:
            return self.frozen.why
        if self.holding is not None or self.failing is not None or self.prompt() is None:
            return None
        cue = self.preview()
        return cue.why if cue is not None and self.prompt()[1] == (cue.ahead or cue.words) else None

    def _answered(self, keys):
        """Has the key the world waits for been pressed?  Afresh: one held since before it
        stopped has to be let go and pressed again.  Slowing down is held."""
        held = frozenset(k for k in self._ALL_CUE_KEYS if keys[k])
        self._held_at_freeze &= held
        fresh = held - self._held_at_freeze
        action = self.frozen.action
        if action == 'holdback':
            return bool(keys[pygame.K_LEFT])
        if action == 'trap':
            return bool(keys[pygame.K_LEFT]) and bool(fresh & set(self.THROW_KEYS))
        if action == 'dash' and self.player.can_trap and keys[pygame.K_LEFT]:
            return False                    # held with the trap in hand, the dash key throws it: let go
        return bool(fresh & set(self.CUE_KEYS[action]))

    # ---- holding: until it says let go ---------------------------------------------------

    def _begin_hold(self, cue):
        if cue.when == 'strip':
            self.holding = ('gate', self._gate_in_zone())
        elif cue.when == 'bomb':
            self.holding = ('bomb', self._bomb_coming())
        else:
            self.holding = ('dash', None)

    def hold_progress(self):
        """How far the hold under way is, 0 to 1, or None when there is none."""
        if self.holding is None:
            return None
        kind, it = self.holding
        p = self.player
        if kind == 'gate':
            # full the frame it powers down: off then for good, and KEEP HOLDING over a dark beam
            # said keep going while the tracker said done
            return 1.0 if it.opened_at is not None else min(1.0, p.holdback / LASER_GATE_TRIGGER)
        if kind == 'bomb':
            return min(1.0, it.frame / it.FALL_FRAMES)
        return 1.0 - min(1.0, p.dash_cooldown / max(1, p.dash_cooldown_now))

    # Said as a hold has done its work.  The bomb's says nothing: whether it missed is the
    # dodge's to say (SUCCESS_WORDS), and it may not have
    HOLD_DONE: ClassVar[dict] = {'gate': "LASER OFF: LET GO", 'dash': "DASH READY: LET GO", 'bomb': None}

    def _update_hold(self, keys, events):
        """Start a hold on a strip unasked, or for the dash where that is taught, and finish one
        once it has done its work."""
        p = self.player
        held_wait = any(c.when == 'held' for c in tut.COURSE[self.section].cues)
        if self.holding is None and keys[pygame.K_LEFT]:
            gate = None if held_wait else self._gate_in_zone()   # there, held on past it: no LET GO
            if gate is None and not held_wait:
                # held from before its strip, a gate goes down the frame the runner reaches it,
                # before a meter could start: the beam went dark unsaid
                gate = next((g for g in self.world.lasers if g.opened_at == self.frame and not g.rearmed), None)
            if gate is not None:
                self.holding = ('gate', gate)       # a practice gate: the same meter, unasked
            elif (tut.COURSE[self.section].key in self.DASH_METER_SECTIONS and p.dash_cooldown > 0
                  and p.dash_timer <= 0):
                self.holding = ('dash', None)
        if self.holding is None:
            return
        kind, it = self.holding
        if kind == 'gate':
            done = it.opened_at is not None
            gone = it.passed or it not in self.world.lasers
        elif kind == 'bomb':
            done, gone = it.exploded, it not in self.heli_bomber.bombs
        else:
            done, gone = self.player.dash_cooldown <= 0, False
        if done:
            events['say'] = events['say'] or self.HOLD_DONE[kind]
            self.holding = None
        elif gone:
            self.holding = None

    # ---- a step ---------------------------------------------------------------------------

    def _still(self):
        events = self._events()
        events['tutorial'] = events['say'] = events['penalty'] = events['pushed'] = None
        return events

    def chase_clock(self):
        """THE CHASE's time so far, seconds: the clock and what the pips lost cost."""
        return self.chase_frames / 60 + self.chase_penalty_s

    # What each cue teaches, as the need it counts towards: done once, its pause is not needed
    CUE_TEACHES: ClassVar[dict] = {('jump', 'here'): 'jump', ('jump', 'apex'): 'double_jump',
                                   ('holdback', 'strip'): 'gate', ('dash', 'here'): 'dash',
                                   ('breakthrough', 'here'): 'breakthrough', ('jump', 'shot'): 'dodge_shot',
                                   ('holdback', 'bomb'): 'dodge_bomb', ('shoot', 'phantom'): 'stun',
                                   ('dash', 'tell'): 'perfect', ('trap', 'phantom'): 'jam', ('trap', 'mark'): 'aim'}
    PLACED_MOMENTS = frozenset({'here', 'strip', 'apex'})

    def _meet_early(self, keys):
        """Cues met before their pause: their move done once already, or, for one at a place on the
        street, under way as the runner reaches it.  Said ahead, done: the world need not stop."""
        if self.section >= len(tut.COURSE):
            return
        at = self.player.world_x - tut.section_start(self.section)
        for cue in tut.COURSE[self.section].cues:
            if cue in self._fired or not cue.at <= at < tut.cue_until(self.section, cue):
                continue
            need = self.CUE_TEACHES.get((cue.action, cue.when))
            if (need and self.done[need] > 0) or (cue.when in self.PLACED_MOMENTS and self._already_doing(cue, keys)):
                self._fired.add(cue)

    def step(self, dt, keys):
        if self.finished:
            return self._run_out(dt, keys)
        if self.failing is not None:                # the moment it went wrong, held to be seen
            if tut.COURSE[self.section].chase:
                self.chase_frames += 1              # THE CHASE's clock runs on through it
            self.failing[4] -= 1
            if self.failing[4] > 0:
                return self._still()
            return self._go_back()
        self._note_presses(keys)
        self.player.pace = tut.pace(self.section)
        self._meet_early(keys)
        if self.frozen is None:
            cue = self._cue_due()
            if cue is not None and self._already_doing(cue, keys):
                self._fired.add(cue)                # done before it had to be asked: no pause
                cue = None
            if cue is not None:
                self.frozen, self.frozen_frames = cue, 0
                self._fired.add(cue)
                if cue.when == 'held':
                    self.holding = None             # the wait says what to do now, not LET GO
                self._held_at_freeze = frozenset(k for k in self._ALL_CUE_KEYS if keys[k])
                events = self._still()
                events['tutorial'] = 'wait'
                return events
        if self.frozen is not None:
            if self.frozen.action == 'trap':    # aiming while it waits: the arc is drawn by this --
                p = self.player                 # from the start, when the wait is to aim
                held = bool(keys[pygame.K_LEFT]) or self.frozen.when == 'mark'
                self.trap_aiming = held and p.can_trap and self.trap_charge.ready
            if self.frozen.action == 'dash' and self.player.can_trap and keys[pygame.K_LEFT]:
                held = frozenset(k for k in self._ALL_CUE_KEYS if keys[k])
                if (held - self._held_at_freeze) & set(self.CUE_KEYS['dash']):
                    # what it says happens: the dash key, LEFT held, throws the trap -- felt, then said
                    self._held_at_freeze |= held
                    events = self._still()
                    self._throw_trap(events)
                    self.trap_charge.refill()
                    events['say'] = self.THREW_WORDS
                    self.frozen_frames += 1
                    return events
            if not self._answered(keys):
                self.frozen_frames += 1
                return self._still()        # nothing moves: the world waits
            cue, self.frozen = self.frozen, None    # ...and goes on with the key in
            if cue.action == 'holdback':
                self._begin_hold(cue)

        p, e = self.player, self.enemy
        s = tut.COURSE[self.section]
        start = tut.section_start(self.section)
        jumps_before, grounded = p.jump_count, p.on_ground
        stuns_before = e.stun_count
        smashed_before = self.bulkheads_broken
        health_before, tired = p.health, p.dash_cooldown > 0
        opened_before = {id(g) for g in self.world.lasers if g.opened_at is not None}
        done_before = Counter(self.done)
        if s.chase:
            self.chase_frames += 1
        self._bring_in_threats(p.world_x - start)
        self._hurry_threats()
        if e.active:
            e.ability_cycle_timer = 0           # no tricks of its own: only the ones scripted here
        self._wind_up(start)
        self._hang_back_for_the_trap()
        events = super().step(dt, keys)
        events['died'] = False      # the tutorial puts you back; it never ends a run
        events['tutorial'] = events['say'] = events['penalty'] = events['pushed'] = None
        if not s.chase:
            self._slow_lesson_bombs()

        # What the player just did, counted towards the section's needs
        if p.jump_count > jumps_before:
            # counted on landing past what it was for: one that fell short was said NICE over its cross
            if self._flight is None:
                self._flight = [self._stood_at, []]
            self._flight[1].append('double_jump' if not grounded and p.jumps_left == 0 and p.can_double_jump else 'jump')
            self._took_off = True
        elif p.on_ground:
            if self._flight is not None and self._jumped_something(self._flight[0], p.world_x):
                for kind in self._flight[1]:
                    self.done[kind] += 1
            self._flight = None
            self._took_off = False
        if p.dash_started:
            self.done['dash'] += 1
        self.done['gate'] += len({id(g) for g in self.world.lasers if g.opened_at is not None} - opened_before)
        fought = bool(events['perfect'] or events['jammed'] or e.stun_count > stuns_before)
        if events['perfect']:
            self.done['perfect'] += 1
            self._tell_live = None
            if self.done['perfect'] < self.required('perfect'):
                p.dash_cooldown //= 2               # half back: the next is a refill's hold away, not a wait
        elif e.stun_count > stuns_before:
            self.done['stun'] += 1                  # the blaster's: a perfect dash staggers it too
        if events['jammed']:
            self.done['jam'] += 1
            if s.trap and not s.chase:
                self.trap_charge.refill()           # to do it again here; in a run it takes a while
        if self.bulkheads_broken > smashed_before:
            self.done['breakthrough'] += 1
        if p.on_ground and p.y <= GROUND_Y - (BULKHEAD_STEPS - 1) * BULKHEAD_STEP_RISE:
            self.done['climb'] = max(self.done['climb'], 1)
        self._count_got_past()
        self._update_mark(events)
        self._leash_phantom()
        if s.chase:
            self._chase_stakes(fought, events)
        self._health_last = p.health
        self._update_hold(keys, events)
        for need, n in s.needs:                     # each one done, said
            if done_before[need] < n and self.done[need] > done_before[need] and tut.SUCCESS_WORDS.get(need):
                events['say'] = events['say'] or tut.SUCCESS_WORDS[need]

        if p.on_ground:
            self._stood_at = p.world_x
        at = p.world_x - start
        # Hurt by what this section teaches: back before it, as a fall is
        hurt = None
        if p.health < health_before and p.last_hurt_by in s.send_back:
            hurt = 'spikes_tired' if p.last_hurt_by == 'spikes' and tired else p.last_hurt_by
        if p.health <= 0 or hurt is not None or self._pit:
            kind = self._fall_kind(p.world_x) if self._pit or p.last_hurt_by == 'pit' else hurt
            y = GROUND_Y if self._pit or p.last_hurt_by == 'pit' else p.y - p.height // 2
            self.failing = [kind, at, p.world_x, y, self.FAIL_FRAMES]
            self._fail_cooldown, self._flight = p.dash_cooldown, None
            self.holding = None
            events['tutorial'] = 'failed'
            return events
        if self.needs_met() and self.met_at is None:
            self.met_at = at
        if self.needs_met() and at >= min(s.length, max(tut.last_obstacle_end(self.section), self.met_at)
                                          + tut.CLEAR_AFTER_PX):
            return self._clear(events)
        if at >= s.length:                         # the end, with something not yet done
            missing = next(k for k, n in s.needs if self.done[k] < n)
            back = s.need_at.get(missing, tut.RESPAWN_AT)
            self.failing = ['missed', at, p.world_x, p.y - p.height // 2, 1]
            self._missed = (missing, back)
            events['tutorial'] = 'failed'
        return events

    def _jumped_something(self, took_off, landed):
        """Did a jump from *took_off* to *landed* get past the start of an obstacle or a pit?"""
        starts = [o.get_rect().left for o in self.world.obstacles if o.active]
        starts += [g0 for g0, _ in self.world.gaps]
        return any(took_off - 10 < x < landed for x in starts)

    def _perfect_dash(self):
        """Only the perfect dash it teaches: on a wind-up, the Phantom on the screen.  A run's
        also comes as it lunges close, and PERFECT DASH! went up on plain spike dashes, the
        Phantom off the screen."""
        e = self.enemy
        if e is None or not e.telegraph or e.world_x < self.camera.x:
            return False
        return super()._perfect_dash()

    def _exposed_perfect(self, events):
        """Not here: a dash near a jammed Phantom is a run's perfect dash, never taught, and it
        went off at the trap lesson's spikes."""
        return False

    def _run_out(self, dt, keys):
        """Past THE CHASE's line: the street runs on, nothing can hurt you any more, and the
        Phantom, reeling, drops away behind.  The clock was stopped at the line."""
        p, e = self.player, self.enemy
        p.invincible = max(p.invincible, 2)
        if e.active:
            e.stunned = max(e.stunned, 2)
        events = super().step(dt, keys)
        events['died'] = False
        events['tutorial'] = events['say'] = events['penalty'] = events['pushed'] = None
        return events

    def _wind_up(self, start):
        """The Phantom's scripted wind-ups: each from its piece's offset on, once a perfect dash
        can meet it -- the dash ready long enough, the Phantom on its feet, the blaster's turn
        (if it is ready, its line is up) taken.  One missed comes again."""
        p, e = self.player, self.enemy
        live = self._tell_live
        if live is not None and not e.telegraph:
            if not tut.COURSE[self.section].chase:
                live[0] = p.world_x                 # missed in a lesson: it comes again
            self._tell_live = None
        for trigger in self.world.triggers:
            if trigger[0] is not None and trigger[0] < start:
                trigger[0] = None                   # another section's: skipped past, not to fire here
        if not e.active or e.telegraph or e.stunned > 0 or e.jammed > 0:
            return
        if not (self._dash_ready() and p._since_ready >= self.TELL_READY_FRAMES):
            return
        if p.shot_ready and 0 < self.done['stun'] < self.required('stun'):
            return
        trigger = next((t for t in self.world.triggers if t[0] is not None and t[1] == 'tell' and p.world_x >= t[0]),
                       None)
        if trigger is None or not self._street_clear(p.world_x):
            return
        trigger[0], self._tell_live = None, trigger
        self.chase_tells += tut.COURSE[self.section].chase
        if self.chase_tells == 1 and tut.COURSE[self.section].chase:
            self.first_tell_at = self.frame
        # close enough that a dash on it is a perfect one: that is what it is for
        e.world_x = max(e.world_x, p.world_x - self.TELL_AT_PX)
        e.telegraph, e.telegraph_timer, e.tell_started = trigger[2], e.tell_frames, trigger[2]

    def _street_clear(self, x):
        """Nothing to jump, dash or hold back for within TELL_CLEAR_PX of *x*.  A wind-up beside
        spikes or a block made a PERFECT DASH! that could have been the spikes'."""
        near = [(o.get_rect().left, o.get_rect().right) for o in self.world.obstacles if o.active]
        near += list(self.world.gaps)
        near += [(g.zone()[0], g.x + g.BEAM_HALF) for g in self.world.lasers]
        return not any(a - self.TELL_CLEAR_PX < x < b + self.TELL_CLEAR_PX for a, b in near)

    def _update_mark(self, events):
        """The trap lesson's mark, once the trap has jammed the Phantom once: ahead on the street,
        moved on ahead if passed by, and gone once a trap lands on it."""
        s, p = tut.COURSE[self.section], self.player
        if 'aim' not in dict(s.needs):
            return
        if self.done['aim'] >= self.required('aim') or self.done['jam'] < 1:
            self.mark_x = None
            return
        if events['trap'] == 'landed' and self.trap is not None and self.mark_x is not None:
            if abs(self.trap.x - self.mark_x) <= self.MARK_PX:
                self.done['aim'] += 1
                self.mark_x = None
                return
        if events['trap'] in ('landed', 'lost'):
            self.trap_charge.refill()               # off the mark: another try
        if self.mark_x is None or p.world_x - self.mark_x > self.MARK_LOST_PX:
            self.mark_x = p.world_x + self.MARK_AHEAD_PX

    def _chase_stakes(self, fought, events):
        """THE CHASE's leash closes in on its own, opens up for a stun, a jam or a perfect dash,
        and closes for a pip lost -- which costs time on the clock as well."""
        e = self.enemy
        self.chase_leash -= tut.CHASE_CLOSE_PX_S / 60
        if fought:
            self.chase_leash += tut.CHASE_PUSH_PX
            events['pushed'] = True
            # seen to land: thrown back on the spot, in a puff -- the leash alone moved nothing
            e.knockback = max(e.knockback, tut.CHASE_KNOCK_PX)
            self.particles.emit(e.world_x, e.y - e.height // 2, 12, NEON_CYAN, speed=(2, 5), life=(10, 20), size=(2, 4))
        if e.knockback > 0 and e.stunned <= 0:
            e._knock()                              # a stun throws it on its own; a jam does not
        if self.player.health < self._health_last:
            self.chase_penalty_s += tut.CHASE_HIT_PENALTY_S
            events['penalty'] = tut.CHASE_HIT_PENALTY_S
            if self.player.last_hurt_by == 'phantom':
                self.chase_leash = max(self.chase_leash, tut.CHASE_CAUGHT_LEASH_PX)    # thrown back, as in a run
            else:
                self.chase_leash -= tut.CHASE_HIT_CLOSE_PX
        self.chase_leash = max(tut.CHASE_LEASH_MIN_PX, min(tut.CHASE_LEASH_MAX_PX, self.chase_leash))

    def _go_back(self):
        """Back to the checkpoint before what went wrong, with the hint for it."""
        kind, at, *_ = self.failing
        events = self._still()
        if kind == 'missed':
            need, back = self._missed
            # just before the beat that teaches it: no further back than a checkpoint in front of it
            self._enter(self.section, at=max(tut.checkpoint(self.section, back, self.LASER_ZONE_PX),
                                             back - tut.CHECKPOINT_BACK_PX))
            self.fell = ('missed', back + 400, need)
        else:
            self._enter(self.section, at=tut.checkpoint(self.section, at, self.LASER_ZONE_PX))
            if kind in tut.COURSE[self.section].hints:
                self.fell = (kind, at)
            if kind == 'spikes_tired':
                # still recharging, as the hint says: the hold it asks for refills it in time
                self.player.dash_cooldown = max(1, min(self._fail_cooldown, self.TIRED_RESPAWN_COOLDOWN))
        events['tutorial'] = 'respawn'
        return events

    def _clear(self, events):
        """Everything here done and behind you: on to the next section, or the end -- where
        THE CHASE's clock stops, and its threats with it."""
        s = tut.COURSE[self.section]
        if self.section + 1 >= len(tut.COURSE):
            self.finished = True
            if s.chase:
                self.chase_time = self.chase_clock()
                for threat in (self.cyber_gun, self.heli_bomber):
                    threat.active, threat.appear_time = False, float('inf')
                self.cyber_gun.projectiles.clear()
                self.heli_bomber.bombs.clear()
            events['tutorial'] = 'finished'
            return events
        self._enter(self.section + 1)
        events['tutorial'] = 'clear'
        events['say'] = tut.CLEAR_WORDS
        return events

    def finish_x(self):
        """Where the current section ends for a runner who has done it all: THE CHASE's line."""
        s = tut.COURSE[self.section]
        return tut.section_start(self.section) + min(s.length, tut.last_obstacle_end(self.section) + tut.CLEAR_AFTER_PX)

    def _fall_kind(self, fell_x):
        """'nojump' for a fall with no jump since the runner last stood, 'short' for one into the
        first pit ahead of where it stood, 'over' for one past it."""
        ahead = [g for g in self.world.gaps if g[1] > self._stood_at]
        if not ahead:
            return None
        if not self._took_off:
            return 'nojump'
        return 'short' if fell_x <= min(ahead)[1] else 'over'

    def _count_got_past(self):
        """Shots that went by and bombs that came down clear of you: what THREATS asks for."""
        p = self.player
        # Marked on the shot or bomb itself: kept as id()s, a new one given a freed one's id
        # was taken as counted already, and the section could not be passed.
        for proj in self.cyber_gun.projectiles:
            if not proj.get('counted') and proj['wx'] < p.world_x - 30:
                proj['counted'] = True
                self.done['dodge_shot'] += 1
        for bomb in self.heli_bomber.bombs:
            if bomb.exploded and not getattr(bomb, 'counted', False):
                bomb.counted = True
                clear = math.hypot(p.world_x - bomb.world_x, (p.y - p.height // 2) - bomb.y) - bomb.blast_radius
                if clear >= self.BOMB_CLEAR_PX:
                    self.done['dodge_bomb'] += 1

    def _hang_back_for_the_trap(self):
        p, e = self.player, self.enemy
        if not e.active or self.section >= len(tut.COURSE):
            return
        at = p.world_x - tut.section_start(self.section)
        for cue in tut.COURSE[self.section].cues:
            if cue.action == 'trap' and cue not in self._fired and cue.at - 400 <= at:
                e.world_x = min(e.world_x, max(p.world_x - self.PHANTOM_LEASH_PX,
                                               e.world_x - self.TRAP_DRIFT_PX))

    def _leash_phantom(self):
        p, e = self.player, self.enemy
        s = tut.COURSE[self.section]
        leash = (self.chase_leash if s.chase else
                 self.BLASTER_LESSON_LEASH_PX if s.key == 'phantom' else self.PHANTOM_LEASH_PX)
        if e.active and e.world_x < p.world_x - leash:
            e.world_x = p.world_x - leash


class Game:
    def __init__(self):
        self.state = STATE_BOOT_SCREEN
        self.sound = SoundManager()
        self.camera = Camera()
        self.particles = ParticleSystem()
        self.background = ParallaxBackground()
        self.font = get_font(36)
        self.font_sm = get_font(24)
        self.menu = MenuSystem(); self.pause_menu = MenuSystem()
        self._setup_menus()
        self.boot_screen = IntroScreen(self.menu)     # drawn from the menu's own city and title
        self._intro_music = False                     # the intro started the menu's music on its slam
        # Load persistent save data
        self.save_data = self._load_save()
        # Edited by hand?  It still loads whole; it is only marked, and stays marked.
        self.save_modified = (bool(self.save_data.get('modified'))
                              or saveguard.check(self.save_data) == 'edited')
        self.high_score = self.save_data.get('high_score', 0)
        if self.save_data and self.save_data.get('score_version', 1) < SCORE_VERSION:
            # Scored under old rules (+500 per coin held at death, or a combo that never broke):
            # no run under the current rules could fairly be held to it.  Kept on the Stats
            # screen, the higher of it and any older one, as both are old scoring.
            self.legacy_high_score = max(self.high_score, self.save_data.get('legacy_high_score', 0))
            self.high_score = 0
        else:
            self.legacy_high_score = self.save_data.get('legacy_high_score', 0)
        self.high_scores = self._load_bests()
        self.total_coins = self.save_data.get('total_coins', 0)
        self.characters_all = bool(self.save_data.get(unlocks.ALL, False))   # the developer panel's: the whole roster
        self.owned_abilities = self.save_data.get('abilities', {})
        self._migrate_trait_skins()
        # The moves this player had before every move came from the first run: a save from before
        # tips knows those, and the starter moves it is given now are news to it (the tips below)
        known_moves = [m for m in Player.MOVE_FLAGS if self.owned_abilities.get(m)]
        # Every move from the first run: written back once the rest of the save is read (below)
        moved_up = self._migrate_to_starter_levels()
        moved_up = self._retire_score_mult() or moved_up
        # What this run plays with: what you own, plus any consumable it spent.  A
        # consumable must never reach owned_abilities, or one run's pip would be kept.
        self.loadout = self.owned_abilities
        self.settings = {**DEFAULT_SETTINGS, **self.save_data.get('settings', {})}
        for gone in RETIRED_SETTINGS:
            self.settings.pop(gone, None)
        saved = self.save_data.get('settings', {})
        if isinstance(saved.get('controls_hint'), bool):
            # It was on/off, ON by default: ON is a default nobody chose, so it becomes AUTO
            self.settings['controls_hint'] = 'auto' if saved['controls_hint'] else 'off'
        # Adaptive left in 1.9.0.  Its saves, the mode or the switch it was before modes,
        # play on Rookie: _apply_settings puts any mode not in MODES there.
        self.settings.pop('adaptive_difficulty', None)
        if 'render_quality' not in saved:
            # One switch became three settings; off meant draw at 1x.
            self.settings['render_quality'] = 'balanced' if saved.get('full_resolution', True) else 'performance'
        self.settings.pop('full_resolution', None)
        if self.settings['render_quality'] not in QUALITY_SHARE:
            self.settings['render_quality'] = 'balanced'
        self.stats = {**DEFAULT_STATS, **self.save_data.get('stats', {})}
        self.input = InputState(self.save_data.get('bindings'), self.save_data.get('pad_bindings'))
        self.missions = missions.clean(self.save_data.get('missions'),
                                       {m: 1 for m in Player.MOVE_FLAGS if self.owned_abilities.get(m)})
        self.daily = dict(self.save_data.get('daily') or {})
        self.daily_history = dict(self.save_data.get('daily_history') or {})
        self.ranked = False             # a Daily Run is under way (or was the last run)
        self.challenge = None           # a friend challenge under way (challenges.Run), or None
        self.handoff = None             # 'versus': the window goes to local versus (main)
        self._friends_choice, self._friends_note = 'new', None
        tips = self.save_data.get('tips_done')
        if tips is None and self.save_data.get('stats', {}).get('runs', 0) > 0:
            # A save from before tips: this player already runs and jumps, and
            # knows every move they own.  Holdback is new to everyone.
            tips = ['jump'] + known_moves
        # Only the tips there are: a retired sprint tip made seven done of seven, and the
        # Holdback tip that took its place never showed.
        self.tips_done = set(tips or ()) & set(self.TIP_ORDER)
        self.tutorial = False           # the tutorial is running (its own sim stands in for the run's)
        self.tutorial_done = bool(self.save_data.get('tutorial_done', False))
        self.tutorial_paid = bool(self.save_data.get('tutorial_paid', False))     # its first-finish coins
        seen = self.save_data.get('hud_seen')       # the parts of the HUD that have mattered yet (HUD_PARTS)
        if seen is None:                            # a save from before: whoever has played knows them all
            seen = self.HUD_PARTS if self.stats.get('runs', 0) else self.HUD_AT_FIRST
        self.hud_seen = set(seen) & set(self.HUD_PARTS)
        best = self.save_data.get('tutorial_best')
        self.tutorial_best = float(best) if isinstance(best, (int, float)) and best > 0 else None
        self.tutorial_time = None       # THE CHASE's time this time through, None if it was skipped
        self.tutorial_paid_now = False  # ...and whether this finish paid the first-finish coins
        # A save from before this was kept has played runs, so it has seen the intro
        self.intro_seen = bool(self.save_data.get('intro_seen')
                               or self.save_data.get('stats', {}).get('runs', 0))
        # The first time through it is watched whole; from then on it can be skipped
        self.boot_screen.skippable = self.intro_seen
        # A crash report the player has not been asked to send yet: the menu asks, once
        crash.watch(self.crash_context)
        reports = crash.unseen(CRASH_DIR)
        self.crash_notice = None
        self._crash_report = max(reports) if reports else None       # the newest: what we ask for
        if reports:
            crash.mark_asked(CRASH_DIR, reports)
            self.crash_notice = (f"{len(reports)} crash report{'s' if len(reports) > 1 else ''} "
                                 f"saved in {paths.shown(CRASH_DIR)}")
        self._tip = None; self._tip_since = 0.0; self._holdback_frames = 0; self._holdback_why = None
        self._holdback_asked = set()
        self._rebinding = None; self._controls_message = ""
        self._pad_rebinding = None; self._controls_view = 'keyboard'
        self._reset_armed = False
        # How the window was actually opened at import, so applying the settings
        # that opened it does not close and re-open it for no change.
        self.sim = SimCore(self.particles, self.sound, self.camera, self.owned_abilities)
        if moved_up:
            self._save(bank_coins=False)        # at once: a save moved up is never moved up again
        self._apply_settings()
        self._shop_scroll = 0
        self._menu_enter_time = time.time()  # Track when menu was entered
        if self.state == STATE_MENU:
            self.sound.play_music('menu')
        self.reset_game()
        self.damage_flash = 0; self.level_up_flash = 0

    # Set when a save could not be written, and shown on every screen until one
    # can be: a run that earned nothing and said nothing about it is the worst way
    # for a full disk or a read-only folder to tell the player.
    save_error = None


    def _setup_menus(self):
        def row(i):
            return MenuSystem.column_row(i)

        def menu_row(i):
            """A row of the main menu's list, down the left column beside the city."""
            m = MenuSystem
            return pygame.Rect(m.MENU_LEFT, m.MENU_TOP + (m.MENU_ROW_H + m.MAIN_ROW_GAP) * i,
                               m.MENU_COL_W, m.MENU_ROW_H)

        # As Aman approved it (22 October) and asked for it (15 November): the Daily Run is in PLAY,
        # the missions and the feats are CHALLENGES, characters and skins the LOCKER, STATS is
        # PROFILE, and the guide is HOW TO PLAY in SETTINGS
        self.menu.add_button('play', 'PLAY', menu_row(0), self.open_modes)
        self.menu.add_button('friends', 'PLAY WITH FRIENDS', menu_row(1), self.open_friends)
        self.menu.add_button('challenges', 'CHALLENGES', menu_row(2), self.open_challenges)
        self.menu.add_button('locker', 'LOCKER', menu_row(3), self.open_locker)
        self.menu.add_button('shop', 'SHOP', menu_row(4), self.open_shop)
        self.menu.add_button('profile', 'PROFILE', menu_row(5), self.open_stats)
        self.menu.add_button('settings', 'SETTINGS', menu_row(6), lambda: self.open_settings(STATE_MENU))
        self.menu.add_button('exit', 'EXIT', menu_row(7), self.exit_game)
        self.pause_menu.add_button('resume', 'RESUME', row(0), self.resume_game)
        self.pause_menu.add_button('restart', 'RESTART', row(1), self.restart_game)
        self.pause_menu.add_button('moves', 'MOVE LIST', row(2), lambda: self.open_moves(STATE_PAUSED))
        self.pause_menu.add_button('settings', 'SETTINGS', row(3), lambda: self.open_settings(STATE_PAUSED))
        self.pause_menu.add_button('menu', 'MAIN MENU', row(4), self.to_menu)
        self.tutorial_pause_menu = MenuSystem()
        self.tutorial_pause_menu.add_button('resume', 'RESUME', row(0), self.resume_game)
        self.tutorial_pause_menu.add_button('restart', 'RESTART SECTION', row(1), self._tutorial_restart)
        self.tutorial_pause_menu.add_button('skip', 'SKIP SECTION', row(2), self._tutorial_skip)
        self.tutorial_pause_menu.add_button('leave', 'LEAVE TUTORIAL', row(3), lambda: self.leave_tutorial('menu'))
        self.tutorial_end_menu = MenuSystem()
        self.tutorial_end_menu.add_button('upgrade', f'SPEND {tut.FIRST_FINISH_COINS:,} IN THE SHOP', row(0),
                                          lambda: self.leave_tutorial('shop'))
        self.tutorial_end_menu.add_button('play', 'PLAY', row(1), lambda: self.leave_tutorial('modes'))
        self.tutorial_end_menu.add_button('again', 'RUN THE CHASE AGAIN', row(2), self._tutorial_again)
        self.tutorial_end_menu.add_button('shop', 'SHOP', row(3), lambda: self.leave_tutorial('shop'))
        self.tutorial_end_menu.add_button('menu', 'MAIN MENU', row(4), lambda: self.leave_tutorial('menu'))
        # Labels read "SOUND: ON" and so on; _apply_settings fills them in once
        # the save has been loaded.  Ten rows, so tighter than the main menu.
        def wide_row(i):
            # A dozen rows under the heading: tighter than the main menu's
            return MenuSystem.column_row(i, tight=True)

        self.settings_menu = MenuSystem()
        order = ('player_name', 'sound', 'music_volume', 'sfx_volume', 'flash_effects',
                 'controls_hint', 'sharp_scaling', 'render_quality')
        # the debug readouts are F3: for tuning, not playing
        for i, key in enumerate(order):
            if key == 'player_name':
                self.settings_menu.add_button(key, 'NAME', wide_row(i), self.start_naming)
            elif key in VOLUME_LABELS:
                self.settings_menu.add_button(key, VOLUME_LABELS[key], wide_row(i),
                                              lambda k=key: self.change_volume(k, 1, wrap=True),
                                              adjust=lambda step, k=key: self.change_volume(k, step))
            elif key in CHOICE_LABELS:
                self.settings_menu.add_button(key, CHOICE_LABELS[key], wide_row(i),
                                              lambda k=key: self.cycle_setting(k, 1),
                                              adjust=lambda step, k=key: self.cycle_setting(k, step))
            else:
                self.settings_menu.add_button(key, SETTING_LABELS[key], wide_row(i),
                                              lambda k=key: self.toggle_setting(k))
        rows = len(order)
        self.settings_menu.add_button('controls', 'CONTROLS', wide_row(rows), self.open_controls)
        self.settings_menu.add_button('guide', 'HOW TO PLAY', wide_row(rows + 1), lambda: self.open_guide(STATE_SETTINGS))
        self.settings_menu.add_button('reset', 'RESET PROGRESS', wide_row(rows + 2), self._press_reset)
        self.settings_menu.add_button('back', 'BACK', wide_row(rows + 3), self.close_settings)
        # The developer panel (F10, run from the code): menu rows first, then the run's own
        self.dev = {'god': False, 'speed': 1.0, 'spawn': 0}
        self.dev_menu = MenuSystem()
        for i, (key, label, press, adjust) in enumerate((
                ('coins', f'+{devmode.COINS:,} COINS', self._dev_coins, None),
                ('everything', 'EVERY UPGRADE', self._dev_everything, None),
                ('starter', 'NEW PLAYER LOADOUT', self._dev_starter, None),
                ('runs', 'RUNS PLAYED', lambda: self._dev_runs(1), self._dev_runs),
                ('god', 'GOD MODE', self._dev_god, None),
                ('speed', 'GAME SPEED', lambda: self._dev_speed(1), self._dev_speed),
                ('spawn', 'SPAWN', self._dev_spawn, self._dev_pick),
                ('refill', 'REFILL EVERYTHING', self._dev_refill, None),
                ('back', 'BACK', lambda: self.close_dev(), None))):
            self.dev_menu.add_button(key, label, wide_row(i), press, adjust=adjust)
        self.modes_menu = MenuSystem()          # a heading only: the cards are its own, BACK is in the key strip
        self.controls_menu = MenuSystem()
        for i, action in enumerate(ACTIONS):
            self.controls_menu.add_button(action, ACTION_LABELS[action], wide_row(i),
                                          lambda a=action: self.start_rebind(a))
        self.controls_menu.add_button('defaults', 'RESET TO DEFAULTS', wide_row(len(ACTIONS)),
                                      self.reset_bindings)
        self.controls_menu.add_button('controller', 'CONTROLLER', wide_row(len(ACTIONS) + 1),
                                      lambda: self.show_controls('controller'))
        self.controls_menu.add_button('back', 'BACK', wide_row(len(ACTIONS) + 2), self.close_controls)
        # The controller page: actions down the left, the pad drawn on the right
        def pad_row(i):
            return MenuSystem.column_row(i, tight=True)
        self.pad_menu = MenuSystem()
        for i, action in enumerate(ACTIONS):
            self.pad_menu.add_button(action, ACTION_LABELS[action], pad_row(i),
                                     lambda a=action: self.start_pad_rebind(a))
        self.pad_menu.add_button('defaults', 'RESET TO DEFAULTS', pad_row(len(ACTIONS)), self.reset_pad_bindings)
        self.pad_menu.add_button('keyboard', 'KEYBOARD', pad_row(len(ACTIONS) + 1),
                                 lambda: self.show_controls('keyboard'))
        self.pad_menu.add_button('back', 'BACK', pad_row(len(ACTIONS) + 2), self.close_controls)
        self.stats_menu = MenuSystem()          # a heading only: BACK is in the key strip
        for menu in (self.pause_menu, self.tutorial_pause_menu, self.tutorial_end_menu,
                     self.settings_menu, self.controls_menu, self.pad_menu, self.modes_menu,
                     self.stats_menu, self.dev_menu):
            menu.column = True

    # ---- simulation proxies ----------------------------------------------
    # SimCore owns the world now.  These keep the ~180 existing self.player /
    # self.world / self.enemy references in the UI and rendering code working.
    player = _sim_proxy('player')
    world = _sim_proxy('world')
    enemy = _sim_proxy('enemy')
    cyber_gun = _sim_proxy('cyber_gun')
    heli_bomber = _sim_proxy('heli_bomber')
    game_time = _sim_proxy('game_time')
    difficulty = _sim_proxy('difficulty')
    score = _sim_proxy('score')
    world_ready = _sim_proxy('world_ready')

    def reset_game(self):
        self.sim.reset_world_state()
        self.continues_used = 0
        # Revive tokens: one from each Revival Potion level, and no other way
        self.revives = self.loadout.get('revival_potion', 0) if self.revive_allowed() else 0
        # This run, as the missions read it
        self.run_stats = {'distance': 0, 'coins': 0, 'combo': 0, 'stuns': 0, 'perfect': 0, 'district': 1,
                          'ambush_clean': 0, 'hunter_distance': 0, 'daily': 0,
                          'pads': 0, 'vent_s': 0, 'powerups': 0, 'smashes': 0}
        self._run_ranks = []
        # For the run history: what hit you and how often, and what you earned on the
        # way.  Missions read run_stats by key, so the extra entries here are ignored by
        # everything that does not ask for them.
        self._run_hits = {}             # cause -> times it took a pip
        self._ambush_watch = None       # (catches when it began, game time) while an ambush is on
        self._mission_news = []         # [(text, colour, game time)] shown over the run
        self._news_badges = {}          # a line of that news -> the badge it is shown as, if one
        self._mission_medals = []       # the badges that have flown to the corner this run
        self._run_completed = []        # missions finished this run, for the result screen
        self._new_feats = []       # the feats (unlocks) this run finished, for the result screen
        self._stats_at_start = dict(getattr(self, 'stats', DEFAULT_STATS))    # ...found against these
        self._ghost_trace = []          # [x, y] every GHOST_EVERY frames, for a Daily Run's ghost
        self._hitstop = 0               # frames the world holds still: something just landed
        self._runin = 0                 # frames left of the drop-in that opens a run from the menu
        self._dying = 0                 # frames left of the death moment
        self._death_word = ""
        self._death_line = ""           # what ended the run, for the result card...
        self._death_cause = None        # ...and the cause, for its badge beside that line
        self.continue_timer = 0
        self._countdown_start = 0.0  # time.time() when countdown began
        self._countdown_duration = 3.0  # seconds
        self._countdown_last_beep = -1  # Track which beep we last played
        self._heartbeat_at = -99.0      # the first beat in range lands at once
        self.reading = PlayReading()    # what the Hunter read, for the result card
        self._district_card = None      # (number, District, game time it came up)
        self._perfect_at = -99.0        # when the last perfect dash landed
        self._adrenaline_at = -99.0     # when the last catch set off an Adrenaline Rush
        self._setpiece_banner = None    # (phase, kind, game time) of the last set piece news
        self._banner_now = None         # which banner owns the middle of the screen
        self._banner_held = {}          # name -> seconds it has been waiting for the slot
        self._mouse_aim = False         # the mouse has moved this run: it aims the trap
        self._jam_word = None           # ('phantom' or 'echo', game time) of the last trap sprung
        self._return_at = None          # game time the Phantom came back on the screen from out of sight
        self._resist_at = None          # game time a stun on it was last RESISTED
        self._payout = None             # (coins, game time) of the last exposed perfect dash

    def _init_world(self):
        self.sim.init_world()
        self.sim.god = self.dev['god']
        self.sim.player.character = self.settings.get('character', 'droid')   # the body is a setting, not the sim's

    # ---- the drop-in ---------------------------------------------------------------------
    # Choosing a mode used to cut straight to a running game, which read as the menu
    # vanishing rather than as a run beginning.  So a run started from the menu opens
    # the way Jetpack Joyride's does: the world holds still, the droid comes down out
    # of the sky onto the street with its thrusters lit, lands hard, and only then
    # does the chase start moving.  The world is frozen for all of it -- no distance
    # counts, nothing can reach you, and the hitbox never leaves the spot the run
    # starts from; only the drawing travels.  A retry skips it on purpose: getting
    # straight back in is the loop a runner lives on.
    RUNIN_FRAMES = 84               # 1.4s in all
    RUNIN_FALL = 50                 # ...of which this much is the drop
    RUNIN_PHANTOM = 62              # ...and the Phantom tears in behind you here, after you land
    # The order is the point.  With the Phantom already standing there you saw the
    # threat before you saw yourself, and CHASE! -- timed on game time, which does
    # not move while the world is held -- sat over the whole drop.  Now: you arrive,
    # it arrives, and the word lands as the world starts.
    RUNIN_FROM = (-230.0, -560.0)   # where it starts, relative to where it lands: above and behind

    def _phantom_hidden(self):
        """Still dropping in, and it has not come for you yet."""
        return self._runin > 0 and self.RUNIN_FRAMES - self._runin < self.RUNIN_PHANTOM

    def _runin_offset(self):
        """How far the drawn droid still is from the spot the run starts from."""
        into = self.RUNIN_FRAMES - self._runin
        if self._runin <= 0 or into >= self.RUNIN_FALL:
            return 0.0, 0.0
        k = into / self.RUNIN_FALL
        # Falling, so it accelerates down (k squared) while it drifts forward evenly
        return self.RUNIN_FROM[0] * (1 - k), self.RUNIN_FROM[1] * (1 - k * k)

    def _step_runin(self):
        """One frame of the drop-in: the world stays put, the droid and its effects do not."""
        self._runin -= 1
        into = self.RUNIN_FRAMES - self._runin
        p = self.player
        if into < self.RUNIN_FALL:
            dx, dy = self._runin_offset()
            self.particles.emit_trail(p.world_x + dx, p.y + dy - 8, NEON_CYAN, 2, 4)
            if into % 3 == 0:
                self.particles.emit_trail(p.world_x + dx - 10, p.y + dy - 30, (120, 240, 255), 1, 3)
        elif into == self.RUNIN_FALL:
            # Touchdown: weight arriving, not a sprite appearing
            p.land_squash = 8
            self.particles.emit(p.world_x, p.y - 4, 26, (150, 225, 255), speed=(2, 7), life=(14, 30),
                                size=(2, 5), gravity=0.25, angles=(190, 350))
            self.particles.emit(p.world_x, p.y - 2, 10, NEON_CYAN, speed=(4, 9), life=(8, 16),
                                size=(2, 3), gravity=0.0, angles=(170, 190))
            self.sound.play('land')
        elif p.land_squash > 0:
            p.land_squash -= 1
        if into == self.RUNIN_PHANTOM and self.enemy is not None:
            e = self.enemy
            cy = e.y - e.height / 2
            self.particles.emit(e.world_x, cy, 34, NEON_RED, speed=(2, 8), life=(12, 26),
                                size=(2, 6), gravity=0.0)
            self.particles.emit(e.world_x, cy, 14, (255, 150, 170), speed=(1, 3), life=(18, 34),
                                size=(3, 7), gravity=-0.05)
            self.sound.play('phantom_tell')
        self.particles.update()
        if self._runin == 0:
            self.sound.play('beep_go')      # and now it is yours

    def start_game(self, ranked=None, intro=False, challenge=None):
        """Straight into a new run: the same kind as the last unless *ranked* or *challenge* says.

        Retrying is the loop a runner lives on, so a new run has no countdown: the
        Phantom's grace period already makes its first seconds safe.  A short
        CHASE! cue plays over the running game instead.
        """
        if ranked is not None:
            self.ranked = ranked
            self.challenge = None               # a mode or the Daily Run chosen: not a challenge
        if challenge is not None:
            self.ranked, self.challenge = False, challenge
        spent = ()
        if self._rules_run():
            # Ranked rules: today's level (or the challenge's), the same moves for everyone, the
            # scripted Phantom, no score upgrades, one life
            seed = self.challenge.seed if self.challenge is not None else daily_seed()
            self.sim.world_seed = seed
            self.loadout = dict(challenges.CHALLENGE_LOADOUT if self.challenge is not None else DAILY_LOADOUT)
            self.sim.owned_abilities = self.loadout
            self.sim.controller_factory = None
            self.sim.runs_played = None             # the same Phantom for everyone: no newcomer ease
            self.sim.play_level = 'normal'          # ...and the same difficulty
            random.seed(seed)
        else:
            self.sim.world_seed = None
            self.loadout, spent = self._spend_consumables()
            self.sim.owned_abilities = {**self.loadout, **SUPER_LOADOUT}     # ...and the Reversal
            # A newcomer's Rookie eases off over their first runs (the Hunter never does: SimCore)
            self.sim.runs_played = int(self.stats.get('runs', 0) or 0)
            level = self.settings.get('difficulty', 'normal')
            self.sim.play_level = level if level in DIFFICULTIES else 'normal'
            self._apply_settings()
        self.sim.blaster_skin = self.blaster_skin()     # looks only: in every mode
        self.reset_game(); self._init_world()
        if self.challenge is not None:
            self.challenge.race(SimCore, Camera(), VERSION)     # its ghost, on a sim of its own
        self.player.rank_bonus = 0.0 if self._rules_run() else missions.score_bonus(self.missions['rank'])
        self.player.rank_at_start = self.missions['rank']     # the card names it: a run can rank up
        for item in spent:
            self._mission_news.append((self.shelf_note(*item), NEON_GREEN, self.game_time))
        if getattr(self, 'ranked', False):
            self._district_card = ('daily', None, 0.0)
        self._tip = None; self._holdback_frames = 0; self._holdback_why = None
        self._holdback_asked = set()     # what the Holdback tip has asked about this run
        self.state = STATE_PLAYING
        if intro:
            self._runin = self.RUNIN_FRAMES     # beep_go waits for the landing
        else:
            self.sound.play('beep_go')
        self.sound.play_music('game')

    # ---- the tutorial ----------------------------------------------------------------
    # A safe, hand-built course (phantom_chase/tutorial.py).  It runs on a
    # TutorialSim that stands in for the run's sim while it lasts, and goes through its own
    # update, which leaves out everything a run writes: tips, moves, revives, missions,
    # stats and the run history.  All it ever saves is that you finished it.

    def start_tutorial(self):
        if not self.tutorial:
            self._run_sim = self.sim
        self.sim = TutorialSim(self.particles, self.sound, self.camera, skin=self.owned_abilities.get('skin'))
        self.sim.blaster_skin = self.blaster_skin()
        self.tutorial = True
        self.ranked = False             # a Daily Run before it left its ghost and "vs best" on
        self.loadout = dict(tut.LOADOUT)
        self.reset_game(); self._init_world()
        self.revives = 0
        self._tip = None
        self._prompt_shown, self._prompt_since = None, 0.0
        self._tutorial_card = (0, 'start', self.game_time)
        self.tutorial_time, self.tutorial_paid_now, self._tutorial_best_before = None, False, None
        self._tut_say, self._escape_frames = None, None
        self._tut_keys, self._tracker_pop, self._pushed_at = ActionKeys(()), None, -99.0
        self.state = STATE_PLAYING
        self._runin = self.RUNIN_FRAMES
        self.sound.play_music('game')

    TUTORIAL_CARD_S = 1.4
    ESCAPE_FRAMES = 100         # THE CHASE won: ESCAPED! held this long before the end card
    SAY_S = 1.0                 # a success or CHECKPOINT over the runner...
    SAY_PX = 44                 # ...this big, outlined, read at speed over the skyline...
    SAY_POP_S = 0.15            # ...popping in from larger over this long
    POP_S = 0.5                 # a tracker dot just filled rings out this long
    CHASE_GAP_SCALE = 0.3       # THE CHASE's bar: the Phantom's dot this far behind yours per px of street
    CHASE_NEAR_PX = 140         # ...reddening as it comes nearer than this
    PUSHED_S = 0.8              # ...and ringing out this long when it is pushed back
    WAIT_PULSE_HZ = 1.4         # the waiting keycap breathes this often: under HUD_MAX_FLASH_HZ
    LETTERBOX_PX = 30           # the bars the world's wait slides in: framing, not a dim
    SPOTLIGHT_WORDS: ClassVar[dict] = {'dash_gauge': "YOUR DASH BAR", 'bt_gauge': "BREAKTHROUGH BAR",
                                       'slot_0': "YOUR TRAP"}
    MEDAL_RGB: ClassVar[dict] = {'GOLD': (255, 205, 60), 'SILVER': (205, 215, 235), 'BRONZE': (215, 140, 80)}

    def _tutorial_restart(self):
        self.sim.restart_section()
        self._tutorial_card = (self.sim.section, 'start', self.game_time)
        self.resume_game()

    def _tutorial_skip(self):
        self.sim.skip_section()
        if self.sim.finished:
            self._finish_tutorial()
            return
        self._tutorial_card = (self.sim.section, 'start', self.game_time)
        self.resume_game()

    def _tutorial_again(self):
        """THE CHASE once more, from its start, for a better time."""
        self.sim.finished = False
        self.sim._enter(len(tut.COURSE) - 1)
        self.tutorial_time, self.tutorial_paid_now, self._escape_frames = None, False, None
        self._tutorial_card = (self.sim.section, 'start', self.game_time)
        self.sound.play_music('game')
        self.resume_game()

    def _finish_tutorial(self):
        """Done: saved as done, THE CHASE's time kept if it is the best, and the first time it
        is run to the end, the coins for a first upgrade (tut.FIRST_FINISH_COINS)."""
        self.tutorial_done = True
        self.hud_seen |= set(self.HUD_TAUGHT)
        self.tutorial_time = self.sim.chase_time
        self._tutorial_best_before = self.tutorial_best
        if self.tutorial_time is not None:
            if self.tutorial_best is None or self.tutorial_time < self.tutorial_best:
                self.tutorial_best = round(self.tutorial_time, 2)
            if not self.tutorial_paid:
                self.tutorial_paid = self.tutorial_paid_now = True
                self.total_coins += tut.FIRST_FINISH_COINS
        self._arrange_tutorial_end()
        self._save(bank_coins=False)
        self._end_since = pygame.time.get_ticks()
        self.state = STATE_TUTORIAL_END
        self.sound.play('level_up')

    def _arrange_tutorial_end(self):
        """The end card's rows: spending the first upgrade's coins first when they were just paid,
        in place of SHOP; PLAY, the chase again and the menu after."""
        menu, paid = self.tutorial_end_menu, self.tutorial_paid_now
        order = (['upgrade'] if paid else []) + ['play', 'again'] + ([] if paid else ['shop']) + ['menu']
        for key, row in menu.buttons.items():
            row['hidden'] = key not in order
            if key in order:
                row['rect'] = MenuSystem.column_row(order.index(key))
        menu.reset_hover()
        menu.selected = order[0]                    # the way on, lit: ENTER takes it

    def _tutorial_card_up(self):
        """Is the card naming this section up?"""
        i, _, since = getattr(self, '_tutorial_card', (None, None, 0.0))
        return i == self.sim.section and self.game_time - since < self.TUTORIAL_CARD_S

    def _draw_tutorial_card(self):
        """The section's number and name as you reach it; TRY THAT AGAIN when you are sent back."""
        if self._banner_now != 'tutorial' or self.sim.frozen is not None:
            return
        i, kind, since = self._tutorial_card
        age = self.game_time - since
        fade = min(1.0, age / 0.3, (self.TUTORIAL_CARD_S - age) / 0.5)
        alpha = int(255 * max(0.0, fade)) // 16 * 16
        if alpha <= 0 or i >= len(tut.COURSE):
            return
        y = int(HEIGHT * 0.2)
        lines = [(f"{i + 1} / {len(tut.COURSE)}", 30, (200, 200, 220), 0),
                 (tut.COURSE[i].title, 64, NEON_CYAN, 30)]
        for text, size, colour, dy in lines:
            surf = text_surface(text, size, colour, alpha)
            gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, y + dy))

    @staticmethod
    def _seconds(t):
        return f"{t:.1f} s"

    def _tutorial_result_lines(self):
        """(words, size, colour) for the end card: THE CHASE's medal and time, the best, the coins."""
        lines = []
        t = self.tutorial_time
        if t is not None:
            medal = tut.medal(t)
            lines.append((f"{medal + '  ' if medal else ''}{self._seconds(t)}", 56,
                          self.MEDAL_RGB.get(medal, WHITE)))
            before = self._tutorial_best_before
            if before is not None:
                lines.append(("NEW BEST" if t < before else f"BEST {self._seconds(before)}", 28,
                              NEON_GREEN if t < before else (190, 195, 215)))
            nxt = ([(name, par) for name, par in tut.CHASE_PAR if t > par] or [None])[-1]     # the one up
            if nxt is not None:
                lines.append((f"{nxt[0]} IS UNDER {self._seconds(nxt[1])}", 24, (190, 195, 215)))
        if self.tutorial_paid_now:
            shown = int(tut.FIRST_FINISH_COINS * min(1.0, (pygame.time.get_ticks() - getattr(self, '_end_since', 0)) / 900))
            lines.append((f"+{shown:,} COINS", 40, NEON_YELLOW))
        return lines

    def _draw_tutorial_end(self):
        self._draw_paused_world()                   # held back as the pause holds the run
        menu = self.tutorial_end_menu
        menu.draw(screen, "TUTORIAL COMPLETE", caption="YOU'RE READY TO RUN", keys=self.overlay_keys(STATE_TUTORIAL_END))
        rows = [b['rect'] for b in menu.buttons.values() if not b.get('hidden')]
        y = max(r.bottom for r in rows) + 30
        for text, size, colour in self._tutorial_result_lines():
            surf = text_surface(text, size, colour)
            gfx.blit(screen, surf, (MenuSystem.MENU_LEFT, y))
            y += surf.get_height() + 8

    def _pause_menu_now(self):
        return self.tutorial_pause_menu if self.tutorial else self.pause_menu

    def leave_tutorial(self, to='menu'):
        """Back to the run's own sim, then to the main menu, the mode screen or the shop."""
        if self.tutorial:
            self.sim, self.tutorial = self._run_sim, False
            self.loadout = self.owned_abilities
            self.camera.x = 0
        if to == 'menu':
            self.to_menu()
            return
        self.sound.play_music('menu')
        (self.open_modes if to == 'modes' else self.open_shop)()

    def _update_tutorial(self, dt):
        if self._escape_frames is not None:         # THE CHASE won: a moment of it, then the end card
            self._escape_frames += 1
            self.sim.step(dt, ActionKeys(()))
            if self._escape_frames >= self.ESCAPE_FRAMES:
                self._finish_tutorial()
            return
        keys = self._take_latched(self.input.game_keys(pygame.key.get_pressed()))
        self._tut_keys = keys
        health_before, stuns_before = self.player.health, self.enemy.stun_count
        smashes_before = self.sim.bulkheads_broken
        section_before = self.sim.section
        self.sim.trap_aim = self._trap_aim_input()      # as a run's: or every trap is the plain drop
        events = self.sim.step(dt, keys)
        self._heartbeat()
        self._update_tension()
        news = events['tutorial']
        if news == 'wait':
            self.sound.play('beep_high')            # the world stops: heard as well as seen
            self._tut_say = None                    # what was just said is over: this is about what is next
            i, kind, _ = self._tutorial_card        # ...and the card has had its say: hidden for the
            self._tutorial_card = (i, kind, self.game_time - self.TUTORIAL_CARD_S)   # wait, it came back after
        elif news == 'failed':
            self.sound.play('damage')
            self._tut_say = None                    # nothing said before it stays up over the cross
        elif news == 'respawn':
            self._tut_say = ("CHECKPOINT", self.game_time, NEON_CYAN)
        elif news == 'clear':
            self.sound.play('level_up')
        if self.sim.section != section_before:
            # a new section, named by its card: nothing from the last one stays up over it
            self._tutorial_card = (self.sim.section, 'start', self.game_time)
            self._tut_say, self._tracker_pop, self._perfect_at = None, None, -99.0
        if news != 'clear':
            self._tutorial_said(events)
        shown = self.sim.prompt()
        if shown != self._prompt_shown:
            self._prompt_shown, self._prompt_since = shown, self.game_time
        if 0 < self.player.health < health_before:
            self.damage_flash = 12
            self._hitstop = max(self._hitstop, HITSTOP_HURT)
        if self.enemy.stun_count > stuns_before:
            self._hitstop = max(self._hitstop, HITSTOP_STUN)
        if self.sim.bulkheads_broken > smashes_before:
            self._hitstop = max(self._hitstop, HITSTOP_SMASH)
        if events['perfect']:
            self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
            self._perfect_at = self.game_time
        if events['adrenaline']:
            self._adrenaline_at = self.game_time
        if news == 'finished':
            if self.sim.chase_time is not None:     # run to the end: ESCAPED!, held a moment
                self._escape_frames = 0
                self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
                self.sound.play('level_up')
            else:
                self._finish_tutorial()
        if self.damage_flash > 0: self.damage_flash -= 1
        if self.level_up_flash > 0: self.level_up_flash -= 1

    def _tutorial_said(self, events):
        """What was just done, over the runner: in green, with a burst on the runner and the
        tracker's dot ringing out as it fills -- or, in THE CHASE, a pip's cost on the clock in red."""
        p = self.player
        if events.get('penalty'):
            self._tut_say = (f"+{events['penalty']:.1f} s", self.game_time, NEON_RED)
            return
        if events.get('pushed'):
            self._pushed_at = self.game_time        # shown on THE CHASE's bar, where the gap is
        if not events.get('say'):
            return
        hold, throw = self._trap_keys()
        mistake = events['say'] == TutorialSim.THREW_WORDS        # what it did, said: not praise
        self._tut_say = (events['say'].format(hold=hold, throw=throw), self.game_time,
                         NEON_ORANGE if mistake else NEON_GREEN)
        if mistake:
            return
        self.sound.play('powerup')
        self.particles.emit(p.world_x, p.y - p.height // 2, 14, NEON_GREEN, speed=(2, 6), life=(12, 24),
                            size=(2, 5), gravity=0.1)
        filled = [(name, done) for name, done, of in self.sim.tracker() if done]
        self._tracker_pop = (*filled[-1], self.game_time) if filled else None

    # What a shelf item gives, per unit of the loadout key it adds to
    SHELF_UNITS: ClassVar[dict] = {'armor_level': ('PIP', ARMOR_PIPS_PER_LEVEL),
                                   'revival_potion': ('REVIVE', 1)}

    @classmethod
    def shelf_note(cls, name, slot, amount):
        """The line a run opens with for something taken off the shelf: what it gives.

        It said "SPARE PIP SPENT", in the warning colour -- which reads as a loss, about
        something bought to help.
        """
        unit, per = cls.SHELF_UNITS[slot]
        n = amount * per
        return f"{name.upper()}: +{n} {unit}{'S' if n != 1 else ''} THIS RUN"

    def stock(self, key):
        """How many of a consumable are on the shelf, waiting for a run."""
        return int(dict(self.owned_abilities.get('consumables') or {}).get(key, 0))

    def _spend_consumables(self):
        """(the loadout this run plays with, (name, loadout key, amount) for each one it spent).

        One of each kind in stock goes into this run, and the stock it came out
        of is written down before the run rather than after, so a run that ends
        in a crash cannot hand the same pip back.
        """
        loadout, spent = dict(self.owned_abilities), []
        held = dict(loadout.get('consumables') or {})
        for key, name, _, _, (slot, amount) in CONSUMABLES:
            if held.get(key, 0) < 1:
                continue
            held[key] -= 1
            loadout[slot] = loadout.get(slot, 0) + amount
            spent.append((name, slot, amount))
        if spent:
            self.owned_abilities['consumables'] = {k: v for k, v in held.items() if v > 0}
            loadout.pop('consumables', None)
            self._save(bank_coins=False)
        return loadout, spent

    def _migrate_trait_skins(self):
        """Overclock, Featherweight and Ironclad were skins, and then perks.

        Whoever bought one keeps it on the perk record, and whoever was wearing one keeps
        it as the perk equipped -- the look goes back to the default, since it was never a
        skin of its own to keep.  The perks are out of the game for now (RETIRED_PERKS), so
        the record is kept and read by nothing: no refund, and nothing lost if they return.
        """
        owned = self.owned_abilities
        perks = set(RETIRED_PERKS)
        skins = list(owned.get('owned_skins') or [])
        moved = [k for k in skins if k in perks]
        if moved:
            owned['owned_skins'] = [k for k in skins if k not in perks]
            owned['owned_perks'] = list(owned.get('owned_perks') or []) + [k for k in moved
                                                                          if k not in (owned.get('owned_perks') or [])]
        if owned.get('skin') in perks:
            owned['perk'] = owned.pop('skin')

    LEGACY_MOVE_PRICES: ClassVar[dict] = {'shoot': 30, 'dash': 100, 'double_jump': 150}   # level 1, when moves were bought
    # The lines that gained a weaker level 1 when every move came from the first run: a level
    # owned before is one up now (the boots kept their numbering: their level 1 is unchanged)
    STARTER_SHIFTED: ClassVar[tuple] = ('dash', 'shoot', 'trap')

    def _migrate_to_starter_levels(self):
        """Give the save every move at least at its starter level, and move an older save's levels
        up to the numbering with a starter level 1.  True if anything changed.

        A save from when moves were bought is refunded what level 1 cost, first, as it always
        was.  A save from before LOADOUT_VERSION has each dash, blaster and trap level it owns
        moved up by one -- what was level 1 is level 2 now -- and a move it never had starts at 1.
        The version is written with the save, so a save is moved up once, however often it loads.
        """
        owned, data = self.owned_abilities, self.save_data
        changed = False
        if data and not data.get('moves_earned'):
            for move, price in self.LEGACY_MOVE_PRICES.items():
                if int(owned.get(move, 0) or 0) >= 1:
                    self.total_coins += price
            changed = True
        old = bool(data) and int(data.get('loadout_version', 1) or 1) < LOADOUT_VERSION
        tops = {key: len(levels) for key, _n, _c, levels in SHOP_ITEMS}
        for move in STARTER_LOADOUT:
            level = int(owned.get(move, 0) or 0)      # a save from before levels stored True: 1
            if old and level >= 1 and move in self.STARTER_SHIFTED:
                level = min(level + 1, tops[move])
            level = max(STARTER_LOADOUT[move], level)
            if owned.get(move) != level:
                owned[move] = level
                changed = True
        return bool(data) and (changed or old)

    def _retire_score_mult(self):
        """Refund a save the Score Multiplier it bought, and halve the bests it doubled.  True if
        the save owned it.

        It pays what was paid: SCORE_MULT_OLD_PRICE if a run in the history had it before
        SCORE_MULT_REPRICED_AT, otherwise SCORE_MULT_REFUND.  The key goes from the abilities as the
        coins arrive, and the two are written together (Game.__init__), so it pays once.

        A best on a level is halved, to within a point of what its run scored without the
        doubling, unless the history shows it set by a run without the multiplier; the best as it
        stood is kept as the OLD SCORING best on PROFILE.  SCORE_VERSION is not raised: that would
        wipe every player's bests, and a run without the multiplier scores as it always did.
        """
        if 'score_mult' not in self.owned_abilities:
            return False
        if not self.owned_abilities.pop('score_mult'):
            return True                         # a False left by an old save: nothing was paid
        runs = history.read(RUNS_FILE)
        repriced = datetime.datetime.fromisoformat(SCORE_MULT_REPRICED_AT)
        early = False
        for r in runs:
            try:
                if (r.get('abilities') or {}).get('score_mult') and datetime.datetime.fromisoformat(r['at']) < repriced:
                    early = True
                    break
            except (AttributeError, KeyError, TypeError, ValueError):
                continue                        # an unreadable time says nothing: the dearer price
        self.total_coins += SCORE_MULT_OLD_PRICE if early else SCORE_MULT_REFUND
        for level, best in self.high_scores.items():
            setter = next((r for r in reversed(runs) if r.get('score') == best
                           and r.get('level', 'normal') == level), None)
            if best and (setter is None or (setter.get('abilities') or {}).get('score_mult')):
                self.legacy_high_score = max(self.legacy_high_score, best)
                self.high_scores[level] = best // 2
        self.high_score = max(self.high_scores.values())
        return True

    # ---- the trap: what the shell reads for it and says about it ---------------------------

    def _trap_aim_input(self):
        """The trap's aim this frame, as phantom_chase/trap.py takes one: the right stick on a pad,
        the mouse once it has moved this run, otherwise nothing (the default lob)."""
        p = self.player
        if p is None or not p.can_trap:
            return None
        if getattr(self, 'challenge', None) is not None:
            return None                 # a challenge's code holds keys, not aim: its ghost lobs the same
        if self.input.last_device == 'pad' and any(True for _ in self.input.pads()):
            stick = self.input.aim_stick()
            return None if stick is None else ('stick', *stick)
        if not getattr(self, '_mouse_aim', False):
            return None
        mx, my = mouse_pos()
        ox, oy = self.sim.trap_origin()
        return ('point', mx + self.camera.x - ox, my - oy)

    RETURN_FLASH_W = 56             # px of the left edge that flashes red as the Phantom comes back
    RESIST_WORD_S = 0.9

    def _return_news(self, events):
        """The Phantom back on the screen from out of sight: the left edge flashes red and the tell
        sounds, so it reads as the hunter closing in and not a teleport.  A stun it RESISTED is said
        over it."""
        if events.get('returning'):
            self._return_at = self.game_time
            self.sound.play('phantom_tell')
        if events.get('resisted'):
            self._resist_at = self.game_time

    def _draw_return_flash(self):
        """A red flare up the screen's left edge, fading over PHANTOM_RETURN_FLASH_FRAMES.  Only the
        edge: nothing else on the screen is touched, and the background is never dimmed."""
        at = getattr(self, '_return_at', None)
        if at is None or self.state != STATE_PLAYING:
            return
        age = self.game_time - at
        life = PHANTOM_RETURN_FLASH_FRAMES / 60
        if not 0 <= age < life:
            return
        fade = 1.0 - age / life
        strips = 7
        w = self.RETURN_FLASH_W // strips
        for i in range(strips):
            a = int(200 * fade * (1 - i / strips)) // 8 * 8
            if a > 0:
                gfx.blit(screen, alpha_rect(w, HEIGHT, (255, 40, 60, a)), (i * w, 0))
        gfx.rect(screen, (255, 120, 130), (0, 0, 3, HEIGHT))

    def _draw_resisted(self):
        """RESISTED over the Phantom, rising and fading, when a stun on it was cut short."""
        at = getattr(self, '_resist_at', None)
        e = self.enemy
        if at is None or e is None or not self.world_ready or self.state != STATE_PLAYING:
            return
        age = self.game_time - at
        if not 0 <= age < self.RESIST_WORD_S:
            return
        x, top = int(e.world_x - self.camera.get_x()), int(e.y - e.height)
        if not -40 <= x <= WIDTH + 40:
            return
        alpha = max(16, int(255 * min(1.0, (self.RESIST_WORD_S - age) / 0.3)) // 16 * 16)
        self._stamp('resisted', "RESISTED", 30, age, alpha, x, top - 14 - int(age * 26))

    def _trap_news(self, events):
        """What the step said about the trap: thrown retires its tip, sprung puts JAMMED! over the
        Phantom (with a stun's hitstop), and an exposed perfect dash shows its payout."""
        if events['trap'] == 'thrown':
            self._retire_tip('trap')
        if events['jammed']:
            self._jam_word = (events['jammed'], self.game_time)
            self._hitstop = max(self._hitstop, HITSTOP_STUN)
        if events['trap_payout']:
            self._payout = (events['trap_payout'], self.game_time)

    def _super_news(self, events):
        """What the step said about the Reversal: started, it retires its tip; each strike, the
        banishing and an escape are said over the runner, and the hits land with a hitstop."""
        said = None
        if events['super'] == 'reversal':
            self._retire_tip('reversal')
            self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
            said = "REVERSAL!  HUNT IT"
        if events['strike']:
            n = events['strike']
            self._retire_tip('hunt')
            self._hitstop = max(self._hitstop, HITSTOP_STUN)
            said = f"STRIKE {n}!  +{REVERSAL_STRIKE_COINS[min(n, len(REVERSAL_STRIKE_COINS)) - 1]}"
        if events['super'] == 'banished':
            self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
            said = f"BANISHED!  +{REVERSAL_STRIKE_COINS[-1]}  KIT READY"
        elif events['super'] == 'escaped':
            said = "IT SLIPS AWAY"
        if said:
            self._super_word = (said, self.game_time)

    def _crossfire_news(self, events):
        """A Cyber Gun shot or a bomb landed on the Phantom, a spike bed sprang on it, or its catch
        went off on a shield: said over it, with a hitstop."""
        what = (events['crossfire'] or ('shield' if events['shield'] == 'blast' else None)
                or (events['blaster'] if events['blaster'] in ('counter', 'point_blank') else None)
                or ('slip' if events['phase'] == 'dodged' else None))
        if what == 'slip':              # its eruption got out of the way of: held as a perfect dash is
            self._crossfire_at, self._crossfire_stack = (what, self.game_time), 0
            self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
        elif what:
            stack = events['blaster_stack'] if what == events['blaster'] else 0
            # each stack says it again, bigger, and holds the world longer: the lock longest, with a flash
            self._crossfire_at = (what, self.game_time)
            self._crossfire_stack = stack
            tier = min(max(stack, 1), len(BLASTER_STACK_HITSTOP))
            self._hitstop = max(self._hitstop, BLASTER_STACK_HITSTOP[tier - 1] if stack else HITSTOP_STUN)
            if stack >= BLASTER_LOCK_STACK:
                self._lock_flash_at = self.game_time

    @staticmethod
    def phase_shift_from_m():
        """The metres a run is at when the Phantom first has Phase Shift: past PHASE_SHIFT_FROM_LEVEL,
        a level every DIFFICULTY_STEP_PX."""
        return round((PHASE_SHIFT_FROM_LEVEL + 1) * DIFFICULTY_STEP_PX / PX_PER_M)

    BLASTER_WORDS: ClassVar[dict] = {'counter': "COUNTER!", 'point_blank': "POINT BLANK!"}
    EVENT_WORDS: ClassVar[dict] = {'crossfire': "CROSSFIRE!", 'shield': "SHIELD BLAST!", 'spikes': "SPIKED!",
                                   'vent': "DOWNDRAFT!", 'slip': "SLIPPED!"}

    def _stamp_clear(self):
        """The runner and the Phantoms on the screen, as screen rects: what a stamped word keeps off."""
        cam_x, out = self.camera.get_x(), []
        figures = [self.player] + [e for e in (self.enemy, self.sim.echo) if e is not None and e.active]
        for f in figures:
            out.append(pygame.Rect(int(f.world_x - cam_x) - f.width // 2, int(f.y) - f.height, f.width, f.height))
        return out

    def _stamp(self, kind, word, px, age, alpha, centre_x, bottom, colour=None):
        """An event word stamped in (impact.py): its colour and icon by *kind*, its foot at *bottom*."""
        style, icon = impact.STYLES[kind]
        return impact.draw(screen, word, px, colour or style, icon, age, alpha, centre_x, bottom,
                           self._stamp_clear(), WIDTH)
    STACK_WORDS: ClassVar[tuple] = ("", "CAGED x{n}!", "OVERLOAD x{n}!")    # a stack's word, by its tier
    STACK_WORD_PX: ClassVar[tuple] = (40, 48, 56)
    STACK_WORD_RGB: ClassVar[tuple] = (NEON_CYAN, (120, 250, 255), (255, 90, 225))
    LOCK_FLASH_S = 0.22

    def _draw_crossfire(self):
        """CROSSFIRE! over the Phantom one of the city's guns just hit; SHIELD BLAST! over one
        whose catch a shield took; SPIKED! over one a spike bed sprang on; DOWNDRAFT! over one a
        vent ridden out slammed down."""
        said = getattr(self, '_crossfire_at', None)
        e = self.enemy
        if said is None or e is None or not self.world_ready:
            return
        age = self.game_time - said[1]
        if not 0 <= age < self.JAM_WORD_S:
            return
        alpha = int(255 * min(1.0, (self.JAM_WORD_S - age) / 0.35)) // 16 * 16
        px, colour = 40, None
        if said[0] in self.BLASTER_WORDS:
            # a shot stacked on the stun says so, counted and bigger: CAGED x2!, OVERLOAD x3!
            stack = getattr(self, '_crossfire_stack', 0)
            tier = min(max(stack, 1), len(self.STACK_WORDS))
            word = self.BLASTER_WORDS[said[0]] if tier == 1 else self.STACK_WORDS[tier - 1].format(n=stack)
            kind = said[0] if tier == 1 else ('caged', 'overload')[tier - 2]
            px, colour = self.STACK_WORD_PX[tier - 1], self.STACK_WORD_RGB[tier - 1]
        else:
            kind = said[0] if said[0] in self.EVENT_WORDS else 'crossfire'
            word = self.EVENT_WORDS[kind]
        bottom = int(e.y - e.height) - 12 - int(age * 30)
        if said[0] in self.BLASTER_WORDS and e.stack_tier:      # over the ring that counts the stun down
            ring_y, r = e.stun_ring_at()
            bottom = int(ring_y - r) - 8 - int(age * 30)
        self._stamp(kind, word, px, age, alpha, int(e.world_x - self.camera.get_x()), bottom, colour)

    def _super_said(self):
        """(the Reversal's word over the runner, its age), or None once it has had its time."""
        word = getattr(self, '_super_word', None)
        if word is None or not 0 <= self.game_time - word[1] < self.PERFECT_S:
            return None
        return word[0], self.game_time - word[1]

    def _trap_keys(self):
        """(hold, throw): the controls the trap is used with, as the player has them.  On a pad,
        LB holds back (while it is Holdback's) and the dash trigger throws."""
        if self.input.last_device == 'pad' and any(True for _ in self.input.pads()):
            hold = (pad.label('lb', self.input.pad_family())
                    if 'lb' in pad.controls_for(self.input.pad_bindings, 'holdback')
                    else self.action_label('holdback'))
            return hold, self.action_label('dash')
        return self.action_label('holdback'), self.action_label('shoot')

    def _jammed_phantoms(self):
        return [e for e in (self.enemy, self.sim.echo) if e is not None and e.active and e.jammed > 0]

    JAM_WORD_S = 1.1

    def _draw_jam_words(self):
        """JAMMED! over the Phantom the moment a trap springs on it; after that, while its
        perfect dash is still there to take, EXPOSED and the key that takes it."""
        jammed = self._jammed_phantoms() if self.state == STATE_PLAYING and self.world_ready else []
        if not jammed:
            return
        cam_x = self.camera.get_x()
        word = getattr(self, '_jam_word', None)
        for e in jammed:
            x, top = int(e.world_x - cam_x), int(e.y - e.height)
            kind = 'echo' if e.is_echo else 'phantom'
            age = None if word is None or word[0] != kind else self.game_time - word[1]
            if age is not None and 0 <= age < self.JAM_WORD_S:
                alpha = int(255 * min(1.0, (self.JAM_WORD_S - age) / 0.35)) // 16 * 16
                word = "ECHO BURST!" if e.is_echo else f"BLASTED BACK!  +{TRAP_BLAST_PX // PX_PER_M} m"
                self._stamp('echo' if e.is_echo else 'blasted', word, 40, age, alpha, x, top - 12 - int(age * 30),
                            traps.COLOUR)
            elif e.exposed and 0 <= x <= WIDTH and not self.tutorial:
                words = f"EXPOSED  {self.action_label('dash', short=True)}: PERFECT DASH"
                text = text_surface(words, 20, WHITE)
                w, h = text.get_width() + 16, text.get_height() + 6
                left = max(10, min(WIDTH - w - 10, x - w // 2))
                y = max(ChaserEnemy.BANNER_Y + ChaserEnemy.BANNER_H, top - 40)
                gfx.blit(screen, alpha_rect(w, h, (6, 10, 18, 200), 6), (left, y))
                gfx.rect(screen, traps.COLOUR, (left, y, w, h), 2, border_radius=6)
                gfx.blit(screen, text, (left + 8, y + 3))

    def _draw_trap_aim(self, cam_x):
        """While aiming: the arc to where it would land, against the real platforms, and the
        crosshair on the cursor when the mouse is what is aiming."""
        if not self.sim.trap_aiming or self.state != STATE_PLAYING:
            return
        points, end = self.sim.trap_preview()
        cross = None
        if self.sim.trap_aim is not None and self.sim.trap_aim[0] == 'point':
            cross = mouse_pos()
        alpha = self._trap_arc_alpha()
        if alpha == 255:
            traps.draw_aim(screen, points, end, cam_x, cross)
            return
        layer = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        traps.draw_aim(layer, points, end, cam_x, cross)
        layer.set_alpha(alpha)
        screen.blit(layer, (0, 0))

    DIM_ARC_ALPHA = 102         # the aim arc while the trap lesson's last wait is up: 40%

    def _trap_arc_alpha(self):
        """The aim arc's alpha: faded while the trap lesson waits on LET GO, THEN DASH, whose
        spikes are the thing to watch -- the arc, full, competed with them."""
        if self.tutorial and self.sim.frozen is not None and self.sim.frozen.when == 'held':
            return self.DIM_ARC_ALPHA
        return 255

    def _phantom_pressure(self):
        """The gap to the Phantom in pixels, and how hard that presses, from 0 to 1."""
        enemy = self.enemy
        if enemy is None or not enemy.active or not self.world_ready or enemy.fleeing > 0:
            return None, 0.0
        gap = self.player.world_x - enemy.world_x
        if gap <= PROXIMITY_CLOSE_PX:
            return gap, 1.0
        span = PROXIMITY_NEAR_PX - PROXIMITY_CLOSE_PX
        return gap, max(0.0, min(1.0, (PROXIMITY_NEAR_PX - gap) / span))

    def _update_tension(self):
        """The music's tension layer follows the Phantom: up as it closes, slowly back down."""
        _, pressure = self._phantom_pressure()
        now = getattr(self.sound, 'tension', 0.0)
        step = TENSION_RISE if pressure > now else -TENSION_FALL
        level = min(pressure, now + step) if step > 0 else max(pressure, now + step)
        if hasattr(self.sound, 'set_tension'):
            self.sound.set_tension(level)

    def _draw_phantom_pressure(self, cam_x):
        """The edge burning red as it closes, and where it is while it is off-screen."""
        if self._phantom_hidden() or (self.tutorial and self.sim.finished):
            return                      # nothing is closing on you before it has arrived, or after you escaped
        gap, pressure = self._phantom_pressure()
        if gap is None:
            return
        if pressure > 0:
            # Brightest right after each beat, so the screen and the heartbeat push together
            beat = math.exp(-max(0.0, self.game_time - self._heartbeat_at) * 6)
            alpha = int(min(255, PROXIMITY_GLOW_ALPHA * pressure * (0.8 + 0.35 * beat))) // 16 * 16
            if alpha > 0:
                gfx.blit(screen, edge_glow(PROXIMITY_GLOW_PX, HEIGHT, NEON_RED, alpha), (0, 0))
        # Off the left edge, it still has to be somewhere -- unless it is stealthed,
        # where not knowing is the whole point of the ability.
        if self.enemy.world_x - cam_x < 0 and self.enemy.current_ability != 'stealth':
            at_y = int(max(70, min(HEIGHT - 70, self.enemy.y - 30)))
            gfx.polygon(screen, NEON_RED, ((12, at_y), (40, at_y - 15), (40, at_y + 15)))
            label = text_surface(f"{max(0, int(gap / PX_PER_M))} m", 26, NEON_RED)
            gfx.blit(screen, label, (48, at_y - label.get_height() // 2))
            e = self.enemy
            if e.stack_tier >= 2:
                # Caged or locked where it was hit, and the runner ran on: the hold goes with the
                # arrow, its ring counting the stun down, so the payoff is not spent unseen
                r = blaster_art.ring_radius(e.stack_tier)
                blaster_art.stun_ring(screen, 48 + label.get_width() + 10 + r, at_y,
                                      min(1.0, e.stunned / max(1, e.blast_hold)), e.stack_tier,
                                      e.blast_stack, int(self.game_time * 60))

    def _heartbeat(self):
        """A beat that quickens as the Phantom closes, and stops when it falls back."""
        _gap, pressure = self._phantom_pressure()
        if pressure <= 0:
            return
        interval = HEARTBEAT_SLOW_S + (HEARTBEAT_FAST_S - HEARTBEAT_SLOW_S) * pressure
        if self.game_time - self._heartbeat_at >= interval:
            self._heartbeat_at = self.game_time
            self.sound.play('heartbeat')

    # ---- tips: teaching inside the run ---------------------------------------------
    # One prompt at a time, above the player, at the moment it helps.  Doing the
    # thing retires its tip for good.  The jump comes first, from the first frame: the
    # moves for a Phantom close behind wait for it, and the trap, two buttons and an aim,
    # for the dash as well.
    TIP_AFTER: ClassVar[dict] = {'double_jump': {'jump'}, 'dash': {'jump'}, 'shoot': {'jump'}, 'holdback': {'jump'},
                                 'perfect': {'dash'}, 'trap': {'jump', 'dash'}}
    TIP_ORDER = ('vent', 'jump', 'dash', 'shoot', 'double_jump', 'hover', 'perfect', 'hunt', 'reversal', 'trap',
                 'holdback')
    TIP_TEXT: ClassVar[dict] = {   # tip: (the action whose key is shown, what to do with it)
        'jump': ('jump', "JUMP"),
        'vent': ('jump', "HOLD TO RIDE IT UP"),
        'double_jump': ('jump', "AGAIN IN MID-AIR"),
        'dash': ('dash', "DASH THROUGH"),
        'shoot': ('shoot', "STUN IT"),
        'holdback': ('holdback', "HOLD TO EASE OFF: DON'T OVERSHOOT"),
        # holdback's own tip, worded for a bomb: eased off long before the drop, it is aimed
        # at the slower runner and lands on you
        'holdback_bomb': ('holdback', "HOLD AS IT DROPS: IT LANDS AHEAD"),
        'perfect': ('dash', "NOW! DASH AS IT LUNGES: IT STAGGERS"),
    }
    TIP_MIN_S = 1.2           # a tip stays up at least this long, so it does not flicker
    HOLDBACK_TIP_FRAMES = TutorialSim.HOLDBACK_FRAMES     # holding back this long is using it
    HAZARD_AHEAD_PX = 420     # how far ahead a wall, spike or pit is looked for
    HOLDBACK_TIP_PX = 600     # a rooftop run or a gap's arc of coins this close ahead prompts a holdback
    # A bomb's holdback tip comes up TIP_MIN_S before the drop, long enough to be read by
    # then, and stays while easing off still lets the bomb land ahead: from the drop, about
    # the time the ease down takes (tests/test_holdback_worth.py)
    BOMB_TIP_AFTER_FRAMES = round(HOLDBACK_EASE_DOWN_S * 60)
    DASH_TIP_PX = 320         # the Phantom this close behind prompts a dash

    def _tip_snapshot(self):
        p = self.player
        return p.jumps_left, p.on_ground, p.dash_timer, p.shots_fired

    def _retire_tip(self, tip):
        self.tips_done.add(tip)
        if tip == 'double_jump':
            self.tips_done.add('jump')
        if self._tip in self.tips_done:
            self._tip = None

    def _update_tips(self, before, keys):
        """Retire the tips the player just acted on, then pick the one to show."""
        p = self.player
        jumps_before, grounded_before, dash_before, shots_before = before
        if p.jumps_left < jumps_before:
            self._retire_tip('double_jump' if not grounded_before and p.can_double_jump else 'jump')
        self._holdback_frames = self._holdback_frames + 1 if keys[pygame.K_LEFT] else 0
        if self._holdback_frames >= self.HOLDBACK_TIP_FRAMES:
            self._retire_tip('holdback')
        if p.dash_timer > dash_before:
            self._retire_tip('dash')
        if p.shots_fired > shots_before:
            self._retire_tip('shoot')
        if p.lifting:
            self._retire_tip('vent')
        if p.jetting:
            self._retire_tip('hover')
        if len(self.tips_done) >= len(self.TIP_ORDER):
            return
        wanted = next((t for t in self.TIP_ORDER if t not in self.tips_done and self._tip_applies(t)), None)
        settled = (self._tip not in (None, *self.tips_done)
                   and self.game_time - self._tip_since < self.TIP_MIN_S)
        # TIP_MIN_S is there to stop prompts flickering, not to hold a less urgent one
        # in front of a more urgent one.  A vent is the case that showed the
        # difference: you are only inside the column for about a second, which is
        # less than the minimum, so whatever happened to be up could never be
        # replaced and the one prompt that has to arrive on time never did.
        if settled and not self._outranks(wanted, self._tip):
            return
        if wanted != self._tip:
            if self._tip == 'holdback':
                self._holdback_asked.add(self._holdback_why)
            self._tip, self._tip_since = wanted, self.game_time
        if self._tip == 'holdback':
            # what it is asking about: a place not yet asked about this run before one that was
            why = self._holdback_for(self._holdback_asked) or self._holdback_for() or self._holdback_why
            if why != self._holdback_why and self._holdback_why is not None:
                self._holdback_asked.add(self._holdback_why)
            self._holdback_why = why

    def _tip_shown(self):
        """The key and words of the tip that is up, or None."""
        if self._tip is None:
            return None
        if self._tip == 'holdback' and self._holdback_why == 'bomb':
            return self.TIP_TEXT['holdback_bomb']
        if self._tip == 'hover':                    # the key is named in the words: it is held, not pressed
            return None, f"HOLD {self.action_label('jump')} IN THE AIR TO HOVER"
        if self._tip == 'reversal':                 # its key is not an action's: named in the words
            return None, f"REVERSAL READY: {self.super_label()} AND YOU HUNT IT"
        if self._tip == 'hunt':
            return None, f"RUN INTO IT!  {self.action_label('dash')} CATCHES IT UP"
        if self._tip == 'trap':                     # two controls, so no one keycap: both named
            hold, throw = self._trap_keys()
            return None, f"HOLD {hold}, AIM, {throw} TO THROW A TRAP"
        return self.TIP_TEXT[self._tip]

    def _outranks(self, tip, showing):
        """Does *tip* come before *showing* in TIP_ORDER?"""
        if tip is None or showing is None:
            return False
        return self.TIP_ORDER.index(tip) < self.TIP_ORDER.index(showing)

    def _tip_applies(self, tip):
        p, enemy = self.player, self.enemy
        behind = p.world_x - enemy.world_x if enemy is not None and enemy.active else float('inf')
        if self.sim.hunt > 0:
            return tip == 'hunt'                         # the Phantom is in flight: nothing about escaping it
        if not self.TIP_AFTER.get(tip, set()) <= self.tips_done:
            return False
        if tip == 'vent':
            return bool(p.lift) and not p.lifting
        if tip == 'jump':
            return p.on_ground
        if tip == 'holdback':
            # Never with the Phantom at your back: holding back lets it gain, so there it is
            # the wrong thing to be told.
            # And once a run for each of the places it is for, until it is used: asked
            # before every rooftop run, coin arc and bomb, it was up a fifth of a long run.
            asked = () if self._tip == 'holdback' else self._holdback_asked
            return (not 0 < behind < self.DASH_TIP_PX
                    and self._holdback_for(asked) is not None)
        if tip == 'double_jump':
            return p.can_double_jump and not p.on_ground and p.jumps_left > 0 and p.vy > -6
        if tip == 'hover':
            # Jet Boots bought, both jumps spent and falling with fuel in the tank: hold now
            return (p.jet_fuel_max > 0 and p.jet_fuel > 0 and not p.on_ground and p.jumps_left == 0
                    and p.vy > 0 and not p.lift)
        if tip == 'dash':
            return (p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0
                    and (0 < behind < self.DASH_TIP_PX or self._hazard_ahead_px() < 260))
        if tip == 'shoot':
            return (p.shot_ready
                    and (0 < behind < BLASTER_POINT_BLANK_PX or (0 < behind < 520 and enemy.winding_up)))
        if tip == 'reversal':
            # full and unused, with a Phantom to turn on, until the first one
            sim = self.sim
            return (p.can_super and sim.super_charge >= SUPER_CHARGE and not sim.hunt
                    and enemy is not None and enemy.active)
        if tip == 'trap':
            # once earned, with one in hand and a Phantom to throw it at, until the first throw
            return p.can_trap and self.sim.trap_charge.ready and enemy is not None and enemy.active
        if tip == 'perfect':
            # once dash is known: when a dash right now would be a perfect one
            return (p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0
                    and p._since_ready >= PERFECT_READY_FRAMES
                    and enemy is not None and enemy.stunned <= 0
                    and 0 < behind < PERFECT_DASH_PX + 40 and enemy.vx > p.running_speed())
        return False

    def _holdback_for(self, asked=()):
        """What there is to hold back for, where Holdback was measured to pay
        (tests/test_holdback_worth.py), leaving out the places in *asked*: 'bomb', the
        bomber's next bomb about to drop, or one just dropped while easing off still lands it
        ahead; 'roofs', a rooftop run within HOLDBACK_TIP_PX; 'coins', a gap's arc of coins
        within it; or None.

        It used to fire before launch pads, ledges with a pit past them and the ground between
        two pits, where overshooting looked as if it should cost.  Measured, holding back
        there gained nothing, and at a pad it did worse: the skyline is laid out for a
        full-speed throw."""
        p = self.player
        heli = getattr(self, 'heli_bomber', None)
        if heli is not None and 'bomb' not in asked:
            # Its interval shortens with distance, so its clock runs fast as you go: judged at
            # the difficulty you will have run to TIP_MIN_S on, the tip is up a real TIP_MIN_S
            then = self.difficulty + self.TIP_MIN_S * 60 * max(p.vx, p.scroll_speed) / DIFFICULTY_STEP_PX
            if (heli.next_drop_in(self.game_time, self.difficulty) > 0
                    and heli.next_drop_in(self.game_time, then) <= self.TIP_MIN_S):
                return 'bomb'
            if any(b.falling and b.frame < self.BOMB_TIP_AFTER_FRAMES for b in heli.bombs):
                return 'bomb'
        if not (p.on_ground and p.y >= GROUND_Y):
            return None             # both are run from the street: from a ledge over it, neither
        front = p.world_x + p.width / 2
        if 'roofs' not in asked and any(0 < run[0].x - front < self.HOLDBACK_TIP_PX
                                        for run in self.world.rooftop_runs()):
            return 'roofs'
        if 'coins' not in asked and any(0 < gap[0] - front < self.HOLDBACK_TIP_PX
                                        for _, gap in self.world.coin_arcs()):
            return 'coins'
        return None

    def _hazard_ahead_px(self, horizon=HAZARD_AHEAD_PX):
        """How far ahead the next thing to jump is - a wall, spikes, a ledge at body
        height or the edge of a pit; *horizon* if there is none."""
        p = self.player
        front = p.world_x + p.width / 2
        body_top, body_bottom = p.y - p.height, p.y
        nearest = horizon
        rects = [o.get_rect() for o in self.world.obstacles if o.active]
        rects += [pl.get_rect() for pl in self.world.platforms]
        for r in rects:
            if front <= r.left < front + nearest and r.bottom > body_top + 1 and r.top < body_bottom - 1:
                nearest = r.left - front
        footing = [pl for pl in self.world.platforms if abs(pl.y - p.y) <= 12]
        for d in range(20, int(nearest), 20):
            x = p.world_x + d
            if not any(pl.x <= x <= pl.x + pl.width for pl in footing):
                return d
        return nearest

    def _word_showing(self):
        """Is a word about what just happened up where a tip would go?  PERFECT DASH!, the
        Reversal's, or the trap's (its Phantom is blasted off the screen, so it is at the edge
        beside the runner)."""
        jam = getattr(self, '_jam_word', None)
        cross = getattr(self, '_crossfire_at', None)
        return (self._perfect_showing() or self._super_said() is not None
                or any(w is not None and 0 <= self.game_time - w[1] < self.JAM_WORD_S for w in (jam, cross)))

    def _perfect_showing(self):
        """Is PERFECT DASH! up? It and the tips share the space over the runner."""
        return 0 <= self.game_time - self._perfect_at < self.PERFECT_S and self.world_ready

    def _draw_tip(self):
        if self.state != STATE_PLAYING or not self.world_ready:
            return
        if self.tutorial:
            self._draw_tutorial_overlay()
            return
        else:
            shown = self._tip_shown()
            since = self._tip_since
        if shown is None:
            return
        if self._word_showing():
            # Both of these are drawn over the runner's head, and they landed on
            # top of each other.  What you just did well comes before what to
            # press next; the tip is still there a moment later.
            return
        alpha = min(255, int(255 * (self.game_time - since) / 0.15)) // 32 * 32
        if alpha <= 0:
            return
        # The Holdback tip is about what is just ahead -- a coin arc's line, the roof to come
        # down on, a bomb's mark -- and, centred, it covered them.  It is only up with the
        # Phantom well back, so behind the runner is clear: it ends at the runner instead.
        self._draw_prompt(*shown, alpha, behind=not self.tutorial and self._tip == 'holdback')

    def _prompt_at(self, width, height, behind=False):
        """Where a prompt *width* x *height* goes: over the runner's head -- or, up on the
        skyline, under their feet, out of the band the Phantom's banner and the mission
        news are drawn in, where it used to land on top of them.  *behind*: ending at the
        runner's front, as far as the screen's edge allows, rather than centred on them."""
        px = int(self.player.world_x - self.camera.get_x())
        left = px + self.player.width // 2 - width if behind else px - width // 2
        x = max(10, min(WIDTH - width - 10, left))
        y = int(self.player.y - self.player.height) - height - 24
        if y < ChaserEnemy.BANNER_Y + ChaserEnemy.BANNER_H:
            y = int(self.player.y) + 12
        return x, y

    def _draw_prompt(self, action, words, alpha=255, behind=False, big=False, pulse=0.0, why=None):
        """A key and a few words over the runner's head; words alone when no key is meant.
        *big*: the tutorial's, while the world waits on it or a hold is under way, its key larger
        and breathing by *pulse* (0-1).  *why*: why it works, smaller, under the words.  Returns
        where it went, (x, y, width, height)."""
        label = text_surface(words, 30 if big else 26, NEON_CYAN, alpha)
        reason = text_surface(why, 22, (205, 210, 230), alpha) if why else None
        if action is None:
            key, cap_w, cap_h = None, -10, label.get_height() + 10
        else:
            key = text_surface(self.action_label(action), 40 if big else 26, WHITE, alpha)
            cap_w, cap_h = key.get_width() + 18, key.get_height() + 10
        text_w = max(label.get_width(), reason.get_width() if reason else 0)
        text_h = label.get_height() + (reason.get_height() + 2 if reason else 0)
        width, height = cap_w + text_w + 40, max(cap_h, text_h) + 12
        x, y = self._prompt_at(width, height, behind)
        gfx.blit(screen, alpha_rect(width, height, (5, 5, 20, alpha * 3 // 4), 10), (x, y))
        if key is not None:
            grow = int(round(4 * pulse))
            cap = pygame.Rect(x + 10 - grow, y + (height - cap_h) // 2 - grow, cap_w + 2 * grow, cap_h + 2 * grow)
            if big:
                gfx.rect(screen, (40, 60, 90), cap, border_radius=8)
            gfx.rect(screen, WHITE, cap, 3 if big else 2, border_radius=8 if big else 6)
            gfx.blit(screen, key, (x + 19, y + (height - cap_h) // 2 + 5))
        top = y + (height - text_h) // 2
        gfx.blit(screen, label, (x + 20 + cap_w, top))
        if reason is not None:
            gfx.blit(screen, reason, (x + 20 + cap_w, top + label.get_height() + 2))
        return x, y, width, height

    def _cue_caps(self):
        """The trap's wait, its two keys: ((key, what to do with it, lit), ...) -- the hold lit
        once it is held, and the press after it."""
        hold, throw = self._trap_keys()
        held = bool(self._tut_keys[pygame.K_LEFT])
        if self.sim.frozen is not None and self.sim.frozen.when == 'mark':
            aim = "R-STICK" if self._aim_name() == "RIGHT STICK" else "MOUSE"
            return ((hold, "HOLD", held), (aim, "AIM", held), (throw, "PRESS", False))
        return ((hold, "HOLD", held), (throw, "PRESS", False))

    def _draw_caps_prompt(self, caps, why, pulse):
        """A wait on two keys, both as keycaps: [LEFT] HOLD + [F] PRESS, the next one to do
        breathing by *pulse*, one done lit green; *why* under them."""
        parts = []
        for key, verb, lit in caps:
            parts.append((text_surface(key, 40, WHITE), text_surface(verb, 30, NEON_GREEN if lit else NEON_CYAN), lit))
        plus = text_surface("+", 34, WHITE)
        reason = text_surface(why, 22, (205, 210, 230)) if why else None
        cap_h = parts[0][0].get_height() + 10
        row_w = sum(k.get_width() + 18 + 10 + v.get_width() for k, v, _ in parts) + (len(parts) - 1) * (plus.get_width() + 24)
        width = max(row_w, reason.get_width() if reason else 0) + 40
        height = cap_h + 18 + (reason.get_height() + 4 if reason else 0)
        x, y = self._prompt_at(width, height)
        gfx.blit(screen, alpha_rect(width, height, (5, 5, 20, 190), 10), (x, y))
        cx = x + 20
        nxt = next((k for k, (_, _, lit) in enumerate(caps) if not lit), None)
        for k, (key, verb, lit) in enumerate(parts):
            if k:
                gfx.blit(screen, plus, (cx + 12, y + 9 + (cap_h - plus.get_height()) // 2))
                cx += plus.get_width() + 24
            grow = int(round(4 * pulse)) if k == nxt else 0
            cap = pygame.Rect(cx - grow, y + 9 - grow, key.get_width() + 18 + 2 * grow, cap_h + 2 * grow)
            gfx.rect(screen, (30, 90, 60) if lit else (40, 60, 90), cap, border_radius=8)
            gfx.rect(screen, NEON_GREEN if lit else WHITE, cap, 3, border_radius=8)
            gfx.blit(screen, key, (cx + 9, y + 14))
            cx += key.get_width() + 18 + 10
            gfx.blit(screen, verb, (cx, y + 9 + (cap_h - verb.get_height()) // 2))
            cx += verb.get_width()
        if reason is not None:
            gfx.blit(screen, reason, (x + 20, y + cap_h + 14))
        return x, y, width, height

    # ---- the tutorial's own layer: the wait staged, holds metered, what you did said ----------

    def _draw_tutorial_world(self, cam_x):
        """Under the HUD: the bars and the marker while the world waits, THE CHASE's finish
        line, and the cross where something went wrong."""
        sim = self.sim
        self._light_strips(cam_x)
        if sim.mark_x is not None:
            self._draw_mark(int(sim.mark_x - cam_x))
        if sim.section < len(tut.COURSE) and tut.COURSE[sim.section].chase:
            fx = int(sim.finish_x() - cam_x)
            if -20 < fx < WIDTH + 20:
                for k in range(12):         # a chequered post, the street's neon
                    col = WHITE if k % 2 else NEON_CYAN
                    gfx.rect(screen, col, (fx - 4, GROUND_Y - 24 * (k + 1), 8, 24))
                surf = text_surface("FINISH", 30, WHITE)
                gfx.blit(screen, surf, (fx - surf.get_width() // 2, GROUND_Y - 24 * 12 - 40))
        if sim.frozen is not None:
            bar = int(self.LETTERBOX_PX * min(1.0, (sim.frozen_frames + 1) / 8))
            gfx.rect(screen, (4, 4, 12), (0, 0, WIDTH, bar))
            gfx.rect(screen, (4, 4, 12), (0, HEIGHT - bar, WIDTH, bar))
            target = sim.cue_target()
            if target is not None:
                beat = 0.5 + 0.5 * math.sin(sim.frozen_frames / 60 * 2 * math.pi * self.WAIT_PULSE_HZ)
                self._draw_brackets(target.move(-int(cam_x), 0).inflate(18 + int(8 * beat), 18 + int(8 * beat)),
                                    NEON_YELLOW)
        push = self._push_float()
        if push is not None:
            words, (px, py) = push
            fade = 1 - max(0.0, (self.game_time - self._pushed_at) / self.PUSHED_S - 0.5) * 2
            alpha = int(255 * fade) // 16 * 16
            surf = text_surface(words, 34, NEON_CYAN, alpha)
            edge = text_surface(words, 34, (10, 10, 24), alpha)
            x = max(10, int(px - cam_x) - surf.get_width() // 2)          # it can stand at the screen's edge
            for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                gfx.blit(screen, edge, (x + dx, int(py) + dy))
            gfx.blit(screen, surf, (x, int(py)))
        tell = self._tell_bracket()
        if tell is not None:
            beat = 0.5 + 0.5 * math.sin(self.game_time * 2 * math.pi * self.WAIT_PULSE_HZ)
            self._draw_brackets(tell.move(-int(cam_x), 0).inflate(18 + int(8 * beat), 18 + int(8 * beat)), NEON_YELLOW)
        if sim.failing is not None:
            x, y = int(sim.failing[2] - cam_x), int(sim.failing[3])
            for d in (-1, 1):
                gfx.line(screen, NEON_RED, (x - 22, y - 22 * d), (x + 22, y + 22 * d), 7)

    STRIP_CHEVRON_PX = 46           # a lit strip's chevrons, this far apart
    STRIP_PULSE_HZ = 1.2

    def _strips_to_light(self):
        """The strips of the lasers still on, as world (left, right): in the tutorial they are
        lit as yours to slow down on -- a dim dark-red row on a dark road read as nothing."""
        return [g.zone() for g in self.sim.world.lasers if g.can_open]

    def _light_strips(self, cam_x):
        """Cyan chevrons over each strip still to slow down on, breathing, with a soft glow."""
        beat = 0.5 + 0.5 * math.sin(self.game_time * 2 * math.pi * self.STRIP_PULSE_HZ)
        for left, right in self._strips_to_light():
            x0, x1 = int(left - cam_x), int(right - cam_x)
            if x1 < 0 or x0 > WIDTH:
                continue
            gfx.blit(screen, alpha_rect(x1 - x0, 26, (0, 230, 255, int(30 + 40 * beat)), 8), (x0, GROUND_Y - 26))
            for cx in range(x0 + 12, x1 - 12, self.STRIP_CHEVRON_PX):
                if -20 < cx < WIDTH + 20:
                    pts = [(cx + 10, GROUND_Y - 20), (cx - 2, GROUND_Y - 13), (cx + 10, GROUND_Y - 6)]
                    gfx.lines(screen, NEON_CYAN, False, pts, 4)

    def _draw_mark(self, x):
        """The trap lesson's mark: a ring on the street to land a trap on, breathing."""
        beat = 0.5 + 0.5 * math.sin(self.game_time * 2 * math.pi * self.WAIT_PULSE_HZ)
        r = int(self.sim.MARK_PX + 4 * beat)
        rect = pygame.Rect(x - r, GROUND_Y - r // 3 - 2, 2 * r, 2 * (r // 3))
        gfx.ellipse(screen, traps.COLOUR, rect, 4)
        gfx.ellipse(screen, traps.COLOUR, rect.inflate(-r, -r // 3), 2)
        surf = text_surface("MARK", 20, traps.COLOUR)
        gfx.blit(screen, surf, (x - surf.get_width() // 2, GROUND_Y - r // 3 - 30))

    @staticmethod
    def _draw_brackets(r, colour, arm=16, width=3):
        """Four corner brackets round *r*: this is the thing."""
        for (cx, cy), (dx, dy) in (((r.left, r.top), (1, 1)), ((r.right, r.top), (-1, 1)),
                                   ((r.left, r.bottom), (1, -1)), ((r.right, r.bottom), (-1, -1))):
            gfx.line(screen, colour, (cx, cy), (cx + arm * dx, cy), width)
            gfx.line(screen, colour, (cx, cy), (cx, cy + arm * dy), width)

    def _draw_tutorial_overlay(self):
        """Over the HUD: the tracker or THE CHASE's bar, the gauge a cue is about, what was just
        done, the prompt -- staged while the world waits, with a meter while a hold is under way --
        and ESCAPED! at the end."""
        sim = self.sim
        self._draw_tutorial_tracker()
        key = sim.spotlight()
        rects = getattr(self, '_hud_layout', None)
        rect = rects.rects.get({'trap': 'slot_0'}.get(key, key)) if rects is not None and key else None
        if rect is not None:
            gfx.rect(screen, NEON_YELLOW, rect.inflate(10, 10), 3, border_radius=8)
            words = self.SPOTLIGHT_WORDS.get({'trap': 'slot_0'}.get(key, key), "")
            surf = text_surface(words, 22, NEON_YELLOW)
            at = self._spotlight_label_rect(rect, surf)
            gfx.blit(screen, surf, at.topleft)
            tip = (at.left - 6, at.centery)
            gfx.polygon(screen, NEON_YELLOW, [(tip[0] - 10, tip[1]), (tip[0], tip[1] - 6), (tip[0], tip[1] + 6)])
        self._draw_tutorial_say()
        if self._escape_frames is not None:
            self._draw_escaped()
            return
        shown = sim.prompt()
        if shown is None:
            return
        action, words = shown
        # the clock stops with the world, so a wait breathes on its own count
        beat = 0.5 + 0.5 * math.sin(sim.frozen_frames / 60 * 2 * math.pi * self.WAIT_PULSE_HZ)
        why = sim.prompt_why()
        hold, throw = self._trap_keys()
        names = dict(hold=hold, throw=throw, aim=self._aim_name())
        words, why = words.format(**names), why and why.format(**names)
        if action == 'trap':                        # two controls: both as keycaps while it waits
            if sim.frozen is not None:
                self._draw_caps_prompt(self._cue_caps(), why, beat)
                return
            action = None
        if sim.frozen is not None:
            self._draw_prompt(action, words, 255, big=True, pulse=beat, why=why)
            return
        progress = sim.hold_progress()
        if progress is not None:
            x, y, w, h = self._draw_prompt(action, words, 255, big=True)
            gfx.rect(screen, (20, 24, 40), (x, y + h + 6, w, 12), border_radius=6)
            gfx.rect(screen, NEON_GREEN, (x, y + h + 6, max(6, int(w * progress)), 12), border_radius=6)
            return
        if self._perfect_showing() or self._let_go_said():
            return                                  # LET GO is the thing to read now
        alpha = min(255, int(255 * (self.game_time - self._prompt_since) / 0.15)) // 32 * 32
        if alpha > 0:
            self._draw_prompt(action, words, alpha, why=why)

    def _draw_tutorial_tracker(self):
        """Under the section's name: each thing it asks for, a dot for each time, filled as done;
        in THE CHASE, how far along the street you are, and the Phantom behind you."""
        sim = self.sim
        if sim.finished or sim.section >= len(tut.COURSE):
            return
        y = 94
        if tut.COURSE[sim.section].chase:
            x0, w = WIDTH // 2 - 220, 440
            you, it = self._chase_bar_dots()
            near = max(0.0, 1 - (sim.player.world_x - sim.enemy.world_x) / self.CHASE_NEAR_PX)
            beat = 0.5 + 0.5 * math.sin(self.game_time * 2 * math.pi * self.WAIT_PULSE_HZ)
            gfx.rect(screen, (20, 24, 40), (x0, y - 2, w, 12), border_radius=6)
            fill = tuple(int(c + (r - c) * near * beat) for c, r in zip(NEON_CYAN, NEON_RED))   # reddens as it closes
            gfx.rect(screen, fill, (x0, y - 2, you - x0, 12), border_radius=6)
            gfx.rect(screen, (150, 30, 50), (it, y, max(0, you - it), 8))           # the gap: what you keep
            gfx.circle(screen, NEON_RED, (it, y + 4), 8)
            gfx.circle(screen, WHITE, (you, y + 4), 8)
            age = self.game_time - self._pushed_at
            if 0 <= age < self.PUSHED_S:                # pushed back: the red dot rings out as it drops away
                gfx.circle(screen, NEON_CYAN, (it, y + 4), 8 + int(14 * age / self.PUSHED_S), 3)
            words, _, gained = self._chase_gap_words().partition("  +")
            gap = text_surface(words, 28, NEON_RED)
            plus = text_surface("+" + gained, 28, NEON_CYAN) if gained else None
            extra = plus.get_width() + 12 if plus else 0
            gx, gy = self._chase_gap_at(gap)
            gfx.blit(screen, alpha_rect(gap.get_width() + extra + 16, gap.get_height() + 4, (5, 5, 20, 190), 10), (gx - 8, gy - 2))
            gfx.blit(screen, gap, (gx, gy))
            if plus:
                gfx.blit(screen, plus, (gx + gap.get_width() + 12, gy))       # the ground a push gained
            target = self._chase_target()
            if target is not None:
                name, par = target
                surf = text_surface(f"{name} UNDER {self._seconds(par)}", 22, self.MEDAL_RGB[name])
                gfx.blit(screen, surf, (x0 + w - surf.get_width(), y + 16))
            return
        pop = self._tracker_pop
        # On a dark pill, as the prompts are: thin grey on the daytime sky it could not be read
        parts = [(name, text_surface(name, 24, WHITE), done, of) for name, done, of in sim.tracker()]
        dot = 22
        width = sum(t.get_width() + 10 + of * dot + 26 for _, t, _, of in parts) - 26
        x = WIDTH // 2 - width // 2
        mid = y + 13
        gfx.blit(screen, alpha_rect(width + 28, 32, (5, 5, 20, 190), 16), (x - 14, mid - 16))
        for name, text, done, of in parts:
            gfx.blit(screen, text, (x, mid - text.get_height() // 2))
            x += text.get_width() + 10
            for k in range(of):
                cx = x + 9 + k * dot
                if k < done:
                    gfx.circle(screen, NEON_GREEN, (cx, mid), 8)
                else:
                    gfx.circle(screen, (190, 200, 225), (cx, mid), 8, 2)
                if pop is not None and pop[:2] == (name, k + 1) and 0 <= self.game_time - pop[2] < self.POP_S:
                    age = (self.game_time - pop[2]) / self.POP_S
                    gfx.circle(screen, NEON_GREEN, (cx, mid), 8 + int(12 * age), max(1, int(4 * (1 - age))))
            x += of * dot + 26

    def _chase_bar_dots(self):
        """THE CHASE's bar: (your dot's x, the Phantom's): yours how far along the street you
        are, its behind yours by the gap between you, CHASE_GAP_SCALE px for each px -- at the bar's
        own scale the two dots overlapped all the way, and said nothing."""
        sim = self.sim
        x0, w = WIDTH // 2 - 220, 440
        start, end = tut.section_start(sim.section), sim.finish_x()
        you = x0 + int(w * max(0.0, min(1.0, (sim.player.world_x - start) / max(1, end - start))))
        gap = max(0.0, sim.player.world_x - sim.enemy.world_x)
        return you, max(x0, you - int(gap * self.CHASE_GAP_SCALE))

    @staticmethod
    def _chase_gap_at(surf):
        """Where THE CHASE's gap words go: under the bar, at its start, where the Phantom's dot is
        -- left of the bar, they ran into the HUD's panel."""
        return WIDTH // 2 - 220 + 8, 94 + 18

    def _chase_gap_words(self):
        """How far behind the Phantom is, in the run's metres, and the ground a push has just
        gained -- in the bar's own pill: PUSHED BACK over the bar ran into the clock."""
        gap = max(0.0, self.sim.player.world_x - self.sim.enemy.world_x)
        words = f"IT'S {int(gap / PX_PER_M)} m BEHIND"
        if 0 <= self.game_time - self._pushed_at < self.PUSHED_S:
            words += f"  +{round(tut.CHASE_PUSH_PX / PX_PER_M)} m"
        return words

    def _chase_target(self):
        """(medal, par) for the best medal THE CHASE's clock can still earn, or None."""
        t = self.sim.chase_clock()
        return next(((name, par) for name, par in tut.CHASE_PAR if t < par), None)

    def _spotlight_label_rect(self, rect, surf):
        """Where a lit gauge's name goes: beside the HUD's panel, level with the gauge, an arrow
        pointing back at it -- under it, it was printed over the next bar down."""
        rects = self._hud_layout.rects
        panel = next((r for r in rects.values() if r.contains(rect) and r != rect), rect)
        right = max(rect.right, panel.right)
        label = pygame.Rect(right + 22, rect.centery - surf.get_height() // 2, surf.get_width(), surf.get_height())
        while any(r.colliderect(label) for r in rects.values()):
            label.x += 10
        return label

    def _phantom_off_screen(self):
        e = self.sim.enemy
        return e.world_x + e.width / 2 < self.camera.get_x()

    TELL_BRACKET_FRAMES = 36    # THE CHASE's first wind-up stays bracketed this long, 0.6 s

    def _push_float(self):
        """THE CHASE's push said at the Phantom, where the eyes are: (words, world (x, y)) rising
        off it, or None.  On the bar alone, under the HUD, it was doubtful at speed."""
        age = self.game_time - self._pushed_at
        sim = self.sim
        if not (0 <= age < self.PUSHED_S) or sim.section >= len(tut.COURSE) or not tut.COURSE[sim.section].chase:
            return None
        e = sim.enemy
        if self._phantom_off_screen():
            return None
        return (f"+{round(tut.CHASE_PUSH_PX / PX_PER_M)} m",
                (e.world_x, e.y - e.height - 24 - 40 * age / self.PUSHED_S))

    def _tell_bracket(self):
        """THE CHASE's first wind-up, as a world rect bracketed in yellow as a lesson's wait
        brackets it, or None: at the screen's edge, unmarked, it was too small to make out."""
        sim = self.sim
        if sim.section >= len(tut.COURSE) or not tut.COURSE[sim.section].chase:
            return None
        e = sim.enemy
        # held its while though dashed at once: the wind-up ended on its first frame, and the bracket with it
        if sim.chase_tells != 1 or sim.frame - sim.first_tell_at >= self.TELL_BRACKET_FRAMES:
            return None
        if self._phantom_off_screen():
            return None                         # knocked off the screen: it framed empty road
        return pygame.Rect(int(e.world_x) - e.width // 2, int(e.y) - e.height, e.width, e.height)

    def _let_go_said(self):
        """Is a hold's LET GO up over the runner?"""
        said = self._tut_say
        return (said is not None and said[0] in TutorialSim.HOLD_DONE.values()
                and 0 <= self.game_time - said[1] < self.SAY_S)

    def _aim_name(self):
        on_pad = self.input.last_device == 'pad' and any(True for _ in self.input.pads())
        return "RIGHT STICK" if on_pad else "MOUSE"

    def _draw_tutorial_say(self):
        """What was just done -- NICE, LASER OFF, CHECKPOINT -- rising over the runner."""
        said = getattr(self, '_tut_say', None)
        if said is None:
            return
        words, since, colour = said
        age = self.game_time - since
        if self.sim.frozen is not None:
            age = max(age, self.SAY_POP_S)      # the clock stops with the world: held up, at full
        if not 0 <= age < self.SAY_S:
            return
        alpha = int(255 * min(1.0, age / 0.08, (self.SAY_S - age) / 0.3)) // 16 * 16
        pop = max(0.0, 1 - age / self.SAY_POP_S)        # popping in, from a third bigger
        size = int(self.SAY_PX * (1 + 0.33 * pop))
        surf = text_surface(words, size, colour, alpha)
        edge = text_surface(words, size, (10, 10, 24), alpha)
        px = int(self.player.world_x - self.camera.get_x())
        y = max(110, int(self.player.y - self.player.height) - 120 - int(age * 30))
        x = max(10, min(WIDTH - surf.get_width() - 10, px - surf.get_width() // 2))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            gfx.blit(screen, edge, (x + dx, y + dy))
        gfx.blit(screen, surf, (x, y))

    def _draw_escaped(self):
        t = self.sim.chase_time or 0.0
        medal = tut.medal(t)
        big = text_surface("ESCAPED!", 84, NEON_CYAN)
        gfx.blit(screen, big, (WIDTH // 2 - big.get_width() // 2, int(HEIGHT * 0.26)))
        line = text_surface(f"{medal + '  ' if medal else ''}{self._seconds(t)}", 44, self.MEDAL_RGB.get(medal, WHITE))
        gfx.blit(screen, line, (WIDTH // 2 - line.get_width() // 2, int(HEIGHT * 0.26) + 100))

    def _controls_hint_groups(self):
        """The key hint along the bottom, as glyphs.py tokens: one group for each thing it says,
        the keys (or, when a pad was the last thing used, the pad's own buttons) then a short
        word.  Only the moves this player has, and on AUTO only those the HUD shows yet -- and,
        while a trap is being aimed, how to aim, throw and put it away."""
        p, pa = self.player, sys.modules[__name__]
        on_pad = movelist.on_pad(self)
        family = self.input.pad_family() if on_pad else None
        act = lambda action: movelist.resolve(self, pa, ('act', action))
        if on_pad:                      # LB holds back for the trap while it is Holdback's
            lb = 'lb' in pad.controls_for(self.input.pad_bindings, 'holdback')
            hold = [('pad', 'lb', family)] if lb else act('holdback')
            throw = act('dash')
        else:
            hold, throw = act('holdback'), act('shoot')
        if self.sim.trap_aiming:
            throws = throw if on_pad else act('shoot') + ["/"] + act('dash')
            return [act('aim') + ["AIM"], throws + ["THROW"], ["LET GO OF"] + hold + ["TO CANCEL"]]
        groups = [act('holdback') + ["HOLD BACK"], act('jump') + ["JUMP"]]
        shown = lambda part: self.settings.get('controls_hint') == 'on' or self._hud_shows(part)
        if p.can_shoot and shown('ammo'):
            groups.append(act('shoot') + ["SHOOT"])
        if p.can_dash and shown('dash'):
            groups.append(act('dash') + ["DASH"])
        if p.can_trap and shown('trap'):
            groups.append(hold + ["+"] + throw + ["TRAP"])
        if shown('breakthrough'):
            groups.append(act('breakthrough') + ["BREAKTHROUGH"])
        if p.can_super and shown('super') and (not on_pad or self.input.super_on_pad()):
            groups.append(act('super') + ["REVERSAL"])
        if on_pad:
            return groups + [[('pad', 'start', family), "PAUSE"]]
        return groups + [[('key', 'ESC'), "/", ('key', 'P'), "PAUSE"], [('key', 'M'), "SOUND"]]

    HINT_GLYPH_H = MenuSystem.STRIP_GLYPH_H     # the key strips' height, so a key is one size everywhere
    HINT_GROUP_GAP = 22             # between one key and its word and the next

    def _controls_hint_layer(self):
        """The key hint drawn once onto its own layer (it changes only with the moves owned, the
        device and the trap being aimed), at a height that fits the screen's width."""
        groups = self._controls_hint_groups()
        key = repr(groups)
        cached = self.__dict__.get('_hint_layer')
        if cached is not None and cached[0] == key:
            return cached[1]
        pa = sys.modules[__name__]
        h = self.HINT_GLYPH_H
        while True:
            widths = [glyphs.row_width(pa, group, h) for group in groups]
            w = sum(widths) + self.HINT_GROUP_GAP * (len(groups) - 1)
            if w <= WIDTH - 40 or h <= 14:
                break
            h -= 1
        layer = gfx.surface((w, h), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        x = 0
        for group, gw in zip(groups, widths):
            glyphs.draw_row(pa, layer, group, x, 0, h)
            x += gw + self.HINT_GROUP_GAP
        self._hint_layer = (key, layer)
        return layer

    def _begin_countdown(self):
        """3, 2, 1 over the frozen world, so a player coming back from a pause or a
        continue can find their feet before it moves again."""
        self._countdown_start = time.time()
        self._countdown_last_beep = -1
        self.state = STATE_COUNTDOWN

    def open_shop(self):
        self._shop_place = 'shop'
        self._open_shop_tab('abilities')
        self.state = STATE_SHOP

    def open_locker(self):
        """The LOCKER: characters (earned by feats) and skins (bought), in the shop's list and preview."""
        self._shop_place = 'locker'
        self._open_shop_tab('characters')
        self.state = STATE_SHOP

    def _shop_tabs(self):
        return LOCKER_TABS if getattr(self, '_shop_place', 'shop') == 'locker' else SHOP_TABS
    def open_guide(self, back=STATE_MENU):
        """HOW TO PLAY (it was GAME GUIDE, on the main menu): from SETTINGS, and back there."""
        self._guide_scroll = 0
        self._guide_jump = None
        self._guide_return = back
        self.state = STATE_GUIDE

    def close_guide(self):
        if getattr(self, '_guide_return', STATE_MENU) == STATE_SETTINGS:
            self.state = STATE_SETTINGS
        else:
            self.to_menu()

    def open_moves(self, back=STATE_GUIDE):
        """The move list, from the guide or from a paused run; it goes back to whichever."""
        movelist.open_list(self, sys.modules[__name__], back)

    def close_moves(self):
        self.state = getattr(self, '_moves_return', STATE_GUIDE)
    def exit_game(self): self._save(); pygame.quit(); sys.exit()   # exit() is absent from frozen builds
    def resume_game(self): self._begin_countdown()

    def _pause_run(self):
        """Hold the run, with RESUME picked: wherever the last pause was left, ENTER goes on."""
        self.state = STATE_PAUSED
        self._pause_menu_now().select_first()

    # ---- settings & stats ---------------------------------------------------

    def open_settings(self, return_state):
        self._settings_return = return_state
        self.settings_menu.reset_hover()
        # Erasing progress mid-run makes no sense: offered from the main menu only
        rows = self.settings_menu.buttons
        rows['reset']['hidden'] = return_state == STATE_PAUSED
        # ...and BACK closes up the row it leaves, rather than sitting under a hole
        rows['back']['rect'] = rows['reset']['rect'].move(
            0, 0 if rows['reset']['hidden'] else MenuSystem.COL_TIGHT_H + MenuSystem.COL_TIGHT_GAP)
        self._disarm_reset()
        self.state = STATE_SETTINGS

    def close_settings(self):
        self._disarm_reset()
        self._save(bank_coins=False)
        if getattr(self, '_settings_return', STATE_MENU) == STATE_PAUSED:
            self.state = STATE_PAUSED
        else:
            self.to_menu()

    # ---- the developer panel (devmode) ------------------------------------------------

    def open_dev(self):
        """F10: open the panel -- from the menu, or from a run, which it pauses.  F10 again closes it."""
        if not devmode.available():
            return
        if self.state == STATE_DEV:
            self.close_dev()
            return
        if self.state not in (STATE_MENU, STATE_PLAYING, STATE_PAUSED) or getattr(self, 'tutorial', False):
            return
        if self.state == STATE_PLAYING:
            self._pause_run()
        self._dev_return = STATE_PAUSED if self.state == STATE_PAUSED else STATE_MENU
        rows = self.dev_menu.buttons
        in_run = self._dev_return == STATE_PAUSED
        for key in ('spawn', 'refill'):
            rows[key]['hidden'] = not in_run
        # BACK closes up under the last row showing, rather than sitting under a hole
        rows['back']['rect'] = MenuSystem.column_row(8 if in_run else 6, tight=True)
        self.dev_menu.reset_hover()
        self._dev_labels()
        self.state = STATE_DEV

    def close_dev(self):
        self._save(bank_coins=False)
        if getattr(self, '_dev_return', STATE_MENU) == STATE_PAUSED:
            self.state = STATE_PAUSED
        else:
            self.to_menu()

    def _dev_labels(self):
        rows = self.dev_menu.buttons
        rows['runs']['text'] = f"RUNS PLAYED: {int(self.stats.get('runs', 0) or 0)}"
        rows['god']['text'] = f"GOD MODE: {'ON' if self.dev['god'] else 'OFF'}"
        rows['speed']['text'] = f"GAME SPEED: {devmode.speed_text(self.dev['speed'])}"
        rows['spawn']['text'] = f"SPAWN: {devmode.SPAWNS[self.dev['spawn']]}"

    def _dev_done(self):
        self._dev_labels()
        self._save(bank_coins=False)
        self.sound.play('powerup')

    def _dev_coins(self):
        self.total_coins += devmode.COINS
        self._dev_done()

    def _dev_everything(self):
        """Every line of the shop at its top level, and every colour owned.  A run already
        going keeps what it started with; the next one has it all."""
        for key, _name, _category, levels in SHOP_ITEMS:
            self.owned_abilities[key] = len(levels)
        self.owned_abilities['owned_skins'] = [skin for skin, *_rest in SKINS]
        self.owned_abilities['owned_blaster_skins'] = [skin for skin, *_rest in BLASTER_SKINS]
        self.characters_all = True
        self._dev_done()

    def _dev_starter(self):
        """What a new save holds: the starter level of each move, nothing bought, no colours, no tip learnt,
        no part of the HUD met."""
        self.tips_done, self.hud_seen = set(), set()
        for key, _name, _category, _levels in SHOP_ITEMS:
            self.owned_abilities.pop(key, None)
        self.owned_abilities.update(STARTER_LOADOUT)
        self.owned_abilities['owned_skins'] = []
        self.owned_abilities['skin'] = 'cyan'
        self.owned_abilities['owned_blaster_skins'] = []
        self.owned_abilities['blaster_skin'] = DEFAULT_BLASTER_SKIN
        self.characters_all = False
        self._apply_settings()                      # a character no longer earned goes back to the droid
        self._dev_done()

    def _dev_runs(self, by):
        now = int(self.stats.get('runs', 0) or 0)
        self.stats['runs'] = devmode.step(devmode.RUNS, now if now in devmode.RUNS else 0, by)
        self._dev_done()

    def _dev_god(self):
        self.dev['god'] = not self.dev['god']
        self.sim.god = self.dev['god']
        self._dev_done()

    def _dev_speed(self, by):
        self.dev['speed'] = devmode.step(devmode.SPEEDS, self.dev['speed'], by)
        self._dev_done()

    def _dev_pick(self, by):
        self.dev['spawn'] = (self.dev['spawn'] + by) % len(devmode.SPAWNS)
        self._dev_labels()

    def _dev_spawn(self):
        """The chosen threat, now: a gate ahead, the gun or the bomber in, or the Phantom on a trick."""
        what = devmode.SPAWNS[self.dev['spawn']]
        sim = self.sim
        if what == 'LASER GATE':
            sim.world.lasers.append(LaserGate(sim.player.world_x + devmode.GATE_AHEAD, sim.frame))
        elif what == 'CYBER GUN':
            sim.cyber_gun.active, sim.cyber_gun.appear_time = False, sim.game_time
        elif what == 'HELI BOMBER':
            sim.heli_bomber.active, sim.heli_bomber.appear_time = False, sim.game_time
        else:
            ability = what.lower().replace(' burst', '').replace(' ', '_')
            sim.enemy.telegraph, sim.enemy.telegraph_timer = None, 0
            sim.enemy._begin_ability(ability)
        self._dev_done()

    def _dev_refill(self):
        p = self.sim.player
        p.health = p.max_health
        p.dash_cooldown = p.fireball_cooldown = p.breakthrough_cooldown = 0
        p.charges = p.charges_max
        p.jet_fuel = p.jet_fuel_max
        if getattr(self.sim, 'trap_charge', None) is not None:
            self.sim.trap_charge.refill()
        self._dev_done()

    def _dev_tag(self):
        """'DEV  GOD  0.5x' in the corner while a run is not playing as it does: so it is never forgotten on."""
        parts = (['GOD'] if self.dev['god'] else []) + \
                ([devmode.speed_text(self.dev['speed'])] if self.dev['speed'] != 1.0 else [])
        return '  '.join(['DEV'] + parts) if parts else None

    def toggle_setting(self, key):
        self.settings[key] = not self.settings[key]
        self._apply_settings()
        self._save(bank_coins=False)

    def cycle_setting(self, key, step=1):
        """Step a setting that is a choice from a list, stopping at each end.

        Not wrapping, because the ends are the two a player goes looking for.
        """
        values = CHOICE_VALUES[key]
        try:
            at = values.index(self.settings.get(key))
        except ValueError:
            at = 0
        self.settings[key] = values[max(0, min(len(values) - 1, at + step))]
        self._apply_settings()
        self._save(bank_coins=False)

    def characters(self):
        """The characters this save has earned (phantom_chase/unlocks.py), in the roster's order."""
        return unlocks.unlocked(getattr(self, 'stats', DEFAULT_STATS), getattr(self, 'characters_all', False))

    def change_volume(self, key, step, wrap=False):
        """LEFT / RIGHT step a volume by VOLUME_STEP; ENTER steps up, wrapping past 100%."""
        value = self.settings[key] + step * VOLUME_STEP
        if wrap and value > 100:
            value = 0
        self.settings[key] = max(0, min(100, value))
        self._apply_settings()
        self._save(bank_coins=False)

    def _apply_settings(self):
        """Push settings into the systems they control, and relabel the menus."""
        if self.settings.get('character') not in self.characters():    # not earned, or since taken out
            self.settings['character'] = 'droid'
        sim = getattr(self, 'sim', None)
        if sim is not None and getattr(sim, 'player', None) is not None:
            sim.player.character = self.settings['character']
        if getattr(self.sound, 'available', True) and self.sound.enabled != self.settings['sound']:
            self.sound.toggle()
        if hasattr(self.sound, 'set_volumes'):
            self.sound.set_volumes(self.settings['music_volume'] / 100, self.settings['sfx_volume'] / 100)
        for key, label in SETTING_LABELS.items():
            on, off = SETTING_WORDS.get(key, ('ON', 'OFF'))
            self.settings_menu.buttons[key]['text'] = f"{label}: {on if self.settings[key] else off}"
        for key, label in VOLUME_LABELS.items():
            self.settings_menu.buttons[key]['text'] = f"{label}: {self.settings[key]}%"
        self._label_name()
        for key, label in CHOICE_LABELS.items():
            value = self.settings.get(key, CHOICE_VALUES[key][0])
            text = f"{label}: {str(value).upper()}"
            if key == 'render_quality':
                w, h = quality_size(value, True)
                text += f" {w}x{h}" + ('' if value == RUNNING_QUALITY else ' (RESTART)')   # one space: the
                # name beside it is in the menus' wider face, and two spaces each ran it into the value
            self.settings_menu.buttons[key]['text'] = text
        set_scaling(self.settings['sharp_scaling'])
        self._refresh_control_labels()
        if self.settings.get('mode') not in MODES:
            self.settings['mode'] = 'rookie'
        if not getattr(self, 'tutorial', False):     # the tutorial's Phantom is the scripted one, always
            self._apply_mode()

    # ---- modes ----------------------------------------------------------------------

    def _apply_mode(self):
        """Hand the next run's Phantom to the driver the mode names."""
        hunting = self.settings['mode'] == 'hunter'
        if hunting and self.sim.controller_factory is not self._hunter_factory:
            self.sim.controller_factory = self._hunter_factory
        elif not hunting and self.sim.controller_factory is self._hunter_factory:
            self.sim.controller_factory = None          # the scripted rules

    @staticmethod
    def _hunter_factory():
        return HunterController(ChaserEnemy.ACTIONS)

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; one of {MODES}")
        self.settings['mode'] = mode
        self._apply_settings()

    def open_modes(self):
        """PLAY: choose who chases you, or hunt as the Phantom.  The page last used is open, and on
        it the last mode played (or the hunt) is already picked -- or, for someone who has never run
        nor finished it, the tutorial, whose card says to start there."""
        self._mode_choice = self._mode_above = self.settings['mode']
        if not self.stats.get('runs', 0) and not self.tutorial_done:
            self._mode_choice = 'tutorial'
        if self.play_tab() == 'hunt':
            self._mode_choice = self._hunt_above = 'hunt'
        self.modes_menu.reset_hover()
        self.state = STATE_MODES

    def play_mode(self, mode):
        self.set_mode(mode)
        self._save(bank_coins=False)
        self.start_game(ranked=False, intro=True)

    # A card's text, from its top: the description's first line, and the footer's room at the bottom
    CARD_LINES_TOP, CARD_FOOT_UP = 118, 40
    CARD_BODY_TOP = 78                 # the scene and the words beside it, under the title
    CARD_SCENE_W = 240                 # the scene's width, at the card's left
    CARD_TEXT_PX = 24                  # the description, inside its card
    MODES_TOP = 172                    # the cards, under the heading's small print
    MODES_ROW_GAP = 14                 # between the cards and the row under them
    MODES_GAP = 24                     # between cards side by side

    def _mode_cards(self):
        """A card for each mode across the menus' margins, under the column's heading."""
        left, right, gap, h = MenuSystem.MENU_LEFT, WIDTH - MenuSystem.MENU_LEFT, self.MODES_GAP, 236
        w = (right - left - (len(MODES) - 1) * gap) // len(MODES)
        return {m: pygame.Rect(left + i * (w + gap), self.MODES_TOP, w, h) for i, m in enumerate(MODES)}

    def _tutorial_tile(self):
        """The tutorial, a card under Rookie's: where a new player starts."""
        rookie = self._mode_cards()['rookie']
        return pygame.Rect(rookie.x, rookie.bottom + self.MODES_ROW_GAP, rookie.w, rookie.h)

    def _daily_tile(self):
        """The Daily Run, a card under Hunter's (it was a row of the main menu; the missions that
        were here are on CHALLENGES)."""
        hunter = self._mode_cards()['hunter']
        return pygame.Rect(hunter.x, hunter.bottom + self.MODES_ROW_GAP, hunter.w, hunter.h)

    BAR = ('tutorial', 'daily')                         # the row under the mode cards, left to right
    BAR_UNDER = {'rookie': 'tutorial', 'hunter': 'daily'}

    def _choose_mode(self, choice):
        if choice not in self.BAR:
            self._mode_above = choice
        self._mode_choice = choice

    def set_difficulty(self, level):
        if level in DIFFICULTIES and level != self.settings.get('difficulty'):
            self.settings['difficulty'] = level
            self._save(bank_coins=False)
            self.sound.play('click')

    def difficulty_line(self, level=None):
        """What the chosen difficulty's Phantom is like, in a few plain words chosen from how its row
        of DIFFICULTY differs from NORMAL's, so a retune never leaves the words promising what the
        Phantom no longer does.  No figures: the score share is on the level's own button."""
        level = level or self.settings.get('difficulty', 'normal')
        d, n = DIFFICULTY[level], DIFFICULTY['normal']
        kind = [w for w, on in (("faster", d['pace'] > n['pace']), ("slower", d['pace'] < n['pace']),
                                ("smarter", d['tell'] < n['tell'] or d['chain'] > n['chain']
                                 or d['dodge'] > n['dodge'] or d['stun'] < n['stun'])) if on]
        quick, chained = d['tell'] < n['tell'], d['chain'] > n['chain']
        said = [w for w, on in (
            ("chains quick tricks" if quick else "chains its tricks", chained),
            ("quicker tricks", quick and not chained),
            ("more tricks", d['tricks'] < n['tricks'] and not (quick or chained)),
            ("fewer tricks", d['tricks'] > n['tricks']),
            ("shoots more", d['shots'] > n['shots']), ("fewer shots", d['shots'] < n['shots']),
            ("dodges your shots", d['dodge'] > n['dodge']), ("shakes off stuns", d['stun'] < n['stun']),
            ("slow to catch back up", d['catchup'] < n['catchup'])) if on]
        if not kind and not said:
            return "The Phantom as it was built: the standard chase."
        return f"A {', '.join(kind)} Phantom: " + ", ".join(said) + "." if kind else ", ".join(said).capitalize() + "."

    @staticmethod
    def difficulty_tag(level):
        """A level and the share of its score: "HARD x1.2", from DIFFICULTY."""
        return f"{level.upper()} x{DIFFICULTY[level]['score']:g}"

    def _difficulty_rects(self):
        """The level row, above the cards on the right: {level: its rect}."""
        right, y, w, h, gap = WIDTH - MenuSystem.MENU_LEFT, self.MODES_TOP - 50, 120, 36, 10
        left = right - len(DIFFICULTIES) * w - (len(DIFFICULTIES) - 1) * gap
        return {lv: pygame.Rect(left + i * (w + gap), y, w, h) for i, lv in enumerate(DIFFICULTIES)}

    def _handle_modes_event(self, event):
        if self._play_tabs_event(event):
            return
        if self.play_tab() == 'hunt':
            self._handle_hunt_event(event)
            return
        on_bar = self._mode_choice in self.BAR
        if self._mode_choice == 'difficulty':
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                    at = DIFFICULTIES.index(self.settings.get('difficulty', 'normal'))
                    step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                    self.set_difficulty(DIFFICULTIES[max(0, min(len(DIFFICULTIES) - 1, at + step))])
                elif event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    above = getattr(self, '_mode_above', None)
                    self._choose_mode(above if above in MODES else MODES[0])
                    self.sound.play('click')
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for level, rect in self._difficulty_rects().items():
                if rect.collidepoint(event.pos):
                    self.set_difficulty(level)
                    return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_w) and not on_bar:
            self._mode_choice = 'difficulty'
            self.sound.play('click')
            return
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                row = self.BAR if on_bar else MODES
                at = row.index(self._mode_choice) if self._mode_choice in row else 0
                self._choose_mode(row[(at + step) % len(row)])
                self.sound.play('click')
            elif event.key in (pygame.K_DOWN, pygame.K_s) and not on_bar:
                self._choose_mode(self.BAR_UNDER.get(self._mode_choice, 'tutorial'))
                self.sound.play('click')
            elif event.key in (pygame.K_UP, pygame.K_w) and on_bar:
                above = {bar: mode for mode, bar in self.BAR_UNDER.items()}[self._mode_choice]
                self._choose_mode(above)
                self.sound.play('click')
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                if self._mode_choice == 'tutorial':
                    self.start_tutorial()
                elif self._mode_choice == 'daily':
                    self.start_daily()
                else:
                    self.play_mode(self._mode_choice)
            return
        if event.type == pygame.MOUSEMOTION:
            for mode, rect in self._mode_cards().items():
                if rect.collidepoint(event.pos):
                    self._choose_mode(mode)
            if self._tutorial_tile().collidepoint(event.pos):
                self._choose_mode('tutorial')
            if self._daily_tile().collidepoint(event.pos):
                self._choose_mode('daily')
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for mode, rect in self._mode_cards().items():
                if rect.collidepoint(event.pos):
                    self.sound.play('click')
                    self.play_mode(mode)
                    return
            if self._tutorial_tile().collidepoint(event.pos):
                self.sound.play('click')
                self.start_tutorial()
                return
            if self._daily_tile().collidepoint(event.pos):
                self.sound.play('click')
                self.start_daily()
                return

    def modes_keys(self):
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        hunting = self.play_tab() == 'hunt'
        return [("LEFT / RIGHT", "CHOOSE"), ("UP", "LEVEL, RUN / HUNT"),
                ("DOWN", "RUNNERS" if hunting else "TUTORIAL / DAILY"),
                (pad.label('a', family) if on_pad else "ENTER", "HUNT" if hunting else "RUN"),
                (pad.label('b', family) if on_pad else "ESC", "BACK")]

    # ---- PLAY's two pages: RUN (who chases you) and HUNT (you are the Phantom) ------------------
    # Aman's list, 15 November: "play as the Phantom as a solo mode in PLAY".  PLAY's four cards
    # filled it, so (Aman, 23 November) a RUN / HUNT switch beside its heading: RUN is the cards as
    # they were, HUNT the hunt (phantom_chase/hunt.py), LEARN THE PHANTOM and how many runners.
    PLAY_TABS = ('run', 'hunt')
    TAB_RGB = {'run': NEON_CYAN, 'hunt': (255, 60, 90)}
    HUNT_CARDS = ('hunt', 'learn')                      # the HUNT page's cards, left to right
    HUNT_RGB, LEARN_RGB = (255, 60, 90), NEON_GREEN

    def play_tab(self):
        tab = self.settings.get('play_tab')
        return tab if tab in self.PLAY_TABS else 'run'

    def set_play_tab(self, tab):
        """PLAY's page: the cursor goes with it to its first card, unless it is on the switch itself
        or the level row, which both pages have."""
        if tab not in self.PLAY_TABS or tab == self.play_tab():
            return
        self.settings['play_tab'] = tab
        self._save(bank_coins=False)
        self.sound.play('click')
        if getattr(self, '_mode_choice', None) not in ('tabs', 'difficulty'):
            self._mode_choice = 'hunt' if tab == 'hunt' else self.settings['mode']
        self._mode_above = self.settings['mode']
        self._hunt_above = 'hunt'

    def _tab_rects(self):
        """RUN and HUNT, beside PLAY's heading: {tab: its rect}."""
        x, y, w, h, gap = MenuSystem.MENU_LEFT + 160, MenuSystem.COL_HEAD_Y + 6, 124, 42, 10
        return {tab: pygame.Rect(x + i * (w + gap), y, w, h) for i, tab in enumerate(self.PLAY_TABS)}

    def _play_tabs_event(self, event):
        """The switch: TAB flips it, a click picks a page, UP from the level row reaches it and
        LEFT / RIGHT there flip it.  True if the event was the switch's."""
        other = next(t for t in self.PLAY_TABS if t != self.play_tab())
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.set_play_tab(other)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for tab, rect in self._tab_rects().items():
                if rect.collidepoint(event.pos):
                    self.set_play_tab(tab)
                    return True
        if event.type != pygame.KEYDOWN:
            return False
        if self._mode_choice == 'difficulty' and event.key in (pygame.K_UP, pygame.K_w):
            self._mode_choice = 'tabs'
            self.sound.play('click')
            return True
        if self._mode_choice != 'tabs':
            return False
        if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            self.set_play_tab(other)
        elif event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._mode_choice = 'difficulty'
            self.sound.play('click')
        return True

    def hunt_runners(self):
        """How many bot runners a hunt has (HUNT_RUNNERS): the RUNNERS row's choice."""
        n = self.settings.get('hunt_runners', HUNT_RUNNERS_DEFAULT)
        return n if n in HUNT_RUNNERS else HUNT_RUNNERS_DEFAULT

    def set_hunt_runners(self, n):
        if n in HUNT_RUNNERS and n != self.hunt_runners():
            self.settings['hunt_runners'] = n
            self._save(bank_coins=False)
            self.sound.play('click')

    def _hunt_cards(self):
        """The HUNT page's two cards, where RUN's top two are."""
        return dict(zip(self.HUNT_CARDS, self._mode_cards().values()))

    def _hunt_bar(self):
        """The RUNNERS row, under the HUNT page's cards across their width."""
        cards = list(self._mode_cards().values())
        return pygame.Rect(cards[0].x, cards[0].bottom + self.MODES_ROW_GAP, cards[-1].right - cards[0].x,
                           cards[0].h)

    def _runner_boxes(self):
        """A box in the RUNNERS row for each count (HUNT_RUNNERS): {n: its rect}."""
        bar, w, gap = self._hunt_bar(), 250, 18
        left = bar.right - 24 - len(HUNT_RUNNERS) * w - (len(HUNT_RUNNERS) - 1) * gap
        return {n: pygame.Rect(left + i * (w + gap), bar.y + 20, w, bar.h - 40) for i, n in enumerate(HUNT_RUNNERS)}

    def start_hunt(self):
        """The hunt, with the runners and level chosen: the window goes to it (hunt_game)."""
        self._save(bank_coins=False)
        self.handoff = 'hunt'

    def _handle_hunt_event(self, event):
        """The HUNT page: LEFT / RIGHT between its cards, or on RUNNERS how many; UP to the level
        row, DOWN to RUNNERS; ENTER hunts (or, on LEARN THE PHANTOM, learns)."""
        choice = self._mode_choice
        sideways = (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d)
        back_up = self._hunt_above if getattr(self, '_hunt_above', None) in self.HUNT_CARDS else 'hunt'
        if event.type == pygame.KEYDOWN:
            step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
            if choice == 'difficulty':
                if event.key in sideways:
                    at = DIFFICULTIES.index(self.settings.get('difficulty', 'normal'))
                    self.set_difficulty(DIFFICULTIES[max(0, min(len(DIFFICULTIES) - 1, at + step))])
                elif event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    self._mode_choice = back_up
                    self.sound.play('click')
            elif event.key in (pygame.K_UP, pygame.K_w):
                self._mode_choice = back_up if choice == 'runners' else 'difficulty'
                self.sound.play('click')
            elif event.key in (pygame.K_DOWN, pygame.K_s) and choice != 'runners':
                self._hunt_above = choice if choice in self.HUNT_CARDS else 'hunt'
                self._mode_choice = 'runners'
                self.sound.play('click')
            elif event.key in sideways and choice == 'runners':
                at = HUNT_RUNNERS.index(self.hunt_runners())
                self.set_hunt_runners(HUNT_RUNNERS[max(0, min(len(HUNT_RUNNERS) - 1, at + step))])
            elif event.key in sideways:
                at = self.HUNT_CARDS.index(choice) if choice in self.HUNT_CARDS else 0
                self._mode_choice = self.HUNT_CARDS[(at + step) % len(self.HUNT_CARDS)]
                self.sound.play('click')
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                if choice == 'learn':
                    self.handoff = 'practice'       # LEARN THE PHANTOM, as FRIENDS has it
                else:
                    self.start_hunt()
            return
        if event.type == pygame.MOUSEMOTION:
            for card, rect in self._hunt_cards().items():
                if rect.collidepoint(event.pos):
                    self._mode_choice = card
            if self._hunt_bar().collidepoint(event.pos):
                self._mode_choice = 'runners'
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for level, rect in self._difficulty_rects().items():
                if rect.collidepoint(event.pos):
                    self.set_difficulty(level)
                    return
            for n, rect in self._runner_boxes().items():
                if rect.collidepoint(event.pos):
                    self._mode_choice = 'runners'
                    self.set_hunt_runners(n)
                    return
            cards = self._hunt_cards()
            if cards['hunt'].collidepoint(event.pos):
                self.sound.play('click')
                self.start_hunt()
            elif cards['learn'].collidepoint(event.pos):
                self.sound.play('click')
                self.handoff = 'practice'

    def _card_frame(self, card, colour, chosen):
        """A PLAY card's edge: lit in its colour while chosen, and its bar down the left."""
        if chosen:
            gfx.blit(screen, edge_glow(card.w, card.h, colour, 40), card.topleft)
            gfx.rect(screen, colour, card, 2, border_radius=4)
        else:
            gfx.rect(screen, CARD_EDGE, card, 1, border_radius=4)
        gfx.rect(screen, colour if chosen else tuple(c // 2 for c in colour), (card.x, card.y + 8, 3, card.h - 16))

    def _draw_play_tabs(self):
        """RUN and HUNT beside PLAY's heading: the page open is lit, brighter while the cursor is on it."""
        focused = self._mode_choice == 'tabs'
        for tab, rect in self._tab_rects().items():
            colour, on = self.TAB_RGB[tab], tab == self.play_tab()
            if on:
                gfx.blit(screen, edge_glow(rect.w, rect.h, colour, 34 if focused else 16), rect.topleft)
            gfx.rect(screen, colour if on else CARD_EDGE, rect, 2 if on else 1, border_radius=4)
            word = MenuSystem.row_text(tab.upper(), 28, colour if on else (140, 140, 160))
            gfx.blit(screen, word, word.get_rect(center=rect.center))

    def hunt_level_line(self, level=None):
        """What the level row means on the HUNT page, from DIFFICULTY."""
        level = level or self.settings.get('difficulty', 'normal')
        return f"How good the bot runners are: a hunt scores x{DIFFICULTY[level]['score']:g}."

    def _draw_hunt_page(self):
        """The HUNT page: PHANTOM HUNT and LEARN THE PHANTOM as cards, and under them the RUNNERS
        row, a box for each count with its best at the level chosen."""
        level, n = self.settings.get('difficulty', 'normal'), self.hunt_runners()
        cards = self._hunt_cards()
        card, chosen = cards['hunt'], self._mode_choice == 'hunt'
        self._card_frame(card, self.HUNT_RGB, chosen)
        title = self.card_title("PHANTOM HUNT", self.HUNT_RGB, card)
        gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
        best = hunt.best(self.stats, n, level)
        foot = (text_surface(f"Best: {best:,} pts", 30, NEON_YELLOW) if best is not None
                else text_surface("Not hunted yet", 28, (150, 150, 165)))
        self._draw_card_body('hunt', card, self.HUNT_RGB, chosen, "You are the Phantom",
                             [f"{HUNT_ROUND_S:g} s to catch all you can;", "a runner caught comes back."], foot)
        card, chosen = cards['learn'], self._mode_choice == 'learn'
        self._card_frame(card, self.LEARN_RGB, chosen)
        title = self.card_title("LEARN THE PHANTOM", self.LEARN_RGB, card)
        gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
        self._draw_card_body('learn', card, self.LEARN_RGB, chosen, "One move at a time",
                             ["Every move it has, on a", "bot runner: then catch it."], None)
        bar, chosen = self._hunt_bar(), self._mode_choice == 'runners'
        colour = NEON_CYAN
        self._card_frame(bar, colour, chosen)
        boxes = self._runner_boxes()
        first = boxes[HUNT_RUNNERS[0]]
        room = pygame.Rect(bar.x + 24, bar.y, first.x - bar.x - 48, bar.h)
        title = MenuSystem.row_text("RUNNERS", 52, colour)
        gfx.blit(screen, title, (room.centerx - title.get_width() // 2, bar.y + 52))
        for k, line in enumerate(("How many bots", "run from you")):
            surf = text_surface(line, self.CARD_TEXT_PX, (205, 205, 222))
            gfx.blit(screen, surf, (room.centerx - surf.get_width() // 2, bar.y + 118 + k * 28))
        t = pygame.time.get_ticks() / 1000
        for count, box in boxes.items():
            on = count == n
            gfx.rect(screen, (14, 14, 28), box, border_radius=4)
            scene = pygame.Rect(box.x + 2, box.y + 2, box.w - 4, box.h - 66)
            play_cards.draw_pack(self, sys.modules[__name__], scene, t, count, colour)
            if not on:
                gfx.blit(screen, alpha_rect(box.w, box.h, (8, 8, 18, 130), 4), box.topleft)
            else:
                gfx.blit(screen, edge_glow(box.w, box.h, colour, 30 if chosen else 14), box.topleft)
            gfx.rect(screen, colour if on else CARD_EDGE, box, 2 if on else 1, border_radius=4)
            name = text_surface(f"{count} RUNNER{'S' if count > 1 else ''}", 26,
                                (240, 240, 250) if on else (150, 150, 165))
            gfx.blit(screen, name, (box.centerx - name.get_width() // 2, box.bottom - 60))
            mine = hunt.best(self.stats, count, level)
            sub = text_surface(f"Best {mine:,}" if mine is not None else "Not hunted yet", 22,
                               NEON_YELLOW if on and mine is not None else (140, 140, 160))
            gfx.blit(screen, sub, (box.centerx - sub.get_width() // 2, box.bottom - 30))

    def card_scene_rect(self, card):
        """Where a PLAY card's live scene goes: its left, under the title."""
        return pygame.Rect(card.x + 14, card.y + self.CARD_BODY_TOP, self.CARD_SCENE_W,
                           card.h - self.CARD_BODY_TOP - 12)

    def card_words_rect(self, card):
        """Where a PLAY card's words go: beside its scene."""
        scene = self.card_scene_rect(card)
        return pygame.Rect(scene.right + 14, scene.y, card.right - 14 - (scene.right + 14), scene.h)

    def _draw_card_body(self, which, card, colour, chosen, tagline, lines, foot):
        """A PLAY card under its title: the live scene on the left (dimmed while another card is
        chosen), and beside it the tagline, a line or two, and the footer."""
        scene = self.card_scene_rect(card)
        gfx.rect(screen, (14, 14, 28), scene, border_radius=4)
        play_cards.draw(self, sys.modules[__name__], which, scene, pygame.time.get_ticks() / 1000, colour,
                        datetime.date.fromisoformat(daily_date()))
        if not chosen:
            gfx.blit(screen, alpha_rect(scene.w, scene.h, (8, 8, 18, 120), 4), scene.topleft)
        gfx.rect(screen, colour if chosen else CARD_EDGE, scene, 1, border_radius=4)
        words = self.card_words_rect(card)
        sub = text_surface(tagline, 30, (225, 225, 238))
        gfx.blit(screen, sub, (words.centerx - sub.get_width() // 2, words.y + 2))
        y = card.y + self.CARD_LINES_TOP
        for line in lines:
            surf = text_surface(line, self.CARD_TEXT_PX, (205, 205, 222))
            gfx.blit(screen, surf, (words.centerx - surf.get_width() // 2, y))
            y += 28
        if foot is not None:
            gfx.blit(screen, foot, (words.centerx - foot.get_width() // 2, card.bottom - self.CARD_FOOT_UP))
        return words

    def _draw_modes(self):
        """PLAY: the modes as cards, the tutorial under them and the missions under that --
        on plates, over the menu's city, under the column's heading.  The cards were boxes with
        coloured outlines over a flat grid under a centred title."""
        self.menu.draw_page(screen, chase=False)        # the missions reach down over the street
        hunting = self.play_tab() == 'hunt'
        self.modes_menu.draw_heading(screen, "PLAY", "YOU ARE THE PHANTOM" if hunting else "WHO CHASES YOU?")
        self._draw_play_tabs()
        if hunting:
            self._draw_hunt_page()
            self._draw_difficulty_row()
            self._draw_back_strip(self.modes_keys())
            return
        best = self.stats.get('best_by_mode', {})
        for mode, card in self._mode_cards().items():
            name, colour, tagline, lines = MODE_INFO[mode]
            chosen = mode == self._mode_choice
            if chosen:
                gfx.blit(screen, edge_glow(card.w, card.h, colour, 40), card.topleft)
                gfx.rect(screen, colour, card, 2, border_radius=4)
            else:
                gfx.rect(screen, CARD_EDGE, card, 1, border_radius=4)
            bar = colour if chosen else tuple(c // 2 for c in colour)
            gfx.rect(screen, bar, (card.x, card.y + 8, 3, card.h - 16))
            title = self.card_title(name, colour, card)
            gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
            if mode in best:
                foot = text_surface(f"Best: {best[mode]:,} m", 30, NEON_YELLOW)
            else:
                foot = text_surface("Not run yet", 28, (150, 150, 165))
            self._draw_card_body(mode, card, colour, chosen, tagline, lines, foot)
        self._draw_tutorial_tile()
        self._draw_daily_tile()
        self._draw_difficulty_row()
        self._draw_back_strip(self.modes_keys())

    def _draw_daily_tile(self):
        """The Daily Run on PLAY: one level a day, and how today has gone."""
        card, chosen = self._daily_tile(), getattr(self, '_mode_choice', None) == 'daily'
        colour = NEON_ORANGE
        if chosen:
            gfx.blit(screen, edge_glow(card.w, card.h, colour, 40), card.topleft)
            gfx.rect(screen, colour, card, 2, border_radius=4)
        else:
            gfx.rect(screen, CARD_EDGE, card, 1, border_radius=4)
        gfx.rect(screen, colour if chosen else tuple(c // 2 for c in colour), (card.x, card.y + 8, 3, card.h - 16))
        title = MenuSystem.row_text("DAILY RUN", 52, colour)
        gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
        d = self.daily_today()
        lines = [f"Today's best: {d['best_m']:,} m" if d['attempts'] else "Not run today yet.",
                 f"Streak: {self.streak_days()} days"]
        foot = text_surface("In development", 26, (150, 150, 165))
        self._draw_card_body('daily', card, colour, chosen, "One level a day", lines, foot)

    # ---- CHALLENGES: the missions, the daily streak and the feats, each with its reward ------------

    def open_challenges(self):
        self.state = STATE_CHALLENGES

    def streak_days(self):
        """Days in a row the Daily Run has been played, still alive: played today or yesterday."""
        d = self.daily_today()
        today = datetime.date.fromisoformat(d['date'])
        alive = (today.isoformat(), (today - datetime.timedelta(days=1)).isoformat())
        return d['streak'] if d['last_day'] in alive else 0

    def _challenge_plates(self):
        """Where CHALLENGES puts its three plates: missions, the streak, the feats."""
        left, right, top = MenuSystem.MENU_LEFT, WIDTH - MenuSystem.MENU_LEFT, 172
        split = left + 720
        return {'missions': pygame.Rect(left, top, 700, 250),
                'streak': pygame.Rect(split, top, right - split, 250),
                'feats': pygame.Rect(left, top + 268, right - left, HEIGHT - 56 - (top + 268))}

    FEAT_ROW_H = 44

    def _feat_cells(self, plate):
        """Where each feat goes on the FEATS plate, in the roster's order down each column: as few
        columns as hold them all inside it (two for the first seven, three once there are more)."""
        n, top = len(unlocks.FEATS), plate.y + 46
        cols = next(c for c in range(2, n + 1) if top + -(-n // c) * self.FEAT_ROW_H <= plate.bottom - 4)
        rows = -(-n // cols)
        col_w = (plate.w - 44) // cols
        return [pygame.Rect(plate.x + 22 + (i // rows) * col_w, top + (i % rows) * self.FEAT_ROW_H, col_w, self.FEAT_ROW_H)
                for i in range(n)]

    def _challenge_plate(self, rect, title, colour):
        gfx.rect(screen, CARD_EDGE, rect, 1, border_radius=4)
        gfx.rect(screen, colour, (rect.x, rect.y + 8, 3, rect.h - 16))
        gfx.blit(screen, text_surface(title, 22, colour), (rect.x + 22, rect.y + 12))

    def _draw_challenges(self):
        self.menu.draw_page(screen, chase=False)
        done = sum(unlocks.have(self.stats, f) >= f.need for f in unlocks.FEATS)
        self.menu.draw_heading(screen, "CHALLENGES",
                               f"RANK {self.missions['rank']}   {done} OF {len(unlocks.FEATS)} FEATS", scrim=False)
        plates = self._challenge_plates()
        m = plates['missions']
        self._challenge_plate(m, "MISSIONS", (200, 190, 120))
        self._draw_missions_panel(m.y + 46, left=m.x + 22, width=m.w - 44, px=24)
        s = plates['streak']
        self._challenge_plate(s, "DAILY STREAK", NEON_ORANGE)
        days = self.streak_days()
        big = text_surface(f"{days} DAYS", 52, NEON_ORANGE if days else (150, 150, 165))
        gfx.blit(screen, big, (s.x + 22, s.y + 44))
        d = self.daily_today()
        today = ("Played today: kept." if d['last_day'] == d['date'] else
                 "Run the Daily today to keep it." if days else "Run the Daily today to start one.")
        lines = [today,
                 f"The first Daily Run of a day pays {DAILY_STREAK_COINS} coins for every day kept, "
                 f"up to {DAILY_STREAK_COINS * DAILY_STREAK_CAP_DAYS} at {DAILY_STREAK_CAP_DAYS} days."]
        y = s.y + 110
        for line in lines:
            for piece in self._wrap(line, 21, s.w - 44):
                gfx.blit(screen, text_surface(piece, 21, (205, 205, 222)), (s.x + 22, y))
                y += 25
            y += 8
        f = plates['feats']
        self._challenge_plate(f, "FEATS", NEON_PURPLE)
        reward = text_surface("Each one earns a character for the LOCKER", 20, (150, 150, 180))
        gfx.blit(screen, reward, (f.right - reward.get_width() - 22, f.y + 14))
        cells = self._feat_cells(f)
        col_w = cells[0].w
        words_size = 19 if len(set(c.x for c in cells)) < 3 else 17
        for feat, cell in zip(unlocks.FEATS, cells):
            x, y = cell.topleft
            earned = unlocks.have(self.stats, feat) >= feat.need
            icon = (round(skins.SKIN_W * 0.52), round(skins.SKIN_H * 0.52))
            body = skins.skin_frame(feat.character, 'run', 0, out=icon)
            if not earned:
                body = body.copy()
                body.set_alpha(90)
            gfx.blit(screen, body, (x - 6, y - 6))
            name = text_surface(feat.character.upper(), 22, NEON_PURPLE if earned else (160, 150, 190))
            gfx.blit(screen, name, (x + icon[0] + 8, y))
            words = text_surface(feat.words, words_size, (205, 205, 222) if not earned else (150, 150, 170))
            gfx.blit(screen, words, (x + icon[0] + 8, y + 22))
            state = text_surface("EARNED" if earned else unlocks.how_far(self.stats, feat), 19,
                                 NEON_GREEN if earned else NEON_YELLOW)
            gfx.blit(screen, state, (x + col_w - state.get_width() - 20, y + 2))
        on_pad = self.input.last_device == 'pad'
        self._draw_back_strip([(pad.label('b', self.input.pad_family()) if on_pad else "ESC", "BACK")])

    DIFFICULTY_RGB = {'easy': NEON_GREEN, 'normal': NEON_CYAN, 'hard': NEON_RED}

    def _draw_difficulty_row(self):
        """DIFFICULTY  EASY  NORMAL  HARD, above the cards: UP reaches it, LEFT / RIGHT change it."""
        focused = self._mode_choice == 'difficulty'
        chosen = self.settings.get('difficulty', 'normal')
        rects = self._difficulty_rects()
        first = rects[DIFFICULTIES[0]]
        word = text_surface("DIFFICULTY", 22, (230, 230, 240) if focused else (160, 160, 180))
        gfx.blit(screen, word, (first.x - word.get_width() - 16, first.centery - word.get_height() // 2))
        for level, rect in rects.items():
            colour = self.DIFFICULTY_RGB[level]
            on = level == chosen
            if on:
                gfx.blit(screen, edge_glow(rect.w, rect.h, colour, 30 if focused else 14), rect.topleft)
            gfx.rect(screen, colour if on else CARD_EDGE, rect, 2 if on and focused else 1, border_radius=4)
            tag = text_surface(self.difficulty_tag(level), 22, colour if on else (140, 140, 160))
            gfx.blit(screen, tag, tag.get_rect(center=rect.center))
        if focused:
            words = self.hunt_level_line() if self.play_tab() == 'hunt' else self.difficulty_line()
            line = text_surface(words, 22, self.DIFFICULTY_RGB[chosen])
            gfx.blit(screen, line, (rects[DIFFICULTIES[-1]].right - line.get_width(), first.y - 30))

    def _draw_tutorial_tile(self):
        card, chosen = self._tutorial_tile(), getattr(self, '_mode_choice', None) == 'tutorial'
        if chosen:
            gfx.blit(screen, edge_glow(card.w, card.h, NEON_GREEN, 40), card.topleft)
            gfx.rect(screen, NEON_GREEN, card, 2, border_radius=4)
        else:
            gfx.rect(screen, CARD_EDGE, card, 1, border_radius=4)
        gfx.rect(screen, NEON_GREEN if chosen else (40, 130, 70), (card.x, card.y + 8, 3, card.h - 16))
        title = MenuSystem.row_text("TUTORIAL", 52, NEON_GREEN)
        gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
        words = self._draw_card_body('tutorial', card, NEON_GREEN, chosen, "Every move, safely",
                                     ["One move at a time;", "nothing ends the run."], None)
        if self.tutorial_done:
            # A tick drawn, not typed: the font has no check mark
            done = text_surface("DONE", 26, NEON_GREEN)
            x = words.centerx - done.get_width() // 2 + 16
            fy = card.bottom - 40
            gfx.blit(screen, done, (x, fy))
            cy = fy + done.get_height() // 2
            gfx.lines(screen, NEON_GREEN, False, [(x - 30, cy), (x - 23, cy + 7), (x - 10, cy - 8)], 3)
        else:
            foot = text_surface("Start here", 26, NEON_YELLOW)
            gfx.blit(screen, foot, (words.centerx - foot.get_width() // 2, card.bottom - 40))

    def _quality_help_lines(self):
        """Each quality as the resolution it draws on this screen, which says more than a name."""
        full = True                             # always fullscreen
        sizes = {q: quality_size(q, full) for q in QUALITY_ORDER}
        what = {'performance': "the least work, for an older computer, and the softest picture",
                'balanced': "sharper, and still 60 frames a second on most computers",
                'sharp': "every pixel your screen can show: the crispest, and the most work"}
        lines = ["How many pixels the game draws each frame, before it is stretched to fill "
                 + ("the screen." if full else "the window.")]
        lines += [f"{q.upper()}  {w}x{h}: {what[q]}." for q, (w, h) in sizes.items()]
        if len(set(sizes.values())) < len(sizes):
            lines.append("Where two are the same size, this screen has no more pixels to give.")
        lines.append("A new quality needs a restart: it takes effect the next time the game starts.")
        return lines

    def _setting_help_lines(self, key):
        if key == 'render_quality':
            return self._quality_help_lines()
        return [SETTING_HELP.get(key, "")]

    def _setting_help_rows(self, key):
        """The help card's text for *key*, wrapped: (line, which paragraph it is in)."""
        paragraphs = [text for text in self._setting_help_lines(key) if text]
        font = get_font(22)
        return [(line, i) for i, text in enumerate(paragraphs)
                for line in wrap_text(font, text, WIDTH - self.SETTING_HELP_X - 48)]

    # ---- reset progress ---------------------------------------------------------

    def _press_reset(self):
        """The first press arms it and a second erases.  Moving off the row disarms it."""
        if self._reset_armed:
            self.reset_progress()
            self._reset_armed = False
            self.settings_menu.buttons['reset']['text'] = "PROGRESS ERASED"
        else:
            self._reset_armed = True
            self.settings_menu.buttons['reset']['text'] = "CONFIRM: ERASE ALL?"

    def _load_bests(self):
        """Each difficulty's own best.  A save from before they were kept apart gives its best to the
        level the run history says it was set on, else NORMAL's: a best is never lost.  (Under old
        scoring, high_score is 0 here and every level starts afresh.)"""
        bests = dict.fromkeys(DIFFICULTIES, 0)
        saved = self.save_data.get('high_score_by_level')
        if self.high_score and isinstance(saved, dict):
            bests.update({lv: int(saved[lv]) for lv in DIFFICULTIES if isinstance(saved.get(lv), (int, float))})
        elif self.high_score:
            level = next((r['level'] for r in reversed(history.read(RUNS_FILE))
                          if r.get('score') == self.high_score and r.get('level') in bests), 'normal')
            bests[level] = self.high_score
        self.high_score = max(self.high_score, *bests.values())
        return bests

    def _disarm_reset(self):
        self._reset_armed = False
        self.settings_menu.buttons['reset']['text'] = "RESET PROGRESS"

    def reset_progress(self):
        """Erase coins, purchases, high scores and stats.  Settings and bindings stay."""
        self.total_coins = 0
        self.high_score = self.legacy_high_score = 0
        self.high_scores = dict.fromkeys(DIFFICULTIES, 0)
        self.owned_abilities.clear()          # the sim holds this same dict
        self.owned_abilities.update(STARTER_LOADOUT)   # a new player's start: every move, as a new save has
        self.stats = dict(DEFAULT_STATS)
        self.missions = missions.fresh()      # the rank is worth score: it goes too
        self.daily, self.daily_history = {}, {}
        self.save_modified = False            # a fresh start in every way
        self._save(bank_coins=False)

    # ---- controls ------------------------------------------------------------------

    def open_controls(self):
        self._rebinding = self._pad_rebinding = None
        self._controls_message = ""
        # The controller page first when a controller is connected
        self._controls_view = 'controller' if any(True for _ in self.input.pads()) else 'keyboard'
        self._refresh_control_labels()
        self.controls_menu.reset_hover()
        self.pad_menu.reset_hover()
        self.state = STATE_CONTROLS

    def show_controls(self, view):
        self._rebinding = self._pad_rebinding = None
        self._controls_message = ""
        self._controls_view = view
        self._controls_menu_now().reset_hover()
        self._refresh_control_labels()

    def _controls_menu_now(self):
        return self.pad_menu if self._controls_view == 'controller' else self.controls_menu

    def close_controls(self):
        self._rebinding = self._pad_rebinding = None
        self._refresh_control_labels()
        self._save(bank_coins=False)
        self.state = STATE_SETTINGS

    def start_rebind(self, action):
        self._rebinding = action
        self._controls_message = ""
        self._refresh_control_labels()

    def finish_rebind(self, key):
        """Take the key pressed while an action waits for one.  ESC cancels."""
        action, self._rebinding = self._rebinding, None
        if key != pygame.K_ESCAPE:
            if self.input.rebind(action, key):
                self._save(bank_coins=False)
            else:
                self._controls_message = f"{key_label(key)} is kept for menus, pausing and sound"
        self._refresh_control_labels()

    def start_pad_rebind(self, action):
        if not any(True for _ in self.input.pads()):
            self._controls_message = "Connect a controller to remap it"
            return
        self._pad_rebinding = action
        self._controls_message = ""
        self.input.begin_capture()          # the press that chose the action does not count
        self._refresh_control_labels()

    def _poll_pad_rebind(self):
        control = self.input.capture()
        if control is not None:
            self.finish_pad_rebind(control)

    def finish_pad_rebind(self, control):
        """Take the control pressed while an action waits for one.  START is kept for pausing."""
        action, self._pad_rebinding = self._pad_rebinding, None
        if control is not None:
            if self.input.rebind_pad(action, control):
                self._save(bank_coins=False)
            else:
                why = pad.RESERVED_WHY.get(control, "is kept")
                self._controls_message = f"{pad.label(control, self.input.pad_family())} {why}"
        self._refresh_control_labels()

    def reset_pad_bindings(self):
        self.input.pad_bindings = dict(pad.PAD_DEFAULTS)
        self._pad_rebinding = None
        self._controls_message = ""
        self._refresh_control_labels()
        self._save(bank_coins=False)

    def action_label(self, action, short=False):
        """The key or button for *action*, on whatever the player is using; *short* names a key as
        its keycap prints it (the HUD's keycaps)."""
        name = short_key_label if short else key_label
        if action == 'breakthrough':                # not rebindable yet: B, on a keyboard or a pad
            on_pad = self.input.last_device == 'pad' and any(True for _ in self.input.pads())
            if not on_pad:
                return name(BREAKTHROUGH_KEY)
            return pad.label(pad.BREAKTHROUGH, self.input.pad_family())
        if self.input.last_device == 'pad' and any(True for _ in self.input.pads()):
            return self.input.pad_label(action)
        return name(self.input.bindings[action])

    def reset_bindings(self):
        self.input.bindings = dict(DEFAULT_BINDINGS)
        self._rebinding = None
        self._controls_message = ""
        self._refresh_control_labels()
        self._save(bank_coins=False)

    def _refresh_control_labels(self):
        for action in ACTIONS:
            key = "PRESS A KEY" if self._rebinding == action else key_label(self.input.bindings[action])
            self.controls_menu.buttons[action]['text'] = f"{ACTION_LABELS[action]}: {key}"
            button = "PRESS A BUTTON" if self._pad_rebinding == action else self.input.pad_label(action)
            self.pad_menu.buttons[action]['text'] = f"{ACTION_LABELS[action]}: {button}"

    def open_stats(self):
        self.stats_menu.reset_hover()
        # Read once, here: the history is a file, and the screen draws 60 times a second
        self._stats_rows = history.read(RUNS_FILE)
        self._stats_opened_ms = pygame.time.get_ticks()
        self.state = STATE_STATS

    def _track_run(self, events):
        """Keep this run's stats for the missions, and pay any mission it has just finished."""
        r, p = self.run_stats, self.player
        metres = int(p.distance / PX_PER_M)
        r['distance'] = metres
        r['coins'] = p.coins_collected
        r['combo'] = p.best_combo
        r['stuns'] = self.enemy.stun_count + (self.sim.echo.stun_count if self.sim.echo else 0)
        r['perfect'] += 1 if events['perfect'] else 0
        r['district'] = self.sim.district + 1
        r['pads'] = self.sim.pads_taken
        r['vent_s'] = self.sim.vent_frames // 60
        r['powerups'] = self.sim.powerups_taken
        r['smashes'] = self.sim.bulkheads_broken
        if self.settings['mode'] == 'hunter':
            r['hunter_distance'] = metres
        if events['setpiece'] == ('start', 'ambush'):
            self._ambush_watch = (self.enemy.contact_count, self.game_time)
        if self._ambush_watch is not None:
            catches, since = self._ambush_watch
            if self.enemy.contact_count > catches or self.game_time - since > 8:
                self._ambush_watch = None                   # caught, or it never came
            elif self.enemy.world_x < p.world_x - 60:
                r['ambush_clean'] += 1                      # past it, untouched
                self._ambush_watch = None
        if self.sim.frame % 15 == 0:
            self._pay_missions()

    def _moves_owned(self):
        """The moves this player has, for which missions can be offered."""
        p = self.player
        return {m: 1 for m in Player.MOVE_FLAGS if (p is not None and p.has_move(m)) or self.owned_abilities.get(m)}

    def _pay_missions(self):
        done, ranks = missions.check(self.missions, self.run_stats, self.stats, self._moves_owned())
        for text, coins in done:
            self.total_coins += coins
            line = f"MISSION COMPLETE: {text}   +{coins} coins"
            self._mission_news.append((line, NEON_GREEN, self.game_time))
            self.__dict__.setdefault('_news_badges', {})[line] = ('mission', text, coins)
            self.sound.play('level_up')
        for rank, coins in ranks:
            self.total_coins += coins
            bonus = round(100 * missions.score_bonus(rank))
            line = f"RANK {rank}!   score +{bonus}%   +{coins} coins"
            self._mission_news.append((line, NEON_YELLOW, self.game_time))
            self.__dict__.setdefault('_news_badges', {})[line] = ('rank', (f"RANK {rank}!", f"SCORE +{bonus}%"), coins)
        if done or ranks:
            self._run_completed = getattr(self, '_run_completed', []) + [t for t, _ in done]
            self._run_ranks = getattr(self, '_run_ranks', []) + [r for r, _ in ranks]

    MISSION_NEWS_S = 3.0

    # A mission's badge: it pops in, holds, then shrinks to its medal and flies to the corner
    BADGE_POP_S, BADGE_FLY_AT_S, BADGE_FLY_S = 0.2, 2.3, 0.6
    BADGE_MEDAL, DOCK_MEDAL, DOCK_STEP = 46, 22, 26

    def mission_badge(self, line):
        """(kind, words, coins) for a line of mission news shown as a badge, or None."""
        badge = self.__dict__.get('_news_badges', {}).get(line)
        if badge is None:
            return None
        kind, words, coins = badge
        return kind, words if isinstance(words, str) else "   ".join(words), coins

    def mission_medals(self):
        """The kinds of the badges docked in the corner this run, in the order they landed."""
        return list(self.__dict__.get('_mission_medals', []))

    def _dock_at(self, i):
        """Where the *i*-th medal docks: a row under the status strip and the Reversal's meter."""
        layout = self.__dict__.get('_hud_layout')
        rects = [layout.rects[k] for k in ('strip', 'left') if layout is not None and k in layout.rects]
        sup = self.__dict__.get('_super_rect')
        if sup is not None:
            rects.append(sup)
        top = max((r.bottom for r in rects), default=150) + 8
        return 14 + self.DOCK_MEDAL / 2 + i * self.DOCK_STEP, top + self.DOCK_MEDAL / 2

    def _draw_mission_news(self):
        """A mission finished mid-run: its badge under the HUD (or a line, for other news), then the
        next.  A badge then flies to the corner and stays there, a medal, for the rest of the run.

        Three stacked at once used to land on top of the Phantom's ability
        banner.  They queue instead: the one being shown keeps its place and the
        rest wait, which is also how they read -- one thing finished, then another.
        """
        badges = self.__dict__.setdefault('_news_badges', {})
        medals = self.__dict__.setdefault('_mission_medals', [])
        for text, _, since in self._mission_news:
            if self.game_time - since >= self.MISSION_NEWS_S and text in badges:
                medals.append(badges.pop(text)[0])      # it has flown: docked
        self._mission_news = [n for n in self._mission_news
                              if self.game_time - n[2] < self.MISSION_NEWS_S]
        for i, kind in enumerate(medals):
            hud.blit_centred(screen, hud.medal(kind, self.DOCK_MEDAL), self._dock_at(i))
        if self._banner_now != 'mission' or not self._mission_news:
            return
        text, colour, since = self._mission_news[0]
        age = self.game_time - since
        badge = badges.get(text)
        if badge is not None:
            self._draw_badge(badge, colour, age, self._dock_at(len(medals)))
        else:
            alpha = int(255 * min(1.0, age / 0.2, (self.MISSION_NEWS_S - age) / 0.5)) // 16 * 16
            if alpha > 0:
                surf = text_surface(text, 30, colour, alpha)
                gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, 118))
        # whatever is behind it in the queue waits rather than expiring unseen
        now = self.game_time
        self._mission_news[1:] = [(t, c, now) for t, c, _ in self._mission_news[1:]]

    def _draw_badge(self, badge, colour, age, dock):
        """The badge: its medal, MISSION COMPLETE (or the rank) over the mission's words, and the
        coins it paid; popping in, holding, then its plate fading as the medal flies to *dock*."""
        kind, words, coins = badge
        head, body_words = ("MISSION COMPLETE", words) if kind == 'mission' else words
        title = text_surface(head, 18, colour)
        body = text_surface(body_words, 24, WHITE)
        paid = text_surface(f"+{coins:,}", 24, NEON_YELLOW)
        m, pad = self.BADGE_MEDAL, 14
        coin_w = 24 + 6 + paid.get_width()
        w = pad + m + 12 + max(title.get_width(), body.get_width()) + 20 + coin_w + pad
        h = 66
        x, y = WIDTH // 2 - w // 2, 112
        medal_at = (x + pad + m / 2, y + h / 2)
        fly = max(0.0, (age - self.BADGE_FLY_AT_S) / self.BADGE_FLY_S)
        if fly >= 1:
            return
        pop = min(1.0, age / self.BADGE_POP_S)
        swell = 1 + 0.25 * (1 - hud.out_cubic(pop))     # it lands from a little bigger
        plate_a = 1.0 - min(1.0, fly / 0.25)            # the plate goes as the medal leaves it
        if plate_a > 0:
            card = gfx.surface((w, h), pygame.SRCALPHA)
            gfx.rect(card, (10, 12, 26, 235), (0, 0, w, h), border_radius=12)
            gfx.rect(card, colour, (0, 0, w, h), 3, border_radius=12)
            tx = pad + m + 12
            gfx.blit(card, title, (tx, 9))
            gfx.blit(card, body, (tx, 9 + title.get_height() + 2))
            cx = w - pad - coin_w
            coin_art.draw(card, cx + 12, h // 2, r=11, lit=False)
            gfx.blit(card, paid, (cx + 30, h // 2 - paid.get_height() // 2))
            if pop < 1:
                card = gfx.wrap(pygame.transform.smoothscale(card, gfx.sized((w * swell, h * swell))))
            card.set_alpha(int(255 * min(pop * 1.6, 1.0) * plate_a))
            gfx.blit(screen, card, (WIDTH / 2 - card.get_width() / 2, y + h / 2 - card.get_height() / 2))
        e = fly * fly * (3 - 2 * fly)                   # eased both ends
        mx = medal_at[0] + (dock[0] - medal_at[0]) * e
        my = medal_at[1] + (dock[1] - medal_at[1]) * e + 36 * math.sin(math.pi * e)   # dips under the HUD's plates
        size = round((m + (self.DOCK_MEDAL - m) * e) * (swell if pop < 1 else 1.0))
        hud.blit_centred(screen, hud.medal(kind, size), (mx, my))

    def _draw_missions_panel(self, top, completed=(), left=None, width=660, px=26):
        """The rank, what it is worth, and the set: each goal with its progress -- or DONE, or how
        many runs it has left before it rotates out.  Centred under the game-over card by
        default; *left* and *width* set it in a block."""
        m = self.missions
        x0 = WIDTH // 2 - width // 2 if left is None else left
        rank = m['rank']
        ranked_now = getattr(self, '_run_ranks', None) if self.state == STATE_GAME_OVER else None
        head = text_surface(f"RANK {rank}", 30 if px >= 26 else 26, NEON_YELLOW)
        gfx.blit(screen, head, (x0, top))
        worth = (f"score +{round(100 * missions.score_bonus(rank))}% in ordinary runs" if rank
                 else "finish all three to rank up: every rank adds 10% to your score")
        if ranked_now:                       # said on the heading's line: the card has no room for another
            worth = f"RANK UP THIS RUN!   {worth}"
        gfx.blit(screen, text_surface(worth, px - 4, NEON_GREEN if ranked_now else (170, 176, 200)),
                 (x0 + head.get_width() + 16, top + 6))
        done_count = sum(1 for g in m['set'] if g['done'])
        bar = pygame.Rect(x0 + width - 90, top + 12, 90, 8)
        for i in range(3):
            pip = pygame.Rect(bar.x + i * 31, bar.y, 28, bar.h)
            gfx.rect(screen, NEON_YELLOW if i < done_count else (50, 50, 70), pip, border_radius=3)
        y = top + 38
        run = self.run_stats if self.state in (STATE_GAME_OVER, STATE_PLAYING) else {}
        for goal in m['set']:
            key = goal['key']
            words = missions.text(m, key, self.stats)
            if goal['done']:
                line = text_surface(words, px, (120, 200, 140))
                tag = text_surface("DONE", px, NEON_GREEN)
            else:
                target = missions.target(m, key, self.stats)
                now = min(target, missions.progress(m, goal, run))
                line = text_surface(words, px, WHITE)
                tag = text_surface(f"{now:,} / {target:,}", px, NEON_CYAN)
                left_runs = missions.runs_left(goal)
                if left_runs <= 2:
                    note = text_surface(f"{left_runs} run{'s' if left_runs != 1 else ''} left", px - 6,
                                        (150, 150, 175))
                    gfx.blit(screen, note, (x0 + width - tag.get_width() - note.get_width() - 14,
                                            y + (tag.get_height() - note.get_height()) // 2))
            gfx.blit(screen, line, (x0, y))
            gfx.blit(screen, tag, (x0 + width - tag.get_width(), y))
            y += 28

    def _ghost(self):
        """Today's best Daily Run, as positions, while racing it; None otherwise."""
        if not getattr(self, 'ranked', False):
            return None
        return self._todays_ghost()

    def _todays_ghost(self):
        """Today's stored ghost, unless it was run under movement other than this build's."""
        if self.daily.get('date') != daily_date() or self.daily.get('movement') != MOVEMENT_VERSION:
            return None
        return self.daily.get('ghost') or None

    def ghost_gap_m(self):
        """How far ahead of today's best (negative: behind) the runner is right now."""
        ghost = self._ghost()
        if not ghost:
            return None
        gx = ghost[min(len(ghost) - 1, self._ghost_index())][0]
        return (self.player.world_x - gx) / PX_PER_M

    def _ghost_index(self):
        """The ghost's point for this frame: it recorded one every GHOST_EVERY frames from the second."""
        return max(0, self.sim.frame // GHOST_EVERY - 1)

    def _draw_ghost(self, cam_x):
        """Today's best run, racing alongside: a pale runner marked BEST."""
        ghost = self._ghost()
        if not ghost or not self.world_ready:
            return
        i = self._ghost_index()
        gx, gy = ghost[min(i, len(ghost) - 1)]
        sx = int(gx - cam_x)
        if not -40 < sx < WIDTH + 40:
            return
        ended = i >= len(ghost)
        w, h = self.player.width, self.player.height
        gfx.blit(screen, alpha_rect(w, h, (220, 230, 255, 40 if ended else 70), 8), (sx - w // 2, gy - h))
        gfx.rect(screen, (200, 220, 255), (sx - w // 2, gy - h, w, h), 1, border_radius=8)
        tag = text_surface("BEST ENDED HERE" if ended else "BEST", 22, (200, 220, 255))
        gfx.blit(screen, tag, (sx - tag.get_width() // 2, gy - h - 24))

    def _draw_best_post(self, cam_x, label=True):
        """A post at the player's best distance in this mode, or today's best on the Daily Run.

        The post is scenery and stays under the result card; its *label* is not,
        and used to land across the card's own "Best score" row.  The tutorial's
        course is not a run, so a best has no place on it.
        """
        if self.tutorial:
            return
        if getattr(self, 'ranked', False):
            best, colour = self.daily_today()['best_m'], NEON_YELLOW
        else:
            best = self.stats.get('best_by_mode', {}).get(self.settings['mode'], 0)
            colour = MODE_INFO[self.settings['mode']][1]
        if best <= 0:
            return
        sx = int(SPAWN_X + best * PX_PER_M - cam_x)
        if not -60 < sx < WIDTH + 60:
            return
        for y in range(GROUND_Y - 220, GROUND_Y, 16):          # dashed, so it reads as a marker
            gfx.line(screen, colour, (sx, y), (sx, y + 9), 3)
        if label:
            tag = text_surface(f"BEST {best:,} m", 24, colour)
            gfx.blit(screen, tag, (sx - tag.get_width() // 2, GROUND_Y - 248))

    def start_daily(self):
        self.start_game(ranked=True, intro=True)

    # ---- friends ------------------------------------------------------------------------
    # FRIENDS: a challenge for a friend (a new street, its code on the clipboard at the end),
    # a friend's to answer (their code pasted: their ghost races you), and local versus.  The
    # approved menu's PLAY WITH FRIENDS, ahead of its rooms (multiplayer design, 11 November).
    FRIENDS = ('new', 'paste', 'versus', 'online')
    FRIENDS_INFO = {
        'new': ("CHALLENGE", (0, 255, 255), "A FRIEND",
                ["A new street, one life,", "every move maxed out.", "At the end your run is a code:", "paste it to them."]),
        'paste': ("ANSWER", (255, 60, 200), "A FRIEND'S CODE",
                  ["Copy the code they sent,", "then pick this.", "Their ghost runs beside you", "on their street."]),
        'versus': ("VERSUS", (255, 200, 50), "ON THIS SCREEN",
                   ["2-4 players, a controller", "each (or the keyboard).", "Everyone is the Phantom", "once."]),
        'online': ("ONLINE", (57, 255, 20), "VERSUS, A PC EACH",
                   ["Host a room and send", "its code, or join one", "with a friend's code.", "Up to 4 players."]),
    }

    # ---- the player's name ----------------------------------------------------------------
    def start_naming(self):
        """SETTINGS > NAME: what is typed now is the name, until ENTER (or ESC, which keeps it)."""
        self._naming = clean_name(self.settings.get('player_name'))
        self._label_name()

    def _naming_key(self, event):
        """A key while the name is being typed.  True: it was the name's."""
        if event.type != pygame.KEYDOWN:
            return False
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
            if event.key != pygame.K_ESCAPE:
                self.settings['player_name'] = clean_name(self._naming)
                self._save(bank_coins=False)
            self._naming = None
        elif event.key == pygame.K_BACKSPACE:
            self._naming = self._naming[:-1]
        elif len(self._naming) < NAME_MAX and getattr(event, 'unicode', '') and event.unicode.upper() in NAME_CHARS:
            self._naming += event.unicode.upper()
        self._label_name()
        return True

    def _label_name(self):
        if 'player_name' not in self.settings_menu.buttons:
            return
        typing = getattr(self, '_naming', None)
        if typing is not None:
            text = f"NAME: {typing}_"
        else:
            text = f"NAME: {clean_name(self.settings.get('player_name')) or 'NOT SET'}"
        self.settings_menu.buttons['player_name']['text'] = text

    def open_friends(self):
        self._friends_note = None
        self.state = STATE_FRIENDS

    def friends_go(self, choice):
        """Do what the FRIENDS card *choice* says."""
        if choice == 'new':
            self.start_game(intro=True, challenge=challenges.Run(random.getrandbits(31)))
        elif choice == 'paste':
            try:
                ch = challenges.decode(challenges.paste())
            except challenges.ChallengeError as why:
                self._friends_note = (f"{why}.".upper(), NEON_RED)
                self.sound.play('click')
                return
            self.start_game(intro=True, challenge=challenges.Run(ch.seed, ch))
        elif choice == 'versus':
            self.handoff = 'versus'
        elif choice == 'online':
            self.handoff = 'online'
        elif choice == 'practice':
            self.handoff = 'practice'           # LEARN THE PHANTOM: you are the Phantom, a bot runs

    def _friend_cards(self):
        left, right, gap, h = MenuSystem.MENU_LEFT, WIDTH - MenuSystem.MENU_LEFT, self.MODES_GAP, 300
        w = (right - left - (len(self.FRIENDS) - 1) * gap) // len(self.FRIENDS)
        return {c: pygame.Rect(left + i * (w + gap), self.MODES_TOP, w, h) for i, c in enumerate(self.FRIENDS)}

    def _practice_bar(self):
        """LEARN THE PHANTOM, a bar under the FRIENDS cards across their width."""
        cards = list(self._friend_cards().values())
        return pygame.Rect(cards[0].x, cards[0].bottom + self.MODES_ROW_GAP, cards[-1].right - cards[0].x, 92)

    def _handle_friends_event(self, event):
        on_bar = self._friends_choice == 'practice'
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_DOWN, pygame.K_s) and not on_bar:
            self._friends_above, self._friends_choice = self._friends_choice, 'practice'
            self.sound.play('click')
            return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_UP, pygame.K_w) and on_bar:
            self._friends_choice = getattr(self, '_friends_above', self.FRIENDS[0])
            self.sound.play('click')
            return
        if on_bar and event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self._practice_bar().collidepoint(event.pos):
            self.sound.play('click')
            self.friends_go('practice')
            return
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                at = self.FRIENDS.index(self._friends_choice)
                self._friends_choice = self.FRIENDS[(at + step) % len(self.FRIENDS)]
                self.sound.play('click')
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.friends_go(self._friends_choice)
            return
        if event.type == pygame.MOUSEMOTION:
            for choice, rect in self._friend_cards().items():
                if rect.collidepoint(event.pos):
                    self._friends_choice = choice
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for choice, rect in self._friend_cards().items():
                if rect.collidepoint(event.pos):
                    self.sound.play('click')
                    self.friends_go(choice)
                    return

    def friends_keys(self):
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        if on_pad:                              # it named the arrow keys to someone holding a pad
            return [("D-PAD", "CHOOSE"), ("DOWN", "LEARN THE PHANTOM"),
                    (pad.label('a', family), "GO"), (pad.label('b', family), "BACK")]
        return [("LEFT / RIGHT", "CHOOSE"), ("DOWN", "LEARN THE PHANTOM"), ("ENTER", "GO"), ("ESC", "BACK")]

    CARD_TITLE_PAD = 14

    def card_title(self, name, colour, card):
        """A card's title, in the menus' face: 52 px, or as near it as fits inside the card
        (Audiowide is wider than the face before it, and CHALLENGE ran out to its edges)."""
        px = 52
        while px > 30 and MenuSystem.row_text(name, px, colour).get_width() > card.w - 2 * self.CARD_TITLE_PAD:
            px -= 2
        return MenuSystem.row_text(name, px, colour)

    def _draw_friends(self):
        """FRIENDS: three cards, as PLAY's are, and a line for a code that would not paste."""
        self.menu.draw_page(screen, chase=False)
        self.modes_menu.draw_heading(screen, "FRIENDS", "PLAY WITH YOUR FRIENDS")
        for choice, card in self._friend_cards().items():
            name, colour, tagline, lines = self.FRIENDS_INFO[choice]
            chosen = choice == self._friends_choice
            if chosen:
                gfx.blit(screen, edge_glow(card.w, card.h, colour, 40), card.topleft)
                gfx.rect(screen, colour, card, 2, border_radius=4)
            else:
                gfx.rect(screen, CARD_EDGE, card, 1, border_radius=4)
            gfx.rect(screen, colour if chosen else tuple(c // 2 for c in colour), (card.x, card.y + 8, 3, card.h - 16))
            title = self.card_title(name, colour, card)
            gfx.blit(screen, title, (card.centerx - title.get_width() // 2, card.y + 18))
            sub_line = text_surface(tagline, 28, (215, 215, 230))
            gfx.blit(screen, sub_line, (card.centerx - sub_line.get_width() // 2, card.y + 70))
            y = card.y + self.CARD_LINES_TOP + 10
            for line in lines:
                surf = text_surface(line, self.CARD_TEXT_PX, (205, 205, 222))
                gfx.blit(screen, surf, (card.centerx - surf.get_width() // 2, y))
                y += 30
        self._draw_practice_bar()
        if self._friends_note:
            words, colour = self._friends_note
            note = text_surface(words, 28, colour)
            top = self._practice_bar().bottom + 24
            gfx.blit(screen, note, (WIDTH // 2 - note.get_width() // 2, top))
        self._draw_back_strip(self.friends_keys())

    def _draw_practice_bar(self):
        bar, chosen = self._practice_bar(), self._friends_choice == 'practice'
        colour = (255, 60, 90)
        if chosen:
            gfx.blit(screen, edge_glow(bar.w, bar.h, colour, 40), bar.topleft)
            gfx.rect(screen, colour, bar, 2, border_radius=4)
        else:
            gfx.rect(screen, CARD_EDGE, bar, 1, border_radius=4)
        gfx.rect(screen, colour if chosen else (130, 40, 60), (bar.x, bar.y + 8, 3, bar.h - 16))
        title = MenuSystem.row_text("LEARN THE PHANTOM", 40, colour)
        gfx.blit(screen, title, (bar.x + 28, bar.centery - title.get_height() // 2))
        for k, line in enumerate(("Every move the Phantom has, one at a time,",
                                  "against a bot runner: then catch it.")):
            surf = text_surface(line, self.CARD_TEXT_PX, (205, 205, 222))
            gfx.blit(screen, surf, (bar.right - surf.get_width() - 28, bar.y + 18 + k * 30))

    def _finish_challenge(self):
        """A challenge run is over: it becomes a code, on the clipboard, to send."""
        ch = self.challenge
        metres = int(self.player.distance / PX_PER_M)
        code = ch.finish(clean_name(self.settings.get('player_name')), metres, self.score, VERSION)
        ch.copied = challenges.copy(code)
        ch.result = (metres, ch.won(metres))
        if not ch.copied:                       # no clipboard: the code is kept where it can be found
            try:
                with open(paths.resolve('challenge_code.txt'), 'w', encoding='utf-8') as f:
                    f.write(code + '\n')
            except OSError:
                pass

    def _challenge_card(self):
        """The result card's title and line for a challenge: (title, its colour, the line)."""
        ch = self.challenge
        metres, won = getattr(ch, 'result', (0, False))
        where = ("CODE COPIED: PASTE IT TO A FRIEND" if ch.copied else
                 "YOUR CODE IS IN challenge_code.txt, IN THE GAME'S DATA FOLDER")
        if ch.against is None:
            return "CHALLENGE SET", NEON_CYAN, f"{metres:,} m TO BEAT    {where}"
        them = (ch.against.name or "THEIR RUN").upper()
        return (("YOU WIN" if won else "THEY WIN"), (NEON_GREEN if won else NEON_RED),
                f"{metres:,} m  vs  {them} {ch.against.metres:,} m    {where}")

    def _draw_challenge_ghost(self, cam_x):
        """The run being answered, racing beside you: a pale runner with its name over it."""
        ch = self.challenge
        ghost = ch.ghost if ch is not None else None
        if ghost is None or not self.world_ready:
            return
        gp = ghost.player
        sx = int(gp.world_x - cam_x)
        pale = (200, 220, 255)
        name = (ch.against.name or "THEIR RUN").upper()
        if not -20 < sx < WIDTH + 20:
            # Off the screen: where it is, at the edge it is past, and how far
            gap = int(abs(gp.world_x - self.player.world_x) / PX_PER_M)
            ahead = sx > 0
            tag = text_surface(f"{name} {gap:,} m" + (" >" if ahead else ""), 22, pale)
            if not ahead:
                tag = text_surface(f"< {name} {gap:,} m", 22, pale)
            x = WIDTH - tag.get_width() - 12 if ahead else 12
            y = min(max(200, int(gp.y) - gp.height), GROUND_Y - 40)      # clear of the HUD's corners
            gfx.blit(screen, alpha_rect(tag.get_width() + 12, tag.get_height() + 6, (10, 12, 30, 170), 6), (x - 6, y - 3))
            gfx.blit(screen, tag, (x, y))
            return
        pose = runner_pose(gp.on_ground, gp.vy, gp.dash_timer > 0, gp.land_squash > 0)
        frame = int(gp.hover_phase) % RUNNER_FRAMES
        gfx.blit(screen, runner_frame(pale, (18, 18, 30), pale, pose, frame, 60 if ghost.ended else 120),
                 (sx - RUNNER_AX, int(gp.y) - RUNNER_AY))
        tag = text_surface(f"{name} ENDED HERE" if ghost.ended else name, 22, pale)
        left = min(max(6, sx - tag.get_width() // 2), WIDTH - tag.get_width() - 6)    # on screen
        gfx.blit(screen, tag, (left, int(gp.y) - gp.height - 30))

    def daily_today(self):
        """Today's record: best distance and score, attempts, and the streak of days played."""
        today = daily_date()
        d = self.daily if self.daily.get('date') == today else {}
        return {'date': today, 'best_m': d.get('best_m', 0), 'best_score': d.get('best_score', 0),
                'attempts': d.get('attempts', 0), 'streak': self.daily.get('streak', 0),
                'last_day': self.daily.get('last_day')}

    def _record_daily(self):
        """Fold a finished Daily Run into today's record and the streak."""
        today = daily_date()
        d = self.daily_today()
        metres = int(self.player.distance / PX_PER_M)
        yesterday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
        streak = d['streak'] if d['last_day'] == today else (d['streak'] + 1 if d['last_day'] == yesterday else 1)
        self._daily_new_best = metres > d['best_m']
        ghost = self._todays_ghost()
        stale = self.daily.get('date') == today and self.daily.get('ghost') and ghost is None
        if self._daily_new_best or stale:
            ghost = list(self._ghost_trace)                   # the run to beat, from now on
        # The streak pays on the day it is kept, and only on the first run of that day:
        # later attempts are for the leaderboard, not for the coins.
        self._daily_streak_reward = (DAILY_STREAK_COINS * min(streak, DAILY_STREAK_CAP_DAYS)
                                     if d['last_day'] != today else 0)
        self.total_coins += self._daily_streak_reward
        self.daily = {'date': today, 'best_m': max(d['best_m'], metres), 'best_score': max(d['best_score'], self.score),
                      'attempts': d['attempts'] + 1, 'streak': streak, 'last_day': today, 'ghost': ghost,
                      'movement': MOVEMENT_VERSION}
        history = dict(self.daily_history)
        history[today] = self.daily['best_m']
        self.daily_history = dict(sorted(history.items())[-DAILY_HISTORY_DAYS:])
        self.run_stats['daily'] = 1

    DEATH_WORDS: ClassVar[dict] = {'phantom': "CAUGHT", 'pit': "FELL", 'spikes': "SPIKED", 'bomb': "BOMBED",
                                   'cyber_gun': "SHOT", 'phantom_shot': "SHOT", 'laser_gate': "FRIED"}
    # The same causes in full, for the result card: the word is gone by the time it is up.
    DEATH_CAUSES: ClassVar[dict] = {'phantom': "Caught by the Phantom",
                                    'phantom_shot': "Shot down by the Phantom",
                                    'cyber_gun': "Shot down by the Cyber Gun",
                                    'bomb': "Caught in a bomb blast",
                                    'spikes': "Impaled on spikes",
                                    'laser_gate': "Fried by a laser gate",
                                    'pit': "Fell into the gap"}

    def _death_summary(self):
        """One line for the result card: what ended the run, where, and how long it lasted."""
        p = self.player
        cause = self.DEATH_CAUSES.get(p.last_hurt_by, "The run ended")
        where = districts.of_chunk(districts.chunk_at(p.world_x)).name
        return f"{cause}  \u2014  {where}, {int(self.game_time)} s"

    def _begin_death_moment(self):
        """The runner bursts apart and the world holds, before the result card or the continue prompt."""
        p = self.player
        self._dying = DEATH_MOMENT_FRAMES
        self._hitstop = 0
        if hasattr(self.sound, 'set_tension'):
            self.sound.set_tension(0.0)         # the chase is over: the pulse stops with it
        self._death_word = self.DEATH_WORDS.get(p.last_hurt_by, "DOWN")
        self._death_line = self._death_summary()
        self._death_cause = p.last_hurt_by if p.last_hurt_by in hud.CAUSES else None
        self._death_at = (p.world_x, min(p.y, GROUND_Y) - p.height // 2)
        x, y = self._death_at
        self.particles.emit(x, y, 26, NEON_CYAN, speed=(2, 7), life=(20, 40), size=(2, 5))
        self.particles.emit(x, y, 14, WHITE, speed=(1, 4), life=(15, 30), size=(2, 4))

    def _draw_death_moment(self):
        """Frozen frame, a ring spreading from where the runner fell, and the word for how."""
        self._draw_game(hide_player=True)
        age = 1 - self._dying / DEATH_MOMENT_FRAMES          # 0 -> 1
        x, y = self._death_at
        sx = int(x - self.camera.get_x())
        gfx.blit(screen, dim_overlay(int(90 * age)), (0, 0))
        radius = int(20 + age * 260)
        gfx.circle(screen, (255, 80, 110), (sx, int(y)), radius, max(1, int(6 * (1 - age))))
        alpha = int(255 * min(1.0, age * 3)) // 16 * 16
        if alpha:
            word = text_surface(self._death_word, 110, NEON_RED, alpha)
            gfx.blit(screen, word, (WIDTH // 2 - word.get_width() // 2, int(HEIGHT * 0.32)))

    def revive_allowed(self):
        """Continues are for ordinary runs; a ranked run, or a challenge, has one life."""
        return not self._rules_run()

    def _rules_run(self):
        """A run by the Daily Run's rules: the Daily Run itself, or a friend challenge."""
        return bool(getattr(self, 'ranked', False)) or getattr(self, 'challenge', None) is not None

    def _record_run(self):
        """Fold a finished run into the lifetime stats."""
        p, s = self.player, self.stats
        metres = int(p.distance / 50)
        s['runs'] += 1
        s['best_distance_m'] = max(s['best_distance_m'], metres)
        by_mode = s.setdefault('best_by_mode', {})
        by_mode[self.settings['mode']] = max(by_mode.get(self.settings['mode'], 0), metres)
        s['total_distance_m'] += metres
        s['coins_collected'] += p.coins_collected
        s['time_played_s'] += int(self.game_time)
        s['longest_run_s'] = max(s['longest_run_s'], int(self.game_time))
        s['continues_used'] += self.continues_used
        s['best_combo'] = max(s['best_combo'], p.best_combo)
        s['best_perfect_run'] = max(s['best_perfect_run'], self.run_stats['perfect'])
        s['best_district'] = max(s.get('best_district', 0), self.run_stats['district'])
        s['smashes'] = s.get('smashes', 0) + self.run_stats['smashes']
        self._new_feats = [] if self.characters_all else unlocks.newly(self._stats_at_start, s)
        self._record_history()

    def _record_history(self):
        """Append this run to the run history (phantom_chase/history.py).

        Everything here is read off the finished run rather than recomputed, and
        the write can fail without the player ever knowing: a missing line in the
        history is a cost worth paying to never end a run in a traceback.
        """
        p, r = self.player, self.run_stats
        moves = list(Player.MOVE_FLAGS)
        record = {
            'v': history.VERSION,
            'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
            'mode': 'daily' if getattr(self, 'ranked', False) else self.settings['mode'],
            'ranked': bool(getattr(self, 'ranked', False)),
            'seconds': round(self.game_time, 1),
            'distance_m': int(p.distance / PX_PER_M),
            'score': self.score,
            'cause': p.last_hurt_by,
            'cause_text': self.DEATH_CAUSES.get(p.last_hurt_by, "The run ended"),
            'district': r['district'],
            'district_name': districts.of_chunk(districts.chunk_at(p.world_x)).name,
            'coins': p.coins_collected,
            'best_combo': p.best_combo,
            'perfect': r['perfect'],
            'stuns': r['stuns'],
            'hits': dict(self._run_hits),
            'hits_total': sum(self._run_hits.values()),
            'pips_max': p.max_health,
            'continues': self.continues_used,
            'moves_at_start': [m for m in moves if m in self.sim.owned_abilities],
            'moves_earned': [],                   # nothing is earned in a run any more
            'abilities': dict(self.sim.owned_abilities),
            'skin': self.owned_abilities.get('skin'),
            'seed': self.sim.world_seed,          # the Daily Run's shared level; None otherwise
            'new_high_score': bool(getattr(self, '_new_high_score', False)),
            'missions_done': len(getattr(self, '_run_completed', ())),
            'rank': self.missions['rank'],
            'level': self.sim.play_level,         # the score is this level's share (DIFFICULTY)
        }
        history.append(record, RUNS_FILE)

    def _game_over(self):
        """End the run: keep the score breakdown, then high score, stats and save."""
        self.state = STATE_GAME_OVER
        self._gameover_focus = 'again'          # the button LEFT / RIGHT (or a stick) is on; ENTER takes it
        bank_was = self.total_coins             # the card pours what this run brings into the bank
        self._breakdown = score_breakdown(self.player, self.owned_abilities, self.sim.play_level)
        # Compared *before* saving: _save() raises the high score to this score,
        # which is why "NEW HIGH SCORE" could never appear.  Against this level's own best.
        self._new_high_score = self.score > self.high_scores.get(self.sim.play_level, 0)
        self._record_run()
        if getattr(self, 'ranked', False):
            self._record_daily()
        if self.challenge is not None:
            self._finish_challenge()
        self._pay_missions()
        missions.bank(self.missions, self.run_stats, self._moves_owned())
        self._save()
        self._pour = [bank_was, self.total_coins, None]     # from, to (as saved), and when the card opened
        self._go_at, self._go_break, self._go_settled = None, None, False   # the screen breaks when it is drawn

    # ---- GAME OVER: the screen breaks (screen_break.py), then the card builds itself -----------
    GAMEOVER_ROWS_AT_S = 0.3        # the title slams in this long after the screen cracks...
    GAMEOVER_ROW_GAP_S = 0.035      # ...each thing on the card after the one before (14 at most)...
    GAMEOVER_ROW_IN_S = 0.16        # ...each taking this long to arrive
    GAMEOVER_BUILT_S = 0.95         # the card whole and readable by here; the coin pour starts from it

    def gameover_age(self, t=None):
        """Seconds since the screen broke for the game-over card, or None once it is settled
        (a press skips straight there) or before the card is first drawn."""
        if getattr(self, '_go_settled', False) or getattr(self, '_go_at', None) is None:
            return None
        t = pygame.time.get_ticks() / 1000 if t is None else t
        return t - self._go_at

    def _settle_gameover(self):
        """A press while the screen breaks or the card builds (or before it is first drawn): the
        card is up, settled, at once."""
        if self.state == STATE_GAME_OVER:
            self._go_settled, self._go_break = True, None

    def _card_in(self, k):
        """How far the card's *k*-th thing has arrived, 0-1: they come in turn while the card builds."""
        age = self.gameover_age()
        if age is None:
            return 1.0
        return max(0.0, min(1.0, (age - self.GAMEOVER_ROWS_AT_S - k * self.GAMEOVER_ROW_GAP_S)
                            / self.GAMEOVER_ROW_IN_S))

    @staticmethod
    def _faded(img, u):
        img = img.copy()
        img.set_alpha(int(255 * u))
        return img

    def _card_blit(self, img, pos, u):
        """Draw a piece of the card *u* of the way in: sliding in from the left as it fades up."""
        if u <= 0:
            return
        if u < 1:
            img = self._faded(img, u)
            pos = (pos[0] - 28 * (1 - out_cubic(u)), pos[1])
        gfx.blit(screen, img, pos)

    def _start_gameover_break(self):
        """The card's first frame: the screen as it was left (the death moment, or CONTINUE?
        declined) is what cracks, from where the runner fell."""
        self._go_at = pygame.time.get_ticks() / 1000
        frame = screen.copy()
        at = getattr(self, '_death_at', None)
        cx, cy = (WIDTH // 2, HEIGHT // 2) if at is None else (at[0] - self.camera.get_x(), at[1])
        cx, cy = max(80, min(WIDTH - 80, cx)), max(80, min(HEIGHT - 80, cy))
        self._go_break = screen_break.Break(frame, cx, cy, seed=int(self.score) % 997)

    # ---- the game-over card's coin pour --------------------------------------------------------
    COIN_POUR_DELAY_S = 0.35        # the card up a moment before the coins start to fly...
    COIN_POUR_S = 1.2               # ...the last of them leaving this long after the first...
    COIN_FLIGHT_S = 0.4             # ...each in the air this long, and the bank ticks as it lands
    COIN_POUR_MAX = 14              # coins drawn flying: one for each coin, up to this many

    def coin_pour(self, t=None):
        """Where the card's pour is: {'bank': the total shown, 'flying': [(share of flight 0-1)],
        'landed': coins landed of 'coins', 'done'}.  It ends on the bank as saved."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        pour = getattr(self, '_pour', None)
        if pour is None:
            return {'bank': self.total_coins, 'flying': [], 'landed': 0, 'coins': 0, 'done': True}
        before, after, start = pour
        gained = after - before
        n = max(0, min(self.COIN_POUR_MAX, gained))
        if start is None or n == 0 or getattr(self, '_pour_settled', False):
            done = start is not None or n == 0 or getattr(self, '_pour_settled', False)
            return {'bank': after if done else before, 'flying': [], 'landed': n if done else 0,
                    'coins': n, 'done': done}
        age = t - start - self.COIN_POUR_DELAY_S
        gap = self.COIN_POUR_S / max(1, n - 1)
        flying, landed = [], 0
        for i in range(n):
            u = (age - i * gap) / self.COIN_FLIGHT_S
            if u >= 1:
                landed += 1
            elif u >= 0:
                flying.append(u)
        bank = after if landed == n else before + gained * landed // n
        return {'bank': bank, 'flying': flying, 'landed': landed, 'coins': n, 'done': landed == n}

    def _settle_pour(self):
        """A press while the coins pour: they are in the bank at once."""
        if getattr(self, '_pour', None) is not None and not self.coin_pour()['done']:
            self._pour_settled = True

    def _draw_coin_pour(self, source):
        """The bank in the card's corner, and the run's coins flying into it from *source* (the
        run's coin figure), the total ticking up as each lands and the plate pulsing with it."""
        pour = getattr(self, '_pour', None)
        if pour is not None and pour[2] is None:            # the card is up: the pour starts once it is built
            age = self.gameover_age()
            pour[2] = pygame.time.get_ticks() / 1000 + (0.0 if age is None else self.GAMEOVER_BUILT_S - age)
            self._pour_settled = False
        state = self.coin_pour()
        plate = pygame.Rect(WIDTH - 270, 28, 240, 58)
        pulse = 0.0
        if state['flying'] or (state['landed'] and not state['done']):
            pulse = 1.0
        gfx.blit(screen, alpha_rect(plate.w, plate.h, (8, 10, 22, 220), 10), plate.topleft)
        gfx.rect(screen, NEON_YELLOW if pulse else (120, 110, 60), plate, 2, border_radius=10)
        coin_at = (plate.x + 34, plate.centery)
        icons.blit(screen, 'coin', coin_at, int(34 + 4 * pulse))
        total = text_surface(f"{state['bank']:,}", 40, NEON_YELLOW)
        gfx.blit(screen, total, (plate.right - 16 - total.get_width(), plate.centery - total.get_height() // 2))
        if pour is None or source is None:
            return
        gained = pour[1] - pour[0]
        if gained > 0 and not state['done']:                # what is still to come, on its way
            tag = text_surface(f"+{gained - (state['bank'] - pour[0]):,}", 26, NEON_YELLOW)
            gfx.blit(screen, tag, (plate.right - tag.get_width() - 16, plate.bottom + 6))
        sx, sy = source
        for u in state['flying']:                           # each coin: up off the row, over into the bank
            k = out_cubic(u) if u < 1 else 1.0
            x = sx + (coin_at[0] - sx) * k
            y = sy + (coin_at[1] - sy) * in_quad(u) - 90 * math.sin(math.pi * u)
            icons.blit(screen, 'coin', (x, y), int(22 + 6 * math.sin(math.pi * u)))

    def restart_game(self):
        self.start_game()
    def _finish_intro(self):
        """Leave the intro for the menu.  Seen, or skipped, it is short from now on."""
        if not self.intro_seen:
            self.intro_seen = True
            self._save(bank_coins=False)
        self.boot_screen.stop()
        self.state = STATE_MENU
        self.menu._lean, self.menu._lean_t = 0.0, None      # the intro's city leans nowhere
        self.menu.restore()                           # PLAY picked: ENTER takes it
        self._menu_enter_time = time.time()
        if not self._intro_music:                     # already rising under the title: not again
            self.sound.play_music('menu')

    def to_menu(self):
        self._save()
        self.state = STATE_MENU
        # Skip the glitch intro when returning to menu (not first launch)
        self._menu_enter_time = time.time() - 10  # Pretend we entered 10s ago so buttons show instantly
        # Clears stale hover states, and puts the marker back on whatever opened the
        # screen you are returning from
        self.menu.restore()
        # Ensure no clip rect is leftover from shop
        gfx.set_clip(screen, None)
        self.sound.play_music('menu')

    def _load_save(self):
        """Load persistent progress, falling back to the previous save if this one will not.

        The save is written atomically, so the file is never half a save -- but a
        disk that lied about writing it, an antivirus that quarantined it or a
        hand edit all leave a file that loads as nothing, and loading as nothing
        silently wipes every coin and purchase.  The copy from before the last
        write is one run old, which is a great deal better than empty.
        """
        for path in (SAVE_FILE, SAVE_FILE + BACKUP_SUFFIX):
            try:
                if not os.path.exists(path):
                    continue
                with open(path, 'r') as f:
                    data = json.load(f)
                if isinstance(data, dict) and data:
                    if path != SAVE_FILE:
                        _note_display(f"save unreadable; loaded the backup {path}")
                    return data
            except Exception:
                continue
        return {}

    def _save(self, bank_coins=True):
        """Persist progress to file.

        ``bank_coins=False`` saves settings mid-run without moving the run's
        coins into the bank, which would zero that run's end-of-run coin bonus.
        """
        try:
            # The tutorial's coins and score are practice: closing the window mid-course
            # used to bank them like a run's.
            if bank_coins and not getattr(self, 'tutorial', False):
                self.high_score = max(self.score, self.high_score)
                level = getattr(getattr(self, 'sim', None), 'play_level', None)
                if level in self.high_scores:
                    self.high_scores[level] = max(self.score, self.high_scores[level])
                if self.player:
                    self.total_coins += self.player.coins
                    self.player.coins = 0  # Avoid double-counting
            data = {
                'score_version': SCORE_VERSION,
                'high_score': self.high_score,
                'high_score_by_level': dict(getattr(self, 'high_scores', {})),
                'legacy_high_score': getattr(self, 'legacy_high_score', 0),
                'total_coins': self.total_coins,
                'abilities': self.owned_abilities,
                'settings': getattr(self, 'settings', dict(DEFAULT_SETTINGS)),
                'stats': getattr(self, 'stats', dict(DEFAULT_STATS)),
                'bindings': dict(self.input.bindings) if hasattr(self, 'input') else dict(DEFAULT_BINDINGS),
                'pad_bindings': pad.saved_bindings(self.input.pad_bindings if hasattr(self, 'input')
                                                   else pad.PAD_DEFAULTS),
                'missions': getattr(self, 'missions', None) or missions.fresh(),
                'daily': getattr(self, 'daily', {}),
                'daily_history': getattr(self, 'daily_history', {}),
                'moves_earned': True,
                unlocks.ALL: bool(getattr(self, 'characters_all', False)),
                'loadout_version': LOADOUT_VERSION,
                'tips_done': sorted(getattr(self, 'tips_done', ())),
                'hud_seen': sorted(getattr(self, 'hud_seen', ())),
                'tutorial_done': bool(getattr(self, 'tutorial_done', False)),
                'tutorial_paid': bool(getattr(self, 'tutorial_paid', False)),
                'tutorial_best': getattr(self, 'tutorial_best', None),
                'intro_seen': bool(getattr(self, 'intro_seen', False)),
                'modified': bool(getattr(self, 'save_modified', False)),
            }
            data = saveguard.sign(data)
            # Write a temporary file and swap it in.  Writing in place meant a
            # crash mid-write left a truncated file, which loads as {} and
            # silently wipes every coin and purchase.
            tmp = SAVE_FILE + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(data, f)
            # The save that is being replaced becomes the backup, so there are
            # always two: this run's, and the one before it.  Both the move and
            # the swap are renames within one folder, so neither can half-happen.
            if os.path.exists(SAVE_FILE):
                try:
                    os.replace(SAVE_FILE, SAVE_FILE + BACKUP_SUFFIX)
                except OSError:
                    pass
            os.replace(tmp, SAVE_FILE)
            self.save_error = None
            return True
        except Exception as exc:
            self.save_error = f"{type(exc).__name__}: {exc}"
            _note_display(f"could not write {SAVE_FILE}: {self.save_error}")
            return False

    def update(self, dt):
        if self.state == STATE_CONTROLS and self._pad_rebinding:
            self._poll_pad_rebind()
        # Handle boot screen
        if self.state == STATE_BOOT_SCREEN:
            self.boot_screen.enabled = self.sound.enabled
            self.boot_screen.volume = self.sound.sfx_volume
            on_pad = self.input.last_device == 'pad' and any(True for _ in self.input.pads())
            self.boot_screen.skip_keys = ((pad.label('a', self.input.pad_family()),) if on_pad
                                          else ("ENTER", "SPACE"))
            self.boot_screen.update(dt)
            if self.boot_screen.take_music():
                self.sound.play_music('menu', fade_ms=IntroScreen.MUSIC_FADE_MS)
                self._intro_music = True
            if self.boot_screen.finished:
                self._finish_intro()
            return
        # Handle countdown -> playing transition
        if self.state == STATE_COUNTDOWN:
            if time.time() - self._countdown_start >= self._countdown_duration + 0.6:
                self.state = STATE_PLAYING
            return
        if self.state == STATE_CONTINUE:
            # On game time, not the wall clock: dragging the window or a stall
            # used to eat the prompt (the main loop caps dt at 0.05s).  And not while the
            # window is away: the offer waits for the player to see it.
            if self._window_away:
                return
            if getattr(self, '_revive_spend', None) is not None:     # a YES: the potion breaks, then the run goes on
                self._revive_spend += dt
                if self._revive_spend >= self.REVIVE_SPEND_S:
                    self._continue_revive()
                return
            self.continue_timer -= dt
            if self.continue_timer <= 0:
                self._continue_decline()
            return
        if self.state != STATE_PLAYING or not self.world_ready: return
        if self.tutorial:
            self._update_tutorial(dt)
            return

        # Bindings and gamepads, answered as the fixed keys the simulation reads
        keys = self._take_latched(self.input.game_keys(pygame.key.get_pressed()))
        health_before = self.player.health
        stuns_before = self.enemy.stun_count
        smashes_before = self.sim.bulkheads_broken + self.sim.walls_smashed
        tips_before = self._tip_snapshot()
        body_before = hunter_body_state(self.player)
        catches_before = self.enemy.contact_count
        self.sim.trap_aim = self._trap_aim_input()
        if self.challenge is not None:
            self.challenge.log.append(challenges.mask(keys))
        events = self.sim.step(dt, keys)
        if self.challenge is not None and self.challenge.ghost is not None:
            self.challenge.ghost.advance_to(self.sim.frame)
        self._trap_news(events)
        self._super_news(events)
        self._crossfire_news(events)
        self._return_news(events)
        self.reading.frame(self.game_time, hunter_events(body_before, hunter_body_state(self.player)),
                           self.player.world_x - self.enemy.world_x,
                           self.enemy.contact_count > catches_before, self.player.has_move('dash'))
        self._update_tips(tips_before, keys)
        self._reveal_hud()
        self._heartbeat()
        self._update_tension()
        if self.player.health < health_before:
            self.damage_flash = 12   # declared from the start, never set: hits had no feedback
            cause = self.player.last_hurt_by or 'unknown'
            self._run_hits[cause] = self._run_hits.get(cause, 0) + 1

        if events['district'] is not None:
            self._enter_district(events['district'], events['district_reward'])
        if events['setpiece'] is not None:
            # a warning called off by a trap takes its banner with it
            cancelled = events['setpiece'][0] == 'cancel'
            self._setpiece_banner = None if cancelled else (*events['setpiece'], self.game_time)
        self._track_run(events)
        if getattr(self, 'ranked', False) and self.sim.frame % GHOST_EVERY == 0 \
                and len(self._ghost_trace) < GHOST_MAX_POINTS:
            self._ghost_trace.append([int(self.player.world_x), int(self.player.y)])
        if self.player.health < health_before and self.player.health > 0:
            self._hitstop = max(self._hitstop, HITSTOP_HURT)
        if self.enemy.stun_count > stuns_before:
            self._hitstop = max(self._hitstop, HITSTOP_STUN)
        if self.sim.bulkheads_broken + self.sim.walls_smashed > smashes_before:
            self._hitstop = max(self._hitstop, HITSTOP_SMASH)
        if events['perfect']:
            self._hitstop = max(self._hitstop, HITSTOP_PERFECT)
            self._perfect_at = self.game_time
            self.stats['perfect_dashes'] = self.stats.get('perfect_dashes', 0) + 1
            self._retire_tip('perfect')
        if events['adrenaline']:
            self._adrenaline_at = self.game_time

        if events['died']:
            self.sound.play('death')
            self._begin_death_moment()
            if self.revives > 0 and self.revive_allowed():
                # Show continue prompt
                self.state = STATE_CONTINUE
                self.continue_timer = CONTINUE_TIMER_SECONDS
                self._revive_spend = None           # no potion breaking yet
                self._continue_focus = 'yes'    # the option LEFT / RIGHT (or a stick) is on; ENTER takes it
            else:
                self._game_over()                   # no revive token left

        if self.damage_flash > 0: self.damage_flash -= 1
        if self.level_up_flash > 0: self.level_up_flash -= 1

    def draw(self):
        frame_surface()                 # the frame the drawing below goes on, matched to the scale
        on_pad = self.input.last_device == 'pad' and any(True for _ in self.input.pads())
        MenuSystem.strip_pad = self.input.pad_family() if on_pad else None     # the key strips' glyphs
        # Safety: always clear clip rect before drawing
        gfx.set_clip(screen, None)
        if self.state == STATE_BOOT_SCREEN:
            self.boot_screen.draw(screen)
        elif self.state == STATE_MENU:
            menu_elapsed = time.time() - self._menu_enter_time
            self.menu.draw(screen, "PHANTOM CHASE", self.high_score, self.total_coins,
                          is_main_menu=True, menu_elapsed=menu_elapsed)
            self._draw_crash_notice(menu_elapsed)

        elif self.state == STATE_PAUSED:
            self._draw_paused_world()
            self._pause_menu_now().draw(screen, "PAUSED", caption=self._pause_caption(),
                                        keys=self.overlay_keys(STATE_PAUSED))
        elif self.state == STATE_SETTINGS:
            if self._reset_armed and self.settings_menu.selected != 'reset':
                self._disarm_reset()
            scrim = self._draw_overlay_world()
            self.settings_menu.draw(screen, "SETTINGS", caption="SOUND, SCREEN AND CONTROLS",
                                    keys=self.overlay_keys(STATE_SETTINGS), scrim=scrim)
            self._draw_setting_help()
        elif self.state == STATE_DEV:
            scrim = self._draw_overlay_world()
            self.dev_menu.draw(screen, "DEVELOPER", caption="F10  FOR TESTING, FROM THE CODE ONLY",
                               keys=self.overlay_keys(STATE_DEV), scrim=scrim)
            self._draw_column_notes(self.dev_menu, [(f"COINS {self.total_coins:,}", (150, 160, 190))])
        elif self.state == STATE_CONTROLS:
            self._draw_controls()
        elif self.state == STATE_MODES:
            self._draw_modes()
        elif self.state == STATE_FRIENDS:
            self._draw_friends()
        elif self.state == STATE_STATS:
            self._draw_stats()
        elif self.state == STATE_GUIDE:
            self._draw_guide()
        elif self.state == STATE_MOVES:
            movelist.draw(self, sys.modules[__name__])
        elif self.state == STATE_CHALLENGES:
            self._draw_challenges()
        elif self.state == STATE_SHOP:
            self._draw_shop()
        elif self.state in (STATE_CONTINUE, STATE_GAME_OVER) and self._dying > 0:
            self._draw_death_moment()
        elif self.state == STATE_CONTINUE:
            self._draw_continue_screen()
        elif self.state == STATE_GAME_OVER:
            self._draw_game_over()
        elif self.state == STATE_COUNTDOWN:
            self._draw_countdown()
        elif self.state == STATE_TUTORIAL_END:
            self._draw_tutorial_end()
        else:
            self._draw_game()
            self._draw_run_start_cue()
            self._draw_district_card()
            self._draw_tutorial_card()
            self._draw_setpiece_banner()
            self._draw_perfect()
            self._draw_adrenaline()
            said = self._super_said()
            if said is not None and self.world_ready:
                self._draw_word_over_runner(said[0], 'reversal', said[1], self.SUPER_RGB)
            self._draw_jam_words()
            self._draw_resisted()
            self._draw_return_flash()
            self._draw_crossfire()
            self._draw_mission_news()
            self._draw_tip()
        self._draw_save_warning()
        present()

    STATE_NAMES: ClassVar[dict] = {v: k[len('STATE_'):] for k, v in globals().items()
                                   if k.startswith('STATE_') and isinstance(v, int)}

    def crash_context(self):
        """What a crash report says the game was doing: enough to find it again."""
        out = {'screen': self.STATE_NAMES.get(self.state, self.state),
               'mode': self.settings.get('mode'),
               'run': ('tutorial' if self.tutorial else 'daily' if getattr(self, 'ranked', False)
                       else 'ordinary')}
        if self.state not in (STATE_BOOT_SCREEN, STATE_MENU) and self.world_ready:
            out.update({'distance': f"{int(self.player.distance / PX_PER_M)} m",
                        'game time': f"{self.game_time:.1f} s",
                        'district': districts.of_chunk(districts.chunk_at(self.player.world_x)).name,
                        'pips': f"{self.player.health}/{self.player.max_health}",
                        'revives': getattr(self, 'revives', 0)})
        out.update({'display': f"{WIDTH}x{HEIGHT} at x{gfx.scale:g}"
                               " fullscreen",
                    'input': self.input.last_device,
                    'sound': 'on' if self.settings.get('sound') else 'off'})
        return out

    CRASH_NOTICE = (WIDTH - 84 - 412, 72, 412, 86)     # right-aligned on the menu's own margin

    def crash_notice_rect(self):
        return pygame.Rect(self.CRASH_NOTICE)

    def _draw_crash_notice(self, menu_elapsed):
        """Last time ended in a crash: ask for the report, where the menu leaves room.

        Up in the empty sky, in the menu's own terminal voice -- a quiet card, not an
        alarm: the game is fine now, and what it wants is the file.
        """
        if not self.crash_notice or menu_elapsed < MenuSystem.BUTTONS_AT_S:
            return
        rect = self.crash_notice_rect()
        hot = rect.collidepoint(mouse_pos())
        gfx.blit(screen, alpha_rect(rect.w, rect.h, (6, 8, 18, 215), 4), rect.topleft)
        gfx.rect(screen, NEON_YELLOW if hot else (200, 150, 40), (rect.x, rect.y + 6, 3, rect.h - 12))
        lines = (("LAST SESSION ENDED IN A CRASH", 17, NEON_YELLOW),
                 ("A report was saved. Sending it to us helps get it fixed.", 15, (200, 210, 235)),
                 ("CLICK TO EMAIL IT TO US  (IT IS COPIED FOR YOU)", 15, WHITE if hot else (120, 200, 230)))
        y = rect.y + 12
        for text, size, colour in lines:
            surf = text_surface(text, size, colour)
            gfx.blit(screen, surf, (rect.x + 20, y))
            y += surf.get_height() + 6

    def _draw_save_warning(self):
        """A strip along the top whenever progress is not being saved.

        Every screen, because there is no screen on which it does not matter, and
        with somewhere to look named: the folder is the thing the player can
        actually act on.
        """
        if not self.save_error:
            return
        bar = gfx.surface((WIDTH, 26), pygame.SRCALPHA)
        gfx.fill(bar, (120, 20, 30, 225))
        gfx.line(bar, (255, 90, 110), (0, 25), (WIDTH, 25), 1)
        text = text_surface(f"PROGRESS IS NOT BEING SAVED  -  {paths.shown(paths.data_dir())}", 15,
                            (255, 225, 230))
        gfx.blit(bar, text, ((WIDTH - text.get_width()) // 2, 5))
        gfx.blit(screen, bar, (0, 0))

    RUN_CUE_S = 0.9

    # The middle of the screen carries one banner at a time, highest priority
    # first.  Four at once was the record -- a set-piece warning, the Phantom's
    # ability, PERFECT DASH and a mission line, two of them full-width straight
    # across the play area -- and a player reading any of them is not reading the
    # level.  Some of these are about this moment and are dropped if they cannot
    # have it; the rest are worth saying late, and wait their turn.
    BANNER_ORDER: ClassVar[tuple] = ('setpiece', 'phantom', 'tutorial', 'cue', 'district', 'mission')
    BANNER_WAITS: ClassVar[frozenset] = frozenset({'district', 'mission'})
    BANNER_MAX_WAIT_S = 6.0         # past this, a waiting banner has missed its moment

    def _banner_wanted(self, name):
        """Has this banner something to say right now, slot or no slot?"""
        now = self.game_time
        if name == 'setpiece':
            if not self._setpiece_banner or not self.world_ready:
                return False
            phase, _, since = self._setpiece_banner
            span = SETPIECE_WARN_FRAMES / 60 if phase == 'warn' else 2.5
            return 0 <= now - since < span
        if name == 'phantom':
            return self.enemy is not None and self.enemy.announce_timer > 0
        if name == 'cue':
            return (self.world_ready and self._runin <= 0 and self.state == STATE_PLAYING
                    and 0 <= now < self.RUN_CUE_S and not self.tutorial)
        if name == 'tutorial':
            card = getattr(self, '_tutorial_card', None)
            return self.tutorial and card is not None and 0 <= now - card[2] < self.TUTORIAL_CARD_S
        if name == 'district':
            return bool(self._district_card) and 0 <= now - self._district_card[2] < self.DISTRICT_CARD_S
        if name == 'mission':
            return any(now - since < self.MISSION_NEWS_S for _, _, since in self._mission_news)
        return False

    def _hold_banner(self, name):
        """Put a banner back to the start of its turn, so it plays once the slot is free.

        It is the start time that moves, not a separate queue: every one of these
        is already drawn from an anchor in game time, so pushing the anchor along
        is the whole of waiting.  A banner that has waited out BANNER_MAX_WAIT_S
        has missed what it was about and is left to expire.
        """
        waited = self._banner_held.get(name, 0.0) + self.STEP
        if waited > self.BANNER_MAX_WAIT_S:
            self._drop_banner(name)     # dropped outright, rather than shown half faded
            return
        self._banner_held[name] = waited
        now = self.game_time
        if name == 'district' and self._district_card:
            n, d, _ = self._district_card
            self._district_card = (n, d, now)
        elif name == 'mission':
            self._mission_news = [(text, colour, now) for text, colour, _ in self._mission_news]

    def _drop_banner(self, name):
        """Give up on a banner that has waited out its moment.

        Letting it simply stop waiting would hand it back to its own timer
        part-used, so it would appear already half faded.  Nothing is lost that
        matters: the mission is paid, the district is drawn all around the
        player -- only the notice goes.
        """
        self._banner_held.pop(name, None)
        if name == 'district':
            self._district_card = None
        elif name == 'mission':
            self._mission_news = []

    def _resolve_banner(self):
        """Decide which banner owns the middle of the screen this frame, and hold the rest."""
        winner = next((name for name in self.BANNER_ORDER if self._banner_wanted(name)), None)
        for name in self.BANNER_WAITS:
            if name != winner and self._banner_wanted(name):
                self._hold_banner(name)
        if winner is not None:
            self._banner_held.pop(winner, None)
        self._banner_now = winner
        if self.enemy is not None:
            self.enemy.show_announcement = winner == 'phantom'
            layout = getattr(self, '_hud_layout', None)     # the HUD as it was last drawn
            band = ChaserEnemy.BANNER_Y + ChaserEnemy.BANNER_LINE_Y[0], ChaserEnemy.BANNER_Y + ChaserEnemy.BANNER_H
            self.enemy.banner_span = layout and hud.clear_span(layout, *band)
        return winner

    def _draw_run_start_cue(self):
        """CHASE! rising and fading over a run's first moments, in place of a countdown.

        Timed on game time, so a pause holds it and a stalled frame cannot skip it.
        """
        if self._banner_now != 'cue':
            return
        frac = self.game_time / self.RUN_CUE_S
        alpha = int(255 * (1 - frac ** 2)) // 16 * 16     # a few cached steps, not one a frame
        if alpha <= 0:
            return
        cue = text_surface("CHASE!", 120, NEON_RED, alpha)
        gfx.blit(screen, cue, (WIDTH // 2 - cue.get_width() // 2, int(HEIGHT * 0.3 - frac * 40)))

    GRID_STEP = 50              # the spacing of the synthwave grid, in the game's coordinates

    def _draw_grid(self, cam_x):
        """The synthwave grid: there at night, gone by day, when dark lines on a bright sky looked harsh.

        Forty-one hairlines, drawn as forty-one thin strips rather than one
        screen-sized surface blitted over everything.  The picture is the same;
        the work is not.  Blending a whole screen to show a grid that covers
        about a fortieth of it cost 2.4ms of a 16.7ms frame at 1.5x -- a seventh
        of the budget -- against 0.2ms for the strips, and the gap widens with
        the render scale rather than closing.
        """
        night = 1 - getattr(self.background, 'day', 0.0)
        if night <= 0.05:
            return
        strips = getattr(self, '_grid', None)
        if strips is None:
            column = gfx.surface((1, HEIGHT)); gfx.fill(column, DARK_GRID)
            row = gfx.surface((WIDTH, 1)); gfx.fill(row, DARK_GRID)
            strips = self._grid = (column, row)
        column, row = strips
        alpha = int(255 * night) // 16 * 16        # steps, so the blitter can reuse its work
        column.set_alpha(alpha)
        row.set_alpha(alpha)
        offset = -int((cam_x * 0.3) % self.GRID_STEP)
        for x in range(0, WIDTH + self.GRID_STEP, self.GRID_STEP):
            gfx.blit(screen, column, (x + offset, 0))
        for y in range(0, HEIGHT, self.GRID_STEP):
            gfx.blit(screen, row, (0, y))

    def _draw_game(self, hide_player=False, live=True):
        """The world. *live* is False for the screens drawn over a finished run.

        A result card used to have the running HUD under it -- pips, the distance
        still counting, and a threat warning counting down on a run that was
        already over.  The world stays as the backdrop; what belongs to a run in
        progress does not.
        """
        if not self.world_ready: return
        t = pygame.time.get_ticks() / 1000
        cam_x = self.camera.get_x()
        if live:
            self._resolve_banner()      # before the Phantom draws its own announcement
        else:
            self._banner_now = None
            if self.enemy is not None:
                self.enemy.show_announcement = False
        self.background.draw(screen, cam_x, t, self.game_time, world_x=cam_x + WIDTH / 2)
        self._draw_grid(cam_x)
        self.world.draw(screen, cam_x, t)
        for field in self.sim.rubble:
            shatter.draw_rubble(screen, cam_x, field)
        if self.sim.trap is not None:
            traps.draw_trap(screen, self.sim.trap, cam_x)
        self._draw_best_post(cam_x, label=live)
        self._draw_ghost(cam_x)
        self._draw_challenge_ghost(cam_x)
        if self.enemy and not self._phantom_hidden(): self.enemy.draw(screen, cam_x, t)
        if self.sim.echo is not None: self.sim.echo.draw(screen, cam_x, t)
        if self.cyber_gun: self.cyber_gun.draw(screen, cam_x, t)
        if self.heli_bomber: self.heli_bomber.draw(screen, cam_x, t)
        # The blink and the flashes are the run's, and fade as it steps: drawn over a held
        # world they froze, the runner out of sight or the screen red for the whole 3-2-1.
        running = self.state == STATE_PLAYING
        if not hide_player:
            dx, dy = self._runin_offset()
            if dx or dy:
                # Drawn where the drop has got to; the body itself never moved
                y = self.player.y
                self.player.y = y + dy
                try:
                    self.player.draw(screen, cam_x - dx, t, blink=running)
                finally:
                    self.player.y = y
            else:
                self.player.draw(screen, cam_x, t, blink=running)
        for blast in self.sim.blasts:
            effects.draw_blast(screen, blast.x - cam_x, blast.y, blast.age)
        self.particles.draw(screen, cam_x)
        if live:
            self._draw_trap_aim(cam_x)
            self._draw_super(cam_x, t)
        self._draw_phantom_pressure(cam_x)
        if live and self.tutorial:
            self._draw_tutorial_world(cam_x)
        if live:
            self._draw_hud(t)
        if not running or not self.settings['flash_effects']:
            return
        if self.damage_flash > 0:
            gfx.blit(screen, self._flash((255, 0, 0), int(self.damage_flash * 8)), (0, 0))
        if self.level_up_flash > 0:
            gfx.blit(screen, self._flash((0, 255, 255), int(self.level_up_flash * 3)), (0, 0))
        lock = getattr(self, '_lock_flash_at', None)    # a blaster stack locked the Phantom: a white-cyan flash
        if lock is not None and 0 <= self.game_time - lock < self.LOCK_FLASH_S:
            colour, alpha = blaster_art.lock_flash((self.game_time - lock) / self.LOCK_FLASH_S)
            gfx.blit(screen, self._flash(colour, alpha), (0, 0))

    def _flash(self, colour, alpha):
        """A full-screen tint: one plain surface per colour, faded with surface alpha.
        A fresh per-pixel alpha layer every frame cost 10-30 ms without SIMD."""
        flashes = self.__dict__.setdefault('_flashes', {})
        surf = flashes.get(colour)
        if surf is None:
            surf = flashes[colour] = gfx.surface((WIDTH, HEIGHT))
            surf.fill(colour)
        surf.set_alpha(min(255, alpha))
        return surf

    def _draw_coin_icon(self, x, y, size=10):
        """The coin, face-on in its glow, *size* across, its box's corner at (x, y)."""
        coin_art.draw(screen, x + size, y + size, size)

    PIP_W, PIP_H, PIP_GAP = 26, 14, 7

    def _mode_tag(self):
        """What the HUD calls this run, and in what colour, beside the pips."""
        if self.tutorial:
            return "TUTORIAL", NEON_GREEN
        if getattr(self, 'ranked', False):
            return "DAILY", NEON_YELLOW
        name, colour, *_ = MODE_INFO[self.settings['mode']]
        return name, colour

    def _hud_centre(self):
        """The HUD's middle, big and small.  The tutorial has no score and no distance worth
        a number: it showed "-4 m" and "SCORE -14" from its start, and counted on past them."""
        if self.tutorial:
            i = min(self.sim.section, len(tut.COURSE) - 1)
            title = "" if self._tutorial_card_up() else tut.COURSE[i].title      # the card names it
            if tut.COURSE[i].chase:
                return title, self._seconds(self.sim.chase_clock())     # against the clock
            return title, ""                        # what is left is the tracker's, under it
        return f"{int(self.player.distance / PX_PER_M):,} m", f"SCORE {self.score:,}"

    # A new player's HUD comes a part at a time (Aman, 25 December): each part the first time it
    # matters, and from then on.  The pips, the distance and the mode are there from the start.
    HUD_PARTS = ('dash', 'breakthrough', 'ammo', 'trap', 'coins', 'combo', 'super')
    HUD_AT_FIRST = ()
    HUD_TAUGHT = ('dash', 'breakthrough', 'ammo', 'trap')       # by the tutorial, which shows them throughout

    def _reveal_hud(self):
        """The parts of the HUD that matter now, from now on.  A move's comes with its tip, or its use."""
        if self.tutorial or len(self.hud_seen) == len(self.HUD_PARTS):
            return
        p, sim, tip = self.player, self.sim, self._tip
        near = p.world_x + self.HAZARD_AHEAD_PX
        matters = {
            'dash': tip in ('dash', 'perfect') or p.dash_timer > 0,
            'breakthrough': p.breakthrough_timer > 0 or any(o.active and o.breakable and p.world_x < o.x < near
                                                            for o in self.world.obstacles),
            'ammo': tip == 'shoot' or p.shots_fired > 0,
            'trap': tip == 'trap' or sim.trap_aiming or (p.can_trap and not sim.trap_charge.ready),
            'coins': p.coins > 0,
            'combo': combo_multiplier(p.combo) > 1,
            'super': p.can_super and (sim.super_charge >= SUPER_CHARGE or sim.hunt > 0),
        }
        self.hud_seen |= {part for part, now in matters.items() if now}

    def _hud_shows(self, part):
        return self.tutorial or part in self.hud_seen

    def _hud_state(self):
        """What the HUD shows this frame (phantom_chase/hud.py), every figure read from the run
        or derived from tuning.py, and every move by its name in the MOVE LIST (movelist.NAMES),
        not by its key: the controls hint along the bottom says which key does what."""
        names = movelist.NAMES
        p = self.player
        mult = combo_multiplier(p.combo)
        dash = None
        if p.can_dash and self._hud_shows('dash'):
            ready = p.dash_cooldown <= 0 and p.dash_timer <= 0
            frac = 1.0 if ready else min(0.999, max(0.0, 1 - p.dash_cooldown / max(1, p.dash_cooldown_now)))
            dash = hud.Gauge(names['dash'], frac, hud.blocks(p.dash_cooldown_max, HUD_DASH_BLOCK_S),
                             ready, hud.DASH_COLOUR, hud.DASH_LIT, fatigue=bool(p.dash_fatigue) and not ready)
        ready = p.breakthrough_cooldown <= 0
        frac = 1.0 if ready else min(0.999, max(0.0, 1 - p.breakthrough_cooldown / BREAKTHROUGH_COOLDOWN))
        bt = hud.Gauge(names['breakthrough'], frac,
                       hud.blocks(BREAKTHROUGH_COOLDOWN, HUD_BREAKTHROUGH_BLOCK_S), ready, hud.BT_COLOUR, hud.BT_LIT)
        if not self._hud_shows('breakthrough'):
            bt = None
        # Holdback lights the gauges by as much as it is speeding them, which is nothing at 1x
        hold = p.catching_breath if HOLDBACK_RECHARGE_MULT > 1 else 0.0
        name, colour = self._mode_tag()
        tags = [(name, colour)]
        if not self.tutorial:                       # what this run's score is worth, where it is scored
            level = self.sim.play_level
            tags.append((self.difficulty_tag(level), self.DIFFICULTY_RGB.get(level, NEON_CYAN)))
        if self.revives > 0:
            tags.append((f"REVIVE x{self.revives}", NEON_GREEN))
        gap = self.ghost_gap_m() if getattr(self, 'ranked', False) else None
        if gap is not None:
            tags.append((f"{'+' if gap >= 0 else ''}{gap:.0f} m vs best", NEON_GREEN if gap >= 0 else NEON_ORANGE))
        big, small = self._hud_centre()
        slots = []
        if p.can_trap and self._hud_shows('trap'):
            charge = self.sim.trap_charge
            slots.append(hud.Slot(names['trap'], charge.frac, traps.COLOUR, "", charge.ready, self.sim.trap_aiming,
                                  icon='trap'))
        if p.jet_fuel_max > 0:                      # Jet Boots' tank: it glows while it burns
            fuel = max(0.0, min(1.0, p.jet_fuel / p.jet_fuel_max))
            tank = hud.JET_EMPTY if fuel <= 0 else hud.JET_LOW_COLOUR if fuel < JET_LOW else hud.JET_COLOUR
            slots.append(hud.Slot(names['jet'], fuel, tank, "", fuel >= 1.0, p.jetting, icon='jet'))
        slots = tuple(slots)
        ammo = None
        if p.can_shoot and self._hud_shows('ammo'):     # the blaster's charges: loaded, then the one coming back
            back = 1 - p.fireball_cooldown / max(1, p.fireball_cooldown_max) if p.fireball_cooldown else 0.0
            cells = tuple(1.0 if i < p.charges else min(0.999, back) if i == p.charges else 0.0
                          for i in range(p.charges_max))
            ammo = hud.Ammo(cells, p.charges, self.sim.blaster_skin)
        return hud.State(
            pips=int(max(0, p.health)), max_pips=int(p.max_health), dash=dash, bt=bt,
            hold=hold, hold_rate=1 + (HOLDBACK_RECHARGE_MULT - 1) * hold, slots=slots,
            tags=tuple(tags), mode_colour=colour,
            big=big, small=small, big_size=40 if self.tutorial else 56,
            coins=p.coins, combo=p.combo, mult=mult,
            combo_clock=p.combo_grace / COMBO_GRACE_FRAMES if p.combo_grace else 1.0,
            combo_next=combo_progress(p.combo),
            # The tutorial never teaches the combo or the threats' timers: drawn, they were
            # more text competing with the one line that does the teaching
            show_combo=not self.tutorial and self._hud_shows('combo'), show_coins=self._hud_shows('coins'),
            effects=[] if self.tutorial else self._hud_effects(), ammo=ammo)

    def _draw_hud(self, t):
        st = self._hud_state()
        watch = self.__dict__.get('_hud_watch')
        if watch is None:
            watch = self._hud_watch = hud.Watch()
        self._hud_layout = hud.draw(screen, st, watch.observe(self.player, st, self.game_time), t)
        self._draw_super_meter(t)
        self._draw_hud_rest(self.player)

    # ---- the super: the Reversal, as drawn -------------------------------------------------
    SUPER_METER: ClassVar[tuple] = (96, 118, 276, 26)      # under the left plate, beside the mode's tag
    SUPER_RGB: ClassVar[tuple] = Player.HUNT_RGB
    SUPER_BAR_INSET = 4                                     # the bar's margin inside the meter
    SUPER_GAP, SUPER_MIN_W = 8, 200                         # past the strip; and never narrower than
    SUPER_WORD_PX = 20
    SUPER_WORDS: ClassVar[dict] = {'ready': "READY", 'hunt': "HUNT IT  {n}/{of}"}   # REVERSAL is on its chip

    def super_label(self):
        """The super's key as this player has it."""
        if self.input.last_device == 'pad' and any(True for _ in self.input.pads()) and self.input.super_on_pad():
            return pad.label(SUPER_PAD, self.input.pad_family())
        return key_label(SUPER_KEY).upper()

    def super_words(self):
        """What the meter says: nothing while it fills, READY when it is full, and through a hunt
        the strikes landed of those that banish."""
        sim = self.sim
        if sim.hunt > 0:
            return self.SUPER_WORDS['hunt'].format(n=sim.strikes, of=REVERSAL_STRIKES)
        return self.SUPER_WORDS['ready'] if sim.super_charge >= SUPER_CHARGE else ""

    def _draw_super_meter(self, t):
        """The Reversal's charge under its name; READY when it is full; through a hunt, its time
        running down and the strikes landed."""
        sim, p = self.sim, self.player
        if p is None or not p.can_super or not self._hud_shows('super'):
            return
        x, y, w, h = self.SUPER_METER
        # Past the strip beside it, however many tags it has: at a fixed x, HUNTER with its revives
        # and the Daily's gap ran under it.  Narrower then, rather than out toward the distance.
        strip = getattr(self, '_hud_layout', None) and self._hud_layout.rects.get('strip')
        if strip:
            x = max(x, strip.right + self.SUPER_GAP)
            w = max(self.SUPER_MIN_W, min(w, WIDTH // 2 - 80 - x))
        self._super_rect = pygame.Rect(x, y, w, h)
        pulse = 0.5 + 0.5 * math.sin(t * 8)
        gfx.rect(screen, (12, 14, 28), (x, y, w, h), border_radius=6)
        chip = text_surface(movelist.NAMES['reversal'], 20, (12, 14, 28))
        room = hud.MARK + hud.MARK_GAP                  # its mark leads the word, as on DASH's plate
        cw = chip.get_width() + 14 + room
        word = self.super_words()
        if sim.hunt > 0:
            colour, frac = hl.mix(self.SUPER_RGB, WHITE, 0.5), sim.hunt / REVERSAL_FRAMES
        elif sim.super_charge >= SUPER_CHARGE:
            colour, frac = hl.mix(self.SUPER_RGB, WHITE, pulse * 0.6), 1.0
        else:
            colour, frac = self.SUPER_RGB, sim.super_charge / SUPER_CHARGE
        gfx.rect(screen, colour, (x, y, cw, h), border_radius=6)
        hud.blit_centred(screen, hud.mark('reversal', hud.MARK, (12, 14, 28)), (x + 7 + hud.MARK / 2, y + h / 2))
        gfx.blit(screen, chip, (x + 7 + room, y + (h - chip.get_height()) // 2))
        inset = self.SUPER_BAR_INSET
        bx, bar, bh = x + cw + inset, w - cw - 2 * inset, h - 2 * inset
        gfx.rect(screen, (40, 44, 70), (bx, y + inset, bar, bh), border_radius=3)
        if frac > 0:
            gfx.rect(screen, colour, (bx, y + inset, max(2, int(bar * frac)), bh), border_radius=3)
        if word:
            # a plate behind the words, so they read whether the bar is behind them or not
            said = text_surface(word, self.SUPER_WORD_PX, WHITE if sim.hunt > 0 else (12, 14, 28))
            sx, sy = bx + (bar - said.get_width()) // 2, y + (h - said.get_height()) // 2
            if sim.hunt > 0:
                gfx.rect(screen, (12, 14, 28), (sx - 6, y + inset, said.get_width() + 12, bh), border_radius=3)
            gfx.blit(screen, said, (sx, sy))
        gfx.rect(screen, colour, (x, y, w, h), 1, border_radius=6)

    def _draw_super(self, cam_x, t):
        """The hunt: gold brackets on the Phantom in flight, an arrow at the edge when it is off
        the screen ahead, and the strikes still to land over it."""
        sim = self.sim
        if sim.hunt <= 0:
            return
        for e in sim.phantoms():
            if not e.active or e.fleeing <= 0:
                continue
            ex, ey = e.drawn_at()                           # the brackets fly with it
            x, y = ex - cam_x, ey - e.height / 2
            if x > WIDTH - 30:                              # off ahead: an arrow says where
                ay = max(140, min(HEIGHT - 120, y))
                gfx.polygon(screen, self.SUPER_RGB, [(WIDTH - 12, ay), (WIDTH - 34, ay - 14), (WIDTH - 34, ay + 14)])
                continue
            box = pygame.Rect(0, 0, e.width + 30, e.height + 26)
            box.center = (int(x), int(y))
            hl.brackets(screen, box, self.SUPER_RGB, 10, 3)
            left = REVERSAL_STRIKES - sim.strikes
            for k in range(REVERSAL_STRIKES):               # a pip for each strike: lit ones are still to land
                px = box.centerx + (k - (REVERSAL_STRIKES - 1) / 2) * 16
                gfx.circle(screen, (12, 14, 28), (px, box.top - 14), 6)
                gfx.circle(screen, self.SUPER_RGB if k < left else (70, 74, 100), (px, box.top - 14), 4)

    HUD_POWER_UPS: ClassVar[tuple] = (('shield', 'shield_timer', SHIELD_FRAMES, "SHIELD", NEON_BLUE),
                                      ('speed', 'speed_boost_timer', SPEED_BOOST_FRAMES, "OVERDRIVE", NEON_YELLOW),
                                      ('magnet', 'magnet_timer', MAGNET_FRAMES, "MAGNET", NEON_PINK))

    def _hud_effects(self):
        """A hud.Effect for each power-up running and each threat about to fire."""
        p = self.player
        out = []
        for kind, attr, full, _, _ in self.HUD_POWER_UPS:
            timer = getattr(p, attr)
            if timer > 0:
                out.append(hud.Effect(kind, timer // 60 + 1, min(1.0, timer / full)))
        jammed = self._jammed_phantoms() if self.world_ready else []
        if jammed:                                  # a trap sprung: how long the Phantom stays jammed
            left = max(e.jammed for e in jammed)
            out.append(hud.Effect('jam', left // 60 + 1, min(1.0, left / self.sim.trap_jam_frames)))
        gun = self.cyber_gun
        if gun and gun.active:
            since = self.game_time - gun.last_damage_time
            threshold = gun.no_damage_threshold
            if gun.charge_timer > 0:
                done = gun.charge_timer / gun.charge_max
                out.append(hud.Effect('gun', (gun.charge_max - gun.charge_timer) / FPS, 1 - done, True,
                                      "CYBER GUN", f"CHARGING {int(done * 100)}%", NEON_RED))
            elif since > max(HUD_THREAT_WARN_S, threshold - HUD_THREAT_WARN_S):
                left = max(0, threshold - since)
                out.append(hud.Effect('gun', left, min(1.0, left / HUD_THREAT_WARN_S), True, "CYBER GUN",
                                      f"{left:.0f}s", NEON_RED if left < HUD_THREAT_BLINK_S else NEON_ORANGE))
        heli = self.heli_bomber
        if heli and heli.active:
            left = max(0, heli.drop_interval(self.difficulty) - (self.game_time - heli.drop_timer))
            if left < HUD_THREAT_WARN_S:
                out.append(hud.Effect('bomb', left, left / HUD_THREAT_WARN_S, True, "BOMB", f"{left:.0f}s",
                                      NEON_RED if left < HUD_THREAT_BLINK_S else NEON_ORANGE))
        return out

    def _hud_alerts(self):
        """(words, colour) for each power-up running and each threat about to fire: the HUD's
        chips, said as a line each."""
        names = {kind: (name, colour) for kind, _, _, name, colour in self.HUD_POWER_UPS}
        names['jam'] = ("PHANTOM JAMMED", traps.COLOUR)
        lines = []
        for e in self._hud_effects():
            if e.threat:
                lines.append((f"! {e.label} {e.detail}", e.detail_colour))
            else:
                name, colour = names[e.kind]
                lines.append((f"{name} {e.secs:.0f}s", colour))
        return lines

    def _draw_hud_rest(self, p):
        """The tuning readouts and the key hint."""
        if self.settings.get('debug_readouts'):
            debug = f"speed {p.scroll_speed:.1f}   difficulty {self.difficulty:.1f}"
            surf = text_surface(debug, 22, (140, 140, 160))
            gfx.blit(screen, surf, (20, HEIGHT - 50))
        tag = self._dev_tag()
        if tag:
            gfx.blit(screen, text_surface(tag, 22, NEON_YELLOW), (20, HEIGHT - 80))

        # Controls
        alpha = self._hint_bar_alpha()
        if not alpha:
            return
        hint = self._controls_hint_layer()
        hint.set_alpha(int(255 * alpha))
        gfx.blit(screen, hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 6 - hint.get_height()))

    def _hint_bar_alpha(self):
        """How strongly the key hint shows, 0 to 1.  ON and OFF say; AUTO decides.

        AUTO shows it for the opening HINT_AUTO_S of a new player's first HINT_AUTO_RUNS runs,
        fading over the last HINT_FADE_S of that, and while a trap is aimed.
        """
        mode = self.settings.get('controls_hint', 'auto')
        if mode == 'off' or self.tutorial:
            return 0.0                  # the tutorial names each key as it is needed
        if mode == 'on' or (self.world_ready and self.sim.trap_aiming):
            return 1.0                  # aiming a trap, the bar says how
        if self.stats.get('runs', 0) >= HINT_AUTO_RUNS:
            return 0.0
        return max(0.0, min(1.0, (HINT_AUTO_S - self.game_time) / HINT_FADE_S))

    def _shop_rows(self):
        """The open tab's rows, in the order they are listed."""
        tab = getattr(self, '_shop_tab', 'abilities')
        rows = [r for r in self._all_shop_rows() if self._shop_tab_of(r) == tab]
        if tab == 'upgrades':               # owned for good first, then the one-run shelf
            order = {'upgrade': 0, 'ability': 0, 'consumable': 1}
            rows.sort(key=lambda r: order[r['category']])
        return rows

    @staticmethod
    def _shop_tab_of(row):
        if row['category'] == 'skin':
            return 'skins'
        if row['category'] == 'character':
            return 'characters'
        if row['category'] == 'blaster':
            return 'blasters'
        return 'abilities' if row['key'] in SHOP_MOVES else 'upgrades'

    def _open_shop_tab(self, tab):
        self._shop_tab, self._shop_selected, self._shop_scroll = tab, None, 0

    SHOP_TAB_PX = 26

    def _shop_tab_rect(self, i):
        """A tab is its word, and the room to click it: no box."""
        x = SHOP_LIST_X
        tabs = self._shop_tabs()
        for _, name in tabs[:i]:
            x += text_surface(name, self.SHOP_TAB_PX, WHITE).get_width() + SHOP_TAB_GAP
        width = text_surface(tabs[i][1], self.SHOP_TAB_PX, WHITE).get_width()
        return pygame.Rect(x, SHOP_TAB_Y, width, SHOP_TAB_H)

    def _draw_shop_tabs(self):
        """The tabs as words, the open one lit and underlined, as the menus mark a choice."""
        hover = mouse_pos()
        for i, (tab, name) in enumerate(self._shop_tabs()):
            r, on = self._shop_tab_rect(i), tab == getattr(self, '_shop_tab', 'abilities')
            hot = r.collidepoint(hover)
            label = text_surface(name, self.SHOP_TAB_PX, WHITE if on or hot else MenuSystem.ROW_IDLE)
            gfx.blit(screen, label, (r.x, r.y + (r.h - label.get_height()) // 2 - 2))
            if on:
                gfx.rect(screen, NEON_CYAN, (r.x, r.bottom - 2, r.w, 2))

    def _all_shop_rows(self):
        """Every shop row as it stands now: what the next purchase is, and its state.

        state is 'buy', 'owned' (single-level item), 'max' (every level bought),
        'equip' (skin owned, not worn) or 'equipped'.  Every move is owned from the
        first run, so a move's row always has a level to show.
        """
        rows = []
        # The shelf goes first: for a player who has bought everything else, it is
        # the only part of this screen with anything left to do.  A consumable is only on it
        # once the line it adds to is at its top level (CONSUMABLES): until then, no row at all.
        tops = {key: len(levels) for key, _n, _c, levels in SHOP_ITEMS}
        for key, name, desc, price, (slot, _amount) in CONSUMABLES:
            if self._owned_level(slot) < tops[slot]:
                continue
            held = self.stock(key)
            full = held >= CONSUMABLE_MAX_STOCK
            rows.append({'key': key, 'category': 'consumable', 'state': 'max' if full else 'buy',
                         'label': f"{name}   x{held} ready" if held else name, 'icon': icons.SHOP.get(key),
                         'desc': desc, 'price': None if full else price})
        for key, name, category, levels in SHOP_ITEMS:
            level = min(self._owned_level(key), len(levels))
            maxed = level >= len(levels)
            if len(levels) == 1:
                label, desc = name, levels[0][1]
                state = 'owned' if maxed else 'buy'
            else:
                label = f"{name}   Lv {level}/{len(levels)}"
                state = 'max' if maxed else 'buy'
                desc = 'Fully upgraded' if maxed else f"Lv {level + 1}: {levels[level][1]}"
            rows.append({'key': key, 'label': label, 'desc': desc, 'category': category,
                         'price': None if maxed else levels[level][0], 'state': state,
                         'icon': icons.SHOP.get(key), 'name': name, 'level': level, 'levels': len(levels)})
        earned, wearing = self.characters(), self.settings.get('character', 'droid')
        for name in skins.SKINS:                    # the characters: earned by feats, worn for nothing
            feat = next((f for f in unlocks.FEATS if f.character == name), None)
            if name in earned:
                state = 'equipped' if name == wearing else 'equip'
                desc = "Where everyone starts" if feat is None else f"Earned: {feat.words}"
            else:
                state, desc = 'locked', f"{feat.words}  ({unlocks.how_far(self.stats, feat)})"
            rows.append({'key': name, 'label': name.upper(), 'desc': desc, 'category': 'character',
                         'price': None, 'state': state})
        owned_skins = self.owned_abilities.get('owned_skins', [])
        worn = self.owned_abilities.get('skin', '')
        for skin, name, desc, price in SKINS:
            state = 'equipped' if worn == skin else 'equip' if skin in owned_skins else 'buy'
            rows.append({'key': skin, 'label': name, 'desc': desc, 'category': 'skin',
                         'price': price, 'state': state})
        worn, owned = self.blaster_skin(), self.blaster_skins_owned()
        for skin, name, desc, price, _colour in BLASTER_SKINS:     # the blaster skins: bought, worn for nothing
            state = 'equipped' if worn == skin else 'equip' if skin in owned else 'buy'
            rows.append({'key': skin, 'label': name, 'desc': desc, 'category': 'blaster',
                         'price': price, 'state': state})
        return rows

    def blaster_skin(self):
        """The blaster skin worn: the default for a save from before there were any, or one it does not know."""
        worn = self.owned_abilities.get('blaster_skin')
        return worn if worn in self.blaster_skins_owned() else DEFAULT_BLASTER_SKIN

    def blaster_skins_owned(self):
        """The blaster skins this save has: the ones bought, and the default, which everyone has."""
        bought = self.owned_abilities.get('owned_blaster_skins') or []
        return [k for k, *_ in BLASTER_SKINS if k == DEFAULT_BLASTER_SKIN or k in bought]

    def _owned_level(self, key):
        """The level of *key* the shop counts from: what the save holds, and never below the
        starter level every player has (STARTER_LOADOUT), which the save is given on load."""
        return max(int(self.owned_abilities.get(key, 0) or 0), STARTER_LOADOUT.get(key, 0))

    def _carried(self):
        """What this player carries into a run, as the shop measures it: the save, with every
        move at least at its starter level (_owned_level)."""
        return {**self.owned_abilities, **{m: self._owned_level(m) for m in STARTER_LOADOUT}}

    @staticmethod
    def _levels_of(key):
        """A shop line's levels, from SHOP_ITEMS: () for anything that is not a line."""
        return next((levels for k, _n, _c, levels in SHOP_ITEMS if k == key), ())

    def _row_loadout(self, row):
        """What you would be carrying if you bought this row, or None if it changes nothing."""
        owned = self._carried()
        key, category = row['key'], row['category']
        if category == 'consumable':
            slot, amount = next(c[4] for c in CONSUMABLES if c[0] == key)
            return {**owned, slot: int(owned.get(slot, 0) or 0) + amount}
        if category == 'skin':
            return None if owned.get('skin') == key else {**owned, 'skin': key}
        if category == 'blaster':
            return None                         # looks only: nothing it plays with changes
        if row['state'] != 'buy':
            return None
        return {**owned, key: self._owned_level(key) + 1}

    def _shop_preview(self, row):
        """The panel beside the list: what this row looks like, and what it would change.

        Measured against what the player is carrying rather than against a bare loadout,
        because "+2 pips" means nothing without the nine you already have, and a skin is
        measured against the one being worn -- only one can be, so that is the choice.
        """
        after = self._row_loadout(row)
        changes = loadout.compare(self._carried(), after) if after else []
        worn = self.owned_abilities.get('skin')
        if row['category'] == 'character':
            blurb = ("Looks only: the droid's moves, hitbox and numbers, in another body."
                     if row['state'] != 'locked' else      # the feat and how far, derived, are on its row
                     "Not earned yet: do the feat on its row and it is yours to wear. Looks only.")
            return {'title': row['label'], 'against': "WORN" if row['state'] == 'equipped' else "",
                    'blurb': blurb, 'skin': worn, 'changes': [], 'price': None, 'left': None}
        if row['category'] == 'blaster':
            price = row['price'] if row['state'] == 'buy' else None
            wearing = next(n for k, n, *_ in BLASTER_SKINS if k == self.blaster_skin())
            return {'title': row['label'].upper(),
                    'against': "WORN" if row['state'] == 'equipped' else f"vs {wearing} (worn)",
                    'blurb': "Looks only: how your blaster's shots look, the flash as they leave and what "
                             "they do where they land. Every number stays the same.",
                    'skin': worn, 'changes': [], 'price': price,
                    'left': None if price is None else self.total_coins - price}
        against = ""
        if row['category'] == 'skin' and after:
            against = next((f"vs {n} (worn)" for k, n, _, _ in SKINS if k == worn), "")
        elif row['category'] == 'consumable':
            against = "for one run"
        price = row['price'] if row['state'] == 'buy' else None
        levels = next((lv for k, _, _, lv in SHOP_ITEMS if k == row['key']), None)
        level = 1 if not levels else min(self._owned_level(row['key']) + 1, len(levels))
        return {'title': row['label'].split('   ')[0].upper(), 'against': against,
                'blurb': SHOP_BLURBS.get((row['key'], level), ''),
                'skin': row['key'] if row['category'] == 'skin' else worn,
                'changes': changes, 'price': price,
                'left': None if price is None else self.total_coins - price}

    def _buy(self, row):
        """Buy the next level of a row, or equip a skin or wear a character.  True if anything changed."""
        if row['category'] == 'character':          # earned, never bought: worn, or locked
            if row['state'] != 'equip':
                return False
            self.settings['character'] = row['key']
            self._apply_settings()
            self.sound.play('click')
            self._save(bank_coins=False)
            return True
        avail = self.total_coins + (self.player.coins if self.player else 0)
        worn = 'blaster_skin' if row['category'] == 'blaster' else 'skin'
        if row['state'] == 'equip':
            self.owned_abilities[worn] = row['key']
            self.sound.play('click')
        elif row['state'] == 'buy' and avail >= row['price']:
            self.total_coins -= row['price']
            now = pygame.time.get_ticks() / 1000
            self._shop_spent = (avail, avail - row['price'], now, row['key'])
            # the pip the purchase fills pops, or the row's icon when the row has no pips
            self._shop_pop = (row['key'], row['level'] if row.get('levels', 1) > 1 else None, now)
            if row['category'] in ('skin', 'blaster'):
                owned = 'owned_blaster_skins' if row['category'] == 'blaster' else 'owned_skins'
                self.owned_abilities.setdefault(owned, []).append(row['key'])
                self.owned_abilities[worn] = row['key']
            elif row['category'] == 'consumable':
                held = dict(self.owned_abilities.get('consumables') or {})
                held[row['key']] = held.get(row['key'], 0) + 1
                self.owned_abilities['consumables'] = held
            else:
                self.owned_abilities[row['key']] = self._owned_level(row['key']) + 1
            self.sound.play('purchase')                 # the till's ka-CHING
        else:
            return False
        self._save()
        return True

    # ---- Game Guide ----

    def _get_guide_sections(self):
        """Return guide content as a list of (section_title, color, lines) tuples."""
        return [
            # The intro shows this happening -- the Phantom hunting the city through its
            # sight until it finds the droid -- and this puts it into words.
            ("THE SETUP", NEON_PURPLE, [
                "Your signal link went down and you came up on your own. Nothing in this city is",
                "supposed to be running unsupervised, and it noticed the moment you were.",
                "",
                "The Phantom is what it sent after you. It does not have to stop you cleanly.",
                "It has to reach you once.",
                "",
                "ROOKIE    Standard pursuit protocol. Fixed rules, the same every run.",
                "          Learn them and you can stay ahead of them.",
                "HUNTER    Trained on runners. It reads when you jump, dash and shoot,",
                "          and it tells you what it read once it has you.",
                "",
                "The districts are not a route you picked. The city opens what it wants you in",
                "and closes the rest.",
                "",
                "There is no way out of it. There is only further than last time.",
            ]),
            ("CONTROLS", NEON_CYAN, [
                "SPACE / W / UP  —  Jump  (hold for higher jump)",
                f"LEFT / A        —  Holdback: you run at full speed ({FULL_SPEED_MULT:g}x the street's pace)",
                "                    by yourself. Hold to ease off to the street's pace, on the ground",
                "                    or in the air: stay on the roofs, keep a coin line, let a bomb land ahead.",
                f"                    Holding back also recharges the dash and Breakthrough {HOLDBACK_RECHARGE_MULT:g}x as fast.",
                "SPACE (in air)  —  Double Jump",
                "Q  (RB on a pad) —  REVERSAL: the yellow meter under your pips fills as you take coins and",
                f"                    play with style ({SUPER_CHARGE} points; a hit takes none). Full, Q turns the chase",
                f"                    round for {REVERSAL_S:g} s: the Phantom is thrown out ahead of you and flees, and",
                "                    nothing can hurt you. Run into it to STRIKE it (a dash catches it up):",
                f"                    coins each time, and strike {REVERSAL_STRIKES} banishes it"
                f" {REVERSAL_BANISH_PX // PX_PER_M} m behind",
                "                    with your trap, dash and Breakthrough ready again. Not in the Daily Run.",
                f"HOLD SPACE      —  Jet Boots (Anti-Grav Boots Lv {JET_BOOTS_LEVEL}): hover for "
                f"{seconds_text(jet_fuel_frames(JET_BOOTS_LEVEL))} ({seconds_text(jet_fuel_frames(JET_BOOTS_LEVEL + 1))}"
                f" at Lv {JET_BOOTS_LEVEL + 1}),",
                "                    holding jump as you fall once both jumps are spent. It never climbs,",
                "                    and refuels when you land. Not in the Daily Run.",
                "SHIFT           —  Dash, an invincible burst",
                f"                    One per press: it recharges in {seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 1))}"
                f" ({seconds_text(at_level(DASH_COOLDOWN_BY_LEVEL, 2))} from Lv 2). Dash again the moment",
                "                    it does and it tires: a longer recharge (amber bar), and a moment winded after.",
                "                    PERFECT DASH: dash just as the Phantom closes in (or winds up",
                "                    close by) and it staggers for a second. A perfect dash never tires,",
                "                    but only a dash you have held in reserve counts.",
                "",
                "ONCE A DISTRICT   The Phantom breaks pattern, after a warning:",
                "                    AMBUSH: it slips ahead and comes at you. Jump it, dash through, or shoot.",
                "                    SPLIT: an echo of it chases too for 8 s. It catches, but cannot shoot.",
                "F               —  Shoot at the Phantom to stun it",
                "B               —  Breakthrough: a shoulder charge that smashes a bulkhead",
                f"                    (recharges in {BREAKTHROUGH_COOLDOWN / 60:.0f} s; B on a gamepad too)",
                "LEFT + MOUSE, F —  TRAP: hold Holdback and aim with",
                "                    the mouse; F or SHIFT throws it, and letting go of Holdback puts it away.",
                f"                    One at a time, recharging in {seconds_text(at_level(TRAP_COOLDOWN_BY_LEVEL, 1))}"
                f" ({seconds_text(at_level(TRAP_COOLDOWN_BY_LEVEL, 2))} from Lv 2). It sticks where it lands,",
                f"                    and the Phantom that runs into it is BLASTED BACK {TRAP_BLAST_PX // PX_PER_M} m, stunned",
                "                    and JAMMED (throw it straight at the Phantom and it goes off at once). Your next dash into it",
                f"                    is a PERFECT DASH: +{TRAP_PAYOUT_COINS} coins, and the dash and Breakthrough recharged.",
                "ESC / P         —  Pause game",
                "M               —  Toggle sound on/off",
                "MENUS           —  Arrow keys + ENTER, the mouse, or a gamepad",
                "F11             —  Fullscreen",
                "REBIND KEYS     —  SETTINGS > CONTROLS",
                "CONTROLLER      —  A jump, X shoot, LT or RT dash, B Breakthrough,",
                "                    stick or D-pad left holdback, START pause",
                "                    LB holds back too: hold it, aim a trap with the right stick, RT throws.",
                "                    Remap it, and see what every button does, in Settings > Controls.",
            ]),
            ("GAMEPLAY", NEON_GREEN, [
                "You are a droid on a hover rig, tearing through an infinite cyberpunk city.",
                "The Phantom (red enemy) chases you from behind — don't let it catch you!",
                "Every move is yours from the first run. Coins buy upgrades and skins in the Shop.",
                "Your integrity pips are at the top-left. Every hit costs one; lose them all and you die.",
                "A fall down a pit costs a pip too, and puts you back on the street past it.",
                "The game gets harder the further you run — speed increases,",
                "  the enemy gets smarter, and new threats appear.",
                "When a run ends, a revive token brings it back where you fell (see below).",
            ]),
            ("THE HIGH ROAD  (LAUNCH PADS AND VENTS)", (0, 255, 170), [
                "Nothing up here can hurt you. Both are ways off the street, and both are optional:",
                "the road below always goes all the way through.",
                "",
                "LAUNCH PAD   A green pad with chevrons on it, under a shaft of light.",
                "  Run over it and it throws you to the rooftops -- about three times a jump.",
                "  You need no earned move for it: pads work from your first run.",
                "",
                "UPDRAFT VENT  A tall blue column with coins climbing it.",
                "  HOLD JUMP inside it to rise, let go to drop out. The height is yours to pick,",
                "  and the draught thins near the top, so you arrive rather than overshoot.",
                "  Fall off the rooftops into one and it catches you.",
                f"  RIDE ONE OUT and it turns to a DOWNDRAFT behind you for {DOWNDRAFT_FRAMES / 60:g} s: a Phantom",
                f"  following you up it is slammed to the street and staggered {DOWNDRAFT_STAGGER / 60:g} s.",
                "  It pays only with the Phantom close behind; far back, it gets there after.",
                "",
                "UP THERE the coins come thicker and there are no walls. The risk is the gaps",
                "  between the rooftops: miss one and you land back on the street, and the coin",
                "  line you were running breaks your combo.",
                "",
                "THE PHANTOM COMES UP THE WAY YOU DO. It cannot fly: with you up out of its reach",
                "  it takes a pad it runs over and climbs a vent, as you would, and otherwise jumps",
                "  -- up into the downdraft, if you rode that vent just ahead of it.",
                "  Height buys you coins and a clear road -- never safety.",
            ]),
            ("ENEMY AI  (THE PHANTOM)", NEON_RED, [
                "The Phantom watches where you are and how you move, and picks",
                "  one of six moves: advance, sprint, hold, retreat, jump, ability.",
                "",
                "Before every ability it crouches and its eyes flare: that is the tell.",
                "  Shoot it then and the ability never comes out.",
                "",
                "STEALTH MODE   — Phantom fades to a faint outline; listen for it",
                f"RAGE BURST     — Phantom gets {RAGE_SPEED_MULT:g}x speed for {RAGE_FRAMES / 60:.0f} seconds",
                "                    (only once you have the dash to answer it with)",
                f"PHASE SHIFT    — From {self.phase_shift_from_m()} m: Phantom drops under the street and runs ahead",
                f"                    as a rift to where the pace you kept its last {PHASE_PACE_FRAMES / 60:g} s will have you (never",
                f"                    under {PHASE_PACE_FLOOR:.0%} of full speed), and erupts through that mark {PHASE_MARK_FRAMES / 60:g} s later,",
                "                    higher than a jump: hold back short of it, dash past it",
                f"                    or be up above it, and it is down {PHASE_SPENT_FRAMES / 60:g} s.",
                "",
                f"JAMMED         — A trap you throw blasts it back and stops all of it for {TRAP_JAM_S:g} s: no stealth,",
                "                    rage, phase or shots, and the one it is using ends at once.",
                "                    Back on its feet it chases flat out, and the next dash into it staggers it.",
                "",
                f"From {districts.DISTRICTS[PHANTOM_SHOOTS_FROM_DISTRICT].name} it shoots too: a ball swells in front of it first, so you see it coming.",
                f"Your blaster (F) stuns it for {FIREBALL_STUN / 60:g} seconds when the shot is earned: POINT BLANK, with it",
                "right behind you, or a COUNTER, landed while it gathers itself for a trick or a shot, which",
                f"stops that too. From further off it only flinches, {BLASTER_FLINCH_FRAMES / 60:.2g} s.",
                f"It holds charges, {BLASTER_CHARGES_BY_LEVEL[0]} at first and up to {BLASTER_CHARGES_BY_LEVEL[-1]} from the Shop, each back in its recharge: tap",
                "for one shot, or hold for a burst. A shot on a Phantom it holds stacks on the stun, up to",
                f"{blaster_stack_stun(len(BLASTER_CHARGES_BY_LEVEL)) / 60:g} s: the second cages it, the third locks it still.",
                "After using an ability it has to cool down before the next one.",
                "",
                f"Out of sight behind you it runs at most x{PHANTOM_CATCHUP_MULT:g} its pace in view, never more than {PHANTOM_LEASH_PX // PX_PER_M} m",
                "  back, and the left edge flashes red as it returns. A stun within",
                f"  {STUN_FATIGUE_WINDOW / 60:g} s of the last is RESISTED: {STUN_FATIGUE_MULT:.0%} as long (not the trap, a perfect dash or a stack).",
            ]),
            ("THREATS", NEON_ORANGE, [
                f"CYBER GUN  (from {districts.DISTRICTS[CYBER_GUN_FROM_DISTRICT].name})",
                "  A violet sentinel eye on the right edge of the screen.  When it charges it locks the",
                "  height you are at and draws its sight line there: be off the line when the reticle",
                f"  closes, {CYBER_GUN_CHARGE_FRAMES / 60:g} s later. Jump, drop, or dash through the shot. Late in a run it fires two,",
                "  the second locked afresh.  A hit you take holds its fire for a while.",
                f"  CROSSFIRE: a shot you get out of the way of flies on, and stuns the Phantom behind you"
                f" for {CROSSFIRE_STUN / 60:g} s.",
                "",
                f"HELI BOMBER  (from {districts.DISTRICTS[HELI_FROM_DISTRICT].name})",
                f"  A violet drone that bombs the spot you will reach in {BOMB_FALL_FRAMES / 60:g} s at your current speed.",
                "  A ring on the street marks it and fills as the bomb falls:",
                "  hold back, let go, or jump before it lands.  One that goes off on the Phantom stuns it too.",
            ]),
            ("DAILY RUN, MISSIONS AND REVIVES", NEON_YELLOW, [
                "DAILY RUN (main menu): one level a day, the same on every attempt.",
                "  Everyone runs with the same moves: no armor, no upgrades, one life.",
                "  Your best attempt today runs beside you as a ghost marked BEST.",
                "  Play on consecutive days to build a streak: the first run of each day pays",
                f"  {DAILY_STREAK_COINS} coins per day kept, up to {DAILY_STREAK_COINS * DAILY_STREAK_CAP_DAYS}"
                f" for a streak of {DAILY_STREAK_CAP_DAYS} days or more.",
                "",
                "MISSIONS: three at a time on the PLAY screen -- one about the run, one a skill, one to try.",
                "  Each pays coins when done. Finish all three to rank up: every rank adds",
                f"  {missions.BONUS_PER_RANK:.0%} to your score in ordinary runs, up to double. A goal you have not",
                f"  finished in {missions.ROTATE_RUNS} runs makes way for another.",
                "",
                "DISTRICTS: the city changes every ~300 m, and each new district brings one new threat the",
                f"  first time through. Reaching one pays coins:"
                f" {district_coins(1)} for the second, {DISTRICT_COINS} more for each after it.",
                "",
                f"CHARACTERS: {len(unlocks.FEATS)} other bodies for the droid, each earned by a feat: reaching a district,",
                "  a long combo, bulkheads smashed, perfect dashes landed, the distance and the runs put in.",
                "  Looks only. SETTINGS > CHARACTER shows the next one and how far off it is, and so does",
                "  the card after a run.",
                "",
                "REVIVES: a continue costs a revive token, never coins. Tokens come from the shop:",
                "  each Revival Potion level starts every run with one more.",
                "  In ordinary runs a post marks your best distance in the mode you are playing.",
            ]),
            ("POWER-UPS", NEON_PINK, [
                "Hex capsules that float over the street and the ledges:",
                "",
                f"SHIELD    (blue)   — Takes the next hit and breaks; kept up to {SHIELD_FRAMES / 60:.0f} seconds.",
                f"                     Caught on it, the Phantom is blasted back and down {SHIELD_BLAST_STUN / 60:g} s.",
                f"OVERDRIVE (yellow) — {SPEED_BOOST_MULT:g}x speed for {SPEED_BOOST_FRAMES / 60:.0f} seconds, and your dashes never tire:",
                "                     chain them.",
                f"MAGNET    (pink)   — Pulls coins toward you for {MAGNET_FRAMES / 60:.0f} seconds, and each one",
                f"                     counts {MAGNET_COMBO_MULT}x on the combo and the Reversal's meter.",
                "",
                "HEAL   (green +)  — Restores one integrity pip",
                "  Only spawns once you are down to half your pips.",
                "  Rarer than other power-ups — grab them when you can!",
            ]),
            ("OBSTACLES", NEON_CYAN, [
                "WALL  (a solid cyan block in white corner brackets) — Blocks your path.",
                "  Jump over it or land on top. The enemy also gets blocked!",
                "  Walls never spawn directly below elevated platforms.",
                f"SPIKES  (red and live, from {SPIKES_FROM_CHUNK * CHUNK_WIDTH // PX_PER_M} m) — A pip and a bounce. They block nothing.",
                f"  Each bed keeps a beat: up {SPIKE_UP_FRAMES / 60:g} s, down {SPIKE_DOWN_FRAMES / 60:g} s, its tips creeping up just",
                "  before it springs. Jump it, dash through, or run over it while it is down -- hold",
                "  back if it would be up when you got there. The Phantom runs over them, but one that",
                f"  springs up under it, or that it is knocked down onto, has it staggered {SPIKE_STAGGER / 60:g} s.",
                (f"LASER GATE  (from {districts.DISTRICTS[LASER_GATE_FROM_DISTRICT].name}) — A beam too tall to jump,"
                 " armed as it comes on screen."),
                "  Hold back on the strip lit before it and it powers down until you are past. Reach",
                "  it armed and it costs a pip, or dash through. It re-arms behind you: a Phantom",
                f"  that runs into it is zapped for {LASER_GATE_STAGGER / 60:g} s.",
                "BULKHEAD  (amber, cracked, four steps up to a ledge) — Every so often one stands",
                "  across the street. Climb it for the coins over its steps and the gold charge cell",
                f"  on its ledge (+{BULKHEAD_SURGE} on the Reversal's meter), or press B for Breakthrough",
                "  and smash it: the Phantom trips on the rubble.",
            ]),
            ("SCORING", NEON_YELLOW, [
                "10 points per metre, plus 25 points per coin collected.",
                f"COMBO — coins collected in a row. Miss one and you have {COMBO_GRACE_FRAMES / 60:g} s to collect the next, or it resets.",
                "  A hit that costs a pip ends it; one your shield takes, or a dash goes through, does not.",
                "  " + ", ".join(f"x{i + 2} from {at}" for i, at in enumerate(COMBO_TIERS))
                + " in a row: what each coin is worth. Each new tier refills your trap.",
                f"  STYLE: a coin over a gap or off a launch pad counts {COMBO_STYLE_AIR}; a perfect dash adds"
                f" {COMBO_STYLE_PERFECT},",
                f"  a trap that jams the Phantom {COMBO_STYLE_JAM}, a laser gate you hold back through {COMBO_STYLE_GATE},",
                f"  a Cyber Gun shot or a bomb that lands on the Phantom {COMBO_STYLE_CROSSFIRE}, a Phase Shift"
                f" you slip {COMBO_STYLE_SLIP}.",
                "Spending coins in the shop never lowers your score.",
                "DIFFICULTY (PLAY screen) — a run's score is its level's share: "
                + ", ".join(self.difficulty_tag(lv) for lv in DIFFICULTIES)
                + ". The Daily Run is always NORMAL.",
            ]),
            ("SHOP ITEMS", NEON_GREEN, [
                # Prices come from SHOP_ITEMS, so the guide cannot drift from the shop.
                f"{name}  ({' / '.join(str(price) if price else 'yours' for price, _ in levels)})  —  {SHOP_SUMMARIES[key]}"
                for key, name, _, levels in SHOP_ITEMS
            ] + [
                f"Skins  ({min(s[3] for s in SKINS)}-{max(s[3] for s in SKINS)})  —  how you look, and nothing else.",
            ] + [
                f"{name}  ({price})  —  {desc.lower()}; buy it again for the next one."
                f"  On sale once {next(n for k, n, _c, _l in SHOP_ITEMS if k == slot)} is at its top level."
                for _, name, desc, price, (slot, _) in CONSUMABLES
            ] + [
                f"  Consumables are spent by the run that follows, up to {CONSUMABLE_MAX_STOCK} of each"
                " on the shelf, and none of them reach the Daily Run.",
            ]),
            ("TIPS & TRICKS", (255, 200, 50), [
                "1. Hold back (LEFT) only when you need to: the Phantom gains on you while you do.",
                f"2. Jump early — coyote time gives you {COYOTE_FRAMES} extra frames!",
                "3. Shoot the Phantom right before it catches you.",
                "4. Cruising untouched? The Cyber Gun will test you: watch for its reticle on you.",
                "5. Use barriers strategically — the enemy gets blocked too!",
                f"6. Jumped short of a pit? Aero Dash (Phase Dash level {DASH_AERO_LEVEL}) can carry you over.",
                "7. The day/night cycle is cosmetic — it doesn't affect gameplay.",
                "8. Every move is yours from the first run. The Shop makes each one stronger.",
            ]),
        ]

    def _draw_guide(self):
        """The guide in the menus' language: the city, the heading, the sections listed down
        the column with the one being read lit, and the page on a plate beside them.

        It was a centred cyan title with a purple shadow over a flat grid, and every section
        under a coloured bar the width of the screen."""
        self.menu.draw_page(screen, chase=False)         # the page reaches down over the street
        self.menu.draw_heading(screen, "HOW TO PLAY", "HOW THE CHASE WORKS")
        self._draw_guide_index()
        self._draw_guide_moves_row()
        self._draw_guide_page()
        on_pad = self.input.last_device == 'pad'
        self._draw_back_strip([("D-PAD" if on_pad else "UP / DOWN", "SCROLL"),
                               ("LEFT / RIGHT", "SECTION"),
                               (pad.label('a', self.input.pad_family()) if on_pad else "ENTER", "MOVE LIST"),
                               (pad.label('b', self.input.pad_family()) if on_pad else "ESC", "BACK")])

    @staticmethod
    def _guide_index_label(title):
        """A section's name for the list: THE HIGH ROAD, not THE HIGH ROAD  (LAUNCH PADS AND VENTS)."""
        return title.split("  (")[0].split(",")[0]

    def _guide_index_rows(self):
        n = len(self._get_guide_sections())
        step = GUIDE_INDEX_H + GUIDE_INDEX_GAP
        return [pygame.Rect(MenuSystem.MENU_LEFT, MenuSystem.COL_TOP + i * step, GUIDE_INDEX_W, GUIDE_INDEX_H)
                for i in range(n)]

    def _guide_moves_rect(self):
        """MOVE LIST, under the sections: the way into the move list from the guide."""
        last = self._guide_index_rows()[-1]
        return pygame.Rect(last.x, last.bottom + 16, last.width, GUIDE_INDEX_H + 8)

    def _draw_guide_moves_row(self):
        r = self._guide_moves_rect()
        lit = r.collidepoint(mouse_pos())
        gfx.rect(screen, NEON_YELLOW, r, 2 if lit else 1, border_radius=6)
        words = text_surface("MOVE LIST: EVERY MOVE, SHOWN", 22, WHITE if lit else NEON_YELLOW)
        gfx.blit(screen, words, (r.x + 14, r.y + (r.height - words.get_height()) // 2))
        gfx.polygon(screen, NEON_YELLOW, ((r.right - 22, r.centery - 6), (r.right - 12, r.centery),
                                          (r.right - 22, r.centery + 6)))

    def _draw_guide_index(self):
        current, hover = self._guide_current(), mouse_pos()
        for i, ((title, colour, _), r) in enumerate(zip(self._get_guide_sections(), self._guide_index_rows())):
            hot = i == current
            lit = hot or r.collidepoint(hover)
            if hot:
                gfx.blit(screen, edge_glow(r.width, r.height, NEON_CYAN, 60), r.topleft)
                gfx.rect(screen, NEON_CYAN, (r.x, r.y + 4, 4, r.height - 8))
                gfx.polygon(screen, NEON_CYAN, ((r.x + 14, r.centery - 6), (r.x + 24, r.centery),
                                                (r.x + 14, r.centery + 6)))
            else:
                gfx.rect(screen, colour, (r.x, r.y + 6, 2, r.height - 12))     # the section's colour, quietly
            words = text_surface(self._guide_index_label(title), 22, WHITE if lit else MenuSystem.ROW_IDLE)
            gfx.blit(screen, words, (r.x + 34, r.y + (r.height - words.get_height()) // 2))

    def _wrap_guide_line(self, text, width):
        """*text* broken at spaces into pieces no wider than *width*, keeping its own spacing."""
        font, pieces = get_font(GUIDE_LINE_PX), []
        while font.size(text)[0] > width:
            cut = max((i for i, ch in enumerate(text) if ch == " " and font.size(text[:i])[0] <= width),
                      default=None)
            if not cut:
                break
            pieces.append(text[:cut].rstrip())
            text = text[cut:].lstrip()
        return pieces + [text]

    def _guide_layout(self):
        """The page, as (kind, text, colour, indent) from the top: 'head', 'line' and 'gap'.

        A line's colour None is a key and what it does, split at the dash.  Lines too wide for
        the plate carry on, indented, under where they started."""
        sections = self._get_guide_sections()
        key = repr(sections)
        cached = getattr(self, '_guide_layout_cache', None)
        if cached and cached[0] == key:
            return cached[1]
        room = GUIDE_PLATE.w - 2 * GUIDE_PAD
        out = []
        for i, (title, colour, lines) in enumerate(sections):
            if i:
                out.append(('gap', "", None, GUIDE_SECTION_GAP))
            out.append(('head', title, colour, 0))
            for line in lines:
                if line == "":
                    out.append(('gap', "", None, GUIDE_GAP_H))
                    continue
                if line.startswith("  "):
                    indent, colour_ = 20, (160, 160, 180)
                    line = line.strip()
                elif "\u2014" in line:
                    indent, colour_ = 0, None
                else:
                    indent, colour_ = 0, (200, 200, 210)
                for j, piece in enumerate(self._wrap_guide_line(line, room - indent - (20 if colour_ is None else 0))):
                    if j == 0:
                        out.append(('line', piece, colour_, indent))
                    else:
                        out.append(('line', piece, (160, 160, 180), indent + 20))
        self._guide_layout_cache = (key, out)
        return out

    @staticmethod
    def _guide_item_h(kind, extra):
        return {'head': GUIDE_HEAD_H, 'line': GUIDE_LINE_H}.get(kind, extra)

    def _guide_offsets(self):
        """How far down the page each section starts."""
        y, out = 0, []
        for kind, _, _, extra in self._guide_layout():
            if kind == 'head':
                out.append(y)
            y += self._guide_item_h(kind, extra)
        return out

    def _guide_total_h(self):
        return sum(self._guide_item_h(k, e) for k, _, _, e in self._guide_layout())

    def _guide_view_h(self):
        return GUIDE_PLATE.h - 2 * 14

    def _guide_max_scroll(self):
        return max(0, self._guide_total_h() - self._guide_view_h())

    def _guide_current(self):
        """The section being read: the last one whose heading has reached the top of the page --
        or the one just asked for, when the page bottoms out before it can get there."""
        scroll = getattr(self, '_guide_scroll', 0)
        jump = getattr(self, '_guide_jump', None)
        if jump is not None and jump[1] == scroll:
            return jump[0]
        offsets = self._guide_offsets()
        if scroll >= self._guide_max_scroll() > 0:
            return len(offsets) - 1
        return max((i for i, top in enumerate(offsets) if top <= scroll + 4), default=0)

    def _guide_go_to(self, index):
        offsets = self._guide_offsets()
        index = max(0, min(len(offsets) - 1, index))
        self._guide_scroll = min(offsets[index], self._guide_max_scroll())
        self._guide_jump = (index, self._guide_scroll)

    def _draw_guide_page(self):
        plate = GUIDE_PLATE
        gfx.rect(screen, NEON_CYAN, (plate.x, plate.y + 8, 3, plate.h - 16))      # the shop's plate
        view = pygame.Rect(plate.x, plate.y + 14, plate.w, self._guide_view_h())
        scroll = getattr(self, '_guide_scroll', 0)
        gfx.set_clip(screen, view)
        font = CachedFont(GUIDE_LINE_PX)
        y = view.y - scroll
        x = plate.x + GUIDE_PAD
        for kind, text, colour, extra in self._guide_layout():
            h = self._guide_item_h(kind, extra)
            if y + h >= view.y and y <= view.bottom:
                if kind == 'head':
                    head = text_surface(text, GUIDE_HEAD_PX, colour)
                    gfx.blit(screen, head, (x, y + 4))
                    rule_y = y + 4 + head.get_height() // 2
                    if x + head.get_width() + 14 < plate.right - GUIDE_PAD:
                        gfx.line(screen, (36, 44, 70), (x + head.get_width() + 14, rule_y),
                                 (plate.right - GUIDE_PAD, rule_y), 1)
                elif kind == 'line' and colour is None:
                    key_txt, val = text.split("\u2014", 1)
                    k = font.render(key_txt, True, WHITE)
                    gfx.blit(screen, k, (x + extra, y))
                    gfx.blit(screen, font.render("\u2014" + val, True, (160, 160, 180)), (x + extra + k.get_width(), y))
                elif kind == 'line':
                    gfx.blit(screen, font.render(text, True, colour), (x + extra, y))
            y += h
        gfx.set_clip(screen, None)
        arrow = plate.right - 18
        if scroll > 0:
            gfx.polygon(screen, NEON_CYAN, [(arrow, view.y + 2), (arrow - 7, view.y + 12), (arrow + 7, view.y + 12)])
        if scroll < self._guide_max_scroll():
            gfx.polygon(screen, NEON_CYAN, [(arrow, view.bottom - 2), (arrow - 7, view.bottom - 12),
                                            (arrow + 7, view.bottom - 12)])

    def _handle_guide_click(self, pos):
        if self._guide_moves_rect().collidepoint(pos):
            self.sound.play('click')
            self.open_moves(STATE_GUIDE)
            return
        for i, r in enumerate(self._guide_index_rows()):
            if r.collidepoint(pos):
                self.sound.play('click')
                self._guide_go_to(i)
                return

    def _handle_guide_scroll(self, event):
        self._scroll_guide({4: -40, 5: 40}.get(event.button, 0))

    def _scroll_guide(self, delta):
        self._guide_scroll = max(0, min(self._guide_max_scroll(), getattr(self, '_guide_scroll', 0) + delta))

    def shop_caption(self):
        """The small print under the heading: the LOCKER's count of characters, and nothing in
        the SHOP.  The coins are the coin and the number beside it (_draw_shop_coins): "180
        COINS TO SPEND" was words where Aman and a friend who played it wanted a picture."""
        if getattr(self, '_shop_place', 'shop') != 'locker':
            return ""
        return f"{len(self.characters())} OF {len(skins.SKINS)} CHARACTERS EARNED"

    SHOP_COUNT_S = 0.4              # a purchase: the count runs down to what is left over this...
    SHOP_FLY_S = 0.55               # ...and its coins fly from the count into the row, the last landing by this
    SHOP_FLY_EACH_S, SHOP_FLY_N = 0.35, 5
    SHOP_COIN_ICON = 26

    def _shop_avail(self):
        return self.total_coins + (self.player.coins if self.player else 0)

    def _shop_spend_age(self, t):
        spent = getattr(self, '_shop_spent', None)
        return None if spent is None else t - spent[2]

    def shop_coins_shown(self, t=None):
        """The number beside the heading's coin: what you have, run down over SHOP_COUNT_S after a purchase."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        age, avail = self._shop_spend_age(t), self._shop_avail()
        if age is None or not 0 <= age < self.SHOP_COUNT_S:
            return avail
        was, now = self._shop_spent[0], self._shop_spent[1]
        k = out_cubic(max(0.0, age) / self.SHOP_COUNT_S)
        return round(was + (now - was) * k)

    def _shop_coins_at(self):
        """The middle of the heading's coin."""
        x = MenuSystem.MENU_LEFT + 3
        caption = self.shop_caption()
        if caption:
            x += self.menu._menu_cache()['label'].size(caption)[0] + 28
        return x + self.SHOP_COIN_ICON // 2, MenuSystem.COL_RULE_Y + 22

    def shop_flying_coins(self, t=None):
        """[(x, y, alpha)]: the coins of a purchase on their way from the heading's count into its row."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        age = self._shop_spend_age(t)
        if age is None or age >= self.SHOP_FLY_S:
            return []
        keys = [r['key'] for r in self._shop_rows()]
        if self._shop_spent[3] not in keys:
            return []
        r = self._shop_row_rect(keys.index(self._shop_spent[3]))
        (sx, sy), (ex, ey) = self._shop_coins_at(), (r.right - 40, r.centery)
        stagger = (self.SHOP_FLY_S - self.SHOP_FLY_EACH_S) / max(1, self.SHOP_FLY_N - 1)
        out = []
        for i in range(self.SHOP_FLY_N):
            u = (age - i * stagger) / self.SHOP_FLY_EACH_S
            if not 0 <= u < 1:
                continue
            e = in_out_cubic(u)
            x = sx + (ex - sx) * e + 18 * math.sin(math.pi * u) * (1 if i % 2 else -1)
            y = sy + (ey - sy) * e - 40 * math.sin(math.pi * u)
            out.append((x, y, int(255 * min(1.0, (1 - u) * 4))))
        return out

    SHOP_POP_S = 0.3                # a purchase's pop on the pip it filled (or its row's icon), gone by this
    SHOP_ROW_ICON = 30

    def shop_pop(self, t=None):
        """(row key, pip, age) while a purchase's pop is on its row, else None.  *pip* is the index
        of the level pip the purchase filled, or None for a row without pips, whose icon pops."""
        t = pygame.time.get_ticks() / 1000 if t is None else t
        pop = getattr(self, '_shop_pop', None)
        if pop is None or not 0 <= t - pop[2] < self.SHOP_POP_S:
            return None
        return pop[0], pop[1], t - pop[2]

    def shop_pop_scale(self, age):
        """How big the popping pip or icon is *age* seconds in: up fast, settling back by the end."""
        u = age / self.SHOP_POP_S
        if u < 0.3:
            return 1.0 + 0.7 * out_cubic(u / 0.3)
        return 1.0 + 0.7 * (1 - in_out_cubic((u - 0.3) / 0.7))

    @staticmethod
    def _pop_glow(colour):
        """The pop's glow: the row's colour, lifted toward white so it still shows over the row's flash."""
        return tuple(round(c + (255 - c) * 0.55) for c in colour)

    def _draw_shop_pop_flash(self, r, age, colour):
        """The row bought flashes in its colour, gone in the pop's time."""
        flash = gfx.surface((r.w, r.h), pygame.SRCALPHA)
        flash.fill((*colour, int(150 * (1 - age / self.SHOP_POP_S))))
        gfx.blit(screen, flash, r.topleft)

    def _draw_level_pips(self, x, mid, level, levels, colour, pop=None):
        """A line's level as pips after its name: one lit for each level owned.  *pop* is
        (pip, age) while a purchase's pip pops: bigger for a moment, in a glow of the row's colour."""
        for i in range(levels):
            pip = pygame.Rect(x + i * 15, mid - 5, 11, 10)
            if i < level:
                gfx.rect(screen, colour, pip, border_radius=2)
                gfx.rect(screen, WHITE, pip, 1, border_radius=2)
            else:
                gfx.rect(screen, (60, 66, 100), pip, 1, border_radius=2)
        if pop is not None and 0 <= pop[0] < levels:     # over its neighbours, in its glow
            pip, age = pygame.Rect(x + pop[0] * 15, mid - 5, 11, 10), pop[1]
            hud.glow_disc(screen, pip.center, 13, self._pop_glow(colour), 255 * (1 - age / self.SHOP_POP_S),
                          spread=14)
            k = self.shop_pop_scale(age)
            big = pygame.Rect(0, 0, round(11 * k), round(10 * k))
            big.center = pip.center
            gfx.rect(screen, colour, big, border_radius=3)
            gfx.rect(screen, WHITE, big, 2 if k > 1.2 else 1, border_radius=3)

    def shop_price_share(self, price):
        """How much of *price* you have, 0-1: the bar under a price in the preview panel."""
        return max(0.0, min(1.0, self._shop_avail() / price)) if price else 1.0

    def _draw_shop_coins(self):
        """The coins you have, as the HUD's coin box shows them: the coin, and the number beside it."""
        cx, cy = self._shop_coins_at()
        icons.blit(screen, 'coin', (cx, cy), self.SHOP_COIN_ICON)
        words = f"{self.shop_coins_shown():,}"
        hud.text_ink(screen, words, 30, NEON_YELLOW, cx + self.SHOP_COIN_ICON // 2 + 8, cy)
        for x, y, alpha in self.shop_flying_coins():
            icons.blit(screen, 'coin', (x, y), 18, alpha)

    def shop_keys(self):
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        does = "WEAR / BUY" if getattr(self, '_shop_place', 'shop') == 'locker' else "BUY"
        return [("LEFT / RIGHT", "TABS"), ("D-PAD" if on_pad else "UP / DOWN", "CHOOSE"),
                (pad.label('a', family) if on_pad else "ENTER", does),
                (pad.label('b', family) if on_pad else "ESC", "BACK")]

    def _shop_page(self):
        """The shop's page: a gradient from SHOP_BG_TOP to SHOP_BG_BOTTOM, drawn once a scale."""
        cached = self.__dict__.get('_shop_page_cache')
        if cached is None or cached[0] != gfx.scale:
            page = gfx.surface((WIDTH, HEIGHT))
            for y in range(0, HEIGHT, 2):
                k = y / (HEIGHT - 2)
                gfx.rect(page, tuple(round(a + (b - a) * k) for a, b in zip(SHOP_BG_TOP, SHOP_BG_BOTTOM)),
                         (0, y, WIDTH, 2))
            cached = self._shop_page_cache = (gfx.scale, page)
        return cached[1]

    def _draw_shop(self):
        """The shop in the menus' language: the city behind it, the heading and the coins in
        the column, the tabs as words, the list as rows with a marker and the price set right,
        the preview on a plate, and the keys along the bottom.

        It was the last screen in the old look -- a centred yellow title, rounded tabs, a
        stack of filled boxes with big yellow prices and a boxed BACK over a flat grid -- and
        stepping into it from the menu was stepping into another game."""
        gfx.blit(screen, self._shop_page(), (0, 0))   # solid: nothing of the city behind the shop
        locker = getattr(self, '_shop_place', 'shop') == 'locker'
        self.menu.draw_heading(screen, "LOCKER" if locker else "SHOP", self.shop_caption(), scrim=False)
        self._draw_shop_tabs()
        avail = self.total_coins + (self.player.coins if self.player else 0)
        mono = self.menu._menu_cache()['label']

        # Rows: mouse hover or UP / DOWN selects, click or ENTER buys the next level
        selected = getattr(self, '_shop_selected', None)
        gfx.set_clip(screen, pygame.Rect(0, SHOP_LIST_TOP, WIDTH, SHOP_LIST_BOTTOM - SHOP_LIST_TOP))
        for i, row in enumerate(self._shop_rows()):
            r = self._shop_row_rect(i)
            if r.bottom <= SHOP_LIST_TOP or r.top >= SHOP_LIST_BOTTOM:
                continue
            focus = i == selected
            state, price = row['state'], row['price']
            affordable = price is not None and avail >= price
            if state == 'equip':
                status, status_col = ("WEAR" if row['category'] == 'character' else "EQUIP"), NEON_CYAN
            elif state == 'locked':
                status, status_col = "LOCKED", (140, 140, 165)
            elif state != 'buy':
                status_col = NEON_GREEN
                status = {'owned': "OWNED", 'max': "MAX", 'equipped': "WORN" if row['category'] == 'character'
                          else "EQUIPPED"}[state]
            elif affordable:
                status, status_col = f"{price:,}", NEON_YELLOW
            else:
                status, status_col = f"{price:,}", (220, 90, 100)
            cat_col = {'ability': NEON_CYAN, 'upgrade': NEON_GREEN, 'skin': NEON_PINK,
                       'consumable': NEON_YELLOW, 'character': NEON_PURPLE,
                       'blaster': NEON_ORANGE}[row['category']]
            gfx.rect(screen, CARD_EDGE, r, 1, border_radius=4)          # each row its own, quietly
            if focus:
                gfx.blit(screen, edge_glow(r.width, r.height, NEON_CYAN, 60), r.topleft)
                gfx.rect(screen, NEON_CYAN, (r.x, r.y + 4, 4, r.height - 8))
                my = r.centery
                gfx.polygon(screen, NEON_CYAN, ((r.x + 14, my - 6), (r.x + 24, my), (r.x + 14, my + 6)))
            else:
                gfx.rect(screen, cat_col, (r.x, r.y + 6, 2, r.height - 12))   # what kind of thing, quietly
            pop = self.shop_pop()
            pop = pop if pop is not None and pop[0] == row['key'] else None
            if pop is not None:                       # a purchase: the row flashes in its colour
                self._draw_shop_pop_flash(r, pop[2], cat_col)
            name_col = WHITE if focus else MenuSystem.ROW_IDLE
            tx = r.x + 34
            if row.get('icon'):                       # what it is, as a picture, ahead of its name
                size = self.SHOP_ROW_ICON
                if pop is not None and pop[1] is None:    # no pips: the icon pops in their place
                    hud.glow_disc(screen, (r.x + 48, r.centery), 16, self._pop_glow(cat_col),
                                  230 * (1 - pop[2] / self.SHOP_POP_S), spread=12)
                    size = round(size * self.shop_pop_scale(pop[2]))
                icons.blit(screen, row['icon'], (r.x + 48, r.centery), size)
                tx = r.x + 72
            name = self.font_sm.render(row.get('name', row['label']), True, name_col)
            gfx.blit(screen, name, (tx, r.y + 5))
            if row.get('levels', 1) > 1:              # its level as pips, where "Lv 1/4" was
                self._draw_level_pips(tx + name.get_width() + 12, r.y + 5 + name.get_height() // 2,
                                      row['level'], row['levels'], cat_col,
                                      None if pop is None or pop[1] is None else (pop[1], pop[2]))
            gfx.blit(screen, self.font_sm.render(row['desc'], True, (125, 135, 165)), (tx, r.y + 29))
            tag = mono.render(status, True, status_col)
            right = r.right - 12
            if state == 'buy':                       # a price: the coin it is counted in, after it
                self._draw_coin_icon(right - 6, r.centery, 6)
                right -= 20
            gfx.blit(screen, tag, (right - tag.get_width(), r.centery - tag.get_height() // 2))
        gfx.set_clip(screen, None)

        rows = self._shop_rows()
        if rows:
            self._draw_shop_preview(rows[selected if selected is not None else 0])

        # Scroll indicators, beside the list rather than on top of its first row
        arrow = SHOP_LIST_X + SHOP_LIST_W + 12
        if self._shop_scroll > 0:
            gfx.polygon(screen, NEON_CYAN, [
                (arrow, SHOP_LIST_TOP + 2), (arrow - 7, SHOP_LIST_TOP + 12),
                (arrow + 7, SHOP_LIST_TOP + 12)])
        if self._shop_scroll < self._shop_max_scroll():
            gfx.polygon(screen, NEON_CYAN, [
                (arrow, SHOP_LIST_BOTTOM - 2), (arrow - 7, SHOP_LIST_BOTTOM - 12),
                (arrow + 7, SHOP_LIST_BOTTOM - 12)])
        self._draw_shop_coins()                     # last: its coins fly down over the rows
        self._draw_back_strip(self.shop_keys())

    @staticmethod
    def _preview_pose(seconds):
        """(pose, how far through it): the figure's cycle, so a skin is seen moving.

        The poses differ in proportion rather than position, so held still they read as
        a shrug.  The phase is what lets the jump actually leave the ground.
        """
        whole = sum(hold for _, hold in PREVIEW_POSES)
        at = seconds % whole
        for pose, hold in PREVIEW_POSES:
            if at < hold:
                return pose, at / hold
            at -= hold
        return PREVIEW_POSES[0][0], 0.0

    PREVIEW_SCALE = 2.0            # the figure is drawn at this size, not blown up to it

    def _preview_runner(self, at, colour, pose, frame, ghost=0, scale=None):
        """The bot, drawn for the panel at the size it is shown, so it is not a thumbnail
        stretched to fit.  *at* is where its feet go."""
        scale = self.PREVIEW_SCALE if scale is None else scale
        out = (int(RUNNER_W * scale), int(RUNNER_H * scale))
        sprite = runner_frame(colour, (18, 18, 30), NEON_PINK, pose, frame, ghost, out)
        gfx.blit(screen, sprite, (at[0] - RUNNER_AX * scale, at[1] - RUNNER_AY * scale))

    def _preview_pips(self, area, now, added, t):
        """A row of integrity pips, with the one being bought arriving lit."""
        total = now + added
        width = total * (self.PIP_W + self.PIP_GAP) - self.PIP_GAP
        x, y = area.centerx - width // 2, area.centery - self.PIP_H // 2
        pulse = abs(math.sin(t * 3))
        for i in range(total):
            rect = pygame.Rect(x + i * (self.PIP_W + self.PIP_GAP), y, self.PIP_W, self.PIP_H)
            if i < now:
                gfx.rect(screen, NEON_GREEN, rect, border_radius=3)
                gfx.rect(screen, WHITE, rect, 2, border_radius=3)
            else:
                gfx.rect(screen, (int(40 + 120 * pulse), int(90 + 140 * pulse), 60), rect, border_radius=3)
                gfx.rect(screen, NEON_YELLOW, rect, 2, border_radius=3)

    # ---- the scenes' paths, kept apart from the drawing so they can be checked ----------
    # Offsets are from the middle of the stage; lift is height above its floor.
    PREVIEW_WALL = (-10, 20)            # the wall the double jump has to clear
    PREVIEW_WALL_H = 56                 # ...taller than one jump (PREVIEW_HOP) reaches
    PREVIEW_HOP, PREVIEW_HOP2 = 40, 78
    PREVIEW_PIT = (-60, 100)            # the pit only an Aero Dash crosses
    PREVIEW_AERO_LIFT = 56

    @classmethod
    def _double_jump_path(cls, t, single=False):
        """(x, lift) of a runner who jumps, then jumps again over the wall; *single* never does."""
        p = t % 2.4
        x = -200 + 170 * p
        start, kick = 0.55, 0.85
        if p < start:
            return x, 0.0
        first = cls.PREVIEW_HOP * math.sin(math.pi * min(1.0, (p - start) / 0.7))
        if single or p < kick:
            return x, max(0.0, first) if p < start + 0.7 else 0.0
        s, at_kick = p - kick, cls.PREVIEW_HOP * math.sin(math.pi * (kick - start) / 0.7)
        grav = 900.0
        up = math.sqrt(2 * grav * (cls.PREVIEW_HOP2 - at_kick))
        return x, max(0.0, at_kick + up * s - 0.5 * grav * s * s)

    PREVIEW_SMASH_S = 2.0               # Wall Breaker's scene: run in, dash, through the wall, on
    PREVIEW_SMASH_DASH_AT = 0.9
    PREVIEW_SMASH_WALL = (10, 50, 56)   # its left from the middle, width, height

    @classmethod
    def _wall_smash_path(cls, t):
        """Wall Breaker's scene at *t*: (runner x from the middle, dashing, frames since the wall
        went or None).  It runs on as the other dash scenes do, at 150 px/s and 520 more dashing."""
        p = t % cls.PREVIEW_SMASH_S
        start = cls.PREVIEW_SMASH_DASH_AT
        x = -230 + 150 * p + 520 * min(max(p - start, 0.0), 0.18)
        x0 = -230 + 150 * start
        hit = start + (cls.PREVIEW_SMASH_WALL[0] - 22 - x0) / 670     # its front reaches the wall
        return x, 0 < p - start < 0.18, ((p - hit) * 60 if p >= hit else None)

    def _draw_wall_smash_scene(self, mid, ground, colour, t, frame, shadow):
        """A dash into a street wall: the wall bursts into its own navy-and-cyan pieces, thrown on
        the way the runner went, and the runner runs on through where it stood."""
        x, dashing, since = self._wall_smash_path(t)
        wl, ww, wh = self.PREVIEW_SMASH_WALL
        r = pygame.Rect(int(mid + wl), ground - wh, ww, wh)
        if since is None:
            gfx.blit(screen, hl.scan_block(r.w, r.h, hl.WALL), r.topleft)
            gfx.rect(screen, hl.mul(hl.WALL, 0.8), r, 2)
            gfx.line(screen, hl.mix(hl.WALL, WHITE, 0.6), (r.x, r.y), (r.right, r.y), 2)
        else:
            if since < 8:                               # the hit: a flash and a ring off the wall's face
                k = since / 8
                gfx.circle(screen, (200, 250, 255), r.center, int(10 + 40 * k), max(1, int(4 * (1 - k))))
            rng = random.Random(7)
            for i in range(9):
                px = r.x + (i % 3 + 0.5) * r.w / 3
                py = r.y + (i // 3 + 0.5) * r.h / 3
                vx, vy = rng.uniform(2.5, 6.5), -rng.uniform(2.0, 6.0)
                spin, size = rng.uniform(-0.3, 0.3), rng.uniform(7, 11)
                land = (-vy + math.sqrt(vy * vy + 2 * 0.8 * (ground - 4 - py))) / 0.8
                age = min(since, land)
                cx, cy = px + vx * age, py + vy * age + 0.4 * age * age
                angle = spin * age
                pts = [(cx + size * math.cos(angle + a), cy + size * 0.8 * math.sin(angle + a))
                       for a in (0.3, 2.0, 3.6, 5.0)]
                gfx.polygon(screen, (22, 30, 56), pts)
                gfx.polygon(screen, (200, 250, 255) if since < 4 else (0, 150, 185), pts, 1)
        if dashing:
            for i, alpha in enumerate((60, 120)):
                self._preview_runner((mid + x - (2 - i) * 50, ground), colour, 'dash', frame, alpha, 1.6)
            gfx.blit(screen, alpha_ellipse(100, 40, (*NEON_CYAN, 60)), (int(mid + x) - 50, ground - 70))
        shadow(mid + x)
        self._preview_runner((mid + x, ground), colour, 'dash' if dashing else 'run', frame, scale=1.6)

    @classmethod
    def _aero_dash_path(cls, t):
        """(x, lift) of a runner who jumps at the pit's edge and dashes across it at that height."""
        p, run, h = t % 2.4, 170.0, cls.PREVIEW_AERO_LIFT
        jump_at = (cls.PREVIEW_PIT[0] - 35 + 230) / run           # 35 px short of the edge
        x0 = -230 + run * jump_at
        dash_at, dash_for, dash_speed = jump_at + 0.28, 0.3, 520.0
        if p < jump_at:
            return -230 + run * p, 0.0
        if p < dash_at:
            return x0 + run * (p - jump_at), h * math.sin(math.pi / 2 * (p - jump_at) / 0.28)
        x1 = x0 + run * 0.28
        if p < dash_at + dash_for:
            return x1 + dash_speed * (p - dash_at), float(h)
        s, x2 = p - dash_at - dash_for, x1 + dash_speed * dash_for
        return x2 + run * s, max(0.0, h - 0.5 * 1400 * s * s)

    PREVIEW_JET_PIT = (-110, 95)        # the pit a double jump falls into and Jet Boots hover over
    JET_SCENE_S = 3.2                   # the Jet Boots scene's own period
    JET_SCENE_HOVER_S = 0.55            # its hover at level 2: longer at 3, by the ratio of the tanks
    JET_SCENE_SINK = 12.0               # px a second, hovering
    JET_SCENE_RUN, JET_SCENE_GRAV = 170.0, 900.0

    @classmethod
    def _jet_path(cls, t, level, hover=True):
        """(x, lift, thrust) of a runner who jumps at the pit's edge, jumps again at the top and hovers
        across on Jet Boots of *level*; thrust is how hard the boots fire, 0-1.  *hover* False: the same
        jumps without them, which come down in the pit (lift below 0 there, for the scene's dots)."""
        run, grav, hop, hop2 = cls.JET_SCENE_RUN, cls.JET_SCENE_GRAV, cls.PREVIEW_HOP, cls.PREVIEW_HOP2
        p = t % cls.JET_SCENE_S
        jump_at = (cls.PREVIEW_JET_PIT[0] - 40 + 240) / run         # 40 px short of the edge
        x = -240 + run * p
        s = p - jump_at
        v1, v2 = math.sqrt(2 * grav * hop), math.sqrt(2 * grav * (hop2 - hop))
        up1, up2 = v1 / grav, v2 / grav
        hold = cls.JET_SCENE_HOVER_S * jet_fuel_frames(level) / jet_fuel_frames(JET_BOOTS_LEVEL) if hover else 0.0
        if s < 0:
            lift, thrust = 0.0, 0.0
        elif s < up1:
            lift, thrust = v1 * s - 0.5 * grav * s * s, 0.0
        elif s < up1 + up2:
            s -= up1
            lift, thrust = hop + v2 * s - 0.5 * grav * s * s, 0.0
        elif s < up1 + up2 + hold:
            s -= up1 + up2
            lift, thrust = hop2 - cls.JET_SCENE_SINK * s, smoothstep(min(1.0, s / 0.1, (hold - s) / 0.12))
        else:
            s -= up1 + up2 + hold
            lift, thrust = hop2 - cls.JET_SCENE_SINK * hold - cls.JET_SCENE_SINK * s - 0.5 * grav * s * s, 0.0
        left, right = cls.PREVIEW_JET_PIT
        if not (left < x < right and not hover):
            lift = max(0.0, lift)
        return x, lift, thrust

    def _jet_fuel_left(self, t, level):
        """How full the scene's tank is, 0-1: drained by the hover, refilled quickly once down."""
        hold = self.JET_SCENE_HOVER_S * jet_fuel_frames(level) / jet_fuel_frames(JET_BOOTS_LEVEL)
        burnt, landed_at = 0.0, None
        step = 1 / 60
        for i in range(int((t % self.JET_SCENE_S) / step) + 1):
            _, lift, thrust = self._jet_path(i * step, level)
            if thrust > 0:
                burnt += step
            elif burnt and lift == 0:
                landed_at = i * step if landed_at is None else landed_at
        fuel = 1 - min(1.0, burnt / hold)
        if landed_at is not None:
            fuel = min(1.0, fuel + ((t % self.JET_SCENE_S) - landed_at) / JET_REFILL_S)
        return fuel

    TRAP_SCENE_S = 3.0              # the trap scene's own period: thrown, armed, sprung, jammed

    def _draw_trap_scene(self, area, ground, mid, colour, t, frame, shadow):
        """Thrown back on a lob, it sticks in the street; the Phantom runs onto it and is torn by
        static, JAMMED, while the runner keeps running."""
        gfx.rect(screen, (70, 70, 100), (area.x, ground, area.w, 3))
        p = t % self.TRAP_SCENE_S
        rx, tx = mid + 110, mid - 40                   # the runner, and where the trap lands
        hand = (rx - 10, ground - 34)
        throw, land, sprung = 0.15, 0.75, 1.55          # seconds into the cycle
        if throw <= p < land:                           # in flight: a lob back over the street
            k = (p - throw) / (land - throw)
            x = hand[0] + (tx - hand[0]) * k
            y = hand[1] + (ground - hand[1]) * k - 95 * math.sin(math.pi * k)
            fly = traps.Trap(x, y, (tx - hand[0]) / 36, -6 + 12 * k)
            fly.age = int(p * 60)
            traps.draw_trap(screen, fly, 0)
        elif land <= p < sprung:
            traps.draw_trap(screen, traps.Trap.armed_at(tx, ground), 0)
        # The Phantom comes on from the left, onto the trap, and is held there
        px = area.x - 40 + (tx - area.x + 40) * min(1.0, max(0.0, (p - 0.4) / (sprung - 0.4)))
        if p >= 0.4:
            shadow(px, 50)
            phantom_big(screen, (px, ground), 1.3, int(t * PHANTOM_FPS) % PHANTOM_FRAMES)
        if p >= sprung:
            traps.draw_static(screen, px, ground, 52, 60, int(t * 60))
            word = text_surface("JAMMED", 22, traps.COLOUR)
            gfx.blit(screen, word, (int(px) - word.get_width() // 2, ground - 112))
        shadow(rx, 46)
        self._preview_runner((rx, ground), colour, 'run', frame, scale=1.4)

    def _draw_jet_scene(self, area, ground, mid, colour, t, frame, level):
        """Jet Boots: up, up again, and the hover that carries the double jump over a pit it falls into."""
        left, right = self.PREVIEW_JET_PIT
        gfx.rect(screen, (70, 70, 100), (area.x, ground, mid + left - area.x, 3))
        gfx.rect(screen, (70, 70, 100), (mid + right, ground, area.right - mid - right, 3))
        gfx.rect(screen, (8, 8, 16), (mid + left, ground + 3, right - left, 20))
        # Where the double jump alone comes down: in it
        for i in range(60):
            gx, gy, _ = self._jet_path(i * 0.03, level, hover=False)
            if gx > left - 30 and -30 < gy and i % 2 == 0:
                gfx.circle(screen, (90, 90, 120), (int(mid + gx), int(ground - gy)), 2)
        x, lift, thrust = self._jet_path(t, level)
        fuel = self._jet_fuel_left(t, level)
        low = 1.0 if fuel <= 0 else max(0.0, 1.0 - fuel / JET_LOW)
        gfx.blit(screen, alpha_ellipse(max(26, int(56 - lift * 0.3)), 10, (0, 0, 0, 70)),
                 (int(mid + x) - max(26, int(56 - lift * 0.3)) // 2, ground - 4))
        jet_flames(screen, mid + x, ground - lift + 1, thrust, low if thrust else 0.0, NEON_PINK, 1.35, 7)
        self._preview_runner((mid + x, ground - lift), colour, 'jump' if lift > 0 else 'run', frame, scale=1.35)
        # The tank, in the stage's corner as the HUD shows it, to scale: level 3's is longer, with
        # level 2's end marked on it (over the bot's head it ran off the top of the stage)
        full = 120 * jet_fuel_frames(level) / jet_fuel_frames(99)
        label = text_surface("FUEL", 16, (200, 200, 220))
        bar = pygame.Rect(area.right - 16 - int(full), area.y + 16, int(full), 8)
        gfx.blit(screen, label, (bar.x - label.get_width() - 8, bar.centery - label.get_height() // 2))
        fill = hud.JET_EMPTY if fuel <= 0 else hud.JET_LOW_COLOUR if fuel < JET_LOW else hud.JET_COLOUR
        gfx.rect(screen, (40, 40, 60), bar, border_radius=3)
        gfx.rect(screen, fill, (bar.x, bar.y, int(bar.w * fuel), bar.h), border_radius=3)
        if level > JET_BOOTS_LEVEL:
            tick = bar.x + int(bar.w * jet_fuel_frames(JET_BOOTS_LEVEL) / jet_fuel_frames(level))
            gfx.rect(screen, WHITE, (tick, bar.y - 2, 2, bar.h + 4))

    @staticmethod
    def _magnet_rings():
        """(the reach now, the reach with Magnet+), in stage pixels, in their true proportion."""
        outer = 92.0
        return outer * MAGNET_PULL_RADIUS / MAGNET_PULL_RADIUS_UPGRADED, outer

    def _dotted_ring(self, centre, radius, colour, dots=40):
        for i in range(dots):
            a = 2 * math.pi * i / dots
            gfx.circle(screen, colour, (int(centre[0] + radius * math.cos(a)), int(centre[1] + radius * math.sin(a))), 2)

    def _spikes(self, x, ground, n=3, lit=False):
        for i in range(n):
            left = x + i * 20
            colour = WHITE if lit else NEON_RED
            gfx.polygon(screen, colour, [(left, ground), (left + 10, ground - 28), (left + 20, ground)])

    # A blaster skin's preview (the LOCKER): the droid fires back at a Phantom, twice a loop -- the
    # first glances off it (a flinch), the second lands (a stun) -- so every part of the skin is seen
    SKIN_PREVIEW_S = 2.4
    SKIN_SHOTS = ((0.15, 'flinch'), (1.15, 'stun'))     # (leaves at, s into the loop; what it does)
    SKIN_FLIGHT_S = 0.42
    SKIN_SCALE = 1.6

    def _draw_blaster_skin_preview(self, area, skin, colour, t, shadow):
        ground, k = area.bottom - 10, self.SKIN_SCALE
        since = t % self.SKIN_PREVIEW_S
        me, foe = area.right - 110, area.x + 110
        gun, by = me - 29, ground - 50                  # the blaster, at the droid's hip
        hit_x = foe + 14
        gfx.rect(screen, (70, 70, 100), (area.x, ground, area.w, 3))
        # the Phantom: knocked back a little by each hit, and seeing stars after the stun
        knock = 0.0
        for leaves, kind in self.SKIN_SHOTS:
            since_hit = since - leaves - self.SKIN_FLIGHT_S
            if 0 <= since_hit < 0.3:
                knock = max(knock, (10 if kind == 'stun' else 4) * (1 - since_hit / 0.3))
        stunned = since >= self.SKIN_SHOTS[1][0] + self.SKIN_FLIGHT_S
        frame = 0 if stunned else int(t * PHANTOM_FPS) % PHANTOM_FRAMES
        fx = foe - knock * 2
        shadow(fx, 56)
        self.menu._blit_menu_sprite(screen, phantom_frame((150, 30, 45), NEON_RED, frame, 0), (fx, ground),
                                    ANCHOR_X, ANCHOR_Y, scale=k)
        for ex, ey in eye_positions(0):
            gfx.circle(screen, (255, 190, 60), (int(fx + ex * k), int(ground + ey * k)), 3)
        if stunned:
            top = ground - 45 * k - 12
            for i in range(3):
                a = t * 5 + i * math.tau / 3
                gfx.circle(screen, (34, 0, 70), (int(fx + math.cos(a) * 22), int(top + math.sin(a) * 5)), 5)
                gfx.circle(screen, NEON_YELLOW, (int(fx + math.cos(a) * 22), int(top + math.sin(a) * 5)), 3)
        # the droid, running on, firing back over its shoulder
        shadow(me)
        self._preview_runner((me, ground), colour, 'run', int(t * 12) % RUNNER_FRAMES, scale=k)
        for leaves, kind in self.SKIN_SHOTS:
            gone = since - leaves
            if 0 <= gone < blaster_art.MUZZLE_FRAMES / 60:
                blaster_art.muzzle(screen, gun, by, -1, gone * 60 / blaster_art.MUZZLE_FRAMES, skin=skin)
            travel = gone / self.SKIN_FLIGHT_S
            if 0 <= travel < 1:
                bx = gun - 10 - travel * (gun - 10 - hit_x)
                flown = int(gone * 60)
                trail = [(bx + 14 * j, by) for j in range(min(7, flown), 0, -1)]
                blaster_art.bolt(screen, bx, by, -1, trail, flown, skin=skin)
            left = blaster_art.IMPACT_FRAMES[kind] - int((gone - self.SKIN_FLIGHT_S) * 60)
            if 0 < left <= blaster_art.IMPACT_FRAMES[kind]:
                blaster_art.impact(screen, hit_x - knock * 2, by, kind, left, skin=skin)

    PREVIEW_SHOT_S = 1.2            # a shot's flight across the blaster's preview...
    PREVIEW_ROUND_LEAD_S = 0.34     # ...and how long after one the next of its round leaves

    def _draw_preview_scene(self, area, row, colour, t):
        """The ability happening, rather than described: what the shop is selling, in motion.

        Everything is clipped to *area*, because a figure that leaps has to be allowed to
        leap without landing in the heading.
        """
        # Each scene keeps its own period.  Wrapping them all in one outer loop snapped
        # the dash and the jump part-way through, every time the two did not divide.
        key, ground = row['key'], area.bottom - 10
        mid = area.centerx
        frame = int(t * 12) % RUNNER_FRAMES
        gfx.set_clip(screen, area)
        if row.get('category') == 'character':      # the LOCKER: the character itself, running
            k = 1.7
            self._draw_character_preview(area.x + 16, area.bottom - 14 - round(skins.SKIN_AY * k) - 6, k,
                                         name=key, span=area.w - 32)
            if row['state'] == 'locked':            # shown, but plainly not yours yet
                gfx.blit(screen, alpha_rect(area.w, area.h, (10, 10, 24, 150)), area.topleft)
                word = text_surface("LOCKED", 34, (190, 190, 210))
                gfx.blit(screen, word, (area.centerx - word.get_width() // 2, area.y + 16))
            gfx.set_clip(screen, None)
            return

        def shadow(x, w=60):
            gfx.blit(screen, alpha_ellipse(w, 10, (0, 0, 0, 70)), (int(x) - w // 2, ground - 4))

        if row.get('category') == 'blaster':
            self._draw_blaster_skin_preview(area, key, colour, t, shadow)
            gfx.set_clip(screen, None)
            return
        if key == 'shoot':
            # Shots leave backwards (in the blaster skin worn), which is the way the blaster fires: every charge of the
            # level on sale, held down as a burst, the cells over the droid emptying as they go.
            shadow(mid + 70)
            self._preview_runner((mid + 70, ground), colour, 'run', frame, scale=2.0)
            on_sale = min(self._owned_level('shoot') + 1, len(BLASTER_CHARGES_BY_LEVEL))
            shots = at_level(BLASTER_CHARGES_BY_LEVEL, on_sale)
            flight, lead = self.PREVIEW_SHOT_S, self.PREVIEW_ROUND_LEAD_S
            since = t % (flight + lead * (shots - 1))
            by, gun = ground - 62, mid + 34
            for shot in range(shots):
                gone = since - shot * lead
                travel = gone / flight
                if 0 <= gone < blaster_art.MUZZLE_FRAMES / 60:
                    blaster_art.muzzle(screen, gun, by, -1, gone * 60 / blaster_art.MUZZLE_FRAMES,
                                       skin=self.blaster_skin())
                if not 0 <= travel <= 1:
                    continue                            # not left yet, or gone
                bx = gun - 10 - travel * (area.w * 0.46)
                tick = int(gone * 60)
                trail = [(bx + 14 * k, by) for k in range(min(7, tick), 0, -1)]
                blaster_art.bolt(screen, bx, by, -1, trail, tick, skin=self.blaster_skin())
            fired = min(shots, int(since / lead) + 1) if since < flight else shots
            for cell in range(shots):                   # the ammo, emptying as the burst goes
                loaded = cell < shots - fired or since > flight + lead * (shots - 1) - 0.25
                r =pygame.Rect(mid + 70 - shots * 9 + cell * 18, ground - 128, 14, 24)
                gfx.rect(screen, blaster_art.INK, r.inflate(4, 4), border_radius=4)
                gfx.rect(screen, blaster_art.CYAN if loaded else (40, 40, 70), r, border_radius=3)
        elif key == 'dash':
            # What the level on sale adds: through spikes, again sooner, or across a pit.
            on_sale = min(self._owned_level('dash') + 1, len(self._levels_of('dash')))
            scene = ('aero' if on_sale == DASH_AERO_LEVEL else 'smash' if on_sale == DASH_WALL_BREAK_LEVEL
                     else 'spikes' if on_sale <= 1 else 'recharge')
            floor = (area.x, ground, area.w, 3)
            if scene == 'aero':
                left, right = self.PREVIEW_PIT
                gfx.rect(screen, (70, 70, 100), (area.x, ground, mid + left - area.x, 3))
                gfx.rect(screen, (70, 70, 100), (mid + right, ground, area.right - mid - right, 3))
                gfx.rect(screen, (8, 8, 16), (mid + left, ground + 3, right - left, 20))
                # Where a plain jump from the same edge comes down: in it
                for i in range(12):
                    s = i * 0.05
                    gx, gy = mid + left - 35 + 170 * s, self.PREVIEW_AERO_LIFT * math.sin(math.pi * s / 0.56)
                    if gy > -40:
                        gfx.circle(screen, (90, 90, 120), (int(gx), int(ground - gy)), 2)
                x, lift = self._aero_dash_path(t)
                dashing = abs(lift - self.PREVIEW_AERO_LIFT) < 0.5
                if dashing:
                    for i, alpha in enumerate((60, 120)):
                        self._preview_runner((mid + x - (2 - i) * 46, ground - lift), colour, 'dash', frame, alpha, 1.4)
                    gfx.blit(screen, alpha_ellipse(90, 34, (*NEON_CYAN, 60)), (int(mid + x) - 45, int(ground - lift) - 52))
                shadow(mid + x, 46)
                self._preview_runner((mid + x, ground - lift), colour, 'dash' if dashing else ('jump' if lift else 'run'),
                                     frame, scale=1.4)
            elif scene == 'smash':
                gfx.rect(screen, (70, 70, 100), floor)
                self._draw_wall_smash_scene(mid, ground, colour, t, frame, shadow)
            else:
                gfx.rect(screen, (70, 70, 100), floor)
                cycle = 1.6 if scene == 'recharge' else 2.2
                p = t % cycle
                rows = (-70, 90) if scene == 'recharge' else (10,)
                x = -230 + 150 * p
                dash_s = 0.0
                for sx in rows:                         # a dash starts 70 px before each row of spikes
                    start = (sx - 70 + 230) / 150
                    if p > start:
                        dash_s += min(p - start, 0.18)
                x += dash_s * 520
                dashing = any(0 < p - (sx - 70 + 230) / 150 < 0.18 for sx in rows)
                for sx in rows:
                    self._spikes(mid + sx, ground, lit=dashing and abs(mid + x - (mid + sx + 30)) < 70)
                if dashing:
                    for i, alpha in enumerate((60, 120)):
                        self._preview_runner((mid + x - (2 - i) * 50, ground), colour, 'dash', frame, alpha, 1.6)
                    gfx.blit(screen, alpha_ellipse(100, 40, (*NEON_CYAN, 60)), (int(mid + x) - 50, ground - 70))
                shadow(mid + x)
                self._preview_runner((mid + x, ground), colour, 'dash' if dashing else 'run', frame, scale=1.6)
                if scene == 'recharge':                 # the recharge, refilling between the two
                    since = min(p - (rows[0] - 70 + 230) / 150, 99) if p > (rows[0] - 70 + 230) / 150 else 99
                    full = min(1.0, max(0.0, since / 0.9))
                    bar = pygame.Rect(int(mid + x) - 30, ground - 128, 60, 6)
                    gfx.rect(screen, (40, 40, 60), bar, border_radius=3)
                    gfx.rect(screen, NEON_CYAN, (bar.x, bar.y, int(bar.w * full), bar.h), border_radius=3)
        elif key == 'double_jump' and min(self._owned_level('double_jump') + 1, 3) >= JET_BOOTS_LEVEL:
            self._draw_jet_scene(area, ground, mid, colour, t, frame, min(self._owned_level('double_jump') + 1, 3))
        elif key == 'double_jump':
            # Up, and up again, over a wall one jump does not clear: the second is what is sold.
            gfx.rect(screen, (70, 70, 100), (area.x, ground, area.w, 3))
            wl, wr = self.PREVIEW_WALL
            gfx.rect(screen, PLATFORM_SIDE, (mid + wl, ground - self.PREVIEW_WALL_H, wr - wl, self.PREVIEW_WALL_H))
            gfx.rect(screen, NEON_CYAN, (mid + wl, ground - self.PREVIEW_WALL_H, wr - wl, 3))
            # how high one jump gets: short of the top
            for gx in range(int(mid + wl - 60), int(mid + wl), 8):
                gfx.rect(screen, (90, 90, 120), (gx, ground - self.PREVIEW_HOP - 2, 4, 2))
            x, lift = self._double_jump_path(t)
            p = t % 2.4
            if 0.85 <= p < 1.05:                       # the kick that starts the second one
                k = (p - 0.85) / 0.2
                gfx.circle(screen, NEON_CYAN, (int(mid + x), int(ground - lift + 6)), int(8 + 26 * k), 2)
                for i in range(8):
                    a = math.pi * (0.15 + 0.7 * i / 7)
                    r0, r1 = 10 + 20 * k, 18 + 30 * k
                    gfx.line(screen, NEON_GREEN, (mid + x + r0 * math.cos(a), ground - lift + 6 + r0 * math.sin(a)),
                             (mid + x + r1 * math.cos(a), ground - lift + 6 + r1 * math.sin(a)), 2)
            shadow(mid + x, max(26, int(56 - lift * 0.3)))
            self._preview_runner((mid + x, ground - lift), colour, 'jump' if lift > 0 else 'run', frame, scale=1.35)
        elif key == 'trap':
            self._draw_trap_scene(area, ground, mid, colour, t, frame, shadow)
        elif key == 'magnet_upgrade':
            # The reach now and the reach with Magnet+, to scale; what only the wider one
            # takes in is pulled across, so the difference is the thing you watch.
            rx, ry = mid - 120, ground - 44
            inner, outer = self._magnet_rings()
            pulse = 0.6 + 0.4 * abs(math.sin(t * 3))
            self._dotted_ring((rx, ry), inner, (110, 110, 140))
            self._dotted_ring((rx, ry), outer, tuple(int(c * pulse) for c in NEON_PINK))
            gfx.blit(screen, text_surface("NOW", 18, (150, 150, 175)), (rx - 14, ry - inner - 18))
            gfx.blit(screen, text_surface("MAGNET+", 18, NEON_PINK), (rx - 30, ry - outer - 20))
            shadow(rx)
            self._preview_runner((rx, ground), colour, 'run', frame, scale=1.6)
            for i, lane in enumerate((-60, -20, 20, 50)):
                phase = (t / 2.0 + i / 4.0) % 1.0
                cx, cy = area.right - 20 - phase * (area.right - 20 - rx), ry + lane
                d = math.hypot(cx - rx, cy - ry)
                if d < outer:                              # caught: drawn in along a curve
                    k = 1 - (d - inner * 0.4) / max(1.0, outer - inner * 0.4)
                    k = max(0.0, min(1.0, k))
                    cx, cy = cx + (rx - cx) * k * k, cy + (ry - cy) * k * k
                    gfx.line(screen, (*NEON_PINK[:3],), (int(cx), int(cy)), (int(cx + 14), int(cy)), 1)
                    if math.hypot(cx - rx, cy - ry) < 16:
                        gfx.circle(screen, NEON_YELLOW, (int(rx), int(ry)), 6, 1)
                        continue
                self._draw_coin_icon(int(cx), int(cy), 7)
        elif key in ('armor_level', 'spare_pip'):
            have = int(loadout.stats(self.owned_abilities)[0].value)
            self._preview_pips(area, have, 1, t)
        elif key in ('revival_potion', 'spare_revive'):
            # The tokens are drawn beside the bot rather than alone in the middle: on
            # their own they read as two dots on a dark panel, with nothing to say they
            # are what gets you back up.
            have = int(self.owned_abilities.get('revival_potion', 0) or 0)
            shadow(mid - 110)
            self._preview_runner((mid - 110, ground), colour, 'run', frame, scale=2.0)
            row_y = ground - 62
            for i in range(have + 1):
                x, fresh = mid + 24 + i * 54, i == have
                if not fresh:
                    gfx.circle(screen, NEON_GREEN, (x, row_y), 17)
                    continue
                pulse = abs(math.sin(t * 3))
                gfx.circle(screen, NEON_YELLOW, (x, row_y - int(4 * pulse)), 17, 3)
                gfx.circle(screen, (int(40 + 90 * pulse), int(110 + 130 * pulse), 70),
                           (x, row_y - int(4 * pulse)), 12)
        else:
            pose, phase = self._preview_pose(t)
            lift = 34 * math.sin(math.pi * phase) if pose == 'jump' else 0
            drift = 54 * (phase - 0.5) if pose == 'dash' else 0
            shadow(mid + drift, max(30, int(60 - lift)))
            self._preview_runner((mid + drift, ground - lift), colour, pose, frame, scale=2.0)
        gfx.set_clip(screen, None)

    def _draw_preview_bar(self, x, y, width, change):
        """One stat as a length: what it is now, and the piece this purchase adds or takes.

        A yes-or-no has no length to draw.  Giving it the full bar said "all of this is
        gone" in a stripe the size of the whole panel, which reads as a magnitude beside
        stats that are one, and the words already say it exactly.
        """
        if loadout.FULL.get(change.label) == 1:
            return
        gfx.rect(screen, (34, 34, 54), (x, y, width, 7), border_radius=3)
        lo, hi = sorted((change.was_part, change.now_part))
        gfx.rect(screen, (95, 100, 130), (x, y, int(width * lo), 7), border_radius=3)
        if hi > lo:
            gfx.rect(screen, NEON_GREEN if change.direction > 0 else NEON_RED,
                     (x + int(width * lo), y, max(2, int(width * (hi - lo))), 7), border_radius=3)

    PREVIEW_STAGE_H = 190
    PREVIEW_BLURB_PX = 22

    def _wrap(self, text, size, width):
        """*text* broken into lines no wider than *width* at *size*."""
        font, lines, line = get_font(size), [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and font.size(trial)[0] > width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + ([line] if line else [])

    def _draw_shop_preview(self, row):
        """Beside the list: the thing happening, what it is, and every number it moves.

        The panel is as tall as what it holds.  It used to run to the bottom of the list
        whatever it held, and was empty for a third of its height; a skin's said
        "Nothing it would change" and little else.
        """
        view = self._shop_preview(row)
        x, top, w = SHOP_PANEL_X, SHOP_PANEL_TOP, SHOP_PANEL_W
        blurb = self._wrap(view['blurb'], self.PREVIEW_BLURB_PX, w - 40)
        changes = view['changes'][:6]
        stage_top = top + (74 if view['against'] else 52)
        height = (stage_top - top + self.PREVIEW_STAGE_H + 12 + len(blurb) * 27
                  + (10 + 42 * len(changes) if changes else 0)
                  + (52 if view['price'] is not None else 8) + 6)
        panel = self._shop_panel = pygame.Rect(x, top, w, height)
        gfx.rect(screen, NEON_CYAN, (x, top + 8, 3, panel.h - 16))      # the settings help's plate

        gfx.blit(screen, text_surface(view['title'][:26], 30, WHITE), (x + 20, top + 14))
        if view['against']:
            gfx.blit(screen, text_surface(view['against'], 21, (150, 150, 180)), (x + 20, top + 46))

        t = pygame.time.get_ticks() / 1000
        stage = self._shop_stage = pygame.Rect(x + 12, stage_top, w - 24, self.PREVIEW_STAGE_H)
        self._draw_preview_scene(stage, row, SKIN_COLOURS.get(view['skin'], NEON_CYAN), t)

        y = stage.bottom + 12
        for line in blurb:
            gfx.blit(screen, text_surface(line, self.PREVIEW_BLURB_PX, (205, 205, 222)), (x + 20, y))
            y += 27
        if changes:
            y += 10
        for change in changes:
            colour = NEON_GREEN if change.direction > 0 else NEON_RED
            gfx.blit(screen, text_surface(change.label, 20, (185, 185, 205)), (x + 20, y))
            gfx.blit(screen, shop_value_surface(f"{change.was}  ->", (140, 140, 165)), (x + 300, y + 3))
            gfx.blit(screen, shop_value_surface(change.now, colour), (x + 418, y + 3))
            self._draw_preview_bar(x + 20, y + 24, w - 40, change)
            y += 42

        if view['price'] is not None:
            # The price as the coin and its number, and under it how much of it you have: the bar
            # fills as you save up, and is full and green once you can buy it
            share = self.shop_price_share(view['price'])
            mid = panel.bottom - 34
            icons.blit(screen, 'coin', (x + 32, mid), 24)
            hud.text_ink(screen, f"{view['price']:,}", 28, NEON_YELLOW if share >= 1 else NEON_RED, x + 52, mid)
            bar = pygame.Rect(x + 20, panel.bottom - 14, w - 40, 5)
            gfx.rect(screen, (40, 44, 70), bar, border_radius=2)
            if share > 0:
                gfx.rect(screen, NEON_GREEN if share >= 1 else NEON_YELLOW,
                         (bar.x, bar.y, max(4, int(bar.w * share)), bar.h), border_radius=2)

    def _shop_row_rect(self, i):
        return pygame.Rect(SHOP_LIST_X, SHOP_LIST_TOP + i * SHOP_ROW_H - self._shop_scroll,
                           SHOP_LIST_W, SHOP_ROW_H - 4)

    def _shop_max_scroll(self):
        return max(0, len(self._shop_rows()) * SHOP_ROW_H - (SHOP_LIST_BOTTOM - SHOP_LIST_TOP))

    def _shop_row_at(self, pos):
        if not SHOP_LIST_TOP <= pos[1] < SHOP_LIST_BOTTOM:
            return None
        return next((i for i in range(len(self._shop_rows()))
                     if self._shop_row_rect(i).collidepoint(pos)), None)

    def _handle_shop_click(self, pos):
        for i, (tab, _) in enumerate(self._shop_tabs()):
            if self._shop_tab_rect(i).collidepoint(pos):
                self.sound.play('click'); self._open_shop_tab(tab); return
        i = self._shop_row_at(pos)
        if i is not None:
            self._shop_selected = i
            self._buy(self._shop_rows()[i])

    def _handle_shop_motion(self, pos):
        i = self._shop_row_at(pos)
        if i is not None:
            self._shop_selected = i

    def _handle_shop_key(self, key):
        """UP / DOWN choose a row, scrolling it into view; ENTER buys or equips it."""
        rows = self._shop_rows()
        selected = getattr(self, '_shop_selected', None)
        if key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
            tabs = [t for t, _ in self._shop_tabs()]
            at = tabs.index(getattr(self, '_shop_tab', tabs[0]))
            step = -1 if key in (pygame.K_LEFT, pygame.K_a) else 1
            if 0 <= at + step < len(tabs):
                self._open_shop_tab(tabs[at + step])
                self.sound.play('click')
            return
        if key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
            step = -1 if key in (pygame.K_UP, pygame.K_w) else 1
            if selected is None:
                selected = len(rows) - 1 if step < 0 else 0
            else:
                selected = (selected + step) % len(rows)
            self._shop_selected = selected
            visible = SHOP_LIST_BOTTOM - SHOP_LIST_TOP
            row_top = selected * SHOP_ROW_H
            if row_top < self._shop_scroll:
                self._shop_scroll = row_top
            elif row_top + SHOP_ROW_H > self._shop_scroll + visible:
                self._shop_scroll = min(self._shop_max_scroll(), row_top + SHOP_ROW_H - visible)
            self.sound.play('click')
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER) and selected is not None:
            self._buy(rows[selected])

    def _handle_shop_scroll(self, event):
        """Handle scroll wheel events in the shop."""
        if event.button == 4:  # Scroll up
            self._shop_scroll = max(0, self._shop_scroll - 40)
        elif event.button == 5:  # Scroll down
            self._shop_scroll = min(self._shop_max_scroll(), self._shop_scroll + 40)

    # ---- Continue screen ----

    REVIVE_SPEND_S = 0.6            # YES: the potion it spends glows, breaks, and then the run resumes
    REVIVE_BREAK_AT = 0.3           # ...shattering this far in

    def continue_potions(self):
        """How many revive tokens the CONTINUE? screen draws: the ones you have, never fewer than none."""
        return max(0, int(self.revives))

    def _continue_yes(self):
        """YES: break the potion it spends, and revive once it has (update)."""
        if self.revives > 0 and getattr(self, '_revive_spend', None) is None:
            self._revive_spend = 0.0
            self.sound.play('smash')                      # the bulkhead's break, for glass

    def _continue_revive(self):
        """Spend a revive token and resume.  Coins are never touched."""
        self._revive_spend = None
        if self.revives > 0:
            self.revives -= 1
            self.continues_used += 1
            # Revive player
            self.player.health = self.player.max_health
            self.player.invincible = REVIVE_INVINCIBLE_FRAMES
            # Down a pit on the last pip: back on the street past it, as any other fall
            if self.player.y > HEIGHT:
                self.sim.respawn_past_gap()
            self.player.vy = PLAYER_JUMP_POWER * 0.5  # Small upward boost
            # Push enemy back so it doesn't instant-kill again
            if self.enemy:
                self.enemy.world_x = self.player.world_x - REVIVE_PHANTOM_GAP
                self.enemy.stunned = REVIVE_PHANTOM_STUN
            self.sound.play('powerup')
            self._begin_countdown()

    def _continue_decline(self):
        """Player declined or timer ran out — go to game over.  Not once YES has broken a potion."""
        if getattr(self, '_revive_spend', None) is not None:
            return
        self._game_over()

    # The countdown's ring sits clear of the title above it and the bar below.  It was
    # placed at HEIGHT/2 - 60 - r + r, which cancels: its centre sank a radius low and
    # rode up and down with the pulse, through the bar.
    CONTINUE_RING_Y = HEIGHT // 2 - 30
    CONTINUE_RING_R, CONTINUE_RING_PULSE = 65, 8
    CONTINUE_BAR_Y = HEIGHT // 2 + 70

    @classmethod
    def _continue_ring(cls, t):
        """The countdown ring: a centre that stays put, and a radius that breathes."""
        return (WIDTH // 2, cls.CONTINUE_RING_Y), cls.CONTINUE_RING_R + int(math.sin(t * 6) * cls.CONTINUE_RING_PULSE)

    @staticmethod
    def _on_ink(surf, centre):
        """Where to blit text so its drawn pixels sit on *centre*, not its line box: a font's
        line box has room above for accents and below for descenders, so a digit centred by
        its box sits high.  Text is a Canvas, whose bounding rect is already in game
        coordinates: unscaling it again pulled the digit low and right on a 1080p screen."""
        ink = surf.get_bounding_rect()
        return centre[0] - ink.centerx, centre[1] - ink.centery

    def _draw_continue_screen(self):
        """Draw the continue prompt with countdown timer."""
        # The frozen world underneath, without the HUD: the run is not running
        self._draw_game(live=False)

        # Dark overlay
        gfx.blit(screen, dim_overlay(180), (0, 0))

        t = pygame.time.get_ticks() / 1000
        remaining = max(0.0, self.continue_timer)   # counted down, and expired, in update()

        # === Title ===
        title_text = "CONTINUE?"
        pulse = 1.0 + math.sin(t * 4) * 0.08
        title_font = get_font(int(74 * pulse))
        title_surf = title_font.render(title_text, True, NEON_CYAN)
        title_shadow = title_font.render(title_text, True, NEON_PURPLE)
        cx = WIDTH // 2
        gfx.blit(screen, title_shadow, (cx - title_surf.get_width() // 2 + 3, 143))
        gfx.blit(screen, title_surf, (cx - title_surf.get_width() // 2, 140))

        # === Countdown Timer (big, dramatic) ===
        timer_int = int(math.ceil(remaining))
        # Color shifts from green to yellow to red
        if remaining > 6:
            timer_col = NEON_GREEN
        elif remaining > 3:
            timer_col = NEON_YELLOW
        else:
            timer_col = NEON_RED
        timer_font = get_font(120)
        timer_surf = timer_font.render(str(timer_int), True, timer_col)
        # Pulsing glow ring behind the number
        centre, glow_radius = self._continue_ring(t)
        glow_surf = gfx.surface((glow_radius * 2, glow_radius * 2), pygame.SRCALPHA)
        gfx.circle(glow_surf, (*timer_col, 40), (glow_radius, glow_radius), glow_radius)
        gfx.circle(glow_surf, (*timer_col, 80), (glow_radius, glow_radius), glow_radius, 3)
        gfx.blit(screen, glow_surf, (centre[0] - glow_radius, centre[1] - glow_radius))
        gfx.blit(screen, timer_surf, self._on_ink(timer_surf, centre))

        # === Timer bar ===
        bar_w = 400
        bar_h = 10
        bar_x = cx - bar_w // 2
        bar_y = self.CONTINUE_BAR_Y
        frac = remaining / CONTINUE_TIMER_SECONDS
        gfx.rect(screen, (40, 40, 40), (bar_x, bar_y, bar_w, bar_h), border_radius=5)
        gfx.rect(screen, timer_col, (bar_x, bar_y, int(bar_w * frac), bar_h), border_radius=5)
        gfx.rect(screen, WHITE, (bar_x, bar_y, bar_w, bar_h), 1, border_radius=5)

        # === The revive tokens, as potions: the one YES spends glows, and breaks when it is pressed ===
        focus = getattr(self, '_continue_focus', 'yes')
        self._draw_continue_potions(cx, bar_y + 46, t, focus == 'yes')
        keep = self.font_sm.render("Your coins stay yours.", True, (150, 150, 170))
        gfx.blit(screen, keep, (cx - keep.get_width() // 2, bar_y + 76))

        # === YES / NO, as rows with their keys, like every other card ===
        btn_w, btn_h = 220, 56
        btn_y = HEIGHT // 2 + 165
        gap = 40
        mx, my = mouse_pos()
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        yes_rect = pygame.Rect(cx - btn_w - gap // 2, btn_y, btn_w, btn_h)
        no_rect = pygame.Rect(cx + gap // 2, btn_y, btn_w, btn_h)
        focus = getattr(self, '_continue_focus', 'yes')
        self._draw_card_action(yes_rect, "YES", pad.label('a', family) if on_pad else "Y",
                               NEON_GREEN, focus == 'yes' or yes_rect.collidepoint(mx, my))
        self._draw_card_action(no_rect, "NO", pad.label('b', family) if on_pad else "N",
                               NEON_RED, focus == 'no' or no_rect.collidepoint(mx, my))

        # Store rects for click handling
        self._continue_yes_rect = yes_rect
        self._continue_no_rect = no_rect

    CONTINUE_POTION = 40

    def _draw_continue_potions(self, cx, cy, t, offered):
        """A potion for each revive token you have; the last is the one YES spends.  While it is
        offered it glows, and once YES is pressed it swells, flashes and shatters into shards."""
        n, size, gap = self.continue_potions(), self.CONTINUE_POTION, 12
        spend = getattr(self, '_revive_spend', None)
        left = cx - (n * size + (n - 1) * gap) / 2 + size / 2
        pink = (255, 70, 150)
        for i in range(n):
            x = left + i * (size + gap)
            if i < n - 1:
                icons.blit(screen, 'potion', (x, cy), size, 150)          # kept: there for the next time
                continue
            if spend is None:
                if offered:                                             # the one YES would spend
                    pulse = 0.5 + 0.5 * math.sin(t * 6)
                    hud.glow_disc(screen, (x, cy), int(size * 0.62), pink, 150 + 100 * pulse, spread=16)
                icons.blit(screen, 'potion', (x, cy), size)
                continue
            if spend < self.REVIVE_BREAK_AT:                            # swelling, shaking, brightening
                u = spend / self.REVIVE_BREAK_AT
                hud.glow_disc(screen, (x, cy), int(size * (0.5 + 0.5 * u)), pink, 160 + 95 * u, spread=16)
                shake = 3 * u * math.sin(spend * 90)
                icons.blit(screen, 'potion', (x + shake, cy), int(size * (1 + 0.35 * u)))
                continue
            u = (spend - self.REVIVE_BREAK_AT) / (self.REVIVE_SPEND_S - self.REVIVE_BREAK_AT)
            self._draw_potion_break(x, cy, size, u, pink)

    def _draw_potion_break(self, x, cy, size, u, pink):
        """The potion breaking, *u* 0-1: a pink burst added onto the dark (it brightens, never greys),
        a ring, its glass flung out as pale slivers with a bright edge, and its pink splashed out
        in drops.  Pieces shrink away rather than fade, so nothing turns to a grey smear."""
        if u < 0.35:                                                    # the burst, added to what is behind
            k = 1 - u / 0.35
            burst = hud._glow_disc(int(size * (0.55 + 0.6 * u)), pink, 14).copy()
            burst.fill((int(255 * k),) * 3 + (255,), special_flags=pygame.BLEND_RGBA_MULT)
            w, h = burst.get_size()
            gfx.blit(screen, burst, (round(x - w / 2), round(cy - h / 2)), special_flags=pygame.BLEND_RGB_ADD)
        if u < 0.6:                                                     # the ring it breaks with
            ring = int(size * (0.5 + 1.3 * out_cubic(u / 0.6)))
            hot = 1 - u / 0.6
            gfx.circle(screen, tuple(int(c * hot) for c in (255, 150, 200)), (x, cy), ring, max(1, int(3 * hot)))
        fall = 70 * u * u
        for k in range(9):                                              # its pink, splashed out in drops
            a = k * math.tau / 9 + 0.9
            dist = size * (0.2 + 1.1 * out_cubic(u)) * (1 + 0.3 * (k % 2))
            r = (5 - 1.5 * (k % 3)) * (1 - u) + 0.5
            gfx.circle(screen, pink if k % 3 else (255, 140, 190),
                       (x + math.cos(a) * dist, cy + math.sin(a) * dist * 0.8 + fall * 1.3), r)
        glass, shine = (170, 225, 255), (245, 252, 255)
        for k in range(10):                                             # its glass: long pale slivers, spinning
            a = k * math.tau / 10 + 0.3
            dist = size * (0.25 + 1.5 * out_cubic(u)) * (1 + 0.22 * (k % 3))
            sx, sy = x + math.cos(a) * dist, cy + math.sin(a) * dist + fall
            length = (9 + 3 * (k % 3)) * (1 - 0.75 * u)
            width = 3.2 * (1 - 0.6 * u)
            spin = a + u * (6 + k % 4)
            dx, dy = math.cos(spin), math.sin(spin)
            tip, tail = (sx + dx * length, sy + dy * length), (sx - dx * length * 0.6, sy - dy * length * 0.6)
            side = (sx - dy * width, sy + dx * width)
            gfx.polygon(screen, glass, [tip, side, tail])
            gfx.line(screen, shine, tip, tail, 1)                       # the bright edge glass catches

    def _handle_continue_click(self, pos):
        """Handle mouse clicks on the continue screen."""
        if hasattr(self, '_continue_yes_rect') and self._continue_yes_rect.collidepoint(pos):
            self.sound.play('click')
            self._continue_yes()
        elif hasattr(self, '_continue_no_rect') and self._continue_no_rect.collidepoint(pos):
            self.sound.play('click')
            self._continue_decline()

    def _draw_countdown(self):
        """Draw the pre-game countdown: 3, 2, 1, CHASE!"""
        if not self.world_ready:
            return
        # Draw the game world as a static backdrop
        self._draw_game()

        # Semi-transparent overlay
        gfx.blit(screen, dim_overlay(120), (0, 0))

        elapsed = time.time() - self._countdown_start
        t_tick = pygame.time.get_ticks() / 1000

        cx = WIDTH // 2
        cy = HEIGHT // 2

        if elapsed < 1.0:
            # "3"
            num = "3"
            frac = elapsed  # 0..1
            col = NEON_CYAN
            beep_index = 0
        elif elapsed < 2.0:
            # "2"
            num = "2"
            frac = elapsed - 1.0
            col = NEON_YELLOW
            beep_index = 1
        elif elapsed < 3.0:
            # "1"
            num = "1"
            frac = elapsed - 2.0
            col = NEON_ORANGE
            beep_index = 2
        else:
            # "CHASE!"
            num = "CHASE!"
            frac = min(1.0, elapsed - 3.0)
            col = NEON_RED
            beep_index = 3

        # Play countdown beep sounds — one per beat transition
        if beep_index != self._countdown_last_beep:
            self._countdown_last_beep = beep_index
            if beep_index < 3:
                self.sound.play('beep_high')
            else:
                self.sound.play('beep_go')

        # Scale: start big, shrink to normal, then pulse
        if num != "CHASE!":
            # Number: starts at 2x scale, settles to 1x over 0.3s, then pulses
            if frac < 0.3:
                scale = 2.0 - (frac / 0.3) * 1.0  # 2x -> 1x
            else:
                scale = 1.0 + math.sin((frac - 0.3) * 8) * 0.08  # subtle pulse
            font_size = int(160 * scale)
            alpha = 255 if frac < 0.8 else int(255 * (1.0 - (frac - 0.8) / 0.2))
        else:
            # CHASE!: slam in from 3x -> 1x fast, then glow
            if frac < 0.15:
                scale = 3.0 - (frac / 0.15) * 2.0
            else:
                scale = 1.0 + math.sin(frac * 12) * 0.05
            font_size = int(120 * scale)
            alpha = 255

        font_size = max(20, min(400, font_size))
        countdown_font = get_font_sized(font_size)

        # Glow ring behind the number
        glow_r = int(font_size * 0.6)
        if glow_r > 10:
            glow_s = gfx.surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            glow_alpha = int(min(255, alpha * 0.3))
            gfx.circle(glow_s, (*col, glow_alpha), (glow_r, glow_r), glow_r)
            gfx.circle(glow_s, (*col, min(255, glow_alpha + 40)), (glow_r, glow_r), glow_r, 3)
            gfx.blit(screen, glow_s, (cx - glow_r, cy - glow_r))

        # Shadow text
        shadow = countdown_font.render(num, True, (30, 30, 50))
        shadow.set_alpha(min(255, alpha))
        sr = shadow.get_rect(center=(cx + 4, cy + 4))
        gfx.blit(screen, shadow, sr)

        # Main text
        main_txt = countdown_font.render(num, True, col)
        main_txt.set_alpha(alpha)
        mr = main_txt.get_rect(center=(cx, cy))
        gfx.blit(screen, main_txt, mr)

        # Top/bottom decorative lines that grow with each beat
        line_w = int(min(400, 100 + elapsed * 100))
        line_col = (*col, min(255, int(200 * (1 - abs(math.sin(t_tick * 4)) * 0.3))))
        ls = gfx.surface((line_w, 4), pygame.SRCALPHA)
        ls.fill(line_col)
        gfx.blit(screen, ls, (cx - line_w // 2, cy - 80))
        gfx.blit(screen, ls, (cx - line_w // 2, cy + 75))

        # Subtitle text
        if elapsed < 3.0:
            sub = "GET READY..."
            sub_col = (150, 150, 180)
        else:
            sub = "THE PHANTOM IS COMING!"
            sub_col = NEON_RED
        sub_font = get_font(32)
        sub_txt = sub_font.render(sub, True, sub_col)
        sub_txt.set_alpha(min(255, alpha))
        gfx.blit(screen, sub_txt, sub_txt.get_rect(center=(cx, cy + 110)))

        # Particle-like sparks radiating from center on each beat transition
        if frac < 0.15:
            spark_count = 6
            for i in range(spark_count):
                angle = (i / spark_count) * math.pi * 2 + t_tick * 2
                dist = 50 + frac * 400
                spark_x = cx + int(math.cos(angle) * dist)
                spark_y = cy + int(math.sin(angle) * dist)
                spark_a = max(0, int(255 * (1 - frac / 0.15)))
                spark_s = gfx.surface((8, 8), pygame.SRCALPHA)
                gfx.circle(spark_s, (*col, spark_a), (4, 4), 4)
                gfx.blit(screen, spark_s, (spark_x - 4, spark_y - 4))

    SETTING_HELP_X = MenuSystem.MENU_LEFT + MenuSystem.MENU_COL_W + 56

    def _draw_setting_help(self):
        """What the selected settings row does, on a card to the right of the list."""
        menu = self.settings_menu
        key = menu.selected
        if key not in menu.buttons or menu.buttons[key]['hidden']:
            return
        rows = self._setting_help_rows(key)
        if not rows:
            return
        x = self.SETTING_HELP_X
        height = 24 * len(rows) + 8 * rows[-1][1] + 28
        top = MenuSystem.COL_TOP
        gfx.rect(screen, NEON_CYAN, (x - 16, top + 6, 3, height - 12))
        y, paragraph = top + 14, 0
        for line, i in rows:
            if i != paragraph:
                y += 8
                paragraph = i
            gfx.blit(screen, text_surface(line, 22, (200, 210, 235)), (x, y))
            y += 24

    def _draw_character_preview(self, x, top, k=2.0, name=None, span=None):
        """A character (the one worn, unless *name*) running on a strip of road *span* wide, at *k*
        times the size it runs at, the street under it moving at the starting speed so its feet keep
        their grip."""
        name = name or self.settings.get('character', 'droid')
        ground = pygame.time.get_ticks() / 1000 * BASE_SCROLL_SPEED * FPS
        road = top + round(skins.SKIN_AY * k) + 6
        span = WIDTH - x - 48 if span is None else span
        gfx.rect(screen, (24, 20, 44), (x, road, span, 10))
        gfx.line(screen, NEON_CYAN, (x, road), (x + span, road), 2)
        for i in range(-1, span // 40 + 1):                   # lane marks, sliding back with the street
            mx = x + i * 40 + 40 - ground % 40
            if x <= mx <= x + span - 16:
                gfx.line(screen, (90, 110, 160), (mx, road + 5), (mx + 16, road + 5), 2)
        mid = x + span // 2
        if name == 'droid':
            size = (round(RUNNER_W * k), round(RUNNER_H * k))
            frame = int(ground / RUNNER_STRIDE_PX) % RUNNER_FRAMES
            gfx.blit(screen, runner_frame(NEON_CYAN, (18, 18, 30), NEON_PINK, 'run', frame, out=size),
                     (mid - RUNNER_AX * k, road - RUNNER_AY * k))
        else:
            size = (round(skins.SKIN_W * k), round(skins.SKIN_H * k))
            gfx.blit(screen, skins.skin_frame(name, 'run', skins.run_frame(ground), out=size),
                     (mid - skins.SKIN_AX * k, road - skins.SKIN_AY * k))

    def _draw_controls(self):
        self._overlay_scrim = self._draw_overlay_world()
        if self._controls_view == 'controller':
            self._draw_pad_controls()
            return
        lines = [(self._controls_message, NEON_RED)] if self._controls_message else []
        lines += [("ENTER on an action, then press its new key  (ESC cancels)", (150, 160, 190)),
                  (f"{key_label(SUPER_KEY)} the Reversal, {key_label(BREAKTHROUGH_KEY)} Breakthrough; "
                   f"hold HOLDBACK and SHOOT for a trap", (150, 160, 190)),
                  ("CONTROLLER shows your pad, and remaps it", (150, 160, 190))]
        self.controls_menu.draw(screen, "CONTROLS", caption="KEYBOARD", keys=self.overlay_keys(STATE_CONTROLS),
                                scrim=self._overlay_scrim)
        self._draw_column_notes(self.controls_menu, lines)

    def _draw_back_strip(self, keys):
        """The key strip, as the overlays have, along the bottom of a screen with a layout of its
        own -- and its BACK can be clicked, in place of the boxed button these screens had."""
        spans = self.menu.draw_key_strip(screen, keys, hover=mouse_pos())
        self._strip_back = next((r for (key, what), r in zip(keys, spans) if what == "BACK"), None)

    NOTE_H = 26

    def _draw_column_notes(self, menu, lines):
        """A line or two in an overlay's column, just under its list (and on its plate)."""
        y = max(b['rect'].bottom for b in menu.buttons.values() if not b['hidden']) + 22
        for text, colour in lines:
            surf = text_surface(text, 22, colour)
            gfx.blit(screen, surf, (MenuSystem.MENU_LEFT + 3, y))
            y += self.NOTE_H

    def _draw_overlay_world(self):
        """Under settings and controls: the run they were opened from, or the menu's city,
        darkened evenly.  True when the column still wants its scrim (over the paused run)."""
        if getattr(self, '_settings_return', STATE_MENU) == STATE_PAUSED:
            self._draw_paused_world()
            return True
        # the controller page's pad and its caption reach down over the street
        self.menu.draw_page(screen, chase=not (self.state == STATE_CONTROLS and self._controls_view == 'controller'))
        return True

    PAUSE_DIM = MENU_DIM    # the run held back to about a quarter of its light, as the menus' city is

    def _draw_paused_world(self):
        """The run, frozen and held back.  Laid straight over it, with nothing between, the
        pause menu read on the right of the screen as no pause at all."""
        self._draw_game(live=False)
        gfx.blit(screen, dim_overlay(self.PAUSE_DIM), (0, 0))

    def _pause_caption(self):
        big, small = self._hud_centre()
        return f"{big}   {small}" if not self.tutorial else f"TUTORIAL   {big}   {small}"

    def overlay_keys(self, state):
        """The key strip under an overlay: keys on a keyboard, the pad's own buttons on a pad."""
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        leave = {STATE_PAUSED: "RESUME", STATE_TUTORIAL_END: "MAIN MENU"}.get(state, "BACK")
        keys = [("D-PAD" if on_pad else "UP / DOWN", "CHOOSE"),
                (pad.label('a', family) if on_pad else "ENTER", "SELECT")]
        if state in (STATE_SETTINGS, STATE_DEV):
            keys.append(("LEFT / RIGHT", "ADJUST"))
        keys.append((pad.label('b', family) if on_pad else "ESC", leave))
        return keys

    def _draw_pad_controls(self):
        lines = [(self._controls_message, NEON_RED)] if self._controls_message else []
        family = self.input.pad_family()
        if self._pad_rebinding:
            lines.append((f"Press the button for {ACTION_LABELS[self._pad_rebinding]}  (ESC cancels)", NEON_YELLOW))
        else:
            kept = f"{pad.label('start', family)} pauses, {pad.label(pad.BREAKTHROUGH, family)} is Breakthrough."
            bomb = f"{pad.label(SUPER_PAD, family)} the Reversal; " if self.input.super_on_pad() else ""
            lines += [("Select an action, then press its new button.", (150, 160, 190)),
                      (kept, (150, 160, 190)),      # two lines: one ran under the pad's labels
                      (f"{bomb}hold {pad.label('lb', family)} and press {self.input.pad_label('shoot')} for a trap.",
                       (150, 160, 190))]
        self.pad_menu.draw(screen, "CONTROLS", caption="CONTROLLER", keys=self.overlay_keys(STATE_CONTROLS),
                           scrim=self._overlay_scrim)
        name = self.input.pad_name()
        self._draw_pad_diagram(570, 150, family)
        heading = (f"{name}" if name else "No controller connected: an Xbox-style pad shown")
        surf = text_surface(heading[:60], 26, NEON_CYAN if name else (150, 150, 170))
        gfx.blit(screen, surf, (570 + 340 - surf.get_width() // 2, 575))
        self._draw_column_notes(self.pad_menu, lines)

    FACE_COLOURS: ClassVar[dict] = {
        'xbox': {'a': (90, 200, 90), 'b': (230, 70, 70), 'x': (70, 140, 255), 'y': (240, 200, 60)},
        'playstation': {'a': (130, 170, 255), 'b': (255, 90, 90), 'x': (255, 120, 210), 'y': (70, 220, 160)},
    }

    def _draw_pad_diagram(self, x0, y0, family):
        """The pad, drawn, with a label on every part saying what it does."""
        spots = pad.layout(family)
        at = lambda p: (x0 + p[0], y0 + p[1])            # noqa: E731
        edge, body = NEON_CYAN, (26, 26, 48)
        shapes = [('rect', pygame.Rect(x0 + 150, y0 + 95, 380, 160)),
                  ('circle', at((205, 250)), 72), ('circle', at((475, 250)), 72)]
        for grow, colour in ((3, edge), (0, body)):      # an outline round the whole shape, then the body
            for s in shapes:
                if s[0] == 'rect':
                    gfx.rect(screen, colour, s[1].inflate(grow * 2, grow * 2), border_radius=72)
                else:
                    gfx.circle(screen, colour, s[1], s[2] + grow)
        # shoulders and triggers
        for part, size in (('lt', (70, 22)), ('rt', (70, 22)), ('lb', (92, 16)), ('rb', (92, 16))):
            r = pygame.Rect(0, 0, *size)
            r.center = at(spots[part])
            gfx.rect(screen, (50, 50, 80), r, border_radius=8)
            gfx.rect(screen, edge, r, 2, border_radius=8)
            tag = text_surface(pad.label(part, family), 18, WHITE)
            gfx.blit(screen, tag, tag.get_rect(center=r.center))
        # sticks
        for part in ('ls', 'rs'):
            c = at(spots[part])
            gfx.circle(screen, (14, 14, 26), c, 26)
            gfx.circle(screen, edge, c, 26, 2)
            gfx.circle(screen, (60, 60, 95), c, 15)
        # D-pad
        cx, cy = at(spots['dpad'])
        for r in (pygame.Rect(cx - 10, cy - 28, 20, 56), pygame.Rect(cx - 28, cy - 10, 56, 20)):
            gfx.rect(screen, (60, 60, 95), r, border_radius=4)
        gfx.rect(screen, edge, (cx - 10, cy - 28, 20, 56), 1, border_radius=4)
        gfx.rect(screen, edge, (cx - 28, cy - 10, 56, 20), 1, border_radius=4)
        # back and start
        for part in ('back', 'start'):
            r = pygame.Rect(0, 0, 22, 12)
            r.center = at(spots[part])
            gfx.ellipse(screen, (70, 70, 110), r)
        # face buttons
        fx, fy = at(spots['face'])
        colours = self.FACE_COLOURS['playstation' if family == 'playstation' else 'xbox']
        for part, (dx, dy) in pad.FACE_OFFSETS.items():
            c = (fx + dx, fy + dy)
            gfx.circle(screen, (14, 14, 26), c, 13)
            gfx.circle(screen, colours[part], c, 13, 2)
            if family == 'playstation':
                self._draw_ps_symbol(part, c, colours[part])
            else:
                tag = text_surface(pad.label(part, family), 22, colours[part])
                gfx.blit(screen, tag, tag.get_rect(center=c))
        # what each part does
        texts = pad.callouts(self.input.pad_bindings, family)
        points = {}
        for part in texts:
            if part in pad.FACE_OFFSETS:
                dx, dy = pad.FACE_OFFSETS[part]
                points[part] = (fx + dx, fy + dy)
            elif part in spots:
                points[part] = at(spots[part])
        left = sorted((p for p in points if points[p][0] < x0 + 340), key=lambda p: points[p][1])
        right = sorted((p for p in points if points[p][0] >= x0 + 340), key=lambda p: points[p][1])
        for column, anchor_x, align_right in ((left, x0 + 120, True), (right, x0 + 560, False)):
            y = y0
            for part in column:
                rows = texts[part].split("  ")
                height = 22 * len(rows)
                y = max(y, points[part][1] - height // 2)
                colour = (150, 150, 170) if texts[part].startswith("BACK") else (
                    WHITE if texts[part] == "PAUSE" else NEON_YELLOW)
                width = 0
                for i, row in enumerate(rows):
                    surf = text_surface(row, 22, colour)
                    width = max(width, surf.get_width())
                    tx = anchor_x - surf.get_width() if align_right else anchor_x
                    gfx.blit(screen, surf, (tx, y + 22 * i))
                end = (anchor_x + 6, y + height // 2) if align_right else (anchor_x - 6, y + height // 2)
                gfx.line(screen, (90, 90, 130), end, points[part], 1)
                y += height + 8

    @staticmethod
    def _draw_ps_symbol(part, c, colour):
        x, y = c
        if part == 'a':          # cross
            gfx.line(screen, colour, (x - 6, y - 6), (x + 6, y + 6), 2)
            gfx.line(screen, colour, (x - 6, y + 6), (x + 6, y - 6), 2)
        elif part == 'b':        # circle
            gfx.circle(screen, colour, c, 6, 2)
        elif part == 'x':        # square
            gfx.rect(screen, colour, (x - 6, y - 6, 12, 12), 2)
        else:                    # triangle
            gfx.polygon(screen, colour, [(x, y - 7), (x - 7, y + 5), (x + 7, y + 5)], 2)

    @staticmethod
    def _clock(seconds):
        hours, rest = divmod(int(seconds), 3600)
        return f"{hours} h {rest // 60} m" if hours else f"{rest // 60} m {rest % 60} s"

    def stats_caption(self):
        edited = "   SAVE EDITED" if self.save_modified else ""
        name = self.settings.get('player_name') or "NO NAME SET"
        return f"{name}   {self.stats['runs']:,} RUNS   RANK {self.missions['rank']}{edited}"

    def _draw_stats(self):
        """The lifetime totals as tiles, and the run history as charts (phantom_chase/stats_view.py),
        on plates over the menu's city under the column's heading -- not a centred cyan title on
        a flat grid, as it was."""
        self.menu.draw_page(screen, chase=False)         # the totals reach down over the street
        self.stats_menu.draw_heading(screen, "PROFILE", self.stats_caption())
        on_pad = self.input.last_device == 'pad'
        self._draw_back_strip([(pad.label('b', self.input.pad_family()) if on_pad else "ESC", "BACK")])
        s, rows = self.stats, getattr(self, '_stats_rows', None)
        if rows is None:                    # drawn without being opened: a test, or a tool
            rows = self._stats_rows = history.read(RUNS_FILE)
        opened = getattr(self, '_stats_opened_ms', None)
        seconds = 99.0 if opened is None else (pygame.time.get_ticks() - opened) / 1000
        runs = stats_view.recent_runs(rows)
        average = (s['total_distance_m'] // s['runs']) if s['runs'] else 0
        level = self.settings.get('difficulty', 'normal')
        best = self.high_scores.get(level, 0)
        top = max(DIFFICULTIES, key=lambda lv: self.high_scores.get(lv, 0))
        under = (f"{top.upper()} {self.high_scores[top]:,}" if self.high_scores.get(top, 0) > best
                 else f"OLD SCORING {self.legacy_high_score:,}" if self.legacy_high_score else "")
        tiles = [   # the best on the level you play; the tile's line, your best on another if higher
            stats_view.Tile(f"BEST ON {level.upper()}", best, lambda v: f"{v:,}", under,
                            self.DIFFICULTY_RGB.get(level, NEON_YELLOW)),
            stats_view.Tile("BEST DISTANCE", s['best_distance_m'], lambda v: f"{v:,} m",
                            f"AVG {average:,} m" if s['runs'] else "", NEON_CYAN),
            stats_view.Tile("RUNS", s['runs'], lambda v: f"{v:,}",
                            f"{s['continues_used']:,} CONTINUES", NEON_PINK),
            stats_view.Tile("TIME PLAYED", s['time_played_s'], self._clock,
                            f"LONGEST {self._clock(s['longest_run_s'])}".upper(), NEON_GREEN),
        ]
        strip = [("TOTAL DISTANCE", f"{s['total_distance_m'] / 1000:,.1f} km"),
                 ("COINS COLLECTED", f"{s['coins_collected']:,}"),
                 ("IN THE BANK", f"{self.total_coins:,}"),
                 ("BEST COIN COMBO", f"{s['best_combo']:,}"),
                 ("PERFECT DASHES", f"{s['perfect_dashes']:,}  (best {s['best_perfect_run']})"),
                 ("MISSION RANK", f"{self.missions['rank']}  ({self.missions['completed']} missions)")]
        colours = {mode: info[1] for mode, info in MODE_INFO.items()}
        colours['daily'] = NEON_YELLOW
        colours.update(RETIRED_MODE_COLOURS)        # runs played in a mode the game no longer has
        stats_view.draw(screen, seconds, tiles, runs, stats_view.run_endings(rows[-len(runs):] if runs else []),
                        strip, colours)

    DISTRICT_CARD_S = 3.0
    PERFECT_S = 0.9
    SETPIECE_TEXT: ClassVar[dict] = {   # (phase, kind): (headline, how to deal with it)
        ('warn', 'ambush'): ("IT'S SLIPPING AHEAD OF YOU...", None),
        ('start', 'ambush'): ("AMBUSH!", "JUMP IT, DASH THROUGH IT, OR SHOOT"),
        ('warn', 'split'): ("IT'S TEARING ITSELF APART...", None),
        ('start', 'split'): ("IT SPLIT IN TWO!", "THE ECHO CATCHES TOO, BUT CAN'T SHOOT"),
    }

    def _setpiece_lines(self, phase, kind):
        """(headline, how to deal with it) for a set piece's warning or start.

        The ambush offers only the answers the runner has: it said OR SHOOT to players who had
        no blaster yet, ~270 m into a first run and 30 m short of earning one.
        """
        head, how = self.SETPIECE_TEXT[(phase, kind)]
        if (phase, kind) == ('start', 'ambush'):
            p = self.player
            ways = ["JUMP IT"] + ["DASH THROUGH IT"] * p.can_dash + ["SHOOT IT"] * p.can_shoot
            how = ", ".join(ways[:-1]) + " OR " + ways[-1] if len(ways) > 1 else ways[0]
        return head, how

    def _draw_setpiece_banner(self):
        if self._banner_now != 'setpiece':
            return
        phase, kind, since = self._setpiece_banner
        age = self.game_time - since
        span = SETPIECE_WARN_FRAMES / 60 if phase == 'warn' else 2.5
        if not 0 <= age < span:
            return
        alpha = int(255 * min(1.0, age / 0.2, (span - age) / 0.4)) // 16 * 16
        if alpha <= 0:
            return
        head, how = self._setpiece_lines(phase, kind)
        colour = NEON_ORANGE if phase == 'warn' else NEON_RED
        surf = text_surface(head, 56 if phase == 'start' else 40, colour, alpha)
        gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, 150))
        if how:
            sub = text_surface(how, 30, WHITE, alpha)
            gfx.blit(screen, sub, (WIDTH // 2 - sub.get_width() // 2, 205))

    def _draw_perfect(self):
        """PERFECT DASH! rising over the runner for a moment."""
        if not self._perfect_showing():
            return
        age = self.game_time - self._perfect_at
        self._draw_word_over_runner("PERFECT DASH!", 'perfect', age)
        paid = getattr(self, '_payout', None)
        if paid is not None and abs(paid[1] - self._perfect_at) < 1e-9:
            # the exposed one pays: said under the word, in the coins' yellow
            alpha = int(255 * min(1.0, (self.PERFECT_S - age) / 0.4)) // 16 * 16
            line = text_surface(f"+{paid[0]} COINS   DASH + BREAKTHROUGH READY", 24, NEON_YELLOW, alpha)
            x = int(self.player.world_x - self.camera.get_x()) - line.get_width() // 2
            y = int(self.player.y - self.player.height - 70 - age * 40) + 46
            gfx.blit(screen, line, (max(10, min(WIDTH - line.get_width() - 10, x)), y))

    def _draw_adrenaline(self):
        """ADRENALINE! over the runner: why the Phantom that just caught it is reeling."""
        age = self.game_time - self._adrenaline_at
        bomb = self._super_said() is not None           # the Reversal's word has the place
        if 0 <= age < self.PERFECT_S and self.world_ready and not self._perfect_showing() and not bomb:
            self._draw_word_over_runner("ADRENALINE!", 'adrenaline', age)

    def _draw_word_over_runner(self, text, kind, age, colour=None):
        """An event word stamped over the runner (impact.py), its colour and icon by *kind*."""
        alpha = int(255 * min(1.0, (self.PERFECT_S - age) / 0.4)) // 16 * 16
        if alpha <= 0:
            return
        self._stamp(kind, text, 44, age, alpha, int(self.player.world_x - self.camera.get_x()),
                    int(self.player.y - self.player.height - 26 - age * 40), colour)

    # What the calendar brings with a district, the first time through the city (tuning)
    DISTRICT_NEW: ClassVar[tuple] = ((LASER_GATE_FROM_DISTRICT, "LASER GATES"), (CYBER_GUN_FROM_DISTRICT, "THE CYBER GUN"),
                                     (PHANTOM_SHOOTS_FROM_DISTRICT, "THE PHANTOM SHOOTS"),
                                     (HELI_FROM_DISTRICT, "THE HELI BOMBER"))

    def _enter_district(self, n, reward=None):
        d = districts.of_chunk(n * districts.DISTRICT_CHUNKS)
        self._district_card = (n, d, self.game_time)
        self._district_reward = reward              # the coins paid for reaching it
        self.sound.play_music(d.music, fade_ms=1500)

    def _district_lines(self):
        """The card's lines, as (text, size, colour, how far below its top)."""
        n, d, _ = self._district_card
        lap = districts.lap(n * districts.DISTRICT_CHUNKS)
        head = f"DISTRICT {n + 1}" + (f"    PASS {lap + 1}" if lap else "")
        lines = [(head, 30, (200, 200, 220), 0), (d.name, 84, d.accent, 30), (d.blurb, 32, WHITE, 100)]
        y = 140
        new = [what for at, what in self.DISTRICT_NEW if at == n]
        if new:
            lines.append(("NEW HERE:  " + "  +  ".join(new), 30, NEON_ORANGE, y))
            y += 36
        reward = getattr(self, '_district_reward', None)
        if reward:
            lines.append((f"+{reward} COINS", 30, NEON_GREEN, y))
        return lines

    DISTRICT_CARD_GHOST = 0.3       # how much of the card shows while the runner or a Phantom is under it

    def district_card_veil(self, *cards):
        """1 for the card in full; DISTRICT_CARD_GHOST while a figure is under any of *cards* (its
        rects), so the card never hides the runner or the Phantom (a ledge in The Stacks puts the
        runner up there)."""
        hit = any(card.colliderect(f.inflate(12, 12)) for card in cards for f in self._stamp_clear())
        return self.DISTRICT_CARD_GHOST if hit else 1.0

    def _draw_district_card(self):
        """The new district's name as you enter it: a neon sign with the district's emblem that
        stutters on, holds, and fades, over three seconds, its other lines fading in under it."""
        if self._banner_now != 'district':
            return
        n, d, since = self._district_card
        age = self.game_time - since
        if not 0 <= age < self.DISTRICT_CARD_S:
            return
        out = min(1.0, (self.DISTRICT_CARD_S - age) / 0.6)
        y = int(HEIGHT * 0.22)
        if n == 'daily':
            best = self.daily_today()['best_m']
            lines = ((datetime.date.fromisoformat(daily_date()).strftime("%d %B").upper(), 30, (200, 200, 220), 0),
                     ("DAILY RUN", 84, NEON_YELLOW, 30),
                     ("Same level all day. Same moves for everyone. One life."
                      + (f"  Today's best: {best:,} m" if best else ""), 30, WHITE, 100))
            emblem = None
        else:
            lines = self._district_lines()
            emblem = f"district_{d.key}"
        (head, _, _, _), (name, name_px, name_col, _) = lines[0], lines[1]
        # the sign's box hangs high over the street with its painted head line on it; the
        # other lines go on a smaller plate hung under it, dark behind them on any sky
        sign = neon_sign.rect(name, name_px, name_col, emblem, WIDTH // 2, y - 4, head)
        rows = [(t, px, c, dy - 100) for t, px, c, dy in lines[2:]]
        plate = pygame.Rect(0, sign.bottom + 14, 0, 0)
        if rows:
            plate.w = max(text_surface(t, px, c).get_width() for t, px, c, _ in rows) + 48
            plate.h = rows[-1][3] + text_surface(*rows[-1][:3]).get_height() + 22
            plate.x = WIDTH // 2 - plate.w // 2
        veil = self.district_card_veil(sign, plate) if rows else self.district_card_veil(sign)
        neon_sign.draw(screen, name, name_px, name_col, emblem, age, 255 * veil, WIDTH // 2, sign.y,
                       head, self.DISTRICT_CARD_S)
        alpha = int(255 * out * veil * max(0.0, min(1.0, (age - neon_sign.LIT_BY_S + 0.1) / 0.3))) // 16 * 16
        if alpha <= 0 or not rows:
            return
        neon_sign.plate(screen, plate, sign, alpha)
        for text, px, colour, dy in rows:
            surf = text_surface(text, px, colour, alpha)
            gfx.blit(screen, surf, (WIDTH // 2 - surf.get_width() // 2, plate.y + 11 + dy))

    def _hunter_lines(self):
        """The result card's lines after a Hunter run; empty after any other."""
        if self.settings.get('mode') != 'hunter' or not isinstance(self.enemy.controller, HunterController):
            return []
        return self.reading.lines() or ["Nothing stood out: you kept it guessing."]

    def _draw_game_over(self):
        if getattr(self, '_go_at', None) is None and not getattr(self, '_go_settled', False):
            self._start_gameover_break()
        self._draw_game(live=False)
        gfx.blit(screen, dim_overlay(200), (0, 0))
        self._draw_gameover_card()
        age = self.gameover_age()
        if getattr(self, '_go_break', None) is not None and age is not None:
            if self._go_break.done(age):
                self._go_break = None
            else:
                self._go_break.draw(screen, age)

    # The card was seven rows of sum, two goal lines, the missions panel and, after a Hunter run,
    # a second panel beside it: Aman found it too much text, and it made the end of a run less
    # interesting.  Now: the score, large; the sum under it as one row of terms; what ended the
    # run; one line of news; the buttons.  The missions live on CHALLENGES.
    GO_SCORE_Y = 160                # the score's top
    GO_TERMS_Y = 252                # the sum's figures (their captions under them)
    GO_DEATH_Y = 330                # what ended the run
    GO_CAUSE_PX = 40                # its badge
    GO_NEWS_Y = 392                 # the one thing worth saying, and the Hunter's read over it

    def gameover_terms(self):
        """The final score's sum as the card draws it: [(figure, caption, op)], op '' for the first
        term, '+' or 'x' for the rest.  Every multiplier in the score is one of them."""
        b = getattr(self, '_breakdown', None) or score_breakdown(self.player, self.owned_abilities, self.sim.play_level)
        dist_m = int(self.player.distance / PX_PER_M) if self.player else 0
        terms = [(f"{b['distance']:,}", f"{dist_m:,} m", ''),
                 (f"{b['coins']:,}", f"{self.player.coins_collected} coins", '+')]
        if b['rank_bonus'] > 0:
            rank = getattr(self.player, 'rank_at_start', self.missions['rank'])
            terms.append((f"x{1 + b['rank_bonus']:g}", f"rank {rank}", 'x'))
        if b.get('level', 1.0) != 1.0:
            terms.append((f"x{b['level']:g}", b['level_name'].lower(), 'x'))
        return terms

    def _gameover_news(self):
        """The one line worth saying after the score, the biggest news first: a rank gained, a
        character earned or a mission done, the Daily streak paid; else what the coins are for, else
        the next character and the feat that earns it."""
        if getattr(self, '_run_ranks', None):
            rank = self.missions['rank']
            return f"RANK UP!  RANK {rank}: every run scores +{round(100 * missions.score_bonus(rank))}%", NEON_GREEN
        if self._new_feats:                         # a character is for life, a mission for a few runs
            names = " + ".join(f.character.upper() for f in self._new_feats)
            return f"NEW CHARACTER: {names}, in the LOCKER", NEON_GREEN
        done = getattr(self, '_run_completed', None)
        if done:
            more = f"  (+{len(done) - 1} more)" if len(done) > 1 else ""
            return f"MISSION DONE: {done[0]}{more}", NEON_GREEN
        paid = getattr(self, '_daily_streak_reward', 0) if getattr(self, 'ranked', False) else 0
        if paid:
            return f"+{paid} coins for your {self.daily_today()['streak']}-day streak", NEON_YELLOW
        row = self._next_buy()
        if row:
            name = row['label'].split('   ')[0]
            short = row['price'] - self.total_coins
            return ((f"You can afford {name}: SHOP, from the menu", NEON_YELLOW) if short <= 0
                    else (f"{short:,} more coins for {name}", NEON_YELLOW))
        nxt = None if getattr(self, 'ranked', False) or self.characters_all else unlocks.next_feat(self.stats)
        if nxt:
            feat = nxt[0]
            return f"NEXT CHARACTER  {feat.character.upper()}: {feat.words}", NEON_CYAN
        return None

    def _draw_gameover_card(self):
        """The card itself: the title, the score and its sum, what ended the run, one line of news
        and the buttons, each arriving in turn after the screen breaks (_card_in)."""
        cx = WIDTH // 2
        turn = iter(range(100))
        title, colour, line = self._challenge_card() if self.challenge is not None else ("GAME OVER", NEON_RED, None)
        art = MenuSystem.row_text(title, 74, colour)
        u = self._card_in(next(turn))
        if u >= 1:
            gfx.blit(screen, art, (cx - art.get_width() // 2, 70))
        elif u > 0:                                 # the title slams in, the rest slide in after it
            hud.blit_centred(screen, self._faded(art, u), (cx, 70 + art.get_height() // 2),
                             1.0 + 0.6 * (1 - out_cubic(u)))
        # The score, and beside it the best it is measured against (or that it is the new best)
        u = self._card_in(next(turn))
        level = self.sim.play_level
        score = text_surface(f"{self.score:,}", 72, NEON_YELLOW)
        if line is not None:                        # a challenge: who won says it, under the title
            tag = text_surface(line, 24, NEON_YELLOW)
        elif getattr(self, 'ranked', False):
            d = self.daily_today()
            tag = text_surface("NEW BEST TODAY" if getattr(self, '_daily_new_best', False)
                               else f"TODAY'S BEST  {d['best_m']:,} m", 24, NEON_ORANGE)
        elif getattr(self, '_new_high_score', False):
            tag = text_surface(f"NEW BEST ON {level.upper()}", 24, self.DIFFICULTY_RGB.get(level, NEON_YELLOW))
        else:
            tag = text_surface(f"BEST ON {level.upper()}  {self.high_scores.get(level, 0):,}", 24, (150, 150, 172))
        self._card_blit(score, (cx - score.get_width() // 2, self.GO_SCORE_Y), u)
        self._card_blit(tag, (cx - tag.get_width() // 2, self.GO_SCORE_Y - 26), u)
        # The sum: so the score is never a number with no explanation
        u = self._card_in(next(turn))
        source = self._draw_gameover_terms(cx, u)
        u = self._card_in(next(turn))
        if self._death_line:
            death = text_surface(self._death_line, 26, (170, 170, 190))
            cause = self.__dict__.get('_death_cause')
            badge = hud.cause_badge(cause, self.GO_CAUSE_PX) if cause else None
            room = self.GO_CAUSE_PX + 12 if badge else 0     # its badge leads the line; the two centred
            x = cx - (death.get_width() + room) // 2
            if badge:
                self._card_blit(badge, (x, self.GO_DEATH_Y + death.get_height() // 2 - self.GO_CAUSE_PX // 2), u)
            self._card_blit(death, (x + room, self.GO_DEATH_Y), u)
        u = self._card_in(next(turn))
        y = self.GO_NEWS_Y
        read = self._hunter_lines()
        if read:                                    # what the Hunter read: its clearest pattern
            head = text_surface("THE HUNTER READ:  ", 26, NEON_RED)
            words = text_surface(read[0], 26, WHITE)
            x = cx - (head.get_width() + words.get_width()) // 2
            self._card_blit(head, (x, y), u)
            self._card_blit(words, (x + head.get_width(), y), u)
            y += 36
        news = self._gameover_news()
        if news is not None:
            said = text_surface(news[0], 26, news[1])
            self._card_blit(said, (cx - said.get_width() // 2, y), u)
        shown = self._card_in(next(turn)) > 0
        mx, my = mouse_pos()
        self._gameover_buttons = {}
        self._gameover_labels = {'again': 'PLAY AGAIN', 'menu': 'MAIN MENU'}
        on_pad = self.input.last_device == 'pad'
        family = self.input.pad_family()
        for i, (key, text) in enumerate(self._gameover_labels.items()):
            r = pygame.Rect(cx - 310 + i * 320, 490, 300, 56)
            hint = pad.label('a' if key == 'again' else 'b', family) if on_pad else self.GAMEOVER_KEYS[key]
            if shown:
                self._draw_card_action(r, text, hint, NEON_CYAN,
                                       r.collidepoint(mx, my) or key == getattr(self, '_gameover_focus', 'again'))
            self._gameover_buttons[key] = r
        if shown:                                   # the bank comes up with the buttons; its pour once built
            self._draw_coin_pour(source)

    GO_TERM_GAP = 26                # between a figure and the sign next to it

    def _draw_gameover_terms(self, cx, u):
        """The sum on one row, centred: each figure over its caption, a sign between them, the
        added part in brackets when a multiplier follows.  Returns where the coins' figure is,
        for the pour into the bank."""
        terms = self.gameover_terms()
        bracket = any(op == 'x' for _, _, op in terms)
        parts = []                                  # (surface, caption or None, is the coins)
        for i, (figure, caption, op) in enumerate(terms):
            if op:
                parts.append((text_surface('+' if op == '+' else 'x', 30, (120, 120, 150)), None, False))
            if bracket and i == 0:
                parts.append((text_surface('(', 34, (120, 120, 150)), None, False))
            parts.append((text_surface(figure.lstrip('x'), 34, WHITE), text_surface(caption, 18, (150, 150, 172)), i == 1))
            if bracket and i == 1:
                parts.append((text_surface(')', 34, (120, 120, 150)), None, False))
        widths = [max(s.get_width(), c.get_width() if c else 0) for s, c, _ in parts]
        x = cx - (sum(widths) + self.GO_TERM_GAP * (len(parts) - 1)) / 2
        y = self.GO_TERMS_Y
        source = None
        for (surf, caption, coins), w in zip(parts, widths):
            mid = x + w / 2
            top = y + (0 if caption else 2)
            self._card_blit(surf, (mid - surf.get_width() / 2, top), u)
            if caption:
                self._card_blit(caption, (mid - caption.get_width() / 2, y + surf.get_height() + 2), u)
            if coins:
                source = (mid, y + surf.get_height() / 2)
            x += w + self.GO_TERM_GAP
        return source

    GAMEOVER_KEYS: ClassVar[dict] = {'again': 'SPACE', 'menu': 'ESC'}

    def _next_buy(self):
        """The cheapest thing the shop still sells that changes how a run plays: what coins are for."""
        rows = [r for r in self._all_shop_rows()
                if r['state'] == 'buy' and r['price'] and r['category'] not in ('skin', 'consumable')]
        return min(rows, key=lambda r: r['price'], default=None)

    def _draw_card_action(self, r, text, key, accent, hot):
        """A button on an end card, in the menus' language: a bar, a label, and its key.

        The cards had the old outlined boxes after every menu had dropped them; the one
        the key strip calls the default is drawn lit, so SPACE has something to point at.
        """
        if hot:
            gfx.blit(screen, edge_glow(r.width, r.height, accent, 70), r.topleft)
        gfx.rect(screen, accent if hot else MenuSystem.ROW_BAR, (r.x, r.y + 4, 4 if hot else 2, r.height - 8))
        words = text_surface(text, 36, WHITE if hot else MenuSystem.ROW_IDLE)
        gfx.blit(screen, words, (r.x + 22, r.y + (r.height - words.get_height()) // 2))
        tag = text_surface(key, 22, accent if hot else MenuSystem.STRIP_WHAT)
        gfx.blit(screen, tag, (r.right - 12 - tag.get_width(), r.y + (r.height - tag.get_height()) // 2))

    def _handle_game_over_click(self, pos):
        for key, r in getattr(self, '_gameover_buttons', {}).items():
            if r.collidepoint(pos):
                self.sound.play('click')
                if key == 'again':
                    self.start_game()
                else:
                    self.to_menu()

    # ---- main loop ------------------------------------------------------------
    # The world always advances in fixed 1/60 s steps, whatever the display does.
    # Movement is measured per step, so tying steps to drawn frames made a slow
    # machine play in slow motion and let game time drift from
    # the simulation. Now a slow frame runs extra steps, a fast display repeats a
    # state, and a long stall is dropped instead of fast-forwarded.
    STEP = 1 / FPS
    MAX_STEPS_PER_FRAME = 5
    SNAP = 0.25                 # a frame within this share of a step counts as exactly one
    SPIN_S = 0.002              # the last of each frame's wait is spun, not slept: sleep overshoots
    GUIDE_SCROLL_KEYS = {pygame.K_UP: -40, pygame.K_w: -40, pygame.K_DOWN: 40, pygame.K_s: 40,
                         pygame.K_PAGEUP: -400, pygame.K_PAGEDOWN: 400}

    def advance(self, elapsed):
        """Run update() in fixed steps for *elapsed* seconds of real time; returns the step count.

        Leftover time carries to the next call. More than MAX_STEPS_PER_FRAME steps
        of backlog is dropped, so a stall cannot make the chase jump ahead.
        """
        if hasattr(self.sound, 'breathe'):
            self.sound.breathe(max(0.0, elapsed))      # music ducked under a hit comes back, on any screen
        if self.STEP * (1 - self.SNAP) <= elapsed <= self.STEP * (1 + self.SNAP):
            # A frame that took about a step is exactly one.  Timers count whole
            # milliseconds -- 16, 17, never 16.67 -- and the difference piled up into
            # a frame with no step and then one with two: a hitch every half second,
            # and the faster the run the further the world jumped in it.
            elapsed = self.STEP
        if self.state == STATE_PLAYING:
            elapsed *= self.dev['speed']             # the developer panel's game speed
            elapsed *= self.sim.time_scale           # the super: time slows while its throw is lined up
        lag = getattr(self, '_lag', 0.0) + max(0.0, elapsed)
        lag = min(lag, self.STEP * self.MAX_STEPS_PER_FRAME)
        steps = 0
        while lag >= self.STEP - 1e-9:
            if self._runin > 0 and self.state == STATE_PLAYING:
                self._step_runin()                  # the droid is still dropping in
            elif self._hitstop > 0 and self.state == STATE_PLAYING:
                self._hitstop -= 1                  # the world holds still for a beat
            elif self._dying > 0:
                self._dying -= 1                    # the death moment: only its particles move
                self.particles.update()
            else:
                self.update(self.STEP)
            lag -= self.STEP
            steps += 1
        self._lag = max(0.0, lag)
        if steps == 0 and self.state == STATE_PLAYING and self.sim.time_scale < 1:
            self._latch()                   # slowed: a press on a frame with no step waits for the next
        return steps

    _latched = None

    def _latch(self):
        """Keep what is held this frame, which no step read, for the next step to read too: slowed,
        the world steps once in four frames and a tap between two steps was lost."""
        self._latched = merged_keys(self._latched, self.input.game_keys(pygame.key.get_pressed()))

    def _take_latched(self, keys):
        """*keys*, with anything latched since the last step held as well."""
        out, self._latched = merged_keys(self._latched, keys), None
        return out

    WINDOW_AWAY = (pygame.WINDOWFOCUSLOST, pygame.WINDOWMINIMIZED)
    WINDOW_BACK = (pygame.WINDOWFOCUSGAINED, pygame.WINDOWRESTORED)
    _window_away = False

    def handle_event(self, event):
        """React to one pygame event. Returns False once the window has been closed."""
        keep_running = event.type != pygame.QUIT
        event = logical_event(event)            # a click lands where it looks like it does
        if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
            self.input.handle_device(event)
            return keep_running
        if event.type in self.WINDOW_AWAY:
            # Alt-tab, a notification taking focus, minimising: the run waits for the
            # player rather than going on without them.  Coming back leaves it paused, so
            # they resume -- through the countdown -- when they are ready.
            self._window_away = True
            if self.state in (STATE_PLAYING, STATE_COUNTDOWN):
                self._pause_run()
            return keep_running
        if event.type in self.WINDOW_BACK:
            self._window_away = False
            return keep_running
        if event.type == pygame.MOUSEMOTION and self.state == STATE_PLAYING:
            self._mouse_aim = True              # moved in a run: from now on it aims the trap
        if self.state == STATE_CONTROLS and self._pad_rebinding:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self._pad_rebinding = None      # cancelled
                self._refresh_control_labels()
            return keep_running                 # the pad is being listened to, not driving menus
        # A gamepad drives every menu by standing in for the keys it knows
        if event.type == pygame.KEYDOWN:
            self.input.last_device = 'keyboard'     # the prompts name keys again
        pad_key = self.input.menu_key(event, playing=self.state == STATE_PLAYING)
        way = event.type
        if pad_key is not None:
            event = pygame.event.Event(pygame.KEYDOWN, key=pad_key, mod=0, unicode='', scancode=0)
        if event.type == pygame.KEYDOWN and self.state != STATE_PLAYING and self.input.twin(event.key, way):
            _note_display(f"one press came twice: {pygame.key.name(event.key)} by {pygame.event.event_name(way)}")
            return keep_running
        if self.state == STATE_CONTROLS and self._rebinding and event.type == pygame.KEYDOWN:
            self.finish_rebind(event.key)      # this key is the new binding
            return keep_running
        if self.state == STATE_SETTINGS and getattr(self, '_naming', None) is not None and self._naming_key(event):
            return keep_running
        if self._dying > 0 and self.state in (STATE_CONTINUE, STATE_GAME_OVER) and event.type != pygame.QUIT:
            return keep_running                 # the death moment: nothing to press yet
        if self.state == STATE_BOOT_SCREEN:
            # Watched whole the first time.  After that ENTER or SPACE skips it -- or A or
            # START on a pad, which arrive here as ENTER and ESCAPE -- and does nothing else.
            # Not any key: a stray press, or a click to focus the window, threw it away.
            if (self.boot_screen.skippable and event.type == pygame.KEYDOWN
                    and (event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
                         or (pad_key == pygame.K_ESCAPE))):
                self._finish_intro()
            return keep_running
        if self.state == STATE_GAME_OVER and event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self._settle_gameover()             # the card is up at once, settled...
            self._settle_pour()                 # ...the coins in the bank; the press goes on
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_p):
                if self.state == STATE_PLAYING: self._pause_run()
                elif self.state == STATE_PAUSED: self.resume_game()
                elif event.key == pygame.K_ESCAPE:
                    if self.state in (STATE_SHOP, STATE_STATS, STATE_MODES, STATE_FRIENDS, STATE_CHALLENGES):
                        self.to_menu()
                    elif self.state == STATE_GUIDE: self.close_guide()
                    elif self.state == STATE_MOVES: self.close_moves()
                    elif self.state == STATE_CONTROLS: self.close_controls()
                    elif self.state == STATE_SETTINGS: self.close_settings()
                    elif self.state == STATE_DEV: self.close_dev()
                    elif self.state == STATE_CONTINUE: self._continue_decline()
                    elif self.state == STATE_GAME_OVER: self.to_menu()
                    elif self.state == STATE_TUTORIAL_END: self.leave_tutorial('menu')
            if event.key == pygame.K_m: self.toggle_setting('sound')
            if event.key == pygame.K_F3: self.toggle_setting('debug_readouts')     # for tuning
            if event.key == pygame.K_F10: self.open_dev()                         # for testing (devmode)
            if self.state == STATE_GAME_OVER:
                # The jump key retries, as in most runners: it went to the menu, so a player
                # still mashing jump as the card came up lost the retry (ESC leaves, above)
                if event.key in (pygame.K_SPACE, pygame.K_r): self.start_game()
                elif event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                    # Along the card's buttons, from the keys or a pad's stick: it was mouse-only
                    keys = list(self.GAMEOVER_KEYS)
                    at = keys.index(getattr(self, '_gameover_focus', 'again'))
                    step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                    if 0 <= at + step < len(keys):
                        self._gameover_focus = keys[at + step]
                        self.sound.play('click')
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.sound.play('click')
                    if getattr(self, '_gameover_focus', 'again') == 'again':
                        self.start_game()
                    else:
                        self.to_menu()
                    return keep_running         # taken: not passed on to the menu it opened
            elif self.state == STATE_CONTINUE:
                if event.key == pygame.K_y: self._continue_yes()
                elif event.key == pygame.K_n: self._continue_decline()
                elif event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                    # YES / NO from the keys or a pad's stick, as on the game-over card: it was mouse-only
                    want = 'yes' if event.key in (pygame.K_LEFT, pygame.K_a) else 'no'
                    if want != getattr(self, '_continue_focus', 'yes'):
                        self._continue_focus = want
                        self.sound.play('click')
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if getattr(self, '_continue_focus', 'yes') == 'yes':
                        self._continue_yes()
                    else:
                        self._continue_decline()
                    return keep_running         # taken: not passed on to the card it opened
        if (self.state in (STATE_SHOP, STATE_GUIDE, STATE_STATS, STATE_MODES, STATE_FRIENDS, STATE_MOVES,
                           STATE_CHALLENGES)
                and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and getattr(self, '_strip_back', None) is not None and self._strip_back.collidepoint(event.pos)):
            self.sound.play('click')
            if self.state == STATE_MOVES:
                self.close_moves()
            elif self.state == STATE_GUIDE:
                self.close_guide()
            else:
                self.to_menu()
            return keep_running
        if self.state == STATE_MENU:
            menu_el = time.time() - self._menu_enter_time
            if menu_el < MenuSystem.BUTTONS_AT_S and event.type in (
                    pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                # The list is still flickering in: a press brings it straight up, and does
                # nothing else -- it used to be lost, and ENTER on arrival did nothing at all
                self._menu_enter_time = time.time() - MenuSystem.BUTTONS_AT_S
                return keep_running
            if (self.crash_notice and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                    and self.crash_notice_rect().collidepoint(event.pos)):
                crash.send_report(self._crash_report, VERSION, SUPPORT_EMAIL)
                self.crash_notice = None
                return keep_running
            self.menu.handle_event(event, self.sound, menu_elapsed=menu_el)
        elif self.state == STATE_PAUSED: self._pause_menu_now().handle_event(event, self.sound)
        elif self.state == STATE_TUTORIAL_END: self.tutorial_end_menu.handle_event(event, self.sound)
        elif self.state == STATE_SETTINGS: self.settings_menu.handle_event(event, self.sound)
        elif self.state == STATE_DEV: self.dev_menu.handle_event(event, self.sound)
        elif self.state == STATE_CONTROLS: self._controls_menu_now().handle_event(event, self.sound)
        elif self.state == STATE_STATS: self.stats_menu.handle_event(event, self.sound)
        elif self.state == STATE_MODES: self._handle_modes_event(event)
        elif self.state == STATE_FRIENDS: self._handle_friends_event(event)
        elif self.state == STATE_GAME_OVER:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_game_over_click(event.pos)
        elif self.state == STATE_CONTINUE:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_continue_click(event.pos)
        elif self.state == STATE_MOVES:
            if event.type == pygame.KEYDOWN:
                movelist.handle_key(self, sys.modules[__name__], event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                movelist.handle_click(self, sys.modules[__name__], event.pos)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (4, 5):
                movelist.handle_key(self, sys.modules[__name__], pygame.K_UP if event.button == 4 else pygame.K_DOWN)
        elif self.state == STATE_GUIDE:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.sound.play('click')
                self.open_moves(STATE_GUIDE)
            elif event.type == pygame.KEYDOWN and event.key in self.GUIDE_SCROLL_KEYS:
                self._scroll_guide(self.GUIDE_SCROLL_KEYS[event.key])
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                step = -1 if event.key in (pygame.K_LEFT, pygame.K_a) else 1
                self._guide_go_to(self._guide_current() + step)
                self.sound.play('click')
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._handle_guide_click(event.pos)
                elif event.button in (4, 5):
                    self._handle_guide_scroll(event)
        elif self.state == STATE_SHOP:
            if event.type == pygame.KEYDOWN:
                self._handle_shop_key(event.key)
            elif event.type == pygame.MOUSEMOTION:
                self._handle_shop_motion(event.pos)
            # Handle left-clicks and scroll wheel
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._handle_shop_click(event.pos)
                elif event.button in (4, 5):
                    self._handle_shop_scroll(event)
        return keep_running

    def run(self):
        """The main loop, until the window closes."""
        print("Phantom Chase: Neural Hunter")
        running = True
        last = time.perf_counter()
        while running and self.handoff is None:
            for event in pygame.event.get():
                if not self.handle_event(event):
                    running = False
            if self.handoff is not None:
                break                               # handed on: nothing more is drawn here
            now = time.perf_counter()
            self.advance(now - last)
            last = now
            self.draw()
            self._pace()
        self._save()
        if self.handoff is None:
            pygame.quit()
        return self.handoff

    def _pace(self, now=time.perf_counter, sleep=time.sleep):
        """Wait until the next frame is due, on the fine clock, a step after the last.

        clock.tick() sleeps in the system timer's steps: 15.6 ms on Windows unless some
        other program happens to have asked for finer, so frames came 16 or 31 ms apart
        depending on what else was running.  This sleeps most of the wait and spins the
        rest.  Late by more than a frame (a stall, a dragged window), it starts again
        from now rather than racing to catch up.
        """
        due = getattr(self, '_frame_due', None)
        if due is None or now() - due > self.STEP:
            self._frame_due = now() + self.STEP
            return
        left = due - now()
        if left > self.SPIN_S:
            sleep(left - self.SPIN_S)
        while now() < due:
            pass
        self._frame_due = due + self.STEP

# ============================================================================
# ENTRY POINT
# ============================================================================

def _fine_system_timer():
    """Ask Windows for its 1 ms timer while the game runs, so a sleep is not 15.6 ms.

    Windows hands it back when the process ends.  Elsewhere sleeps are fine already.
    """
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.winmm.timeBeginPeriod(1)
        except Exception:       # noqa: BLE001 - without it the frame pacing only spins longer
            pass


def _versus():
    """Local versus, on the window the game has open."""
    from phantom_chase import versus_game
    print("local versus: join with A (or SPACE), start with START (or ENTER)")
    return versus_game.build(sys.modules[__name__])()


def _practice():
    """LEARN THE PHANTOM, on the window the game has open."""
    from phantom_chase import versus_game
    return versus_game.build_practice(sys.modules[__name__])()


def _hunt():
    """The HUNT (PLAY > HUNT): you are the Phantom against bot runners, on the window the game has open."""
    from phantom_chase import hunt_game
    return hunt_game.build_hunt(sys.modules[__name__])()


def _online(lobby=None):
    """Versus online, on the window the game has open: its own HOST / JOIN screen, or straight into
    a *lobby* (netplay.NetLobby) already hosting or joining."""
    from phantom_chase import versus_game
    return versus_game.build_net(sys.modules[__name__], lobby)()


def _next_game(handoff, old):
    """The game the window goes to on *handoff* ('versus', 'online', 'practice', 'hunt' or 'menu'), with the pads
    *old* has open: no new game hears them plugged in again."""
    new = (_versus() if handoff == 'versus' else _online() if handoff == 'online' else
           _practice() if handoff == 'practice' else _hunt() if handoff == 'hunt' else _back_to_menu())
    new.input.adopt(old.input)
    return new


def _back_to_menu():
    """The game again, straight to its menu: back from local versus."""
    game = Game()
    game.boot_screen.enabled = False
    game._finish_intro()
    return game


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(description="Phantom Chase: Neural Hunter")
    ap.add_argument("--mode", choices=MODES,
                    help="who chases you: rookie (scripted) or hunter (the learned chaser); "
                         "default: the last one played")
    ap.add_argument("--versus", action="store_true",
                    help="local versus: 2-4 players on one screen, a controller each (or the keyboard)")
    ap.add_argument("--host", nargs="?", const=7477, type=int, metavar="PORT",
                    help="versus over the network: host a room (port 7477 unless given)")
    ap.add_argument("--join", metavar="HOST[:PORT]", help="versus over the network: join a host's room")
    args = ap.parse_args(argv)

    if args.host is not None or args.join:
        from phantom_chase import netplay
        if args.join:
            where, _, port = args.join.partition(':')
            lobby = netplay.NetLobby.joining(where, int(port or netplay.PORT))
        else:
            lobby = netplay.NetLobby.hosting(args.host)
        game = _online(lobby)
        print("versus online:", "joining " + args.join if args.join else f"hosting on port {lobby.link.port}")
    elif args.versus:
        game = _versus()
    else:
        game = Game()
        if args.mode:
            game.set_mode(args.mode)
        print(f"mode: {game.settings['mode']}")
    sys.excepthook = report_crash           # for anything outside the loop below
    crash.install_native(CRASH_DIR)         # and anything below Python, in SDL or a driver
    _fine_system_timer()
    try:
        handoff = game.run()
        while handoff is not None:              # FRIENDS -> versus, here or online, and back to the menu
            game = _next_game(handoff, game)
            handoff = game.run()
    except SystemExit:
        raise
    except BaseException:
        report_crash(*sys.exc_info())
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())