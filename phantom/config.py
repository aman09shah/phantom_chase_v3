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
class AgentConfig:
    """Tabular Q-learning hyperparameters.

    Defaults mirror what ``QLearningAgent`` hard-codes today, so a run with an
    untouched config reproduces current behaviour exactly.  ``gamma`` is the one
    to look at first: at 60 decisions per second it gives the agent an effective
    horizon of 1 / (1 - gamma) = 10 frames, about 0.17 s.
    """

    alpha: float = 0.1
    gamma: float = 0.9
    epsilon: float = 0.15


@dataclass
class RunConfig:
    """Everything needed to reproduce one experiment."""

    run_id: str = "dev"
    notes: str = ""
    sim: SimConfig = field(default_factory=SimConfig)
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
