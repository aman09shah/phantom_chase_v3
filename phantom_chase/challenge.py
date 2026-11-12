"""Friend challenges: a street and a run on it, as a code to paste to a friend (multiplayer
design, 11 November: async first, since a group of friends is rarely online at once).

A code holds the street's seed, the challenger's name, distance and score, and every input of
their run.  The run is replayed in a sim of its own (Ghost) alongside the friend's, frame by
frame, so their ghost runs exactly as they ran: the sim is deterministic given its seed and its
inputs (phantom/seeding.py, SimCore.rng), and the inputs are a few hundred bytes where the
positions would be several thousand.  No server: the code goes on the clipboard, and from there
into WhatsApp or Discord.

Both play the whole kit maxed out (CHALLENGE_LOADOUT), with the scripted Phantom, one life, no score
upgrades: the same moves for both, so a challenge is the street and the runner, nothing bought.
"""

import base64
import struct
import zlib

import pygame

from phantom_chase.tuning import maxed_loadout

PREFIX = 'PHANTOM-'
FORMAT = 3                      # the code's own layout (3: the Reversal's key and the trap's blast, the whole kit)
CHALLENGE_LOADOUT = maxed_loadout()     # the game as it is: every move at its top, trap, hover, Reversal
NAME_MAX = 12
# The inputs a run reads, one bit each: jump, Holdback, dash, shoot, Breakthrough, the Reversal
KEYS = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f, pygame.K_b, pygame.K_q)


class ChallengeError(ValueError):
    """Pasted text that is not a challenge this game can play."""


class Held:
    """A frame's inputs as the sim reads them: indexable by key code."""
    __slots__ = ('mask',)

    def __init__(self, mask):
        self.mask = mask

    def __getitem__(self, code):
        try:
            return bool(self.mask >> KEYS.index(code) & 1)
        except ValueError:
            return False


def mask(keys):
    """A frame's held keys as bits (KEYS)."""
    return sum(1 << i for i, code in enumerate(KEYS) if keys[code])


class Challenge:
    """A run to beat: on the street *seed*, by *name*, who got *metres* and *score*."""

    def __init__(self, seed, name='', metres=0, score=0, inputs=(), version=''):
        self.seed = int(seed) & 0x7FFFFFFF
        self.name = (name or '')[:NAME_MAX]
        self.metres, self.score = int(metres), int(score)
        self.inputs = list(inputs)          # a mask (mask()) per step of the run
        self.version = version              # the game's, which the ghost needs to be exact


def _varint(n):
    out = bytearray()
    while True:
        byte, n = n & 0x7F, n >> 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _read_varint(data, i):
    n = shift = 0
    while True:
        byte = data[i]
        i += 1
        n |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return n, i


def encode(ch):
    """The code to paste: PHANTOM- and URL-safe base64 of the packed, compressed challenge."""
    name, version = ch.name.encode('utf-8')[:3 * NAME_MAX], ch.version.encode('ascii', 'replace')[:16]
    head = struct.pack('<BIIi', FORMAT, ch.seed, ch.metres, ch.score)
    body = bytearray(head + bytes([len(name)]) + name + bytes([len(version)]) + version)
    runs = []                               # (frames, mask): the same keys held for a while
    for m in ch.inputs:
        if runs and runs[-1][1] == m:
            runs[-1][0] += 1
        else:
            runs.append([1, m])
    body += _varint(len(runs))
    for frames, m in runs:
        body += _varint(frames) + bytes([m])
    packed = zlib.compress(bytes(body), 9)
    return PREFIX + base64.urlsafe_b64encode(packed).decode('ascii').rstrip('=')


