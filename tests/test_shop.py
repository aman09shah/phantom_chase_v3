"""The shop and what it sells: levels, rising prices, and what each level does."""

import json

import pytest

from phantom.headless import game
from phantom.nulls import Keys, NullParticles, NullSound
from phantom.runner import make_sim
from phantom.seeding import set_seed

pg = game.pygame


@pytest.fixture(scope="module")
def shell(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("save") / "shop_save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


@pytest.fixture
def g(shell):
    """The shared Game, in an empty shop with no coins and nothing owned."""
    shell.total_coins = 0
    shell.owned_abilities.clear()
    shell.reset_game()
    shell.continues_used = 0
    shell.open_shop()
    return shell


def _price(key, level):
    """What level *level* + 1 of *key* costs, from the table."""
    return next(levels for k, _n, _c, levels in game.SHOP_ITEMS if k == key)[level][0]


def _row(g, key):
    return next(r for r in g._all_shop_rows() if r["key"] == key)


def _top(key):
    return len(next(levels for k, _n, _c, levels in game.SHOP_ITEMS if k == key))


def _max_shelf_lines(g):
    """Every line a consumable adds to, at its top level: what puts the shelf on sale."""
    g.owned_abilities.update({adds[0]: _top(adds[0]) for *_, adds in game.CONSUMABLES if adds})


def _each_row(g):
    """(index, row) for every row of every tab, with that tab open: what a player can reach."""
    for tab, _ in game.SHOP_TABS + game.LOCKER_TABS:          # the shop's tabs and the LOCKER's
        g._open_shop_tab(tab)
        yield from enumerate(g._shop_rows())


# ---- the tabs ---------------------------------------------------------------------

def test_the_shop_and_the_locker_hold_everything_once(g):
    """The shop is ABILITIES and UPGRADES; the blaster skins are the LOCKER's."""
    _max_shelf_lines(g)
    tabs = {}
    for tab, _ in game.SHOP_TABS + game.LOCKER_TABS:
        g._open_shop_tab(tab)
        tabs[tab] = [r["key"] for r in g._shop_rows()]
    assert [t for t, _ in game.SHOP_TABS] == ["abilities", "upgrades"]
    assert tabs["abilities"] == ["shoot", "dash", "double_jump", "trap"]
    assert tabs["blasters"] == [k for k, *_ in game.BLASTER_SKINS]
    assert set(tabs["upgrades"]) == ({"armor_level", "magnet_upgrade"}
                                     | {c[0] for c in game.CONSUMABLES})
    everything = [k for keys in tabs.values() for k in keys]
    assert sorted(everything) == sorted(r["key"] for r in g._all_shop_rows())


def test_left_and_right_change_tabs_and_start_the_list_over(g):
    g._shop_selected, g._shop_scroll = 2, 0
    g._handle_shop_key(pg.K_RIGHT)
    assert g._shop_tab == "upgrades" and g._shop_selected is None
    g._handle_shop_key(pg.K_RIGHT)                      # it stops at the end rather than wrapping
    assert g._shop_tab == "upgrades"
    g._handle_shop_key(pg.K_LEFT)
    assert g._shop_tab == "abilities"


def test_clicking_a_tab_opens_it(g):
    g._handle_shop_click(g._shop_tab_rect(1).center)
    assert g._shop_tab == "upgrades"


def test_the_shop_opens_on_abilities(g):
    g._open_shop_tab("upgrades")
    g.open_shop()
    assert g._shop_tab == "abilities"


# ---- buying ------------------------------------------------------------------------

def test_a_save_from_before_levels_reads_as_level_one(g):
    g.owned_abilities.update({"shoot": True, "dash": True, "magnet_upgrade": True})
    blaster = _row(g, "shoot")
    assert blaster["label"].endswith("Lv 1/4") and blaster["price"] == _price("shoot", 1)
    assert _row(g, "magnet_upgrade")["state"] == "owned"


def test_levels_cost_more_each_time_and_stop_at_the_top(g):
    g.total_coins = 10_000
    g.owned_abilities["shoot"] = 1                     # level 1 is every player's from the start
    prices = []
    while _row(g, "shoot")["state"] == "buy":
        row = _row(g, "shoot")
        prices.append(row["price"])
        assert g._buy(row)
    assert len(prices) == 3 and prices == sorted(set(prices))
    assert g.total_coins == 10_000 - sum(prices)
    assert _row(g, "shoot")["state"] == "max"
    assert not g._buy(_row(g, "shoot"))
    assert g.owned_abilities["shoot"] == 4


def test_a_move_the_save_lacks_is_sold_from_its_starter_level(g):
    """A save is given every starter level on load; the shop never sells a move's free level."""
    assert "dash" not in g.owned_abilities
    row = _row(g, "dash")
    assert row["label"].endswith("Lv 1/4") and row["price"] == _price("dash", 1)
    g.total_coins = row["price"]
    assert g._buy(row) and g.owned_abilities["dash"] == 2


def test_progression_lasts_several_times_longer_than_it_did():
    total = sum(price or 0 for _, _, _, levels in game.SHOP_ITEMS for price, _ in levels)
    assert total > 3 * 795          # every ability and upgrade used to cost 795 coins


def test_something_is_for_sale_within_a_few_first_runs():
    # The moves themselves are earned by distance, so the shop has to offer something within
    # a few runs of a new player's (a first level costs about one of Aman's runs: test_economy).
    # (The shelf is not counted: it is on sale only once its lines are maxed.)
    cheapest = min(price for _, _, _, levels in game.SHOP_ITEMS for price, _ in levels if price)
    assert cheapest <= 3 * game.NEW_PLAYER_RUN_COINS


def test_the_shop_works_from_the_keyboard(g):
    g.total_coins = _price("shoot", 1) + 10
    g.owned_abilities["shoot"] = 1
    _max_shelf_lines(g)
    g._open_shop_tab("upgrades")                       # the longest tab, with the shelf on sale
    g._handle_shop_key(pg.K_DOWN)
    assert g._shop_selected == 0
    g._handle_shop_key(pg.K_UP)                        # wraps to the last row...
    assert g._shop_selected == len(g._shop_rows()) - 1
    assert g._shop_scroll == g._shop_max_scroll()      # ...and scrolls it into view
    g.owned_abilities.update({"shoot": 1, "dash": 1, "double_jump": 1, "trap": 1})
    g.open_shop()
    blaster = next(i for i, r in enumerate(g._shop_rows()) if r["key"] == "shoot")
    g._handle_shop_key(pg.K_DOWN)
    assert g._shop_selected == blaster
    g._handle_shop_key(pg.K_RETURN)
    assert g.owned_abilities["shoot"] == 2 and g.total_coins == 10
    g.draw()


def test_every_shop_text_fits_its_row(g):
    texts = []
    for key, name, _, levels in game.SHOP_ITEMS:
        texts.append(f"{name}   Lv {len(levels)}/{len(levels)}")
        texts += [f"Lv {i + 1}: {desc}" for i, (_, desc) in enumerate(levels)] + [levels[0][1]]
    texts += [text for _, name, desc, *_ in game.BLASTER_SKINS for text in (name, desc)]
    for _, name, desc, _, _ in game.CONSUMABLES:
        texts += [desc, f"{name}   x{game.CONSUMABLE_MAX_STOCK} ready"]
    for text in texts:
        assert g.font_sm.size(text)[0] <= 420, text     # the status column starts 440px in
    assert g.font.size("800 coins")[0] <= 170


# ---- the preview panel -------------------------------------------------------------------

def _stage_ink(g, row_index, ms):
    """How much of the preview stage a row actually puts something in, 0 to 1."""
    pygame = game.pygame
    was, game.pygame.time.get_ticks = pygame.time.get_ticks, lambda: ms
    try:
        g._shop_selected = row_index
        g.draw()
    finally:
        game.pygame.time.get_ticks = was
    stage = g._shop_stage
    lit = 0
    for x in range(stage.x + 4, stage.right - 4, 6):
        for y in range(stage.y + 4, stage.bottom - 4, 6):
            r, gr, b, _ = game.screen.get_at((x, y))
            if r + gr + b > 150:                  # brighter than the panel's own backing
                lit += 1
    return lit / ((len(range(stage.x + 4, stage.right - 4, 6))) *
                  len(range(stage.y + 4, stage.bottom - 4, 6)))


def test_no_vignette_is_an_almost_empty_stage(g):
    """Every scene has to put something across its stage, at some point in its cycle.

    This is a floor, not a judgement of composition: the thinnest scene measures about
    0.021 and the fullest about 0.058, so 0.015 catches a scene that has gone blank or
    nearly so without failing on the sparse-but-deliberate ones.  It would not have
    caught the revive tokens reading as two dots in the dark -- that took looking at
    the frames -- so a passing run here is not a claim that a scene looks right.
    Several points in the cycle are sampled because the moving ones are empty at some.
    """
    g.total_coins = 20_000
    g.owned_abilities.update({"shoot": 1, "dash": 1, "double_jump": 1, "armor_level": 2,
                              "revival_potion": 1, "perk": "overclock",
                              "owned_perks": ["overclock", "ironclad"]})
    for i, row in _each_row(g):
        best = max(_stage_ink(g, i, ms) for ms in (0, 600, 1_200, 1_900))
        assert best > 0.015, (row["key"], best)


def test_every_row_can_be_previewed(g):
    """Including the ones that cannot be bought, which still have to draw something."""
    g.total_coins = 5_000
    for i, row in _each_row(g):
        g._shop_selected = i
        g._shop_preview(row)
        g.draw()


def test_the_preview_measures_against_what_you_are_carrying(g):
    """'+1 pip' means nothing without the nine you already have."""
    g.owned_abilities.update({"armor_level": 3})
    pips = next(c for c in g._shop_preview(_row(g, "armor_level"))["changes"] if c.label == "INTEGRITY PIPS")
    per = game.ARMOR_PIPS_PER_LEVEL
    assert (pips.was, pips.now, pips.direction) == (str(game.PLAYER_PIPS + 3 * per),
                                                    str(game.PLAYER_PIPS + 4 * per), 1)


def test_the_preview_measures_a_move_from_its_starter_level(g):
    """A save that lacks a move is given its starter level, so that is what the first paid level
    is measured against: the preview showed no stat at all when the key was missing."""
    assert "shoot" not in g.owned_abilities
    moved = {c.label: c for c in g._shop_preview(_row(g, "shoot"))["changes"]}
    assert set(moved) == {"BLASTER RECHARGE", "BLASTER STUN"}
    assert moved["BLASTER RECHARGE"].was == f"{game.FIREBALL_COOLDOWN_STARTER / 60:.1f} s"


def test_a_maxed_row_promises_nothing(g):
    g.owned_abilities["magnet_upgrade"] = 1
    view = g._shop_preview(_row(g, "magnet_upgrade"))
    assert view["changes"] == [] and view["price"] is None


def test_a_consumable_says_it_is_for_one_run(g):
    g.owned_abilities["armor_level"] = 4
    view = g._shop_preview(_row(g, "spare_pip"))
    assert view["against"] == "for one run"
    pips = next(c for c in view["changes"] if c.label == "INTEGRITY PIPS")
    assert (pips.was, pips.now, pips.direction) == ("10", "11", 1)


def test_the_preview_counts_what_is_left_and_what_is_short(g):
    _max_shelf_lines(g)
    price = _row(g, "spare_pip")["price"]
    g.total_coins = 1_000 + price
    assert g._shop_preview(_row(g, "spare_pip"))["left"] == 1_000
    g.total_coins = price - 150
    assert g._shop_preview(_row(g, "spare_pip"))["left"] == -150


def test_the_figure_moves_through_its_poses(g):
    whole = sum(hold for _, hold in game.PREVIEW_POSES)
    seen = {g._preview_pose(t / 20)[0] for t in range(int(whole * 20))}
    assert seen == {pose for pose, _ in game.PREVIEW_POSES}


def test_the_pose_phase_runs_from_the_start_of_each_pose_to_its_end(g):
    """A pose held still reads as a shrug; the phase is what lets the jump leave the ground."""
    whole = sum(hold for _, hold in game.PREVIEW_POSES)
    for t in (0.0, 0.9, 1.9, 2.6, whole - 0.01):
        pose, phase = g._preview_pose(t)
        assert 0.0 <= phase < 1.0, (t, pose, phase)
    assert g._preview_pose(0.0) == (game.PREVIEW_POSES[0][0], 0.0)
    assert g._preview_pose(whole * 3)[0] == game.PREVIEW_POSES[0][0]   # it loops


# ---- consumables -----------------------------------------------------------------------

def test_a_consumable_can_be_bought_again_and_again(g):
    """The shelf is the only spend that cannot run out, so buying is never the end of it."""
    _max_shelf_lines(g)
    g.total_coins = 10_000
    row = _row(g, "spare_pip")
    price, spent = row["price"], 0
    for _ in range(game.CONSUMABLE_MAX_STOCK):
        assert g._buy(_row(g, "spare_pip"))
        spent += price
    assert g.stock("spare_pip") == game.CONSUMABLE_MAX_STOCK
    assert g.total_coins == 10_000 - spent
    assert _row(g, "spare_pip")["state"] == "max"       # ...up to what the shelf holds
    assert not g._buy(_row(g, "spare_pip"))


def test_a_spare_is_on_sale_only_once_its_line_is_maxed(g):
    """A revive for one run cost most of a revive every run for good, so until the line is full
    there is no row for it at all; at the top level it is shown, and it can be bought."""
    for key, _name, _desc, price, adds in game.CONSUMABLES:
        if adds is None:
            continue
        slot = adds[0]
        g.owned_abilities.clear()
        g.owned_abilities[slot] = _top(slot) - 1
        g.total_coins = price
        for tab, _ in game.SHOP_TABS:
            g._open_shop_tab(tab)
            assert key not in [r["key"] for r in g._shop_rows()], (key, tab)
        assert key not in [r["key"] for r in g._all_shop_rows()]
        g.owned_abilities[slot] = _top(slot)
        g._open_shop_tab("upgrades")
        row = next(r for r in g._shop_rows() if r["key"] == key)
        assert (row["state"], row["price"]) == ("buy", price)
        assert g._buy(row) and g.stock(key) == 1 and g.total_coins == 0


def test_a_run_spends_one_of_each_and_gives_the_pip_back_after(g):
    g.owned_abilities["consumables"] = {"spare_pip": 2}
    plain = g.player.max_health if g.player else 0
    g.start_game()
    assert g.stock("spare_pip") == 1 and g.loadout["armor_level"] == 1
    assert "armor_level" not in g.owned_abilities      # one run's pip is never kept
    assert g.player.max_health > plain
    g.start_game()                                     # the next run spends the last pip
    assert g.stock("spare_pip") == 0
    assert g.loadout["armor_level"] == 1
    g.start_game()                                     # ...and then the shelf is empty
    assert g.loadout == g.owned_abilities


def test_a_run_opens_by_saying_what_the_shelf_gave_it(g):
    """It said "SPARE PIP SPENT" in the warning colour: a loss, for something bought to help."""
    g.owned_abilities["consumables"] = {"spare_pip": 1}
    g.start_game()
    news = {text: colour for text, colour, _ in g._mission_news}
    assert news.get("SPARE PIP: +1 PIP THIS RUN") == game.NEON_GREEN
    assert not any("SPENT" in text for text in news)


def test_everything_on_the_shelf_can_say_what_it_gives():
    for _key, name, _desc, _price, adds in game.CONSUMABLES:
        assert adds is None or game.Game.shelf_note(name, *adds).startswith(name.upper())


def _fall(g):
    """The run ends, and CONTINUE? is answered YES."""
    g.sim.player.health = 1
    g.sim.player.invincible = 0
    g.sim.player.take_hit(1, 'spikes')
    for _ in range(600):
        g.update(1 / 60)
        if g.state == game.STATE_CONTINUE:
            g._continue_yes()
            break
    while g.state == game.STATE_CONTINUE:
        g.update(1 / 60)


def test_a_potion_is_used_up_by_the_revive_and_not_by_the_run(g):
    """It gave a revive a level in every run for good: one was drunk, and the next run had three again."""
    g.owned_abilities["consumables"] = {"revival_potion": 3}
    g.start_game()
    assert g.revives == 3 and g.stock("revival_potion") == 3     # starting a run costs none
    _fall(g)
    assert g.continues_used == 1 and g.revives == g.stock("revival_potion") == 2
    g.start_game()
    assert g.revives == 2
    assert json.load(open(game.SAVE_FILE))["abilities"]["consumables"] == {"revival_potion": 2}     # drunk in the save, too


def test_a_potion_is_on_sale_from_the_start_and_up_to_what_the_shelf_holds(g):
    g.owned_abilities.clear()
    price = next(c[3] for c in game.CONSUMABLES if c[0] == "revival_potion")
    g.total_coins = 9 * price
    for n in range(1, game.CONSUMABLE_MAX_STOCK + 1):
        assert g._buy(_row(g, "revival_potion")) and g.stock("revival_potion") == n
    assert _row(g, "revival_potion")["state"] == "max" and not g._buy(_row(g, "revival_potion"))
    assert g.total_coins == (9 - game.CONSUMABLE_MAX_STOCK) * price


def test_a_save_with_the_old_upgrade_keeps_its_revives_and_is_paid_back_the_rest(monkeypatch, tmp_path):
    save = tmp_path / "old.json"
    save.write_text(json.dumps({"score_version": game.SCORE_VERSION, "moves_earned": True, "total_coins": 100,
                                "abilities": {"revival_potion": 2, "consumables": {"spare_revive": 1, "spare_pip": 1}}}))
    monkeypatch.setattr(game, "SAVE_FILE", str(save))
    price = next(c[3] for c in game.CONSUMABLES if c[0] == "revival_potion")
    for _ in range(2):                                 # once, however often it is loaded
        g = game.Game()
        assert g.stock("revival_potion") == 3 and g.stock("spare_pip") == 1 and "revival_potion" not in g.owned_abilities
        assert g.total_coins == 100 + sum(game.REVIVAL_LEVEL_PRICES[:2]) - 2 * price


def test_nothing_from_the_shelf_reaches_the_daily_run(g):
    g.owned_abilities["consumables"] = {"spare_pip": 1, "revival_potion": 1}
    g.start_game(ranked=True)
    assert g.loadout == dict(game.DAILY_LOADOUT)
    assert g.stock("spare_pip") == 1 and g.stock("revival_potion") == 1
    assert g.revives == 0                              # a ranked run has one life
    g.start_game(ranked=False)


# ---- what the levels do ----------------------------------------------------------------

def _sim(owned):
    set_seed(0)
    sim = make_sim(owned)
    sim.reset()
    return sim


def test_each_level_reaches_the_player():
    base = _sim({"shoot": 2, "dash": 2}).player
    top = _sim({"shoot": 4, "dash": 4}).player
    assert base.fireball_cooldown_max == game.FIREBALL_COOLDOWN_MAX and not base.aero_dash
    assert top.charges_max == game.BLASTER_CHARGES_BY_LEVEL[-1] > base.charges_max
    assert top.fireball_stun == game.FIREBALL_STUN
    assert top.aero_dash and top.dash_cooldown_max == game.DASH_COOLDOWN_FAST


def test_a_dash_carries_the_player_for_its_whole_duration():
    ran, dashed = _sim({"dash": 1}), _sim({"dash": 1})
    for _ in range(game.DASH_DURATION):
        ran.step(1 / 60, Keys())
        dashed.step(1 / 60, Keys({pg.K_LSHIFT}))
    gained = dashed.player.world_x - ran.player.world_x
    # it used to be one frame of burst: about 9px
    assert gained > 2 * game.BASE_SCROLL_SPEED * (game.DASH_DURATION - 1), gained


def _height_after_a_dash_in_the_air(aero):
    player = game.Player()
    player.can_dash, player.aero_dash = True, aero
    player.y, player.on_ground = game.GROUND_Y - 200, False
    for _ in range(game.DASH_DURATION - 1):
        player.update(Keys({pg.K_LSHIFT}), [], 0, 1 / 60, NullParticles(), NullSound())
    return player.y


def test_aero_dash_holds_height_and_a_plain_dash_does_not():
    assert _height_after_a_dash_in_the_air(aero=True) == game.GROUND_Y - 200
    assert _height_after_a_dash_in_the_air(aero=False) > game.GROUND_Y - 200 + 30


def test_a_shot_stuns_for_as_long_as_it_carries():
    enemy = game.ChaserEnemy(500, game.GROUND_Y)
    fireball = game.Fireball(enemy.world_x, enemy.y - enemy.height // 2, -1)
    fireball.stun = game.FIREBALL_STUN_BURST
    assert enemy.check_hit([fireball], NullParticles(), NullSound())
    assert enemy.stunned == game.FIREBALL_STUN_BURST


def test_no_distance_hands_over_a_move():
    """The blaster used to arrive at 300 m; now a loadout without it never gets it in a run."""
    sim = _sim({})
    p = sim.player
    for metres in (60, 300, 1_000):
        p.world_x = game.SPAWN_X + metres * game.PX_PER_M
        p.distance = p.world_x - game.SPAWN_X
        sim.camera.x = p.distance
        p.y, p.vy, p.health = game.GROUND_Y - 300, 0, p.max_health
        sim.step(1 / 60, Keys())
        assert not p.can_shoot, metres


# ---- continues -----------------------------------------------------------------------------

def test_a_continue_never_touches_banked_coins(g):
    g.total_coins = 1000
    g.start_game()
    g._countdown_start -= 10
    g.update(1 / 60)
    g.revives, g.sim.player.coins = 2, 0
    g._continue_revive()
    g._continue_revive()
    assert g.total_coins == 1000 and g.continues_used == 2 and g.revives == 0
    g._continue_revive()                                    # no token: nothing happens
    assert g.continues_used == 2

@pytest.mark.parametrize("worn", ["overclock", "pink"])
def test_a_save_that_bought_a_trait_skin_keeps_it_as_a_perk(tmp_path, monkeypatch, worn):
    """...and the colour it also bought is gone, with the colours (no refund)."""
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    with open(game.SAVE_FILE, "w") as f:
        json.dump({"total_coins": 10, "abilities": {"skin": worn, "owned_skins": ["pink", "overclock", "ironclad"]}}, f)
    loaded = game.Game()
    owned = loaded.owned_abilities
    assert owned["owned_perks"] == ["overclock", "ironclad"]
    assert "owned_skins" not in owned and "skin" not in owned
    assert loaded.total_coins == 10
    assert (owned.get("perk") == "overclock") == (worn == "overclock")   # the trait carries on


# ---- the perks, taken out for now -------------------------------------------------
# Overclock, Featherweight and Ironclad were trades: a pip for a longer perfect stun, a pip
# for a faster dash, the double jump for two pips.  They are out of the game for now and
# may come back with the economy rework.  A save that bought or equipped one still holds
# its keys, untouched and unrefunded; the run reads none of them.

RETIRED_PERKS = ("overclock", "featherweight", "ironclad")


def test_the_shop_lists_no_perk(g):
    g.total_coins = 20_000
    g.owned_abilities.update({"perk": "overclock", "owned_perks": list(RETIRED_PERKS)})
    for _, row in _each_row(g):
        assert row["key"] not in RETIRED_PERKS and row["category"] != "perk", row["key"]
    assert "perks" not in {tab for tab, _ in game.SHOP_TABS}
    guide = " ".join(line for _, _, lines in g._get_guide_sections() for line in lines)
    for word in ("perk", "Perk", "Overclock", "Featherweight", "Ironclad"):
        assert word not in guide, word


def _perfect_stun(sim):
    """The stun a perfect dash lands, set up by hand: the Phantom winding up close behind."""
    p, e = sim.player, sim.enemy
    e.active, e.stunned = True, 0
    p._ready_for, p._fatigue_before = game.PERFECT_READY_FRAMES, p.dash_fatigue
    e.world_x, e.y = p.world_x - 40, p.y
    e.telegraph = "rage"
    assert sim._perfect_dash()
    return e.stunned


def _played(shell, abilities):
    shell.owned_abilities = dict(abilities)
    shell.start_game(ranked=False)
    p = shell.player
    return (int(p.max_health), p.dash_cooldown_max, p.can_double_jump, _perfect_stun(shell.sim))


@pytest.mark.parametrize("perk", RETIRED_PERKS)
def test_a_saved_equipped_perk_plays_as_no_perk(shell, perk):
    plain = {"armor_level": 2, "dash": 3, "double_jump": 1}
    assert _played(shell, {**plain, "perk": perk, "owned_perks": [perk]}) == _played(shell, plain)


def test_an_old_save_with_perks_loads_and_saves_with_nothing_lost(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "SAVE_FILE", str(tmp_path / "save.json"))
    abilities = {"armor_level": 2, "dash": 3, "double_jump": 1,
                 "perk": "featherweight", "owned_perks": ["overclock", "featherweight"],
                 "consumables": {"spare_pip": 2}}
    with open(game.SAVE_FILE, "w") as f:
        json.dump({"score_version": game.SCORE_VERSION, "high_score": 5678, "total_coins": 1234,
                   "abilities": abilities, "stats": {"runs": 7, "best_distance_m": 900},
                   "moves_earned": True}, f)
    loaded = game.Game()
    abilities = {**abilities, "dash": 4, "shoot": 1, "trap": 1}     # moved up to the starter numbering
    assert loaded.owned_abilities == abilities and loaded.total_coins == 1234     # kept, no refund
    loaded._save(bank_coins=False)
    with open(game.SAVE_FILE) as f:
        data = json.load(f)
    assert data["abilities"] == abilities
    assert (data["total_coins"], data["high_score"]) == (1234, 5678)
    assert (data["stats"]["runs"], data["stats"]["best_distance_m"]) == (7, 900)


def test_a_pad_or_the_arrows_reach_the_tabs_through_the_game(g):
    g.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT, mod=0, unicode="", scancode=0))
    assert g._shop_tab == "upgrades"
    g.input._last_move = None           # a moment later: a second press, not the first one twice (InputState.twin)
    g.handle_event(pg.event.Event(pg.JOYHATMOTION, value=(-1, 0), instance_id=0, joy=0, hat=0))
    assert g._shop_tab == "abilities"



