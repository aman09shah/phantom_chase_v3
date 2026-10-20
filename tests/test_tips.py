"""Tips inside the run: shown at the moment they help, retired for good once done."""

import json
from pathlib import Path

import pytest

from phantom.headless import game

pg = game.pygame
NO_KEYS = game.ActionKeys(())
HOLDBACK = game.ActionKeys((pg.K_LEFT,))


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    shell._tip = None           # the Phantom starts close behind: start each test with no tip up
    return shell


def _tick(g, keys=NO_KEYS, before=None):
    g._update_tips(before or g._tip_snapshot(), keys)
    return g._tip


def _phantom_behind(g, px):
    g.sim.enemy.world_x = g.sim.player.world_x - px


def test_a_wall_ahead_prompts_a_jump_and_jumping_retires_it(g, monkeypatch):
    _phantom_behind(g, 900)
    g.sim.player.on_ground = True
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 200)
    assert _tick(g) == "jump"
    before = g._tip_snapshot()
    g.sim.player.jumps_left -= 1                       # what a jump does
    assert _tick(g, before=before) is None
    assert "jump" in g.tips_done
    g._tip_since -= 5
    assert _tick(g) is None                            # never again


def test_nothing_ahead_and_nothing_behind_shows_nothing(g, monkeypatch):
    _phantom_behind(g, 900)
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    assert _tick(g) is None


def _reach(g):
    """How long a full-speed jump is, at the speed being played."""
    return game._JUMP_AIRTIME * g.sim.player.scroll_speed * game.FULL_SPEED_MULT


def _short_landing_ahead(g, px=300, share=0.6, pit=True):
    """A rooftop *px* ahead, one jump up, *share* of the length of a full-speed jump, with a pit
    in the street just past its far end (or, *pit* False, unbroken street under it all)."""
    p = g.sim.player
    roof = game.Platform(p.world_x + px, game.GROUND_Y - game._SAFE_JUMP_HEIGHT, int(_reach(g) * share), 25)
    g.sim.world.platforms.append(roof)
    if pit:
        end = roof.x + roof.width
        g.sim.world.gaps.append((end + 40, end + 140))
    return roof


def _clear_ahead(g, monkeypatch):
    """Nothing to jump, nothing up ahead but what the test puts there, the Phantom far off,
    and the jump tip already retired."""
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    w, p = g.sim.world, g.sim.player
    w.platforms[:] = [pl for pl in w.platforms if pl.is_ground]
    w.pads.clear()
    w.gaps[:] = [gp for gp in w.gaps if gp[1] < p.world_x]
    p.on_ground = True
    g.tips_done.add("jump")
    _phantom_behind(g, 900)


def test_the_holdback_tip_shows_before_a_short_landing_with_a_pit_past_it(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    assert _tick(g) is None
    roof = _short_landing_ahead(g)
    assert _tick(g) == "holdback"
    assert g.TIP_TEXT["holdback"][0] == "holdback"         # drawn with the Holdback key's own name
    roof.width = int(_reach(g) * 1.5)
    g._tip = None
    assert _tick(g) is None                                # a full-speed jump cannot overshoot that one


def test_no_holdback_tip_over_a_ledge_with_unbroken_street_under_it(g, monkeypatch):
    """Overshooting it lands you on the street: it was a third of every run, and taught nothing."""
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g, pit=False)
    assert _tick(g) is None


def test_the_holdback_tip_shows_before_short_ground_between_two_pits(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    x = g.sim.player.world_x
    g.sim.world.gaps += [(x + 250, x + 330), (x + 330 + _reach(g) * 0.5, x + 430 + _reach(g) * 0.5)]
    assert _tick(g) == "holdback"
    g.sim.world.gaps[-1] = (x + 330 + _reach(g) * 1.5, x + 430 + _reach(g) * 1.5)
    g._tip = None
    assert _tick(g) is None                                # room to come down at full speed


def test_the_holdback_tip_shows_before_a_launch_pad(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    g.sim.world.pads.append(game.LaunchPad(g.sim.player.world_x + 300, game.GROUND_Y))
    assert _tick(g) == "holdback"


def test_the_holdback_tip_retires_once_used(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g)
    assert _tick(g) == "holdback"
    for _ in range(g.HOLDBACK_TIP_FRAMES - 1):
        _tick(g, HOLDBACK)
    assert "holdback" not in g.tips_done                   # a tap is not using it
    _tick(g, HOLDBACK)
    assert "holdback" in g.tips_done and g._tip is None
    g._tip_since -= 5
    assert _tick(g) is None                                # never again


def test_no_holdback_tip_with_the_phantom_close_behind(g, monkeypatch):
    """Holding back lets it gain: with it at your back it is the wrong thing to be told.  (The
    tip it replaced said HOLD TO SPRINT: IT'S BEHIND YOU.)"""
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g)
    _phantom_behind(g, g.DASH_TIP_PX - 10)
    assert _tick(g) is None
    _phantom_behind(g, g.DASH_TIP_PX + 10)
    assert _tick(g) == "holdback"


def test_the_holdback_tip_waits_for_the_jump_tip(g, monkeypatch):
    """It was the first tip a new player ever saw, five seconds in, before being told to jump."""
    _clear_ahead(g, monkeypatch)
    g.tips_done.discard("jump")
    _short_landing_ahead(g)
    assert _tick(g) is None


def test_the_double_jump_tip_cuts_in_front_of_the_holdback_tip(g, monkeypatch):
    """The last tip in the order: the moves the player has come first."""
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g)
    assert _tick(g) == "holdback"
    p = g.sim.player
    p.can_double_jump, p.on_ground, p.jumps_left, p.vy = True, False, 1, 0.0
    assert _tick(g) == "double_jump"
    assert g.TIP_ORDER[-1] == "holdback"


