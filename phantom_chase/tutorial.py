"""The tutorial's course, as data: eight sections, what each teaches, and what it puts in your way.

A new player owns every move from the first run (STARTER_LOADOUT), and most of them cannot be
guessed from the screen: which key, that Holdback opens a laser gate, that a dash timed to the
Phantom's wind-up staggers it.  This is where they are learned, the same for everyone and safe.
(docs/superpowers/specs/2026-10-25-tutorial-rework-design.md says why it is built as it is.)

Each section teaches in three beats, as a Nintendo stage does: a move is *introduced* where the
world waits for it, *practised* with a nudge, then *twisted* -- met again alongside something
learned before.  The last section, THE CHASE, is the test: all of it, against the clock, with the
Phantom behind you.

The world waits through a **cue**: reach it and the street freezes, the prompt shows the key, and
nothing moves until that key is pressed (held, for Holdback).  Then it goes on with the key in,
so a first jump is never mistimed.  A fall or a lost last pip puts you back at the **checkpoint**
just before the obstacle you failed, not at the section's start, and the hint over your head says
what went wrong.  Each section ends at a gate that opens once you have done what it teaches.

The simulation side is ``TutorialWorld`` and ``TutorialSim`` in phantoms_assasin; this module is
only the course, with no pygame in it.

Pieces are placed by their offset from the section's start:
    ('wall', off)                       a standard barrier
    ('block', off, w, h)                a wall standing on the ground, w wide and h tall
    ('bulkhead', off)                   a bulkhead: four steps and a ledge, Breakthrough smashes it
    ('gap', off, w)                     a hole in the ground
    ('spikes', off, n)                  n spikes side by side
    ('laser', off)                      a laser gate: its beam at off, its lit strip before it
    ('pad', off)                        a launch pad
    ('coins', off, n, step, height)     a line of coins, height above the ground
    ('powerup', off, kind)
    ('tell', off, ability)              the Phantom winds up an ability here, close behind you
"""

from dataclasses import dataclass

from phantom_chase.tuning import SHOP_FIRST_PRICE, STARTER_LOADOUT

RUNWAY = 400                # clear street at every section start: room to read the prompt
RESPAWN_AT = 100            # how far into its runway a section starts you

NEED_KINDS = frozenset({'jump', 'double_jump', 'holdback', 'gate', 'dash', 'breakthrough',
                        'dodge_shot', 'dodge_bomb', 'stun', 'perfect', 'jam'})
PIECE_KINDS = frozenset({'wall', 'block', 'bulkhead', 'gap', 'spikes', 'laser', 'pad', 'coins', 'powerup',
                         'tell'})
OBSTACLE_KINDS = frozenset({'wall', 'block', 'bulkhead', 'gap', 'spikes', 'laser'})   # each has a checkpoint

# What the world can wait for, and what a cue's moment is:
#   'here'     the runner has reached the cue's offset
#   'apex'     ...and is in the air at the top of a jump, the second jump still to come
#   'strip'    ...and is on a laser gate's lit strip, where holding back powers it down
#   'phantom'  ...and the Phantom is close behind, not stunned, with the move ready to use on it
#   'tell'     ...and the Phantom is winding up close enough for a perfect dash
#   'shot'     ...and a Cyber Gun shot is close in front, at the height a jump clears
#   'bomb'     ...and a bomb has just dropped, aimed where you will be
CUE_ACTIONS = frozenset({'jump', 'holdback', 'dash', 'breakthrough', 'shoot', 'trap'})
CUE_MOMENTS = frozenset({'here', 'apex', 'strip', 'phantom', 'tell', 'shot', 'bomb'})

# Once a section's needs are met its gate opens, and the prompt says so: it used to
# go on asking for what had been done, all the way to the next section.
DONE_WORDS = "GATE OPEN: KEEP RUNNING"
DONE_AFTER_PX = 400         # ...once past the last prompt by this much: what it is about comes first

# A checkpoint stands this far before each obstacle, and a laser gate's this far before its lit
# strip: far enough to see it coming and to reach full speed again.
CHECKPOINT_BACK_PX = 320

# The same for everyone, whatever the save holds: what a new player owns, every move at its
# starter level and the dash at its real recharge.  A bought move is taught by the shop's preview.
LOADOUT = dict(STARTER_LOADOUT)

# Finishing it the first time pays for the first thing the shop sells: a player who starts with
# progress made finishes more (the endowed-progress effect).  Once per save.
FIRST_FINISH_COINS = SHOP_FIRST_PRICE


