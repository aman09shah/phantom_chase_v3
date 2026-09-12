"""Roadmap 2.4-2.8 — the experiment protocol and the pipeline that reports it.

The failures worth catching here are silent ones: seed pools that overlap so the
"held-out" set was trained on, a direction convention that reports a worse
policy as better, or censored episodes quietly counted as successes.
"""

import json

import pytest

from phantom import experiment
from phantom.experiment import Protocol, compare_conditions


# ---- the protocol ---------------------------------------------------------

def test_seed_pools_do_not_overlap():
    """A held-out seed that was trained on is not held out."""
    protocol = Protocol()
    train = set(protocol.train_seeds())
    evaluate = set(protocol.eval_seeds())
    monitor = set(protocol.monitor_seeds())

    assert not train & evaluate
    assert not train & monitor
    assert not evaluate & monitor


def test_seed_pools_stay_disjoint_when_widened():
    """Pools are spaced, not adjacent, so growing one cannot collide."""
    protocol = Protocol(train_episodes=100_000, eval_episodes=5_000,
                        curve_episodes=5_000)
    assert not set(protocol.eval_seeds()) & set(protocol.monitor_seeds())


def test_pool_sizes_follow_the_configuration():
    protocol = Protocol(train_episodes=7, eval_episodes=3, curve_episodes=2)
    assert len(protocol.train_seeds()) == 7
    assert len(protocol.eval_seeds()) == 3
    assert len(protocol.monitor_seeds()) == 2


def test_default_protocol_meets_the_roadmap_minimum():
    """Roadmap 2.4: at least five seeds per condition."""
    assert len(Protocol().agent_seeds) >= 5


# ---- direction conventions ------------------------------------------------

@pytest.mark.parametrize("metric,difference,expected", [
    ("sim_seconds", -1.0, True),            # player dies sooner: better chaser
    ("sim_seconds", 1.0, False),
    ("mean_pursuit_distance", -50.0, True),
    ("return", 5.0, True),                  # more reward: better
    ("return", -5.0, False),
    ("contacts", 2.0, True),
])
def test_better_is_decided_per_metric_direction(metric, difference, expected):
    """Getting this backwards would report the worse policy as the winner."""
    assert experiment._is_better(difference, metric) is expected


def test_primary_metric_is_one_that_is_never_missing():
    """A censored primary metric would bias the comparison towards bad policies."""
    assert experiment.PRIMARY_METRIC == "sim_seconds"
    assert experiment.PRIMARY_METRIC in experiment.LOWER_IS_BETTER


# ---- aggregation ----------------------------------------------------------

def fake_episodes():
    """Learned survives ~10s, scripted ~20s, random ~30s. Lower is better."""
    rows = []
    for i in range(20):
        rows.append({"condition": "tabular", "agent_seed": i % 2,
                     "sim_seconds": 10.0 + i * 0.1, "return": 50.0,
                     "mean_pursuit_distance": 80.0, "contacts_per_minute": 30.0,
                     "decisions_to_first_contact": 100 if i % 4 else None})
        rows.append({"condition": "scripted", "agent_seed": None,
                     "sim_seconds": 20.0 + i * 0.1, "return": 30.0,
                     "mean_pursuit_distance": 160.0, "contacts_per_minute": 20.0,
                     "decisions_to_first_contact": 150})
        rows.append({"condition": "random", "agent_seed": i % 2,
                     "sim_seconds": 30.0 + i * 0.1, "return": -200.0,
                     "mean_pursuit_distance": 800.0, "contacts_per_minute": 10.0,
                     "decisions_to_first_contact": 300})
    return rows


def test_values_for_filters_by_condition_and_seed():
    rows = fake_episodes()
    assert len(experiment.values_for(rows, "tabular", "sim_seconds")) == 20
    assert len(experiment.values_for(rows, "tabular", "sim_seconds", agent_seed=0)) == 10


def test_values_for_drops_missing_observations():
    rows = fake_episodes()
    values = experiment.values_for(rows, "tabular", "decisions_to_first_contact")
    assert len(values) == 15
    assert all(v is not None for v in values)


def test_comparison_finds_the_learned_policy_better():
    result = compare_conditions(fake_episodes(), resamples=200, seed=0)
    entry = result["metrics"]["sim_seconds"]
    comparison = entry["comparisons"]["tabular_vs_scripted"]

    assert entry["lower_is_better"] is True
    assert comparison["target_better"] is True
    assert comparison["difference"] == pytest.approx(-10.0)
    assert comparison["seeds_beating_baseline"] == 2
    assert comparison["n_seeds"] == 2


