"""Missions: three goals a set, one each of the run, a skill and something to try; finishing a set
ranks you up, and every rank is worth more score in ordinary runs.

Modelled on how the genre does it -- Subway Surfers' sets of three raising a score multiplier,
Alto's Adventure's hand-picked sets of two familiar goals and one stretch -- and on what goes
wrong there: a goal nobody can do parks a set for good, so an unfinished one rotates out.
"""

import json
import random
from pathlib import Path

import pytest

from phantom.headless import game
from phantom_chase import missions as M

EVERYTHING = {"double_jump": 1, "dash": 2, "shoot": 2}


def _keys(state):
    return [m["key"] for m in state["set"]]


# ---- the set -------------------------------------------------------------------------

def test_a_new_player_starts_with_a_set_they_can_finish_in_a_first_run():
    state = M.fresh()
    assert _keys(state) == list(M.FIRST) and state["rank"] == 0
    for key in M.FIRST:
        assert not M.POOL[key].needs                      # nothing earned needed


def test_a_set_is_one_of_each_category():
    state = M.fresh()
    for _ in range(25):                                   # run after run, each finishing its set
        assert sorted(M.POOL[k].category for k in _keys(state)) == sorted(M.CATEGORIES)
        M.check(state, {k: 10 ** 6 for k in M.STATS}, owned=EVERYTHING)
        M.bank(state, {}, owned=EVERYTHING)


def test_a_goal_needing_a_move_you_have_not_earned_is_never_offered():
    state = M.fresh()
    for _ in range(25):
        M.check(state, {k: 10 ** 6 for k in M.STATS}, owned={})
        M.bank(state, {}, owned={})
        for key in _keys(state):
            assert not M.POOL[key].needs, key


def test_finishing_one_pays_and_it_stays_done_until_the_set_is():
    state = M.fresh()
    key = _keys(state)[0]
    goal = M.target(state, key)
    done, ranks = M.check(state, {M.POOL[key].stat: goal})
    assert [t for t, _ in done] == [M.text(state, key)] and ranks == []
    assert state["set"][0]["done"] and _keys(state)[0] == key
    assert M.check(state, {M.POOL[key].stat: goal}) == ([], [])   # paid once


def test_finishing_the_set_ranks_up_and_deals_a_new_one():
    state = M.fresh()
    first = _keys(state)
    done, ranks = M.check(state, {k: 10 ** 6 for k in M.STATS}, owned=EVERYTHING)
    assert len(done) == 3 and ranks == [(1, M.set_coins(1))]
    assert state["rank"] == 1 and _keys(state) != first
    assert not any(m["done"] for m in state["set"])


def test_one_run_ranks_up_once_on_what_it_had_already_done():
    """A set dealt mid-run was checked against the whole run: a long run finished it on the
    spot, and the next, and ranked up three times over in one go."""
    state = M.fresh()
    big = {k: 10 ** 6 for k in M.STATS}
    M.check(state, big, owned=EVERYTHING)
    assert state["rank"] == 1
    for _ in range(10):
        assert M.check(state, big, owned=EVERYTHING) == ([], [])
    assert state["rank"] == 1


def test_a_mission_dealt_mid_run_counts_what_comes_after_it():
    state = M.fresh()
    run = {k: 500 for k in M.STATS}
    state["set"][0] = {"key": "coins", "progress": 0, "runs": 0, "done": False}
    M._settle(state, run)                                 # dealt now, with 500 coins already in
    goal = M.target(state, "coins")
    run["coins"] = 500 + goal - 1
    assert M.progress(state, state["set"][0], run) == goal - 1 and not M.check(state, run)[0]
    run["coins"] = 500 + goal
    assert M.check(state, run)[0]


def test_a_best_dealt_mid_run_must_be_beaten_after_it():
    """A combo or a district is the best of the run, not a count: it has to be bettered."""
    state = M.fresh()
    state["set"][1] = {"key": "district", "progress": 0, "runs": 0, "done": False}
    run = {"district": 3}
    M._settle(state, run)
    assert M.progress(state, state["set"][1], run) == 0               # already there: not new
    run["district"] = 4
    assert M.progress(state, state["set"][1], run) == 4               # reached since


