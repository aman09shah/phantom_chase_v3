"""Drive the simulation with no renderer and no 60fps clock.

Everything that measures the game is built on it.  Rendered play
advances the world exactly 60 times per second because that is how fast a human
watches it; here the only limit is the CPU, which is the difference between one
episode a minute and thousands.

    python -m phantom.runner            # run one episode, print the summary
    python -m phantom.runner --bench 20 # measure throughput against rendered play
"""

import argparse
import hashlib
import json
import random
import struct
import time

from phantom.config import SimConfig
from phantom.headless import game
from phantom.nulls import NO_KEYS, CountingSound, Keys, NullParticles
from phantom.seeding import set_seed

RENDERED_STEPS_PER_SECOND = 60.0  # what a played session is capped at


# ---------------------------------------------------------------------------
# construction
# ---------------------------------------------------------------------------

def make_sim(owned_abilities=None, particles=None, sound=None, camera=None):
    """Build a ``SimCore`` wired to null output devices.

    The real ``Camera`` is used rather than a stub: it is pure arithmetic, and
    its shake draws from ``VFX_RNG``, so it cannot perturb the world.
    """
    return game.SimCore(
        particles if particles is not None else NullParticles(),
        sound if sound is not None else CountingSound(),
        camera if camera is not None else game.Camera(),
        {} if owned_abilities is None else dict(owned_abilities),
    )


# ---------------------------------------------------------------------------
# scripted players
# ---------------------------------------------------------------------------
# A policy maps (sim, step) -> Keys.  These three are stubs, but they are the
# seed of the behavioural archetypes Phase 04 needs: held-out *player styles*
# are what a player model has to generalise across.

def idle_policy(sim, step):
    """Hold nothing.  The world auto-scrolls, so this still makes progress."""
    return NO_KEYS


def sprinter_policy(sim, step):
    """Never hold back, jump whenever grounded.  Crude, but covers ground fast.

    It used to hold Right to sprint; the runner is at full speed with nothing
    held now, so all it holds is jump.
    """
    return Keys({game.pygame.K_SPACE} if sim.player.on_ground else ())


def random_policy(seed=0, jump_p=0.04, holdback_p=0.3):
    """Uniform-random button mashing, as a behavioural floor.

    Holds back on ``holdback_p`` of frames: the share it once spent not
    sprinting.  The holdback draw comes first and the jump second, as the sprint
    and jump draws did, so a seed still jumps on the frames it always did.

    Returns a *policy*, not a decision — its RNG is separate from the world's so
    that changing the policy cannot shift world generation.
    """
    rng = random.Random(seed)

    def policy(sim, step):
        held = set()
        if rng.random() < holdback_p:
            held.add(game.pygame.K_LEFT)
        if rng.random() < jump_p:
            held.add(game.pygame.K_SPACE)
        return Keys(held)

    return policy


POLICIES = {"idle": idle_policy, "sprinter": sprinter_policy, "random": random_policy}


# ---------------------------------------------------------------------------
# the episode loop
# ---------------------------------------------------------------------------

def run_episode(policy=idle_policy, config=None, sim=None, digest=True):
    """Run one episode until the player dies or ``max_steps`` is reached.

    Returns a summary dict.  ``digest`` is a hash of the full player/enemy
    trajectory — cheap to compute and the thing determinism tests compare, since
    two runs agreeing on final distance could still have diverged in between.
    """
    cfg = config or SimConfig()
    sound = CountingSound()
    if sim is None:
        set_seed(cfg.seed)
        sim = make_sim(cfg.owned_abilities, sound=sound)
    else:
        sound = sim.sound
    sim.reset()

    dt = 1.0 / cfg.fps
    h = hashlib.sha1() if digest else None
    pursuit = []
    hits = 0
    first_hit_step = None
    prev_health = sim.player.health
    died = False
    step = 0

    wall_start = time.perf_counter()
    for step in range(1, cfg.max_steps + 1):
        events = sim.step(dt, policy(sim, step))

        player, enemy = sim.player, sim.enemy
        pursuit.append(abs(player.world_x - enemy.world_x))

        if player.health < prev_health:
            hits += 1
            if first_hit_step is None:
                first_hit_step = step
        prev_health = player.health

        if h is not None:
            h.update(struct.pack("<4f", player.world_x, player.y,
                                 enemy.world_x, enemy.y))

        if events["died"]:
            died = True
            break
    wall = time.perf_counter() - wall_start

    return {
        "steps": step,
        "sim_seconds": round(sim.game_time, 4),
        "wall_seconds": round(wall, 4),
        "died": died,
        "distance": round(sim.player.distance, 2),
        "score": sim.score,
        "coins": sim.player.coins,
        "health": sim.player.health,
        "difficulty": round(sim.difficulty, 4),
        "hits_taken": hits,
        "steps_to_first_hit": first_hit_step,
        "mean_pursuit_distance": round(sum(pursuit) / len(pursuit), 2) if pursuit else None,
        "min_pursuit_distance": round(min(pursuit), 2) if pursuit else None,
        "sound_events": dict(sound.counts) if isinstance(sound, CountingSound) else {},
        "digest": h.hexdigest() if h is not None else None,
    }


# ---------------------------------------------------------------------------
# throughput
# ---------------------------------------------------------------------------

def benchmark(episodes=20, config=None, policy=idle_policy, digest=False):
    """Measure how much faster headless is than watching the game.

    The speedup figure is itself reportable: it is the engineering result that
    makes every later experiment affordable.
    """
    cfg = config or SimConfig()
    start = time.perf_counter()
    total_steps = 0
    for i in range(episodes):
        run_cfg = SimConfig(seed=cfg.seed + i, fps=cfg.fps,
                            max_steps=cfg.max_steps,
                            owned_abilities=cfg.owned_abilities)
        total_steps += run_episode(policy, run_cfg, digest=digest)["steps"]
    wall = time.perf_counter() - start

    steps_per_second = total_steps / wall
    return {
        "episodes": episodes,
        "total_steps": total_steps,
        "wall_seconds": round(wall, 3),
        "steps_per_second": round(steps_per_second, 1),
        "episodes_per_minute": round(episodes / wall * 60, 1),
        "sim_seconds_simulated": round(total_steps / cfg.fps, 1),
        "speedup_vs_rendered": round(steps_per_second / RENDERED_STEPS_PER_SECOND, 1),
    }


def _main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=3600, help="max steps per episode")
    ap.add_argument("--policy", choices=sorted(POLICIES), default="idle")
    ap.add_argument("--bench", type=int, metavar="N",
                    help="run N episodes and report throughput instead")
    args = ap.parse_args(argv)

    cfg = SimConfig(seed=args.seed, max_steps=args.steps)
    policy = POLICIES[args.policy]
    if args.policy == "random":
        policy = random_policy(seed=args.seed)

    result = benchmark(args.bench, cfg, policy) if args.bench else run_episode(policy, cfg)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    _main()
