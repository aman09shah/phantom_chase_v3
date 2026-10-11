# Does modelling the player make a better pursuer? Learning, player modelling and difficulty adjustment in *Phantom Chase*

Capstone report, AI/ML. Code, logs and every number below: this repository.
Claim IDs in brackets, such as (C04-6), refer to rows of the
[master ablation table](../results/master_table.md), which is generated from the
logged results. A claim with no row is not made here.

## Abstract

*Phantom Chase* is a pygame endless runner in which a "Phantom" pursues the
player. It started as a game with a Q-learning enemy that did not work as
documented: its learning was discarded on every death, its actions were
overwritten, and nothing was evaluated. This project rebuilt it as a
research platform. It adds a renderer-free simulation, a learning chaser that
controls its own body, a pre-registered evaluation protocol, and 160 scripted
player personalities across four seen families, plus 40 players from a fifth,
held-out family.

The central question (roadmap task 4.10) is whether a chaser that is given a
model of the player's next action becomes a better chaser. A deep Q-network
told how many frames ago the player last jumped, dashed and shot cuts the
test players' survival by 5.6 s against a network without that history (C04-4).
Adding a gradient-boosted player model's predictions on top of the history adds
nothing measurable: −0.64 s, with a 95% CI of [−1.99, 0.71] (C04-6). History
mattered; the model did not.

The same work produced several negative or reversed results, reported as such:
- Double DQN does not beat the hand-written chaser (C03-1), and tabular
  Q-learning beats Double DQN (C03-2).
- A difficulty controller narrows the spread of hit rates across players
  (C05-4), but on its first evaluation not the spread of survival time the
  roadmap asked for (C05-5).
- Behavioural clones predict decisions well (C06-1) but do not play like the
  players they copy (C06-2).

Fine-tuning a clone with reinforcement learning survives longer than learning
from scratch and keeps a human-like style (C06-3 to C06-5). Conditioning the
level generator on skill does not narrow outcomes (C06-6).

Training the chaser against a wider population of opponents makes it *worse*
against an unseen play style (+9.7 s of player survival), and self-play makes
no measurable difference (C06-8, C06-9).

## 1. Introduction

A game enemy that learns is an old promise and a common overstatement. The
version of *Phantom Chase* this project started from had 114 lines of machine
learning in a 4,189-line file, and the README's claims about them did not hold.
The Q-table was rebuilt on every death and never saved. A catch-up rule
overwrote the velocity the agent chose. Two of the five actions did nothing.
The reward was dominated by the world's auto-scroll, not the agent's
behaviour. Exploration never decayed. The state had no memory, so "adapts to
your play style" was unreachable by construction. And there was no evaluation
of any kind.

The project follows a roadmap of eight phases. The early phases make the claim
testable: a headless simulation, a chaser that really drives, a fixed
protocol with baselines and statistics. The middle phases ask the research
questions:

1. Does a learned chaser beat the hand-written rules it replaces? (Phases 02–03)
2. Can a player's next action be predicted from their recent play, for players
   and play styles the model has never seen? (Phase 04)
3. **Does giving that prediction to the chaser make it a better chaser, beyond
   giving it the raw history the prediction is made from?** (4.10, the thesis)
4. Can the game keep players of different skill in a common difficulty band?
   (Phase 05)

Four stretch items (Phase 06) extend these: cloning the players, fine-tuning
the clones with RL, conditioning the level generator on skill, and training
the chaser against a population or through self-play.

**Contributions.**
- A deterministic, renderer-free simulation of the full game, about 690 times
  faster than rendered play on one core (H-1), with visual randomness separated from world
  randomness.
- A pre-registered evaluation protocol with disjoint seed pools, a player-level
  data split, a held-out play style, and changes logged before results. It
  uses bootstrap CIs, permutation tests, Cliff's δ and per-seed consistency.
- A player-modelling dataset of 600 sessions and 2.05M frames from 200
  parameterised scripted players, with actions labelled from game state. On
  it, a gradient-boosting model reaches macro-F1 0.575 on unseen players
  against 0.211 for the best trivial baseline.
- The 4.10 ablation, with a clean answer: player history helps a DQN chaser,
  and a learned player model adds nothing over it on seen play styles.
- A difficulty controller shipped as an in-game setting, with its effect
  measured on 100 new players.
- A master ablation table, a one-command reproduction with a regeneration
  check, and a demo replayed from the logged evaluation.

## 2. Related work

**Reinforcement learning for game agents.** Tabular Q-learning (Watkins and
Dayan, 1992) and deep Q-networks (Mnih et al., 2015) are the standard
value-based methods. Double Q-learning (van Hasselt, Guez and Silver, 2016)
reduces DQN's overestimation bias. Here both are compared against the
hand-written controller they replace, which game-AI work often omits. PPO
(Schulman et al., 2017), with generalised advantage estimation (Schulman et
al., 2016), is used for the player policies in 6.2.