@dataclass(frozen=True)
class Cue:
    at: int                     # offset from the section's start where it can fire
    action: str                 # what the world waits for (CUE_ACTIONS); its key is shown
    words: str
    when: str = 'here'          # CUE_MOMENTS


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    length: int                 # px of street, gate included
    prompts: tuple              # ((offset, action or None, words or None), ...), the first at 0
    needs: tuple = ()           # ((need, count), ...) before the gate opens
    pieces: tuple = ()
    threats: frozenset = frozenset()
    cues: tuple = ()
    need_prompts: dict = None       # need -> index of the prompt that teaches it, when not the first
    # After being sent back: what went wrong -> (action, words), shown until you are back where it
    # happened.  'short' and 'over' for a pit (into the first one ahead of where you last stood,
    # or past it), or the hurt that sent you back: 'laser_gate', 'spikes', 'spikes_tired' (spikes
    # met with the dash still recharging).
    hints: dict = None
    # Hurts that send you back at once, here, rather than cost a pip: what the section teaches
    send_back: frozenset = frozenset()
    chase: bool = False         # the test: a run's rules, against the clock

    def __post_init__(self):
        for name in ('need_prompts', 'hints'):
            if getattr(self, name) is None:
                object.__setattr__(self, name, {})


PIT_HINTS = {'short': ('jump', "FELL SHORT: JUMP RIGHT AT THE EDGE"),
             'over': ('jump', "TOO LATE: JUMP BEFORE THE EDGE")}
GATE_HINT = {'laser_gate': ('holdback', "ZAPPED: HOLD ON THE LIT STRIP UNTIL THE BEAM IS DOWN")}
SPIKE_HINTS = {'spikes': ('dash', "HIT: DASH JUST BEFORE THE SPIKES"),
               'spikes_tired': ('holdback', "NO DASH YET: HOLD BACK, IT RECHARGES TWICE AS FAST")}


