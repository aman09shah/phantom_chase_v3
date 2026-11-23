"""The stats screen: charts read off the run history, not a column of numbers."""

import pytest

from phantom.headless import game
from phantom_chase import history, stats_view

pg = game.pygame


def _run(distance, mode="rookie", cause="phantom"):
    return {"distance_m": distance, "mode": mode, "cause": cause, "seconds": distance / 7}


# ---- what the charts are read from -------------------------------------------

def test_the_bars_are_the_latest_runs_oldest_first_with_the_best_marked():
    rows = [_run(d) for d in range(1, 41)]
    runs = stats_view.recent_runs(rows, limit=30)
    assert [r.distance for r in runs] == list(range(11, 41))
    assert [r.best for r in runs].count(True) == 1 and runs[-1].best


def test_a_run_with_no_distance_is_not_a_bar():
    assert stats_view.recent_runs([{"mode": "rookie"}, _run(5)]) [0].distance == 5


def test_what_ends_runs_is_counted_and_shared_out_largest_first():
    rows = [_run(1, cause="pit")] * 3 + [_run(1, cause="phantom")] * 6 + [_run(1, cause=None)]
    causes = stats_view.run_endings(rows)
    assert [c.key for c in causes] == ["phantom", "pit", "other"]
    assert [c.count for c in causes] == [6, 3, 1]
    assert sum(c.share for c in causes) == pytest.approx(1.0)


def test_every_way_a_run_ends_has_a_name_and_a_colour_of_its_own():
    keys = list(game.Game.DEATH_CAUSES) + ["other"]
    assert all(k in stats_view.CAUSES for k in keys)
    colours = [stats_view.CAUSES[k][1] for k in keys]
    assert len(set(colours)) == len(colours)


@pytest.mark.parametrize("top,expected", [(6560, 8000), (950, 1000), (1, 10), (2100, 2500), (0, 10)])
def test_the_axis_tops_out_at_a_round_number_above_the_best(top, expected):
    assert stats_view.nice_ceiling(top) == expected


def test_the_charts_grow_in_and_then_hold():
    assert stats_view.intro(0.0) == 0.0
    assert 0.0 < stats_view.intro(stats_view.INTRO_S / 2) < 1.0
    assert stats_view.intro(stats_view.INTRO_S) == 1.0 and stats_view.intro(99) == 1.0


# ---- the screen ----------------------------------------------------------------

@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    monkeypatch.setattr(game, "RUNS_FILE", str(tmp_path / "runs.jsonl"))
    return game.Game()


def _colour_in(rect, colour, tolerance=40):
    for x in range(rect.left, rect.right, 2):
        for y in range(rect.top, rect.bottom, 2):
            if all(abs(a - b) <= tolerance for a, b in zip(game.screen.get_at((x, y))[:3], colour)):
                return True
    return False


def test_the_screen_draws_a_bar_in_each_runs_mode_colour(shell):
    for d, mode in ((400, "rookie"), (900, "hunter")):
        history.append(_run(d, mode), game.RUNS_FILE)
    shell.open_stats()
    shell._stats_opened_ms -= 10_000                 # past the intro
    shell.draw()
    chart = stats_view.CHART_RECT
    for mode in ("hunter",):
        assert _colour_in(chart, game.MODE_INFO[mode][1]), mode


def test_adaptive_runs_in_history_still_list(shell, monkeypatch):
    """Adaptive left the game in 1.9.0, and the runs played in it stay in the history:
    each is a bar in Adaptive's own colour, named on the chart's key, and counted."""
    for d, mode in ((400, "rookie"), (650, "adaptive"), (700, "adaptive")):
        history.append(_run(d, mode), game.RUNS_FILE)
    said = []
    real = stats_view._label
    monkeypatch.setattr(stats_view, "_label", lambda px: _Said(real(px), said))
    shell.open_stats()
    shell._stats_opened_ms -= 10_000                 # past the intro
    shell.draw()
    runs = stats_view.recent_runs(shell._stats_rows)
    assert [r.mode for r in runs].count("adaptive") == 2
    assert sum(c.count for c in stats_view.run_endings(shell._stats_rows)) == 3
    assert "ADAPTIVE" in said
    assert _colour_in(stats_view.CHART_RECT, game.RETIRED_MODE_COLOURS["adaptive"])


class _Said:
    """A font that remembers what it was asked to write."""

    def __init__(self, font, said):
        self.font, self.said = font, said

    def render(self, text, *args):
        self.said.append(text)
        return self.font.render(text, *args)

    def __getattr__(self, name):
        return getattr(self.font, name)


def test_a_new_player_is_told_what_will_fill_the_charts(shell, monkeypatch):
    said = []
    real = stats_view.text_surface
    monkeypatch.setattr(stats_view, "text_surface", lambda t, *a, **k: said.append(t) or real(t, *a, **k))
    shell.open_stats()
    shell.draw()
    assert any("Finish a run" in t for t in said)


def test_the_history_is_read_once_when_the_screen_opens_not_every_frame(shell, monkeypatch):
    reads = []
    monkeypatch.setattr(game.history, "read", lambda path: reads.append(path) or [_run(300)])
    shell.open_stats()
    for _ in range(5):
        shell.draw()
    assert len(reads) == 1


def test_every_cause_on_the_legend_clears_its_share():
    """'Caught by the Phantom' ran into its 33% once the panel was narrowed to the menus' margins."""
    rect = stats_view.ENDINGS_RECT
    name_x = stats_view.legend_x(rect)
    widest_share = stats_view.text_surface("100%", 20, (255, 255, 255)).get_width()
    for name, _ in stats_view.CAUSES.values():
        width = stats_view.text_surface(name, 19, (255, 255, 255)).get_width()
        assert name_x + width + 12 <= rect.right - 18 - widest_share, name
