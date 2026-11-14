"""THE MOVE LIST (Aman, 14 November: "add a move list for both phantom and player, keys with the
moves' name and its actual preview in a screen ... a description of the move, its use case (like
hold back before electrified gate to switch it off)"), and its inputs drawn as glyphs ("use
controller inputs like these to show the move controls instead of plain text").

A scene is a claim about a move.  Where the claim rests on a path -- the jump clears its wall,
the gate is off when the runner reaches it -- the path is checked here; that every scene draws
and moves is a floor, not a judgement of how it looks (that was done by looking at the frames).
"""

import pygame
import pytest

from phantom.headless import game
from phantom_chase import glyphs, movelist
from test_versus_game import FakePad

pg = game.pygame
WHO = ('runner', 'phantom')
ALL = [(who, key) for who, keys in (
    ('runner', ['jump', 'double_jump', 'jet', 'dash', 'perfect_dash', 'holdback', 'shoot', 'trap', 'breakthrough',
                'reversal']),
    ('phantom', ['p_sprint', 'p_pounce', 'p_jump', 'p_eye', 'p_wall', 'p_strike', 'p_blink', 'p_turn'])) for key in keys]


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.input.last_device = "keyboard"
    return shell


def key(k):
    return pg.event.Event(pg.KEYDOWN, key=k, mod=0, unicode="", scancode=0)


def _on_pad(g, name="Xbox Controller"):
    g.input.joysticks[3] = FakePad(name)
    g.input.last_device = 'pad'


def _move(g, who, key_):
    return next(m for m in movelist.moves(g, game, who) if m.key == key_)


# ---- what is listed -------------------------------------------------------------------------

def test_both_sides_moves_are_listed_each_with_a_scene_and_a_period(g):
    listed = [(who, m.key) for who in WHO for m in movelist.moves(g, game, who)]
    assert listed == ALL
    for _, key_ in listed:
        assert key_ in movelist.SCENES and key_ in movelist.PERIODS


@pytest.mark.parametrize('who,key_', ALL)
def test_every_move_says_what_it_does_and_when_to_use_it(g, who, key_):
    move = _move(g, who, key_)
    assert move.name and len(move.what) > 20 and len(move.use) > 20 and move.inputs


def test_the_reversal_says_it_is_the_dash_that_runs_the_phantom_down(g):
    """Running alone barely gains on it (REVERSAL_GAIN_PX): "Run into it" was the old hunt, where
    it was caught three times without doing anything."""
    move = _move(g, 'runner', 'reversal')
    said = (move.what + " " + move.use).lower()
    assert "dash" in said and "readies" in said


def test_holding_back_says_it_switches_a_laser_gate_off(g):
    assert "laser gate" in _move(g, 'runner', 'holdback').use and "switches off" in _move(g, 'runner', 'holdback').use


def test_the_figures_are_tuning_s(g, monkeypatch):
    assert f"{game.VERSUS_SPRINT_S:g} s" in _move(g, 'phantom', 'p_sprint').what
    assert str(game.VERSUS_BLINK_COST) in _move(g, 'phantom', 'p_blink').what
    monkeypatch.setattr(game, 'VERSUS_BLINK_COST', 77)
    assert "77" in _move(g, 'phantom', 'p_blink').what


def test_the_dash_s_recharge_is_the_level_the_player_owns(g):
    g.owned_abilities['dash'] = len(game.DASH_COOLDOWN_BY_LEVEL)
    best = game.seconds_text(game.DASH_COOLDOWN_BY_LEVEL[-1])
    assert best in _move(g, 'runner', 'dash').what


# ---- the inputs, as glyphs --------------------------------------------------------------------

def test_a_keyboard_player_is_shown_their_own_keys(g):
    g.input.bindings['jump'] = pg.K_z
    assert movelist.tokens(g, game, _move(g, 'runner', 'jump').inputs) == [('key', 'Z')]
    assert movelist.tokens(g, game, _move(g, 'runner', 'reversal').inputs) == [('key', game.key_label(game.SUPER_KEY))]