**Evaluation practice.** Henderson et al. (2018) showed how strongly deep RL
results depend on seeds and implementation details. Agarwal et al. (2021) argue
for interval estimates and per-run reporting when only a few runs are
affordable. This project reports five independently trained policies per
condition, bootstrap intervals (Efron and Tibshirani, 1993), permutation tests
and Cliff's δ (Cliff, 1993), and states its analysis plans before running, in
the spirit of preregistration (Nosek et al., 2018).

**Player modelling.** Yannakakis and Togelius (2018) survey player modelling
as prediction of player behaviour, experience or type from gameplay data.
Drachen, Canossa and Yannakakis (2009) is an early data-driven example.
Leakage between training and test data from the same source is a known way to
inflate such results (Kaufman et al., 2012), which is why the split here is by
player. Gradient-boosted trees (Friedman, 2001) remain strong on tabular
features (Grinsztajn, Oyallon and Varoquaux, 2022). The GRU (Cho et al., 2014)
is the sequence-model comparison.

**Dynamic difficulty adjustment.** Hunicke (2005) made the case for adjusting
difficulty to the player in real time. Chen (2007) popularised flow as the
design target, and Sweetser and Wyeth (2005) turned flow into a model of
player enjoyment. Andrade et al. (2005) used RL to keep an opponent matched to
the player, and Missura and Gärtner (2009) predicted the right difficulty from
early play, which is the structure of the predictive controller here. Zohaib
(2018) reviews the field.

**Procedural content generation.** Togelius et al. (2011) frame
search-based PCG; Shaker, Togelius and Nelson (2016) survey the field.
Experience-driven PCG adapts generated content to a model of the player, which
6.3 tests in its simplest form.

**Imitation and fine-tuning.** Behavioural cloning suffers compounding errors
once the learner's own actions change its inputs (Ross, Gordon and Bagnell,
2011), which is what 6.1 finds. Pre-training on human play and then improving
with RL is the recipe of AlphaGo (Silver et al., 2016). VPT (Baker et al., 2022)
fine-tunes a behavioural prior with a KL penalty towards it, which 6.2 follows
at small scale.

**Training against many opponents.** Policies trained against one opponent can
overfit to it (Lanctot et al., 2017). Self-play and populations of opponents
are the usual remedy (Bansal et al., 2018; Vinyals et al., 2019), and 6.4 tests
this for the chaser.

## 3. The game and the research platform

### 3.1 From a game loop to an environment

The world simulation was separated from rendering into `SimCore`, which the
game and the harness both drive (roadmap 1.1). Headless, it runs as fast as
the CPU allows. Every random draw that affects the world comes from seeded
streams, and visual effects draw from their own stream so that rendering cannot
change the world. Building the demo (§6.9) showed that this was not quite true.
The player's draw code still drew from the world's stream in two places, the
jet flicker and the speed lines, so a rendered run could drift from a headless
run of the same seed. The game now draws both from the visual stream, and a test
checks that drawing the player leaves the world's stream untouched. No
experiment was affected, since headless runs never draw. The demo also checks
its replays against the logs.

`ChaseEnv` wraps the simulation in a Gym-style `reset` / `step` interface
(1.2). The chaser chooses one of six actions — advance, sprint, hold, retreat,
jump, ability — and holds it for four frames, so it makes 15 decisions a
second (1.5). The catch-up rule that overwrote its velocity and the
recovery-mode bypass were removed (1.3, 1.4). Staying close to the player is
now something the policy is scored on, not a correction applied to it.

The reward is measured in the player's frame of reference (1.6). Per decision,
with every weight in the saved config:

    + clip(gap closed / player displacement, -1, 1)
    + 5 x contacts  - 2 x barrier collisions  - 2 x stuns taken
    - 1 if the gap exceeds 400 px

Exploration decays linearly from ε = 1.0 to 0.05 over 200,000 steps (1.8).
Policies are saved with the configuration that produced them (1.9), and
training is separate from play (1.10).

One lesson from this phase is recorded because it nearly produced a false
negative. In the first Phase 02 run the scripted baseline won. The cause was
the action space, not the learner: the chaser's sprint could not out-pace a
player holding forward, so once the opening grace period opened a gap, no
action could recover it. A near-absorbing state looks exactly like a failure to
learn.

### 3.2 Players

A chaser needs someone to chase. Humans were not available at the scale the
experiments need, so players are scripted. Phases 02–03 use one `sprinter`
that holds forward and jumps when grounded. Phase 04 onwards uses **archetype
players**. Five families — hopper, dasher, gunner, cautious and panicker —
define distributions over hidden traits: reaction delay, lookahead, jump rhythm
and jitter, and how close the chaser must get before the player dashes or
fires. Each player draws its own traits once. A trait never appears in a
single frame, so it can only be learned from that player's history. The game
can record people in the same format (`--record`), but no human data has been
collected (§8).

## 4. Methods

### 4.1 Chasers

- **Scripted** — the original rules in the shared action space: sprint when far
  behind, climb when the player is above, use the ability in range, jump
  barriers, otherwise advance.
