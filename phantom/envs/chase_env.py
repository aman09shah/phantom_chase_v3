"""A Gym-style environment in which the chaser is the agent.

``reset()`` and ``step(action) -> (obs, reward, done, info)``, with the player
driven by a scripted policy.  Reward lives here rather than in the game, so
shaping never leaks into shipped behaviour and an experiment can change the
reward without touching the simulation.
"""

from phantom.config import RunConfig
from phantom.headless import game
from phantom.players.context import ContextObs
from phantom.runner import make_sim, sprinter_policy
from phantom.seeding import set_seed

EPS = 1e-6


def _clip(value, low, high):
    return low if value < low else (high if value > high else value)


class ChaseEnv:
    """One chaser against one scripted player.

    The action space is ``ChaserEnemy.ACTIONS`` — the same six controls the
    scripted baseline uses.  Keeping them shared is what makes the eventual
    comparison meaningful; a learner with richer controls than its baseline
    would be measuring its action space, not its learning.
    """

    def __init__(self, config=None, player_policy=None, context=None):
        self.config = config or RunConfig()
        self.player_policy = player_policy or sprinter_policy
        # Optional history about the player (roadmap 4.9).  Fed every frame,
        # read at each decision, attached to the observation as ``.context``.
        self.context = context
        self.action_names = game.ChaserEnemy.ACTIONS
        self.n_actions = len(self.action_names)
        self.sim = None
        self.steps = 0
        self.decisions = 0
        self._controller = None

    # ---- lifecycle -------------------------------------------------------

    def reset(self, seed=None):
        """Start a fresh episode.  Returns the first observation."""
        cfg = self.config.sim
        set_seed(cfg.seed if seed is None else seed)
        self.sim = make_sim(cfg.owned_abilities)
        self.sim.reset()
        if self.context is not None:
            self.context.reset(self.sim)

        self._controller = game.ExternalController()
        enemy = self.sim.enemy
        enemy.controller = self._controller
        enemy.action_repeat = self.config.agent.action_repeat

        self.steps = 0
        self.decisions = 0
        return self._observe()

    def _observe(self):
        enemy = self.sim.enemy
        obs = enemy.observe(self.sim.player, self.sim.world.platforms,
                            self.sim.world.obstacles, enemy.grace)
        if self.context is None:
            return obs
        return ContextObs(obs, self.context.values())

    # ---- stepping --------------------------------------------------------

    def step(self, action):
        """Hold *action* for one action-repeat window and score the result.

        The reward is exactly::

            + closure      * clip(gap_closed / player_displacement, -1, 1)
            + contact      * (contacts made during the window)
            - obstacle     * (barrier collisions during the window)
            - stun         * (stuns taken during the window)
            - lost         * (1 if the gap now exceeds lost_distance else 0)
            - step_cost

        with every weight from :class:`phantom.config.RewardConfig`.  The
        ``lost`` term is how "keep the enemy on screen" is expressed now that
        the catch-up override is gone — as something the policy is scored on,
        never as a correction applied on top of what it chose.
        """
        if self.sim is None:
            raise RuntimeError("call reset() before step()")

        rw = self.config.reward
        enemy = self.sim.enemy
        self._controller.action = int(action)
        enemy.begin_decision()

        contacts0 = enemy.contact_count
        obstacles0 = enemy.obstacle_hit_count
        stuns0 = enemy.stun_count
        dist_before = abs(self.sim.player.world_x - enemy.world_x)

        dt = 1.0 / self.config.sim.fps
        player_x0 = float(self.sim.player.world_x)
        died = False
        for _ in range(self.config.agent.action_repeat):
            keys = self.player_policy(self.sim, self.steps)
            if self.context is not None:
                self.context.before_step(self.sim)
            events = self.sim.step(dt, keys)
            if self.context is not None:
                self.context.after_step(self.sim)
            self.steps += 1
            if events["died"]:
                died = True
                break

        self.decisions += 1
        dist_after = abs(self.sim.player.world_x - enemy.world_x)
        player_movement = abs(float(self.sim.player.world_x) - player_x0)
        closure = (dist_before - dist_after) / max(player_movement, EPS)

        d_contacts = enemy.contact_count - contacts0
        d_obstacles = enemy.obstacle_hit_count - obstacles0
        d_stuns = enemy.stun_count - stuns0

        reward = (
            rw.closure * _clip(closure, -1.0, 1.0)
            + rw.contact * d_contacts
            - rw.obstacle * d_obstacles
            - rw.stun * d_stuns
            - (rw.lost if dist_after > rw.lost_distance else 0.0)
            - rw.step_cost
        )

        done = died or self.steps >= self.config.sim.max_steps
        info = {
            "steps": self.steps,
            "decisions": self.decisions,
            "player_died": died,
            "truncated": done and not died,
            "distance": dist_after,
            "closure": closure,
            "contacts": d_contacts,
            "obstacle_hits": d_obstacles,
            "stuns": d_stuns,
            "action": self.action_names[int(action)],
            "player_distance": self.sim.player.distance,
        }
        return self._observe(), reward, done, info

    # ---- episode-level summary ------------------------------------------

    def episode_summary(self):
        """Per-episode metrics, one row's worth (roadmap 2.1)."""
        enemy, player = self.sim.enemy, self.sim.player
        return {
            "steps": self.steps,
            "decisions": self.decisions,
            "sim_seconds": round(self.sim.game_time, 3),
            "contacts": enemy.contact_count,
            "obstacle_hits": enemy.obstacle_hit_count,
            "stuns": enemy.stun_count,
            "player_distance": round(player.distance, 2),
            "player_health": player.health,
            "player_died": player.health <= 0,
        }
