# Evaluation protocol

Roadmap 2.8. Fixed before looking at results, and encoded in
`phantom.experiment.Protocol` so the code and this document cannot drift apart.
If a number in the report was not produced under these rules, it does not go in
the report.

Regenerate everything:

```bash
python -m phantom.experiment --out results/phase02   # ~5 min
python -m phantom.plots  --results results/phase02
python -m phantom.report --results results/phase02
```

## Seed pools

Three disjoint pools of world seeds. A world seed determines the level layout,
obstacle placement and hazard timing for one episode.

| Pool | Seeds | Used for |
|---|---|---|
| Training | `0 … 999` | What the agent learns on |
| Monitoring | `2,000,000 … 2,000,019` | Learning-curve points during training |
| Evaluation | `1,000,000 … 1,000,099` | The reported numbers, touched once at the end |

Monitoring is separate from evaluation on purpose. Curve points are inspected
repeatedly while a run is going, and anything looked at repeatedly becomes a
selection surface — if training length or hyperparameters were ever chosen by
watching a curve, that pool has informed the model and can no longer serve as a
test set. The pools are spaced far apart rather than made adjacent so that
widening one can never silently overlap another.

**Every condition is evaluated on the identical list of evaluation seeds.** A
difference between conditions is therefore a difference in policy, not a
difference in which levels each happened to draw.

## Conditions

| Condition | What it is | Independent runs |
|---|---|---|
| `learned` | Tabular Q-learning, trained then frozen | 5 agent seeds |
| `scripted` | The hand-written chase rules the learner replaces | deterministic, 1 |
| `random` | Uniform over the action space | 5 agent seeds |

All three drive the same body through the same six actions and see the same
`ChaseObs`. A baseline with different controls or extra observations would make
the comparison measure the action space rather than the policy.

`scripted` is the comparison that matters. `random` is the floor: clearing it
only shows that something was learned, not that it was worth learning.

## Training

- 1,000 episodes per agent seed, one episode per training seed, in order.
- Exploration decays linearly from ε=1.0 to ε=0.05 over 200,000 steps.
- The agent's RNG is seeded and separate from the world's, so two runs labelled
  with the same seed explore identically. Without that, the spread between
  seeds would not be a spread anyone could reproduce.
- Opponent: the `sprinter` scripted player. **One archetype** — see limitations.

## Evaluation

- 100 episodes per policy, on the evaluation pool.
- The policy is **frozen and greedy** (ε=0, no learning). A number measured
  while the agent was still exploring describes something nobody would play
  against.
- Curve points use a frozen *copy*, so measuring never perturbs the run being
  measured.
- Episode cap 3,600 steps (60 s of game time). Episodes normally end in the
  player's death well before this.

## Metrics

Primary: **`sim_seconds`** — how long the player survives. Lower is a better
chaser.

It is the primary metric because it is always defined. `decisions_to_first_contact`
is missing exactly when the chaser never reached the player — that is, it goes
missing most often for the worst policies, so dropping those episodes would
flatter them. The report states the censoring rate wherever that metric appears.

Secondary: `return` (the agent's own objective — worth separating from the game
outcome, since a policy can win on reward and lose on the thing anyone cares
about), `mean_pursuit_distance`, `contacts_per_minute`,
`decisions_to_first_contact`.

**`contacts` is logged but not reported.** The raw count saturates: the player
has 200 HP and loses 20 per contact, so 10 contacts *is* the death condition and
438 of 500 episodes in the first run landed on exactly 10 whatever the chaser
did. Worse, counts above 10 mean the player was shielded — so a higher count can
mean repeatedly hitting someone invulnerable. Expressed per minute of survival it
becomes a measure of how hard the chaser pressed, and stops saturating.

## Statistics

- **Unit of analysis is the evaluation episode** — one draw from the
  distribution of levels. That is the right unit for "is this policy better on
  this game".
- **95% percentile bootstrap** for confidence intervals, 10,000 resamples.
- **Two-sided permutation test** on the difference of means, 10,000 resamples.
  Non-parametric because episode returns are skewed and bounded by episode
  length; a t-test's normality assumption is not one this data supports.
- **Cliff's delta** for effect size, with Romano et al. magnitude labels. A
  p-value says a difference is unlikely to be chance; it says nothing about
  whether the difference is large enough to matter.
