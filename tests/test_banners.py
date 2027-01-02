"""One banner at a time in the middle of the screen, and none over a finished run."""

import pytest

from phantom.headless import game
from phantom.seeding import set_seed

pg = game.pygame


@pytest.fixture
def shell(tmp_path, monkeypatch):
    set_seed(11)
    g = game.Game()
    g.start_game()
    g.state = game.STATE_PLAYING
    for _ in range(90):                      # past the run-in and the CHASE! cue
        g.advance(game.Game.STEP)
    return g


def _everything_at_once(g):
    """Set off every banner the middle of the screen can carry, in the same frame."""
    now = g.game_time
    g._setpiece_banner = ('warn', 'split', now)
    g.enemy.announce_timer = 90
    g.enemy.ability_announce = "RAGE BURST!"
    g._district_card = (1, game.districts.of_chunk(game.districts.DISTRICT_CHUNKS), now)
    g._mission_news = [("COINS 50 DONE", game.NEON_GREEN, now),
                       ("DISTANCE 800 m DONE", game.NEON_GREEN, now)]


# ---- the slot ---------------------------------------------------------------

def test_only_one_banner_owns_the_middle_of_the_screen(shell):
    """Four at once was the record, two of them full-width over the play area."""
    _everything_at_once(shell)
    assert shell._resolve_banner() == 'setpiece'          # the most urgent wins
    assert shell.enemy.show_announcement is False         # including the Phantom's own banner
    losers = [n for n in shell.BANNER_ORDER if n not in ('setpiece', 'cue', 'tutorial')]   # tutorial: its own course only
    assert all(shell._banner_wanted(n) for n in losers)   # the rest still have things to say


def test_the_order_is_urgency_first(shell):
    now = shell.game_time
    shell.enemy.announce_timer = 90
    shell._district_card = (1, game.districts.of_chunk(0), now)
    assert shell._resolve_banner() == 'phantom'           # a threat beats a place name
    shell.enemy.announce_timer = 0
    assert shell._resolve_banner() == 'district'          # and the place name follows it


def test_a_banner_that_loses_the_slot_waits_rather_than_expiring_unseen(shell):
    """A district's name says where the run has got to; missing it costs the player that."""
    now = shell.game_time
    shell._district_card = (1, game.districts.of_chunk(0), now)
    shell._setpiece_banner = ('warn', 'split', now)
    assert shell._resolve_banner() == 'setpiece'

    for _ in range(60):                                   # a second of being held back
        shell.advance(game.Game.STEP)
        shell._resolve_banner()
    assert shell._banner_wanted('district')               # still has its full turn in hand
    assert shell._district_card[2] == pytest.approx(shell.game_time, abs=0.05)

    shell._setpiece_banner = None
    assert shell._resolve_banner() == 'district'          # and it plays once the slot is free


def test_a_banner_held_too_long_is_let_go(shell):
    """Past its moment it is noise, so it is not queued for ever."""
    shell._district_card = (1, game.districts.of_chunk(0), shell.game_time)
    shell._setpiece_banner = ('warn', 'split', shell.game_time)
    held = 0.0
    while held <= shell.BANNER_MAX_WAIT_S + 1:
        shell._setpiece_banner = ('warn', 'split', shell.game_time)   # keep the slot busy
        shell.advance(game.Game.STEP)
        shell._resolve_banner()
        held += game.Game.STEP
    assert not shell._banner_wanted('district')


def test_a_moment_bound_banner_is_dropped_not_queued(shell):
    """CHASE! is about the first second of the run; later it would be a lie."""
    assert 'cue' not in shell.BANNER_WAITS
    assert 'setpiece' not in shell.BANNER_WAITS


# ---- mission news -----------------------------------------------------------

def test_mission_news_is_shown_one_line_at_a_time(shell):
    """Three stacked at once landed on top of the Phantom's ability banner."""
    now = shell.game_time
    shell._mission_news = [("FIRST", game.NEON_GREEN, now), ("SECOND", game.NEON_GREEN, now)]
    shell._resolve_banner()
    shell._draw_mission_news()
    first, second = shell._mission_news
    assert first[2] == now                                # the one being shown keeps its place
    assert second[2] == pytest.approx(shell.game_time)    # the next one waits its turn


# ---- nothing live over a finished run ---------------------------------------

@pytest.mark.parametrize("state,draw", [("STATE_GAME_OVER", "_draw_game_over"),
                                        ("STATE_CONTINUE", "_draw_continue_screen")])
def test_the_result_screens_have_no_running_hud_under_them(shell, monkeypatch, state, draw):
    """A finished run used to show pips, a counting distance and '! TURRET 3s'."""
    drawn = []
    monkeypatch.setattr(game.Game, "_draw_hud", lambda self, t: drawn.append(t))
    shell.enemy.announce_timer = 90
    shell._setpiece_banner = ('warn', 'split', shell.game_time)
    shell.state = getattr(game, state)
    getattr(shell, draw)()
    assert drawn == []                                    # no HUD
    assert shell._banner_now is None                      # and no banner over the card
    assert shell.enemy.show_announcement is False


def test_the_world_is_still_drawn_behind_the_card(shell, monkeypatch):
    """Only what belongs to a run in progress goes; the city stays."""
    drawn = []
    monkeypatch.setattr(game.ParallaxBackground, "draw",
                        lambda self, *a, **k: drawn.append(True))
    shell.state = game.STATE_GAME_OVER
    shell._draw_game_over()
    assert drawn == [True]


def test_the_hud_is_still_drawn_while_the_run_is_live(shell, monkeypatch):
    drawn = []
    monkeypatch.setattr(game.Game, "_draw_hud", lambda self, t: drawn.append(t))
    shell._draw_game()
    assert len(drawn) == 1


def test_the_best_post_keeps_its_post_and_loses_its_label_under_the_card(shell, monkeypatch):
    """The in-world marker is scenery; its label landed across the card's own Best score row."""
    shell.stats['best_by_level'] = {shell.settings['mode']: {'normal': 5}}
    labels, real = [], game.text_surface

    def watched(text, *a, **k):
        labels.append(text)
        return real(text, *a, **k)

    monkeypatch.setattr(game, "text_surface", watched)
    shell._draw_best_post(shell.camera.get_x(), label=False)
    assert not any(str(t).startswith("BEST ") for t in labels)
    shell._draw_best_post(shell.camera.get_x(), label=True)
    assert any(str(t).startswith("BEST ") for t in labels)
