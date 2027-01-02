"""Cracked ledges (phantom_chase/crumble.py): The Stacks' ledges that give way under a runner and take the Phantom down."""
import random

import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts, tuning

pg, STEP, STREET = game.pygame, 1 / 60, game.GROUND_Y


def _street(ahead=-60, width=200, up=150):
    """Bare road, the Phantom out of it, and the runner on a cracked ledge that starts *ahead* of them."""
    set_seed(0)
    sim = make_sim(dict(game.STARTER_LOADOUT)).reset()
    sim.game_time, sim.calendar = 20.0, False
    w, p, e = sim.world, sim.player, sim.enemy
    w.platforms = [game.Platform(-3000, STREET, 20000, 100)]
    w.obstacles, w.lasers, w.pads, w.vents, w.coins, w.powerups, w.loads = [], [], [], [], [], [], []
    w.update = lambda *a, **k: None
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    ledge = game.Platform(p.world_x + ahead, STREET - up, width, 25)
    ledge.cracked = True
    w.platforms.append(ledge)
    p.y, p.vy, p.on_ground = float(ledge.y), 0.0, True
    e.active = False
    return sim, ledge


def _put(e, x, y):
    e.active, e.world_x, e.y, e.vx, e.vy, e.on_ground = True, x, float(y), 0.0, 0.0, True
    e.telegraph, e.current_ability, e.ability_cycle_timer, e.shot_charge, e.stunned = None, None, 0, 0, 0


def test_it_gives_way_a_moment_after_a_runner_lands_and_they_come_down_unhurt():
    sim, ledge = _street(ahead=-500, width=3000)
    health, n = sim.player.health, 0
    while ledge in sim.world.platforms:
        sim.step(STEP, NO_KEYS)
        n += 1
        assert n < 100
    assert abs(n - tuning.CRACKED_GIVE_FRAMES) <= 2 and sim.cracked_broken == 1
    for _ in range(60):
        sim.step(STEP, NO_KEYS)
    assert sim.player.on_ground and sim.player.y == STREET and sim.player.health == health and not sim.world.falling


def test_at_a_run_a_runner_is_off_one_before_it_goes():
    """From the near end of one as wide as they come, at the opening pace: only stopping takes you down with it."""
    sim, ledge = _street(ahead=-10, width=140)
    for _ in range(300):
        if sim.player.world_x >= ledge.x + ledge.width:
            break
        sim.step(STEP, NO_KEYS)
    assert sim.player.world_x >= ledge.x + ledge.width
    assert ledge in sim.world.platforms


@pytest.mark.parametrize('where', ['on it', 'under it', 'behind it'])
def test_it_takes_down_a_phantom_on_it_or_under_it_and_no_other(where):
    sim, ledge = _street(ahead=-60, width=220)
    e = sim.enemy
    spot = {'on it': (ledge.x + 110, ledge.y), 'under it': (ledge.x + 110, STREET), 'behind it': (ledge.x - 200, STREET)}[where]
    events = []
    for _ in range(300):
        if ledge not in sim.world.platforms and not sim.world.falling:
            break
        if not sim.cracked_taken:
            _put(e, *spot)
        events.append(sim.step(STEP, NO_KEYS)['crossfire'])
    assert ledge not in sim.world.platforms and not sim.world.falling
    taken = where != 'behind it'
    assert sim.cracked_taken == taken and events.count('cracked') == taken
    assert (e.stunned > tuning.CRACKED_STUN * 0.5) == taken
    assert 'cracked' in game.Game.EVENT_WORDS


def test_the_phantom_alone_never_breaks_one():
    sim, ledge = _street(ahead=-900, width=300)
    sim.player.y, sim.player.on_ground = float(STREET), True
    for _ in range(90):
        _put(sim.enemy, ledge.x + 150, ledge.y)
        sim.step(STEP, NO_KEYS)
    assert ledge.giving is None


def test_over_a_pit_it_goes_on_down_and_is_gone():
    sim, ledge = _street(ahead=-60, width=200)
    sim.world.platforms[0].width = int(ledge.x + 3000 - 40)          # the road ends before the ledge's middle
    sim.world.platforms.append(game.Platform(ledge.x + 260, STREET, 9000, 100))
    for n in range(120):
        sim.step(STEP, Keys({pg.K_SPACE}) if n > 3 and n % 40 < 20 else NO_KEYS)
    assert sim.cracked_broken == 1
    assert ledge not in sim.world.platforms and not sim.world.falling


def test_they_are_the_stacks_own_bare_and_most_of_its_ledges():
    bare = cracked = 0
    for seed in range(20):
        w = game.InfiniteWorldGenerator(random.Random(seed))
        w.calendar = True
        for c in range(3 * districts.DISTRICT_CHUNKS):
            w.generate_chunk(c)
        for p in w.platforms:
            inside = districts.of_chunk(int(p.x // game.CHUNK_WIDTH)).key == tuning.CRACKED_DISTRICT
            held = any(o.y == p.y and p.x - 30 < o.x < p.x + p.width + 30 for o in w.obstacles)
            assert not p.cracked or inside and not held and not p.is_ground and not p.moving and not getattr(p, 'lure', False)
            bare += inside and not held and p.height < 100 and (p.thin or not p.sky)
            cracked += p.cracked
    assert cracked / bare > 0.5


def test_a_run_put_back_has_its_ledges_as_they_were():
    sim, ledge = _street(ahead=-500, width=3000)
    for _ in range(tuning.CRACKED_GIVE_FRAMES + 4):
        sim.step(STEP, NO_KEYS)
    sim.world.__dict__.pop('update')
    saved = sim.snapshot()
    y = sim.world.falling[0].y
    sim.step(STEP, NO_KEYS)
    sim.restore(saved)
    assert [f.y for f in sim.world.falling] == [y]