def test_default_pairs_include_learner_versus_learner():
    """Roadmap 3.6 is a comparison between two learners, not against a baseline."""
    pairs = experiment.default_pairs(["tabular", "dqn", "scripted", "random"])
    assert ("dqn", "tabular") in pairs
    assert ("tabular", "scripted") in pairs
    assert ("dqn", "scripted") in pairs


def test_comparison_reports_the_censoring_rate():
    """5 of 60 rows have no time-to-first-contact; that has to be visible."""
    result = compare_conditions(fake_episodes(), resamples=100, seed=0)
    censored = result["metrics"]["decisions_to_first_contact"]["censored"]
    assert censored["missing"] == 5
    assert censored["total"] == 60


def test_every_condition_appears_in_the_results():
    result = compare_conditions(fake_episodes(), resamples=100, seed=0)
    conditions = result["metrics"]["sim_seconds"]["conditions"]
    assert set(conditions) == {"tabular", "scripted", "random"}
    assert conditions["tabular"]["n"] == 20


def test_per_seed_breakdown_has_one_row_per_trained_policy():
    result = compare_conditions(fake_episodes(), resamples=100, seed=0)
    per_seed = result["metrics"]["sim_seconds"]["per_agent_seed"]["tabular"]
    assert sorted(per_seed) == ["0", "1"]


# ---- the pipeline end to end ---------------------------------------------

@pytest.fixture(scope="module")
def tiny_run(tmp_path_factory):
    """A real but minimal experiment: two policies, a handful of episodes."""
    out = tmp_path_factory.mktemp("experiment") / "run"
    protocol = Protocol(train_episodes=20, agent_seeds=(0, 1), eval_episodes=4,
                        curve_every=10, curve_episodes=2, max_steps=600,
                        conditions=("tabular",))
    experiment.run_experiment(protocol, out_dir=out, resamples=100, verbose=False)
    return out


def test_experiment_writes_every_artifact(tiny_run):
    for name in ("episodes.jsonl", "curves.jsonl", "protocol.json",
                 "config.json", "comparisons.json", "summary.json"):
        assert (tiny_run / name).exists(), name
    assert (tiny_run / "policies" / "tabular_seed_0.json").exists()
    assert (tiny_run / "policies" / "tabular_seed_1.json").exists()


def test_every_condition_saw_the_same_evaluation_seeds(tiny_run):
    """The point of pairing: differences are policy, not level difficulty."""
    rows = experiment.load_jsonl(tiny_run / "episodes.jsonl")
    by_condition = {}
    for row in rows:
        by_condition.setdefault(row["condition"], []).append(row["seed"])
    seed_sets = {c: sorted(set(s)) for c, s in by_condition.items()}
    assert len(set(map(tuple, seed_sets.values()))) == 1


def test_evaluation_used_only_held_out_seeds(tiny_run):
    protocol = json.loads((tiny_run / "protocol.json").read_text(encoding="utf-8"))
    train = set(range(protocol["train_seed_base"],
                      protocol["train_seed_base"] + protocol["train_episodes"]))
    rows = experiment.load_jsonl(tiny_run / "episodes.jsonl")
    assert not {row["seed"] for row in rows} & train


def test_curve_starts_from_an_untrained_policy(tiny_run):
    """Episode 0 is the honest zero — what the agent does before learning."""
    curves = experiment.load_jsonl(tiny_run / "curves.jsonl")
    assert min(p["episode"] for p in curves) == 0


def test_report_builds_from_the_logs(tiny_run):
    from phantom import report

    text = report.build(tiny_run)
    # The heading names the run and its conditions rather than a phase number
    # baked into the source, which would mislabel every later experiment.
    assert f"# Results — `{tiny_run.name}`" in text
    assert "`tabular`" in text
    assert "Evaluation protocol" in text
    assert "Learned vs baselines" in text
    assert "scripted" in text and "random" in text


def test_plot_is_written(tiny_run):
    from phantom import plots

    path = plots.learning_curves(tiny_run)
    assert path.exists() and path.stat().st_size > 5_000
    assert path.with_suffix(".pdf").exists()


def test_the_whole_experiment_is_reproducible(tmp_path):
    """Same protocol, same seeds, same episodes — or none of this means anything."""
    protocol = Protocol(train_episodes=10, agent_seeds=(0,), eval_episodes=3,
                        curve_every=10, curve_episodes=2, max_steps=400,
                        conditions=("tabular",))

    def run(where):
        experiment.run_experiment(protocol, out_dir=where, resamples=50,
                                  verbose=False)
        return experiment.load_jsonl(where / "episodes.jsonl")

    assert run(tmp_path / "a") == run(tmp_path / "b")
