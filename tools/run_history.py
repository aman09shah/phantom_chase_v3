"""Read the run history back: what is ending runs, and how far they get.

    python tools/run_history.py                  # the whole history
    python tools/run_history.py --last 20        # the last 20 runs
    python tools/run_history.py --mode hunter    # one mode only
    python tools/run_history.py --list           # one line per run
    python tools/run_history.py --json           # the summary as JSON

The game appends one line per finished run to phantom_chase_runs.jsonl
(phantom_chase/history.py). This is the thing to point at a balance question --
"what kills me", "is the dash paying for itself", "did that change help" --
instead of guessing, or trusting scripted players to stand in for a person.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from phantom_chase import history, paths

BAR = 38


def _bars(counts, total, width=BAR):
    out = []
    for name, n in counts.items():
        share = n / total
        out.append(f"  {name:22s} {n:4d}  {share*100:5.1f}%  {'#' * int(share * width)}")
    return out


def show(rows):
    s = history.summarise(rows)
    if not s["runs"]:
        print("No runs recorded yet. Play a run and this fills up.")
        return
    d, t = s["distance_m"], s["seconds"]
    print(f"\n{s['runs']} runs\n")
    print(f"  distance   mean {d['mean']:>8,.0f} m   median {d['median']:>7,.0f} m   "
          f"best {d['best']:>7,.0f} m")
    print(f"  time       mean {t['mean']:>8,.1f} s   median {t['median']:>7,.1f} s   "
          f"best {t['best']:>7,.1f} s")
    print(f"  per run    {s['perfect_per_run']:.2f} perfect dashes   "
          f"{s['hits_per_run']:.2f} hits taken")
    print(f"  deepest district reached: {s['deepest_district']}")

    print("\nwhat ended the run")
    print("\n".join(_bars(s["causes"], s["runs"])))

    hits = {}
    for r in rows:
        for cause, n in (r.get("hits") or {}).items():
            hits[cause] = hits.get(cause, 0) + n
    if hits:
        total = sum(hits.values())
        print(f"\nwhere the damage came from  ({total} hits over {s['runs']} runs)")
        print("\n".join(_bars(dict(sorted(hits.items(), key=lambda kv: -kv[1])), total)))

    print("\nruns by mode")
    print("\n".join(_bars(s["modes"], s["runs"])))

    deepest = {}
    for r in rows:
        k = r.get("district_name") or "?"
        deepest[k] = deepest.get(k, 0) + 1
    print("\nwhere runs ended")
    print("\n".join(_bars(dict(sorted(deepest.items(), key=lambda kv: -kv[1])), s["runs"])))
    print()


def listing(rows):
    print(f"{'when':17s} {'mode':9s} {'dist':>7s} {'time':>7s} {'score':>8s} "
          f"{'hits':>5s} {'pf':>3s}  cause")
    for r in rows:
        when = (r.get("at") or "")[:16].replace("T", " ")
        print(f"{when:17s} {r.get('mode',''):9s} {r.get('distance_m',0):6,d}m "
              f"{r.get('seconds',0):6.1f}s {r.get('score',0):8,d} "
              f"{r.get('hits_total',0):5d} {r.get('perfect',0):3d}  {r.get('cause_text','')}")


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # The data folder the game writes to (phantom_chase/paths.py), not the code's own: nothing
    # has been written beside the code since the game's files moved out of it.
    ap.add_argument("--file", help="the history to read (default: the one the game writes, run from the code)")
    ap.add_argument("--last", type=int, metavar="N", help="only the last N runs")
    ap.add_argument("--mode", help="only runs in this mode (rookie/hunter/daily, or adaptive "
                                   "for runs from before 1.9.0)")
    ap.add_argument("--list", action="store_true", help="one line per run instead of a summary")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = ap.parse_args(argv)

    rows = history.read(args.file or paths.resolve(history.FILE))
    if args.mode:
        rows = [r for r in rows if r.get("mode") == args.mode]
    if args.last:
        rows = rows[-args.last:]
    if args.json:
        print(json.dumps(history.summarise(rows), indent=2))
    elif args.list:
        listing(rows)
    else:
        show(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