- **Per-seed consistency** is reported alongside every pooled test. A pooled
  p-value can be carried by one lucky seed; "5 of 5 independently trained
  policies beat the baseline" cannot be.
- Every resampling test takes an explicit seed, so a p-value in the report is
  reproducible rather than merely recomputable.

## Phase 04: player modelling

Regenerate:

```bash
python -m phantom.players.dataset  --out data/telemetry
python -m phantom.players.evaluate --data data/telemetry --out results/phase04
python -m phantom.experiment --out results/phase04_chase --player archetypes --conditions dqn,dqn_history,dqn_pm --player-model results/phase04/gbm.pkl --holdout-episodes 100 --jobs 15
```

### Dataset

- Five archetype families (hopper, dasher, gunner, cautious, panicker), 40
  players each, 3 sessions per player: 600 sessions, 2.05M frames.
- Every player's traits are drawn once and never appear in a single frame, so
  the only way to use them is to infer them from that player's history.
- Recorded against the scripted chaser on world seeds from `3,000,000`, a pool
  disjoint from every chaser pool.
- Each frame stores 20 perception fields (the player's body, terrain ahead, the
  chaser relative to the player, difficulty), the keys held, and the actions
  the frame produced. Actions are read from state changes — `vy` dropping below
  -5, `dash_timer` or `fireball_cooldown` starting — and checked in the tests
  against independent evidence. **Keys are recorded but never a model input:**
  the chaser cannot observe them, and a key held at frame *t* nearly reveals
  the action at *t+1*.

### Task

- Input: the last 30 frames (0.5 s) of perception plus the actions already taken.
- Label: the first action started in frames *t+1 … t+15* (0.25 s) — none, jump,
  dash or shoot. If two start on the same frame: dash, then shoot, then jump.
- Frames without a complete 15-frame future are dropped, not labelled "none".
- One window every 8 frames. Test-set class balance: none 73%, jump 21%, dash
  3%, shoot 2%.

### Split

- **By player**, never by frame: windows from one session overlap, so a frame
  split would put near-copies of test windows into training.
- Stratified by family: 20% test, 15% validation, the rest training —
  104 / 24 / 32 players.
- **The panicker family is held out entirely** (40 players). Chosen before any
  model was trained, as the family least like the others.

### Metrics and statistics

- **Macro-F1** is the headline. With "none" at 73%, a model that never predicts
  an action scores well on accuracy and is useless to a chaser. Accuracy,
  balanced accuracy, per-class precision / recall / F1 and the confusion matrix
  are reported alongside.
- 95% confidence intervals resample **players** (500 resamples). Windows from
  one player are strongly correlated; resampling windows would give intervals
  far narrower than the evidence.
- Learned models weight classes inversely to frequency. scikit-learn's own
  early stopping is off: it carves validation out of training rows at random,
  which is a frame split.

### Model selection

The validation players are used only to stop GRU training and to choose the
model fed to the chaser: gradient boosting (validation macro-F1 0.573, against
0.477 for the GRU). That choice was fixed before any chaser trained with it.
Test and held-out players are scored once.

### The chaser ablation (roadmap 4.10)

| Condition | Chaser input |
|---|---|
| `dqn` | the 24 Phase 03 features |
| `dqn_history` | + frames since the player last jumped, dashed and shot |
| `dqn_pm` | + the player model's four next-action probabilities |

- Identical DQN configuration; only the input differs.
- Opponents come from **the player model's own split**: training episodes cycle
  through its training players, learning curves use its validation players,
  and the reported numbers use its test players (100 episodes per policy, on
  the evaluation seeds). Neither the model nor any chaser has seen a scored
  player.
- The held-out family is scored separately on the same evaluation seeds —
  100 episodes per policy — and written to its own files and tables.
- **`dqn_pm` vs `dqn_history` is the key comparison.** If the model only
  matches plain history, the honest conclusion is that history mattered and
  the model did not.
- Cold start (4.11): until 30 frames exist, the earliest frame is repeated
  backwards with its actions cleared; before any frame, the model context is
  uniform.
- The chaser queries the player model once per decision, so a one-window
  gradient-boosting prediction walks all 1,200 trees together in NumPy instead
  of calling scikit-learn tree by tree: 6.8 ms → 0.7 ms per decision, with
  probabilities tested equal to scikit-learn's.
