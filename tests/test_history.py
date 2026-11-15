"""The run history: one line per finished run, and never in the way of a run."""

import pytest

from phantom.headless import game
from phantom.seeding import set_seed
from phantom_chase import history

# ---- the file ---------------------------------------------------------------

def test_a_run_round_trips(tmp_path):
    path = str(tmp_path / "runs.jsonl")
    assert history.append({"distance_m": 100, "cause": "phantom"}, path)
    assert history.append({"distance_m": 250, "cause": "pit"}, path)
    rows = history.read(path)
    assert [r["distance_m"] for r in rows] == [100, 250]        # oldest first


def test_reading_a_missing_file_is_empty_not_an_error(tmp_path):
    assert history.read(str(tmp_path / "nothing.jsonl")) == []


def test_a_torn_last_line_costs_one_run_not_the_file(tmp_path):
    path = tmp_path / "runs.jsonl"
    path.write_text('{"distance_m": 1}\n{"distance_m": 2}\n{"distance_m": 3', encoding="utf-8")
    assert [r["distance_m"] for r in history.read(str(path))] == [1, 2]


def test_an_unwritable_history_reports_failure_rather_than_raising(tmp_path):
    # a directory where the file should be: opening it for append always fails
    blocked = tmp_path / "runs.jsonl"
    blocked.mkdir()
    assert history.append({"distance_m": 1}, str(blocked)) is False


def test_a_record_that_cannot_be_json_is_refused_not_raised(tmp_path):
    # default=str catches most things; a key that is not a string is the hard case
    assert history.append({(1, 2): "tuple key"}, str(tmp_path / "runs.jsonl")) is False


def test_the_file_is_trimmed_rather_than_growing_without_end(tmp_path):
    path = str(tmp_path / "runs.jsonl")
    for i in range(400):
        history.append({"distance_m": i, "pad": "x" * 200}, path)
    history._trim(path, max_bytes=4_000)
    rows = history.read(path)
    assert 0 < len(rows) < 400
    assert rows[-1]["distance_m"] == 399          # the newest run survives a trim


# ---- the summary ------------------------------------------------------------

def test_summarise_counts_what_ends_runs():
    rows = [{"distance_m": 100, "seconds": 10, "cause": "phantom", "mode": "rookie",
             "perfect": 0, "hits_total": 6, "district": 1},
            {"distance_m": 300, "seconds": 30, "cause": "phantom", "mode": "hunter",
             "perfect": 4, "hits_total": 6, "district": 2},
            {"distance_m": 200, "seconds": 20, "cause": "pit", "mode": "rookie",
             "perfect": 2, "hits_total": 6, "district": 3}]
    s = history.summarise(rows)
    assert s["runs"] == 3
    assert s["distance_m"]["median"] == 200
    assert s["distance_m"]["best"] == 300
    assert s["causes"] == {"phantom": 2, "pit": 1}
    assert s["perfect_per_run"] == 2.0
    assert s["deepest_district"] == 3


def test_summarise_survives_having_nothing_to_summarise():
    assert history.summarise([])["runs"] == 0


# ---- what the game writes ---------------------------------------------------

@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    set_seed(7)
    g = game.Game()
    g.owned_abilities.update({"shoot": 2, "dash": 2, "double_jump": 1})
    g.start_game()
    g.state = game.STATE_PLAYING
    return g


def _kill(g):
    """End the run the way the game does, through the real death path."""
    g.player.health = 1
    g.player.invincible = 0
    g.player.last_hurt_by = None
    g.enemy.world_x = g.player.world_x
    g.enemy.y = g.player.y
    g.enemy.stunned = 0
    g.enemy.attack_cooldown = 0
    for _ in range(600):
        g.advance(1 / 60)
        if g.state in (game.STATE_GAME_OVER, game.STATE_CONTINUE):
            break
    while g.state == game.STATE_CONTINUE:
        g._continue_decline()
        for _ in range(300):
            g.advance(1 / 60)
            if g.state == game.STATE_GAME_OVER:
                break


def test_a_finished_run_is_written_with_the_fields_a_reader_needs(shell, tmp_path):
    _kill(shell)
    rows = history.read(str(tmp_path / history.FILE))
    assert len(rows) == 1
    r = rows[0]
    for key in ("v", "at", "mode", "seconds", "distance_m", "score", "cause", "cause_text",
                "district", "coins", "perfect", "hits", "hits_total", "pips_max",
                "moves_at_start", "abilities", "rank"):
        assert key in r, key
    assert r["mode"] in game.MODES
    assert r["distance_m"] >= 0
    assert r["hits_total"] == sum(r["hits"].values())


def test_a_run_records_the_level_it_was_played_on(shell, tmp_path):
    """Its score is that level's share of the run, so a past score is read with its level."""
    shell.settings['difficulty'] = 'hard'
    shell.start_game(ranked=False)
    shell.state = game.STATE_PLAYING
    _kill(shell)
    assert history.read(str(tmp_path / history.FILE))[0]["level"] == "hard"


def test_each_hit_is_attributed_to_what_caused_it(shell, tmp_path):
    p = shell.player
    for cause in ("spikes", "bomb", "spikes"):
        p.invincible = 0
        p.last_hurt_by = cause
        p.health -= 1
        shell._run_hits[cause] = shell._run_hits.get(cause, 0) + 1
    assert shell._run_hits == {"spikes": 2, "bomb": 1}


def test_the_run_history_does_not_end_a_run_when_it_cannot_be_written(shell, tmp_path, monkeypatch):
    monkeypatch.setattr(history, "append", lambda *a, **k: False)
    _kill(shell)                                    # must not raise
    assert shell.state == game.STATE_GAME_OVER


def test_a_second_run_appends_rather_than_replacing(shell, tmp_path):
    _kill(shell)
    shell.start_game()
    shell.state = game.STATE_PLAYING
    _kill(shell)
    assert len(history.read(str(tmp_path / history.FILE))) == 2


def test_the_reader_tool_reads_the_history_the_game_writes(tmp_path, monkeypatch, capsys):
    """It read phantom_chase_runs.jsonl beside the code, where nothing has been written since the
    game moved its files to the data folder: the README's command always said no runs."""
    import importlib
    import sys
    from pathlib import Path
    from phantom_chase import paths
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    monkeypatch.setenv(paths.ENV, str(tmp_path))
    paths.reset()
    try:
        history.append({"distance_m": 250, "seconds": 30, "cause": "pit", "mode": "rookie"},
                       paths.resolve(history.FILE))
        run_history = importlib.import_module("run_history")
        run_history._main([])
    finally:
        paths.reset()
    assert "1 runs" in capsys.readouterr().out


def test_the_reader_tool_still_reads_runs_played_in_adaptive(tmp_path, monkeypatch, capsys):
    """Adaptive left the game in 1.9.0; the runs played in it are still the player's history."""
    import importlib
    import sys
    from pathlib import Path
    from phantom_chase import paths
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    monkeypatch.setenv(paths.ENV, str(tmp_path))
    paths.reset()
    try:
        for mode in ("rookie", "adaptive", "adaptive"):
            history.append({"distance_m": 250, "seconds": 30, "cause": "pit", "mode": mode},
                           paths.resolve(history.FILE))
        run_history = importlib.import_module("run_history")
        run_history._main([])
        everything = capsys.readouterr().out
        run_history._main(["--mode", "adaptive"])
        adaptive = capsys.readouterr().out
    finally:
        paths.reset()
    assert "3 runs" in everything and "adaptive" in everything
    assert "2 runs" in adaptive
