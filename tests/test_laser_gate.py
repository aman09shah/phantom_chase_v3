"""The laser gate: the obstacle that asks for Holdback.

Two pylons across the street with a beam between them, too tall to jump.  It is ARMED --
live, flickering -- from the moment it comes on screen, and a runner who reaches it armed is
hit every time.  Holding back in its trigger zone, a strip on the street before it, powers it
down until the runner is past; then it re-arms, and zaps a Phantom that runs into it.  No
rhythm and no timing: the old gate blinked on a clock synced to the runner, and Holdback did
not reliably make it safe, so it was replaced.  The dash still goes through a live beam and a
shield still takes it.
"""

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.perception import gap_distance, wall_distance
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts, stats_view

pg = game.pygame
DOWN = game.LASER_GATE_POWER_DOWN_FRAMES


# ---- the gate on its own ------------------------------------------------------------------

def test_a_gate_is_armed_from_the_start_and_stays_armed_on_its_own():
    gate = game.LaserGate(5_000, 30)
    for f in range(0, 2_000, 7):
        assert gate.state(f) == 'armed' and gate.live(f), f


def test_the_armed_flicker_flashes_no_faster_than_the_accessibility_limit_and_is_seen():
    """It flickers to say it is armed: a flash has to show, and stay under three a second."""
    gate = game.LaserGate(5_000, 30)
    span = 120                                  # two seconds of it
    lit = [gate.flicker_lit(f) for f in range(span)]
    flashes = sum(1 for a, b in zip([False] + lit, lit) if b and not a)
    assert flashes >= 2, lit
    assert flashes / (span / 60) <= game.HUD_MAX_FLASH_HZ + 1e-9, flashes
    assert not all(lit) and any(lit)


def test_a_power_down_plays_out_then_stays_off_and_a_rearm_makes_it_live_again():
    gate = game.LaserGate(5_000, 30)
    gate.power_down(100)
    for f in range(100, 100 + DOWN):
        assert gate.state(f) == 'down' and not gate.live(f), f
    for f in range(100 + DOWN, 2_000, 13):
        assert gate.state(f) == 'open' and not gate.live(f), f
    gate.rearm(2_000)
    assert gate.state(2_000) == 'armed' and gate.live(2_000)
    assert gate.rearmed and not gate.can_open    # once past, it never opens again


def test_a_gate_that_is_off_never_looks_as_live_as_an_armed_one():
    """It flashed white, brighter than the live beam, on the frame it went off, and an open one kept
    two red lines where the beam had been."""
    def red(gate, frame):
        gate.now = frame
        surface = pg.Surface((game.WIDTH, game.HEIGHT))
        gate.draw(surface, gate.x - 400, 0)
        # the street between the pylons, and the glow either side of it, clear of the strip
        r, g, _ = pg.transform.average_color(surface, pg.Rect(370, game.GROUND_Y - 200, 60, 150))[:3]
        return r - g, r
    armed = game.LaserGate(5_000, 30)
    dimmest = min(red(armed, f) for f in range(60))
    gate = game.LaserGate(5_000, 30)
    gate.power_down(100)
    for f in range(100, 100 + DOWN + 5):
        redness, brightness = red(gate, f)
        assert redness <= 0 and brightness < dimmest[1] / 2, (f - 100, redness, brightness, dimmest)


def test_the_beam_is_too_tall_for_a_double_jump():
    jump = game.PLAYER_JUMP_POWER ** 2 / (2 * game.GRAVITY)
    double = (game.PLAYER_JUMP_POWER * game.DOUBLE_JUMP_MULT) ** 2 / (2 * game.GRAVITY)
    beam = game.LaserGate(5_000, 30).beam_rect()
    assert beam.bottom == game.GROUND_Y
    assert game.GROUND_Y - beam.top > jump + double


# ---- the trigger zone, from the game's own numbers -------------------------------------------

def test_the_zone_is_laid_out_from_the_screen_the_pace_and_the_ease():
    """It starts a reaction time after the gate comes on screen at the top pace, and ends where
    a power-down still plays out before the top pace reaches the beam."""
    top = game.BASE_SCROLL_SPEED * (1 + game.SPEED_RAMP_MAX) * game.FULL_SPEED_MULT
    assert game.LASER_GATE_TOP_PACE == pytest.approx(top)
    assert game.LASER_SEEN_PX == game.WIDTH - game.SPAWN_X + 2 * game.LaserGate.DEPTH
    assert game.LASER_ZONE_FAR == pytest.approx(game.LASER_SEEN_PX - top * 60 * game.LASER_GATE_REACT_S)
    assert game.LASER_GATE_ZONE_NEAR == pytest.approx(top * DOWN)
    gate = game.LaserGate(5_000, 30)
    left, right = gate.zone()
    assert right - left == pytest.approx(game.LASER_ZONE_FAR - game.LASER_GATE_ZONE_NEAR)
    assert gate.beam_rect().left - right == pytest.approx(game.LASER_GATE_ZONE_NEAR)


