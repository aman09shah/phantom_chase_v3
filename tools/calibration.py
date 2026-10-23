"""A balance change measured against a baseline: two sim_careers runs, compared.

    python tools/sim_careers.py --json results/calibration/after.json
    python tools/calibration.py results/calibration/1.8.3-scripted.json results/calibration/after.json

Each file is the list of runs `tools/sim_careers.py --json` writes. Both are
summarised the same way, overall and per play style: median seconds and metres;
the share of runs each cause ends; the median time each move unlocks and each
threat is first met, and the share of runs in which that happens at all; and the
share of players owning each move after the first run and after the last.

Every metric is printed before and after, marked "!!" when a median moved more
than 10% of itself or a share more than 10 points (a relative change on a small
share is noise), so a retune shows what it changed instead of what was hoped.
Each median carries its sample size, n=before/after, so a thin one is visible.
"""

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

LIMIT = 0.10        # a median moving more than this fraction of itself is flagged
SHARE_LIMIT = 0.10  # a share moving more than this many (absolute) points is flagged
SHARES = ("causes", "unlock_share", "met_share", "owned_run1", "owned_last")
FLAG, OK = "!!", "ok"


def _medians(dicts):
    """({key: median}, {key: sample size}) across {key: seconds} dicts that may lack keys."""
    values = defaultdict(list)
    for d in dicts:
        for key, value in d.items():
            values[key].append(value)
    return ({key: statistics.median(vs) for key, vs in sorted(values.items())},
            {key: len(vs) for key, vs in sorted(values.items())})


def _shares(keyed, runs):
    """{key: share of *runs* that have it}, *keyed* giving each run's keys; {} for no runs."""
    counts = Counter(k for r in runs for k in set(keyed(r)))
    return {k: n / len(runs) for k, n in sorted(counts.items())}


def _summarise(runs):
    unlock_s, unlock_n = _medians(r.get("unlocked", {}) for r in runs)   # none since moves came from run one
    met_s, met_n = _medians(r["met"] for r in runs)
    last = max(r["run"] for r in runs)
    return {
        "median_s": statistics.median(r["seconds"] for r in runs),
        "median_m": statistics.median(r["metres"] for r in runs),
        "causes": _shares(lambda r: [r["cause"]], runs),
        "unlock_s": unlock_s,
        "met_s": met_s,
        "unlock_share": _shares(lambda r: r.get("unlocked", {}), runs),
        "met_share": _shares(lambda r: r["met"], runs),
        "owned_run1": _shares(lambda r: r["owned_after"], [r for r in runs if r["run"] == 1]),
        "owned_last": _shares(lambda r: r["owned_after"], [r for r in runs if r["run"] == last]),
        "sizes": {"median_s": len(runs), "median_m": len(runs), "unlock_s": unlock_n, "met_s": met_n},
    }


def summary(runs):
    """The baseline's numbers, overall and under by_family for each play style."""
    families = defaultdict(list)
    for r in runs:
        families[r["family"]].append(r)
    out = _summarise(runs)
    out["by_family"] = {family: _summarise(rs) for family, rs in sorted(families.items())}
    return out


def _flat(s, prefix=""):
    """{"median_s": .., "causes.pit": .., "hopper.unlock_s.dash": ..} from a summary."""
    flat = {}
    for key, value in s.items():
        if key == "sizes":
            continue
        if key == "by_family":
            for family, fs in value.items():
                flat.update(_flat(fs, f"{prefix}{family}."))
        elif isinstance(value, dict):
            flat.update({f"{prefix}{key}.{k}": v for k, v in value.items()})
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _sizes(s, prefix=""):
    """{flat metric name: sample size} for every median in a summary."""
    sizes = _flat(s.get("sizes", {}), prefix)
    for family, fs in s.get("by_family", {}).items():
        sizes.update(_sizes(fs, f"{prefix}{family}."))
    return sizes


def _is_share(name):
    return "." in name and name.split(".")[-2] in SHARES


def compare(before, after):
    """One line per metric in either summary, marked FLAG when it moved past its limit.

    A median is flagged above LIMIT relative change, or when it exists on one side only;
    a share above SHARE_LIMIT absolute change, a share missing on one side being 0.
    """
    b, a = _flat(before), _flat(after)
    nb, na = _sizes(before), _sizes(after)
    lines = []
    for name in sorted(set(b) | set(a), key=lambda n: (n.count("."), n)):
        old, new = b.get(name), a.get(name)
        if _is_share(name):
            old, new = old or 0.0, new or 0.0
            change = round(new - old, 9)            # 0.4 - 0.3 is ten points, not a hair over
            mark = FLAG if abs(change) > SHARE_LIMIT else OK
            lines.append(f"{mark} {name} {old:.3g} -> {new:.3g} ({change * 100:+.1f} pts)")
            continue
        size = f"n={nb.get(name, 0)}" + ("" if nb.get(name, 0) == na.get(name, 0) else f"/{na.get(name, 0)}")
        if old is None or new is None:
            lines.append(f"{FLAG} {name} {'-' if old is None else f'{old:.3g}'} -> "
                         f"{'-' if new is None else f'{new:.3g}'}  {size}")
            continue
        change = round((new - old) / old, 9) if old else (0.0 if new == old else float("inf"))
        mark = FLAG if abs(change) > LIMIT else OK
        lines.append(f"{mark} {name} {old:.3g} -> {new:.3g} ({change:+.1%})  {size}")
    return lines


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("before", help="the baseline: a sim_careers --json file")
    ap.add_argument("after", help="the run to check against it")
    args = ap.parse_args(argv)
    before, after = (summary(json.loads(Path(p).read_text(encoding="utf-8"))) for p in (args.before, args.after))
    lines = compare(before, after)
    print("\n".join(lines))
    print(f"\n{sum(l.startswith(FLAG) for l in lines)} of {len(lines)} metrics moved more than "
          f"{LIMIT:.0%} (medians) or {SHARE_LIMIT * 100:.0f} points (shares)")


if __name__ == "__main__":
    _main()
