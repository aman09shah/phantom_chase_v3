"""Scripted player archetypes (the primary dataset).

Five families of play style.  Every *player* drawn from a family gets its own
hidden traits: how late it reacts, how far ahead it looks, how close the chaser
has to get before it dashes or fires, the rhythm it jumps to.  Those traits are
constant for a player and never appear in any single frame, so the only way to
exploit them is to infer them from that player's history.  That is the property
the player model exists to test, and it is also the design risk worth stating
plainly: how much a history model can gain here depends on how much structure
these archetypes carry, which is a choice made in this file.  The human
recordings are the check on that.

A player is a policy ``(sim, step) -> Keys``, the same interface as the
policies in :mod:`phantom.runner`, so it drops into ``ChaseEnv`` unchanged.
Its randomness comes from its own generator, never the world's, so swapping
players cannot shift level generation.
"""

import random
from collections import deque
from dataclasses import dataclass

from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.perception import perceive

pg = game.pygame
K_HOLDBACK, K_JUMP, K_DASH, K_SHOOT = pg.K_LEFT, pg.K_SPACE, pg.K_LSHIFT, pg.K_f

# Every archetype has every ability, so all four classes of the prediction task
# can occur for every player and the families differ in *style*, not in what
# they are allowed to do.
ALL_ABILITIES = {"shoot": 2, "dash": 2, "double_jump": 1}

# Frames a dash or shoot key is held, and the release enforced after any press
# (the game ignores a held jump key until it has been released).
TAP_FRAMES = 2
REST_FRAMES = 2


def U(lo, hi):
    return ("u", lo, hi)


def I(lo, hi):
    return ("i", lo, hi)


_OFF = dict(jump_period=None, jump_jitter=0, bunny_hop=None,
            threat_dash_rate=None, dash_threshold=None, dash_period=None,
            threat_shoot_rate=None, shoot_range=None, hit_dash=None,
            panic_threshold=None, idle_rate=None, idle_len=0, random_ability=None)


def _family(**traits):
    spec = dict(_OFF)
    spec.update(traits)
    return spec


FAMILIES = {
    # Jumps to a personal rhythm and bunny-hops on landing; abilities are rare.
    "hopper": _family(reaction=I(4, 14), lookahead=U(40, 110), jump_hold=I(4, 12),
                      jump_period=I(45, 120), jump_jitter=I(0, 12), bunny_hop=U(0.2, 0.7),
                      hit_dash=U(0.0, 0.3), random_ability=U(0.001, 0.004)),
    # Dashes on a rhythm, and whenever the chaser is inside a personal radius.
    "dasher": _family(reaction=I(6, 18), lookahead=U(50, 130), jump_hold=I(6, 14),
                      threat_dash_rate=U(0.05, 0.3), dash_threshold=U(120, 320),
                      dash_period=I(130, 280), hit_dash=U(0.3, 0.9)),
    # Fires backwards whenever the chaser is inside a personal range.
    "gunner": _family(reaction=I(6, 20), lookahead=U(50, 130), jump_hold=I(6, 14),
                      threat_shoot_rate=U(0.05, 0.4), shoot_range=U(150, 450),
                      hit_dash=U(0.0, 0.4)),
    # Looks far ahead, holds back now and then, fires only when the chaser is
    # close, dashes mostly after being hit.  Slow to react.
    "cautious": _family(reaction=I(10, 25), lookahead=U(100, 190), jump_hold=I(8, 16),
                        threat_shoot_rate=U(0.01, 0.05), shoot_range=U(100, 250),
                        hit_dash=U(0.5, 1.0), idle_rate=U(0.005, 0.02), idle_len=I(20, 90)),
    # Quick reflexes, but everything goes at once when the chaser gets close.
    "panicker": _family(reaction=I(2, 8), lookahead=U(40, 100), jump_hold=I(3, 10),
                        panic_threshold=U(80, 220), hit_dash=U(0.5, 1.0)),
}


def draw_traits(family, rng):
    traits = {}
    for name, spec in FAMILIES[family].items():
        if isinstance(spec, tuple):
            kind, lo, hi = spec
            traits[name] = rng.randint(lo, hi) if kind == "i" else rng.uniform(lo, hi)
        else:
            traits[name] = spec
    return traits


@dataclass(frozen=True)
class PlayerProfile:
    """Who a scripted player is.  ``player_id`` is the unit the dataset splits on."""

    player_id: str
    family: str
    seed: int
    traits: dict


def make_profile(family, seed):
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}; choose from {sorted(FAMILIES)}")
    rng = random.Random(f"{family}:{seed}")
    return PlayerProfile(player_id=f"{family}-{seed:04d}", family=family, seed=seed,
                         traits=draw_traits(family, rng))


