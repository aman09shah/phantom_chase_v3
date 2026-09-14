"""Phase 04, roadmap 4.9-4.11: player context for the chaser, and the archetype protocol."""

import numpy as np
import pytest

from phantom import experiment
from phantom.agents.dqn import DQNAgent
from phantom.agents.features import FEATURE_DIM
from phantom.config import RunConfig, SimConfig
from phantom.envs.chase_env import ChaseEnv
from phantom.headless import game
from phantom.players import archetypes
from phantom.players.context import ContextObs, FrameBuffer, HistoryContext, ModelContext
from phantom.players.dataset import EVENT_OFFSET, INPUT_FIELDS, split_players

ACTIONS = game.ChaserEnemy.ACTIONS


def _row(**events):
    row = np.zeros(len(INPUT_FIELDS), dtype=np.float32)
    for j, name in enumerate(("jump", "dash", "shoot")):
        row[EVENT_OFFSET + j] = events.get(name, 0)
    return row


# ---- context providers -------------------------------------------------------

def test_history_counts_frames_since_each_action():
    context = HistoryContext(window=10)
    for row in (_row(dash=1), _row(), _row(jump=1), _row(), _row()):
        context.buffer.rows.append(row)
    assert (context.values() * 10).tolist() == pytest.approx([2, 4, 10])


def test_cold_start_pads_with_the_first_frame_but_invents_no_actions():
    buffer = FrameBuffer(window=5)
    first = _row(jump=1)
    first[0] = 7.0
    buffer.rows.append(first)
    buffer.rows.append(_row())
    window = buffer.window_array()
    assert window.shape == (5, len(INPUT_FIELDS))
    assert (window[:4, 0] == 7.0).all()
    assert window[:3, EVENT_OFFSET:].sum() == 0
    assert window[3, EVENT_OFFSET] == 1           # the real first frame keeps its jump


class _StubModel:
    meta = {"window": 4}

    def __init__(self):
        self.calls = 0

    def predict_proba(self, X):
        self.calls += 1
        assert X.shape == (1, 4, len(INPUT_FIELDS))
        return np.array([[0.1, 0.2, 0.3, 0.4]])


def test_model_context_is_uniform_before_any_frame():
    assert ModelContext(_StubModel()).values().tolist() == pytest.approx([0.25] * 4)


def test_model_context_asks_the_model_once_per_frame():
    from phantom.nulls import NO_KEYS
    from phantom.runner import make_sim
    from phantom.seeding import set_seed

    model = _StubModel()
    context = ModelContext(model)
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for frame in (1, 2):
        context.before_step(sim)
        sim.step(1 / 60, NO_KEYS)
        context.after_step(sim)
        assert context.values().tolist() == pytest.approx([0.1, 0.2, 0.3, 0.4])
        context.values()                           # a second read in the same frame
        assert model.calls == frame                # is served from the cache


def test_context_obs_reads_through_to_the_observation():
    class Obs:
        dx = 3.0

    wrapped = ContextObs(Obs(), np.array([1.0]))
    assert wrapped.dx == 3.0
    assert wrapped.context.tolist() == [1.0]


# ---- environment and agent ---------------------------------------------------------

def _env(context, max_steps=400):
    config = RunConfig()
    config.sim = SimConfig(seed=0, max_steps=max_steps,
                           owned_abilities=dict(archetypes.ALL_ABILITIES))
    return ChaseEnv(config, player_policy=archetypes.make_player("dasher", 0), context=context)


def test_env_attaches_context_deterministically():
    def trace():
        env = _env(HistoryContext())
        obs = env.reset(seed=4)
        values, done = [obs.context.copy()], False
        while not done:
            obs, _, done, _ = env.step(ACTIONS.index("advance"))
            values.append(obs.context.copy())
        return np.stack(values)

    first, second = trace(), trace()
    assert first.shape[1] == len(HistoryContext.names)
    assert np.array_equal(first, second)
    assert (first < 1.0).any()                     # the dasher's actions register


def test_env_without_context_returns_the_plain_observation():
    assert isinstance(_env(None).reset(seed=1), game.ChaseObs)


def test_dqn_sizes_its_input_to_the_context_and_saves_it(tmp_path):
    agent = DQNAgent(len(ACTIONS), action_names=ACTIONS, seed=0,
                     context_names=HistoryContext.names)
    assert agent.input_dim == FEATURE_DIM + len(HistoryContext.names)
    obs = _env(HistoryContext()).reset(seed=2)
    action = agent.act_on(obs, training=False)
    loaded = DQNAgent.load(agent.save(tmp_path / "agent.pt"), expected_actions=ACTIONS)
    assert loaded.context_names == HistoryContext.names
    assert loaded.act_on(obs, training=False) == action


