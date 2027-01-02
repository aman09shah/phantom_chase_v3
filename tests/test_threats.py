"""Threats from the review: aimed bombs, spikes that exist, readable stealth, honest banners."""

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys, NullParticles, NullSound
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


# ---- heli bomber ---------------------------------------------------------------------

def _bomb_a_runner(speed_after_drop, height=0.0):
    """Bomb a player running at 5px/frame, who then runs on at *speed_after_drop*."""
    player = game.Player()
    player.world_x, player.y, player.vx = 1000.0, float(game.GROUND_Y), 5.0
    heli = game.HeliBomber()
    heli.world_x = player.world_x + 300
    heli._drop_bomb(player, 0, NullSound(), NullParticles(),
                    [game.Platform(0, game.GROUND_Y, 5000, 150)])
    bomb, hp = heli.bombs[0], player.health
    player.y -= height
    for _ in range(game.HeliBomb.FALL_FRAMES):
        player.world_x += speed_after_drop
        bomb.update(player, NullParticles(), NullSound(), 0)
    return bomb, hp - player.health


def test_a_bomb_lands_where_a_steady_runner_will_be():
    bomb, damage = _bomb_a_runner(5.0)
    assert bomb.exploded and bomb.target_y == game.GROUND_Y
    assert damage == bomb.damage


@pytest.mark.parametrize("speed", [3.5, 7.5])
def test_changing_speed_gets_out_of_the_blast(speed):
    assert _bomb_a_runner(speed)[1] == 0


def test_jumping_clears_the_blast():
    assert _bomb_a_runner(5.0, height=120)[1] == 0


def test_a_bomb_marks_the_surface_the_player_runs_on_not_a_ledge_above():
    player = game.Player()
    player.world_x, player.y, player.vx = 1000.0, float(game.GROUND_Y), 5.0
    heli = game.HeliBomber()
    ledge = game.Platform(1200, game.GROUND_Y - 150, 300, 25)
    heli._drop_bomb(player, 0, NullSound(), NullParticles(),
                    [game.Platform(0, game.GROUND_Y, 5000, 150), ledge])
    assert heli.bombs[0].target_y == game.GROUND_Y


def _bombed(monkeypatch, dashing):
    """A bomber over a runner who dashes on the ticks *dashing* says: where its searchlight stood on the road on
    each tick it was lit, and the bomb."""
    feet, tick = {}, 0
    monkeypatch.setattr(game.hl, 'searchlight', lambda dest, top, foot, *_: feet.update({tick: foot}))
    player, heli = game.Player(), game.HeliBomber()
    player.world_x, player.y = 1000.0, float(game.GROUND_Y)
    heli.appear_time, street = 0.0, [game.Platform(0, game.GROUND_Y, 90000, 150)]
    drop, surface = int(60 * heli.drop_interval(0)), pg.Surface((game.WIDTH, game.HEIGHT))
    bomb = None
    for tick in range(drop + game.HeliBomb.FALL_FRAMES + 20):
        pace = player.running_speed()
        player.vx = player.scroll_speed * game.DASH_SPEED_MULT if dashing(tick - drop) else pace
        player.world_x += player.vx
        heli.update(tick / 60, player, 0.0, NullParticles(), NullSound(), platforms=street)
        heli.draw(surface, heli.world_x - game.HELI_SCREEN_X, tick / 60)
        if heli.bombs and bomb is None:
            bomb, at, let_go = heli.bombs[0], player.world_x, tick
    return {t - let_go: foot for t, foot in feet.items()}, bomb, at, pace


@pytest.mark.parametrize('dashing', [lambda t: False, lambda t: -30 < t < -10, lambda t: -7 < t < 7, lambda t: 10 < t < 24])
def test_the_searchlight_stands_where_the_bomb_will_land_until_it_does(monkeypatch, dashing):
    """It swung with every dash, and the bomb then fell somewhere else (Aman, 2 January)."""
    feet, bomb, at, pace = _bombed(monkeypatch, dashing)
    assert set(feet.values()) == {(bomb.target_x, bomb.target_y)}
    assert sorted(feet) == list(range(game.HeliBomb.FALL_FRAMES - 1))          # until it goes off
    assert bomb.target_x - at == pytest.approx(pace * game.HeliBomb.FALL_FRAMES)        # aimed at the run, not the dash


# ---- spikes ------------------------------------------------------------------------------

def _sim():
    set_seed(0)
    sim = make_sim()
    sim.reset()
    return sim


