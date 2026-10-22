"""The laser gate: the obstacle that asks for Holdback.

Two pylons across the street with a beam between them, too tall to jump.  It blinks on and
off on a steady rhythm, flickering before each ON, and is timed as it comes on screen from
the runner's full-speed arrival: full speed reaches it while it is ON, easing off for about
LASER_GATE_HOLDBACK_S reaches it in the gap.  A live beam costs a pip; the dash passes
through; the Phantom is zapped and staggered if it runs into one.
"""

import math

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.players.perception import gap_distance, wall_distance
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import districts, stats_view

pg = game.pygame
ON, OFF, TELL = game.LASER_GATE_ON_FRAMES, game.LASER_GATE_OFF_FRAMES, game.LASER_GATE_TELL_FRAMES
PERIOD = game.LASER_GATE_PERIOD


# ---- the rhythm ---------------------------------------------------------------------------

def test_the_cycle_is_on_then_off_with_a_flicker_before_each_on():
    gate = game.LaserGate(5_000, 30)
    gate.t0 = 0
    assert PERIOD == ON + OFF and 0 < TELL < OFF
    for f in range(-PERIOD, 3 * PERIOD):
        p = f % PERIOD
        want = 'on' if p < ON else 'tell' if p >= PERIOD - TELL else 'off'
        assert gate.state(f) == want, (f, p)
        assert gate.live(f) == (want == 'on')


def test_the_flicker_flashes_no_faster_than_the_accessibility_limit_and_is_seen():
    """A warning has to show, and a flash has to stay under three a second."""
    gate = game.LaserGate(5_000, 30)
    gate.t0 = 0
    lit = [gate.flicker_lit(f) for f in range(PERIOD - TELL, PERIOD)]
    flashes = sum(1 for a, b in zip([False] + lit, lit) if b and not a)
    assert flashes >= 2, lit
    assert flashes / (TELL / 60) <= game.HUD_MAX_FLASH_HZ + 1e-9, flashes


def test_sync_ends_the_on_just_after_full_speed_arrives_and_the_holdback_lands_in_the_gap():
    gate = game.LaserGate(5_000, 30)
    gate.sync(100, 140)                     # the runner, at full speed, reaches it 140 frames on
    arrive = 100 + 140
    assert gate.live(arrive)                # full speed: ON
    assert not gate.live(arrive + game.LASER_GATE_MARGIN)
    late = arrive + math.ceil(game.LASER_GATE_HOLDBACK_DELAY)
    assert gate.state(late) == 'off'        # the designed ease-off: in the gap
    assert 0 < game.LASER_GATE_MARGIN < game.LASER_GATE_HOLDBACK_DELAY


def test_the_holdback_delay_is_derived_from_the_runner_s_speeds():
    """Held from H before full-speed arrival, the runner eases down over R and covers the rest
    at the street's pace: it arrives (k-1)(H - R/2) frames later than full speed would."""
    k, h, r = game.FULL_SPEED_MULT, game.LASER_GATE_HOLDBACK_S * 60, game.HOLDBACK_EASE_DOWN_S * 60
    assert game.LASER_GATE_HOLDBACK_DELAY == pytest.approx((k - 1) * (h - r / 2))


def test_the_beam_is_too_tall_for_a_double_jump():
    jump = game.PLAYER_JUMP_POWER ** 2 / (2 * game.GRAVITY)
    double = (game.PLAYER_JUMP_POWER * game.DOUBLE_JUMP_MULT) ** 2 / (2 * game.GRAVITY)
    beam = game.LaserGate(5_000, 30).beam_rect()
    assert beam.bottom == game.GROUND_Y
    assert game.GROUND_Y - beam.top > jump + double


# ---- a gate on a flat street --------------------------------------------------------------

GATE_X = 3_000