def test_the_zone_is_generous_at_the_top_pace_even_with_the_speed_power_up():
    """A press made as the runner steps onto the strip eases in to the trigger long before
    it steps off, at the fastest the runner goes; and the strip is on screen before it is reached."""
    ease = game.LASER_GATE_TRIGGER * game.HOLDBACK_EASE_DOWN_S * 60      # frames of holding
    length = game.LASER_ZONE_FAR - game.LASER_GATE_ZONE_NEAR
    assert length / (game.LASER_GATE_TOP_PACE * game.SPEED_BOOST_MULT) > 2 * ease
    assert game.LASER_ZONE_FAR < game.LASER_SEEN_PX
    # ...and not so early that the press means nothing: it is the last stretch before the gate
    assert game.LASER_ZONE_FAR < game.WIDTH - game.SPAWN_X


# ---- a gate on a flat street --------------------------------------------------------------

GATE_X = 3_000


def _street(abilities=None, start=None):
    """One endless street, nothing on it but a gate at GATE_X, the Phantom far behind, the
    runner at full speed before the gate comes on screen."""
    set_seed(7)
    sim = make_sim(abilities or {})
    sim.reset()
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    gate = game.LaserGate(GATE_X, 30)
    w.lasers.append(gate)
    p = sim.player
    x = GATE_X - game.LASER_SEEN_PX - 200 if start is None else start
    p.world_x, p.y, p.vy, p.on_ground = float(x), float(game.GROUND_Y), 0.0, True
    sim.camera.x = p.world_x - game.SPAWN_X
    sim.enemy.world_x = p.world_x - 4_000
    return sim, gate


def _front(p):
    return p.world_x + p.width / 2


def _run(sim, gate, hold=lambda sim, gate: False, other=lambda sim, gate: set(), until=None):
    """Step until the runner is well past the gate.  Returns (pips lost to it, whether it was
    open when the runner's front reached the beam)."""
    p, hp, opened = sim.player, sim.player.health, None
    for _ in range(900):
        keys = set(other(sim, gate))
        if hold(sim, gate):
            keys.add(pg.K_LEFT)
        sim.step(1 / 60, Keys(keys))
        if opened is None and _front(p) >= gate.beam_rect().left:
            opened = not gate.live(sim.frame)
        if (until or (lambda: p.world_x - p.width > gate.x + 100))():
            break
    return hp - p.health, opened


def _in_zone(sim, gate):
    return gate.can_open and gate.in_zone(_front(sim.player))


def test_full_speed_meets_a_live_beam_and_loses_a_pip():
    sim, gate = _street()
    lost, opened = _run(sim, gate)
    assert opened is False
    assert lost == game.LASER_GATE_DAMAGE
    assert sim.player.last_hurt_by == 'laser_gate'


def test_holding_back_in_the_zone_powers_it_down_until_the_runner_is_past():
    sim, gate = _street()
    p = sim.player
    states = []
    lost, opened = _run(sim, gate, hold=_in_zone,
                        until=lambda: states.append(gate.state(sim.frame)) or p.world_x - p.width > gate.x + 100)
    assert lost == 0 and opened is True
    assert 'down' in states and 'open' in states
    assert states.count('down') == DOWN          # the power-down plays out in full


def test_holding_back_only_before_the_zone_does_not_open_it():
    sim, gate = _street()
    left, _ = gate.zone()
    early = lambda sim, gate: _front(sim.player) < left - 120      # let go before the strip
    lost, opened = _run(sim, gate, hold=early)
    assert opened is False and lost == game.LASER_GATE_DAMAGE


def test_holding_back_only_after_the_zone_does_not_open_it():
    sim, gate = _street()
    _, right = gate.zone()
    late = lambda sim, gate: _front(sim.player) > right            # too late: off the strip
    lost, opened = _run(sim, gate, hold=late)
    assert opened is False and lost == game.LASER_GATE_DAMAGE