- **Random** — uniform over the six actions, as the floor.
- **Tabular Q-learning** — on a discretised state: distance, height difference
  and closure bucketed, plus ground ahead, barrier ahead, on ground and ability
  ready.
- **DQN** (3.2–3.4) — on 24 features from the same observation (3.1): 14
  continuous (relative position and velocity, closure, player speed, distance
  to the next barrier, cooldown, stun, grace period, player health) and 10
  flags (ground ahead at three ranges, barrier ahead, on ground, ability ready
  or active, player shielded, invincible or dashing). The network has two
  128-unit layers, experience replay of 100,000 transitions, a target network
  synced every 250 updates, learning rate 10⁻³, batch 64 and γ = 0.99. Double
  Q-learning is on; `dqn_vanilla` switches it off (3.7). No hyperparameters
  were searched (§8).

### 4.2 Player model (Phase 04)

**Data.** 40 players per family, three sessions each, recorded against the
scripted chaser on a world-seed pool disjoint from every chaser pool: 600
sessions and 2.05M frames. Each frame stores 20 perception fields and the
actions it produced. Actions are read from state changes (a jump starting,
the dash timer or fireball cooldown starting), not from keys. Keys are never a
model input, because the chaser cannot see them.

**Task.** From the last 30 frames (0.5 s), predict the first action the player
starts in the next 15 frames: none, jump, dash or shoot. On test players the
labels are 73% none, 21% jump, 3% dash and 2% shoot, so the headline metric is
macro-F1, with CIs from resampling players.

**Split.** By player, stratified by family: 104 training, 24 validation and 32
test players. The whole panicker family (40 players) is held out, chosen before
any model was trained.

**Models.** Majority class, a one-step Markov model, a lift-based Markov model,
gradient boosting on 112 window features (`HistGradientBoosting`, 300
iterations), and a GRU on the raw frame sequence. The validation players chose
the model fed to the chaser, gradient boosting, before any chaser trained with
it.

### 4.3 The chaser ablation (4.9, 4.10)

Three DQN chasers are identical except for their input:

| condition | input |
|---|---|
| `dqn` | the 24 features |
| `dqn_history` | + frames since the player last jumped, dashed and shot |
| `dqn_pm` | + the player model's four next-action probabilities |

Chasers train against the player model's training players and are scored on
its test players and on the held-out family. **`dqn_pm` against
`dqn_history` is the comparison that answers the question**: a model built from
the history is only worth something if it tells the chaser more than the
history does. Before a player has 30 frames of history, the earliest frame is
repeated with its actions cleared; before any frame, the model's output is
uniform (4.11). One design detail made the experiment affordable. The chaser
queries the model 15 times a second, so the 1,200 trees are walked together in
NumPy, with outputs tested equal to scikit-learn's. That takes a decision from
6.8 ms to 0.7 ms.

### 4.4 Dynamic difficulty (Phase 05)

- **Signal (5.1).** Candidates were scored by ICC(1) over three sessions of 40
  players (Shrout and Fleiss, 1979). Hits taken per minute was chosen.
- **Regressor (5.2).** Gradient boosting predicts the rest of a run's hit rate
  from its first 30 s. The bar is persistence, the early hit rate carried
  forward.
- **Band (5.3).** The interquartile range of session hit rates among the middle
  third of players on the shipped game: 8.02–10.68 hits per minute.
- **Controller (5.4).** Once a second after 30 s, outside the band, the threat
  offset moves by 0.02 per hit-per-minute of distance to the band, clamped to
  ±4. The offset drives the chaser, the Cyber Gun and the Heli Bomber, never
  the player's speed or the level. `predictive` adds a single correction at
  30 s from the regressor's forecast, with gain 0.3. All settings were fixed
  before evaluation.
- **In the game (5.6).** Settings → Adaptive difficulty, off by default. The
  HUD says whether the game is reading your play, easing off or pushing harder.

### 4.5 Stretch contributions (Phase 06)

- **6.1 Behavioural cloning.** An MLP maps the 112 window features, the
  player's own last 8 decisions and a family one-hot to 12 actions every 4
  frames: sprint held or not × jump held or not × a tap of none, dash or shoot.
  It is trained with cross-entropy on the training players, with early stopping
  on validation log-loss.
- **6.2 Fine-tuning.** The player is the agent: +1 per second survived, −0.5
  per hit, −5 on death. The opponent is the frozen 4.10 `dqn_history` chaser,
  with a 120 s cap. PPO uses clip 0.2, GAE λ 0.95 and γ 0.99, with 1,000
  episodes per policy and 5 seeds. `bc_rl` starts from the clone with a KL
  penalty of β = 0.1 towards it; `rl_scratch` starts from a random network.
- **6.3 Skill-conditioned levels.** The same predictive controller, pointed at
  the chunk-difficulty offset of the level generator: gap frequency and width,
  platforms, obstacles and the spike share.
- **6.4 Population and self-play.** `dqn_history` chasers trained against
  archetypes only, clones only, a rotating population of archetypes, clones and
  fine-tuned players, or three generations of self-play. In self-play, a new
  fine-tuned player is trained against each frozen generation of the chaser.
  All are scored on the test players and on held-out panickers with a 120 s
  cap.

