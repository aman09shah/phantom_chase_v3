"""The HUD names each move (DASH, BREAKTHROUGH, TRAP, JET BOOTS, REVERSAL) rather than the key it
is bound to, as Aman asked on 14 November: "add move names in hud instead of their keys' names".
The names are the MOVE LIST's own, so the two never disagree."""

import pytest

from phantom.headless import game
from phantom_chase import movelist

pg = game.pygame
NAMED = ('dash', 'breakthrough', 'trap', 'jet', 'reversal')


class FakePad:
    def __init__(self, name):
        self._name = name

    def get_name(self):
        return self._name

    def get_instance_id(self):
        return 1


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.owned_abilities["dash"] = 1
    shell.start_game()
    shell.input.last_device = 'keyboard'
    p = shell.sim.player
    p.can_trap = p.can_super = True
    p.jet_fuel_max = p.jet_fuel = 60
    return shell


def _drawn(g, monkeypatch):
    seen, real = [], game.text_surface
    g.settings['controls_hint'] = 'off'         # the key hint along the bottom is there to show keys
    monkeypatch.setattr(game, 'text_surface', lambda text, *a, **k: seen.append(str(text)) or real(text, *a, **k))
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    return set(seen) | {words for _, words, _, _ in g._hud_layout.texts}


def test_the_move_list_and_the_hud_share_the_names():
    assert [movelist.NAMES[k] for k in NAMED] == ["DASH", "BREAKTHROUGH", "TRAP", "JET BOOTS", "REVERSAL"]


@pytest.mark.parametrize("device", ["keyboard", "pad"])
def test_the_hud_names_the_moves_not_their_keys(g, monkeypatch, device):
    if device == "pad":
        g.input.joysticks[1] = FakePad("PS5 Controller")
        g.input.last_device = 'pad'
    words = _drawn(g, monkeypatch)
    for key in NAMED:
        assert movelist.NAMES[key] in words, key
    keys = {g.action_label(a, short=True) for a in ('dash', 'breakthrough', 'shoot', 'jump')} | {g.super_label()}
    assert not keys & words, keys & words


def test_the_names_fit_their_plates(g):
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    layout = g._hud_layout
    bad = [(name, words) for name, words, ink, plate in layout.texts if not plate.contains(ink)]
    assert not bad, bad
    assert layout.rects["left"].contains(layout.rects["slot_0"])


def test_each_slot_keeps_its_icon(g, monkeypatch):
    """The slot found its icon by its label: named JET BOOTS, the jet's icon went missing."""
    from phantom_chase import hud
    asked, real = [], hud.icon
    monkeypatch.setattr(hud, 'icon', lambda kind, size: asked.append(kind) or real(kind, size))
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    assert {'trap', 'jet'} <= set(asked)


@pytest.mark.parametrize("mode", ["rookie", "hunter"])
def test_the_reversal_meter_never_covers_the_strip(g, monkeypatch, mode):
    """With HUNTER, the revives and the Daily's gap in the strip, the meter at a fixed x ran over them."""
    g.settings['mode'] = mode
    g.revives = 3
    monkeypatch.setattr(g, "ranked", True)
    monkeypatch.setattr(g, "ghost_gap_m", lambda: -1234.0)
    game.screen.fill((0, 0, 0))
    g._draw_hud(0.0)
    strip, meter = g._hud_layout.rects['strip'], g._super_rect
    assert not strip.colliderect(meter), (strip, meter)
    assert meter.right <= game.WIDTH // 2 - 80                 # clear of the distance in the middle