def test_spikes_hurt_and_bounce_the_player_once():
    sim = _sim()
    p = sim.player
    for _ in range(30):                                # land first
        sim.step(1 / 60, Keys())
    spike = game.Obstacle(p.world_x + 10, game.GROUND_Y, "hazard")
    sim.world.obstacles.append(spike)
    hp = p.health
    sim.step(1 / 60, Keys())
    assert p.health == hp - spike.info["damage"]
    assert p.vy < 0 and p.invincible > 0
    for _ in range(20):
        sim.step(1 / 60, Keys())
    assert p.health == hp - spike.info["damage"]


def _world(seed, speed, chunks=80):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.mid_level = False         # the street itself: the middle level's platforms are only added to it (test_midway.py)
    world.allowed_obstacle_types = ["barrier", "hazard"]
    world.speed_factor = speed
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return world


@pytest.mark.parametrize("speed", [1.0, 1.9])
@pytest.mark.parametrize("seed", range(6))
def test_no_jump_comes_down_on_spikes_or_in_a_pit(seed, speed):
    world = _world(seed, speed)
    reach = world.landing_reach()
    ground = [o for o in world.obstacles if o.y == game.GROUND_Y]
    spikes = [o for o in ground if o.otype == "hazard"]
    assert spikes, "no spikes generated: the test would pass vacuously"
    assert all(o.otype == "barrier" for o in world.obstacles if o.y != game.GROUND_Y)
    for spike in spikes:
        for other in ground:
            assert not 0 < spike.x - other.x < reach, (other.otype, other.x, spike.x)
    floor = sorted((p.get_rect() for p in world.platforms if p.height >= 100), key=lambda r: r.left)
    gaps = [(a.right, b.left) for a, b in zip(floor, floor[1:]) if b.left > a.right]
    for o in ground:
        r = o.get_rect()
        after = reach if o.otype == "hazard" else game._JUMP_CLEARANCE
        for left, right in gaps:
            if r.right <= left:
                assert left - r.right >= reach, (o.otype, tuple(r), (left, right))
            else:
                assert r.left - right >= after, (o.otype, tuple(r), (left, right))


# ---- the Phantom's abilities -------------------------------------------------------------------

def _next_ability(can_dash):
    enemy = game.ChaserEnemy(500, game.GROUND_Y)
    enemy.ability_cycle_index = game.ChaserEnemy.ABILITY_CYCLE.index("rage")
    enemy.ability_cycle_timer = 10_000
    enemy.ability_requested = True
    player = game.Player()
    player.can_dash = can_dash
    enemy._activate_ability(difficulty=0, allow_activation=True, player=player)
    return enemy.telegraph


def test_rage_waits_for_the_dash_that_answers_it():
    """At 2.5x it outruns a sprint, so before the dash a rage was two catches with no answer:
    a first run's opening was this, and every hit in it was the Phantom's."""
    assert _next_ability(can_dash=False) not in (None, "rage")
    assert _next_ability(can_dash=True) == "rage"


def _stealth_shoots(difficulty, monkeypatch):
    monkeypatch.setattr(game.random, "random", lambda: 0.0)       # it would shoot at every chance
    enemy = game.ChaserEnemy(500, game.GROUND_Y)
    enemy.current_ability, enemy.ability_timer = "stealth", 600
    player = game.Player(700, game.GROUND_Y)
    ground = [game.Platform(0, game.GROUND_Y, 4000, 150)]
    for _ in range(30):
        enemy.update(player, ground, game.ParticleSystem(), difficulty, game_time=30.0)
        if enemy.shot_charge:
            return True
    return False


def test_a_stealthed_phantom_shoots_only_once_its_shots_have_started(monkeypatch):
    """Its stealth shot skipped the level its other shots wait for, and came 11 s into a first run."""
    assert not _stealth_shoots(game.PHANTOM_SHOOTS_FROM_LEVEL - 1, monkeypatch)
    assert _stealth_shoots(game.PHANTOM_SHOOTS_FROM_LEVEL, monkeypatch)


