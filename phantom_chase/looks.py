"""Who you are and what hunts you: the droid and the Phantom, or a figure worn in place of one (the LOCKER).

The droid and the Phantom are drawn as they always were, by the game and sprites.py, and so are their kin,
which are the same drawing in other proportions.  A figure (figures.py) is drawn by this module, only while it is worn, and only in play.
The menu, the intro and the shop keep the originals.  Looks only: the size to hit, the speeds and the
moves are the same in every one.
"""

import math

from phantom_chase import draw as gfx
from phantom_chase import figures
from phantom_chase.render import alpha_ellipse, soft_circle
from phantom_chase.tuning import JET_LOW, PHANTOM_BURST_SURGE, PHANTOM_DODGE_FRAMES, PHANTOM_GETUP_FRAMES, PHANTOM_LAND_FRAMES, PHANTOM_STREAK_SURGE

HIDDEN = ('hair', 'hood', 'drawn', 'shadow')     # not in the LOCKER (Aman, 1 January): none of them fits the game yet
DROID, PHANTOM = 'droid', 'phantom'         # the originals: what a save starts with
_COLOURS = {'default': ("", "Black, and a magenta that burns"), 'white_ops': ("WHITE OPS", "White over black"),
            'urban': ("URBAN", "Black and dark red"), 'forest': ("FOREST", "Olive, with the hood up"), 'neo': ("NEO", "Midnight blue and cyan"),
            'rebel': ("REBEL", "Black and bright red")}
# A look: its key -> (its name, what it looks like).  A figure's key is who it is and its colour.
RUNNERS = {DROID: ("THE DROID", "The one you know")}
for _who, _name in (('hair', "SHADOW RUNNER"), ('hood', "HOODED RUNNER")):
    for _colour, (_called, _desc) in _COLOURS.items():
        RUNNERS[f'{_who}:{_colour}'] = (f"{_name}: {_called}" if _called else _name, _desc)
for _colour, _called, _desc in (('teal', "", "The droid's own colours"), ('slate', "SLATE", "Steel blue and pink"), ('violet', "VIOLET", "Violet and cyan")):
    RUNNERS[f'drawn:{_colour}'] = (f"STREET RUNNER: {_called}" if _called else "STREET RUNNER", _desc)
PHANTOMS = {PHANTOM: ("THE PHANTOM", "The one you know"), 'default': ("SHADOW PHANTOM", "Black, and a cloak like a magenta fire"),
            'wraith': ("WRAITH", "Slate and ice"), 'corrupted': ("CORRUPTED", "Char and embers"), 'overclocked': ("OVERCLOCKED", "Torn by its own signal")}
# ...and the kin of the originals, which the originals' own drawing makes (sprites.DROIDS, sprites.PHANTOM_SHAPES):
# its hull and its light, or its body and its edge.  A state or a seat's colour goes over these as over the originals'.
RUNNERS |= {'bot:scout': ("SCOUT", "Slight, quick, and all eye"), 'bot:hauler': ("HAULER", "Built to carry, not to run"),
            'bot:twin': ("TWIN", "Two eyes, two aerials, one worry")}
PHANTOMS |= {'kin:reaper': ("REAPER", "Tall, pale-edged, in no hurry"), 'kin:horned': ("HORNED", "Broad, and crowned"),
             'kin:watcher': ("WATCHER", "One eye, and it is on you")}
PAINT = {'scout': ((120, 190, 255), (255, 190, 60)), 'hauler': ((120, 214, 120), (255, 196, 60)), 'twin': ((208, 176, 255), (120, 255, 200)),
         'reaper': ((46, 42, 62), (236, 224, 196)), 'horned': ((104, 40, 18), (255, 140, 40)), 'watcher': ((18, 66, 50), (110, 255, 150))}
wearing = {'runner': DROID, 'phantom': PHANTOM}


def offered(looks):
    """Of RUNNERS or PHANTOMS, what the LOCKER has: {key: (name, what it looks like)}."""
    return {key: of for key, of in looks.items() if (key.split(':')[0] if ':' in key or key in (DROID, PHANTOM) else 'shadow') not in HIDDEN}


