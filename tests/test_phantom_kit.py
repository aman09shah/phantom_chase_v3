"""A person's Phantom (Aman, 11 November: playing it was "absolutely boring", then "rethink the
playable phantom controls and actions").

It is two things in one hand.  Its BODY runs on by itself, turns back, jumps twice, sprints on a
held DASH and pounces on a tap of it.  Its EYE is a reticle the player moves over the street
ahead, and three powers are cast where it is, paid for from DREAD, which fills by itself and
when a strike lands: a WALL raised there, a STRIKE from the sky there, and a BLINK of the body to
there -- each after a tell the runners can read.  (Research: Crawl's ghosts act through the room,
Runbow's ColourMaster through the level, Rayman's Murfy "manages the flow of the stage".)"""

import pygame
import pytest

from phantom.headless import game
from phantom.nulls import NO_KEYS, Keys
from phantom.runner import make_sim

Seat = game.Seat
MAXED = {'shoot': 3, 'dash': 3, 'double_jump': 3, 'trap': 3, 'super': 1}
DASH, JUMP, BACK = pygame.K_LSHIFT, pygame.K_SPACE, pygame.K_LEFT
WALL, STRIKE, BLINK = pygame.K_f, game.BREAKTHROUGH_KEY, game.SUPER_KEY
EYE_LEFT, EYE_RIGHT, EYE_UP, EYE_DOWN = game.EYE_KEYS


@pytest.fixture
def sim():
    s = make_sim().reset(seed=12, seats=[Seat(Seat.PHANTOM), Seat(Seat.RUNNER, dict(MAXED))])
    s.god = True
    w = s.world                                         # a bare street
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.runners[0].player.world_x = s.enemy.world_x + 2000    # far off: nothing is caught
    return s


def step(sim, *held, n=1, runner=NO_KEYS):
    for _ in range(n):
        sim.step(1 / 60, [Keys(set(held)), runner])


def tap(sim, key):
    step(sim, key)
    step(sim)


# ---- the body --------------------------------------------------------------------------------------

def test_a_tap_of_dash_pounces_after_a_tell(sim):
    e = sim.enemy
    step(sim, n=30)
    run = abs(e.vx)
    step(sim, DASH)
    step(sim)
    assert e.pounce_tell > 0                                    # it crouches first: the tell
    step(sim, n=game.VERSUS_POUNCE_TELL_FRAMES + 3)
    assert e.vx > run * 2 and e.pouncing > 0


def test_a_pounce_waits_on_its_cooldown(sim):
    e = sim.enemy
    step(sim, DASH)
    step(sim, n=game.VERSUS_POUNCE_TELL_FRAMES + game.VERSUS_POUNCE_FRAMES + 2)
    assert not e.pounce_ready()
    step(sim, DASH)
    assert e.pounce_tell == 0
    step(sim, n=int(game.VERSUS_POUNCE_COOLDOWN_S * 60))
    assert e.pounce_ready()


def test_dash_held_on_after_the_pounce_sprints_on_the_tank(sim):
    e = sim.enemy
    step(sim, DASH, n=game.VERSUS_POUNCE_TELL_FRAMES + game.VERSUS_POUNCE_FRAMES + 20)
    assert e.sprint_fuel < game.VERSUS_SPRINT_S * 60


def test_it_jumps_twice_and_no_more(sim):
    e = sim.enemy
    step(sim, n=10)
    step(sim, JUMP)
    step(sim, n=12)
    assert not e.on_ground
    step(sim, JUMP)
    assert e.vy < 0                                             # the second jump, in the air
    step(sim, n=20)
    vy = e.vy
    step(sim, JUMP)
    assert e.vy >= vy                                           # a third does nothing


# ---- the Eye ---------------------------------------------------------------------------------------

