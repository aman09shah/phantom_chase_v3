"""The developer panel: F10, run from the code only, for trying anything without earning it.

Coins, every upgrade or none, how many runs the game thinks you have played, god mode, the
game's speed, and -- in a run -- any threat or Phantom trick on demand, and a refill.  A
packaged build (the Store's, the installer's) never opens it, unless PHANTOM_CHASE_DEV is set.
"""

import sys

import pytest

from phantom.headless import game
from phantom_chase import devmode

pg = game.pygame


def _key(g, key):
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0, unicode='', scancode=0))


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, 'SAVE_FILE', str(tmp_path / 'save.json'))
    monkeypatch.delenv(devmode.ENV, raising=False)
    shell = game.Game()
    shell.state = game.STATE_MENU
    return shell


@pytest.fixture
def run(g):
    g.start_game()
    g._runin = 0
    g.state = game.STATE_PLAYING
    g.update(1 / 60)
    return g


def test_it_is_there_from_the_code_and_not_in_a_packaged_build(monkeypatch):
    monkeypatch.delenv(devmode.ENV, raising=False)
    assert devmode.available()
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    assert not devmode.available()
    monkeypatch.setenv(devmode.ENV, '1')
    assert devmode.available()


def test_f10_opens_it_from_the_menu_and_esc_closes_it(g):
    _key(g, pg.K_F10)
    assert g.state == game.STATE_DEV
    _key(g, pg.K_ESCAPE)
    assert g.state == game.STATE_MENU


