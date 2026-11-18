"""The Phantom winds up before an ability: a tell you can see, hear and interrupt."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


@pytest.fixture
def sim():
    set_seed(0)
    sim = make_sim({'dash': 2}, sound=CountingSound())     # rage waits for the dash
    sim.reset()
    sim.game_time = 20.0                      # past the opening grace
    return sim


def _ask_for(sim, ability):
    enemy = sim.enemy
    enemy.ability_cycle_index = game.ChaserEnemy.ABILITY_CYCLE.index(ability)
    enemy.ability_cycle_timer = 10_000
    enemy.ability_cooldown = 0
    enemy.ability_requested = True
    sim.step(1 / 60, Keys())
    return enemy


def test_an_ability_is_wound_up_before_it_fires(sim):
    enemy = _ask_for(sim, "rage")
    assert enemy.telegraph == "rage" and enemy.current_ability is None
    assert sim.sound.counts.get("phantom_tell") == 1
    steps = 0
    while enemy.current_ability is None and steps < game.PHANTOM_TELL_FRAMES + 5:
        sim.step(1 / 60, Keys())
        steps += 1
    assert enemy.current_ability == "rage" and enemy.telegraph is None
    assert steps == pytest.approx(game.PHANTOM_TELL_FRAMES, abs=1)   # the wind-up, then the ability


def test_it_moves_slower_while_it_gathers_itself(sim):
    enemy = _ask_for(sim, "rage")
    assert enemy.speed == pytest.approx(enemy.base_speed * game.PHANTOM_TELL_SLOWDOWN)
    for _ in range(game.PHANTOM_TELL_FRAMES):
        sim.step(1 / 60, Keys())
    assert enemy.speed == pytest.approx(enemy.base_speed * game.RAGE_SPEED_MULT)


def test_a_fireball_during_the_wind_up_stops_the_ability(sim):
    enemy = _ask_for(sim, "rage")
    shot = game.Fireball(enemy.world_x, enemy.y - enemy.height // 2, 1, True)
    assert enemy.check_hit([shot], NullParticles(), sim.sound)
    assert enemy.telegraph is None and enemy.telegraph_timer == 0
    for _ in range(game.PHANTOM_TELL_FRAMES + 5):
        sim.step(1 / 60, Keys())
    assert enemy.current_ability is None                   # it never came out


def test_the_wind_up_is_long_enough_to_react_to_but_not_a_pause():
    assert 0.3 <= game.PHANTOM_TELL_FRAMES / 60 <= 0.8


def test_the_crouch_and_the_flare_draw(sim):
    enemy = _ask_for(sim, "rage")
    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    for _ in range(game.PHANTOM_TELL_FRAMES):
        surface.fill((0, 0, 0))
        enemy.draw(surface, sim.camera.x, 1.0)
        sim.step(1 / 60, Keys())
    assert enemy.current_ability == "rage"


# ---- HARD gives less warning (Aman, 18 November: hard by what it does, not by its speed) -----------

def _wind_up_on(level):
    set_seed(0)
    s = make_sim({'dash': 2}, sound=CountingSound())
    s.play_level = level
    s.reset()
    s.game_time = 20.0
    enemy = _ask_for(s, "rage")
    assert enemy.telegraph == "rage"
    steps = 1
    while enemy.current_ability is None and steps < game.PHANTOM_TELL_FRAMES + 5:
        s.step(1 / 60, Keys())
        steps += 1
    assert enemy.current_ability == "rage"
    return steps


def test_on_hard_the_wind_up_is_shorter_but_never_under_its_floor():
    got = {level: _wind_up_on(level) for level in game.DIFFICULTIES}
    assert got['easy'] == got['normal'] == pytest.approx(game.PHANTOM_TELL_FRAMES, abs=1)
    assert game.PHANTOM_TELL_MIN_FRAMES - 1 <= got['hard'] < got['normal']
    want = max(game.PHANTOM_TELL_MIN_FRAMES, round(game.PHANTOM_TELL_FRAMES * game.DIFFICULTY['hard']['tell']))
    assert got['hard'] == pytest.approx(want, abs=1)


def test_the_floor_is_a_tell_you_can_still_see_and_hear():
    assert game.PHANTOM_TELL_MIN_FRAMES / 60 >= 0.25
