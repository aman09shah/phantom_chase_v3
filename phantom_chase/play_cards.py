"""The small live scenes on PLAY's cards: what each choice is, shown rather than said.

Aman's visuals list (item 24): the cards were paragraphs.  Each now has a scene of its own that
loops on its own clock (PERIODS), drawn with the move list's stage (movelist.Stage), and a line
or two of words:

    ROOKIE    the Phantom running its fixed path, the route it always takes dotted ahead of it
    HUNTER    the Phantom's eyes scanning, a beam sweeping over the droid and locking on
    TUTORIAL  the droid, hopping a block on a safe little course
    DAILY     a tear-off calendar: yesterday's page drops away to today's date

and on the HUNT page, where you are the Phantom:

    HUNT      the Phantom closing on a droid, crouching and pouncing; the droid is caught, and back
    LEARN     the Phantom's Eye: its ring closes on the droid, which jumps clear as it strikes
    RUNNERS   how many will run from you: that many droids, running
"""

import datetime
import math

import pygame

from phantom_chase.movelist import Stage
from phantom_chase.anim import in_quad, out_cubic

PERIODS = {'rookie': 3.2, 'hunter': 2.8, 'tutorial': 2.4, 'daily': 3.0, 'hunt': 2.8, 'learn': 3.0}
SCAN_RGB = (255, 60, 90)


# ---- ROOKIE: a fixed route ---------------------------------------------------------------------

ROOKIE_HOP = (-10, 40)              # the block it hops, every time: from, to (x off the middle)


def rookie_path(p, half):
    """(x, lift) of the Rookie Phantom *p* seconds into its loop: the same route every loop."""
    x = -half - 24 + (2 * half + 48) * p / PERIODS['rookie']
    a, b = ROOKIE_HOP[0] - 40, ROOKIE_HOP[1] + 30
    lift = 46 * math.sin(math.pi * (x - a) / (b - a)) if a < x < b else 0.0
    return x, lift


def _rookie(st, p):
    half = st.area.w / 2
    st.floor()
    gfx, screen = st.gfx, st.screen
    left, right = ROOKIE_HOP
    gfx.rect(screen, st.pa.PLATFORM_SIDE, (st.mid + left, st.ground - 22, right - left, 22))
    gfx.rect(screen, st.card, (st.mid + left, st.ground - 22, right - left, 3))
    x, lift = rookie_path(p, half)
    for i in range(40):                             # its route, dotted ahead of it: always this one
        q = i * PERIODS['rookie'] / 40
        dx, dl = rookie_path(q, half)
        if dx > x + 30:
            gfx.circle(screen, st.card, (int(st.mid + dx), int(st.ground - dl - 22)), 2)
    st.phantom(x, lift, k=1.0)


# ---- HUNTER: its eyes, scanning -------------------------------------------------------------------

def scan_angle(p):
    """Where the Hunter's gaze points *p* seconds in, in degrees below level: a sweep that
    settles on the droid for the last third."""
    u = p / PERIODS['hunter']
    if u < 0.62:
        return 18 * math.sin(u / 0.62 * 2 * math.pi) + 4
    return 6.0


def _hunter(st, p):
    pa, gfx, screen = st.pa, st.gfx, st.screen
    st.floor()
    k = 1.35
    fx = st.mid - st.area.w / 2 + 62
    feet = (fx, st.ground)
    pa.phantom_big(screen, feet, k, st.pframe, eyes=1.25)
    (bx, by), (ex, ey) = pa.eye_positions(0)
    eye = (fx + (bx + ex) / 2 * k, st.ground + (by + ey) / 2 * k)
    rx = st.area.w / 2 - 54
    st.runner(rx, 0, 'run', scale=0.9)
    a = math.radians(scan_angle(p))
    reach = st.area.right - eye[0]
    spread = math.radians(7)
    beam = [eye, (eye[0] + reach * math.cos(a - spread), eye[1] + reach * math.sin(a - spread)),
            (eye[0] + reach * math.cos(a + spread), eye[1] + reach * math.sin(a + spread))]
    layer = gfx.surface((st.area.w, st.area.h), pygame.SRCALPHA)
    local = [(x - st.area.x, y - st.area.y) for x, y in beam]
    gfx.polygon(layer, (*SCAN_RGB, 55), local)
    gfx.lines(layer, (*SCAN_RGB, 150), False, [local[1], local[0], local[2]], 1)
    gfx.blit(screen, layer, st.area.topleft)
    locked = p / PERIODS['hunter'] >= 0.62
    if locked:                                      # it has the droid: brackets close round it
        u = min(1.0, (p / PERIODS['hunter'] - 0.62) / 0.08)
        box = pygame.Rect(0, 0, 0, 0)
        box.size = (int(56 + 30 * (1 - out_cubic(u))), int(66 + 30 * (1 - out_cubic(u))))
        box.midbottom = (int(st.mid + rx), int(st.ground + 4 + 15 * (1 - out_cubic(u))))
        c = 12
        for (x, y), (dx, dy) in (((box.left, box.top), (1, 1)), ((box.right, box.top), (-1, 1)),
                                 ((box.left, box.bottom), (1, -1)), ((box.right, box.bottom), (-1, -1))):
            gfx.lines(screen, SCAN_RGB, False, [(x, y + dy * c), (x, y), (x + dx * c, y)], 2)


