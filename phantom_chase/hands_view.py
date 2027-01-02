"""What a person's Phantom is shown, the same in HUNT and VERSUS: its moves' names, colours and buttons, which are
ready and which stands out, and what its own moves look like to it -- going under the street, where it would come
up, where an AMBUSH will put it.  The moves themselves are hands.py's; the modes' shells (hunt_game.py,
versus_game.py) call this for each Phantom they draw.
"""

import math

import pygame

from phantom_chase import draw as gfx
from phantom_chase import hands, hud, looks, ready
from phantom_chase.render import alpha_ellipse, alpha_rect
from phantom_chase.screen import WIDTH
from phantom_chase.tuning import (HUNT_AMBUSH_GONE_FRAMES, HUNT_KEPT_FRAMES, HUNT_RIFT_FRAMES, HUNT_RISE_FRAMES, PHANTOM_DRAWN, PHASE_ERUPT_HEIGHT,
                                  PHASE_ERUPT_STREET_WIDTH)

INK, WHITE = (8, 8, 20), (255, 255, 255)
RED, CYAN, GOLD, VIOLET, BLUE, ICE = ((255, 60, 90), (90, 235, 255), (255, 225, 110), (190, 110, 255), (95, 130, 255),
                                       (150, 215, 255))
ORANGE, PINK = (255, 150, 60), (255, 120, 205)
PLUNGE_FRAMES = 10                      # going under the street in a PHASE SHIFT
TRICKS = {'stealth': ("STEALTH", VIOLET), 'rage': ("RAGE", BLUE), 'phase_shift': ("PHASE SHIFT", ICE)}      # each the colour your body turns
POWERS = {'ambush': ("AMBUSH", ORANGE), 'split': ("SPLIT", PINK)}
BUTTON = (104, 124, 172)                # every move's, one colour: its picture and its name say which, and the one to press lights gold
NAMES = {move: (name, BUTTON) for move, (name, _) in {'dash': ("DASH", 0), 'shoot': ("SHOOT", 0), **TRICKS, **POWERS}.items()}
SLOT_NAMES = {'phase_shift': "PHASE"}    # on its slot in the HUD, which is narrow
BEST_HELD, BEST_STAYS = 70, 150          # frames the move that stands out stays so while it is ready: before a better one takes its
                                        # place, and with nothing better.  Half a second was gone before it was read

# ---- the buttons ------------------------------------------------------------------------------------------
# The keys and the pad's controls a move takes when its own is the player's for something else
SPARE_KEYS = (pygame.K_q, pygame.K_e, pygame.K_r, pygame.K_c, pygame.K_v, pygame.K_z, pygame.K_x, pygame.K_t, pygame.K_g)
PAD_OWN = {'stealth': 'lb', 'rage': 'rb', 'phase_shift': 'y', 'ambush': 'b', 'split': 'lt'}
PAD_SPARE = ('lb', 'rb', 'y', 'b', 'lt', 'rt', 'x', 'a', 'rs', 'ls', 'back')


def dealt(own, spare, taken):
    """*own*, {move: control}, with each that is *taken* given the first of *spare* nothing else is on."""
    out = {move: c for move, c in own.items() if c not in taken}
    for move in own:
        if move not in out:
            out[move] = next(c for c in spare if c not in taken and c not in out.values())
    return out


def pad_controls(pa, binds):
    """What each move is on, on a pad: {move: its controls, the one it is named by first}.  The four a
    player can bind stay where they put them; the others are on PAD_OWN, or the next one free.  (B is
    a runner's Breakthrough: a Phantom has none.)"""
    bound = binds.pad_bindings
    own = dealt(PAD_OWN, PAD_SPARE, set(bound.values()))
    taken = {*bound.values(), *own.values(), 'start'}
    return {**{move: (c,) for move, c in own.items()},
            **{action: (bound[action],) + tuple(c for c in pa.pad.PAD_EXTRAS[action] if c not in taken) for action in pa.ACTIONS}}


def key_controls(pa, binds):
    """The keys the moves a player cannot bind are on: their own, or the next one free: {move: key}."""
    return dealt({move: hands.KEYS[move][0] for move in PAD_OWN}, SPARE_KEYS,
                 {k for action in pa.ACTIONS for k in binds.keys_for(action)})


