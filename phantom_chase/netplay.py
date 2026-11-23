"""Rollback netcode: every machine in a room steps the same run (multiplayer design, 11 November).

Each machine runs the whole sim, from the room's seed, on everyone's inputs.  Only inputs cross the
network: six bits a player a frame.  A machine's own input is used INPUT_DELAY frames after it is
pressed, which hides a little of the trip; for anyone else's that has not arrived yet it guesses
(the last input they were known to hold) and steps on.  When the real input arrives and differs
from the guess, it goes back to the frame it guessed wrong (SimCore.restore), steps every frame
since again with what was really pressed, its sounds and sparks muted (they were heard the first
time: phantom_chase/fx.py), and carries on.  A machine more than MAX_ROLLBACK frames ahead of
what it knows of someone waits for them.  Every HASH_EVERY frames that everyone's inputs are in
for, the machines compare a digest of where everything is: a difference is a desync, reported.

The network is a Link: send(seat, bytes) and poll() -> [(seat, bytes)].  LoopHub's are in memory,
with whatever lag, jitter and loss a test asks for; UdpLink's go over UDP.
"""

import random
import socket
import struct
import zlib
from collections import deque

import pygame

from phantom_chase import fx

INPUT_DELAY = 2             # frames between a press and the frame it is played on
MAX_ROLLBACK = 8            # frames a machine may run ahead of what it knows of the others
HASH_EVERY = 60             # frames between digests of the confirmed run
SEND_MAX = 64               # inputs in one message at most (the unacknowledged ones, resent)
# Keeping in step.  Each machine sees the other's frame as it was when it wrote, so both see the
# other behind by the trip; half the difference between the two views is how far ahead this one
# really is.  Ahead by SYNC_AHEAD frames or more (on the average of the last SYNC_WINDOW ticks),
# it waits a tick, at most one in SYNC_SPACING, until they are level.  Without it, a machine that
# dropped frames (a hitch, a slower laptop) was never caught back up: the other ran on at the
# rollback limit, going back ~7.5 frames every frame and freezing whenever it passed it.
SYNC_AHEAD = 2.0
SYNC_WINDOW = 8
SYNC_SPACING = 2

# A player's input, one bit each: jump, Holdback, dash, shoot, Breakthrough (the Phantom's call),
# super (the Phantom's trick)
KEYS = (pygame.K_SPACE, pygame.K_LEFT, pygame.K_LSHIFT, pygame.K_f, pygame.K_b, pygame.K_q,
        pygame.K_j, pygame.K_l, pygame.K_i, pygame.K_k)     # ...and the Phantom's Eye: left, right, up, down
WIDE = 2                    # bytes a frame's input takes on the wire (ten bits)

INPUTS, DIGEST = 1, 2
HELLO, WELCOME, START = 10, 11, 12      # the lobby's (NetLobby)
CHAT = 20                               # a quick-chat phrase: (kind, seat, phrase, its number)
PHRASES = ("NICE!", "GG", "RUN!", "OOPS!", "SO CLOSE!", "COME ON!")     # all there is to say: no typing
_INPUTS = struct.Struct('<BBBIIIBb')    # kind, epoch, seat, first frame, ack, sender's frame, count, its gap
_DIGEST = struct.Struct('<BBBII')       # kind, epoch, seat, frame, digest


def mask(keys):
    """A frame's held keys as bits (KEYS)."""
    return sum(1 << i for i, code in enumerate(KEYS) if keys[code])


class Held:
    """A frame's input as the sim reads it: indexable by key code."""
    __slots__ = ('mask',)

    def __init__(self, bits):
        self.mask = bits

    def __getitem__(self, code):
        try:
            return bool(self.mask >> KEYS.index(code) & 1)
        except ValueError:
            return False


def digest(sim):
    """Where everything is, as one number: the same on every machine that stepped the same run."""
    rows = [sim.frame, zlib.crc32(repr(sim.rng.getstate()).encode())]
    for seat in sim.seats:
        p = seat.player
        rows.append((seat.out, seat.snared) if p is None else
                    (p.world_x, p.y, p.vx, p.vy, p.health, p.coins, seat.out, seat.snared))
    e = sim.enemy
    if e is not None:
        rows.append((e.world_x, e.y, e.vx, e.vy, e.stunned, e.stun_count, e.dread, tuple(e.eye), len(e.haunts)))
    return zlib.crc32(repr(rows).encode())


