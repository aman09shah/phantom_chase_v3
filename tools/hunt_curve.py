"""Does playing the HUNT better pay?  Every scripted hunter (phantom/players/hunters.py) over a few rounds.

    python tools/hunt_curve.py [--rounds 6] [--pack 4] [--levels normal] [--who hunter,mash]

For each: score, rank, catches, best chain, catches by each way, how many got away, seconds to the
first catch, the longest wait between two, and the share of the round spent staggered."""

import argparse
import os
import statistics
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def play(job):
    name, level, pack, seed = job
    from phantom.headless import game
    from phantom.players.hunters import Hunter
    from phantom.runner import make_sim
    from phantom_chase import bots, hunt
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules(level=level, seed=seed)
    sim.reset(seed=seed, seats=[game.Seat(game.Seat.PHANTOM)] + [game.Seat(game.Seat.RUNNER, {}) for _ in range(pack)])
    who, stunned, screen, seen, bang, rally = Hunter(name, seed), 0, [], 0, 0, 0
    while not rules.over:
        sim.step(1 / 60, [bots.Held(who(sim))] + [rules.keys(sim, i) or bots.Held() for i in range(1, pack + 1)])
        rally += sum(ev[0] == 'rally' for ev in rules.events)
        stunned += sim.enemy.stunned > 0
        on = [i for i, s in rules._running(sim) if 0 < s.player.world_x - sim.camera.x < 1280]
        seen += len(on)
        bang += sum(bool(rules.prey[i].answer(sim.seats[i].player)) for i in on)
        screen.append(sum(0 < s.player.world_x - sim.camera.x < 1280 for s in sim.runners))
    at = [c.frame / 60 for c in rules.catches]

    waits = [b - a for a, b in zip([0, *at], [*at, rules.round_frames / 60])]
    return name, level, dict(score=rules.points, catches=len(at), chain=rules.best_chain, away=rules.away,
                             first=at[0] if at else 75.0, wait=max(waits), stun=stunned / rules.round_frames,
                             nightmares=rules.nightmares, clean=sum(c.clean > 0 for c in rules.catches), perfect=sum(c.clean > 1 for c in rules.catches),
                             bang=bang / max(1, seen), miss=rules.misses, hits=rules.staggers,
                             late=rules.late, end=sum(c.points for c in rules.catches if c.frame >= rules.round_frames - 15 * 60) / max(1, rules.points),
                             lost=dict(rules.lost), calls=rules.calls, rally=rally, busy=sum(n >= 3 for n in screen) / len(screen), ways=dict(hunt.ways_made(rules.catches)))


def main():
    from phantom.players.hunters import NAMES
    from phantom_chase import hunt
    ap = argparse.ArgumentParser()
    ap.add_argument('--rounds', type=int, default=6)
    ap.add_argument('--pack', type=int, default=5)
    ap.add_argument('--levels', default='normal')
    ap.add_argument('--who', default=','.join(NAMES))
    ap.add_argument('--workers', type=int, default=6)
    a = ap.parse_args()
    jobs = [(n, lv, a.pack, s) for lv in a.levels.split(',') for n in a.who.split(',') for s in range(1, a.rounds + 1)]
    with Pool(a.workers) as pool:
        out = pool.map(play, jobs, chunksize=1)
    print(f"{'level':7}{'who':10}{'score':>7} {'rank':4}{'min':>6}{'max':>7}{'catch':>6}{'chain':>6}{'away':>5}{'first':>6}{'wait':>6}{'stun':>5}{'night':>6}{'clean':>6}{'perf':>5}{'!':>5}{'miss':>5}{'late':>5}{'end':>5}{'call':>5}{'rally':>6}{'hits':>5}{'3+on':>6}  ways")
    for lv in a.levels.split(','):
        for n in a.who.split(','):
            r = [x for m, l, x in out if m == n and l == lv]
            mean = lambda k: statistics.fmean(x[k] for x in r)
            ways = {w: sum(x['ways'].get(w, 0) for x in r) / len(r) for w in hunt.WAYS}
            print(f"{lv:7}{n:10}{mean('score'):7.0f} {hunt.rank(mean('score'), a.pack, lv):4}{min(x['score'] for x in r):6}"
                  f"{max(x['score'] for x in r):7}{mean('catches'):6.1f}{mean('chain'):6.1f}{mean('away'):5.1f}{mean('first'):6.1f}"
                  f"{mean('wait'):6.1f}{mean('stun'):5.0%}{mean('nightmares'):6.1f}{mean('clean'):6.1f}{mean('perfect'):5.1f}{mean('bang'):5.0%}{mean('miss'):5.1f}{mean('late'):5.1f}{mean('end'):5.0%}{mean('calls'):5.1f}{mean('rally'):6.1f}{mean('hits'):5.1f}{mean('busy'):6.0%}  "
                  + ' '.join(f"{w[:5]}:{k:.1f}" for w, k in ways.items() if k))


if __name__ == '__main__':
    main()
