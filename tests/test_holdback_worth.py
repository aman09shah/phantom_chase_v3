"""Holdback earns its place: where it was measured to pay, a scripted player that holds back
there does better than the same player that does not.

The spec named six places Holdback should help.  Each was measured on generated levels or
in whole runs, holding back against not.  It pays on a rooftop run, over a gap's arc of coins,
under a falling bomb, and in letting the Rookie close for a perfect dash, and those are
tested here.  It was measured not to pay, so nothing here claims it does, at a launch pad or
a vent (the skyline past each is laid out for a full-speed throw), on a ledge with a pit past
it (landing on the ledge gained no coins and saved no falls), against the Cyber Gun's shot,
and in letting the Hunter close (it lands more catches than the stagger saves).
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.perception import gap_distance, wall_distance
from phantom.runner import make_sim
from phantom.seeding import set_seed

# Measurements over whole scripted runs: run before reporting a batch (docs/workflow.md).
pytestmark = pytest.mark.slow

pg = game.pygame
HOLD_FROM_PX = 160          # a player who holds back for something starts this far before it


def _level(seed, chunks):
    """A run's level, each chunk built for the speed it will be played at, as a run builds it."""
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    sim.world.calendar = False          # the street and its roofs alone: no walls or spikes, as these were measured
    for c in range(chunks):
        ahead = max(0.0, (c * game.CHUNK_WIDTH - 2 * game.WIDTH - game.SPAWN_X) / game.DIFFICULTY_STEP_PX)
        sim.world.speed_factor = game.speed_factor(ahead + 1.0)
        sim.world.generate_chunk(c)
    return sim


def _place(sim, x):
    """The runner on the street at *x*, at full speed for that distance, the Phantom far behind."""
    p = sim.player
    p.world_x, p.y, p.vy, p.on_ground = float(x), float(game.GROUND_Y), 0.0, True
    p.distance = x - game.SPAWN_X
    p.vx = game.BASE_SCROLL_SPEED * game.speed_factor(p.distance / game.DIFFICULTY_STEP_PX) * game.FULL_SPEED_MULT
    sim.enemy.world_x = p.world_x - 4000
    return p


def _on_street(sim, x):
    return any(pl.is_ground and pl.x <= x <= pl.x + pl.width for pl in sim.world.platforms)


def _flat_street(sim):
    """Nothing but one endless street: no pits, walls, pads, vents or threats."""
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    return sim


class Jumper:
    """The scripted players' terrain rule: jump a gap or a wall within *lookahead*."""

    def __init__(self, lookahead, hold=14):
        self.lookahead, self.hold, self.left, self.rest = lookahead, hold, 0, 0

    def __call__(self, sim):
        p = sim.player
        if self.left:
            self.left -= 1
            self.rest = 0 if self.left else 2
            return {pg.K_SPACE}
        if self.rest:
            self.rest -= 1
        elif p.on_ground and min(gap_distance(p, sim.world.platforms),
                                 wall_distance(p, sim.world.platforms, sim.world.obstacles)) < self.lookahead:
            self.left = self.hold - 1
            return {pg.K_SPACE}
        return set()


# ---- a rooftop run: roofs a full-speed jump overshoots ------------------------------------

ROOF_SEEDS = range(2)
ROOF_CHUNKS = 40
ROOF_LOOKAHEADS = (45, 75, 105)


def _rooftop_runs(sim):
    """The world's rooftop runs -- the ones the in-run Holdback tip fires before -- past the
    opening chunks."""
    return [rs for rs in sim.world.rooftop_runs() if rs[0].x > 6 * game.CHUNK_WIDTH]