class Session:
    """One machine's side of a room: *seats* players, of whom this machine plays *local* -- or,
    with *local* None, watches as *me* (a watcher's number, past the seats').  *watchers*: the
    numbers of those watching, whom a player's inputs go to as well.

    A watcher guesses nothing: it steps a frame once every player's input for it is in, so it is a
    little behind the players and never goes back.  The players never wait for a watcher."""

    CATCH_UP = 4                    # frames a watcher may step in one tick, to keep up

    def __init__(self, sim, seats, local, link, delay=INPUT_DELAY, max_rollback=MAX_ROLLBACK, dt=1 / 60,
                 epoch=0, watchers=(), me=None):
        self.sim, self.seats, self.local, self.link = sim, seats, local, link
        self.me = local if local is not None else me        # who this machine is, on the network
        self.watchers = [w for w in watchers if w != self.me]
        self.epoch = epoch & 0xFF                   # the round: a message from another is not this one's
        self.delay, self.max_rollback, self.dt = delay, max_rollback, dt
        self.frame = 0                              # the next frame this machine steps
        # The first *delay* frames are no one's: nothing was pressed before the run began
        self.inputs = [{f: 0 for f in range(delay)} for _ in range(seats)]
        self.confirmed = [delay - 1] * seats        # every input up to here is known, per seat
        everyone = list(range(seats)) + list(watchers) + ([me] if me is not None else [])
        self.acked = {i: delay - 1 for i in everyone}       # ...and each has had ours up to here
        self.their_frame = {i: 0 for i in everyone}         # the frame each was on when it last wrote
        self.used = {}                              # frame -> the inputs it was stepped on
        self.saves = {}                             # frame -> the run as it was before it
        self.digests = {}                           # frame -> our digest of the run after it
        self.theirs = {}                            # (seat, frame) -> their digest
        self.sent_digests = set()
        self.wrong_from = None                      # the first frame stepped on a wrong guess
        self.rollbacks = self.rolled = self.stalls = 0
        self.desync = None                          # (seat, frame) where a digest disagreed
        self.their_gap = {i: 0 for i in everyone}           # how far behind each sees us, as it last said
        self.gap_seen = {i: 0 for i in everyone}            # ...and we them: our frame less theirs as it lands
        self.ahead = {s: deque(maxlen=SYNC_WINDOW) for s in range(seats) if s != local}
        self.waits, self._since_wait = 0, SYNC_SPACING      # ticks waited to let the others catch up
        self.extra = []                             # (seat, bytes) that are not the run's: quick-chat

    @property
    def remotes(self):
        """The other players."""
        return [s for s in range(self.seats) if s != self.local]

    @property
    def watching(self):
        return self.local is None

    # ---- inputs ------------------------------------------------------------------------
    def press(self, bits):
        """This machine's player's input for this frame, played INPUT_DELAY frames on."""
        f = self.frame + self.delay
        self.inputs[self.local][f] = bits
        self.confirmed[self.local] = f

    def _guess(self, seat, f):
        known = self.inputs[seat]
        return known[f] if f <= self.confirmed[seat] else known[self.confirmed[seat]]

    def _take(self, seat, first, bits):
        """Inputs from *seat* from frame *first*: kept in order; a frame stepped on a guess that
        they contradict is marked to be stepped again."""
        if not 0 <= seat < self.seats:
            return                                  # a watcher's: it plays nothing
        for i, b in enumerate(bits):
            f = first + i
            if f != self.confirmed[seat] + 1:
                continue                            # had it already, or a gap: it is resent
            self.inputs[seat][f] = b
            self.confirmed[seat] = f
            used = self.used.get(f)
            if used is not None and used[seat] != b and (self.wrong_from is None or f < self.wrong_from):
                self.wrong_from = f

    # ---- the network -------------------------------------------------------------------
    def receive(self):
        for seat, data in self.link.poll():
            kind = data[0]
            if kind not in (INPUTS, DIGEST):
                self.extra.append((seat, data))
                continue
            if len(data) < 2 or data[1] != self.epoch:
                continue
            if kind == INPUTS:
                _, _, who, first, ack, their_frame, count, gap = _INPUTS.unpack_from(data)
                raw = data[_INPUTS.size:_INPUTS.size + count * WIDE]
                self._take(who, first, [int.from_bytes(raw[k:k + WIDE], 'little')
                                        for k in range(0, len(raw) - WIDE + 1, WIDE)])
                if who in self.acked:
                    self.acked[who] = max(self.acked[who], ack)
                    if their_frame >= self.their_frame[who]:
                        # measured as it lands, so both ends count the trip and nothing else
                        self.their_frame[who], self.their_gap[who] = their_frame, gap
                        self.gap_seen[who] = self.frame - their_frame
            elif kind == DIGEST:
                _, _, who, f, d = _DIGEST.unpack(data)
                self.theirs[(who, f)] = d
        self._compare()

    def send(self):
        if self.watching:                           # nothing to send but what has come in
            for seat in range(self.seats):
                self.link.send(seat, _INPUTS.pack(INPUTS, self.epoch, self.me, 0, self.confirmed[seat],
                                                  self.frame, 0, 0))
            return
        mine = self.inputs[self.local]
        for seat in self.remotes + self.watchers:
            first = self.acked[seat] + 1
            last = min(self.confirmed[self.local], first + SEND_MAX - 1)
            frames = range(first, last + 1)
            bits = b''.join(mine[f].to_bytes(WIDE, 'little') for f in frames)
            ack = self.confirmed[seat] if seat < self.seats else 0
            gap = max(-127, min(127, self.gap_seen[seat])) if seat < self.seats else 0
            self.link.send(seat, _INPUTS.pack(INPUTS, self.epoch, self.local, first, ack,
                                              self.frame, len(frames), gap) + bits)

    # ---- stepping ----------------------------------------------------------------------
    def _step(self, f, live):
        if not self.watching:                       # a watcher never goes back
            self.saves[f] = self.sim.snapshot()
        used = tuple(self._guess(s, f) for s in range(self.seats))
        self.used[f] = used
        self.sim.fx_mode = fx.LIVE if live else fx.MUTE
        try:
            events = self.sim.step(self.dt, [Held(b) for b in used])
        finally:
            self.sim.fx_mode = fx.LIVE
        if f % HASH_EVERY == 0:
            self.digests[f] = digest(self.sim)
        return events

    def _roll_back(self):
        g, self.wrong_from = self.wrong_from, None
        if g is None or g >= self.frame:
            return
        self.sim.restore(self.saves[g])
        for f in range(g, self.frame):
            self._step(f, live=False)
        self.rollbacks += 1
        self.rolled += self.frame - g

    def settled(self):
        """The last frame every input of is known: what has been stepped on it is final."""
        return min(min(self.confirmed), self.frame - 1)

    def tick(self):
        """One frame of real time: take in what came, put right what was guessed wrong, and step
        on unless too far ahead of someone.  The new frame's events, or None if it waited."""
        self.receive()
        if self.watching:
            return self._watch()
        self._roll_back()
        if self._should_wait():
            self.waits += 1
            self.send()
            return None
        if self.remotes and self.frame - min(self.confirmed[s] for s in self.remotes) > self.max_rollback:
            self.stalls += 1
            self.send()
            return None
        events = self._step(self.frame, live=True)
        self.frame += 1
        self.send()
        self._share_digests()
        self._forget()
        return events

    def ahead_by(self, seat):
        """How many frames this machine is ahead of *seat*, as seen on both ends (SYNC_AHEAD)."""
        return (self.gap_seen[seat] - self.their_gap[seat]) / 2

    def _should_wait(self):
        """Ahead of someone, on the recent average: wait this tick (one in SYNC_SPACING at most)."""
        for seat, seen in self.ahead.items():
            seen.append(self.ahead_by(seat))
        self._since_wait += 1
        if self._since_wait < SYNC_SPACING:
            return False
        if any(len(seen) == SYNC_WINDOW and sum(seen) / SYNC_WINDOW >= SYNC_AHEAD for seen in self.ahead.values()):
            self._since_wait = 0
            return True
        return False

    def _watch(self):
        """A watcher's tick: every frame whose inputs are all in, a few at most; None if none was."""
        events = None
        for _ in range(self.CATCH_UP):
            if self.frame > min(self.confirmed):
                break
            events = self._step(self.frame, live=True)
            self.frame += 1
        self.send()
        self._share_digests()
        self._forget()
        return events

    # ---- agreeing ----------------------------------------------------------------------
    def _share_digests(self):
        done = self.settled()
        for f, d in self.digests.items():
            if f <= done and f not in self.sent_digests:
                self.sent_digests.add(f)
                for seat in self.remotes:
                    self.link.send(seat, _DIGEST.pack(DIGEST, self.epoch, self.me, f, d))
        self._compare()

    def _compare(self):
        done = self.settled()
        for (seat, f), d in list(self.theirs.items()):
            if f <= done and f in self.digests:
                if self.digests[f] != d and self.desync is None:
                    self.desync = (seat, f)
                del self.theirs[(seat, f)]

    def _forget(self):
        """Drop what no rollback can reach: everything before the first frame not yet settled."""
        keep = self.settled()
        for table in (self.saves, self.used):
            for f in [f for f in table if f < keep]:
                del table[f]
        for seat in range(self.seats):
            known = self.inputs[seat]
            # ours are kept until everyone, watchers too, has had them: they are resent until then
            upto = (min([keep - 1] + [self.acked[s] + 1 for s in self.remotes + self.watchers])
                    if seat == self.local else keep - 1)
            for f in [f for f in known if f < upto]:
                del known[f]
        for f in [f for f in self.digests if f < keep - 10 * HASH_EVERY]:
            del self.digests[f]


