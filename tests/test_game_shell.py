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
    assert set(events) == {"died", "district", "district_reward", "perfect", "setpiece", "adrenaline", "caught",
                           "trap", "jammed", "trap_payout", "combo", "super", "strike", "crossfire", "phase", "shield", "blaster", "blaster_stack",
                           "resisted", "returning"}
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