def test_a_pad_player_is_shown_their_pad_s_buttons(g):
    _on_pad(g)
    assert movelist.tokens(g, game, _move(g, 'runner', 'jump').inputs) == [('pad', 'a', 'xbox')]
    assert movelist.tokens(g, game, _move(g, 'runner', 'holdback').inputs) == ["HOLD", ('pad', 'ls_left', 'xbox')]
    assert movelist.tokens(g, game, _move(g, 'phantom', 'p_eye').inputs) == [('pad', 'rs', 'xbox')]
    g.input.pad_bindings['jump'] = 'y'
    assert movelist.tokens(g, game, _move(g, 'runner', 'jump').inputs) == [('pad', 'y', 'xbox')]


def test_a_playstation_pad_gets_its_own_family(g):
    _on_pad(g, "PS5 Controller")
    assert movelist.tokens(g, game, _move(g, 'runner', 'jump').inputs) == [('pad', 'a', 'playstation')]


@pytest.mark.parametrize('token,kind', [
    (('pad', 'a', 'xbox'), 'face'), (('pad', 'rt', 'xbox'), 'trigger'), (('pad', 'lb', 'xbox'), 'bumper'),
    (('pad', 'ls_left', 'xbox'), 'stick'), (('pad', 'rs', 'xbox'), 'stick'), (('pad', 'dpad_up', 'xbox'), 'dpad'),
    (('pad', 'start', 'xbox'), 'pill'), (('key', 'SPACE'), 'key'), (('key', 'LEFT'), 'arrow_key'),
    (('mouse',), 'mouse'), ("HOLD", 'word')])
def test_each_input_has_a_glyph_of_its_own_shape(token, kind):
    assert glyphs.kind_of(token) == kind


@pytest.mark.parametrize('token', [('pad', c, f) for c in game.pad.CONTROLS for f in ('xbox', 'playstation', 'nintendo')]
                         + [('key', 'SPACE'), ('key', 'LEFT SHIFT'), ('key', 'LEFT'), ('mouse',), "HOLD"])
def test_every_glyph_draws_inside_its_own_width(token):
    h = 32
    w = glyphs.width_of(game, token, h)
    layer = game.gfx.surface((w + 40, h + 40), pygame.SRCALPHA)
    assert glyphs.draw(game, layer, token, 20, 20, h) == w
    box = layer.get_bounding_rect()
    assert box.w > 4 and box.h > 4, token                                   # something was drawn...
    assert box.x >= 16 and box.right <= 20 + w + 5 and box.y >= 16 and box.bottom <= 20 + h + 4, (token, box)


def test_an_xbox_a_and_b_are_told_apart_by_colour(g):
    def colour(control):
        layer = game.gfx.surface((40, 40), pygame.SRCALPHA)
        glyphs.draw(game, layer, ('pad', control, 'xbox'), 4, 4, 32)
        return tuple(pygame.Surface.get_at(layer, (int(8 * game.gfx.scale), int(20 * game.gfx.scale))))[:3]
    assert colour('a') != colour('b')


# ---- the scenes' claims -----------------------------------------------------------------------------

def _samples(period, n=240):
    return [period * i / n for i in range(n)]


def test_the_jump_clears_its_wall(g):
    left, width, height = movelist.JUMP_WALL
    over = [lift for x, lift in map(movelist.jump_path, _samples(movelist.PERIODS['jump'])) if left - 20 <= x <= left + width + 20]
    assert over and min(over) > height


def test_the_dash_is_on_as_it_crosses_the_spikes(g):
    crossing = [dashing for x, dashing in map(movelist.dash_path, _samples(movelist.PERIODS['dash']))
                if movelist.DASH_SPIKES <= x <= movelist.DASH_SPIKES + 60]
    assert crossing and all(crossing)


def test_holding_back_on_the_strip_has_the_gate_off_when_the_runner_reaches_it(g):
    path = [movelist.holdback_path(p) for p in _samples(movelist.PERIODS['holdback'])]
    assert path[0][2]                                               # live as the scene opens
    first_held = next(x for x, held, _ in path if held)
    assert movelist.GATE_STRIP[0] <= first_held <= movelist.GATE_STRIP[1]      # held on the strip
    at_gate = [live for x, _, live in path if movelist.GATE_X - 30 <= x <= movelist.GATE_X + 20]
    assert at_gate and not any(at_gate)                              # off as they go through
    assert path[-1][2]                                               # and re-armed behind them


