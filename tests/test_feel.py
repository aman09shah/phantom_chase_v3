"""Feel: the world holds for a beat when something lands, and a death is a moment, not a cut."""

import pytest

from phantom.headless import game

pg = game.pygame
STEP = game.Game.STEP


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.sim.game_time = 20.0
    shell.update(STEP)
    return shell


def _frames(g, n):
    for _ in range(n):
        g.advance(STEP)


def test_a_hit_holds_the_world_still_for_a_beat(g):
    g.player.invincible = 0
    g.player.health -= 1                     # as if hit this frame
    g._hitstop = game.HITSTOP_HURT
    t = g.game_time
    _frames(g, game.HITSTOP_HURT)
    assert g.game_time == t                  # held
    _frames(g, 1)
    assert g.game_time > t                   # and moving again


def test_hits_stuns_and_perfect_dashes_each_set_one(g):
    before = g.player.health
    g.player.invincible = 0
    g.enemy.world_x, g.enemy.y, g.enemy.stunned, g.enemy.attack_cooldown = g.player.world_x, g.player.y, 0, 0
    g.update(STEP)
    assert g.player.health < before and g._hitstop == game.HITSTOP_HURT
    g._hitstop = 0
    g.enemy.stunned = 0
    shot = game.Fireball(g.enemy.world_x, g.enemy.y - g.enemy.height // 2, 1, True)
    g.player.fireballs.append(shot)
    g.update(STEP)
    assert g._hitstop == game.HITSTOP_STUN


def test_a_death_is_a_moment_before_the_card(g):
    g.player.health = 0
    g.update(STEP)
    assert g.state == game.STATE_GAME_OVER and g._dying == game.DEATH_MOMENT_FRAMES
    assert g._death_word
    g.draw()
    assert not hasattr(g, "_gameover_buttons")          # the card is not up yet
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_r, mod=0, unicode="r", scancode=0))
    assert g.state == game.STATE_GAME_OVER               # no accidental retry
    _frames(g, game.DEATH_MOMENT_FRAMES)
    g.draw()
    assert g._gameover_buttons
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_r, mod=0, unicode="r", scancode=0))
    assert g.state == game.STATE_PLAYING


def test_the_continue_countdown_waits_for_the_moment(g):
    g.revives = 1
    g.player.health = 0
    g.update(STEP)
    assert g.state == game.STATE_CONTINUE
    timer = g.continue_timer
    _frames(g, game.DEATH_MOMENT_FRAMES)
    assert g.continue_timer == timer
    _frames(g, 30)
    assert g.continue_timer < timer


@pytest.mark.parametrize("cause, word", [("phantom", "CAUGHT"), ("pit", "FELL"), ("spikes", "SPIKED"),
                                         (None, "DOWN")])
def test_the_word_says_how(g, cause, word):
    g.player.last_hurt_by = cause
    g.player.health = 0
    g.update(STEP)
    assert g._death_word == word
