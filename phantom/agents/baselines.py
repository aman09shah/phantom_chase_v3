"""Baseline chaser policies, and the adapter that puts a trained one in the game.

Nothing here imports the game module: a controller only has to expose ``act``
and ``reset``, so the agents stay independent of the simulation they drive.

The two baselines answer different questions.  ``RandomChaser`` is the floor —
if learning does not clear it, nothing is being learned.  The scripted chaser
that ships in ``phantoms_assasin.py`` is the *honest* comparison: it is the
hand-written logic the learner replaces, and beating it is the claim worth
making.
"""

import numpy as np

from phantom.agents.tabular import TabularQLearner


class RandomChaser:
    """Uniform random over the action space.  The performance floor."""

    def __init__(self, n_actions, seed=0):
        self.n_actions = int(n_actions)
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    def act(self, obs):
        return int(self._rng.integers(self.n_actions))

    def reset(self):
        self._rng = np.random.default_rng(self.seed)


class FrozenPolicy:
    """Drives the chaser from any trained agent, with learning off.

    Works for the tabular learner and the DQN alike: both expose ``act_on``,
    which is what lets one evaluation path serve every condition. Defaults to
    ``training=False`` — a policy being measured should be frozen and greedy,
    not still exploring.
    """

    def __init__(self, agent, training=False):
        self.agent = agent
        self.training = training

    def act(self, obs):
        return self.agent.act_on(obs, training=self.training)

    def reset(self):
        pass


class LearnedController:
    """Drives the chaser from a :class:`TabularQLearner`.

    Defaults to ``training=False``: a policy being *played* should be frozen and
    greedy, not still exploring.  Mixing the two is how a reported evaluation
    number ends up measuring something nobody ran.
    """

    def __init__(self, learner, training=False):
        self.learner = learner
        self.training = training

    def act(self, obs):
        return self.learner.act(TabularQLearner.discretize(obs), training=self.training)

    def reset(self):
        pass

    @classmethod
    def from_file(cls, path, expected_actions=None, training=False):
        return cls(TabularQLearner.load(path, expected_actions), training=training)