def test_the_wall_is_up_before_the_runner_reaches_it_and_they_go_over(g):
    left, width, height = movelist.P_WALL
    for p in _samples(movelist.PERIODS['p_wall']):
        rx, lift, px = movelist.p_wall_path(p)
        if left - 16 <= rx <= left + width + 16:
            assert p > movelist.P_WALL_UP and lift > height, p
    end = movelist.PERIODS['p_wall'] - 0.01                          # back on the street, past it
    gap_before = movelist.p_wall_path(1.5)[0] - movelist.p_wall_path(1.5)[2]
    gap_after = movelist.p_wall_path(end)[0] - movelist.p_wall_path(end)[2]
    assert movelist.p_wall_path(end)[1] == 0
    assert gap_after < gap_before                                    # the Phantom gained


def test_the_strike_lands_on_the_runner_and_the_phantom_closes_while_they_are_slowed(g):
    rx, slowed, px = movelist.p_strike_path(movelist.P_STRIKE_LAND)
    assert slowed and abs(rx - (-150 + 110 * movelist.P_STRIKE_LAND)) < 1
    end = movelist.P_STRIKE_LAND + movelist.P_STRIKE_SLOW - 0.01
    rx2, _, px2 = movelist.p_strike_path(end)
    assert rx2 - px2 < rx - px


def test_the_reversal_s_runner_barely_gains_running_and_strikes_it_in_a_dash(g):
    path = [(p, *movelist.reversal_path(p)) for p in _samples(movelist.PERIODS['reversal'])]
    first = next(i for i, (p, rx, dashing, struck) in enumerate(path) if struck)
    assert path[first - 1][2]                                        # it is a dash that reaches it
    ran = [(p, rx) for p, rx, dashing, struck in path[:first] if not dashing and p >= movelist.REV_LANDED]
    assert ran[-1][0] - ran[0][0] > 0.4 and ran[-1][1] - ran[0][1] < 20     # running a while gains little
    assert movelist.reversal_path(movelist.PERIODS['reversal'] - 0.01)[2]   # ...and it stays struck


def test_turning_back_meets_the_runner(g):
    path = [movelist.p_turn_path(p) for p in _samples(movelist.PERIODS['p_turn'])]
    assert not path[0][2] and path[0][1] > path[0][0]                # ahead of them, facing on
    caught = [(rx, px) for rx, px, turned, c in path if c]
    assert caught and all(abs(px - rx) <= movelist.TOUCH_PX + 1 for rx, px in caught)


def test_the_blink_s_runner_stops_where_the_phantom_landed(g):
    rx, caught = movelist.p_blink_path(movelist.PERIODS['p_blink'] - 0.01)
    assert caught and abs(movelist.P_BLINK_X - rx - movelist.TOUCH_PX) < 1


@pytest.mark.parametrize('who,key_', ALL)
def test_every_scene_draws_and_moves(g, who, key_):
    """A floor: a scene that is blank, or the same at every moment, shows no move."""
    move = _move(g, who, key_)
    area = pygame.Rect(600, 200, 532, movelist.STAGE_H)
    frames = []
    for i in range(4):
        game.screen.fill((0, 0, 0))
        movelist.draw_scene(g, game, move, area, movelist.PERIODS[key_] * (i + 0.5) / 4)
        shot = game.gfx.subsurface(game.screen, area).copy()
        assert shot.get_bounding_rect().w > 60, (key_, i)
        frames.append(pygame.image.tobytes(shot, 'RGB'))
    assert len(set(frames)) == 4, key_
    above = game.gfx.subsurface(game.screen, pygame.Rect(0, 0, game.WIDTH, 190))    # and nothing of it above the stage
    assert not any(pygame.image.tobytes(above, 'RGB'))


@pytest.mark.parametrize('who,key_', [w for w in ALL if w[1] not in ('jet', 'trap')])
def test_the_input_on_the_stage_is_pressed_at_some_moment_and_not_at_every_one(g, who, key_):
    move = _move(g, who, key_)
    area = pygame.Rect(600, 200, 532, movelist.STAGE_H)
    st = movelist.Stage(g, game, area, game.NEON_CYAN, 0.0)
    pressed = []
    for p in _samples(movelist.PERIODS[key_], 60):
        st.t = p
        pressed.append(bool(movelist.SCENES[key_](st, p)))
    assert any(pressed), key_
    assert key_ == 'p_eye' or not all(pressed), key_                # (the Eye is always being moved)


