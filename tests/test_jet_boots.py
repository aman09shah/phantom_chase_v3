"""Jet Boots: the Anti-Grav Boots' second and third levels (docs/research/2026-10-22-rework-research.md,
section 6).  Hold jump in the air once the jumps are spent and the droid hovers on a small tank of fuel,
which refills on the ground.  The closest reference is Yoshi's flutter jump: only in the air, it ends
on release, it extends a jump's reach and it can rescue a fall -- and it never climbs.
"""

import json
from pathlib import Path

import pytest

from phantom.headless import game
from phantom.nulls import Keys, NullParticles, NullSound
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import hud, loadout, tuning

pg = game.pygame
JUMP, DASH = pg.K_SPACE, pg.K_LSHIFT
STEP = 1 / 60
ROOT = Path(__file__).resolve().parents[1]


def _floor():
    return [game.Platform(-10_000, game.GROUND_Y, 1_000_000, 100)]


def _runner(level, platforms=None):
    """A runner standing on the street in Anti-Grav Boots of *level* (0: none)."""
    p = game.Player(game.SPAWN_X, game.GROUND_Y)
    p.fit_boots(level)
    p.update(Keys(), platforms or _floor(), 0, STEP, NullParticles(), NullSound())
    assert p.on_ground
    return p


class Flight:
    """Jump off the street, jump again at the top of it and keep holding the key -- what a player
    who wants to go far does -- recording every frame.  *let_go*: the frame (counted from the
    double jump) the key is released; *extra*: other keys held, by frame from the double jump."""

    def __init__(self, p, frames=200, let_go=None, extra=lambda i: (), double=True, platforms=None):
        self.trace, phase, since = [], 'first', None
        platforms = platforms or _floor()
        for i in range(frames):
            if phase == 'first':
                held = True
                if not p.on_ground and p.vy >= 0 and double:
                    phase, held = 'gap', False
            elif phase == 'gap':
                phase, held, since = 'second', True, 0
            else:
                since += 1
                held = let_go is None or since < let_go
            keys = ({JUMP} if held else set()) | set(extra(since) if since is not None else ())
            p.update(Keys(keys), platforms, 0, STEP, NullParticles(), NullSound())
            self.trace.append(dict(i=i, since=since, y=p.y, vy=p.vy, x=p.world_x, on_ground=p.on_ground,
                                   jetting=p.jetting, fuel=p.jet_fuel, held=held, jumps=p.jumps_left))
            if since is not None and since > 3 and p.on_ground:
                break

    def air(self):
        """The frames after the double jump, before landing."""
        return [f for f in self.trace if f['since'] is not None and f['since'] >= 1 and not f['on_ground']]

    def jetting(self):
        return [f for f in self.trace if f['jetting']]


# ---- the constants -----------------------------------------------------------------------------

def test_the_fuel_is_a_level_stat_from_the_constants():
    assert tuning.jet_fuel_frames(0) == tuning.jet_fuel_frames(1) == 0
    assert tuning.jet_fuel_frames(2) == round(tuning.JET_FUEL_S[0] * 60)
    assert tuning.jet_fuel_frames(3) == round(tuning.JET_FUEL_S[1] * 60)
    assert 0.6 <= tuning.JET_FUEL_S[0] <= 1.0
    assert tuning.jet_fuel_frames(3) > tuning.jet_fuel_frames(2)
    assert tuning.jet_fuel_frames(99) == tuning.jet_fuel_frames(3)
    assert 0 < tuning.JET_SINK < tuning.GRAVITY


# ---- when it hovers ------------------------------------------------------------------------------

def test_level_one_boots_never_hover():
    """Holding jump after the double jump, at level 1, the fall is a plain one: gravity, every frame."""
    flight = Flight(_runner(1))
    falling = [f for f in flight.air() if f['vy'] > 0]
    assert len(falling) > 10 and not flight.jetting()
    assert all(b['vy'] - a['vy'] == pytest.approx(tuning.GRAVITY) for a, b in zip(falling, falling[1:]))


