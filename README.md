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
- `phantom/`: Headless experiment harness — seeding, configuration, null output devices, the episode runner, agents and experiments.
- `phantom/dda/`: Phase 05 dynamic difficulty — the skill signal, skill regressor, flow band, controller and A/B harness.
- `phantom/players/`: Phase 04 player modelling — telemetry, scripted player archetypes, player models, and the player context fed to the chaser.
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
- **Sprint:** `Right Arrow` or `D`
- **Jump:** `Space`, `W` or `Up Arrow` (hold for a higher jump; press again in mid-air to double jump with Anti-Grav Boots)
- **Dash:** `Shift` (needs Phase Dash; its level 2, Aero Dash, holds your height in mid-air)
- **Shoot backwards:** `F` (needs the Neural Blaster, or unlocks free at 3,000 m)
- **Pause:** `Escape` or `P`
- **Sound:** `M`
- **Fullscreen:** `F11`, or Settings. The window can also be resized.
- **Menus:** arrow keys and `Enter`, the mouse, or a gamepad. Game over: `R` to play again, `Space` for the menu. Continue prompt: `Y` / `N`.
- **Rebinding:** Settings → Controls moves jump, sprint, dash or shoot to any key.
- **Gamepad:** `A` jump, `X` shoot, `RB` dash, left stick or d-pad right to sprint, `Start` to pause.

## Scoring and progression
- **Score:** 10 points per metre and 25 per coin. Coins collected in a row build a combo: 10 in a row doubles what each coin is worth, 20 in a row triples it, and missing one resets it. The Score Multiplier doubles everything.
- **Speed** rises towards 1.9× the starting speed and levels off. Pressure keeps growing after that: the Heli Bomber drops more often, and spikes, which appear after the first minute, make up a growing share of obstacles.
- **Threats:** the Cyber Gun charges a shot at players who go a while without being hit. Heli Bomber bombs land where you will be in a second, under a red marker.
- **Shop:** abilities and upgrades have levels at rising prices. Each continue in a run costs double the last: 100, 200, then 400 coins.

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

What this table does *not* establish: every number in it is measured against a
single scripted player, so the chaser may have specialised to it. Phase 04
below measures chasers against held-out players and a held-out play style.

An earlier version of this table had the scripted baseline winning. The cause
was not the learner: the chaser's sprint could not out-pace a player holding
forward, so once the opening grace period opened a gap no action could recover
it and the episode was effectively decided before the policy had a say. Fixing
the action space (see `SPRINT_MULT`) flipped the result. A near-absorbing state
looks exactly like a failure to learn, which is worth remembering before
concluding that a method does not work.

## Player modelling (Phase 04)

The chaser's observation is instantaneous: it sees where the player is, not
what they tend to do. Phase 04 builds a model that predicts the player's next
action from their recent history, then tests whether handing that prediction to
the chaser makes it a better chaser.

**Data.** Five scripted play styles — hopper, dasher, gunner, cautious and
panicker — with 40 players each, every player drawn with their own hidden
traits: reaction delay, lookahead, how close the chaser has to get before they
dash or fire. 600 recorded sessions, 2.05M frames. Actions are labelled from
what happened in the game rather than from key presses, and keys are never a
model input, because the chaser cannot see the keyboard. People can record
their own play in the same format:

```bash
python phantoms_assasin.py --record data/human --player yourname
```

**Task.** From the last 0.5 s (30 frames), predict which action the player
starts in the next 0.25 s: none, jump, dash or shoot. The split is by *player*,
never by frame, and one whole family — the panicker — is held out.

```bash
python -m phantom.players.dataset  --out data/telemetry        # ~4 min
python -m phantom.players.evaluate --data data/telemetry --out results/phase04
```

Macro-F1 on players no model saw (95% CI from resampling players):

| model | test players (seen families) | held-out family |
|---|---|---|
| majority class | 0.212 | 0.219 |
| one-step Markov | 0.212 | 0.219 |
| lift-based Markov | 0.145 | 0.100 |
| **gradient boosting**, 112 window features | **0.557** [0.510, 0.601] | **0.361** [0.352, 0.370] |
| GRU, raw frame sequence | 0.481 [0.438, 0.524] | 0.317 [0.299, 0.335] |

- Gradient boosting beats the GRU. "Frames since the last jump" is most of
  what a rhythm player gives away, and the trees are handed it directly.
- The plain Markov model never predicts an action at all: "none" is the likeliest
  label after every previous action. Choosing by lift instead over-predicts
  rare actions and does worse. Both learned models clear every baseline by a
  wide margin.
