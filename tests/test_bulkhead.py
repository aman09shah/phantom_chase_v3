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


def test_climbing_a_bulkhead_pays():
    """The ledge was marked as where a reward for climbing would go, and none ever went.

    A coin over every step and a line along the ledge: the climb's pay, which the
    smash gives up for the time it saves -- and what the street's cleared chunk loses.
    """
    w, placed = _street(2, chunks=120)
    assert placed
    for ledge in (p for p in w.platforms if getattr(p, 'lure', False)):
        x0 = ledge.x - g.BULKHEAD_STEPS * g.BULKHEAD_STEP_W
        for i in range(g.BULKHEAD_STEPS):
            top = g.GROUND_Y - (i + 1) * g.BULKHEAD_STEP_RISE
            left = x0 + i * g.BULKHEAD_STEP_W
            assert any(left <= c.x <= left + g.BULKHEAD_STEP_W and top - 60 < c.y < top
                       for c in w.coins), f"no coin over step {i + 1} of the bulkhead at {x0}"
        on_ledge = [c for c in w.coins if ledge.x <= c.x <= ledge.x + ledge.width and ledge.y - 60 < c.y < ledge.y]
        assert len(on_ledge) >= 2, f"the ledge at {ledge.x} pays {len(on_ledge)}"


def test_nothing_stands_on_a_bulkhead_ledge():
    """A wall up there blocked the climb's reward, and sat on the coins that are it."""
    w, placed = _street(2, chunks=300)
    for ledge in (p for p in w.platforms if getattr(p, 'lure', False)):
        on = [o for o in w.obstacles if o.active and ledge.x <= o.x <= ledge.x + ledge.width
              and o.get_rect().bottom == ledge.y]
        assert not on, f"a wall on the ledge at {ledge.x}"


@pytest.mark.parametrize("diff", [0, 6, 12])
def test_bulkheads_come_about_every_140_m(diff):
    """One every ~100 m was too often: a wall to deal with every few seconds, at any speed."""
    _, placed = _street(diff, chunks=400)
    gaps = [b - a for a, b in zip(placed, placed[1:])]
    mean = sum(gaps) / len(gaps)
    assert 7.0 <= mean <= 11.0, f"one every {mean:.1f} chunks at difficulty {diff}"


def test_every_bulkhead_ledge_holds_a_charge_cell_and_the_world_is_built_as_before():
    """The climb paid six coins, two more than the street it stands on: smashing through was
    always worth more, and the ledge was a choice nobody had to make.  A charge cell up there
    puts the Reversal nearer for the runner who climbs; the one who smashes trips the Phantom.
    It takes nothing from the world's random stream, so every street is laid out as it was."""
    w, placed = _street(2, chunks=120)
    ledges = [p for p in w.platforms if getattr(p, 'lure', False)]
    assert ledges
    for ledge in ledges:
        cells = [u for u in w.powerups if u.ptype == 'surge' and ledge.x <= u.x <= ledge.x + ledge.width]
        assert len(cells) == 1, f"the ledge at {ledge.x} has {len(cells)} cells"
        assert ledge.y - 60 < cells[0].y < ledge.y
    random.seed(1)
    plain = g.InfiniteWorldGenerator()
    plain.speed_factor = g.speed_factor(3.0)
    plain.allowed_obstacle_types = ['barrier', 'hazard']
    for c in range(3, 123):
        plain.generate_chunk(c)
    assert [(o.x, o.height) for o in plain.obstacles] == [(o.x, o.height) for o in w.obstacles]


def test_a_charge_cell_fills_the_reversal_s_meter():
    from phantom.runner import make_sim
    from phantom.nulls import Keys
    sim = make_sim({**g.STARTER_LOADOUT, **g.SUPER_LOADOUT}).reset(seed=3)
    p = sim.player
    cell = g.PowerUp(p.world_x + 4, p.y - p.height // 2, 'surge', 0, rng=g._NoPhase)
    sim.world.powerups.append(cell)
    sim.step(1 / 60, Keys())
    assert cell.collected and sim.super_charge == g.BULKHEAD_SURGE