# ---- the preview says what a thing is ------------------------------------------------

def _drawn_text(g, monkeypatch):
    seen, real = [], game.text_surface
    monkeypatch.setattr(game, "text_surface", lambda text, *a, **k: seen.append(str(text)) or real(text, *a, **k))
    return seen


def test_every_row_describes_itself(g, monkeypatch):
    """'Nothing it would change' was most of what a skin's preview said."""
    g.total_coins = 5_000
    seen = _drawn_text(g, monkeypatch)
    for i, row in _each_row(g):
        view = g._shop_preview(row)
        assert len(view["blurb"]) > 40, row["key"]
        g._shop_selected = i
        g.draw()
    assert not [t for t in seen if "Nothing it would change" in t]


def test_every_level_has_words_of_its_own(g):
    for key, count in (("dash", 4), ("shoot", 4), ("trap", 3), ("double_jump", 3)):
        levels = []
        for owned in range(1, count):                   # each level on sale, from the first paid one
            g.owned_abilities[key] = owned
            levels.append(g._shop_preview(_row(g, key))["blurb"])
        assert len(set(levels)) == count - 1, key       # Aero Dash is not the faster recharge


def test_the_words_carry_no_numbers_the_stats_already_show(g):
    """Numbers in prose drift from the constants; the rows under the words are derived."""
    import re
    for _, row in _each_row(g):
        assert not re.search(r"\d", g._shop_preview(row)["blurb"]), row["key"]


