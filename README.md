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

Results are produced by a fixed protocol (see
[docs/evaluation-protocol.md](docs/evaluation-protocol.md)) and regenerated from
logs, never typed by hand:

```bash
python -m phantom.experiment --out results/phase02   # 5 policies x 1000 episodes, ~5 min
python -m phantom.plots  --results results/phase02   # learning curves
python -m phantom.report --results results/phase02   # results tables
```

**5 independently trained policies, 100 held-out evaluation episodes each,
frozen and greedy.** Every condition sees the same evaluation seeds, so
differences are policy differences rather than differences in level difficulty.

| condition | survival (s) ↓ | return ↑ | pursuit (px) ↓ | contacts/min ↑ |
|---|---|---|---|---|
| **learned** (n=500) | **19.90** | **+52.5** | **96.2** | **32.8** |
| scripted baseline (n=100) | 21.43 | +36.5 | 169.3 | 29.8 |
| random (n=500) | 34.40 | -254.5 | 920.6 | 18.1 |

On the primary metric — how long the player survives, lower being a better
chaser — the learned policy beats the scripted rules by 1.53s
(95% bootstrap CI [-2.62, -0.46], permutation p=0.0050, Cliff's δ=-0.19,
*small*), and **5 of 5 independently trained policies beat it**. The effect on
survival is real but modest; the win on pursuit distance (-73px, δ=-0.92) is much
larger. Every reported metric favours the learned policy, all with 5/5 seed
consistency.

![learning curves](results/phase02/learning_curves.png)

What this does *not* yet establish: every number is measured against a single
scripted player archetype, so the chaser may have specialised to it. Held-out
*archetypes* are the honest generalisation test, and that is Phase 04.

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
pytest                                        # run the test suite (152 tests)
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
