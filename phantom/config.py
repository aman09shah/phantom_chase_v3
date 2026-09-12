"""Experiment configuration.

Every run serialises the config that produced it next to its results, so any
number in the report can be traced back to the settings behind it.  Adding a
hyperparameter means adding a field here — never a bare constant at a call site.
"""

import json
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path


@dataclass
class SimConfig:
    """Settings for the simulation itself."""

    seed: int = 0
    fps: int = 60                              # fixed timestep; dt = 1 / fps
    max_steps: int = 3600                      # 60 s of game time at 60 fps
    owned_abilities: dict = field(default_factory=dict)


@dataclass
class RewardConfig:
    """Weights for the chaser's reward.

    The reward is a sum of these terms, and the docstring on
    :meth:`phantom.envs.chase_env.ChaseEnv.step` states the same formula the
    code applies — the previous agent's docstring promised ``+1`` per frame for
    closing distance while the code awarded ``0.01``, which is the kind of drift
    that makes a written-up result wrong rather than merely imprecise.

    ``closure`` is measured in the player's reference frame: gap closed per unit
    of player movement.  Raw pixel closure is dominated by the world's
    auto-scroll, which the chaser does not control.
    """

    closure: float = 1.0            # x clip(closure, -1, 1), per decision
    contact: float = 5.0            # per new contact with the player
    obstacle: float = 2.0           # subtracted per barrier collision
    stun: float = 2.0               # subtracted per stun taken
    lost: float = 1.0               # subtracted per decision beyond lost_distance
    # 400px is where the chaser leaves the visible area, not a round number: the
    # camera holds the player at x=300, so the chaser's screen position is
    # (300 - gap) and the renderer culls it at -100.  Beyond this the player
    # simply cannot see the thing chasing them.  This term is how "stay on
    # screen" is expressed now that the catch-up override is gone.
    lost_distance: float = 400.0
    step_cost: float = 0.0          # subtracted per decision, if you want urgency


@dataclass
class AgentConfig:
    """Tabular Q-learning hyperparameters.

    ``gamma`` is stated per *decision*, not per frame.  With an action repeat of
    4 the agent decides 15 times a second, so gamma=0.99 gives an effective
    horizon of 1/(1-gamma) = 100 decisions, about 6.7 seconds — long enough to
    cover a jump arc, an ability, and the approach that sets one up.  The
    original gamma=0.9 at 60 decisions/second gave 0.17 seconds.
    """

    alpha: float = 0.1
    gamma: float = 0.99
    epsilon_start: float = 1.0
    epsilon_end: float = 0.05
    epsilon_decay_steps: int = 200_000
    action_repeat: int = 4


@dataclass
class RunConfig:
    """Everything needed to reproduce one experiment."""

    run_id: str = "dev"
    notes: str = ""
    sim: SimConfig = field(default_factory=SimConfig)
    reward: RewardConfig = field(default_factory=RewardConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)

    # ---- serialisation ---------------------------------------------------

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        """Rebuild from a plain dict, restoring nested dataclasses."""
        kwargs = {}
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            if is_dataclass(f.type) and isinstance(value, dict):
                kwargs[f.name] = f.type(**value)
            else:
                kwargs[f.name] = value
        return cls(**kwargs)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
