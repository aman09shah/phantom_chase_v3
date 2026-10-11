"""DQN for the chaser (roadmap 3.2-3.4, 3.7).

Deep Q-learning with the two pieces that make it work at all — a replay buffer
and a target network — plus Double DQN behind a flag, so the ablation in 3.7 is
one config field rather than a second implementation.

The point of the exercise is 3.6: does function approximation beat the lookup
table? It might not. The state here is small and mostly smooth, which is
territory a table handles well, and a network brings its own problems — more
hyperparameters, more variance between seeds, far more compute per step. A
negative result is a real result, so this is built to be compared honestly
rather than to win: same action space, same observation, same episode loop,
same evaluation protocol.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from phantom.agents.features import FEATURE_DIM, FEATURE_NAMES, encode
from phantom.config import DQNConfig

FORMAT_VERSION = 1

# Batches here are tiny and the network is small, so the threading overhead of
# a multi-threaded matmul costs more than it saves.
torch.set_num_threads(1)


class QNetwork(nn.Module):
    """A small MLP. Two hidden layers is plenty for 24 inputs and 6 actions."""

    def __init__(self, in_dim, n_actions, hidden=(128, 128)):
        super().__init__()
        layers, prev = [], in_dim
        for size in hidden:
            layers += [nn.Linear(prev, size), nn.ReLU()]
            prev = size
        layers.append(nn.Linear(prev, n_actions))
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x)


class ReplayBuffer:
    """Uniform experience replay over a circular buffer.

    Consecutive frames of a chase are almost identical, so training on them in
    order feeds the network a stream of near-duplicates and lets the most recent
    stretch of behaviour dominate. Sampling uniformly from a long history is
    what breaks that correlation.
    """

    def __init__(self, capacity, obs_dim, seed=0):
        self.capacity = int(capacity)
        self.obs = np.zeros((self.capacity, obs_dim), dtype=np.float32)
        self.next_obs = np.zeros((self.capacity, obs_dim), dtype=np.float32)
        self.actions = np.zeros(self.capacity, dtype=np.int64)
        self.rewards = np.zeros(self.capacity, dtype=np.float32)
        self.dones = np.zeros(self.capacity, dtype=np.float32)
        self.size = 0
        self._next = 0
        self._rng = np.random.default_rng(seed)

    def __len__(self):
        return self.size

    def add(self, obs, action, reward, next_obs, done):
        i = self._next
        self.obs[i] = obs
        self.actions[i] = action
        self.rewards[i] = reward
        self.next_obs[i] = next_obs
        self.dones[i] = 1.0 if done else 0.0
        self._next = (i + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size):
        idx = self._rng.integers(0, self.size, size=batch_size)
        return (torch.from_numpy(self.obs[idx]),
                torch.from_numpy(self.actions[idx]),
                torch.from_numpy(self.rewards[idx]),
                torch.from_numpy(self.next_obs[idx]),
                torch.from_numpy(self.dones[idx]))


class DQNAgent:
    """Epsilon-greedy DQN over the continuous feature vector.

    Exposes the same ``act_on`` / ``observe_transition`` interface as
    :class:`~phantom.agents.tabular.TabularQLearner`, so both run through one
    training loop and one evaluation protocol.
    """

    def __init__(self, n_actions, config=None, action_names=None, seed=0, context_names=()):
        self.n_actions = int(n_actions)
        self.config = config or DQNConfig()
        self.action_names = tuple(action_names) if action_names else None
        self.seed = seed
        # Extra inputs about the player's history (roadmap 4.9), appended after
        # the base features.  Empty for every Phase 03 agent, which keeps their
        # networks and checkpoints exactly as they were.
        self.context_names = tuple(context_names)
        self.input_dim = FEATURE_DIM + len(self.context_names)

        # Weight initialisation draws from torch's global RNG, so it is seeded
        # here rather than left to whatever ran before. Everything else — action
        # selection, replay sampling — uses its own generator.
        torch.manual_seed(seed)
        hidden = tuple(self.config.hidden)
        self.online = QNetwork(self.input_dim, self.n_actions, hidden)
        self.target = QNetwork(self.input_dim, self.n_actions, hidden)
        self.target.load_state_dict(self.online.state_dict())
        self.target.eval()

        self.optimizer = torch.optim.Adam(self.online.parameters(), lr=self.config.lr)
        self.replay = ReplayBuffer(self.config.buffer_size, self.input_dim, seed=seed)
        self._rng = np.random.default_rng(seed + 9973)   # offset: not the replay stream

        self.steps = 0          # decisions taken
        self.updates = 0        # gradient steps
        self.episodes = 0
        self.losses = []
        self._scratch = np.empty(self.input_dim, dtype=np.float32)

    def _encode(self, obs, out=None):
        """Base features, then context values if this agent was built with any.

        An agent with context handed an observation without it fails here,
        loudly, rather than training on a vector with stale trailing inputs.
        """
        vector = np.empty(self.input_dim, dtype=np.float32) if out is None else out
        encode(obs, vector[:FEATURE_DIM])
        if self.context_names:
            vector[FEATURE_DIM:] = obs.context
        return vector

    # ---- policy ----------------------------------------------------------

    @property
    def epsilon(self):
        cfg = self.config
        if cfg.epsilon_decay_steps <= 0:
            return cfg.epsilon_end
        progress = min(1.0, self.steps / cfg.epsilon_decay_steps)
        return cfg.epsilon_start + progress * (cfg.epsilon_end - cfg.epsilon_start)

    def q_values(self, features):
        with torch.no_grad():
            return self.online(torch.from_numpy(features).unsqueeze(0)).squeeze(0).numpy()

    def act_on(self, obs, training=True):
        """Choose an action for one observation."""
        if training and self._rng.random() < self.epsilon:
            return int(self._rng.integers(self.n_actions))
        values = self.q_values(self._encode(obs, self._scratch))
        best = np.flatnonzero(values == values.max())
        return int(best[0]) if len(best) == 1 else int(self._rng.choice(best))

    # ---- learning --------------------------------------------------------

    def observe_transition(self, obs, action, reward, next_obs, done):
        self.replay.add(self._encode(obs), action, reward, self._encode(next_obs), done)
        self.steps += 1
        cfg = self.config
        if len(self.replay) >= cfg.warmup and self.steps % cfg.learn_every == 0:
            self._learn()

    def _learn(self):
        cfg = self.config
        obs, actions, rewards, next_obs, dones = self.replay.sample(cfg.batch_size)

        q = self.online(obs).gather(1, actions.unsqueeze(1)).squeeze(1)

        with torch.no_grad():
            if cfg.double:
                # Double DQN: the online net picks the next action, the target
                # net scores it. Using one net for both systematically
                # overestimates, because the max of noisy estimates is biased
                # upward and that bias compounds through bootstrapping.
                best = self.online(next_obs).argmax(dim=1, keepdim=True)
                next_q = self.target(next_obs).gather(1, best).squeeze(1)
            else:
                next_q = self.target(next_obs).max(dim=1).values
            target = rewards + cfg.gamma * next_q * (1.0 - dones)

        loss = nn.functional.smooth_l1_loss(q, target)
        self.optimizer.zero_grad(set_to_none=True)
        loss.backward()
        if cfg.grad_clip:
            nn.utils.clip_grad_norm_(self.online.parameters(), cfg.grad_clip)
        self.optimizer.step()

        self.updates += 1
        if self.updates % cfg.target_sync == 0:
            # A target that moves with every update makes the regression chase
            # its own output; holding it still for a while is what keeps the
            # bootstrap from diverging.
            self.target.load_state_dict(self.online.state_dict())
        if self.updates % 100 == 0:
            self.losses.append(float(loss.item()))

    def end_episode(self):
        self.episodes += 1

    def frozen_copy(self, seed=0):
        """A snapshot with learning off, for evaluating mid-training."""
        clone = DQNAgent(self.n_actions, self.config, action_names=self.action_names,
                         seed=seed, context_names=self.context_names)
        clone.online.load_state_dict(self.online.state_dict())
        clone.target.load_state_dict(self.target.state_dict())
        clone.online.eval()
        clone.steps = self.steps
        clone.updates = self.updates
        clone.episodes = self.episodes
        return clone

    # ---- persistence -----------------------------------------------------

    def save(self, path, run_config=None):
        """Write weights plus everything needed to know what they mean.

        Feature names are stored alongside the weights and checked on load: a
        network fed a permuted feature vector is not a worse policy, it is a
        meaningless one, and the failure is silent.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "format_version": FORMAT_VERSION,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "agent": "DQNAgent",
            "n_actions": self.n_actions,
            "action_names": list(self.action_names) if self.action_names else None,
            "feature_names": list(FEATURE_NAMES),
            "context_names": list(self.context_names),
            "seed": self.seed,
            "steps_trained": self.steps,
            "updates": self.updates,
            "episodes_trained": self.episodes,
            "epsilon": self.epsilon,
            "agent_config": vars(self.config).copy(),
            "run_config": run_config.to_dict() if run_config is not None else None,
            "state_dict": self.online.state_dict(),
        }, path)
        return path

    @classmethod
    def load(cls, path, expected_actions=None):
        data = torch.load(path, weights_only=False)
        if data.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"{path}: checkpoint format v{data.get('format_version')}, "
                             f"this build reads v{FORMAT_VERSION}")

        names = data.get("action_names")
        if expected_actions is not None and names is not None and \
                list(names) != list(expected_actions):
            raise ValueError(f"{path}: trained on actions {names}, this build uses "
                             f"{list(expected_actions)}. Retrain rather than load it.")

        features = data.get("feature_names")
        if features is not None and list(features) != list(FEATURE_NAMES):
            raise ValueError(f"{path}: trained on a different feature vector "
                             f"({len(features)} features, this build has "
                             f"{FEATURE_DIM}). Retrain rather than load it.")

        agent = cls(data["n_actions"], DQNConfig(**data.get("agent_config", {})),
                    action_names=names, seed=data.get("seed", 0),
                    context_names=data.get("context_names", ()))
        agent.online.load_state_dict(data["state_dict"])
        agent.target.load_state_dict(data["state_dict"])
        agent.online.eval()
        agent.steps = data.get("steps_trained", 0)
        agent.updates = data.get("updates", 0)
        agent.episodes = data.get("episodes_trained", 0)
        return agent
