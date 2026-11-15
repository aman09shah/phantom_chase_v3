"""THE MOVE LIST: every move the runner and the Phantom have, on one screen -- its name, what to
press (as glyphs: glyphs.py), the move happening on a small stage, what it does and when to use it.

Aman, 14 November: "add a move list for both phantom and player, keys with the moves' name and its
actual preview in a screen ... make sure the animation and the moves preview is properly show
casing the move, add a description of the move, its use case (like hold back before electrified
gate to switch it off)".  The Phantom's lesson had tried to teach all of this in sequence and was
"very bad, messy, not at all new user friendly"; a list can be read in any order, at any time.

It opens from GAME GUIDE (its first row, or ENTER) and from the pause menu, and goes back to
whichever it came from.

Each scene is a loop with a period of its own (the shop's vignettes snapped when they shared
one), and the input's glyph on the stage lights at the moment the scene presses it, so the eye
ties the press to what it does.  The paths the scenes' claims rest on (a jump that clears its
wall, a gate that is off when the runner reaches it) are functions of their own, checked by
tests/test_movelist.py.
"""

import math
from collections import namedtuple

import pygame

from phantom_chase import glyphs

Move = namedtuple('Move', 'key name inputs what use')

TABS = (('runner', "RUNNER"), ('phantom', "PHANTOM  (VERSUS)"))
LIST_X, LIST_W = 84, 500
LIST_TOP, ROW_H = 212, 42
TAB_Y, TAB_H, TAB_GAP, TAB_PX = 168, 30, 34, 26
PANEL_X, PANEL_W, PANEL_TOP = 640, 556, 128
STAGE_H = 186
TEXT_PX, TEXT_LINE = 21, 25
PAGE_BOTTOM = 720 - 62              # the key strip's rule: nothing of the panel below this
CAUGHT_RGB = (255, 80, 120)
EYE_RGB = (0, 255, 255)
DREAD_RGB = (190, 90, 255)
FLEE = ((60, 120, 255), (190, 230, 255))    # the hunted Phantom's body and edge, as the run draws it


# ---- what each move is ----------------------------------------------------------------------

# The runner's moves that the HUD shows a gauge or a slot for, named as this list names them:
# the HUD labels them by these, not by their keys, so the two say the same thing.
NAMES = {'dash': "DASH", 'breakthrough': "BREAKTHROUGH", 'trap': "TRAP", 'jet': "JET BOOTS",
         'reversal': "REVERSAL"}


def moves(game, pa, who):
    """The moves of *who* ('runner' or 'phantom'), in the order they are listed.  Every figure
    comes from tuning, and the runner's from the level the player owns."""
    A = lambda action: ('act', action)
    secs = pa.seconds_text
    if who == 'runner':
        dash_s = secs(pa.at_level(pa.DASH_COOLDOWN_BY_LEVEL, game._owned_level('dash')))
        blaster = game._owned_level('shoot')
        charges = pa.at_level(pa.BLASTER_CHARGES_BY_LEVEL, blaster)
        stun_s = secs(pa.at_level(pa.FIREBALL_STUN_BY_LEVEL, blaster))
        stack_s = secs(pa.blaster_stack_stun(blaster))
        shot_words = (f"A neural bolt back at the Phantom. Landed point blank or on its wind-up, it stuns it "
                      f"for {stun_s}." if charges == 1 else
                      f"{charges} charges of neural bolts, one a press, or hold for a burst. Each that lands on "
                      f"a stunned Phantom stacks on the stun, up to {stack_s}, the third a full lock.")
        hover_s = secs(pa.jet_fuel_frames(max(pa.JET_BOOTS_LEVEL, game._owned_level('double_jump'))))
        return [
            Move('jump', "JUMP", [A('jump')],
                 "Tap for a hop, hold for a higher jump.",
                 "Walls, spikes and gaps in the street. Hold it for the tall ones."),
            Move('double_jump', "DOUBLE JUMP", [A('jump'), "THEN", A('jump')],
                 "A second jump in the air, at any point of the first.",
                 "A wall too tall for one jump, a pit you jumped short of, a rooftop just out of reach."),
            Move('jet', NAMES['jet'], ["HOLD", A('jump')],
                 f"Both jumps spent, hold jump as you fall and you hover for {hover_s}. It never climbs. "
                 f"Needs Anti-Grav Boots level {pa.JET_BOOTS_LEVEL} from the Shop.",
                 "Carrying a jump across a wide pit, or hanging in the air while a bomb lands."),
            Move('dash', NAMES['dash'], [A('dash')],
                 f"A burst forward that nothing can hurt you during. It recharges in {dash_s}.",
                 "Straight through spikes, a live laser gate, a Cyber Gun shot or the Phantom itself."),
            Move('perfect_dash', "PERFECT DASH", [A('dash')],
                 f"Dash just as the Phantom closes in behind you and it staggers for "
                 f"{secs(pa.PERFECT_DASH_STUN)}.",
                 "When it is on your heels: its catch becomes your room to breathe. Keep a dash ready for it."),
            Move('holdback', "HOLD BACK", ["HOLD", A('holdback')],
                 f"You run flat out by yourself. Held, you ease to the street's pace, and the dash and "
                 f"Breakthrough recharge {pa.HOLDBACK_RECHARGE_MULT:g}x as fast.",
                 "Hold back on the lit strip before a laser gate and it switches off until you are past. "
                 "Or let a bomb land ahead of you. The Phantom gains while you do."),
            Move('shoot', "SHOOT", [A('shoot')],
                 shot_words,
                 "As it is about to catch you, or when it crouches with its eyes flaring: shot then, "
                 "its ability never comes out."),
            Move('trap', NAMES['trap'], ["HOLD", A('holdback'), "+", A('aim'), "THEN", A('shoot')],
                 f"Aim while holding back, then throw: it sticks where it lands. A Phantom that runs "
                 f"onto it is blasted back {pa.TRAP_BLAST_PX // pa.PX_PER_M} m and jammed for {pa.TRAP_JAM_S:g} s.",
                 "Throw it where the Phantom will run, or straight at it. Your next dash into a jammed "
                 "Phantom is a perfect dash."),
            Move('breakthrough', NAMES['breakthrough'], [A('breakthrough')],
                 f"A shoulder charge that smashes a bulkhead. It recharges in {secs(pa.BREAKTHROUGH_COOLDOWN)}.",
                 "An amber bulkhead across the street: smash it, and the Phantom trips on the rubble."),
            Move('reversal', NAMES['reversal'], [A('super')],
                 f"With the yellow meter full, the chase turns round for {pa.REVERSAL_S:g} s: the Phantom is "
                 "thrown ahead and flees, and nothing can hurt you.",
                 "It runs about as fast as you: dash into it to strike it, and each strike readies "
                 f"your dash. Strike {pa.REVERSAL_STRIKES} banishes it far behind you."),
        ]
    return [
        Move('p_sprint', "SPRINT", ["HOLD", A('dash')],
             f"Flat out while it is held. The red tank holds {pa.VERSUS_SPRINT_S:g} s, and refills when "
             "you let go.",
             "Closing on a runner, or keeping away from one during their Reversal."),
        Move('p_pounce', "POUNCE", ["TAP", A('dash')],
             f"A crouch, then a lunge: touch the runner and they are caught. Ready again "
             f"{pa.VERSUS_POUNCE_COOLDOWN_S:g} s after it lands.",
             "When they are just ahead of you. A runner at full speed outruns most of it, so slow "
             "them first."),
        Move('p_jump', "DOUBLE JUMP", [A('jump'), "THEN", A('jump')],
             "A jump, and one more in the air.",
             "Following a runner over a wall or up onto the rooftops."),
        Move('p_eye', "YOUR EYE", [A('eye')],
             "The crosshair. Your three tricks land where it is, a moment after you cast them.",
             "Put it where the runner is going to be, not where they are now."),
        Move('p_wall', "WALL", [A('shoot')],
             f"A wall rises at your Eye after {secs(pa.VERSUS_WALL_TELL_FRAMES)}. Costs {pa.VERSUS_WALL_COST} "
             "Dread, the purple bar.",
             "Just ahead of a runner: they have to go over it, and you gain on them."),
        Move('p_strike', "STRIKE", [A('breakthrough')],
             f"A bolt falls on your Eye after {secs(pa.VERSUS_STRIKE_TELL_FRAMES)}. A hit takes a pip and "
             f"slows them for {secs(pa.VERSUS_STRIKE_SNARE_FRAMES)}. Costs {pa.VERSUS_STRIKE_COST} Dread.",
             "Slow a runner you are close behind, then pounce. A runner with no pips left is out too."),
        Move('p_blink', "BLINK", [A('super')],
             f"You vanish, and appear at your Eye {secs(pa.VERSUS_BLINK_TELL_FRAMES)} later. Costs "
             f"{pa.VERSUS_BLINK_COST} Dread.",
             "Get in front of a runner who is pulling away, then let them run into you."),
        Move('p_turn', "TURN BACK", ["HOLD", A('holdback')],
             "You turn round and run back down the street.",
             "When you are ahead of a runner: run at them, and a touch catches them."),
    ]