def _street(state='on', abilities=None):
    """One endless street, nothing on it but a gate at GATE_X in *state*, the Phantom far behind."""
    set_seed(7)
    sim = make_sim(abilities or {})
    sim.move_unlocks = ()
    sim.reset()
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    gate = game.LaserGate(GATE_X, 30)
    gate.synced = True                      # held where the test puts it
    _hold(gate, sim, state)
    w.lasers.append(gate)
    p = sim.player
    p.world_x, p.y, p.vy, p.on_ground = float(GATE_X - 400), float(game.GROUND_Y), 0.0, True
    sim.camera.x = p.world_x - game.SPAWN_X
    sim.enemy.world_x = p.world_x - 4_000
    return sim, gate


def _hold(gate, sim, state):
    """Put the gate's clock at the start of *state*, whatever frame it is: called every frame,
    it keeps the gate there."""
    gate.t0 = sim.frame - {'on': 1, 'off': ON, 'tell': PERIOD - TELL}[state]
    gate.always = state


def _cross(sim, gate, keys=()):
    p, hp = sim.player, sim.player.health
    for _ in range(400):
        _hold(gate, sim, gate.always)
        sim.step(1 / 60, Keys(set(keys)))
        if p.world_x - p.width > gate.x + 60:
            break
    return hp - p.health


def test_a_live_beam_costs_a_pip_and_the_usual_invincibility():
    sim, gate = _street('on')
    p, hp = sim.player, sim.player.health
    for _ in range(400):
        _hold(gate, sim, 'on')
        sim.step(1 / 60, Keys(set()))
        if p.health < hp:
            break
    assert hp - p.health == game.LASER_GATE_DAMAGE
    assert p.last_hurt_by == 'laser_gate'
    assert p.invincible >= game.HIT_INVINCIBLE_FRAMES - 1
    assert _cross(sim, gate) == 0          # one pip for one gate: the invincibility carries you through


def test_the_beam_costs_nothing_while_it_is_off_or_flickering():
    for state in ('off', 'tell'):
        sim, gate = _street(state)
        assert _cross(sim, gate) == 0, state


def test_a_jump_does_not_clear_a_live_beam():
    sim, gate = _street('on', {'double_jump': 1})
    p, hp = sim.player, sim.player.health
    for i in range(400):
        _hold(gate, sim, 'on')
        front = p.world_x + p.width / 2
        keys = {pg.K_SPACE} if gate.x - 140 < front < gate.x and (p.on_ground or p.vy > -2) and i % 6 < 3 else set()
        sim.step(1 / 60, Keys(keys))
        if p.world_x - p.width > gate.x + 60:
            break
    assert hp - p.health == 1


def test_the_dash_goes_through_a_live_beam():
    sim, gate = _street('on', {'dash': 1})
    p, hp = sim.player, sim.player.health
    dashed = False
    for _ in range(400):
        _hold(gate, sim, 'on')
        front = p.world_x + p.width / 2
        keys = set()
        if not dashed and gate.beam_rect().left - front < 50:
            keys, dashed = {pg.K_LSHIFT}, True
        sim.step(1 / 60, Keys(keys))
        if p.world_x - p.width > gate.x + 60:
            break
    assert dashed and p.health == hp


def test_a_shield_takes_the_beam():
    sim, gate = _street('on')
    sim.player.shield_timer = 600
    assert _cross(sim, gate) == 0


# ---- the Phantom ---------------------------------------------------------------------------

def _phantom_into(state):
    sim, gate = _street(state)
    p, e = sim.player, sim.enemy
    p.world_x = float(gate.x + 900)                 # the runner is past it; the Phantom comes through
    sim.camera.x = p.world_x - game.SPAWN_X
    e.world_x, e.y, e.stunned = float(gate.x - 200), float(game.GROUND_Y), 0
    stunned_at = None
    for i in range(300):
        _hold(gate, sim, state)
        sim.step(1 / 60, Keys(set()))
        if e.stunned > 0 and stunned_at is None:
            stunned_at = (e.world_x, e.stunned)
        if e.world_x > gate.x + 150:
            break
    return sim, gate, stunned_at


def test_the_phantom_is_zapped_and_staggered_by_a_live_beam():
    sim, gate, stunned_at = _phantom_into('on')
    assert stunned_at is not None
    x, frames = stunned_at
    assert abs(x - gate.x) < 60
    assert frames >= game.LASER_GATE_STAGGER - 1
    assert sim.laser_zaps == 1 and sim.enemy.stun_count == 1     # once for one gate