- The run refuses a player model whose recorded train / val / test / holdout
  players differ from the chaser's pools, and saves each policy as it finishes
  (`--resume` continues an interrupted run; a dead worker is retried).

## Phase 05: dynamic difficulty

Regenerate:

```bash
python -m phantom.dda.signal_study --out results/phase05
python -m phantom.dda.dataset  --out data/dda
python -m phantom.dda.skill    --data data/dda --out results/phase05
python -m phantom.dda.evaluate --skill results/phase05 --out results/phase05
```

Every stage uses players and world seeds that no earlier stage saw:

| Stage | Player profile seeds | World seeds | Sessions |
|---|---|---|---|
| 5.1 signal study | 500+, 8 per family | 5,000,000+ | 3 per player |
| 5.2–5.3 skill dataset | 1000+, 30 per family | 6,000,000+ | 3 per player |
| 5.5 evaluation | 2000+, 20 per family | 7,000,000+ | 3 per player, per condition |

All runs are capped at three minutes; the Phase 04 cap of 60 s censored 72% of
sessions.

### Skill signal (5.1)

Candidates were scored by ICC(1), the share of variance between players rather
than between one player's sessions. Hits per minute (0.56) was chosen over coins
per minute (0.82) and distance per minute (0.76), which measure routing and
running speed rather than difficulty, and survival (0.54, and only known at
the end of a run).

### Skill regressor (5.2)

- Features from the first 30 s: hits, jumps, dashes and shots per minute,
  coins and distance per minute, mean chaser gap, health.
- Target: hits per minute over the rest of the run, for runs with at least
  15 s left.
- 5-fold cross-validation grouped by player; CIs resample players.
- **The bar is persistence** (a line fitted on the early hit rate alone), not
  the mean, because persistence is what a controller gets by reading the hit
  rate directly. The rule, stated before fitting: the regressor's early
  correction is credited only if it beats persistence with a CI excluding
  zero. It did: MAE 3.68 against 3.98, gain 0.29 [0.05, 0.54].

### Flow band (5.3)

The interquartile range of session hit rates among the middle third of skill
dataset players, ranked by survival on the shipped difficulty: 8.02–10.68 hits
per minute. Fixed before any controller ran.

### Controller (5.4)

- Updates once a second, and only once a full 30 s window of play exists: a
  rate read off two or three hits is noise.
- Outside the band, the threat offset moves by 0.02 per hit-per-minute of
  distance to the nearest band edge; inside it, nothing changes. Clamped to ±4.
- `predictive` applies one extra correction at 30 s from the regressor's
  forecast, with gain 0.3.
- These settings were chosen before the evaluation and were not changed after
  it.

### Evaluation (5.5, 5.6)

- Conditions `off` (the shipped game), `feedback`, `predictive`, on identical
  world seeds per player.
- Headline: the across-player standard deviation of survival and of hit rate,
  with a paired player-bootstrap CI (2,000 resamples) on its ratio to `off`.
- Reported alongside: the share of runs inside the band, the share reaching the
  cap (a controller that eases weak players could shrink the survival spread
  just by capping more runs), and per-family medians and mean offsets.

## Phase 06: stretch contributions

Designed and fixed here before any Phase 06 experiment ran. Where a detail has
to change once the code exists, the change is logged under its item, with the
reason, before that item's results are looked at.

The four items are one line of work plus a side experiment. 6.1 builds
opponents that play like the recorded players, 6.2 makes them adapt, and 6.4
trains chasers against a population of them to test transfer to a kind of
player never seen in training. 6.3 is separate: the Phase 05 controller turned
on the level generator.

Interpretation, stated because the roadmap is terse: "behavioural cloning from
the telemetry" clones the *players* in the telemetry. The telemetry records
what players did; it holds nothing about a chaser worth copying.

### 6.1 Behavioural cloning of players

- Data: the Phase 04 telemetry and its player split. Train on the 104 training
  players (four families), stop on the 24 validation players, score on the 32
  test players. The held-out family has no data by design, so it cannot be
  cloned and is not part of 6.1.
- A decision every 4 frames, like the chaser. The action is sprint held or not,
  times the first of dash, shoot or jump started in those frames (or none):
  8 classes.
- Input: the 112 window features of the Phase 04 gradient-boosting model (the
  last 30 frames of perception and actions), the player's own last 8
  decisions, and the family as a one-hot. A small MLP trained with unweighted
  cross-entropy: a clone should reproduce how often actions happen, not
  over-produce rare ones. Early stopping on validation log-loss.
