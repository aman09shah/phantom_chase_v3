"""Menus, settings, stats, continue and game over, driven through the real Game.

Every check here came out of a review of the game as a player sees it: things
that were declared but never wired up ("NEW HIGH SCORE", the damage flash),
numbers the screens got wrong, and symbols the font cannot draw.
"""

import json
import unicodedata
from itertools import pairwise
from pathlib import Path

import pytest

from phantom.headless import game

pg = game.pygame


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "menus_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


@pytest.fixture
def g(shell):
    """The shared Game, returned to a clean main menu for each test."""
    shell.total_coins = 0
    shell.high_score = 0
    shell.high_scores = dict.fromkeys(game.DIFFICULTIES, 0)
    shell.owned_abilities.clear()
    shell.settings = dict(game.DEFAULT_SETTINGS)
    shell.stats = dict(game.DEFAULT_STATS)
    shell._apply_settings()
    shell.state = game.STATE_MENU
    shell._menu_enter_time -= 99
    # What an earlier test left on the shared Game must not decide this one: a window left
    # "away" stops the CONTINUE? screen's clock, and a key pressed a moment ago by another
    # way is taken for the same press.  Both failed tests here, depending on which ran first.
    shell._window_away = False
    shell.input._last_move = None
    for menu in (shell.menu, shell.pause_menu, shell.settings_menu, shell.stats_menu):
        menu.reset_hover()
    return shell


def _key(g, menu, key):
    return menu.handle_event(pg.event.Event(pg.KEYDOWN, key=key), g.sound)


def _play(g, frames=0):
    g.start_game()
    g._countdown_start -= 10
    g.update(1 / 60)
    assert g.state == game.STATE_PLAYING
    for _ in range(frames):
        g.sim.player.health = g.sim.player.max_health
        g.update(1 / 60)


def _die(g):
    g.sim.player.health = 0
    g.update(1 / 60)
    g._dying = 0                                   # past the death moment, to the card


# ---- menus -------------------------------------------------------------------

def test_main_menu_offers_profile_and_settings(g):
    assert list(g.menu.buttons) == ["play", "friends", "challenges", "locker", "shop", "profile", "settings", "exit"]
    bottom = max(b["rect"].bottom for b in g.menu.buttons.values())
    assert bottom < game.HEIGHT - 50, "buttons must clear the stats bar"


def test_menus_work_from_the_keyboard(g):
    g.menu.restore()                               # play
    _key(g, g.menu, pg.K_DOWN)                     # friends
    _key(g, g.menu, pg.K_DOWN)                     # challenges
    _key(g, g.menu, pg.K_DOWN)                     # locker
    _key(g, g.menu, pg.K_DOWN)                     # shop
    assert g.menu.selected == "shop" and g.menu.buttons["shop"]["hover"]
    _key(g, g.menu, pg.K_RETURN)
    assert g.state == game.STATE_SHOP
    g.to_menu()
    # Coming back keeps the marker on the row that opened the screen, so the next
    # key carries on from there.  It used to be cleared, and UP wrapped to EXIT.
    assert g.menu.selected == "shop"
    _key(g, g.menu, pg.K_UP)
    assert g.menu.selected == "locker"
    g.menu.reset_hover()
    _key(g, g.menu, pg.K_UP)                       # with nothing chosen, still wraps
    assert g.menu.selected == "exit"


def test_settings_toggle_apply_and_persist(g):
    g.open_settings(game.STATE_MENU)
    g.settings_menu.activate("flash_effects")
    assert g.settings["flash_effects"] is False
    assert g.settings_menu.buttons["flash_effects"]["text"] == "FLASH EFFECTS: OFF"
    saved = json.loads(Path(game.SAVE_FILE).read_text())
    assert saved["settings"]["flash_effects"] is False
    g.settings_menu.activate("back")
    assert g.state == game.STATE_MENU


def test_sound_setting_drives_the_mixer(g):
    if not g.sound.available:
        pytest.skip("no audio device")
    g.toggle_setting("sound")
    assert g.sound.enabled is False
    g.toggle_setting("sound")
    assert g.sound.enabled is True