def on_pad(game):
    return game.input.last_device == 'pad' and any(True for _ in game.input.pads())


def resolve(game, pa, token):
    """An ('act', action) placeholder as the glyph tokens of the player's own device and bindings."""
    if isinstance(token, str):
        return [token]
    action = token[1]
    if on_pad(game):
        family = game.input.pad_family()
        control = {'breakthrough': pa.pad.BREAKTHROUGH, 'super': pa.SUPER_PAD, 'aim': 'rs', 'eye': 'rs'}.get(action)
        return [('pad', control or game.input.pad_bindings[action], family)]
    if action == 'aim':
        return [('mouse',)]
    if action == 'eye':
        left, right, up, down = pa.EYE_KEYS
        return [('mouse',), "OR"] + [('key', pa.key_label(k)) for k in (up, left, down, right)]
    key = {'breakthrough': pa.BREAKTHROUGH_KEY, 'super': pa.SUPER_KEY}.get(action)
    return [('key', pa.key_label(key if key else game.input.bindings[action]))]


def tokens(game, pa, inputs):
    return [t for token in inputs for t in resolve(game, pa, token)]


# ---- the paths the scenes' claims rest on -----------------------------------------------------
# x is from the middle of the stage, lift the height above its floor, p seconds into the loop.

PERIODS = {'jump': 2.4, 'double_jump': 2.4, 'jet': 2.4, 'dash': 2.2, 'perfect_dash': 2.8, 'holdback': 3.4,
           'shoot': 2.2, 'trap': 2.4, 'breakthrough': 2.6, 'reversal': 4.4, 'p_sprint': 3.0, 'p_pounce': 2.6,
           'p_jump': 2.4, 'p_eye': 3.2, 'p_wall': 3.4, 'p_strike': 3.2, 'p_blink': 3.4, 'p_turn': 2.8}

JUMP_WALL = (0, 30, 38)             # left, width, height
JUMP_AT = 0.93                      # the press


def jump_path(p):
    """(x, lift): a held jump over JUMP_WALL."""
    s = p - JUMP_AT                                   # so that its top is over the wall's middle
    return -220 + 180 * p, (70 * math.sin(math.pi * s / 0.75) if 0 < s < 0.75 else 0.0)


DASH_SPIKES = 10                    # the spikes' left edge
DASH_S = 0.2                        # the dash lasts this long: from 55 px short of them to past the last


