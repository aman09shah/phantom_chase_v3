"""The run's event words (CROSSFIRE!, SPIKED!, PERFECT DASH! ...) are stamped in by impact.py: they
slam in big, so the one rule they keep is that no frame of one covers the runner or the Phantom,
however the two stand."""

import pytest

from phantom.headless import game
from phantom_chase import impact


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "stamps_save.json")
    try:
        shell = game.Game()
        shell.start_game()
        shell.state = game.STATE_PLAYING
        yield shell
    finally:
        game.SAVE_FILE = original


def _words(g, e, now):
    """Each event word, set up to show, as (name, setup(age))."""
    def crossfire(kind, stack=0):
        return lambda a: (setattr(g, '_crossfire_at', (kind, now - a)), setattr(g, '_crossfire_stack', stack))
    return [
        ("crossfire", crossfire('gun')), ("shield", crossfire('shield')), ("spikes", crossfire('spikes')),
        ("vent", crossfire('vent')), ("slip", crossfire('slip')), ("point_blank", crossfire('point_blank')), ("counter", crossfire('counter')),
        ("overload", crossfire('counter', 3)),
        ("blasted", lambda a: (setattr(g, '_jam_word', ('phantom', now - a)), setattr(e, 'jammed', 50))),
        ("resisted", lambda a: setattr(g, '_resist_at', now - a)),
        ("perfect", lambda a: setattr(g, '_perfect_at', now - a)),
        ("adrenaline", lambda a: setattr(g, '_adrenaline_at', now - a)),
        ("reversal", lambda a: setattr(g, '_super_word', ("REVERSAL!  HUNT IT", now - a))),
    ]


def _quiet(g, e):
    g._crossfire_at = g._jam_word = g._resist_at = g._super_word = g._payout = None
    g._crossfire_stack, e.jammed = 0, 0
    g._perfect_at = g._adrenaline_at = -99


# The runner jumping right over the Phantom, the Phantom on the runner's heels, and the two apart
STANDS = [(0, -90), (40, 0), (-60, -40), (300, 0)]


@pytest.mark.parametrize("dx, dy", STANDS)
def test_no_frame_of_an_event_word_covers_the_runner_or_the_phantom(g, monkeypatch, dx, dy):
    p, e = g.sim.player, g.enemy
    e.active, e.stunned = True, 0
    e.world_x, e.y = g.camera.get_x() + 400, game.GROUND_Y
    p.world_x, p.y = e.world_x + dx, game.GROUND_Y + dy
    drawn, real = [], impact.draw
    monkeypatch.setattr(impact, "draw", lambda *a, **k: drawn.append(real(*a, **k)) or drawn[-1])
    figures = g._stamp_clear()
    assert len(figures) >= 2
    for name, setup in _words(g, e, g.game_time):
        for ms in range(0, 840, 20):
            _quiet(g, e)
            setup(ms / 1000)
            drawn.clear()
            g.draw()
            assert drawn, (name, ms)
            for box in drawn:
                assert not any(box.colliderect(f) for f in figures), (name, ms, box, figures)
    _quiet(g, e)
