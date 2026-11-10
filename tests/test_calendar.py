"""The threat calendar: what a run adds, district by district.

Every threat used to arrive on a clock -- walls at 10-20 s, spikes at 26 s, the Cyber Gun at
30 s, the Heli Bomber at 34 s -- so the whole roster was on screen inside the first district
whoever was playing.  A first run took 2.7 hits in the 20 s after that and a good run met
nothing new for the rest of its length.  Now the city brings them: Neon Row is walls, spikes
and the Phantom; the Cyber Gun comes with The Stacks, the Phantom starts shooting in The
Foundry, the Heli Bomber flies from Skyway.  Further is where the new things are.
"""

import math

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts


def _sim(seed=7):
    set_seed(seed)
    sim = make_sim(dict(game.STARTER_LOADOUT)).reset()
    sim.god = True                                   # these runs are about where, not whether
    return sim


def _put(sim, chunk, into=0.5):
    """Stand the runner *into* of the way through *chunk*, in the air over it, and step once."""
    p = sim.player
    p.world_x = (chunk + into) * game.CHUNK_WIDTH
    p.y, p.vy = float(game.GROUND_Y - 200), 0.0
    sim.camera.x = p.world_x - 300
    return sim.step(1 / 60, Keys())


def _first(district):
    return district * districts.DISTRICT_CHUNKS


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_walls_and_spikes_start_by_distance_and_not_by_the_clock(seed):
    sim = _sim(seed)
    sim.game_time = 500.0                            # a long time on the clock changes nothing
    for chunk in range(40):
        sim.world.generate_chunk(chunk)
    kinds = {}
    for o in sim.world.obstacles:
        kinds.setdefault(o.otype, []).append(int(o.x // game.CHUNK_WIDTH))
    assert min(kinds['barrier']) >= game.WALLS_FROM_CHUNK
    assert min(kinds['hazard']) >= game.SPIKES_FROM_CHUNK
    assert game.WALLS_FROM_CHUNK < game.SPIKES_FROM_CHUNK < districts.DISTRICT_CHUNKS   # both in Neon Row


def test_the_cyber_gun_comes_with_the_stacks_however_long_the_run_has_lasted():
    sim = _sim()
    sim.game_time = 500.0
    _put(sim, _first(game.CYBER_GUN_FROM_DISTRICT) - 1)
    assert not sim.cyber_gun.active
    _put(sim, _first(game.CYBER_GUN_FROM_DISTRICT) + districts.BREATHER_CHUNKS)
    sim.step(1 / 60, Keys())
    assert sim.cyber_gun.active and not sim.heli_bomber.active


def test_a_new_threat_waits_for_the_district_s_clear_opening_street():
    sim = _sim()
    _put(sim, _first(game.CYBER_GUN_FROM_DISTRICT))
    sim.step(1 / 60, Keys())
    assert not sim.cyber_gun.active


def test_the_heli_bomber_flies_from_skyway():
    sim = _sim()
    sim.game_time = 500.0
    _put(sim, _first(game.HELI_FROM_DISTRICT) - 1)
    sim.step(1 / 60, Keys())
    assert sim.cyber_gun.active and not sim.heli_bomber.active
    _put(sim, _first(game.HELI_FROM_DISTRICT) + districts.BREATHER_CHUNKS)
    sim.step(1 / 60, Keys())
    assert sim.heli_bomber.active


def test_the_calendar_brings_one_new_thing_a_district():
    assert districts.DISTRICTS[game.CYBER_GUN_FROM_DISTRICT].key == 'stacks'
    assert districts.DISTRICTS[game.PHANTOM_SHOOTS_FROM_DISTRICT].key == 'foundry'
    assert districts.DISTRICTS[game.HELI_FROM_DISTRICT].key == 'skyway'
    assert game.LASER_GATE_FROM_DISTRICT == game.CYBER_GUN_FROM_DISTRICT    # The Stacks' own: its gates
    assert len({game.CYBER_GUN_FROM_DISTRICT, game.PHANTOM_SHOOTS_FROM_DISTRICT, game.HELI_FROM_DISTRICT}) == 3


def test_the_phantom_starts_shooting_in_the_foundry():
    px = game.PHANTOM_SHOOTS_FROM_DISTRICT * districts.DISTRICT_CHUNKS * game.CHUNK_WIDTH
    assert game.PHANTOM_SHOOTS_FROM_LEVEL == math.floor(px / game.DIFFICULTY_STEP_PX)
    sim = _sim()
    _put(sim, _first(game.PHANTOM_SHOOTS_FROM_DISTRICT) - 1)
    assert not sim.enemy.can_shoot


def test_a_threat_kept_away_stays_away():
    """What a test, the tutorial or the developer panel holds back, the calendar leaves alone."""
    sim = _sim()
    sim.calendar = False
    _put(sim, _first(game.HELI_FROM_DISTRICT) + districts.BREATHER_CHUNKS + 1)
    sim.step(1 / 60, Keys())
    assert not sim.cyber_gun.active and not sim.heli_bomber.active


def test_the_tutorial_brings_its_own_threats():
    assert game.TutorialSim.calendar is False


# ---- a district reached is worth something ----------------------------------------------------

def test_reaching_a_district_gives_a_pip_back_and_pays_more_the_deeper_it_is():
    """A run was six pips draining with nothing to aim for between the start and the end of it.
    The next district is now a place to get to: a pip back and coins, more each district."""
    sim = _sim()
    p = sim.player
    p.health = p.max_health - 2
    _put(sim, _first(1) - 1)
    coins = p.coins
    events = _put(sim, _first(1), into=0.1)
    assert events['district'] == 1
    assert events['district_reward'] == (game.DISTRICT_HEAL_PIPS, game.district_coins(1))
    assert p.health == p.max_health - 2 + game.DISTRICT_HEAL_PIPS and p.coins >= coins + game.district_coins(1)
    assert game.district_coins(1) < game.district_coins(3) <= game.DISTRICT_COINS_MAX == game.district_coins(99)


def test_a_full_set_of_pips_gets_the_coins_alone():
    sim = _sim()
    _put(sim, _first(1) - 1)
    events = _put(sim, _first(1), into=0.1)
    assert events['district_reward'] == (0, game.district_coins(1)) and sim.player.health == sim.player.max_health


def test_the_district_card_says_what_it_paid_and_what_is_new(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    g = game.Game()
    g.start_game()
    g._enter_district(game.CYBER_GUN_FROM_DISTRICT, (1, game.district_coins(1)))
    said = " | ".join(text for text, *_ in g._district_lines())
    assert "THE STACKS" in said and "+1 PIP" in said and f"+{game.district_coins(1)} COINS" in said
    assert "NEW" in said and "CYBER GUN" in said and "LASER GATE" in said
    g._enter_district(game.HELI_FROM_DISTRICT, (0, game.district_coins(3)))
    said = " | ".join(text for text, *_ in g._district_lines())
    assert "HELI BOMBER" in said and "PIP" not in said
    lap2 = game.CYBER_GUN_FROM_DISTRICT + len(districts.DISTRICTS) - 1          # The Stacks again
    g._enter_district(lap2, (0, game.district_coins(lap2)))
    assert "NEW" not in " | ".join(text for text, *_ in g._district_lines())    # nothing new the second time
    g._banner_now = 'district'
    g._draw_district_card()
