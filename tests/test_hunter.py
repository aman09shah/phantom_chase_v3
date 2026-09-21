"""Hunter mode runs the capstone's history chaser exactly, with no PyTorch or numpy."""

import pytest

from phantom.headless import game
from phantom_chase import hunter

torch = pytest.importorskip("torch")

from phantom.agents import features
from phantom.agents.dqn import DQNAgent
from phantom.config import RunConfig
from phantom.envs.chase_env import ChaseEnv
from phantom.players import context as ctx
from phantom.players.archetypes import make_player
from tools.export_hunter import POLICIES, SHIPPED_SEED

ACTIONS = game.ChaserEnemy.ACTIONS


def test_features_are_the_ones_it_was_trained_on():
    assert hunter.FEATURE_NAMES == features.FEATURE_NAMES
    assert hunter.CLIP == features.CLIP
    assert [s for *_, s in hunter.CONTINUOUS] == [s for *_, s in features._CONTINUOUS]
    assert hunter.WINDOW == ctx.WINDOW and hunter.EVENTS == ctx.EVENTS


def test_the_shipped_file_is_the_shipped_seed():
    net = hunter.load_network()
    assert net.action_names == ACTIONS
    assert net.context_names == ("since_jump", "since_dash", "since_shoot")


class _Both:
    """The training-time history provider, with the game's own History fed alongside."""

    def __init__(self):
        self.theirs = ctx.HistoryContext()
        self.ours = hunter.History()
        self._before = None

    def reset(self, sim):
        self.theirs.reset(sim)
        self.ours.reset()

    def before_step(self, sim):
        self.theirs.before_step(sim)
        self._before = hunter.body_state(sim.player)

    def after_step(self, sim):
        self.theirs.after_step(sim)
        self.ours.add(hunter.detect_events(self._before, hunter.body_state(sim.player)))

    def values(self):
        return self.theirs.values()


@pytest.mark.parametrize("family, level", [("dasher", 1_000_003), ("hopper", 1_000_011), ("gunner", 1_000_020)])
def test_it_chooses_what_the_trained_network_chooses(family, level):
    """Same inputs, same values, same action, decision after decision of a real chase."""
    agent = DQNAgent.load(POLICIES / f"dqn_history_seed_{SHIPPED_SEED}.pt", ACTIONS)
    net = hunter.load_network()
    both = _Both()
    cfg = RunConfig()
    cfg.agent.action_repeat = 4
    env = ChaseEnv(cfg, player_policy=make_player(family, 0), context=both)
    obs = env.reset(seed=level)
    decisions = 0
    done = False
    while not done and decisions < 400:
        ours = hunter.encode(obs) + both.ours.values()
        theirs = agent._encode(obs)
        assert ours == pytest.approx(theirs.tolist(), abs=1e-6)
        q_ours = net.q_values(ours)
        q_theirs = agent.q_values(theirs)
        assert q_ours == pytest.approx(q_theirs.tolist(), abs=1e-3)
        action = max(range(len(q_ours)), key=q_ours.__getitem__)
        assert action == int(q_theirs.argmax())
        obs, _, done, _ = env.step(action)
        decisions += 1
    assert decisions > 50


def test_it_drives_the_phantom_in_the_game():
    from phantom.runner import make_sim
    from phantom.seeding import set_seed

    set_seed(7)
    sim = make_sim()
    sim.controller_factory = lambda: hunter.HunterController(ACTIONS)
    sim.reset()
    assert isinstance(sim.enemy.controller, hunter.HunterController)
    player = make_player("dasher", 0)
    for step in range(3600):
        if sim.step(1 / 60, player(sim, step))["died"]:
            break
    assert sim.enemy.controller.last_q is not None           # it decided
    assert len(sim.enemy.controller.history.rows) == hunter.WINDOW
    assert sim.enemy.contact_count > 0                        # and it catches


# Recorded on this build (pips, Hunter tuning, districts, dash, routes, set pieces,
# launch pads, updraft vents, the ground probe): world seed, test player, then steps
# survived, distance, catches, stuns and barrier hits.  The learned chaser is
# deterministic, so any change to what it does, or to what it sees, shows here as a
# different episode.
#
# Re-recorded when the ground probe landed.  The player used to be reported airborne on
# every other frame while standing still, so these two runs diverge from the first
# bounce and never come back -- the hopper in particular now survives the whole 3600
# steps.  That is chaotic drift in two fixed seeds, not the game getting easier: across
# 14 simulated careers the median first-run distance is 283 m either side of the change,
# and no play style's median moves by more than three seconds.
HUNTER_EPISODES = [
    ("dasher", 1_000_017, 2006, 12465.69, 6, 0, 0),
    ("hopper", 1_000_007, 3600, 26454.17, 1, 2, 1),
]


@pytest.mark.parametrize("family, level, steps, distance, catches, stuns, barriers", HUNTER_EPISODES,
                         ids=[e[0] for e in HUNTER_EPISODES])
def test_hunter_replays_its_recorded_episode(family, level, steps, distance, catches, stuns, barriers):
    from phantom.runner import make_sim
    from phantom.seeding import set_seed

    set_seed(level)
    sim = make_sim({"double_jump": 1, "dash": 1, "shoot": 1})
    sim.controller_factory = lambda: hunter.HunterController(ACTIONS)
    sim.reset()
    player = make_player(family, 7)
    for step in range(3600):
        if sim.step(1 / 60, player(sim, step))["died"]:
            break
    enemy = sim.enemy
    assert (step + 1, round(sim.player.distance, 2), enemy.contact_count, enemy.stun_count,
            enemy.obstacle_hit_count) == (steps, distance, catches, stuns, barriers)


def test_hunter_mode_drives_the_next_run_and_is_remembered(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g = game.Game()
    assert g.settings["mode"] == "rookie"
    g.set_mode("hunter")
    g.start_game()
    assert isinstance(g.sim.enemy.controller, hunter.HunterController)
    assert g.sim.enemy.sprint_mult == game.HUNTER_SPRINT_MULT
    g._save()
    again = game.Game()
    assert again.settings["mode"] == "hunter"
    again.set_mode("rookie")
    again.start_game()
    assert isinstance(again.sim.enemy.controller, game.ScriptedChaser)
    assert again.sim.enemy.sprint_mult == game.ChaserEnemy.SPRINT_MULT
