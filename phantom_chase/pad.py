"""Controllers: one set of named controls for every pad, the player's bindings, and the diagram.

A control is a name for something on a standard controller, by position:
'a' is the bottom face button (A on Xbox, cross on PlayStation), 'rt' the right
trigger, 'ls_right' the left stick pushed right.  Pads SDL recognises as game
controllers are read through its standard mapping, so every brand lands on the
same names; anything else is read as a raw joystick with Xbox numbering.

Each action has one primary control the player can remap, plus a few extras
(the D-pad and stick directions for jump and Holdback, the other trigger for
dash) that work too, unless the player has given that control to another action.

Either trigger dashes, and B is Breakthrough.  LB holds back as well as the stick and the D-pad:
the trap is aimed while holding back, with the right stick, so Holdback has to be somewhere the
left thumb is free of it.  Breakthrough was both triggers together, but
with the dash on both triggers, holding both to dash fired it by accident; and it is not
rebindable yet, so B is kept for it as START is kept for pausing.
"""

try:
    from pygame._sdl2 import controller as sdl_controller
except Exception:  # noqa: BLE001 - any build without it reads pads as raw joysticks
    sdl_controller = None
import pygame

DEADZONE = 0.5
LET_GO = 0.4                    # a stick pushed that far counts until it is back under this
UPRIGHT = 1.4                   # up or down on a stick: this much more that way than sideways

# Every control, in the order a press is looked for while remapping
CONTROLS = ('a', 'b', 'x', 'y', 'lb', 'rb', 'lt', 'rt', 'ls', 'rs', 'back', 'start',
            'dpad_up', 'dpad_down', 'dpad_left', 'dpad_right',
            'ls_up', 'ls_down', 'ls_left', 'ls_right', 'rs_up', 'rs_down', 'rs_left', 'rs_right')
BREAKTHROUGH = 'b'              # Breakthrough's button: B, Circle on a PlayStation pad
RESERVED = ('start', BREAKTHROUGH)
RESERVED_WHY = {'start': "always pauses", BREAKTHROUGH: "is always Breakthrough"}

PAD_DEFAULTS = {'jump': 'a', 'holdback': 'ls_left', 'dash': 'rt', 'shoot': 'x'}
PAD_EXTRAS = {'jump': ('dpad_up', 'ls_up'), 'holdback': ('dpad_left', 'lb'),
              'dash': ('lt',), 'shoot': ('y',)}
# Saves from before version 2 had dash on RB by default, with nothing to say the player chose it;
# version 3 replaced sprint with Holdback
BINDINGS_VERSION = 3
# Where an action goes when a save made before it existed has given its default and its
# extras to other actions: one of these is always free, with only three others to take them
SPARE_CONTROLS = ('ls_down', 'dpad_down', 'rb', 'y')     # LB was one, until it held back
AIM_STICK = 'r'                 # the trap is aimed with the right stick
# What the shoulders and triggers stand for in a menu, as keys: LB / RB a page's tabs, LT / RT its level
MENU_KEYS = {'lb': pygame.K_PAGEUP, 'rb': pygame.K_PAGEDOWN, 'lt': pygame.K_HOME, 'rt': pygame.K_END}
SUPER = 'rb'                    # the Reversal's button, while no move is bound to it

# ---- names, by the family of pad -----------------------------------------------------

_XBOX = {'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'lb': 'LB', 'rb': 'RB', 'lt': 'LT', 'rt': 'RT',
         'ls': 'LS PRESS', 'rs': 'RS PRESS', 'back': 'VIEW', 'start': 'MENU'}
_PLAYSTATION = {'a': 'CROSS', 'b': 'CIRCLE', 'x': 'SQUARE', 'y': 'TRIANGLE', 'lb': 'L1', 'rb': 'R1',
                'lt': 'L2', 'rt': 'R2', 'ls': 'L3', 'rs': 'R3', 'back': 'SHARE', 'start': 'OPTIONS'}
