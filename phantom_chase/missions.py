"""Missions: three goals at a time, and a rank that is worth something.

What they are for.  An endless run has one goal of its own -- further than last time -- and a
player who cannot beat it has nothing to play for.  Missions give every run something else to
aim at, and each one points at a part of the game a player might not try on their own: a
perfect dash, a launch pad, a bulkhead smashed with Breakthrough.

How the genre does it, and what is taken from it:

- Subway Surfers and Jetpack Joyride show three missions at a time; Subway Surfers' sets of
  three each raise a permanent score multiplier.  Here too: finish all three and you rank up,
  and every rank adds BONUS_PER_RANK to the score of an ordinary run, up to double.  The Daily
  Run is on ranked rules and gets none of it.
- Alto's Adventure hand-picks each set so two goals are familiar and one asks something new.
  A set here is one of each CATEGORY: something about the run, a skill, something to try.
- What goes wrong: a goal nobody can do parks the set for good (the complaint about Alto's).
  Here an unfinished goal rotates out after ROTATE_RUNS runs, for another of its category.
  Targets climb with rank but are held near the player's own best and under a ceiling for
  each kind, and a goal that needs a move is only offered once the move is earned.

Everything is plain data in the save.  Goals are picked with their own random generator, so
choosing one can never change the world.
"""

import random
from collections import namedtuple

CATEGORIES = ('run', 'skill', 'try')

# category, words ({n}, {s}, {es}), the run stat it reads, the first ask, how much more each
# rank asks, the most it ever asks, a running total?, the save's best for it, moves it needs
Spec = namedtuple('Spec', 'category words stat base step ceiling total best needs')

# The first asks and ceilings come from what runs actually do (scripted players, 150 s cap, 60
# runs: median 380-460 m, 90-100 coins, 30-coin combos (75 before a hit broke them), 4-6 launch pads,
# 2 power-ups, district 2,
# 0-1 perfect dashes, 2-4 stuns): a first ask most runs reach, a ceiling a good run reaches.
POOL = {
    'distance': Spec('run', "Run {n} m in one run", 'distance', 250, 100, 2500, False, 'best_distance_m', ()),
    'coins':    Spec('run', "Collect {n} coins in one run", 'coins', 50, 15, 250, False, None, ()),
    'total':    Spec('run', "Run {n} m in all", 'distance', 1000, 400, 8000, True, None, ()),
    'combo':    Spec('skill', "Build a {n}-coin combo", 'combo', 20, 8, 120, False, 'best_combo', ()),
    'perfect':  Spec('skill', "Land {n} perfect dash{es} in one run", 'perfect', 1, 0.34, 3, False,
                     'best_perfect_run', ('dash',)),
    'stuns':    Spec('skill', "Stun the Phantom {n} time{s} in one run", 'stuns', 2, 0.5, 6, False, None, ('shoot',)),
    'smash':    Spec('skill', "Smash {n} bulkhead{s} with Breakthrough in one run", 'smashes', 1, 0.25, 2,
                     False, None, ()),
    'ambush':   Spec('skill', "Get past {n} ambush{es} uncaught in one run", 'ambush_clean', 1, 0.25, 2,
                     False, None, ()),
    'pads':     Spec('try', "Take {n} launch pad{s} in one run", 'pads', 2, 1, 8, False, None, ()),
    'vents':    Spec('try', "Ride updraft vents for {n} s in one run", 'vent_s', 2, 0.5, 8, False, None, ()),
    'powerups': Spec('try', "Pick up {n} power-up{s} in one run", 'powerups', 1, 0.5, 4, False, None, ()),
    'district': Spec('try', "Reach district {n}", 'district', 2, 0.34, 4, False, None, ()),
    'hunter':   Spec('try', "Reach {n} m against the Hunter", 'hunter_distance', 150, 50, 600, False, None, ()),
    'daily':    Spec('try', "Finish {n} Daily Run{s}", 'daily', 1, 0, 1, True, None, ()),
}
STATS = sorted({spec.stat for spec in POOL.values()})
# The run's best of something, not a count of it: dealt mid-run, it has to be bettered.
BESTS = {'combo', 'district'}
FIRST = ('distance', 'combo', 'pads')     # a new player's first set: all doable in a first run
ROTATE_RUNS = 5                           # runs an unfinished goal stays before it rotates out
BEST_REACH = 1.1                          # a goal held near a personal best asks at most this much past it
BONUS_PER_RANK = 0.10
BONUS_CAP = 1.0


def score_bonus(rank):
    """What a rank adds to an ordinary run's score: 10% a rank, up to double."""
    return min(BONUS_CAP, BONUS_PER_RANK * max(0, rank))


def mission_coins(rank):
    return min(200, 50 + 10 * rank)


def set_coins(rank):
    """Coins for reaching *rank*."""
    return min(1000, 100 * rank)


def _mission(key):
    return {'key': key, 'progress': 0, 'runs': 0, 'done': False}


def fresh():
    return {'rank': 0, 'completed': 0, 'set': [_mission(k) for k in FIRST]}


def _rng(state, salt=0):
    return random.Random(state['completed'] * 7919 + state['rank'] * 31 + salt)


