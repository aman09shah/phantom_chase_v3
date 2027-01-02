"""Districts: the city changes every ~300 m, so minute three is not minute one.

A run starts in Neon Row, then passes through the others in a fixed cycle.
Each district has its own city (:mod:`phantom_chase.run_city`), its own mix of
hazards, and a layer of its own over the chase music.  The first chunks of
each new district are a breather: no walls, spikes or gaps while the colours
blend across and its name comes up.

Neon Row keeps the game's original hazard mix.
"""

from dataclasses import dataclass

from phantom_chase.tuning import CHUNK_WIDTH, DISTRICT_CHUNKS

BREATHER_CHUNKS = 2             # ~32 m of clear street at the start of each new district


@dataclass(frozen=True)
class District:
    key: str
    name: str
    blurb: str                  # a few words on what changes, shown with its name
    edge: tuple                 # its neon: its signs and its icon
    accent: tuple               # the title card
    rail: tuple                 # the lit edge of its street and platforms...
    rail_low: tuple             # ...and their studs and circuits
    gap_mult: float = 1.0       # chance of a gap in the ground
    spike_mult: float = 1.0     # spikes' share of ground obstacles
    ledges: int = 0             # extra elevated platforms a chunk may have
    walls: int = 0              # extra ground obstacles a chunk may have
    music: str = 'game'
    setpiece: str = 'ambush'    # once per district: 'ambush' from ahead, or 'split' in two


DISTRICTS = (
    District('neon_row', "NEON ROW", "where it starts",
             edge=(0, 255, 255), accent=(180, 0, 255), rail=(0, 235, 255), rail_low=(180, 0, 255)),
    District('stacks', "THE STACKS", "ledges that give way",
             edge=(255, 60, 200), accent=(255, 200, 80), rail=(255, 60, 200), rail_low=(150, 70, 255),
             ledges=1, music='game_stacks', setpiece='split'),
    District('foundry', "THE FOUNDRY", "spikes underfoot",
             edge=(255, 140, 0), accent=(255, 60, 60), rail=(176, 110, 255), rail_low=(255, 90, 90),
             spike_mult=1.6, music='game_foundry'),
    District('skyway', "SKYWAY", "gaps in the road",
             edge=(120, 255, 200), accent=(0, 160, 255), rail=(120, 255, 200), rail_low=(0, 160, 255),
             gap_mult=1.8, music='game_skyway', setpiece='split'),
    District('blackout', "BLACKOUT", "walls in the dark",
             edge=(80, 255, 80), accent=(80, 255, 80), rail=(80, 255, 80), rail_low=(40, 170, 90),
             walls=2, music='game_blackout'),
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