- Baselines: the family's action frequencies; repeating the last decision.
- Open loop, on the test players: log-loss, accuracy, macro-F1.
- **Closed loop, the real test**, because small per-decision errors compound
  once a clone's actions change what it sees next. Each test player is cloned
  with its family and plays its own three recorded world seeds against the
  scripted chaser, 60 s cap, sampling actions from the policy. Compared with
  the real test players, per family: survival, and jumps, dashes, shots and
  hits per minute.
- **Criterion:** a family-metric pair passes when the clones' median lies inside
  the real test players' interquartile range. With 16 or more of the 20 pairs
  (4 families x 5 metrics) the clones count as usable opponents; with fewer,
  6.4 still runs and reports them as a weak population.
- *Change logged before results.* Actions are 12, not 8: sprint held or not,
  jump held or not, and a tap of none, dash or shoot. The 8-class version could
  not hold jump while dashing or shooting, and jump height depends on how long
  jump is held, so its clones would have fallen short of gaps for a reason
  unrelated to cloning. Within a block, sprint counts as held if held for most
  of it; jump and taps count if held at all, and dash wins over shoot.

### 6.2 Fine-tuning a clone with RL

- Environment: the player is the agent, with the same 8 actions and decision
  rate, against the scripted chaser, all abilities, 60 s cap.
- Reward per decision: + seconds survived (4/60), − 0.5 per hit taken, − 5 on
  death.
- PPO: clip 0.2, GAE λ 0.95, γ 0.99, learning rate 3e-4, 4 epochs of
  512-decision minibatches per 4,096-decision rollout. 1,000 episodes per
  policy, 5 seeds, training families in rotation, world seeds from 9,000,000.
- Conditions: `bc` (the 6.1 clone, not trained further), `rl_scratch` (the same
  network from a random start, no penalty), `bc_rl` (starting from the clone,
  with a KL penalty of β = 0.1 towards it).
- Evaluation: frozen policies, 25 episodes per training family on world seeds
  from 9,500,000.
- **Questions, in order.** (1) Warm start: does `bc_rl` survive longer than
  `rl_scratch` after the same budget? Bootstrap CI on the difference and seeds
  beating. (2) Human-likeness: is `bc_rl` closer to the real players than
  `rl_scratch`, measured as the mean absolute standardised difference of the
  five closed-loop rates from 6.1? (3) Does fine-tuning make the clone survive
  longer than `bc`?
- On cold start (4.11): read here as the RL cold start, an agent that begins
  random, rather than the player model's missing history, which 4.11 already
  handles. A clone is a starting policy that already plays.
- *Changes logged before results.* (1) The opponent is the frozen 4.10
  `dqn_history` chaser (seed 0) and episodes are capped at 120 s, not the
  scripted chaser at 60 s. In a four-episode smoke test against the scripted
  chaser a nearly untrained policy already reached the 60 s cap in half its
  episodes, so survival would have been censored at the cap and question (1)
  could not be answered; test players survive about 32 s against this chaser.
  (2) Human-likeness uses the three action rates only (jumps, dashes and shots
  per minute): survival and hit rate depend on the opponent, and the real
  players were recorded against a different one. It is computed per policy
  seed, and compared across seeds. (3) Actions are sampled from the policy in
  training and in evaluation for every condition.
- *Correction logged after results.* The human-likeness distance divides each
  difference by the real players' SD for that family and metric. Real dashers
  never shoot, so that SD is 0, and the implementation floored it at 1e-6: any
  shooting by a dasher policy became a distance in the hundreds of thousands,
  and that one pair decided the metric. A standardised difference from an SD of
  0 is undefined, so the pair is dropped, leaving 11 of the 12 family-metric
  pairs. As a check, the distance is also reported with each rate standardised
  by its SD across all real test players. Because this was found after the
  results were seen, the unrepaired number stays in the log as well; all three
  versions order the conditions the same way, with intervals far from 0.

### 6.3 Skill-conditioned level generation

- The generator's chunk difficulty (from distance, 0–8) gains an offset,
  clamped to the same range. It sets gap frequency and width, platforms,
  obstacle count and the spike share; the threats are untouched.
