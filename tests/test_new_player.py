"""A new player's first runs: every move from the start, at a starter level the shop improves on,
and a gentler Rookie Phantom that fades out over their first NEWCOMER_RUNS runs.

Aman, playing as a brand-new player: "no way to play, run gets over within a min, no movements
except jump ... i would quit in 2 runs."  So nothing is earned by distance any more: the double
jump, the Phase Dash, the Neural Blaster and the trap are the player's from run one, the dash,
blaster and trap at a weaker level 1, and what used to be level 1 is the first thing the shop sells.
"""

import json

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim, run_episode
from phantom.config import SimConfig
from phantom.seeding import set_seed
from phantom_chase import loadout, tuning

MOVES = ("double_jump", "dash", "shoot", "trap")


def _sim(owned, runs_played=None, seed=0):
    set_seed(seed)
    sim = make_sim(dict(owned))
    sim.runs_played = runs_played
    return sim.reset()


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


# ---- every move from run one -------------------------------------------------------------

def test_a_fresh_save_owns_every_move_at_its_starter_level(fresh):
    for move in MOVES:
        assert fresh.owned_abilities[move] == 1, move
    assert tuning.STARTER_LOADOUT == {m: 1 for m in MOVES}


def test_the_first_run_can_make_every_move(fresh):
    fresh.start_game()
    p = fresh.player
    assert p.can_double_jump and p.can_dash and p.can_shoot and p.can_trap
    assert p.jet_fuel_max == 0                      # Jet Boots are still the boots' level 2


def test_nothing_is_earned_by_distance_any_more():
    assert not hasattr(tuning, "MOVE_UNLOCKS_M")
    assert not hasattr(game, "MOVE_UNLOCKS_M")
    sim = _sim({})
    assert not hasattr(sim, "move_unlocks")
    sim.player.distance = 2_000 * game.PX_PER_M     # far past every old unlock
    events = sim.step(1 / 60, Keys(set()))
    assert "unlocked" not in events
    assert not (sim.player.can_dash or sim.player.can_shoot or sim.player.can_trap)


def test_breakthrough_needs_no_level():
    """It was never gated: a bare loadout has it from the first frame."""
    sim = _sim({})
    sim.step(1 / 60, Keys({game.pygame.K_b}))
    assert sim.player.breakthrough_timer > 0


def test_the_new_move_moment_is_gone():
    assert not hasattr(game.Game, "_move_unlocked")
    assert not hasattr(game.Game, "NEW_MOVE_TEXT")
    assert "new_move" not in game.Game.BANNER_ORDER
    assert not hasattr(tuning, "HINT_AFTER_MOVE_S")


# ---- the starter levels, and what each level after them adds -----------------------------

@pytest.mark.parametrize("level, recharge, aero", [
    (1, tuning.DASH_COOLDOWN_STARTER, False),
    (2, tuning.DASH_COOLDOWN, False),
    (3, tuning.DASH_COOLDOWN, True),
    (4, tuning.DASH_COOLDOWN_FAST, True),
])
def test_each_phase_dash_level_reaches_the_runner(level, recharge, aero):
    p = _sim({"dash": level}).player
    assert p.can_dash and p.dash_cooldown_max == recharge and p.aero_dash is aero


@pytest.mark.parametrize("level, recharge, stun, charges", [
    (1, tuning.FIREBALL_COOLDOWN_STARTER, tuning.FIREBALL_STUN_STARTER, 1),
    (2, tuning.FIREBALL_COOLDOWN_MAX, tuning.FIREBALL_STUN, 1),
    (3, tuning.FIREBALL_COOLDOWN_MAX, tuning.FIREBALL_STUN, 2),        # a second charge...
    (4, tuning.FIREBALL_COOLDOWN_MAX, tuning.FIREBALL_STUN, 3),        # ...and a third
])
def test_each_neural_blaster_level_reaches_the_runner(level, recharge, stun, charges):
    p = _sim({"shoot": level}).player
    assert p.can_shoot and p.fireball_cooldown_max == recharge and p.fireball_stun == stun
    assert p.charges_max == p.charges == charges