## 5. Experimental setup

The full protocol is in [docs/evaluation-protocol.md](evaluation-protocol.md).
Its rules:

- **Three disjoint seed pools.** Training (0–999), monitoring for learning
  curves (2,000,000+) and evaluation (1,000,000+, touched once). Every
  condition is scored on the identical evaluation seeds.
- **Five independently trained policies per learned condition**, 1,000
  training episodes each. There are 100 evaluation episodes per policy, frozen
  and greedy, with a 60 s cap unless stated.
- **Primary metric: player survival time**, lower being a better chaser. It is
  always defined, unlike time-to-first-contact, which goes missing exactly
  when a chaser fails.
- **Statistics.** 95% percentile bootstrap CIs (10,000 resamples), a two-sided
  permutation test on the difference of means, Cliff's δ, and the number of
  the five policies that beat the reference. Player-model and DDA intervals
  resample players, because rows from one player are correlated.
- **Pre-registration.** Each phase's design and pass criterion were committed
  before it ran. Changes made once the code existed are logged under their
  item with the reason, before results. The one change made after results
  (§6.6) is labelled as such.
- **Re-runs.** After the game was rebalanced, every phase from 02 to 05 was
  re-run on the new game. The numbers below are all from the current game.

## 6. Results

![Headline effects with 95% CIs, from the master ablation table](../results/headline_effects.png)

*Figure 1. Every tested claim with an interval, turned so that right of zero
supports the claim. Filled blue: supported. Orange cross: the opposite holds.
Hollow: not supported, or inconclusive (diamond).*

### 6.1 A learned chaser against the rules it replaced (Phases 02–03)

Against the `sprinter` player, mean survival over 500 episodes (100 for
`scripted`):

| chaser | survival (s) | vs scripted |
|---|---|---|
| tabular Q-learning | 18.28 | **−1.98** [−2.84, −1.17], 5/5 seeds (C02-1) |
| DQN, Double Q off | 17.96 | −2.29 [−3.18, −1.47], 5/5 seeds |
| Double DQN | 19.43 | −0.82 [−1.72, +0.01], 3/5 seeds, not significant (C03-1) |
| scripted | 20.25 | — |
| random | 32.84 | +12.59 |

- Tabular Q-learning beats the scripted rules (C02-1). The effect on survival
  is small (δ = −0.27), but it wins on every reported metric. Mean pursuit
  distance falls from 165 px to 79 px.
- **The deep methods did not earn their complexity here.** Tabular beats Double
  DQN by 1.15 s [0.67, 1.64] (C03-2, opposite). Switching Double Q-learning off
  *improves* DQN by 1.47 s [0.96, 1.97] (C03-3, opposite). One reading, not
  tested here: against a single, regular player the seven-component discrete
  state already holds what matters, and Double Q-learning's less optimistic
  value estimates slow learning more than they help. These are untuned defaults, so this is a statement about these
  configurations, not about the methods.

![Phase 03 learning curves](../results/phase03/learning_curves.png)

### 6.2 Predicting what a player does next (4.5–4.8)

| model | test players (seen families) | held-out family |
|---|---|---|
| majority class | 0.211 | 0.223 |
| one-step Markov | 0.211 | 0.223 |
| lift-based Markov | 0.122 | 0.081 |
| **gradient boosting** | **0.575** [0.529, 0.618] | **0.369** [0.362, 0.376] |
| GRU | 0.485 [0.441, 0.528] | 0.323 |

*Macro-F1 on players no model saw.*

- Gradient boosting clears every baseline by a wide margin (C04-1). By class:
  none 0.84, jump 0.72, dash 0.43, shoot 0.31.
- Trees beat the recurrent network (C04-2). The intervals only just separate,
  and they are not a paired test. "Frames since the last jump" is most of what
  a rhythm player gives away, and the trees are handed it directly.
- The plain Markov model never predicts an action, because "none" is the
  likeliest label after every action. Choosing by lift over-predicts rare
  actions and does worse still.
- **Transfer to an unseen play style is poor** (C04-3): macro-F1 falls from
  0.575 to 0.369. It still beats the baselines, but dash F1 falls from 0.43 to
  0.10 and shoot from 0.31 to 0.05.

### 6.3 Does the chaser benefit? (4.10, the thesis)

| comparison | test players: survival difference | held-out panickers |
|---|---|---|
| `dqn_history` vs `dqn` | **−5.58 s** [−7.07, −4.13], 5/5 (C04-4) | −1.20 s [−2.07, −0.31], 4/5 |
| `dqn_pm` vs `dqn` | **−6.22 s** [−7.84, −4.62], 5/5 (C04-5) | −3.21 s [−4.22, −2.19], 3/5 |
| **`dqn_pm` vs `dqn_history`** | **−0.64 s** [−1.99, 0.71], 3/5, p = 0.35 (C04-6) | −2.01 s [−3.05, −0.96], 3/5 (C04-7) |

