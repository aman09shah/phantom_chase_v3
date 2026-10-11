"""Fine-tuning a cloned player with RL (roadmap 6.2).

    python -m phantom.players.finetune --out results/phase06/finetune

The player is the agent here.  :class:`PlayerEnv` gives it the clone's inputs and
the clone's 12 actions every 4 frames, against a chaser, and pays it for staying
alive.  PPO trains it under three conditions (evaluation protocol, 6.2):

* ``bc``          -- the clone as it is.
* ``rl_scratch``  -- the same network from a random start, no penalty.
* ``bc_rl``       -- starting from the clone, with a KL penalty towards it.

Every condition uses the clone's input scaling, so they differ only in where
the weights start and in the penalty.  Actions are sampled from the policy in
training and in evaluation alike: players are stochastic, and so are clones.

The opponent is the frozen 4.10 ``dqn_history`` chaser with a 120 s cap.  Against
the scripted chaser an almost untrained policy already reached the 60 s cap, so
survival could not have separated the conditions (logged in the protocol).
"""

import argparse
import json
import statistics
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from phantom.players.clone import (ACTIONS, DECISION_FRAMES, INPUT_DIM, METRICS, TRAIN_FAMILIES,
                                   CloneNet, ClonePolicy, action_keys, family_one_hot,
                                   history_one_hot)
from phantom.players.dataset import EVENT_OFFSET, WINDOW
from phantom.players.models import hand_features
from phantom.players.perception import PERCEPTION_FIELDS, perceive
from phantom.players.telemetry import body_state, detect_events

CONDITIONS = ("bc", "rl_scratch", "bc_rl")
TRAIN_SEED_BASE = 9_000_000
EVAL_SEED_BASE = 9_500_000
MAX_FRAMES = 7200                                    # 120 s
DEFAULT_CHASER = "results/phase04_chase/policies/dqn_history_seed_0.pt"
# Human-likeness is judged on style only: survival and hit rate depend on the
# opponent, and the real players were recorded against a different one.
STYLE_METRICS = ("jumps_per_min", "dashes_per_min", "shots_per_min")


@dataclass
class PPOConfig:
    episodes: int = 1000
    rollout: int = 4096          # decisions per update
    epochs: int = 4
    minibatch: int = 512
    lr: float = 3e-4
    gamma: float = 0.99
    lam: float = 0.95
    clip: float = 0.2
    value_coef: float = 0.5
    entropy_coef: float = 0.01
    beta: float = 0.1            # KL penalty towards the clone, bc_rl only
    grad_clip: float = 0.5
    hidden: tuple = (256, 256)

    def __post_init__(self):
        self.hidden = tuple(self.hidden)


@dataclass
class RewardSpec:
    alive_per_second: float = 1.0
    hit: float = 0.5
    death: float = 5.0


# ---------------------------------------------------------------------------
# what a player policy sees
# ---------------------------------------------------------------------------

class PlayerView:
    """Frame rows and past decisions, turned into the clone's inputs.

    The same construction as :class:`phantom.players.clone.ClonePlayer`: call
    :meth:`record` once per frame *before* the simulation steps, and
    :meth:`inputs` at a decision frame.
    """

    def __init__(self, family):
        self.family = family
        self.begin()

    def begin(self):
        self.rows = deque(maxlen=WINDOW)
        self.first = None
        self.actions = []
        self.previous_body = None

    def record(self, sim):
        body = body_state(sim.player)
        events = detect_events(self.previous_body, body) if self.previous_body is not None else (0, 0, 0)
        self.previous_body = body
        seen = perceive(sim)
        row = np.array([seen[f] for f in PERCEPTION_FIELDS] + list(events), dtype=np.float32)
        if self.first is None:
            self.first = row
        self.rows.append(row)
        return events

    def inputs(self):
        rows = list(self.rows)
        if len(rows) < WINDOW:
            pad = self.first.copy()
            pad[EVENT_OFFSET:] = 0.0
            rows = [pad] * (WINDOW - len(rows)) + rows
        window = hand_features(np.stack(rows)[None])[0]
        return np.concatenate([window, history_one_hot(self.actions),
                               family_one_hot(self.family)]).astype(np.float32)