@pytest.mark.parametrize("level, recharge, jam", [
    (1, tuning.TRAP_COOLDOWN_STARTER, tuning.TRAP_JAM_FRAMES),
    (2, tuning.TRAP_COOLDOWN, tuning.TRAP_JAM_FRAMES),
    (3, tuning.TRAP_COOLDOWN, tuning.TRAP_JAM_LONG_FRAMES),
])
def test_each_trap_level_reaches_the_run(level, recharge, jam):
    sim = _sim({"trap": level})
    assert sim.player.can_trap and sim.trap_charge.full == recharge and sim.trap_jam_frames == jam


def test_a_jam_lasts_as_long_as_the_trap_level_says():
    for level, frames in ((1, tuning.TRAP_JAM_FRAMES), (3, tuning.TRAP_JAM_LONG_FRAMES)):
        sim = _sim({"trap": level})
        events = {"combo": None, "jammed": None, "setpiece": None}
        sim._jam(sim.enemy, events)
        assert sim.enemy.jammed == frames, level


def test_the_starter_levels_are_weaker_and_the_second_is_what_level_one_was():
    assert tuning.DASH_COOLDOWN_STARTER > tuning.DASH_COOLDOWN
    assert tuning.FIREBALL_COOLDOWN_STARTER > tuning.FIREBALL_COOLDOWN_MAX
    assert tuning.FIREBALL_STUN_STARTER < tuning.FIREBALL_STUN
    assert tuning.TRAP_COOLDOWN_STARTER > tuning.TRAP_COOLDOWN
    assert tuning.TRAP_JAM_LONG_FRAMES > tuning.TRAP_JAM_FRAMES


def test_the_double_jump_is_whole_from_the_start():
    """The level generator's pits assume a full double jump: no weaker starter boots."""
    p = _sim({"double_jump": 1}).player
    assert p.can_double_jump and p.jet_fuel_max == 0


# ---- the shop sells the rest ------------------------------------------------------------

def _levels(key):
    return next(levels for k, _n, _c, levels in game.SHOP_ITEMS if k == key)


def test_every_move_line_starts_free_and_is_priced_from_level_prices_after():
    for key, count in (("dash", 4), ("shoot", 4), ("double_jump", 3), ("trap", 3)):
        levels = _levels(key)
        assert len(levels) == count, key
        assert levels[0][0] is None, key                     # owned from the start
        assert tuple(p for p, _ in levels[1:]) == tuning.level_prices(count - 1), key


def test_the_shop_lists_all_four_moves_at_level_one_for_a_new_player(fresh):
    fresh.open_shop()
    rows = {r["key"]: r for r in fresh._shop_rows()}
    assert list(rows) == ["shoot", "dash", "double_jump", "trap"]
    for key in MOVES:
        assert rows[key]["state"] == "buy", key
        assert rows[key]["label"].endswith(f"Lv 1/{len(_levels(key))}"), rows[key]["label"]
        assert rows[key]["price"] == tuning.SHOP_FIRST_PRICE, key


def test_buying_the_first_trap_level_makes_it_recharge_faster(fresh):
    fresh.total_coins = tuning.SHOP_FIRST_PRICE
    fresh.open_shop()
    row = next(r for r in fresh._all_shop_rows() if r["key"] == "trap")
    moved = {c.label: c for c in fresh._shop_preview(row)["changes"]}
    assert moved["TRAP RECHARGE"].direction == 1
    assert fresh._buy(row) and fresh.owned_abilities["trap"] == 2
    fresh.start_game()
    assert fresh.sim.trap_charge.full == tuning.TRAP_COOLDOWN


def test_the_stats_show_the_starter_numbers():
    shown = {s.label: s for s in loadout.stats(tuning.STARTER_LOADOUT)}
    assert shown["DASH RECHARGE"].value == tuning.DASH_COOLDOWN_STARTER
    assert shown["BLASTER RECHARGE"].value == tuning.FIREBALL_COOLDOWN_STARTER
    assert shown["BLASTER STUN"].value == tuning.FIREBALL_STUN_STARTER
    assert shown["TRAP RECHARGE"].value == tuning.TRAP_COOLDOWN_STARTER
    assert shown["TRAP JAM"].value == tuning.TRAP_JAM_FRAMES
    for label in ("DASH RECHARGE", "BLASTER RECHARGE", "BLASTER STUN", "TRAP RECHARGE", "TRAP JAM"):
        assert 0.0 < loadout.fraction(shown[label]) <= 1.0, label   # a starter bar is drawn, on the scale
    for label, top in (("DASH RECHARGE", 4), ("BLASTER RECHARGE", 4), ("TRAP RECHARGE", 3)):
        best = {s.label: s for s in loadout.stats({k: top for k in tuning.STARTER_LOADOUT})}[label]
        assert loadout.fraction(best) > loadout.fraction(shown[label]), label