Test players survive 38.0 s against `dqn`, 32.4 s against `dqn_history` and
31.7 s against `dqn_pm`, against 56.8 s for the scripted chaser (C04-8).

- **History makes a better chaser. The player model adds nothing measurable on
  top of it** for the families it was trained on. That is the answer the
  protocol committed to before the run: if the model only matches plain
  history, history mattered and the model did not.
- On the held-out family the model's chaser does slightly better than
  history. But 64–83% of those episodes reach the 60 s cap, the effect is
  negligible (δ = −0.08) and only 3 of 5 policies agree. By the table's rule
  that is inconclusive (C04-7). Under 6.4's 120 s cap only 2% of held-out
  episodes against `dqn_history` reach the cap, but the player-model chasers
  were not re-scored under it.
- Censoring does not explain the main result: only 3–6% of test episodes
  reach the cap against `dqn_history` and `dqn_pm`.
- Learning happens in the first ~100 episodes. Monitored survival falls from
  54–60 s untrained to about 34 s by episodes 50–200 and does not improve after.

![4.10 learning curves](../results/phase04_chase/learning_curves.png)

**Why the model adds nothing: a reading, not a test.** The model's window
features carry the same timing that `dqn_history` receives as counters. "Frames
since the last jump" is most of what a rhythm player gives away (§6.2), so the
model's predictions largely restate history the chaser already sees. A chaser
deciding 15 times a second can learn the timing it needs from those counters
directly. A model with macro-F1 0.58 adds noise as well as signal. The result
is specific to these players: an archetype's rhythm is a function of time since
its last action. Players whose next move depends on context the history does
not capture — what the level ahead looks like, what they did three actions ago
— are where a model could still add something, and the held-out family is
the one hint in that direction.

### 6.4 Keeping players in a common band (Phase 05)

Signal (C05-1): ICC coins per minute 0.82, distance per minute 0.76, **hits per
minute 0.56**, survival 0.54. Coins and distance are more repeatable, but they
measure routing and running speed, not how hard the game is pressing.

Regressor (C05-2): mean absolute error 3.68 against 3.98 for persistence, a
gain of 0.29 [0.05, 0.54]. That meets the pre-stated bar, but R² is 0.19:
most of a run's later pressure is not predictable from its opening.

On 100 new players from all five families, three sessions per condition, on
identical levels:

| condition | hit-rate spread (SD) | survival spread (SD) | runs in the band |
|---|---|---|---|
| off | 2.31 | 23.6 s | 32% |
| feedback | ratio 0.98 [0.89, 1.06] (C05-3) | 1.02 [0.87, 1.17] | 42% |
| predictive | ratio **0.71** [0.62, 0.82] (C05-4) | 0.85 [0.66, 1.07] (C05-5) | 52% |

- The controller moves the right players the right way. In predictive mode it
  eases off the dashers, the most overmatched family (offset −1.28), and pushes
  the gunners (+0.69) and panickers (+1.35).
- Only the predictive controller narrows hit rates significantly. **The spread
  of survival time does not shrink significantly on these players**, and that
  is the roadmap's criterion. On a second draw of 100 new players (6.3) the
  same controller narrows it to 0.76 [0.57, 0.98] (C06-7). The honest reading
  is that it probably narrows survival a little, and 100 players cannot settle
  it.
- Runs reaching the three-minute cap stay at 1%, so this is not an artefact of
  easing weak players into the cap.

### 6.5 Clones of the players (6.1)

Open loop, on the 32 test players: the clone reaches log-loss 0.270, accuracy
0.906 and macro-F1 **0.502** [0.456, 0.529]. Repeating the last decision gets
0.407; the family's action frequencies get 0.069 (C06-1).

Closed loop, each test player's clone playing that player's own recorded
seeds: **11 of 20** family-metric pairs land inside the real players'
interquartile range, short of the 16 set in advance (C06-2). Cautious, dasher
and gunner clones jump about a third less often than their players, and gunner
clones die before the 60 s cap the real gunners reach. The inputs a clone
builds while playing were tested to be exactly the inputs it trained on, so
this is the compounding-error problem of behavioural cloning (Ross et al.,
2011), not a pipeline fault.

### 6.6 Fine-tuning clones with RL (6.2)

| player policy | survival (s) | jumps / dashes / shots per min | style distance |
|---|---|---|---|
| clone, untrained | 29.8 | 33.9 / 9.8 / 7.1 | 1.63 |
| RL from scratch | 49.9 | 161.2 / 29.2 / 23.6 | 13.27 |
| **RL from the clone** | **53.5** | 44.6 / 11.4 / 9.9 | 2.07 |

- **Warm start (C06-3):** starting from the clone survives 3.57 s longer
  [1.68, 5.42] after the same budget, and 4 of 5 policies beat the scratch
  mean. The effect is small (δ = 0.15) and mostly early: 46.9 s against 40.3 s
  after 300 training episodes, 51.8 s against 50.2 s after 1,000.
