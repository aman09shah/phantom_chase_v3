"""The master ablation table (roadmap 7.2): every claim the report makes, one row each.

A row is a sentence from the report, the test behind it, the estimate read from
the logged results and a verdict decided by a fixed rule. The wording lives
here; no number does. When a result file changes the table changes with it, and
a claim whose file does not exist yet is listed as *pending* instead of being
dropped, so a gap stays visible.

    python -m phantom.claims          # results/master_table.md, claims.json, headline_effects.png

Claims are phrased the way the roadmap posed them, as hypotheses, so a verdict
can come out "opposite": "Double DQN beats tabular Q-learning" is the question
3.6 asked, and the answer on this game is the reverse.
"""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

SUPPORTED = "supported"
NOT_SUPPORTED = "not supported"
OPPOSITE = "opposite"
INCONCLUSIVE = "inconclusive"
DESCRIPTIVE = "descriptive"
PENDING = "pending"

VERDICT_RULES = {
    SUPPORTED: "the 95% CI excludes no effect, in the claimed direction (or the pre-registered count is met)",
    NOT_SUPPORTED: "the 95% CI includes no effect (or the count is not met)",
    OPPOSITE: "the 95% CI excludes no effect, in the other direction",
    INCONCLUSIVE: "the CI excludes no effect, but more than half the episodes of a compared "
                  "condition reached the episode cap, so the difference is bunched at the cap",
    DESCRIPTIVE: "a measurement, not a test",
    PENDING: "the result file does not exist yet",
}

# A held-out comparison with more than this share of capped episodes is read as
# a direction, not a result (evaluation-protocol limitation 12).
CENSORED_SHARE = 0.5


@dataclass
class Claim:
    id: str
    roadmap: str
    claim: str
    test: str
    kind: str                 # seconds | ratio | f1 | count | value | speedup
    source: str
    short: str = ""           # figure label
    panel: str = ""           # figure panel: chaser | player | spread; empty to leave out
    better: str = "lower"     # which direction the claim predicts
    estimate: float = None
    ci: list = None
    detail: str = ""
    verdict: str = PENDING
    note: str = ""


# ---------------------------------------------------------------------------
# rules
# ---------------------------------------------------------------------------

def direction_verdict(ci, better="lower", null=0.0):
    lo, hi = ci
    if better == "lower":
        return SUPPORTED if hi < null else OPPOSITE if lo > null else NOT_SUPPORTED
    return SUPPORTED if lo > null else OPPOSITE if hi < null else NOT_SUPPORTED


def interval_verdict(a, b):
    """``a`` claimed above ``b``, from two separate intervals rather than a paired test."""
    return SUPPORTED if a[0] > b[1] else OPPOSITE if a[1] < b[0] else NOT_SUPPORTED


def _p(p):
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


