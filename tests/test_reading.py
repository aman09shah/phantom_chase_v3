"""The result card after a Hunter run: what it read, in plain words, and only what is true."""

import pytest

from phantom.headless import game
from phantom_chase.reading import PlayReading

NOTHING = (False, False, False)
JUMP = (True, False, False)
DASH = (False, True, False)
SHOT = (False, False, True)


def play(events, seconds=30.0, fps=60):
    """Feed a run: *events* maps a time in seconds to (what happened, gap px, caught)."""
    r = PlayReading()
    for frame in range(int(seconds * fps)):
        t = frame / fps
        what, gap, caught = events.get(round(t, 2), (NOTHING, 400.0, False))
        r.frame(t, what, gap, caught, has_dash=True)
    return r


def test_it_reads_a_jump_rhythm_and_a_double_jump_counts_once():
    events = {}
    for k in range(10):
        events[round(2.0 + 1.5 * k, 2)] = (JUMP, 400.0, False)
        events[round(2.2 + 1.5 * k, 2)] = (JUMP, 400.0, False)    # the double jump
    assert "You jump about every 1.5 s." in play(events).lines()


def test_it_says_when_someone_hardly_jumps():
    assert "You hardly jump: 1 in 30 s." in play({5.0: (JUMP, 400.0, False)}).lines()


def test_dashing_when_it_closes_in():
    events = {round(3.0 + 3 * k, 2): (DASH, 120.0 if k < 4 else 500.0, False) for k in range(5)}
    assert "You dash when it closes in: 4 of 5 dashes." in play(events).lines()


def test_dashing_early():
    events = {round(3.0 + 3 * k, 2): (DASH, 600.0, False) for k in range(4)}
    assert "You dash early, before it gets close: 4 of 4." in play(events).lines()


def test_catches_after_jumps_are_claimed_only_above_chance():
    rare = {10.0: (JUMP, 400.0, False), 10.3: (NOTHING, 50.0, True),
            20.0: (JUMP, 400.0, False), 20.2: (NOTHING, 50.0, True)}
    assert "It caught you 2 of 2 times just after a jump." in play(rare).lines()

    # Jumping every half second: every moment is "just after a jump", so it proves nothing
    constant = {round(0.5 * k, 2): (JUMP, 400.0, False) for k in range(60)}
    constant[10.2] = (NOTHING, 50.0, True)
    constant[20.2] = (NOTHING, 50.0, True)
    assert not any("caught" in line for line in play(constant).lines())


def test_shooting_range_is_in_metres():
    events = {round(4.0 + 2 * k, 2): (SHOT, 200.0, False) for k in range(3)}
    assert "You shoot when it is about 4 m behind you." in play(events).lines()


def test_at_most_three_lines():
    events = {round(2.0 + 1.5 * k, 2): (JUMP, 400.0, False) for k in range(10)}
    events.update({round(2.7 + 3 * k, 2): (DASH, 100.0, False) for k in range(4)})
    events.update({round(3.4 + 3 * k, 2): (SHOT, 200.0, False) for k in range(4)})
    events.update({2.1: (NOTHING, 50.0, True), 5.1: (NOTHING, 50.0, True)})
    assert len(play(events).lines()) == 3


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    return game.Game()


def _run_until_over(g, seconds=180):
    from phantom.players.archetypes import make_player
    player, step = make_player("dasher", 7), [0]
    g.input.game_keys = lambda pressed: player(g.sim, step[0])
    for _ in range(int(seconds * 60)):
        g.update(1 / 60)
        step[0] += 1
        if g.state == game.STATE_CONTINUE:
            g._continue_decline()
        if g.state == game.STATE_GAME_OVER:
            return


def test_the_card_follows_a_hunter_run_only(g):
    g.set_mode("hunter")
    g.start_game()
    _run_until_over(g)
    assert g.state == game.STATE_GAME_OVER
    assert g._hunter_lines()                      # never an empty card
    g.draw()

    g.set_mode("rookie")
    g.start_game()
    assert g.reading.frames == 0                  # a new run reads afresh
    _run_until_over(g)
    assert g._hunter_lines() == []
    g.draw()
