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
