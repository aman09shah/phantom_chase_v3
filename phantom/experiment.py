"""Multi-seed experiments with a fixed evaluation protocol (roadmap 2.4-2.8).

A single training run tells you almost nothing: RL results vary enough between
seeds that one run can show whatever you hoped it would.  This trains several
independent policies, evaluates each under identical conditions, and writes
every episode to disk so the report is generated from data rather than typed.

    python -m phantom.experiment --out results/phase02
    python -m phantom.experiment --out results/smoke --episodes 100 --seeds 2

Each policy's logs are saved as soon as it finishes, so an interrupted run can
pick up where it stopped with ``--resume``.

The protocol below is the whole of roadmap 2.8, stated in code so it cannot
drift from what the report claims was done.
"""

import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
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
from phantom.players.context import HistoryContext, ModelContext, make_context
from phantom.players.dataset import HOLDOUT_FAMILY, split_players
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


def _dqn_history(config, seed, actions):
    """Roadmap 4.10 control: DQN plus frames since the player's last actions."""
    return DQNAgent(len(actions), config.dqn, action_names=actions, seed=seed,
                    context_names=HistoryContext.names)


def _dqn_pm(config, seed, actions):
    """Roadmap 4.9: DQN plus a player model's next-action probabilities."""
    return DQNAgent(len(actions), config.dqn, action_names=actions, seed=seed,
                    context_names=ModelContext.names)


AGENTS = {"tabular": _tabular, "dqn": _dqn, "dqn_vanilla": _dqn_vanilla,
          "dqn_history": _dqn_history, "dqn_pm": _dqn_pm}

# The player history each learner observes (roadmap 4.9); absent means none.
CONTEXTS = {"dqn_history": "history", "dqn_pm": "model"}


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
    player: str = "sprinter"             # a runner policy, or "archetypes"
    max_steps: int = 3600

    # Phase 04.  With player="archetypes" the chaser trains against the players
    # the player model trained on, is monitored on its validation players, and
    # is scored on its test players (eval_episodes) and on the held-out family
    # (holdout_episodes).  The player model's own split, so neither the model
    # nor the chaser has seen anyone it is scored against.
    player_model: str = None             # checkpoint for the "model" context
    archetype_per_family: int = 40
    holdout_family: str = HOLDOUT_FAMILY
    holdout_episodes: int = 0

    def train_seeds(self):
        return [self.train_seed_base + i for i in range(self.train_episodes)]

    def eval_seeds(self):
        return [self.eval_seed_base + i for i in range(self.eval_episodes)]

    def monitor_seeds(self):
        return [self.monitor_seed_base + i for i in range(self.curve_episodes)]

    def holdout_seeds(self):
        # The same levels the test players get, so the two scored groups differ
        # in who is playing and nothing else.
        return [self.eval_seed_base + i for i in range(self.holdout_episodes)]


# ---------------------------------------------------------------------------
# running one condition
# ---------------------------------------------------------------------------

def player_pools(protocol):
    """``{split: [PlayerProfile]}`` under the archetype protocol, else None.

    Built with the player model's own split function over the same profiles, so
    the chaser's train / val / test / holdout players are exactly the model's.
    """
    if protocol.player != "archetypes":
        return None
    from phantom.players.archetypes import sample_profiles
    profiles = sample_profiles(per_family=protocol.archetype_per_family)
    split = split_players([{"player_id": p.player_id, "family": p.family} for p in profiles],
                          protocol.holdout_family)
    pools = {}
    for profile in profiles:
        pools.setdefault(split[profile.player_id], []).append(profile)
    return pools


def players_for(pools, which):
    """Fresh player objects for one split, or None outside the archetype protocol.

    Fresh per use: a player's randomness is seeded by how many episodes that
    object has played, so sharing one between training and evaluation would
    make the evaluation depend on how long training ran.
    """
    if pools is None:
        return None
    from phantom.players.archetypes import ArchetypePlayer
    return [ArchetypePlayer(profile) for profile in pools[which]]


def make_env(config, protocol, condition=None):
    if protocol.player == "archetypes":
        player = None                        # set per episode from a pool
    elif protocol.player == "random":
        player = random_policy(seed=0)
    else:
        player = POLICIES[protocol.player]
    kind = CONTEXTS.get(condition)
    context = make_context(kind, protocol.player_model) if kind else None
    return ChaseEnv(config, player_policy=player, context=context)


