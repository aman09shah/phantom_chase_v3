"""Train the chaser, or evaluate a frozen policy or a baseline.

Training and play are separate on purpose (roadmap 1.10).  ``--train`` runs
headless with learning on and exploration decaying; ``--eval`` freezes the
policy and reports what it actually does.  Reporting a number produced while the
agent was still exploring measures something nobody would ever play against.

    python -m phantom.train --episodes 400 --run-id exp01
    python -m phantom.train --eval --policy runs/exp01/policy.json --episodes 50
    python -m phantom.train --eval --baseline scripted --episodes 50
    python -m phantom.train --eval --baseline random   --episodes 50
"""

import argparse
import json
import statistics
import time
from pathlib import Path

from phantom.agents.baselines import LearnedController, RandomChaser
from phantom.agents.tabular import TabularQLearner
from phantom.config import AgentConfig, RewardConfig, RunConfig, SimConfig
from phantom.envs.chase_env import ChaseEnv
from phantom.headless import game
from phantom.runner import POLICIES, random_policy

RUNS_DIR = Path("runs")


# ---------------------------------------------------------------------------
# episode drivers
# ---------------------------------------------------------------------------

def run_training_episode(env, learner, seed):
    """One episode with learning on.  Returns a metrics row."""
    obs = env.reset(seed=seed)
    state = TabularQLearner.discretize(obs)

    total_reward = 0.0
    contacts = 0
    first_contact = None
    pursuit = []
    done = False

    while not done:
        action = learner.act(state, training=True)
        obs, reward, done, info = env.step(action)
        next_state = TabularQLearner.discretize(obs)
        learner.observe(state, action, reward, next_state, done)
        state = next_state

        total_reward += reward
        pursuit.append(info["distance"])
        if info["contacts"]:
            contacts += info["contacts"]
            if first_contact is None:
                first_contact = info["decisions"]

    learner.end_episode()
    return _row(env, seed, total_reward, contacts, first_contact, pursuit,
                epsilon=learner.epsilon, states=len(learner.q_table))


def run_eval_episode(env, controller, seed):
    """One episode with the policy frozen.  Returns a metrics row."""
    obs = env.reset(seed=seed)
    total_reward = 0.0
    contacts = 0
    first_contact = None
    pursuit = []
    done = False

    while not done:
        obs, reward, done, info = env.step(controller.act(obs))
        total_reward += reward
        pursuit.append(info["distance"])
        if info["contacts"]:
            contacts += info["contacts"]
            if first_contact is None:
                first_contact = info["decisions"]

    return _row(env, seed, total_reward, contacts, first_contact, pursuit)


def _row(env, seed, total_reward, contacts, first_contact, pursuit,
         epsilon=None, states=None):
    summary = env.episode_summary()
    row = {
        "seed": seed,
        "return": round(total_reward, 4),
        "contacts": contacts,
        "decisions_to_first_contact": first_contact,
        "mean_pursuit_distance": round(statistics.fmean(pursuit), 2) if pursuit else None,
        "min_pursuit_distance": round(min(pursuit), 2) if pursuit else None,
        **summary,
    }
    if epsilon is not None:
        row["epsilon"] = round(epsilon, 5)
    if states is not None:
        row["states_visited"] = states
    return row


# ---------------------------------------------------------------------------
# aggregation
# ---------------------------------------------------------------------------

def summarise(rows):
    """Mean and spread of the headline metrics across episodes.

    Deliberately not a claim of significance — that needs multiple seeds per
    *condition* and a real test (roadmap 2.4 and 2.6).  This is just enough to
    see whether a run is going anywhere.
    """
    def agg(key):
        values = [r[key] for r in rows if r.get(key) is not None]
        if not values:
            return None
        return {
            "mean": round(statistics.fmean(values), 3),
            "stdev": round(statistics.stdev(values), 3) if len(values) > 1 else 0.0,
            "n": len(values),
        }

    return {key: agg(key) for key in
            ("return", "contacts", "decisions_to_first_contact",
             "mean_pursuit_distance", "sim_seconds", "player_distance")}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_config(args):
    return RunConfig(
        run_id=args.run_id,
        notes=args.notes,
        sim=SimConfig(seed=args.seed, max_steps=args.max_steps),
        reward=RewardConfig(),
        agent=AgentConfig(alpha=args.alpha, gamma=args.gamma,
                          epsilon_start=args.epsilon_start,
                          epsilon_end=args.epsilon_end,
                          epsilon_decay_steps=args.epsilon_decay_steps,
                          action_repeat=args.action_repeat),
    )


