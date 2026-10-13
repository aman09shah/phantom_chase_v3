"""The redesigned world: neon-rail platforms, the Hard Light road, sentinel gun and drone.

What can be pinned without looking at it: that a platform is a dark slab under a rail in its
district's colour, throwing that colour down, so it reads against a city left as bright as it
was; that the road is dark under a bright edge; that a pit's edge is marked and a join between
two pieces of road is not; and that the gun's reticle sits on the player and closes as it
charges.  What it looks like is checked by rendering it (the phantom-visual-check skill).
"""

from phantom.headless import game
from phantom.nulls import NullParticles, NullSound

pg = game.pygame


def _surface(fill):
    s = game.gfx.surface((game.WIDTH, game.HEIGHT))
    s.fill(fill)
    return s


# ---- platforms ---------------------------------------------------------------------------

def _platform(edge, fill=(0, 0, 0)):
    surface = _surface(fill)
    plat = game.Platform(300, 300, 200, 22)
    plat.edge = edge
    plat.draw(surface, 0, 0.0)
    return surface


def _dominant(rgb):
    return max(range(3), key=lambda i: rgb[i])


def test_a_platform_is_a_dark_slab_on_a_city_as_light_as_it_was():
    body = _platform((0, 255, 255), fill=(120, 120, 140)).get_at((400, 312))[:3]
    assert max(body) < 45, f"its body is {body}: as light as the city behind it"


def test_a_platforms_rail_is_lit_in_its_districts_colour():
    for edge in ((255, 100, 0), (0, 255, 255), (180, 0, 255)):
        rail = _platform(edge).get_at((300 + 37, 302))[:3]
        assert max(rail) > 200 and _dominant(rail) == _dominant(edge), (edge, rail)


def test_a_platform_throws_its_colour_down_on_what_is_under_it():
    for edge in ((255, 100, 0), (0, 255, 255)):
        under = _platform(edge).get_at((400, 300 + 22 + 12))[:3]
        assert max(under) > 30 and _dominant(under) == _dominant(edge), (edge, under)


# ---- the road ----------------------------------------------------------------------------

def test_the_road_is_dark_under_a_bright_edge():
    surface = _surface((120, 120, 140))
    road = game.Platform(0, game.GROUND_Y, game.WIDTH, 150)
    road.edge = (0, 255, 255)
    road.draw(surface, 0, 0.0)
    body = [max(surface.get_at((x, y))[:3]) for x in range(100, 1200, 7) for y in range(game.GROUND_Y + 20, game.HEIGHT, 7)]
    edge = surface.get_at((640, game.GROUND_Y))[:3]
    mean = sum(body) / len(body)
    assert mean < 50, f"the road's body averages {mean:.0f}: as light as the city behind it"
    assert max(edge) > 200, f"its edge is {edge}"


def test_only_a_pit_edge_is_marked_not_the_join_between_two_pieces_of_road():
    a = game.Platform(0, game.GROUND_Y, 800, 150)
    b = game.Platform(800, game.GROUND_Y, 800, 150)      # joins a
    c = game.Platform(1800, game.GROUND_Y, 800, 150)     # a pit between b and c
    ledge = game.Platform(900, game.GROUND_Y - 150, 200, 25)
    game.mark_pit_edges([a, b, c, ledge])
    assert not a.open_right and not b.open_left
    assert b.open_right and c.open_left
    assert not ledge.is_ground


def test_a_pit_edge_is_drawn_and_a_join_is_not():
    def column(platforms, x):
        surface = _surface((0, 0, 0))
        game.mark_pit_edges(platforms)
        for p in platforms:
            p.draw(surface, 0, 0.0)
        return sum(1 for y in range(game.GROUND_Y + 30, game.HEIGHT, 2)
                   if surface.get_at((x, y))[0] > 200)
    joined = column([game.Platform(0, game.GROUND_Y, 600, 150), game.Platform(600, game.GROUND_Y, 700, 150)], 600)
    pit = column([game.Platform(0, game.GROUND_Y, 600, 150), game.Platform(700, game.GROUND_Y, 600, 150)], 599)
    assert joined == 0, "a join between two pieces of road was drawn as an edge"
    assert pit > 10, "the edge of a pit is not marked"


# ---- walls and spikes -----------------------------------------------------------------------

def _obstacle(kind, fill=(0, 0, 0), t=0.0):
    surface = _surface(fill)
    o = game.Obstacle(400, game.GROUND_Y, kind)
    o.phase = 0.0
    o.draw(surface, 0, t)
    return surface, o.get_rect()


def test_a_wall_is_solid_and_framed_by_the_menus_brackets():
    surface, r = _obstacle('barrier', fill=(200, 0, 0))
    core = surface.get_at(r.center)[:3]
    assert core[0] < 60, f"{core}: the city shows through a wall, so it reads as passable"
    corner = surface.get_at((r.x, r.y - 3))[:3]
    assert min(corner) > 200, f"{corner}: no white bracket on the wall's corner"


