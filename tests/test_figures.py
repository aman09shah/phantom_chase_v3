"""The figures worn in place of the droid and the Phantom (phantom_chase/looks.py, figures.py): what each is
drawn doing, that it is where it is hit and catches, and that a state is told apart in every colour."""

import numpy as np
import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom_chase import figures, looks

pg = game.pygame
RUNNERS = [tuple(key.split(':')) for key in looks.RUNNERS if key != looks.DROID and not key.startswith('bot:')]
COLOURS = [key for key in looks.PHANTOMS if key != looks.PHANTOM and not key.startswith('kin:')]
SHADOW = ('hair', 'default')


@pytest.fixture(autouse=True)
def worn(monkeypatch):
    monkeypatch.setattr(looks, 'HIDDEN', ())
    looks.wear('hair:default', 'default')
    yield
    looks.wear()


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


def _opaque(surface, x, y):
    return surface.get_at((int(x), int(y))).a > 128


def _enemy(**state):
    e = game.ChaserEnemy(300, 500)
    e.on_ground, e.vx = True, 5.0
    for k, v in state.items():
        setattr(e, k, v)
    return e


@pytest.mark.parametrize("who", ['hair', 'hood', 'cowl', 'drawn'])
def test_every_frame_of_the_stride_differs(who):
    frames = {_pixels(figures.frame(who, 'teal' if who == 'drawn' else 'default', 'run', f)) for f in range(looks.RUNNER_FRAMES)}
    assert len(frames) == figures.count(who, 'run') == looks.RUNNER_FRAMES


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
    drawn, i = looks.runner_move(p, 1.0)
    assert drawn == move
    looks.runner_frame(drawn, i)


def test_a_double_jump_turns_it_over_once_and_a_hit_knocks_it_back():
    sim = make_sim()
    sim.reset(seed=4)
    p, moves, turn = sim.player, [], []
    p.can_double_jump = True
    for f in range(75):
        sim.step(1 / 60, Keys({pg.K_SPACE} if 30 <= f < 42 or 46 <= f < 58 else ()))
        move, i = looks.runner_move(p, 0)
        moves.append(move)
        if move == 'flip':
            turn.append(i)
    assert 'flip' not in moves[:46] and 'air' in moves[31:46]           # the first jump is a jump
    assert turn == sorted(turn) and turn[0] <= 1 and turn[-1] >= figures.count('hair', 'flip') - 2
    p.dash_timer = p.invincible = p.shield_timer = 0
    p.take_hit(1, 'spikes')
    assert looks.runner_move(p, 0)[0] == 'hurt'


@pytest.mark.parametrize("look", RUNNERS)
def test_every_look_has_every_move(look):
    for move in figures.sheet(figures.sheet_name(*look)).moves:
        assert looks.runner_frame(move, 0, look=look).get_bounding_rect().h > 20, move


def test_no_two_looks_are_the_same_picture():
    assert len({_pixels(looks.runner_frame('run', 0, look=look)) for look in RUNNERS}) == len(RUNNERS)


def test_a_power_up_is_seen_on_it_in_every_colour():
    for look in RUNNERS:
        plain = looks.runner_frame('run', 0, look=look)
        for tint in (((110, 200, 255), 0.85), (game.NEON_YELLOW, 1.0), (game.WHITE, 0.75)):
            a, b = (pg.surfarray.array3d(s).astype(int) for s in (plain, looks.runner_frame('run', 0, tint=tint, look=look)))
            assert (abs(a - b).sum(axis=2) > 60).sum() > 90, (look, tint)


def test_the_player_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    p = game.Player(game.SPAWN_X, game.SPAWN_Y)
    for setup in ({}, {"on_ground": False, "vy": -9}, {"on_ground": False, "vy": 5}, {"dash_timer": 6, "state": "dash"},
                  {"land_squash": 4}, {"shield_timer": 100}, {"speed_boost_timer": 100}, {"invincible": 3}, {"recoil": 8},
                  {"somersault": 9}, {"aiming": 9}, {"seat_rgb": (255, 200, 50)}):
        for k, v in setup.items():
            setattr(p, k, v)
        p.draw(surface, 0, 1.0)


