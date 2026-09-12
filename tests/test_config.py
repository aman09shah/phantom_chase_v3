"""Roadmap 0.7 — a run's settings must survive a round trip to disk."""

from phantom.config import AgentConfig, RunConfig, SimConfig


def test_defaults_match_the_agent_as_written():
    """If someone retunes QLearningAgent, this should fail and force a decision."""
    from phantom.headless import game

    agent = game.QLearningAgent()
    defaults = AgentConfig()
    assert (agent.alpha, agent.gamma, agent.epsilon) == (
        defaults.alpha, defaults.gamma, defaults.epsilon)


def test_round_trip_through_json(tmp_path):
    cfg = RunConfig(
        run_id="exp-001",
        notes="baseline",
        sim=SimConfig(seed=7, fps=60, max_steps=1800, owned_abilities={"dash": True}),
        agent=AgentConfig(alpha=0.25, gamma=0.99, epsilon=0.05),
    )
    path = cfg.save(tmp_path / "runs" / "exp-001" / "config.json")
    assert path.exists()

    loaded = RunConfig.load(path)
    assert loaded == cfg
    assert isinstance(loaded.sim, SimConfig)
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
