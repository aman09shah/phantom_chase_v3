"""The bulkhead (Breakthrough's wall): it keeps coming however fast the run gets, and its drop lands clear."""

import random

import pytest

from phantom.headless import game as g


def _street(diff, chunks=300, seed=1):
    """A world generated at the speed *diff* is played at, with walls and spikes allowed."""
    random.seed(seed)
    w = g.InfiniteWorldGenerator()
    w.speed_factor = g.speed_factor(diff + 1.0)
    w.allowed_obstacle_types = ['barrier', 'hazard']
    placed = []
    for c in range(3, 3 + chunks):
        before = len(w.lures)
        w.generate_chunk(c)
        if len(w.lures) > before:
            placed.append(c)
    return w, placed


@pytest.mark.parametrize("diff", [0, 4, 8, 12])
def test_bulkheads_keep_coming_however_fast_the_run(diff):
    """They stopped altogether past difficulty 6: the wall and its landing had to fit
    one chunk, and the landing grows with the speed."""
    _, placed = _street(diff)
    assert len(placed) >= 300 * g.BULKHEAD_MIN_SHARE, (diff, len(placed))


@pytest.mark.parametrize("diff", [0, 8, 12])
def test_a_bulkheads_drop_lands_on_clear_street(diff):
    """Past the ledge the street stays whole and empty for a landing, even into the next chunk."""
    random.seed(5)
    w = g.InfiniteWorldGenerator()
    w.speed_factor = g.speed_factor(diff + 1.0)
    w.allowed_obstacle_types = ['barrier', 'hazard']
    checked = 0
    for c in range(3, 200):
        w.generate_chunk(c)
        w.generate_chunk(c + 1)            # the chunk its landing runs into
        for left, right in list(w.keep_clear):
            for gl, gr in w.gaps:
                assert gr <= left or gl >= right, ("gap in a landing", (left, right), (gl, gr))
            for o in w.obstacles:
                if o.y == g.GROUND_Y and not o.breakable:
                    assert not left <= o.x <= right, ("obstacle in a landing", (left, right), o.x)
            checked += 1
    assert checked
