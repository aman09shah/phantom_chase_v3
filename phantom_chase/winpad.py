"""What Windows itself says the pads are doing, asked without SDL, for the input log.

When the controls go dead the game sees nothing held, and that is the same whether the pad's link dropped
or the presses were lost on the way from Windows to the game.  This is the second witness that tells them
apart.  The game is never played from it.
"""
import ctypes
import sys

SLOTS = 4                       # XInput has no more
BUTTONS = {0x1000: 'a', 0x2000: 'b', 0x4000: 'x', 0x8000: 'y', 0x0100: 'lb', 0x0200: 'rb', 0x0020: 'back', 0x0010: 'start',
           0x0040: 'ls', 0x0080: 'rs', 0x0001: 'dpad_up', 0x0002: 'dpad_down', 0x0004: 'dpad_left', 0x0008: 'dpad_right'}
TRIGGER = 128


class State(ctypes.Structure):
    _fields_ = [('packet', ctypes.c_uint32), ('buttons', ctypes.c_uint16), ('lt', ctypes.c_uint8), ('rt', ctypes.c_uint8),
                ('lx', ctypes.c_int16), ('ly', ctypes.c_int16), ('rx', ctypes.c_int16), ('ry', ctypes.c_int16)]


def _reader():
    """Slot -> its State, or None with no pad in it; None where there is no XInput to ask."""
    if sys.platform != 'win32':
        return None
    try:
        ask = ctypes.WinDLL('xinput1_4').XInputGetState
    except (OSError, AttributeError):
        return None

    def read(slot):
        state = State()
        return state if ask(slot, ctypes.byref(state)) == 0 else None
    return read


class Witness:
    def __init__(self, read=None):
        self.read = read or _reader()
        self.slots = []
        self.look()

    def look(self):
        """Find the pads; one found before is still asked after, so that its going is said."""
        if self.read is not None:
            self.slots = [i for i in range(SLOTS) if i in self.slots or self.read(i) is not None]

    def says(self):
        return ' '.join(f"windows {i}: {self._one(self.read(i))}" for i in self.slots)

    @staticmethod
    def _one(s):
        if s is None:
            return 'gone'
        held = [name for bit, name in BUTTONS.items() if s.buttons & bit]
        held += [name for name, pull in (('lt', s.lt), ('rt', s.rt)) if pull > TRIGGER]
        return f"{','.join(held) or '-'} {s.lx / 32768:+.1f},{(-s.ly or 0) / 32768:+.1f}"
