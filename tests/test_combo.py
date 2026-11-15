"""The combo: coins in a row, broken by a hit or by its clock, fed by style, paid in tiers.

It never broke: a 4.5 s clock after a miss, coins too dense for it to run out, no hit touching
it, and a multiplier that topped out at x3 after 20 coins -- so a combo of 1,000 paid what one
of 20 did.  docs/research/2026-10-22-rework-research.md, section 3.  Every test runs on a real
SimCore, with the numbers read from tuning.py.
"""

import json

import pytest

from phantom.headless import game
from phantom.nulls import CountingSound, Keys
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import hud, tuning

pg = game.pygame
STEP = 1 / 60
NOTHING = Keys(set())


@pytest.fixture
def sim():
    """One endless street with nothing on it, the Phantom far behind and no threat coming."""
    set_seed(3)
    s = make_sim({"double_jump": 1, "dash": 2, "shoot": 2, "trap": 2}, sound=CountingSound())
    s.reset()
    w = s.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ('gaps', 'obstacles', 'pads', 'vents', 'coins', 'powerups', 'lasers'):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    s.cyber_gun.appear_time = s.heli_bomber.appear_time = float('inf')
    p = s.player
    p.y, p.vy, p.on_ground = float(game.GROUND_Y), 0.0, True
    s.enemy.world_x = p.world_x - 4_000
    s.game_time = 20.0
    return s


