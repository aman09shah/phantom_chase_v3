"""Regenerate every table and figure in the report (roadmap 7.1).

    python -m phantom.reproduce              # tables and figures from the committed logs, about a minute
    python -m phantom.reproduce --check      # the same, then fail if any table differs from git
    python -m phantom.reproduce --list       # every experiment, in order, with its last recorded wall time
    python -m phantom.reproduce --full       # rerun every experiment first (many hours), then the above
    python -m phantom.reproduce --full --from phase04_chase --jobs 12

Two stages. *Experiments* write the logs under ``results/`` and the recorded
datasets under ``data/``; they take hours and their results are committed, so
a reader does not have to run them to check the report. *Tables and figures*
are rebuilt from those logs and nothing else, which is what ``--check``
verifies: the committed tables are exactly what the committed logs produce.

Figures are compared loosely. PNGs can differ by a pixel between matplotlib and
font versions without any number changing, so a changed figure is reported but
does not fail the check; a changed table does.
"""

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Step:
    name: str
    roadmap: str
    argv: list
    jobs: bool = False            # accepts --jobs
    resume: bool = False          # accepts --resume
    timing: tuple = ()            # (file, key, ...) holding the last run's wall seconds
    outputs: list = field(default_factory=list)


EXPERIMENTS = [
    Step("benchmark", "1.1", ["phantom.reproduce", "--benchmark"], outputs=["results/harness/benchmark.json"]),
    Step("phase02", "2.1-2.8", ["phantom.experiment", "--out", "results/phase02", "--conditions", "tabular"],
         jobs=True, resume=True, timing=("results/phase02/summary.json", "wall_seconds")),
    Step("phase03", "3.2-3.7", ["phantom.experiment", "--out", "results/phase03",
                                "--conditions", "tabular,dqn,dqn_vanilla"],
         jobs=True, resume=True, timing=("results/phase03/summary.json", "wall_seconds")),
    Step("telemetry", "4.1, 4.2", ["phantom.players.dataset", "--out", "data/telemetry",
                                   "--per-family", "40", "--sessions", "3"]),
    Step("player_models", "4.5-4.8", ["phantom.players.evaluate", "--data", "data/telemetry",
                                      "--out", "results/phase04"]),
    Step("phase04_chase", "4.9, 4.10", ["phantom.experiment", "--out", "results/phase04_chase",
                                        "--player", "archetypes", "--conditions", "dqn,dqn_history,dqn_pm",
                                        "--player-model", "results/phase04/gbm.pkl",
                                        "--holdout-episodes", "100"],
         jobs=True, resume=True, timing=("results/phase04_chase/summary.json", "wall_seconds")),
    Step("signal_study", "5.1", ["phantom.dda.signal_study", "--out", "results/phase05"], jobs=True,
         timing=("results/phase05/signal_study.json", "seconds")),
    Step("dda_data", "5.2", ["phantom.dda.dataset", "--out", "data/dda"], jobs=True),
    Step("skill", "5.2, 5.3", ["phantom.dda.skill", "--data", "data/dda", "--out", "results/phase05"]),
    Step("dda_eval", "5.4-5.6", ["phantom.dda.evaluate", "--skill", "results/phase05", "--out", "results/phase05"],
         jobs=True, timing=("results/phase05/dda_eval.json", "protocol", "wall_seconds")),
    Step("clone", "6.1", ["phantom.players.clone", "--data", "data/telemetry", "--out", "results/phase06/clone"],
         jobs=True, timing=("results/phase06/clone/clone_eval.json", "wall_seconds")),
    Step("levels", "6.3", ["phantom.dda.evaluate", "--skill", "results/phase05", "--out", "results/phase06/levels",
                           "--conditions", "off,predictive,level,both",
                           "--profile-seed-base", "3000", "--seed-base", "8000000"],
         jobs=True, timing=("results/phase06/levels/dda_eval.json", "protocol", "wall_seconds")),
    Step("finetune", "6.2", ["phantom.players.finetune", "--out", "results/phase06/finetune"], jobs=True,
         timing=("results/phase06/finetune/finetune_eval.json", "wall_seconds")),
    Step("population", "6.4", ["phantom.population", "--out", "results/phase06/population"],
         jobs=True, resume=True, timing=("results/phase06/population/population_eval.json", "wall_seconds")),
]

LEARNING_CURVE_RUNS = ("phase02", "phase03", "phase04_chase")


def recorded_seconds(step, root="."):
    if not step.timing:
        return None
    path = Path(root) / step.timing[0]
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    for key in step.timing[1:]:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _duration(seconds):
    if seconds is None:
        return "not recorded"
    return f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} h"


def command(step, jobs=None, resume=False):
    argv = [sys.executable, "-m", *step.argv]
    if jobs and step.jobs:
        argv += ["--jobs", str(jobs)]
    if resume and step.resume:
        argv.append("--resume")
    return argv


def run_experiments(steps, jobs=None, resume=False):
    for step in steps:
        argv = command(step, jobs, resume)
        print(f"\n== {step.name} (roadmap {step.roadmap}): {' '.join(argv[2:])}", flush=True)
        start = time.perf_counter()
        if subprocess.run(argv).returncode != 0:
            raise SystemExit(f"{step.name} failed; fix it and continue with --from {step.name} --resume")
        print(f"== {step.name} done in {_duration(time.perf_counter() - start)}", flush=True)


def benchmark(out="results/harness/benchmark.json", episodes=200):
    from phantom.runner import benchmark as bench
    result = bench(episodes)
    result["python"] = sys.version.split()[0]
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"wrote {path}: {result['speedup_vs_rendered']:,.0f}x rendered play")
    return path


MANIFEST = "results/data_manifest.json"


