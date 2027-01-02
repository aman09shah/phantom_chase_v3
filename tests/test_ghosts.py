"""Ghosts: race today's best Daily Run on the same level; a BEST post in the other modes."""

import statistics

import pytest

from phantom.headless import game
from phantom.players.archetypes import make_player


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def _daily_attempt(g, family="hopper", index=3, watch=None, limit=60 * 90):
    """A Daily Run played by a scripted player to the end; *watch* sees every frame."""
    g.start_daily()
    player, step = make_player(family, index), [0]
    g.input.game_keys = lambda pressed: player(g.sim, step[0])
    while g.state == game.STATE_PLAYING and step[0] < limit:
        g.update(1 / 60)
        step[0] += 1
        if watch:
            watch(g)
    if g.state == game.STATE_PLAYING:
        g.player.health = 0
        g.update(1 / 60)
    assert g.state == game.STATE_GAME_OVER


def test_the_best_attempt_today_becomes_the_ghost(g):
    _daily_attempt(g)
    ghost = g.daily["ghost"]
    assert ghost and len(ghost) > 100
    assert ghost[-1][0] == pytest.approx(g.player.world_x, abs=40)


def test_the_same_run_again_keeps_level_with_its_own_ghost(g):
    """The level and the start are fixed, so the same inputs run exactly beside the ghost.

    The ghost is a sample every GHOST_EVERY frames, so even a perfect repeat shows a
    gap: the live runner moves on between samples while the ghost's figure waits for
    the next one.  How big that gets is set by the fastest the runner can travel --
    the speed ramp, a speed boost and a dash on top -- so the bound is computed rather
    than guessed at.  (It left the boost out, and held only until a run dashed in one.)  The median is what says the two runs really are the same run.
    """
    _daily_attempt(g)
    gaps = []
    _daily_attempt(g, watch=lambda g: gaps.append(g.ghost_gap_m()))
    seen = [abs(x) for x in gaps if x is not None]
    top = game.BASE_SCROLL_SPEED * (1 + game.SPEED_RAMP_MAX) * game.SPEED_BOOST_MULT * game.DASH_SPEED_MULT
    resolution = top * game.GHOST_EVERY / game.PX_PER_M + 1 / game.PX_PER_M
    assert seen and max(seen) <= resolution
    assert statistics.median(seen) < 0.1


def test_a_worse_attempt_keeps_the_best_ghost(g):
    _daily_attempt(g, limit=60 * 60)
    best = list(g.daily["ghost"])
    _daily_attempt(g, limit=60 * 5)
    assert g.daily["ghost"] == best


def test_yesterdays_ghost_is_not_raced(g, monkeypatch):
    _daily_attempt(g, limit=60 * 10)
    monkeypatch.setattr(game, "daily_date", lambda: "2099-01-01")
    g.start_daily()
    assert g._ghost() is None and g.ghost_gap_m() is None


def test_a_ghost_carries_the_movement_it_was_run_with(g):
    _daily_attempt(g, limit=60 * 10)
    assert g.daily["movement"] == game.MOVEMENT_VERSION


@pytest.mark.parametrize("stored", ["missing", "older"])
def test_a_ghost_from_the_old_movement_is_not_raced(g, stored):
    """A ghost run before full speed and Holdback is not a run this runner could match."""
    _daily_attempt(g, limit=60 * 10)
    g.daily.pop("movement", None)
    if stored == "older":
        g.daily["movement"] = game.MOVEMENT_VERSION - 1
    g.start_daily()
    assert g._ghost() is None and g.ghost_gap_m() is None


def test_a_ghost_from_the_old_movement_is_replaced_by_the_next_attempt(g):
    """Even by a shorter one: the old ghost's distance was run at another speed."""
    _daily_attempt(g, limit=60 * 60)
    g.daily.pop("movement", None)
    _daily_attempt(g, limit=60 * 5)
    assert g.daily["ghost"] == g._ghost_trace
    assert g.daily["movement"] == game.MOVEMENT_VERSION
    g.start_daily()
    assert g._ghost() == g.daily["ghost"]


def test_the_ghost_and_the_gap_draw(g):
    _daily_attempt(g, limit=60 * 10)
    g.start_daily()
    for _ in range(30):
        g.update(1 / 60)
    assert g.ghost_gap_m() is not None
    g.draw()


def test_ordinary_runs_get_a_post_at_their_best(g, monkeypatch):
    g.stats["best_by_level"] = {"rookie": {"normal": 40}}
    g.start_game(ranked=False)
    drawn = []
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: drawn.append(text) or
                        game.get_font(20).render(text, True, (255, 255, 255)))
    g.camera.x = game.SPAWN_X + 40 * game.PX_PER_M - game.WIDTH // 2
    g._draw_best_post(g.camera.get_x())
    assert "BEST 40 m" in drawn