def test_a_save_that_retired_the_sprint_tip_still_gets_the_holdback_tip(tmp_path, monkeypatch):
    """Seven tips done, one of them sprint's, was every tip done: the new one never showed."""
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True, "stats": {"runs": 30},
                                "tips_done": ["vent", "jump", "dash", "shoot", "sprint", "double_jump", "perfect"]}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    shell = game.Game()
    assert "sprint" not in shell.tips_done and "holdback" not in shell.tips_done
    shell.start_game()
    shell.update(1 / 60)
    _clear_ahead(shell, monkeypatch)
    _short_landing_ahead(shell)
    assert _tick(shell) == "holdback"


def test_move_tips_wait_for_the_move(g, monkeypatch):
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    g.tips_done.update({"jump", "holdback"})
    _phantom_behind(g, 200)
    assert _tick(g) is None                            # no dash or blaster yet
    g.sim.player.can_dash = True
    assert _tick(g) == "dash"
    before = g._tip_snapshot()
    g.sim.player.dash_timer = game.DASH_DURATION
    _tick(g, before=before)
    assert "dash" in g.tips_done


def test_a_double_jump_retires_both_jump_tips(g):
    p = g.sim.player
    p.can_double_jump, p.on_ground, p.jumps_left = True, False, 1
    before = g._tip_snapshot()
    p.jumps_left = 0
    _tick(g, before=before)
    assert {"jump", "double_jump"} <= g.tips_done


def test_the_tip_draws_above_the_player(g, monkeypatch):
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 100)
    g.sim.player.on_ground = True
    _phantom_behind(g, 900)
    _tick(g)
    g._tip_since -= 1
    g.draw()


@pytest.mark.parametrize("feet", [game.GROUND_Y, 420, game.SKYLINE_TOP])
def test_a_tip_never_sits_in_the_banners_band(g, feet):
    """Up on the skyline, the tip over the runner's head landed on the Phantom's ability banner
    and the mission news: two lines of text on top of each other, mid-chase."""
    g.sim.player.y = float(feet)
    x, y = g._prompt_at(260, 44)
    assert y >= game.ChaserEnemy.BANNER_Y + game.ChaserEnemy.BANNER_H
    p = g.sim.player
    over = y + 44 <= p.y - p.height
    under = y >= p.y
    assert over or under, "the tip is drawn across the runner"


def test_the_hazard_probe_runs_on_the_real_world(g):
    assert 0 < g._hazard_ahead_px() <= g.JUMP_TIP_PX


def test_tips_done_are_saved(g):
    g.tips_done.add("jump")
    g._save()
    assert json.loads(Path(game.SAVE_FILE).read_text())["tips_done"] == ["jump"]
    assert "jump" in game.Game().tips_done


def test_a_save_from_before_tips_skips_what_its_player_knows(tmp_path, monkeypatch):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True,
                                "stats": {"runs": 12}, "abilities": {"dash": 2}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().tips_done == {"jump", "dash"}      # Holdback is new to everyone


def test_the_key_hint_lists_only_moves_the_player_has(g):
    assert "Dash" not in g._controls_hint_text() and "Shoot" not in g._controls_hint_text()
    g.sim.player.can_dash = True
    assert "Dash" in g._controls_hint_text()