def test_jet_boots_hover_once_the_jumps_are_spent():
    flight = Flight(_runner(2))
    jets = flight.jetting()
    assert jets, "never hovered"
    assert all(f['jumps'] == 0 and f['vy'] >= 0 for f in jets)
    assert all(f['since'] is not None for f in jets)        # not before the double jump


def test_holding_the_first_jump_does_not_hover_while_a_jump_is_left():
    flight = Flight(_runner(2), double=False)
    assert not flight.jetting()
    assert all(f['fuel'] == tuning.jet_fuel_frames(2) for f in flight.trace)


def test_it_ends_on_release_and_burns_nothing_after():
    flight = Flight(_runner(3), let_go=30)
    jets = flight.jetting()
    assert jets and max(f['since'] for f in jets) < 30
    after = [f for f in flight.trace if f['since'] is not None and f['since'] >= 30 and not f['on_ground']]
    assert after and len({f['fuel'] for f in after}) == 1


def test_the_hover_all_but_stops_the_fall_and_keeps_the_pace():
    p = _runner(2)
    flight = Flight(p)
    steady = flight.jetting()[round(tuning.JET_EASE_IN_S * 60) + 10:]
    assert steady and all(0 <= f['vy'] <= tuning.JET_SINK + 0.05 for f in steady)
    xs = [f['x'] for f in flight.trace]
    assert max(b - a for a, b in zip(xs, xs[1:])) == pytest.approx(min(b - a for a, b in zip(xs[1:], xs[2:])), abs=1e-6)


def test_the_fuel_runs_out_and_the_runner_falls():
    flight = Flight(_runner(2))
    assert len(flight.jetting()) == tuning.jet_fuel_frames(2)
    assert min(f['fuel'] for f in flight.trace) == 0
    last = flight.jetting()[-1]['i']
    later = [f for f in flight.trace if f['i'] > last + round(tuning.JET_EASE_OUT_S * 60) + 1 and not f['on_ground']]
    assert later and all(b['vy'] - a['vy'] == pytest.approx(tuning.GRAVITY) for a, b in zip(later, later[1:]))


def test_the_fuel_refills_on_the_ground_and_not_in_the_air():
    p = _runner(2)
    Flight(p)
    assert p.on_ground and p.jet_fuel < p.jet_fuel_max
    frames = 0
    while p.jet_fuel < p.jet_fuel_max:
        p.update(Keys(), _floor(), 0, STEP, NullParticles(), NullSound())
        frames += 1
        assert p.on_ground
    assert frames <= round(tuning.JET_REFILL_S * 60) + 1
    # ...and in the air it stays where it was
    p = _runner(2)
    flight = Flight(p, let_go=10)
    after = [f for f in flight.trace if f['since'] is not None and f['since'] > 10 and not f['on_ground']]
    assert after and len({f['fuel'] for f in after}) == 1


def test_a_hover_held_down_to_a_landing_does_not_bounce_back_up():
    """Holding jump on the street jumps again as it always has, but a key that was the hover's is let
    go first: hovering onto a roof, the runner stays on it."""
    p = _runner(3)
    Flight(p, let_go=10_000)
    assert p.on_ground
    for _ in range(10):
        p.update(Keys({JUMP}), _floor(), 0, STEP, NullParticles(), NullSound())
        assert p.on_ground
    p.update(Keys(), _floor(), 0, STEP, NullParticles(), NullSound())
    p.update(Keys({JUMP}), _floor(), 0, STEP, NullParticles(), NullSound())
    assert not p.on_ground and p.vy < 0                     # a fresh press jumps
    # ...and without Jet Boots, holding the key still bounces, as it did
    p = _runner(1)
    Flight(p)
    held = [p.update(Keys({JUMP}), _floor(), 0, STEP, NullParticles(), NullSound()) or p.on_ground for _ in range(3)]
    assert not all(held)


