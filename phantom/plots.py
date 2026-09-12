"""Learning curves with confidence bands (roadmap 2.5).

Reads only the logs written by :mod:`phantom.experiment`, so the figure and the
report table cannot disagree with each other or with the data.

    python -m phantom.plots --results results/phase02

Design notes, since a figure in a report gets read more carefully than the code
that made it:

* **Small multiples, never a second y-axis.** The three metrics have unrelated
  units; sharing one axis would make their relative movement meaningless.
* **Colour is categorical** — the three conditions are identities, not
  magnitudes — taken in fixed slot order from a palette validated for
  colourblind separation across all pairs.
* **Line style carries the identity too.** The figure has to survive being
  printed in greyscale, and secondary encoding is what makes that work.
* **Bands are bootstrap CIs across agent seeds**, not across episodes. The
  question a learning curve answers is "does training reliably get there", so
  the spread that matters is between independently trained policies.
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")            # no display; must come before pyplot
import matplotlib.pyplot as plt  # noqa: E402

from phantom import stats  # noqa: E402
from phantom.experiment import (LOWER_IS_BETTER, load_jsonl,  # noqa: E402
                                values_for)

# Categorical slots 1-3 of the validated palette.  Fixed order, never cycled.
COLORS = {"learned": "#2a78d6", "scripted": "#eb6834", "random": "#1baf7a"}
STYLES = {"learned": "-", "scripted": "--", "random": ":"}

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_MUTED = "#52514e"
GRID = "#e3e2df"

# How far past the last data point the x-axis runs, leaving a label gutter.
LABEL_GUTTER = 1.22

PANELS = [
    ("sim_seconds", "Player survival (s)"),
    ("return", "Episode return"),
    ("mean_pursuit_distance", "Mean pursuit distance (px)"),
]


def _direction(metric):
    return "lower is better" if metric in LOWER_IS_BETTER else "higher is better"


def _curve_series(curves, metric):
    """Mean and bootstrap CI across agent seeds, per checkpoint."""
    episodes = sorted({point["episode"] for point in curves})
    means, los, his = [], [], []
    for episode in episodes:
        values = [p[metric] for p in curves
                  if p["episode"] == episode and p.get(metric) is not None]
        if not values:
            means.append(None); los.append(None); his.append(None)
            continue
        low, high = stats.bootstrap_ci(values, resamples=2000, seed=episode)
        means.append(sum(values) / len(values))
        los.append(low)
        his.append(high)
    return episodes, means, los, his


def _label_endpoints(ax, endpoints, x_frac, min_gap=0.085):
    """Write one label per series at the right edge, pushed apart if they collide.

    Positions are resolved in axes fractions after autoscaling, so the nudging
    happens in the space the reader actually sees — "close together" means
    something different in data units in every panel.
    """
    if not endpoints:
        return
    low, high = ax.get_ylim()
    span = (high - low) or 1.0

    placed = sorted(((y - low) / span, text, color, weight)
                    for y, text, color, weight in endpoints)
    for i in range(1, len(placed)):
        if placed[i][0] - placed[i - 1][0] < min_gap:
            placed[i] = (placed[i - 1][0] + min_gap,) + placed[i][1:]

    for y_frac, text, color, weight in placed:
        ax.annotate(text, xy=(x_frac, y_frac), xycoords="axes fraction",
                    xytext=(6, 0), textcoords="offset points",
                    fontsize=8, color=color, ha="left", va="center",
                    fontweight=weight, annotation_clip=False, zorder=6,
                    # A surface-coloured backing so a label crossing its own
                    # line stays readable.
                    bbox=dict(facecolor=SURFACE, edgecolor="none", pad=1.5))


def _style_axes(ax):
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_MUTED, labelsize=9, length=0)


def learning_curves(results_dir, out_path=None, dpi=200):
    """Draw one panel per metric: the learned curve against both baselines."""
    results_dir = Path(results_dir)
    curves = load_jsonl(results_dir / "curves.jsonl")
    episodes_log = load_jsonl(results_dir / "episodes.jsonl")
    out_path = Path(out_path) if out_path else results_dir / "learning_curves.png"

    n_seeds = len({p["agent_seed"] for p in curves})
    fig, axes = plt.subplots(1, len(PANELS), figsize=(13, 4.2), facecolor=SURFACE)

    for ax, (metric, label) in zip(axes, PANELS):
        _style_axes(ax)

        # baselines: flat reference lines with their own uncertainty
        for condition in ("scripted", "random"):
            values = values_for(episodes_log, condition, metric)
            if not values:
                continue
            mean = sum(values) / len(values)
            low, high = stats.bootstrap_ci(values, resamples=2000, seed=1)
            ax.axhspan(low, high, color=COLORS[condition], alpha=0.10, zorder=1)
            ax.axhline(mean, color=COLORS[condition], linestyle=STYLES[condition],
                       linewidth=2, zorder=2)

        # the learned curve
        xs, means, los, his = _curve_series(curves, metric)
        ax.fill_between(xs, los, his, color=COLORS["learned"], alpha=0.18, zorder=3)
        ax.plot(xs, means, color=COLORS["learned"], linestyle=STYLES["learned"],
                linewidth=2, marker="o", markersize=4,
                markerfacecolor=COLORS["learned"], markeredgecolor=SURFACE,
                markeredgewidth=1.2, zorder=4)

        ax.set_title(f"{label}\n{_direction(metric)}", fontsize=10,
                     color=INK, loc="left", pad=10)
        ax.set_xlabel("training episodes", fontsize=9, color=INK_MUTED)

        # A gutter on the right so direct labels sit beside the lines rather
        # than on top of the plot or off the edge of it.
        right = max(xs) if xs else 1
        ax.set_xlim(0, right * LABEL_GUTTER)
        ax.margins(y=0.12)

        endpoints = []
        for condition in ("scripted", "random"):
            values = values_for(episodes_log, condition, metric)
            if values:
                endpoints.append((sum(values) / len(values), condition,
                                  INK_MUTED, "normal"))
        if means and means[-1] is not None:
            endpoints.append((means[-1], "learned", COLORS["learned"], "bold"))

        # Direct labels: the relief the palette validator asks for, and what
        # keeps identity off colour alone.  Nudged apart where two conditions
        # finish close together — which is exactly when the labels matter most.
        _label_endpoints(ax, endpoints, 1.0 / LABEL_GUTTER)

    handles = [plt.Line2D([], [], color=COLORS[c], linestyle=STYLES[c],
                          linewidth=2, label=c) for c in ("learned", "scripted", "random")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False,
               fontsize=9, labelcolor=INK_MUTED, bbox_to_anchor=(0.5, -0.02))

    fig.suptitle(
        f"Chaser performance during training  ·  mean of {n_seeds} independently "
        f"trained policies, 95% bootstrap CI across seeds",
        fontsize=11, color=INK, x=0.012, ha="left", y=1.0)
    fig.tight_layout(rect=(0, 0.06, 1, 0.94))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, facecolor=SURFACE, bbox_inches="tight")
    fig.savefig(out_path.with_suffix(".pdf"), facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)
    return out_path


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default="results/phase02")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    path = learning_curves(args.results, args.out)
    print(f"wrote {path} and {path.with_suffix('.pdf')}")
    return path


if __name__ == "__main__":
    _main()