def test_a_vent_asks_you_to_hold_the_key(g):
    """A pad teaches itself; standing in a column doing nothing teaches nothing."""
    g.player.lift, g.player.lifting = 1.0, False
    assert _tick(g) == "vent"
    g.player.lifting = True                 # riding it is doing it
    _tick(g)
    assert "vent" in g.tips_done
    g.player.lifting = False
    assert _tick(g) != "vent"               # and it never asks again


def test_an_urgent_tip_cuts_in_front_of_a_settled_one(g):
    """TIP_MIN_S stops prompts flickering; it must not hold back a more urgent one.

    You are inside a vent for about a second, less than the minimum, so without
    this the one prompt that has to arrive on time never could.
    """
    g._tip, g._tip_since = "holdback", g.game_time    # freshly shown, inside TIP_MIN_S
    g.player.lift, g.player.lifting = 1.0, False
    assert g.TIP_ORDER.index("vent") < g.TIP_ORDER.index("holdback")
    assert _tick(g) == "vent"


def test_a_settled_tip_is_not_replaced_by_a_less_urgent_one(g, monkeypatch):
    """The anti-flicker rule still holds in the direction it was written for."""
    _clear_ahead(g, monkeypatch)
    g._tip, g._tip_since = "vent", g.game_time
    g.player.lift, g.player.lifting = 1.0, False
    _short_landing_ahead(g)                           # would otherwise ask you to hold back
    assert _tick(g) == "vent"


# ---- the key hint along the bottom ---------------------------------------------------------
# It was on for every run for good, and never named Breakthrough.  AUTO, the default, shows
# it while a player is new and again for a while after a move is earned, then lets it go.

def test_the_key_hint_names_breakthrough(g):
    assert "B:Breakthrough" in g._controls_hint_text()


def test_the_key_hint_is_auto_by_default():
    assert game.DEFAULT_SETTINGS["controls_hint"] == "auto"


@pytest.mark.parametrize("runs, shown", [(0, True), (game.HINT_AUTO_RUNS - 1, True),
                                         (game.HINT_AUTO_RUNS, False), (40, False)])
def test_auto_shows_the_hint_while_a_player_is_new(g, runs, shown):
    g.stats["runs"] = runs
    assert (g._hint_bar_alpha() > 0) == shown


def test_auto_brings_the_hint_back_after_a_move_is_earned_then_lets_it_fade(g):
    g.stats["runs"] = 40
    g._new_move = ("dash", g.game_time)
    assert g._hint_bar_alpha() == 1.0
    g._new_move = ("dash", g.game_time - game.HINT_AFTER_MOVE_S + 0.5)
    assert 0 < g._hint_bar_alpha() < 1.0, "it fades rather than vanishing"
    g._new_move = ("dash", g.game_time - game.HINT_AFTER_MOVE_S - 0.1)
    assert g._hint_bar_alpha() == 0


@pytest.mark.parametrize("value, shown", [("on", True), ("off", False)])
def test_on_and_off_mean_what_they_say(g, value, shown):
    g.stats["runs"] = 40
    g.settings["controls_hint"] = value
    assert (g._hint_bar_alpha() > 0) == shown
    g.stats["runs"] = 0
    assert (g._hint_bar_alpha() > 0) == shown


@pytest.mark.parametrize("saved, now", [(True, "auto"), (False, "off")])
def test_an_old_on_off_hint_setting_carries_over(tmp_path, monkeypatch, saved, now):
    # ON was the default nobody chose, so it becomes AUTO; a player who turned it off keeps it off
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "settings": {"controls_hint": saved}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    assert game.Game().settings["controls_hint"] == now


def test_debug_readouts_are_not_a_players_setting_and_f3_toggles_them(g):
    assert "debug_readouts" not in g.settings_menu.buttons
    before = g.settings["debug_readouts"]
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_F3, mod=0, unicode="", scancode=0))
    assert g.settings["debug_readouts"] != before


def _perfect_ready(g, closing_at):
    g.tips_done.add("dash")
    p, e = g.sim.player, g.sim.enemy
    p.can_dash, p.dash_cooldown, p.dash_timer = True, 0, 0
    p._since_ready = game.PERFECT_READY_FRAMES
    e.stunned = 0
    _phantom_behind(g, 80)
    e.vx = p.scroll_speed * closing_at


def test_the_perfect_tip_waits_for_the_phantom_to_outpace_the_runner(g):
    """Faster than the street but slower than a runner at full speed, it is falling behind."""
    _perfect_ready(g, (1 + game.FULL_SPEED_MULT) / 2)
    assert not g._tip_applies("perfect")
    _perfect_ready(g, game.FULL_SPEED_MULT * 1.2)
    assert g._tip_applies("perfect")
