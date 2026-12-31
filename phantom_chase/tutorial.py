"""The tutorial's course, as data: nine sections, what each teaches, and what it puts in your way.

A new player owns every move from the first run (STARTER_LOADOUT), and most of them cannot be
guessed from the screen: which key, that slowing down switches a laser off, that a dash timed to
the Phantom's wind-up staggers it.  This is where they are learned, the same for everyone and safe.
(docs/superpowers/specs/2026-10-25-tutorial-rework-design.md says why it is built as it is.)

Each section teaches in three beats, as a Nintendo stage does: a move is *introduced* where the
world stops for it, *practised* with its button shown small, then *twisted* -- met again alongside
something learned before.  The last section, THE CHASE, is the test: all of it, against the clock,
with the Phantom behind you.

The world stops through a **cue**: reach it and the street holds, film bars come in, the button is
shown with a verb and a few words, a ghost of the droid does the move over and over
(droid_lesson.py), and nothing moves until that button is pressed (held, for slowing down).  Then
it goes on with the button in, so a first jump is never mistimed.  A hold has a meter: keep holding
until it says LET GO.  A fall or a lost last pip puts you back at the **checkpoint** just before
the obstacle you failed, and two or three words over your head say what went wrong.  A section ends
just after its last obstacle is behind you with everything it teaches done, and the run goes on into
the next one; reach its end without that and you go back to the beat you missed.

The simulation side is ``TutorialWorld`` and ``TutorialSim`` in phantoms_assasin; this module is
only the course, with no pygame in it.

Pieces are placed by their offset from the section's start:
    ('wall', off)                       a standard barrier
    ('block', off, w, h)                a wall standing on the ground, w wide and h tall
    ('bulkhead', off)                   a bulkhead: four steps and a ledge, Breakthrough smashes it
    ('gap', off, w)                     a hole in the ground
    ('spikes', off, n)                  n spikes side by side
    ('laser', off)                      a laser gate: its beam at off, its strip of arrows before it
    ('pad', off)                        a launch pad
    ('coins', off, n, step, height)     a line of coins, height above the ground
    ('powerup', off, kind)
    ('tell', off, ability)              from here the Phantom winds up an ability, close behind you,
                                        once a perfect dash can meet it (and again if it is missed)
"""

from dataclasses import dataclass

from phantom_chase.tuning import SHOP_FIRST_PRICE, STARTER_LOADOUT

RUNWAY = 400                # clear street at every section start: room to read the prompt
RESPAWN_AT = 100            # how far into its runway a section starts you

NEED_KINDS = frozenset({'jump', 'double_jump', 'gate', 'dash', 'breakthrough', 'climb',
                        'dodge_shot', 'dodge_bomb', 'stun', 'perfect', 'jam', 'aim'})
PIECE_KINDS = frozenset({'wall', 'block', 'bulkhead', 'gap', 'spikes', 'laser', 'pad', 'coins', 'powerup',
                         'tell'})
OBSTACLE_KINDS = frozenset({'wall', 'block', 'bulkhead', 'gap', 'spikes', 'laser'})   # each has a checkpoint

# What the world can wait for, and what a cue's moment is:
#   'here'     the runner has reached the cue's offset
#   'apex'     ...and is in the air at the top of a jump, the second jump still to come
#   'strip'    ...and is on a laser gate's strip of arrows, where slowing down switches it off
#   'phantom'  ...and the Phantom is close behind, not stunned, with the move ready to use on it
#   'tell'     ...and the Phantom is winding up close enough for a perfect dash
#   'shot'     ...and a Cyber Gun shot is close in front, at the height a jump clears
#   'bomb'     ...and a bomb has just dropped, aimed where you will be, at full speed
#   'mark'     ...and the trap lesson's mark is in range ahead, the trap ready to aim at it
#   'held'     ...and the runner is holding on a laser's strip, the dash ready (and, as 'here', not
#              past what it is for)
#   'close'    ...and the Phantom is right behind, about to catch you, the blaster ready
CUE_ACTIONS = frozenset({'jump', 'holdback', 'dash', 'breakthrough', 'shoot', 'trap'})
CUE_MOMENTS = frozenset({'here', 'apex', 'strip', 'phantom', 'tell', 'shot', 'bomb', 'mark', 'held', 'close'})

