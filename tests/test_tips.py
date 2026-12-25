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
    """A run with nothing but the jump in hand.  Every player has every move from the first run
    now, so these take them away and a test that is about a move's tip gives it back: what is
    under test is the order and the moment, which a move in hand would only crowd."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    p = shell.sim.player
    p.can_dash = p.can_shoot = p.can_double_jump = p.can_trap = False
    shell.update(1 / 60)
    shell._tip = None           # the Phantom starts close behind: start each test with no tip up
    return shell


def test_a_new_players_first_run_teaches_the_moves_it_has(monkeypatch, tmp_path):
    """Every move from the first run, so its tips come in the first run: the Phantom close behind
    asks for the dash, and then, once that is done, the blaster."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    monkeypatch.setattr(shell, "_hazard_ahead_px", lambda horizon=None: 9999)
    shell.tips_done.update({"jump", "holdback"})
    shell._tip = None
    _phantom_behind(shell, 200)
    assert _tick(shell) == "dash"
    before = shell._tip_snapshot()
    shell.sim.player.dash_timer = game.DASH_DURATION
    _tick(shell, before=before)
    shell._tip_since -= 5
    _phantom_behind(shell, game.BLASTER_POINT_BLANK_PX - 20)       # where a shot would stun it
    assert "dash" in shell.tips_done and _tick(shell) == "shoot"


def _tick(g, keys=NO_KEYS, before=None):
    g._update_tips(before or g._tip_snapshot(), keys)
    return g._tip


def _phantom_behind(g, px):
    g.sim.enemy.world_x = g.sim.player.world_x - px


def test_a_new_players_first_tip_is_the_jump_whatever_else_would_help(monkeypatch, tmp_path):
    """The first frame said DASH THROUGH and the second second the trap's two buttons; the jump,
    waiting for something to jump, came as late as 18 s in."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    p = shell.sim.player
    p.on_ground, shell._tip = True, None
    assert p.shot_ready
    for px in (100, 200, 900):                          # where the blaster, the dash, the trap would help
        _phantom_behind(shell, px)
        shell._tip_since -= 5
        assert _tick(shell) == "jump", px
    p.on_ground, p.vy = False, 0.0                      # dropping in at the start, or knocked up
    for px in (100, 200, 900):
        assert not [t for t in ("double_jump", "dash", "shoot", "trap") if shell._tip_applies(t)], px


def test_the_new_player_loadout_brings_the_tips_back(g):
    g.tips_done.update(g.TIP_ORDER)
    g._dev_starter()
    assert not g.tips_done


def test_the_trap_tip_waits_for_the_dash(monkeypatch, tmp_path):
    """Two buttons and an aim: not the second thing to learn."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.start_game()
    shell.update(1 / 60)
    _phantom_behind(shell, 900)
    shell.tips_done.add("jump")
    assert not shell._tip_applies("trap")
    shell.tips_done.add("dash")
    assert shell._tip_applies("trap")


def test_the_jump_tip_is_up_until_the_first_jump_and_then_gone(g, monkeypatch):
    _phantom_behind(g, 900)
    g.sim.player.on_ground = True
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    assert _tick(g) == "jump"
    before = g._tip_snapshot()
    g.sim.player.jumps_left -= 1                       # what a jump does
    assert _tick(g, before=before) is None
    assert "jump" in g.tips_done
    g._tip_since -= 5
    assert _tick(g) is None                            # never again


def test_nothing_ahead_and_nothing_behind_shows_nothing(g, monkeypatch):
    _phantom_behind(g, 900)
    g.tips_done.add("jump")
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


def _rooftop_run_ahead(g, px=300):
    """A rooftop run starting *px* ahead, laid out as the world lays one: three roofs one safe
    jump up, the steps between them inside a jump."""
    x, y = g.sim.player.world_x + px, game.GROUND_Y - game._SAFE_JUMP_HEIGHT
    roofs = []
    for width, step in ((130, 75), (120, 70), (140, 0)):
        roof = game.Platform(x, y, width, 25, chunk_id=999)
        roof.route = True
        roofs.append(roof)
        x += width + step
    g.sim.world.platforms.extend(roofs)
    return roofs