def test_spikes_are_white_hot_at_the_tip():
    surface, r = _obstacle('hazard')
    tip = surface.get_at((r.centerx, r.y + 3))[:3]
    assert min(tip) > 180, f"{tip}: the point of the spike does not burn"


def test_current_courses_through_the_spikes():
    def current(t):
        """Where it burns white in the spikes' bodies, below their tips."""
        surface, r = _obstacle('hazard', t=t)
        return frozenset((x, y) for x in range(r.x, r.right) for y in range(r.y + 12, r.bottom - 8)
                         if min(surface.get_at((x, y))[:3]) > 200)
    frames = [current(k / 60) for k in range(12)]
    assert all(frames), "a frame with no current in the spikes"
    assert len(set(frames)) > 6, f"only {len(set(frames))} different paths in 12 frames: the current does not move"


# ---- the bulkhead ------------------------------------------------------------------------

from phantom_chase import shatter  # noqa: E402
from phantom_chase.tuning import BULKHEAD_STEP_RISE, BULKHEAD_STEP_W, BULKHEAD_STEPS  # noqa: E402


def _near(p, q, tol=0.5):
    return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol


def test_a_bulkhead_has_one_fracture_from_one_impact_on_its_first_step():
    impact, cracks = shatter.fracture(1000)
    assert 1000 < impact[0] < 1000 + BULKHEAD_STEP_W
    assert game.GROUND_Y - BULKHEAD_STEP_RISE < impact[1] < game.GROUND_Y
    for i, (line, _) in enumerate(cracks):     # every crack starts at the impact, or on another crack
        start = line[0]
        others = [p for j, (other, _) in enumerate(cracks) if j != i for p in other]
        assert _near(start, impact) or any(_near(start, p) for p in others), start


def test_the_fracture_runs_through_every_step():
    _, cracks = shatter.fracture(1000)
    for i in range(BULKHEAD_STEPS):
        step = game.pygame.Rect(1000 + i * BULKHEAD_STEP_W, game.GROUND_Y - (i + 1) * BULKHEAD_STEP_RISE,
                                BULKHEAD_STEP_W, (i + 1) * BULKHEAD_STEP_RISE)
        assert any(step.collidepoint(p) for line, _ in cracks for p in line), f"no crack in step {i + 1}"


def test_a_fracture_is_the_same_every_time_and_differs_between_bulkheads():
    assert shatter.fracture(1000) == shatter.fracture(1000)
    assert shatter.fracture(1000)[1] != shatter.fracture(2400)[1]


def test_every_step_shows_its_cracks_as_dark_gaps():
    surface = _surface((0, 0, 0))
    steps, _ = game.bulkhead(300, 0, ('bulkhead', 'test', 300))
    for s in steps:
        s.draw(surface, 0, 0.0)
    for s in steps:
        r = s.get_rect().inflate(-8, -8)
        gaps = sum(1 for x in range(r.x, r.right) for y in range(r.y, r.bottom)
                   if max(surface.get_at((x, y))[:3]) < 22)
        assert gaps > 5, f"step {s.height // BULKHEAD_STEP_RISE}: no cracks to be seen"


def test_the_shards_are_the_bulkheads_own_plating():
    assert shatter.PLATING == game.Obstacle.BULKHEAD_PANEL


# ---- the Cyber Gun ------------------------------------------------------------------------

def _gun_charging(frames):
    gun = game.CyberGun()
    player = game.Player()
    player.world_x, player.y = 1300.0, float(game.GROUND_Y)
    gun.update(gun.appear_time, player, 1000, NullParticles(), NullSound())
    gun.last_damage_time = gun.appear_time - gun.no_damage_threshold
    for _ in range(frames):
        gun.update(gun.appear_time + 0.01, player, 1000, NullParticles(), NullSound())
    return gun, player


def test_the_gun_shows_no_reticle_until_it_charges():
    gun, _ = _gun_charging(0)
    gun.charge_timer = 0
    assert gun.lock_on() is None


def test_the_reticle_sits_on_the_player_and_closes_as_the_gun_charges():
    early, player = _gun_charging(5)
    late, _ = _gun_charging(game.CYBER_GUN_CHARGE_FRAMES - 2)
    x, y, r_early = early.lock_on()
    assert x == player.world_x - 1000
    assert y == player.y - player.height // 2
    assert late.lock_on()[2] < r_early


# ---- the Heli Bomber ----------------------------------------------------------------------

def test_the_drone_and_a_falling_bomb_draw():
    surface = _surface((0, 0, 0))
    heli = game.HeliBomber()
    heli.active, heli.appear_anim, heli.world_x = True, 1.0, 640
    heli.bombs.append(game.HeliBomb(640, 70, 800, game.GROUND_Y))
    heli.bombs[0].frame = game.HeliBomb.FALL_FRAMES // 2
    heli.draw(surface, 0, 1.0)
    lit = sum(1 for x in range(560, 720, 2) for y in range(20, 110, 2) if max(surface.get_at((x, y))[:3]) > 60)
    marker = sum(1 for x in range(700, 900, 2) if max(surface.get_at((x, game.GROUND_Y))[:3]) > 60)
    assert lit > 150 and marker > 10, (lit, marker)
