"""The Phantom: figures from its sheet, by what it is doing and what state it is in."""

import pytest

from phantom.headless import game
from phantom_chase import figures, sprites

pg = game.pygame


def _pixels(frame):
    return pg.image.tobytes(frame, "RGBA")


def _opaque(surface, x, y):
    return surface.get_at((int(x), int(y))).a > 128


def _enemy(**state):
    e = game.ChaserEnemy(300, 500)
    e.on_ground, e.vx = True, 5.0
    for k, v in state.items():
        setattr(e, k, v)
    return e


def test_a_frame_is_made_once():
    assert sprites.phantom_frame('run', 3) is sprites.phantom_frame('run', 3)


def test_the_body_is_where_it_catches_you():
    """What you see is what catches you: its middle, and from the road to over the top of its box."""
    e, filled = game.ChaserEnemy(0, 0), []
    for i in range(sprites.PHANTOM_FRAMES):
        frame = sprites.phantom_frame('run', i)
        ax, ay = sprites.ANCHOR_X, sprites.ANCHOR_Y
        filled.append(sum(_opaque(frame, x, y) for x in range(ax - e.width // 2, ax + e.width // 2) for y in range(ay - e.height, ay))
                      / (e.width * e.height))
        assert -12 <= frame.get_bounding_rect(min_alpha=128).bottom - ay <= 4, i
    assert min(filled) > 0.4 and sum(filled) / len(filled) > 0.5, filled


def test_the_wind_up_crouches_it():
    """The tell for every move it has: it has to be seen going down, not only its eye flaring."""
    tops = [sprites.phantom_top('tell', i) for i in range(figures.count('phantom', 'tell'))]
    assert tops == sorted(tops, reverse=True) and tops[0] - tops[-1] > 15
    assert sprites.crouch_step(0.0) == 0 and sprites.crouch_step(1.0) == len(tops) - 1 == sprites.PHANTOM_CROUCH_STEPS - 1


def test_every_frame_of_its_stride_differs():
    assert len({_pixels(sprites.phantom_frame('run', f)) for f in range(sprites.PHANTOM_FRAMES)}) == sprites.PHANTOM_FRAMES


def test_its_feet_keep_to_the_street_it_covers():
    """Its stride went by a clock, and slid whenever it sped up or fell back."""
    e = _enemy(world_x=0.0)
    e._keep_step()
    for _ in range(40):
        e.world_x += sprites.PHANTOM_CYCLE_PX / 80
        e._keep_step()
    assert e.stride == pytest.approx(0.5)
    was, e.world_x = e.stride, e.world_x + 500      # thrown somewhere by a rift: not run
    e._keep_step()
    assert e.stride == was


@pytest.mark.parametrize("state, move", [
    ({}, 'run'), ({'vx': 0.0}, 'idle'), ({'stunned': 30}, 'stun'), ({'airborne': 9, 'vy': -5}, 'air'),
    ({'touchdown': 5}, 'land'), ({'surge': 1.3}, 'burst')])
def test_the_move_drawn_is_what_it_is_doing(state, move):
    assert _enemy(**state)._move(1.0)[0] == move
    assert _enemy(**state)._move(1.0, tell=0.5)[0] == 'tell'


@pytest.mark.parametrize("colour", figures.PHANTOM_COLOURS)
def test_every_state_is_told_apart_in_every_colour(colour):
    """Rage, a stun, a flight and stealth each change how it is played: none may look like another."""
    states = (None, 'rage', 'stunned', 'afraid', 'shadow')
    looks = [pg.surfarray.array3d(sprites.phantom_frame('run', 0, s, colour=colour)).astype(int) for s in states]
    for i, a in enumerate(looks):
        for j, b in enumerate(looks[:i]):
            assert (abs(a - b).sum(axis=2) > 60).sum() > 400, (colour, states[i], states[j])
    ghost = sprites.phantom_frame('run', 0, 'veil', 140, colour=colour)
    assert 0 < pg.surfarray.array_alpha(ghost).max() <= 140


def test_it_is_one_of_a_small_set_of_looks():
    """Its states pulse: stepped, they bake a handful of frames and not thousands."""
    for flags in ({}, {'rage_active': True}, {'current_ability': 'stealth'}, {'stunned': 20}):
        assert len({_enemy(**flags)._look(t / 60) for t in range(600)}) <= 2


def test_its_eye_is_on_its_head_in_every_frame_and_turns_with_it():
    for move, (_, n, _loops) in figures.sheet('phantom').moves.items():
        for i in range(n):
            x, y = sprites.phantom_eye(move, i)
            assert _opaque(sprites.phantom_frame(move, i), sprites.ANCHOR_X + x, sprites.ANCHOR_Y + y), (move, i)
            assert sprites.phantom_eye(move, i, flip=True) == (-x, y)


def test_every_state_draws():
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
