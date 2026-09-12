"""Multi-seed experiments with a fixed evaluation protocol (roadmap 2.4-2.8).

A single training run tells you almost nothing: RL results vary enough between
seeds that one run can show whatever you hoped it would.  This trains several
independent policies, evaluates each under identical conditions, and writes
every episode to disk so the report is generated from data rather than typed.

    python -m phantom.experiment --out results/phase02
    python -m phantom.experiment --out results/smoke --episodes 100 --seeds 2

The protocol below is the whole of roadmap 2.8, stated in code so it cannot
drift from what the report claims was done.
"""

import argparse
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from phantom import stats
from phantom.agents.baselines import FrozenPolicy, RandomChaser
from phantom.agents.dqn import DQNAgent
from phantom.agents.tabular import TabularQLearner
from phantom.config import DQNConfig, RunConfig, SimConfig
from phantom.envs.chase_env import ChaseEnv
from phantom.headless import game
from phantom.rollout import run_eval_episode, run_training_episode
from phantom.runner import POLICIES, random_policy

# Metrics where a *smaller* number means a better chaser.
LOWER_IS_BETTER = {"sim_seconds", "decisions_to_first_contact",
                   "mean_pursuit_distance", "player_distance"}

# The headline metric.  Player survival time is always defined, is the outcome
# a player would actually notice, and unlike time-to-first-contact it is never
# censored — an episode where the chaser never lands a hit still has a survival
# time, whereas its time-to-first-contact is missing, and dropping those
# episodes would flatter the worst policies most.
PRIMARY_METRIC = "sim_seconds"

# `contacts` stays in the episode log as raw data but is not reported: it
# saturates at the player's death threshold and says almost nothing about chase
# quality.  `contacts_per_minute` is the same event expressed as a rate.
REPORTED_METRICS = ("sim_seconds", "return", "mean_pursuit_distance",
                    "contacts_per_minute", "decisions_to_first_contact")

# Conditions that do not train; everything else in a run is a learner.
BASELINES = ("scripted", "random")


def _tabular(config, seed, actions):
    return TabularQLearner(len(actions), config.agent, action_names=actions, seed=seed)


def _dqn(config, seed, actions):
    return DQNAgent(len(actions), config.dqn, action_names=actions, seed=seed)


def _dqn_vanilla(config, seed, actions):
    """Roadmap 3.7: the same network with Double Q-learning switched off."""
    cfg = DQNConfig(**{**vars(config.dqn), "double": False})
    return DQNAgent(len(actions), cfg, action_names=actions, seed=seed)


AGENTS = {"tabular": _tabular, "dqn": _dqn, "dqn_vanilla": _dqn_vanilla}


@dataclass
class Protocol:
    """The evaluation protocol.  Fixed before looking at results, by design.

    Three disjoint pools of world seeds:

    * **training** — what the agent learns on.
    * **monitoring** — the learning-curve points. Held out from training, but
      looked at repeatedly during a run, so it cannot also serve as the test
      set without leaking the choice of when to stop.
    * **evaluation** — touched once, at the end, for the reported numbers.

    Pools are spaced far apart rather than adjacent so that widening one can
    never silently overlap another.
    """

    train_episodes: int = 1000
    agent_seeds: tuple = (0, 1, 2, 3, 4)          # >= 5 per roadmap 2.4

    train_seed_base: int = 0
    monitor_seed_base: int = 2_000_000
    eval_seed_base: int = 1_000_000

    eval_episodes: int = 100
    curve_every: int = 50
    curve_episodes: int = 20

    conditions: tuple = ("tabular",)     # which learners to train; see AGENTS
    player: str = "sprinter"
    max_steps: int = 3600

    def train_seeds(self):
        return [self.train_seed_base + i for i in range(self.train_episodes)]

    def eval_seeds(self):
        return [self.eval_seed_base + i for i in range(self.eval_episodes)]

    def monitor_seeds(self):
        return [self.monitor_seed_base + i for i in range(self.curve_episodes)]


# ---------------------------------------------------------------------------
# running one condition
# ---------------------------------------------------------------------------

def make_env(config, protocol):
    player = (random_policy(seed=0) if protocol.player == "random"
              else POLICIES[protocol.player])
    return ChaseEnv(config, player_policy=player)


def evaluate(controller, env, seeds):
    """Run a frozen policy over a fixed list of world seeds."""
    return [run_eval_episode(env, controller, seed=seed) for seed in seeds]