# ---- links ----------------------------------------------------------------------------------

class LoopHub:
    """An in-memory network between seats, for tests: each message takes *lag* ticks (plus up to
    *jitter* more), and a *loss* share of them never arrive."""

    def __init__(self, lag=0, jitter=0, loss=0.0, seed=0):
        self.lag, self.jitter, self.loss = lag, jitter, loss
        self.rng = random.Random(seed)
        self.now = 0
        self.queues = {}
        self.cut = set()                # seats whose messages are lost, both ways, while cut

    def link(self, seat):
        self.queues[seat] = []
        return _LoopLink(self, seat)

    def tick(self):
        self.now += 1

    def _send(self, src, dst, data):
        if src in self.cut or dst in self.cut or self.rng.random() < self.loss:
            return
        due = self.now + self.lag + (self.rng.randint(0, self.jitter) if self.jitter else 0)
        self.queues[dst].append((due, src, bytes(data)))

    def _poll(self, seat):
        q = self.queues[seat]
        ready = [m for m in q if m[0] <= self.now]
        self.queues[seat] = [m for m in q if m[0] > self.now]
        ready.sort(key=lambda m: m[0])
        return [(src, data) for _, src, data in ready]


class _LoopLink:
    def __init__(self, hub, seat):
        self.hub, self.seat = hub, seat

    def send(self, seat, data):
        self.hub._send(self.seat, seat, data)

    def poll(self):
        return self.hub._poll(self.seat)