# ---------------------------------------------------------------------------
# chasers for the player to face
# ---------------------------------------------------------------------------

class ContextChaser:
    """A frozen learned chaser as the enemy's controller, reading the player's history.

    The environment feeds :attr:`context` every frame, exactly as ``ChaseEnv``
    does when the chaser is the one being trained.
    """

    def __init__(self, agent, context=None):
        self.agent = agent
        self.context = context

    def act(self, obs):
        if self.context is not None:
            from phantom.players.context import ContextObs
            obs = ContextObs(obs, self.context.values())
        return self.agent.act_on(obs, training=False)

    def reset(self):
        pass


def chaser_factory(path):
    """Fresh controllers for the chaser checkpoint at *path*; None for the scripted chaser."""
    if not path:
        return None
    from phantom.agents.dqn import DQNAgent
    from phantom.headless import game
    from phantom.players.context import HistoryContext

    agent = DQNAgent.load(path, expected_actions=game.ChaserEnemy.ACTIONS)
    if agent.context_names and tuple(agent.context_names) != HistoryContext.names:
        raise ValueError(f"{path}: only chasers without context or with history context can be faced")

    def make():
        return ContextChaser(agent, HistoryContext() if agent.context_names else None)
    return make


# ---------------------------------------------------------------------------
# the environment
# ---------------------------------------------------------------------------

class PlayerEnv:
    """The player as the agent.

    ``chaser`` is a factory for the enemy's controller (see :func:`chaser_factory`);
    None keeps the scripted chaser the game ships with.
    """

    def __init__(self, family, reward=None, max_frames=MAX_FRAMES, chaser=None):
        from phantom.players.archetypes import ALL_ABILITIES
        self.family = family
        self.reward = reward or RewardSpec()
        self.max_frames = max_frames
        self.chaser_factory = chaser
        self.abilities = dict(ALL_ABILITIES)
        self.view = PlayerView(family)
        self.sim = None
        self.context = None

    def reset(self, seed):
        from phantom.runner import make_sim
        from phantom.seeding import set_seed
        set_seed(seed)
        self.sim = make_sim(self.abilities)
        self.sim.reset()
        self.context = None
        if self.chaser_factory is not None:
            controller = self.chaser_factory()
            self.sim.enemy.controller = controller
            self.context = getattr(controller, "context", None)
            if self.context is not None:
                self.context.reset(self.sim)
        self.view.begin()
        self.view.record(self.sim)
        self.frames = 0
        self.stats = {"hits": 0, "jumps": 0, "dashes": 0, "shots": 0}
        return self.view.inputs()

    def step(self, action):
        """Hold *action* for one decision.  Returns ``(obs, reward, died, truncated)``."""
        sim, spec = self.sim, self.reward
        keys = action_keys(action)
        self.view.actions.append(int(action))
        hits, died = 0, False
        start = self.frames
        for _ in range(DECISION_FRAMES):
            health = sim.player.health
            if self.context is not None:
                self.context.before_step(sim)
            events = sim.step(1 / 60, keys)
            if self.context is not None:
                self.context.after_step(sim)
            self.frames += 1
            if sim.player.health < health:
                hits += 1
            jumped, dashed, shot = self.view.record(sim)
            self.stats["jumps"] += jumped
            self.stats["dashes"] += dashed
            self.stats["shots"] += shot
            if events["died"]:
                died = True
                break
        self.stats["hits"] += hits
        reward = (spec.alive_per_second * (self.frames - start) / 60.0
                  - spec.hit * hits - (spec.death if died else 0.0))
        truncated = not died and self.frames >= self.max_frames
        return self.view.inputs(), reward, died, truncated

    def summary(self):
        minutes = max(self.frames / 3600.0, 1e-9)
        return {"seconds": self.frames / 60.0,
                "jumps_per_min": self.stats["jumps"] / minutes,
                "dashes_per_min": self.stats["dashes"] / minutes,
                "shots_per_min": self.stats["shots"] / minutes,
                "hits_per_min": self.stats["hits"] / minutes}


