"""The settings a headless run is played under."""

from dataclasses import dataclass, field


@dataclass
class SimConfig:
    """Settings for the simulation itself."""

    seed: int = 0
    fps: int = 60                              # fixed timestep; dt = 1 / fps
    max_steps: int = 3600                      # 60 s of game time at 60 fps
    owned_abilities: dict = field(default_factory=dict)