_NINTENDO = {'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'lb': 'L', 'rb': 'R', 'lt': 'ZL', 'rt': 'ZR',
             'ls': 'LS PRESS', 'rs': 'RS PRESS', 'back': 'MINUS', 'start': 'PLUS'}
_NAMES = {'xbox': _XBOX, 'playstation': _PLAYSTATION, 'nintendo': _NINTENDO}
_DIRECTIONS = {'up': 'UP', 'down': 'DOWN', 'left': 'LEFT', 'right': 'RIGHT'}


def family_of(name):
    """'playstation', 'nintendo' or 'xbox' (also for anything unrecognised), from a pad's name."""
    n = (name or '').lower()
    if any(w in n for w in ('playstation', 'dualshock', 'dualsense', 'ps3', 'ps4', 'ps5', 'sony')):
        return 'playstation'
    if any(w in n for w in ('nintendo', 'switch', 'joy-con', 'pro controller')):
        return 'nintendo'
    return 'xbox'


def label(control, family='xbox'):
    """What the player calls *control* on their pad: 'A', 'CROSS', 'L-STICK RIGHT'..."""
    if control.startswith('dpad_'):
        return 'D-PAD ' + _DIRECTIONS[control[5:]]
    if control.startswith(('ls_', 'rs_')):
        return ('L-STICK ' if control[0] == 'l' else 'R-STICK ') + _DIRECTIONS[control[3:]]
    return _NAMES.get(family, _XBOX)[control]


# ---- bindings ---------------------------------------------------------------------------------

def clean_bindings(saved):
    """The player's saved controller bindings, over the defaults; anything unknown dropped.

    A save from before version 2 with dash on RB had the old default, not a choice:
    it moves to the triggers with everyone else.  A save from before Holdback has a
    sprint, which goes; if it gave Holdback's stick-left to another action, that action
    keeps it and Holdback takes the first control nobody has."""
    saved = dict(saved or {})
    version = saved.get('version')
    if not isinstance(version, int):
        version = 1                     # unversioned, or a hand edit that is not a number
    if version < 2 and saved.get('dash') == 'rb':
        del saved['dash']
    bindings = dict(PAD_DEFAULTS)
    chosen = set()
    for action, control in saved.items():
        if action in bindings and control in CONTROLS and control not in RESERVED:
            bindings[action] = control
            chosen.add(action)
    for action in (a for a in PAD_DEFAULTS if a not in chosen):
        taken = {c for other, c in bindings.items() if other != action}
        if bindings[action] in taken:
            bindings[action] = next(c for c in (*PAD_EXTRAS[action], *SPARE_CONTROLS) if c not in taken)
    return bindings


def saved_bindings(bindings):
    """The bindings as the save keeps them, marked with the version they were made under."""
    return {**bindings, 'version': BINDINGS_VERSION}


def rebind(bindings, action, control):
    """Give *control* to *action*.  An action already on it swaps to this one's old control."""
    if control in RESERVED or control not in CONTROLS:
        return False
    for other, bound in bindings.items():
        if other != action and bound == control:
            bindings[other] = bindings[action]
    bindings[action] = control
    return True


def controls_for(bindings, action):
    """The primary control, then the extras no other action has claimed."""
    taken = {c for other, c in bindings.items() if other != action}
    return (bindings[action],) + tuple(c for c in PAD_EXTRAS[action] if c not in taken)


# ---- reading a pad --------------------------------------------------------------------------

# Raw joystick numbering, as SDL gives an Xbox pad
RAW_BUTTONS = {'a': 0, 'b': 1, 'x': 2, 'y': 3, 'lb': 4, 'rb': 5, 'back': 6, 'start': 7, 'ls': 8, 'rs': 9}
_STANDARD_BUTTONS = {c: 'CONTROLLER_BUTTON_' + name for c, name in {
    'a': 'A', 'b': 'B', 'x': 'X', 'y': 'Y', 'lb': 'LEFTSHOULDER', 'rb': 'RIGHTSHOULDER', 'back': 'BACK', 'start': 'START',
    'ls': 'LEFTSTICK', 'rs': 'RIGHTSTICK', 'dpad_up': 'DPAD_UP', 'dpad_down': 'DPAD_DOWN',
    'dpad_left': 'DPAD_LEFT', 'dpad_right': 'DPAD_RIGHT'}.items()}
