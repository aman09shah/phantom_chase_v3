"""A balance change measured against a baseline: two sim_careers runs, compared.

    python tools/sim_careers.py --json results/calibration/after.json
    python tools/calibration.py results/calibration/1.8.3-scripted.json results/calibration/after.json

Each file is the list of runs `tools/sim_careers.py --json` writes. Both are
summarised the same way - median seconds and metres, the share of runs each cause
ends, the median time each move unlocks and each threat is first met, overall and
per play style - and every metric is printed before and after, marked "!!" when it
moved more than 10%, so a retune shows what it changed instead of what was hoped.
"""

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

LIMIT = 0.10        # a relative change above this is flagged
FLAG, OK = "!!", "ok"


def _medians(dicts):
    """{key: median of its values} across a list of {key: seconds} dicts that may lack keys."""
    values = defaultdict(list)
    for d in dicts:
        for key, value in d.items():
            values[key].append(value)
    return {key: statistics.median(vs) for key, vs in sorted(values.items())}


def _summarise(runs):
    causes = Counter(r["cause"] for r in runs)
    return {
        "median_s": statistics.median(r["seconds"] for r in runs),
        "median_m": statistics.median(r["metres"] for r in runs),
        "causes": {cause: n / len(runs) for cause, n in sorted(causes.items())},
        "unlock_s": _medians(r["unlocked"] for r in runs),
        "met_s": _medians(r["met"] for r in runs),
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
        if key == "by_family":
            for family, fs in value.items():
                flat.update(_flat(fs, f"{prefix}{family}."))
        elif isinstance(value, dict):
            flat.update({f"{prefix}{key}.{k}": v for k, v in value.items()})
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def compare(before, after):
    """One line per metric in either summary, marked FLAG when it moved more than LIMIT."""
    b, a = _flat(before), _flat(after)
    lines = []
    for name in sorted(set(b) | set(a), key=lambda n: (n.count("."), n)):
        old, new = b.get(name), a.get(name)
        if old is None or new is None:
            lines.append(f"{FLAG} {name} {'-' if old is None else f'{old:.3g}'} -> "
                         f"{'-' if new is None else f'{new:.3g}'}")
            continue
        change = (new - old) / old if old else (0.0 if new == old else float("inf"))
        mark = FLAG if abs(change) > LIMIT else OK
        lines.append(f"{mark} {name} {old:.3g} -> {new:.3g} ({change:+.1%})")
    return lines


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("before", help="the baseline: a sim_careers --json file")
    ap.add_argument("after", help="the run to check against it")
    args = ap.parse_args(argv)
    before, after = (summary(json.loads(Path(p).read_text(encoding="utf-8"))) for p in (args.before, args.after))
    lines = compare(before, after)
    print("\n".join(lines))
    print(f"\n{sum(l.startswith(FLAG) for l in lines)} of {len(lines)} metrics moved more than {LIMIT:.0%}")


if __name__ == "__main__":
    _main()
