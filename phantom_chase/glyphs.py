"""Input glyphs: a pad's buttons and a keyboard's keys drawn as what they look like, not spelt.

Aman, 14 November: "use controller inputs like these to show the move controls instead of plain
text for better comprehension" (a sheet of Xbox glyphs: coloured face buttons, LT/RT tabs, sticks
with an arrow, a D-pad with one arm lit).  They are drawn from shapes, as everything else in the
game is, so they are sharp at any window size and follow the player's own bindings and pad:
letters on an Xbox pad, the four shapes on a PlayStation one.

A *token* is what one glyph shows:

    ('pad', control, family)   a control by pad.py's names: 'a', 'rt', 'ls_left', 'rs', 'dpad_up'
    ('key', label)             a keyboard key by its label: 'SPACE', 'LEFT SHIFT', 'LEFT'
    ('mouse',)                 the mouse
    'HOLD'                     a plain word between glyphs

draw_row() lays a list of them out left to right and returns the width used.
"""

import math

import pygame

INK = (16, 18, 30)                  # what is written on a light button
PAPER = (236, 240, 250)             # a light button
RIM = (150, 162, 196)               # an outlined one
WORD_RGB = (170, 180, 210)          # the words between glyphs
XBOX_FACE = {'a': (112, 196, 62), 'b': (232, 76, 56), 'x': (52, 150, 236), 'y': (244, 186, 40)}
PS_FACE = {'a': (124, 170, 255), 'b': (255, 104, 104), 'x': (236, 140, 220), 'y': (96, 220, 170)}
ARROWS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}
KEY_ARROWS = {'LEFT': 'left', 'RIGHT': 'right', 'UP': 'up', 'DOWN': 'down'}
KEY_SHORT = {'LEFT SHIFT': 'SHIFT', 'RIGHT SHIFT': 'R SHIFT', 'LEFT CTRL': 'CTRL', 'RIGHT CTRL': 'R CTRL',
             'LEFT ALT': 'ALT', 'RIGHT ALT': 'R ALT', 'RETURN': 'ENTER'}
GAP = 8                             # between one glyph and the next
KEY_TEXT = 0.78                     # a key cap's label, as a share of its height: ENTER and ESC as
                                    # readable as the words beside them, not small print on a cap


def kind_of(token):
    """What shape a token is drawn as: 'word', 'face', 'trigger', 'bumper', 'stick', 'dpad',
    'pill', 'key', 'arrow_key' or 'mouse'."""
    if isinstance(token, str):
        return 'word'
    if token[0] == 'mouse':
        return 'mouse'
    if token[0] == 'key':
        return 'arrow_key' if token[1] in KEY_ARROWS else 'key'
    control = token[1]
    if control in ('a', 'b', 'x', 'y'):
        return 'face'
    if control in ('lt', 'rt'):
        return 'trigger'
    if control in ('lb', 'rb'):
        return 'bumper'
    if control.startswith('dpad'):
        return 'dpad'
    if control[:2] in ('ls', 'rs'):
        return 'stick'
    return 'pill'


def _text(pa, words, px, colour):
    return pa.text_surface(words, px, colour)


def _centre(pa, surface, surf, cx, cy):
    pa.gfx.blit(surface, surf, (int(cx - surf.get_width() / 2), int(cy - surf.get_height() / 2)))


def _triangle(pa, surface, colour, cx, cy, direction, size):
    dx, dy = ARROWS[direction]
    tip = (cx + dx * size, cy + dy * size)
    a = (cx - dx * size * 0.6 - dy * size * 0.8, cy - dy * size * 0.6 - dx * size * 0.8)
    b = (cx - dx * size * 0.6 + dy * size * 0.8, cy - dy * size * 0.6 + dx * size * 0.8)
    pa.gfx.polygon(surface, colour, [tip, a, b])