class ArchetypePlayer:
    """A scripted player driven by its profile's traits."""

    def __init__(self, profile):
        self.profile = profile
        self.traits = profile.traits
        self.episodes = 0
        self._sim = None
        self._last_frame = -1

    # ---- episode bookkeeping ---------------------------------------------

    def _begin_episode(self, sim):
        t = self.traits
        # Seeded per player *and* per episode, so an episode's behaviour does
        # not depend on how many episodes this object happened to play before.
        self._rng = random.Random(f"{self.profile.player_id}:{self.episodes}")
        self.episodes += 1
        self._sim = sim
        self._seen = deque(maxlen=int(t["reaction"]) + 1)
        self._hold = {"jump": 0, "dash": 0, "shoot": 0}
        self._rest = {"jump": 0, "dash": 0, "shoot": 0}
        self._idle = 0
        self._jump_clock = t["jump_period"] or 0
        self._dash_clock = t["dash_period"] or 0
        self._was_grounded = True
        self._prev_health = None

    # ---- controls ----------------------------------------------------------

    def _want(self, action, player):
        if self._hold[action] or self._rest[action]:
            return
        dash_ready = player.can_dash and player.dash_cooldown <= 0 and player.dash_timer <= 0
        if action == "dash" and not dash_ready:
            return
        if action == "shoot" and not (player.can_shoot and player.fireball_cooldown == 0):
            return
        self._hold[action] = int(self.traits["jump_hold"]) if action == "jump" else TAP_FRAMES

    def __call__(self, sim, step):
        if sim is not self._sim or sim.frame < self._last_frame:
            self._begin_episode(sim)
        self._last_frame = sim.frame

        t, rng, player = self.traits, self._rng, sim.player
        self._seen.append(perceive(sim))
        seen = self._seen[0]              # registered `reaction` frames late

        took_hit = (self._prev_health is not None
                    and seen["health_frac"] < self._prev_health)
        self._prev_health = seen["health_frac"]

        # throttle: the runner is at full speed with nothing held, so an idle
        # moment -- easing off, which used to be letting go of sprint -- holds back
        if self._idle > 0:
            self._idle -= 1
            holding_back = True
        else:
            holding_back = False
            if t["idle_rate"] and rng.random() < t["idle_rate"]:
                self._idle = int(t["idle_len"])

        # a laser gate: every play style holds back on its strip, which powers it down.  A
        # reflex rather than a trait: without it every gate cost every scripted player a pip,
        # and the sims would measure a player no one is (tests/test_players.py)
        front = player.world_x + player.width / 2
        if any(gate.can_open and gate.in_zone(front) for gate in sim.world.lasers):
            holding_back = True

        # a Phase Shift's mark ahead: held back short of, by most.  A reflex as the gate's is, read
        # once a mark from a stream of its own, so a run without one plays as it always did
        chaser = getattr(sim, "enemy", None)
        if (getattr(chaser, "erupt_due", None) is not None and chaser.erupt_x > player.world_x
                and random.Random(f"{self.profile.player_id}:mark:{round(chaser.erupt_x)}").random()
                < game.PHASE_BOT_READ):
            holding_back = True

        # terrain: jump what is coming, as late as this player perceives it
        obstacle = min(seen["gap_distance"], seen["wall_distance"])
        if seen["on_ground"] and obstacle < t["lookahead"]:
            self._want("jump", player)

        # habits that live only in the history
        if t["jump_period"]:
            self._jump_clock -= 1
            if self._jump_clock <= 0:
                self._want("jump", player)
                jitter = int(t["jump_jitter"])
                self._jump_clock = t["jump_period"] + rng.randint(-jitter, jitter)
        landed = seen["on_ground"] and not self._was_grounded
        if t["bunny_hop"] and landed and rng.random() < t["bunny_hop"]:
            self._want("jump", player)
        self._was_grounded = bool(seen["on_ground"])
        if t["dash_period"]:
            self._dash_clock -= 1
            if self._dash_clock <= 0:
                self._want("dash", player)
                self._dash_clock = t["dash_period"]

        # reactions to the chaser
        gap = seen["chaser_gap"]
        behind = gap > 0
        if (t["dash_threshold"] and behind and gap < t["dash_threshold"]
                and rng.random() < t["threat_dash_rate"]):
            self._want("dash", player)
        if (t["shoot_range"] and behind and gap < t["shoot_range"]
                and rng.random() < t["threat_shoot_rate"]):
            self._want("shoot", player)
        if t["panic_threshold"] and behind and gap < t["panic_threshold"]:
            self._want("jump", player)
            self._want("dash", player)
            self._want("shoot", player)
        if took_hit and t["hit_dash"] and rng.random() < t["hit_dash"]:
            self._want("dash", player)
        if t["random_ability"] and rng.random() < t["random_ability"]:
            self._want(rng.choice(("dash", "shoot")), player)

        held = {K_HOLDBACK} if holding_back else set()
        for action, key in (("jump", K_JUMP), ("dash", K_DASH), ("shoot", K_SHOOT)):
            if self._hold[action] > 0:
                held.add(key)
                self._hold[action] -= 1
                if self._hold[action] == 0:
                    self._rest[action] = REST_FRAMES
            elif self._rest[action] > 0:
                self._rest[action] -= 1
        # Jet Boots: every play style hovers when it is falling with its jumps spent and nothing under
        # it -- falling short of a landing.  A reflex, as the laser gate's is; a player without them
        # holds nothing more than it did (tests/test_jet_boots.py)
        if (getattr(player, "jet_fuel_max", 0) and player.jet_fuel > 0 and not player.on_ground
                and player.jumps_left == 0 and player.vy > 0 and not _ground_below(sim, player)):
            held.add(K_JUMP)
        # Holding back with a trap in hand, the dash and shoot keys throw it.  No play style here
        # throws traps, so one that means to dash or shoot lets go of Holdback for the press,
        # rather than throwing by accident (tests/test_players.py)
        trap_in_hand = getattr(player, "can_trap", False) and sim.trap_charge.ready
        if trap_in_hand and K_HOLDBACK in held and held & {K_DASH, K_SHOOT}:
            held.discard(K_HOLDBACK)
        return Keys(held)


def _ground_below(sim, player):
    """Is there anything under the runner's feet to come down on?"""
    x = player.world_x
    return any(p.x <= x <= p.x + p.width and p.y >= player.y - 1 for p in sim.world.platforms)


def make_player(family, seed):
    return ArchetypePlayer(make_profile(family, seed))


def sample_profiles(families=None, per_family=40, seed_base=0):
    """``per_family`` distinct players from each family, in a fixed order."""
    families = sorted(FAMILIES) if families is None else list(families)
    return [make_profile(f, seed_base + i) for f in families for i in range(per_family)]