def test_settings_from_pause_return_to_pause_without_banking_coins(g):
    _play(g, 60)
    g.sim.player.coins = 9
    g.state = game.STATE_PAUSED
    g.pause_menu.activate("settings")
    assert g.state == game.STATE_SETTINGS
    g.settings_menu.activate("flash_effects")
    g.settings_menu.activate("back")
    assert g.state == game.STATE_PAUSED
    assert g.sim.player.coins == 9, "saving a setting must not zero the run's coin bonus"


def test_pause_draws_over_the_game(g):
    _play(g, 30)
    g.state = game.STATE_PAUSED
    g.draw()
    # The run, still there on the right of the menu's column: not wiped to the menu's backdrop
    seen = {tuple(game.screen.get_at((x, y)))[:3] for x in range(760, 1240, 40) for y in range(120, 660, 60)}
    assert len(seen) > 8 and tuple(game.MENU_BG[:3]) not in seen


def test_the_save_is_written_atomically(g):
    g._save()
    assert json.loads(Path(game.SAVE_FILE).read_text())["high_score"] == g.high_score
    assert not Path(game.SAVE_FILE + ".tmp").exists()


# ---- continue ----------------------------------------------------------------

def test_revival_potions_start_a_run_with_revive_tokens(g):
    g.owned_abilities["consumables"] = {"revival_potion": 2}
    g.start_game()
    assert g.revives == 2


def test_no_distance_earns_a_revive_token(g):
    """Tokens come from Revival Potions only: the free one at 150 m is gone."""
    _play(g)
    assert g.revives == 0
    for metres in (150, 400, 1000):
        g.sim.player.world_x = game.SPAWN_X + metres * game.PX_PER_M
        g.update(1 / 60)
        assert g.revives == 0
    assert not hasattr(game, "REVIVE_EARN_M")


def test_without_a_token_death_ends_the_run(g):
    _play(g)
    _die(g)
    assert g.state == game.STATE_GAME_OVER


def test_continuing_spends_a_token_and_never_coins(g):
    g.total_coins = 1000
    _play(g, 120)
    g.revives = 1
    g.sim.player.coins = g.sim.player.coins_collected = 150
    g.update(1 / 60)
    before = g.sim.score
    _die(g)
    assert g.state == game.STATE_CONTINUE
    g._continue_revive()
    g.update(1 / 60)
    assert g.revives == 0 and g.total_coins == 1000
    assert g.sim.player.coins == 150
    assert g.sim.score >= before


def test_the_countdown_ring_stays_put_and_clear_of_the_bar(g):
    """Its centre once moved with its own pulse, down into the timer bar."""
    centres = {g._continue_ring(t / 10)[0] for t in range(60)}
    assert len(centres) == 1
    (_, y), = centres
    biggest = max(g._continue_ring(t / 10)[1] for t in range(60))
    assert y + biggest < g.CONTINUE_BAR_Y - 10
    assert y - biggest > 140 + 80                       # below the CONTINUE? title


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_the_countdown_digit_sits_in_the_middle_of_its_ring(g, monkeypatch, scale):
    """Placed by the top of its line box, a digit sat high: the box has room for accents.

    Measured on the drawn screen, by the digit's own bright pixels.  At 1.5 (a 1080p
    screen) the digit once sat low and right: the text's ink rect, already in game
    coordinates, was scaled down a second time."""
    from phantom_chase import render, sprites
    _play(g, 60)
    render.clear_caches(); sprites.clear_caches()
    game.gfx.set_scale(scale)
    monkeypatch.setattr(game, "screen", game.gfx.surface((game.WIDTH, game.HEIGHT)))
    try:
        _check_countdown_digit(g)
    finally:
        render.clear_caches(); sprites.clear_caches()
        game.gfx.set_scale(1.0)


def _check_countdown_digit(g):
    g.state, g.revives = game.STATE_CONTINUE, 1
    (cx, cy), _ = g._continue_ring(0)
    s = game.gfx.scale
    for remaining in (9.5, 6.5, 2.5):                  # green, yellow and red digits
        g.continue_timer = remaining
        g.draw()
        lit = [(x, y) for x in range(int((cx - 60) * s), int((cx + 60) * s))
               for y in range(int((cy - 70) * s), int((cy + 70) * s))
               if max(game.screen.get_at((x, y))[:3]) > 230]
        xs, ys = [x for x, _ in lit], [y for _, y in lit]
        mid_x, mid_y = (min(xs) + max(xs)) / 2 / s, (min(ys) + max(ys)) / 2 / s
        assert abs(mid_x - cx) <= 3 and abs(mid_y - cy) <= 3, (remaining, mid_x, mid_y)


