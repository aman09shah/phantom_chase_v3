"""Episodes for training the Hunter: the real game, a scripted player, a chaser that learns.

The chaser is the shipped :class:`~phantom_chase.hunter.HunterController` with its
choice swapped out, so the inputs a network is trained on are, by construction, the
inputs the game gives it: the same encoding, the same half-second of the player's
past, read at the same moments.

What it is rewarded for (per decision, every ``ACTION_REPEAT`` frames):

- ``CATCH_REWARD`` for each catch, ``SHOT_REWARD`` for a fireball that lands;
- ``DEATH_REWARD`` when the run ends, more if it was the Phantom that ended it;
- a shaped term, ``gamma * phi(next) - phi(now)`` with ``phi = -gap / GAP_SCALE``,
  which pays for closing on the runner without changing what the best policy is;
- ``pressure(gap)`` at every decision: a little for being close, all the time.  Paid
  almost only for catches -- one every twelve seconds or so -- it learned the Rookie's
  level and stopped there: too rare a signal to learn what keeps a runner pinned.

Every decision is also labelled with what the Rookie's rules would have done there,
which the learner uses as a demonstration (:mod:`phantom.training.dqn`).
"""

import random
from dataclasses import dataclass

import numpy as np

from phantom.headless import game
from phantom.players.archetypes import FAMILIES, make_player
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase.hunter import EVENTS, FEATURE_NAMES, History, HunterController, encode

FPS = 60
INPUTS = len(FEATURE_NAMES) + len(EVENTS)
ACTIONS = game.ChaserEnemy.ACTIONS

CATCH_REWARD = 1.0
SHOT_REWARD = 0.3
DEATH_REWARD = 1.0              # the run ended, whatever ended it: it was pressed into it
PHANTOM_DEATH_REWARD = 3.0      # ...and this when the Phantom did it
GAP_SCALE = 300.0
GAP_CAP = 900.0
EPISODE_SECONDS = 120.0

# Players a policy is trained on, and the ones it is scored on: never the same people.
TRAIN_PLAYERS = range(1000, 100_000)
EVAL_PLAYERS = range(0, 8)          # tools/sim_careers.py plays these


CROSS_PENALTY = 0.3             # running past the runner, not thrown there: the swirl
PRESSURE_REWARD = 0.01          # a decision on top of the runner...
PRESSURE_GAP = 300.0            # ...falling to nothing this far back


def pressure(gap):
    return PRESSURE_REWARD * max(0.0, 1.0 - abs(gap) / PRESSURE_GAP)


def potential(gap):
    return -min(abs(gap), GAP_CAP) / GAP_SCALE


class LearningHunter(HunterController):
    """The shipped Hunter, choosing with *choose(x, obs)* instead of its frozen network."""

    def __init__(self, choose, on_decision=None):
        # No network: the inputs are built exactly as HunterController.act builds them.
        self.net = None
        self.history = History()
        self.last_q = None
        self.choose = choose
        self.on_decision = on_decision

    def inputs(self, obs):
        return encode(obs) + self.history.values()

    def act(self, obs):
        x = self.inputs(obs)
        a = self.choose(x, obs)
        if self.on_decision is not None:
            self.on_decision(x, a, obs, getattr(self.choose, 'last_scripted', -1))
        return a


def random_loadout(rng):
    """What a player might own: some of the moves, some armour."""
    owned = {m: 1 for m in ("shoot", "dash", "double_jump") if rng.random() < 0.6}
    level = rng.choice((0, 0, 1, 2, 3))
    if level:
        owned["armor_level"] = level
    return owned


@dataclass
class Segment:
    x: list
    a: int
    gap: float
    teacher: int = -1             # the Rookie's action here
    r: float = 0.0


