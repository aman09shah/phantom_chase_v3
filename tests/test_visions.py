"""The main menu's visions: the droid and the Phantom, large, over the city (phantom_chase/visions.py)."""

from phantom.headless import game
from phantom_chase import visions
from phantom_chase.draw import surface

pg = game.pygame
TICKS = [i / 60 for i in range(int(visions.LOOP_S * 60))]


def test_they_come_and_go_slowly_and_never_flash():
    """A quick pulse behind the menu's words tires, and harms some: nothing fades in or out in under half a second."""
    was = {}
    for t in TICKS:
        now = {name: much for name, much, *_ in visions.scene(t) if not name.startswith('droid')}
        for name in was.keys() | now.keys():
            assert abs(now.get(name, 0) - was.get(name, 0)) < 1 / 30, (t, name)
        was = now
    assert not visions.scene(0) and not visions.scene(visions.LOOP_S - 0.5)         # the city alone, as it goes round


def test_every_vision_has_its_art_and_keeps_clear_of_the_menu_s_words():
    menu = game.MenuSystem
    for name, _much, near, _lid, *_off in (v for t in TICKS[::10] for v in visions.scene(t)):
        part, whole, (w, _) = visions._art(name)
        box = part.get_bounding_rect(min_alpha=90).move(whole.topleft)
        left = visions.MID_X + (box.x - w / 2) * near / visions.ART
        assert left > menu.MENU_LEFT + 300, (name, left)


def test_coming_back_to_the_menu_they_begin_from_the_eyes():
    v, screen = visions.Visions(), surface((game.WIDTH, game.HEIGHT))
    for t in (100.0, 100.2, 100.4):
        v.draw(screen, t)
    assert v._from == 100.0
    v.draw(screen, 108.0)
    assert v._from == 108.0


def test_they_are_where_their_music_is(monkeypatch, tmp_path):
    """It is written to them: the claws close as it quickens, however long ago the menu was opened."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    g, seen = game.Game(), []
    monkeypatch.setattr(visions, "scene", lambda t: seen.append(t) or [])
    monkeypatch.setattr(pg.time, "get_ticks", lambda: 50_000)
    g.sound.play_music("menu")
    g.state = game.STATE_MENU
    monkeypatch.setattr(pg.time, "get_ticks", lambda: 67_250)
    g.draw()
    assert seen[-1] == 17.25
    g.sound._current_track = "game"                         # some other music: from the eyes
    g.draw()
    assert seen[-1] == 0
