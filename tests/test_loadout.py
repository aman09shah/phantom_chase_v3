"""What a loadout comes to in numbers, and the shop's promise that those are the numbers."""

import re

import pytest

from phantom.headless import game
from phantom.runner import make_sim
from phantom.seeding import set_seed
from phantom_chase import loadout, tuning


def _stat(abilities, label):
    return next(s for s in loadout.stats(abilities) if s.label == label)


def _sim(abilities):
    set_seed(0)
    sim = make_sim(dict(abilities))
    sim.reset()
    return sim


LOADOUTS = [
    {},
    {"shoot": 1, "dash": 1, "double_jump": 1, "trap": 1},                    # a new player's: STARTER_LOADOUT
    {"shoot": 2, "dash": 2},
    {"shoot": 4, "dash": 4, "double_jump": 1, "trap": 3, "armor_level": 4, "revival_potion": 3,
     "magnet_upgrade": 1},
    {"armor_level": 2, "dash": 4, "double_jump": 1, "perk": "ironclad"},     # a save from when perks were sold
    {"double_jump": 2}, {"double_jump": 3}, {"double_jump": True},          # Jet Boots, and a save from before levels
    {"shoot": 3, "dash": 3, "trap": 2},
]


@pytest.mark.parametrize("abilities", LOADOUTS)
def test_the_numbers_shown_are_the_numbers_played_with(abilities):
    """The shop derives these; the run derives them again.  They have to agree."""
    sim, shown = _sim(abilities), {s.label: s.value for s in loadout.stats(abilities)}
    player = sim.player
    assert shown["INTEGRITY PIPS"] == player.max_health
    assert shown["DOUBLE JUMP"] == player.can_double_jump
    assert shown.get("JET FUEL", 0) == player.jet_fuel_max
    if "DASH RECHARGE" in shown:
        assert shown["DASH RECHARGE"] == player.dash_cooldown_max
    if "BLASTER RECHARGE" in shown:
        assert shown["BLASTER RECHARGE"] == player.fireball_cooldown_max
        assert shown["BLASTER CHARGES"] == player.charges_max
        assert shown["BLASTER STUN"] == min(tuning.BLASTER_STUN_CAP, player.fireball_stun          # a full
                                            + (player.charges_max - 1) * tuning.FIREBALL_STUN_BURST)  # magazine stacked
    if "AERO DASH" in shown:
        assert shown["AERO DASH"] == player.aero_dash
    assert ("TRAP RECHARGE" in shown) == player.can_trap
    if "TRAP RECHARGE" in shown:
        assert shown["TRAP RECHARGE"] == sim.trap_charge.full
        assert shown["TRAP JAM"] == sim.trap_jam_frames


def test_a_move_you_do_not_own_is_not_described():
    labels = {s.label for s in loadout.stats({})}
    assert "BLASTER RECHARGE" not in labels and "DASH RECHARGE" not in labels
    assert "TRAP RECHARGE" not in labels


def _moved(before, after):
    return {c.label: c for c in loadout.compare(before, after)}


def test_buying_a_level_moves_exactly_what_it_says():
    first = _moved({"shoot": 1}, {"shoot": 2})
    assert (first["BLASTER RECHARGE"].was, first["BLASTER RECHARGE"].now) == ("4.0 s", "2.5 s")
    assert (first["BLASTER STUN"].was, first["BLASTER STUN"].now) == ("1.0 s", "1.5 s")
    double = _moved({"shoot": 2}, {"shoot": 3})
    assert set(double) == {"BLASTER CHARGES", "BLASTER STUN"}
    assert (double["BLASTER CHARGES"].was, double["BLASTER CHARGES"].now,
            double["BLASTER CHARGES"].direction) == ("1 charge", "2 charges", 1)
    stun = _moved({"shoot": 3}, {"shoot": 4})["BLASTER STUN"]
    assert (stun.was, stun.now, stun.direction) == ("2.5 s", "3.0 s", 1)        # a full magazine stacked, to the cap
    dash = _moved({"dash": 1}, {"dash": 2})["DASH RECHARGE"]
    assert (dash.was, dash.now, dash.direction) == ("5.0 s", "3.0 s", 1)
    aero = _moved({"dash": 2}, {"dash": 3})
    assert list(aero) == ["AERO DASH"]
    trap = _moved({"trap": 1}, {"trap": 2})
    assert list(trap) == ["TRAP RECHARGE"] and (trap["TRAP RECHARGE"].was, trap["TRAP RECHARGE"].now) == ("25.0 s", "15.0 s")
    jam = _moved({"trap": 2}, {"trap": 3})
    assert list(jam) == ["TRAP JAM"] and (jam["TRAP JAM"].was, jam["TRAP JAM"].now) == ("5.0 s", "7.0 s")


def test_a_move_the_new_loadout_cannot_make_reads_as_lost():
    """compare() still says what a change costs, as well as what it buys."""
    lost = _moved({"dash": 1}, {})["DASH RECHARGE"]
    assert (lost.now, lost.direction, lost.now_part) == ("-", -1, 0.0)


def test_a_bar_is_fuller_when_the_stat_is_better():
    """Lower is better for a cooldown, so its bar has to fill the other way."""
    quick = _moved({"dash": 3}, {"dash": 4})["DASH RECHARGE"]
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


def test_a_cooldown_is_compared_in_frames_not_in_its_text():
    """Rounding the value before comparing would hide a change of a frame or two."""
    faster = _stat({"dash": 4}, "DASH RECHARGE")
    plain = _stat({"dash": 2}, "DASH RECHARGE")
    assert (faster.value, plain.value) == (game.DASH_COOLDOWN_FAST, game.DASH_COOLDOWN)


def test_nothing_changes_reads_as_nothing():
    assert loadout.compare({"shoot": 2}, {"shoot": 2}) == []


def test_the_shop_prose_agrees_with_the_constants():
    """The levels describe themselves in sentences with the figures in them ("3 s -> 1.8 s"),
    and those figures are the stat rows' was and now.  They were quoted here by hand, which
    checked nothing against the sentence itself."""
    for key, index in (("shoot", 1), ("shoot", 2), ("shoot", 3), ("dash", 1), ("dash", 3), ("trap", 1), ("trap", 2)):
        desc = dict((k, levels) for k, _n, _c, levels in game.SHOP_ITEMS)[key][index][1]
        pairs = re.findall(r"([\d.]+ s) -> ([\d.]+ s)", desc)
        moved = loadout.compare({key: index}, {key: index + 1})
        moved = [change for change in moved if change.now not in ("yes", "no")]   # a new move is the blurb's to say
        counted = [change for change in moved if not change.now.endswith(" s")]
        assert all(change.now in desc for change in counted), desc     # a count is said as it reads: "2 charges"
        moved = [change for change in moved if change not in counted]
        assert pairs and len(moved) == len(pairs), desc       # every figure a stat that moves, and no more
        for (was, now), change in zip(pairs, moved):
            assert change.was.replace(".0 s", " s") == was, (desc, change.was)
            assert change.now.replace(".0 s", " s") == now, (desc, change.now)


@pytest.mark.parametrize("perk", ["overclock", "featherweight", "ironclad"])
def test_a_saved_perk_changes_no_number_the_shop_shows(perk):
    """The perks are out of the game for now: one left equipped in a save reads as none."""
    plain = {"armor_level": 2, "dash": 4, "double_jump": 1}
    assert loadout.stats({**plain, "perk": perk}) == loadout.stats(plain)