def _ride_rooftops(seed, index, lookahead, hold_back):
    """Up onto the first roof and off each roof's end at *lookahead*: (share of the run's
    coins taken, whether it kept to the roofs the whole way), or None with no street to start on."""
    sim = _level(seed, ROOF_CHUNKS)
    roofs = _rooftop_runs(sim)[index]
    first, last = roofs[0], roofs[-1]
    a, b = first.x - game._COIN_CLEARANCE, last.x + last.width + game._COIN_CLEARANCE
    coins = [c for c in sim.world.coins if a <= c.x <= b and c.kind != 'grid']
    if not coins or not _on_street(sim, first.x - 400):
        return None
    p = _place(sim, first.x - 400)
    left = rest = 0
    touched, street = set(), False
    for _ in range(500):
        front = p.world_x + p.width / 2
        held = set()
        if left:
            left -= 1
            held.add(pg.K_SPACE)
            rest = 0 if left else 2
        elif rest:
            rest -= 1
        elif p.on_ground:
            on = next((r for r in roofs if r.x <= p.world_x <= r.x + r.width and abs(r.y - p.y) < 3), None)
            target = on.x + on.width if on is not None else first.x if front < first.x else None
            if target is not None and target - front < lookahead:
                left = 13
                held.add(pg.K_SPACE)
        if hold_back and first.x - HOLD_FROM_PX < front < b:
            held.add(pg.K_LEFT)
        sim.step(1 / 60, Keys(held))
        if p.on_ground:
            touched |= {i for i, r in enumerate(roofs) if r.x <= p.world_x <= r.x + r.width and abs(r.y - p.y) < 3}
            street |= abs(p.y - game.GROUND_Y) < 3 and first.x < p.world_x < last.x + last.width
        if p.world_x > b + 50:
            break
    return sum(c.collected for c in coins) / len(coins), len(touched) == len(roofs) and not street


def test_holding_back_keeps_you_on_a_rooftop_run():
    """The roofs are laid out in pixels, so the faster the run the further a full-speed jump
    off one carries past the next: held back, it lands on them and takes their coin line."""
    results = {True: [], False: []}
    for seed in ROOF_SEEDS:
        for index in range(len(_rooftop_runs(_level(seed, ROOF_CHUNKS)))):
            for look in ROOF_LOOKAHEADS:
                pair = {h: _ride_rooftops(seed, index, look, h) for h in (True, False)}
                if None not in pair.values():
                    for h, r in pair.items():
                        results[h].append(r)
    n = len(results[True])
    assert n >= 30, f"only {n} rooftop attempts: the comparison would mean nothing"
    kept = {h: sum(k for _, k in rs) / n for h, rs in results.items()}
    coins = {h: sum(c for c, _ in rs) / n for h, rs in results.items()}
    assert kept[True] > kept[False] + 0.4, kept
    assert coins[True] > coins[False] + 0.15, coins


# ---- a gap's arc of coins ---------------------------------------------------------------

ARC_SEEDS = range(4)            # 3 gave 28 attempts once the laser gate got a trigger zone
ARC_CHUNKS = 40
ARC_LOOKAHEADS = (40, 70, 100, 130)


def _arcs(sim):
    """The world's arcs of coins over a gap -- the ones the in-run Holdback tip fires before --
    past the opening chunks."""
    return [(span, gap) for span, gap in sim.world.coin_arcs() if span[0] > 6 * game.CHUNK_WIDTH]


def _jump_an_arc(seed, index, lookahead, hold_back):
    """The share of a gap's arc of coins taken jumping it, or None with no street to start on."""
    sim = _level(seed, ARC_CHUNKS)
    (left, right), (gap_left, _) = _arcs(sim)[index]
    if not _on_street(sim, gap_left - 400):
        return None
    coins = [c for c in sim.world.coins if c.kind == 'trail' and left <= c.x <= right]
    p = _place(sim, gap_left - 400)
    jumper, hp, took_off = Jumper(lookahead), p.health, False
    for _ in range(400):
        held = jumper(sim)
        took_off = took_off or not p.on_ground
        if hold_back and p.world_x + p.width / 2 > gap_left - HOLD_FROM_PX and not (took_off and p.on_ground):
            held.add(pg.K_LEFT)
        sim.step(1 / 60, Keys(held))
        if p.health < hp or (p.world_x > right + 100 and p.on_ground):
            break
    return sum(c.collected for c in coins) / len(coins)


def test_holding_back_takes_more_of_a_coin_arc():
    """An arc traces a jump over its gap, and a full-speed jump runs flatter and longer than
    the arc does: held back over the gap, more of the line is taken, and more often all of it."""
    shares = {True: [], False: []}
    for seed in ARC_SEEDS:
        for index in range(len(_arcs(_level(seed, ARC_CHUNKS)))):
            for look in ARC_LOOKAHEADS:
                pair = {h: _jump_an_arc(seed, index, look, h) for h in (True, False)}
                if None not in pair.values():
                    for h, s in pair.items():
                        shares[h].append(s)
    n = len(shares[True])
    assert n >= 30, f"only {n} arc attempts: the comparison would mean nothing"
    mean = {h: sum(s) / n for h, s in shares.items()}
    whole = {h: sum(x == 1.0 for x in s) / n for h, s in shares.items()}
    assert mean[True] > mean[False] + 0.05, mean
    assert whole[True] > whole[False], whole


