"""The in-run HUD (phantom_chase/hud.py, direction A "Console"): what it shows, where, and how often it flashes.

The HUD is drawn from a State the game fills each frame (Game._hud_state) and returns a Layout of
what it put where; these tests read both, and the pixels where a rate or a clear zone is the point.
"""

import math
from itertools import pairwise

import pytest

from phantom.headless import game
from phantom_chase import hud, tuning

pg = game.pygame
STEP = 1 / 60


class FakePad:
    """A raw joystick with Xbox numbering (as in tests/test_pad.py)."""

    def __init__(self, name="Xbox Controller"):
        self._name, self.buttons, self.axes, self.hat = name, set(), [0.0] * 6, (0, 0)

    def get_name(self): return self._name
    def get_numbuttons(self): return 12
    def get_button(self, i): return i in self.buttons
    def get_numhats(self): return 1
    def get_hat(self, i): return self.hat
    def get_numaxes(self): return 6
    def get_axis(self, i): return self.axes[i]


@pytest.fixture
def g(monkeypatch, tmp_path):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    shell = game.Game()
    shell.owned_abilities["dash"] = 1
    shell.start_game()
    shell.input.last_device = 'keyboard'
    return shell


def draw(g, t=0.0, now=None):
    """Draw the HUD alone on a black screen, at game time *now*; the Layout it reports."""
    if now is not None:
        g.game_time = now
    game.screen.fill((0, 0, 0))
    g._draw_hud(t)
    return g._hud_layout


def at(x, y):
    return game.screen.get_at((game.gfx.px(x), game.gfx.px(y)))[:3]


def texts(layout):
    return {name: words for name, words, _, _ in layout.texts}


# ---- the moves it names ---------------------------------------------------------------------
# By name, not by key (tests/test_hud_move_names.py): a rebinding changes nothing on the HUD.

@pytest.mark.parametrize("key, cap", [(pg.K_LSHIFT, "SHIFT"), (pg.K_RSHIFT, "R SHIFT"), (pg.K_LCTRL, "CTRL"),
                                      (pg.K_RALT, "R ALT"), (pg.K_RETURN, "ENTER"), (pg.K_b, "B"),
                                      (pg.K_LEFT, "LEFT"), (pg.K_SPACE, "SPACE")])
def test_short_key_names_are_the_ones_printed_on_the_keys(key, cap):
    """LEFT SHIFT where a keyboard says SHIFT: Aman asked for the short names (the trap's hint
    uses them).  Only the left/right twins and RETURN shorten; an arrow keeps its name."""
    assert game.short_key_label(key) == cap


def test_without_the_dash_there_is_no_dash_row(g):
    g.player.can_dash = False
    layout = draw(g)
    assert 'dash_key' not in texts(layout) and 'bt_key' in texts(layout)
    assert 'dash' not in layout.blocks


# ---- the numbers it is built from -------------------------------------------------------------

def _blocks(cooldown, block_s):
    return round(cooldown / (game.FPS * block_s))


def test_the_gauges_have_a_block_per_stretch_of_the_recharge_from_the_constants(g, monkeypatch):
    """The dash's blocks are its own recharge's, at the level it is played at: a starter dash's
    5 s reads longer than the 3 s the shop's next level brings."""
    layout = draw(g)
    assert layout.blocks['dash'] == _blocks(game.DASH_COOLDOWN_STARTER, game.HUD_DASH_BLOCK_S)
    assert layout.blocks['bt'] == _blocks(game.BREAKTHROUGH_COOLDOWN, game.HUD_BREAKTHROUGH_BLOCK_S)
    g.player.dash_cooldown_max = 240
    monkeypatch.setattr(game, "BREAKTHROUGH_COOLDOWN", 900)
    layout = draw(g)
    assert layout.blocks['dash'] == _blocks(240, game.HUD_DASH_BLOCK_S) == 8
    assert layout.blocks['bt'] == _blocks(900, game.HUD_BREAKTHROUGH_BLOCK_S) == 15


def test_the_combo_ring_is_the_grace_clock(g, monkeypatch):
    p = g.player
    p.combo, p.combo_grace = 14, game.COMBO_GRACE_FRAMES // 2
    assert g._hud_state().combo_clock == pytest.approx(0.5, abs=0.01)
    p.combo_grace = 0                                   # no miss: nothing is running out
    assert g._hud_state().combo_clock == 1.0
    monkeypatch.setattr(game, "COMBO_GRACE_FRAMES", 1000)
    p.combo_grace = 250
    assert g._hud_state().combo_clock == pytest.approx(0.25)


