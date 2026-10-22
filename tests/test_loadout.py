"""What a loadout comes to in numbers, and the shop's promise that those are the numbers."""

import re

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
    {"armor_level": 2, "dash": 3, "double_jump": 1, "perk": "overclock"},
    {"armor_level": 2, "dash": 3, "double_jump": 1, "perk": "featherweight"},
    {"armor_level": 2, "dash": 3, "double_jump": 1, "perk": "ironclad"},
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


def _moved(before, after):
    return {c.label: c for c in loadout.compare(before, after)}


def test_buying_a_level_moves_exactly_what_it_says():
    recharge = _moved({"shoot": 1}, {"shoot": 2})["BLASTER RECHARGE"]
    assert (recharge.was, recharge.now, recharge.direction) == ("2.5 s", "1.7 s", 1)
    stun = _moved({"shoot": 2}, {"shoot": 3})["BLASTER STUN"]
    assert (stun.was, stun.now, stun.direction) == ("1.5 s", "2.5 s", 1)


def test_a_trade_shows_both_halves():
    """A skin that buys pips with the double jump has one of each, and says so."""
    worn = {"armor_level": 4, "double_jump": 1, "perk": "overclock"}
    moved = _moved(worn, {**worn, "perk": "ironclad"})
    assert moved["INTEGRITY PIPS"].direction == 1
    assert moved["DOUBLE JUMP"].direction == -1
    assert moved["PERFECT DASH STUN"].direction == -1


def test_a_bar_is_fuller_when_the_stat_is_better():
    """Lower is better for a cooldown, so its bar has to fill the other way."""
    quick = _moved({"dash": 2}, {"dash": 3})["DASH RECHARGE"]
    assert quick.now_part > quick.was_part and quick.direction == 1
    pips = _moved({"armor_level": 1}, {"armor_level": 2})["INTEGRITY PIPS"]
    assert pips.now_part > pips.was_part
    for change in (quick, pips):
        assert 0.0 <= change.was_part <= 1.0 and 0.0 <= change.now_part <= 1.0


def test_every_stat_has_a_length_it_can_be_drawn_at():
    """A bar with no scale would be drawn empty, and silently."""
    for abilities in LOADOUTS:
        for stat in loadout.stats(abilities):
            assert stat.label in loadout.FULL, stat.label


def test_a_cooldown_that_only_looks_the_same_still_counts_as_a_change():
    """Rounding the value before comparing would have hidden this one."""
    worn = {"dash": 3, "perk": "featherweight"}
    faster = _stat(worn, "DASH RECHARGE")
    plain = _stat({"dash": 3}, "DASH RECHARGE")
    assert faster.value < plain.value and faster.text != plain.text


def test_nothing_changes_reads_as_nothing():
    assert loadout.compare({"shoot": 2}, {"shoot": 2}) == []


def test_the_shop_prose_agrees_with_the_constants():
    """The levels describe themselves in sentences with the figures in them ("3 s -> 1.8 s"),
    and those figures are the stat rows' was and now.  They were quoted here by hand, which
    checked nothing against the sentence itself."""
    for key, index in (("shoot", 1), ("shoot", 2), ("dash", 2)):
        desc = dict((k, levels) for k, _n, _c, levels in game.SHOP_ITEMS)[key][index][1]
        was, now = re.search(r"([\d.]+ s) -> ([\d.]+ s)", desc).groups()
        moved = loadout.compare({key: index}, {key: index + 1})
        assert len(moved) == 1, desc
        assert moved[0].was.replace(".0 s", " s") == was, (desc, moved[0].was)
        assert moved[0].now.replace(".0 s", " s") == now, (desc, moved[0].now)