def test_the_shop_says_each_level_in_numbers_from_the_constants():
    """'5 s -> 3 s' and the rest come from the constants: each sentence's figures are the stat
    rows' was and now for that very level."""
    import re
    for key in ("dash", "shoot", "trap"):
        for index, (_price, desc) in enumerate(_levels(key)):
            pairs = re.findall(r"([\d.]+ s) -> ([\d.]+ s)", desc)
            if not pairs:
                continue
            moved = loadout.compare({key: index}, {key: index + 1})
            shown = {(c.was.replace(".0 s", " s"), c.now.replace(".0 s", " s")) for c in moved}
            for pair in pairs:
                assert pair in shown, (key, index + 1, desc, shown)


# ---- old saves keep everything ----------------------------------------------------------

def _load(tmp_path, monkeypatch, name="old.json", **data):
    save = tmp_path / name
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True, **data}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    return game.Game(), save


def test_an_old_save_moves_every_bought_level_up_by_one(tmp_path, monkeypatch):
    g, _ = _load(tmp_path, monkeypatch, total_coins=4321,
                 abilities={"dash": 3, "shoot": 2, "double_jump": 3, "trap": 1, "armor_level": 2},
                 stats={"runs": 40, "best_distance_m": 2_000})
    assert g.owned_abilities["dash"] == 4 and g.owned_abilities["shoot"] == 3
    assert g.owned_abilities["double_jump"] == 3                  # the boots' levels did not move
    assert g.owned_abilities["trap"] == 2 and g.owned_abilities["armor_level"] == 2
    assert g.total_coins == 4321


def test_an_old_save_without_a_move_gets_its_starter_level(tmp_path, monkeypatch):
    g, _ = _load(tmp_path, monkeypatch, abilities={"double_jump": 1}, stats={"runs": 2})
    assert g.owned_abilities["dash"] == 1 and g.owned_abilities["shoot"] == 1
    assert g.owned_abilities["trap"] == 1 and g.owned_abilities["double_jump"] == 1


def test_an_old_save_with_nothing_owned_gets_every_starter_level(tmp_path, monkeypatch):
    g, _ = _load(tmp_path, monkeypatch, abilities={"dash": 0, "skin": "pink"}, stats={"runs": 1})
    assert {m: g.owned_abilities[m] for m in MOVES} == {m: 1 for m in MOVES}
    assert g.owned_abilities["skin"] == "pink"


def test_a_save_from_before_levels_reads_true_as_level_one_before_moving_it(tmp_path, monkeypatch):
    g, _ = _load(tmp_path, monkeypatch, abilities={"dash": True, "shoot": True, "double_jump": True,
                                                   "trap": True})
    assert g.owned_abilities["dash"] == 2 and g.owned_abilities["shoot"] == 2
    assert g.owned_abilities["double_jump"] == 1 and g.owned_abilities["trap"] == 2


def test_the_move_happens_once_however_often_the_save_is_loaded(tmp_path, monkeypatch):
    g, save = _load(tmp_path, monkeypatch, abilities={"dash": 2, "shoot": 1, "trap": 1})
    g._save(bank_coins=False)
    for _ in range(3):
        again = game.Game()
        assert again.owned_abilities["dash"] == 3 and again.owned_abilities["shoot"] == 2
        assert again.owned_abilities["trap"] == 2
        again._save(bank_coins=False)
    assert json.loads(save.read_text())["loadout_version"] == game.LOADOUT_VERSION


def test_the_move_is_kept_even_if_the_game_closes_before_the_next_save(tmp_path, monkeypatch):
    """Migrated at load and written back at once: a crash before the next save cannot shift twice."""
    _g, save = _load(tmp_path, monkeypatch, abilities={"dash": 2})
    assert json.loads(save.read_text())["abilities"]["dash"] == 3
    assert game.Game().owned_abilities["dash"] == 3


def test_a_new_save_is_never_moved_up(fresh):
    fresh.owned_abilities["dash"] = 2                    # bought level 2 under the new numbering
    fresh._save(bank_coins=False)
    assert game.Game().owned_abilities["dash"] == 2