def _gap_ahead(g, px=300, coins=True):
    """A pit *px* ahead, with the world's own arc of coins traced over it (or, *coins* False,
    none)."""
    left = g.sim.player.world_x + px
    gap = (left, left + 120)
    g.sim.world.gaps.append(gap)
    if coins:
        g.sim.world._arc(*gap, game.GROUND_Y, 999)
    return gap


def _clear_ahead(g, monkeypatch):
    """The runner on the street, nothing to jump, nothing up ahead but what the test puts
    there, the Phantom far off, and the jump tip already retired."""
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 9999)
    w, p = g.sim.world, g.sim.player
    w.platforms[:] = [pl for pl in w.platforms if pl.is_ground]
    w.pads.clear()
    w.gaps[:] = [gp for gp in w.gaps if gp[1] < p.world_x]
    w.obstacles[:] = [o for o in w.obstacles if o.x < p.world_x]
    p.on_ground, p.y = True, float(game.GROUND_Y)       # on the street
    g.tips_done.add("jump")
    _phantom_behind(g, 900)


# ---- where the Holdback tip fires: where Holdback was measured to pay ------------------------
# tests/test_holdback_worth.py measured it: it pays on a rooftop run, over a gap's arc of coins
# and under a falling bomb; at a launch pad it does worse, and on a ledge with a pit past it
# (or the ground between two pits, which the world never lays) it gains nothing.

def test_the_holdback_tip_shows_before_a_rooftop_run(g, monkeypatch):
    """A full-speed jump off one roof carries past the next: held back, you stay up there."""
    _clear_ahead(g, monkeypatch)
    assert _tick(g) is None
    _rooftop_run_ahead(g)
    assert _tick(g) == "holdback"
    assert g.TIP_TEXT["holdback"][0] == "holdback"         # drawn with the Holdback key's own name
    g._tip = None
    g.sim.world.platforms[:] = [pl for pl in g.sim.world.platforms if pl.is_ground]
    _rooftop_run_ahead(g, px=g.HOLDBACK_TIP_PX + 50)
    assert _tick(g) is None                                # not yet: too far off to matter


def test_the_holdback_tip_shows_before_a_gap_with_an_arc_of_coins(g, monkeypatch):
    """The arc traces a jump flatter and shorter than a full-speed one: held back, you take it."""
    _clear_ahead(g, monkeypatch)
    _gap_ahead(g, coins=False)
    assert _tick(g) is None                                # a bare pit is a jump, not a holdback
    _clear_ahead(g, monkeypatch)
    _gap_ahead(g)
    assert any(c.kind == "trail" for c in g.sim.world.coins), "the world laid no arc to test with"
    assert _tick(g) == "holdback"


def test_no_holdback_tip_for_the_street_from_a_ledge_over_it(g, monkeypatch):
    """A rooftop run and a gap's arc are run from the street: up on a ledge over it, holding
    back for them is no help (the tip came up there, on the skyline, over a street arc)."""
    _clear_ahead(g, monkeypatch)
    _rooftop_run_ahead(g)
    _gap_ahead(g, px=500)
    g.sim.player.y = float(game.GROUND_Y - game._SAFE_JUMP_HEIGHT)
    assert _tick(g) is None
    g.sim.player.y = float(game.GROUND_Y)
    assert _tick(g) == "holdback"


def test_no_holdback_tip_before_a_launch_pad(g, monkeypatch):
    """The skyline past a pad is laid out for a full-speed throw: held back, you fall short."""
    _clear_ahead(g, monkeypatch)
    g.sim.world.pads.append(game.LaunchPad(g.sim.player.world_x + 300, game.GROUND_Y))
    assert _tick(g) is None


def test_no_holdback_tip_before_a_ledge_with_a_pit_past_it(g, monkeypatch):
    """Landing on it held back gained no coins and saved no falls."""
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g)
    assert _tick(g) is None