class UdpLink:
    """Messages over UDP, to and from each seat's address.  Nothing waits: a socket that would
    block has nothing to say yet."""

    def __init__(self, port=0, peers=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('0.0.0.0', port))
        self.sock.setblocking(False)
        self.peers = dict(peers or {})          # seat -> (host, port)
        self.strangers = deque(maxlen=64)       # (address, bytes) from no one in peers: the lobby's

    @property
    def port(self):
        return self.sock.getsockname()[1]

    def send(self, seat, data):
        address = self.peers.get(seat)
        if address is not None:
            try:
                self.sock.sendto(data, address)
            except OSError:
                pass                            # unreachable for now: inputs are resent

    def poll(self):
        seats = {address: seat for seat, address in self.peers.items()}
        out = []
        for address, data in self.poll_raw():
            if address in seats:
                out.append((seats[address], data))
            else:
                self.strangers.append((address, data))     # someone new, asking to come in
        return out

    def poll_raw(self):
        """Every message waiting, as (address, bytes), from anyone."""
        out = []
        while True:
            try:
                data, address = self.sock.recvfrom(2048)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break                           # Windows reports a closed port here: ignore it
            if data:
                out.append((address, data))
        return out

    def send_to(self, address, data):
        try:
            self.sock.sendto(data, address)
        except OSError:
            pass

    def close(self):
        self.sock.close()