def decode(text):
    """The Challenge in a pasted code, wherever it is in the text pasted; ChallengeError if none."""
    text = (text or '').strip()
    at = text.find(PREFIX)
    if at < 0:
        raise ChallengeError("that's not a challenge code")
    token = text[at + len(PREFIX):].split()[0] if text[at + len(PREFIX):].split() else ''
    try:
        data = zlib.decompress(base64.urlsafe_b64decode(token + '=' * (-len(token) % 4)))
        fmt, seed, metres, score = struct.unpack_from('<BIIi', data)
        if fmt != FORMAT:
            raise ChallengeError("that code is from another version of the game")
        i = struct.calcsize('<BIIi')
        name = data[i + 1:i + 1 + data[i]].decode('utf-8', 'replace')
        i += 1 + data[i]
        version = data[i + 1:i + 1 + data[i]].decode('ascii', 'replace')
        i += 1 + data[i]
        count, i = _read_varint(data, i)
        inputs = []
        for _ in range(count):
            frames, i = _read_varint(data, i)
            inputs += [data[i]] * frames
            i += 1
    except ChallengeError:
        raise
    except Exception as exc:  # noqa: BLE001 - any damage to a pasted code is the same answer
        raise ChallengeError("that code is damaged: copy all of it") from exc
    return Challenge(seed, name, metres, score, inputs, version)


class Ghost:
    """The challenger's run, played again in a sim of its own beside yours."""

    def __init__(self, ch, sim):
        """*sim*: a fresh SimCore with null devices, set up as a challenge's (Run.setup)."""
        self.sim = sim
        self.inputs = ch.inputs
        self.ended = False

    def advance_to(self, frame):
        """Step the ghost on to *frame*: where the run being raced has got to."""
        sim = self.sim
        while not self.ended and sim.frame < frame:
            if sim.frame >= len(self.inputs):
                self.ended = True
                break
            if sim.step(1 / 60, Held(self.inputs[sim.frame]))['died']:
                self.ended = True

    @property
    def player(self):
        return self.sim.player


def setup(sim, seed):
    """Make *sim* a challenge's: one life, every move maxed out, on the street *seed*.  Returns it reset."""
    sim.world_seed = seed
    sim.owned_abilities = dict(CHALLENGE_LOADOUT)
    sim.controller_factory = None
    sim.runs_played = None
    return sim.reset(seed=seed)


class Silent:
    """A device for the ghost's sim: whatever it is asked to play or show, nothing happens.
    The ghost is seen through its body, drawn by the game, and never heard."""

    def __getattr__(self, name):
        return _nothing


def _nothing(*args, **kwargs):
    return None


class Run:
    """A challenge being played: the street, the run raced (if one was pasted), the ghost of it,
    this run's inputs as they are played, and the answer once it is over."""

    def __init__(self, seed, against=None):
        self.seed = int(seed) & 0x7FFFFFFF
        self.against = against          # the Challenge being answered; None: a new street
        self.ghost = None
        self.log = []                   # a mask() per step of this run
        self.code = None                # this run as a code, once it is over
        self.copied = False             # ...and whether it reached the clipboard

    def race(self, sim_class, camera, version):
        """Build the ghost of the run being answered, if it was made on this version of the game:
        on another, the street and the distance still stand, but its inputs may not replay true."""
        self.log = []
        self.ghost = None
        ch = self.against
        if ch is not None and ch.inputs and ch.version == version:
            sim = sim_class(Silent(), Silent(), camera, dict(CHALLENGE_LOADOUT))
            self.ghost = Ghost(ch, setup(sim, ch.seed))

    def finish(self, name, metres, score, version):
        """The run is over: its code, to send back."""
        self.code = encode(Challenge(self.seed, name, metres, score, self.log, version))
        return self.code

    def won(self, metres):
        """Beat the run being answered (always, on a new street: there is nothing to beat)."""
        return self.against is None or metres > self.against.metres


def copy(text):
    """Put *text* on the clipboard.  True if it got there."""
    try:
        pygame.scrap.put_text(text)
        return True
    except Exception:  # noqa: BLE001 - no clipboard (headless, or an old SDL): the code is shown instead
        return False


def paste():
    """The clipboard's text, or '' if there is none or no clipboard."""
    try:
        return pygame.scrap.get_text() or ''
    except Exception:  # noqa: BLE001
        return ''
