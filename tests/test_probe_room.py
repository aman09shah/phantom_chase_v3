"""tools/probe_room.py: the explorable-mode probe still runs, and its room stays reachable.

The probe is a question, not a feature -- is being hunted in a room tense? -- but an
unrunnable probe answers nothing, and the room's reachability is the finding that made
it work at all, so both are worth a guard.
"""

import importlib.util
import math
from pathlib import Path

import pytest

from phantom.headless import game

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def probe():
    spec = importlib.util.spec_from_file_location("probe_room", ROOT / "tools" / "probe_room.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _chase(probe, seconds):
    platforms = probe.build_room()
    you = probe.Walker(300, game.GROUND_Y)
    it = probe.Stalker(1400, game.GROUND_Y)
    shots, gaps = [], []
    for frame in range(int(seconds * 60)):
        you.step(probe._scripted(frame), platforms, shots)
        it.step(you, platforms)
        you.invincible = 1          # the chase is the subject here, not the damage
        gaps.append(abs(it.x - you.x))
    return you, it, gaps


def test_the_hunter_closes_on_you_and_keeps_you_honest(probe):
    # The shipped ChaserEnemy could not do this: pointed at a room it pinned itself
    # against the first pillar and stayed there while the player wandered freely.
    _you, _it, gaps = _chase(probe, seconds=30)
    assert gaps[0] > 900                       # it starts across the room
    assert min(gaps) < 60                      # ...reaches you
    assert sorted(gaps)[len(gaps) // 2] < 500  # ...and stays close rather than losing you


def test_no_part_of_the_room_is_out_of_its_reach(probe):
    # A jump clears about 140 px here, so anything taller seals the room off and
    # hands the player somewhere to stand and be safe.  Ledges must step, not tower.
    platforms = [p for p in probe.build_room() if not getattr(p, "ceiling", False)]
    tops = sorted({p.get_rect().top for p in platforms})
    floor = max(tops)
    reachable = {floor}
    for _ in range(len(tops)):                 # climb outwards from the floor
        reachable |= {t for t in tops if any(0 < stand - t <= 140 for stand in reachable)}
    assert set(tops) - reachable == set(), sorted(set(tops) - reachable)


def test_falling_in_the_pit_does_not_end_the_probe(probe):
    platforms = probe.build_room()
    you = probe.Walker(1650, game.GROUND_Y - 300)     # over the pit
    for _ in range(240):
        you.step(probe._scripted(0), platforms, [])
    assert you.y <= game.HEIGHT + 200                 # put back, not falling forever


# ---- a room worth fighting through ---------------------------------------------------

def test_drones_die_and_the_phantom_does_not(probe):
    drone = probe.Drone(500, game.GROUND_Y)
    assert not drone.hit(1)               # takes two
    assert drone.hit(1) and drone.dead
    it = probe.Stalker(500, game.GROUND_Y)
    for _ in range(20):
        it.hit(1, stun=30)
    assert not it.dead                    # it is the one thing you cannot solve
    assert it.stunned > 0                 # but it can be knocked off you


def test_at_least_one_barrel_is_placed_where_it_would_take_a_drone_with_it(probe):
    # The explosion itself lives in a closure inside main(), so what is testable
    # here is the layout: if no barrel is ever within a blast of anything, the
    # scenery-as-weapon idea is not being put in front of the player at all.
    _you, _it, drones, barrels = probe.spawn(probe.build_room())
    pairs = [(b, d) for b in barrels for d in drones
             if math.hypot(b.x - d.x, b.y - d.y) < probe.BLAST_RADIUS]
    assert pairs, "no barrel starts within a blast of any drone"


def test_everything_spawns_standing_on_something(probe):
    platforms = probe.build_room()
    _you, stalker, drones, barrels = probe.spawn(platforms)
    tops = {p.get_rect().top for p in platforms if not getattr(p, "ceiling", False)}
    for thing in [stalker, *drones, *barrels]:
        assert thing.y in tops, f"{type(thing).__name__} at {thing.x} is floating at {thing.y}"


def test_a_scripted_run_clears_the_room_without_the_probe_falling_over(probe):
    out = probe.main(frames=1800, auto=True)
    assert out["killed"] >= 1             # shooting connects
    assert 0 <= out["pips"] <= probe.PIPS  # damage is bounded both ways
