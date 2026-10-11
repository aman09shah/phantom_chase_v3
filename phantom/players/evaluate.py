"""Score player models on players they never saw (roadmap 4.5, 4.8).

    python -m phantom.players.dataset  --out data/telemetry
    python -m phantom.players.evaluate --data data/telemetry --out results/phase04

``test`` players come from the families seen in training; ``holdout`` players
come from a family kept out of training entirely.  The validation split is
reserved for model selection and is never scored here.
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from phantom.players.baselines import BalancedMarkov, LastActionMarkov, MajorityClass
from phantom.players.dataset import (HOLDOUT_FAMILY, HORIZON, LABELS, STRIDE, WINDOW,
                                     class_balance, load_index, load_split, split_players)
from phantom.players.metrics import classification_metrics, macro_f1, player_bootstrap

def _gbm():
    from phantom.players.models import HandFeatureGBM
    return HandFeatureGBM()


def _gru():
    from phantom.players.models import GRUPlayerModel
    return GRUPlayerModel()


# Factories rather than classes where the import is heavy, so scoring the
# baselines does not pay for torch.
MODELS = {"majority": MajorityClass, "markov": LastActionMarkov,
          "markov_balanced": BalancedMarkov, "gbm": _gbm, "gru": _gru}
SCORED = ("test", "holdout")


def run(data, out, models=tuple(MODELS), window=WINDOW, horizon=HORIZON, stride=STRIDE,
        holdout_family=HOLDOUT_FAMILY, resamples=500):
    data, out = Path(data), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    index = load_index(data)
    split = split_players(index, holdout_family)
    sets = {which: load_split(data, index, split, which, window, horizon, stride)
            for which in ("train", "val") + SCORED}

    results = {
        "protocol": {
            "window": window, "horizon": horizon, "stride": stride,
            "holdout_family": holdout_family, "labels": list(LABELS),
            "players": {w: int(len(np.unique(s.players))) for w, s in sets.items()},
            "samples": {w: int(len(s.y)) for w, s in sets.items()},
        },
        "class_balance": {w: class_balance(s.y) for w, s in sets.items()},
        "models": {},
    }
    for name in models:
        model = MODELS[name]()
        start = time.perf_counter()
        if getattr(model, "uses_validation", False):
            # Validation players pick the stopping point; they are never scored.
            model.fit(sets["train"].X, sets["train"].y, sets["val"].X, sets["val"].y)
        else:
            model.fit(sets["train"].X, sets["train"].y)
        entry = {"fit_seconds": round(time.perf_counter() - start, 3)}
        entry.update(getattr(model, "report_", {}))
        if hasattr(model, "save"):
            # Which players were in which split, so the chaser experiment can check
            # it is using the same people: see phantom.experiment._check_player_model_split.
            model.save(out / f"{name}{model.suffix}", window=window, horizon=horizon, stride=stride,
                       holdout_family=holdout_family,
                       players={w: sorted(map(str, np.unique(s.players))) for w, s in sets.items()})
        for which in SCORED:
            s = sets[which]
            if not len(s.y):
                continue
            predicted = model.predict(s.X)
            metrics = classification_metrics(s.y, predicted)
            metrics["macro_f1_ci"] = player_bootstrap(s.y, predicted, s.players,
                                                      macro_f1, resamples)
            entry[which] = metrics
        results["models"][name] = entry

    (out / "player_models.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="data/telemetry")
    ap.add_argument("--out", default="results/phase04")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--stride", type=int, default=STRIDE,
                    help="frames between windows; raise it if memory is short")
    args = ap.parse_args(argv)

    results = run(args.data, args.out, tuple(args.models.split(",")), stride=args.stride)
    p = results["protocol"]
    print(f"players {p['players']}  samples {p['samples']}")
    print(f"class balance (test): {results['class_balance']['test']}")
    for name, entry in results["models"].items():
        for which in SCORED:
            if which in entry:
                m = entry[which]
                lo, hi = m["macro_f1_ci"]
                print(f"  {name:9s} {which:8s} macro-F1 {m['macro_f1']:.3f} [{lo:.3f}, {hi:.3f}]"
                      f"  acc {m['accuracy']:.3f}  bal-acc {m['balanced_accuracy']:.3f}")
    return results


if __name__ == "__main__":
    _main()
