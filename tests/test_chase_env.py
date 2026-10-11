"""Roadmap 1.3-1.7 — the agent is actually driving, and the reward says so.

The most important test in this file is
:func:`test_a_large_gap_no_longer_overrides_the_chosen_action`.  That override
is what made the previous learned policy inert: its action was a multiplier on a
rule-based chase, and whenever the player got more than ~200px ahead the result
was reassigned outright.  Since the chaser is slower than the world scroll, that
was most of the time.
"""

import pytest

from phantom.config import RewardConfig, RunConfig, SimConfig
from phantom.envs.chase_env import ChaseEnv
from phantom.headless import game
from phantom.nulls import NO_KEYS
from phantom.runner import idle_policy, make_sim, sprinter_policy
from phantom.seeding import set_seed

ACTIONS = game.ChaserEnemy.ACTIONS
A = {name: i for i, name in enumerate(ACTIONS)}


class FixedController:
    """Always returns the same named action."""

    def __init__(self, name):
        self.index = A[name]

    def act(self, obs):
        return self.index

    def reset(self):
        pass


def fresh_sim(seed=0):
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    return sim


# ---- the agent is in control ---------------------------------------------

def test_a_large_gap_no_longer_overrides_the_chosen_action():
    """Far behind the player — squarely inside the old catch-up ladder's range.

    The old code forced ``vx = speed * 3.5`` here regardless of the policy.  A
    'retreat' action must still move the chaser away from the player.
    """
    sim = fresh_sim()
    enemy = sim.enemy
    enemy.world_x = sim.player.world_x - 1200.0   # old ladder's top rung
    enemy.controller = FixedController("retreat")
    enemy.begin_decision()

    sim.step(1 / 60, NO_KEYS)

    assert enemy.vx <= 0.0, "a large gap reassigned vx toward the player"


def test_hold_actually_holds_even_when_trailing():
    sim = fresh_sim()
    enemy = sim.enemy
    enemy.world_x = sim.player.world_x - 1200.0
    enemy.controller = FixedController("hold")
    enemy.begin_decision()

    sim.step(1 / 60, NO_KEYS)

    assert enemy.vx == pytest.approx(0.0)


def test_sprint_is_faster_than_advance():
    sim = fresh_sim()
    enemy = sim.enemy
    enemy._last_dx = 500.0

    enemy.apply_action(A["advance"])
    advance_vx = enemy.vx
    enemy.apply_action(A["sprint"])

    assert enemy.vx == pytest.approx(advance_vx * enemy.SPRINT_MULT)
    assert enemy.vx > advance_vx > 0


def test_every_action_does_something_distinct():
    """The old set had two actions that changed nothing at all."""
    sim = fresh_sim()
    enemy = sim.enemy
    enemy._last_dx = 500.0
    enemy.on_ground = True

    outcomes = set()
    for name in ACTIONS:
        enemy.vx = enemy.vy = 0.0
        enemy.on_ground = True
        enemy.ability_requested = False
        enemy.apply_action(A[name])
        outcomes.add((round(enemy.vx, 4), round(enemy.vy, 4), enemy.ability_requested))

    assert len(outcomes) == len(ACTIONS)


def test_the_ability_action_really_triggers_an_ability():
    """'use_ability' used to be in the action list while abilities ran on a timer."""
    sim = fresh_sim()
    enemy = sim.enemy
    enemy.ability_cycle_timer = enemy.ability_cycle_interval
    enemy.ability_cooldown = 0
    enemy.current_ability = None
    enemy._last_dx = 200.0

    enemy.apply_action(A["ability"])
    assert enemy.ability_requested is True

    enemy._activate_ability(difficulty=0, allow_activation=True)
    assert enemy.telegraph is not None and enemy.current_ability is None   # it winds up first
    for _ in range(game.PHANTOM_TELL_FRAMES):
        enemy._update_ability(game.Player(), game.ParticleSystem())
    assert enemy.current_ability is not None


def test_abilities_do_not_fire_unrequested():
    sim = fresh_sim()
    enemy = sim.enemy
    enemy.ability_cycle_timer = enemy.ability_cycle_interval * 4
    enemy.ability_cooldown = 0
    enemy.current_ability = None
    enemy.ability_requested = False

    enemy._activate_ability(difficulty=0, allow_activation=True)
    assert enemy.current_ability is None


# ---- reward ---------------------------------------------------------------

def env_with(reward=None, **sim_kw):
    cfg = RunConfig(sim=SimConfig(**sim_kw), reward=reward or RewardConfig())
    return ChaseEnv(cfg, player_policy=sprinter_policy)


