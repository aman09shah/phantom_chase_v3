"""Characters are earned: each one is the mark of something done in the city.

Each feat is something done in the city -- four for how deep into it a run has got, three for a
way of playing, two for the miles and the nights put in -- which is what a run is for when it
cannot beat the last one's distance.  The droid is where everyone starts, and each feat earns
one of the other characters.  CHALLENGES shows them as goals, each with its name and a ring for
how far it has got.  Looks only: nothing here changes how anyone plays.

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

# its name, the character it earns, what to do, the lifetime stat it reads, how much of it
Feat = namedtuple('Feat', 'title character words stat need')


def _reach(character, n):
    name = districts.DISTRICTS[n].name
    return Feat(name, character, f"Reach {name}", 'best_district', n + 1)


FEATS = (
    _reach('courier', 1),
    _reach('pixel', 2),
    _reach('glide', 3),
    _reach('shade', 4),
    Feat("COMBO", 'pulse', f"Build a x3 combo ({COMBO_TIERS[1]} in a row)", 'best_combo', COMBO_TIERS[1]),
    Feat("WRECKER", 'stomp', "Smash 10 bulkheads with Breakthrough", 'smashes', 10),
    Feat("PERFECT", 'wisp', "Land 15 perfect dashes", 'perfect_dashes', 15),
    Feat("MARATHON", 'stride', f"Run a marathon: {MARATHON_M:,} m in all", 'total_distance_m', MARATHON_M),
    Feat("REGULAR", 'spray', f"Play {STREET_RUNS} runs", 'runs', STREET_RUNS),
)
assert {f.character for f in FEATS} == set(SKINS[1:]), "every character but the droid is earned by one feat"
assert len({f.title for f in FEATS}) == len(FEATS), "every feat has a name of its own"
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


def done(stats, feat):
    return have(stats, feat) >= feat.need


def how_far(stats, feat):
    """How far along *feat* is, in words a player can run towards."""
    if feat.stat == 'best_district':
        starts = (feat.need - 1) * districts.DISTRICT_CHUNKS * CHUNK_WIDTH // PX_PER_M
        return f"{max(1, starts - int(stats.get('best_distance_m', 0) or 0))} m past your best"
    return f"{min(have(stats, feat), feat.need):,} of {feat.need:,}"


def unlocked(stats, everything=False):
    """The characters these stats have earned, in the roster's order; the droid always."""
    earned = {f.character for f in FEATS if everything or done(stats, f)}
    return tuple(c for c in SKINS if c == SKINS[0] or c in earned)


def newly(before, after):
    """The feats done between two readings of the stats, in their order: each a character earned."""
    return [f for f in FEATS if not done(before, f) and done(after, f)]


def next_feat(stats):
    """The feat nearest done, as (feat, have, need); None once the roster is complete."""
    left = [(f, have(stats, f)) for f in FEATS if not done(stats, f)]
    if not left:
        return None
    feat, got = max(left, key=lambda fg: (fg[1] / fg[0].need, -FEATS.index(fg[0])))
    return feat, got, feat.need