def width_of(pa, token, h):
    """How wide *token* is drawn at height *h*."""
    kind = kind_of(token)
    if kind == 'word':
        return _text(pa, token, int(h * 0.66), WORD_RGB).get_width()
    if kind in ('face', 'dpad'):
        return h
    if kind == 'stick':
        return h + (int(h * 0.36) if '_' in token[1] else 0)
    if kind == 'trigger':
        return int(h * 1.15)
    if kind == 'bumper':
        return int(h * 1.5)
    if kind == 'arrow_key':
        return h
    if kind == 'mouse':
        return int(h * 0.72)
    if kind == 'pill':
        return _text(pa, pa.pad.label(token[1], token[2]), int(h * 0.5), INK).get_width() + int(h * 0.7)
    label = _text(pa, KEY_SHORT.get(token[1], token[1]), int(h * KEY_TEXT), PAPER)
    return max(h, label.get_bounding_rect().w + int(h * 0.6))


def draw(pa, surface, token, x, y, h):
    """*token* with its top-left at (x, y), *h* tall; returns its width."""
    gfx, kind, w = pa.gfx, kind_of(token), width_of(pa, token, h)
    cx, cy, r = x + w / 2, y + h / 2, h / 2
    if kind == 'word':
        gfx.blit(surface, _text(pa, token, int(h * 0.66), WORD_RGB), (x, int(cy - h * 0.33) - 1))
    elif kind == 'face':
        control, family = token[1], token[2]
        if family == 'playstation':
            colour, s = PS_FACE[control], r * 0.44
            gfx.circle(surface, (30, 34, 52), (int(cx), int(cy)), int(r))
            gfx.circle(surface, RIM, (int(cx), int(cy)), int(r), 2)
            if control == 'a':                          # cross
                gfx.line(surface, colour, (cx - s, cy - s), (cx + s, cy + s), 3)
                gfx.line(surface, colour, (cx - s, cy + s), (cx + s, cy - s), 3)
            elif control == 'b':                        # circle
                gfx.circle(surface, colour, (int(cx), int(cy)), int(s * 1.15), 3)
            elif control == 'x':                        # square
                gfx.rect(surface, colour, (cx - s, cy - s, 2 * s, 2 * s), 3)
            else:                                       # triangle
                gfx.polygon(surface, colour, [(cx, cy - s * 1.2), (cx + s * 1.15, cy + s * 0.8),
                                              (cx - s * 1.15, cy + s * 0.8)], 3)
        else:
            letter = pa.pad.label(control, family)
            if family == 'xbox':
                gfx.circle(surface, XBOX_FACE[control], (int(cx), int(cy)), int(r))
                _centre(pa, surface, _text(pa, letter, int(h * 0.64), (255, 255, 255)), cx, cy)
            else:
                gfx.circle(surface, PAPER, (int(cx), int(cy)), int(r))
                _centre(pa, surface, _text(pa, letter, int(h * 0.64), INK), cx, cy)
    elif kind == 'trigger':                             # a tab, its outer shoulder rounded off
        left = token[1] == 'lt'
        big, small = int(h * 0.48), int(h * 0.14)
        gfx.rect(surface, PAPER, (x, y, w, h), border_top_left_radius=big if left else small,
                 border_top_right_radius=small if left else big, border_bottom_left_radius=small,
                 border_bottom_right_radius=small)
        _centre(pa, surface, _text(pa, pa.pad.label(token[1], token[2]), int(h * 0.52), INK), cx, cy + 1)
    elif kind == 'bumper':                              # a low bar
        top = y + int(h * 0.2)
        gfx.rect(surface, PAPER, (x, top, w, h - 2 * int(h * 0.2)), border_radius=int(h * 0.22))
        _centre(pa, surface, _text(pa, pa.pad.label(token[1], token[2]), int(h * 0.52), INK), cx, cy)
    elif kind == 'stick':
        control = token[1]
        push = control[3:] if '_' in control else None
        arrow = int(h * 0.36) if push else 0
        scx = x + r + (arrow if push == 'left' else 0)   # the cap, with room on the side it is pushed to
        rr, scy = r, cy
        if push in ('up', 'down'):                      # a smaller cap, and its arrow over or under it
            scx, rr = x + w / 2, r * 0.74
            scy = cy - ARROWS[push][1] * (r - rr)
        gfx.circle(surface, PAPER, (int(scx), int(scy)), int(rr * 0.92), 3)
        gfx.circle(surface, PAPER, (int(scx), int(scy)), int(rr * 0.6))
        _centre(pa, surface, _text(pa, control[0].upper(), int(h * 0.44 * rr / r), INK), scx, scy)
        if push in ('up', 'down'):
            _triangle(pa, surface, (255, 90, 110), scx, scy + ARROWS[push][1] * (rr + h * 0.1), push, h * 0.16)
        elif push:
            dx, dy = ARROWS[push]
            _triangle(pa, surface, (255, 90, 110), scx + dx * (r + arrow * 0.45), cy, push, h * 0.2)
        elif control in ('ls', 'rs'):                   # the whole stick: aimed any way
            for way in ARROWS:
                dx, dy = ARROWS[way]
                _triangle(pa, surface, PAPER, scx + dx * r * 0.98, cy + dy * r * 0.98, way, h * 0.09)
    elif kind == 'dpad':
        arm, way = h * 0.3, token[1][5:]
        gfx.rect(surface, PAPER, (cx - arm / 2, y + 1, arm, h - 2), border_radius=3)
        gfx.rect(surface, PAPER, (x + 1, cy - arm / 2, h - 2, arm), border_radius=3)
        if way in ARROWS:
            dx, dy = ARROWS[way]
            lit = pygame.Rect(0, 0, int(arm) if dx == 0 else int(r - 2), int(arm) if dy == 0 else int(r - 2))
            lit.center = (int(cx + dx * (r / 2)), int(cy + dy * (r / 2)))
            gfx.rect(surface, (255, 70, 90), lit, border_radius=3)
    elif kind == 'pill':
        gfx.rect(surface, PAPER, (x, y + int(h * 0.18), w, h - 2 * int(h * 0.18)), border_radius=int(h * 0.3))
        _centre(pa, surface, _text(pa, pa.pad.label(token[1], token[2]), int(h * 0.5), INK), cx, cy)
    elif kind == 'mouse':
        body = pygame.Rect(int(x), int(y + 1), int(w), int(h - 2))
        gfx.rect(surface, (30, 34, 52), body, border_radius=int(w * 0.45))
        gfx.rect(surface, PAPER, body, 2, border_radius=int(w * 0.45))
        gfx.line(surface, PAPER, (cx, y + 3), (cx, y + h * 0.42), 2)
        gfx.line(surface, PAPER, (x + 2, y + h * 0.42), (x + w - 3, y + h * 0.42), 2)
    else:                                               # a keycap
        cap = pygame.Rect(int(x), int(y), int(w), int(h))
        gfx.rect(surface, (30, 34, 52), cap, border_radius=6)
        gfx.rect(surface, (58, 66, 96), (cap.x, cap.bottom - 5, cap.w, 5), border_bottom_left_radius=6,
                 border_bottom_right_radius=6)
        gfx.rect(surface, PAPER, cap, 2, border_radius=6)
        if kind == 'arrow_key':
            _triangle(pa, surface, PAPER, cx, cy - 1, KEY_ARROWS[token[1]], h * 0.2)
        else:
            label = _text(pa, KEY_SHORT.get(token[1], token[1]), int(h * KEY_TEXT), PAPER)
            ink = label.get_bounding_rect()             # centred by its letters, not its line's descender room
            pa.gfx.blit(surface, label, (int(cx - ink.centerx), int(cy - 2.5 - ink.centery)))
    return w


def row_width(pa, tokens, h):
    return sum(width_of(pa, t, h) for t in tokens) + GAP * max(0, len(tokens) - 1)


def draw_row(pa, surface, tokens, x, y, h):
    """*tokens* left to right from (x, y); returns the width used."""
    at = x
    for token in tokens:
        at += draw(pa, surface, token, at, y, h) + GAP
    return at - GAP - x if tokens else 0


def pulse_ring(pa, surface, rect, t, colour=(0, 255, 255)):
    """A pressed input, said in light: a ring round *rect* that breathes."""
    k = 0.5 + 0.5 * math.sin(t * 14)
    pa.gfx.rect(surface, colour, rect.inflate(8 + int(4 * k), 8 + int(4 * k)), 2, border_radius=10)