class Results:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, rel):
        return self.root / rel

    def json(self, rel):
        p = self.path(rel)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def jsonl(self, rel):
        p = self.path(rel)
        if not p.exists():
            return None
        with open(p, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------------------
# claim builders, one per phase
# ---------------------------------------------------------------------------

CHASER_TEST = ("player survival (s), learned minus reference; 5 policies x 100 held-out "
               "episodes; bootstrap 95% CI, permutation test")


def _chaser(res, cid, roadmap, claim, rel, key, short, flip=False, panel="chaser",
            capped_from=None):
    """A chaser comparison from ``phantom.experiment``'s comparisons file.

    ``flip`` states the claim as ``label_b`` beating ``label_a``.
    """
    c = Claim(cid, roadmap, claim, CHASER_TEST, "seconds", f"{rel} [{key}]", short=short, panel=panel)
    data = res.json(rel)
    if data is None:
        return c
    comp = data["metrics"]["sim_seconds"]["comparisons"][key]
    diff, (lo, hi) = comp["difference"], comp["difference_ci"]
    if flip:
        diff, lo, hi = -diff, -hi, -lo
    c.estimate, c.ci = diff, [lo, hi]
    c.detail = (f"{_p(comp['permutation']['p_value'])}, delta {comp['effect_size']['delta']:+.2f}; "
                f"{comp['label_a']} better on {comp['seeds_beating_baseline']}/{comp['n_seeds']} seeds")
    c.verdict = direction_verdict(c.ci, "lower")
    if capped_from:
        rows = res.jsonl(capped_from) or []
        shares = {}
        for label in (comp["label_a"], comp["label_b"]):
            mine = [r for r in rows if r["condition"] == label]
            if mine:
                shares[label] = sum(not r["player_died"] for r in mine) / len(mine)
        if shares:
            c.note = "capped: " + ", ".join(f"{k} {v:.0%}" for k, v in shares.items())
            if c.verdict in (SUPPORTED, OPPOSITE) and max(shares.values()) > CENSORED_SHARE:
                c.verdict = INCONCLUSIVE
    return c


def harness(res):
    rel = "harness/benchmark.json"
    c = Claim("H-1", "1.1", "The headless simulation runs hundreds of times faster than rendered play",
              "steps per second with no renderer or clock, against the 60 steps per second of play",
              "speedup", rel, better="higher")
    data = res.json(rel)
    if data:
        c.estimate = data["speedup_vs_rendered"]
        c.detail = f"{data['steps_per_second']:,.0f} steps/s over {data['episodes']} episodes"
        c.verdict = DESCRIPTIVE
        c.note = "depends on the machine; regenerated by phantom.reproduce"
    return [c]


def phase02(res):
    rel = "phase02/comparisons.json"
    return [
        _chaser(res, "C02-1", "2.3, 2.6", "Tabular Q-learning makes a better chaser than the scripted "
                "rules it replaced", rel, "tabular_vs_scripted", "tabular vs scripted"),
        _chaser(res, "C02-2", "2.2", "Tabular Q-learning makes a better chaser than a random one",
                rel, "tabular_vs_random", "tabular vs random", panel=""),
    ]


def phase03(res):
    rel = "phase03/comparisons.json"
    return [
        _chaser(res, "C03-1", "3.6", "Double DQN makes a better chaser than the scripted rules",
                rel, "dqn_vs_scripted", "Double DQN vs scripted"),
        _chaser(res, "C03-2", "3.6", "Double DQN makes a better chaser than tabular Q-learning",
                rel, "tabular_vs_dqn", "Double DQN vs tabular", flip=True),
        _chaser(res, "C03-3", "3.7", "Double Q-learning improves on vanilla DQN",
                rel, "dqn_vanilla_vs_dqn", "Double vs vanilla DQN", flip=True),
    ]


def phase04(res):
    rel = "phase04/player_models.json"
    f1_test = "macro-F1, 95% CI from resampling players; baselines: majority, one-step Markov, lift-based Markov"
    c1 = Claim("C04-1", "4.5, 4.6, 4.8", "Gradient boosting predicts a held-out player's next action "
               "better than every trivial baseline", "test players: " + f1_test, "f1",
               f"{rel} [models.gbm.test]", better="higher")
    c2 = Claim("C04-2", "4.7", "A GRU on raw frames predicts better than gradient boosting on window features",
               "test-player macro-F1 intervals of the two models", "f1", f"{rel} [models.gru.test]",
               better="higher")
    c3 = Claim("C04-3", "4.8", "The player model still beats the baselines on a play style it never saw",
               "held-out panickers: " + f1_test, "f1", f"{rel} [models.gbm.holdout]", better="higher")
    data = res.json(rel)
    if data:
        m = data["models"]
        baselines = ("majority", "markov", "markov_balanced")
        for c, split in ((c1, "test"), (c3, "holdout")):
            best = max(baselines, key=lambda k: m[k][split]["macro_f1"])
            c.estimate, c.ci = m["gbm"][split]["macro_f1"], list(m["gbm"][split]["macro_f1_ci"])
            c.detail = f"best baseline ({best}) {m[best][split]['macro_f1']:.3f}"
            c.verdict = SUPPORTED if c.ci[0] > m[best][split]["macro_f1"] else NOT_SUPPORTED
        c3.note = f"test players {m['gbm']['test']['macro_f1']:.3f}: transfer costs a third of the score"
        gru, gbm = m["gru"]["test"], m["gbm"]["test"]
        c2.estimate, c2.ci = gru["macro_f1"], list(gru["macro_f1_ci"])
        c2.detail = (f"gradient boosting {gbm['macro_f1']:.3f} "
                     f"[{gbm['macro_f1_ci'][0]:.3f}, {gbm['macro_f1_ci'][1]:.3f}]")
        c2.verdict = interval_verdict(gru["macro_f1_ci"], gbm["macro_f1_ci"])
        c2.note = "two separate intervals, not a paired test"

    chase = "phase04_chase/comparisons.json"
    holdout = "phase04_chase/comparisons_holdout.json"
    return [c1, c2, c3,
            _chaser(res, "C04-4", "4.10", "Player history makes a better chaser than plain DQN",
                    chase, "dqn_history_vs_dqn", "history vs plain DQN"),
            _chaser(res, "C04-5", "4.9, 4.10", "Player-model predictions make a better chaser than plain DQN",
                    chase, "dqn_pm_vs_dqn", "player model vs plain DQN"),
            _chaser(res, "C04-6", "4.10 (thesis)", "Player-model predictions make a better chaser than "
                    "player history alone", chase, "dqn_pm_vs_dqn_history", "player model vs history"),
            _chaser(res, "C04-7", "4.10", "... and against a play style neither saw in training",
                    holdout, "dqn_pm_vs_dqn_history", "player model vs history (held-out)",
                    capped_from="phase04_chase/episodes_holdout.jsonl"),
            _chaser(res, "C04-8", "4.10", "A history-aware DQN makes a better chaser than the scripted rules",
                    chase, "dqn_history_vs_scripted", "history vs scripted", panel=""),
            ]


def _ratio(res, cid, roadmap, claim, rel, condition, metric, short):
    names = {"hits": "hit rate", "survival": "survival time"}
    c = Claim(cid, roadmap, claim,
              f"across-player SD of {names[metric]} against `off`, 100 players x 3 sessions on identical "
              "levels; paired player-bootstrap CI", "ratio", f"{rel} [conditions.{condition}]",
              short=short, panel="spread")
    data = res.json(rel)
    if data is None:
        return c
    entry, off = data["conditions"][condition], data["conditions"]["off"]
    c.estimate, c.ci = entry[f"{metric}_sd_ratio"], list(entry[f"{metric}_sd_ratio_ci"])
    c.detail = (f"runs in the flow band {entry['in_band_fraction']:.0%} (off {off['in_band_fraction']:.0%}); "
                f"capped {entry['capped_fraction']:.0%}")
    c.verdict = direction_verdict(c.ci, "lower", null=1.0)
    return c


def phase05(res):
    c1 = Claim("C05-1", "5.1", "Hits per minute is a repeatable, player-level signal",
               "ICC(1) over three sessions of 40 players, next to the other candidate signals",
               "value", "phase05/signal_study.json [icc1]", better="higher")
    sig = res.json("phase05/signal_study.json")
    if sig:
        icc = sig["icc1"]
        c1.estimate = icc["hits_per_min"]
        c1.detail = ", ".join(f"{k} {v:.2f}" for k, v in sorted(icc.items(), key=lambda kv: -kv[1]))
        c1.verdict = DESCRIPTIVE
        c1.note = "chosen over coins and distance because it measures pressure, not routing"

    c2 = Claim("C05-2", "5.2", "The first 30 s of a run predict the rest of its hit rate better than "
               "assuming it continues", "MAE gain of gradient boosting over persistence, 5-fold CV by "
               "player, player-bootstrap CI", "value", "phase05/skill.json [cross_validation.models.gbm]",
               better="higher")
    skill = res.json("phase05/skill.json")
    if skill:
        models = skill["cross_validation"]["models"]
        gbm = models["gbm"]
        c2.estimate, c2.ci = gbm["mae_gain_over_persistence"], list(gbm["mae_gain_ci"])
        c2.detail = f"MAE {gbm['mae']:.2f} vs {models['persistence']['mae']:.2f}; R^2 {gbm['r2']:.2f}"
        c2.verdict = direction_verdict(c2.ci, "higher")

    rel = "phase05/dda_eval.json"
    return [c1, c2,
            _ratio(res, "C05-3", "5.5", "Feedback DDA narrows the spread of hit rates across players",
                   rel, "feedback", "hits", "feedback: hit-rate spread"),
            _ratio(res, "C05-4", "5.5", "Predictive DDA narrows the spread of hit rates across players",
                   rel, "predictive", "hits", "predictive: hit-rate spread"),
            _ratio(res, "C05-5", "5.5 (roadmap criterion)", "Predictive DDA narrows the spread of survival "
                   "time across players", rel, "predictive", "survival", "predictive: survival spread"),
            ]


def _finetune(res):
    rel = "phase06/finetune/finetune_eval.json"
    test = ("player survival (s) against the frozen 4.10 history chaser, 5 policies x 100 episodes, "
            "120 s cap; bootstrap 95% CI, permutation test")
    c1 = Claim("C06-3", "6.2 (1)", "Starting RL from the clone survives longer than RL from scratch on the "
               "same budget", test, "seconds", f"{rel} [comparisons.bc_rl_vs_rl_scratch]",
               short="clone warm start vs scratch", panel="player", better="higher")
    c2 = Claim("C06-4", "6.2 (2)", "Fine-tuning from the clone plays more like the real players than RL "
               "from scratch", "mean absolute standardised difference from real players' jump, dash and "
               "shot rates, per policy seed; bootstrap CI", "value",
               f"{rel} [comparisons.distance_bc_rl_minus_rl_scratch]", better="lower")
    c3 = Claim("C06-5", "6.2 (3)", "Fine-tuning makes the clone survive longer", test, "seconds",
               f"{rel} [comparisons.bc_rl_vs_bc]", short="fine-tuned vs clone", panel="player",
               better="higher")
    data = res.json(rel)
    if data is None:
        return [c1, c2, c3]
    conds = data["conditions"]
    for c, key, base in ((c1, "bc_rl_vs_rl_scratch", "rl_scratch"), (c3, "bc_rl_vs_bc", "bc")):
        comp = data["comparisons"][key]
        c.estimate, c.ci = comp["difference"], list(comp["difference_ci"])
        base_mean = conds[base]["seconds"]["mean"]
        seeds = conds["bc_rl"]["per_seed"].values()
        beating = sum(s["seconds"] > base_mean for s in seeds)
        c.detail = (f"{_p(comp['permutation']['p_value'])}, delta {comp['effect_size']['delta']:+.2f}; "
                    f"bc_rl above {base} on {beating}/{len(seeds)} seeds")
        c.verdict = direction_verdict(c.ci, "higher")
    comp = data["comparisons"]["distance_bc_rl_minus_rl_scratch"]
    c2.estimate, c2.ci = comp["difference"], list(comp["difference_ci"])
    c2.detail = (f"bc_rl {conds['bc_rl']['behaviour_distance']:.2f}, rl_scratch "
                 f"{conds['rl_scratch']['behaviour_distance']:.2f}, clone {conds['bc']['behaviour_distance']:.2f}")
    c2.verdict = direction_verdict(c2.ci, "lower")
    checks = [(label, data["comparisons"].get(f"distance_{key}_bc_rl_minus_rl_scratch"))
              for key, label in (("pooled_sd", "pooled SD"), ("unrepaired", "unrepaired"))]
    checks = [f"{label} {v['difference']:+.3g} [{v['difference_ci'][0]:+.3g}, {v['difference_ci'][1]:+.3g}]"
              for label, v in checks if v]
    if checks:
        c2.note = "an undefined pair dropped after results were seen; checks: " + "; ".join(checks)
    return [c1, c2, c3]


def _population(res):
    rel = "phase06/population/population_eval.json"
    test = ("held-out panicker survival (s), minus the archetype-trained chasers; 5 policies x 100 "
            "episodes, 120 s cap; bootstrap 95% CI")
    claims = {c: Claim(cid, "6.4 (primary)", text, test, "seconds",
                       f"{rel} [comparisons.holdout:{c}_vs_archetypes]", short=short, panel="chaser")
              for c, cid, text, short in (
                  ("population", "C06-8", "Training against a population of archetypes, clones and "
                   "fine-tuned players makes a better chaser against an unseen play style",
                   "population vs archetypes (held-out)"),
                  ("self_play", "C06-9", "Self-play training makes a better chaser against an unseen "
                   "play style", "self-play vs archetypes (held-out)"))}
    secondary = Claim("C06-10", "6.4 (secondary)", "No new training regime costs more than 2 s against "
                      "the test players", "upper 95% CI bound of test-player survival difference against "
                      "archetypes, below +2 s for every condition", "seconds",
                      f"{rel} [comparisons.test:*_vs_archetypes]")
    data = res.json(rel)
    if data is None:
        return [*claims.values(), secondary]
    capped_base = data["holdout"].get("archetypes", {}).get("capped_fraction")
    for condition, c in claims.items():
        comp = data["comparisons"].get(f"holdout:{condition}_vs_archetypes")
        if comp is None:
            continue
        c.estimate, c.ci = comp["difference"], list(comp["difference_ci"])
        c.detail = (f"{_p(comp['permutation']['p_value'])}, delta {comp['effect_size']['delta']:+.2f}; "
                    f"better on {comp['seeds_beating']}/{comp['n_seeds']} seeds")
        c.verdict = direction_verdict(c.ci, "lower")
        shares = {condition: data["holdout"][condition]["capped_fraction"], "archetypes": capped_base}
        c.note = "capped: " + ", ".join(f"{k} {v:.0%}" for k, v in shares.items() if v is not None)
        if c.verdict in (SUPPORTED, OPPOSITE) and max(v for v in shares.values() if v is not None) > CENSORED_SHARE:
            c.verdict = INCONCLUSIVE
    tests = {k.split(":")[1].replace("_vs_archetypes", ""): v for k, v in data["comparisons"].items()
             if k.startswith("test:")}
    if tests:
        worst = max(tests, key=lambda k: tests[k]["difference_ci"][1])
        secondary.estimate = tests[worst]["difference"]
        secondary.ci = list(tests[worst]["difference_ci"])
        secondary.detail = "; ".join(f"{k} {v['difference']:+.2f} [{v['difference_ci'][0]:+.2f}, "
                                     f"{v['difference_ci'][1]:+.2f}]" for k, v in tests.items())
        secondary.verdict = SUPPORTED if all(v["difference_ci"][1] < 2.0 for v in tests.values()) else NOT_SUPPORTED
        secondary.note = f"worst: {worst}"
    return [*claims.values(), secondary]


def phase06(res):
    rel = "phase06/clone/clone_eval.json"
    c1 = Claim("C06-1", "6.1", "A behavioural clone predicts held-out players' decisions better than both "
               "baselines", "macro-F1 over 12 actions on the 32 test players, 95% CI from resampling "
               "players; baselines: repeat the last decision, the family's action frequencies", "f1",
               f"{rel} [open_loop]", better="higher")
    c2 = Claim("C06-2", "6.1 (criterion)", "Clones play like the players they copy", "family-metric pairs "
               "whose clone median lies inside the real players' IQR; usable at 16 or more of 20",
               "count", f"{rel} [closed_loop]", better="higher")
    data = res.json(rel)
    if data:
        ol = data["open_loop"]
        best = max(("repeat_last", "family_frequency"), key=lambda k: ol[k]["macro_f1"])
        c1.estimate, c1.ci = ol["clone"]["macro_f1"], list(ol["clone"]["macro_f1_ci"])
        c1.detail = f"best baseline ({best}) {ol[best]['macro_f1']:.3f}; accuracy {ol['clone']['accuracy']:.3f}"
        c1.verdict = SUPPORTED if c1.ci[0] > ol[best]["macro_f1"] else NOT_SUPPORTED
        cl = data["closed_loop"]
        c2.estimate = cl["passed"]
        c2.detail = f"{cl['passed']} of {cl['total']} pairs"
        c2.verdict = SUPPORTED if cl["usable"] else NOT_SUPPORTED

    rel = "phase06/levels/dda_eval.json"
    return [c1, c2, *_finetune(res),
            _ratio(res, "C06-6", "6.3 (criterion)", "Conditioning level difficulty on skill narrows the spread "
                   "of survival time", rel, "level", "survival", "levels: survival spread"),
            _ratio(res, "C06-7", "6.3 (replication)", "Predictive threat DDA narrows the spread of survival "
                   "time, on 100 new players", rel, "predictive", "survival",
                   "predictive: survival spread (new players)"),
            *_population(res)]


BUILDERS = (harness, phase02, phase03, phase04, phase05, phase06)

SECTIONS = (("H", "Research harness (Phase 01)"), ("C02", "Phase 02: measurement and baselines"),
            ("C03", "Phase 03: deep reinforcement learning"), ("C04", "Phase 04: player modelling"),
            ("C05", "Phase 05: dynamic difficulty"), ("C06", "Phase 06: stretch contributions"))


def build_claims(results="results"):
    res = Results(results)
    return [claim for builder in BUILDERS for claim in builder(res)]


# ---------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------

def _number(kind, value, signed=False):
    if kind == "seconds":
        return f"{value:+.2f}" if signed else f"{value:.2f}"
    if kind == "f1":
        return f"{value:.3f}"
    if kind == "count":
        return f"{value:.0f}"
    if kind == "speedup":
        return f"{value:,.0f}x"
    return f"{value:+.2f}" if signed else f"{value:.2f}"


def estimate_text(c):
    if c.estimate is None:
        return "—"
    signed = c.kind == "seconds" or (c.kind == "value" and c.ci is not None and c.id != "C05-1")
    text = _number(c.kind, c.estimate, signed) + (" s" if c.kind == "seconds" else "")
    if c.ci:
        text += f" [{_number(c.kind, c.ci[0], signed)}, {_number(c.kind, c.ci[1], signed)}]"
    return text


def markdown(claims, results="results"):
    lines = []
    add = lines.append
    counts = {v: sum(c.verdict == v for c in claims) for v in VERDICT_RULES}
    add("# Master ablation table")
    add("")
    add(f"Generated by `python -m phantom.claims` from `{results}/`. Each row is a claim the "
        "report makes, phrased as the hypothesis the roadmap posed; the estimate and verdict are read "
        "from the logged results by a fixed rule, never typed. A claim without a row is not made.")
    add("")
    add(f"**{len(claims)} claims:** " + ", ".join(f"{n} {v}" for v, n in counts.items() if n) + ".")
    add("")
    add("| verdict | rule |")
    add("|---|---|")
    for verdict, rule in VERDICT_RULES.items():
        add(f"| {verdict} | {rule} |")
    add("")
    add("Seconds are player survival. For a chaser, less is better; for a player (6.2), more is. "
        "Differences are the claimed side minus the reference.")
    add("")
    for prefix, title in SECTIONS:
        rows = [c for c in claims if c.id.split("-")[0] == prefix]
        if not rows:
            continue
        add(f"## {title}")
        add("")
        add("| ID | roadmap | claim | estimate [95% CI] | detail | verdict |")
        add("|---|---|---|---|---|---|")
        for c in rows:
            detail = c.detail + (f" ({c.note})" if c.note else "")
            verdict = f"**{c.verdict}**" if c.verdict == SUPPORTED else c.verdict
            add(f"| {c.id} | {c.roadmap} | {c.claim} | {estimate_text(c)} | {detail or '—'} | {verdict} |")
        add("")
        add("<details><summary>Tests and sources</summary>")
        add("")
        for c in rows:
            add(f"- **{c.id}** {c.test}. `{results}/{c.source}`")
        add("")
        add("</details>")
        add("")
    return "\n".join(lines)


def _effect(c):
    """Estimate and CI turned so that right of zero supports the claim."""
    if c.kind == "ratio":                       # spread ratio -> % reduction in spread
        return ((1 - c.estimate) * 100, [(1 - c.ci[1]) * 100, (1 - c.ci[0]) * 100])
    if c.better == "lower":
        return -c.estimate, [-c.ci[1], -c.ci[0]]
    return c.estimate, list(c.ci)


PANEL_TITLES = {
    "chaser": ("Chaser comparisons", "seconds of player survival removed (s)"),
    "player": ("Player policies (6.2)", "seconds of survival gained (s)"),
    "spread": ("Difficulty adjustment", "reduction in across-player spread (%)"),
}


def headline_figure(claims, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from phantom import plots

    marks = {SUPPORTED: dict(marker="o", color=plots.LEARNER_COLORS[0], fill=True),
             OPPOSITE: dict(marker="X", color=plots.LEARNER_COLORS[1], fill=True),
             NOT_SUPPORTED: dict(marker="o", color=plots.INK_MUTED, fill=False),
             INCONCLUSIVE: dict(marker="D", color=plots.INK_MUTED, fill=False)}
    panels = [(p, [c for c in claims if c.panel == p and c.estimate is not None and c.ci])
              for p in PANEL_TITLES]
    panels = [(p, rows) for p, rows in panels if rows]
    heights = [len(rows) + 1.6 for _, rows in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(9.5, 0.36 * sum(heights) + 1.2),
                             gridspec_kw={"height_ratios": heights}, facecolor=plots.SURFACE, squeeze=False)
    for ax, (panel, rows) in zip(axes[:, 0], panels):
        plots._style_axes(ax)
        ax.grid(True, axis="x", color=plots.GRID, linewidth=0.8)
        ax.grid(False, axis="y")
        ax.axvline(0, color=plots.INK, linewidth=1.0, zorder=2)
        for i, c in enumerate(rows):
            y = len(rows) - 1 - i
            value, (lo, hi) = _effect(c)
            m = marks.get(c.verdict, marks[NOT_SUPPORTED])
            ax.plot([lo, hi], [y, y], color=m["color"], linewidth=2, solid_capstyle="round", zorder=3)
            ax.plot([value], [y], marker=m["marker"], markersize=8, zorder=4, linestyle="none",
                    markerfacecolor=m["color"] if m["fill"] else plots.SURFACE,
                    markeredgecolor=m["color"] if m["fill"] else plots.INK_MUTED, markeredgewidth=1.6)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([f"{c.id}  {c.short}" for c in reversed(rows)], fontsize=9, color=plots.INK)
        ax.set_ylim(-0.7, len(rows) - 0.3)
        low, high = ax.get_xlim()
        span = max(abs(low), abs(high))
        ax.set_xlim(-span * 1.05, span * 1.05)
        title, xlabel = PANEL_TITLES[panel]
        ax.set_title(title, fontsize=10, color=plots.INK, loc="left", pad=8)
        ax.set_xlabel(f"{xlabel}   ·   right of zero supports the claim", fontsize=9, color=plots.INK_MUTED)
    handles = [plt.Line2D([], [], color=m["color"], marker=m["marker"], linestyle="-", linewidth=2,
                          markerfacecolor=m["color"] if m["fill"] else plots.SURFACE,
                          markeredgecolor=m["color"] if m["fill"] else plots.INK_MUTED, label=v)
               for v, m in marks.items() if any(c.verdict == v for _, rows in panels for c in rows)]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, fontsize=9,
               labelcolor=plots.INK_MUTED, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("Headline effects with 95% confidence intervals, from the master ablation table",
                 fontsize=11, color=plots.INK, x=0.012, ha="left")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, facecolor=plots.SURFACE, bbox_inches="tight")
    fig.savefig(out_path.with_suffix(".pdf"), facecolor=plots.SURFACE, bbox_inches="tight",
                metadata={"CreationDate": None})
    plt.close(fig)
    return out_path


def write(results="results", out=None):
    out = Path(out or results)
    claims = build_claims(results)
    out.mkdir(parents=True, exist_ok=True)
    (out / "master_table.md").write_text(markdown(claims, Path(results).as_posix()), encoding="utf-8")
    (out / "claims.json").write_text(json.dumps([asdict(c) for c in claims], indent=2), encoding="utf-8")
    figure = headline_figure(claims, out / "headline_effects.png")
    return claims, figure


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default="results")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    claims, figure = write(args.results, args.out)
    for c in claims:
        estimate = estimate_text(c).replace("—", "-")      # consoles without UTF-8
        print(f"  {c.id:7s} {c.verdict:14s} {estimate:28s} {c.claim[:70]}")
    print(f"wrote master_table.md, claims.json and {figure.name} to {args.out or args.results}")


if __name__ == "__main__":
    _main()