def test_the_runner_on_the_strip_lights_it():
    sim, gate = _street()
    lit = []
    _run(sim, gate, until=lambda: lit.append((gate.in_zone(_front(sim.player)), gate.runner_in_zone)) or
         sim.player.world_x > gate.x)
    assert any(z for z, _ in lit)
    assert all(z == shown for z, shown in lit)


def test_a_jump_does_not_clear_a_live_beam():
    sim, gate = _street({'double_jump': 1})
    p = sim.player

    def jump(sim, gate):
        front = _front(p)
        near = gate.x - 140 < front < gate.x and (p.on_ground or p.vy > -2) and sim.frame % 6 < 3
        return {pg.K_SPACE} if near else set()

    lost, _ = _run(sim, gate, other=jump)
    assert lost == 1


def test_the_dash_goes_through_a_live_beam():
    sim, gate = _street({'dash': 2})
    dashed = []

    def dash(sim, gate):
        if not dashed and gate.beam_rect().left - _front(sim.player) < 50:
            dashed.append(sim.frame)
            return {pg.K_LSHIFT}
        return set()

    lost, opened = _run(sim, gate, other=dash)
    assert dashed and opened is False and lost == 0


def test_a_shield_takes_the_beam():
    sim, gate = _street()
    sim.player.shield_timer = 600
    lost, opened = _run(sim, gate)
    assert opened is False and lost == 0


def test_a_live_beam_costs_one_pip_for_one_gate():
    sim, gate = _street()
    lost, _ = _run(sim, gate)
    assert lost == 1                            # the hit's invincibility carries the runner through
    assert sim.player.invincible > 0


# ---- the lure: it re-arms behind the runner ------------------------------------------------

def test_it_rearms_once_the_runner_is_past_and_zaps_the_phantom_behind():
    sim, gate = _street()
    p, e = sim.player, sim.enemy
    rearmed_at, zapped_at = None, None
    for _ in range(1_500):
        keys = {pg.K_LEFT} if _in_zone(sim, gate) else set()
        sim.step(1 / 60, Keys(keys))
        if rearmed_at is None and gate.live(sim.frame) and gate.rearmed:
            rearmed_at = p.world_x - p.width / 2
            # the Phantom, on the runner's heels: well back from the beam, coming through
            e.world_x, e.y, e.stunned, e.active = float(gate.x - 250), float(game.GROUND_Y), 0, True
        if rearmed_at is not None and e.stunned > 0 and zapped_at is None:
            zapped_at = (e.world_x, e.stunned)
        if rearmed_at is not None and e.world_x > gate.x + 150:
            break
    assert rearmed_at is not None, "never re-armed"
    assert rearmed_at > gate.beam_rect().right            # only once the runner is clear
    assert zapped_at is not None, "the Phantom walked through"
    x, frames = zapped_at
    assert abs(x - gate.x) < 60 and frames >= game.LASER_GATE_STAGGER - 1
    assert sim.laser_zaps == 1 and sim.enemy.stun_count == 1     # once for one gate


def test_a_powered_down_gate_zaps_no_one_in_it():
    sim, gate = _street()
    gate.power_down(sim.frame)
    p, e = sim.player, sim.enemy
    for _ in range(2 * DOWN):
        p.world_x = float(gate.x - 300)          # not yet past: it stays down
        sim.camera.x = p.world_x - game.SPAWN_X
        e.world_x, e.y, e.stunned = float(gate.x), float(game.GROUND_Y), 0     # in the beam
        sim.step(1 / 60, Keys(set()))
    assert not gate.live(sim.frame) and sim.laser_zaps == 0


# ---- what a death by one says ----------------------------------------------------------------

def test_a_death_by_a_gate_is_named():
    assert game.Game.DEATH_CAUSES['laser_gate'] == "Fried by a laser gate"
    assert game.Game.DEATH_WORDS['laser_gate'] == "FRIED"
    assert 'laser_gate' in stats_view.CAUSES
    colours = [c for _, c in stats_view.CAUSES.values()]
    assert len(set(colours)) == len(colours)


def test_the_guide_describes_the_gate_with_the_game_s_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    text = "\n".join(line for _, _, lines in game.Game()._get_guide_sections() for line in lines)
    assert "LASER GATE" in text
    assert districts.DISTRICTS[game.LASER_GATE_FROM_DISTRICT].name in text
    assert "Hold back on the strip" in text
    assert f"{game.LASER_GATE_STAGGER / 60:g} s" in text
    assert "as it goes off" not in text            # the old rhythm is gone


