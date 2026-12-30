"""Does playing the HUNT better pay, and does it move like the chase?  Every scripted hunter
(phantom/players/hunters.py) over a few hunts.

    python tools/hunt_curve.py [--hunts 8] [--levels easy,normal,hard] [--who hunter,mash] [--workers 6]
"""

import argparse
import os
import statistics as st
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LONGEST_S = 240


def play(job, longest_s=LONGEST_S):
    level, name, seed = job
    from phantom.headless import game
    from phantom.players.hunters import Hunter
    from phantom.runner import make_sim
    from phantom_chase import hunt
    Seat = game.Seat
    sim = make_sim()
    sim.rules = rules = hunt.HuntRules(level, seed)
    sim.reset(seed=seed, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, {})])
    rules.open(sim)
    you, how, yours, its, gaps, stuns, was = Hunter(name, seed), Counter(), [], [], [], 0, 0
    while not rules.over and rules.frames < longest_s * 60:
        sim.step(1 / 60, [you(sim), rules.keys(sim)])
        e, p = sim.enemy, sim.seats[1].player
        how.update(f'{ev[0]} {ev[1]}' if isinstance(ev[1], str) else ev[0] for ev in rules.events if ev[0] != hunt.COIN)
        yours.append(e.vx); its.append(p.vx); gaps.append(p.world_x - e.world_x)
        stuns += e.stunned > 0 and not was
        was = e.stunned
    jerk = [st.mean(abs(b - a) for a, b in zip(v, v[1:])) for v in (yours, its)]
    return dict(job=job, got=rules.got(sim), caught=bool(rules.over), hits=rules.hits, s=rules.frames / 60, how=how, pace=(st.mean(yours), st.mean(its)),
                jerk=jerk, gap=st.median(gaps), near=sum(-300 < g < 800 for g in gaps) / len(gaps), stuns=stuns)


def main():
    from phantom.players.hunters import NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument('--hunts', type=int, default=8)
    ap.add_argument('--levels', default='easy,normal,hard')
    ap.add_argument('--who', default=','.join(NAMES))
    ap.add_argument('--workers', type=int, default=6)
    a = ap.parse_args()
    jobs = [(lv, n, s) for lv in a.levels.split(',') for n in a.who.split(',') for s in range(1, a.hunts + 1)]
    with ProcessPoolExecutor(min(a.workers, 8)) as pool:
        done = list(pool.map(play, jobs))
    for i in range(0, len(done), a.hunts):
        r = done[i:i + a.hunts]
        mean = lambda key: st.mean(x[key] for x in r)       # noqa: E731
        how = sum((x['how'] for x in r), Counter())
        mins = sum(x['s'] for x in r) / 60
        print(f"{r[0]['job'][0]:7}{r[0]['job'][1]:7} it got {st.median(x['got'] for x in r):5.0f} m ({min(x['got'] for x in r)}-{max(x['got'] for x in r)})  caught {sum(x['caught'] for x in r)}/{len(r)}"
              f"  lasts {mean('s'):4.0f} s  hits/min {sum(x['hits'] for x in r) / mins:4.1f}  staggered/min {sum(x['stuns'] for x in r) / mins:4.1f}"
              f"  pace {st.mean(x['pace'][0] for x in r):.1f} v {st.mean(x['pace'][1] for x in r):.1f}"
              f"  jerk {st.mean(x['jerk'][0] for x in r):.2f} v {st.mean(x['jerk'][1] for x in r):.2f}"
              f"  gap {mean('gap'):4.0f}  seen {mean('near'):.0%}  {dict(how)}")


if __name__ == '__main__':
    main()
