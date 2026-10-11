# Phantom Chase — AI/ML Capstone Roadmap

An ordered implementation plan for turning Phantom Chase from *a game with some
Q-learning in it* into a defensible AI/ML capstone project.

> **Interactive version:** <https://claude.ai/code/artifact/aba2fd17-1670-4167-9822-e561e16315d4>

---

## Why this plan exists

The project is **4,189 lines, of which ~114 (2.7%) are machine learning** — a single
`QLearningAgent` class. Everything else is game engine, rendering, procedural audio and UI.

More importantly, that 2.7% does not currently work as documented:

| # | Defect | Where |
|---|--------|-------|
| 1 | Learning is destroyed on every death — a fresh agent is built per enemy, per run, and the Q-table is never saved | `phantoms_assasin.py:1242`, `:3572`, `:3627` |
| 2 | The learned policy is overridden — catch-up logic hard-assigns velocity, erasing the agent's action | `:1429-1435` |
| 3 | Two of five actions are no-ops — `'chase'` does nothing, `'use_ability'` doesn't control abilities | `:1405-1411`, `:1360` |
| 4 | Credit assignment is broken — reward is dominated by world auto-scroll, not agent behaviour | `:1191` |
| 5 | No exploration decay — epsilon pinned at 0.15 forever | `:1131` |
| 6 | State is memoryless, so "adapts to play style" is unreachable by construction | `:1147-1154` |
| 7 | README claims `HeliBomber` uses Q-Learning; it does not | `:2057-2131` |

There is also **no evaluation of any kind** — no metrics, no baseline, no learning curve.
That, not the code quality, is the gap that matters for a capstone.

---

## Phase 00 — Foundation & Honest Claims  ·  ~1 week

None of the ML work below is testable, reproducible or reviewable while the project is a
single 4,189-line file with no dependency pinning and a README that overstates what the
code does. Clear this first.

- [ ] **0.1 Install Git and initialize a real repository.** Git was not installed on the dev machine and the repo was pulled as a zip, so there is no history. Commit the untouched baseline before changing anything.
- [ ] **0.2 Pin dependencies in `requirements.txt`.** Record `pygame-ce==2.5.8` (plain `pygame` has no Python 3.14 wheel and fails to build from source) and `numpy==2.3.5`. Add `torch`, `pandas`, `matplotlib`, `scikit-learn`, `pytest` as each phase lands.
- [ ] **0.3 Correct the README's AI claims.** Fix the `HeliBomber` Q-Learning claim before a reviewer greps for it.
- [ ] **0.4 Split the monolith into a package.** `engine/`, `game/`, `agents/`, `training/`, `eval/`. Every later task assumes the simulation can be imported without the renderer.
- [ ] **0.5 Add pytest and a smoke test.** Build the world, step it 100 times headless, assert no exception.
- [ ] **0.6 Centralize random seeding.** One `set_seed(n)` covering `random` and `np.random`; every experiment records its seed.
- [ ] **0.7 Add a config module.** Dataclass hyperparameters serialized to JSON next to each run's results.

## Phase 01 — Give the Agent Real Control  ·  ~2 weeks  ·  **CRITICAL PATH**

Today the agent is a passenger: its action is a multiplier on a rule-based chase, and the
catch-up logic overwrites the result outright. Before you can improve the learner, the
learner has to actually be driving.

- [ ] **1.1 Extract a headless simulation loop.** Separate world/physics from Pygame rendering and the 60fps clock. **Highest-leverage change in the plan** — takes you from one 60-second episode per real minute to thousands per minute. Everything after this depends on it.
- [ ] **1.2 Define a Gym-style environment API.** `reset()`, `step(action) -> (obs, reward, done, info)`.
- [ ] **1.3 Remove the hard-coded velocity override** (`:1429-1435`). If keeping the enemy on-screen matters, express it as a reward term or observation feature — never as a post-hoc override of the policy.
- [ ] **1.4 Remove the recovery-mode bypass** (`:1390`).
- [ ] **1.5 Redesign the action space.** Give the agent genuinely distinct controls, including real ability triggering.
- [ ] **1.6 Rewrite reward in the player's reference frame.** Measure closure *relative to scroll speed* so the signal reflects the agent's own behaviour.
- [ ] **1.7 Reconcile the reward code with its docstring.** Docstring says `+1`; code applies `0.01`.
- [ ] **1.8 Add an exploration decay schedule** and log its value alongside performance.
- [ ] **1.9 Persist and version the learned policy,** tagged with the config that produced it.
- [ ] **1.10 Separate training from play.** `--train` (headless, learning on) vs `--play` (frozen policy).
- [ ] **1.11 Unit-test the reward and state discretization.** Bucket boundaries and reward signs invert silently.

## Phase 02 — Measurement & Baselines  ·  ~1.5 weeks  ·  **CRITICAL PATH**

This is the phase that converts the project from an assertion into a capstone. A reviewer
who asks *"show me that it learned"* needs an answer.

- [ ] **2.1 Log per-episode metrics.** Return, contact count, time-to-first-contact, survival time, mean pursuit distance — one row per episode, tagged with run id and seed.
- [ ] **2.2 Implement a random-policy baseline.** The floor.
- [ ] **2.3 Implement a scripted-chaser baseline.** The existing rule-based logic with learning off. **This is the honest comparison:** does learning beat the hand-written rules it replaced?
- [ ] **2.4 Run multi-seed experiments.** Minimum five seeds per condition; single-seed RL results are noise.
- [ ] **2.5 Plot learning curves with confidence intervals.** **This single plot is the artifact that proves the project works.**
- [ ] **2.6 Add a statistical comparison.** Mann–Whitney U or bootstrap test, with effect size.
- [ ] **2.7 Generate the results table from logs,** so the report can never drift from the data.
- [ ] **2.8 Fix and document the evaluation protocol.** N episodes, frozen policy, held-out seeds.