# When a prompt with a condition is said (the fifth item of a prompt), as well as from its offset:
#   'strip'            a laser still on is just ahead, or its strip is under you
#   'dash_recharging'  the dash is recharging
#   'dash_ready'       the dash is ready
#   'blaster_ready'    the blaster is ready
#   'on_strip'         the runner is on a laser's strip, on or off
PROMPT_WHENS = frozenset({'strip', 'dash_recharging', 'dash_ready', 'blaster_ready', 'on_strip'})

# A checkpoint stands this far before each obstacle, and a laser gate's this far before its strip:
# far enough to see it coming and to reach full speed again.
CHECKPOINT_BACK_PX = 320
# A section is over this far past its last obstacle, once everything it teaches is done: about
# half a second, long enough to read what was just said over the runner
CLEAR_AFTER_PX = 150

# The same for everyone, whatever the save holds: what a new player owns, every move at its
# starter level and the dash at its real recharge.  A bought move is taught by the shop's preview.
LOADOUT = dict(STARTER_LOADOUT)

# Finishing it the first time pays for the first thing the shop sells: a player who starts with
# progress made finishes more (the endowed-progress effect).  Once per save.
FIRST_FINISH_COINS = SHOP_FIRST_PRICE

# THE CHASE's par times, seconds: under each, that medal.  A pip lost costs CHASE_HIT_PENALTY_S on
# the clock, so a medal is earned by how cleanly it is run as well as how fast.  Set from a clean
# run that does what the tutorial teaches, which has to earn gold, and one that never holds back,
# which must not (tests/test_tutorial.py plays both).
CHASE_PAR = (('GOLD', 17.0), ('SILVER', 20.5), ('BRONZE', 25.0))
CHASE_HIT_PENALTY_S = 3.0
# In THE CHASE the Phantom is let no further back than its leash, which starts at CHASE_LEASH_PX
# and closes in by CHASE_CLOSE_PX_S a second: left alone, it catches you, a pip and its seconds.
# Each stun, jam or perfect dash pushes it back CHASE_PUSH_PX, and each pip lost to anything else
# lets it CHASE_HIT_CLOSE_PX nearer; a catch throws it back to CHASE_CAUGHT_LEASH_PX, as a run's
# does.  Never past CHASE_LEASH_MAX_PX: further back it would be off the screen.  A push also
# throws it back CHASE_KNOCK_PX on the spot, so it is seen to land.
CHASE_LEASH_PX = 220
CHASE_LEASH_MIN_PX = 0
CHASE_LEASH_MAX_PX = 280
CHASE_CLOSE_PX_S = 22.0
CHASE_PUSH_PX = 90
CHASE_KNOCK_PX = 40
CHASE_HIT_CLOSE_PX = 50
CHASE_CAUGHT_LEASH_PX = 130

# Said over the runner as each thing a section asks for is done
# (a laser's is the hold's own LET GO; a perfect dash has its own PERFECT DASH!)
SUCCESS_WORDS = {'jump': "NICE", 'double_jump': "DOUBLE JUMP!", 'gate': None, 'dash': "STRAIGHT THROUGH",
                 'breakthrough': "SMASHED!", 'climb': "OVER THE TOP", 'dodge_shot': "DODGED",
                 'dodge_bomb': "IT MISSED", 'stun': "STUNNED!", 'perfect': None, 'jam': "JAMMED!",
                 'aim': "ON THE MARK!"}
# What each need is called when a section's end was reached without it
NEED_NAMES = {'jump': "JUMP", 'double_jump': "JUMP TWICE", 'gate': "HOLD", 'dash': "DASH", 'breakthrough': "SMASH",
              'climb': "CLIMB", 'dodge_shot': "JUMP THE SHOT", 'dodge_bomb': "HOLD FOR THE BOMB", 'stun': "SHOOT IT",
              'perfect': "DASH AS IT WINDS UP", 'jam': "TRAP IT", 'aim': "HIT THE MARK"}