def test_the_pips_are_the_runner_s_integrity(g):
    p = g.player
    p.max_health, p.health = 11, 4
    st = g._hud_state()
    assert (st.pips, st.max_pips) == (4, 11)
    assert len(draw(g).pip_rects) == 11


def test_holdback_lights_the_gauges_by_as_much_as_it_speeds_them(g, monkeypatch):
    p = g.player
    p.dash_cooldown, p.dash_cooldown_now, p.breakthrough_cooldown = 90, 180, 300
    for amount in (0.0, 0.5, 1.0):
        p.catching_breath = amount
        st = g._hud_state()
        assert st.hold == amount
        assert st.hold_rate == pytest.approx(1 + (game.HOLDBACK_RECHARGE_MULT - 1) * amount)
    monkeypatch.setattr(game, "HOLDBACK_RECHARGE_MULT", 1.0)   # if it sped nothing, nothing would light
    assert g._hud_state().hold == 0
    # (that the gauges burn brighter and halo by as much: tests/test_catch_your_breath.py)


# ---- where it may draw ------------------------------------------------------------------------

def test_the_heli_clearance_comes_from_where_the_drone_flies():
    assert hud.HELI_CLEAR_X == tuning.HELI_SCREEN_X + tuning.HELI_DRIFT_PX + tuning.HUD_HELI_MARGIN_PX
    assert hud.HELI_BOTTOM == tuning.HUD_HELI_BOTTOM_PX


def _busy(g):
    """Everything at once: a long coin count mid-pickup, every power-up, both threats, a combo."""
    p = g.player
    p.coins = 999_998
    draw(g, now=1.0)
    p.coins = 999_999
    p.shield_timer, p.speed_boost_timer, p.magnet_timer = 300, 200, 500
    p.combo, p.combo_grace = 47, 60
    g.revives = 3
    gun = g.sim.cyber_gun
    gun.active, gun.charge_timer = True, gun.charge_max // 2
    heli = g.sim.heli_bomber
    heli.active = True
    heli.drop_timer = g.game_time - heli.drop_interval(g.difficulty) + 1.5


def test_nothing_is_drawn_where_the_heli_bomber_flies(g):
    _busy(g)
    zone = pg.Rect(tuning.HELI_SCREEN_X - tuning.HELI_DRIFT_PX, 0,
                   hud.HELI_CLEAR_X - (tuning.HELI_SCREEN_X - tuning.HELI_DRIFT_PX), hud.HELI_BOTTOM)
    for now in (1.0, 1.05, 1.15, 1.3, 1.6):
        layout = draw(g, now=now)
        assert any(name.startswith('chip') for name in layout.rects)
        lit = [(x, y) for x in range(zone.left, zone.right, 2) for y in range(zone.top, zone.bottom, 2)
               if at(x, y) != (0, 0, 0)]
        assert not lit, (now, lit[:5])


# ---- every text fits its plate ----------------------------------------------------------------

def _fits(layout):
    bad = [(name, words, ink, plate) for name, words, ink, plate in layout.texts if not plate.contains(ink)]
    assert not bad, bad


@pytest.mark.parametrize("case", ["plain", "ten_pips", "sixteen_pips", "six_digit_coins", "ten_digit_coins",
                                  "right_shift", "print_screen", "longest_key_name", "combo_x5", "combo_x100",
                                  "threats", "daily_and_revives", "pad"])