# ---- where gates go ----------------------------------------------------------------------------

PLACE_SEEDS = range(16)
PLACE_CHUNKS = 3 * districts.DISTRICT_CHUNKS + 6


def _built(seed, chunks=PLACE_CHUNKS, daily=None):
    """A level as a run builds it, each chunk for the speed it is played at, nothing culled."""
    set_seed(seed)
    w = game.InfiniteWorldGenerator()
    w.allowed_obstacle_types = ['barrier', 'hazard']
    if daily is not None:
        w.seed_level(daily)
    for c in range(chunks):
        ahead = max(0.0, (c * game.CHUNK_WIDTH - 2 * game.WIDTH - game.SPAWN_X) / game.DIFFICULTY_STEP_PX)
        w.speed_factor = game.speed_factor(ahead + 1.0)
        w.generate_chunk(c)
    return w


@pytest.fixture(scope="module")
def worlds():
    return [_built(seed) for seed in PLACE_SEEDS]


def test_gates_come_from_the_second_district_and_sparingly(worlds):
    gates = [g for w in worlds for g in w.lasers]
    assert gates, "no gates at all"
    for g in gates:
        assert districts.number(g.chunk_id) >= game.LASER_GATE_FROM_DISTRICT, g.chunk_id
        assert not districts.in_breather(g.chunk_id), g.chunk_id
    eligible = len(worlds) * sum(1 for c in range(PLACE_CHUNKS)
                                 if districts.number(c) >= game.LASER_GATE_FROM_DISTRICT
                                 and not districts.in_breather(c))
    rate = len(gates) / eligible
    assert 0.03 <= rate <= 0.2, rate          # about one every 5 to 30 chunks


def test_the_trigger_zone_s_longer_run_up_keeps_gates_as_frequent_as_they_were(worlds):
    """The old gate, with a landing reach for its run-up, stood on ~9% of eligible chunks; the
    zone needs a longer one, which fits less often, and LASER_GATE_CHANCE makes up for it."""
    gates = sum(len(w.lasers) for w in worlds)
    eligible = len(worlds) * sum(1 for c in range(PLACE_CHUNKS)
                                 if districts.number(c) >= game.LASER_GATE_FROM_DISTRICT
                                 and not districts.in_breather(c))
    assert 0.07 <= gates / eligible <= 0.11, gates / eligible


def test_a_chunk_planned_for_a_gate_always_gets_one(monkeypatch):
    """A gate's chunk gives up its rooftops, ledges, pads and bulkhead for it, so a gate is only
    planned where its run-up fits, and then always placed: none of that is given up for nothing."""
    placed = []
    original = game.InfiniteWorldGenerator._place_laser_gate
    monkeypatch.setattr(game.InfiniteWorldGenerator, "_place_laser_gate",
                        lambda self, c: placed.append(original(self, c)) or placed[-1])
    for seed in range(6):
        _built(seed)
    assert len(placed) >= 10 and all(placed), placed


def _overlaps(a, b, c, d):
    return a < d and c < b


def test_a_gate_stands_alone_on_whole_street(worlds):
    """Never right after a pit landing or inside a coin arc's landing, on or by a pad or a vent,
    under a ledge or a roof, or on top of another hazard: the gate asks one thing at a time.

    What lies before a gate is its run-up, to ease off on, and has to be clear: the whole of
    its trigger zone and a jump's clearance before it, and never less than a landing reach.
    Past it, a landing reach of street with no gap, pad or vent; the next chunk may put a wall
    there, which is jumped as ever."""
    reach, clear = int(game._LANDING_REACH), game._JUMP_CLEARANCE
    checked = 0
    for w in worlds:
        for g in w.lasers:
            left, right = g.span
            run_up = (left, g.x + clear)
            checked += 1
            assert g.x - left >= reach + clear and right - g.x >= reach
            assert left <= g.zone()[0] - clear, ("the zone off the run-up", g.x)
            road = [p for p in w.platforms if p.is_ground]
            assert all(any(p.x <= at <= p.x + p.width for p in road)
                       for at in range(int(left), g.x + clear, 10)), ("no whole street", g.x)
            assert not any(_overlaps(left, right, a, b) for a, b in w.gaps), ("gap", g.x)
            assert not any(_overlaps(*run_up, a, b) for a, b in w.trails), ("coin arc", g.x)
            assert not any(_overlaps(left, right, a, b) for a, b in w.columns), ("pad or vent", g.x)
            assert not any(_overlaps(left, right, p.x - game.PAD_COLUMN, p.x + game.PAD_COLUMN)
                           for p in w.pads), ("pad", g.x)
            for o in w.obstacles:
                r = o.get_rect()
                assert not _overlaps(*run_up, r.left, r.right), (o.otype, g.x)
            for p in w.platforms:
                if p.height < 100:
                    assert not _overlaps(*run_up, p.x, p.x + p.width), ("overhead", g.x)
            for other in w.lasers:
                if other is not g:                  # passed before the next one comes on screen
                    assert abs(other.x - g.x) >= game.LASER_SEEN_PX + g.x - left, ("another gate", g.x)
            for pu in w.powerups:
                assert abs(pu.x - g.x) > game.POWERUP_CLEAR_PX, ("power-up", g.x)
    assert checked >= 20, checked


