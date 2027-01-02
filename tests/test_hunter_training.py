"""The Hunter's trainer: it trains on what the game shows the Hunter, and ships what it trained.

And the shipped Hunter has to be the harder chaser: test players must last less
against it than against the Rookie's rules, and be caught more often.
"""

import random
import statistics

import numpy as np
import pytest

from phantom.headless import game
from phantom.players.archetypes import FAMILIES, make_player
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom.training import dqn
from phantom.training import episodes as ep
from phantom_chase import hunter

torch = pytest.importorskip("torch")


def test_an_exported_network_is_the_network_the_game_runs(tmp_path):
    torch.manual_seed(3)
    net = dqn.build_net(torch)
    path = tmp_path / "p.json"
    dqn.write_policy(dqn.numpy_weights(net), path, "test")
    shipped = hunter.Network(__import__("json").loads(path.read_text()))
    for x in np.random.default_rng(0).normal(size=(5, ep.INPUTS)).astype(np.float32):
        want = net(torch.from_numpy(x)).detach().numpy()
        assert np.allclose(shipped.q_values(list(map(float, x))), want, atol=1e-4)
    assert shipped.action_names == game.ChaserEnemy.ACTIONS
    assert dqn.read_policy(path)[0][0].shape == (128, ep.INPUTS)


def test_training_sees_and_chooses_exactly_as_the_shipped_hunter_does():
    """The same run, once with the game's HunterController and once as a training episode."""
    weights = dqn.read_policy(hunter.POLICY_FILE)
    owned = {"shoot": 2, "dash": 2, "double_jump": 1}

    set_seed(77)
    sim = make_sim(owned)
    sim.controller_factory = lambda: hunter.HunterController(game.ChaserEnemy.ACTIONS)
    sim.reset()
    player = make_player("dasher", 3)
    shipped = []
    for f in range(1500):
        sim.step(1 / 60, player(sim, f))
        shipped.append((round(sim.enemy.world_x, 3), sim.enemy.current_action))

    e = ep.Episode(random.Random(0), ep.Chooser(random.Random(0), weights), 3, 0.99,
                   family="dasher", player=3, owned=owned, seed=77, seconds=1500 / 60)
    trained = []
    while not e.step():
        trained.append((round(e.sim.enemy.world_x, 3), e.sim.enemy.current_action))
    trained.append((round(e.sim.enemy.world_x, 3), e.sim.enemy.current_action))
    assert trained == shipped


def test_rewards_add_up_to_the_catches_the_death_and_the_gap_closed():
    """With n=1 and no discount the rewards telescope: catches + death + phi(last) - phi(first),
    plus the pressure paid at every decision for how close it was."""
    e = ep.Episode(random.Random(5), ep.Chooser(random.Random(5), None, teacher=1.0), 1, 1.0,
                   family="cautious", player=1001, owned={}, seed=5, seconds=200)
    transitions = []
    while not e.step():
        transitions += e.take()
    transitions += e.take()
    assert e.died, "the scripted chaser should end a no-moves run inside 200 s"
    death = ep.PHANTOM_DEATH_REWARD if e.cause in ("phantom", "phantom_shot") else ep.DEATH_REWARD
    shots = 0.0      # a shot's reward is counted from the runner's health, so recount it
    total = sum(t[2] for t in transitions)
    shaped = ep.potential(e.segs[-1].gap) - ep.potential(e.segs[0].gap)
    pressure = sum(ep.pressure(seg.gap) for seg in e.segs)
    assert pressure > 0
    rest = total - shaped - death - ep.CATCH_REWARD * e.catches - pressure + ep.CROSS_PENALTY * e.crossings
    assert rest == pytest.approx(round(rest / ep.SHOT_REWARD) * ep.SHOT_REWARD, abs=1e-6)
    assert len(transitions) == len(e.segs)
    assert transitions[-1][4] == 0.0                 # the last one ends the run: nothing to bootstrap
    assert all(t[4] == 1.0 for t in transitions[:-1])