def test_the_panel_ends_where_what_it_shows_does(g):
    """It ran to the bottom of the list whatever it held, and was empty for a third of it."""
    g.total_coins = 5_000
    for i, row in _each_row(g):
        g._shop_selected = i
        g.draw()
        panel = g._shop_panel
        assert panel.h < game.SHOP_LIST_BOTTOM - game.SHOP_PANEL_TOP, row["key"]
        band = 0
        for y in range(panel.bottom - 56, panel.bottom - 6, 3):
            for x in range(panel.x + 10, panel.right - 10, 4):
                r, gr, b, _ = game.screen.get_at((x, y))
                band += r + gr + b > 300
        assert band > 0, ("an empty band at the bottom of the panel", row["key"])


# ---- the scenes show the thing being sold -------------------------------------------

def test_the_double_jump_scene_clears_a_wall_one_jump_could_not():
    G = game.Game
    peaks_single = max(G._double_jump_path(t / 100, single=True)[1] for t in range(300))
    peaks_double = max(G._double_jump_path(t / 100)[1] for t in range(300))
    assert peaks_single < G.PREVIEW_WALL_H < peaks_double


def test_the_aero_dash_scene_holds_its_height_over_the_pit():
    G = game.Game
    left, right = G.PREVIEW_PIT
    over = [G._aero_dash_path(t / 100) for t in range(300)]
    in_pit = [(x, lift) for x, lift in over if left < x < right]
    assert in_pit and min(lift for _, lift in in_pit) > 0          # never down in it
    lifts = sorted({round(lift) for x, lift in in_pit if left + 30 < x < right - 30})
    assert lifts[-1] - lifts[0] <= 2                               # level across the middle


