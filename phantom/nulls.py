"""Stand-ins for the renderer, the mixer and the keyboard.

A headless run needs objects that satisfy the call signatures the simulation
uses while doing no work.  These are deliberately minimal — if the simulation
ever starts calling something that is not defined here, the run should fail
loudly rather than quietly diverge from rendered play.
"""


class NullParticles:
    """Particle sink.  Accepts every emit call and keeps nothing.

    Safe to substitute for ``ParticleSystem`` because particle randomness draws
    from ``VFX_RNG``, a stream the simulation never touches.
    """

    def emit(self, x, y, count, color, speed=(1, 5), life=(15, 30),
             size=(2, 6), gravity=0.3, angles=(0, 360)):
        pass

    def emit_trail(self, x, y, color, count=1, sz=3):
        pass

    def update(self):
        pass

    def clear(self):
        pass

    def draw(self, surface, cam_x):
        pass

    def __len__(self):
        return 0


class NullSound:
    """Silent mixer with the same surface as ``SoundManager``."""

    enabled = False

    def play(self, name, step=None):
        pass

    def breathe(self, dt):
        pass

    def play_music(self, track="menu"):
        pass

    def stop_music(self, forget=True):
        pass

    def toggle(self):
        pass


class CountingSound(NullSound):
    """Silent, but tallies cues.

    The simulation already emits a sound for most notable events, which makes
    this a zero-cost event log: ``counts['damage']`` is player hits taken,
    ``counts['coin']`` is pickups, and so on.
    """

    def __init__(self):
        self.counts = {}

    def play(self, name, step=None):
        self.counts[name] = self.counts.get(name, 0) + 1


class Keys:
    """Stand-in for the sequence returned by ``pygame.key.get_pressed()``.

    Indexable by any pygame key constant; anything not held reads ``False``.
    Construct one per frame from the set of held constants::

        Keys({pygame.K_SPACE, pygame.K_LEFT})
    """

    __slots__ = ("_held",)

    def __init__(self, held=()):
        self._held = frozenset(held)

    def __getitem__(self, code):
        return code in self._held

    def __contains__(self, code):
        return code in self._held

    def __eq__(self, other):
        return isinstance(other, Keys) and self._held == other._held

    def __hash__(self):
        return hash(self._held)

    def __repr__(self):
        return f"Keys({sorted(self._held)})"


NO_KEYS = Keys()