def test_a_key_still_held_long_after_a_hover_jumps_again():
    """A pad's stick resting upward held the hover's key for good: landed against a low ledge, the droid
    could not jump and was stuck there (Aman, 2 January)."""
    p = _runner(3)
    Flight(p, let_go=10_000)
    assert p.on_ground
    for _ in range(game.JET_LAND_FRAMES + 2):
        p.update(Keys({JUMP}), _floor(), 0, STEP, NullParticles(), NullSound())
    assert not p.on_ground and p.vy < 0


def test_level_three_hovers_longer():
    two, three = Flight(_runner(2)), Flight(_runner(3))
    assert len(three.jetting()) == tuning.jet_fuel_frames(3) > len(two.jetting()) == tuning.jet_fuel_frames(2)


def test_no_hover_while_dashing():
    """A dash in the air is the dash's: no thrust and no fuel burned, and once it is over the hover
    eases back in while the key is still held."""
    for aero in (False, True):
        p = _runner(3)
        p.can_dash, p.aero_dash = True, aero
        flight = Flight(p, extra=lambda i: {DASH} if i == 20 else ())
        dashing = [f for f in flight.trace if f['since'] is not None and 20 <= f['since'] < 20 + game.DASH_DURATION]
        assert dashing and not any(f['jetting'] for f in dashing)
        assert len({f['fuel'] for f in dashing}) == 1
        assert any(f['jetting'] for f in flight.trace if f['since'] and f['since'] >= 20 + game.DASH_DURATION)


def test_in_a_vent_the_vent_wins_and_no_fuel_burns():
    p = _runner(3)
    Flight(p, frames=40)                                       # up, up again, and hovering by now
    assert p.jetting
    fuel = p.jet_fuel
    for _ in range(30):
        p.lift = 1.0
        p.update(Keys({JUMP}), [], 0, STEP, NullParticles(), NullSound())
        assert p.lifting and not p.jetting
    assert p.jet_fuel == fuel and p.vy < 0                    # riding it up, the tank untouched


# ---- it never climbs, so it cannot reach what a jump cannot ----------------------------------------

@pytest.mark.parametrize("level", [2, 3])
def test_the_hover_never_climbs(level):
    """The highest a hovering runner gets is the highest the double jump gets: no ledge, no skyline
    and no laser gate's beam comes into reach."""
    hovering, plain = Flight(_runner(level)), Flight(_runner(1))
    top = min(f['y'] for f in hovering.trace)
    assert top == pytest.approx(min(f['y'] for f in plain.trace))
    for a, b in zip(hovering.jetting(), hovering.jetting()[1:]):
        assert b['y'] >= a['y'] - 1e-9
    assert game.GROUND_Y - top < game.LASER_GATE_HEIGHT
    assert game.GROUND_Y - top < game.BULKHEAD_STEPS * game.BULKHEAD_STEP_RISE


def _bare_street(sim, platforms):
    """A real run's SimCore, its world cut down to *platforms*: nothing generated, nothing in the way."""
    w = sim.world
    w.update = lambda *args, **kwargs: None
    w.platforms[:] = platforms
    for name in ('obstacles', 'vents', 'pads', 'lasers', 'coins', 'powerups'):
        getattr(w, name)[:] = []
    sim.enemy.active = False


def _jet_sim(level, platforms, dash=0):
    set_seed(0)
    sim = make_sim({"double_jump": level, "dash": dash})
    sim.reset()
    _bare_street(sim, platforms)
    for _ in range(30):                                     # down onto the street
        sim.step(STEP, Keys())
    assert sim.player.on_ground
    return sim


def _leap(sim, take_off_x, frames=400, stop=None):
    """Run to *take_off_x*, then jump, jump again at the top, and hold on."""
    p, phase = sim.player, 'run'
    for _ in range(frames):
        if phase == 'run':
            held = p.world_x + p.width / 2 >= take_off_x
            phase = 'first' if held else 'run'
        elif phase == 'first':
            held = True
            if not p.on_ground and p.vy >= 0:
                phase, held = 'gap', False
        else:
            phase, held = 'second', True
        sim.step(STEP, Keys({JUMP} if held else set()))
        if stop is not None and stop(sim):
            break


