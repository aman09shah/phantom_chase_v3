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

## Limitations

These bound what the current numbers can support.

1. **One player archetype.** Everything is measured against `sprinter`. The
   chaser may simply have specialised to it. Held-out *archetypes* are what
   Phase 04 needs, and are the honest generalisation test.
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