def medal(seconds):
    """The medal THE CHASE run in *seconds* earns, or None."""
    return next((name for name, par in CHASE_PAR if seconds <= par), None)


@dataclass(frozen=True)
class Cue:
    at: int                     # offset from the section's start where it can fire
    action: str                 # what the world stops for (CUE_ACTIONS); its button is shown
    verb: str                   # what to do with it, beside the button...
    does: str                   # ...and what that does, in five words or so
    when: str = 'here'          # CUE_MOMENTS
    told: str = ''              # what is happening, on the top bar, when that has to be known first


# The lessons run a little slower than a run, from LESSON_PACE_FIRST of its pace in the first, up a
# step a section, to the real pace in THE CHASE.  It was 0.6 while the words had to be read on the
# move; now the street stops for them, and at 0.6 it did not feel like a run.
LESSON_PACE_FIRST = 0.8


def pace(i):
    """Section *i*'s pace, as a share of a run's."""
    last = len(COURSE) - 1
    return 1.0 if COURSE[i].chase else LESSON_PACE_FIRST + (1 - LESSON_PACE_FIRST) * i / last


def across(i, px):
    """A width across the street in section *i* -- a gap's, a block's -- shrunk by its pace: a
    jump takes as long at any pace, so goes less far, and a 230 px gap at 65% could not be cleared."""
    return round(px * pace(i))


def spikes_in(i, n):
    """How many of a row of *n* spikes section *i* lays: fewer as a slower dash goes less far."""
    return max(1, round(n * pace(i)))


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    length: int                 # px of street
    # The practice's nudges, a button and a word over the runner, between the stops:
    # ((offset, action or None, words or None[, need[, when]]), ...): each is shown from its offset
    # to the next one's, one with a need goes quiet once that need is done, and one with a
    # condition (PROMPT_WHENS) is shown only while it holds -- the latest that applies
    prompts: tuple = ()
    needs: tuple = ()           # ((need, count), ...) before the section is over
    pieces: tuple = ()
    threats: frozenset = frozenset()
    threat_from: dict = None    # threat -> offset it comes in at, when not the section's start
    cues: tuple = ()
    # need -> offset to go back to when the section's end is reached without it: the beat
    # that teaches it (the section's start when not named)
    need_at: dict = None
    # After being sent back: what went wrong -> (action, words), shown until you are back where it
    # happened.  'short', 'over' and 'nojump' for a pit (into the first one ahead of where you
    # last stood, past it, or run into without a jump), the hurt that sent you back --
    # 'laser_gate', 'spikes', 'spikes_tired' (spikes met with the dash still recharging) -- or
    # 'missed', the end reached without a need.
    hints: dict = None
    # Hurts that send you back at once, here, rather than cost a pip: what the section teaches
    send_back: frozenset = frozenset()
    trap: bool = False          # the trap is in hand: until it is taught, holding back is only that
    chase: bool = False         # the test: a run's rules, against the clock

    def __post_init__(self):
        for name in ('threat_from', 'need_at', 'hints'):
            if getattr(self, name) is None:
                object.__setattr__(self, name, {})


PIT_HINTS = {'short': ('jump', "TOO EARLY: JUMP AT THE EDGE"),
             'over': ('jump', "TOO LATE: JUMP SOONER"),
             'nojump': ('jump', "JUMP")}
GATE_HINT = {'laser_gate': ('holdback', "HOLD LONGER")}
SPIKE_HINTS = {'spikes': ('dash', "DASH JUST BEFORE THEM"),
               'spikes_tired': ('holdback', "HOLD: YOUR DASH IS NOT BACK YET")}


