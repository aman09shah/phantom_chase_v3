"""Tabular Q-learning for the chaser.

This replaces the agent that used to live inside ``phantoms_assasin.py``.  The
differences that matter are not stylistic:

* **It is the one driving.**  The old agent's action was a multiplier on a
  rule-based chase whose result was then reassigned by catch-up logic, so the
  policy had no effect exactly when the gap was largest.
* **Terminal transitions do not bootstrap.**  The old agent had no notion of an
  episode ending, so the final transition — the one carrying the contact
  reward — was never propagated, and a stun silently joined two states 1.5
  seconds apart as though they were consecutive.
* **Exploration decays.**  Epsilon was pinned at 0.15 forever, which caps how
  good the greedy policy can look and never lets it settle.
* **It persists.**  A fresh agent was built per enemy, per run, and the Q-table
  was never saved, so nothing survived a single death.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from phantom.config import AgentConfig

FORMAT_VERSION = 1


class TabularQLearner:
    """Epsilon-greedy TD(0) over a discretised observation.

    The state is a tuple of bucket indices.  Sizing, for the record: 6 distance
    x 5 vertical x 3 closure x 2 ground x 2 barrier x 2 grounded x 2 ability =
    1440 states, 8640 state-action pairs.  Headless training reaches that many
    updates in well under a second, which is only affordable because the
    simulation no longer runs at 60 steps per second.
    """

    # The top edge matters more than it looks.  With the highest bin at 600 the
    # agent saw "601px away" and "1,226px away" as the same state, while the
    # reward's `lost` term punished both — so once it fell badly behind there
    # was no gradient telling it that closing to 700px was progress, and one
    # evaluation episode had a policy stand still for 60 seconds. The extra edge
    # gives "far" and "hopelessly far" separate rows.
    DIST_BINS = (100.0, 200.0, 400.0, 600.0, 1000.0)   # -> 6 buckets
    DY_BINS = (-80.0, -30.0, 30.0, 80.0)          # -> 5 buckets
    CLOSURE_BINS = (-0.05, 0.05)                  # -> 3: losing / holding / gaining

    STATE_FEATURES = ("dist", "dy", "closure", "ground_ahead",
                      "barrier_ahead", "on_ground", "ability_ready")

    def __init__(self, n_actions, config=None, action_names=None, seed=None):
        self.n_actions = int(n_actions)
        self.config = config or AgentConfig()
        self.action_names = tuple(action_names) if action_names else None
        self.q_table = {}
        self.steps = 0
        self.episodes = 0
        # The agent's own stream, seeded and separate from the world's.  An
        # unseeded agent makes multi-seed experiments meaningless: two runs
        # labelled "seed 3" would explore differently, so the spread being
        # reported would not be the spread anyone could reproduce.  Separate
        # from the world stream so that changing exploration cannot change the
        # levels the agent is exploring.
        self.seed = seed
        self._rng = np.random.default_rng(seed)

    # ---- observation -> state -------------------------------------------

    @staticmethod
    def bucket(value, bins):
        """Index of the first bin *value* falls below; ``len(bins)`` if above all.

        Boundaries are left-exclusive: a value exactly equal to an edge falls in
        the *upper* bucket.  Worth pinning down in a test — an off-by-one here
        shifts every state silently and nothing ever errors.
        """
        for i, edge in enumerate(bins):
            if value < edge:
                return i
        return len(bins)

    @classmethod
    def discretize(cls, obs):
        """Map a :class:`ChaseObs` onto a hashable state tuple."""
        return (
            cls.bucket(obs.dist, cls.DIST_BINS),
            cls.bucket(obs.dy, cls.DY_BINS),
            cls.bucket(obs.closure, cls.CLOSURE_BINS),
            int(obs.ground_ahead),
            int(obs.barrier_ahead),
            int(obs.on_ground),
            int(obs.ability_ready),
        )

    # ---- policy ----------------------------------------------------------

    def q(self, state):
        """Q-values for *state*, lazily initialised to zeros."""
        row = self.q_table.get(state)
        if row is None:
            row = np.zeros(self.n_actions)
            self.q_table[state] = row
        return row

    @property
    def epsilon(self):
        """Exploration rate, decayed linearly over ``epsilon_decay_steps``."""
        cfg = self.config
        if cfg.epsilon_decay_steps <= 0:
            return cfg.epsilon_end
        progress = min(1.0, self.steps / cfg.epsilon_decay_steps)
        return cfg.epsilon_start + progress * (cfg.epsilon_end - cfg.epsilon_start)

    def act(self, state, training=True):
        """Epsilon-greedy while training, greedy once frozen.

        Ties are broken uniformly rather than by ``argmax``'s first-index rule:
        every state starts at all-zero, so a deterministic argmax would make an
        untrained agent always pick action 0 and bias what it ever explores.
        """
        if training and self._rng.random() < self.epsilon:
            return int(self._rng.integers(self.n_actions))
        row = self.q(state)
        best = np.flatnonzero(row == row.max())
        return int(best[0]) if len(best) == 1 else int(self._rng.choice(best))

    def observe(self, state, action, reward, next_state, done):
        """TD(0) update.

        ``Q(s,a) <- Q(s,a) + alpha * [r + gamma * max_a' Q(s',a') - Q(s,a)]``,
        with the bootstrap term dropped when *done* — the value beyond the end
        of an episode is zero, not whatever the next state happens to hold.
        """
        row = self.q(state)
        target = reward if done else reward + self.config.gamma * self.q(next_state).max()
        row[action] += self.config.alpha * (target - row[action])
        self.steps += 1

    # ---- the interface the training loop uses ----------------------------
    # Both agents expose these, so one episode loop drives either and the
    # comparison in roadmap 3.6 comes down to the method rather than to two
    # subtly different training procedures.

    def act_on(self, obs, training=True):
        return self.act(self.discretize(obs), training=training)

    def observe_transition(self, obs, action, reward, next_obs, done):
        self.observe(self.discretize(obs), action, reward,
                     self.discretize(next_obs), done)

    def end_episode(self):
        self.episodes += 1

    def frozen_copy(self, seed=0):
        """A snapshot of the current policy, for evaluating mid-training.

        A real copy rather than a flag, for two reasons.  Evaluating greedily
        still draws from the agent's RNG to break ties, so measuring in place
        would shift the exploration of the run being measured — the observation
        would change the thing observed.  And a snapshot keeps its values while
        training moves on, which is what a learning-curve point has to mean.
        """
        clone = TabularQLearner(self.n_actions, self.config,
                                action_names=self.action_names, seed=seed)
        clone.q_table = {state: row.copy() for state, row in self.q_table.items()}
        clone.steps = self.steps
        clone.episodes = self.episodes
        return clone

    # ---- persistence -----------------------------------------------------

    def save(self, path, run_config=None, extra=None):
        """Write the policy, tagged with the config that produced it.

        The action names are stored alongside it and checked on load: a policy
        trained against a different action space is not a worse policy, it is a
        meaningless one, and silently loading it would poison a whole set of
        results.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format_version": FORMAT_VERSION,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "agent": "TabularQLearner",
            "n_actions": self.n_actions,
            "action_names": list(self.action_names) if self.action_names else None,
            "state_features": list(self.STATE_FEATURES),
            "seed": self.seed,
            "steps_trained": self.steps,
            "episodes_trained": self.episodes,
            "epsilon": self.epsilon,
            "states_visited": len(self.q_table),
            "agent_config": vars(self.config).copy(),
            "run_config": run_config.to_dict() if run_config is not None else None,
            "q_table": [[list(state), row.tolist()] for state, row in sorted(self.q_table.items())],
        }
        if extra:
            payload.update(extra)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path, expected_actions=None):
        """Load a saved policy, refusing one built for a different action space."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("format_version") != FORMAT_VERSION:
            raise ValueError(
                f"{path}: policy format v{data.get('format_version')}, "
                f"this build reads v{FORMAT_VERSION}")

        names = data.get("action_names")
        if expected_actions is not None and names is not None:
            if list(names) != list(expected_actions):
                raise ValueError(
                    f"{path}: policy was trained on actions {names}, but this "
                    f"build uses {list(expected_actions)}. Retrain it rather "
                    f"than loading it.")

        agent = cls(data["n_actions"],
                    AgentConfig(**data.get("agent_config", {})),
                    action_names=names,
                    seed=data.get("seed"))
        agent.steps = data.get("steps_trained", 0)
        agent.episodes = data.get("episodes_trained", 0)
        agent.q_table = {tuple(state): np.asarray(row, dtype=float)
                         for state, row in data.get("q_table", [])}
        return agent
