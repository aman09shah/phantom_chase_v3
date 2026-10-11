"""Roadmap 6.4: training the chaser against populations and in self-play."""

import numpy as np
import pytest

from phantom import population
from phantom.players import clone


def _tiny_clone():
    rng = np.random.default_rng(0)
    data = {"X": rng.normal(size=(200, clone.INPUT_DIM)).astype(np.float32),
            "y": rng.integers(0, 12, 200), "players": np.array(["a"] * 200),
            "families": np.array(["dasher"] * 200)}
    return clone.train_clone(data, data, hidden=(16,), max_epochs=1, patience=1)


def test_rotation_interleaves_groups_and_cycles_their_members():
    assert population.rotate([["a1", "a2"], ["b1"]]) == ["a1", "b1", "a2", "b1"]


def test_policy_players_cycle_families_with_their_own_seeds():
    players = population.policy_players([_tiny_clone()], count=8, tag="t")
    assert [p.family for p in players[:4]] == list(clone.TRAIN_FAMILIES)
    assert len({p.seed for p in players}) == 8 and len({p.player_id for p in players}) == 8


def _small():
    protocol = population.make_protocol(train_episodes=6, eval_episodes=2, holdout_episodes=2,
                                        max_steps=120)
    return protocol, population.make_config(max_steps=120)


def test_self_play_adds_a_player_group_each_generation_but_the_last():
    from phantom.players.finetune import PPOConfig
    protocol, config = _small()
    tiny = _tiny_clone()
    cfg = PPOConfig(episodes=1, rollout=8, epochs=1, minibatch=8, hidden=(16,))
    learner, curve, info = population.train_condition("self_play", 0, protocol, config, tiny,
                                                      player_cfg=cfg, player_frames=40)
    g = population.GROUP_SIZE
    assert info["pool_sizes"] == [2 * g, 3 * g, 4 * g]
    assert len(info["player_survival"]) == 2
    assert learner.episodes == protocol.train_episodes


def test_the_population_rotates_archetypes_clones_and_fine_tuned_players():
    protocol, config = _small()
    tiny = _tiny_clone()
    learner, _, _ = population.train_condition("population", 1, protocol, config, tiny, finetuned=[tiny])
    assert learner.episodes == protocol.train_episodes
    with pytest.raises(ValueError):
        population.train_condition("archetypes", 1, protocol, config, tiny)


def test_the_held_out_family_is_scored_with_the_longer_cap():
    from phantom.agents.dqn import DQNAgent
    from phantom.headless import game
    from phantom.players.context import HistoryContext
    protocol, config = _small()
    agent = DQNAgent(len(game.ChaserEnemy.ACTIONS), action_names=game.ChaserEnemy.ACTIONS, seed=0,
                     context_names=HistoryContext.names)
    test, holdout = population.evaluate_chaser(agent, 0, protocol, config, holdout_frames=240)
    assert {r["cap_frames"] for r in test} == {120} and {r["cap_frames"] for r in holdout} == {240}
    assert {r["family"] for r in holdout} == {"panicker"}
    assert all(r["steps"] <= r["cap_frames"] for r in test + holdout)


def test_the_summary_compares_every_condition_with_the_archetype_chasers():
    rows = []
    for condition, base in (("archetypes", 40.0), ("population", 35.0)):
        for seed in range(2):
            for i in range(4):
                rows.append({"condition": condition, "agent_seed": seed, "sim_seconds": base + i + seed,
                             "capped": False})
    summary = population.summarise(rows, rows)
    comp = summary["comparisons"]["holdout:population_vs_archetypes"]
    assert comp["difference"] == pytest.approx(-5.0) and comp["n_seeds"] == 2
    assert summary["comparisons"]["test:population_vs_archetypes"]["within_2s_of_archetypes"]