def test_stealth_is_heard_readable_and_announced():
    set_seed(0)
    sound = CountingSound()
    sim = make_sim(sound=sound)
    sim.reset()
    sim.game_time = 20.0                               # past the opening grace
    enemy = sim.enemy
    enemy.ability_cycle_index = game.ChaserEnemy.ABILITY_CYCLE.index("stealth")
    enemy.ability_cycle_timer = 10_000
    enemy.ability_requested = True
    sim.step(1 / 60, Keys())
    assert enemy.telegraph == "stealth"                # the wind-up first, and it is heard
    assert sound.counts.get("phantom_tell") == 1
    for _ in range(game.PHANTOM_TELL_FRAMES):
        sim.step(1 / 60, Keys())
    assert enemy.current_ability == "stealth"
    assert sound.counts.get("stealth") == 1
    sim.step(1 / 60, Keys())

    surface = pg.Surface((game.WIDTH, game.HEIGHT))
    surface.fill((0, 0, 0))
    enemy.draw(surface, sim.camera.x, 1.0)
    sx, top = int(enemy.world_x - sim.camera.x), int(enemy.y - enemy.height)
    bright = sum(1 for x in range(sx - 30, sx + 30) for y in range(top - 10, top + enemy.height + 10)
                 if max(surface.get_at((x, y))[:3]) > 100)
    assert bright > 50, f"stealth drew {bright} bright pixels (the old outline drew none)"
    # the banner used to be skipped by stealth's early return
    assert any(surface.get_at((game.WIDTH // 2, y))[:3] != (0, 0, 0) for y in range(74, 80))



# ---- the Cyber Gun's shots ---------------------------------------------------------------

def _gun_sim():
    set_seed(0)
    sim = make_sim({"dash": 2})
    sim.reset()
    for _ in range(120):
        sim.step(1 / 60, Keys())
    gun = sim.cyber_gun
    gun.active, gun.appear_anim, gun.appear_time = True, 1.0, 0.0
    gun._difficulty = 0
    return sim


def _shot(sim):
    gun = sim.cyber_gun
    gun.y = sim.player.y - sim.player.height // 2  # level with the runner
    gun._fire(sim.player, sim.camera.x, sim.sound, sim.particles)
    gun.last_damage_time = sim.game_time            # and no second one while this is watched
    return gun.projectiles[-1]


def test_a_gun_shot_flies_through_the_world_at_one_pace_whatever_the_player_does():
    """It lived on the screen: when a dash threw the camera forward, the shot went with it
    and looked to fly backwards."""
    sim = _gun_sim()
    proj = _shot(sim)
    sim.player.invincible = 10 ** 6                 # let it pass, to watch it the whole way
    xs = []
    for frame in range(40):
        sim.step(1 / 60, Keys({pg.K_LSHIFT} if frame == 3 else ()))
        xs.append(sim.cyber_gun.world_x(proj))
    steps = [b - a for a, b in zip(xs, xs[1:])]
    assert max(steps) < 0, "it moved forward through the city"
    assert max(steps) - min(steps) < 1e-6, f"its pace changed: {min(steps):.2f} to {max(steps):.2f}"


def test_a_gun_shot_still_hits_a_runner_in_its_way():
    sim = _gun_sim()
    proj = _shot(sim)
    sim.player.invincible = 0
    before = sim.player.health
    for _ in range(200):
        sim.player.invincible = 0
        sim.step(1 / 60, Keys())
        if proj not in sim.cyber_gun.projectiles:
            break
    assert sim.player.health == before - game.CYBER_GUN_DAMAGE


# ---- the Heli Bomber's flight ---------------------------------------------------------------

def test_the_heli_holds_its_place_over_the_street_whatever_the_player_does():
    """It chased a point ahead of the player's speed: a dash threw that point hundreds of
    px forward and the drone lurched after it, then came back."""
    sim = _gun_sim()
    heli = sim.heli_bomber
    heli.appear_time = 0.0
    sim.step(1 / 60, Keys())
    heli.appear_anim = 1.0
    seen = []
    for frame in range(240):
        held = {pg.K_LEFT} if 40 <= frame < 120 else set()       # holding back...
        if frame in (60, 150):
            held.add(pg.K_LSHIFT)                                 # ...and dashes
        sim.step(1 / 60, Keys(held))
        sim.player.health = sim.player.max_health
        seen.append(heli.world_x - sim.camera.x)
    steps = [abs(b - a) for a, b in zip(seen, seen[1:])]
    assert max(steps) <= 1.0, f"it jumped {max(steps):.1f} px on the screen in one frame"
    assert max(seen) - min(seen) <= 2 * game.HELI_DRIFT_PX + 2, "it wandered across the screen"
    assert all(sim.player.world_x - sim.camera.x < x < game.WIDTH for x in seen)   # ahead, and in view
