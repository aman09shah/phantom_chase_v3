"""Train the Hunter against the scripted players, and score a policy file.

    python tools/train_hunter.py train --decisions 20000000 --out results/hunter
    python tools/train_hunter.py score results/hunter/best.json
    python tools/train_hunter.py score rookie

Training writes ``best.json`` (the policy test players lasted least against on the
held-out evaluation players), ``latest.json``, ``final.json`` and ``history.json``.
Copy the one you want to ``phantom_chase/hunter_policy.json`` to ship it.
"""

import argparse
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phantom.training import dqn


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train")
    t.add_argument("--out", default="results/hunter")
    t.add_argument("--decisions", type=int, default=20_000_000)
    t.add_argument("--workers", type=int, default=8)          # 16 flat out for an hour took a laptop down
    t.add_argument("--seed", type=int, default=1)
    t.add_argument("--margin", type=float, default=0.3, help="DQfD margin over the Rookie's action")
    t.add_argument("--demo-weight", type=float, default=1.0, help="weight of the demonstration loss at the start...")
    t.add_argument("--demo-end", type=float, default=1.0, help="...and the share of it left at the end")
    t.add_argument("--explore", type=float, default=0.3, help="share of training spent lowering exploration")
    t.add_argument("--teacher", type=float, default=0.5, help="share of early exploring that is the Rookie's")
    t.add_argument("--init", help="fine-tune from this policy file instead of starting from nothing")
    t.add_argument("--eps-start", type=float, default=1.0, help="exploration at the start (lower to fine-tune)")
    t.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                   help="a tuning constant for the training games, e.g. HUNTER_SPRINT_MULT=3.0")
    s = sub.add_parser("score")
    s.add_argument("policy", help="a policy file, or 'rookie' for the scripted chaser")
    s.add_argument("--workers", type=int, default=8)
    s.add_argument("--runs", type=int, default=1)
    s.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    args = ap.parse_args(argv)
    overrides = {k: ast.literal_eval(v) for k, v in (kv.split("=", 1) for kv in args.set)}
    if args.cmd == "train":
        result = dqn.train(args.out, decisions=args.decisions, workers=args.workers,
                           seed=args.seed, margin=args.margin, demo_weight=args.demo_weight,
                           demo_end=args.demo_end, explore_frac=args.explore, teacher_start=args.teacher,
                           init=args.init, eps_start=args.eps_start,
                           overrides=overrides, log=lambda m: print(m, flush=True))
        print(json.dumps({"rookie": result["rookie"], "best": result["best"]}, indent=1))
    else:
        pool = dqn.Workers(args.workers, 0, 3, 0.99, overrides)
        try:
            weights = None if args.policy == "rookie" else dqn.read_policy(args.policy)
            print(json.dumps(dqn.score(pool.evaluate(weights, dqn.eval_games(runs=args.runs))), indent=1))
        finally:
            pool.close()


if __name__ == "__main__":
    _main()
