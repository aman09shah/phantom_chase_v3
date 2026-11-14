"""What the simulation asks of the senses: its sounds and its particles.  (Its camera's shake was
one, until screen shake was taken out.)

The sim never plays a sound or throws a particle itself.  Each of its devices is reached through
an :class:`Outlet`, and what the outlet does with an effect is the sim's ``fx_mode``:

* ``LIVE`` -- played on the device at once.  A run on one machine: exactly as it always was.
* ``HOLD`` -- kept in ``sim.fx`` as an :class:`Effect`, for its owner to play (``play``) or not.
* ``MUTE`` -- dropped.  Rollback netcode steps the same frames again once a late input arrives;
  the sounds of those frames were heard the first time and must not be heard twice.

Anything an outlet is asked that is not an effect -- the camera's position, a counting sound's
tallies -- is the device's own and is passed straight through, read or written.
"""

from collections import namedtuple

LIVE, HOLD, MUTE = 'live', 'hold', 'mute'

Effect = namedtuple('Effect', 'device method args kwargs')

# What each device does that is only for the senses.  The camera's position is not one: the
# world reads it (what is behind the screen is cleared away), so it is the sim's state.
EFFECTS = {
    'sound': frozenset({'play'}),
    'particles': frozenset({'emit', 'emit_trail', 'update', 'clear'}),
    'camera': frozenset(),
}


class Outlet:
    """One device as the sim sees it: its effects go by the sim's ``fx_mode``; the rest is the
    device's own."""

    def __init__(self, sim, name, device):
        object.__setattr__(self, '_device', device)
        for method in EFFECTS[name]:
            object.__setattr__(self, method, _effect(sim, name, device, method))

    @property
    def device(self):
        return object.__getattribute__(self, '_device')

    def __getattr__(self, attr):
        return getattr(object.__getattribute__(self, '_device'), attr)

    def __setattr__(self, attr, value):
        setattr(object.__getattribute__(self, '_device'), attr, value)


def _effect(sim, name, device, method):
    def effect(*args, **kwargs):
        mode = sim.fx_mode
        if mode == LIVE:
            return getattr(device, method)(*args, **kwargs)
        if mode == HOLD:
            sim.fx.append(Effect(name, method, args, kwargs))
    effect.__name__ = method
    return effect


class Senses:
    """A sim's device slot (``sim.sound``, ``sim.particles``, ``sim.camera``): set it to a device
    and the sim holds it behind an Outlet."""

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, sim, owner=None):
        if sim is None:
            return self
        return sim.__dict__['_outlet_' + self.name]

    def __set__(self, sim, device):
        if isinstance(device, Outlet):
            device = device.device
        sim.__dict__['_outlet_' + self.name] = Outlet(sim, self.name, device)


def play(effects, devices):
    """Play held effects on *devices* ({'sound': ..., 'particles': ..., 'camera': ...}), in the
    order they were asked for."""
    for e in effects:
        getattr(devices[e.device], e.method)(*e.args, **e.kwargs)