def test_the_trap_scene_throws_a_trap_and_jams_the_phantom(g):
    """The scene shows the trap in its colour (trap.COLOUR), thrown and sprung,
    and the Phantom it jams, across its own TRAP_SCENE_S."""
    from phantom_chase import trap as tp
    pygame = game.pygame
    row = _row(g, "trap")
    g._open_shop_tab(g._shop_tab_of(row))
    g._shop_selected = [r["key"] for r in g._shop_rows()].index("trap")
    trap, red = [], []
    for i in range(8):
        ms = int(game.Game.TRAP_SCENE_S * 1000 * i / 8)
        was, pygame.time.get_ticks = pygame.time.get_ticks, lambda: ms
        try:
            g.draw()
        finally:
            pygame.time.get_ticks = was
        st = g._shop_stage
        px = [game.screen.get_at((x, y)) for x in range(st.x, st.right, 2) for y in range(st.y, st.bottom, 2)]
        trap.append(sum(1 for c in px if all(abs(a - b) < 30 for a, b in zip(c, tp.COLOUR))))
        red.append(sum(1 for c in px if c[0] > 200 and c[1] < 90 and c[2] < 90))
    assert max(trap) > min(trap) + 20 and max(red) > 20, (trap, red)


def test_the_magnet_scene_draws_its_reach_to_scale():
    inner, outer = game.Game._magnet_rings()
    assert outer / inner == pytest.approx(game.MAGNET_PULL_RADIUS_UPGRADED / game.MAGNET_PULL_RADIUS, rel=0.02)