def _reach(level):
    """How far past the edge of a street that ends in a pit the runner's feet get before they drop
    below the street, jumping as late as it can."""
    edge = game.SPAWN_X + 600
    sim = _jet_sim(level, [game.Platform(-1_000, game.GROUND_Y, edge + 1_000, 100)])
    _leap(sim, edge - 4, stop=lambda s: s.player.y > game.GROUND_Y + 2 and s.player.world_x > edge)
    return sim.player.world_x - edge


def test_jet_boots_carry_a_jump_measurably_further_over_a_gap():
    plain, two, three = _reach(1), _reach(2), _reach(3)
    print(f"reach past the edge: plain {plain:.0f} px, Jet Boots {two:.0f} px (+{two - plain:.0f}), "
          f"Lv 3 {three:.0f} px (+{three - plain:.0f})")
    pace = game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT
    # most of the tank, at full speed, over and above what the double jump already gets
    assert two - plain >= 0.8 * tuning.jet_fuel_frames(2) * pace
    assert three - two >= 0.8 * (tuning.jet_fuel_frames(3) - tuning.jet_fuel_frames(2)) * pace


def test_hovering_cannot_get_over_a_laser_gate():
    """From every take-off before the beam, the hovering runner meets it."""
    floor = [game.Platform(-1_000, game.GROUND_Y, 20_000, 100)]
    gate_x = game.SPAWN_X + 1_400
    for before in range(0, 900, 25):
        sim = _jet_sim(3, floor, dash=0)
        sim.world.lasers.append(game.LaserGate(gate_x))
        health = sim.player.health
        _leap(sim, gate_x - before, frames=500, stop=lambda s: s.player.world_x > gate_x + 200)
        assert sim.player.health < health and sim.player.last_hurt_by == 'laser_gate', before


# ---- the feel ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("let_go", [None, 25], ids=["fuel_runs_out", "let_go"])
def test_no_snap_in_the_vertical_speed(let_go):
    """The hover eases in at the top of the double jump and out on release or an empty tank: the
    change in the fall from one frame to the next never jumps by more than half a frame's gravity."""
    flight = Flight(_runner(2), let_go=let_go)
    air = flight.air()
    vys = [f['vy'] for f in air]
    accel = [b - a for a, b in zip(vys, vys[1:])]
    jerk = max(abs(b - a) for a, b in zip(accel, accel[1:]))
    assert any(f['jetting'] for f in air)
    assert jerk <= tuning.GRAVITY / 2, jerk


# ---- where it is not ----------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.input.last_device = 'keyboard'
    return shell


def test_no_hover_in_the_daily_run(g):
    g.owned_abilities.update({"double_jump": 3, "dash": 2, "shoot": 2})
    g.start_daily()
    p = g.player
    assert p.can_double_jump and p.jet_fuel_max == 0
    assert "double_jump" in tuning.DAILY_LOADOUT and tuning.DAILY_LOADOUT["double_jump"] < tuning.JET_BOOTS_LEVEL


def test_a_run_gets_the_boots_it_owns(g):
    for level, fuel in ((0, 0), (1, 0), (True, 0), (2, tuning.jet_fuel_frames(2)), (3, tuning.jet_fuel_frames(3))):
        g.owned_abilities["double_jump"] = level
        g.start_game()
        assert g.player.jet_fuel_max == g.player.jet_fuel == fuel, level
        assert g.player.can_double_jump == bool(level)