def test_no_holdback_tip_over_a_ledge_with_unbroken_street_under_it(g, monkeypatch):
    """Overshooting it lands you on the street: it was a third of every run, and taught nothing."""
    _clear_ahead(g, monkeypatch)
    _short_landing_ahead(g, pit=False)
    assert _tick(g) is None


def test_no_holdback_tip_before_short_ground_between_two_pits(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    x = g.sim.player.world_x
    g.sim.world.gaps += [(x + 250, x + 330), (x + 330 + _reach(g) * 0.5, x + 430 + _reach(g) * 0.5)]
    assert _tick(g) is None


def _heli_due(g, in_s):
    """The bomber up, its next bomb *in_s* seconds off."""
    heli = g.sim.heli_bomber
    heli.active, heli.appear_anim = True, 1.0
    heli.drop_timer = g.game_time - (heli.drop_interval(g.difficulty) - in_s)
    return heli


def test_the_holdback_tip_shows_before_a_bomb_drops(g, monkeypatch):
    """Up long enough before the drop to be read, and saying when: eased off long before it
    lets go, the bomb is aimed at the slower runner, and lands on you."""
    _clear_ahead(g, monkeypatch)
    _heli_due(g, g.TIP_MIN_S * 2)
    assert _tick(g) is None                                # not yet
    _heli_due(g, g.TIP_MIN_S - 1 / 60)
    assert _tick(g) == "holdback"
    action, words = g._tip_shown()
    assert action == "holdback" and words != g.TIP_TEXT["holdback"][1]
    assert g.TIP_TEXT["holdback_bomb"] == (action, words)


def _under_the_bomber(g, monkeypatch, ease_off_at):
    """A clear street at full speed, the bomber's next bomb 2 x TIP_MIN_S off, played by a runner who
    eases off *ease_off_at* frames after it drops and has not learnt the tip: (the frames the
    tip is up, the frame the bomb dropped, whether it hit)."""
    _clear_ahead(g, monkeypatch)
    sim = g.sim
    w = sim.world
    w.platforms[:] = [game.Platform(-10_000, game.GROUND_Y, 10_000_000, 100)]
    for name in ("gaps", "obstacles", "pads", "vents", "coins", "powerups", "trails"):
        getattr(w, name)[:] = []
    w.update = lambda *a, **k: None
    sim.enemy.active = False
    sim.cyber_gun.appear_time = sim.heli_bomber.appear_time = float("inf")
    for _ in range(60):                                         # up to full speed
        sim.step(1 / 60, NO_KEYS)
    heli = _heli_due(g, 2 * g.TIP_MIN_S)
    monkeypatch.setattr(g, "_retire_tip", lambda tip: None)
    up, dropped, hp = [], None, sim.player.health
    for frame in range(int(4 * g.TIP_MIN_S * 60) + game.BOMB_FALL_FRAMES):
        keys = HOLDBACK if dropped is not None and frame - dropped >= ease_off_at else NO_KEYS
        before = g._tip_snapshot()
        sim.step(1 / 60, keys)
        g._update_tips(before, keys)
        if dropped is None and heli.bombs:
            dropped = frame
        if g._tip == "holdback":
            up.append(frame)
    assert dropped is not None, "no bomb fell"
    return up, dropped, sim.player.health < hp


def test_the_bomb_tip_stays_up_while_easing_off_still_lets_it_land_ahead(g, monkeypatch, tmp_path):
    """Played: it comes up TIP_MIN_S before the drop, is still up when the bomb lets go, and
    comes down while easing off still works -- the frame after it goes, easing off is not hit."""
    up, dropped, hit = _under_the_bomber(g, monkeypatch, 1)
    assert not hit, "eased off as it dropped, and hit all the same"
    assert up[0] <= dropped - round(g.TIP_MIN_S * 60) + 1, (up[0], dropped)
    assert up == list(range(up[0], up[-1] + 1)) and up[-1] > dropped, "it went before the drop"
    assert up[-1] < dropped + game.BOMB_FALL_FRAMES
    last = up[-1] - dropped
    late = game.Game()
    late.start_game()
    late.update(1 / 60)
    assert not _under_the_bomber(late, monkeypatch, last + 1)[2], "up past the last moment easing off works"


def test_the_holdback_tip_retires_once_used(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    _rooftop_run_ahead(g)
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
    _rooftop_run_ahead(g)
    _phantom_behind(g, g.DASH_TIP_PX - 10)
    assert _tick(g) is None
    _phantom_behind(g, g.DASH_TIP_PX + 10)
    assert _tick(g) == "holdback"


def test_no_bomb_tip_with_the_phantom_close_behind(g, monkeypatch):
    _clear_ahead(g, monkeypatch)
    _heli_due(g, g.TIP_MIN_S / 2)
    _phantom_behind(g, g.DASH_TIP_PX - 10)
    assert _tick(g) is None
    _phantom_behind(g, g.DASH_TIP_PX + 10)
    assert _tick(g) == "holdback"


def test_the_holdback_tip_asks_once_a_run_for_each_place_it_is_for(g, monkeypatch):
    """Asked before every rooftop run, coin arc and bomb of a run, a player who had not yet
    used it saw it a fifth of a long run, eight times a minute."""
    _clear_ahead(g, monkeypatch)
    _rooftop_run_ahead(g)
    assert _tick(g) == "holdback"
    g.sim.world.platforms[:] = [pl for pl in g.sim.world.platforms if pl.is_ground]
    g._tip_since -= g.TIP_MIN_S
    assert _tick(g) is None                                # past it, not taken
    _rooftop_run_ahead(g)
    assert _tick(g) is None                                # not again for a rooftop run this run
    _gap_ahead(g)
    assert _tick(g) == "holdback"                          # a coin arc is asked about in its own right
    g.start_game()
    p = g.sim.player
    p.can_dash = p.can_shoot = p.can_double_jump = p.can_trap = False     # as the fixture has it
    g.update(1 / 60)
    _clear_ahead(g, monkeypatch)
    _rooftop_run_ahead(g)
    assert _tick(g) == "holdback"                          # and the next run asks again


def test_the_holdback_tip_waits_for_the_jump_tip(g, monkeypatch):
    """It was the first tip a new player ever saw, five seconds in, before being told to jump."""
    _clear_ahead(g, monkeypatch)
    g.tips_done.discard("jump")
    _rooftop_run_ahead(g)
    assert _tick(g) == "jump"


def test_the_double_jump_tip_cuts_in_front_of_the_holdback_tip(g, monkeypatch):
    """The last tip in the order: the moves the player has come first."""
    _clear_ahead(g, monkeypatch)                        # (which has the jump learnt)
    _rooftop_run_ahead(g)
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
    shell.tips_done.add("trap")             # the starter trap's own tip comes first; this is Holdback's
    shell.start_game()
    shell.update(1 / 60)
    _clear_ahead(shell, monkeypatch)
    _rooftop_run_ahead(shell)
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


def test_the_holdback_tip_ends_at_the_runner_clear_of_what_is_ahead(g, monkeypatch):
    """Centred over the runner it reached half its width ahead, over the coin arc, the roof or
    the bomb's mark it was asking about.  It is only up with the Phantom well back, so it is
    drawn behind instead; the other prompts stay centred."""
    p = g.sim.player
    g.camera.x = p.world_x - game.WIDTH / 2      # mid-screen: no edge in the way
    front = p.world_x + p.width / 2 - g.camera.x
    x, _ = g._prompt_at(400, 44, behind=True)
    assert x + 400 <= front + 1
    x, _ = g._prompt_at(400, 44)
    assert x + 400 > front                                     # centred, it reaches ahead
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda *a, behind=False: drawn.append(behind))
    g.state = game.STATE_PLAYING
    for tip in ("holdback", "jump"):
        g._tip, g._tip_since = tip, g.game_time - 1
        g._draw_tip()
    assert drawn == [True, False]


def test_the_hazard_probe_runs_on_the_real_world(g):
    assert 0 < g._hazard_ahead_px() <= g.HAZARD_AHEAD_PX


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
    words = lambda: [group[-1] for group in g._controls_hint_groups()]
    assert "DASH" not in words() and "SHOOT" not in words()
    g.sim.player.can_dash = True
    assert "DASH" in words()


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
    _rooftop_run_ahead(g)                             # would otherwise ask you to hold back
    assert _tick(g) == "vent"


# ---- the key hint along the bottom ---------------------------------------------------------
# It was on for every run for good, and never named Breakthrough.  AUTO, the default, shows
# it while a player is new and again for a while after a move is earned, then lets it go.

def test_the_key_hint_names_breakthrough(g):
    assert [("key", "B"), "BREAKTHROUGH"] in g._controls_hint_groups()


def test_the_key_hint_is_auto_by_default():
    assert game.DEFAULT_SETTINGS["controls_hint"] == "auto"


@pytest.mark.parametrize("runs, shown", [(0, True), (game.HINT_AUTO_RUNS - 1, True),
                                         (game.HINT_AUTO_RUNS, False), (40, False)])
def test_auto_shows_the_hint_while_a_player_is_new(g, runs, shown):
    g.stats["runs"] = runs
    assert (g._hint_bar_alpha() > 0) == shown


def test_auto_shows_the_hint_for_the_first_runs_only(g):
    g.stats["runs"] = game.HINT_AUTO_RUNS - 1
    assert g._hint_bar_alpha() == 1.0
    g.stats["runs"] = game.HINT_AUTO_RUNS
    assert g._hint_bar_alpha() == 0


def test_auto_fades_the_hint_out_once_a_run_is_under_way(g):
    """It stayed up for the whole of a new player's run: nine bindings across the bottom of the
    screen four minutes in.  AUTO shows it for a run's opening and takes it away."""
    g.stats["runs"] = 0
    g.sim.game_time = game.HINT_AUTO_S - game.HINT_FADE_S
    assert g._hint_bar_alpha() == 1.0
    g.sim.game_time = game.HINT_AUTO_S - game.HINT_FADE_S / 2
    assert 0 < g._hint_bar_alpha() < 1                       # fading, not cut
    g.sim.game_time = game.HINT_AUTO_S
    assert g._hint_bar_alpha() == 0
    g.sim.trap_aiming = True                                 # aiming a trap still brings it back
    assert g._hint_bar_alpha() == 1.0
    g.sim.trap_aiming = False
    g.settings["controls_hint"] = "on"                       # and ON keeps it, as it says
    assert g._hint_bar_alpha() == 1.0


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


def test_a_tip_waits_while_the_reversal_s_or_the_trap_s_word_is_up(g, monkeypatch):
    """REVERSAL!, STRIKE and BANISHED! are drawn over the runner and BLASTED BACK! beside them
    (the Phantom it is over has just been thrown off the screen), and a tip landed on each."""
    drawn = []
    monkeypatch.setattr(g, "_draw_prompt", lambda *a, behind=False: drawn.append(a))
    g.state = game.STATE_PLAYING
    g._tip, g._tip_since = "jump", g.game_time - 1
    g._draw_tip()
    assert len(drawn) == 1
    g._super_word = ("STRIKE 1!  +10", g.game_time)
    g._draw_tip()
    assert len(drawn) == 1
    g._super_word = None
    g._jam_word = ("phantom", g.game_time)
    g._draw_tip()
    assert len(drawn) == 1
    g._jam_word = ("phantom", g.game_time - g.JAM_WORD_S - 0.1)
    g._crossfire_at = ("gun", g.game_time)
    g._draw_tip()
    assert len(drawn) == 1
    g._crossfire_at = None
    g._draw_tip()
    assert len(drawn) == 2


def test_in_a_hunt_the_only_tip_is_the_hunt_s(g, monkeypatch):
    """DASH THROUGH came up under REVERSAL! HUNT IT: with the Phantom in flight, the tips about
    getting away from it say the wrong thing."""
    p = g.sim.player
    p.can_dash = True
    g.tips_done.add("jump")
    monkeypatch.setattr(g, "_hazard_ahead_px", lambda horizon=None: 100)
    assert g._tip_applies("dash")
    g.sim.hunt = 100
    assert not g._tip_applies("dash")
    assert g._tip_applies("hunt")
