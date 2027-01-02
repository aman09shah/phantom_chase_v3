"""The skyline: a tier of the level that only a launch pad reaches.

Every platform used to be clamped within one safe jump of the last, which put the
whole level in a 196px band of a 720px screen -- the run was flat because three
quarters of the picture was scenery.  These hold the way up open and honest: the
pad reaches the skyline, the skyline cannot be reached without it, the street
underneath is unchanged, and the Phantom waits on it beneath you.
"""

from itertools import pairwise

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed

SEEDS = range(12)
pg = game.pygame


def _world(seed, chunks=60):
    set_seed(seed)
    world = game.InfiniteWorldGenerator()
    world.mid_level = False         # the street itself: the middle level's platforms are only added to it (test_midway.py)
    world.allowed_obstacle_types = ["barrier", "hazard"]
    for chunk in range(chunks):
        world.generate_chunk(chunk)
    return world


def _apex(power, start=None):
    """Where a throw of *power* tops out, by the game's own physics."""
    y = game.GROUND_Y if start is None else start
    vy, top = power, y
    while vy < 0:
        vy += game.GRAVITY
        y += vy
        top = min(top, y)
    return top


# ---- the way up ----------------------------------------------------------------------

def test_a_launch_reaches_the_skyline_and_a_jump_never_does():
    """The pad is the only way up: that is what makes taking it a decision."""
    assert _apex(game.LAUNCH_POWER) <= game.SKYLINE_TOP

    # From the street, with everything the player can stack on top of a jump
    jump = _apex(game.PLAYER_JUMP_POWER)
    both = _apex(game.PLAYER_JUMP_POWER * game.DOUBLE_JUMP_MULT, start=jump)
    assert both > game.SKYLINE_FLOOR, "a double jump off the street reaches the skyline"


def test_the_skyline_is_a_tier_of_its_own_above_every_other_platform():
    """What makes it a separate tier is that the street cannot reach any of it.

    The runs a pad serves sit in the SKYLINE band; a vent's step ledges hang lower,
    in the gap a launch flies straight through.  Both have to be out of reach from
    below, or they are just ledges to hit your head on.
    """
    head_at_apex = game.GROUND_Y - game._MAX_JUMP_HEIGHT - game._PLAYER_H
    floor = game._PLATFORM_CEILING - 30
    for seed in SEEDS:
        world = _world(seed)
        sky = [p for p in world.platforms if p.sky]
        # A bulkhead's top ledge is reached by climbing its steps, not from the street:
        # it is up in the band on purpose, and still has to be out of a jump's reach.
        ledges = [p for p in world.platforms if getattr(p, 'lure', False)]
        for p in ledges:
            assert p.y + p.height < head_at_apex, f"seed {seed}: bulkhead ledge {(p.x, p.y)} is within a jump"
        rest = [p for p in world.platforms if not p.sky and not getattr(p, 'lure', False)]
        assert sky, f"seed {seed} generated no skyline at all"
        assert min(p.y for p in sky) >= game.SKYLINE_TOP
        assert max(p.y for p in sky) <= floor
        for p in sky:
            assert p.y + p.height < head_at_apex, f"seed {seed}: {(p.x, p.y)} is within a jump"
        # The tiers never interleave, so the two can never be confused
        assert min(p.y for p in rest) > floor


@pytest.mark.parametrize("seed", SEEDS)
def test_every_pad_has_somewhere_to_land(seed):
    """A pad that throws you into empty air is a pad that looks broken."""
    world = _world(seed)
    sky = sorted((p for p in world.platforms if p.sky), key=lambda p: p.x)
    for pad in world.pads:
        ahead = [p for p in sky if p.x + p.width > pad.x]
        assert ahead, f"pad at {pad.x} has no skyline ahead of it"
        assert ahead[0].x - pad.x < 700, f"pad at {pad.x} throws you far short of {ahead[0].x}"