# ---- the lobby: who is in the room, and the go ------------------------------------------------

PORT = 7477
MAX_SEATS = 4
MAX_WATCHERS = 4                # watchers are numbered after the seats: 4, 5, 6, 7


class NetLobby:
    """Getting a room together over UDP.  The host listens; each joiner says HELLO until the host
    WELCOMEs it with its seat; the host's START gives everyone the seed and every seat's address
    as the host saw it, and each machine's Link is pointed at them.  Over a LAN that is all it
    takes; over the internet the host's port has to be open (EOS's relay will see to that)."""

    HELLO_EVERY = 15                # ticks between a joiner's HELLOs, until it is welcomed

    def __init__(self, link, host=None, watch=False, name=''):
        self.link = link
        self.name = (name or '')[:12]
        self.names = {0: self.name} if host is None else {}     # seat -> the name its player gave
        self.host = host                # the host's address; None on the host itself
        self.watch = watch              # a joiner who asked only to watch
        self.seat = 0 if host is None else None
        self.roster = {0: None}         # seat -> address, on the host (its own is None)
        self.watching = {}              # watcher's number -> address (MAX_SEATS on)
        self.watch_from = {}            # ...and the round it watches from: the next, if it came late
        self.seed = None                # set by START: the match is on
        self.seats = None
        self.phantoms = 1               # ...and how many Phantoms (2: 2v2)
        self.teammates = False          # ...and whether the runners are teammates (no snaring)
        self.round, self.points = 0, []     # where the match was when START was last sent (for watchers)
        self._since = 0

    @classmethod
    def hosting(cls, port=PORT, name=''):
        return cls(UdpLink(port), name=name)

    @classmethod
    def joining(cls, host, port=PORT, watch=False, name=''):
        return cls(UdpLink(0), (socket.gethostbyname(host), port), watch, name)

    @property
    def watchers(self):
        return sorted(self.watching)

    @property
    def is_watcher(self):
        return self.seat is not None and self.seat >= MAX_SEATS

    @property
    def started(self):
        return self.seed is not None

    def players(self):
        return len(self.roster) if self.seats is None else self.seats

    def poll(self, routed=()):
        """Take in what came; a joiner says HELLO now and then until it is welcomed.  Once the
        match is on, the room's Session reads the socket: what it sets aside for the lobby comes
        here as *routed* ((seat, bytes) from the Session's extra) and the link's strangers."""
        if self.started:
            messages = list(self.link.strangers)
            self.link.strangers.clear()
            messages += [(self.host if seat == 0 and self.host is not None else None, data)
                         for seat, data in routed if data and data[0] in (HELLO, WELCOME, START)]
        else:
            messages = self.link.poll_raw()
        for address, data in messages:
            if address is None:
                continue
            kind = data[0]
            if self.host is None and kind == HELLO:
                wants_to_watch = len(data) > 1 and data[1] == 1
                known = address in self.roster.values() or address in self.watching.values()
                if not known:
                    if not wants_to_watch and len(self.roster) < MAX_SEATS and not self.started:
                        self.roster[len(self.roster)] = address
                    elif len(self.watching) < MAX_WATCHERS:          # full, begun, or asked to: watch
                        number = MAX_SEATS + len(self.watching)
                        self.watching[number] = address
                        self.watch_from[number] = self.round + 1 if self.started else 0
                        if self.started:                             # everyone learns of them
                            self.link.peers[MAX_SEATS + len(self.watching) - 1] = address
                            self._announce()
                seat = next((s for s, a in list(self.roster.items()) + list(self.watching.items())
                             if a == address), None)
                if seat is not None and len(data) > 2:
                    name = data[2:2 + 36].decode('utf-8', 'replace')[:12]
                    if self.names.get(seat) != name:
                        self.names[seat] = name
                        if self.started:
                            self._announce()
                if seat is not None:
                    self.link.send_to(address, struct.pack('<BB', WELCOME, seat))
                    if self.started:
                        self.link.send_to(address, self._start_message())
            elif self.host is not None and address == self.host and kind == WELCOME:
                self.seat = data[1]
            elif self.host is not None and address == self.host and kind == START:
                self._start_from(data)                  # again, later: a watcher has come
        if self.host is not None and (not self.started or self.seat is None):
            self._since -= 1
            if self._since <= 0:
                self.link.send_to(self.host, bytes([HELLO, 1 if self.watch else 0]) + self.name.encode('utf-8')[:36])
                self._since = self.HELLO_EVERY
        return self

    def note_round(self, round_, points):
        """The host, as each round begins: where the match is, for a watcher who comes in now --
        and for one whose first round this is, the score it starts from."""
        self.round, self.points = round_, list(points)
        if any(first == round_ for first in self.watch_from.values()):
            self._announce()

    def start(self, seed, phantoms=1, teammates=False):
        """The host: everyone who is in, in; the match begins.  START is sent again to anyone who
        says HELLO after it (theirs crossed it), so a dropped one costs a moment, not the match."""
        self.seed, self.seats, self.phantoms = seed & 0xFFFFFFFF, len(self.roster), phantoms
        self.teammates = bool(teammates)
        self.points = [0] * self.seats
        self.link.peers = {s: a for s, a in list(self.roster.items()) + list(self.watching.items())
                           if a is not None}
        self._announce()

    def _announce(self):
        message = self._start_message()
        for address in list(self.roster.values()) + list(self.watching.values()):
            if address is not None:
                self.link.send_to(address, message)

    def _start_message(self):
        out = bytearray(struct.pack('<BIB', START, self.seed, self.seats))
        for seat in range(self.seats):
            address = self.roster[seat]
            ip, port = ('0.0.0.0', self.link.port) if address is None else address
            out += socket.inet_aton(ip) + struct.pack('<H', port)
        out.append(self.phantoms | (0x80 if self.teammates else 0))
        out += bytes([self.round & 0xFF, len(self.watching)])
        for number, (ip, port) in sorted(self.watching.items()):
            out += bytes([number, self.watch_from.get(number, 0) & 0xFF]) + socket.inet_aton(ip) + struct.pack('<H', port)
        out += bytes(min(255, p) for p in (self.points or [0] * self.seats))
        for seat in range(self.seats):
            name = self.names.get(seat, '').encode('utf-8')[:36]
            out += bytes([len(name)]) + name
        return bytes(out)

    def _start_from(self, data):
        _, seed, seats = struct.unpack_from('<BIB', data)
        peers = {}
        for seat in range(seats):
            at = 6 + seat * 6
            ip = socket.inet_ntoa(data[at:at + 4])
            port = struct.unpack_from('<H', data, at + 4)[0]
            if seat == 0:
                peers[0] = self.host                    # the host, where we have been reaching it
            elif seat != self.seat:
                peers[seat] = (ip, port)
        self.seed, self.seats = seed, seats
        at = 6 + seats * 6
        settings = data[at] if len(data) > at else 1
        self.phantoms, self.teammates = settings & 0x7F, bool(settings & 0x80)
        watching = {}
        if len(data) > at + 2:
            self.round, count = data[at + 1], data[at + 2]
            at += 3
            for _ in range(count):
                number, start_round = data[at], data[at + 1]
                ip = socket.inet_ntoa(data[at + 2:at + 6])
                port = struct.unpack_from('<H', data, at + 6)[0]
                watching[number] = (ip, port)
                self.watch_from[number] = start_round
                at += 8
            self.points = list(data[at:at + seats])
            at += seats
            names = {}
            for seat in range(seats):
                if at >= len(data):
                    break
                size = data[at]
                names[seat] = data[at + 1:at + 1 + size].decode('utf-8', 'replace')
                at += 1 + size
            self.names = names
        self.watching = watching
        for number, address in watching.items():
            if number != self.seat:
                peers[number] = address
        self.link.peers = peers


