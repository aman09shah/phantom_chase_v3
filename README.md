# Phantom Chase: Neural Hunter — Infinite Runner Edition

Welcome to **Phantom Chase: Neural Hunter**, a fast-paced, high-energy endless runner game built in Python using Pygame. The game features an engaging neon cyber-aesthetic, adaptive AI enemies, and dynamic procedurally generated environments and music.

## Features

- **Infinite Procedural World:** Dash through an endlessly generated cityscape with platforms, hazards, and dynamic backgrounds.
- **Learning Chase AI:** The `ChaserEnemy` is driven by a controller that picks one of six distinct actions — advance, sprint, hold, retreat, jump, ability. The game ships with a scripted controller; a policy trained with `phantom.train` can be loaded in its place. The other hazards — `HeliBomber`, `CyberGun` — are scripted, not learned. See [ROADMAP.md](ROADMAP.md) for the capstone plan and what has landed so far.
- **Dynamic Moveset:** Master the double jump, air dashes, and various combat mechanics (like shooting fireballs) to survive the infinite run.
- **Powerups & Loot:** Collect coins and powerful upgrades like shields, speed boosts, magnets, and healing items to push your high score further.
- **Procedural Soundtrack:** A fully procedural, zero-asset soundtrack generating both ambient menu synthwave and intense chase music dynamically using NumPy arrays. No pre-recorded `.mp3` or `.wav` files needed!
- **Day/Night Cycle & Parallax Backgrounds:** Immerse yourself in a visually stunning world that changes as you progress.
- **Persistent Progression:** High scores, currency, and upgrades are automatically saved between sessions.

## Project Structure

- `phantoms_assasin.py`: The game. All engine systems, AI agents, particle effects, world generation and audio synthesis, plus `SimCore` — the renderer-free simulation step that both the game and the research harness drive.
- `phantom/`: Headless experiment harness — seeding, configuration, null output devices, and the episode runner.
- `tests/`: pytest suite covering the smoke path, run reproducibility and the game shell.
- `ROADMAP.md`: The AI/ML capstone plan this repository is being built out against.
- `phantom_chase_save.json`: Auto-generated save file containing the player's progress and high scores (ignored in version control).

## Requirements

Python 3.13 with pinned dependencies:

```bash
pip install -r requirements.txt
```

## How to Play

1. Run the main game script to start the application:
   ```bash
   python phantoms_assasin.py
   ```
2. Navigate the boot screens and main menu.
3. Master your jumps, dashes, and attacks to outrun and outsmart the Neural Hunter.
4. Collect coins to purchase upgrades in the shop and push for new high scores!

## Controls
- **Jump:** `Space` or `Up Arrow` (Press again in mid-air for a Double Jump)
- **Dash:** `Left Shift` or `Z`
- **Shoot:** `X` or `Mouse Click`
- **Pause:** `Escape` or `P`

## Training and playing against a learned policy

Training and play are separate. Training runs headless with exploration
decaying; play freezes the policy and runs it greedily.

```bash
python -m phantom.train --episodes 1000 --run-id q_v1     # ~45 s
python -m phantom.train --eval --policy runs/q_v1/policy.json --episodes 60 --seed 10000
python -m phantom.train --eval --baseline scripted --episodes 60 --seed 10000
python -m phantom.train --eval --baseline random   --episodes 60 --seed 10000

python phantoms_assasin.py --policy runs/q_v1/policy.json  # play against it
```

Evaluation uses held-out seeds (10000+, never trained on). 60 episodes each —
lower is a better chaser:

| policy | decisions to first contact | player survival (s) | mean pursuit distance |
|---|---|---|---|
| learned (1k episodes) | **138.0** | **18.20** | **83.4** |
| scripted baseline | 157.8 | 19.51 | 163.6 |
| random | 310.6 | 31.79 | 740.3 |

The learner beats the scripted rules it replaces on every metric, and it does
not do so by collapsing onto one action: sprint 47%, advance 36%, hold 9%,
retreat 4%, ability 2%, jump 1%. It holds a median gap of 9px against the
scripted chaser's 28px.

**This is one training run at default hyperparameters against one scripted
player archetype.** It is not yet evidence. Multi-seed experiments, confidence
intervals and a significance test are Phase 02, and that is what would make the
comparison above a claim rather than an anecdote.

An earlier version of this table had the scripted baseline winning. The cause
was not the learner: the chaser's sprint could not out-pace a player holding
forward, so once the opening grace period opened a gap no action could recover
it and the episode was effectively decided before the policy had a say. Fixing
the action space (see `SPRINT_MULT`) flipped the result. A near-absorbing state
looks exactly like a failure to learn, which is worth remembering before
concluding that a method does not work.

## Research harness

The simulation can be run without a display or a 60fps clock, which is what
makes training and evaluation practical — roughly **590x faster** than watching
the game play itself.

```bash
python -m phantom.runner                      # run one episode, print a summary
python -m phantom.runner --policy sprinter    # use a scripted player
python -m phantom.runner --bench 30           # measure throughput
pytest                                        # run the test suite (101 tests)
```

Runs are reproducible from their seed alone. Visual effects draw from a separate
RNG stream, so whether anything was rendered cannot change the simulated world:

```python
from phantom.config import SimConfig
from phantom.runner import run_episode, sprinter_policy

a = run_episode(sprinter_policy, SimConfig(seed=42))
b = run_episode(sprinter_policy, SimConfig(seed=42))
assert a["digest"] == b["digest"]
```

## License

This project is intended for personal development and demonstration of Pygame capabilities, AI implementations, and procedural generation techniques.
