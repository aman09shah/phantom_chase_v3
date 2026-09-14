"""Roadmap 7.2: the master ablation table reads every number from the logs."""

import json

from phantom import claims


def test_verdicts_follow_the_interval():
    assert claims.direction_verdict([-2, -1]) == claims.SUPPORTED
    assert claims.direction_verdict([-1, 1]) == claims.NOT_SUPPORTED
    assert claims.direction_verdict([1, 2]) == claims.OPPOSITE
    assert claims.direction_verdict([0.2, 0.5], "higher") == claims.SUPPORTED
    assert claims.direction_verdict([0.6, 0.9], "lower", null=1.0) == claims.SUPPORTED


def _comparisons(diff, ci, a, b):
    return {"metrics": {"sim_seconds": {"comparisons": {f"{a}_vs_{b}": {
        "difference": diff, "difference_ci": ci, "label_a": a, "label_b": b,
        "permutation": {"p_value": 0.01}, "effect_size": {"delta": -0.1, "magnitude": "negligible"},
        "seeds_beating_baseline": 3, "n_seeds": 5}}}}}


def test_a_missing_result_is_pending_rather_than_dropped(tmp_path):
    rows = claims.build_claims(tmp_path)
    assert rows and all(c.verdict == claims.PENDING for c in rows)
    assert "C04-6" in {c.id for c in rows}


def test_a_claim_stated_the_other_way_round_flips_the_estimate(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps(_comparisons(-1.5, [-2.0, -1.0], "tabular", "dqn")))
    c = claims._chaser(claims.Results(tmp_path), "T", "", "", "x.json", "tabular_vs_dqn", "", flip=True)
    assert c.estimate == 1.5 and c.ci == [1.0, 2.0]
    assert c.verdict == claims.OPPOSITE


def test_a_difference_bunched_at_the_cap_is_inconclusive(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps(_comparisons(-2.0, [-3.0, -1.0], "dqn_pm", "dqn_history")))
    rows = ([{"condition": "dqn_pm", "player_died": False}] * 3 + [{"condition": "dqn_pm", "player_died": True}]
            + [{"condition": "dqn_history", "player_died": True}] * 4)
    (tmp_path / "h.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    c = claims._chaser(claims.Results(tmp_path), "T", "", "", "x.json", "dqn_pm_vs_dqn_history", "",
                       capped_from="h.jsonl")
    assert c.verdict == claims.INCONCLUSIVE
    assert "dqn_pm 75%" in c.note


def test_the_committed_results_give_the_reported_verdicts():
    by_id = {c.id: c for c in claims.build_claims("results")}
    assert by_id["C04-6"].verdict == claims.NOT_SUPPORTED        # the thesis comparison
    assert by_id["C04-4"].verdict == claims.SUPPORTED
    assert by_id["C04-7"].verdict == claims.INCONCLUSIVE
    assert by_id["C03-2"].verdict == claims.OPPOSITE
    assert by_id["C05-5"].verdict == claims.NOT_SUPPORTED


def test_every_claim_appears_once_in_the_table():
    rows = claims.build_claims("results")
    assert len({c.id for c in rows}) == len(rows)
    text = claims.markdown(rows)
    assert all(f"| {c.id} |" in text for c in rows)