def train_one(condition, agent_seed, protocol, config, on_progress=None):
    """Train one policy of one condition, sampling the learning curve as it goes.

    Curve points come from a *frozen copy* evaluated on the monitoring pool, so
    measuring never perturbs the run being measured.
    """
    env = make_env(config, protocol)
    actions = game.ChaserEnemy.ACTIONS
    learner = AGENTS[condition](config, agent_seed, actions)

    curve = []
    monitor_seeds = protocol.monitor_seeds()

    def sample_curve(episode):
        snapshot = learner.frozen_copy(seed=agent_seed)
        rows = evaluate(FrozenPolicy(snapshot), env, monitor_seeds)
        point = {"agent_seed": agent_seed, "episode": episode,
                 "epsilon": round(learner.epsilon, 5),
                 "states_visited": (len(learner.q_table)
                                    if hasattr(learner, "q_table") else None)}
        for metric in REPORTED_METRICS:
            values = [r[metric] for r in rows if r.get(metric) is not None]
            point[metric] = round(sum(values) / len(values), 4) if values else None
        curve.append(point)

    sample_curve(0)                                   # untrained, the honest zero
    for i, seed in enumerate(protocol.train_seeds(), start=1):
        run_training_episode(env, learner, seed=seed)
        if i % protocol.curve_every == 0:
            sample_curve(i)
            if on_progress:
                on_progress(agent_seed, i, curve[-1])

    return learner, curve


# ---------------------------------------------------------------------------
# the experiment
# ---------------------------------------------------------------------------