class Episode:
    """One run: a player, the world, and the decisions made in it, as n-step transitions."""

    def __init__(self, rng, choose, n_step, gamma, family=None, player=None, owned=None, seed=None,
                 seconds=EPISODE_SECONDS):
        self.rng = rng
        self.n, self.gamma = n_step, gamma
        self.family = family or rng.choice(sorted(FAMILIES))
        index = player if player is not None else rng.choice(TRAIN_PLAYERS)
        self.player = make_player(self.family, index)
        set_seed(seed if seed is not None else rng.randrange(2 ** 31))
        self.sim = make_sim(owned if owned is not None else random_loadout(rng))
        if choose is not None:            # None: the game's own chaser, the Rookie
            self.sim.controller_factory = lambda: LearningHunter(choose, self._decided)
        self.sim.reset()
        self.max_frames = int(seconds * FPS)
        self.frame = 0
        self.segs = []            # every decision so far; segs[t].r is complete once t+1 exists
        self.emitted = 0
        self.out = []
        self.done = False
        self.catches = 0
        self.crossings = 0
        self.died = False
        self.cause = None

    # ---- the chaser decides --------------------------------------------------

    def _decided(self, x, a, obs, teacher=-1):
        if self.segs:
            last = self.segs[-1]
            last.r += self.gamma * potential(obs.dist) - potential(last.gap)
        self.segs.append(Segment(x, a, obs.dist, teacher, pressure(obs.dist)))
        self._emit(final=False)

    # ---- transitions -----------------------------------------------------------

    def _emit(self, final, terminal=False):
        """Hand out every transition whose n steps are known (all of them, at the end)."""
        segs, n, g = self.segs, self.n, self.gamma
        # A transition from t needs rewards t..t+n-1 complete and the inputs at t+n.
        while True:
            t = self.emitted
            closed = len(segs) - 1          # rewards 0..closed-1 are complete (the last is open)
            if final:
                closed = len(segs)
            if t >= closed:
                break
            end = t + n
            if end <= len(segs) - 1:        # bootstrap from the decision n steps on
                ret = sum(segs[t + k].r * g ** k for k in range(n))
                self.out.append((segs[t].x, segs[t].a, ret, segs[end].x, g ** n, segs[t].teacher))
            elif final:
                stop = len(segs)
                ret = sum(segs[k].r * g ** (k - t) for k in range(t, stop))
                if terminal:
                    self.out.append((segs[t].x, segs[t].a, ret, segs[t].x, 0.0, segs[t].teacher))
                elif t < len(segs) - 1:     # cut short by the clock: bootstrap from the last seen
                    last = len(segs) - 1
                    ret = sum(segs[k].r * g ** (k - t) for k in range(t, last))
                    self.out.append((segs[t].x, segs[t].a, ret, segs[last].x, g ** (last - t), segs[t].teacher))
            else:
                break
            self.emitted += 1

    # ---- the game runs ---------------------------------------------------------

    def step(self):
        """One frame.  True once the episode is over."""
        sim = self.sim
        enemy = sim.enemy
        catches0 = enemy.contact_count
        health0 = sim.player.health
        side0 = sim.player.world_x - enemy.world_x
        free0 = enemy.stunned <= 0 and enemy.knockback <= 0
        events = sim.step(1 / FPS, self.player(sim, self.frame))
        self.frame += 1
        r = 0.0
        caught = sim.enemy.contact_count - catches0
        if caught:
            r += CATCH_REWARD * caught
            self.catches += caught
        elif free0 and sim.enemy.stunned <= 0 and side0 * (sim.player.world_x - sim.enemy.world_x) < 0:
            r -= CROSS_PENALTY
            self.crossings += 1
        if sim.player.health < health0 and sim.player.last_hurt_by == "phantom_shot":
            r += SHOT_REWARD
        if events["died"]:
            self.died = True
            self.cause = sim.player.last_hurt_by
            r += PHANTOM_DEATH_REWARD if self.cause in ("phantom", "phantom_shot") else DEATH_REWARD
        if self.segs:
            self.segs[-1].r += r
        if events["died"]:
            self.done = True
            self._emit(final=True, terminal=True)
        elif self.frame >= self.max_frames:
            self.done = True
            self._emit(final=True, terminal=False)
        return self.done

    def take(self):
        out, self.out = self.out, []
        return out

    @property
    def seconds(self):
        return self.frame / FPS


# ---- choosing --------------------------------------------------------------------------

def forward(weights, x):
    """The network, in numpy: [(W, b), ...] with ReLU between layers."""
    h = np.asarray(x, dtype=np.float32)
    last = len(weights) - 1
    for i, (w, b) in enumerate(weights):
        h = w @ h + b
        if i < last:
            h = np.maximum(h, 0.0)
    return h


class Chooser:
    """Greedy on the network, or with probability *epsilon* exploring.

    Exploring is a random action, or with probability *teacher* the scripted
    chaser's -- the Rookie's rules, which get it on the runner early on so there
    is something to learn from before the network knows anything.
    """

    def __init__(self, rng, weights=None, epsilon=0.0, teacher=0.0):
        self.rng = rng
        self.weights = weights
        self.epsilon = epsilon
        self.teacher = teacher
        self.rookie = game.ScriptedChaser()

    def __call__(self, x, obs):
        scripted = self.last_scripted = self.rookie.act(obs)   # every decision, so its state is current
        roll = self.rng.random()
        if roll < self.teacher or self.weights is None:
            return scripted
        if roll < self.teacher + self.epsilon:
            return self.rng.randrange(len(ACTIONS))
        return int(np.argmax(forward(self.weights, x)))