# ---- what is ready ---------------------------------------------------------------------------------------
class View:
    """One Phantom, as it is shown: when each move came back, what was pressed too soon, which move stands out."""

    def __init__(self):
        self.ready_at = {}                      # move: the tick it came back
        self.was_ready = set(hands.MOVES)
        self.not_yet = {}                       # move: the tick it was last pressed too soon
        self.stood_out = None, 0, 0             # the move that stands out, since when, and when it was last the best
        self.trick = None, 0                    # the trick running, and the longest it had to go
        self.dive = None                        # (tick, from how high): on its way under the street
        self.feet, self.under = 0.0, False      # where it stood, and whether it was under, a step ago

    def stepped(self, e, tick):
        """The sim has stepped: the moves that came back in it."""
        now = {move for move in hands.MOVES if hands.ready(e, move)}
        fresh = now - self.was_ready
        self.ready_at.update(dict.fromkeys(fresh, tick))
        self.not_yet.update(dict.fromkeys(self._too_soon(e), tick))
        self.was_ready = now
        if e.buried and not self.under:
            self.dive = (tick, self.feet)
        self.under, self.feet = e.buried, e.y
        return fresh

    def _too_soon(self, e):
        """The abilities pressed this step that were not back, nor about to be."""
        left, back = hands.clocks(e), hands.charges(e)
        return [move for move in PAD_OWN if move in getattr(e.pilot, 'asked', ()) and e.current_ability is None
                and move not in self.was_ready and (left[move] > HUNT_KEPT_FRAMES or move in POWERS and back[move] < 1)]

    def diving(self, tick):
        return self.dive is not None and tick - self.dive[0] < PLUNGE_FRAMES

    def best(self, e, p, tick):
        """The one move to stand out: what best beats a runner now, not changing its mind every frame."""
        best = next(iter(hands.answers(e, p)), None)
        move, since, right = self.stood_out         # which, since when, and when it was last the best
        if best == move:
            right = tick
        elif move is None or not hands.ready(e, move) or tick - (since if best else right) > (BEST_HELD if best else BEST_STAYS):
            move, since, right = best, tick, tick
        self.stood_out = move, since, right
        return move

    def _whole(self, e):
        """How long the trick running lasts, in frames."""
        if self.trick[0] != e.current_ability or e.ability_timer > self.trick[1]:
            self.trick = (e.current_ability, e.ability_timer)
        return self.trick[1]

    def moves(self, e, tick, over=False):
        """Its moves as the HUD shows them (hud.Move): how far back each is, and whether it answers now."""
        back, left, out = hands.charges(e), hands.clocks(e), []
        for move, (name, colour) in NAMES.items():
            name, share, running = SLOT_NAMES.get(move, name), back[move], move == e.current_ability and not over
            can = hands.ready(e, move) and not over
            if running:                         # what is left of it, draining
                share = min(1.0, e.ability_timer / max(1, self._whole(e)))
                if e.buried:                    # yours to end, and how long you have
                    name = "COME UP" if e.rise is None else "COMING UP"
                    share = getattr(e, 'rift_left', 0) / HUNT_RIFT_FRAMES if e.rise is None else 0.0
            at = self.ready_at.get(move)
            out.append(hud.Move(move, name, colour, share, can, running, left[move] / 60,
                                None if at is None or not can else (tick - at) / 60, tied=move == 'ambush'))
        return out

    def late(self, e, tick):
        """The moves pressed too soon and not back yet: {move: frames since}."""
        return {move: tick - at for move, at in self.not_yet.items() if not hands.ready(e, move)}