def run_experiment(protocol=None, config=None, out_dir="results/phase02",
                   resamples=10_000, stats_seed=0, pairs=None, verbose=True):
    protocol = protocol or Protocol()
    config = config or RunConfig(run_id="phase02")
    config.sim = SimConfig(seed=protocol.train_seed_base, max_steps=protocol.max_steps)

    out = Path(out_dir)
    (out / "policies").mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    episodes, curves = [], []
    env = make_env(config, protocol)
    eval_seeds = protocol.eval_seeds()

    def log(msg):
        if verbose:
            print(msg, flush=True)

    # --- learners: one independent policy per condition per agent seed ----
    for condition in protocol.conditions:
        for agent_seed in protocol.agent_seeds:
            t0 = time.perf_counter()
            learner, curve = train_one(condition, agent_seed, protocol, config)

            suffix = ".json" if hasattr(learner, "q_table") else ".pt"
            learner.save(out / "policies" / f"{condition}_seed_{agent_seed}{suffix}",
                         run_config=config)

            for point in curve:
                curves.append({"condition": condition, **point})
            for row in evaluate(FrozenPolicy(learner.frozen_copy(seed=agent_seed)),
                                env, eval_seeds):
                episodes.append({"condition": condition,
                                 "agent_seed": agent_seed, **row})

            size = (f"{len(learner.q_table)} states" if hasattr(learner, "q_table")
                    else f"{learner.updates:,} updates")
            log(f"  {condition} seed {agent_seed}: {protocol.train_episodes} episodes "
                f"in {time.perf_counter() - t0:.1f}s, {size}")

    # --- random: the floor, also multi-seed since it has an RNG -----------
    for agent_seed in protocol.agent_seeds:
        controller = RandomChaser(len(game.ChaserEnemy.ACTIONS), seed=agent_seed)
        for row in evaluate(controller, env, eval_seeds):
            episodes.append({"condition": "random", "agent_seed": agent_seed, **row})
    log(f"  random: {len(protocol.agent_seeds)} seeds evaluated")

    # --- scripted: deterministic, so one pass over the same seeds ---------
    for row in evaluate(game.ScriptedChaser(), env, eval_seeds):
        episodes.append({"condition": "scripted", "agent_seed": None, **row})
    log("  scripted: evaluated")

    elapsed = time.perf_counter() - started

    # --- write the raw data first, then derive everything from it ---------
    _write_jsonl(out / "episodes.jsonl", episodes)
    _write_jsonl(out / "curves.jsonl", curves)
    (out / "protocol.json").write_text(json.dumps(asdict(protocol), indent=2),
                                       encoding="utf-8")
    config.save(out / "config.json")

    comparisons = compare_conditions(episodes, pairs=pairs,
                                     resamples=resamples, seed=stats_seed)
    (out / "comparisons.json").write_text(json.dumps(comparisons, indent=2),
                                          encoding="utf-8")

    summary = {
        "out_dir": str(out),
        "wall_seconds": round(elapsed, 1),
        "eval_episodes_total": len(episodes),
        "curve_points": len(curves),
        "primary_metric": PRIMARY_METRIC,
        "conditions": sorted({e["condition"] for e in episodes}),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log(f"  done in {elapsed:.1f}s -> {out}")
    return summary


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

def values_for(episodes, condition, metric, agent_seed=None):
    return [e[metric] for e in episodes
            if e["condition"] == condition
            and (agent_seed is None or e.get("agent_seed") == agent_seed)
            and e.get(metric) is not None]


def default_pairs(conditions):
    """Which comparisons a run implies.

    Every learner against every baseline — the question the project exists to
    answer — plus each later learner against the first, which is where the
    tabular-versus-DQN comparison in roadmap 3.6 comes from.
    """
    present = list(dict.fromkeys(conditions))
    learners = [c for c in present if c not in BASELINES]
    pairs = [(learner, baseline) for learner in learners
             for baseline in BASELINES if baseline in present]
    pairs += [(learner, learners[0]) for learner in learners[1:]]
    return pairs


def compare_conditions(episodes, pairs=None, resamples=10_000, seed=0, target=None):
    """Compare conditions pairwise, on every reported metric.

    The unit of analysis is the evaluation episode — one draw from the
    distribution of levels — which is the right unit for "is this policy better
    on this game".  ``per_agent_seed`` answers the different question of whether
    the *training procedure* is reliable, and is the more demanding of the two:
    five independently trained policies each beating the baseline is a stronger
    statement than one pooled p-value.
    """
    conditions = sorted({e["condition"] for e in episodes})
    if pairs is None:
        ordered = ([target] if target in conditions else []) +                   [c for c in conditions if c != target]
        pairs = default_pairs(ordered)
    pairs = [tuple(p) for p in pairs if p[0] in conditions and p[1] in conditions]

    results = {"conditions": conditions,
               "pairs": [list(p) for p in pairs],
               "metrics": {}}

    for metric in REPORTED_METRICS:
        if not any(e.get(metric) is not None for e in episodes):
            continue

        entry = {
            "lower_is_better": metric in LOWER_IS_BETTER,
            "censored": _censoring(episodes, metric),
            "conditions": {},
            "per_agent_seed": {},
            "comparisons": {},
        }

        for condition in conditions:
            entry["conditions"][condition] = stats.describe(
                values_for(episodes, condition, metric))
            seeds = sorted({e["agent_seed"] for e in episodes
                            if e["condition"] == condition and e["agent_seed"] is not None})
            if seeds:
                entry["per_agent_seed"][condition] = {
                    str(s): stats.describe(values_for(episodes, condition, metric, s))
                    for s in seeds}

        for a, b in pairs:
            values_a = values_for(episodes, a, metric)
            values_b = values_for(episodes, b, metric)
            if not values_a or not values_b:
                continue
            comparison = stats.compare(values_a, values_b, label_a=a, label_b=b,
                                       resamples=resamples, seed=seed)
            comparison["target_better"] = _is_better(comparison["difference"], metric)
            per_seed = entry["per_agent_seed"].get(a, {})
            comparison["seeds_beating_baseline"] = _seeds_beating(
                per_seed, values_b, metric)
            comparison["n_seeds"] = len(per_seed)
            entry["comparisons"][f"{a}_vs_{b}"] = comparison

        results["metrics"][metric] = entry

    return results


def _is_better(difference, metric):
    return difference < 0 if metric in LOWER_IS_BETTER else difference > 0


def _seeds_beating(per_agent_seed, baseline_values, metric):
    """How many independently trained policies beat the baseline's mean."""
    baseline_mean = sum(baseline_values) / len(baseline_values)
    return sum(1 for d in per_agent_seed.values()
               if d and _is_better(d["mean"] - baseline_mean, metric))


def _censoring(episodes, metric):
    """Fraction of episodes where this metric is undefined.

    Only ``decisions_to_first_contact`` can be missing, and it goes missing
    exactly when the chaser failed — so the rate belongs next to the number.
    """
    total = len(episodes)
    missing = sum(1 for e in episodes if e.get(metric) is None)
    return {"missing": missing, "total": total,
            "rate": round(missing / total, 4) if total else 0.0}


def _write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def load_jsonl(path):
    return [json.loads(line) for line in
            Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="results/phase02")
    ap.add_argument("--episodes", type=int, default=Protocol.train_episodes,
                    help="training episodes per agent seed")
    ap.add_argument("--seeds", type=int, default=len(Protocol.agent_seeds),
                    help="number of independently trained policies")
    ap.add_argument("--eval-episodes", type=int, default=Protocol.eval_episodes)
    ap.add_argument("--curve-every", type=int, default=Protocol.curve_every)
    ap.add_argument("--curve-episodes", type=int, default=Protocol.curve_episodes)
    ap.add_argument("--player", choices=sorted(POLICIES), default=Protocol.player)
    ap.add_argument("--conditions", default=",".join(Protocol.conditions),
                    help=f"comma-separated learners to train from {sorted(AGENTS)}")
    ap.add_argument("--resamples", type=int, default=10_000)
    args = ap.parse_args(argv)

    conditions = tuple(c.strip() for c in args.conditions.split(",") if c.strip())
    unknown = [c for c in conditions if c not in AGENTS]
    if unknown:
        raise SystemExit(f"unknown conditions {unknown}; choose from {sorted(AGENTS)}")

    protocol = Protocol(train_episodes=args.episodes,
                        agent_seeds=tuple(range(args.seeds)),
                        eval_episodes=args.eval_episodes,
                        curve_every=args.curve_every,
                        curve_episodes=args.curve_episodes,
                        conditions=conditions,
                        player=args.player)

    print(f"protocol: {len(conditions)} conditions {list(conditions)} x "
          f"{args.seeds} agent seeds x {args.episodes} episodes, "
          f"{args.eval_episodes} held-out eval episodes each", flush=True)
    summary = run_experiment(protocol, out_dir=args.out, resamples=args.resamples)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    _main()