def dash_path(p):
    """(x, dashing): a dash that starts 70 px short of the spikes and comes out past them."""
    start = (DASH_SPIKES - 55 + 230) / 150
    return -230 + 150 * p + 520 * min(max(0.0, p - start), DASH_S), 0 < p - start < DASH_S


GATE_X = 95
GATE_STRIP = (-70, 60)              # the lit strip before it: hold back on this


def holdback_path(p):
    """(x, held, live): flat out, held back on the strip, flat out again -- and whether the gate's
    beam is live.  It powers down a moment into the hold and re-arms once the runner is past."""
    if p < 0.7:
        x, held = -230 + 250 * p, False
    elif p < 1.9:
        x, held = -55 + 85 * (p - 0.7), True
    else:
        x, held = 47 + 250 * (p - 1.9), False
    return x, held, not (p >= 1.0 and x < GATE_X + 40)


P_WALL = (100, 26, 50)              # the Phantom's wall: left, width, height
P_WALL_CAST, P_WALL_UP = 0.5, 1.1
P_WALL_BALK = 0.5                   # what the wall costs a runner: the moment the Phantom gains


def p_wall_path(p):
    """(runner x, runner lift, Phantom x): they run into the wall's way and have to go over it."""
    met = (55 + 150) / 115                              # they come up against it 45 px short...
    if p < met:
        return -150 + 115 * p, 0.0, -270 + 100 * p
    s = max(0.0, p - met - P_WALL_BALK)                 # ...lose a moment to it, then go over
    return 55 + 130 * s, (100 * math.sin(math.pi * s / 0.9) if 0 < s < 0.9 else 0.0), -270 + 100 * p


P_STRIKE_CAST, P_STRIKE_LAND, P_STRIKE_SLOW = 0.6, 1.3, 1.0


def p_strike_path(p):
    """(runner x, slowed, Phantom x): hit where the Eye was put, and slowed while the Phantom closes."""
    land, end = P_STRIKE_LAND, P_STRIKE_LAND + P_STRIKE_SLOW
    hit_x = -150 + 110 * land
    if p < land:
        x = -150 + 110 * p
    elif p < end:
        x = hit_x + 55 * (p - land)
    else:
        x = hit_x + 55 * P_STRIKE_SLOW + 110 * (p - end)
    return x, land <= p < end, -280 + 110 * p


P_TURN_AT = 0.7
TOUCH_PX = 35


def p_turn_path(p):
    """(runner x, Phantom x, turned, caught): ahead of them, it turns and runs back into them."""
    def at(q):
        return -160 + 100 * q, (150 + 30 * q if q < P_TURN_AT else 171 - 130 * (q - P_TURN_AT))
    meet = (171 + 130 * P_TURN_AT + 160 - TOUCH_PX) / 230
    rx, px = at(min(p, meet))
    return rx, px, p >= P_TURN_AT, p >= meet


P_BLINK_CAST, P_BLINK_LAND, P_BLINK_X = 0.6, 1.1, 150


def p_blink_path(p):
    """(runner x, caught): the runner runs on into where the Phantom blinked to."""
    meet = (P_BLINK_X - TOUCH_PX + 170) / 100
    return -170 + 100 * min(p, meet), p >= meet


# ---- the stage ----------------------------------------------------------------------------------

