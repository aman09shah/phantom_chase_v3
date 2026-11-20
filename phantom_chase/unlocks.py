"""Characters are earned: each one is the mark of something done in the city.

They were all free in SETTINGS from the first launch, so they were a setting and nothing more,
and the game had no goal that outlasted a run.  Now the droid is where everyone starts and each
of the others stands for a feat -- four for how deep into the city a run has got, three for a
way of playing, two for the miles and the nights put in -- which is what a run is for when it
cannot beat the last one's distance.
Looks only, as they always were: nothing here changes how anyone plays.

Everything is read from the lifetime stats in the save, so a feat already done before this
existed counts from the first launch after it.
"""

from collections import namedtuple

from phantom_chase import districts
from phantom_chase.skins import SKINS
from phantom_chase.tuning import CHUNK_WIDTH, COMBO_TIERS

PX_PER_M = 50

MARATHON_M = 42_195             # Stride's: a marathon, over every run
STREET_RUNS = 50                # Spray's: the runs a regular puts in

# character, what to do, the lifetime stat it reads, how much of it
Feat = namedtuple('Feat', 'character words stat need')


def _reach(character, n):
    return Feat(character, f"Reach {districts.DISTRICTS[n].name}", 'best_district', n + 1)


FEATS = (
    _reach('courier', 1),
    _reach('pixel', 2),
    _reach('glide', 3),
    _reach('shade', 4),
    Feat('pulse', f"Build a x3 combo ({COMBO_TIERS[1]} in a row)", 'best_combo', COMBO_TIERS[1]),
    Feat('stomp', "Smash 10 bulkheads with Breakthrough", 'smashes', 10),
    Feat('wisp', "Land 15 perfect dashes", 'perfect_dashes', 15),
    Feat('stride', f"Run a marathon: {MARATHON_M:,} m in all", 'total_distance_m', MARATHON_M),
    Feat('spray', f"Play {STREET_RUNS} runs", 'runs', STREET_RUNS),
)
assert {f.character for f in FEATS} == set(SKINS[1:]), "every character but the droid is earned by one feat"
ALL = 'characters_all'          # a save's flag for the whole roster (the developer panel sets it)


def district_of(metres):
    """The district a run of *metres* ended in, counted from 1."""
    return districts.number(int(metres * PX_PER_M) // CHUNK_WIDTH) + 1


def have(stats, feat):
    """How far along *feat* these lifetime stats are."""
    got = int(stats.get(feat.stat, 0) or 0)
    if feat.stat == 'best_district':        # saves from before it was kept: the best distance says it
        got = max(got, district_of(stats.get('best_distance_m', 0) or 0))
    return got


def how_far(stats, feat):
    """How far along *feat* is, in words a player can run towards."""
    if feat.stat == 'best_district':
        starts = (feat.need - 1) * districts.DISTRICT_CHUNKS * CHUNK_WIDTH // PX_PER_M
        return f"{max(1, starts - int(stats.get('best_distance_m', 0) or 0))} m past your best"
    return f"{min(have(stats, feat), feat.need):,} of {feat.need:,}"


def unlocked(stats, everything=False):
    """The characters these stats have earned, in the roster's order; the droid always."""
    done = {f.character for f in FEATS if everything or have(stats, f) >= f.need}
    return tuple(c for c in SKINS if c == SKINS[0] or c in done)


def newly(before, after):
    """The feats done between two readings of the stats, in the roster's order."""
    was = set(unlocked(before))
    return [f for f in sorted(FEATS, key=lambda f: SKINS.index(f.character))
            if f.character not in was and have(after, f) >= f.need]


def next_feat(stats):
    """The feat nearest done, as (feat, have, need); None once the roster is complete."""
    left = [(f, have(stats, f)) for f in FEATS if have(stats, f) < f.need]
    if not left:
        return None
    feat, got = max(left, key=lambda fg: (fg[1] / fg[0].need, -FEATS.index(fg[0])))
    return feat, got, feat.need