COURSE = (
    Section('jump', "RUN AND JUMP", 2500,
            ((0, None, "YOU RUN ON YOUR OWN"), (1000, 'jump', "AND THE GAP"), (1600, None, None)),
            (('jump', 3),),
            (('wall', 650), ('gap', 1250, 110), ('wall', 1850), ('gap', 2100, 110)),
            cues=(Cue(560, 'jump', "JUMP"),),
            hints=PIT_HINTS),
    Section('double_jump', "DOUBLE JUMP", 2500,
            ((0, 'jump', "TOO HIGH FOR ONE JUMP"), (950, 'jump', "JUMP, THEN AGAIN IN THE AIR"),
             (1650, None, None)),
            (('double_jump', 3),),
            (('block', 650, 160, 180), ('block', 1300, 160, 180), ('gap', 2000, 230)),
            cues=(Cue(420, 'jump', "AGAIN, IN MID-AIR", when='apex'),),
            hints=PIT_HINTS),
    Section('holdback', "HOLD BACK", 2600,
            ((0, None, "A LASER GATE: TOO TALL TO JUMP"), (1250, 'holdback', "AGAIN: HOLD ON THE STRIP")),
            (('gate', 2),),
            (('laser', 1000), ('laser', 2150)),
            cues=(Cue(RUNWAY, 'holdback', "HOLD ON THE LIT STRIP: THE GATE POWERS DOWN", when='strip'),),
            hints=GATE_HINT, send_back=frozenset({'laser_gate'})),
    Section('dash', "DASH", 3700,
            ((0, None, "SPIKES AHEAD"), (950, None, "THE DASH IS RECHARGING: SEE ITS BAR"),
             (2150, None, None)),
            (('dash', 3),),
            (('spikes', 650, 3), ('spikes', 1700, 3), ('laser', 2950), ('spikes', 3150, 3)),
            cues=(Cue(600, 'dash', "DASH THROUGH: NOTHING CAN HURT YOU"),
                  Cue(1050, 'holdback', "HOLD BACK: IT RECHARGES TWICE AS FAST")),
            hints={**SPIKE_HINTS, **GATE_HINT}, send_back=frozenset({'spikes', 'laser_gate'})),
    Section('breakthrough', "BREAKTHROUGH", 2600,
            ((0, None, "A BULKHEAD BLOCKS THE STREET"), (1300, 'jump', "NOT BACK YET: CLIMB IT, THE COINS ARE ON TOP")),
            (('breakthrough', 1),),
            (('bulkhead', 700), ('bulkhead', 1750)),
            cues=(Cue(610, 'breakthrough', "SMASH THROUGH IT"),)),
    Section('threats', "THREATS", 3000,
            ((0, None, "THE CYBER GUN FIRES FROM AHEAD"), (1300, None, "BOMBS: EASE OFF AND THEY MISS")),
            (('dodge_shot', 2), ('dodge_bomb', 1)),
            threats=frozenset({'gun', 'heli'}), need_prompts={'dodge_bomb': 1},
            cues=(Cue(RUNWAY, 'jump', "JUMP THE SHOT", when='shot'),
                  Cue(RUNWAY, 'holdback', "HOLD BACK: IT LANDS AHEAD OF YOU", when='bomb'))),
    Section('phantom', "THE PHANTOM", 3600,
            ((0, 'shoot', "THE PHANTOM HUNTS YOU: SHOOT IT"), (1300, None, "IT WINDS UP BEFORE IT STRIKES"),
             (2300, None, "A TRAP JAMS IT")),
            (('stun', 1), ('perfect', 1), ('jam', 1)),
            (('tell', 1500, 'rage'),),
            threats=frozenset({'phantom'}), need_prompts={'perfect': 1, 'jam': 2},
            cues=(Cue(RUNWAY, 'shoot', "SHOOT IT: IT STUNS", when='phantom'),
                  Cue(1500, 'dash', "NOW: DASH AS IT WINDS UP, IT STAGGERS", when='tell'),
                  Cue(2300, 'trap', "HOLD {hold}, THEN {throw}: A TRAP DROPS IN ITS PATH", when='phantom'))),
    # The test: everything above, at a run's pace with the Phantom behind you, and the clock running
    Section('chase', "THE CHASE", 9000,
            ((0, None, "EVERYTHING YOU LEARNED: REACH THE END"),),
            (),
            (('coins', 500, 6, 50, 25), ('wall', 900), ('gap', 1350, 120), ('spikes', 1900, 3),
             ('block', 2600, 160, 180), ('coins', 2700, 5, 40, 230), ('laser', 3600), ('gap', 4150, 200),
             ('bulkhead', 4800), ('powerup', 5450, 'shield'), ('coins', 5700, 8, 50, 25), ('spikes', 6000, 3), ('wall', 6600),
             ('laser', 7600), ('spikes', 7800, 3), ('gap', 8350, 120)),
            threats=frozenset({'phantom'}), hints={**PIT_HINTS, **SPIKE_HINTS, **GATE_HINT}, chase=True),
)


def cue_until(i, cue):
    """Where *cue* in section *i* stops waiting for its moment.  One at the street ('here',
    'apex') is for the obstacle in front of it: reach that without the moment coming -- done
    unasked, over it already -- and it is passed by.  The others wait as long as the section lasts."""
    s = COURSE[i]
    if cue.when not in ('here', 'apex'):
        return s.length
    return min((off for kind, off, *_ in s.pieces if kind in OBSTACLE_KINDS and off > cue.at), default=s.length)


def section_start(i):
    """Course x where section *i* begins."""
    return sum(s.length for s in COURSE[:i])


def course_end():
    return section_start(len(COURSE))


def section_index_at(x):
    """The section the course x is in; len(COURSE) past the end."""
    edge = 0
    for i, s in enumerate(COURSE):
        edge += s.length
        if x < edge:
            return i
    return len(COURSE)


def checkpoints(i, laser_lead=0):
    """Offsets in section *i* to be put back at: its start, then CHECKPOINT_BACK_PX before each
    obstacle, and for a laser gate before its strip too (*laser_lead*, how far the strip reaches
    in front of the beam: the game's to say).  Never between a strip and its beam: put back
    there, you run into a live one."""
    marks, lasers = {RESPAWN_AT}, []
    for kind, off, *_ in COURSE[i].pieces:
        if kind in OBSTACLE_KINDS:
            mark = max(RESPAWN_AT, off - CHECKPOINT_BACK_PX - (laser_lead if kind == 'laser' else 0))
            marks.add(mark)
            if kind == 'laser':
                lasers.append((off, mark))
    for beam, before in lasers:
        marks = {before if before < m < beam + 40 else m for m in marks}
    return sorted(marks)


def checkpoint(i, at, laser_lead=0):
    """The checkpoint in section *i* to be put back at after failing *at* px into it."""
    return max(c for c in checkpoints(i, laser_lead) if c <= max(at, RESPAWN_AT))