# ---------------------------------------------------------------------------
# PPO
# ---------------------------------------------------------------------------

class ActorCritic(nn.Module):
    def __init__(self, hidden=(256, 256)):
        super().__init__()
        self.actor = CloneNet(hidden=hidden)
        layers, prev = [], INPUT_DIM
        for size in hidden:
            layers += [nn.Linear(prev, size), nn.Tanh()]
            prev = size
        layers.append(nn.Linear(prev, 1))
        self.critic = nn.Sequential(*layers)


def _scale(policy, X):
    return torch.from_numpy(((np.asarray(X, np.float32) - policy.mean) / policy.std).astype(np.float32))


def train_ppo(clone, condition, seed=0, cfg=None, reward=None, families=TRAIN_FAMILIES,
              chaser=None, max_frames=MAX_FRAMES, seed_base=TRAIN_SEED_BASE, on_curve=None):
    """Train one player policy.  Returns ``(policy, curve)``.

    ``clone`` supplies the input scaling for every condition, and the starting
    weights and KL target for ``bc_rl``.  The curve is the survival of the
    training episodes themselves, averaged over every 50.
    """
    cfg = cfg or PPOConfig()
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = ActorCritic(cfg.hidden)
    if condition == "bc_rl":
        model.actor.load_state_dict(clone.net.state_dict())
    prior = clone.net if condition == "bc_rl" else None
    beta = cfg.beta if condition == "bc_rl" else 0.0
    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    envs = {f: PlayerEnv(f, reward, max_frames=max_frames, chaser=chaser) for f in families}

    curve, window_seconds = [], []
    episode = 0
    while episode < cfg.episodes:
        obs, acts, logps, rews, dones, vals, ends = [], [], [], [], [], [], {}
        while len(obs) < cfg.rollout and episode < cfg.episodes:
            env = envs[families[episode % len(families)]]
            x = env.reset(seed_base + seed * 10_000 + episode)
            done = False
            while not done:
                with torch.no_grad():
                    xt = _scale(clone, x[None])
                    logits = model.actor(xt)[0]
                    value = float(model.critic(xt)[0, 0])
                probs = torch.softmax(logits, 0).numpy().astype(np.float64)
                a = int(rng.choice(len(ACTIONS), p=probs / probs.sum()))
                nx, r, died, truncated = env.step(a)
                obs.append(x)
                acts.append(a)
                logps.append(float(torch.log_softmax(logits, 0)[a]))
                rews.append(r)
                vals.append(value)
                done = died or truncated
                dones.append(done)
                if done:
                    # A capped episode did not end in the game: bootstrap from its value.
                    with torch.no_grad():
                        ends[len(obs) - 1] = 0.0 if died else float(model.critic(_scale(clone, nx[None]))[0, 0])
                x = nx
            episode += 1
            window_seconds.append(env.frames / 60.0)
            if episode % 50 == 0:
                point = {"episode": episode, "seconds": statistics.fmean(window_seconds)}
                curve.append(point)
                window_seconds = []
                if on_curve:
                    on_curve(point)

        n = len(rews)
        adv = np.zeros(n, dtype=np.float32)
        gae = 0.0
        for t in range(n - 1, -1, -1):
            if dones[t]:
                next_value, gae = ends[t], 0.0
            else:
                next_value = vals[t + 1]
            delta = rews[t] + cfg.gamma * next_value - vals[t]
            gae = delta + (0.0 if dones[t] else cfg.gamma * cfg.lam * gae)
            adv[t] = gae
        returns = adv + np.asarray(vals, dtype=np.float32)

        X = _scale(clone, np.stack(obs))
        A = torch.as_tensor(acts)
        old_logp = torch.as_tensor(logps, dtype=torch.float32)
        R = torch.from_numpy(returns)
        ADV = torch.from_numpy((adv - adv.mean()) / (adv.std() + 1e-8))
        prior_logp = None
        if prior is not None:
            with torch.no_grad():
                prior_logp = torch.log_softmax(prior(X), dim=1)
        for _ in range(cfg.epochs):
            order = torch.from_numpy(rng.permutation(n))
            for start in range(0, n, cfg.minibatch):
                b = order[start:start + cfg.minibatch]
                logp_all = torch.log_softmax(model.actor(X[b]), dim=1)
                logp = logp_all.gather(1, A[b].unsqueeze(1)).squeeze(1)
                ratio = torch.exp(logp - old_logp[b])
                surrogate = torch.min(ratio * ADV[b], torch.clamp(ratio, 1 - cfg.clip, 1 + cfg.clip) * ADV[b])
                value_loss = nn.functional.mse_loss(model.critic(X[b]).squeeze(1), R[b])
                entropy = -(logp_all.exp() * logp_all).sum(dim=1).mean()
                loss = -surrogate.mean() + cfg.value_coef * value_loss - cfg.entropy_coef * entropy
                if prior_logp is not None:
                    loss = loss + beta * (logp_all.exp() * (logp_all - prior_logp[b])).sum(dim=1).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
                opt.step()

    policy = ClonePolicy(model.actor, clone.mean, clone.std,
                         {"hidden": list(cfg.hidden), "condition": condition, "seed": seed,
                          "episodes": episode, "ppo": asdict(cfg)})
    return policy, curve


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------