def make_controller(args, config):
    """Build whatever will be driving the chaser during evaluation."""
    actions = game.ChaserEnemy.ACTIONS
    if args.baseline == "random":
        return RandomChaser(len(actions), seed=args.seed), "random"
    if args.baseline == "scripted":
        return game.ScriptedChaser(), "scripted"
    if not args.policy:
        raise SystemExit("--eval needs either --policy PATH or --baseline {random,scripted}")
    return LearnedController.from_file(args.policy, actions), Path(args.policy).stem


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--episodes", type=int, default=200)
    ap.add_argument("--run-id", default="dev")
    ap.add_argument("--notes", default="")
    ap.add_argument("--seed", type=int, default=0, help="base seed; episode N uses seed+N")
    ap.add_argument("--max-steps", type=int, default=3600)
    ap.add_argument("--player", choices=sorted(POLICIES), default="sprinter",
                    help="scripted player the chaser trains against")

    ap.add_argument("--alpha", type=float, default=AgentConfig.alpha)
    ap.add_argument("--gamma", type=float, default=AgentConfig.gamma)
    ap.add_argument("--epsilon-start", type=float, default=AgentConfig.epsilon_start)
    ap.add_argument("--epsilon-end", type=float, default=AgentConfig.epsilon_end)
    ap.add_argument("--epsilon-decay-steps", type=int, default=AgentConfig.epsilon_decay_steps)
    ap.add_argument("--action-repeat", type=int, default=AgentConfig.action_repeat)

    ap.add_argument("--eval", action="store_true", help="freeze the policy and measure it")
    ap.add_argument("--policy", help="policy file to evaluate, or to resume training from")
    ap.add_argument("--baseline", choices=("random", "scripted"),
                    help="evaluate a baseline instead of a learned policy")
    ap.add_argument("--out", help="output directory (default: runs/<run-id>)")
    args = ap.parse_args(argv)

    config = build_config(args)
    player = random_policy(seed=args.seed) if args.player == "random" else POLICIES[args.player]
    env = ChaseEnv(config, player_policy=player)

    out_dir = Path(args.out) if args.out else RUNS_DIR / args.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    config.save(out_dir / "config.json")

    started = time.perf_counter()
    rows = []

    if args.eval:
        controller, label = make_controller(args, config)
        for i in range(args.episodes):
            rows.append(run_eval_episode(env, controller, seed=args.seed + i))
        log_name, tag = f"eval_{label}.jsonl", f"eval:{label}"
    else:
        actions = game.ChaserEnemy.ACTIONS
        learner = (TabularQLearner.load(args.policy, actions) if args.policy
                   else TabularQLearner(len(actions), config.agent, action_names=actions))
        for i in range(args.episodes):
            rows.append(run_training_episode(env, learner, seed=args.seed + i))
        learner.save(out_dir / "policy.json", run_config=config)
        log_name, tag = "train.jsonl", "train"

    elapsed = time.perf_counter() - started
    (out_dir / log_name).write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    report = {
        "mode": tag,
        "run_id": args.run_id,
        "episodes": len(rows),
        "wall_seconds": round(elapsed, 2),
        "episodes_per_minute": round(len(rows) / elapsed * 60, 1),
        "output": str(out_dir),
        "summary": summarise(rows),
    }
    if not args.eval:
        report["final_epsilon"] = rows[-1].get("epsilon")
        report["states_visited"] = rows[-1].get("states_visited")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    _main()