# ---- a bomb: let it land ahead of you ---------------------------------------------------

BOMB_DISTANCES_M = (0, 150, 300, 600, 1000)     # slow to fast: the speed ramp is by distance
BOMB_REACTIONS = (0, 4, 8, 12)                  # frames after the drop the player eases off


def _under_a_bomb(metres, reaction, hold_back):
    """Is a runner on a clear street hit by a bomb dropped where it will be?"""
    set_seed(0)
    sim = make_sim()
    sim.reset()
    _flat_street(sim)
    sim.enemy.active = False
    p = sim.player
    p.distance = metres * game.PX_PER_M
    for _ in range(60):                         # up to full speed for that distance
        sim.step(1 / 60, Keys())
    heli = sim.heli_bomber
    heli.world_x = sim.camera.x + game.HELI_SCREEN_X
    heli._drop_bomb(p, sim.camera.x, sim.sound, sim.particles, sim.world.platforms)
    hp = p.health
    for frame in range(game.BOMB_FALL_FRAMES + 5):
        sim.step(1 / 60, Keys({pg.K_LEFT} if hold_back and frame >= reaction else ()))
    return p.health < hp


def test_holding_back_lets_a_bomb_land_ahead_of_you():
    """A bomb is aimed where you will be at the speed you are going: run on and it lands on
    you, at any speed; ease off soon after it drops and it goes off ahead of you."""
    for metres in BOMB_DISTANCES_M:
        assert _under_a_bomb(metres, 0, hold_back=False), f"at {metres} m a bomb missed a runner who ran on"
        for reaction in BOMB_REACTIONS:
            assert not _under_a_bomb(metres, reaction, hold_back=True), (metres, reaction)


# ---- the Rookie's lunge: let it close, then dash ----------------------------------------

LUNGE_SEEDS = range(12)
LUNGE_S = 40
LUNGE_WINDOW_PX = 400       # holds back while the Phantom is this close behind, dash ready


def _chase(seed, hold_back):
    """(perfect dashes, catches) on an endless clear street against the Rookie, dashing the
    moment a dash would be perfect, and never dying, so every catch is counted."""
    set_seed(seed)
    sim = make_sim({'dash': 2})
    sim.reset()
    _flat_street(sim)
    sim.game_time = game.PHANTOM_GRACE_S        # past its slow start
    p = sim.player
    perfect = catches = dashing = 0
    for _ in range(LUNGE_S * 60):
        e = sim.enemy
        held = set()
        behind = p.world_x - e.world_x
        level = abs(p.y - e.y) < game.PERFECT_DASH_DY
        ready = (p.can_dash and p.dash_cooldown <= 0 and p.dash_timer <= 0
                 and p._since_ready >= game.PERFECT_READY_FRAMES and e.stunned <= 0)
        if dashing:
            held.add(pg.K_LSHIFT)
            dashing -= 1
        elif ready and ((0 < behind < game.PERFECT_DASH_PX and level and e.vx > p.running_speed())
                        or (e.telegraph and 0 < behind < game.PERFECT_TELL_PX)):
            held.add(pg.K_LSHIFT)
            dashing = 1
        if hold_back and ready and 0 < behind < LUNGE_WINDOW_PX and level:
            held.add(pg.K_LEFT)
        hp = p.health
        perfect += sim.step(1 / 60, Keys(held))['perfect']
        catches += p.health < hp and p.last_hurt_by == 'phantom'
        p.health = p.max_health
    return perfect, catches


def test_the_rookie_comes_for_a_perfect_dash_without_being_waited_for():
    """It used to take five seconds to come back from each stagger, and easing off with a dash
    in hand brought it back sooner: half as many perfect dashes again (72 to 48 here), and fewer
    catches.  Off the screen it now makes that ground up by itself (tests/test_catch_up.py), so
    a runner at full speed is given as many (72 each, 15 November) and holding back for it only
    lets it gain, as the guide says it does: twice the catches."""
    runs = {h: [_chase(seed, h) for seed in LUNGE_SEEDS] for h in (True, False)}
    perfect = {h: sum(pf for pf, _ in rs) for h, rs in runs.items()}
    catches = {h: sum(c for _, c in rs) for h, rs in runs.items()}
    assert perfect[False] >= perfect[True] > 0, perfect
    assert catches[True] > catches[False], catches