- Controller: exactly the 5.4 predictive flow controller (band, gain 0.02,
  limits ±4, a 30 s feed-forward correction with gain 0.3), fitted on Phase 05
  data and not tuned for levels. Chunks are built a screen or two ahead, so it
  acts a few seconds late.
- A/B as in 5.5, with new players and seeds: 20 players per family (profile
  seeds from 3000), 3 sessions each, world seeds from 8,000,000, a 3-minute cap.
  Conditions `off`, `predictive` (threats, as in 5.5), `level`, and `both`
  (threats and levels, each with its own controller).
- **Criterion:** `level` is credited if the across-player standard deviation of
  survival shrinks against `off`, with a paired player-bootstrap CI below 1.
  That is the roadmap's 5.5 criterion, which the threat controller did not
  meet. Hit-rate spread, runs in the band and runs reaching the cap are
  reported alongside, as in 5.5.

### 6.4 Population and self-play training

- Chaser: `dqn_history`, the 4.10 winner, same configuration, 5 seeds, 1,000
  episodes, 60 s training cap.
- Training opponents, by condition:
  - `archetypes`: the 104 training archetypes, i.e. the 4.10 `dqn_history`
    policies.
  - `clones`: the 6.1 clones of the four training families.
  - `population`: archetypes, clones and 6.2 `bc_rl` players in rotation.
  - `self_play`: three generations. Each trains the chaser for a third of the
    budget against the current pool, then fine-tunes a new `bc_rl` player
    against that frozen chaser and adds it to the pool, which starts as
    archetypes and clones.
- Evaluation: frozen chasers against the Phase 04 test players (100 episodes,
  60 s cap, as in 4.10) and against the held-out panickers (100 episodes with a
  **120 s cap**; the 60 s cap censored 64–83% of held-out episodes in 4.10). The
  `archetypes` policies are re-evaluated under the same caps.
- **Primary:** held-out survival for `population` and `self_play` against
  `archetypes`, lower being better, with a bootstrap CI, seeds beating and the
  share reaching the cap. **Secondary:** on the test players no condition should
  be more than 2 s worse than `archetypes` (upper CI bound below +2 s).
- *Details fixed before the run.* Each player group holds 104 players, as many
  as there are training archetypes, and training episodes take the groups in
  turn. Clone and fine-tuned groups cycle the four training families, each
  player with its own sampling seed; the fine-tuned group draws on all five 6.2
  `bc_rl` policies. In `self_play` the 1,000 chaser episodes split 334/333/333
  across generations; a new `bc_rl` player is fine-tuned for 333 episodes (120 s
  cap, world seeds from 9,200,000) after each of the first two generations
  only, since a player trained after the last would never be played against.
  Learning curves are the survival of the chasers' own training episodes,
  averaged per 50.

## Phase 07: deliverables

Fixed before the 6.4 results existed.

- **Master ablation table (7.2)**, `python -m phantom.claims`. One row per claim
  the report makes, phrased as the hypothesis the roadmap posed. The verdict is
  decided by rule. *Supported* means the 95% CI excludes no effect in the
  claimed direction, or a pre-registered count is met. *Opposite* means it
  excludes no effect the other way. Otherwise the claim is *not supported*. A
  difference that excludes no effect is *inconclusive* when more than half the
  episodes of either condition reached the episode cap. Measurements without a
  test, such as ICCs or the speed-up, are *descriptive*. A claim whose result
  file is missing is *pending*, not dropped.
- **Reproducibility (7.1)**, `python -m phantom.reproduce --check`. This
  rebuilds every table and figure from the committed logs and fails if a table
  differs from git. Figures are compared but do not fail the check, since
  renderer and font versions move pixels without moving numbers. `--full` reruns
  the experiments in dependency order first.
- **Demo (7.5)**, `python -m phantom.demo`. It shows one 4.10 evaluation
  episode, with the `dqn_history` chaser (policy seed 0) beside the scripted
  chaser, against the same test player on the same level. The level is the one
  where both chasers' survival is closest to their own medians, by the sum of
  absolute standardised distances. Each replay must reproduce its logged steps,
  survival, contacts and stuns, both before it is drawn and after.

## Limitations

These bound what the current numbers can support.

1. **Scripted players.** Phases 01–03 are measured against the single
   `sprinter` player. Phase 04 uses five families with held-out players and
   a held-out family, but the archetypes were written for this project: how
   much structure a history model can find in them is a design choice.
   Human recordings (`--record`) are the external check, and none have been
   collected yet.
