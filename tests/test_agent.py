"""Roadmap 1.11 — the parts that fail silently.

Bucket boundaries and reward signs both invert without raising anything: the
code keeps running, the numbers keep looking plausible, and the result is wrong.
These are the tests that catch that.
"""

import numpy as np
import pytest

from phantom.agents.tabular import TabularQLearner
from phantom.config import AgentConfig
from phantom.headless import game

ACTIONS = game.ChaserEnemy.ACTIONS


def obs(**kw):
    """A ChaseObs with sensible defaults, overridden per test."""
    base = dict(dx=150.0, dy=0.0, dist=150.0, closure=0.0, player_speed=3.5,
                ground_ahead=True, barrier_ahead=False, on_ground=True,
                ability_ready=False, grace=0.0)
    base.update(kw)
    return game.ChaseObs(**base)


# ---- discretisation -------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    (0.0, 0), (99.9, 0),
    (100.0, 1), (199.9, 1),      # an exact edge belongs to the upper bucket
    (200.0, 2), (399.9, 2),
    (400.0, 3), (599.9, 3),
    (600.0, 4), (999.9, 4),
    (1000.0, 5), (10_000.0, 5),  # everything above the last edge shares a bucket
])
def test_distance_buckets_are_left_exclusive(value, expected):
    assert TabularQLearner.bucket(value, TabularQLearner.DIST_BINS) == expected


@pytest.mark.parametrize("dy,expected", [
    (-200.0, 0), (-80.0, 1), (-30.0, 2), (0.0, 2), (30.0, 3), (80.0, 4),
])
def test_vertical_buckets_cover_above_level_and_below(dy, expected):
    assert TabularQLearner.bucket(dy, TabularQLearner.DY_BINS) == expected


def test_closure_buckets_split_losing_holding_gaining():
    b = lambda v: TabularQLearner.bucket(v, TabularQLearner.CLOSURE_BINS)
    assert b(-1.0) == 0      # losing ground
    assert b(0.0) == 1       # holding pace
    assert b(1.0) == 2       # gaining


def test_discretize_packs_features_in_the_documented_order():
    state = TabularQLearner.discretize(obs(
        dist=250.0, dy=50.0, closure=0.5,
        ground_ahead=True, barrier_ahead=False, on_ground=True, ability_ready=True))
    assert state == (2, 3, 2, 1, 0, 1, 1)
    assert len(state) == len(TabularQLearner.STATE_FEATURES)


def test_being_hopelessly_far_is_its_own_state():
    """Roadmap-adjacent: a state the agent cannot distinguish is one it cannot escape.

    600px and 1,226px used to share a bucket while the reward punished both,
    leaving no gradient back towards the player.
    """
    far = TabularQLearner.discretize(obs(dist=700.0))
    hopeless = TabularQLearner.discretize(obs(dist=1300.0))
    assert far != hopeless


def test_state_space_is_the_size_the_docstring_claims():
    sizes = (len(TabularQLearner.DIST_BINS) + 1,
             len(TabularQLearner.DY_BINS) + 1,
             len(TabularQLearner.CLOSURE_BINS) + 1,
             2, 2, 2, 2)
    assert np.prod(sizes) == 1440


def test_barrier_ahead_is_part_of_the_state():
    """The reward charges for barrier collisions, so the state has to see them."""
    clear = TabularQLearner.discretize(obs(barrier_ahead=False))
    blocked = TabularQLearner.discretize(obs(barrier_ahead=True))
    assert clear != blocked


# ---- exploration ----------------------------------------------------------

def test_epsilon_decays_from_start_to_end_and_stops():
    agent = TabularQLearner(len(ACTIONS), AgentConfig(
        epsilon_start=1.0, epsilon_end=0.05, epsilon_decay_steps=1000))
    assert agent.epsilon == pytest.approx(1.0)

    agent.steps = 500
    assert agent.epsilon == pytest.approx(0.525)

    agent.steps = 1000
    assert agent.epsilon == pytest.approx(0.05)

    agent.steps = 10_000_000
    assert agent.epsilon == pytest.approx(0.05)