def evaluate(controller, env, seeds, players=None):
    """Run a frozen policy over a fixed list of world seeds.

    With ``players``, episode *i* is played by ``players[i % len(players)]`` and
    its row records who that was.
    """
    rows = []
    for i, seed in enumerate(seeds):
        player = players[i % len(players)] if players else None
        if player is not None:
            env.player_policy = player
        row = run_eval_episode(env, controller, seed=seed)
        if player is not None:
            row["player_id"] = player.profile.player_id
            row["family"] = player.profile.family
        rows.append(row)
    return rows


def train_one(condition, agent_seed, protocol, config, on_progress=None):
    """Train one policy of one condition, sampling the learning curve as it goes.

    Curve points come from a *frozen copy* evaluated on the monitoring pool, so
    measuring never perturbs the run being measured.
    """
    env = make_env(config, protocol, condition)
    actions = game.ChaserEnemy.ACTIONS
    learner = AGENTS[condition](config, agent_seed, actions)
    pools = player_pools(protocol)
    train_players = players_for(pools, "train")

    curve = []
    monitor_seeds = protocol.monitor_seeds()

    def sample_curve(episode):
        snapshot = learner.frozen_copy(seed=agent_seed)
        rows = evaluate(FrozenPolicy(snapshot), env, monitor_seeds,
                        players_for(pools, "val"))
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
        if train_players:
            env.player_policy = train_players[(i - 1) % len(train_players)]
        run_training_episode(env, learner, seed=seed)
        if i % protocol.curve_every == 0:
            sample_curve(i)
            if on_progress:
                on_progress(agent_seed, i, curve[-1])

    return learner, curve


# ---------------------------------------------------------------------------
# the experiment
# ---------------------------------------------------------------------------

def _check_player_model_split(protocol, pools):
    """The chaser's players must be the player model's players, split the same way.

    Players are shuffled into splits within each family, so a model trained on a
    different number of players per family has different people in every split,
    and the chaser would be scored against players the model trained on.  The
    documented data command once collected 30 players per family where the
    experiment samples 40; nothing caught it.
    """
    if not (protocol.player_model and pools):
        return
    from phantom.players import models
    trained = getattr(models.load_player_model(protocol.player_model), "meta", {}).get("players")
    if trained is None:
        raise ValueError(f"{protocol.player_model} does not record which players it trained on: "
                         f"retrain it with python -m phantom.players.evaluate")
    chaser = {which: sorted(p.player_id for p in profiles) for which, profiles in pools.items()}
    model = {which: sorted(ids) for which, ids in trained.items()}
    if model != chaser:
        counts = lambda split: {w: len(ids) for w, ids in sorted(split.items())}
        raise ValueError(f"{protocol.player_model} was trained on different players than this "
                         f"experiment uses (model {counts(model)}, experiment {counts(chaser)}): "
                         f"collect telemetry with --per-family {protocol.archetype_per_family}")


# A worker that dies -- killed, or out of memory -- breaks the whole process pool
# and every policy still running in it.  Runs are fully seeded, so retrying the
# unfinished ones changes the wall clock and nothing else.
POOL_RETRIES = 2


def _run_fingerprint(protocol, config):
    """Everything a finished policy's results depend on.

    The protocol, the config, the code (the game and this package) and the
    player-model file.  A resumed run reuses a saved policy only when all of it
    is unchanged, so retraining a model or editing the game can never quietly
    mix old results with new.
    """
    code = hashlib.sha256()
    for path in [Path(game.__file__)] + sorted(Path(__file__).resolve().parent.rglob("*.py")):
        code.update(path.read_bytes())
    model = (hashlib.sha256(Path(protocol.player_model).read_bytes()).hexdigest()
             if protocol.player_model else None)
    return json.loads(json.dumps({"protocol": asdict(protocol), "config": asdict(config),
                                  "code": code.hexdigest(), "player_model": model}, default=str))


def _task_path(out, task):
    return Path(out) / "tasks" / f"{task[0]}_seed_{task[1]}.json"