def test_every_text_fits_its_plate(g, monkeypatch, case):
    p = g.player
    if case == "ten_pips":
        p.max_health, p.health = 11, 7
    elif case == "sixteen_pips":
        p.max_health, p.health = 16, 16
    elif case == "six_digit_coins":
        p.coins = 999_999
    elif case == "ten_digit_coins":                       # past any real run: the count shrinks to fit
        p.coins = 9_999_999_999
    elif case == "right_shift":
        g.input.bindings['dash'] = pg.K_RSHIFT
    elif case == "print_screen":
        g.input.bindings['dash'] = pg.K_PRINTSCREEN
    elif case == "longest_key_name":                        # the longest name pygame has for a key
        g.input.bindings['dash'] = max((getattr(pg, k) for k in dir(pg) if k.startswith("K_")),
                                       key=lambda key: len(game.key_label(key)))
    elif case == "combo_x5":
        p.combo = game.COMBO_TIERS[-1] + 777          # the real top tier, with a long count
        assert game.combo_multiplier(p.combo) == game.COMBO_MAX_MULT == 5
    elif case == "combo_x100":
        monkeypatch.setattr(game, "COMBO_TIERS", tuple(range(1, 100)))
        p.combo = 7777
        assert game.combo_multiplier(p.combo) == 100
    elif case == "threats":
        _busy(g)
    elif case == "daily_and_revives":
        g.revives = 12
        monkeypatch.setattr(g, "ranked", True)
        monkeypatch.setattr(g, "ghost_gap_m", lambda: -1234.0)
    elif case == "pad":
        g.input.joysticks[1] = FakePad("PS5 Controller")
        g.input.last_device = 'pad'
    layout = draw(g, now=g.game_time + 0.1)
    _fits(layout)
    for pip in layout.pip_rects:
        assert layout.rects['left'].contains(pip)
    if case == "combo_x5":
        assert texts(layout)['combo_mult'] == "x5"
    coins = next(ink for name, _, ink, _ in layout.texts if name == 'coins')
    icon = layout.rects['coin_icon']
    assert layout.rects['coins'].contains(icon) and not icon.colliderect(coins)


# ---- the coin pickup ------------------------------------------------------------------------