def wear(runner=DROID, phantom=PHANTOM):
    """The looks a run is drawn in from now on.  One the game does not know, or has hidden, is the original."""
    wearing['runner'] = runner if runner in offered(RUNNERS) else DROID
    wearing['phantom'] = phantom if phantom in offered(PHANTOMS) else PHANTOM


def runner():
    """The figure the runner is worn as, as (who, colour); None for the droid."""
    who, _, colour = wearing['runner'].partition(':')
    return None if who in (DROID, 'bot') else (who, colour)


def droid():
    """Which of the droid's kin is worn (sprites.DROIDS); None for the droid itself."""
    who, _, kin = wearing['runner'].partition(':')
    return kin if who == 'bot' else None


def shade():
    """Which of the Phantom's kin is worn (sprites.PHANTOM_SHAPES); None for the Phantom itself."""
    who, _, kin = wearing['phantom'].partition(':')
    return kin if who == 'kin' else None


def phantom():
    """The colour the Phantom's figure is worn in; None for the Phantom itself."""
    return None if wearing['phantom'] == PHANTOM or shade() else wearing['phantom']


# ---- the runner's figure ---------------------------------------------------------------------------
RUNNER_FRAMES = 16                  # one stride: two steps
RUNNER_CYCLE_PX = 132               # the street covered in one, so the feet hold the road
RUNNER_MAX_FRAMES = 0.95            # the stride never runs faster than this many of its frames a tick: it would strobe
RUNNER_FPS = 34                     # frames a second where it is only shown
RUNNER_W, RUNNER_H = 130, 100
RUNNER_AX, RUNNER_AY = 86, 88       # where the road is
RISE_VY, FALL_VY = -13.0, 13.0      # the speeds up and down at which the air frames reach their ends
SOMERSAULT_FRAMES = 24              # a double jump's turn in the air
RECOIL_FRAMES = 16                  # knocked back by a hit
AIM_FRAMES = 20                     # the arm held out after a shot
LAND_FRAMES = 8                     # Player.land_squash
LAND_INTO = 9.6                     # the frame of the stride a landing runs on into
WHITE, YELLOW, SHIELD = (255, 255, 255), (255, 255, 0), (110, 200, 255)
# What the runner's dash, eye and jets are lit in, by its colour
GLOW = {'default': (255, 70, 240), 'white_ops': (225, 230, 255), 'urban': (225, 60, 80), 'forest': (205, 195, 80), 'neo': (40, 220, 255), 'rebel': (255, 50, 60),
        'teal': (255, 46, 170), 'slate': (255, 46, 170), 'violet': (0, 232, 255)}


def stride(went):
    """Frames of the stride for *went* px of street in a tick."""
    per = RUNNER_CYCLE_PX / RUNNER_FRAMES
    full = 0.64                             # at the street's first full speed: one for one up to here, then easing to the most
    k = went / per
    return k if k <= full else full + (RUNNER_MAX_FRAMES - full) * (1 - math.exp(-(k - full) / (RUNNER_MAX_FRAMES - full)))


def runner_frame(move, frame=0, look=None, ghost=0, tint=None, size=1.0):
    """The runner's figure in a move.  Shared: do not draw on it.

    frame: for a move that goes round, frames of the 16-frame stride; for one that ends, its own.
    ghost: 0 solid, else its alpha.  tint: ((r, g, b), how far) on its scarf and the light round its edge.
    """
    who, colour = look or runner()
    who = figures.sheet_name(who, colour)
    _, n, loops = figures.sheet(who).moves[move]
    i = int(frame * n / RUNNER_FRAMES) % n if loops else max(0, min(n - 1, int(frame)))
    return figures.frame(who, colour, move, i, None, tint, ghost, False, size)


def runner_move(p, t, look=None):
    """(move, frame) for what the runner *p* is doing now, *t* seconds on a clock."""
    who = figures.sheet_name(*(look or runner()))
    way = ('b' if p.aim < 0 else 'f') if p.aiming > 0 else ''

    def through(move, k):
        return move, figures.through(who, move, k)
    if p.dash_timer > 0:
        return 'dash', int(p.stride * 1.6) % RUNNER_FRAMES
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
    return ('aim' + way if way else 'run'), int(p.stride) % RUNNER_FRAMES