def _save_finished(out, task, result, fingerprint):
    """Write one policy's logs the moment it finishes."""
    curves, episodes, holdout, message = result
    path = _task_path(out, task)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fingerprint": fingerprint, "curves": curves, "episodes": episodes,
                               "holdout": holdout, "message": message}), encoding="utf-8")
    os.replace(tmp, path)


def _load_finished(out, tasks, fingerprint):
    """Policies an earlier run of exactly this experiment already finished."""
    results = {}
    for task in tasks:
        path = _task_path(out, task)
        if not path.exists():
            continue
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("fingerprint") == fingerprint:
            results[task] = (saved["curves"], saved["episodes"], saved["holdout"],
                             saved["message"] + "  (resumed)")
    return results


def _run_learner(condition, agent_seed, protocol, config, out_dir):
    """Train, save and evaluate one policy.  Top-level so worker processes can run it."""
    t0 = time.perf_counter()
    learner, curve = train_one(condition, agent_seed, protocol, config)

    suffix = ".json" if hasattr(learner, "q_table") else ".pt"
    learner.save(Path(out_dir) / "policies" / f"{condition}_seed_{agent_seed}{suffix}",
                 run_config=config)

    frozen = FrozenPolicy(learner.frozen_copy(seed=agent_seed))
    env = make_env(config, protocol, condition)
    pools = player_pools(protocol)
    tag = {"condition": condition, "agent_seed": agent_seed}
    episodes = [{**tag, **row} for row in
                evaluate(frozen, env, protocol.eval_seeds(), players_for(pools, "test"))]
    holdout = []
    if pools and protocol.holdout_episodes:
        holdout = [{**tag, **row} for row in
                   evaluate(frozen, env, protocol.holdout_seeds(), players_for(pools, "holdout"))]

    size = (f"{len(learner.q_table)} states" if hasattr(learner, "q_table")
            else f"{learner.updates:,} updates")
    message = (f"  {condition} seed {agent_seed}: {protocol.train_episodes} episodes "
               f"in {time.perf_counter() - t0:.1f}s, {size}")
    return [{"condition": condition, **point} for point in curve], episodes, holdout, message


