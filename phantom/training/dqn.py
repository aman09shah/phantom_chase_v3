"""Double DQN for the Hunter, with n-step returns and actors in worker processes.

Learned from demonstrations as well as from reward (DQfD, Hester et al. 2018): every
state is labelled with the Rookie's action there, and a large-margin loss holds that
action's value at least *margin* above every other's -- unless what the network has
learned from reward says otherwise by more than that.  Plain DQN found "sprint at
them" again and again and carried 30% jumps and holds along with it, sitting further
back than the Rookie and catching less; this starts from the Rookie and moves off it
only where the learning says it should.

Workers each play the game (:mod:`phantom.training.episodes`) with the latest
weights and send back transitions; the learner keeps a replay buffer and trains
while they play the next batch.  The network is the shape the game runs:
27 inputs, two layers of 128, one value per action.
"""

import base64
import json
import multiprocessing as mp
import random
import statistics
import time
from pathlib import Path

import numpy as np

from phantom.training import episodes as ep
from phantom_chase.hunter import EVENTS, FEATURE_NAMES

HIDDEN = (128, 128)


# ---- the network, and the file the game reads -------------------------------------------

def build_net(torch):
    nn = torch.nn
    sizes = (ep.INPUTS,) + HIDDEN
    layers = []
    for a, b in zip(sizes, sizes[1:]):
        layers += [nn.Linear(a, b), nn.ReLU()]
    layers.append(nn.Linear(sizes[-1], len(ep.ACTIONS)))
    return nn.Sequential(*layers)


def numpy_weights(net):
    """[(W, b), ...] as float32 arrays, for the workers' numpy forward pass."""
    out = []
    for m in net:
        if hasattr(m, "weight"):
            out.append((m.weight.detach().cpu().numpy().astype(np.float32).copy(),
                        m.bias.detach().cpu().numpy().astype(np.float32).copy()))
    return out


def policy_doc(weights, source):
    """The JSON the game loads: phantom_chase.hunter.Network reads it back."""
    layers = []
    for w, b in weights:
        w = np.ascontiguousarray(w, dtype=np.float32)
        b = np.ascontiguousarray(b, dtype=np.float32)
        layers.append({"rows": int(w.shape[0]), "cols": int(w.shape[1]),
                       "weight": base64.b64encode(w.tobytes()).decode("ascii"),
                       "bias": base64.b64encode(b.tobytes()).decode("ascii")})
    return {"source": source,
            "action_names": list(ep.ACTIONS),
            "feature_names": list(FEATURE_NAMES),
            "context_names": [f"since_{e}" for e in EVENTS],
            "layers": layers}


def load_weights(torch, net, weights):
    """Put [(W, b), ...] (read_policy) into *net*."""
    layers = [m for m in net if hasattr(m, "weight")]
    with torch.no_grad():
        for m, (w, b) in zip(layers, weights):
            m.weight.copy_(torch.from_numpy(w))
            m.bias.copy_(torch.from_numpy(b))


def write_policy(weights, path, source):
    Path(path).write_text(json.dumps(policy_doc(weights, source)), encoding="utf-8")