@pytest.mark.parametrize("old", [1, True])
def test_an_old_save_reads_as_level_one(tmp_path, monkeypatch, old):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True, "total_coins": 5_000,
                                "abilities": {"double_jump": old}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    shell = game.Game()
    shell.open_shop()
    row = next(r for r in shell._all_shop_rows() if r["key"] == "double_jump")
    assert row["label"].endswith("Lv 1/3") and row["state"] == "buy"
    assert row["price"] == tuning.level_prices(1)[0]
    shell.start_game()
    assert shell.player.can_double_jump and shell.player.jet_fuel_max == 0
    assert shell._buy(row) and shell.owned_abilities["double_jump"] == 2


# ---- the shop -----------------------------------------------------------------------------------------

def _boots():
    return next(levels for key, _n, _c, levels in game.SHOP_ITEMS if key == "double_jump")


def test_the_boots_are_priced_like_every_other_line():
    """Level 1 is still earned by distance; Jet Boots and more fuel cost what any line's paid levels do."""
    assert [price for price, _ in _boots()] == [None, *tuning.level_prices(2)]


def test_the_level_text_names_the_fuel_from_the_constants():
    (_, one), (_, two), (_, three) = _boots()
    two_s, three_s = (tuning.seconds_text(tuning.jet_fuel_frames(n)) for n in (2, 3))
    assert "Jet Boots" in two and two_s in two
    assert two_s in three and three_s in three
    stats = {s.label: s for s in loadout.stats({"double_jump": 3})}
    assert stats["JET FUEL"].value == tuning.jet_fuel_frames(3)


def test_the_shop_shows_what_jet_boots_add(g):
    g.owned_abilities["double_jump"] = 1
    g.open_shop()
    row = next(r for r in g._all_shop_rows() if r["key"] == "double_jump")
    fuel = next(c for c in g._shop_preview(row)["changes"] if c.label == "JET FUEL")
    assert fuel.now == loadout._seconds(tuning.jet_fuel_frames(2)) and fuel.direction == 1


def test_the_guide_and_readme_name_the_fuel_from_the_constants(g):
    lines = [line for _, _, body in g._get_guide_sections() for line in body]
    jet = [line for line in lines if "Jet Boots" in line]
    assert jet and any(tuning.seconds_text(tuning.jet_fuel_frames(2)) in line for line in jet)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = next(l for l in readme.splitlines() if "Jet Boots" in l and l.startswith("- **Jump:**"))
    for n in (2, 3):
        assert tuning.seconds_text(tuning.jet_fuel_frames(n)) in line
    listing = (ROOT / "packaging" / "store_listing.md").read_text(encoding="utf-8")
    assert "Jet Boots" in listing


def test_the_jet_scene_hovers_across_the_pit():
    G = game.Game
    left, right = G.PREVIEW_JET_PIT
    for level in (2, 3):
        over = [G._jet_path(t / 100, level) for t in range(int(G.JET_SCENE_S * 100))]
        in_pit = [(x, lift) for x, lift, _ in over if left < x < right]
        assert in_pit and min(lift for _, lift in in_pit) > 0, level      # never down in it
    # ...and the bigger tank hovers longer
    burn = {level: sum(1 for t in range(int(G.JET_SCENE_S * 100)) if G._jet_path(t / 100, level)[2] > 0)
            for level in (2, 3)}
    assert burn[3] > burn[2]


# ---- the HUD and the tip -------------------------------------------------------------------------------

def _jet_slots(g):
    return [s for s in g._hud_state().slots if s.icon == "jet"]


def test_the_fuel_gauge_is_on_the_hud_only_with_jet_boots(g):
    g.owned_abilities["double_jump"] = 1
    g.start_game()
    assert not _jet_slots(g)
    g.owned_abilities["double_jump"] = 2
    g.start_game()
    slot, = _jet_slots(g)
    assert slot.label == "JET BOOTS" and not slot.key and slot.frac == 1.0 and slot.ready
    p = g.player
    p.jet_fuel = p.jet_fuel_max // 2
    slot, = _jet_slots(g)
    assert slot.frac == pytest.approx(0.5, abs=0.02) and not slot.ready
    p.jetting = True
    assert _jet_slots(g)[0].aiming                              # it glows while it burns
    p.jet_fuel = 0
    empty, = _jet_slots(g)
    assert empty.frac == 0 and empty.colour == hud.JET_EMPTY
    assert g._hud_state().mode_colour == g._mode_tag()[1]        # the plate's spine is the mode's, whatever the tank
    p.jet_fuel = round(p.jet_fuel_max * tuning.JET_LOW) - 1
    assert _jet_slots(g)[0].colour == hud.JET_LOW_COLOUR


