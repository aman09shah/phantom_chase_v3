"""Roadmap 7.1: one command rebuilds the report's tables from the logs."""

import importlib.util
from pathlib import Path

from phantom import reproduce


def _step(name):
    return next(s for s in reproduce.EXPERIMENTS if s.name == name)


def test_every_step_runs_a_real_module_with_flags_it_accepts():
    for step in reproduce.EXPERIMENTS:
        spec = importlib.util.find_spec(step.argv[0])
        assert spec is not None, step.name
        source = Path(spec.origin).read_text(encoding="utf-8")
        flags = [a for a in step.argv[1:] if a.startswith("--")]
        flags += ["--jobs"] * step.jobs + ["--resume"] * step.resume
        for flag in flags:
            assert f'"{flag}"' in source, (step.name, flag)


def test_jobs_and_resume_go_only_to_steps_that_take_them():
    names = [s.name for s in reproduce.EXPERIMENTS]
    assert len(set(names)) == len(names)
    assert "--jobs" not in reproduce.command(_step("skill"), jobs=4, resume=True)
    assert reproduce.command(_step("phase02"), jobs=4, resume=True)[-3:] == ["--jobs", "4", "--resume"]


def test_data_is_recorded_before_the_steps_that_read_it():
    order = [s.name for s in reproduce.EXPERIMENTS]
    assert order.index("telemetry") < order.index("player_models") < order.index("phase04_chase")
    assert order.index("dda_data") < order.index("skill") < order.index("dda_eval") < order.index("levels")
    assert order.index("clone") < order.index("finetune") < order.index("population")


def test_the_data_manifest_hashes_arrays_not_zip_bytes(tmp_path):
    import json
    import time

    import numpy as np

    root = tmp_path / "data"
    (root / "p-0000").mkdir(parents=True)
    arrays = {"features": np.arange(12, dtype=np.float32).reshape(3, 4), "keys": np.zeros(3, dtype=np.int8)}
    np.savez_compressed(root / "p-0000" / "s0.npz", **arrays)
    (root / "index.jsonl").write_text('{"session": "s0"}\n')
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(reproduce.data_manifest(root)))

    time.sleep(2.1)                                        # zip timestamps have 2 s resolution
    np.savez_compressed(root / "p-0000" / "s0.npz", **arrays)
    assert not any(reproduce.verify_data(manifest, root).values())

    arrays["keys"][1] = 1
    np.savez_compressed(root / "p-0000" / "s0.npz", **arrays)
    (root / "extra.json").write_text("{}")
    report = reproduce.verify_data(manifest, root)
    assert report == {"missing": [], "extra": ["extra.json"], "different": ["p-0000/s0.npz"]}


def test_the_committed_results_tables_are_what_the_committed_logs_produce():
    from phantom import report
    for name in reproduce.LEARNING_CURVE_RUNS:
        run = Path("results") / name
        assert report.build(run) == (run / "results.md").read_text(encoding="utf-8"), name
