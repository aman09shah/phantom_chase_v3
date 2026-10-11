"""Roadmap 0.7 — a run's settings must survive a round trip to disk."""

from phantom.config import AgentConfig, RewardConfig, RunConfig, SimConfig


def test_agent_defaults_reach_the_learner():
    """A config field nobody reads is a hyperparameter nobody is really setting."""
    from phantom.agents.tabular import TabularQLearner

    cfg = AgentConfig(alpha=0.42, gamma=0.5, epsilon_start=0.9,
                      epsilon_end=0.1, epsilon_decay_steps=10)
    agent = TabularQLearner(6, cfg)
    assert agent.config.alpha == 0.42
    assert agent.epsilon == 0.9


def test_action_repeat_buys_a_usable_discount_horizon():
    """Guards the fix for the original gamma=0.9 at 60 decisions/second.

    Effective horizon is 1/(1-gamma) decisions; at 60fps with an action repeat
    it is that many repeats' worth of frames. Anything under a second cannot
    represent a jump, let alone an ability.
    """
    cfg = AgentConfig()
    horizon_seconds = (1.0 / (1.0 - cfg.gamma)) * cfg.action_repeat / 60.0
    assert horizon_seconds > 3.0


def test_round_trip_through_json(tmp_path):
    cfg = RunConfig(
        run_id="exp-001",
        notes="baseline",
        sim=SimConfig(seed=7, fps=60, max_steps=1800, owned_abilities={"dash": True}),
        reward=RewardConfig(closure=2.0, contact=8.0),
        agent=AgentConfig(alpha=0.25, gamma=0.995, epsilon_end=0.02),
    )
    path = cfg.save(tmp_path / "runs" / "exp-001" / "config.json")
    assert path.exists()

    loaded = RunConfig.load(path)
    assert loaded == cfg
    assert isinstance(loaded.sim, SimConfig)
    assert isinstance(loaded.reward, RewardConfig)
    assert isinstance(loaded.agent, AgentConfig)
    assert loaded.sim.owned_abilities == {"dash": True}


def test_partial_dict_falls_back_to_defaults():
    loaded = RunConfig.from_dict({"run_id": "sparse", "sim": {"seed": 3}})
    assert loaded.run_id == "sparse"
    assert loaded.sim.seed == 3
    assert loaded.sim.fps == SimConfig().fps
    assert loaded.agent == AgentConfig()


def test_configs_do_not_share_mutable_defaults():
    a, b = RunConfig(), RunConfig()
    a.sim.owned_abilities["dash"] = True
    assert b.sim.owned_abilities == {}