# ---- game over -------------------------------------------------------------------

def test_new_high_score_is_announced_and_stats_recorded(g):
    g.high_score = 10
    _play(g, 300)
    g.sim.player.coins = 0
    _die(g)
    assert g.state == game.STATE_GAME_OVER
    assert g._new_high_score is True
    assert g.high_score == g.score
    assert g.stats["runs"] == 1 and g.stats["best_distance_m"] > 0
    g.draw()
    assert set(g._gameover_buttons) == {"again", "menu"}

    _play(g, 10)                                   # a worse run
    _die(g)
    assert g._new_high_score is False
    assert g.stats["runs"] == 2


def test_game_over_score_is_the_sum_it_shows_and_held_coins_add_nothing(g):
    _play(g, 120)
    g.sim.player.coins = 40
    before = g.sim.score
    _die(g)
    b = g._breakdown
    assert g.score == b["distance"] + b["coins"]
    assert g.score - before < 50, "coins held at death used to add 500 each"
    g.draw()


# ---- scoring ------------------------------------------------------------------

def test_a_combo_is_coins_in_a_row_and_a_miss_starts_its_clock(g):
    _play(g)
    sim, p = g.sim, g.sim.player
    sim.world.coins.clear()
    gained = []
    first = game.COMBO_TIERS[0]
    for _ in range(first + 2):
        sim.world.coins.append(game.Coin(p.world_x, p.y - p.height // 2))
        before = p.coin_points
        g.update(1 / 60)
        gained.append(p.coin_points - before)
    assert p.combo == first + 2
    assert gained == [game.COIN_POINTS] * (first - 1) + [2 * game.COIN_POINTS] * 3
    sim.world.coins.append(game.Coin(p.world_x - game.COMBO_MISS_PX - 10, 0))   # behind, out of reach
    g.update(1 / 60)
    assert p.combo == first + 2 and p.combo_grace > 0   # one miss no longer ends it: the clock starts
    for _ in range(game.COMBO_GRACE_FRAMES // 2):
        g.update(1 / 60)
    sim.world.coins.append(game.Coin(p.world_x, p.y - p.height // 2))
    g.update(1 / 60)
    assert p.combo == first + 3 and p.combo_grace == 0  # a coin in time keeps it going
    sim.world.coins.append(game.Coin(p.world_x - game.COMBO_MISS_PX - 10, 0))
    for _ in range(game.COMBO_GRACE_FRAMES + 2):
        g.update(1 / 60)
    assert p.combo == 0 and p.best_combo == first + 3   # the clock ran out (tests/test_combo.py sizes it)


def test_distance_is_most_of_a_clean_runs_score():
    player = game.Player()
    player.distance = 1000 * game.PX_PER_M
    player.coin_points = 125 * game.COIN_POINTS           # every grid coin over 1000 m
    b = game.score_breakdown(player, {})
    assert b["distance"] > b["coins"]


def test_the_distance_row_adds_up_as_it_is_written():
    """The card said "502 m x 10" beside 5,024: points came from fractional metres."""
    player = game.Player()
    player.distance = 502.4 * game.PX_PER_M
    b = game.score_breakdown(player, {})
    assert b["distance"] == 502 * game.POINTS_PER_M


def test_an_old_save_keeps_its_high_score_apart(tmp_path, monkeypatch):
    save = tmp_path / "old_rules.json"
    save.write_text(json.dumps({"high_score": 250_000, "total_coins": 10}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    old = game.Game()
    assert (old.high_score, old.legacy_high_score, old.total_coins) == (0, 250_000, 10)
    old._save()
    again = game.Game()
    assert (again.high_score, again.legacy_high_score) == (0, 250_000)


def test_play_again_starts_a_new_run_at_once(g):
    _play(g, 10)
    _die(g)
    g.draw()
    g._handle_game_over_click(g._gameover_buttons["again"].center)
    assert g.state == game.STATE_PLAYING and g.sim.game_time == 0


def test_r_on_game_over_is_an_instant_retry(g):
    _play(g, 10)
    _die(g)
    g.handle_event(_keydown(pg.K_r))
    assert g.state == game.STATE_PLAYING and g.sim.game_time == 0


def test_the_jump_key_retries_and_escape_leaves(g):
    """SPACE went to the menu: a player still mashing jump as the card came up lost the retry."""
    _play(g, 10)
    _die(g)
    g.handle_event(_keydown(pg.K_SPACE))
    assert g.state == game.STATE_PLAYING and g.sim.game_time == 0
    _die(g)
    g.handle_event(_keydown(pg.K_ESCAPE))
    assert g.state == game.STATE_MENU
    _play(g, 10)
    _die(g)
    g.input.last_device = "keyboard"
    g.draw()
    assert g.GAMEOVER_KEYS["again"] == "SPACE", "the card names the key that retries"


# Aman, 15 November: the card's buttons could not be reached with LEFT / RIGHT or a pad's stick.

def test_left_and_right_move_between_the_card_s_buttons_and_enter_takes_the_one_lit(g):
    _play(g, 10)
    _die(g)
    assert g._gameover_focus == "again"
    g.handle_event(_keydown(pg.K_RIGHT))
    assert g._gameover_focus == "menu"
    g.handle_event(_keydown(pg.K_LEFT))
    assert g._gameover_focus == "again"
    g.handle_event(_keydown(pg.K_d))
    g.handle_event(_keydown(pg.K_RETURN))
    assert g.state == game.STATE_MENU


def test_a_pad_s_stick_moves_along_the_card_and_a_takes_it(g):
    _play(g, 10)
    _die(g)
    g.handle_event(pg.event.Event(pg.JOYAXISMOTION, joy=0, instance_id=0, axis=0, value=1.0))
    assert g._gameover_focus == "menu"
    g.handle_event(pg.event.Event(pg.JOYAXISMOTION, joy=0, instance_id=0, axis=0, value=0.0))
    g.handle_event(pg.event.Event(pg.JOYAXISMOTION, joy=0, instance_id=0, axis=0, value=-1.0))
    assert g._gameover_focus == "again"
    g.handle_event(pg.event.Event(pg.JOYBUTTONDOWN, joy=0, instance_id=0, button=0))
    assert g.state == game.STATE_PLAYING and g.sim.game_time == 0


def test_the_card_lights_the_button_in_focus(g, monkeypatch):
    _play(g, 10)
    _die(g)
    g.handle_event(_keydown(pg.K_RIGHT))
    lit = []
    monkeypatch.setattr(g, "_draw_card_action", lambda r, text, key, accent, hot: lit.append((text, hot)))
    monkeypatch.setattr(game, "mouse_pos", lambda: (-1, -1))
    g.draw()
    assert lit == [("PLAY AGAIN", False), ("MAIN MENU", True)]


# ---- starting, pausing and continuing ---------------------------------------------

def _keydown(key):
    return pg.event.Event(pg.KEYDOWN, key=key, mod=0, unicode="", scancode=0)


def test_a_new_run_moves_from_its_first_frame(g):
    g.start_game()
    assert g.state == game.STATE_PLAYING
    start = g.sim.player.distance
    for _ in range(30):
        g.update(1 / 60)
    assert g.sim.player.distance > start


def test_the_pause_menu_restart_is_instant_too(g):
    _play(g, 30)
    g.restart_game()
    assert g.state == game.STATE_PLAYING and g.sim.game_time == 0


def test_unpausing_counts_down_over_a_frozen_world(g):
    _play(g, 30)
    g.handle_event(_keydown(pg.K_ESCAPE))
    assert g.state == game.STATE_PAUSED
    g.handle_event(_keydown(pg.K_ESCAPE))
    assert g.state == game.STATE_COUNTDOWN
    frame = g.sim.frame
    g.update(1 / 60)
    assert g.sim.frame == frame
    g._countdown_start -= 10
    g.update(1 / 60)
    assert g.state == game.STATE_PLAYING


def test_a_continue_resumes_through_the_countdown(g):
    _play(g, 30)
    g.revives = 1
    _die(g)
    assert g.state == game.STATE_CONTINUE
    g._continue_revive()
    assert g.state == game.STATE_COUNTDOWN


def _runner_pixels(g):
    """How many pixels around the runner change when it is drawn: 0 means it is not on screen."""
    cam = g.camera.get_x()
    box = game.pygame.Rect(int(g.sim.player.world_x - cam) - 40, int(g.sim.player.y) - 90, 80, 100)
    shots = []
    for hide in (False, True):
        g._draw_game(hide_player=hide)
        shots.append([game.screen.get_at((x, y))[:3] for x in range(box.left, box.right, 2)
                      for y in range(box.top, box.bottom, 2)])
    return sum(a != b for a, b in zip(*shots))


def test_a_revived_runner_is_on_screen_through_the_countdown(g):
    """Invincible and frozen on the blink's hidden half, it was missing for the whole 3-2-1."""
    _play(g, 30)
    g.revives = 1
    _die(g)
    g._continue_revive()
    assert g.state == game.STATE_COUNTDOWN
    assert g.sim.player.invincible % 4 < 2          # where the blink hides it
    assert _runner_pixels(g) > 40, "GET READY over a street with nobody on it"


def test_a_hit_flash_does_not_freeze_over_the_countdown(g):
    """The world stops stepping, so the flash stopped fading: the 3-2-1 played tinted red."""
    _play(g, 30)
    g._begin_countdown()
    g.damage_flash = 0
    g._draw_game()
    clear = game.screen.get_at((640, 300))[:3]
    g.damage_flash = 12
    g._draw_game()
    assert game.screen.get_at((640, 300))[:3] == clear


def test_the_chase_cue_shows_over_a_new_run_and_then_goes(g):
    g.start_game()
    g.draw()
    assert 0 <= g.game_time < g.RUN_CUE_S
    for _ in range(int(g.RUN_CUE_S * 60) + 2):
        g.update(1 / 60)
    assert g.game_time >= g.RUN_CUE_S
    g.draw()


def test_stats_screen_renders(g):
    g.open_stats()
    g.draw()
    g.handle_event(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=g._strip_back.center))
    assert g.state == game.STATE_MENU


# ---- feedback -----------------------------------------------------------------------

def test_taking_damage_flashes_the_screen(g):
    _play(g, 30)
    enemy, player = g.sim.enemy, g.sim.player
    hp = player.health
    for _ in range(120):
        enemy.world_x, enemy.y, enemy.stunned, enemy.attack_cooldown = player.world_x, player.y, 0, 0
        player.invincible = 0
        g.update(1 / 60)
        if player.health < hp:
            break
    assert player.health < hp
    assert g.damage_flash > 0


def test_every_character_the_game_draws_exists_in_its_font():
    font = pg.font.Font(None, 52)
    box = pg.image.tobytes(font.render("", True, (255, 255, 255)), "RGBA")
    missing = set()
    for line in Path(game.__file__).read_text(encoding="utf-8").splitlines():
        code = line.strip()
        if code.startswith("#") or "set_caption" in code:
            continue                               # the window title is drawn by the OS
        for ch in code:
            if ord(ch) > 127 and pg.image.tobytes(font.render(ch, True, (255, 255, 255)), "RGBA") == box:
                missing.add(ch)
    assert not missing, ", ".join(f"{c} {unicodedata.name(c, '?')}" for c in sorted(missing))


def _menus(g):
    return {"main": g.menu, "pause": g.pause_menu, "settings": g.settings_menu,
            "stats": g.stats_menu, "controls": g.controls_menu}


def _labels(g, menu, key, btn):
    if menu is g.settings_menu and key in game.SETTING_LABELS:
        return [f"{game.SETTING_LABELS[key]}: {state}" for state in ("ON", "OFF")]
    return [btn["text"]]


def test_every_menu_label_fits_its_button(g):
    """A label that does not fit its row is clipped, as Settings twice was.

    Measured at the size the row is lettered at (MenuSystem.label_px) and with the
    value beside it, where a setting has one: the two must not meet."""
    mono = g.menu._menu_cache()['label']
    for name, menu in _menus(g).items():
        for key, btn in menu.buttons.items():
            rect = btn["rect"]
            for text in _labels(g, menu, key, btn):
                label, value = game.MenuSystem.split_label(text)
                words = game.MenuSystem.row_text(label, game.MenuSystem.label_px(rect), game.WHITE)
                room = rect.width - 34 - 14
                if value is not None:
                    room -= mono.size(value)[0] + 18 + (18 if btn["adjust"] else 0)
                assert words.get_width() <= room, (
                    f"{name}/{key}: {text!r} is {words.get_width()}px wide with {room}px for it")
                assert words.get_height() <= rect.height, (
                    f"{name}/{key}: {text!r} stands {words.get_height()}px in a {rect.height}px row")


def test_no_menu_row_lands_on_another_one_or_on_its_title(g):
    """The settings list used to open at y=128, inside a title that ends at 133.

    Thirteen rows at a 42px step in a 38px box also left a 4px gutter, which read as
    one slab rather than as a list.  Both are layout arithmetic, so both are checked
    as arithmetic rather than by looking at it.
    """
    title_bottom = 80 + g.menu.font_lg.get_height()
    for name, menu in _menus(g).items():
        rows = sorted((b["rect"] for b in menu.buttons.values() if not b["hidden"]),
                      key=lambda r: r.top)
        if not rows:
            continue                            # a heading only: its BACK is in the key strip
        if name != "main":                      # the main menu's title is beside its list
            assert rows[0].top >= title_bottom, (name, rows[0].top, title_bottom)
        for above, below in pairwise(rows):
            assert below.top >= above.bottom + 5, (name, above, below)
        assert rows[-1].bottom <= game.HEIGHT - 8, (name, rows[-1])


def test_the_stats_screen_clears_the_back_button(g):
    """The old list ran its twelfth row straight through BACK; nothing may now -- and BACK is
    in the key strip along the bottom now, under its rule."""
    g.open_stats()
    g.draw()
    back = g._strip_back.move(0, -14)                    # the strip's rule sits 14px over its words
    from phantom_chase import stats_view
    for rect in (stats_view.TILES_RECT, stats_view.CHART_RECT, stats_view.ENDINGS_RECT,
                 stats_view.STRIP_RECT):
        assert rect.bottom <= back.top - 8, rect
        assert rect.left >= 0 and rect.right <= game.WIDTH


def test_the_menu_points_at_what_you_last_chose(g):
    """Open a screen, come back, and the marker is still on the row that opened it.

    Clearing it sent the next arrow key to the top of the list: choose SHOP, come
    back, press down, and you were on DAILY RUN rather than on STATS.
    """
    g.menu.activate("profile")
    assert g.state == game.STATE_STATS
    g.to_menu()
    assert g.state == game.STATE_MENU
    assert g.menu.selected == "profile"
    assert g.menu.buttons["profile"]["hover"]
    assert not any(b["hover"] for key, b in g.menu.buttons.items() if key != "profile")
    # ...and the next keypress carries on from there rather than from the top
    _key(g, g.menu, pg.K_DOWN)
    assert g.menu.selected == "settings"


def test_a_last_choice_that_is_no_longer_there_goes_back_to_the_first_row(g):
    g.menu.last_used = "exit"
    g.menu.buttons["exit"]["hidden"] = True
    try:
        g.menu.restore()
        assert g.menu.selected == "play"
    finally:
        g.menu.buttons["exit"]["hidden"] = False
    g.menu.last_used = "no_such_button"
    g.menu.restore()
    assert g.menu.selected == "play"


def _press(g, key):
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=key, mod=0, unicode="", scancode=0))


def test_enter_on_the_menu_the_intro_leaves_takes_play(g):
    g.menu.last_used = None
    g._finish_intro()
    g._menu_enter_time -= 99
    _press(g, pg.K_RETURN)
    assert g.state == game.STATE_MODES


@pytest.mark.parametrize("tutorial", [False, True])
def test_enter_on_a_fresh_pause_resumes(g, tutorial):
    """...even when the last pause was left on another row: ENTER must not leave the run."""
    if tutorial:
        g.start_tutorial()
    else:
        _play(g)
    try:
        for leave in ("resume", list(g._pause_menu_now().buttons)[-1]):
            g._pause_menu_now().select(leave)
            g.state = game.STATE_PLAYING
            _press(g, pg.K_ESCAPE)
            assert g.state == game.STATE_PAUSED
            _press(g, pg.K_RETURN)
            assert g.state == game.STATE_COUNTDOWN
    finally:
        g.leave_tutorial()


def test_losing_the_window_pauses_on_resume(g):
    _play(g)
    g.pause_menu.select("menu")
    g.handle_event(pg.event.Event(next(iter(g.WINDOW_AWAY))))
    assert (g.state, g.pause_menu.selected) == (game.STATE_PAUSED, "resume")


def test_settings_closed_mid_run_come_back_to_their_own_row(g):
    _play(g)
    _press(g, pg.K_ESCAPE)
    g.pause_menu.select("settings")
    _press(g, pg.K_RETURN)
    _press(g, pg.K_ESCAPE)
    assert (g.state, g.pause_menu.selected) == (game.STATE_PAUSED, "settings")


def test_pausing_never_loads_the_menus_city(g, monkeypatch):
    """The pause menu built the whole city to twitch eyes nobody could see, and a run died of
    "Out of memory" doing it."""
    def no_memory(*_a, **_k):
        raise pg.error("Out of memory")
    monkeypatch.setattr(game, "MenuCity", no_memory)
    _play(g)
    _press(g, pg.K_ESCAPE)
    g.draw()
    for _ in range(3):
        _press(g, pg.K_DOWN)                       # the last of them is SETTINGS
        g.draw()
    _press(g, pg.K_RETURN)
    assert g.state == game.STATE_SETTINGS
    for _ in range(2):
        _press(g, pg.K_DOWN)
        g.draw()

def test_the_best_perfect_dash_run_is_kept_and_only_beaten_upwards(g):
    # The game's hardest move was a lifetime tally shown nowhere; a per-run best
    # gives it something to chase, like the coin combo already has.
    g.start_game()
    g.run_stats['perfect'] = 4
    g._record_run()
    assert g.stats['best_perfect_run'] == 4
    g.start_game()
    g.run_stats['perfect'] = 2
    g._record_run()
    assert g.stats['best_perfect_run'] == 4          # a worse run does not lower it
    g.start_game()
    g.run_stats['perfect'] = 7
    g._record_run()
    assert g.stats['best_perfect_run'] == 7


def test_a_save_from_before_the_perfect_dash_best_still_opens(g, tmp_path):
    # Old saves have no 'best_perfect_run' key; the stats screen must not KeyError.
    del g.stats['best_perfect_run']
    g.stats = {**game.DEFAULT_STATS, **g.stats}
    g.open_stats()
    g.draw()
    assert g.stats['best_perfect_run'] == 0


# ---- the window losing focus --------------------------------------------------------------
# Alt-tab, a notification that takes focus, or minimising, and the run went on without
# the player in it: they came back to a death, or to a continue prompt that had run out.

@pytest.mark.parametrize("kind", ["WINDOWFOCUSLOST", "WINDOWMINIMIZED"])
def test_losing_the_window_pauses_a_run(g, kind):
    _play(g, 5)
    g.handle_event(pg.event.Event(getattr(pg, kind)))
    assert g.state == game.STATE_PAUSED


def test_losing_the_window_during_the_countdown_pauses_it(g):
    _play(g, 5)
    g.state = game.STATE_PAUSED
    g.resume_game()
    assert g.state == game.STATE_COUNTDOWN
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
    assert g.state == game.STATE_PAUSED


def test_coming_back_to_the_window_does_not_resume_by_itself(g):
    _play(g, 5)
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSGAINED))
    assert g.state == game.STATE_PAUSED, "the player resumes, through the countdown, when ready"


def test_losing_the_window_outside_a_run_changes_nothing(g):
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
    assert g.state == game.STATE_MENU
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSGAINED))


