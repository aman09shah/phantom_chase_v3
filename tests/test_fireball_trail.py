"""The blaster's shot leaves a trail you can see, as it does in the shop's preview."""

import pytest

from phantom.headless import game

pg = game.pygame


def _drawn(is_player, frames=10):
    ball = game.Fireball(600, 200, -1, is_player)
    for _ in range(frames):
        ball.update()
    surf = game.gfx.surface((game.WIDTH, 400))
    surf.fill((0, 0, 0))
    ball.draw(surf, 0)
    return ball, surf


def _lit(surf, x, y):
    return max(surf.get_at((x, y))[:3]) > 60


@pytest.mark.parametrize("is_player", [True, False])
def test_the_trail_is_one_unbroken_tail(is_player):
    """It was eight dots a whole move apart, at most 4 px across: you saw the ball, not a shot."""
    ball, surf = _drawn(is_player)
    head = int(ball.x)
    behind = range(head + ball.radius, head + 90)        # it flies left: the tail is to the right
    assert all(_lit(surf, x, int(ball.y)) for x in behind)


def test_the_trail_is_thick_near_the_ball_and_thins_away_from_it():
    ball, surf = _drawn(True)
    y = int(ball.y)

    def thickness(x):
        return sum(_lit(surf, x, yy) for yy in range(y - 20, y + 21))

    near, far = thickness(int(ball.x) + 20), thickness(int(ball.x) + 85)
    assert near >= 9 and 0 < far < near