def draw_ready(screen, moves, best, late, key, e, cam_x, tick):
    """What it can do now, where its player looks: a line round it while its dash is ready, and one mark over its head."""
    if e.buried or e.stunned > 0 or e.gone or e.fleeing > 0:
        return
    x, y = (e.drawn_at() if e.glide is not None else (e.world_x, e.y))
    x, y = x - cam_x, y - e.drawn_h / 2
    if hands.ready(e, 'dash'):                  # as the droid has one for its own
        box = pygame.Rect(0, 0, *(round(n * PHANTOM_DRAWN) for n in (62, 66)))
        box.center = int(x), int(y) - 4
        gfx.rect(screen, INK, box.inflate(4, 4), 6, border_radius=16)
        gfx.rect(screen, WHITE if best == 'dash' and tick // 5 % 2 else RED, box, 3, border_radius=14)
    ready.draw_mark(screen, moves, best, late, key, (x, y))


# ---- its moves -------------------------------------------------------------------------------------------
def draw_dash(screen, e, cam_x):
    """The streaks of its dash."""
    x, feet = e.world_x - cam_x, e.y
    if e.pouncing:
        with gfx.grown(screen, PHANTOM_DRAWN, (x, feet)):
            for k in range(5):
                y = feet - 42 + 9 * k
                gfx.line(screen, RED, (x - e.facing * (22 + 6 * (k % 2)), y), (x - e.facing * (70 + 16 * (k % 3)), y), 3)


def draw_plunge(pa, screen, e, view, cam_x, t, tick):
    """Going under: down from where it was and into the street, light streaming off it."""
    at, high = view.dive
    k = (tick - at + 1) / PLUNGE_FRAMES
    x, y = e.world_x - cam_x, high + (e.y + e.height + 8 - high) * k * k
    gfx.set_clip(screen, pygame.Rect(0, 0, WIDTH, int(e.y) + 2))
    for i in range(5):
        sx, up = x - 20 + 10 * i, 50 + 22 * (i % 3)
        gfx.line(screen, ICE if i % 2 else WHITE, (sx, max(high - e.height, y - e.height - up * k)), (sx, y - 12), 3)
    with gfx.grown(screen, PHANTOM_DRAWN, (int(x), int(y))):
        if looks.phantom():
            looks.draw_rising(screen, (int(x), int(y)), 0.0, eye=False)
        else:
            fill, edge = e._palette(t)
            e._blit_sprite(screen, (int(x), int(y)), pa.phantom_frame(fill, edge, int(t * pa.PHANTOM_FPS) % pa.PHANTOM_FRAMES, 0, 0, False, looks.shade(), e._hold(t)))
    gfx.set_clip(screen, None)
    w = int(40 + 70 * k)
    gfx.blit(screen, alpha_ellipse(w // 4 * 4, 18, (*ICE, 150)), (x - w // 8 * 4, e.y - 9))


def draw_under(screen, e, cam_x, t):
    """It, under the street: its shadow and its eyes through it, and its claws cutting along the top."""
    x, y = e.world_x - cam_x, e.y
    for w, h, a in ((190, 40, 90), (130, 30, 150)):
        gfx.blit(screen, alpha_ellipse(w, h, (70, 20, 130, a)), (x - w / 2, y + 4))
    for side in (-1, 1):
        gfx.circle(screen, WHITE, (int(x + 12 + 9 * side), int(y + 17)), 4)
    for k in range(4):                      # four talons, one behind the other, never all up together
        up = 16 + 9 * math.sin(t / 4 + k * 1.7)
        cx = x + 44 - 17 * k
        gfx.polygon(screen, INK, [(cx - 12, y + 1), (cx + 4, y - up - 5), (cx + 9, y + 1)])
        gfx.polygon(screen, ICE, [(cx - 8, y), (cx + 3, y - up), (cx + 6, y)])
    for k in range(6):                      # the street torn open behind it
        far = 40 + 26 * k + t * 5 % 26
        gfx.line(screen, ICE, (x - far, y - 2), (x - far - 12, y - 2 - (14 - 2 * k) * abs(math.sin(k * 2.1 + t / 7))), 3)


def draw_aim(screen, e, p, cam_x):
    """Under the street: where it would be, against the runner as they run, if it came up now."""
    if not e.buried or hands.rising(e):
        return
    x = e.world_x + (e.vx - p.vx) * HUNT_RISE_FRAMES + getattr(e, 'rift_off', 0.0) - cam_x
    on, half = hands.under(e, p), PHASE_ERUPT_STREET_WIDTH // 2
    gfx.blit(screen, alpha_rect(2 * half, PHASE_ERUPT_HEIGHT, (*(WHITE if on else ICE), 70 if on else 40), 6), (x - half, e.y - PHASE_ERUPT_HEIGHT))
    for side in (-half, half):
        gfx.line(screen, WHITE if on else ICE, (x + side, e.y - PHASE_ERUPT_HEIGHT), (x + side, e.y), 4 if on else 2)


def draw_ambush(screen, e, p, platforms, cam_x):
    """Vanished for an AMBUSH: where it will be, drawing in on itself."""
    if not e.gone:
        return
    k = e.gone / HUNT_AMBUSH_GONE_FRAMES
    x, top = hands.ambush_spot(e, p, platforms)
    x -= p.vx * e.gone                      # as it stands to the runner: the street goes by under it
    for size in (30, 74):
        gfx.circle(screen, ORANGE, (int(x - cam_x), int(top - e.drawn_h / 2)), int(22 + size * k), 4)
    gfx.line(screen, ORANGE, (x - cam_x - 40, top), (x - cam_x + 40, top), 4)
