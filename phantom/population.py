"""Population and self-play training for the chaser (roadmap 6.4).

    python -m phantom.population --out results/phase06/population

Does a chaser trained against more varied players do better against a kind of
player it has never met?  Every condition trains the 4.10 winner, ``dqn_history``,
with the same configuration and budget; only its training opponents differ
(evaluation protocol, 6.4):

* ``archetypes``  -- the 104 training archetypes: the 4.10 policies, re-evaluated.
* ``clones``      -- 104 clones of the four training families (6.1).
* ``population``  -- archetypes, clones and 6.2 ``bc_rl`` players, in rotation.
* ``self_play``   -- three generations; after each of the first two, a new player
                     is fine-tuned against the chaser so far and joins the pool.

Every chaser is then scored against the Phase 04 test players (60 s cap, as in
4.10) and the held-out panickers (120 s cap, because 60 s censored most of them).
"""

import argparse
import dataclasses
import json
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

CHASER = "dqn_history"
CONDITIONS = ("archetypes", "clones", "population", "self_play")
GROUP_SIZE = 104                  # as many players per group as there are training archetypes
GENERATIONS = 3
PLAYER_EPISODES_PER_GENERATION = 333
TEST_FRAMES = 3600
HOLDOUT_FRAMES = 7200
SELF_PLAY_SEED_BASE = 9_200_000
ARCHETYPE_POLICY = "results/phase04_chase/policies/dqn_history_seed_{seed}.pt"
CLONE = "results/phase06/clone/clone.pt"
FINETUNED = "results/phase06/finetune/policies/bc_rl_seed_{seed}.pt"


# ---------------------------------------------------------------------------
# opponents
# ---------------------------------------------------------------------------

def policy_players(policies, count=GROUP_SIZE, tag="clone"):
    """``count`` players from one or more clone-format policies, families in rotation.

    Each has its own sampling seed, so two players from one policy still play
    differently.
    """
    from phantom.players.clone import TRAIN_FAMILIES, ClonePlayer
    policies = list(policies)
    return [ClonePlayer(policies[i % len(policies)], TRAIN_FAMILIES[i % len(TRAIN_FAMILIES)],
                        seed=i, player_id=f"{tag}-{i}") for i in range(count)]


def rotate(groups):
    """Interleave groups, cycling each group's members: episode *i* takes element *i*."""
    longest = max(len(g) for g in groups)
    return [g[i % len(g)] for i in range(longest) for g in groups]


def make_config(max_steps=TEST_FRAMES):
    from phantom.config import RunConfig, SimConfig
    from phantom.players.archetypes import ALL_ABILITIES
    config = RunConfig(run_id="phase06_population")
    config.sim = SimConfig(seed=0, max_steps=max_steps, owned_abilities=dict(ALL_ABILITIES))
    return config


def make_protocol(**changes):
    from phantom.experiment import Protocol
    base = dict(player="archetypes", conditions=(CHASER,), eval_episodes=100, holdout_episodes=100)
    return Protocol(**{**base, **changes})


# ---------------------------------------------------------------------------
# training
# ---------------------------------------------------------------------------

def _train_on(learner, env, players, seeds, offset, curve):
    from phantom.rollout import run_training_episode
    window = []
    for i, world in enumerate(seeds):
        env.player_policy = players[i % len(players)]
        window.append(run_training_episode(env, learner, seed=int(world))["sim_seconds"])
        episode = offset + i + 1
        if episode % 50 == 0:
            curve.append({"episode": episode, "seconds": statistics.fmean(window)})
            window = []