def run_experiment(protocol=None, config=None, out_dir="results/phase02",
                   resamples=10_000, stats_seed=0, pairs=None, verbose=True, jobs=1,
                   resume=False):
    protocol = protocol or Protocol()
    config = config or RunConfig(run_id="phase02")
    owned = {}
    if protocol.player == "archetypes":
        from phantom.players.archetypes import ALL_ABILITIES
        owned = dict(ALL_ABILITIES)
    config.sim = SimConfig(seed=protocol.train_seed_base, max_steps=protocol.max_steps,
                           owned_abilities=owned)

    out = Path(out_dir)
    (out / "policies").mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    episodes, holdout, curves = [], [], []
    pools = player_pools(protocol)
    _check_player_model_split(protocol, pools)

    def log(msg):
        if verbose:
            print(msg, flush=True)

    # --- learners: one independent policy per condition per agent seed ----
    # Every run is independent and fully seeded, so running them in parallel
    # changes the wall clock and nothing else; results are gathered back into
    # sequential order before anything is written.
    tasks = [(c, s) for c in protocol.conditions for s in protocol.agent_seeds]
    fingerprint = _run_fingerprint(protocol, config)
    results = _load_finished(out, tasks, fingerprint) if resume else {}
    if results:
        log(f"  resuming: {len(results)} of {len(tasks)} policies already trained")

    def finish(task, result):
        results[task] = result
        _save_finished(out, task, result, fingerprint)
        log(result[3])

    for attempt in range(POOL_RETRIES + 1):
        pending = [t for t in tasks if t not in results]
        if not pending:
            break
        if jobs <= 1 or len(pending) == 1:
            for c, s in pending:
                finish((c, s), _run_learner(c, s, protocol, config, str(out)))
            break
        try:
            with ProcessPoolExecutor(max_workers=min(jobs, len(pending))) as pool:
                futures = {pool.submit(_run_learner, c, s, protocol, config, str(out)): (c, s)
                           for c, s in pending}
                for future in as_completed(futures):
                    finish(futures[future], future.result())
        except BrokenProcessPool as error:
            if attempt == POOL_RETRIES:
                raise RuntimeError(
                    f"worker processes kept dying ({error}); {len(results)} of {len(tasks)} "
                    f"policies are saved under {out / 'tasks'}: rerun with --resume") from error
            log(f"  a worker process died; retrying the {len(tasks) - len(results)} "
                f"unfinished policies")
    for task in tasks:
        task_curves, task_episodes, task_holdout, _ = results[task]
        curves += task_curves
        episodes += task_episodes
        holdout += task_holdout

    # --- baselines, scored on exactly the same seeds and players ----------
    env = make_env(config, protocol)
    baselines = [("random", s, RandomChaser(len(game.ChaserEnemy.ACTIONS), seed=s))
                 for s in protocol.agent_seeds]
    baselines.append(("scripted", None, game.ScriptedChaser()))
    for name, seed, controller in baselines:
        tag = {"condition": name, "agent_seed": seed}
        episodes += [{**tag, **row} for row in
                     evaluate(controller, env, protocol.eval_seeds(), players_for(pools, "test"))]
        if pools and protocol.holdout_episodes:
            holdout += [{**tag, **row} for row in
                        evaluate(controller, env, protocol.holdout_seeds(),
                                 players_for(pools, "holdout"))]
    log(f"  baselines: random x {len(protocol.agent_seeds)} seeds, scripted")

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
    if holdout:
        # The held-out family answers a different question, so it gets its own
        # files rather than being pooled into the headline comparison.
        _write_jsonl(out / "episodes_holdout.jsonl", holdout)
        holdout_comparisons = compare_conditions(holdout, pairs=pairs,
                                                 resamples=resamples, seed=stats_seed)
        (out / "comparisons_holdout.json").write_text(
            json.dumps(holdout_comparisons, indent=2), encoding="utf-8")

    summary = {
        "out_dir": str(out),
        "wall_seconds": round(elapsed, 1),
        "eval_episodes_total": len(episodes),
        "holdout_episodes_total": len(holdout),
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
    # Roadmap 4.10: the model against plain history says whether the model
    # contributes more than a clock.
    if {"dqn_pm", "dqn_history"} <= set(learners) and learners[0] != "dqn_history":
        pairs.append(("dqn_pm", "dqn_history"))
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
    ap.add_argument("--player", choices=sorted(POLICIES) + ["archetypes"],
                    default=Protocol.player)
    ap.add_argument("--player-model", help="player-model checkpoint, needed by dqn_pm")
    ap.add_argument("--holdout-episodes", type=int, default=Protocol.holdout_episodes)
    ap.add_argument("--max-steps", type=int, default=Protocol.max_steps)
    ap.add_argument("--jobs", type=int, default=1,
                    help="train independent policies in parallel processes")
    ap.add_argument("--conditions", default=",".join(Protocol.conditions),
                    help=f"comma-separated learners to train from {sorted(AGENTS)}")
    ap.add_argument("--resamples", type=int, default=10_000)
    ap.add_argument("--resume", action="store_true",
                    help="reuse policies an interrupted run of this exact experiment finished")
    args = ap.parse_args(argv)

    conditions = tuple(c.strip() for c in args.conditions.split(",") if c.strip())
    unknown = [c for c in conditions if c not in AGENTS]
    if unknown:
        raise SystemExit(f"unknown conditions {unknown}; choose from {sorted(AGENTS)}")
    if "dqn_pm" in conditions and not args.player_model:
        raise SystemExit("dqn_pm needs --player-model")

    protocol = Protocol(train_episodes=args.episodes,
                        agent_seeds=tuple(range(args.seeds)),
                        eval_episodes=args.eval_episodes,
                        curve_every=args.curve_every,
                        curve_episodes=args.curve_episodes,
                        conditions=conditions,
                        player=args.player,
                        player_model=args.player_model,
                        holdout_episodes=args.holdout_episodes,
                        max_steps=args.max_steps)

    print(f"protocol: {len(conditions)} conditions {list(conditions)} x "
          f"{args.seeds} agent seeds x {args.episodes} episodes, "
          f"{args.eval_episodes} held-out eval episodes each", flush=True)
    summary = run_experiment(protocol, out_dir=args.out, resamples=args.resamples,
                             jobs=args.jobs, resume=args.resume)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    _main()