RAW_AXES = {'lx': 0, 'ly': 1, 'rx': 2, 'ry': 3, 'lt': 4, 'rt': 5}


class PadDevice:
    """One connected pad, standard (SDL's controller mapping) or raw (a joystick, Xbox numbering)."""

    def __init__(self, device, standard=False):
        self.device, self.standard = device, standard
        name = getattr(device, 'name', None)
        if callable(name):
            name = name()
        if name is None and hasattr(device, 'get_name'):
            try:
                name = device.get_name()
            except Exception:  # noqa: BLE001 - a fake or unplugged pad
                name = None
        self._tilted = set()                    # the stick directions it is being pushed in
        self.taps = set()                       # buttons pressed since the game last stepped, let go since or not
        self.name = name or 'Controller'
        self.family = family_of(self.name)

    def _axis(self, which):
        if self.standard:
            const = {'lx': pygame.CONTROLLER_AXIS_LEFTX, 'ly': pygame.CONTROLLER_AXIS_LEFTY,
                     'rx': pygame.CONTROLLER_AXIS_RIGHTX, 'ry': pygame.CONTROLLER_AXIS_RIGHTY,
                     'lt': pygame.CONTROLLER_AXIS_TRIGGERLEFT, 'rt': pygame.CONTROLLER_AXIS_TRIGGERRIGHT}[which]
            return self.device.get_axis(const) / 32767
        i = RAW_AXES[which]
        return self.device.get_axis(i) if i < self.device.get_numaxes() else 0.0

    def _button(self, control):
        if self.standard:
            return bool(self.device.get_button(getattr(pygame, _STANDARD_BUTTONS[control])))
        if control.startswith('dpad_'):
            hat = self.device.get_hat(0) if self.device.get_numhats() else (0, 0)
            return {'dpad_up': hat[1] > 0, 'dpad_down': hat[1] < 0,
                    'dpad_left': hat[0] < 0, 'dpad_right': hat[0] > 0}[control]
        i = RAW_BUTTONS[control]
        return i < self.device.get_numbuttons() and bool(self.device.get_button(i))

    def stick(self, which):
        """(x, y) of the left ('l') or right ('r') stick, each -1..1; y is down."""
        return self._axis(which + 'x'), self._axis(which + 'y')

    def _tilt(self, control):
        """Whether a stick is pushed the way *control* says.  Up and down have to be more that way than
        sideways: the left stick holds back to the left and jumps up, and pushed left and a little up it
        jumped at every landing (Aman, 2 January).  Pushed, it stays so until well let go, or a thumb
        resting at the edge is press after press."""
        stick, way = control[0], control[3:]
        x, y = self._axis(stick + 'x'), self._axis(stick + 'y')
        along, across = {'up': (-y, abs(x)), 'down': (y, abs(x)), 'left': (-x, 0), 'right': (x, 0)}[way]
        was = control in self._tilted
        on = along > (LET_GO if was else DEADZONE) and along >= across * (1 if was else UPRIGHT)
        (self._tilted.add if on else self._tilted.discard)(control)
        return on

    def held(self, control):
        if control in self.taps:
            return True
        if control in ('lt', 'rt'):
            return self._axis(control) > DEADZONE
        if control.startswith(('ls_', 'rs_')):
            return self._tilt(control)
        return self._button(control)

    def pressed_by(self, event):
        """The button *event* says went down on this pad; None for any other event."""
        if self.standard:
            if event.type == pygame.CONTROLLERBUTTONDOWN:
                return next((c for c, name in _STANDARD_BUTTONS.items() if getattr(pygame, name) == event.button), None)
            if event.type == pygame.CONTROLLERAXISMOTION and event.value / 32767 > DEADZONE:
                return {pygame.CONTROLLER_AXIS_TRIGGERLEFT: 'lt', pygame.CONTROLLER_AXIS_TRIGGERRIGHT: 'rt'}.get(event.axis)
        elif event.type == pygame.JOYBUTTONDOWN:
            return next((c for c, i in RAW_BUTTONS.items() if i == event.button), None)
        return None

    def held_controls(self):
        found = set()
        for control in CONTROLS:
            try:
                if self.held(control):
                    found.add(control)
            except (pygame.error, KeyError, IndexError):
                pass
        return found


