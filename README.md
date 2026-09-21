# Phantom Chase: Neural Hunter — Infinite Runner Edition

Welcome to **Phantom Chase: Neural Hunter**, an endless runner built in Python with Pygame. You are a droid on a hover rig, tearing through an infinite cyberpunk city while a Phantom hunts you down. The level, the skyline, every sound effect and every note of the soundtrack come out of code: the repository holds no recorded audio and no image files at all. The sound is synthesised with NumPy and baked to Ogg so a run starts instantly, with the synthesis kept in the game as the fallback. The Phantom can be driven by scripted rules or by a network trained to catch players.

## Features

- **Infinite Procedural World:** an endlessly generated cityscape of platforms, hazards and coins. Launch pads throw you to the rooftops and updraft vents let you climb at your own pace, so the run uses the whole screen rather than one band across the middle.
- **Five Districts:** the city changes every ~300 m. Neon Row, The Stacks, The Foundry, Skyway and Blackout each bring their own sky, horizon, hazard mix, platform neon and music, and each opens with a clear stretch of street while the colours blend across and its name comes up. You see the next district coming: its landmarks rise over the horizon before the road reaches it.
- **Three Ways to Be Chased:** *Rookie* is the Phantom you can learn, following a fixed set of rules. *Hunter* is a network trained to catch players, reading when you jump, dash and shoot, and telling you what it read after the run. *Adaptive* keeps the scripted rules but moves the threats towards the Phase 05 flow band. Only the Phantom is learned — the `HeliBomber` and `CyberGun` are scripted. See [ROADMAP.md](ROADMAP.md) for the capstone plan and what has landed so far.
- **Moves Earned in the Run:** the double jump arrives at 120 m, the Phase Dash at 250 m and the Neural Blaster at 300 m, every run, whatever you own. The shop sells their later levels, not the moves themselves.
- **Six Integrity Pips:** every hit costs one, whatever landed it. Reinforced Armor adds pips; Revival Potion buys tokens to continue where you fell.
- **Procedural Soundtrack:** menu synthwave, a chase track and one per district, plus every sound effect, synthesised from NumPy arrays and baked to Ogg by `tools/bake_audio.py`. Nothing here was recorded; delete `assets/audio` and the game synthesises it all again on the way up.
- **Daily Run, Ghosts and Missions:** one seeded level a day, the same moves for everyone and one life; your best run replayed beside you as a ghost; three missions at a time and an account level that climbs.
- **Persistent Progression:** high scores, coins, upgrades and skins are saved between sessions.

## Project Structure

- `phantoms_assasin.py`: The game. All engine systems, AI agents, particle effects, world generation and audio synthesis, plus `SimCore` — the renderer-free simulation step that both the game and the research harness drive.
- `phantom_chase/`: The game's own package — resolution-independent drawing, render caches, baked sprites, tuning constants, procedural audio, the districts and the landmarks on their horizons, the learned hunter's policy, missions and gamepad handling.
- `tools/`: Development tooling — draw benchmarks and per-section profiling, golden frames, a filmstrip of consecutive gameplay frames, career simulation, audio baking and the playtester package.
- `phantom/`: Headless experiment harness — seeding, configuration, null output devices, the episode runner, agents and experiments.
- `phantom/dda/`: Phase 05 dynamic difficulty — the skill signal, skill regressor, flow band, controller and A/B harness.
- `phantom/players/`: Phase 04 player modelling — telemetry, scripted player archetypes, player models and the player context fed to the chaser — and Phase 06 behavioural cloning (`clone.py`) and PPO fine-tuning of players (`finetune.py`).
- `phantom/population.py`: Phase 06 population and self-play training for the chaser.
- `phantom/reproduce.py`, `phantom/claims.py`, `phantom/demo.py`: Phase 07 — rebuild every table and figure, the master ablation table, and the side-by-side demo.
- `docs/`: the evaluation protocol, the capstone report and the demo.
- `results/`: logged results of every experiment, and the tables and figures generated from them.
- `tests/`: pytest suite covering the simulation, agents, experiments, player models, DDA, the game shell and the Phase 07 tooling.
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
3. **PLAY** asks who is chasing you: Rookie, Hunter or Adaptive.
4. Master your jumps, dashes and attacks to outrun and outsmart the Neural Hunter.
5. Collect coins to purchase upgrades in the shop and push for new high scores!

