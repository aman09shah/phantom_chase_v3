"""Missions and the account level: something to aim for in the next run, and a level that climbs.

Three missions are active at a time.  Each is a goal for one run ("collect 50
coins in one run") or a running total ("run 2,500 m in all").  Finishing one
pays XP and coins, and the next of the same kind asks for more.  XP fills the
account level.

Everything here is plain data in the save file.  New missions are picked with
their own random generator, so choosing one can never change the world.
"""

import random

# key: (what to do, run stat it reads, targets by tier, a running total?)
POOL = {
    'distance':   ("Run {n} m in one run",                 'distance',   (250, 400, 600, 850, 1200), False),
    'coins':      ("Collect {n} coins in one run",         'coins',      (30, 50, 80, 110, 150), False),
    'combo':      ("Build a {n}-coin combo",               'combo',      (10, 20, 30, 45, 60), False),
    'stuns':      ("Stun the Phantom {n} times in one run", 'stuns',     (2, 3, 5, 7, 10), False),
    'perfect':    ("Land {n} perfect dash{es} in one run", 'perfect',    (1, 2, 3, 4, 6), False),
    'district':   ("Reach district {n}",                   'district',   (2, 3, 4, 5, 6), False),
    'ambush':     ("Get past {n} ambush{es} uncaught in one run", 'ambush_clean', (1, 1, 2, 2, 3), False),
    'hunter':     ("Reach {n} m against the Hunter",       'hunter_distance', (150, 250, 400, 550, 750), False),
    'total':      ("Run {n} m in all",                     'distance',   (1000, 2500, 5000, 8000, 12000), True),
    'daily':      ("Finish {n} Daily Run{s}",              'daily',      (1, 2, 3, 5, 7), True),
}
ACTIVE = 3
FIRST = ('distance', 'coins', 'stuns')   # a new player's first three: all doable in a first run

# A mission leaves the active list by being finished and no other way, so one
# that is out of reach parks the slot it sits in for good.  Past the table, the
# kinds the save knows a personal best for are held to one step beyond it: the
# authored slope assumes a player who keeps improving at everything, and a goal
# further out than anything they have ever managed is not a goal.
BESTS = {'distance': 'best_distance_m', 'combo': 'best_combo', 'perfect': 'best_perfect_run'}


def xp_for(tier):
    return 100 + 50 * tier


def coins_for(tier):
    return 25 * (tier + 1)


def xp_to_next(level):
    """XP needed to go from *level* to the next."""
    return 250 + 150 * (level - 1)


def level_reward(level):
    """Coins for reaching *level*."""
    return 50 * level


def fresh():
    return {'level': 1, 'xp': 0, 'tiers': {}, 'active': [{'key': k, 'progress': 0} for k in FIRST],
            'completed': 0}


def clean(saved):
    """A save's missions, or a new player's; anything unknown replaced."""
    state = fresh()
    if isinstance(saved, dict):
        state['level'] = max(1, int(saved.get('level', 1)))
        state['xp'] = max(0, int(saved.get('xp', 0)))
        state['completed'] = max(0, int(saved.get('completed', 0)))
        state['tiers'] = {k: int(v) for k, v in dict(saved.get('tiers', {})).items() if k in POOL}
        active = [m for m in saved.get('active', []) if isinstance(m, dict) and m.get('key') in POOL]
        seen, kept = set(), []
        for m in active:
            if m['key'] not in seen:
                seen.add(m['key'])
                kept.append({'key': m['key'], 'progress': max(0, int(m.get('progress', 0)))})
        state['active'] = kept[:ACTIVE]
        _refill(state)
    return state


def tier(state, key):
    return state['tiers'].get(key, 0)


def target(state, key, bests=None):
    """What the next mission of this kind asks for; *bests* is the save's stats.

    The table is the first five, tuned by hand.  Past it the kind's own last
    step repeats, because the tier used to clamp to the table's end: a player
    who had finished five of a kind was asked for the same thing forever, and
    paid the same for it.  "Run 1,200 m" is not a goal for someone whose
    average run is longer than that.  Each kind keeps its own slope, so none of
    them needed a second number tuning.

    The slope is then held to one step past a personal best where the save keeps
    one (BESTS), and never drops below what the table already asked.
    """
    steps = POOL[key][2]
    t = tier(state, key)
    if t < len(steps):
        return steps[t]
    step = steps[-1] - steps[-2]
    ask = steps[-1] + step * (t - len(steps) + 1)
    best = (bests or {}).get(BESTS.get(key, ''))
    if best:
        ask = min(ask, max(steps[-1], int(best) + step))
    return ask


def text(state, key, bests=None):
    n = target(state, key, bests)
    return POOL[key][0].format(n=f"{n:,}", s="" if n == 1 else "s", es="" if n == 1 else "es")


def _refill(state):
    """Top the active list up to three, a different kind each, the least-done kinds first."""
    rng = random.Random(state['completed'] * 7919 + state['level'])
    while len(state['active']) < ACTIVE:
        taken = {m['key'] for m in state['active']}
        options = [k for k in POOL if k not in taken]
        fewest = min(state['tiers'].get(k, 0) for k in options)
        state['active'].append({'key': rng.choice([k for k in options if state['tiers'].get(k, 0) == fewest]),
                                'progress': 0})


def progress(state, mission, run):
    """How far along *mission* is, counting this run so far (*run* holds its stats)."""
    key = mission['key']
    value = run.get(POOL[key][1], 0)
    return mission['progress'] + value if POOL[key][3] else value


def check(state, run, bests=None):
    """Missions this run has finished so far: paid, replaced, and returned as
    [(text, xp, coins)], plus the levels gained [(level, coins)]."""
    done, levels = [], []
    for mission in list(state['active']):
        key = mission['key']
        if progress(state, mission, run) < target(state, key, bests):
            continue
        t = tier(state, key)
        done.append((text(state, key, bests), xp_for(t), coins_for(t)))
        state['active'].remove(mission)
        state['tiers'][key] = state['tiers'].get(key, 0) + 1
        state['completed'] += 1
        state['xp'] += xp_for(t)
        while state['xp'] >= xp_to_next(state['level']):
            state['xp'] -= xp_to_next(state['level'])
            state['level'] += 1
            levels.append((state['level'], level_reward(state['level'])))
    if done:
        _refill(state)
    return done, levels


def bank(state, run):
    """At the end of a run: running totals keep what this run added."""
    for mission in state['active']:
        if POOL[mission['key']][3]:
            mission['progress'] += run.get(POOL[mission['key']][1], 0)