def test_the_continue_prompt_waits_while_the_window_is_away(g):
    _play(g, 5)
    g.state, g.continue_timer = game.STATE_CONTINUE, 5.0
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
    for _ in range(60 * 8):
        g.update(1 / 60)
    assert g.state == game.STATE_CONTINUE and g.continue_timer == 5.0
    g.handle_event(pg.event.Event(pg.WINDOWFOCUSGAINED))
    g.update(1 / 60)
    assert g.continue_timer < 5.0


# Aman, 15 November: the CONTINUE? screen's YES / NO could not be reached with LEFT / RIGHT either.

def _continue_screen(g):
    _play(g, 10)
    g.revives = 1
    _die(g)
    assert g.state == game.STATE_CONTINUE


def test_left_and_right_move_between_yes_and_no_and_enter_takes_the_one_lit(g):
    _continue_screen(g)
    assert g._continue_focus == "yes"
    g.handle_event(_keydown(pg.K_RIGHT))
    assert g._continue_focus == "no"
    g.handle_event(_keydown(pg.K_RETURN))
    assert g.state == game.STATE_GAME_OVER and g.revives == 1


def test_a_pad_s_stick_reaches_no_and_back_and_a_takes_yes(g):
    _continue_screen(g)
    stick = lambda v: g.handle_event(pg.event.Event(pg.JOYAXISMOTION, joy=0, instance_id=0, axis=0, value=v))
    stick(1.0)
    assert g._continue_focus == "no"
    stick(0.0)
    stick(-1.0)
    assert g._continue_focus == "yes"
    g.handle_event(pg.event.Event(pg.JOYBUTTONDOWN, joy=0, instance_id=0, button=0))
    _settle(g, game.Game.REVIVE_SPEND_S + 0.05)          # the potion breaks, then the run goes on
    assert g.revives == 0 and g.state != game.STATE_GAME_OVER


