"""Every menu's key strip ("LEFT / RIGHT TABS  UP / DOWN CHOOSE  ENTER BUY  ESC BACK") shows the keys
as key caps, or the pad's own buttons when a pad was the last thing used; the words after each stay."""

import pytest

from phantom.headless import game

MenuSystem = game.MenuSystem


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "strip_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


def test_on_a_keyboard_each_key_is_a_cap():
    assert MenuSystem.strip_tokens("LEFT / RIGHT", None) == [("key", "LEFT"), ("key", "RIGHT")]
    assert MenuSystem.strip_tokens("ENTER", None) == [("key", "ENTER")]
    assert MenuSystem.strip_tokens("ESC", None) == [("key", "ESC")]


@pytest.mark.parametrize("family", ["xbox", "playstation"])
def test_on_a_pad_each_label_is_the_pad_s_own_button(family):
    a, b = game.pad.label("a", family), game.pad.label("b", family)
    assert MenuSystem.strip_tokens(a, family) == [("pad", "a", family)]
    assert MenuSystem.strip_tokens(b, family) == [("pad", "b", family)]
    assert MenuSystem.strip_tokens("D-PAD", family) == [("pad", "dpad", family)]
    assert MenuSystem.strip_tokens("LEFT / RIGHT", family) == [("pad", "dpad_left", family),
                                                               ("pad", "dpad_right", family)]


def test_the_strip_follows_the_device_last_used(g, monkeypatch):
    g.open_shop()
    fake = type("Pad", (), {"family": "playstation", "name": "DualSense"})()
    monkeypatch.setattr(g.input, "pads", lambda: iter([fake]))
    g.input.last_device = "pad"
    g.draw()
    assert MenuSystem.strip_pad == "playstation"
    g.input.last_device = "keyboard"
    g.draw()
    assert MenuSystem.strip_pad is None


def test_the_words_after_the_keys_stay_and_back_can_still_be_clicked(g):
    g.input.last_device = "keyboard"
    g.open_shop()
    g.draw()
    assert g._strip_back is not None and g._strip_back.bottom <= game.HEIGHT


# ---- the run's own key hint along the bottom, and the trap-aim hint (item 11) -----------------

def _hint_glyphs(g):
    return [t for group in g._controls_hint_groups() for t in group if not isinstance(t, str)]


@pytest.mark.parametrize("aiming", [False, True])
def test_the_run_s_key_hint_follows_the_device_last_used(g, monkeypatch, aiming):
    """Key caps (and the mouse) on a keyboard; the pad's own buttons once a pad was the last thing
    used; the keyboard's again if that pad is unplugged.  The same for the trap-aim hint."""
    g.start_game()
    g.sim.player.can_trap = g.sim.player.can_shoot = g.sim.player.can_dash = True
    g.sim.trap_aiming = aiming
    g.input.last_device = "keyboard"
    assert {t[0] for t in _hint_glyphs(g)} <= {"key", "mouse"}
    assert (("mouse",) in _hint_glyphs(g)) == aiming
    for family in ("xbox", "playstation"):
        fake = type("Pad", (), {"family": family, "name": family})()
        monkeypatch.setattr(g.input, "pads", lambda fake=fake: iter([fake]))
        g.input.last_device = "pad"
        assert {(t[0], t[2]) for t in _hint_glyphs(g)} == {("pad", family)}
    monkeypatch.setattr(g.input, "pads", lambda: iter([]))
    assert {t[0] for t in _hint_glyphs(g)} <= {"key", "mouse"}
    g.sim.trap_aiming = False


def test_every_group_of_the_run_s_hint_is_glyphs_then_a_word_and_it_fits_the_screen(g):
    g.start_game()
    g.sim.player.can_trap = g.sim.player.can_shoot = g.sim.player.can_dash = g.sim.player.can_super = True
    g.input.last_device = "keyboard"
    for group in g._controls_hint_groups():
        assert not isinstance(group[0], str) or group[0] == "LET GO OF", group
        assert isinstance(group[-1], str) and group[-1].isupper(), group
    assert g._controls_hint_layer().get_width() <= game.WIDTH - 40