def test_the_phantom_walks_through_an_off_beam():
    sim, gate, stunned_at = _phantom_into('off')
    assert stunned_at is None and sim.laser_zaps == 0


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
    assert f"on {game.LASER_GATE_ON_FRAMES / 60:g} s, off {game.LASER_GATE_OFF_FRAMES / 60:g} s" in text
    assert districts.DISTRICTS[1].name in text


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


def _overlaps(a, b, c, d):
    return a < d and c < b


def test_a_gate_stands_alone_on_whole_street(worlds):
    """Never right after a pit landing or inside a coin arc's landing, on or by a pad or a vent,
    under a ledge or a roof, or on top of another hazard: the gate asks one thing at a time.

    What lies before a gate is its run-up, to ease off on, and has to be clear: a landing
    reach and a jump's clearance of whole, empty street.  Past it, a landing reach of street
    with no gap, pad or vent; the next chunk may put a wall there, which is jumped as ever."""
    reach, clear = int(game._LANDING_REACH), game._JUMP_CLEARANCE
    checked = 0
    for w in worlds:
        for g in w.lasers:
            left, right = g.span
            run_up = (left, g.x + clear)
            checked += 1
            assert g.x - left >= reach + clear and right - g.x >= reach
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
                    assert abs(other.x - g.x) >= game.LASER_SYNC_PX + reach + clear, ("another gate", g.x)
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


# ---- Holdback makes it: played on a real SimCore ------------------------------------------------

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
    sim.move_unlocks = ()
    sim.reset()
    for c in range(HOLD_CHUNKS):
        ahead = max(0.0, (c * game.CHUNK_WIDTH - 2 * game.WIDTH - game.SPAWN_X) / game.DIFFICULTY_STEP_PX)
        sim.world.speed_factor = game.speed_factor(ahead + 1.0)
        sim.world.generate_chunk(c)
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float('inf')
    sim.world.powerups[:] = []              # a shield or a speed boost on the way would decide it
    return sim


def _approach(seed, index, hold_back):
    """A runner on the street well before a gate, at full speed for that distance: True if the
    gate hit it, False if it went through clean, None if the run-up was not on the street."""
    sim = _level(seed)
    gate = sim.world.lasers[index]
    start = gate.x - game.LASER_SYNC_PX - 300
    if not any(p.is_ground and p.x <= start <= p.x + p.width for p in sim.world.platforms):
        return None
    p = sim.player
    p.world_x, p.y, p.vy, p.on_ground = float(start), float(game.GROUND_Y), 0.0, True
    p.distance = start - game.SPAWN_X
    sim.camera.x = p.world_x - game.SPAWN_X
    sim.enemy.active = False
    jumper, holding, hp = Jumper(), False, p.health
    for _ in range(900):
        keys = jumper(sim)
        beam = gate.beam_rect()
        front = p.world_x + p.width / 2
        to_contact = (beam.left - front) / (p.scroll_speed * game.FULL_SPEED_MULT)
        if hold_back and gate.synced and to_contact <= game.LASER_GATE_HOLDBACK_S * 60:
            holding = True
        if holding and p.world_x - p.width / 2 < beam.right:
            keys.add(pg.K_LEFT)
        sim.step(1 / 60, Keys(keys))
        if p.health < hp:
            return None if p.last_hurt_by != 'laser_gate' else True
        if p.world_x - p.width / 2 > beam.right + 10:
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


def test_full_speed_into_a_gate_is_hit_most_of_the_time(approaches):
    hits = approaches[False]
    assert len(hits) >= 12, f"only {len(hits)} gates: the comparison would mean nothing"
    assert sum(hits) / len(hits) >= 0.75, sum(hits) / len(hits)


def test_holding_back_for_the_designed_window_passes_most_of_the_time(approaches):
    hits = approaches[True]
    assert len(hits) >= 12, f"only {len(hits)} gates: the comparison would mean nothing"
    assert 1 - sum(hits) / len(hits) >= 0.75, 1 - sum(hits) / len(hits)