def open_pad(device_index):
    """(its id, the pad) at *device_index*, through SDL's standard mapping when it knows the pad.
    (None, None) for an entry with no stick and no D-pad: a part of a pad that Windows lists by itself."""
    if sdl_controller is not None:
        try:
            if not sdl_controller.get_init():
                sdl_controller.init()
            if sdl_controller.is_controller(device_index):
                pad = sdl_controller.Controller(device_index)
                return pad.as_joystick().get_instance_id(), PadDevice(pad, standard=True)
        except Exception:  # noqa: BLE001, S110 - fall back to reading it as a joystick
            pass
    joystick = pygame.joystick.Joystick(device_index)
    if not joystick.get_numaxes() and not joystick.get_numhats():
        return None, None
    return joystick.get_instance_id(), PadDevice(joystick)


# ---- the diagram ---------------------------------------------------------------------------

# Where each part sits on the drawn pad, in a 680 x 410 box: Xbox has the left
# stick high and the D-pad low; PlayStation the other way round.
_LAYOUT = {
    'xbox': {'lt': (200, 38), 'lb': (200, 72), 'rt': (480, 38), 'rb': (480, 72),
             'ls': (220, 150), 'dpad': (282, 222), 'rs': (400, 222), 'face': (462, 150),
             'back': (305, 140), 'start': (375, 140)},
    'playstation': {'lt': (200, 38), 'lb': (200, 72), 'rt': (480, 38), 'rb': (480, 72),
                    'dpad': (220, 150), 'ls': (282, 222), 'rs': (400, 222), 'face': (462, 150),
                    'back': (290, 118), 'start': (390, 118)},
}
FACE_OFFSETS = {'y': (0, -27), 'b': (27, 0), 'a': (0, 27), 'x': (-27, 0)}


def layout(family):
    return _LAYOUT['playstation' if family == 'playstation' else 'xbox']


def part_of(control):
    """The drawn part a control belongs to: a stick, the D-pad, a face button, a shoulder..."""
    if control.startswith('dpad_'):
        return 'dpad'
    if control.startswith(('ls', 'rs')):
        return control[:2]
    return control


def callouts(bindings, family='xbox'):
    """{part: text}: what each part of the pad does, for the labels round the diagram."""
    parts = {}
    for action in PAD_DEFAULTS:
        for control in controls_for(bindings, action):
            parts.setdefault(part_of(control), []).append((control, action.upper()))
    parts.setdefault('start', []).append(('start', 'PAUSE'))
    texts = {}
    for part, entries in parts.items():
        if part in ('dpad', 'ls', 'rs'):
            bits = []
            for control, action in entries:
                way = control.split('_')[1].upper() if '_' in control else 'PRESS'
                bits.append(f"{way}: {action}")
            texts[part] = "  ".join(bits)
        else:
            texts[part] = " / ".join(action for _, action in entries)
    texts[BREAKTHROUGH] = "BREAKTHROUGH"     # and BACK in the menus, which the strip along their foot says
    texts.setdefault(SUPER, "REVERSAL")     # the Reversal's, unless a move has been given it
    texts.setdefault(AIM_STICK + 's', "AIM TRAP")
    return texts