class Stage:
    """What a scene draws with: the runner, the Phantom, a floor, words -- all from the stage's
    middle and floor, so a scene is written in its own small coordinates."""

    def __init__(self, game, pa, area, colour, t):
        self.game, self.pa, self.area, self.colour, self.t = game, pa, area, colour, t
        self.screen, self.gfx = pa.screen, pa.gfx
        self.mid, self.ground = area.centerx, area.bottom - 16
        self.frame = int(t * 12) % pa.RUNNER_FRAMES
        self.pframe = int(t * pa.PHANTOM_FPS) % pa.PHANTOM_FRAMES

    def floor(self, gaps=()):
        left = self.area.x
        for a, b in sorted(gaps):
            self.gfx.rect(self.screen, (70, 70, 100), (left, self.ground, self.mid + a - left, 3))
            self.gfx.rect(self.screen, (8, 8, 16), (self.mid + a, self.ground + 3, b - a, 13))
            left = self.mid + b
        self.gfx.rect(self.screen, (70, 70, 100), (left, self.ground, self.area.right - left, 3))

    def shadow(self, x, w=50):
        self.gfx.blit(self.screen, self.pa.alpha_ellipse(w, 10, (0, 0, 0, 70)), (int(self.mid + x) - w // 2, self.ground - 4))

    def runner(self, x, lift=0.0, pose=None, ghost=0, scale=1.25):
        pose = pose or ('jump' if lift > 0 else 'run')
        if not ghost:
            self.shadow(x, max(26, int(50 - lift * 0.25)))
        self.game._preview_runner((self.mid + x, self.ground - lift), self.colour, pose, self.frame, ghost, scale)

    def phantom(self, x, lift=0.0, k=1.15, flip=False, alpha=255, stretch=(1.0, 1.0), flee=False):
        pa = self.pa
        body, edge = FLEE if flee else (None, None)
        if alpha >= 255:
            self.shadow(x, 48)
        if not flip and alpha >= 255:
            pa.phantom_big(self.screen, (self.mid + x, self.ground - lift), k, self.pframe, stretch=stretch,
                           body=body, edge=edge)
            return
        w, h = int(150 * k), int(120 * k)               # on a layer of its own, to turn or fade it
        layer = self.gfx.surface((w, h), pygame.SRCALPHA)
        pa.phantom_big(layer, (w / 2, h - 12), k, self.pframe, stretch=stretch, body=body, edge=edge)
        if flip:
            layer = self.gfx.wrap(pygame.transform.flip(layer, True, False))
        if alpha < 255:
            layer.set_alpha(alpha)
        self.gfx.blit(self.screen, layer, (int(self.mid + x - w / 2), int(self.ground - lift - h + 12)))

    def word(self, text, x, y, colour, px=20):
        """*text* centred on x, its top *y* above the floor, kept inside the stage."""
        surf = self.pa.text_surface(text, px, colour)
        left = int(min(max(self.area.x + 4, self.mid + x - surf.get_width() / 2), self.area.right - surf.get_width() - 4))
        self.gfx.blit(self.screen, surf, (left, int(self.ground - y)))

    def wall(self, left, width, height, rise=1.0, solid=True):
        pa, top = self.pa, self.ground - height * rise
        rect = (self.mid + left, top, width, height * rise)
        if solid:
            self.gfx.rect(self.screen, pa.PLATFORM_SIDE, rect)
            self.gfx.rect(self.screen, pa.NEON_CYAN, (self.mid + left, top, width, 3))
        else:
            self.gfx.rect(self.screen, pa.NEON_CYAN, rect, 2)

    def burst(self, x, y, k, colour):
        """A ring opening at (x, y above the floor): something landed."""
        self.gfx.circle(self.screen, colour, (int(self.mid + x), int(self.ground - y)), int(10 + 46 * k), 3)

    def caught(self, x, since):
        if since < 0.5:
            self.burst(x, 34, since / 0.5, CAUGHT_RGB)
        self.word("CAUGHT!", x, 118, CAUGHT_RGB, 26)

    def eye(self, x, y, ring=None):
        cx, cy = int(self.mid + x), int(self.ground - y)
        g = self.gfx
        g.circle(self.screen, EYE_RGB, (cx, cy), 11, 2)
        g.circle(self.screen, EYE_RGB, (cx, cy), 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g.line(self.screen, EYE_RGB, (cx + dx * 8, cy + dy * 8), (cx + dx * 17, cy + dy * 17), 2)
        if ring is not None:
            g.circle(self.screen, (255, 90, 90), (cx, cy), int(ring), 2)

    def bar(self, x, y, share, colour, w=60):
        """A small meter centred on x, *y* above the floor."""
        r = pygame.Rect(int(self.mid + x - w / 2), int(self.ground - y), w, 7)
        self.gfx.rect(self.screen, (40, 40, 60), r, border_radius=3)
        if share > 0:
            self.gfx.rect(self.screen, colour, (r.x, r.y, max(2, int(w * min(1.0, share))), r.h), border_radius=3)

    def stars(self, x, y):
        """Stunned: three sparks circling over a head."""
        for i in range(3):
            a = self.t * 7 + i * 2.1
            self.gfx.circle(self.screen, (255, 255, 120), (int(self.mid + x + 18 * math.cos(a)), int(self.ground - y + 5 * math.sin(a))), 3)

    def streaks(self, x, y, colour):
        for i in range(3):
            sx = self.mid + x - 30 - i * 14 - (self.t * 240 % 14)
            self.gfx.line(self.screen, colour, (sx, self.ground - y - i * 12), (sx - 22, self.ground - y - i * 12), 2)


# ---- the scenes: each draws its moment and returns whether its input is down just then -----------
# (None: a scene borrowed whole from the shop, which keeps its own time.)

def _jump(st, p):
    st.floor()
    st.wall(*JUMP_WALL)
    x, lift = jump_path(p)
    st.runner(x, lift)
    return JUMP_AT <= p < JUMP_AT + 0.4


def _double_jump_scene(st, t, phantom):
    game, p = st.game, t % 2.4
    st.floor()
    left, right = game.PREVIEW_WALL
    st.wall(left, right - left, game.PREVIEW_WALL_H)
    for gx in range(int(left - 60), int(left), 8):      # how high one jump gets: short of the top
        st.gfx.rect(st.screen, (90, 90, 120), (st.mid + gx, st.ground - game.PREVIEW_HOP - 2, 4, 2))
    x, lift = game._double_jump_path(t)
    if 0.85 <= p < 1.05:                                # the kick that starts the second
        st.gfx.circle(st.screen, st.pa.NEON_CYAN, (int(st.mid + x), int(st.ground - lift + 6)), int(8 + 26 * (p - 0.85) / 0.2), 2)
    if phantom:
        st.phantom(x, lift, k=1.0)
    else:
        st.runner(x, lift)
    return 0.55 <= p < 0.7 or 0.85 <= p < 1.0


def _double_jump(st, p):
    return _double_jump_scene(st, st.t, False)


def _jet(st, p):
    game, pa = st.game, st.pa
    game._draw_jet_scene(st.area, st.ground, st.mid, st.colour, st.t, st.frame,
                         max(pa.JET_BOOTS_LEVEL, game._owned_level('double_jump')))


def _dash(st, p):
    st.floor()
    x, dashing = dash_path(p)
    st.game._spikes(st.mid + DASH_SPIKES, st.ground, lit=dashing)
    if dashing:
        for i, alpha in enumerate((60, 120)):
            st.runner(x - (2 - i) * 44, 0, 'dash', alpha)
        st.gfx.blit(st.screen, st.pa.alpha_ellipse(90, 36, (*st.pa.NEON_CYAN, 60)), (int(st.mid + x) - 45, st.ground - 62))
    st.runner(x, 0, 'dash' if dashing else 'run')
    return dashing


def _perfect_dash(st, p):
    st.floor()
    at = 1.2
    since = p - at
    rx = 60 + (130 * min(1.0, since / 0.18) * max(0.0, 1 - max(0.0, since - 0.18) / 1.3) if since > 0 else 0)
    if since <= 0:
        px = -240 + 230 * (p / at)
        st.phantom(px, 0, stretch=(1.08, 0.86) if p > at - 0.2 else (1.0, 1.0))
    else:
        px = -10 - 70 * min(1.0, since / 0.5)
        st.phantom(px)
        if since < 1.1:
            st.stars(px, 66)
            st.word("PERFECT DASH", (px + rx) / 2 + 20, 124, st.pa.NEON_GREEN, 24)
    dashing = 0 < since < 0.18
    if dashing:
        st.runner(rx - 44, 0, 'dash', 110)
    st.runner(rx, 0, 'dash' if dashing else 'run')
    return 0 <= since < 0.22


def _holdback(st, p):
    pa, g = st.pa, st.gfx
    x, held, live = holdback_path(p)
    st.floor()
    a, b = GATE_STRIP                                   # the strip: chevrons pointing back
    strip = (70, 255, 190) if not live else pa.NEON_CYAN
    g.rect(st.screen, strip, (st.mid + a, st.ground - 3, b - a, 3))
    for cx in range(a + 14, b - 6, 26):
        g.lines(st.screen, strip, False, [(st.mid + cx + 7, st.ground - 16), (st.mid + cx, st.ground - 10),
                                         (st.mid + cx + 7, st.ground - 4)], 2)
    top = st.ground - 128                               # too tall to jump
    for px in (GATE_X - 4, GATE_X + 10):
        g.rect(st.screen, (120, 130, 160), (st.mid + px, top - 8, 6, 136))
    if live:
        lit = int(st.t * 12) % 2 == 0
        g.rect(st.screen, (255, 60, 90) if lit else (190, 40, 70), (st.mid + GATE_X + 3, top, 6, 128))
        g.rect(st.screen, (255, 200, 210), (st.mid + GATE_X + 5, top, 2, 128))
    else:
        g.rect(st.screen, (60, 64, 90), (st.mid + GATE_X + 5, top, 2, 128))
        if p < 1.9:
            st.word("GATE OFF", GATE_X - 40, 150, (70, 255, 190))
    if held:
        st.word("HOLDING BACK", x, 96, pa.NEON_CYAN, 18)
    st.runner(x)
    return held


def _shoot(st, p):
    pa = st.pa
    st.floor()
    fire, hit = 0.6, 0.97
    st.runner(120)
    if p < hit:
        px = -200 + 90 * p
        st.phantom(px)
    else:
        px = -200 + 90 * hit - 30 * min(1.0, (p - hit) / 0.3)
        st.phantom(px)
        st.stars(px, 66)
        st.word("STUNNED", px, 104, (255, 255, 120))
        if p - hit < 0.3:
            st.burst(px + 10, 34, (p - hit) / 0.3, pa.NEON_YELLOW)
    if fire <= p < hit:
        bx, by = st.mid + 100 - (p - fire) * 520, st.ground - 42
        for i in range(6):
            st.gfx.circle(st.screen, (255, max(60, 170 - i * 20), 40), (int(bx + i * 10), by), max(2, 8 - i))
        st.gfx.circle(st.screen, pa.NEON_YELLOW, (int(bx), by), 9)
        st.gfx.circle(st.screen, pa.WHITE, (int(bx), by), 4)
    return fire <= p < fire + 0.18


def _trap(st, p):
    st.game._draw_trap_scene(st.area, st.ground, st.mid, st.colour, st.t, st.frame, lambda x, w=60: st.shadow(x - st.mid, w))


BULKHEAD = (40, 60, 96)             # left, width, height


def _breakthrough(st, p):
    g = st.gfx
    st.floor()
    charge, smash = 1.25, 1.38
    if p < charge:
        x = -230 + 170 * p
    elif p < charge + 0.25:
        x = -230 + 170 * charge + 420 * (p - charge)
    else:
        x = -230 + 170 * charge + 105 + 170 * (p - charge - 0.25)
    left, width, height = BULKHEAD
    amber, dark = (255, 170, 40), (58, 40, 20)
    if p < smash:
        block = pygame.Rect(st.mid + left, st.ground - height, width, height)
        g.rect(st.screen, dark, block)
        g.rect(st.screen, amber, block, 3)
        g.lines(st.screen, amber, False, [(block.x + 12, block.y + 6), (block.x + 26, block.y + 34), (block.x + 16, block.y + 58),
                                          (block.x + 34, block.bottom - 6)], 2)
        g.lines(st.screen, amber, False, [(block.x + 26, block.y + 34), (block.right - 8, block.y + 46)], 2)
    else:
        s = p - smash                                   # rubble, thrown on ahead
        for i in range(10):
            vx, vy = 60 + 34 * (i % 5), 150 + 26 * (i % 4)
            rx = st.mid + left + (i % 3) * 20 + vx * s
            ry = st.ground - (i // 3) * 24 - 12 - vy * s + 420 * s * s
            if ry < st.ground - 4:
                g.rect(st.screen, dark, (rx, ry, 14, 12))
                g.rect(st.screen, amber, (rx, ry, 14, 12), 2)
        if s < 0.3:
            st.burst(left + 10, 46, s / 0.3, amber)
            st.word("SMASHED", left + 30, 140, amber, 22)
    charging = charge <= p < charge + 0.25
    if charging:
        st.streaks(x, 30, st.pa.NEON_CYAN)
    st.runner(x, 0, 'dash' if charging else 'run')
    return charge <= p < charge + 0.2


REV_PRESS, REV_LANDED, REV_DASH = 1.0, 1.6, 2.3     # the key, the Phantom down ahead, the dash
REV_RUN = 12                                        # px/s the runner gains on it running: next to nothing
REV_DASH_SPEED = 620                                # ...and dashing


def reversal_path(p):
    """The Reversal's runner at *p* s: (x, dashing, struck).  Running alone barely gains on the
    Phantom (REVERSAL_GAIN_PX); it is a dash that reaches it."""
    if p < REV_LANDED:
        return -40.0, False, False
    if p < REV_DASH:
        return -40 + REV_RUN * (p - REV_LANDED), False, False
    x = -40 + REV_RUN * (REV_DASH - REV_LANDED) + REV_DASH_SPEED * (p - REV_DASH)
    end = 140 - TOUCH_PX
    return min(x, end), x < end, x >= end


def _reversal(st, p):
    pa = st.pa
    st.floor()
    press, landed = REV_PRESS, REV_LANDED
    rx, dashing, struck = reversal_path(p)
    full = min(1.0, p / press)
    st.bar(0, 142, full if p < press else max(0.0, 1 - (p - press) / pa.REVERSAL_S), pa.NEON_YELLOW if p < press else FLEE[1], 120)
    st.word("REVERSAL METER" if p < press else "THE CHASE IS TURNED", 0, 166, (170, 180, 210), 16)
    if p < press:
        st.phantom(-190 + 40 * p)
    elif p < landed:
        k = (p - press) / (landed - press)              # thrown out ahead, over your head
        st.phantom(-150 + 290 * k, 96 * math.sin(math.pi * k), flee=True)
    elif not struck:
        st.phantom(140, 0, flee=True, flip=False)
        st.word("IT FLEES", 140, 104, FLEE[1], 18)
    else:
        s = p - (REV_DASH + (140 - TOUCH_PX - reversal_path(REV_DASH)[0]) / REV_DASH_SPEED)
        st.phantom(140 + 90 * min(1.0, s / 0.4), 30 * math.sin(math.pi * min(1.0, s / 0.4)), flee=True,
                   alpha=max(0, int(255 * (1 - s / 0.8))) if s < 0.8 else 0)
        if s < 0.4:
            st.burst(140, 34, s / 0.4, pa.NEON_YELLOW)
        st.word(f"STRIKE 1 OF {pa.REVERSAL_STRIKES}", 100, 124, pa.NEON_YELLOW, 22)
    if press <= p < press + 0.3:
        st.burst(-40, 34, (p - press) / 0.3, FLEE[1])
    if dashing:
        st.streaks(rx, 30, pa.NEON_CYAN)
    st.runner(rx, 0, 'dash' if dashing else 'run')
    return press <= p < press + 0.2


def _p_sprint(st, p):
    pa = st.pa
    st.floor()
    st.runner(140)
    start, end = 0.6, 2.2
    if p < start:
        x, tank = -220 + 30 * p, 1.0
    elif p < end:
        x, tank = -202 + 150 * (p - start), 1 - (p - start) / pa.VERSUS_SPRINT_S
        st.streaks(x, 20, pa.NEON_RED)
    else:
        x, tank = 38 + 20 * (p - end), 1 - (end - start) / pa.VERSUS_SPRINT_S + 0.25 * (p - end)
    st.phantom(x)
    st.bar(x, 84, tank, (255, 70, 110))
    st.word("SPRINT TANK", x, 110, (255, 150, 170), 16)
    return start <= p < end


def _p_pounce(st, p):
    st.floor()
    crouch, lunge, land = 0.9, 1.05, 1.3
    if p < crouch:
        st.runner(80)
        st.phantom(-120 + 90 * p)
    elif p < lunge:
        st.runner(80)
        st.phantom(-39, 0, stretch=(1.12, 0.8))
        st.word("CROUCH", -39, 96, (255, 150, 170), 16)
    elif p < land:
        k = (p - lunge) / (land - lunge)
        st.runner(80)
        st.streaks(-39 + 86 * k, 24, st.pa.NEON_RED)
        st.phantom(-39 + 86 * k, 16 * math.sin(math.pi * k), stretch=(1.1, 0.94))
    else:
        s = p - land
        if s < 0.6:
            st.runner(80, 0, 'run', max(20, int(200 * (1 - s / 0.6))))
        st.phantom(47)
        st.caught(70, s)
    return crouch <= p < crouch + 0.14


def _p_jump(st, p):
    return _double_jump_scene(st, st.t, True)


def _p_eye(st, p):
    st.floor()
    st.phantom(-170)
    st.runner(-40)
    k = 2 * math.pi * p / PERIODS['p_eye']
    ex, ey = 80 + 105 * math.sin(k), 74 + 46 * math.sin(2 * k + 1)
    st.eye(ex, ey)
    st.word("YOUR EYE", ex, ey + 42, EYE_RGB, 18)
    return True


def _p_wall(st, p):
    pa = st.pa
    st.floor()
    left, width, height = P_WALL
    rx, lift, px = p_wall_path(p)
    if p >= P_WALL_CAST:
        if p < P_WALL_UP:                               # its outline rises first: the tell
            st.wall(left, width, height, rise=(p - P_WALL_CAST) / (P_WALL_UP - P_WALL_CAST), solid=False)
        else:
            st.wall(left, width, height)
    if p < P_WALL_UP:
        st.eye(left + width / 2, 14)
    st.bar(-150, 142, 1 - (pa.VERSUS_WALL_COST / pa.VERSUS_DREAD_MAX if p >= P_WALL_CAST else 0), DREAD_RGB, 90)
    st.word("DREAD", -150, 166, DREAD_RGB, 16)
    if lift > 0:
        st.word("THEY HAVE TO GO OVER", rx, 166, (170, 180, 210), 16)
    st.phantom(px)
    st.runner(rx, lift)
    return P_WALL_CAST <= p < P_WALL_CAST + 0.18


def _p_strike(st, p):
    pa = st.pa
    st.floor()
    rx, slowed, px = p_strike_path(p)
    hit_x = -150 + 110 * P_STRIKE_LAND
    if p < P_STRIKE_LAND:
        tell = (p - P_STRIKE_CAST) / (P_STRIKE_LAND - P_STRIKE_CAST)
        st.eye(hit_x, 34, ring=46 - 36 * tell if tell >= 0 else None)
        if p < P_STRIKE_CAST:
            st.word("WHERE THEY WILL BE", hit_x, 96, EYE_RGB, 16)
    elif p < P_STRIKE_LAND + 0.18:
        cx = int(st.mid + hit_x)
        st.gfx.line(st.screen, (255, 90, 90), (cx, st.area.y), (cx, st.ground - 30), 5)
        st.gfx.line(st.screen, pa.WHITE, (cx, st.area.y), (cx, st.ground - 30), 2)
        st.burst(hit_x, 34, (p - P_STRIKE_LAND) / 0.18, (255, 90, 90))
    pips, lost = 5, p >= P_STRIKE_LAND                   # their pips: a hit takes one
    for i in range(pips):
        gone = lost and i == pips - 1
        st.gfx.rect(st.screen, (60, 50, 70) if gone else (255, 80, 200), (st.area.right - 24 - i * 16, st.area.y + 12, 11, 11), border_radius=3)
    st.bar(-150, 142, 1 - (pa.VERSUS_STRIKE_COST / pa.VERSUS_DREAD_MAX if p >= P_STRIKE_CAST else 0), DREAD_RGB, 90)
    st.word("DREAD", -150, 166, DREAD_RGB, 16)
    st.phantom(px)
    st.runner(rx)
    if slowed:
        st.word("SLOWED", rx, 100, (255, 255, 120), 18)
    return P_STRIKE_CAST <= p < P_STRIKE_CAST + 0.18


def _p_blink(st, p):
    pa = st.pa
    st.floor()
    rx, caught = p_blink_path(p)
    was = -240 + 70 * min(p, P_BLINK_CAST)
    if p < P_BLINK_LAND:
        st.eye(P_BLINK_X, 30)
    if p < P_BLINK_CAST:
        st.phantom(was)
    elif p < P_BLINK_LAND:
        fade = (p - P_BLINK_CAST) / (P_BLINK_LAND - P_BLINK_CAST)
        st.phantom(was, alpha=max(0, int(255 * (1 - fade * 2))))            # gone from here...
        st.phantom(P_BLINK_X, flip=True, alpha=int(60 + 90 * fade))         # ...and its outline there first
    else:
        st.phantom(P_BLINK_X, flip=True)
        if p - P_BLINK_LAND < 0.3:
            st.burst(P_BLINK_X, 34, (p - P_BLINK_LAND) / 0.3, DREAD_RGB)
    st.bar(-150, 142, 1 - (pa.VERSUS_BLINK_COST / pa.VERSUS_DREAD_MAX if p >= P_BLINK_CAST else 0), DREAD_RGB, 90)
    st.word("DREAD", -150, 166, DREAD_RGB, 16)
    if caught:
        meet = (P_BLINK_X - TOUCH_PX + 170) / 100
        st.runner(rx, 0, 'run', max(20, int(200 * (1 - (p - meet) / 0.5))))
        st.caught(P_BLINK_X - 20, p - meet)
    else:
        st.runner(rx)
    return P_BLINK_CAST <= p < P_BLINK_CAST + 0.18


def _p_turn(st, p):
    st.floor()
    rx, px, turned, caught = p_turn_path(p)
    st.phantom(px, flip=turned)
    if caught:
        meet = (171 + 130 * P_TURN_AT + 160 - TOUCH_PX) / 230
        st.runner(rx, 0, 'run', max(20, int(200 * (1 - (p - meet) / 0.5))))
        st.caught((rx + px) / 2, p - meet)
    else:
        st.runner(rx)
        if turned:
            st.streaks(px + 60, 22, st.pa.NEON_RED)
    return turned and not caught


SCENES = {'jump': _jump, 'double_jump': _double_jump, 'jet': _jet, 'dash': _dash, 'perfect_dash': _perfect_dash,
          'holdback': _holdback, 'shoot': _shoot, 'trap': _trap, 'breakthrough': _breakthrough, 'reversal': _reversal,
          'p_sprint': _p_sprint, 'p_pounce': _p_pounce, 'p_jump': _p_jump, 'p_eye': _p_eye, 'p_wall': _p_wall,
          'p_strike': _p_strike, 'p_blink': _p_blink, 'p_turn': _p_turn}
# the input a scene presses, where it is not the whole of the move's (a trap's throw, a combo's parts)
STAGE_INPUTS = {'double_jump': [('act', 'jump')], 'p_jump': [('act', 'jump')]}


def draw_scene(game, pa, move, area, t):
    """*move* happening in *area* at time *t*, clipped to it, with its input lit as it is pressed."""
    gfx, screen = pa.gfx, pa.screen
    gfx.set_clip(screen, area)
    st = Stage(game, pa, area, pa.NEON_CYAN, t)
    pressed = SCENES[move.key](st, t % PERIODS[move.key])
    gfx.set_clip(screen, area)                          # (a borrowed scene clears the clip itself)
    if pressed is not None:
        row = tokens(game, pa, STAGE_INPUTS.get(move.key, move.inputs))
        h = 26
        w = glyphs.row_width(pa, row, h)
        cap = pygame.Rect(area.x + 12, area.y + 10, w, h)
        layer = gfx.surface((w + 2, h + 2), pygame.SRCALPHA)
        glyphs.draw_row(pa, layer, row, 0, 0, h)
        if not pressed:
            layer.set_alpha(95)                         # dim until the scene presses it
        gfx.blit(screen, layer, cap.topleft)
        if pressed:
            glyphs.pulse_ring(pa, screen, cap, t)
    gfx.set_clip(screen, None)


# ---- the screen -----------------------------------------------------------------------------------

def open_list(game, pa, back):
    """Open the move list; *back* is the state it returns to."""
    game._moves_return = back
    game._moves_tab = getattr(game, '_moves_tab', 'runner')
    game._moves_at = getattr(game, '_moves_at', 0)
    game.state = pa.STATE_MOVES


def current(game, pa):
    """(the tab's moves, the index of the one shown)."""
    listed = moves(game, pa, game._moves_tab)
    game._moves_at = max(0, min(len(listed) - 1, game._moves_at))
    return listed, game._moves_at


def tab_rect(pa, i):
    x = LIST_X
    for _, name in TABS[:i]:
        x += pa.text_surface(name, TAB_PX, pa.WHITE).get_width() + TAB_GAP
    return pygame.Rect(x, TAB_Y, pa.text_surface(TABS[i][1], TAB_PX, pa.WHITE).get_width(), TAB_H)


def row_rect(i):
    return pygame.Rect(LIST_X, LIST_TOP + i * ROW_H, LIST_W, ROW_H - 4)


def panel_layout(game, pa, move):
    """Where the panel's parts go: {'stage': Rect, 'what': [(line, y)], 'use_y': y, 'use': [(line, y)],
    'bottom': y}.  Its words are wrapped to the panel, so a longer key name or figure cannot push
    a line off it."""
    room = PANEL_W - 40
    stage = pygame.Rect(PANEL_X + 12, PANEL_TOP + 98, PANEL_W - 24, STAGE_H)
    y = stage.bottom + 14
    what = []
    for line in game._wrap(move.what, TEXT_PX, room):
        what.append((line, y))
        y += TEXT_LINE
    use_y = y + 8
    y = use_y + 26
    use = []
    for line in game._wrap(move.use, TEXT_PX, room):
        use.append((line, y))
        y += TEXT_LINE
    return {'stage': stage, 'what': what, 'use_y': use_y, 'use': use, 'bottom': y}


def draw(game, pa):
    gfx, screen, text = pa.gfx, pa.screen, pa.text_surface
    game.menu.draw_page(screen, chase=False)
    game.menu.draw_heading(screen, "MOVE LIST", "EVERY MOVE, AND WHEN TO USE IT")
    hover = pa.mouse_pos()
    for i, (tab, name) in enumerate(TABS):              # the tabs, as the shop's: words, the open one underlined
        r, on = tab_rect(pa, i), tab == game._moves_tab
        label = text(name, TAB_PX, pa.WHITE if on or r.collidepoint(hover) else pa.MenuSystem.ROW_IDLE)
        gfx.blit(screen, label, (r.x, r.y + (r.h - label.get_height()) // 2 - 2))
        if on:
            gfx.rect(screen, pa.NEON_CYAN, (r.x, r.bottom - 2, r.w, 2))
    listed, at = current(game, pa)
    for i, move in enumerate(listed):                   # the list: a name, and what to press
        r, hot = row_rect(i), i == at
        lit = hot or r.collidepoint(hover)
        if hot:
            gfx.blit(screen, pa.edge_glow(r.width, r.height, pa.NEON_CYAN, 60), r.topleft)
            gfx.rect(screen, pa.NEON_CYAN, (r.x, r.y + 4, 4, r.height - 8))
        name = text(move.name, 24, pa.WHITE if lit else pa.MenuSystem.ROW_IDLE)
        gfx.blit(screen, name, (r.x + 20, r.y + (r.height - name.get_height()) // 2))
        row = tokens(game, pa, move.inputs)
        h = 28
        w = glyphs.row_width(pa, row, h)
        if w <= r.width - name.get_width() - 60:        # (a long combination is in the panel, whole)
            layer = gfx.surface((w + 2, h + 2), pygame.SRCALPHA)
            glyphs.draw_row(pa, layer, row, 0, 0, h)
            if not lit:
                layer.set_alpha(190)
            gfx.blit(screen, layer, (r.right - w - 12, r.y + (r.height - h) // 2))
    move = listed[at]
    lay = panel_layout(game, pa, move)
    gfx.rect(screen, pa.NEON_CYAN, (PANEL_X, PANEL_TOP + 8, 3, lay['bottom'] - PANEL_TOP - 8))     # the shop's plate
    gfx.blit(screen, text(move.name, 32, pa.WHITE), (PANEL_X + 20, PANEL_TOP + 12))
    glyphs.draw_row(pa, screen, tokens(game, pa, move.inputs), PANEL_X + 20, PANEL_TOP + 54, 32)
    stage = lay['stage']
    gfx.rect(screen, (10, 12, 24), stage, border_radius=8)
    draw_scene(game, pa, move, stage, pygame.time.get_ticks() / 1000)
    gfx.rect(screen, (36, 44, 70), stage, 1, border_radius=8)
    for line, y in lay['what']:
        gfx.blit(screen, text(line, TEXT_PX, (215, 215, 230)), (PANEL_X + 20, y))
    gfx.blit(screen, text("USE IT", 20, pa.NEON_YELLOW), (PANEL_X + 20, lay['use_y']))
    for line, y in lay['use']:
        gfx.blit(screen, text(line, TEXT_PX, (215, 215, 230)), (PANEL_X + 20, y))
    pad_on = on_pad(game)
    game._draw_back_strip([("LEFT / RIGHT", "RUNNER / PHANTOM"), ("D-PAD" if pad_on else "UP / DOWN", "CHOOSE"),
                           (pa.pad.label('b', game.input.pad_family()) if pad_on else "ESC", "BACK")])


def handle_key(game, pa, key):
    listed, at = current(game, pa)
    if key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
        names = [t for t, _ in TABS]
        to = names.index(game._moves_tab) + (-1 if key in (pygame.K_LEFT, pygame.K_a) else 1)
        if 0 <= to < len(names):
            game._moves_tab, game._moves_at = names[to], 0
            game.sound.play('click')
    elif key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
        game._moves_at = (at + (-1 if key in (pygame.K_UP, pygame.K_w) else 1)) % len(listed)
        game.sound.play('click')


def handle_click(game, pa, pos):
    for i, (tab, _) in enumerate(TABS):
        if tab_rect(pa, i).inflate(16, 12).collidepoint(pos) and tab != game._moves_tab:
            game._moves_tab, game._moves_at = tab, 0
            game.sound.play('click')
            return
    listed, _ = current(game, pa)
    for i in range(len(listed)):
        if row_rect(i).collidepoint(pos):
            game._moves_at = i
            game.sound.play('click')
            return