# Spaced so a checkpoint never lands in a pit, on a wall or between a laser's strip and its beam
# (tests/test_tutorial.py checks each), and no closer: about a second between one thing and the next.
COURSE = (
    Section('jump', "JUMP", 2120,
            ((820, 'jump', "JUMP"), (1150, None, None)),
            (('jump', 3),),
            (('wall', 600), ('gap', 1000, 110), ('wall', 1480), ('gap', 1850, 110)),
            cues=(Cue(510, 'jump', "JUMP", "HOLD IT TO GO HIGHER"),),
            hints=PIT_HINTS),
    Section('double_jump', "DOUBLE JUMP", 1990,
            ((900, 'jump', "JUMP TWICE"), (1280, None, None)),
            (('double_jump', 3),),
            (('block', 600, 160, 180), ('block', 1100, 160, 180), ('gap', 1600, 230)),
            cues=(Cue(430, 'jump', "JUMP", "TWICE, FOR A TALL ONE"),
                  Cue(RUNWAY, 'jump', "JUMP AGAIN", "IN THE AIR", when='apex')),
            hints=PIT_HINTS),
    # Two lasers: the second to practise on, with the twist of a wall straight after it, to jump
    # while still slowed.  Its nudge is shown only near it: on the empty street before, it read as
    # an order to crawl.
    Section('holdback', "SLOW DOWN", 1700,
            ((500, 'holdback', "HOLD", 'gate', 'strip'),),
            (('gate', 2),),
            (('laser', 800), ('laser', 1550), ('wall', 1600)),
            cues=(Cue(RUNWAY, 'holdback', "HOLD", "SLOW DOWN, AND IT GOES OFF", when='strip', told="A LASER: TOO TALL TO JUMP"),),
            hints=GATE_HINT, send_back=frozenset({'laser_gate'})),
    # The second spikes come before the starter dash is back unless you slow down: the twist.
    Section('dash', "DASH", 1960,
            ((1300, 'dash', "DASH", 'dash', 'dash_ready'),),
            (('dash', 2),),
            (('spikes', 650, 3), ('spikes', 1700, 3)),
            cues=(Cue(600, 'dash', "DASH", "STRAIGHT THROUGH SPIKES"),
                  Cue(1050, 'holdback', "HOLD", "SLOW DOWN, AND IT IS BACK SOONER", told="YOUR DASH IS RECHARGING")),
            hints={**SPIKE_HINTS, **GATE_HINT}, send_back=frozenset({'spikes', 'laser_gate'})),
    Section('breakthrough', "BREAKTHROUGH", 2040,
            ((1150, 'jump', "CLIMB", 'climb'),),
            (('breakthrough', 1), ('climb', 1)),
            (('bulkhead', 650), ('bulkhead', 1450)),
            cues=(Cue(560, 'breakthrough', "SMASH", "STRAIGHT THROUGH IT"),),
            need_at={'climb': 1150}),
    # No street to wait for: it is over as soon as the shots and bombs are got by.  The bomber comes
    # once the gun is done with and gone: one of them at a time
    Section('threats', "THREATS", 4800, (),
            (('dodge_shot', 2), ('dodge_bomb', 2)),
            threats=frozenset({'gun', 'heli'}), threat_from={'heli': 900},
            cues=(Cue(RUNWAY, 'jump', "JUMP", "OVER ITS SHOT", when='shot', told="A GUN, AHEAD OF YOU"),
                  Cue(900, 'holdback', "HOLD", "SLOW DOWN: IT LANDS IN FRONT", when='bomb', told="A BOMBER: IT AIMS AHEAD OF YOU")),
            need_at={'dodge_bomb': 900}),
    # Shot, then a wind-up to dash on while the blaster is recharging, then the blaster again, then
    # a second wind-up once the dash is back -- holding back to refill it, the dash's own lesson.
    # A 'tell' piece is where a wind-up may come from: it comes once a perfect dash can meet it.
    Section('phantom', "THE PHANTOM", 3000,
            ((600, 'holdback', "HOLD", 'perfect', 'dash_recharging'),
             (600, None, "WAIT FOR IT TO WIND UP", 'perfect', 'dash_ready'),
             (600, 'shoot', "SHOOT", 'stun', 'blaster_ready')),
            (('stun', 2), ('perfect', 2)),
            (('tell', 500, 'rage'), ('tell', 700, 'rage')),
            threats=frozenset({'phantom'}),
            cues=(Cue(RUNWAY, 'shoot', "SHOOT", "A HIT STUNS IT", when='phantom', told="THE PHANTOM HUNTS YOU"),
                  Cue(500, 'dash', "DASH", "AND IT IS KNOCKED BACK", when='tell', told="IT WINDS UP TO STRIKE")),
            need_at={'stun': 600, 'perfect': 600}),
    # Dropped once where the world waits; then aimed, the world waiting with the arc drawn, onto a
    # mark ahead that the Phantom runs over after you; then the catch in holding with a trap in hand,
    # felt: spikes on a laser's strip, and the world waits as it switches off with LEFT still held
    Section('trap', "THE TRAP", 1890,
            ((1300, 'holdback', "HOLD", None, 'on_strip'),),
            (('jam', 2), ('aim', 1)),
            (('spikes', 1510, 3), ('laser', 1700)),
            threats=frozenset({'phantom'}), trap=True,
            cues=(Cue(RUNWAY, 'trap', "THROW", "A TRAP IN ITS PATH", when='phantom'),
                  Cue(500, 'trap', "THROW", "ONTO THE MARK", when='mark'),
                  Cue(1450, 'dash', "DASH", "STRAIGHT THROUGH SPIKES", when='held')),
            need_at={'aim': 500}, hints={**SPIKE_HINTS, **GATE_HINT}, send_back=frozenset({'laser_gate'})),
    # The test: everything above, at a run's pace with the Phantom closing in, and the clock running
    Section('chase', "THE CHASE", 5220, (), (),
            (('coins', 400, 4, 50, 25), ('wall', 600), ('gap', 950, 120),
             ('spikes', 1420, 3), ('tell', 1800, 'rage'), ('block', 2300, 160, 180), ('coins', 2400, 4, 40, 230),
             ('laser', 3000), ('gap', 3250, 200), ('bulkhead', 3800), ('tell', 4150, 'rage'), ('coins', 4200, 5, 50, 25),
             ('spikes', 4900, 3)),
            threats=frozenset({'phantom', 'gun', 'heli'}), threat_from={'gun': 1300, 'heli': 2800},
            cues=(Cue(RUNWAY, 'shoot', "SHOOT", "THROW IT BACK", when='close', told="IT HAS CAUGHT UP"),),
            hints={**PIT_HINTS, **SPIKE_HINTS, **GATE_HINT}, trap=True, chase=True),
)