## Phase 03 — Deep Reinforcement Learning  ·  ~2 weeks

A 200-state lookup table cannot generalize or represent the continuous geometry of a
platformer chase.

- [ ] **3.1 Design a continuous feature vector.** Relative position/velocity, ground-ahead raycasts, ability cooldowns, player state flags.
- [ ] **3.2 Implement DQN in PyTorch.**
- [ ] **3.3 Add experience replay.**
- [ ] **3.4 Add a target network.**
- [ ] **3.5 Tune hyperparameters** and log every sweep — the sweep is reportable content.
- [ ] **3.6 Compare tabular against DQN.** A negative result is still a real result.
- [ ] **3.7 Add Double DQN as an ablation.**

## Phase 04 — Player Modeling  ·  ~2.5 weeks  ·  **CRITICAL PATH · HEADLINE CONTRIBUTION**

The current state vector is instantaneous and memoryless, so the enemy literally cannot
adapt to a player's patterns. A model that predicts the player's next move fixes that, and
stands on its own as a supervised-learning result with its own dataset and metrics.

- [ ] **4.1 Add gameplay telemetry recording.** Per-frame player state and action, with a session id.
- [ ] **4.2 Collect a real dataset** from more than one person. You need held-out *players*, not just held-out frames.
- [ ] **4.3 Define the prediction task.** Given the last *k* frames, predict the next action (jump / dash / shoot / none).
- [ ] **4.4 Build the dataset with a player-level split.** **Splitting by random frames leaks near-identical neighbours across the boundary and inflates accuracy to meaninglessness.** Split by session.
- [ ] **4.5 Establish trivial baselines.** Majority class and a one-step Markov model.
- [ ] **4.6 Train a gradient-boosted baseline** on windowed hand features. Often startlingly competitive.
- [ ] **4.7 Train a GRU or LSTM sequence model** on raw frame windows.
- [ ] **4.8 Evaluate on held-out players.** Accuracy, macro-F1, per-class precision/recall, confusion matrix.
- [ ] **4.9 Feed predictions into the enemy's observation.** **This is what makes "adapts to your play style" literally true.**
- [ ] **4.10 Run the ablation: agent with vs without the player model.** **This is the money experiment of the entire project.**
- [ ] **4.11 Handle the cold-start case** for a player with no history yet.

## Phase 05 — Dynamic Difficulty Adjustment  ·  ~1.5 weeks

A genuinely optimal chaser catches the player immediately and the game stops being fun.
Make that the research question rather than an embarrassment.

- [ ] **5.1 Define a measurable skill signal.** Survival time, damage per minute, coins per minute — pick the ones that actually correlate in your telemetry.
- [ ] **5.2 Train a skill regressor** predicting near-term performance from early-run features.
- [ ] **5.3 Define the target flow band,** grounded in collected data rather than intuition.
- [ ] **5.4 Implement the DDA controller.** Modulate enemy aggression, spawn rates, ability cadence.
- [ ] **5.5 Evaluate the controller.** Variance in survival time across skill levels should shrink measurably. Report distributions, not just means.
- [ ] **5.6 Add an on/off toggle** for clean A/B testing.

## Phase 06 — Stretch Contributions  ·  optional

Only reach for these once 01, 02 and 04 are complete **and written up**.

- [ ] **6.1 Behavioral cloning** from the telemetry collected in 4.1.
- [ ] **6.2 Fine-tune the cloned policy with RL.** Addresses the cold-start problem from 4.11 head-on.
- [ ] **6.3 Skill-conditioned level generation.** The world generator (`:2251`) is rule-based; conditioning chunk difficulty on estimated skill turns it into a PCG contribution.
- [ ] **6.4 Population-based or self-play training,** to avoid over-fitting the enemy to one play style.

## Phase 07 — Capstone Deliverables  ·  ~2 weeks

Budget real time for this. Work that is not reproducible and not written up does not count.

- [ ] **7.1 Build the reproducibility package.** One command regenerates every figure from logged data. Assume the grader will run it.
- [ ] **7.2 Produce the master ablation table.** Every claim in the report maps to a row; if a claim has no row, run the experiment or drop the claim.
- [ ] **7.3 Write the report.** Problem, related work, method, setup, results, limitations, future work.
- [ ] **7.4 Document the limitations honestly** — especially the tension between agent optimality and player enjoyment. **Treated well, this is a strength.**
- [ ] **7.5 Record a demo video.** Trained agent and scripted baseline side by side against the same player.
- [ ] **7.6 Tag a release and freeze** the exact code, config and data behind the reported numbers.

---

## Where to spend your effort

**Phases 01 and 02 are non-negotiable.** They are unglamorous — refactoring and plotting —
but they are what convert every claim in the report from an assertion into evidence.

**Phase 04 is the headline.** Player modeling is the contribution that makes this a real ML
project rather than a Q-learning exercise. **Task 4.10 is the experiment your defence will
rest on.**

**Phase 06 is optional.** Reach for it only if 01, 02 and 04 are finished and written up.

Core critical path: roughly **6 weeks** of the ~11-week total.