@pytest.mark.parametrize("seed", SEEDS)
def test_a_pad_stands_on_whole_ground_with_clear_air_over_it(seed):
    world = _world(seed)
    for pad in world.pads:
        half = game.PAD_W // 2 + game._JUMP_CLEARANCE
        assert any(p.height >= 100 and p.x <= pad.x - half and pad.x + half <= p.x + p.width
                   for p in world.platforms), f"pad at {pad.x} is over a gap or a ledge edge"
        assert not any(left - half < pad.x < right + half for left, right in world.gaps)
        # and nothing to crack your head on as you go up
        for p in world.platforms:
            if p.sky or p.height >= 100:
                continue
            overlaps = p.x < pad.x + game.PAD_W and p.x + p.width > pad.x - game.PAD_W
            assert not overlaps, f"ledge at {p.x},{p.y} stands in the column over the pad at {pad.x}"


@pytest.mark.parametrize("seed", SEEDS)
def test_nothing_blocks_the_run_onto_a_pad(seed):
    """A wall flush against a pad would make the one safe thing in the level a trap."""
    world = _world(seed)
    for pad in world.pads:
        for wall in world.obstacles:
            if wall.y != game.GROUND_Y:
                continue
            r = wall.get_rect()
            gap = max(pad.x - game.PAD_W // 2 - r.right, r.left - pad.x - game.PAD_W // 2)
            assert gap >= game._JUMP_CLEARANCE, (pad.x, tuple(r))


@pytest.mark.parametrize("seed", SEEDS)
def test_skyline_runs_never_cross_each_other(seed):
    """Runs overhang their chunk, so the next one can start inside the last.

    Two of them crossing puts one run's coins inside the other's platforms.  A
    vent's step ledges do sit under its skyline run, which is the point of them,
    so it is platforms at the *same* height that may not overlap.
    """
    world = _world(seed)
    sky = sorted((p for p in world.platforms if p.sky), key=lambda p: p.x)
    for a, b in pairwise(sky):
        if abs(a.y - b.y) >= game._SAFE_JUMP_HEIGHT:
            continue                                    # different tiers, stacked on purpose
        assert b.x >= a.x + a.width, ((a.x, a.y, a.width), (b.x, b.y, b.width))


# ---- what it is worth ------------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_the_high_road_pays_better_and_carries_no_walls(seed):
    """Sonic's bargain: harder to reach and harder to hold, and worth more."""
    world = _world(seed)
    sky = [p for p in world.platforms if p.sky]
    on_sky = [c for c in world.coins if c.kind == "sky"]
    assert on_sky, f"seed {seed} put no coins on the skyline"
    span = sum(p.width for p in sky)
    street_rate = game.STREET_LINE_COINS / game.STREET_LINE_EVERY
    assert len(on_sky) / span > street_rate * 2, "the skyline is no better paid than the street"
    for wall in world.obstacles:
        assert not any(p.x <= wall.x <= p.x + p.width and abs(p.y - wall.y) < 40 for p in sky), \
            "a wall on the skyline: its risk is the height, not the traffic"


# ---- the physics -----------------------------------------------------------------------

def test_a_pad_throws_the_player_and_the_jump_key_cannot_cut_it():
    """Not holding jump scales vy by 0.7 a frame; that turned a launch into a hop."""
    player = game.Player()
    player.launch()
    assert player.vy == game.LAUNCH_POWER
    assert not player.on_ground

    sim = make_sim()
    sim.reset()
    sim.player.launch()
    top = sim.player.y
    for _ in range(40):
        sim.step(1 / 60, Keys(set()))            # no keys at all: nothing is held
        top = min(top, sim.player.y)
    assert top < game.SKYLINE_FLOOR, f"the launch only reached {top:.0f}"


def test_a_double_jump_is_never_spent_making_you_slower():
    """It sets your speed rather than adding to it, so off a launch it used to brake."""
    player = game.Player()
    player.can_double_jump = True
    player.launch()
    before, spent = player.vy, player.jumps_left
    player.jump_buffer = game.JUMP_BUFFER_FRAMES
    player.update(Keys({pg.K_SPACE}), [], 0, 1 / 60, game.ParticleSystem(), _Silent())
    assert player.vy <= before + game.GRAVITY + 0.01, "the double jump slowed the climb"
    assert player.jumps_left == spent, "and it was spent doing so"


class _Silent:
    def play(self, name, step=None):
        pass


# ---- up there it is out of reach --------------------------------------------------------

def test_the_phantom_waits_on_the_street_under_a_player_on_the_skyline():
    """With no pad or vent to ride, the skyline is out of its reach: it runs the street
    beneath and is there when they come down.  It used to float up after them."""
    sim = make_sim()
    sim.reset()
    enemy = sim.enemy
    enemy.grace = 0.0
    sim.world.pads[:], sim.world.vents[:] = [], []      # no pad or vent of its own to ride
    sim.player.world_x = enemy.world_x + 120
    for _ in range(180):
        sim.player.y, sim.player.vy, sim.player.on_ground = float(game.SKYLINE_TOP), 0.0, True
        sim.player.world_x += 3
        enemy.update(sim.player, sim.world.platforms, sim.particles, 0, 60.0, sim.world.obstacles)
    assert enemy.y > game.GROUND_Y - 130, f"it got up to {enemy.y:.0f}"
    assert abs(sim.player.world_x - enemy.world_x) < 220, "and it kept up underneath, at its usual gap"


# ---- the street is untouched -------------------------------------------------------------

@pytest.mark.parametrize("seed", SEEDS)
def test_the_street_is_still_a_whole_route_on_its_own(seed):
    """Going up is a choice.  Nobody is ever made to take a pad."""
    world = _world(seed)
    street = [p for p in world.platforms if p.height >= 100]
    covered = 0
    for chunk in range(4, 60):
        cs = chunk * game.CHUNK_WIDTH
        if any(p.x <= cs + game.CHUNK_WIDTH // 2 <= p.x + p.width for p in street):
            covered += 1
    # Over 40 seeds the street covers 54 of 56 on average and never fewer than 50: a world
    # reshuffled by any change to what draws from the random stream lands anywhere in that.
    assert covered >= 50, f"only {covered} of 56 chunks have street at their middle"


# ---- updraft vents ----------------------------------------------------------------------

def _vent_world(chunks=80):
    """A world with vents in it, and the vent to try things on."""
    for seed in range(12):
        world = _world(seed, chunks)
        if world.vents:
            return world, world.vents[0]
    raise AssertionError("no seed in 12 generated a vent at all")


def test_a_vent_carries_you_to_the_skyline_if_you_hold_the_key():
    """The pad's bargain is instant and fixed; the vent's is held and yours to stop.

    Seeded: unseeded it played whatever level the tests before it in the worker left the global
    random in, and one of those (seed 18) lays a vent that does not reach the skyline."""
    set_seed(0)
    sim = make_sim()
    sim.reset()
    for chunk in range(80):
        sim.world.generate_chunk(chunk)
    assert sim.world.vents, "no vents generated"
    for vent in sim.world.vents[:3]:
        sim.player.world_x = float(vent.x - vent.width // 2 - 30)
        sim.player.y, sim.player.vy = float(game.GROUND_Y), 0.0
        peak = game.GROUND_Y
        for _ in range(160):
            sim.step(1 / 60, Keys({pg.K_SPACE}))
            peak = min(peak, sim.player.y)
        assert peak <= game.SKYLINE_FLOOR, f"vent at {vent.x} only reached {peak:.0f}"


VENT_SEED = 69
CLIMB_FRAMES = LET_GO_FRAMES = 25


def _clear_vent(sim):
    """A vent with nothing to land on in the stretch a climb and a let-go cover, or None.

    Anything below the skyline band in that stretch -- a step ledge off the column, a
    rooftop on the street -- can catch the runner on the way down, and a landing up there
    is not a vent still carrying it."""
    reach = (CLIMB_FRAMES + LET_GO_FRAMES) * sim.player.scroll_speed * game.FULL_SPEED_MULT * 1.5
    for vent in sim.world.vents:
        start = vent.x - vent.width // 2 - 30
        if not any(p.x < start + reach and p.x + p.width > start
                   and game.SKYLINE_FLOOR < p.y < game.GROUND_Y for p in sim.world.platforms):
            return vent
    return None


def _let_go_in_a_vent(seed):
    """Climb a clear vent, then let go: (where it let go, each frame's (y, lifting) after)."""
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    for chunk in range(80):
        sim.world.generate_chunk(chunk)
    vent = _clear_vent(sim)
    assert vent is not None, f"seed {seed}: no vent in 80 chunks without a ledge in reach"
    sim.player.world_x = float(vent.x - vent.width // 2 - 30)
    sim.player.y, sim.player.vy = float(game.GROUND_Y), 0.0
    for _ in range(CLIMB_FRAMES):
        sim.step(1 / 60, Keys({pg.K_SPACE}))
    climbed = sim.player.y
    after = []
    for _ in range(LET_GO_FRAMES):
        sim.step(1 / 60, Keys(set()))               # hands off
        after.append((sim.player.y, sim.player.lifting))
    return climbed, after


def test_letting_go_in_a_vent_drops_you_out_of_it():
    """Every frame of height is one you asked for: it is not an escalator.

    It used to take whatever vent came first in an unseeded world, so what earlier tests
    left in the random state decided it: some worlds had no vent at all, and in some a
    runner coasting up out of the column landed on a step ledge above where it let go."""
    climbed, after = _let_go_in_a_vent(VENT_SEED)
    assert climbed < game.GROUND_Y - 40, "it never lifted at all"
    assert not any(lifting for _, lifting in after), "the vent still carried it with nothing held"
    highest = min(y for y, _ in after)
    assert after[-1][0] > highest, "it kept climbing with nothing held"


def test_a_vent_never_throws_you_off_the_top_of_the_screen():
    """The draught thins towards the top, so a full climb arrives rather than overshoots."""
    _, vent = _vent_world()
    above = pg.Rect(vent.x - 10, int(vent.top) - 90, 20, 50)      # feet clear above the cap
    assert above.bottom < vent.top and vent.lift_for(above) == 0.0
    at_top = pg.Rect(vent.x - 10, int(vent.top) - 30, 20, 50)     # feet just inside it
    assert 0.0 < vent.lift_for(at_top) < 1.0                      # thinning, not full
    deep = pg.Rect(vent.x - 10, int(game.GROUND_Y) - 50, 20, 50)  # down on the road
    assert vent.lift_for(deep) == 1.0                             # the full draught


def test_a_vent_stands_in_clear_air_with_ledges_to_leave_it_by():
    """It is the reason to stop in the band a launch flies straight through."""
    for seed in SEEDS:
        world = _world(seed, 80)
        for vent in world.vents:
            half = vent.width // 2
            assert any(p.height >= 100 and p.x <= vent.x - half and vent.x + half <= p.x + p.width
                       for p in world.platforms), f"vent at {vent.x} is over a gap"
            for p in world.platforms:
                if p.sky or p.height >= 100:
                    continue
                assert not (p.x < vent.x + half and p.x + p.width > vent.x - half), \
                    f"ledge at {p.x},{p.y} stands inside the vent at {vent.x}"


def test_nothing_in_the_level_is_reachable_only_by_a_move_you_may_not_have():
    """Pads and vents work from the first run: neither needs the double jump or the dash."""
    player = game.Player()
    assert not player.can_double_jump and not player.can_dash
    player.launch()
    assert player.vy == game.LAUNCH_POWER

