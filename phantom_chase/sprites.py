"""The runner's and the Phantom's frames, by what they are doing.

The figures themselves, and their colours, are phantom_chase/figures.py.  This is what the rest of
the game asks: the frame for a pose, at a size, with the feet at a known place on it -- in the look
the player has picked (wear), or in one a caller names.
"""

from phantom_chase import figures

wearing = {'runner': 'hair', 'colour': 'default', 'phantom': 'default'}


def wear(runner=None, colour=None, phantom=None):
    """The look everything is drawn in from now on.  A name the game does not know is the default."""
    if runner is not None:
        wearing['runner'] = runner if runner in figures.RUNNERS else 'hair'
    if colour is not None:
        wearing['colour'] = colour if colour in figures.RUNNER_COLOURS else 'default'
    if phantom is not None:
        wearing['phantom'] = phantom if phantom in figures.PHANTOM_COLOURS else 'default'


# ---- the Phantom -----------------------------------------------------------------------------------

PHANTOM_FRAMES = 16                 # one stride
PHANTOM_FPS = 26                    # ...played at this rate where it is only shown, not running a street
PHANTOM_CYCLE_PX = 164              # the street it covers in one: its feet hold the road
PHANTOM_CROUCH_STEPS = 7            # 0 = standing, last = fully wound up
SPRITE_W = 158
ANCHOR_X, ANCHOR_Y = 102, 110       # where the feet sit on the sprite
EYE_GLOW = {'default': (255, 90, 235), 'wraith': (150, 215, 255), 'corrupted': (255, 96, 60), 'overclocked': (60, 235, 250)}


def crouch_step(tell):
    """The frame of its wind-up for a fraction 0..1 of it."""
    return max(0, min(PHANTOM_CROUCH_STEPS - 1, round(tell * (PHANTOM_CROUCH_STEPS - 1))))


def phantom_frame(move='run', frame=0, state=None, ghost=0, flip=False, size=1.0, colour=None, tint=None):
    """One frame of the Phantom.  Shared: never draw on the returned surface.

    state: a look over its colour (figures.STATES), 'veil' for its stealthed form.
    ghost: 0 solid, else its alpha.  flip: facing left, for when it comes from ahead.
    """
    n = figures.count('phantom', move)
    return figures.frame('phantom', colour or wearing['phantom'], move, int(frame) % n, state, tint, ghost, flip, size)


def phantom_eye(move='run', frame=0, size=1.0, flip=False):
    """Where its eye burns, from its feet."""
    x, y = figures.eye('phantom', move, int(frame) % figures.count('phantom', move)) or (24, -50)
    return (-x if flip else x) * size, y * size


def phantom_top(move='run', frame=0):
    """How high the top of its hood stands over its feet."""
    return -phantom_eye(move, frame)[1] + 16


def eye_glow(colour=None):
    return EYE_GLOW[colour or wearing['phantom']]


# ---- the runner ------------------------------------------------------------------------------------

RUNNER_FRAMES = 16                  # one stride: two steps
RUNNER_CYCLE_PX = 132               # the street covered in one, so the feet hold the road
RUNNER_STRIDE_PX = RUNNER_CYCLE_PX / RUNNER_FRAMES
RUNNER_FPS = 34                     # frames a second where it is only shown
RUNNER_W, RUNNER_H = 130, 100
RUNNER_AX, RUNNER_AY = 86, 88       # where the road is
RISE_VY, FALL_VY = -13.0, 13.0      # the speeds up and down at which the air frames reach their ends
_STILLS = {'jump': ('air', 0.3), 'fall': ('air', 0.8)}     # a pose asked for by name, with no speed to go by


def runner_frame(pose, frame=0, ghost=0, out=None, tint=None, look=None):
    """The runner in a pose or a move.  Shared: do not draw on it.

    frame: for a pose that goes round, frames of the 16-frame stride; for one that ends, its own.
    ghost: 0 solid, else its alpha.  out: a size other than the run's, in the game's pixels.
    tint: ((r, g, b), how far) on its scarf and the light round its edge.  look: (runner, colour).
    """
    runner, colour = look or (wearing['runner'], wearing['colour'])
    who = figures.sheet_name(runner, colour)
    if pose in _STILLS:
        pose, k = _STILLS[pose]
        i = figures.through(who, pose, k)
    else:
        _, n, loops = figures.sheet(who).moves[pose]
        i = int(frame * n / RUNNER_FRAMES) % n if loops else max(0, min(n - 1, int(frame)))
    return figures.frame(who, colour, pose, i, None, tint, ghost, False, out[0] / RUNNER_W if out else 1.0)


def runner_eye(pose, frame=0):
    """Where the hooded runner's eye glows, from the feet; None for a face."""
    who = figures.sheet_name(wearing['runner'], wearing['colour'])
    if who != 'hood' or pose in _STILLS:
        return None
    _, n, loops = figures.sheet(who).moves[pose]
    return figures.eye(who, pose, int(frame * n / RUNNER_FRAMES) % n if loops else max(0, min(n - 1, int(frame))))


def runner_move(p, t):
    """(move, frame) for what the runner *p* is doing now, *t* seconds on a clock."""
    who = figures.sheet_name(wearing['runner'], wearing['colour'])
    way = ('b' if p.aim < 0 else 'f') if p.aiming > 0 else ''

    def through(move, k):
        return move, figures.through(who, move, k)
    if p.dash_timer > 0:
        return 'dash', int(p.hover_phase * 1.6) % RUNNER_FRAMES
    if p.recoil > 0:
        return through('hurt', 1 - p.recoil / RECOIL_FRAMES)
    if not p.on_ground:
        if p.jet > 0.25:
            return 'hover', int(t * 16) % RUNNER_FRAMES
        if p.somersault > 0 and not way:
            return through('flip', 1 - p.somersault / SOMERSAULT_FRAMES)
        return through('air' + way, (p.vy - RISE_VY) / (FALL_VY - RISE_VY))
    if p.land_squash > 0 and not way:
        return through('land', 1 - p.land_squash / LAND_FRAMES)
    if abs(p.vx) < 0.4:
        return 'idle', int(t * 9) % RUNNER_FRAMES
    return ('aim' + way if way else 'run'), int(p.hover_phase) % RUNNER_FRAMES


SOMERSAULT_FRAMES = 24              # a double jump's turn in the air
RECOIL_FRAMES = 16                  # knocked back by a hit
AIM_FRAMES = 20                     # the arm held out after a shot
LAND_FRAMES = 8                     # Player.land_squash
LAND_INTO = 9.6                     # the frame of the stride a landing runs on into


def clear_caches():
    """Throw away the frames built at the old render scale."""
    figures.clear_caches()