def test_the_body_is_where_it_catches_you():
    """What you see is what catches you: its middle, and from the road to over the top of its box."""
    e, filled = game.ChaserEnemy(0, 0), []
    for i in range(looks.PHANTOM_FRAMES):
        frame = looks.phantom_frame('run', i)
        ax, ay = looks.PHANTOM_AX, looks.PHANTOM_AY
        filled.append(sum(_opaque(frame, x, y) for x in range(ax - e.width // 2, ax + e.width // 2) for y in range(ay - e.height, ay))
                      / (e.width * e.height))
        assert -12 <= frame.get_bounding_rect(min_alpha=128).bottom - ay <= 4, i
    assert min(filled) > 0.4 and sum(filled) / len(filled) > 0.5, filled


def test_the_wind_up_crouches_it():
    """The tell for every move it has: it has to be seen going down, not only its eye flaring."""
    tops = [looks.phantom_top('tell', i) for i in range(figures.count('phantom', 'tell'))]
    assert tops == sorted(tops, reverse=True) and tops[0] - tops[-1] > 15


def test_every_frame_of_its_stride_differs():
    assert len({_pixels(looks.phantom_frame('run', f)) for f in range(looks.PHANTOM_FRAMES)}) == looks.PHANTOM_FRAMES


def test_its_feet_keep_to_the_street_it_covers():
    """Its stride went by a clock, and slid whenever it sped up or fell back."""
    e = _enemy(world_x=0.0)
    e._keep_step()
    for _ in range(40):
        e.world_x += looks.PHANTOM_CYCLE_PX / 80
        e._keep_step()
    assert e.stride == pytest.approx(0.5)
    was, e.world_x = e.stride, e.world_x + 500      # thrown somewhere by a rift: not run
    e._keep_step()
    assert e.stride == was


@pytest.mark.parametrize("state, move", [
    ({}, 'run'), ({'vx': 0.0}, 'idle'), ({'stunned': 30}, 'stun'), ({'airborne': 9, 'vy': -5}, 'air'),
    ({'touchdown': 5}, 'land'), ({'surge': 1.3}, 'burst')])
def test_the_move_drawn_is_what_it_is_doing(state, move):
    assert looks.phantom_move(_enemy(**state), 1.0)[0] == move
    assert looks.phantom_move(_enemy(**state), 1.0, tell=0.5)[0] == 'tell'


@pytest.mark.parametrize("colour", COLOURS)
def test_every_state_is_told_apart_in_every_colour(colour):
    """Rage, a stun, a flight and stealth each change how it is played: none may look like another."""
    states = (None, 'rage', 'stunned', 'afraid', 'shadow')
    drawn = [pg.surfarray.array3d(looks.phantom_frame('run', 0, s, colour=colour)).astype(int) for s in states]
    for i, a in enumerate(drawn):
        for j, b in enumerate(drawn[:i]):
            assert (abs(a - b).sum(axis=2) > 60).sum() > 400, (colour, states[i], states[j])
    ghost = looks.phantom_frame('run', 0, 'veil', 140, colour=colour)
    assert 0 < pg.surfarray.array_alpha(ghost).max() <= 140


def test_it_is_one_of_a_small_set_of_looks():
    """Its states pulse: stepped, they bake a handful of frames and not thousands."""
    for flags in ({}, {'rage_active': True}, {'current_ability': 'stealth'}, {'stunned': 20}):
        assert len({looks.phantom_state(_enemy(**flags), t / 60) for t in range(600)}) <= 2


def test_its_eye_is_on_its_head_in_every_frame_and_turns_with_it():
    for move, (_, n, _loops) in figures.sheet('phantom').moves.items():
        for i in range(n):
            x, y = looks.phantom_eye(move, i)
            assert _opaque(looks.phantom_frame(move, i), looks.PHANTOM_AX + x, looks.PHANTOM_AY + y), (move, i)
            assert looks.phantom_eye(move, i, flip=True) == (-x, y)


def test_the_phantom_draws_in_every_state():
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    states = [{}, {'rage_active': True}, {'phase_shift_active': True},
              {'current_ability': 'stealth', 'stealth_alpha': 30},
              {'current_ability': 'stealth', 'stealth_alpha': 200},
              {'phase_shift_active': True, 'ability_timer': 9_999},        # the rift, running
              {'phase_shift_active': True, 'ability_timer': game.PHASE_ERUPT_FRAMES + 10},    # its mark
              {'phase_shift_active': True, 'ability_timer': 2},            # coming up
              {'stunned': 4}, {'fleeing': 60}, {'is_echo': True}, {'getup': 8}, {'dodging': 5, 'dodge_from': (280, 500)},
              {'telegraph': 'rage', 'telegraph_timer': 10}]
    for state in states:
        for facing in (1, -1):
            enemy = _enemy(facing=facing, **state)
            for t in range(0, 120, 7):
                enemy.draw(surface, 0, t / 60)
