"""The runner: figures from the sheets of assets/characters, by what it is doing (phantom_chase/sprites.py)."""

import numpy as np
import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom_chase import figures, sprites

pg = game.pygame
LOOKS = [(runner, colour) for runner in figures.RUNNERS for colour in figures.RUNNER_COLOURS]


def _pixels(frame):
    return pg.image.tobytes(frame, "RGBA")


def _body(who, move, i):
    """The body's box in a frame, from the feet and in the game's pixels: its scarf and its edge left out."""
    s = figures.sheet(who)
    numbers = s.numbers(move, i, False)
    loose = [0] + [n for stuff in ('scarf', 'rim', 'ink') for n in range(s.info['stuff'][stuff][0], sum(s.info['stuff'][stuff]))]
    ys, xs = np.nonzero(~np.isin(numbers, loose))
    x, y = s.box[2:]
    return [v / figures.ART for v in (xs.min() - x, xs.max() - x, ys.min() - y, ys.max() - y)]


def test_a_frame_is_made_once():
    assert sprites.runner_frame("run", 3) is sprites.runner_frame("run", 3)


@pytest.mark.parametrize("who", ['hair', 'hood', 'cowl'])
def test_every_frame_of_the_stride_differs(who):
    frames = {_pixels(figures.frame(who, 'default', 'run', f)) for f in range(sprites.RUNNER_FRAMES)}
    assert len(frames) == figures.count(who, 'run') == sprites.RUNNER_FRAMES


@pytest.mark.parametrize("who", ['hair', 'hood', 'cowl'])
def test_what_you_see_is_what_gets_hit(who):
    """Its head is at the top of its 30 x 50 box and its feet on the bottom of it, near enough, on
    its feet and in a jump; only a somersault and the crouch of a dash are smaller than the box."""
    p = game.Player(0, 0)
    for move in ('run', 'aimf', 'aimb', 'idle', 'air', 'airf', 'airb', 'hurt', 'hover'):
        for i in range(figures.count(who, move)):
            left, right, top, feet = _body(who, move, i)
            assert -p.height - 12 <= top <= -p.height + 2, (move, i, top)
            assert -10 <= feet <= 6, (move, i, feet)
            assert left < -p.width / 3 and right > p.width / 3, (move, i, left, right)
    for i in range(figures.count(who, 'dash')):
        assert _body(who, 'dash', i)[2] > -p.height + 6


@pytest.mark.parametrize("state, move", [
    ({}, 'run'), ({'vx': 0.0}, 'idle'), ({'land_squash': 4}, 'land'), ({'dash_timer': 6}, 'dash'),
    ({'aiming': 9, 'aim': -1}, 'aimb'), ({'aiming': 9, 'aim': 1}, 'aimf'), ({'recoil': 9}, 'hurt'),
    ({'on_ground': False, 'vy': -9}, 'air'), ({'on_ground': False, 'vy': 5, 'aiming': 9, 'aim': -1}, 'airb'),
    ({'on_ground': False, 'vy': -9, 'somersault': 12}, 'flip'), ({'on_ground': False, 'vy': 2, 'jet': 1.0}, 'hover')])
def test_the_move_drawn_is_what_the_runner_is_doing(state, move):
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    p.on_ground, p.vx, p.vy = True, 5.0, 0.0
    for k, v in state.items():
        setattr(p, k, v)
    drawn, i = sprites.runner_move(p, 1.0)
    assert drawn == move
    sprites.runner_frame(drawn, i)


def test_a_double_jump_turns_it_over_once_and_a_hit_knocks_it_back():
    sim = make_sim()
    sim.reset(seed=4)
    p, moves, turn = sim.player, [], []
    p.can_double_jump = True
    for f in range(75):
        sim.step(1 / 60, Keys({pg.K_SPACE} if 30 <= f < 42 or 46 <= f < 58 else ()))
        move, i = sprites.runner_move(p, 0)
        moves.append(move)
        if move == 'flip':
            turn.append(i)
    assert 'flip' not in moves[:46] and 'air' in moves[31:46]           # the first jump is a jump
    assert turn == sorted(turn) and turn[0] <= 1 and turn[-1] >= figures.count('hair', 'flip') - 2
    p.dash_timer = p.invincible = p.shield_timer = 0
    p.take_hit(1, 'spikes')
    assert sprites.runner_move(p, 0)[0] == 'hurt'


@pytest.mark.parametrize("look", LOOKS)
def test_every_look_has_every_move(look):
    for move in figures.sheet(figures.sheet_name(*look)).moves:
        assert sprites.runner_frame(move, 0, look=look).get_bounding_rect().h > 20, move


def test_no_two_looks_are_the_same_picture():
    assert len({_pixels(sprites.runner_frame('run', 0, look=look)) for look in LOOKS}) == len(LOOKS)


def test_a_power_up_is_seen_on_it_in_every_colour():
    for look in LOOKS:
        plain = sprites.runner_frame('run', 0, look=look)
        for tint in (((110, 200, 255), 0.85), (game.NEON_YELLOW, 1.0), (game.WHITE, 0.75)):
            a, b = (pg.surfarray.array3d(s).astype(int) for s in (plain, sprites.runner_frame('run', 0, tint=tint, look=look)))
            assert (abs(a - b).sum(axis=2) > 60).sum() > 90, (look, tint)


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}, {"recoil": 8},
                  {"somersault": 9}, {"aiming": 9}, {"skin_color": 'gold'}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)