- Transfer to an unseen play style is poor. Against panickers, dash F1 falls
  from 0.38 to 0.12 and shoot from 0.29 to 0.06.

**Does the chaser benefit?** Three DQN chasers train identically against the
player model's training players. `dqn` sees no history; `dqn_history` adds how
many frames ago the player last jumped, dashed and shot; `dqn_pm` adds the
player model's next-action probabilities. `dqn_pm` against `dqn_history` is the
comparison that says whether the model contributes more than a clock. The
model fed to the chaser is the validation winner, fixed before any chaser
trained with it.

```bash
python -m phantom.experiment --out results/phase04_chase --player archetypes --conditions dqn,dqn_history,dqn_pm --player-model results/phase04/gbm.pkl --holdout-episodes 100 --jobs 15
python -m phantom.plots  --results results/phase04_chase
python -m phantom.report --results results/phase04_chase
```

## Dynamic difficulty (Phase 05)

A chaser that only ever gets better eventually stops being fun to play against.
Phase 05 adds a controller that watches how hard the game is pressing the player
and turns the threats up or down to match.

**What it measures (5.1).** Hits taken per minute. Three-minute runs of 40
scripted players scored each candidate signal by how much of its variation
belongs to the player rather than to the session (ICC): coins per minute 0.61,
**hits per minute 0.47**, distance per minute 0.38, survival time 0.26. Coins
are the most repeatable but measure how a player routes, not how hard the game
is; hits per minute is the most repeatable signal that *is* about difficulty,
and it is available during a run rather than only at the end.

**What it turns (5.4).** A threat offset added to the distance-based
difficulty. It drives only the chaser, the Cyber Gun and the Heli Bomber; the
player's own speed and the level layout never change.

**The target (5.3).** A flow band of **6.73–9.47 hits per minute**: the middle
half of hit rates among the middle third of players on the shipped game.

**Predicting pressure (5.2).** From the first 30 s of a run, gradient boosting
predicts the rest of the run's hit rate with mean absolute error 3.30, against
3.61 for "the rest will look like the start" — a gain of 0.30, 95% CI
[0.09, 0.51], cross-validated by player. Useful, but R² is 0.27: most of a
run's later pressure is not predictable from its opening.

**Does it work (5.5)?** 100 new players from all five families, three
sessions each, on identical levels with the controller off, on, and on with
the regressor's early correction:

| condition | spread of hit rate across players | spread of survival | runs in band | runs capped |
|---|---|---|---|---|
| off | 2.58 | 23.2 s | 33% | 4% |
| feedback | 2.25, ratio **0.87** [0.79, 0.95] | 23.4 s, ratio 1.01 [0.84, 1.21] | 40% | 3% |
| predictive | 1.92, ratio **0.74** [0.67, 0.82] | 23.1 s, ratio 0.99 [0.84, 1.16] | 42% | 3% |

- The controller moves the right players the right way. It eases off the
  dashers, the most overmatched family (offset −1.31 in predictive mode), and
  pushes the gunners and panickers, the least pressured (+0.93, +1.04).
- The spread of hit rates shrinks significantly, and the regressor's early
  correction nearly doubles the effect. The share of runs reaching the
  three-minute cap stays at 3–4%, so this is not an artefact of easing weak
  players into the cap.
- **The spread of survival time does not shrink**, and that is the roadmap's
  stated criterion. How long a player lasts depends on more than how often
  they are hit — heals, shields, the 200 HP budget — and offsets of about ±1 do
  not move it. The corrections are small: dashers are still above the band and
  panickers still below it.
- The controller's settings were fixed before this evaluation and not tuned
  on it. A stronger gain may reach survival too, but it has to be tuned on
  different players.
- Nothing here measures fun. The band is "what a typical scripted player
  experiences on the shipped game", a proxy for flow that only human players
  can check.

```bash
python -m phantom.dda.dataset  --out data/dda
python -m phantom.dda.skill    --data data/dda --out results/phase05
python -m phantom.dda.evaluate --skill results/phase05 --out results/phase05
python phantoms_assasin.py --dda results/phase05                 # play with it on
```

## Research harness

The simulation can be run without a display or a 60fps clock, which is what
makes training and evaluation practical — roughly **590x faster** than watching
the game play itself.

```bash
python -m phantom.runner                      # run one episode, print a summary
python -m phantom.runner --policy sprinter    # use a scripted player
python -m phantom.runner --bench 30           # measure throughput
pytest                                        # run the test suite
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
