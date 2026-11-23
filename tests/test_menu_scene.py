"""The main menu's street: wet, rained on, and showing the city back in it."""

import pytest

from phantom.headless import game
from phantom_chase import draw as gfx

pg = game.pygame


@pytest.fixture
def menu():
    return game.MenuSystem()


def test_the_street_mirrors_a_light_above_it(menu):
    surf = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(surf, (10, 10, 20))
    street = menu.MENU_STREET
    gfx.rect(surf, (255, 0, 160), (600, street - 30, 40, 12))      # a sign just above the street
    before = surf.get_at((620, street + 14))[:3]
    menu._draw_menu_reflection(surf, 0.0)
    after = surf.get_at((620, street + 14))[:3]
    assert after[0] > before[0] + 40 and after[2] > before[2] + 25   # its pink, on the wet road
    assert surf.get_at((620, street - 24))[:3] == (255, 0, 160)       # and the sign itself untouched


def test_nothing_bright_above_means_nothing_in_the_street(menu):
    surf = gfx.surface((game.WIDTH, game.HEIGHT))
    gfx.fill(surf, (0, 0, 0))
    menu._draw_menu_reflection(surf, 0.0)
    assert surf.get_at((640, menu.MENU_STREET + 20))[:3] == (0, 0, 0)


def test_the_selection_glides_to_the_row_rather_than_jumping(menu):
    menu.add_button('a', 'A', pg.Rect(84, 262, 430, 46), lambda: None)
    menu.add_button('b', 'B', pg.Rect(84, 372, 430, 46), lambda: None)
    menu.select('a')
    menu._ease_selector(10.0)
    assert menu._selector_y == pytest.approx(262)
    menu.select('b')
    menu._ease_selector(10.0 + 1 / 60)
    assert 262 < menu._selector_y < 372 - 20                        # on its way
    menu._ease_selector(10.0 + 0.5)
    assert menu._selector_y == pytest.approx(372, abs=1)


def test_the_city_leans_with_the_mouse_only_when_it_is_over_the_window(menu, monkeypatch):
    monkeypatch.setattr(pg.mouse, "get_focused", lambda: False)
    assert menu._mouse_lean(5.0) == 0.0
    monkeypatch.setattr(pg.mouse, "get_focused", lambda: True)
    monkeypatch.setattr(game, "mouse_pos", lambda pos=None: (game.WIDTH, game.HEIGHT // 2))
    for i in range(120):
        lean = menu._mouse_lean(6.0 + i / 60)
    assert lean == pytest.approx(menu.MENU_LEAN_PX, rel=0.05)


# ---- the title -------------------------------------------------------------------------

def _title(menu, t):
    surf = gfx.surface((game.WIDTH, 330))
    gfx.fill(surf, (0, 0, 0))
    menu._draw_menu_title(surf, "PHANTOM CHASE", t, menu._menu_cache())
    return surf


def _quiet_times(n=4):
    """Moments with no glitch on the title and no shine across it."""
    out, t = [], 1.0
    while len(out) < n:
        if game.title_glitch(t) is None and (t % game.MenuSystem.SHINE_EVERY_S) > game.MenuSystem.SHINE_S + 0.1:
            out.append(t)
        t += 0.37
    return out


def test_between_glitches_the_title_holds_perfectly_still(menu):
    """It used to slide sideways on a fixed beat -- a shake, not a glitch."""
    frames = [pg.image.tobytes(_title(menu, t), "RGB") for t in _quiet_times()]
    assert len(set(frames)) == 1


def test_the_title_glitches_now_and_then_in_short_irregular_bursts():
    step = 1 / 60
    on = [game.title_glitch(i * step) is not None for i in range(60 * 120)]
    share = sum(on) / len(on)
    assert 0.005 < share < 0.06, f"glitching {share:.1%} of the time"
    bursts, gaps, run, quiet = [], [], 0, 0
    for g in on:
        if g:
            if quiet:
                gaps.append(quiet)
            run, quiet = run + 1, 0
        else:
            if run:
                bursts.append(run)
            run, quiet = 0, quiet + 1
    assert max(bursts) <= 12, f"a burst ran {max(bursts)} frames"
    assert len(set(gaps)) > len(gaps) // 2, "the gaps between them are a beat, not irregular"


def test_a_glitch_tears_slices_of_the_title_not_the_whole_of_it(menu):
    t = next(i / 60 for i in range(60 * 60) if game.title_glitch(i / 60) is not None)
    still, torn = _title(menu, _quiet_times(1)[0]), _title(menu, t)
    rows = [y for y in range(110, 300)
            if pg.image.tobytes(still.subsurface((0, y, 600, 1)), "RGB")
            != pg.image.tobytes(torn.subsurface((0, y, 600, 1)), "RGB")]
    assert rows, "the glitch changed nothing"
    assert len(rows) < 120, f"{len(rows)} rows moved: that is the whole title shaking"


def test_the_glitch_never_draws_on_the_world_rng():
    import random
    state = random.getstate()
    for i in range(600):
        game.title_glitch(i / 60)
    assert random.getstate() == state


def test_no_light_runs_along_the_rule_under_the_title(menu):
    """The sweeping bar read as a loading bar."""
    for t in (0.0, 0.8, 1.7, 2.9):
        surf = _title(menu, t)
        rule = max(range(150, 330), key=lambda y: sum(surf.get_at((x, y))[:3] == (0, 70, 95)
                                                       for x in range(84, 560, 4)))
        brightest = max(surf.get_at((x, y))[1] for x in range(84, 560) for y in (rule - 1, rule, rule + 1))
        assert brightest < 120, f"a light at t={t} on the rule at y={rule}"


def test_the_main_menu_has_no_footnote_of_rank_best_and_coins(monkeypatch, tmp_path):
    """Aman: the RANK / BEST / COINS strip along the foot "gives it the feel of vibecoded".  The
    coins are on SHOP and LOCKER, the best and the rank on PROFILE."""
    from phantom_chase import render
    said, real = [], render.LabelFont.render
    monkeypatch.setattr(render.LabelFont, 'render', lambda self, text, *a, **k: said.append(text) or real(self, text, *a, **k))
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    shell.total_coins = 46_217
    shell.draw()
    assert not {"RANK", "BEST", "COINS", "46,217"} & set(said), said


def test_the_city_does_not_jump_toward_the_mouse_when_the_intro_hands_over(menu, monkeypatch):
    """The intro draws the city with no lean; the menu's first frame used to snap straight to the
    mouse's, and the near buildings jumped 13 px at the cut.  It eases in from where the intro left it."""
    monkeypatch.setattr(pg.mouse, "get_focused", lambda: True)
    monkeypatch.setattr(game, "mouse_pos", lambda pos=None: (game.WIDTH, game.HEIGHT // 2))
    first = menu._mouse_lean(11.0)
    assert abs(first) < menu.MENU_LEAN_PX * 0.15, first
    for i in range(1, 120):
        lean = menu._mouse_lean(11.0 + i / 60)
    assert lean == pytest.approx(menu.MENU_LEAN_PX, rel=0.05)