def test_a_very_old_bought_moves_save_is_refunded_and_moved_up(tmp_path, monkeypatch):
    """From when moves were bought: the refund it always had, then the level shift."""
    save = tmp_path / "ancient.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "total_coins": 5,
                                "abilities": {"shoot": 2, "dash": 1}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    g = game.Game()
    assert g.total_coins == 5 + 30 + 100
    assert g.owned_abilities["shoot"] == 3 and g.owned_abilities["dash"] == 2
    again = game.Game()
    assert again.total_coins == 135 and again.owned_abilities["shoot"] == 3


# ---- the Daily Run keeps today's numbers ------------------------------------------------

def test_the_daily_loadout_plays_with_the_numbers_it_always_had():
    assert tuning.DAILY_LOADOUT == {"double_jump": 1, "dash": 2, "shoot": 2, "trap": 1, "super": 1}
    p = _sim(tuning.DAILY_LOADOUT).player
    assert p.dash_cooldown_max == tuning.DASH_COOLDOWN and not p.aero_dash
    assert p.fireball_cooldown_max == tuning.FIREBALL_COOLDOWN_MAX
    assert p.fireball_stun == tuning.FIREBALL_STUN
    assert p.can_double_jump and p.jet_fuel_max == 0 and p.can_trap and p.can_super


# ---- a gentler Rookie for a newcomer ---------------------------------------------------

def test_the_ease_is_full_on_the_first_run_and_gone_by_the_tenth():
    ease = tuning.newcomer_ease
    assert ease(0) == 1.0
    assert ease(tuning.NEWCOMER_RUNS - 1) == 0.0 and ease(500) == 0.0
    assert ease(None) == 0.0
    steps = [ease(r) for r in range(tuning.NEWCOMER_RUNS)]
    assert steps == sorted(steps, reverse=True)
    gaps = {round(a - b, 9) for a, b in zip(steps, steps[1:])}
    assert len(gaps) == 1                                # linear: the same small step every run


def test_no_run_count_plays_exactly_as_before():
    """The headless default is no ease at all, so every measurement here is today's game."""
    a = run_episode(game_policy := (lambda sim, step: Keys(set())), SimConfig(seed=4, max_steps=1800))
    set_seed(4)
    sim = make_sim({})
    sim.runs_played = tuning.NEWCOMER_RUNS + 5
    b = run_episode(game_policy, SimConfig(seed=4, max_steps=1800), sim=sim)
    assert a["digest"] == b["digest"]


def _phantom_after(runs_played, seconds, owned=None):
    sim = _sim(owned or {}, runs_played=runs_played, seed=2)
    for _ in range(int(seconds * 60)):
        sim.player.health = sim.player.max_health
        sim.step(1 / 60, Keys(set()))
    return sim


def test_a_newcomers_phantom_is_slower_holds_back_longer_and_waits_longer_to_use_tricks():
    eased, plain = _phantom_after(0, 5), _phantom_after(None, 5)
    assert eased.enemy.newcomer == 1.0 and plain.enemy.newcomer == 0.0
    assert eased.enemy.base_speed < plain.enemy.base_speed
    assert eased.enemy.grace > plain.enemy.grace
    assert eased.enemy.ability_cycle_interval > plain.enemy.ability_cycle_interval


