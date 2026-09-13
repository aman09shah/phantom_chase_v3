"""The skill regressor (roadmap 5.2) and the flow band (roadmap 5.3).

    python -m phantom.dda.dataset --out data/dda
    python -m phantom.dda.skill   --data data/dda --out results/phase05

**5.2.**  From the first ``EARLY_SECONDS`` of a run, predict how hard the rest
of it will press the player, as hits per minute.  The bar to clear is
*persistence* -- "the rest of the run will look like the start" -- not the
population mean, because persistence is what a controller gets for free by
reading the hit rate directly.  A regressor that cannot beat it has no job.

All scores are out-of-fold with folds grouped by player, so no player's
sessions sit on both sides of a split, and intervals resample players.

**5.3.**  The flow band is read off the data before any controller exists: the
interquartile range of session hit rates among the middle third of players,
ranked by survival on the shipped difficulty.  "What a typical player
experiences in the game as designed" is the target; the controller's job is
to move the tails towards it.  That is a design choice -- the roadmap's "flow"
needs human players to measure -- and it is stated as one.
"""

import argparse
import json
import pickle
import statistics
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold

from phantom.dda.dataset import EARLY_SECONDS, load_sessions
from phantom.dda.signals import FEATURES

FORMAT_VERSION = 1


def design(rows):
    usable = [r for r in rows if r["early"] is not None and r["late_hits_per_min"] is not None]
    X = np.array([[r["early"][f] for f in FEATURES] for r in usable], dtype=np.float64)
    y = np.array([r["late_hits_per_min"] for r in usable], dtype=np.float64)
    groups = np.array([r["player_id"] for r in usable])
    return usable, X, y, groups


class Mean:
    def fit(self, X, y):
        self.value_ = float(np.mean(y))
        return self

    def predict(self, X):
        return np.full(len(X), self.value_)


class Persistence:
    """The later hit rate equals the early one, rescaled by a fitted line."""

    def fit(self, X, y):
        self.line_ = LinearRegression().fit(X[:, [FEATURES.index("hits_per_min")]], y)
        return self

    def predict(self, X):
        return self.line_.predict(X[:, [FEATURES.index("hits_per_min")]])


REGRESSORS = {
    "mean": Mean,
    "persistence": Persistence,
    "linear": LinearRegression,
    "gbm": lambda: HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05,
                                                 min_samples_leaf=20, random_state=0),
}


def _player_bootstrap(y, pred, groups, metric, resamples=1000, seed=0):
    ids = np.unique(groups)
    rows = {g: np.flatnonzero(groups == g) for g in ids}
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(resamples):
        idx = np.concatenate([rows[g] for g in rng.choice(ids, size=len(ids), replace=True)])
        values.append(metric(y[idx], pred[idx]))
    return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]


def cross_validate(rows, folds=5):
    usable, X, y, groups = design(rows)
    out_of_fold = {name: np.zeros(len(y)) for name in REGRESSORS}
    for train, test in GroupKFold(n_splits=folds).split(X, y, groups):
        for name, make in REGRESSORS.items():
            out_of_fold[name][test] = make().fit(X[train], y[train]).predict(X[test])

    results = {}
    for name, pred in out_of_fold.items():
        results[name] = {
            "mae": float(mean_absolute_error(y, pred)),
            "mae_ci": _player_bootstrap(y, pred, groups, mean_absolute_error),
            "r2": float(r2_score(y, pred)),
        }
    # The comparison that decides whether the regressor has a job at all.
    for name in ("linear", "gbm"):
        gain = np.abs(y - out_of_fold["persistence"]) - np.abs(y - out_of_fold[name])
        results[name]["mae_gain_over_persistence"] = float(gain.mean())
        results[name]["mae_gain_ci"] = _player_bootstrap(
            gain, np.zeros_like(gain), groups, lambda g, _: float(np.mean(g)))
    return {"n_sessions": int(len(y)), "n_players": int(len(np.unique(groups))),
            "folds": folds, "models": results}


def flow_band(rows):
    """IQR of session hit rates among the middle third of players by survival."""
    by_player = {}
    for r in rows:
        by_player.setdefault(r["player_id"], []).append(r)
    ranked = sorted(by_player.values(), key=lambda s: statistics.fmean(r["seconds"] for r in s))
    third = len(ranked) // 3
    middle = ranked[third:len(ranked) - third]
    rates = sorted(r["hits_per_min"] for s in middle for r in s)
    q = np.percentile(rates, [25, 50, 75])
    return {"low": float(q[0]), "target": float(q[1]), "high": float(q[2]),
            "players": len(middle), "sessions": len(rates),
            "definition": "IQR of session hits/min, middle survival tercile, shipped difficulty"}


def select_and_fit(rows, cv):
    """Refit the model with the lowest cross-validated MAE on every session."""
    name = min(cv["models"], key=lambda n: cv["models"][n]["mae"])
    _, X, y, _ = design(rows)
    return name, REGRESSORS[name]().fit(X, y)


def save_model(path, name, model):
    import sklearn
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump({"format_version": FORMAT_VERSION, "name": name, "model": model,
                     "features": list(FEATURES), "early_seconds": EARLY_SECONDS,
                     "sklearn_version": sklearn.__version__}, f)
    return path


def load_model(path):
    import sklearn
    with open(path, "rb") as f:
        data = pickle.load(f)
    if data.get("format_version") != FORMAT_VERSION or list(data["features"]) != list(FEATURES):
        raise ValueError(f"{path}: skill model built for different features; refit it")
    if data["sklearn_version"] != sklearn.__version__:
        raise ValueError(f"{path}: fitted with scikit-learn {data['sklearn_version']}; refit it")
    return data


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Fit and score the DDA skill regressor.")
    ap.add_argument("--data", default="data/dda")
    ap.add_argument("--out", default="results/phase05")
    args = ap.parse_args(argv)

    rows = load_sessions(args.data)
    cv = cross_validate(rows)
    band = flow_band(rows)
    name, model = select_and_fit(rows, cv)
    out = Path(args.out)
    save_model(out / "skill_model.pkl", name, model)
    (out / "skill.json").write_text(json.dumps(
        {"cross_validation": cv, "flow_band": band, "selected": name}, indent=2),
        encoding="utf-8")

    print(f"{cv['n_sessions']} sessions from {cv['n_players']} players, "
          f"{cv['folds']}-fold grouped by player")
    for n, m in cv["models"].items():
        extra = ""
        if "mae_gain_over_persistence" in m:
            lo, hi = m["mae_gain_ci"]
            extra = f"  gain over persistence {m['mae_gain_over_persistence']:+.3f} [{lo:+.3f}, {hi:+.3f}]"
        print(f"  {n:12s} MAE {m['mae']:.3f} [{m['mae_ci'][0]:.3f}, {m['mae_ci'][1]:.3f}]"
              f"  R2 {m['r2']:+.3f}{extra}")
    print(f"flow band: {band['low']:.2f}-{band['high']:.2f} hits/min (median {band['target']:.2f}), "
          f"from {band['players']} players")
    print(f"selected: {name}")


if __name__ == "__main__":
    _main()
