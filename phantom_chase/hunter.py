"""Hunter mode: the learned, history-aware chaser, run with the standard library.

The network is small: 27 inputs, two layers of 128, one value per action.  It is
trained by ``tools/train_hunter.py`` (phantom/training/): a double DQN with n-step
returns, learning from the Rookie's rules as demonstrations as well as from reward,
against the scripted test players on the game as it is.  Its weights ship in
``hunter_policy.json`` and this module runs them with plain Python arithmetic, so
Hunter mode needs neither PyTorch nor numpy.  The weights are frozen: it learns
nothing from anyone's play, and every player meets the same Hunter.

Its inputs are the same ChaseObs the scripted chaser gets, scaled as in training,
plus three numbers about the player's recent past: frames since they last jumped,
dashed and shot, over a half-second window.  tests/test_hunter_training.py checks
that training sees exactly what this module computes.
"""

import base64
import json
from array import array
from collections import deque
from functools import lru_cache
from operator import mul
from pathlib import Path

POLICY_FILE = Path(__file__).with_name("hunter_policy.json")

# (name, extractor, scale), in training order.  The divisor brings a game unit
# into roughly [-1, 1]; values are then clipped to +-CLIP.
CONTINUOUS = (
    ("dx",                 lambda o: o.dx,                        600.0),
    ("dy",                 lambda o: o.dy,                        200.0),
    ("enemy_vx",           lambda o: o.enemy_vx,                   10.0),
    ("enemy_vy",           lambda o: o.enemy_vy,                   15.0),
    ("player_vx",          lambda o: o.player_vx,                  10.0),
    ("player_vy",          lambda o: o.player_vy,                  15.0),
    ("relative_vx",        lambda o: o.player_vx - o.enemy_vx,     10.0),
    ("closure",            lambda o: o.closure,                     1.0),
    ("player_speed",       lambda o: o.player_speed,                3.5),
    ("barrier_distance",   lambda o: o.barrier_distance,          600.0),
    ("ability_cooldown",   lambda o: o.ability_cooldown,          300.0),
    ("stunned",            lambda o: o.stunned,                    90.0),
    ("grace",              lambda o: o.grace,                       1.0),
    ("player_health_frac", lambda o: o.player_health_frac,          1.0),
)
FLAGS = (
    ("ground_ahead",       lambda o: o.ground_ahead),
    ("ground_ahead_near",  lambda o: o.ground_ahead_near),
    ("ground_ahead_far",   lambda o: o.ground_ahead_far),
    ("barrier_ahead",      lambda o: o.barrier_ahead),
    ("on_ground",          lambda o: o.on_ground),
    ("ability_ready",      lambda o: o.ability_ready),
    ("ability_active",     lambda o: o.ability_active),
    ("player_shielded",    lambda o: o.player_shielded),
    ("player_invincible",  lambda o: o.player_invincible),
    ("player_dashing",     lambda o: o.player_dashing),
)
FEATURE_NAMES = tuple(n for n, *_ in CONTINUOUS) + tuple(n for n, _ in FLAGS)
CLIP = 3.0

# The player's recent past, as the chaser was trained to read it.
EVENTS = ("jump", "dash", "shoot")
WINDOW = 30                     # frames
# A jump used to be inferred from the velocity: below -5 and at least 1 lower than the
# frame before.  That misses a jump cancelled inside the same frame -- taken under a
# ledge, where the head hits it and the velocity is back to zero before anything looks
# -- and counts a launch pad, which the player did not jump.  The player counts its own
# jumps now, the way a dash has always been read from its timer rather than guessed at.


def body_state(player):
    return (float(player.vy), int(player.dash_timer), int(player.fireball_cooldown),
            int(player.jump_count))


def detect_events(before, after):
    """(jumped, dashed, shot) for one frame, from body state either side of it."""
    _, dash0, cooldown0, jumps0 = before
    _, dash1, cooldown1, jumps1 = after
    return (jumps1 > jumps0,
            dash0 == 0 and dash1 > 0,
            cooldown0 == 0 and cooldown1 > 0)


def encode(obs):
    """A ChaseObs as the network's base inputs."""
    out = []
    for _, get, scale in CONTINUOUS:
        v = get(obs) / scale
        out.append(min(CLIP, max(-CLIP, v)))
    for _, get in FLAGS:
        out.append(1.0 if get(obs) else 0.0)
    return out


class Network:
    """Linear, ReLU, Linear, ReLU, Linear: rows of float weights, one dot product each."""

    def __init__(self, doc):
        self.layers = []
        for layer in doc["layers"]:
            w = array("f")
            w.frombytes(base64.b64decode(layer["weight"]))
            b = array("f")
            b.frombytes(base64.b64decode(layer["bias"]))
            cols = layer["cols"]
            rows = tuple(tuple(w[r * cols:(r + 1) * cols]) for r in range(layer["rows"]))
            self.layers.append((rows, tuple(b)))
        self.action_names = tuple(doc["action_names"])
        self.feature_names = tuple(doc["feature_names"])
        self.context_names = tuple(doc["context_names"])

    def q_values(self, x):
        last = len(self.layers) - 1
        for i, (rows, bias) in enumerate(self.layers):
            x = [sum(map(mul, row, x)) + b for row, b in zip(rows, bias)]
            if i < last:
                x = [v if v > 0.0 else 0.0 for v in x]    # noqa: FURB136 - max() is slower here
        return x


@lru_cache(maxsize=1)
def load_network(path=POLICY_FILE):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    net = Network(doc)
    if net.feature_names != FEATURE_NAMES:
        raise ValueError(f"{path}: trained on features {net.feature_names}, "
                         f"this build encodes {FEATURE_NAMES}")
    if net.context_names != tuple(f"since_{e}" for e in EVENTS):
        raise ValueError(f"{path}: expects context {net.context_names}")
    return net


class History:
    """Frames since the player last jumped, dashed and shot, over the last WINDOW frames."""

    def __init__(self):
        self.rows = deque(maxlen=WINDOW)

    def reset(self):
        self.rows.clear()

    def add(self, events):
        self.rows.append(events)

    def values(self):
        since = [float(WINDOW)] * len(EVENTS)
        found = [False] * len(EVENTS)
        for back, row in enumerate(reversed(self.rows)):
            for j, happened in enumerate(row):
                if happened and not found[j]:
                    since[j] = float(back)
                    found[j] = True
            if all(found):
                break
        return [s / WINDOW for s in since]


class HunterController:
    """Drives the Phantom with the learned policy.  Frozen and greedy, as it was scored.

    The simulation calls :meth:`watch` once a frame with the player's body state
    either side of it, which is how the chaser keeps its history.
    """

    is_hunter = True      # the simulation applies Hunter mode's tuning to its Phantom

    def __init__(self, actions, network=None):
        self.net = network or load_network()
        if tuple(actions) != self.net.action_names:
            raise ValueError(f"policy acts with {self.net.action_names}, the game with {tuple(actions)}")
        self.history = History()
        self.last_q = None

    def reset(self):
        self.history.reset()
        self.last_q = None

    def watch(self, before, after):
        self.history.add(detect_events(before, after))

    def act(self, obs):
        q = self.net.q_values(encode(obs) + self.history.values())
        self.last_q = q
        best = 0
        for i in range(1, len(q)):
            if q[i] > q[best]:
                best = i
        return best