def test_the_continue_screen_lights_the_option_in_focus(g, monkeypatch):
    _continue_screen(g)
    g.handle_event(_keydown(pg.K_d))
    lit = []
    monkeypatch.setattr(g, "_draw_card_action", lambda r, text, key, accent, hot: lit.append((text, hot)))
    monkeypatch.setattr(game, "mouse_pos", lambda: (-1, -1))
    g.draw()
    assert lit == [("YES", False), ("NO", True)]


# The CONTINUE? screen shows the revive tokens as potions, and YES shatters the one it spends
# before the run resumes (visuals group 1, item 22).

def _settle(g, seconds):
    for _ in range(int(round(seconds * 60))):
        g.update(1 / 60)


def test_yes_shatters_the_potion_first_and_the_run_resumes_after(g):
    _continue_screen(g)
    g.handle_event(_keydown(pg.K_y))
    assert g.state == game.STATE_CONTINUE and g.revives == 1      # the potion is breaking
    assert g.continue_potions() == 1
    _settle(g, game.Game.REVIVE_SPEND_S / 2)
    assert g.state == game.STATE_CONTINUE
    _settle(g, game.Game.REVIVE_SPEND_S / 2 + 0.05)
    assert g.state == game.STATE_COUNTDOWN and g.revives == 0