class Chat:
    """Quick-chat between the machines of a room: set phrases only (PHRASES), each sent a few
    times since UDP may drop one, and shown once however many copies arrive."""

    COPIES = 3
    EVERY_S = 1.0                   # a player says something at most this often
    SHOWN_S = 2.5                   # ...and it is shown this long

    def __init__(self, seat):
        self.seat = seat
        self.count = 0
        self.seen = set()           # (seat, number) already shown
        self.said = {}              # seat -> (phrase, the time it was said)
        self.last = -99.0

    def say(self, link, seats, phrase, now):
        """Send phrase number *phrase* to every other seat; False if it is too soon."""
        if now - self.last < self.EVERY_S or not 0 <= phrase < len(PHRASES):
            return False
        self.last = now
        self.count = (self.count + 1) % 65536
        message = struct.pack('<BBBH', CHAT, self.seat, phrase, self.count)
        for _ in range(self.COPIES):
            for seat in seats:
                if seat != self.seat:
                    link.send(seat, message)
        self.said[self.seat] = (PHRASES[phrase], now)
        return True

    def take(self, messages, now):
        """Show what came: messages are (seat, bytes) from Session.extra."""
        for _, data in messages:
            if data[0] != CHAT or len(data) < 5:
                continue
            _, seat, phrase, number = struct.unpack_from('<BBBH', data)
            if (seat, number) in self.seen or phrase >= len(PHRASES):
                continue
            self.seen.add((seat, number))
            self.said[seat] = (PHRASES[phrase], now)

    def showing(self, seat, now):
        """What *seat* is saying right now, or None."""
        said = self.said.get(seat)
        return said[0] if said and now - said[1] < self.SHOWN_S else None