def test_the_daily_run_places_its_gates_the_same_on_every_attempt():
    a = [(g.x, g.chunk_id) for g in _built(1, daily=20261022).lasers]
    b = [(g.x, g.chunk_id) for g in _built(99, daily=20261022).lasers]
    assert a and a == b


def test_the_first_district_is_built_as_it_was():
    """Gates draw from the level's random stream only from the second district, so Neon Row is untouched."""
    w = _built(3, chunks=districts.DISTRICT_CHUNKS)
    assert not w.lasers


# ---- the rule holds on real levels: played on a real SimCore -----------------------------------

HOLD_SEEDS = range(10)
HOLD_CHUNKS = 2 * districts.DISTRICT_CHUNKS + 4


class Jumper:
    """The scripted players' terrain rule: jump a gap or a wall within *lookahead*."""

    def __init__(self, lookahead=80, hold=14):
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


def _level(seed):
    set_seed(seed)
    sim = make_sim()
    sim.reset()
    for c in range(HOLD_CHUNKS):
        ahead = max(0.0, (c * game.CHUNK_WIDTH - 2 * game.WIDTH - game.SPAWN_X) / game.DIFFICULTY_STEP_PX)
        sim.world.speed_factor = game.speed_factor(ahead + 1.0)
        sim.world.generate_chunk(c)
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    sim.world.powerups[:] = []              # a shield or a speed boost on the way would decide it
    return sim


def _approach(seed, index, hold_back):
    """A runner on the street before a gate comes on screen, at full speed for that distance,
    holding back on the strip (until it powers down) or never: True if the gate hit it, False
    if it went through clean, None if the run-up was not on the street or something else hit it."""
    sim = _level(seed)
    gate = sim.world.lasers[index]
    start = gate.x - game.LASER_SEEN_PX - 300
    if not any(p.is_ground and p.x <= start <= p.x + p.width for p in sim.world.platforms):
        return None
    p = sim.player
    p.world_x, p.y, p.vy, p.on_ground = float(start), float(game.GROUND_Y), 0.0, True
    p.distance = start - game.SPAWN_X
    sim.camera.x = p.world_x - game.SPAWN_X
    sim.enemy.active = False
    jumper, hp = Jumper(), p.health
    for _ in range(1_200):
        keys = jumper(sim)
        if hold_back and _in_zone(sim, gate):
            keys.add(pg.K_LEFT)
        sim.step(1 / 60, Keys(keys))
        if p.health < hp:
            return None if p.last_hurt_by != 'laser_gate' else True
        if p.world_x - p.width / 2 > gate.beam_rect().right + 10:
            return False
    return None


@pytest.fixture(scope="module")
def approaches():
    out = {True: [], False: []}
    for seed in HOLD_SEEDS:
        for index in range(len(_level(seed).world.lasers)):
            pair = {h: _approach(seed, index, h) for h in (True, False)}
            if None not in pair.values():
                for h, hit in pair.items():
                    out[h].append(hit)
    return out


def test_full_speed_into_a_gate_is_hit_every_time(approaches):
    hits = approaches[False]
    assert len(hits) >= 12, f"only {len(hits)} gates: the comparison would mean nothing"
    assert all(hits), f"{hits.count(False)} of {len(hits)} went through at full speed"


def test_holding_back_on_the_strip_opens_it_every_time(approaches):
    hits = approaches[True]
    assert len(hits) >= 12, f"only {len(hits)} gates: the comparison would mean nothing"
    assert not any(hits), f"{sum(hits)} of {len(hits)} hit while holding back"
