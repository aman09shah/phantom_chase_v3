"""GAME OVER breaks the screen (screen_break.py) and the card builds itself behind the pieces.  A
press skips straight to the settled card and still does what it does there, and the break belongs
to the real game over: not to CONTINUE?, and fresh at every game over."""

import pytest

from phantom.headless import game

pg = game.pygame
TURNS = 14          # the most a card has: title, banner, seven score rows, cause, goals, Hunter, missions, buttons


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    clock = [0]
    monkeypatch.setattr(game.pygame.time, "get_ticks", lambda: clock[0])
    shell = game.Game()
    shell.clock = clock
    shell.start_game()
    shell.state = game.STATE_PLAYING
    return shell


def _die(g, revives=0):
    g.revives = revives
    g.player.invincible = 0
    g.player.health = 0
    g.update(game.Game.STEP)
    g._dying = 0


def _drawn_at(g, ms):
    g.clock[0] = ms
    g.draw()


def _key(g, key):
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0, unicode="", scancode=0))


def test_the_screen_breaks_then_the_card_is_built_within_a_second(g):
    _die(g)
    _drawn_at(g, 1_000)
    _drawn_at(g, 1_300)
    assert g._go_break is not None and g.gameover_age() == pytest.approx(0.3)
    assert g._card_in(0) == 0.0 or g._card_in(0) < 1                  # the title still on its way
    _drawn_at(g, 1_000 + int(g.GAMEOVER_BUILT_S * 1000))
    assert g._go_break is None or g._go_break.done(g.gameover_age())
    assert all(g._card_in(k) == 1.0 for k in range(TURNS))               # every row of the card is in
    assert g.GAMEOVER_BUILT_S <= 1.0


def test_a_press_mid_break_settles_the_card_and_still_does_its_job(g):
    _die(g)
    _drawn_at(g, 1_000)
    _drawn_at(g, 1_200)
    _key(g, pg.K_RIGHT)                         # along the card's buttons
    assert g.gameover_age() is None and g._go_break is None
    assert all(g._card_in(k) == 1.0 for k in range(TURNS)) and g.coin_pour()["done"]
    assert g._gameover_focus == "menu"
    g.start_game()
    g.state = game.STATE_PLAYING
    _die(g)
    _drawn_at(g, 5_000)
    _drawn_at(g, 5_150)
    assert g._go_break is not None
    _key(g, pg.K_SPACE)                         # the jump key retries at once, mid-break
    assert g.state == game.STATE_PLAYING


def test_continue_is_not_broken_and_the_game_over_after_it_is(g):
    _die(g, revives=1)
    assert g.state == game.STATE_CONTINUE
    for ms in (1_000, 1_400, 2_000):
        _drawn_at(g, ms)
    assert getattr(g, "_go_at", None) is None and getattr(g, "_go_break", None) is None
    g._continue_decline()
    _drawn_at(g, 3_000)
    _drawn_at(g, 3_200)
    assert g._go_break is not None and g.gameover_age() == pytest.approx(0.2)


def test_every_game_over_breaks_afresh(g):
    _die(g)
    _drawn_at(g, 1_000)
    _key(g, pg.K_LEFT)                          # settled by a press...
    assert g.gameover_age() is None
    g.start_game()
    g.state = game.STATE_PLAYING
    _die(g)
    _drawn_at(g, 9_000)
    _drawn_at(g, 9_100)
    assert g._go_break is not None and g.gameover_age() == pytest.approx(0.1)   # ...and the next breaks again