def test_the_eye_moves_where_it_is_pushed_and_stays_on_the_screen(sim):
    e = sim.enemy
    x, y = e.eye
    step(sim, EYE_RIGHT, n=5)
    assert e.eye[0] == x + 5 * game.VERSUS_EYE_SPEED and e.eye[1] == y
    step(sim, EYE_UP, n=5)
    assert e.eye[1] == y - 5 * game.VERSUS_EYE_SPEED
    step(sim, EYE_RIGHT, EYE_DOWN, n=400)
    assert e.eye[0] <= game.WIDTH and e.eye[1] <= game.GROUND_Y
    step(sim, EYE_LEFT, EYE_UP, n=400)
    assert e.eye[0] >= 0 and e.eye[1] >= 0


def test_dread_fills_by_itself_up_to_its_most(sim):
    e = sim.enemy
    assert e.dread == game.VERSUS_DREAD_START
    step(sim, n=60)
    assert e.dread == pytest.approx(game.VERSUS_DREAD_START + game.VERSUS_DREAD_PER_S)
    step(sim, n=60 * 60)
    assert e.dread == game.VERSUS_DREAD_MAX


# ---- WALL ------------------------------------------------------------------------------------------

def _eye_world(sim):
    return sim.camera.x + sim.enemy.eye[0], sim.enemy.eye[1]


def test_a_wall_is_raised_at_the_eye_after_its_tell_and_costs_dread(sim):
    e = sim.enemy
    wx, _ = _eye_world(sim)
    tap(sim, WALL)
    assert e.dread < game.VERSUS_DREAD_START and [h['kind'] for h in e.haunts] == ['wall']
    assert not sim.world.obstacles                              # the tell: nothing solid yet
    step(sim, n=game.VERSUS_WALL_TELL_FRAMES)
    walls = [o for o in sim.world.obstacles if o.otype == 'barrier']
    assert len(walls) == 1 and abs(walls[0].x - wx) < 60 and walls[0].y == game.GROUND_Y
    assert walls[0].height == game.VERSUS_WALL_H and not e.haunts


def test_no_wall_without_the_dread_for_it_or_over_a_pit_or_on_a_runner(sim):
    e = sim.enemy
    e.dread = game.VERSUS_WALL_COST - 1
    tap(sim, WALL)
    assert not e.haunts
    e.dread = game.VERSUS_DREAD_MAX
    sim.world.platforms[:] = []                                 # nothing under the Eye
    tap(sim, WALL)
    assert not e.haunts and e.dread == game.VERSUS_DREAD_MAX
    sim.world.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    wx, _ = _eye_world(sim)
    sim.runners[0].player.world_x = wx + 20                     # a runner stood where it would rise
    tap(sim, WALL)
    assert not e.haunts


# ---- STRIKE ----------------------------------------------------------------------------------------

def test_a_strike_lands_at_the_eye_after_its_tell_hurting_and_slowing_who_is_under_it(sim):
    sim.god = False
    e, seat = sim.enemy, sim.runners[0]
    p = seat.player
    for _ in range(40):
        step(sim)
    wx, wy = _eye_world(sim)
    tap(sim, STRIKE)
    assert [h['kind'] for h in e.haunts] == ['strike']
    health, dread = p.health, e.dread
    for _ in range(game.VERSUS_STRIKE_TELL_FRAMES):
        strike = e.haunts[0] if e.haunts else None
        if strike:
            p.world_x, p.y = strike['x'], strike['y'] + p.height / 2      # held under it
        step(sim)
    assert p.health == health - 1 and seat.snared > 0
    assert e.dread > dread                                      # a strike that lands pays Dread back


def test_a_strike_is_dashed_through_and_misses_who_has_left(sim):
    sim.god = False
    e, seat = sim.enemy, sim.runners[0]
    p = seat.player
    tap(sim, STRIKE)
    health = p.health
    step(sim, n=game.VERSUS_STRIKE_TELL_FRAMES)                 # the runner is 2000 px off
    assert p.health == health and seat.snared == 0


# ---- BLINK -----------------------------------------------------------------------------------------

def test_a_blink_takes_the_body_to_the_eye_after_its_tell(sim):
    e = sim.enemy
    step(sim, EYE_RIGHT, n=20)
    e.dread = game.VERSUS_DREAD_MAX
    tap(sim, BLINK)
    assert [h['kind'] for h in e.haunts] == ['blink']
    target = e.haunts[0]['x']
    before = e.world_x
    step(sim, n=game.VERSUS_BLINK_TELL_FRAMES - 3)
    assert abs(e.world_x - target) > 200                        # still where it was: the tell
    step(sim, n=4)
    assert abs(e.world_x - target) < 40 and e.world_x > before + 200
    assert e.dread < game.VERSUS_DREAD_MAX