def test_closing_the_gap_scores_better_than_losing_it():
    """Sign check. An inverted closure term would train the chaser to flee."""
    rewards = {}
    for name in ("sprint", "retreat"):
        env = env_with()
        env.reset(seed=0)
        _, reward, _, info = env.step(A[name])
        rewards[name] = (reward, info["closure"])

    assert rewards["sprint"][1] > rewards["retreat"][1]
    assert rewards["sprint"][0] > rewards["retreat"][0]


def test_closure_is_measured_in_the_players_reference_frame():
    """Keeping exact pace scores ~0, regardless of how fast the world scrolls."""
    env = env_with()
    env.reset(seed=0)
    _, _, _, info = env.step(A["advance"])
    assert -1.0 <= info["closure"] <= 1.0


def test_contact_is_rewarded_with_the_configured_weight():
    reward_cfg = RewardConfig(closure=0.0, contact=5.0, obstacle=0.0,
                              stun=0.0, lost=0.0, step_cost=0.0)
    env = env_with(reward=reward_cfg)
    env.reset(seed=0)

    total, contacts = 0.0, 0
    for _ in range(400):
        _, reward, done, info = env.step(A["sprint"])
        total += reward
        contacts += info["contacts"]
        if done:
            break

    assert contacts > 0, "the chaser never reached the player"
    assert total == pytest.approx(5.0 * contacts)


def test_losing_the_player_is_penalised_rather_than_corrected():
    """Roadmap 1.3: express 'stay on screen' as reward, never as an override."""
    reward_cfg = RewardConfig(closure=0.0, contact=0.0, obstacle=0.0, stun=0.0,
                              lost=1.0, lost_distance=100.0, step_cost=0.0)
    env = env_with(reward=reward_cfg)
    env.reset(seed=0)
    _, reward, _, info = env.step(A["retreat"])

    assert info["distance"] > 100.0
    assert reward == pytest.approx(-1.0)


def test_zero_weights_produce_zero_reward():
    reward_cfg = RewardConfig(closure=0.0, contact=0.0, obstacle=0.0,
                              stun=0.0, lost=0.0, step_cost=0.0)
    env = env_with(reward=reward_cfg)
    env.reset(seed=0)
    assert env.step(A["advance"])[1] == pytest.approx(0.0)


# ---- environment contract -------------------------------------------------

def test_step_returns_the_gym_style_tuple():
    env = env_with()
    obs = env.reset(seed=0)
    assert isinstance(obs, game.ChaseObs)

    obs, reward, done, info = env.step(0)
    assert isinstance(obs, game.ChaseObs)
    assert isinstance(reward, float)
    assert isinstance(done, bool)
    assert info["action"] == ACTIONS[0]


def test_step_before_reset_is_an_error():
    with pytest.raises(RuntimeError, match="reset"):
        env_with().step(0)


def test_episode_truncates_at_max_steps():
    env = env_with(max_steps=40)
    env.reset(seed=0)
    done = False
    while not done:
        _, _, done, info = env.step(A["hold"])
    assert info["truncated"] is True
    assert env.steps >= 40


def test_episode_terminates_when_the_player_dies():
    env = env_with(max_steps=100_000)
    env.reset(seed=0)
    done = False
    while not done:
        _, _, done, info = env.step(A["sprint"])
    assert info["player_died"] is True
    assert env.episode_summary()["player_died"] is True


def test_resetting_with_the_same_seed_reproduces_the_episode():
    """Note the horizon: every seed shares an identical opening.

    The first ~70 decisions (about 4.7s) are the same whatever the seed, because
    the world generator lays down a flat starting stretch before it begins
    varying terrain. Worth remembering when reading evaluation numbers — short
    episodes are partly measuring a prefix every run has in common.
    """
    def rollout(seed):
        env = env_with()
        env.reset(seed=seed)
        out = []
        for i in range(150):
            _, reward, done, info = env.step(i % len(ACTIONS))
            out.append((round(reward, 6), round(info["distance"], 6)))
            if done:
                break
        return out

    assert rollout(3) == rollout(3)
    assert rollout(3) != rollout(4)


def test_action_repeat_controls_frames_per_decision():
    cfg = RunConfig()
    cfg.agent.action_repeat = 7
    env = ChaseEnv(cfg, player_policy=idle_policy)
    env.reset(seed=0)
    env.step(0)
    assert env.steps == 7
    assert env.decisions == 1
