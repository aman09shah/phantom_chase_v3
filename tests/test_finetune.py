"""Roadmap 6.2: the player as the agent, and PPO from a clone."""

import numpy as np
import pytest
import torch

from phantom.players import clone, finetune
from phantom.players.archetypes import ALL_ABILITIES, make_player
from phantom.players.telemetry import Recorder
from phantom.runner import make_sim
from phantom.seeding import set_seed


def test_live_inputs_equal_the_inputs_a_clone_trains_on():
    """If these differed, a weak closed-loop clone could be a pipeline bug."""
    set_seed(5)
    sim = make_sim(ALL_ABILITIES)
    sim.reset()
    player, view = make_player("gunner", 5), finetune.PlayerView("gunner")
    recorder = Recorder("s", "p", "gunner")
    online = []
    for step in range(400):
        keys = player(sim, step)
        view.record(sim)
        if step % 4 == 0:
            online.append(view.inputs())
        recorder.before_step(sim, keys)
        sim.step(1 / 60, keys)
        recorder.after_step(sim)
        if step % 4 == 3:
            view.actions.append(int(clone.block_actions(recorder.arrays()[1][-4:])[0]))
    features, keys, events = recorder.arrays()
    offline, _ = clone.decision_inputs(clone.frame_inputs(features, events),
                                       clone.block_actions(keys), "gunner")
    assert np.array_equal(np.stack(online), offline)


def test_the_env_pays_for_time_and_charges_for_hits_and_death():
    env = finetune.PlayerEnv("dasher", max_frames=4000)
    assert env.reset(11).shape == (clone.INPUT_DIM,)
    _, reward, died, truncated = env.step(0)
    assert (died, truncated) == (False, False) and reward == pytest.approx(4 / 60)

    player, enemy = env.sim.player, env.sim.enemy
    player.health, player.invincible, player.shield_timer = 1, 0, 0
    enemy.world_x, enemy.y, enemy.stunned, enemy.attack_cooldown = player.world_x, player.y, 0, 0
    frames = env.frames
    _, reward, died, _ = env.step(0)
    assert died
    assert reward == pytest.approx((env.frames - frames) / 60 - 0.5 - 5.0)


def test_a_capped_episode_is_truncated_not_ended():
    env = finetune.PlayerEnv("hopper", max_frames=8)
    env.reset(3)
    assert env.step(0)[3] is False
    _, _, died, truncated = env.step(0)
    assert truncated and not died


def test_a_history_chaser_is_fed_every_frame(tmp_path):
    from phantom.agents.dqn import DQNAgent
    from phantom.headless import game
    from phantom.players.context import HistoryContext

    agent = DQNAgent(len(game.ChaserEnemy.ACTIONS), action_names=game.ChaserEnemy.ACTIONS,
                     seed=0, context_names=HistoryContext.names)
    factory = finetune.chaser_factory(agent.save(tmp_path / "chaser.pt"))
    env = finetune.PlayerEnv("gunner", max_frames=200, chaser=factory)
    env.reset(8)
    for _ in range(5):                                  # 20 frames, inside the 30-frame window
        env.step(6)
    assert isinstance(env.sim.enemy.controller, finetune.ContextChaser)
    assert env.frames == 20 and len(env.context.buffer.rows) == 20


def _tiny_clone():
    rng = np.random.default_rng(0)
    data = {"X": rng.normal(size=(300, clone.INPUT_DIM)).astype(np.float32),
            "y": rng.integers(0, 12, 300), "players": np.array(["a"] * 300),
            "families": np.array(["dasher"] * 300)}
    return clone.train_clone(data, data, hidden=(16,), max_epochs=1, patience=1)


def _cfg(episodes):
    return finetune.PPOConfig(episodes=episodes, rollout=24, epochs=1, minibatch=12, hidden=(16,))


def test_bc_rl_starts_from_the_clone_and_scratch_does_not():
    tiny = _tiny_clone()
    x = np.random.default_rng(2).normal(size=(4, clone.INPUT_DIM)).astype(np.float32)
    warm, _ = finetune.train_ppo(tiny, "bc_rl", cfg=_cfg(0), max_frames=40)
    cold, _ = finetune.train_ppo(tiny, "rl_scratch", cfg=_cfg(0), max_frames=40)
    assert np.allclose(warm.probabilities(x), tiny.probabilities(x))
    assert not np.allclose(cold.probabilities(x), tiny.probabilities(x))


def test_ppo_training_is_seeded():
    tiny = _tiny_clone()

    def weights(seed):
        policy, curve = finetune.train_ppo(tiny, "bc_rl", seed=seed, cfg=_cfg(3), max_frames=40)
        return torch.cat([p.flatten() for p in policy.net.parameters()])

    assert torch.equal(weights(1), weights(1))
    assert not torch.equal(weights(1), weights(2))


def test_behaviour_distance_is_zero_at_the_reference():
    reference = {"dasher": {m: (10.0, 2.0) for m in clone.METRICS}}
    rows = [{"family": "dasher", **{m: 10.0 for m in clone.METRICS}}]
    assert finetune.behaviour_distance(rows, reference) == 0.0
    rows[0]["jumps_per_min"] = 16.0
    assert finetune.behaviour_distance(rows, reference) == pytest.approx(1.0)   # 3 SDs / 3 metrics


def test_a_rate_real_players_never_vary_on_is_left_out():
    reference = {"dasher": {"jumps_per_min": (10.0, 2.0), "dashes_per_min": (5.0, 1.0),
                            "shots_per_min": (0.0, 0.0)}}                    # dashers never shoot
    rows = [{"family": "dasher", "jumps_per_min": 12.0, "dashes_per_min": 5.0, "shots_per_min": 3.0}]
    assert finetune.behaviour_distance(rows, reference) == pytest.approx(0.5)            # (1 + 0) / 2
    assert finetune.behaviour_distance(rows, reference, zero_sd="floor") > 1e5          # as registered
    pooled = {"jumps_per_min": 4.0, "dashes_per_min": 1.0, "shots_per_min": 3.0}
    assert finetune.behaviour_distance(rows, reference, scale=pooled) == pytest.approx(0.5)  # (0.5+0+1)/3