def test_a_packaged_build_ignores_f10(g, monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    _key(g, pg.K_F10)
    assert g.state == game.STATE_MENU


def test_coins_are_added_and_kept(g, tmp_path):
    before = g.total_coins
    g.dev_menu.buttons['coins']['callback']()
    assert g.total_coins == before + devmode.COINS
    assert game.Game().total_coins == before + devmode.COINS


def test_every_upgrade_maxes_each_line_and_owns_every_skin(g):
    g.dev_menu.buttons['everything']['callback']()
    for key, _name, _cat, levels in game.SHOP_ITEMS:
        assert g._owned_level(key) == len(levels), key
    assert {row['state'] for row in g._all_shop_rows() if row['category'] in ('ability', 'upgrade')} <= {'max', 'owned'}
    for category, (_tab, table, _worn, _had) in game.SKINS.items():
        assert g.skins_owned(category) == [row[0] for row in table]


def test_new_player_puts_back_the_starter_loadout(g):
    g.dev_menu.buttons['everything']['callback']()
    g.dev_menu.buttons['starter']['callback']()
    for key, _name, _cat, _levels in game.SHOP_ITEMS:
        assert g._owned_level(key) == game.STARTER_LOADOUT.get(key, 0), key
    assert all(g.skins_owned(category) == [table[0][0]] for category, (_tab, table, _worn, _had) in game.SKINS.items())


def test_runs_played_steps_through_the_newcomer_marks(g):
    g.stats['runs'] = 0
    g.dev_menu.buttons['runs']['adjust'](1)
    assert g.stats['runs'] == devmode.RUNS[1]
    g.dev_menu.buttons['runs']['adjust'](-1)
    assert g.stats['runs'] == devmode.RUNS[0]
    assert g.dev_menu.buttons['runs']['text'] == f'RUNS PLAYED: {devmode.RUNS[0]}'


def test_god_mode_lives_through_a_hit_that_would_end_the_run(run):
    run.dev_menu.buttons['god']['callback']()
    p = run.sim.player
    p.take_hit(p.health, 'phantom')
    events = run.sim.step(1 / 60, game.ActionKeys(()))
    assert not events['died'] and p.health == p.max_health


def test_without_god_mode_that_hit_ends_it(run):
    p = run.sim.player
    p.take_hit(p.health, 'phantom')
    assert run.sim.step(1 / 60, game.ActionKeys(()))['died']


def test_god_mode_throws_the_runner_back_up_out_of_a_pit(run):
    run.dev_menu.buttons['god']['callback']()
    p = run.sim.player
    p.health, p.last_hurt_by = 0, 'pit'
    events = run.sim.step(1 / 60, game.ActionKeys(()))
    assert not events['died'] and p.vy < 0


@pytest.mark.parametrize('speed, frames, steps', [(0.5, 4, 2), (0.25, 8, 2), (2.0, 3, 6), (1.0, 3, 3)])
def test_game_speed_scales_how_many_steps_a_frame_runs(run, speed, frames, steps):
    run.dev['speed'] = speed
    assert sum(run.advance(run.STEP) for _ in range(frames)) == steps


def test_speed_steps_through_its_choices(g):
    g.dev_menu.buttons['speed']['adjust'](-1)
    assert g.dev['speed'] == devmode.SPEEDS[devmode.SPEEDS.index(1.0) - 1]
    assert g.dev_menu.buttons['speed']['text'] == f"GAME SPEED: {devmode.speed_text(g.dev['speed'])}"


def test_from_a_run_it_pauses_and_offers_the_run_rows(run):
    _key(run, pg.K_F10)
    assert run.state == game.STATE_DEV
    assert not run.dev_menu.buttons['spawn']['hidden'] and not run.dev_menu.buttons['refill']['hidden']
    _key(run, pg.K_ESCAPE)
    assert run.state == game.STATE_PAUSED


def test_from_the_menu_the_run_rows_are_hidden(g):
    _key(g, pg.K_F10)
    assert g.dev_menu.buttons['spawn']['hidden'] and g.dev_menu.buttons['refill']['hidden']


def _spawn(run, what):
    _key(run, pg.K_F10)
    run.dev['spawn'] = devmode.SPAWNS.index(what)
    run.dev_menu.buttons['spawn']['callback']()


def test_spawn_a_laser_gate_ahead(run):
    before = len(run.sim.world.lasers)
    _spawn(run, 'LASER GATE')
    assert len(run.sim.world.lasers) == before + 1
    assert run.sim.world.lasers[-1].x > run.sim.player.world_x


@pytest.mark.parametrize('what, attr', [('CYBER GUN', 'cyber_gun'), ('HELI BOMBER', 'heli_bomber')])
def test_spawn_brings_in_the_gun_and_the_bomber_now(run, what, attr):
    _spawn(run, what)
    run.resume_game()
    run.state = game.STATE_PLAYING
    run.update(1 / 60)
    assert getattr(run.sim, attr).active


@pytest.mark.parametrize('what, ability', [('RAGE BURST', 'rage'), ('STEALTH', 'stealth'),
                                            ('PHASE SHIFT', 'phase_shift')])
def test_spawn_sets_the_phantom_off_on_a_trick(run, what, ability):
    _spawn(run, what)
    assert run.sim.enemy.current_ability == ability


def test_refill_tops_everything_up(run):
    p = run.sim.player
    p.health, p.dash_cooldown, p.fireball_cooldown = 1, 200, 200
    run.sim.trap_charge.spend()
    _key(run, pg.K_F10)
    run.dev_menu.buttons['refill']['callback']()
    assert p.health == p.max_health and p.dash_cooldown == 0 and p.fireball_cooldown == 0
    assert run.sim.trap_charge.ready and p.jet_fuel == p.jet_fuel_max


def test_a_tag_says_so_while_the_run_is_not_as_it_plays(g):
    assert g._dev_tag() is None
    g.dev['god'] = True
    assert g._dev_tag() == 'DEV  GOD'
    g.dev['speed'] = 0.5
    assert g._dev_tag() == 'DEV  GOD  0.5x'


def _tag_corner(run):
    run.draw()
    box = pg.Rect(12, game.HEIGHT - 88, 260, 30)
    shot = game.screen.subsurface(game.gfx.area(box))
    w, h = shot.get_size()
    return sum(1 for x in range(w) for y in range(h)
               if (lambda c: c.r > 200 and c.g > 200 and c.b < 80)(shot.get_at((x, y))))


def test_the_tag_is_drawn_in_the_run_while_god_mode_is_on(run):
    assert _tag_corner(run) == 0
    run.dev['god'] = True
    assert _tag_corner(run) > 30


def test_spawning_a_grind_rail_lays_one_at_the_start_of_a_run(run):
    """Nobody should have to run to where they begin to try one."""
    run.dev['spawn'] = devmode.SPAWNS.index('GRIND RAIL')
    run._dev_spawn()
    world = run.sim.world
    for chunk in range(max(world.generated_chunks) + 1, max(world.generated_chunks) + 40):
        world.generate_chunk(chunk)
    assert any(p.rail and p.x < game.RAIL_FROM_M * game.PX_PER_M for p in world.platforms)
