"""Districts: the city changes every ~300 m, so minute three is not minute one.

A run starts in Neon Row, then passes through the others in a fixed cycle.
Each district has its own sky, building tint and platform neon, its own mix of
hazards, and a layer of its own over the chase music.  The first chunks of
each new district are a breather: no walls, spikes or gaps while the colours
blend across and its name comes up.

Neon Row keeps the game's original hazard mix.  Daytime skies are muted, so the
neon reads against them.  Each also names the landmarks that stand on its horizon;
:mod:`phantom_chase.skyline` draws them.
"""

from dataclasses import dataclass

from phantom_chase.tuning import CHUNK_WIDTH

DISTRICT_CHUNKS = 19            # ~300 m at 50 px a metre and 800 px a chunk
BREATHER_CHUNKS = 2             # ~32 m of clear street at the start of each new district


@dataclass(frozen=True)
class District:
    key: str
    name: str
    blurb: str                  # a few words on what changes, shown with its name
    night: tuple                # sky (top, bottom) at night
    day: tuple                  # sky (top, bottom) by day
    tint: tuple                 # (r, g, b, alpha) laid over the buildings
    edge: tuple                 # platform neon
    accent: tuple               # platform studs, the title card
    gap_mult: float = 1.0       # chance of a gap in the ground
    spike_mult: float = 1.0     # spikes' share of ground obstacles
    ledges: int = 0             # extra elevated platforms a chunk may have
    walls: int = 0              # extra ground obstacles a chunk may have
    music: str = 'game'
    setpiece: str = 'ambush'    # once per district: 'ambush' from ahead, or 'split' in two
    skyline: str = 'signs'      # which landmarks stand on its horizon (phantom_chase.skyline)


# Half of every run came out as neon against a light sky.  The day skies below
# were authored as real daylight, and cyan platform edges, a cyan droid and a
# pink Phantom have nothing to sit on at that value -- The Stacks at noon washed
# out to a light mauve with the district's pink tint over it.  The authored
# colours are kept as what noon would be, and DAY_DIM pulls them down to the
# dusk the game is actually lit for.  One number, tuned in one place; night is
# untouched, and the cycle still runs.
DAY_DIM = 0.38


def dusk(day):
    """An authored daylight sky, at the value the rest of the art was drawn against."""
    return tuple(tuple(round(c * DAY_DIM) for c in colour) for colour in day)


DISTRICTS = (
    District('neon_row', "NEON ROW", "where it starts",
             night=((8, 5, 25), (16, 17, 55)), day=dusk(((64, 104, 150), (118, 146, 148))),
             tint=(0, 0, 0, 0), edge=(0, 255, 255), accent=(180, 0, 255), skyline='signs'),
    District('stacks', "THE STACKS", "rooftops and ledges",
             night=((22, 4, 30), (48, 10, 60)), day=dusk(((126, 92, 150), (186, 140, 156))),
             tint=(120, 20, 110, 45), edge=(255, 60, 200), accent=(255, 200, 80),
             ledges=1, music='game_stacks', setpiece='split', skyline='roofs'),
    District('foundry', "THE FOUNDRY", "spikes underfoot",
             night=((28, 8, 4), (70, 24, 8)), day=dusk(((168, 108, 76), (196, 152, 104))),
             tint=(160, 60, 0, 55), edge=(255, 140, 0), accent=(255, 60, 60),
             spike_mult=1.6, music='game_foundry', skyline='chimneys'),
    District('skyway', "SKYWAY", "gaps in the road",
             night=((2, 14, 30), (8, 40, 70)), day=dusk(((72, 140, 178), (150, 190, 196))),
             tint=(0, 90, 130, 45), edge=(120, 255, 200), accent=(0, 160, 255),
             gap_mult=1.8, music='game_skyway', setpiece='split', skyline='pylons'),
    District('blackout', "BLACKOUT", "walls in the dark",
             night=((2, 2, 4), (8, 10, 12)), day=dusk(((40, 50, 60), (70, 80, 90))),
             tint=(0, 0, 0, 110), edge=(80, 255, 80), accent=(80, 255, 80),
             walls=2, music='game_blackout', skyline='derelict'),
)


def number(chunk_id):
    """Which district this is in the run: 0 for the first."""
    return max(0, chunk_id) // DISTRICT_CHUNKS


def of_chunk(chunk_id):
    """The district a chunk belongs to: Neon Row first, then the others in turn."""
    n = number(chunk_id)
    return DISTRICTS[0] if n == 0 else DISTRICTS[1 + (n - 1) % (len(DISTRICTS) - 1)]


def lap(chunk_id):
    """How many whole passes through the cycle this district is on; 0 the first time.

    A long run comes back round to The Stacks having already seen it, and from the
    second pass on the city has nothing left to introduce.  The lap is what the run
    has left to escalate with.
    """
    n = number(chunk_id)
    return 0 if n == 0 else (n - 1) // (len(DISTRICTS) - 1)


def setpiece_at(chunk_id):
    """The Phantom's one trick here: the district's own, or its opposite on odd laps.

    Districts kept their set piece for the whole run, so a second pass through The
    Stacks split in two exactly as the first one had.  Alternating costs nothing --
    both already exist -- and makes coming back round mean something.
    """
    kind = of_chunk(chunk_id).setpiece
    if lap(chunk_id) % 2 == 0:
        return kind
    return 'split' if kind == 'ambush' else 'ambush'


def in_breather(chunk_id):
    """The clear opening stretch of every district after the first."""
    return number(chunk_id) > 0 and chunk_id % DISTRICT_CHUNKS < BREATHER_CHUNKS


def chunk_at(world_x):
    return int(world_x // CHUNK_WIDTH)


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def palette_at(world_x):
    """(district, blend): the colours at *world_x*, blending in across the breather.

    *blend* runs 0 -> 1 over the breather, from the previous district's colours
    to this one's; 1 everywhere else.
    """
    chunk = chunk_at(world_x)
    here = of_chunk(chunk)
    if not in_breather(chunk):
        return here, None, 1.0
    start = (number(chunk) * DISTRICT_CHUNKS) * CHUNK_WIDTH
    t = (world_x - start) / (BREATHER_CHUNKS * CHUNK_WIDTH)
    return here, of_chunk(chunk - DISTRICT_CHUNKS), max(0.0, min(1.0, t))


def sky(world_x):
    """(night, day) sky gradients at *world_x*, each a (top, bottom) pair of colours."""
    here, before, t = palette_at(world_x)
    if before is None:
        return here.night, here.day
    return ((mix(before.night[0], here.night[0], t), mix(before.night[1], here.night[1], t)),
            (mix(before.day[0], here.day[0], t), mix(before.day[1], here.day[1], t)))


def tint(world_x):
    """(r, g, b, alpha) over the buildings at *world_x*."""
    here, before, t = palette_at(world_x)
    if before is None:
        return here.tint
    return mix(before.tint, here.tint, t)