def prompt_need(prompt):
    """The need a prompt goes quiet once done, or None."""
    return prompt[3] if len(prompt) > 3 else None


def prompt_when(prompt):
    """The condition a prompt is said under (PROMPT_WHENS), or None for always."""
    return prompt[4] if len(prompt) > 4 else None


_EXTENT = {'gap': lambda a: a[0], 'spikes': lambda a: 30 * a[0], 'block': lambda a: a[0],
           'bulkhead': lambda a: 4 * 70 + 160}


def last_obstacle_end(i):
    """Where section *i*'s last obstacle ends: past it, there is nothing left to do."""
    ends = [off + _EXTENT.get(kind, lambda a: 40)(args)
            for kind, off, *args in COURSE[i].pieces if kind in OBSTACLE_KINDS]
    return max(ends, default=RUNWAY)


def past_all_before(i, offset, at):
    """Is *at* past everything in section *i* that comes before *offset*?  Then the street to it is empty."""
    return all(at > off + _EXTENT.get(kind, lambda a: 40)(args)
               for kind, off, *args in COURSE[i].pieces if kind in OBSTACLE_KINDS and off < offset)


# The section a second jump in the air is taught in
DOUBLE_JUMP_AT = next(i for i, s in enumerate(COURSE) if any(c.when == 'apex' for c in s.cues))


def cue_until(i, cue):
    """Where *cue* in section *i* stops waiting for its moment.  One at the street ('here',
    'apex') is for the obstacle in front of it: reach that without the moment coming -- done
    unasked, over it already -- and it is passed by.  The others wait as long as the section lasts."""
    s = COURSE[i]
    if cue.when not in ('here', 'apex', 'held'):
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
    in front of the beam: the game's to say).  Never between a laser's own checkpoint and its
    beam: put back there, you run into a live one, or have no run-up to slow down for it."""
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