# ---- the screen ---------------------------------------------------------------------------------

def test_it_opens_from_the_guide_with_enter_and_goes_back_there(g):
    g.open_guide()
    g.handle_event(key(pg.K_RETURN))
    assert g.state == game.STATE_MOVES
    g.draw()
    g.handle_event(key(pg.K_ESCAPE))
    assert g.state == game.STATE_GUIDE


def test_the_guide_has_a_row_for_it_to_click(g):
    g.open_guide()
    g.draw()
    row = g._guide_moves_rect()
    assert row.top >= g._guide_index_rows()[-1].bottom and row.bottom < game.HEIGHT - 62
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=row.center))
    assert g.state == game.STATE_MOVES


def test_it_opens_from_a_paused_run_and_goes_back_to_the_pause(g):
    assert list(g.pause_menu.buttons) == ['resume', 'restart', 'moves', 'settings', 'menu']
    g.start_game()
    g.state = game.STATE_PAUSED
    g.pause_menu.activate('moves')
    assert g.state == game.STATE_MOVES
    g.draw()
    g.handle_event(key(pg.K_ESCAPE))
    assert g.state == game.STATE_PAUSED


def test_left_and_right_change_sides_and_up_and_down_the_move(g):
    g.open_moves()
    assert g._moves_tab == 'runner' and g._moves_at == 0
    g.handle_event(key(pg.K_DOWN))
    assert movelist.current(g, game)[1] == 1
    g.handle_event(key(pg.K_UP))
    g.handle_event(key(pg.K_UP))
    assert g._moves_at == len(movelist.moves(g, game, 'runner')) - 1         # round to the last
    g.handle_event(key(pg.K_RIGHT))
    assert g._moves_tab == 'phantom' and g._moves_at == 0
    g.handle_event(key(pg.K_RIGHT))
    assert g._moves_tab == 'phantom'
    g.handle_event(key(pg.K_LEFT))
    assert g._moves_tab == 'runner'


def test_a_click_picks_a_move_or_a_side(g):
    g.open_moves()
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=movelist.row_rect(3).center))
    assert g._moves_at == 3
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=movelist.tab_rect(game, 1).center))
    assert g._moves_tab == 'phantom'


def test_the_screen_shows_the_move_s_name_its_words_and_use_it(g, monkeypatch):
    drawn, real = [], game.text_surface
    monkeypatch.setattr(game, 'text_surface', lambda text, *a, **k: drawn.append(str(text)) or real(text, *a, **k))
    g.open_moves()
    g._moves_at = 5                                                  # HOLD BACK
    g.draw()
    said = " ".join(drawn)
    assert "HOLD BACK" in drawn and "USE IT" in drawn and "laser gate" in said


@pytest.mark.parametrize('device', ['keyboard', 'pad', 'playstation'])
@pytest.mark.parametrize('who,key_', ALL)
def test_every_move_s_panel_fits_the_page(g, who, key_, device):
    if device != 'keyboard':
        _on_pad(g, "PS5 Controller" if device == 'playstation' else "Xbox Controller")
    move = _move(g, who, key_)
    lay = movelist.panel_layout(g, game, move)
    assert lay['bottom'] <= movelist.PAGE_BOTTOM, (key_, lay['bottom'])
    room = movelist.PANEL_W - 40
    for line, _ in lay['what'] + lay['use']:
        assert game.text_surface(line, movelist.TEXT_PX, (255, 255, 255)).get_width() <= room, line
    row = movelist.tokens(g, game, move.inputs)
    assert glyphs.row_width(game, row, 32) <= room, (key_, device)


def test_the_list_fits_between_the_tabs_and_the_key_strip(g):
    longest = max(len(movelist.moves(g, game, who)) for who in WHO)
    assert movelist.row_rect(longest - 1).bottom <= movelist.PAGE_BOTTOM
    assert movelist.row_rect(0).top >= movelist.TAB_Y + movelist.TAB_H
    assert movelist.row_rect(0).right < movelist.PANEL_X