def test_the_offer_does_not_run_out_while_the_potion_breaks(g):
    _continue_screen(g)
    g.continue_timer = 0.05
    g.handle_event(_keydown(pg.K_y))
    _settle(g, game.Game.REVIVE_SPEND_S + 0.05)
    assert g.state == game.STATE_COUNTDOWN


def test_no_cannot_take_back_a_yes(g):
    _continue_screen(g)
    g.handle_event(_keydown(pg.K_y))
    g.handle_event(_keydown(pg.K_n))
    _settle(g, game.Game.REVIVE_SPEND_S + 0.05)
    assert g.state == game.STATE_COUNTDOWN and g.revives == 0


def test_the_potions_drawn_are_never_fewer_than_none(g):
    g.revives = -1
    assert g.continue_potions() == 0


def test_a_volume_s_slider_follows_the_mouse_until_it_is_let_go(g):
    m, bar = g.settings_menu, game.MenuSystem.slider_rect(g.settings_menu.buttons['music_volume']['rect'])
    send = lambda kind, x, y=bar.centery, **k: m.handle_event(game.pygame.event.Event(kind, pos=(x, y), **k))       # noqa: E731
    send(game.pygame.MOUSEBUTTONDOWN, bar.x + bar.w * 0.52, button=1)
    assert g.settings['music_volume'] == 50 and m.buttons['music_volume']['text'].endswith("50%")
    send(game.pygame.MOUSEMOTION, bar.right + 200, bar.centery + 90)         # past its end, and off its row
    assert g.settings['music_volume'] == 100
    send(game.pygame.MOUSEMOTION, bar.x - 50)
    assert g.settings['music_volume'] == 0
    send(game.pygame.MOUSEBUTTONUP, bar.x, button=1)
    send(game.pygame.MOUSEMOTION, bar.right)
    assert g.settings['music_volume'] == 0
    g.settings['music_volume'] = 75                                     # a save from when a step was 25
    g._apply_settings()
    send(game.pygame.MOUSEBUTTONDOWN, bar.x + bar.w * 0.8, button=1)
    assert g.settings['music_volume'] == 80 and type(g.settings['music_volume']) is int