def _coin(sim, kind='grid', dy=0):
    p = sim.player
    sim.world.coins.append(game.Coin(p.world_x, p.y - p.height // 2 + dy, kind=kind))


def _collect(sim, n):
    """*n* coins, one a frame, each right on the runner."""
    events = []
    for _ in range(n):
        _coin(sim)
        events.append(sim.step(STEP, NOTHING))
    return events


# ---- the tiers ------------------------------------------------------------------------------

def test_the_tiers_climb_steeply_to_the_top_multiplier():
    tiers = game.COMBO_TIERS
    assert game.COMBO_MAX_MULT == len(tiers) + 1
    gaps = [b - a for a, b in zip((0,) + tiers, tiers)]
    assert all(b > a for a, b in zip(gaps, gaps[1:])), "each tier asks for more than the last"
    assert game.combo_multiplier(0) == game.combo_multiplier(tiers[0] - 1) == 1
    for i, at in enumerate(tiers):
        assert game.combo_multiplier(at - 1) == i + 1
        assert game.combo_multiplier(at) == i + 2
    assert game.combo_multiplier(10 * tiers[-1]) == game.COMBO_MAX_MULT


def test_a_coin_pays_the_multiplier_of_the_tier_it_reaches(sim):
    p, first = sim.player, game.COMBO_TIERS[0]
    gained = []
    for _ in range(first + 2):
        before = p.coin_points
        _collect(sim, 1)
        gained.append(p.coin_points - before)
    assert gained == [game.COIN_POINTS] * (first - 1) + [2 * game.COIN_POINTS] * 3


def test_the_hud_shows_the_way_to_the_next_tier_and_none_at_the_top():
    lo, hi = game.COMBO_TIERS[0], game.COMBO_TIERS[1]
    assert game.combo_progress(0) == 0.0
    assert game.combo_progress(lo) == 0.0
    assert game.combo_progress((lo + hi) // 2) == pytest.approx(((lo + hi) // 2 - lo) / (hi - lo))
    assert game.combo_progress(game.COMBO_TIERS[-1] + 5) is None


def test_a_new_tier_is_an_event_and_refills_the_trap(sim):
    sim.trap_charge.spend()
    events = _collect(sim, game.COMBO_TIERS[0])
    assert [e['combo'] for e in events if e['combo']] == [('tier', 2)]
    assert sim.trap_charge.ready, "a new tier refills the trap at once"
    sim.trap_charge.spend()
    _collect(sim, 3)
    assert not sim.trap_charge.ready, "only a new tier does: the timer is still the floor"


def test_the_trap_timer_still_recharges_without_a_combo(sim):
    sim.trap_charge.spend()
    for _ in range(game.TRAP_COOLDOWN):
        sim.step(STEP, NOTHING)
    assert sim.trap_charge.ready


# ---- the clock ------------------------------------------------------------------------------

def test_a_miss_starts_the_clock_and_a_coin_in_time_keeps_the_combo(sim):
    p = sim.player
    _collect(sim, 12)
    sim.world.coins.append(game.Coin(p.world_x - game.COMBO_MISS_PX - 10, 0))   # behind, out of reach
    sim.step(STEP, NOTHING)
    assert p.combo == 12 and p.combo_grace > 0
    for _ in range(game.COMBO_GRACE_FRAMES // 2):
        sim.step(STEP, NOTHING)
    _collect(sim, 1)
    assert p.combo == 13 and p.combo_grace == 0


def test_the_clock_running_out_loses_the_combo_and_says_so(sim):
    p = sim.player
    _collect(sim, 20)
    sim.world.coins.append(game.Coin(p.world_x - game.COMBO_MISS_PX - 10, 0))
    events = [sim.step(STEP, NOTHING) for _ in range(game.COMBO_GRACE_FRAMES + 2)]
    assert p.combo == 0 and p.best_combo == 20
    assert [e['combo'] for e in events if e['combo']] == [('lost', 'clock', 20)]


def _reach_frames(pace):
    """Frames from missing a street line's last coin to the next line's first, at *pace*."""
    gap = (game.STREET_LINE_EVERY - (game.STREET_LINE_COINS - 1) * game.COIN_LINE_SPACING
           - game.COMBO_MISS_PX - game.COIN_PICKUP_RADIUS)
    return gap / pace


def test_the_grace_reaches_the_next_street_line_at_the_slowest_full_speed():
    """The runner is at full speed by itself: miss the end of a line there and the next is in
    reach.  The old 4.5 s was sized for the street's pace, which nobody runs at any more."""
    slowest_full = game.BASE_SCROLL_SPEED * game.FULL_SPEED_MULT
    assert _reach_frames(slowest_full) <= game.COMBO_GRACE_FRAMES


def test_drifting_back_to_the_street_s_pace_after_a_miss_loses_it():
    assert _reach_frames(game.BASE_SCROLL_SPEED) > game.COMBO_GRACE_FRAMES
    assert 1.5 * 60 <= game.COMBO_GRACE_FRAMES <= 2.0 * 60


# ---- hits -----------------------------------------------------------------------------------

def _hurt_by_spikes(sim):
    p = sim.player
    sim.world.obstacles.append(game.Obstacle(p.world_x + 10, game.GROUND_Y, "hazard"))
    return sim.step(STEP, NOTHING)


def test_a_hit_breaks_the_combo(sim):
    p = sim.player
    _collect(sim, 30)
    hp = p.health
    events = _hurt_by_spikes(sim)
    assert p.health == hp - 1
    assert p.combo == 0 and p.best_combo == 30
    assert events['combo'] == ('lost', 'hit', 30)


def test_a_hit_a_shield_takes_keeps_it(sim):
    p = sim.player
    _collect(sim, 30)
    p.shield_timer = 600
    events = _hurt_by_spikes(sim)
    assert p.combo == 30 and events['combo'] is None


def test_the_phantom_s_catch_breaks_it(sim):
    p, e = sim.player, sim.enemy
    _collect(sim, 30)
    e.world_x, e.y, e.stunned, e.attack_cooldown = p.world_x, p.y, 0, 0
    assert e.check_contact(p, sim.sound, sim.particles, sim.camera)
    assert p.combo == 0


def test_a_fall_breaks_it(sim):
    p = sim.player
    _collect(sim, 30)
    sim._fell()
    assert p.combo == 0 and p.last_hurt_by == 'pit'


def test_every_hit_in_the_game_goes_through_the_one_place_that_breaks_the_combo():
    """Spikes, the Phantom's catch and its shot, the Cyber Gun, a bomb, a laser gate and a fall
    all cost a pip through Player.take_hit, so none of them can forget the combo."""
    import inspect
    source = inspect.getsource(game)
    assert source.count("health -=") == 1
    body = inspect.getsource(game.Player.take_hit)
    assert "health -=" in body and "combo" in body
    for cause in ('phantom', 'phantom_shot', 'cyber_gun', 'bomb', 'laser_gate', 'pit', 'spikes'):
        assert f"take_hit(" in source and f"'{cause}')" in source, cause


# ---- style ----------------------------------------------------------------------------------

def test_a_coin_over_a_gap_in_the_air_counts_more(sim):
    p = sim.player
    p.on_ground, p.y, p.vy = False, game.GROUND_Y - 120.0, -1.0
    _coin(sim, kind='trail')
    sim.step(STEP, NOTHING)
    assert p.combo == game.COMBO_STYLE_AIR


def test_a_coin_off_a_launch_pad_counts_more_until_the_runner_lands(sim):
    p = sim.player
    p.launch()
    sim.step(STEP, NOTHING)
    _coin(sim)
    sim.step(STEP, NOTHING)
    assert p.combo == game.COMBO_STYLE_AIR
    for _ in range(600):
        sim.step(STEP, NOTHING)
        if p.on_ground:
            break
    _coin(sim)
    sim.step(STEP, NOTHING)
    assert p.combo == game.COMBO_STYLE_AIR + 1, "back on the street, a coin is a coin"


def test_a_street_coin_counts_one_even_in_a_jump(sim):
    p = sim.player
    p.on_ground, p.y, p.vy = False, game.GROUND_Y - 80.0, -1.0
    _coin(sim)
    sim.step(STEP, NOTHING)
    assert p.combo == 1


def test_a_perfect_dash_feeds_the_combo(sim, monkeypatch):
    _collect(sim, 4)
    monkeypatch.setattr(sim, "_exposed_perfect", lambda events: True)
    events = sim.step(STEP, NOTHING)
    assert events['perfect'] and sim.player.combo == 4 + game.COMBO_STYLE_PERFECT


def test_a_jam_feeds_the_combo(sim):
    _collect(sim, 4)
    events = {'jammed': None, 'setpiece': None, 'combo': None}
    sim._jam(sim.enemy, events)
    assert sim.player.combo == 4 + game.COMBO_STYLE_JAM


def test_style_crossing_a_tier_is_a_tier(sim):
    _collect(sim, game.COMBO_TIERS[0] - 2)
    events = {'jammed': None, 'setpiece': None, 'combo': None}
    sim.trap_charge.spend()
    sim._jam(sim.enemy, events)
    assert events['combo'] == ('tier', 2) and sim.trap_charge.ready


def _gate_street(sim):
    gate = game.LaserGate(sim.player.world_x + game.LASER_SEEN_PX + 200, 30)
    sim.world.lasers.append(gate)
    return gate


def _past(sim, gate, hold):
    p = sim.player
    for _ in range(1200):
        front = p.world_x + p.width / 2
        held = hold and gate.can_open and gate.in_zone(front)
        sim.step(STEP, Keys({pg.K_LEFT} if held else set()))
        if p.world_x - p.width > gate.x + game.LASER_GATE_REARM_PX + 100:
            return


def test_a_gate_passed_by_holding_back_feeds_the_combo(sim):
    gate = _gate_street(sim)
    _collect(sim, 4)
    _past(sim, gate, hold=True)
    assert gate.opened_at is not None
    assert sim.player.combo == 4 + game.COMBO_STYLE_GATE


def test_a_gate_run_into_feeds_nothing_and_breaks_it(sim):
    gate = _gate_street(sim)
    _collect(sim, 4)
    _past(sim, gate, hold=False)
    assert sim.player.combo == 0


def test_the_style_set_is_small_and_in_tuning():
    for name in ('COMBO_STYLE_AIR', 'COMBO_STYLE_PERFECT', 'COMBO_STYLE_JAM', 'COMBO_STYLE_GATE'):
        assert 1 < getattr(tuning, name) <= 10, name


# ---- the score's version --------------------------------------------------------------------

def test_scores_from_the_never_breaking_combo_are_kept_apart(tmp_path, monkeypatch):
    assert game.SCORE_VERSION >= 3
    save = tmp_path / "v2.json"
    save.write_text(json.dumps({"score_version": 2, "high_score": 90_000, "legacy_high_score": 250_000,
                                "total_coins": 10}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    g = game.Game()
    assert g.high_score == 0 and g.legacy_high_score == 250_000
    save.write_text(json.dumps({"score_version": 2, "high_score": 90_000, "total_coins": 10}))
    g = game.Game()
    assert (g.high_score, g.legacy_high_score) == (0, 90_000)
    g._save()
    g = game.Game()
    assert (g.high_score, g.legacy_high_score) == (0, 90_000)


# ---- seen ------------------------------------------------------------------------------------

def _state(combo, mult=None):
    return hud.State(pips=6, max_pips=6, dash=None, bt=hud.Gauge("B", 1.0, 5, True, (0, 0, 0), (0, 0, 0)),
                     combo=combo, mult=mult or game.combo_multiplier(combo))


def test_a_lost_combo_is_seen_for_a_moment_and_then_gone():
    w, run = hud.Watch(), object()
    w.observe(run, _state(40), 0.0)
    mo = w.observe(run, _state(0), 1.0)
    assert mo.combo_lost_age == 0.0 and mo.combo_lost == 40
    mo = w.observe(run, _state(1), 1.2)
    assert mo.combo_lost_age == pytest.approx(0.2), "the next coin does not hide it"
    surf = game.pygame.Surface((game.WIDTH, game.HEIGHT))
    out = hud.draw(surf, _state(1), mo, 1.2)
    assert any(name == 'combo_lost' and words == "COMBO LOST" for name, words, *_ in out.texts)
    mo = w.observe(run, _state(2), 1.0 + hud.COMBO_LOST_S + 0.01)
    out = hud.draw(surf, _state(2), mo, 1.0 + hud.COMBO_LOST_S + 0.01)
    assert not any(name == 'combo_lost' for name, *_ in out.texts)


def test_a_one_coin_combo_ending_is_not_a_loss_worth_showing():
    w, run = hud.Watch(), object()
    w.observe(run, _state(1), 0.0)
    assert w.observe(run, _state(0), 0.5).combo_lost_age is None


def test_a_new_tier_bursts_from_the_badge():
    w, run = hud.Watch(), object()
    at = game.COMBO_TIERS[0]
    w.observe(run, _state(at - 1), 0.0)
    mo = w.observe(run, _state(at), 0.1)
    surf = game.pygame.Surface((game.WIDTH, game.HEIGHT))
    assert 'combo_burst' in hud.draw(surf, _state(at), mo, 0.1).rects
    mo = w.observe(run, _state(at + 1), 0.1 + hud.COMBO_UP_S + 0.01)
    assert 'combo_burst' not in hud.draw(surf, _state(at + 1), mo, 0.1 + hud.COMBO_UP_S + 0.01).rects


def test_nothing_about_the_combo_flashes_faster_than_the_limit():
    assert hud.COMBO_LOST_S >= 1 / game.HUD_MAX_FLASH_HZ
    assert hud.COMBO_UP_S >= 1 / game.HUD_MAX_FLASH_HZ


def test_the_readme_describes_the_combo_as_it_plays():
    from pathlib import Path
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    line = next(l for l in readme.splitlines() if l.startswith("- **Score:**"))
    assert "triples" not in line and "4.5 s" not in line
    assert f"{game.COMBO_GRACE_FRAMES / 60:g} s" in line
    for i, at in enumerate(game.COMBO_TIERS):
        assert f"x{i + 2} from {at}" in line
    assert "hit" in line


def test_the_career_tool_reports_what_a_run_earned_and_how_its_combo_went():
    """The combo and the shop are tuned against tools/sim_careers.py, so it has to say."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import sim_careers
    from phantom.players.archetypes import make_player
    set_seed(5)
    r = sim_careers.play_run(make_sim({}), make_player("hopper", 0), 40 * 60)
    for key in ("coins", "coins_collected", "best_combo", "breaks", "score", "district", "perfect",
                "stuns", "pads", "vent_s", "powerups", "smashes"):
        assert key in r, key
    assert r["coins_collected"] >= r["best_combo"] > 0
    assert set(r["breaks"]) <= {"hit", "clock"}


# ---- the coin's pitch climbs along a run of coins ------------------------------------------

class _Heard(CountingSound):
    """A sound that keeps the step each coin was played at."""

    def __init__(self):
        super().__init__()
        self.steps = []

    def play(self, name, step=None):
        super().play(name, step)
        if name == 'coin':
            self.steps.append(step)


def test_coins_taken_in_a_run_climb_the_scale_and_a_pause_starts_it_over(sim):
    """Seventy coins a run all made the one two-note beep.  Each coin taken within
    COIN_CHAIN_FRAMES of the last is played a step higher, and a gap starts the scale again."""
    sim.sound = heard = _Heard()
    _collect(sim, 4)
    assert heard.steps == [0, 1, 2, 3]
    for _ in range(tuning.COIN_CHAIN_FRAMES + 1):
        sim.step(STEP, NOTHING)
    _collect(sim, 2)
    assert heard.steps[4:] == [0, 1]
    assert heard.counts['coin'] == 6                 # still one cue a coin, for whoever counts them
