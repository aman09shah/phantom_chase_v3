"""Regression cover for the SimCore extraction.

Pulling the world out of ``Game`` left ~180 references to ``self.player`` and
friends in the UI and rendering code, now served by proxy properties.  These
tests check the shell still sees exactly what it saw before.
"""

import pytest

from phantom.headless import game


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    """A real Game, with the save file redirected away from the user's own."""
    save = tmp_path_factory.mktemp("save") / "test_save.json"
    original = game.SAVE_FILE
    game.SAVE_FILE = str(save)
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


def test_game_constructs_and_owns_a_simcore(shell):
    assert isinstance(shell.sim, game.SimCore)
    assert shell.state == game.STATE_BOOT_SCREEN


def test_proxies_read_through_to_the_sim(shell):
    shell.reset_game()
    shell._init_world()
    assert shell.player is shell.sim.player
    assert shell.world is shell.sim.world
    assert shell.enemy is shell.sim.enemy
    assert shell.cyber_gun is shell.sim.cyber_gun
    assert shell.heli_bomber is shell.sim.heli_bomber
    assert shell.world_ready is True


def test_proxies_write_through_to_the_sim(shell):
    shell.reset_game()
    shell._init_world()
    shell.score = 1234
    assert shell.sim.score == 1234
    shell.score += 500
    assert shell.sim.score == 1734


def test_sim_and_shell_share_one_owned_abilities_dict(shell):
    """Shop purchases mutate the dict in place; the sim must see them."""
    shell.owned_abilities["dash"] = True
    try:
        assert shell.sim.owned_abilities is shell.owned_abilities
        shell.reset_game()
        shell._init_world()
        assert shell.player.can_dash is True
    finally:
        shell.owned_abilities.pop("dash", None)


def test_update_advances_the_world_while_playing(shell):
    shell.reset_game()
    shell._init_world()
    shell.state = game.STATE_PLAYING
    start = shell.sim.frame
    for _ in range(120):
        shell.update(1 / 60)
    assert shell.sim.frame == start + 120
    assert shell.player.distance > 0


def test_update_does_nothing_outside_play(shell):
    shell.reset_game()
    shell._init_world()
    shell.state = game.STATE_PAUSED
    frozen = shell.sim.frame
    shell.update(1 / 60)
    assert shell.sim.frame == frozen


def test_sim_step_never_touches_game_state(shell):
    """Death is reported as an event; only the shell may change state."""
    shell.reset_game()
    shell._init_world()
    shell.state = game.STATE_PLAYING
    shell.player.health = 1
    events = shell.sim.step(1 / 60, game.pygame.key.get_pressed())
    assert set(events) == {"unlocked", "died", "district", "perfect", "setpiece"}
    assert shell.state == game.STATE_PLAYING


@pytest.mark.parametrize("state_name", [
    "STATE_MENU", "STATE_PLAYING", "STATE_PAUSED", "STATE_GAME_OVER",
    "STATE_SHOP", "STATE_GUIDE", "STATE_COUNTDOWN",
])
def test_rendering_still_works_after_the_extraction(shell, state_name):
    """The draw path reads the world through the proxies — exercise it for real.

    Runs against SDL's dummy video driver, so this is a genuine render into a
    real surface, just one nobody looks at.
    """
    shell.reset_game()
    shell._init_world()
    shell.state = getattr(game, state_name)
    shell._countdown_start = game.time.time()
    for _ in range(3):
        shell.update(1 / 60)
        shell.draw()


# ---- telemetry recording (roadmap 4.1) ----------------------------------------
# A human session has to land in exactly the format the scripted archetypes
# write, or the player model could never be checked against real play.

def _play(shell, frames):
    for _ in range(frames):
        shell.update(1 / 60)


def _start_life(shell):
    shell.reset_game()
    shell._init_world()
    shell.state = game.STATE_PLAYING


def test_recording_saves_one_session_per_life(shell, tmp_path):
    from phantom.players.dataset import load_index
    from phantom.players.telemetry import load_session

    shell.enable_recording(tmp_path, "tester one")
    try:
        _start_life(shell)
        _play(shell, 90)
        # a real contact death, through the real death path
        shell.player.health = 1
        shell.player.invincible = 0
        shell.enemy.world_x = shell.player.world_x
        shell.enemy.y = shell.player.y
        shell.enemy.stunned = 0
        shell.enemy.attack_cooldown = 0
        _play(shell, 5)
    finally:
        shell._recording = None

    assert shell.state in (game.STATE_CONTINUE, game.STATE_GAME_OVER)
    index = load_index(tmp_path)
    assert len(index) == 1
    row = index[0]
    assert row["player_id"] == "tester_one"
    assert row["family"] == "human"
    assert row["died"] is True
    session = load_session(tmp_path / row["path"])
    assert len(session.features) == row["frames"]
    assert 90 < row["frames"] <= 95


def test_a_restart_ends_the_session_and_the_next_life_starts_another(shell, tmp_path):
    from phantom.players.dataset import load_index

    shell.enable_recording(tmp_path, "tester")
    try:
        for _ in range(2):
            _start_life(shell)
            _play(shell, 30)
        shell.stop_recording("quit")
    finally:
        shell._recording = None

    index = load_index(tmp_path)
    assert [row["frames"] for row in index] == [30, 30]
    assert len({row["session_id"] for row in index}) == 2
    assert all(row["died"] is False for row in index)


def test_nothing_is_recorded_unless_asked(shell):
    shell._recording = None
    _start_life(shell)
    _play(shell, 10)
    assert shell._live_recorder() is None