2. **Five seeds is the roadmap's minimum, not a comfortable number.** Bootstrap
   CIs across five points are wide, which is why the per-seed table is reported
   rather than only the pooled interval.
3. **Episodes within one policy are not independent.** They share a policy, so
   the pooled test answers "is this policy better on these levels" rather than
   "is this training procedure better in general". The per-seed table is the
   closer answer to the second question.
4. **No hyperparameter search.** Defaults throughout. The comparison is against
   a scripted baseline that was also not tuned, so neither side has an
   advantage, but neither is at its best.
5. **The scripted baseline is my own.** It reproduces the original game's
   behaviour in the shared action space, but a better-written rule-based chaser
   might beat the learner. The baseline's weaknesses are visible in the logs: it
   never jumps.
6. **Player data was recorded against the scripted chaser.** A learned chaser
   changes how players move, so in the 4.10 ablation the player model runs on
   a distribution it was not trained on.
7. **The player model transfers poorly to the held-out family** (macro-F1 0.37
   against 0.58 on seen families). A 4.10 effect on the held-out family should
   be expected to be weaker than on test players, for that reason alone.
8. **The DDA controller is untuned.** Its gain and limits were set once, before
   the A/B test. Offsets stayed near ±1 and the least pressured family
   (panickers) stayed below the band, so a stronger gain is likely to do more;
   it must be tuned on players other than the evaluation players.
9. **DDA met a weaker criterion than the roadmap's.** The spread of hit rates
   across players shrank significantly with the regressor (ratio 0.71), and
   not with feedback alone (0.98); the spread of survival time — the roadmap's
   criterion — did not shrink significantly (0.85 [0.66, 1.07]).
10. **The flow band is a proxy.** It is what a typical scripted player
    experiences on the shipped game. Whether it corresponds to flow, or to fun,
    needs human players.
11. **Every phase was re-run after the game changed.** Phases 02–05 were first
    run on the game as of commit `0e1f018`. The level-generation fixes (`7c44d1c`,
    `1fa2302`) and the game-review rebalance (`8283a53` onwards) changed what
    they measured, so all of them were regenerated on the rebalanced game.
    Some findings moved: Double DQN no longer beats the scripted chaser on
    survival (−0.82 s, CI includes 0; it was −2.28 s), tabular now beats Double
    DQN, feedback-only DDA no longer narrows hit rates, and distance per minute
    became more repeatable than hits per minute. The earlier numbers are
    reproducible from `0e1f018`.
12. **The held-out family comparison in 4.10 is censored.** Panickers reach the
    60 s episode cap in 64–83% of held-out episodes against the learned chasers,
    so survival there bunches at the cap. The model-over-history difference on
    that family (−2.01 s, negligible effect, 3 of 5 policies) needs a longer cap
    before it can be called a result. On the test players, where the model adds
    nothing over history, only 3–6% of episodes reach the cap.
13. **The DDA survival-spread result depends on the player sample.** The
    predictive threat controller's survival SD ratio was 0.85 [0.66, 1.07] on
    the 5.5 evaluation players and 0.76 [0.57, 0.98] on the 6.3 players, two
    draws of 100 new players from the same families. The intervals overlap
    heavily; the honest reading is that the controller probably narrows
    survival a little and 100 players cannot settle it.
14. **The 6.2 style distance was repaired after its results were seen.** Real
    dashers never shoot, so one of its 12 standardised differences divided by
    an SD of 0. The repair drops that pair. The unrepaired number and a
    pooled-SD version are kept beside it, and all three agree on the ordering.
    That agreement is why the repair is safe to report, but it is still a
    change made with the results in view.
15. **The simulated players are not the players.** Clones pass 11 of 20
    closed-loop checks (6.1). Fine-tuned players survive about 21 s longer
    against the 4.10 chaser than the real test players do (6.2). Anything
    trained against them (6.4) is trained against opponents that differ from
    the archetypes in known ways.
16. **6.4 fixed the censoring for one chaser only.** Under the 120 s cap only
    2–11% of held-out episodes are capped. But only `dqn_history` policies were
    re-scored under it, so the 4.10 player-model comparison on the held-out
    family (limitation 12) is still unsettled. The population result is also
    tied to this population: two of its three groups were imitations known to
    differ from the archetypes, so it does not show that a population built
    closer to the unseen players would fail.