def read_policy(path):
    """[(W, b), ...] from a policy file."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for layer in doc["layers"]:
        w = np.frombuffer(base64.b64decode(layer["weight"]), dtype=np.float32)
        b = np.frombuffer(base64.b64decode(layer["bias"]), dtype=np.float32)
        out.append((w.reshape(layer["rows"], layer["cols"]).copy(), b.copy()))
    return out


# ---- replay --------------------------------------------------------------------------

class Replay:
    def __init__(self, capacity):
        self.x = np.zeros((capacity, ep.INPUTS), np.float32)
        self.a = np.zeros(capacity, np.int64)
        self.r = np.zeros(capacity, np.float32)
        self.x2 = np.zeros((capacity, ep.INPUTS), np.float32)
        self.g = np.zeros(capacity, np.float32)       # discount to the bootstrap; 0 if terminal
        self.t = np.zeros(capacity, np.int64)         # the Rookie's action
        self.capacity, self.size, self.at = capacity, 0, 0

    def add(self, batch):
        x, a, r, x2, g, t = batch
        for i in range(len(a)):
            j = self.at
            self.x[j], self.a[j], self.r[j], self.x2[j], self.g[j], self.t[j] = x[i], a[i], r[i], x2[i], g[i], t[i]
            self.at = (j + 1) % self.capacity
            self.size = min(self.size + 1, self.capacity)

    def sample(self, rng, n):
        idx = rng.integers(0, self.size, n)
        return self.x[idx], self.a[idx], self.r[idx], self.x2[idx], self.g[idx], self.t[idx]


def pack(transitions):
    x = np.array([t[0] for t in transitions], np.float32).reshape(-1, ep.INPUTS)
    a = np.array([t[1] for t in transitions], np.int64)
    r = np.array([t[2] for t in transitions], np.float32)
    x2 = np.array([t[3] for t in transitions], np.float32).reshape(-1, ep.INPUTS)
    g = np.array([t[4] for t in transitions], np.float32)
    teacher = np.array([t[5] for t in transitions], np.int64)
    return x, a, r, x2, g, teacher


# ---- workers -------------------------------------------------------------------------

def _worker(conn, seed, n_step, gamma, overrides):
    for name, value in (overrides or {}).items():
        setattr(ep.game, name, value)
    rng = random.Random(seed)
    episode = None
    chooser = None
    while True:
        msg = conn.recv()
        if msg[0] == "stop":
            return
        if msg[0] == "play":
            _, weights, epsilon, teacher, want = msg
            out, finished = [], []
            while len(out) < want:
                if episode is None:
                    chooser = ep.Chooser(rng, weights, epsilon, teacher)
                    episode = ep.Episode(rng, chooser, n_step, gamma)
                chooser.weights, chooser.epsilon, chooser.teacher = weights, epsilon, teacher
                while not episode.step() and len(episode.out) < want - len(out):
                    pass
                out += episode.take()
                if episode.done:
                    finished.append((episode.seconds, episode.catches, episode.died, episode.cause))
                    episode = None
            conn.send((pack(out), finished))
        elif msg[0] == "eval":
            _, weights, games = msg
            results = []
            for family, player, run, seconds in games:
                chooser = ep.Chooser(random.Random(0), weights) if weights is not None else None
                e = ep.Episode(random.Random(0), chooser, n_step, gamma, family=family, player=player,
                               owned={"shoot": 2, "dash": 2, "double_jump": 1},
                               seed=10_000 * (player + 1) + run, seconds=seconds)
                while not e.step():
                    pass
                results.append((e.seconds, e.catches, e.died, e.cause))
            conn.send(results)


class Workers:
    def __init__(self, count, seed, n_step, gamma, overrides=None):
        ctx = mp.get_context("spawn")
        self.conns, self.procs = [], []
        for i in range(count):
            a, b = ctx.Pipe()
            p = ctx.Process(target=_worker, args=(b, seed * 1000 + i, n_step, gamma, overrides), daemon=True)
            p.start()
            self.conns.append(a)
            self.procs.append(p)

    def play(self, weights, epsilon, teacher, want):
        for c in self.conns:
            c.send(("play", weights, epsilon, teacher, want))

    def _recv(self, i):
        """A worker's answer -- or an error, not a wait for ever, if it has died."""
        c, p = self.conns[i], self.procs[i]
        while not c.poll(1.0):
            if not p.is_alive():
                raise RuntimeError(f"training worker {i} died (exit code {p.exitcode})")
        return c.recv()

    def collect(self):
        return [self._recv(i) for i in range(len(self.conns))]

    def evaluate(self, weights, games):
        chunks = [games[i::len(self.conns)] for i in range(len(self.conns))]
        for c, chunk in zip(self.conns, chunks):
            c.send(("eval", weights, chunk))
        out = []
        for i in range(len(self.conns)):
            out += self._recv(i)
        return out

    def close(self):
        for c in self.conns:
            c.send(("stop",))
        for p in self.procs:
            p.join(timeout=5)


def eval_games(players=ep.EVAL_PLAYERS, runs=1, seconds=150.0):
    from phantom.players.archetypes import FAMILIES
    return [(f, p, r, seconds) for f in sorted(FAMILIES) for p in players for r in range(runs)]


def score(results):
    """Median survival (s), and catches per minute, over evaluation games."""
    secs = [r[0] for r in results]
    catches = sum(r[1] for r in results)
    return {"median_s": statistics.median(secs), "mean_s": statistics.fmean(secs),
            "catches_per_min": catches / (sum(secs) / 60.0),
            "phantom_ends": sum(1 for r in results if r[2] and r[3] in ("phantom", "phantom_shot")) / len(results)}


# ---- learning ------------------------------------------------------------------------

def demo_loss(torch, qs, teacher, margin):
    """DQfD's large-margin loss: max_a [Q(s,a) + margin * (a != teacher)] - Q(s, teacher)."""
    known = teacher >= 0
    if not bool(known.any()):
        return qs.sum() * 0.0
    qs, teacher = qs[known], teacher[known]
    bump = torch.full_like(qs, margin)
    bump.scatter_(1, teacher.unsqueeze(1), 0.0)
    return ((qs + bump).max(1).values - qs.gather(1, teacher.unsqueeze(1)).squeeze(1)).mean()