def train_condition(condition, seed, protocol, config, clone, finetuned=(), player_cfg=None,
                    generations=GENERATIONS, player_frames=HOLDOUT_FRAMES):
    """Train one chaser.  Returns ``(learner, curve, info)``."""
    from phantom.experiment import AGENTS, make_env, player_pools, players_for
    from phantom.headless import game

    learner = AGENTS[CHASER](config, seed, game.ChaserEnemy.ACTIONS)
    env = make_env(config, protocol, CHASER)
    archetypes = players_for(player_pools(protocol), "train")
    clones = policy_players([clone], tag="clone")
    seeds = protocol.train_seeds()
    curve, info = [], {}

    if condition == "clones":
        _train_on(learner, env, clones, seeds, 0, curve)
    elif condition == "population":
        pool = rotate([archetypes, clones, policy_players(finetuned, tag="bc_rl")])
        _train_on(learner, env, pool, seeds, 0, curve)
    elif condition == "self_play":
        from phantom.players.context import HistoryContext
        from phantom.players.finetune import ContextChaser, PPOConfig, train_ppo
        player_cfg = player_cfg or PPOConfig(episodes=PLAYER_EPISODES_PER_GENERATION)
        groups = [archetypes, clones]
        info["pool_sizes"], info["player_survival"] = [], []
        chunks = np.array_split(np.asarray(seeds), generations)
        offset = 0
        for g, chunk in enumerate(chunks):
            pool = rotate(groups)
            info["pool_sizes"].append(len(pool))
            _train_on(learner, env, pool, chunk, offset, curve)
            offset += len(chunk)
            if g == generations - 1:
                break                 # a player trained now would never be played against
            frozen = learner.frozen_copy(seed=seed)
            player, player_curve = train_ppo(
                clone, "bc_rl", seed=seed, cfg=player_cfg, max_frames=player_frames,
                chaser=lambda: ContextChaser(frozen, HistoryContext()),
                seed_base=SELF_PLAY_SEED_BASE + g * 100_000)
            info["player_survival"].append(player_curve[-1]["seconds"] if player_curve else None)
            groups.append(policy_players([player], tag=f"self_play_g{g}"))
    else:
        raise ValueError(f"{condition!r} is not trained here; choose from {CONDITIONS[1:]}")
    return learner, curve, info


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------

def evaluate_chaser(agent, seed, protocol, config, holdout_frames=HOLDOUT_FRAMES):
    """``(test_rows, holdout_rows)`` for a frozen, greedy chaser."""
    from phantom.agents.baselines import FrozenPolicy
    from phantom.experiment import evaluate, make_env, player_pools, players_for

    pools = player_pools(protocol)
    controller = FrozenPolicy(agent)
    test_env = make_env(config, protocol, CHASER)
    long_config = dataclasses.replace(config, sim=dataclasses.replace(config.sim, max_steps=holdout_frames))
    holdout_env = make_env(long_config, protocol, CHASER)
    test = evaluate(controller, test_env, protocol.eval_seeds(), players_for(pools, "test"))
    holdout = evaluate(controller, holdout_env, protocol.holdout_seeds(), players_for(pools, "holdout"))
    for rows, cap in ((test, config.sim.max_steps), (holdout, holdout_frames)):
        for r in rows:
            r["cap_frames"] = cap
            r["capped"] = not r["player_died"]
    return test, holdout


def _task(task):
    import torch
    torch.set_num_threads(1)
    from phantom.agents.dqn import DQNAgent
    from phantom.headless import game
    from phantom.players.clone import ClonePolicy

    condition, seed, out = task
    start = time.perf_counter()
    protocol, config = make_protocol(), make_config()
    curve, info = [], {}
    if condition == "archetypes":
        agent = DQNAgent.load(ARCHETYPE_POLICY.format(seed=seed), expected_actions=game.ChaserEnemy.ACTIONS)
    else:
        clone = ClonePolicy.load(CLONE)
        finetuned = ([ClonePolicy.load(FINETUNED.format(seed=s)) for s in range(5)]
                     if condition == "population" else ())
        learner, curve, info = train_condition(condition, seed, protocol, config, clone, finetuned)
        learner.save(Path(out) / "policies" / f"{condition}_seed_{seed}.pt", run_config=config)
        agent = learner.frozen_copy(seed=seed)
    test, holdout = evaluate_chaser(agent, seed, protocol, config)
    tag = {"condition": condition, "agent_seed": seed}
    result = {"condition": condition, "agent_seed": seed, "curve": curve, "info": info,
              "test": [{**tag, **r} for r in test], "holdout": [{**tag, **r} for r in holdout],
              "seconds": round(time.perf_counter() - start, 1)}
    path = Path(out) / "tasks" / f"{condition}_seed_{seed}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result), encoding="utf-8")
    return result