def test_n_step_transitions_bootstrap_n_decisions_on():
    e = ep.Episode(random.Random(2), ep.Chooser(random.Random(2), None, teacher=1.0), 3, 0.9,
                   family="hopper", player=1002, owned={}, seed=2, seconds=20)
    out = []
    while not e.step():
        out += e.take()
    out += e.take()
    xs = [s.x for s in e.segs]
    for t, (x, a, r, x2, g, teacher) in enumerate(out[:-3]):
        assert x is xs[t] and x2 is xs[t + 3] and g == pytest.approx(0.9 ** 3)
        assert teacher == e.segs[t].teacher and teacher in range(len(ep.ACTIONS))
        want = sum(e.segs[t + k].r * 0.9 ** k for k in range(3))
        assert r == pytest.approx(want)


def _survival(weights):
    games = []
    for family in sorted(FAMILIES):
        for player in (0, 1):
            chooser = ep.Chooser(random.Random(0), weights) if weights is not None else None
            e = ep.Episode(random.Random(0), chooser, 3, 0.99, family=family, player=player,
                           owned={"shoot": 2, "dash": 2, "double_jump": 1},
                           seed=10_000 * (player + 1), seconds=150)
            while not e.step():
                pass
            games.append((e.seconds, e.catches))
    secs = [g[0] for g in games]
    return statistics.fmean(secs), sum(g[1] for g in games) / (sum(secs) / 60)


@pytest.mark.slow
def test_the_hunter_is_harder_than_the_rookie():
    rookie_s, rookie_rate = _survival(None)
    hunter_s, hunter_rate = _survival(dqn.read_policy(hunter.POLICY_FILE))
    assert hunter_s < 0.8 * rookie_s, (hunter_s, rookie_s)
    assert hunter_rate > rookie_rate, (hunter_rate, rookie_rate)


def test_the_demonstration_loss_is_zero_only_when_the_rookies_action_leads_by_the_margin():
    qs = torch.tensor([[1.0, 0.5, 0.0], [1.0, 0.9, 0.0], [0.0, 2.0, 0.0]])
    teacher = torch.tensor([0, 0, 0])
    per = [float(dqn.demo_loss(torch, qs[i:i + 1], teacher[i:i + 1], 0.3)) for i in range(3)]
    assert per[0] == 0.0                              # leads by 0.5: nothing to push
    assert per[1] == pytest.approx(0.2)               # leads by 0.1: 0.2 short of the margin
    assert per[2] == pytest.approx(2.3)               # another action is preferred outright
    assert float(dqn.demo_loss(torch, qs, torch.tensor([-1, -1, -1]), 0.3)) == 0.0   # unlabelled


def test_pressure_pays_most_on_top_of_the_runner_and_nothing_far_back():
    assert ep.pressure(0) == pytest.approx(ep.PRESSURE_REWARD)
    assert ep.pressure(ep.PRESSURE_GAP / 2) == pytest.approx(ep.PRESSURE_REWARD / 2)
    assert ep.pressure(ep.PRESSURE_GAP) == 0.0 and ep.pressure(5000) == 0.0


def test_running_past_the_runner_is_counted_and_costs():
    """A flat-out Phantom that cannot stop where the runner is swings front and back past
    them -- the swirl players saw.  Each pass it was not thrown into is paid for."""
    def passes(seed):
        e = ep.Episode(random.Random(1), ep.Chooser(random.Random(1), None, teacher=1.0), 1, 1.0,
                       family="panicker", player=1003, owned={}, seed=seed, seconds=60)
        while not e.step():
            pass
        return e.crossings

    assert any(passes(seed) for seed in range(4, 12))       # one street may give it no chance to
    assert ep.CROSS_PENALTY > 0


def test_a_policy_loaded_to_fine_tune_is_the_policy_it_was(tmp_path):
    weights = dqn.read_policy(hunter.POLICY_FILE)
    net = dqn.build_net(torch)
    dqn.load_weights(torch, net, weights)
    for (w0, b0), (w1, b1) in zip(weights, dqn.numpy_weights(net)):
        assert np.array_equal(w0, w1) and np.array_equal(b0, b1)