def _offerable(key, owned):
    return all((owned or {}).get(move) for move in POOL[key].needs)


def _pick(state, category, owned, avoid=(), salt=0):
    keys = [k for k, spec in POOL.items() if spec.category == category and _offerable(k, owned)]
    fresh_keys = [k for k in keys if k not in avoid] or keys
    return _rng(state, salt).choice(sorted(fresh_keys))


def _deal(state, owned, avoid=()):
    state['set'] = [_mission(_pick(state, c, owned, avoid, i)) for i, c in enumerate(CATEGORIES)]


def clean(saved, owned=None):
    """A save's missions, or a new player's; anything unknown replaced.

    A save from the old XP levels keeps what it earned as rank: one for every three missions
    it finished, which is what a set is."""
    state = fresh()
    if not isinstance(saved, dict):
        return state
    try:
        state['completed'] = max(0, int(saved.get('completed', 0)))
    except (TypeError, ValueError):
        state['completed'] = 0
    if 'set' not in saved:                                  # the old levels
        state['rank'] = state['completed'] // 3
        if state['rank']:
            _deal(state, owned)
        return state
    try:
        state['rank'] = max(0, int(saved.get('rank', 0)))
    except (TypeError, ValueError):
        state['rank'] = 0
    kept = {}
    for m in saved.get('set', []) or []:
        if isinstance(m, dict) and m.get('key') in POOL:
            category = POOL[m['key']].category
            if category not in kept:
                try:
                    kept[category] = {'key': m['key'], 'progress': max(0, int(m.get('progress', 0))),
                                      'runs': max(0, int(m.get('runs', 0))), 'done': bool(m.get('done'))}
                except (TypeError, ValueError):
                    continue
    state['set'] = [kept.get(c) or _mission(_pick(state, c, owned, (), i)) for i, c in enumerate(CATEGORIES)]
    return state


def target(state, key, bests=None):
    """What this kind of goal asks for at the player's rank.

    It climbs by the kind's own step a rank, never past its ceiling, and where the save keeps
    a personal best for it, never more than BEST_REACH past that best -- a goal further out
    than anything the player has ever managed is not a goal -- nor below the first ask."""
    spec = POOL[key]
    ask = int(spec.base + spec.step * state['rank'])
    best = (bests or {}).get(spec.best) if spec.best else None
    if best:
        ask = min(ask, max(spec.base, int(best) + 1, int(best * BEST_REACH)))
    return min(spec.ceiling, ask)


def text(state, key, bests=None):
    n = target(state, key, bests)
    if key == 'daily' and n == 1:
        return "Finish a Daily Run"
    return POOL[key].words.format(n=f"{n:,}", s="" if n == 1 else "s", es="" if n == 1 else "es")


def _this_run(mission, run):
    """What this run has done towards *mission*: since it was dealt, if that was mid-run.

    A set finished mid-run used to be followed by one checked against the whole run, so a
    long run finished it on the spot, and the next, and ranked up several times over."""
    spec = POOL[mission['key']]
    value = run.get(spec.stat, 0)
    since = mission.get('since')
    if since is None:
        return value
    if spec.stat in BESTS:
        return value if value > since else 0
    return max(0, value - since)


def _settle(state, run):
    """Mark where this run stood when the set was dealt: the set counts only what follows."""
    for mission in state['set']:
        mission['since'] = run.get(POOL[mission['key']].stat, 0)


def progress(state, mission, run):
    """How far along *mission* is, counting this run so far (*run* holds its stats)."""
    value = _this_run(mission, run)
    return mission['progress'] + value if POOL[mission['key']].total else value


def runs_left(mission):
    return max(0, ROTATE_RUNS - mission['runs'])


def check(state, run, bests=None, owned=None):
    """Goals this run has finished so far: paid and marked done, returned as [(text, coins)];
    and if that finishes the set, the rank it reaches [(rank, coins)] and a new set."""
    done, ranks = [], []
    for mission in state['set']:
        if mission['done'] or progress(state, mission, run) < target(state, mission['key'], bests):
            continue
        mission['done'] = True
        state['completed'] += 1
        done.append((text(state, mission['key'], bests), mission_coins(state['rank'])))
    if all(m['done'] for m in state['set']):
        state['rank'] += 1
        ranks.append((state['rank'], set_coins(state['rank'])))
        _deal(state, owned, avoid={m['key'] for m in state['set']})
        _settle(state, run)
    return done, ranks


def bank(state, run, owned=None):
    """At the end of a run: running totals keep what it added, and a goal left unfinished
    for ROTATE_RUNS runs makes way for another of its kind."""
    for i, mission in enumerate(state['set']):
        counted = _this_run(mission, run)
        mission.pop('since', None)                  # the next run counts from its own start
        if mission['done']:
            continue
        spec = POOL[mission['key']]
        if spec.total:
            mission['progress'] += counted
        mission['runs'] += 1
        if mission['runs'] >= ROTATE_RUNS:
            avoid = {m['key'] for m in state['set']}
            state['set'][i] = _mission(_pick(state, spec.category, owned, avoid, 100 + i + mission['runs']))
