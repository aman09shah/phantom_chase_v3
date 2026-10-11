"""Every finished run, one line at a time, so play can be read back afterwards.

The save file keeps lifetime totals, and totals answer "how much": 38 runs,
71,782 m, 74 perfect dashes.  They cannot answer the questions balance actually
turns on -- what is ending runs, whether the dash is earning its place, how far
a run gets before the city stops introducing anything, whether yesterday's
tuning change helped.  Those need one record per run, and the totals can always
be recomputed from the records while the reverse is impossible.

JSON Lines, because it suits exactly this: appending a run is one short write
with no read-modify-write of the whole history, a crash mid-write costs the one
torn last line rather than the file, and anything can read it -- ``jq``, pandas,
a spreadsheet, :func:`read` below.

Nothing here may interrupt a run.  A history that cannot be written is a
history that is missing, never a run that ended in a traceback, so every call
swallows its errors and reports the failure by returning False.
"""

import json
import os

FILE = "phantom_chase_runs.jsonl"
VERSION = 1            # bump when a field changes meaning; readers can then branch
MAX_BYTES = 8 << 20    # ~8 MB, tens of thousands of runs; past this the oldest go


def append(record, path=FILE):
    """Add one finished run.  True if it landed, False if it could not be written."""
    try:
        line = json.dumps(record, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        return False
    try:
        _trim(path)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        return True
    except OSError:
        return False


def _trim(path, max_bytes=MAX_BYTES):
    """Drop the oldest runs once the file gets large, keeping the newer half."""
    try:
        if os.path.getsize(path) < max_bytes:
            return
    except OSError:
        return
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
        keep = lines[len(lines) // 2:]
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(keep)
        os.replace(tmp, path)
    except OSError:
        pass


def read(path=FILE):
    """Every run recorded, oldest first.  A torn or hand-edited line is skipped."""
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue                 # a half-written last line, or a stray edit
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    return rows


def summarise(rows):
    """The shape of a set of runs: how long they last, and what ends them.

    Deliberately plain counting -- this is what a balance question looks like
    before anyone has decided which way the answer should come out.
    """
    runs = [r for r in rows if r.get("distance_m") is not None]
    if not runs:
        return {"runs": 0}
    dists = sorted(r["distance_m"] for r in runs)
    secs = sorted(r.get("seconds", 0) for r in runs)
    causes, modes = {}, {}
    for r in runs:
        causes[r.get("cause") or "unknown"] = causes.get(r.get("cause") or "unknown", 0) + 1
        modes[r.get("mode") or "unknown"] = modes.get(r.get("mode") or "unknown", 0) + 1

    def med(xs):
        n = len(xs)
        return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2

    return {
        "runs": len(runs),
        "distance_m": {"mean": round(sum(dists) / len(dists), 1), "median": med(dists),
                       "best": dists[-1], "worst": dists[0]},
        "seconds": {"mean": round(sum(secs) / len(secs), 1), "median": med(secs), "best": secs[-1]},
        "causes": dict(sorted(causes.items(), key=lambda kv: -kv[1])),
        "modes": dict(sorted(modes.items(), key=lambda kv: -kv[1])),
        "perfect_per_run": round(sum(r.get("perfect", 0) for r in runs) / len(runs), 2),
        "hits_per_run": round(sum(r.get("hits_total", 0) for r in runs) / len(runs), 2),
        "deepest_district": max((r.get("district") or 0) for r in runs),
    }