def test_a_newcomers_phantom_never_shoots_on_the_first_run():
    sim = _sim({}, runs_played=0, seed=5)
    sim.difficulty = 10
    assert sim.enemy.shot_share == 0.0
    later = _sim({}, runs_played=(tuning.NEWCOMER_RUNS - 1) // 2, seed=5)
    assert 0.0 < later.enemy.shot_share < 1.0
    assert _sim({}, runs_played=None).enemy.shot_share == 1.0


def _top_speed_share(sim):
    """The Phantom's speed as a share of the shipped one at this difficulty, its grace long over."""
    return sim.enemy.base_speed / (game.PHANTOM_BASE_SPEED * game.speed_factor(int(sim.difficulty)))


def test_a_newcomers_phantom_is_slower_even_once_its_slow_start_is_over():
    after = tuning.PHANTOM_GRACE_S * tuning.NEWCOMER_GRACE_MULT + 5
    assert _top_speed_share(_phantom_after(0, after)) == pytest.approx(1 - tuning.NEWCOMER_SPEED_CUT)
    assert _top_speed_share(_phantom_after(None, after)) == pytest.approx(1.0)


def test_the_ease_fades_a_little_with_every_run():
    after = tuning.PHANTOM_GRACE_S * tuning.NEWCOMER_GRACE_MULT + 5
    shares = [_top_speed_share(_phantom_after(r, after)) for r in range(tuning.NEWCOMER_RUNS)]
    assert shares == sorted(shares) and len(set(round(x, 6) for x in shares)) == tuning.NEWCOMER_RUNS
    assert shares[-1] == pytest.approx(1.0)


def test_the_hunter_is_never_eased():
    from phantom_chase.hunter import HunterController
    set_seed(1)
    sim = make_sim({})
    sim.runs_played = 0
    sim.controller_factory = lambda: HunterController(game.ChaserEnemy.ACTIONS)
    sim.reset()
    assert sim.enemy.newcomer == 0.0


def test_the_split_echo_is_eased_with_it():
    sim = _sim({}, runs_played=0)
    sim._split()
    assert sim.echo.newcomer == sim.enemy.newcomer == 1.0


def test_the_shell_eases_a_new_players_rookie_runs_only(fresh):
    fresh.stats["runs"] = 0
    fresh.start_game(ranked=False)
    assert fresh.sim.runs_played == 0 and fresh.enemy.newcomer == 1.0
    fresh.stats["runs"] = 3
    fresh.start_game(ranked=False)
    assert fresh.enemy.newcomer == pytest.approx(tuning.newcomer_ease(3))
    fresh.start_game(ranked=True)                         # the Daily Run is the same for everyone
    assert fresh.sim.runs_played is None and fresh.enemy.newcomer == 0.0
    fresh.settings["mode"] = "hunter"
    fresh._apply_settings()
    fresh.start_game(ranked=False)
    assert fresh.enemy.newcomer == 0.0


# ---- the scripted careers start where a player does ---------------------------------------

def _sim_careers():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import sim_careers
    return sim_careers


def test_a_scripted_career_starts_with_the_starter_loadout_and_the_newcomer_ease():
    runs = _sim_careers().career("hopper", 0, 3, 120)
    assert [r["ease"] for r in runs] == [tuning.newcomer_ease(n) for n in range(3)]
    assert runs[0]["ease"] == 1.0 and runs[1]["ease"] < 1.0
    assert all(set(r["owned_after"]) == set(tuning.STARTER_LOADOUT) for r in runs)
    off = _sim_careers().career("hopper", 0, 2, 120, newcomer=False)
    assert [r["ease"] for r in off] == [0.0, 0.0]


@pytest.mark.slow
def test_a_newcomers_first_run_lasts_longer_than_it_would_against_the_shipped_phantom():
    """The measurement in small (tools/sim_careers.py has the full one): the same scripted
    players, the same seeds, their first run with the ease and without it."""
    sc = _sim_careers()
    eased, plain = [], []
    for family in ("cautious", "gunner"):       # sixteen players, 15 November: 1,357 s eased to 1,043 plain
        for index in range(4):
            eased += sc.career(family, index, 1, 120 * 60)
            plain += sc.career(family, index, 1, 120 * 60, newcomer=False)
    assert sum(r["seconds"] for r in eased) > 1.2 * sum(r["seconds"] for r in plain)


def _shots_charged(runs_played, frames=3_000):
    """Shots the Phantom starts charging with the runner in its range, deep enough in to shoot."""
    sim = _sim({}, runs_played=runs_played, seed=8)
    sim._distance_difficulty = lambda: 12.0                  # well past PHANTOM_SHOOTS_FROM_LEVEL
    charged, before = 0, 0
    for _ in range(frames):
        sim.player.health = sim.player.max_health
        sim.enemy.world_x = sim.player.world_x - 200
        sim.enemy.stunned = 0
        sim.step(1 / 60, Keys(set()))
        charged += sim.enemy.fireball_cooldown > before         # a shot decided resets its cooldown
        before = sim.enemy.fireball_cooldown
    return charged


def test_a_newcomers_first_phantom_fires_nothing_and_a_seasoned_ones_does():
    assert _shots_charged(None) > 0
    assert _shots_charged(0) == 0
