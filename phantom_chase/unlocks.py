"""Feats: long goals that outlast a run, on CHALLENGES.

Each is something done in the city -- four for how deep into it a run has got, three for a way
of playing, two for the miles and the nights put in -- which is what a run is for when it cannot
beat the last one's distance.  They each earned a character once; the characters are out of the
game (Aman, 21 November), and the feats stay as goals in their own right.  Nothing here changes
how anyone plays.

Everything is read from the lifetime stats in the save, so a feat already done before this
existed counts from the first launch after it.
"""

from collections import namedtuple

from phantom_chase import districts
from phantom_chase.tuning import CHUNK_WIDTH, COMBO_TIERS

PX_PER_M = 50

MARATHON_M = 42_195             # a marathon, over every run
STREET_RUNS = 50                # the runs a regular puts in

# its name, what to do, the lifetime stat it reads, how much of it
Feat = namedtuple('Feat', 'title words stat need')


def _reach(n):
    name = districts.DISTRICTS[n].name
    return Feat(name, f"Reach {name}", 'best_district', n + 1)


FEATS = (
    _reach(1),
    _reach(2),
    _reach(3),
    _reach(4),
    Feat("COMBO", f"Build a x3 combo ({COMBO_TIERS[1]} in a row)", 'best_combo', COMBO_TIERS[1]),
    Feat("WRECKER", "Smash 10 bulkheads with Breakthrough", 'smashes', 10),
    Feat("PERFECT", "Land 15 perfect dashes", 'perfect_dashes', 15),
    Feat("MARATHON", f"Run a marathon: {MARATHON_M:,} m in all", 'total_distance_m', MARATHON_M),
    Feat("REGULAR", f"Play {STREET_RUNS} runs", 'runs', STREET_RUNS),
)
assert len({f.title for f in FEATS}) == len(FEATS), "every feat has a name of its own"


def district_of(metres):
    """The district a run of *metres* ended in, counted from 1."""
    return districts.number(int(metres * PX_PER_M) // CHUNK_WIDTH) + 1


def have(stats, feat):
    """How far along *feat* these lifetime stats are."""
    got = int(stats.get(feat.stat, 0) or 0)
    if feat.stat == 'best_district':        # saves from before it was kept: the best distance says it
        got = max(got, district_of(stats.get('best_distance_m', 0) or 0))
    return got


def done(stats, feat):
    return have(stats, feat) >= feat.need


def how_far(stats, feat):
    """How far along *feat* is, in words a player can run towards."""
    if feat.stat == 'best_district':
        starts = (feat.need - 1) * districts.DISTRICT_CHUNKS * CHUNK_WIDTH // PX_PER_M
        return f"{max(1, starts - int(stats.get('best_distance_m', 0) or 0))} m past your best"
    return f"{min(have(stats, feat), feat.need):,} of {feat.need:,}"


def newly(before, after):
    """The feats done between two readings of the stats, in their order."""
    return [f for f in FEATS if not done(before, f) and done(after, f)]


def next_feat(stats):
    """The feat nearest done, as (feat, have, need); None once every one is done."""
    left = [(f, have(stats, f)) for f in FEATS if not done(stats, f)]
    if not left:
        return None
    feat, got = max(left, key=lambda fg: (fg[1] / fg[0].need, -FEATS.index(fg[0])))
    return feat, got, feat.need
