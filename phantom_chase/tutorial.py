"""The tutorial's course, as data: eleven sections, what each asks of you, and what it puts in your way.

Why it exists: moves unlock by
distance, so the first dash a player ever takes has the Phantom behind it.  This
is the place to practise instead -- hand-built, the same for everyone, safe.

Each section is a stretch of street with a gate at its end.  The gate opens
once you have done what the section *needs* (jumped twice, dashed twice...);
reach it without having done that and you are sent back to try again.  The
simulation side is ``TutorialWorld`` and ``TutorialSim`` in phantoms_assasin;
this module is only the course, with no pygame in it.

Pieces are placed by their offset from the section's start:
    ('wall', off)                       a standard barrier
    ('block', off, w, h)                a wall standing on the ground, w wide and h tall
    ('bulkhead', off)                   a bulkhead: four steps and a ledge, Breakthrough smashes it
    ('gap', off, w)                     a hole in the ground
    ('spikes', off, n)                  n spikes side by side
    ('vent', off)                       an updraft, lifting to a ledge
    ('pad', off)                        a launch pad
    ('coins', off, n, step, height)     a line of coins, height above the ground
    ('powerup', off, kind)
    ('ledge', off, height, w)           a platform, height above the ground
    ('tell', off, ability)              the Phantom winds up an ability here
    ('ambush', off)                     ...and comes at you from ahead here
"""

from dataclasses import dataclass

from phantom_chase.tuning import COMBO_TIERS

RUNWAY = 400                # clear street at every section start: room to read the prompt

NEED_KINDS = frozenset({'jump', 'holdback', 'double_jump', 'dash', 'aero_dash', 'breakthrough', 'vent',
                        'pad', 'combo', 'shield', 'speed', 'magnet', 'heal', 'dodge_shot', 'dodge_bomb',
                        'stun'})
PIECE_KINDS = frozenset({'wall', 'block', 'bulkhead', 'gap', 'spikes', 'vent', 'pad', 'coins', 'powerup',
                         'ledge', 'tell', 'ambush'})

# Once a section's needs are met its gate opens, and the prompt says so: it used to
# go on asking for what had been done, all the way to the next section.
DONE_WORDS = "GATE OPEN: KEEP RUNNING"
DONE_AFTER_PX = 400         # ...once past the last prompt by this much: what it is about comes first

# The same for everyone, whatever the save holds: every move, Aero Dash included
# (Phase Dash level 2), the default pips, no skin trait.  The player's own loadout
# would break sections for some -- Aero Dash is bought, and Ironclad has no double jump.
LOADOUT = {'shoot': 2, 'dash': 3, 'double_jump': 1}


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    length: int                 # px of street, gate included
    prompts: tuple              # ((offset, action or None, words), ...), the first at 0
    needs: tuple = ()           # ((need, count), ...) before the gate opens
    pieces: tuple = ()
    threats: frozenset = frozenset()
    need_prompts: dict = None       # need -> index of the prompt that teaches it, when not the first
    # After a fall: 'short' -> (action, words) for one into the first pit ahead of where you last
    # stood, 'over' for one past it.  Shown until you are back where you fell.
    fall_prompts: dict = None

    def __post_init__(self):
        for name in ('need_prompts', 'fall_prompts'):
            if getattr(self, name) is None:
                object.__setattr__(self, name, {})