class FakePad:
    def __init__(self, name="Xbox Controller"):
        self._name, self.buttons, self.axes, self.hat = name, set(), [0.0] * 6, (0, 0)

    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return 6
    def get_axis(self, i): return self.axes[i]


@pytest.mark.parametrize("case", ["full", "draining", "empty", "with_trap", "longest_key", "pad"])
def test_the_fuel_gauge_fits_its_plate(g, case):
    g.owned_abilities.update({"double_jump": 3, "dash": 2})
    g.start_game()
    p = g.player
    if case == "draining":
        p.jet_fuel, p.jetting = p.jet_fuel_max // 3, True
    elif case == "empty":
        p.jet_fuel = 0
    elif case == "with_trap":
        p.can_trap = True
    elif case == "longest_key":
        g.input.bindings["jump"] = max((getattr(pg, k) for k in dir(pg) if k.startswith("K_")),
                                       key=lambda key: len(game.key_label(key)))
    elif case == "pad":
        g.input.joysticks[1] = FakePad("PS5 Controller")
        g.input.last_device = 'pad'
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    layout = g._hud_layout
    bad = [(name, words) for name, words, ink, plate in layout.texts if not plate.contains(ink)]
    assert not bad, bad
    names = [s.icon for s in g._hud_state().slots]
    i = names.index("jet")
    assert layout.rects["left"].contains(layout.rects[f"slot_{i}"])


def _falling_with_jumps_spent(g):
    p = g.player
    p.on_ground, p.jumps_left, p.vy, p.y = False, 0, 2.0, game.GROUND_Y - 150


def test_the_hover_tip_comes_once_jet_boots_are_bought(g):
    g.owned_abilities["double_jump"] = 1
    g.start_game()
    _falling_with_jumps_spent(g)
    assert not g._tip_applies("hover")
    g.owned_abilities["double_jump"] = 2
    g.start_game()
    _falling_with_jumps_spent(g)
    assert g._tip_applies("hover")
    g._tip = "hover"
    assert g._tip_shown() == (None, f"HOLD {g.action_label('jump')} IN THE AIR TO HOVER")
    g.player.jetting = True
    g._update_tips(g._tip_snapshot(), Keys({JUMP}))
    assert "hover" in g.tips_done and g._tip != "hover"     # retired (another move's tip may follow)


# ---- the scripted players ----------------------------------------------------------------------------

def test_scripted_players_hover_when_they_fall_short_and_only_with_jet_boots(monkeypatch):
    """A reflex every play style has, as the laser gate's is: falling with its jumps spent and nothing
    underneath, it holds jump.  Without Jet Boots it holds nothing it did not hold before."""
    from phantom.players import archetypes
    monkeypatch.setattr(archetypes, "perceive", lambda sim: {"health_frac": 1.0, "gap_distance": 999,
                                                             "wall_distance": 999, "on_ground": False,
                                                             "chaser_gap": -1})
    p = _runner(2)
    p.on_ground, p.jumps_left, p.vy, p.y = False, 0, 3.0, game.GROUND_Y - 100

    class Sim:
        frame, trap_charge = 0, None
        world = type("W", (), {"platforms": [], "lasers": []})()
        player = p
    sim = Sim()
    bot = archetypes.make_player("cautious", 0)
    assert bot(sim, 0)[JUMP]
    sim.world.platforms = _floor()                              # ground under it: let it fall
    assert not bot(sim, 1)[JUMP]
    sim.world.platforms = []
    p.fit_boots(1)
    assert not bot(sim, 2)[JUMP]