def file_digest(path):
    """SHA-256 of what a file holds.

    For ``.npz`` recordings that is the arrays (names, dtypes, shapes, bytes),
    not the zip file: zip entries carry timestamps, so a faithful regeneration
    would never match byte for byte. Everything else is hashed as bytes.
    """
    import hashlib

    import numpy as np

    h = hashlib.sha256()
    path = Path(path)
    if path.suffix == ".npz":
        with np.load(path, allow_pickle=False) as arrays:
            for name in sorted(arrays.files):
                a = np.ascontiguousarray(arrays[name])
                h.update(f"{name}|{a.dtype.str}|{a.shape}|".encode())
                h.update(a.tobytes())
    else:
        h.update(path.read_bytes())
    return h.hexdigest()


def data_manifest(root="data"):
    root = Path(root)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    return {"root": root.as_posix(), "files": {p.relative_to(root).as_posix(): file_digest(p) for p in files}}


def verify_data(manifest_path=MANIFEST, root=None):
    """Files under ``root`` that are missing, extra or different from the manifest."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    current = data_manifest(root or manifest["root"])["files"]
    expected = manifest["files"]
    return {"missing": sorted(set(expected) - set(current)),
            "extra": sorted(set(current) - set(expected)),
            "different": sorted(k for k in set(expected) & set(current) if expected[k] != current[k])}


def tables_and_figures(results="results"):
    """Rebuild everything the report shows from the logs.  Returns (tables, figures)."""
    from phantom import claims, plots, report

    tables, figures = [], []
    for name in LEARNING_CURVE_RUNS:
        run = Path(results) / name
        if not (run / "curves.jsonl").exists():
            print(f"  skip {run}: no logs")
            continue
        png = plots.learning_curves(run)
        figures += [png, png.with_suffix(".pdf")]
        (run / "results.md").write_text(report.build(run), encoding="utf-8")
        tables.append(run / "results.md")
        print(f"  {run}: results.md, learning_curves.png/.pdf")
    finetuned = Path(results) / "phase06" / "finetune"
    if (finetuned / "episodes.jsonl").exists() and (finetuned / "finetune_eval.json").exists():
        from phantom.players import finetune
        finetune.write_summary(finetuned, Path(results) / "phase06" / "clone" / "clone_sessions.jsonl")
        tables.append(finetuned / "finetune_eval.json")
        print(f"  {finetuned}: finetune_eval.json")
    _, png = claims.write(results)
    tables += [Path(results) / "master_table.md", Path(results) / "claims.json"]
    figures += [png, png.with_suffix(".pdf")]
    print(f"  {results}: master_table.md, claims.json, {png.name}/.pdf")
    return tables, figures


def changed(paths):
    """Paths git reports as modified or untracked.  None when git cannot answer."""
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", *map(str, paths)],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [line[3:].strip() for line in out.splitlines() if line.strip()]


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default="results")
    ap.add_argument("--check", action="store_true", help="fail if a regenerated table differs from git")
    ap.add_argument("--list", action="store_true", help="list the experiments and stop")
    ap.add_argument("--full", action="store_true", help="rerun every experiment before the tables")
    ap.add_argument("--from", dest="start", metavar="STEP", help="with --full: start at this experiment")
    ap.add_argument("--only", metavar="STEPS", help="with --full: comma-separated experiments to run")
    ap.add_argument("--jobs", type=int, help="worker processes, for the experiments that take them")
    ap.add_argument("--resume", action="store_true", help="with --full: keep finished tasks")
    ap.add_argument("--manifest", action="store_true",
                    help=f"record content hashes of data/ in {MANIFEST} and stop")
    ap.add_argument("--verify-data", action="store_true",
                    help=f"compare data/ with {MANIFEST} and stop; fails on any difference")
    ap.add_argument("--benchmark", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.benchmark:
        benchmark()
        return
    if args.manifest:
        manifest = data_manifest()
        Path(MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        print(f"wrote {MANIFEST}: {len(manifest['files'])} files under {manifest['root']}/")
        return
    if args.verify_data:
        report = verify_data()
        for kind, paths in report.items():
            for path in paths:
                print(f"  {kind}: {path}")
        if any(report.values()):
            raise SystemExit("data/ is not the data behind the committed results")
        print("  data/ matches the manifest")
        return
    names = [s.name for s in EXPERIMENTS]
    if args.list:
        for step in EXPERIMENTS:
            print(f"  {step.name:14s} {step.roadmap:10s} {_duration(recorded_seconds(step)):>13s}   "
                  f"python -m {' '.join(step.argv)}")
        print("Recorded times are wall-clock on the machine that produced the committed results.")
        return
    if args.full:
        steps = EXPERIMENTS
        if args.start:
            if args.start not in names:
                raise SystemExit(f"--from {args.start}: choose from {', '.join(names)}")
            steps = steps[names.index(args.start):]
        if args.only:
            wanted = set(args.only.split(","))
            unknown = wanted - set(names)
            if unknown:
                raise SystemExit(f"--only: unknown {', '.join(sorted(unknown))}")
            steps = [s for s in steps if s.name in wanted]
        run_experiments(steps, args.jobs, args.resume)

    print("\n== tables and figures from the logs")
    tables, figures = tables_and_figures(args.results)
    if not args.check:
        return
    table_diff, figure_diff = changed(tables), changed(figures)
    if table_diff is None:
        raise SystemExit("--check needs git, to compare against the committed files")
    for path in figure_diff or []:
        print(f"  figure differs from git (not a failure): {path}")
    if table_diff:
        for path in table_diff:
            print(f"  TABLE DIFFERS: {path}")
        raise SystemExit("the committed tables are not what the committed logs produce")
    print(f"  all {len(tables)} tables match the committed files")


if __name__ == "__main__":
    _main()