def _pick_up(g, n=1):
    """*n* coins picked up in the world just ahead of the runner, as SimCore collects them."""
    p = g.player
    for _ in range(n):
        coin = game.Coin(p.world_x + 20, p.y - p.height // 2)
        coin.collected = True
        g.world.coins.append(coin)
        p.coins += 1
    return coin


def test_a_coin_picked_up_flies_from_the_street_into_the_counter_and_counts_as_it_lands(g):
    p = g.player
    p.coins = 40
    draw(g, now=1.0)
    coin = _pick_up(g)
    layout = draw(g, now=1.0)
    (x0, y0, u0), = g.coin_flights()
    assert u0 == 0 and abs(x0 - (coin.x - g.camera.x)) < 1        # it leaves from where it was picked up
    assert abs(y0 - coin.y) <= 5                                # (bobbing, as the street drew it)
    assert texts(layout)['coins'] == "40"                       # not counted while it is in the air
    icon = layout.rects['coin_icon']
    gaps = []
    for now in (1.0, 1.0 + game.Game.COIN_FLY_S * 0.5, 1.0 + game.Game.COIN_FLY_S * 0.9):
        draw(g, now=now)
        (x, y, _), = g.coin_flights()
        gaps.append(math.hypot(icon.centerx - x, icon.centery - y))
    assert gaps[0] > gaps[1] > gaps[2]                          # towards the counter...
    layout = draw(g, now=1.0 + game.Game.COIN_FLY_S + 0.01)
    assert g.coin_flights() == [] and texts(layout)['coins'] == "41"   # ...where it counts
    layout = draw(g, now=1.0 + game.Game.COIN_FLY_S + 0.1)
    assert layout.pulse > 1.0                                   # and the count pulses as it lands
    layout = draw(g, now=1.0 + game.Game.COIN_FLY_S + 1.0)
    assert layout.pulse == 1.0


def test_a_coin_counted_without_a_flight_counts_at_once(g):
    p = g.player
    p.coins = 40
    draw(g, now=1.0)
    p.coins = 45                                                # not off the street: nothing to fly
    assert texts(draw(g, now=1.0))['coins'] == "45"


def test_a_coin_noticed_only_once_it_is_off_the_screen_counts_without_flying(g):
    """The world stepped without drawing (a capture, a hitch): a coin long left behind is not
    flown in from off the left edge, over the HUD."""
    p = g.player
    p.coins = 40
    draw(g, now=1.0)
    coin = _pick_up(g)
    coin.x = g.camera.x - 400
    layout = draw(g, now=1.0)
    assert g.coin_flights() == [] and texts(layout)['coins'] == "41"


def test_a_magnet_s_stream_of_coins_pulses_at_most_three_times_a_second_and_ends_on_the_total(g):
    p = g.player
    draw(g, now=1.0)
    starts, last = 0, None
    for i in range(120):                                        # a coin every frame for 2 s
        _pick_up(g)
        layout = draw(g, now=1.0 + i * STEP)
        if layout.moments.coin_age == 0:
            starts += 1
            assert last is None or i * STEP - last >= 1 / tuning.HUD_MAX_FLASH_HZ - 1e-9
            last = i * STEP
    assert 2 <= starts <= 2 * tuning.HUD_MAX_FLASH_HZ
    layout = draw(g, now=1.0 + 120 * STEP + game.Game.COIN_FLY_S)
    assert g.coin_flights() == [] and texts(layout)['coins'] == f"{p.coins:,}"


# ---- flashing ---------------------------------------------------------------------------------

def _rises(values, threshold):
    """How many times *values* goes from at or under *threshold* to over it."""
    return sum(1 for a, b in pairwise(values) if a <= threshold < b)


def test_a_pip_lost_flashes_once(g):
    p = g.player
    p.health = p.max_health
    draw(g, now=1.0)
    p.health -= 1
    lost = None
    whites = []
    for i in range(90):
        layout = draw(g, t=1.0 + i * STEP, now=1.0 + i * STEP)
        lost = layout.pip_rects[int(p.health)]
        whites.append(min(at(*lost.center)))
    assert whites[0] > 230                                      # it flashes...
    assert _rises([0] + whites, 230) == 1                       # ...once


def test_the_last_pip_pulses_under_three_times_a_second(g):
    p = g.player
    p.health = 1
    draw(g, now=1.0)
    values = []
    for i in range(120):
        layout = draw(g, t=i * STEP, now=1.0)
        values.append(at(*layout.pip_rects[0].center)[1])
    mid = (max(values) + min(values)) / 2
    assert max(values) > min(values)
    assert _rises(values, mid) <= 2 * tuning.HUD_MAX_FLASH_HZ


def _bomb_in(g, secs):
    heli = g.sim.heli_bomber
    heli.active = True
    heli.drop_timer = g.game_time - heli.drop_interval(g.difficulty) + secs


def test_a_threat_chip_is_steady_until_its_last_two_seconds_then_blinks_at_two_hertz(g):
    g.game_time = 50.0

    def edge_over_a_second(secs):
        _bomb_in(g, secs)
        values = []
        for i in range(60):
            layout = draw(g, t=i * STEP)
            chip = layout.rects['chip_bomb']
            values.append(sum(at(chip.centerx, chip.top + 1)))
        return values

    early = edge_over_a_second(4.0)
    assert len(set(early)) == 1                                 # more than 2 s to go: no blinking
    late = edge_over_a_second(1.5)
    assert _rises(late + late[:1], (max(late) + min(late)) / 2) == tuning.HUD_THREAT_BLINK_HZ


def test_a_threat_s_ring_fills_as_it_comes(g):
    g.game_time = 50.0
    fills = []
    for secs in (4.5, 3.0, 1.5, 0.5):
        _bomb_in(g, secs)
        fills.append(draw(g).fills['chip_bomb'])
    assert fills == sorted(fills) and fills[0] < 0.25 and fills[-1] > 0.85
    gun = g.sim.cyber_gun
    gun.active, gun.charge_timer = True, gun.charge_max // 4
    assert abs(draw(g).fills['chip_gun'] - 0.25) < 0.02             # charging: filled as far as it has charged


# ---- everything the old HUD said is still said ------------------------------------------------

def test_the_mode_revives_and_the_daily_gap_are_on_the_strip(g, monkeypatch):
    g.revives = 2
    words = texts(draw(g))
    assert words['tag_0'] == game.MODE_INFO[g.settings['mode']][0]
    assert "REVIVE x2" in words.values()
    monkeypatch.setattr(g, "ranked", True)
    monkeypatch.setattr(g, "ghost_gap_m", lambda: 12.4)
    words = texts(draw(g))
    assert words['tag_0'] == "DAILY" and "+12 m vs best" in words.values() and "REVIVE x2" in words.values()
    monkeypatch.setattr(g, "ghost_gap_m", lambda: -3.0)
    assert "-3 m vs best" in texts(draw(g)).values()


def test_the_centre_is_distance_and_score_and_the_tutorial_s_section(g):
    words = texts(draw(g))
    big, small = g._hud_centre()
    assert (words['centre_big'], words['centre_small']) == (big, small)
    g.start_tutorial()
    g._tutorial_card = (0, 'start', g.game_time - g.TUTORIAL_CARD_S - 1)     # the card has named it and gone
    words = texts(draw(g))
    assert words['centre_big'] == game.tut.COURSE[0].title and words['tag_0'] == "TUTORIAL"


def test_every_power_up_and_threat_has_a_chip(g):
    _busy(g)
    layout = draw(g, now=g.game_time)
    for kind in ('shield', 'speed', 'magnet', 'gun', 'bomb'):
        assert f'chip_{kind}' in layout.rects, kind
    gun = g.sim.cyber_gun
    pct = int(gun.charge_timer / gun.charge_max * 100)
    words = texts(layout)
    for e in g._hud_effects():                                  # each threat's name and its figure
        if e.threat:
            assert words[f'chip_{e.kind}_label'] == e.label and words[f'chip_{e.kind}_detail'] == e.figure()
    assert words['chip_gun_detail'] == f"{pct}%"
    alerts = " ".join(w for w, _ in g._hud_alerts())             # the same, as the old lines
    assert "SHIELD 6s" in alerts and f"! CYBER GUN CHARGING {pct}%" in alerts and "! BOMB 2s" in alerts


def test_the_combo_shows_its_count_its_multiplier_and_the_way_to_the_next(g):
    p = g.player
    lo, hi = game.COMBO_TIERS[0], game.COMBO_TIERS[1]
    p.combo = lo + 7
    layout = draw(g)
    words = texts(layout)
    assert words['combo_mult'] == "x2" and words['combo_count'] == f"{lo + 7}"
    assert g._hud_state().combo_next == pytest.approx(7 / (hi - lo))
    p.combo = game.COMBO_TIERS[-1] + 3
    assert g._hud_state().combo_next is None                   # at the top there is no next


# ---- the seam for what is coming ------------------------------------------------------------

def test_a_slot_widens_the_status_plate_and_sits_inside_it(g):
    st = g._hud_state()
    st.slots = ()                                       # the starter trap's slot, taken out
    plain = hud.draw(game.screen, st, hud.Moments(), 0.0)
    st.slots = (hud.Slot("TRAP", 0.5, (150, 150, 180)),)
    slotted = hud.draw(game.screen, st, hud.Moments(), 0.0)
    assert slotted.rects['left'].w > plain.rects['left'].w
    assert slotted.rects['left'].contains(slotted.rects['slot_0'])
    _fits(slotted)
    assert [slot.label for slot in g._hud_state().slots] == ["TRAP"]   # the starter trap fills one (test_trap.py)


# ---- the Phantom's banner keeps clear of it ---------------------------------------------------

ABILITIES = ["STEALTH MODE!", "RAGE BURST!", "PHASE SHIFT!"]
BAND = (game.ChaserEnemy.BANNER_Y + game.ChaserEnemy.BANNER_LINE_Y[0],
        game.ChaserEnemy.BANNER_Y + game.ChaserEnemy.BANNER_H)


@pytest.mark.parametrize("announce", ABILITIES)
def test_the_phantom_s_banner_is_never_written_over_the_hud(g, announce):
    """Its band runs through the rows the chips sit in: with two power-ups and both threats up,
    STEALTH MODE's words were written through them (the review's frames, 10 November)."""
    _busy(g)
    layout = draw(g, now=1.6)
    words = game.ChaserEnemy.banner_box(announce, hud.clear_span(layout, *BAND))
    over = [name for name, rect in layout.rects.items() if rect.colliderect(words)]
    assert not over, (announce, words, over)
    assert words.top >= game.ChaserEnemy.BANNER_Y and words.w > 200     # in its band, and still read
    _, sizes = game.ChaserEnemy.banner_fit(announce, hud.clear_span(layout, *BAND))
    assert min(sizes) > game.ChaserEnemy.BANNER_MIN_SIZE


@pytest.mark.parametrize("announce", ABILITIES)
def test_with_no_chips_up_the_banner_is_full_size_across_the_middle(g, announce):
    layout = draw(g, now=1.0)
    span = hud.clear_span(layout, *BAND)
    cx, sizes = game.ChaserEnemy.banner_fit(announce, span)
    assert cx == game.WIDTH // 2
    assert tuple(sizes) == game.ChaserEnemy.BANNER_SIZES[:len(sizes)]
    assert game.ChaserEnemy.banner_fit(announce, None) == (cx, sizes)       # as with no HUD drawn at all


def test_the_game_hands_the_banner_the_span_the_hud_leaves(g):
    _busy(g)
    layout = draw(g, now=1.6)
    g._resolve_banner()
    assert g.enemy.banner_span == hud.clear_span(layout, *BAND)
    assert g.enemy.banner_span[1] < layout.rects['chip_magnet'].left