def evaluate_policy(policy, episodes_per_family=25, families=TRAIN_FAMILIES, seed=0,
                    seed_base=EVAL_SEED_BASE, chaser=None, max_frames=MAX_FRAMES):
    """Frozen, sampled play on the evaluation seeds.  One row per episode."""
    rng = np.random.default_rng([seed, 777])
    rows = []
    for family in families:
        env = PlayerEnv(family, max_frames=max_frames, chaser=chaser)
        for i in range(episodes_per_family):
            world = seed_base + i
            x = env.reset(world)
            done = died = False
            while not done:
                p = policy.probabilities(x[None])[0]
                x, _, died, truncated = env.step(int(rng.choice(len(ACTIONS), p=p / p.sum())))
                done = died or truncated
            rows.append({"family": family, "seed": world, "died": bool(died), **env.summary()})
    return rows


def behaviour_distance(rows, reference, metrics=STYLE_METRICS, scale=None, zero_sd="drop"):
    """Mean absolute standardised difference from the real players' rates.

    ``reference``: ``{family: {metric: (mean, sd)}}`` over real test players.
    ``scale``: ``{metric: sd}`` to standardise every family by one SD instead.

    A family whose real players never vary on a rate (dashers never shoot) has an
    SD of 0, and a difference standardised by it is undefined, so the pair is
    left out. ``zero_sd="floor"`` reproduces the registered implementation, which
    floored that SD at 1e-6 and let the one pair decide the distance.
    """
    diffs = []
    for family, ref in reference.items():
        fam = [r for r in rows if r["family"] == family]
        if not fam:
            continue
        for metric in metrics:
            mean, sd = ref[metric]
            if scale is not None:
                sd = scale[metric]
            elif zero_sd == "floor":
                sd = max(sd, 1e-6)
            elif sd == 0:
                continue
            diffs.append(abs(statistics.fmean(r[metric] for r in fam) - mean) / sd)
    return statistics.fmean(diffs)


