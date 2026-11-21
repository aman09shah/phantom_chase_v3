"""What the game tells the player is what the game does.

The Game Guide had drifted a long way from the game it describes: continues for 100, 200 and
400 coins (they cost a revive token), spikes doing "20 damage" from 60 s (a pip, from 26 s),
a wall with a cross-hatch and a gun with a charge meter (both redrawn since), a fall that
killed outright, armour worth "+25 max HP", and nothing at all about bulkheads or B.  Where
it gives a number, the number comes from the tuning, so it cannot drift again.
"""

import re

import pytest

from phantom.headless import game


@pytest.fixture(scope="module")
def g(tmp_path_factory):
    original = game.SAVE_FILE
    game.SAVE_FILE = str(tmp_path_factory.mktemp("guide") / "save.json")
    try:
        yield game.Game()
    finally:
        game.SAVE_FILE = original


def _guide(g):
    return "\n".join(line for _, _, lines in g._get_guide_sections() for line in lines)


def test_the_guide_explains_bulkheads_and_breakthrough(g):
    text = _guide(g)
    assert "BULKHEAD" in text and "Breakthrough" in text
    assert f"{game.BREAKTHROUGH_COOLDOWN / 60:.0f} s" in text


def test_the_guide_says_what_a_fall_costs(g):
    text = _guide(g)
    assert "fall" in text.lower() and "costs a pip" in text


def test_the_guides_numbers_are_the_games(g):
    text = _guide(g)
    for said in (f"from {game.SPIKES_FROM_CHUNK * game.CHUNK_WIDTH // game.PX_PER_M} m",
                 "CYBER GUN  (from THE STACKS)", "HELI BOMBER  (from SKYWAY)", "From THE FOUNDRY it shoots too",
                 f"{game.RAGE_SPEED_MULT:g}x speed for {game.RAGE_FRAMES / 60:.0f} seconds",
                 f"stuns it for {game.FIREBALL_STUN / 60:g} seconds",
                 f"{game.SHIELD_FRAMES / 60:.0f} seconds", f"{game.SPEED_BOOST_FRAMES / 60:.0f} seconds",
                 f"{game.MAGNET_FRAMES / 60:.0f} seconds", f"{game.COYOTE_FRAMES} extra frames",
                 # the Phase Shift's mark: set from the runner's recent pace, not full speed
                 f"its last {game.PHASE_PACE_FRAMES / 60:g} s", f"{game.PHASE_PACE_FLOOR:.0%} of full speed",
                 f"{game.PHASE_MARK_FRAMES / 60:g} s later"):
        assert said in text, said


def test_the_guide_offers_only_the_modes_the_game_has(g):
    """Adaptive left in 1.9.0, and the guide had it twice: in the cast list, and a section of its own."""
    titles = " ".join(title for title, _, _ in g._get_guide_sections())
    assert "adaptive" not in (titles + _guide(g)).lower()
    for mode in game.MODES:
        assert game.MODE_INFO[mode][0] in _guide(g), mode


def test_the_shop_summary_for_armour_counts_pips():
    assert game.SHOP_SUMMARIES['armor_level'] == f"+{game.ARMOR_PIPS_PER_LEVEL} integrity pip per level"


def test_the_rage_banner_names_its_real_speed(monkeypatch):
    monkeypatch.setattr(game, "RAGE_SPEED_MULT", 3.0)
    assert game.ChaserEnemy.ability_text("RAGE BURST!")[1] == "PHANTOM SPEED x3!"


def test_the_hud_calls_the_cyber_gun_by_its_name(g):
    g.start_game()
    gun = g.sim.cyber_gun
    gun.active, gun.charge_timer = True, gun.charge_max // 2
    words = " ".join(w for w, _ in g._hud_alerts())
    assert "CYBER GUN" in words and "TURRET" not in words