def test_the_next_run_counts_from_its_own_start():
    state = M.fresh()
    state["set"][0] = {"key": "coins", "progress": 0, "runs": 0, "done": False}
    M._settle(state, {"coins": 400})
    M.bank(state, {"coins": 400})
    assert M.progress(state, state["set"][0], {"coins": 30}) == 30


def test_a_save_made_mid_run_does_not_carry_its_starting_points_over():
    state = M.fresh()
    M._settle(state, {k: 300 for k in M.STATS})
    clean = M.clean(json.loads(json.dumps(state)))
    assert all(m.get("since", {}) == {} for m in clean["set"])


def test_not_enough_is_not_done():
    state = M.fresh()
    key = _keys(state)[0]
    assert M.check(state, {M.POOL[key].stat: M.target(state, key) - 1}) == ([], [])


# ---- the point of it ---------------------------------------------------------------------

def test_each_rank_is_worth_more_score_up_to_double():
    assert M.score_bonus(0) == 0
    assert M.score_bonus(3) == pytest.approx(3 * M.BONUS_PER_RANK)
    assert M.score_bonus(1000) == M.BONUS_CAP == pytest.approx(1.0)


def test_rank_raises_the_score_of_an_ordinary_run_and_not_a_daily_run(g):
    g.missions["rank"] = 4
    g.start_game()
    g.player.distance = 100 * game.PX_PER_M
    b = game.score_breakdown(g.player, g.sim.owned_abilities)
    assert b["total"] == int((b["distance"] + b["coins"]) * (1 + M.score_bonus(4)))
    g.start_daily()
    g.player.distance = 100 * game.PX_PER_M
    b = game.score_breakdown(g.player, g.sim.owned_abilities)
    assert b["rank_bonus"] == 0


# ---- realistic -----------------------------------------------------------------------------

def test_no_goal_is_further_out_than_its_ceiling():
    state = M.fresh()
    for rank in (0, 5, 20, 100):
        state["rank"] = rank
        for key, spec in M.POOL.items():
            assert M.target(state, key) <= spec.ceiling, (key, rank)


def test_a_goal_is_held_near_your_best():
    state = M.fresh()
    state["rank"] = 30
    bests = {"best_distance_m": 400, "best_combo": 30, "best_perfect_run": 1}
    assert M.target(state, "distance", bests) <= 440
    assert M.target(state, "combo", bests) <= 33
    assert M.target(state, "perfect", bests) <= 2
    assert M.target(state, "distance", bests) >= M.POOL["distance"].base     # never below the first ask


def test_goals_climb_with_rank():
    state = M.fresh()
    asks = []
    for rank in (0, 3, 6):
        state["rank"] = rank
        asks.append(M.target(state, "coins"))
    assert asks == sorted(asks) and asks[0] < asks[-1]


def test_an_unfinished_goal_rotates_out_after_a_few_runs():
    state = M.fresh()
    stuck = state["set"][1]["key"]
    category = M.POOL[stuck].category
    for _ in range(M.ROTATE_RUNS - 1):
        M.bank(state, {}, owned=EVERYTHING)
    assert state["set"][1]["key"] == stuck and M.runs_left(state["set"][1]) == 1
    M.bank(state, {}, owned=EVERYTHING)
    swapped = state["set"][1]["key"]
    assert swapped != stuck and M.POOL[swapped].category == category


def test_a_finished_goal_waits_for_the_rest_of_its_set():
    state = M.fresh()
    key = _keys(state)[0]
    M.check(state, {M.POOL[key].stat: 10 ** 6})
    for _ in range(M.ROTATE_RUNS + 1):
        M.bank(state, {}, owned=EVERYTHING)
    assert state["set"][0]["key"] == key and state["set"][0]["done"]


def test_running_totals_carry_over_from_run_to_run():
    state = M.fresh()
    state["set"][0] = {"key": "total", "progress": 0, "runs": 0, "done": False}
    goal = M.target(state, "total")
    M.bank(state, {"distance": goal - 10})
    assert M.progress(state, state["set"][0], {"distance": 5}) == goal - 5
    done, _ = M.check(state, {"distance": 10})
    assert done


# ---- the save ---------------------------------------------------------------------------------

