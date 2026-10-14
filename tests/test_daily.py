"""The Daily Run: one level a day, the same however it is played, on ranked rules."""

import json
from pathlib import Path

import pytest

from phantom.headless import game
from phantom.nulls import Keys
from phantom.runner import make_sim

pg = game.pygame


def _level(seed, keys_for, frames=60 * 40):
    """Every chunk a seeded world generates while someone plays it, as generated."""
    sim = make_sim(dict(game.DAILY_LOADOUT))
    sim.world_seed = seed
    sim.reset()
    log = {}
    original = sim.world._generate_chunk

    def capture(chunk_id):
        before_p, before_o = len(sim.world.platforms), len(sim.world.obstacles)
        original(chunk_id)
        log[chunk_id] = ([(p.x, p.y, p.width) for p in sim.world.platforms[before_p:]],
                         [(o.x, o.y, o.otype) for o in sim.world.obstacles[before_o:]])

    sim.world._generate_chunk = capture
    for step in range(frames):
        sim.player.invincible, sim.player.health = 99, sim.player.max_health
        sim.step(1 / 60, keys_for(step))
    return log


def test_everyone_gets_the_same_level_however_they_play():
    seed = game.daily_seed("2026-09-20")
    sprinter = _level(seed, lambda s: Keys({pg.K_RIGHT} | ({pg.K_SPACE} if s % 40 < 10 else set())
                                           | ({pg.K_f} if s % 90 == 0 else set())), frames=60 * 70)
    stroller = _level(seed, lambda s: Keys(({pg.K_RIGHT} if s % 3 else set()) | ({pg.K_LSHIFT} if s % 150 == 0 else set())
                                           | ({pg.K_SPACE} if s % 70 < 12 else set())), frames=60 * 70)
    shared = sorted(set(sprinter) & set(stroller))
    assert len(shared) > 20
    assert all(sprinter[c] == stroller[c] for c in shared)
    assert any(o for c in shared for o in sprinter[c][1])       # hazards and all


def test_each_day_has_its_own_level():
    assert game.daily_seed("2026-09-20") == game.daily_seed("2026-09-20")
    assert game.daily_seed("2026-09-20") != game.daily_seed("2026-09-21")


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.owned_abilities.update({"armor_level": 3, "score_mult": 1, "revival_potion": 2, "dash": 3})
    shell.set_mode("hunter")
    return shell


def test_ranked_rules_same_moves_for_everyone_and_no_upgrades(g):
    g.start_daily()
    p = g.player
    assert p.max_health == game.PLAYER_PIPS                     # no armor
    assert p.can_dash and p.can_shoot and p.can_double_jump and not p.aero_dash
    assert isinstance(g.enemy.controller, game.ScriptedChaser)  # not the Hunter
    assert game.score_breakdown(p, g.sim.owned_abilities)["multiplier"] == 1
    assert g.revives == 0                                       # one life


def test_one_life_and_no_revive_is_earned(g):
    g.start_daily()
    g.player.world_x = game.SPAWN_X + game.REVIVE_EARN_M * game.PX_PER_M
    g.update(1 / 60)
    assert g.revives == 0
    assert not g._banner_wanted('revive')                       # and no banner saying otherwise
    g.player.health = 0
    g.update(1 / 60)
    assert g.state == game.STATE_GAME_OVER


def test_play_again_stays_daily_and_play_goes_back_to_normal(g):
    g.start_daily()
    g.start_game()
    assert g.ranked and g.sim.world_seed == game.daily_seed()
    g.play_mode("hunter")
    assert not g.ranked and g.sim.world_seed is None
    assert g.player.max_health == game.PLAYER_PIPS + 3          # the armor is back
    assert not isinstance(g.enemy.controller, game.ScriptedChaser)


def _finish(g, metres):
    g.start_daily()
    g.player.world_x = game.SPAWN_X + metres * game.PX_PER_M
    g.player.health = 0
    g.update(1 / 60)
    assert g.state == game.STATE_GAME_OVER


def test_todays_record_keeps_the_best_and_counts_attempts(g):
    _finish(g, 300)
    _finish(g, 120)
    d = g.daily_today()
    assert d["attempts"] == 2 and d["best_m"] >= 300 and d["streak"] == 1
    assert g.run_stats["daily"] == 1
    saved = json.loads(Path(game.SAVE_FILE).read_text())
    assert saved["daily"]["attempts"] == 2 and list(saved["daily_history"]) == [game.daily_date()]
    g.draw()


def test_a_kept_streak_pays_once_a_day_and_climbs_to_a_cap(g, monkeypatch):
    """The streak was counted and shown and paid nothing at all."""
    day = "2026-09-18"
    monkeypatch.setattr(game, "daily_date", lambda: day)
    bank = g.total_coins
    _finish(g, 50)
    assert g.total_coins == bank + game.DAILY_STREAK_COINS      # day one
    bank = g.total_coins
    _finish(g, 60)
    assert g.total_coins == bank                               # a second run today pays nothing
    g.draw()


def test_the_streak_payout_stops_climbing_after_the_cap(g, monkeypatch):
    import datetime
    start = datetime.date.fromisoformat("2026-09-18")
    paid = []
    for i in range(game.DAILY_STREAK_CAP_DAYS + 2):
        day = (start + datetime.timedelta(days=i)).isoformat()
        monkeypatch.setattr(game, "daily_date", lambda day=day: day)
        bank = g.total_coins
        _finish(g, 50)
        paid.append(g.total_coins - bank)
    cap = game.DAILY_STREAK_COINS * game.DAILY_STREAK_CAP_DAYS
    assert paid[0] == game.DAILY_STREAK_COINS and paid == sorted(paid)
    assert paid[-1] == paid[-2] == cap


def test_a_streak_grows_day_after_day_and_resets_after_a_gap(g, monkeypatch):
    import datetime
    days = iter(["2026-09-18", "2026-09-19", "2026-09-21"])
    for streak in (1, 2, 1):
        day = next(days)
        monkeypatch.setattr(game, "daily_date", lambda day=day: day)
        _finish(g, 50)
        assert g.daily_today()["streak"] == streak
    assert datetime.date.fromisoformat(g.daily["date"])


def test_the_opening_card_draws(g):
    g.start_daily()
    g.draw()