## Controls
- **Sprint:** `Right Arrow` or `D`
- **Jump:** `Space`, `W` or `Up Arrow` (hold for a higher jump; press again in mid-air once the double jump is earned, at 120 m)
- **Dash:** `Shift` (earned at 250 m; its level 2, Aero Dash, holds your height in mid-air)
- **Shoot backwards:** `F` (earned at 300 m)
- **The way up:** run over a launch pad and it throws you to the rooftops — no earned move needed. Inside an updraft vent, **hold jump** to rise and let go to drop out; the draught thins near the top, so you arrive rather than overshoot.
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
- **Districts** change the run every ~300 m: The Stacks adds ledges, The Foundry more spikes, Skyway more gaps in the road, Blackout more walls in the dark. Once per district the Phantom does something it never otherwise does — an ambush from ahead, or a split in two.
- **Adaptive mode** (chosen on PLAY, not in Settings): watches how often you are hit and aims for the Phase 05 flow band. Hit too often and the Phantom, Cyber Gun and Heli Bomber ease off; too rarely and they push harder; in between it changes nothing. It starts 30 s into a run, never changes your speed, the level or scoring, and shows what it is doing under the difficulty readout.
- **Missions and the account level:** three missions are active at a time — a goal for one run, or a running total. Finishing one pays XP and coins, and the next of that kind asks for more.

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
| **learned** (n=500) | **18.28** | **+53.2** | **78.8** | **34.5** |
| scripted baseline (n=100) | 20.25 | +32.6 | 164.8 | 31.0 |
| random (n=500) | 32.84 | -222.0 | 805.5 | 19.0 |