def test_frozen_policy_never_explores():
    agent = TabularQLearner(len(ACTIONS), AgentConfig(epsilon_start=1.0))
    state = (0, 0, 0, 0, 0, 0, 0)
    agent.q(state)[3] = 1.0
    assert {agent.act(state, training=False) for _ in range(50)} == {3}


def test_untrained_agent_does_not_always_pick_action_zero():
    """All-zero rows must break ties uniformly, not by argmax's first-index rule."""
    agent = TabularQLearner(len(ACTIONS), AgentConfig(epsilon_start=0.0, epsilon_end=0.0))
    state = (0, 0, 0, 0, 0, 0, 0)
    picks = {agent.act(state, training=False) for _ in range(200)}
    assert len(picks) > 1


# ---- learning -------------------------------------------------------------

def test_terminal_transitions_do_not_bootstrap():
    """The value beyond the end of an episode is zero, not the next state's."""
    agent = TabularQLearner(len(ACTIONS), AgentConfig(alpha=1.0, gamma=0.99))
    s, s2 = (0,) * 7, (1, 0, 0, 0, 0, 0, 0)
    agent.q(s2)[:] = 100.0

    agent.observe(s, 0, reward=1.0, next_state=s2, done=True)
    assert agent.q(s)[0] == pytest.approx(1.0)

    agent.observe(s, 1, reward=1.0, next_state=s2, done=False)
    assert agent.q(s)[1] == pytest.approx(1.0 + 0.99 * 100.0)


def test_learning_moves_the_value_towards_the_target():
    agent = TabularQLearner(len(ACTIONS), AgentConfig(alpha=0.5, gamma=0.0))
    s = (0,) * 7
    agent.observe(s, 2, reward=10.0, next_state=s, done=True)
    assert agent.q(s)[2] == pytest.approx(5.0)
    agent.observe(s, 2, reward=10.0, next_state=s, done=True)
    assert agent.q(s)[2] == pytest.approx(7.5)


def test_step_counter_drives_the_decay():
    agent = TabularQLearner(len(ACTIONS), AgentConfig(epsilon_decay_steps=10))
    before = agent.epsilon
    for _ in range(5):
        agent.observe((0,) * 7, 0, 0.0, (0,) * 7, False)
    assert agent.steps == 5
    assert agent.epsilon < before


# ---- persistence ----------------------------------------------------------

def test_policy_survives_a_round_trip(tmp_path):
    agent = TabularQLearner(len(ACTIONS), AgentConfig(alpha=0.3), action_names=ACTIONS)
    agent.q((1, 2, 0, 1, 0, 1, 0))[:] = [1, 2, 3, 4, 5, 6]
    agent.steps, agent.episodes = 4321, 17

    path = agent.save(tmp_path / "policy.json")
    loaded = TabularQLearner.load(path, expected_actions=ACTIONS)

    assert loaded.steps == 4321
    assert loaded.episodes == 17
    assert loaded.config.alpha == 0.3
    assert loaded.q_table.keys() == agent.q_table.keys()
    np.testing.assert_allclose(loaded.q((1, 2, 0, 1, 0, 1, 0)), [1, 2, 3, 4, 5, 6])


def test_loading_a_policy_from_a_different_action_space_is_refused(tmp_path):
    """A policy trained on other actions is meaningless, not merely worse."""
    agent = TabularQLearner(3, action_names=("left", "right", "wait"))
    path = agent.save(tmp_path / "stale.json")
    with pytest.raises(ValueError, match="trained on actions"):
        TabularQLearner.load(path, expected_actions=ACTIONS)


def test_saved_policy_records_the_config_that_produced_it(tmp_path):
    import json

    from phantom.config import RunConfig

    cfg = RunConfig(run_id="exp-7")
    agent = TabularQLearner(len(ACTIONS), action_names=ACTIONS)
    path = agent.save(tmp_path / "policy.json", run_config=cfg)

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["run_config"]["run_id"] == "exp-7"
    assert saved["action_names"] == list(ACTIONS)
    assert saved["state_features"] == list(TabularQLearner.STATE_FEATURES)