def summarise(test, holdout):
    from phantom import stats

    def block(rows):
        entry = {}
        for c in CONDITIONS:
            cr = [r for r in rows if r["condition"] == c]
            if not cr:
                continue
            seeds = sorted({r["agent_seed"] for r in cr})
            entry[c] = {"survival": stats.describe([r["sim_seconds"] for r in cr]),
                        "capped_fraction": sum(r["capped"] for r in cr) / len(cr),
                        "per_seed": {str(s): statistics.fmean(r["sim_seconds"] for r in cr
                                                              if r["agent_seed"] == s) for s in seeds}}
        return entry

    summary = {"test": block(test), "holdout": block(holdout), "comparisons": {}}
    for split, rows in (("test", test), ("holdout", holdout)):
        base = [r["sim_seconds"] for r in rows if r["condition"] == "archetypes"]
        if not base:
            continue
        base_mean = statistics.fmean(base)
        for c in CONDITIONS[1:]:
            values = [r["sim_seconds"] for r in rows if r["condition"] == c]
            if not values:
                continue
            comp = stats.compare(values, base, label_a=c, label_b="archetypes")
            per_seed = summary[split][c]["per_seed"]
            comp["seeds_beating"] = sum(v < base_mean for v in per_seed.values())
            comp["n_seeds"] = len(per_seed)
            if split == "test":
                comp["within_2s_of_archetypes"] = comp["difference_ci"][1] < 2.0
            summary["comparisons"][f"{split}:{c}_vs_archetypes"] = comp
    return summary


def run(out, seeds=5, jobs=16, resume=False, conditions=CONDITIONS):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    tasks = [(c, s, str(out)) for c in conditions for s in range(seeds)]
    results = []
    if resume:
        for c, s, _ in list(tasks):
            path = out / "tasks" / f"{c}_seed_{s}.json"
            if path.exists():
                results.append(json.loads(path.read_text(encoding="utf-8")))
                tasks.remove((c, s, str(out)))
    with ProcessPoolExecutor(max_workers=max(1, min(jobs, len(tasks) or 1))) as pool:
        for result in pool.map(_task, tasks):
            results.append(result)
            print(f"  {result['condition']} seed {result['agent_seed']}: {result['seconds']}s", flush=True)
    results.sort(key=lambda r: (CONDITIONS.index(r["condition"]), r["agent_seed"]))
    test = [row for r in results for row in r["test"]]
    holdout = [row for r in results for row in r["holdout"]]
    summary = summarise(test, holdout)
    summary["protocol"] = {"chaser": CHASER, "conditions": list(conditions), "seeds": seeds,
                           "group_size": GROUP_SIZE, "generations": GENERATIONS,
                           "player_episodes_per_generation": PLAYER_EPISODES_PER_GENERATION,
                           "test_frames": TEST_FRAMES, "holdout_frames": HOLDOUT_FRAMES}
    summary["self_play"] = {str(r["agent_seed"]): r["info"] for r in results if r["condition"] == "self_play"}
    summary["wall_seconds"] = round(time.perf_counter() - start, 1)
    for name, rows in (("episodes_test.jsonl", test), ("episodes_holdout.jsonl", holdout)):
        with open(out / name, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
    with open(out / "curves.jsonl", "w", encoding="utf-8") as f:
        for r in results:
            for point in r["curve"]:
                f.write(json.dumps({"condition": r["condition"], "agent_seed": r["agent_seed"], **point}) + "\n")
    (out / "population_eval.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Population and self-play training for the chaser (6.4).")
    ap.add_argument("--out", default="results/phase06/population")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    args = ap.parse_args(argv)
    conditions = tuple(c for c in args.conditions.split(",") if c)
    s = run(args.out, args.seeds, args.jobs, args.resume, conditions)
    for split in ("test", "holdout"):
        for c, e in s[split].items():
            print(f"  {split:8s} {c:11s} survival {e['survival']['mean']:6.2f}s  capped {e['capped_fraction']:.0%}")
    for name, comp in s["comparisons"].items():
        lo, hi = comp["difference_ci"]
        print(f"  {name}: {comp['difference']:+.2f} [{lo:+.2f}, {hi:+.2f}]  "
              f"seeds beating {comp['seeds_beating']}/{comp['n_seeds']}")
    print(f"{s['wall_seconds']}s")


if __name__ == "__main__":
    _main()