def test_the_ambush_offers_only_the_moves_you_have(g):
    g.start_game()
    p = g.sim.player
    p.can_dash = p.can_shoot = False
    _, how = g._setpiece_lines('start', 'ambush')
    assert "JUMP" in how and "DASH" not in how and "SHOOT" not in how
    p.can_dash = p.can_shoot = True
    _, how = g._setpiece_lines('start', 'ambush')
    assert "DASH" in how and "SHOOT" in how


def test_the_guide_promises_no_revive_for_distance(g):
    text = _guide(g)
    assert "to earn a revive token" not in text and "Revival Potion" in text


def test_the_guide_gives_the_combos_clock(g):
    assert f"{game.COMBO_GRACE_FRAMES / 60:g} s to collect the next" in _guide(g)


def test_the_guide_gives_the_combos_tiers_and_style_from_the_constants(g, monkeypatch):
    text = _guide(g)
    for i, at in enumerate(game.COMBO_TIERS):
        assert f"x{i + 2} from {at}" in text
    assert "A hit that costs a pip ends it" in text
    monkeypatch.setattr(game, "COMBO_TIERS", (11, 22, 33, 44))
    monkeypatch.setattr(game, "COMBO_STYLE_PERFECT", 9)
    monkeypatch.setattr(game, "COMBO_STYLE_SLIP", 7)
    text = _guide(g)
    assert "x5 from 44" in text and "a perfect dash adds 9" in text and "a Phase Shift you slip 7" in text


def test_the_guide_says_from_how_far_in_the_phantom_has_phase_shift(g, monkeypatch):
    """It gave the trick's timings but not when it starts: the metres are where the Phantom is
    first given it, from the constants."""
    for level in (game.PHASE_SHIFT_FROM_LEVEL, 2):
        monkeypatch.setattr(game, "PHASE_SHIFT_FROM_LEVEL", level)
        metres = g.phase_shift_from_m()
        e = game.ChaserEnemy(0, game.GROUND_Y)
        given = lambda m: 'phase_shift' in {e._next_trick(int(m * game.PX_PER_M / game.DIFFICULTY_STEP_PX), None)
                                            for _ in range(len(e.ABILITY_CYCLE))}
        assert given(metres) and not given(metres - 1)
        text = " ".join(_guide(g).split())
        assert f"From {metres} m: Phantom drops under the street" in text


def test_the_guide_teaches_holdback_with_the_games_full_speed(g, monkeypatch):
    """It said RIGHT / D sprints at 1.5x, typed in: the runner is at full speed by itself now,
    and the number it gives for that comes from the tuning."""
    controls = next(lines for title, _, lines in g._get_guide_sections() if title == "CONTROLS")
    assert any(line.startswith("LEFT / A") and "Holdback" in line for line in controls)
    assert any("left" in line and "holdback" in line.lower() for line in controls if "CONTROLLER" in line
               or line.startswith(" "))
    monkeypatch.setattr(game, "FULL_SPEED_MULT", 1.25)
    assert "1.25x" in "\n".join(next(lines for title, _, lines in g._get_guide_sections() if title == "CONTROLS"))


def test_the_guide_does_not_send_holdback_to_a_pad(g):
    """Holdback onto a launch pad lands fewer rooftops than full speed: the guide said to hold back
    to line one up."""
    controls = next(lines for title, _, lines in g._get_guide_sections() if title == "CONTROLS")
    start = next(i for i, line in enumerate(controls) if line.startswith("LEFT / A"))
    block = [controls[start]]
    for line in controls[start + 1:]:
        if not line.startswith(" "):
            break
        block.append(line)
    assert len(block) > 1
    assert not any(re.search(r"(?<![\w-])pads?\b", line.lower()) for line in block), block


def test_the_guide_says_what_a_district_pays_and_how_many_feats_there_are(g):
    text = _guide(g)
    assert "pip back" not in text and f"{game.district_coins(1)} for the second" in text
    assert f"FEATS: {len(game.unlocks.FEATS)} long goals" in text