# ---- TUTORIAL: the droid on a safe course -------------------------------------------------------------

TUTORIAL_BLOCK = (-12, 34, 32)      # left, width, height


def tutorial_path(p, half):
    x = -half - 20 + (2 * half + 40) * p / PERIODS['tutorial']
    a, b = TUTORIAL_BLOCK[0] - 56, TUTORIAL_BLOCK[0] + TUTORIAL_BLOCK[1] + 40
    lift = 66 * math.sin(math.pi * (x - a) / (b - a)) if a < x < b else 0.0
    return x, lift


def _tutorial(st, p):
    st.floor()
    left, width, height = TUTORIAL_BLOCK
    st.gfx.rect(st.screen, st.pa.PLATFORM_SIDE, (st.mid + left, st.ground - height, width, height))
    st.gfx.rect(st.screen, st.card, (st.mid + left, st.ground - height, width, 3))
    x, lift = tutorial_path(p, st.area.w / 2)
    st.runner(x, lift, scale=1.6)


# ---- DAILY: today's page ---------------------------------------------------------------------------

def _page(st, rect, day, colour, angle=0.0, alpha=255):
    pa, gfx = st.pa, st.gfx
    page = gfx.surface(rect.size, pygame.SRCALPHA)
    page.fill((0, 0, 0, 0))
    w, h = rect.size
    gfx.rect(page, (236, 232, 222), (0, 0, w, h), border_radius=8)
    gfx.rect(page, colour, (0, 0, w, 30), border_top_left_radius=8, border_top_right_radius=8)
    month = pa.text_surface(day.strftime("%b").upper(), 22, (20, 14, 10))
    gfx.blit(page, month, (w // 2 - month.get_width() // 2, 15 - month.get_height() // 2))
    num = pa.text_surface(str(day.day), 58, (24, 22, 36))
    gfx.blit(page, num, (w // 2 - num.get_width() // 2, 30 + (h - 30) // 2 - num.get_height() // 2))
    gfx.rect(page, (40, 36, 50), (0, 0, w, h), 2, border_radius=8)
    if angle or alpha < 255:
        page = gfx.wrap(pygame.transform.rotozoom(page, angle, 1.0))
        page.set_alpha(alpha)
    gfx.blit(st.screen, page, (rect.centerx - page.get_width() // 2, rect.centery - page.get_height() // 2))


def _daily(st, p, today):
    colour = st.card
    rect = pygame.Rect(0, 0, 104, 112)
    rect.center = (int(st.mid), int(st.area.centery + 4))
    glow = 0.5 + 0.5 * math.sin(p / PERIODS['daily'] * 2 * math.pi)
    st.gfx.rect(st.screen, colour, rect.inflate(10, 10), 2 + int(glow * 1.5), border_radius=11)
    _page(st, rect, today, colour)
    for dx in (-26, 26):                            # the rings it hangs from
        st.gfx.circle(st.screen, (40, 36, 50), (rect.centerx + dx, rect.top + 4), 6)
        st.gfx.circle(st.screen, (200, 200, 215), (rect.centerx + dx, rect.top + 4), 6, 2)
    tear = 0.75                                     # yesterday's page drops off for the first of the loop
    if p < tear:
        u = p / tear
        hold = 0.3
        if u < hold:
            off = pygame.Rect(rect)
            _page(st, off, today - datetime.timedelta(days=1), colour, 0.0)
        else:
            v = (u - hold) / (1 - hold)
            off = rect.move(int(30 * v), int(150 * in_quad(v)))
            _page(st, off, today - datetime.timedelta(days=1), colour, -38 * out_cubic(v), int(255 * (1 - v)))


# ---- HUNT: you, the Phantom, catch one -------------------------------------------------------------

HUNT_BEATS = (0.40, 0.52, 0.66, 0.84)     # of the loop: it crouches, lunges, has it, and the droid is back


def hunt_beats(p):
    """(the Phantom's x off the middle, its stretch, whether the droid is there) *p* seconds in."""
    u = p / PERIODS['hunt']
    crouch, lunge, caught, back = HUNT_BEATS
    if u < crouch:
        return -150 + 90 * u / crouch, (1.0, 1.0), True
    if u < lunge:
        k = (u - crouch) / (lunge - crouch)
        return -60.0, (1.0 + 0.18 * k, 1.0 - 0.2 * k), True
    if u < caught:
        k = out_cubic((u - lunge) / (caught - lunge))
        return -60 + 120 * k, (1.25 - 0.25 * k, 0.85 + 0.15 * k), True
    return 60.0, (1.0, 1.0), u >= back


def _hunt(st, p):
    st.floor()
    x, stretch, droid = hunt_beats(p)
    u = p / PERIODS['hunt']
    if droid:
        st.runner(st.area.w / 2 - 44 if u >= HUNT_BEATS[3] else 70, 0, 'run', scale=0.95)
    st.phantom(x, 0, k=1.0, stretch=stretch)
    if HUNT_BEATS[2] <= u < HUNT_BEATS[3]:          # the catch: a ring where the droid was
        k = (u - HUNT_BEATS[2]) / (HUNT_BEATS[3] - HUNT_BEATS[2])
        st.gfx.circle(st.screen, st.card, (int(st.mid + 70), int(st.ground - 30)), int(12 + 40 * out_cubic(k)),
                      max(1, int(4 * (1 - k))))


# ---- LEARN: the street stops, a ghost shows the dash, and then it is made ---------------------------

LEARN_STOP, LEARN_GO = 0.12, 0.66       # of the loop: the bars are in between the two


def learn_beats(p):
    """(how far in the bars are, the ghost's x off the middle or None, the Phantom's x) *p* seconds in."""
    u = p / PERIODS['learn']
    bars = max(0.0, min(1.0, (u - LEARN_STOP) / 0.08, (LEARN_GO + 0.08 - u) / 0.08))
    if u < LEARN_GO:
        ghost = (u - LEARN_STOP - 0.08) / 0.23 % 1.0 if LEARN_STOP + 0.08 < u < LEARN_GO else None
        return bars, None if ghost is None else -70 + 90 * out_cubic(ghost), -70.0
    return bars, None, -70 + 90 * out_cubic(min(1.0, (u - LEARN_GO) / 0.1))


def _learn(st, p):
    st.floor()
    bars, ghost, x = learn_beats(p)
    st.runner(60, 0, scale=0.95)
    if ghost is not None:
        for i in range(4):
            y = int(st.ground - 14 - 11 * i)
            st.gfx.line(st.screen, st.card, (int(st.mid - 46), y), (int(st.mid + ghost), y), 2)
        st.gfx.circle(st.screen, st.card, (int(st.mid + ghost), int(st.ground - 30)), 7)
    st.phantom(x, 0, k=0.9)
    h = int(st.area.h * 0.16 * bars)
    if h:
        st.gfx.rect(st.screen, (4, 4, 10), (st.area.x, st.area.y, st.area.w, h))
        st.gfx.rect(st.screen, (4, 4, 10), (st.area.x, st.area.bottom - h, st.area.w, h))
    if p / PERIODS['learn'] > LEARN_GO + 0.1:
        k = min(1.0, (p / PERIODS['learn'] - LEARN_GO - 0.1) / 0.14)
        if k < 1:
            st.gfx.circle(st.screen, st.card, (int(st.mid + 60), int(st.ground - 28)), int(12 + 40 * out_cubic(k)), max(1, int(4 * (1 - k))))


SCENES = {'rookie': _rookie, 'hunter': _hunter, 'tutorial': _tutorial, 'hunt': _hunt, 'learn': _learn}


def draw(game, pa, which, area, t, colour, today=None):
    """*which* card's scene in *area* at time *t* (its own clock), clipped to it."""
    gfx, screen = pa.gfx, pa.screen
    gfx.set_clip(screen, area)
    st = Stage(game, pa, area, pa.NEON_CYAN, t)       # the droid in its own colours
    st.card = colour                                    # ...the scene's marks in the card's
    p = t % PERIODS[which]
    if which == 'daily':
        _daily(st, p, today or datetime.date.today())
    else:
        SCENES[which](st, p)
    gfx.set_clip(screen, None)