- **Human-likeness (C06-4):** fine-tuning from the clone stays far closer to
  the real players' action rates: −11.2 [−11.5, −10.9] per rate, in real-player
  SDs. RL from scratch converges to a single style for every family, about
  161 jumps, 29 dashes and 24 shots a minute. Fine-tuned clones keep their
  families distinct.
- **Improvement over the clone (C06-5):** +23.75 s [21.73, 25.73].
- **A correction made after results.** Real dashers never shoot, so one of the
  12 family-rate SDs in the style distance is 0, and the implementation had
  floored it at 10⁻⁶. The undefined pair is dropped. The unrepaired distance
  and a pooled-SD version are kept in the log, and all three order the
  conditions the same way with intervals far from zero. The protocol records
  it as a post-results change (limitation 14).

### 6.7 Skill-conditioned levels (6.3)

| condition | survival spread | hit-rate spread | runs in band |
|---|---|---|---|
| off | 21.6 s | 2.40 | 36% |
| level | ratio 0.97 [0.88, 1.06] (C06-6) | 1.02 [0.94, 1.11] | 36% |
| predictive (threats) | 0.76 [0.57, 0.98] (C06-7) | 0.65 [0.55, 0.75] | 54% |
| both | 0.67 [0.55, 0.80] | 0.65 [0.59, 0.73] | 50% |

The controller moves the levels in the right direction: easier for dashers
(offset −1.18), harder for panickers (+1.38). Neither spread changes, though.
Terrain does not move the hit rate the controller steers on. Adding levels to
threat control is not reliably better than threats alone (exploratory: 0.88
[0.73, 1.12]).

### 6.8 Population and self-play training (6.4)

Five `dqn_history` chasers per condition, 1,000 training episodes each,
identical except for their training opponents. They are scored on the 32 test
players with a 60 s cap, and on the 40 held-out panickers with a 120 s cap.
The longer cap removes the censoring of 4.10: 2–11% of held-out episodes reach
it, against 64–83% at 60 s.

| trained against | test players | held-out panickers | held-out, vs archetypes |
|---|---|---|---|
| archetypes (the 4.10 policies) | 32.4 s | 70.8 s | — |
| clones | 36.0 s | 76.0 s | +5.26 s [+2.50, +8.01], exploratory |
| population | 37.8 s | 80.5 s | **+9.72 s** [+7.03, +12.53], 1/5 seeds (C06-8) |
| self-play | 31.5 s | 69.5 s | −1.27 s [−4.00, +1.48], 2/5 seeds (C06-9) |

- **The hypothesis fails in the other direction for the population** (C06-8,
  opposite; δ = 0.24, small). Players survive longer against a chaser trained on
  archetypes, clones and fine-tuned players in rotation than against one
  trained on archetypes alone. Self-play cannot be told apart from archetype
  training (C06-9).
- The secondary criterion fails (C06-10). On test players the population chaser
  is 5.42 s worse [3.95, 6.88] and the clone-trained chaser 3.62 s worse
  [2.29, 4.92]. Self-play passes (−0.92 s [−2.13, 0.28]).
- Seeds vary widely. One population chaser lets panickers survive 106.5 s; the
  other four average 74.0 s, still worse than archetype training's 70.8 s.
- In self-play, each generation's fine-tuned player learned to survive 45–100 s
  against the frozen chaser it was trained on. Each new group is one of three
  or four in the rotation, so it gets a quarter to a third of the chaser's
  later training.
- **A reading, not a test.** The population is two parts imitation to one part
  archetype, and the imitations differ from the archetypes in known ways: clones
  jump less (6.1), and fine-tuned players outlive real ones (6.2). Budget spent
  learning to catch opponents unlike the scored players is not spent on the
  scored players. A population helps against over-fitting only if its members
  are closer to the unseen players than the original training set is, and
  nothing here made them so.
- The 120 s cap measures the transfer gap directly. Held-out panickers survive
  70.8 s against the history chaser, test players 32.4 s. The chaser's
  knowledge of players is specific to the families it trained against.

### 6.9 The demo (7.5)

[docs/demo.gif](demo.gif) shows the learned `dqn_history` chaser beside the
scripted chaser. Both face the same test player (`dasher-0007`) on the same
level with the same player randomness. The episode was not picked by eye. It
is the evaluation level on which both chasers' survival was closest to their
own medians. Each replay reproduces its logged steps, survival, contacts and
stuns, both before it is drawn and after. The learned chaser catches the player
at 29.6 s; against the scripted chaser the same player reaches the 60 s cap.

## 7. Discussion

**What the thesis result means.** The claim that "the enemy adapts to your
play style" is true in the sense the roadmap set out to test. A chaser that
reads the player's recent history is measurably more effective against players
it has never met, and the demo shows what 5.6 s of survival means on screen.
But the adaptation comes from the history, not from a learned model of the
player. A cheaper design — three counters — does as well as the one that needs
a dataset and a trained classifier. For a game, that is the useful answer.