def test_dqn_with_context_refuses_an_observation_without_it():
    agent = DQNAgent(len(ACTIONS), action_names=ACTIONS, seed=0,
                     context_names=HistoryContext.names)
    with pytest.raises(AttributeError):
        agent.act_on(_env(None).reset(seed=2), training=False)


# ---- the archetype protocol ------------------------------------------------------------

def test_the_chaser_is_split_exactly_like_the_player_model():
    pools = experiment.player_pools(experiment.Protocol(player="archetypes"))
    profiles = archetypes.sample_profiles(per_family=40)
    split = split_players([{"player_id": p.player_id, "family": p.family} for p in profiles])
    for which, members in pools.items():
        assert {p.player_id for p in members} == {pid for pid, s in split.items() if s == which}
    assert {p.family for p in pools["holdout"]} == {"panicker"}


def _model_trained_on(monkeypatch, per_family=None, players=None):
    from types import SimpleNamespace
    from phantom.players import models

    if players is None and per_family is not None:
        pools = experiment.player_pools(experiment.Protocol(player="archetypes",
                                                            archetype_per_family=per_family))
        players = {which: sorted(p.player_id for p in ps) for which, ps in pools.items()}
    meta = {"window": 30} if players is None else {"window": 30, "players": players}
    monkeypatch.setattr(models, "load_player_model", lambda path: SimpleNamespace(meta=meta))


def test_a_player_model_trained_on_the_same_players_is_accepted(monkeypatch):
    protocol = experiment.Protocol(player="archetypes", player_model="gbm.pkl")
    _model_trained_on(monkeypatch, per_family=protocol.archetype_per_family)
    experiment._check_player_model_split(protocol, experiment.player_pools(protocol))


def test_a_player_model_trained_on_other_players_is_refused(monkeypatch):
    # 30 players per family is what the documented data command used to collect.
    protocol = experiment.Protocol(player="archetypes", player_model="gbm.pkl")
    _model_trained_on(monkeypatch, per_family=30)
    with pytest.raises(ValueError, match="--per-family 40"):
        experiment._check_player_model_split(protocol, experiment.player_pools(protocol))


def test_a_player_model_that_does_not_record_its_players_is_refused(monkeypatch):
    protocol = experiment.Protocol(player="archetypes", player_model="gbm.pkl")
    _model_trained_on(monkeypatch)
    with pytest.raises(ValueError, match="retrain"):
        experiment._check_player_model_split(protocol, experiment.player_pools(protocol))


def test_the_model_condition_is_compared_against_plain_history():
    pairs = experiment.default_pairs(["dqn", "dqn_history", "dqn_pm", "scripted", "random"])
    assert ("dqn_pm", "dqn_history") in pairs
    assert ("dqn_pm", "dqn") in pairs


def test_parallel_runs_write_exactly_what_a_sequential_run_does(tmp_path):
    def run(jobs):
        protocol = experiment.Protocol(
            train_episodes=2, agent_seeds=(0,), eval_episodes=2, curve_every=1000,
            curve_episodes=1, conditions=("dqn", "dqn_history"), player="archetypes",
            max_steps=120, holdout_episodes=2)
        out = tmp_path / f"jobs{jobs}"
        experiment.run_experiment(protocol, out_dir=out, resamples=50, verbose=False, jobs=jobs)
        return [(out / name).read_text(encoding="utf-8")
                for name in ("episodes.jsonl", "episodes_holdout.jsonl", "curves.jsonl")]

    assert run(1) == run(2)


def test_report_gives_the_held_out_family_its_own_section(tmp_path):
    from phantom import report

    protocol = experiment.Protocol(
        train_episodes=1, agent_seeds=(0,), eval_episodes=2, curve_every=1000,
        curve_episodes=1, conditions=("dqn",), player="archetypes",
        max_steps=120, holdout_episodes=2)
    experiment.run_experiment(protocol, out_dir=tmp_path, resamples=50, verbose=False)
    text = report.build(tmp_path)
    assert "## Held-out family (`panicker`)" in text
    assert "**test players**" in text
    assert "`episodes_holdout.jsonl`" in text