# ---- room codes ----------------------------------------------------------------------------
# A room's code is where its host is: its address and port, ten letters and digits.  Read
# aloud or typed, a code has no O, I, L or U to confuse (Crockford's base 32), and reading one
# back takes them as the 0, 1, 1 and V they look like.  Once rooms go through EOS, a code will
# name an EOS lobby instead; what a player does with it stays the same.

_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
_LOOKS_LIKE = {'O': '0', 'I': '1', 'L': '1', 'U': 'V'}
CODE_PREFIX = 'PC-'


def room_code(ip, port):
    """The code for a room hosted at *ip*:*port*: PC-XXXXX-XXXXX."""
    n = int.from_bytes(socket.inet_aton(ip) + struct.pack('>H', port), 'big')
    letters = ''.join(_ALPHABET[(n >> (5 * i)) & 31] for i in reversed(range(10)))
    return f"{CODE_PREFIX}{letters[:5]}-{letters[5:]}"


def parse_room_code(text):
    """(ip, port) from a room code, wherever it is in *text*, however it was typed (any case,
    dashes or spaces or none, an O for a 0); ValueError if there is none."""
    import re
    flat = ''.join(_LOOKS_LIKE.get(ch, ch) for ch in re.sub(r'[\s_-]', '', (text or '').upper()))
    found = re.search(r'PC([%s]{10})' % _ALPHABET, flat)
    letters = found.group(1) if found else (flat if len(flat) == 10 and all(c in _ALPHABET for c in flat) else '')
    if len(letters) != 10:
        raise ValueError("that's not a room code")
    n = 0
    for ch in letters:
        n = n * 32 + _ALPHABET.index(ch)
    if n >> 48:
        raise ValueError("that's not a room code")
    raw = n.to_bytes(6, 'big')
    return socket.inet_ntoa(raw[:4]), struct.unpack('>H', raw[4:])[0]