**Optimality against enjoyment.** Every chaser result in this report measures
how quickly a player dies. By that measure the project succeeded: test players
survive 56.8 s against the shipped rules and 32.4 s against the history-aware
DQN, 43% less. But a better chaser is a worse game for most players. The
scripted chaser's weaknesses, such as running into barriers and falling behind,
may be part of what makes the game playable. Phase 05 turns this tension into a question.
Instead of maximising pressure, hold players of different skill at a similar
level of pressure. The answer is partial. The controller narrows hit rates and
moves each family the right way, but survival time moves less, because it
depends on healing, shields and the HP budget as well as hits. And no number
here measures fun. The flow band is "what a typical scripted player experiences
on the shipped game", a proxy chosen because enjoyment cannot be measured
without people. That is why the learned chaser is an option and adaptive
difficulty is off by default: the evidence supports neither as a better
experience, only as a different one.

**Negative results as results.** Four of the roadmap's implicit expectations
failed:
- Double DQN over DQN, and deep RL over the table (C03-2, C03-3).
- A player model over history (C04-6).
- Clones as faithful opponents (C06-2).
- A population of opponents as a remedy for over-fitting to one kind of player
  (C06-8, C06-9).

Each was pre-registered, so none can be quietly re-scoped after the fact. One
Phase 02 episode was a reminder of why that matters. A near-absorbing state
made learning look broken until the action space was fixed, and without a
fixed protocol that result would have been reported as "Q-learning does not
work".

## 8. Limitations

Numbered as in the protocol, where each is stated in full.

1. **Scripted players throughout.** Every result is measured against scripted
   archetypes written for this project. How much structure a history model can
   find in them is itself a design choice. The recording pipeline for humans
   exists (`--record`), but no human data was collected, so nothing here
   establishes external validity.
2. **Five seeds** is the roadmap's minimum. Intervals over five policies are
   wide, which is why seed consistency is reported beside every pooled test.
3. **Episodes within one policy are not independent.** The pooled tests answer
   "is this policy better on these levels"; the per-seed counts are the closer
   answer to "is this training procedure better".
4. **No hyperparameter search**, for learners or baselines. The scripted
   chaser is the author's own reproduction of the original rules, and a
   better-written rule set might beat the learners.
5. **The player data was recorded against the scripted chaser.** A learned
   chaser changes how players move, so the player model runs on a distribution
   it was not trained on.
6. **Censoring.** The 4.10 held-out comparison is bunched at the 60 s cap and
   is reported as inconclusive (C04-7).
7. **The DDA controller is untuned**, and its survival-spread result depends
   on which 100 players are drawn (C05-5 against C06-7).
8. **Results changed when the game changed.** The rebalance moved several
   Phase 02–05 findings, including Double DQN's win over the scripted chaser
   and feedback-only DDA's effect. All were re-run, and the earlier numbers
   remain reproducible from commit `0e1f018`.
9. **One post-results correction** (6.2 style distance), logged and checked
   three ways.
10. **The simulated players are not the players.** Clones pass 11 of 20
    checks, and fine-tuned players outlive real test players by about 21 s.
11. **The learned chasers are not playable in the shipped game.** `--policy`
    loads tabular policies. The 4.10 DQN chasers run in the harness and in the
    demo, which replays evaluation episodes against scripted players.
12. **Pre-registration by the same author** who wrote the code and ran the
    experiments guards against re-scoping after results, not against design
    choices made with earlier phases in view.

## 9. Future work

- **Humans.** Record 20–30 people with `--record` and re-run the 4.10
  evaluation against them, with the player split by person. This is the
  single most valuable next step, and the pipeline already exists.
- **Re-score the 4.10 chasers on held-out players with the 120 s cap**, to
  settle whether a player model transfers where history does not (C04-7). 6.4
  shows the longer cap removes the censoring.
- **Opponent populations closer to the unseen players**, not further from
  them, for example by sampling archetype traits outside the training families'
  ranges, before concluding that population training cannot help (C06-8).
- **Players whose next move depends on context**, not rhythm, where a model
  could see what history cannot.
- **DAgger-style data collection** for the clones (Ross et al., 2011), querying
  the recorded archetypes in states the clones reach.
- **Tune the DDA gain on separate players**, then evaluate the survival
  criterion on a larger sample.
- **Measure enjoyment**, not a proxy, with post-session questionnaires, next to
  the flow band.
- **Load DQN chasers in the game**, with an in-game switch between the scripted
  and learned chaser, for the human study.

## 10. Reproducibility

Everything reported is regenerated from committed logs by one command, and a
check fails if a committed table is not what the committed logs produce:

```bash
pip install -r requirements.txt
python -m phantom.reproduce --check     # tables and figures from the logs, about a minute
pytest
python -m phantom.reproduce --list      # every experiment, with its recorded wall time
python -m phantom.reproduce --full      # rerun everything: many hours
```