COURSE = (
    Section('jump', "RUN AND JUMP", 1700,
            ((0, 'jump', "JUMP THE WALL"), (850, 'jump', "AND THE GAP")),
            (('jump', 2),),
            (('wall', 600), ('gap', 1150, 90))),
    # A short landing between two pits.  Held back to the street's pace, a jump lands on the
    # 85 px of ground between them from every take-off over 105 px (31 frames), from 70 px
    # before the first pit's edge through the last coyote frame past it: at 70 px a jump in the
    # coyote frames, doing just what is asked, overshot.  At full speed the same jump comes
    # down in the second pit from anywhere within 28 px of the edge, coyote frames and all; it
    # makes the landing only when taken 5 to 25 frames early, and the gate still wants the hold.
    # The second prompt keeps GATE OPEN off the screen until you are past the landing.
    Section('holdback', "HOLDBACK", 1500,
            ((0, 'holdback', "HOLD TO EASE OFF: AT FULL SPEED YOU OVERSHOOT THE LANDING"),
             (750, 'jump', "STILL HOLDING BACK, JUMP ONTO IT")),
            (('holdback', 1),),
            (('gap', 900, 70), ('gap', 1055, 95)),
            fall_prompts={'short': ('jump', "FELL SHORT: JUMP RIGHT AT THE EDGE"),
                          'over': ('holdback', "OVERSHOT IT: HOLD BEFORE YOU JUMP, AND KEEP HOLDING")}),
    Section('double_jump', "DOUBLE JUMP", 1800,
            ((0, 'jump', "AGAIN IN MID-AIR: TOO HIGH FOR ONE"),),
            (('double_jump', 2),),
            (('block', 600, 160, 180), ('block', 1250, 160, 180))),
    # Each dash it asks for comes fresh to a runner at full speed: 1000 px apart, the
    # second spikes came 45 frames after the dash was ready, a tired one, and the fatigue
    # carried on until AERO DASH's second gap had no dash to give.
    Section('dash', "DASH", 2300,
            ((0, 'dash', "DASH THROUGH: YOU CAN'T BE HURT"),),
            (('dash', 2),),
            (('spikes', 650, 3), ('spikes', 1800, 3))),
    Section('aero_dash', "AERO DASH", 2300,
            ((0, 'dash', "DASH IN MID-AIR TO CROSS: A SHOP UPGRADE"),),
            (('aero_dash', 2),),
            (('gap', 650, 240), ('gap', 1800, 240))),
    Section('breakthrough', "BREAKTHROUGH", 2600,
            ((0, 'breakthrough', "SMASH THROUGH THE BULKHEAD"),
             (1300, 'jump', "OR CLIMB ONE: THE COINS ARE ON TOP")),
            (('breakthrough', 1),),
            (('bulkhead', 650), ('bulkhead', 1750))),
    Section('lift', "VENTS AND PADS", 2100,
            ((0, 'jump', "HOLD TO RIDE THE VENT UP"), (1000, None, "RUN ONTO THE PAD")),
            (('vent', 1), ('pad', 1)),
            (('vent', 550), ('ledge', 780, 260, 260), ('pad', 1400)),
            need_prompts={'pad': 1}),
    Section('combo', "COINS AND THE COMBO", 2300,
            ((0, None, f"{COMBO_TIERS[0]} IN A ROW DOUBLES EVERY COIN: A HIT ENDS IT"),),
            (('combo', 10),),
            (('coins', 500, 12, 60, 25), ('coins', 1400, 12, 60, 25))),
    Section('powerups', "POWER-UPS", 1900,
            ((0, None, "SHIELD, SPEED, MAGNET, HEAL: TAKE THEM ALL"),),
            (('shield', 1), ('speed', 1), ('magnet', 1), ('heal', 1)),
            (('powerup', 550, 'shield'), ('powerup', 850, 'speed'),
             ('powerup', 1150, 'magnet'), ('powerup', 1450, 'heal'))),
    # It asked for nothing, so a player flat out was through in five seconds -- often
    # before a shot or a bomb had come down near them.  Now you get by two of each.
    Section('threats', "THREATS", 3000,
            ((0, 'jump', "SHOTS FROM THE RIGHT: JUMP OR DASH THEM"), (1200, None, "BOMBS: GET OUT OF THE RING")),
            (('dodge_shot', 2), ('dodge_bomb', 1)),
            threats=frozenset({'gun', 'heli'}), need_prompts={'dodge_bomb': 1}),
    # A player running flat out from its start was soon 20 m clear of it: the shot
    # and the dash were then taught at something off the screen.  It is kept where you
    # can see it now (TutorialSim.PHANTOM_LEASH_PX), and you turn and fight it.
    Section('phantom', "THE PHANTOM", 3200,
            ((0, 'shoot', "IT'S RIGHT BEHIND YOU: SHOOT IT, IT STUNS"),
             (1300, 'dash', "WHEN IT LUNGES, DASH: IT STAGGERS"),
             (2300, 'jump', "FROM AHEAD: JUMP IT, DASH THROUGH OR SHOOT")),
            (('stun', 1),),
            (('tell', 1500, 'rage'), ('ambush', 2400)),
            threats=frozenset({'phantom'})),
)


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