def test_a_blink_waits_on_its_cooldown_and_one_at_a_time(sim):
    e = sim.enemy
    e.dread = game.VERSUS_DREAD_MAX
    tap(sim, BLINK)
    tap(sim, BLINK)
    assert len(e.haunts) == 1
    step(sim, n=game.VERSUS_BLINK_TELL_FRAMES)
    e.dread = game.VERSUS_DREAD_MAX
    tap(sim, BLINK)
    assert not e.haunts and not e.blink_ready()
    step(sim, n=int(game.VERSUS_BLINK_COOLDOWN_S * 60))
    assert e.blink_ready()


def test_stunned_it_casts_nothing(sim):
    e = sim.enemy
    e.dread = game.VERSUS_DREAD_MAX
    e.stunned = 30
    tap(sim, WALL)
    tap(sim, STRIKE)
    tap(sim, BLINK)
    assert not e.haunts and e.dread == game.VERSUS_DREAD_MAX


def test_its_old_tricks_are_gone_and_it_fires_no_shots(sim):
    e = sim.enemy
    for key in (WALL, STRIKE, BLINK):
        tap(sim, key)
    step(sim, n=120)
    assert e.current_ability is None and e.telegraph is None and not e.fireballs


def test_the_scripted_phantom_has_none_of_it():
    s = make_sim().reset(seed=3)
    e = s.enemy
    for _ in range(600):
        s.step(1 / 60, NO_KEYS)
    assert e.pilot is None and e.pounce_tell == 0 and e.pouncing == 0 and not e.haunts
    assert e.dread == game.VERSUS_DREAD_START                   # nothing fills what nothing spends


# ---- a trap on a person's Phantom ----------------------------------------------------------------

def test_a_trap_spoils_what_it_is_casting_takes_dread_and_jams_it_only_briefly(sim):
    """Runners' traps kept a person's Phantom jammed, and so unable to cast, for most of a round:
    a jam meant for the scripted Phantom's tricks locked a player out of playing."""
    e = sim.enemy
    e.dread = game.VERSUS_DREAD_MAX
    tap(sim, BLINK)
    assert e.haunts
    dread = e.dread
    e.jam(10 * 60)
    assert not e.haunts                                         # the blink never lands
    assert e.dread == pytest.approx(dread - game.VERSUS_JAM_DREAD)
    assert e.jammed == game.VERSUS_JAM_FRAMES < 10 * 60
    tap(sim, WALL)
    assert not e.haunts                                         # jammed: nothing is cast
    step(sim, n=game.VERSUS_JAM_FRAMES)
    tap(sim, WALL)
    assert e.haunts


def test_the_scripted_phantom_is_jammed_for_as_long_as_ever():
    s = make_sim().reset(seed=3)
    s.enemy.jam(10 * 60)
    assert s.enemy.jammed == 10 * 60


def test_arriving_from_a_blink_it_catches_no_one_for_a_moment(sim):
    """A blink onto a runner was a catch half a second after its outline showed: bots playing the
    Phantom won nearly every round with it.  It puts the body there; the catch is still to make."""
    sim.god = False
    e, p = sim.enemy, sim.runners[0].player
    e.dread = game.VERSUS_DREAD_MAX
    tap(sim, BLINK)
    target = e.haunts[0]
    health = p.health
    for _ in range(game.VERSUS_BLINK_TELL_FRAMES + 2):
        p.world_x, p.y, p.invincible = target['x'], game.GROUND_Y, 0      # stood right where it lands
        step(sim)
    assert abs(e.world_x - p.world_x) < 60 and p.health == health
    assert e.attack_cooldown > 0
    for _ in range(game.VERSUS_BLINK_ARRIVE_FRAMES + 5):
        p.world_x, p.invincible = e.world_x, 0
        step(sim)
    assert p.health < health                                    # and then it can