def _red_in_stage(g, key, ms_list=(0, 400, 800, 1200, 1600, 2000)):
    pygame = game.pygame
    best = 0
    for ms in ms_list:
        was, pygame.time.get_ticks = pygame.time.get_ticks, lambda: ms
        try:
            row = _row(g, key)
            g._open_shop_tab(g._shop_tab_of(row))
            g._shop_selected = [r["key"] for r in g._shop_rows()].index(key)
            g.draw()
        finally:
            pygame.time.get_ticks = was
        s = g._shop_stage
        n = sum(1 for x in range(s.x, s.right, 3) for y in range(s.y, s.bottom, 3)
                if (lambda c: c[0] > 200 and c[1] < 90 and c[2] < 90)(game.screen.get_at((x, y))))
        best = max(best, n)
    return best


def test_the_dash_scene_goes_through_spikes(g):
    g.owned_abilities.update({"dash": 1})               # selling its first faster recharge
    assert _red_in_stage(g, "dash") > 20


def test_wall_breaker_s_scene_smashes_the_wall_and_runs_on():
    """Selling Wall Breaker, the scene shows a wall standing, then gone with the runner past it."""
    path = game.Game._wall_smash_path
    wall_left, wall_w, _ = game.Game.PREVIEW_SMASH_WALL
    before = [t / 60 for t in range(0, 120) if path(t / 60)[2] is None]
    after = [t / 60 for t in range(0, 120) if path(t / 60)[2] is not None]
    assert before and after and max(before) < min(after)        # standing, then smashed, each cycle
    assert path(min(after))[1]                                  # ...by a dash
    assert path(max(after))[0] > wall_left + wall_w             # and the runner runs on past it


def test_a_decimal_in_the_preview_reads_as_a_decimal():
    """The preview read "2.5 s -> 17 s": at 20 px the UI font tucks a full stop under the 7,
    adding 2 px, so 1.7 looked like 17.  Its figures are drawn so the point takes a visible gap."""
    with_point = game.shop_value_surface("1.7 s", game.WHITE).get_width()
    without = game.shop_value_surface("17 s", game.WHITE).get_width()
    assert with_point - without >= 5


def test_a_purchase_rings_the_till_and_a_refusal_does_not(g, monkeypatch):
    """Aman asked for a cha-ching on anything bought or upgraded: a sound of its own, not the
    power-up's pickup chirp."""
    from phantom.nulls import CountingSound
    heard = CountingSound()
    monkeypatch.setattr(g, "sound", heard)
    row = _row(g, "dash")
    assert not g._buy(row)                               # no coins: nothing rings
    assert "purchase" not in heard.counts
    g.total_coins = row["price"]
    assert g._buy(_row(g, "dash"))
    assert heard.counts.get("purchase") == 1 and "powerup" not in heard.counts
    assert "purchase" in game.SFX_NAMES