On the primary metric — how long the player survives, lower being a better
chaser — the learned policy beats the scripted rules by 1.98s
(95% bootstrap CI [-2.84, -1.17], permutation p=0.0001, Cliff's δ=-0.27,
*small*), and **5 of 5 independently trained policies beat it**. The effect on
survival is real but modest; the win on pursuit distance (-86px, δ=-1.00) is much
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
python -m phantom.players.dataset  --out data/telemetry --per-family 40 --sessions 3   # ~10 min
python -m phantom.players.evaluate --data data/telemetry --out results/phase04
```

Macro-F1 on players no model saw (95% CI from resampling players):

| model | test players (seen families) | held-out family |
|---|---|---|
| majority class | 0.211 | 0.223 |
| one-step Markov | 0.211 | 0.223 |
| lift-based Markov | 0.122 | 0.081 |
| **gradient boosting**, 112 window features | **0.575** [0.529, 0.618] | **0.369** [0.362, 0.376] |
| GRU, raw frame sequence | 0.485 [0.441, 0.528] | 0.323 [0.313, 0.333] |

- Gradient boosting beats the GRU. "Frames since the last jump" is most of
  what a rhythm player gives away, and the trees are handed it directly.
- The plain Markov model never predicts an action at all: "none" is the likeliest
  label after every previous action. Choosing by lift instead over-predicts
  rare actions and does worse. Both learned models clear every baseline by a
  wide margin.
- Transfer to an unseen play style is poor. Against panickers, dash F1 falls
  from 0.43 to 0.10 and shoot from 0.31 to 0.05.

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

Each trained policy is saved as it finishes, so an interrupted run can continue with the
same command plus `--resume`, retraining only what had not finished. The experiment
refuses a player model trained on different players from its own split: collect the
telemetry with 40 players per family, as above.

**Result (4.10).** Five policies per condition, 100 episodes each against the 32
test players (families the model saw) and against the 40 held-out panickers.
Episodes are capped at 60 s.

| comparison | test players: survival difference | held-out panickers: survival difference |
|---|---|---|
| `dqn_history` vs `dqn` | **−5.58 s** [−7.07, −4.13], 5/5 seeds | −1.20 s [−2.07, −0.31], 4/5 |
| `dqn_pm` vs `dqn` | **−6.22 s** [−7.84, −4.62], 5/5 seeds | −3.21 s [−4.22, −2.19], 3/5 |
| **`dqn_pm` vs `dqn_history`** | **−0.64 s** [−1.99, 0.71], n.s., 3/5 | −2.01 s [−3.05, −0.96], 3/5, δ −0.08 |

- **History makes a better chaser; the player model adds nothing measurable on
  top of it** for the families it was trained on. Test players survive 32.4 s
  against `dqn_history` and 31.7 s against `dqn_pm`, against 38.0 s for `dqn`
  and 56.8 s for the scripted chaser. By the rule stated before the run, the
  honest conclusion is that history mattered and the model did not.
- Against the held-out family the model's chaser does slightly better than
  history, but 64–83% of those episodes reach the 60 s cap, the effect size is
  negligible and only 3 of 5 policies agree. That is a direction, not a result;
  a longer episode cap is what would test it.
- Censoring does not explain the main result: only 3–6% of test episodes reach
  the cap against `dqn_history` and `dqn_pm` (20% against `dqn`, whose mean is
  therefore, if anything, flattering to it).
- Learning happens in the first ~100 episodes. Monitored survival falls from
  54–60 s untrained to about 34 s by episodes 50–200 and does not improve after
  (36–38 s by episode 1,000, within the noise of 20 monitoring episodes).

![learning curves](results/phase04_chase/learning_curves.png)

## Dynamic difficulty (Phase 05)

A chaser that only ever gets better eventually stops being fun to play against.
Phase 05 adds a controller that watches how hard the game is pressing the player
and turns the threats up or down to match.

**What it measures (5.1).** Hits taken per minute. Three-minute runs of 40
scripted players scored each candidate signal by how much of its variation
belongs to the player rather than to the session (ICC): coins per minute 0.82,
distance per minute 0.76, **hits per minute 0.56**, survival time 0.54. Coins
and distance are the most repeatable, but they measure how a player routes and
how fast they run, not how hard the game is. Of the two signals that *are*
about difficulty, hits per minute is the more repeatable, and unlike survival
it is available during a run rather than only at the end.

**What it turns (5.4).** A threat offset added to the distance-based
difficulty. It drives only the chaser, the Cyber Gun and the Heli Bomber; the
player's own speed and the level layout never change.

**The target (5.3).** A flow band of **8.02–10.68 hits per minute**: the middle
half of hit rates among the middle third of players on the shipped game.

**Predicting pressure (5.2).** From the first 30 s of a run, gradient boosting
predicts the rest of the run's hit rate with mean absolute error 3.68, against
3.98 for "the rest will look like the start" — a gain of 0.29, 95% CI
[0.05, 0.54], cross-validated by player. Useful, but R² is 0.19: most of a
run's later pressure is not predictable from its opening.

**Does it work (5.5)?** 100 new players from all five families, three
sessions each, on identical levels with the controller off, on, and on with
the regressor's early correction:

| condition | spread of hit rate across players | spread of survival | runs in band | runs capped |
|---|---|---|---|---|
| off | 2.31 | 23.6 s | 32% | 1% |
| feedback | 2.25, ratio 0.98 [0.89, 1.06] | 24.0 s, ratio 1.02 [0.87, 1.17] | 42% | 1% |
| predictive | 1.64, ratio **0.71** [0.62, 0.82] | 19.9 s, ratio 0.85 [0.66, 1.07] | 52% | 1% |

- The controller moves the right players the right way. It eases off the
  dashers, the most overmatched family (offset −1.28 in predictive mode), and
  pushes the gunners and panickers, the least pressured (+0.69, +1.35).
- Only the regressor's early correction shrinks the spread of hit rates
  significantly. Feedback alone did on the game before the rebalance (0.87) and
  does not on the current one (0.98). The share of runs reaching the
  three-minute cap stays at 1%, so this is not an artefact of easing weak
  players into the cap.
- **The spread of survival time does not shrink significantly** (0.85, with a
  CI that includes 1), and that is the roadmap's stated criterion. How long a
  player lasts depends on more than how often they are hit — heals, shields,
  the HP budget — and offsets of about ±1 do not move it far. With the
  predictive controller, dashers come into the band (median 10.4 hits per
  minute); panickers stay below it (7.1).
- The controller's settings were fixed before this evaluation and not tuned
  on it. A stronger gain may reach survival too, but it has to be tuned on
  different players.
- Nothing here measures fun. The band is "what a typical scripted player
  experiences on the shipped game", a proxy for flow that only human players
  can check.

```bash
python -m phantom.dda.signal_study --out results/phase05   # 5.1: which signal is a skill
python -m phantom.dda.dataset  --out data/dda
python -m phantom.dda.skill    --data data/dda --out results/phase05
python -m phantom.dda.evaluate --skill results/phase05 --out results/phase05
python phantoms_assasin.py --dda results/phase05                 # play with it on
```

In the game it is **Settings → Adaptive difficulty**, which uses the same
predictive controller (feedback alone no longer narrows hit rates on this game).
Selecting the row explains what it does; the HUD shows whether it is reading your
play, easing off or pushing harder.

## Stretch contributions (Phase 06)

Every Phase 06 experiment was designed, with its pass criterion, in
[docs/evaluation-protocol.md](docs/evaluation-protocol.md) before it ran.

### 6.1 Behavioural cloning of players

A network trained on the Phase 04 telemetry to play like the recorded players.
Every 4 frames it chooses whether to sprint, whether to hold jump, and a tap
(none, dash or shoot), from the last half-second it saw, its own last 8
decisions and its family.

**Open loop**, predicting the 32 test players' recorded decisions:

| model | log-loss | accuracy | macro-F1 |
|---|---|---|---|
| **clone** | **0.270** | **0.906** | **0.502** [0.456, 0.529] |
| repeat the last decision | — | 0.862 | 0.407 [0.376, 0.423] |
| the family's action frequencies | 0.753 | 0.704 | 0.069 [0.065, 0.072] |

**Closed loop**, each test player's clone playing that player's own recorded
seeds: **11 of 20** family-metric pairs land inside the real players'
interquartile range, short of the 16 the protocol set, so the clones count as a
weak population.

- The shortfall is systematic. Cautious, dasher and gunner clones jump about a
  third less often than the players they copy, and gunner clones die before the
  60 s cap that the real gunners reach. Hopper clones match on jumps.
- It is not a pipeline fault: the inputs a clone builds while playing are
  exactly the inputs it was trained on (a test replays archetypes through both
  paths and compares them).
- Predicting 91% of decisions does not carry over to play. Once a clone's own
  decisions shape what it sees next, its behaviour drifts from the players' —
  the known weakness of behavioural cloning, and the reason 6.2 trains in
  closed loop.

```bash
python -m phantom.players.clone --data data/telemetry --out results/phase06/clone
```

### 6.2 Fine-tuning a clone with RL

Here the player is the agent. PPO trains a player to survive against the
frozen 4.10 `dqn_history` chaser, with a 120 s cap. It starts either from the
6.1 clone, with a KL penalty that keeps it near the clone (`bc_rl`), or from a
random network (`rl_scratch`). There are five policies per condition, each
trained for 1,000 episodes and then scored on 100 episodes on new levels.

| player | survival | jumps / dashes / shots per min | distance from the real players' style |
|---|---|---|---|
| the clone, untrained (`bc`) | 29.8 s | 33.9 / 9.8 / 7.1 | 1.63 |
| RL from scratch | 49.9 s | 161.2 / 29.2 / 23.6 | 13.27 |
| **RL from the clone** | **53.5 s** | 44.6 / 11.4 / 9.9 | 2.07 |

Style distance is the mean gap from the real test players' jump, dash and shot
rates, in real-player SDs, taken family by family.

- **Warm start (question 1):** starting from the clone survives **3.57 s
  longer** [1.68, 5.42] than starting from scratch, and 4 of 5 policies beat
  the scratch mean. It is a small effect (δ 0.15). Most of the gain comes early:
  after 300 training episodes the warm start already survives 46.9 s against
  40.3 s, while by 1,000 the two are 51.8 s and 50.2 s.
- **Human-likeness (question 2):** starting from the clone stays far closer to
  how people play: 11.2 SDs closer per rate [−11.5, −10.9]. RL from scratch
  finds one style and plays every family the same way, about 161 jumps, 29
  dashes and 24 shots a minute whatever the family. Fine-tuned clones keep their
  families apart: dashers still dash most and hoppers still jump most.
- **Fine-tuning (question 3):** the fine-tuned clone survives **23.75 s
  longer** than the clone it started from [21.73, 25.73].
- The KL penalty slows the drift from the clone's style; it does not stop it.
  Fine-tuned cautious, dasher and gunner players jump about a third less than
  the real ones, and fine-tuned hoppers dash 2.6 times as often.
- Fine-tuned players outlive the real test players against this chaser
  (53.5 s against about 32 s). They are stronger opponents than the players
  they were cloned from, which is what 6.4 uses them for.
- The style distance as first computed was undefined for one of its 12
  family-rate pairs: real dashers never shoot, so that SD is 0. The protocol
  logs the correction, made after the results were seen. The pair is dropped,
  and the ordering and intervals above hold with or without it.

```bash
python -m phantom.players.finetune --out results/phase06/finetune --jobs 11   # ~25 min
```

### 6.3 Skill-conditioned level generation

The Phase 05 predictive controller pointed at the level generator instead of
the threats: a player taking too many hits gets fewer and narrower gaps and
fewer walls, spikes and moving platforms; a player taking too few gets more.
100 new players, three sessions per condition on identical seeds, 3-minute cap.

| condition | spread of survival | spread of hit rate | runs in band | runs capped |
|---|---|---|---|---|
| off | 21.6 s | 2.40 | 36% | 1% |
| level | 21.0 s, ratio 0.97 [0.88, 1.06] | 2.45, ratio 1.02 [0.94, 1.11] | 36% | 0% |
| predictive (threats) | 16.5 s, ratio **0.76** [0.57, 0.98] | 1.55, ratio **0.65** [0.55, 0.75] | 54% | 1% |
| both | 14.5 s, ratio **0.67** [0.55, 0.80] | 1.57, ratio **0.65** [0.59, 0.73] | 50% | 0% |

- **Level conditioning alone does not meet its criterion.** The controller moves
  the levels the right way — easier for dashers (offset −1.18), harder for
  panickers (+1.38) — but neither the spread of survival nor the spread of hit
  rates changes. Terrain does not move the hit rate the controller steers on.
- Adding levels to threat control is not reliably better than threats alone
  (exploratory, not pre-registered: survival spread ratio 0.88 [0.73, 1.12]).
- On these new players the threat controller *does* narrow the survival spread
  (0.76), where on the Phase 05 evaluation players it did not (0.85, CI
  including 1). Which 100 players are drawn decides that criterion.

```bash
python -m phantom.dda.evaluate --skill results/phase05 --out results/phase06/levels \
    --conditions off,predictive,level,both --profile-seed-base 3000 --seed-base 8000000