def real_reference(clone_sessions_path):
    """Per family and metric, (mean, sd) over the real test players' session means."""
    with open(clone_sessions_path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    players = {}
    for r in rows:
        if r["kind"] == "real":
            players.setdefault((r["family"], r["player_id"]), []).append(r)
    reference = {}
    for family in sorted({f for f, _ in players}):
        means = [{m: statistics.fmean(s[m] for s in ss) for m in METRICS}
                 for (f, _), ss in players.items() if f == family]
        reference[family] = {m: (statistics.fmean(p[m] for p in means),
                                 statistics.pstdev([p[m] for p in means])) for m in METRICS}
    return reference


def pooled_sd(clone_sessions_path):
    """Per metric, the SD of session-mean rates across every real test player."""
    with open(clone_sessions_path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    players = {}
    for r in rows:
        if r["kind"] == "real":
            players.setdefault(r["player_id"], []).append(r)
    means = [{m: statistics.fmean(s[m] for s in ss) for m in METRICS} for ss in players.values()]
    return {m: statistics.pstdev([p[m] for p in means]) for m in METRICS}


# The style distance as reported, and the two versions logged beside it (protocol, 6.2).
DISTANCES = {"behaviour_distance": {},
             "behaviour_distance_pooled_sd": "pooled",
             "behaviour_distance_unrepaired": {"zero_sd": "floor"}}


def summarise(episodes, clone_sessions):
    """Per-condition results and the pre-registered comparisons, from the episode log."""
    from phantom import stats

    reference = real_reference(clone_sessions)
    pooled = pooled_sd(clone_sessions)
    kwargs = {name: ({"scale": pooled} if kw == "pooled" else kw) for name, kw in DISTANCES.items()}

    def distances(rows):
        return {name: behaviour_distance(rows, reference, **kw) for name, kw in kwargs.items()}

    summary = {"conditions": {}, "comparisons": {}}
    for condition in CONDITIONS:
        rows = [r for r in episodes if r["condition"] == condition]
        per_seed = {}
        for s in sorted({r["policy_seed"] for r in rows}):
            srows = [r for r in rows if r["policy_seed"] == s]
            per_seed[str(s)] = {"seconds": statistics.fmean(r["seconds"] for r in srows), **distances(srows)}
        summary["conditions"][condition] = {
            "episodes": len(rows),
            "seconds": stats.describe([r["seconds"] for r in rows]),
            **{m: statistics.fmean(r[m] for r in rows) for m in METRICS if m != "seconds"},
            "died_fraction": sum(r["died"] for r in rows) / len(rows),
            **distances(rows),
            "per_seed": per_seed,
        }
    seconds = {c: [r["seconds"] for r in episodes if r["condition"] == c] for c in CONDITIONS}
    for a, b in (("bc_rl", "rl_scratch"), ("bc_rl", "bc"), ("rl_scratch", "bc")):
        summary["comparisons"][f"{a}_vs_{b}"] = stats.compare(seconds[a], seconds[b], label_a=a, label_b=b)
    for name in DISTANCES:
        label = name.replace("behaviour_distance", "distance")
        per = {c: [v[name] for v in summary["conditions"][c]["per_seed"].values()] for c in ("rl_scratch", "bc_rl")}
        summary["comparisons"][f"{label}_bc_rl_minus_rl_scratch"] = {
            "difference": statistics.fmean(per["bc_rl"]) - statistics.fmean(per["rl_scratch"]),
            "difference_ci": stats.bootstrap_diff_ci(per["bc_rl"], per["rl_scratch"]),
            "unit": "policy seed"}
    return summary


def write_summary(out, clone_sessions="results/phase06/clone/clone_sessions.jsonl"):
    """Rebuild ``finetune_eval.json`` from ``episodes.jsonl``, keeping the run's protocol and wall time."""
    out = Path(out)
    path = out / "finetune_eval.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    with open(out / "episodes.jsonl", encoding="utf-8") as f:
        episodes = [json.loads(line) for line in f if line.strip()]
    summary = {"protocol": old["protocol"], **summarise(episodes, clone_sessions),
               "wall_seconds": old["wall_seconds"]}
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _run_task(task):
    torch.set_num_threads(1)
    condition, seed, clone_path, chaser_path, max_frames, out, cfg_dict = task
    clone = ClonePolicy.load(clone_path)
    chaser = chaser_factory(chaser_path)
    t0 = time.perf_counter()
    if condition == "bc":
        policy, curve = clone, []
    else:
        policy, curve = train_ppo(clone, condition, seed, PPOConfig(**cfg_dict),
                                  chaser=chaser, max_frames=max_frames)
        policy.save(Path(out) / "policies" / f"{condition}_seed_{seed}.pt")
    rows = [{"condition": condition, "policy_seed": seed, **r}
            for r in evaluate_policy(policy, seed=seed, chaser=chaser, max_frames=max_frames)]
    return condition, seed, curve, rows, round(time.perf_counter() - t0, 1)


def run(clone_path, clone_sessions, out, chaser_path=DEFAULT_CHASER, max_frames=MAX_FRAMES,
        seeds=5, jobs=11, cfg=None):
    from phantom import stats

    cfg = cfg or PPOConfig()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = [("bc", 0, str(clone_path), chaser_path, max_frames, str(out), asdict(cfg))]
    tasks += [(c, s, str(clone_path), chaser_path, max_frames, str(out), asdict(cfg))
              for c in ("rl_scratch", "bc_rl") for s in range(seeds)]
    start = time.perf_counter()
    curves, episodes = [], []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for condition, seed, curve, rows, seconds in pool.map(_run_task, tasks):
            curves += [{"condition": condition, "policy_seed": seed, **p} for p in curve]
            episodes += rows
            print(f"  {condition} seed {seed}: {seconds}s", flush=True)

    summary = {"protocol": {"conditions": list(CONDITIONS), "seeds": seeds, "ppo": asdict(cfg),
                            "reward": asdict(RewardSpec()), "families": list(TRAIN_FAMILIES),
                            "chaser": chaser_path, "max_frames": max_frames,
                            "eval_episodes_per_family": 25, "train_seed_base": TRAIN_SEED_BASE,
                            "eval_seed_base": EVAL_SEED_BASE, "style_metrics": list(STYLE_METRICS)},
               **summarise(episodes, clone_sessions)}
    summary["wall_seconds"] = round(time.perf_counter() - start, 1)
    with open(out / "episodes.jsonl", "w", encoding="utf-8") as f:
        for r in episodes:
            f.write(json.dumps(r) + "\n")
    with open(out / "curves.jsonl", "w", encoding="utf-8") as f:
        for p in curves:
            f.write(json.dumps(p) + "\n")
    (out / "finetune_eval.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Fine-tune the cloned player with PPO (6.2).")
    ap.add_argument("--clone", default="results/phase06/clone/clone.pt")
    ap.add_argument("--clone-sessions", default="results/phase06/clone/clone_sessions.jsonl")
    ap.add_argument("--chaser", default=DEFAULT_CHASER,
                    help="chaser checkpoint to face; empty for the scripted chaser")
    ap.add_argument("--max-frames", type=int, default=MAX_FRAMES)
    ap.add_argument("--out", default="results/phase06/finetune")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--episodes", type=int, default=PPOConfig.episodes)
    ap.add_argument("--jobs", type=int, default=11)
    ap.add_argument("--summarise", action="store_true",
                    help="rebuild finetune_eval.json from episodes.jsonl in --out, without training")
    args = ap.parse_args(argv)
    if args.summarise:
        s = write_summary(args.out, args.clone_sessions)
    else:
        s = run(args.clone, args.clone_sessions, args.out, args.chaser or None, args.max_frames,
                args.seeds, args.jobs, PPOConfig(episodes=args.episodes))
    for c, e in s["conditions"].items():
        print(f"  {c:10s} survival {e['seconds']['mean']:6.1f}s  died {e['died_fraction']:.0%}  "
              f"jumps {e['jumps_per_min']:5.1f}  dashes {e['dashes_per_min']:5.1f}  "
              f"shots {e['shots_per_min']:5.1f}  hits {e['hits_per_min']:5.1f}/min  "
              f"style distance {e['behaviour_distance']:.2f}")
    for name, comp in s["comparisons"].items():
        lo, hi = comp["difference_ci"]
        print(f"  {name}: {comp['difference']:+.2f} [{lo:+.2f}, {hi:+.2f}]")
    print(f"{s['wall_seconds']}s")


if __name__ == "__main__":
    _main()