def test_a_save_from_the_old_levels_keeps_what_it_earned_as_rank():
    old = {"level": 14, "xp": 700, "completed": 40, "tiers": {"coins": 5},
           "active": [{"key": "combo", "progress": 0}]}
    state = M.clean(old)
    assert state["rank"] == 40 // 3 and len(state["set"]) == 3


def test_a_broken_save_is_cleaned():
    state = M.clean({"rank": -3, "set": [{"key": "fly"}, {"key": "coins", "progress": "x"}]})
    assert state["rank"] == 0 and len(state["set"]) == 3
    assert sorted(M.POOL[k].category for k in _keys(state)) == sorted(M.CATEGORIES)


def test_picking_a_mission_never_touches_the_world():
    random.seed(4)
    expected = random.random()
    random.seed(4)
    state = M.fresh()
    for _ in range(10):
        M.check(state, {k: 10 ** 6 for k in M.STATS}, owned=EVERYTHING)
        M.bank(state, {}, owned=EVERYTHING)
    assert random.random() == expected


def test_what_is_shown_is_what_is_checked():
    state = M.fresh()
    for key in M.POOL:
        n = M.target(state, key)
        if n == 1 and key == "daily":
            continue                                       # "Finish a Daily Run"
        assert f"{n:,}" in M.text(state, key), key


def test_one_is_singular():
    state = M.fresh()
    state["set"][2] = {"key": "daily", "progress": 0, "runs": 0, "done": False}
    assert M.text(state, "daily") == "Finish a Daily Run"


# ---- in the game ---------------------------------------------------------------------------

@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    return shell


def test_a_mission_finished_mid_run_pays_at_once_and_is_saved(g):
    bank = g.total_coins
    key = g.missions["set"][0]["key"]                     # the run goal: distance
    goal = M.target(g.missions, key)
    for _ in range(16):
        g.player.world_x = game.SPAWN_X + goal * game.PX_PER_M + 50
        g.player.health = g.player.max_health
        g.update(1 / 60)
    assert g.total_coins == bank + M.mission_coins(0)
    assert g._mission_news and "MISSION COMPLETE" in g._mission_news[0][0]
    text = g._mission_news[0][0]
    kind, words, coins = g.mission_badge(text)                 # the badge says what the line said
    assert kind == 'mission' and words and words in text and coins == M.mission_coins(0)
    g.draw()
    g._game_over()
    saved = json.loads(Path(game.SAVE_FILE).read_text())["missions"]
    assert saved["set"][0]["done"]
    assert game.Game().missions["set"][0]["done"]


def test_the_run_counts_pads_vents_powerups_and_smashes(g):
    g.sim.pads_taken, g.sim.vent_frames, g.sim.powerups_taken, g.sim.bulkheads_broken = 2, 125, 3, 1
    g.update(1 / 60)
    r = g.run_stats
    assert (r["pads"], r["vent_s"], r["powerups"], r["smashes"]) == (2, 2, 3, 1)


def test_getting_past_an_ambush_uncaught_counts(g):
    g.sim.game_time = 30
    g.update(1 / 60)
    g.sim._ambush()
    g._ambush_watch = (g.enemy.contact_count, g.game_time)
    g.enemy.world_x = g.player.world_x - 200            # it is behind now: passed
    g.player.invincible = 99
    g.update(1 / 60)
    assert g.run_stats["ambush_clean"] == 1


def test_the_panels_draw(g):
    g.open_modes()
    g.draw()
    g.start_game()
    g._run_completed = ["a", "b", "c", "d"]
    g._game_over()
    g.draw()


def test_a_mission_s_badge_docks_as_a_medal_in_the_corner_and_a_new_run_starts_with_none(g):
    key = g.missions["set"][0]["key"]
    goal = M.target(g.missions, key)
    for _ in range(16):
        g.player.world_x = game.SPAWN_X + goal * game.PX_PER_M + 50
        g.player.health = g.player.max_health
        g.update(1 / 60)
    g.draw()
    assert g.mission_medals() == []                             # still flying
    g.game_time += g.MISSION_NEWS_S + 0.1
    g.draw()
    assert g.mission_medals() == ['mission']                    # docked, for the rest of the run
    g.start_game()
    assert g.mission_medals() == []