Recorded wall times on the machine that produced the results (Windows 11,
Python 3.13): Phase 02 5 min, Phase 03 14 min, 4.10 35 min with 15 workers, 6.2
24 min with 11 workers, and 6.4 about an hour per condition. Datasets under
`data/` are regenerated deterministically by their steps and are not in git.
`results/data_manifest.json` records a content hash of every recording, and
`python -m phantom.reproduce --verify-data` checks a copy against it. Policies, logs and summaries are committed,
and the release tag freezes the exact code, configuration and results behind
this report.

## References

- Agarwal, R., Schwarzer, M., Castro, P. S., Courville, A., and Bellemare, M. G. (2021). Deep reinforcement learning at the edge of the statistical precipice. *NeurIPS*.
- Andrade, G., Ramalho, G., Santana, H., and Corruble, V. (2005). Challenge-sensitive action selection: an application to game balancing. *IEEE/WIC/ACM Intelligent Agent Technology*.
- Baker, B., Akkaya, I., Zhokhov, P., et al. (2022). Video PreTraining (VPT): learning to act by watching unlabeled online videos. *NeurIPS*.
- Bansal, T., Pachocki, J., Sidor, S., Sutskever, I., and Mastropietro, O. (2018). Emergent complexity via multi-agent competition. *ICLR*.
- Chen, J. (2007). Flow in games (and everything else). *Communications of the ACM*, 50(4).
- Cho, K., van Merriënboer, B., Gulcehre, C., et al. (2014). Learning phrase representations using RNN encoder–decoder for statistical machine translation. *EMNLP*.
- Cliff, N. (1993). Dominance statistics: ordinal analyses to answer ordinal questions. *Psychological Bulletin*, 114(3).
- Drachen, A., Canossa, A., and Yannakakis, G. N. (2009). Player modeling using self-organization in Tomb Raider: Underworld. *IEEE Symposium on Computational Intelligence and Games*.
- Efron, B., and Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Friedman, J. H. (2001). Greedy function approximation: a gradient boosting machine. *Annals of Statistics*, 29(5).
- Grinsztajn, L., Oyallon, E., and Varoquaux, G. (2022). Why do tree-based models still outperform deep learning on tabular data? *NeurIPS Datasets and Benchmarks*.
- Henderson, P., Islam, R., Bachman, P., Pineau, J., Precup, D., and Meger, D. (2018). Deep reinforcement learning that matters. *AAAI*.
- Hunicke, R. (2005). The case for dynamic difficulty adjustment in games. *ACM SIGCHI International Conference on Advances in Computer Entertainment Technology*.
- Kaufman, S., Rosset, S., Perlich, C., and Stitelman, O. (2012). Leakage in data mining: formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data*, 6(4).
- Lanctot, M., Zambaldi, V., Gruslys, A., et al. (2017). A unified game-theoretic approach to multiagent reinforcement learning. *NeurIPS*.
- Missura, O., and Gärtner, T. (2009). Player modeling for intelligent difficulty adjustment. *Discovery Science*.
- Mnih, V., Kavukcuoglu, K., Silver, D., et al. (2015). Human-level control through deep reinforcement learning. *Nature*, 518.
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., and Mellor, D. T. (2018). The preregistration revolution. *PNAS*, 115(11).
- Ross, S., Gordon, G., and Bagnell, D. (2011). A reduction of imitation learning and structured prediction to no-regret online learning. *AISTATS*.
- Schulman, J., Moritz, P., Levine, S., Jordan, M., and Abbeel, P. (2016). High-dimensional continuous control using generalized advantage estimation. *ICLR*.
- Schulman, J., Wolfe, F., Dhariwal, P., Radford, A., and Klimov, O. (2017). Proximal policy optimization algorithms. *arXiv:1707.06347*.
- Shaker, N., Togelius, J., and Nelson, M. J. (2016). *Procedural Content Generation in Games*. Springer.
- Shrout, P. E., and Fleiss, J. L. (1979). Intraclass correlations: uses in assessing rater reliability. *Psychological Bulletin*, 86(2).
- Silver, D., Huang, A., Maddison, C. J., et al. (2016). Mastering the game of Go with deep neural networks and tree search. *Nature*, 529.
- Sweetser, P., and Wyeth, P. (2005). GameFlow: a model for evaluating player enjoyment in games. *Computers in Entertainment*, 3(3).
- Togelius, J., Yannakakis, G. N., Stanley, K. O., and Browne, C. (2011). Search-based procedural content generation: a taxonomy and survey. *IEEE Transactions on Computational Intelligence and AI in Games*, 3(3).
- van Hasselt, H., Guez, A., and Silver, D. (2016). Deep reinforcement learning with double Q-learning. *AAAI*.
- Vinyals, O., Babuschkin, I., Czarnecki, W. M., et al. (2019). Grandmaster level in StarCraft II using multi-agent reinforcement learning. *Nature*, 575.
- Watkins, C. J. C. H., and Dayan, P. (1992). Q-learning. *Machine Learning*, 8.
- Yannakakis, G. N., and Togelius, J. (2018). *Artificial Intelligence and Games*. Springer.
- Zohaib, M. (2018). Dynamic difficulty adjustment (DDA) in computer games: a review. *Advances in Human-Computer Interaction*.