def draw_runner(p, surface, at, wide, t, boosted, flames):
    """The runner *p* as the figure worn, its feet at *at*.  *wide*: its width as it lands or leaps.
    *boosted*: how far into a speed boost's look it is, 0 to 1.  *flames*: the game's own, for the Jet Boots."""
    who, colour = runner()
    cx, btm = at
    # What it is wearing stays its own; a power-up is seen on the scarf and the light round it
    tint, accent = (p.seat_rgb, 0.9) if p.seat_rgb else None, p.seat_rgb or GLOW[colour]
    if p.shield_timer > 0:
        accent = SHIELD
        tint = accent, 0.85
    if boosted > 0:
        accent = YELLOW
        tint = accent, max(0.25, round(boosted * 4) / 4)
    if p.invincible > 0 and p.dash_timer <= 0:
        tint = WHITE, 0.75
    if p.hunting > 0:
        accent = p.HUNT_RGB
        tint = accent, 1.0
    move, frame = runner_move(p, t)
    if p.on_ground:
        for w, h, a, up in ((wide + 14, 7, 55, 4), (wide - 4, 5, 90, 3)):
            gfx.blit(surface, alpha_ellipse(w, h, (0, 0, 0, a)), (cx - w // 2, btm - up))
    if move == 'dash':                      # where it has just been, and the streaks its scarf leaves
        for i in range(4, 0, -1):
            gfx.blit(surface, runner_frame('dash', frame - i, ghost=max(24, 120 - i * 24), tint=(accent, 1.0)),
                     (cx - i * 17 - RUNNER_AX, btm - RUNNER_AY))
        for i, up in enumerate((8, 19, 27, 34, 41)):
            wob = (int(p.stride * 3) + i * 7) % 11
            length, x0 = 34 + 5 * wob, cx - 34 - (i * 13) % 22
            gfx.line(surface, accent, (x0, btm - up), (x0 - length, btm - up), 2 if i % 2 else 3)
            gfx.line(surface, (255, 235, 255), (x0, btm - up), (x0 - length // 3, btm - up), 1)
    if p.jet > 0:
        fuel = p.jet_fuel / p.jet_fuel_max if p.jet_fuel_max else 0.0
        low = 1.0 if fuel <= 0 else max(0.0, 1.0 - fuel / JET_LOW)
        flames(surface, cx, btm + 1, p.jet * p.jet * (3 - 2 * p.jet), low, accent, spread=max(5, wide // 4))
    gfx.blit(surface, runner_frame(move, frame, tint=tint), (cx - RUNNER_AX, btm - RUNNER_AY))
    if who == 'hood':                       # the eye in the hooded one's mask, burning a little
        _, n, loops = figures.sheet(who).moves[move]
        eye = figures.eye(who, move, int(frame * n / RUNNER_FRAMES) % n if loops else frame)
        if eye:
            gfx.blit(surface, soft_circle(9, (*accent[:3], int(90 + abs(math.sin(t * 3)) * 60) // 10 * 10)), (cx + eye[0] - 9, btm + eye[1] - 9))


# ---- the Phantom's figure --------------------------------------------------------------------------
PHANTOM_FRAMES = 16                 # one stride
PHANTOM_CYCLE_PX = 164              # the street it covers in one: its feet hold the road
PHANTOM_W, PHANTOM_H = 158, 124
PHANTOM_AX, PHANTOM_AY = 102, 110   # where the feet sit on the frame
EYE_GLOW = {'default': (255, 90, 235), 'wraith': (150, 215, 255), 'corrupted': (255, 96, 60), 'overclocked': (60, 235, 250)}


def phantom_frame(move='run', frame=0, state=None, ghost=0, flip=False, size=1.0, colour=None):
    """One frame of the Phantom's figure.  Shared: never draw on the returned surface.

    state: a look over its colour (figures.STATES), 'veil' for its stealthed form.
    ghost: 0 solid, else its alpha.  flip: facing left, for when it comes from ahead.
    """
    return figures.frame('phantom', colour or phantom(), move, int(frame) % figures.count('phantom', move), state, None, ghost, flip, size)


def phantom_eye(move='run', frame=0, flip=False):
    """Where its eye burns, from its feet."""
    x, y = figures.eye('phantom', move, int(frame) % figures.count('phantom', move)) or (24, -50)
    return -x if flip else x, y


def phantom_top(move='run', frame=0):
    """How high the top of its hood stands over its feet."""
    return -phantom_eye(move, frame)[1] + 16


def phantom_move(e, t, tell=0.0, rising=0.0):
    """(move, frame) for what the Phantom *e* is doing."""
    def through(move, k):
        return move, figures.through('phantom', move, k)

    def loop(move, k):
        return move, figures.loop('phantom', move, k)
    if tell:
        return through('tell', tell)
    if e.stunned > 0:
        return loop('stun', t * 1.1)
    if rising:
        return through('getup', 1 - rising)
    if e.airborne > 3:
        return through('air', (e.vy + 13) / 26)
    if e.touchdown > 0:
        return through('land', 1 - e.touchdown / PHANTOM_LAND_FRAMES)
    if e.surge > PHANTOM_BURST_SURGE:
        return loop('burst', t * 2.4)
    if e.shown_running is not None:
        return loop('run', t * e.shown_running)
    if abs(e.vx) < 0.4:
        return loop('idle', t * 0.7)
    return loop('run', e.stride)


def phantom_state(e, t):
    """What its state puts over its colour (figures.STATES): told apart whatever it is wearing."""
    if e.rage_active:
        return 'rage' if math.sin(t * 24) > 0 else 'rage_low'       # pulsing electric blue
    if e.current_ability == 'stealth':
        return 'shadow'                                             # fading in or out
    return 'stunned' if e.stunned > 0 else None


def _put(surface, feet, art, flip=False):
    gfx.blit(surface, art, (feet[0] - (PHANTOM_W - PHANTOM_AX if flip else PHANTOM_AX), feet[1] - PHANTOM_AY))


def _eye(surface, feet, move, frame, colour, radius, alpha, flip=False, flare=0.0):
    """Its eye burning out of the hood: a glow over the one on the frame, white-hot as it flares."""
    ex, ey = phantom_eye(move, frame, flip)
    x, y, r = feet[0] + ex, feet[1] + ey, max(6, radius // 2 * 3)
    alpha = min(255, alpha + 60) // 20 * 20         # stepped, as its colour is, so the glows stay cached
    gfx.blit(surface, soft_circle(r, (*(min(255, c // 24 * 24 + 15) for c in colour), alpha)), (x - r, y - r))
    if flare > 0.3:
        gfx.circle(surface, WHITE, (x, y), 1 + round(2 * flare))


def draw_rising(surface, feet, k, eye=True):
    """Coming up out of the street, *k* (0 to 1) of the way."""
    i = figures.through('phantom', 'rise', k)
    _put(surface, feet, phantom_frame('rise', i))
    if eye:
        _eye(surface, feet, 'rise', i, WHITE, 14, 140)


def draw_phantom(e, surface, cam_x, t):
    """The Phantom *e* as the figure worn: each of its states as the original has them, in this one's shapes.
    Its phase shift and what hangs over its head are the game's own (ChaserEnemy._draw_body)."""
    sx = e.world_x - cam_x
    feet, flip = (int(sx), int(e.y)), e.facing < 0
    glow = EYE_GLOW[phantom()]
    if e.stack_tier >= 3:                   # locked: frozen, flickering between white-hot and its overload magenta
        _put(surface, feet, phantom_frame('stun', 0, 'hot' if int(t * 60) // 3 % 2 == 0 else 'overload', flip=flip), flip)
        return None
    move, frame = phantom_move(e, t)
    if e.is_echo:                           # the split's echo: a ghost of it, solid enough to see coming
        _put(surface, feet, phantom_frame(move, frame, ghost=170, flip=flip), flip)
        _eye(surface, feet, move, frame, glow, 10, 100, flip)
        return None

    def shadow():
        if e.on_ground:
            gfx.blit(surface, alpha_ellipse(e.width + 16, 6, (0, 0, 0, 60)), (feet[0] - (e.width + 16) // 2, feet[1] - 2))
    if e.fleeing > 0:                       # hunted: pale, and near the end flickering back to its own colour
        shadow()
        _put(surface, feet, phantom_frame(move, frame, None if e.fleeing < 90 and e.fleeing // 10 % 2 == 0 else 'afraid', flip=flip), flip)
        _eye(surface, feet, move, frame, WHITE, 12, 120, flip)
        return None
    if e.current_ability == 'stealth' and e.stealth_alpha < 50:         # hard to see, never gone: its edge and its eye
        shimmer = abs(math.sin(t * 5))
        _put(surface, feet, phantom_frame(move, frame, 'veil', 130 + 20 * round(shimmer * 3.5), flip), flip)
        _eye(surface, feet, move, frame, (220, 90, 255), 12, int(100 + 80 * shimmer), flip)
        e._draw_shot_charge(surface, feet)
        return None
    if e.surge > PHANTOM_STREAK_SURGE and e.stunned <= 0:
        e._draw_streaks(surface, feet, t, flip)
    dodge = e.dodging / PHANTOM_DODGE_FRAMES if e.dodging > 0 and e.dodge_from else 0.0
    if dodge:                               # a dodge: an afterimage left where it stood, fading
        _put(surface, (int(e.dodge_from[0] - cam_x), int(e.dodge_from[1])), phantom_frame(move, frame, 'hot', 40 + 30 * round(3 * dodge), flip), flip)
    # Winding up: it crouches and its eye flares, for as long as the tell lasts
    tell = 1 - e.telegraph_timer / e.tell_frames if e.telegraph_timer > 0 else 0.0
    rising = e.getup / PHANTOM_GETUP_FRAMES if e.getup > 0 and e.stunned <= 0 else 0.0
    if tell or rising:
        move, frame = phantom_move(e, t, tell, rising)
    shadow()
    _put(surface, feet, phantom_frame(move, frame, phantom_state(e, t), flip=flip), flip)
    top = phantom_top(move, frame)
    if tell:
        gfx.circle(surface, (255, 190, 120), (feet[0], int(e.y - top / 2)), int(70 * (1 - tell)) + 20, 2)
    if e.stunned <= 0:
        pulse, flare = abs(math.sin(t * 3)), max(tell, dodge)
        colour = tuple(int(c + (255 - c) * flare) for c in ((100, 200, 255) if e.rage_active else glow))
        _eye(surface, feet, move, frame, colour, int(9 + pulse * 3 + 9 * flare), int(50 + 50 * pulse + 60 * flare), flip, flare)
    return top, rising


# ---- the LOCKER's preview --------------------------------------------------------------------------
# It runs, and shows what it does: (move, for how long)
SHOWN = {'runner': (('run', 2.6), ('flip', 0.55), ('run', 1.1), ('dash', 0.7)), 'phantom': (('run', 2.6), ('tell', 0.6), ('burst', 0.8))}


def showing(kind, t):
    """Which move of its preview a look is in at *t* seconds: (move, seconds into it, how far through it)."""
    since = t % sum(s for _, s in SHOWN[kind])
    for move, lasts in SHOWN[kind]:
        if since < lasts:
            return move, since, since / lasts
        since -= lasts
    return SHOWN[kind][0][0], 0.0, 0.0


def preview(surface, kind, key, at, size, t, went):
    """A figure, *size* times over, its feet on the road at *at*; the street has gone by *went* px under it."""
    move, since, through = showing(kind, t)
    x, y = at
    if kind == 'phantom':
        i = (figures.loop('phantom', 'run', went / PHANTOM_CYCLE_PX) if move == 'run' else figures.through('phantom', move, through) if move == 'tell'
             else figures.loop('phantom', move, since * 2.4))
        gfx.blit(surface, phantom_frame(move, i, size=size, colour=key), (x - PHANTOM_AX * size, y - PHANTOM_AY * size))
        return
    look = tuple(key.split(':'))
    i = (int(went / RUNNER_CYCLE_PX * RUNNER_FRAMES) if move == 'run' else int(since * 30) if move == 'dash'
         else figures.through(figures.sheet_name(*look), move, through)) % RUNNER_FRAMES
    gfx.blit(surface, runner_frame(move, i, look, size=size), (x - RUNNER_AX * size, y - RUNNER_AY * size))
