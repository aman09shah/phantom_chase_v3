"""What a loadout comes to in numbers, and the shop's promise that those are the numbers."""

import pytest

from phantom.headless import game
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import loadout


def _stat(abilities, label):
    return next(s for s in loadout.stats(abilities) if s.label == label)


def _sim(abilities):
    set_seed(0)
    sim = make_sim(dict(abilities))
    sim.reset()
    return sim


LOADOUTS = [
    {},
    {"shoot": 1, "dash": 1},
    {"shoot": 3, "dash": 3, "double_jump": 1, "armor_level": 4, "revival_potion": 3,
     "magnet_upgrade": 1, "score_mult": 1},
    {"armor_level": 2, "dash": 3, "double_jump": 1, "skin": "overclock"},
    {"armor_level": 2, "dash": 3, "double_jump": 1, "skin": "featherweight"},
    {"armor_level": 2, "dash": 3, "double_jump": 1, "skin": "ironclad"},
]


@pytest.mark.parametrize("abilities", LOADOUTS)
def test_the_numbers_shown_are_the_numbers_played_with(abilities):
    """The shop derives these; the run derives them again.  They have to agree."""
    sim, shown = _sim(abilities), {s.label: s.value for s in loadout.stats(abilities)}
    player = sim.player
    assert shown["INTEGRITY PIPS"] == player.max_health
    assert shown["DOUBLE JUMP"] == player.can_double_jump
    assert shown["PERFECT DASH STUN"] == sim.perfect_stun_mult
    if "DASH RECHARGE" in shown:
        assert shown["DASH RECHARGE"] == player.dash_cooldown_max
    if "BLASTER RECHARGE" in shown:
        assert shown["BLASTER RECHARGE"] == player.fireball_cooldown_max
        assert shown["BLASTER STUN"] == player.fireball_stun
        assert shown["AERO DASH"] == player.aero_dash


def test_a_move_you_do_not_own_is_not_described():
    labels = {s.label for s in loadout.stats({})}
    assert "BLASTER RECHARGE" not in labels and "DASH RECHARGE" not in labels


def test_buying_a_level_moves_exactly_what_it_says():
    before = {"shoot": 1}
    assert loadout.compare(before, {"shoot": 2}) == [
        ("BLASTER RECHARGE", "2.5 s", "1.7 s", 1)]
    assert loadout.compare({"shoot": 2}, {"shoot": 3}) == [
        ("BLASTER STUN", "1.5 s", "2.5 s", 1)]


def test_a_trade_shows_both_halves():
    """A skin that buys pips with the double jump has one of each, and says so."""
    worn = {"armor_level": 4, "double_jump": 1, "skin": "overclock"}
    moved = dict((label, direction) for label, _, _, direction in
                 loadout.compare(worn, {**worn, "skin": "ironclad"}))
    assert moved["INTEGRITY PIPS"] == 1
    assert moved["DOUBLE JUMP"] == -1 and moved["PERFECT DASH STUN"] == -1


def test_a_cooldown_that_only_looks_the_same_still_counts_as_a_change():
    """Rounding the value before comparing would have hidden this one."""
    worn = {"dash": 3, "skin": "featherweight"}
    faster = _stat(worn, "DASH RECHARGE")
    plain = _stat({"dash": 3}, "DASH RECHARGE")
    assert faster.value < plain.value and faster.text != plain.text


def test_nothing_changes_reads_as_nothing():
    assert loadout.compare({"shoot": 2}, {"shoot": 2}) == []


def test_the_shop_prose_agrees_with_the_constants():
    """The levels describe themselves in sentences with the figures written in."""
    quoted = {
        ("shoot", 1): ("2.5 s", "1.7 s"),
        ("shoot", 2): ("1.5 s", "2.5 s"),
        ("dash", 2): ("2 s", "1.2 s"),
    }
    for (key, index), (was, now) in quoted.items():
        desc = dict((k, levels) for k, _n, _c, levels in game.SHOP_ITEMS)[key][index][1]
        moved = loadout.compare({key: index}, {key: index + 1})
        assert len(moved) == 1, desc
        _, shown_was, shown_now, _ = moved[0]
        assert shown_was.replace(".0 s", " s") == was, (desc, shown_was)
        assert shown_now == now, (desc, shown_now)