def train(out_dir, decisions=20_000_000, workers=16, seed=1, n_step=3, gamma=0.99,
          batch=256, lr=2.5e-4, replay=1_000_000, round_size=1024, replay_ratio=8,
          target_every=4000, eps_end=0.03, explore_frac=0.3, teacher_start=0.5,
          eval_every=40, margin=0.3, demo_weight=1.0, demo_end=1.0, init=None, eps_start=1.0,
          overrides=None, log=print):
    import torch

    torch.manual_seed(seed)
    torch.set_num_threads(3)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    net, target = build_net(torch), build_net(torch)
    if init:                                    # fine-tune: start from a policy, not from nothing
        load_weights(torch, net, read_policy(init))
    target.load_state_dict(net.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    buf = Replay(replay)
    pool = Workers(workers, seed, n_step, gamma, overrides)
    games = eval_games()
    history = []
    try:
        rookie = score(pool.evaluate(None, games))
        log(f"rookie on the evaluation players: {rookie}")
        best = None
        seen, steps, rounds = 0, 0, 0
        started = time.time()
        recent = []

        def schedule():
            frac = min(1.0, seen / (decisions * explore_frac))
            explore = eps_start + (eps_end - eps_start) * frac   # eps_start at first, then eps_end
            teacher = teacher_start * (1.0 - frac)          # ...of which this much is the Rookie's
            return max(eps_end, explore - teacher), teacher

        weights = numpy_weights(net)
        eps, teacher = schedule()
        pool.play(None, eps, 1.0, round_size)            # the first round: all teacher
        while seen < decisions:
            results = pool.collect()
            for batch_, finished in results:
                buf.add(batch_)
                seen += len(batch_[1])
                recent += finished
            rounds += 1
            weights = numpy_weights(net)
            eps, teacher = schedule()
            pool.play(weights, eps, teacher, round_size)    # they play while it learns
            if buf.size < 20_000:
                continue
            todo = workers * round_size * replay_ratio // batch
            for _ in range(todo):
                x, a, r, x2, g, t = (torch.from_numpy(v) for v in buf.sample(rng, batch))
                with torch.no_grad():
                    best_next = net(x2).argmax(1, keepdim=True)
                    y = r + g * target(x2).gather(1, best_next).squeeze(1)
                qs = net(x)
                q = qs.gather(1, a.unsqueeze(1)).squeeze(1)
                loss = torch.nn.functional.smooth_l1_loss(q, y)
                weight = demo_weight * (1.0 + (demo_end - 1.0) * min(1.0, seen / decisions))
                if weight > 0:
                    loss = loss + weight * demo_loss(torch, qs, t, margin)
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 10.0)
                opt.step()
                steps += 1
                if steps % target_every == 0:
                    target.load_state_dict(net.state_dict())
            if rounds % 10 == 0 and recent:
                rate = seen / (time.time() - started)
                log(f"{seen:>11,} decisions  {rate:>7,.0f}/s  eps {eps:.3f} teacher {teacher:.3f}  "
                    f"loss {loss.item():.4f}  last {len(recent)} runs: "
                    f"{statistics.fmean(r[0] for r in recent):.0f}s, "
                    f"{sum(r[1] for r in recent) / max(1e-9, sum(r[0] for r in recent) / 60):.2f} catches/min")
                recent = []
            if rounds % eval_every == 0:
                pool.collect()                      # finish the round in flight before evaluating
                result = score(pool.evaluate(numpy_weights(net), games))
                result.update(decisions=seen, rounds=rounds)
                history.append(result)
                log(f"  eval: {result}")
                write_policy(numpy_weights(net), out / "latest.json", f"phantom.training.dqn {seen} decisions")
                if best is None or result["mean_s"] < best["mean_s"]:
                    best = result
                    write_policy(numpy_weights(net), out / "best.json", f"phantom.training.dqn {seen} decisions")
                    log("  ...best so far")
                (out / "history.json").write_text(json.dumps({"rookie": rookie, "evals": history}, indent=1))
                pool.play(numpy_weights(net), eps, teacher, round_size)
        pool.collect()
    finally:
        pool.close()
    write_policy(numpy_weights(net), out / "final.json", f"phantom.training.dqn {seen} decisions")
    return {"rookie": rookie, "best": best, "evals": history}