```

### 6.4 Population and self-play training

Five `dqn_history` chasers per condition, each trained for 1,000 episodes.
They are identical except for whom they train against. Each is scored on the
32 test players with a 60 s cap, and on the 40 held-out panickers with a
**120 s cap**. The longer cap removes the censoring that clouded 4.10: only
2–11% of held-out episodes reach it.

| trained against | test players | held-out panickers | held-out, vs archetypes |
|---|---|---|---|
| archetypes (the 4.10 policies) | 32.4 s | 70.8 s | — |
| clones | 36.0 s | 76.0 s | +5.26 s [+2.50, +8.01] |
| **population** of archetypes, clones and fine-tuned players | 37.8 s | 80.5 s | **+9.72 s** [+7.03, +12.53], 1/5 seeds |
| **self-play**, three generations | 31.5 s | 69.5 s | −1.27 s [−4.00, +1.48], 2/5 seeds |

- **A wider mix of training opponents does not make a better chaser against a
  play style it never saw.** Players survive *longer* against the population
  chaser than against the archetype-trained one: the opposite of the
  hypothesis. Self-play cannot be told apart from archetype training.
- The secondary criterion fails too. On test players the population chaser is
  5.42 s worse [+3.95, +6.88] and the clone chaser 3.62 s worse, both beyond
  the 2 s allowed; self-play is within it (−0.92 s [−2.13, +0.28]).
- Policies vary a lot between seeds. One population chaser lets panickers
  survive 106.5 s; the other four average 74.0 s, still worse than 70.8 s.
- A likely reason, not tested: two of the population's three groups are clones
  and fine-tuned clones, which differ from the archetypes in known ways (6.1,
  6.2). Budget spent learning to catch them is budget not spent on the kind of
  players the chaser is scored against.
- The 120 s cap also shows how large the transfer gap is. Held-out panickers
  survive 70.8 s against the history chaser, against 32.4 s for test players.

```bash
python -m phantom.population --out results/phase06/population --jobs 16   # ~1 h per condition on 5 workers
```

## Capstone deliverables (Phase 07)

**Reproducing the results (7.1).** One command rebuilds every table and figure
from the committed logs. `--check` fails if a committed table is not exactly
what the committed logs produce:

```bash
pip install -r requirements.txt
python -m phantom.reproduce --check           # about a minute
pytest                                        # the test suite
python -m phantom.reproduce --list            # every experiment, in order, with its recorded wall time
python -m phantom.reproduce --full --jobs 12  # rerun every experiment first: many hours
```

**Master ablation table (7.2).** [results/master_table.md](results/master_table.md)
lists every claim the report makes: the test behind it, its estimate with a
95% CI, and a verdict decided by a fixed rule. A claim without a row is not
made.

![headline effects](results/headline_effects.png)

**Report (7.3, 7.4).** [docs/report.md](docs/report.md) covers the problem,
related work, method, setup, results, limitations and future work.

**Demo (7.5).** The learned chaser and the scripted one, against the same test
player on the same level. It is one episode of the 4.10 evaluation, chosen by
rule as typical for both chasers, and checked against its logged result before
and after it is drawn.

![demo: learned chaser beside the scripted chaser](docs/demo.gif)

The recording is of `v1.0-capstone`, the tag the results were logged at, and it
looks like that build: the game has had dozens of commits of art and level work
since, and the rules it is played under have changed with them. That is the
check working rather than a stale file. Replaying the episode under today's
rules ends it after a different number of steps, so `phantom.demo` refuses to
draw it and says why — which is the point of checking before and after. To
regenerate it, do so from the tag rather than from the branch you are on:

```bash
python -m phantom.demo                     # play it in a window
git switch --detach v1.0-capstone
python -m phantom.demo --out docs/demo.gif --every 2
```

## Research harness

The simulation can be run without a display or a 60fps clock, which is what
makes training and evaluation practical — roughly **690x faster** than watching
the game play itself (`results/harness/benchmark.json`, 200 episodes, one core).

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
