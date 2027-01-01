"""How each of the droid's and the Phantom's kin moves (looks.py): one idea to each, and every movement is that idea.

    HAULER    it weighs too much to be doing this.  All of it starts late and stops late.
    SCOUT     it sees everything, and all of it is frightening.  The eye leads and the body follows; the eye goes to
              what matters and never anywhere at random.
    TWIN      two eyes that do not agree, until it matters.
    REAPER    it is in no hurry, because it does not need to be.
    HORNED    a bull.
    WATCHER   it does not chase you, it watches you.

Everything is worked out from what is happening to it: how long ago it left the ground or came down on it and how hard,
how near the Phantom is, what is ahead.  No dice are rolled and nothing is kept, so the same moment always looks the
same.  Looks only: no timing of play waits for any of it.
"""

import math
from types import SimpleNamespace

from phantom_chase import sprites

NEAR_PX = 340                       # the Phantom this near is what matters
AHEAD_PX = 260                      # ...and the road's next trouble, this near
LONG_AGO = 999


def _ease(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def _q(v, step):
    """*v* to the nearest *step*: what is drawn is kept by these, so they are few."""
    return round(v / step) * step


def _ring(k, slow, every):
    """A thing struck *k* frames ago and still ringing: 1 as it is struck, to and fro, and dying away."""
    return math.exp(-k / slow) * math.cos(2 * math.pi * k / every) if k < 6 * slow else 0.0


def danger(p):
    """How near the Phantom is to being on it: 0 to 1.  Unseen, it is not there to be afraid of."""
    threat = getattr(p, 'threat', None)
    return 0.0 if threat is None else max(0.0, 1 - abs(threat[0]) / NEAR_PX)


# ---- the droids ------------------------------------------------------------------------------------------------
def _hauler(p, t):
    """Late to start and late to stop."""
    cycle = 2 * math.pi * p.hover_phase / (2 * sprites.RUNNER_FRAMES)      # half the droid's pace
    sink = math.sin(cycle) + 0.35 * math.sin(2 * cycle + 0.6)              # down with its weight, and up again slowly
    m = dict(wide=1.0, tall=1.0, lean=7 + 2 * math.sin(cycle - 0.9), hover=3.2 + 2.6 * sink, pad=0.8 * math.sin(cycle - 0.7), arm=1.9 * math.sin(cycle - 1.3),
             arm_far=1.9 * math.sin(cycle - 1.9), leg=-0.9 * math.sin(cycle), leg_far=-0.9 * math.sin(cycle + 0.8), thrust=0.55 - 0.45 * sink, gaze=(0.45, 0.15), lid=0.18)
    if p.dash_timer > 0:                                                    # shoulder first, and the head down behind it
        m.update(wide=1.16, tall=0.86, lean=27, hover=2.4, pad_x=4.5, pad=-1, head=2.4, arm=-2, arm_far=1, leg=-1, leg_far=0.5, gaze=(1, 0.3), lid=0.45, thrust=1.0)
        return m
    if not p.on_ground:
        k = p.since_leap
        heave = _ease(k / 5)
        m.update(wide=1.15 - 0.22 * heave, tall=0.84 + 0.26 * heave, lean=10, hover=3, leg=-3 + 6 * heave, leg_far=-3 + 7 * heave, gaze=(0.4, -0.5), lid=0.3, thrust=1.0)
        m.update(arm=3.0 * heave, arm_far=3.4 * heave, pad=1.6 * heave)
        if p.vy > 0:                                                        # it drops, and what hangs off it does not want to
            drop = _ease(p.vy / 11)
            m.update(wide=0.93 + 0.12 * drop, tall=1.10 - 0.14 * drop, lean=10 - 13 * drop, arm=3 - 9.5 * drop, arm_far=3.4 - 11 * drop, pad=1.6 - 4.8 * drop,
                     leg=3 - 5 * drop, leg_far=4 - 6 * drop, gaze=(0.3, 1), lid=0.05, thrust=0.5 + 0.5 * drop)
        return m
    k, hard = p.since_land, min(1.0, p.landed_hard / 15)
    if k < 34:                                                              # dropped like a crate, and its shoulders a moment after
        body, after = hard * _ring(k, 6.0, 19), hard * _ring(max(0, k - 4), 6.5, 19) if k >= 4 else -0.5 * hard
        m['tall'] -= 0.28 * body
        m['wide'] += 0.22 * body
        m['hover'] = m['hover'] * _ease(k / 16) + 0.3
        m.update(pad=m['pad'] + 5.5 * after, arm=m['arm'] + 6.0 * after, arm_far=m['arm_far'] + 5.0 * after, head=2.2 * after)
        m['lid'] = max(0.18, 0.95 * hard * (1 - k / 9))                     # and it winces
    return m


def _scan(p, t):
    """Where the Scout looks: (x, y) from -1 to 1, and whether it is what frightens it.

    What matters goes first, and it is always one of these: the ground it is falling to; the Phantom when that is near,
    with a glance ahead between looks, as anyone running from something does; what is in the road; and with none of
    them, a round it keeps to: ahead, up at the city, ahead, the road."""
    beat = int(t * 60)
    threat, ahead = getattr(p, 'threat', None), getattr(p, 'ahead', None)
    if not p.on_ground and p.vy > 1:
        return (0.35, 1.0), True
    if p.dash_timer > 0:
        return (1.0, 0.0), True
    if threat is not None and abs(threat[0]) < NEAR_PX:
        back = beat % 38 < 24
        return ((math.copysign(1.0, threat[0]), max(-1.0, min(1.0, threat[1] / 90))) if back else (1.0, 0.1)), True
    if ahead is not None and ahead[0] < AHEAD_PX:
        return (1.0, max(-1.0, min(1.0, ahead[1] / 70))), True
    return ((0.9, 0.0), (0.3, -0.9), (0.9, 0.1), (0.5, 0.8))[beat // 34 % 4], False


def _scout(p, t):
    """The eye, and then the rest of it."""
    near, (gaze, scared) = danger(p), _scan(p, t)
    cycle = 2 * math.pi * p.hover_phase * 2 / sprites.RUNNER_FRAMES         # twice the droid's pace: small quick steps
    nerves = (0.25 + 0.9 * near) * math.sin(t * 2 * math.pi * 11)           # in its aerials and its head; the body stays put
    m = dict(wide=1.0 - 0.05 * near, tall=1.0 + 0.04 * near, lean=9 + 7 * near + 1.5 * math.sin(cycle), hover=4.4 + 1.1 * math.sin(cycle),
             arm=1.3 * math.sin(cycle + 1), arm_far=-1.3 * math.sin(cycle + 1), leg=-1.1 * math.sin(cycle), leg_far=1.1 * math.sin(cycle),
             head=0.35 * nerves + 0.8 * gaze[1], head_x=1.5 * gaze[0] - 0.6, aerial=(1.0 * nerves - 2.2 * gaze[0], -1.8 * near - (0.8 if scared else 0)),
             gaze=gaze, lid=0.0, iris=1.0 + 0.28 * near if scared else 0.92, thrust=0.6 + 0.3 * math.sin(2 * cycle))
    if p.dash_timer > 0:
        m.update(wide=1.14, tall=0.84, lean=24, hover=3.2, head=1.8, head_x=1.5, aerial=(-5, 2.5), iris=0.8, lid=0.15)
    elif not p.on_ground:
        up = p.vy < 0
        m.update(wide=0.88 if up else 1.0, tall=1.10 if up else 1.0, leg=2.5 if up else -2.5, leg_far=3.5 if up else -1, arm=-2.5 if up else -4, arm_far=-1 if up else -4,
                 aerial=(-1.5, 3.5) if up else (-1, -4), iris=1.25)
    elif p.since_land < 16:                                                 # down, and at once up on its toes
        ring = _ring(p.since_land, 3.5, 9)
        m['tall'] -= 0.16 * ring
        m['wide'] += 0.12 * ring
        m['hover'] += 2.2 * abs(_ring(p.since_land, 5, 12)) * (p.since_land > 2)
        m['aerial'] = (m['aerial'][0], 5 * ring)
    return m


def _twin(p, t):
    """Each its own way; and then together."""
    near = danger(p)
    agree = _ease(max(near * 2.2, 1.0 if p.dash_timer > 0 or not p.on_ground else 0.0, 1 - p.since_land / 20 if p.on_ground else 0.0))
    rock = math.sin(2 * math.pi * p.hover_phase / (1.5 * sprites.RUNNER_FRAMES))
    (fx, fy), _ = _scan(p, t)                                               # what they agree on, when they do
    one = (0.75 * math.sin(t * 1.3), 0.5 * math.sin(t * 0.9 + 1))
    other = (0.75 * math.sin(t * 0.8 + 2.4), 0.6 * math.sin(t * 1.7))
    both = [tuple(a + (b - a) * agree for a, b in zip(eye, (fx, fy), strict=True)) for eye in (one, other)]
    swing = rock * (1 - 0.7 * agree)
    m = dict(wide=1.0, tall=1.0, lean=8 + 7 * swing, hover=4.2 + 1.6 * abs(rock), arm=2.2 * swing, arm_far=-2.2 * swing, leg=1.6 * swing, leg_far=-1.6 * swing,
             head=-0.9 * abs(swing), head_x=-1.6 * swing, aerial=(-2.6 * swing, 0.0), aerial_far=(2.0 * swing, 0.0), gaze=both[0], gaze_far=both[1],
             lid=0.34 * (1 - agree), iris=0.9 + 0.2 * agree, thrust=0.6 + 0.3 * rock)
    if p.dash_timer > 0:
        m.update(wide=1.13, tall=0.88, lean=19, hover=3.3, aerial=(-5, 3), aerial_far=(-5, 3), head=1)
    elif not p.on_ground:                                                   # its aerials are springs: they trail what it does
        trail = max(-5.0, min(5.0, -p.vy * 0.42))
        m.update(wide=0.93, tall=1.05, arm=-3 if p.vy > 0 else 2, arm_far=-3 if p.vy > 0 else 2, aerial=(-1.5, trail), aerial_far=(1.5, trail))
    elif p.since_land < 30:
        ring = _ring(p.since_land, 7, 10)
        m['tall'] -= 0.15 * _ring(p.since_land, 4, 14)
        m['wide'] += 0.13 * _ring(p.since_land, 4, 14)
        m.update(aerial=(m['aerial'][0] + 1.5 * ring, 5.5 * ring), aerial_far=(m['aerial_far'][0] - 1.5 * ring, 5.5 * _ring(p.since_land, 7, 9)))
    return m


DROIDS = {'hauler': _hauler, 'scout': _scout, 'twin': _twin}


def droid(kin, p, t):
    """The rig (sprites.RunnerRig) of one of the droid's kin for what the runner *p* is doing at *t* seconds."""
    m = DROIDS[kin](p, t)
    pair = lambda v, step: (_q(v[0], step), _q(v[1], step))                 # noqa: E731
    vx, vy, vw, vh = sprites._part(kin, 'visor')
    hover, lean, wide, tall, head = _q(m['hover'], 0.5), _q(m['lean'], 1.5), _q(m['wide'], 0.02), _q(m['tall'], 0.02), _q(m.get('head', 0.0), 0.5)
    gaze = pair(m['gaze'], 0.25)
    ey = (vy + vh / 2 + head) * sprites._LAYOUT * tall - hover
    ex = (vx + vw / 2 + m.get('head_x', 0.0)) * sprites._LAYOUT * wide + sprites._SHEAR * lean * (-ey)
    return sprites.RunnerRig(wide, tall, lean, hover, 0.8, gaze[0], _q(max(0.0, m['thrust']), 0.25), _q(m['leg'], 0.5), _q(m['arm'], 0.5), head, (ex, ey),
                             leg_far=_q(m['leg_far'], 0.5), arm_far=_q(m['arm_far'], 0.5), pad=_q(m.get('pad', 0.0), 0.5), pad_x=_q(m.get('pad_x', 0.0), 0.5),
                             head_x=_q(m.get('head_x', 0.0), 0.5), aerial=pair(m.get('aerial', (0, 0)), 0.5), aerial_far=pair(m.get('aerial_far', m.get('aerial', (0, 0))), 0.5),
                             gaze=gaze, gaze_far=pair(m.get('gaze_far', m['gaze']), 0.25), lid=_q(m.get('lid', 0.0), 0.1), iris=_q(m.get('iris', 1.0), 0.08))


def thump(p):
    """How hard the Hauler is landing, 0 to 1, and how far the dust of it has got, 0 to 1: nothing for a step down."""
    k, hard = p.since_land, min(1.0, p.landed_hard / 15)
    return (hard, k / 16) if p.on_ground and k < 16 and hard > 0.3 else (0.0, 1.0)


# ---- the Phantoms ----------------------------------------------------------------------------------------------
def _reaper(e, t, tell):
    """It glides.  To strike, it rises."""
    gap = getattr(e, 'prey', None)
    reach = _ease(1 - abs(gap[0]) / 260) if gap else 0.3                    # its arm comes up only as you come within it
    return dict(frame=t * 3.2, lean=-5 + 9 * reach, rise=1.5 + 4 * tell, tall=(1.0 + 0.12 * tell) / (1 - sprites.CROUCH_H * tell),      # the others crouch: it undoes it, and stands over you
                wide=(1.0 - 0.06 * tell) / (1 + sprites.CROUCH_W * tell), arm=11 * (1 - max(reach, tell)) - 5 * tell, hem=1.9, steady=True)


def _horned(e, t, tell):
    """It gallops, head down; and lower to strike."""
    going = min(1.0, abs(e.vx) / 3)
    bound = math.sin(2 * math.pi * e.stride * 2)
    return dict(frame=t * 12, lean=8 + 9 * bound * going + 16 * tell, rise=(3.4 + 2.4 * bound) * going * (1 - tell), tall=1.0 - 0.06 * bound * going - 0.16 * tell,
                wide=1.0 + 0.05 * bound * going + 0.1 * tell, arm=-3 * bound * going + 4 * tell, hem=1.0)


def _watcher(e, t, tell):
    """It drifts like something under water, and the eye never leaves you."""
    pulse = math.sin(t * 2.6)
    return dict(frame=t * 5, lean=2 * math.sin(t * 1.1), rise=4.5 + 2.5 * math.sin(t * 1.7), tall=1.0 - 0.05 * pulse + 0.05 * tell, wide=1.0 + 0.05 * pulse, arm=5 + 2 * pulse - 9 * tell, hem=1.5)


PHANTOMS = {'reaper': _reaper, 'horned': _horned, 'watcher': _watcher}


def phantom(kin, e, t, tell=0.0):
    """How one of the Phantom's kin holds itself: a sprites.Hold, for what *e* is doing at *t* seconds, *tell* of the way
    through winding up.  Stunned or getting up, it is as the Phantom is: that is told the same by all of them."""
    if e.stunned > 0 or getattr(e, 'getup', 0) > 0:
        return sprites.Hold(frame=_q(t * sprites.PHANTOM_FPS % sprites.PHANTOM_FRAMES, 1))
    m = PHANTOMS[kin](e, t, tell)
    return sprites.Hold(frame=_q(m['frame'] % sprites.PHANTOM_FRAMES, 0.5) % sprites.PHANTOM_FRAMES, lean=_q(m['lean'], 2), rise=_q(m['rise'], 1), tall=_q(m['tall'], 0.02),
                        wide=_q(m['wide'], 0.02), arm=_q(m['arm'], 1), hem=m['hem'], steady=m.get('steady', False))


def breath(e, t):
    """How far gone the Horned's last breath is, 0 to 1: one to each bound, as it lands from it."""
    return (e.stride * 2 + 0.25) % 1.0 if abs(e.vx) > 1 and e.stunned <= 0 else 1.0


def watching(e, t, tell=0.0):
    """Where the Watcher's pupil is in its eye, (x, y) from -1 to 1, how large it is, and how far its lid is down."""
    dx, dy = getattr(e, 'prey', None) or (200, 0)
    far = max(1.0, math.hypot(dx, dy))
    blink = (t % 4.3) / 0.16
    return (dx / far * 0.9, dy / far * 0.9), 1.0 - 0.72 * tell, math.sin(math.pi * blink) if blink < 1 and not tell else 0.0


# ---- the LOCKER's preview: it does everything it has a manner for, over and over ------------------------------
ROUND_S = 6.4


def staged(t):
    """(a runner, a Phantom) as they are *t* seconds into the preview's round: along the road, with the Phantom nearing and
    falling back, a leap and a landing, a dash; for the Phantom, along the road and a wind-up.  And how far up it is."""
    k = t % ROUND_S
    p = SimpleNamespace(hover_phase=t * 26, on_ground=True, vy=0.0, dash_timer=0, since_leap=LONG_AGO, since_land=LONG_AGO, landed_hard=14.0,
                        threat=(-420 + 300 * _ease((k - 1.2) / 0.5) * _ease((2.9 - k) / 0.5), 0), ahead=None)
    up, air = 0.0, 0.9
    if 3.0 <= k < 3.0 + air:
        u = (k - 3.0) / air
        p.on_ground, p.vy, p.since_leap, up = False, -13 + 26 * u, int((k - 3.0) * 60), 74 * 4 * u * (1 - u)
    elif k >= 3.0 + air:
        p.since_land = int((k - 3.0 - air) * 60)
    if 5.3 <= k < 5.75:
        p.dash_timer = 8
    e = SimpleNamespace(stunned=0, getup=0, vx=5.0, stride=t * 1.6, prey=(330 - 220 * _ease((k - 1.0) / 1.5) * _ease((3.4 - k) / 0.6), -60 * math.sin(t * 1.4)))
    return p, e, up, _ease((k - 4.2) / 0.6) if 4.2 <= k < 5.1 else 0.0
