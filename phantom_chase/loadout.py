"""What a loadout comes to, in numbers a player can compare.

The shop used to describe its levels in prose with the figures written into the
sentence -- "Faster recharge: 2.5 s -> 1.7 s" -- which was true, and held together by
nothing: retuning the constant left the shop saying the old number.  Everything here
is derived from the constants the simulation reads, so a stat shown in the shop is the
stat the run is played with, and :func:`stats` is checked against a real run in the
tests.

Each stat is (label, value, how it reads, whether more of it is better).  The ones a
loadout cannot use are left out: a player with no Phase Dash is not told its cooldown.
"""

import collections

from phantom_chase.tuning import (ARMOR_PIPS_PER_LEVEL, COIN_PICKUP_RADIUS,
                                  COIN_PICKUP_RADIUS_UPGRADED, DASH_COOLDOWN,
                                  DASH_COOLDOWN_FAST, FIREBALL_COOLDOWN_FAST,
                                  FIREBALL_COOLDOWN_MAX, FIREBALL_STUN, FIREBALL_STUN_LONG,
                                  MAGNET_PULL_RADIUS, MAGNET_PULL_RADIUS_UPGRADED,
                                  PLAYER_PIPS, SKIN_TRAITS)

FPS = 60

Stat = collections.namedtuple('Stat', 'label value text better_up')


def _seconds(frames):
    """How a duration reads.  The value stays in frames, which is what the game counts
    in and what a comparison has to be made on: two cooldowns that read the same to one
    decimal are still different cooldowns, and rounding first would hide the change."""
    return f"{frames / FPS:.1f} s"


def _yes_no(value):
    return "yes" if value else "no"


def stats(abilities):
    """Every number a loadout decides, in the order the shop shows them."""
    blaster = int(abilities.get('shoot', 0) or 0)
    dash = int(abilities.get('dash', 0) or 0)
    armour = int(abilities.get('armor_level', 0) or 0)
    trait = SKIN_TRAITS.get(abilities.get('skin'), {})

    pips = max(1, PLAYER_PIPS + armour * ARMOR_PIPS_PER_LEVEL + trait.get('pips', 0))
    double_jump = bool(abilities.get('double_jump')) and not trait.get('no_double_jump')
    dash_frames = DASH_COOLDOWN_FAST if dash >= 3 else DASH_COOLDOWN
    if 'dash_cooldown_mult' in trait:
        dash_frames = max(1, int(dash_frames * trait['dash_cooldown_mult']))
    magnet = bool(abilities.get('magnet_upgrade'))

    out = [Stat('INTEGRITY PIPS', pips, str(pips), True)]
    if blaster >= 1:
        recharge = FIREBALL_COOLDOWN_FAST if blaster >= 2 else FIREBALL_COOLDOWN_MAX
        stun = FIREBALL_STUN_LONG if blaster >= 3 else FIREBALL_STUN
        out.append(Stat('BLASTER RECHARGE', recharge, _seconds(recharge), False))
        out.append(Stat('BLASTER STUN', stun, _seconds(stun), True))
    if dash >= 1:
        out.append(Stat('DASH RECHARGE', dash_frames, _seconds(dash_frames), False))
        out.append(Stat('AERO DASH', dash >= 2, _yes_no(dash >= 2), True))
    out.append(Stat('DOUBLE JUMP', double_jump, _yes_no(double_jump), True))
    perfect = trait.get('perfect_stun_mult', 1.0)
    out.append(Stat('PERFECT DASH STUN', perfect, f"x{perfect:g}", True))
    revives = int(abilities.get('revival_potion', 0) or 0)
    out.append(Stat('REVIVE TOKENS', revives, str(revives), True))
    out.append(Stat('COIN PICKUP', COIN_PICKUP_RADIUS_UPGRADED if magnet else COIN_PICKUP_RADIUS,
                    f"{COIN_PICKUP_RADIUS_UPGRADED if magnet else COIN_PICKUP_RADIUS} px", True))
    out.append(Stat('COIN MAGNET', MAGNET_PULL_RADIUS_UPGRADED if magnet else MAGNET_PULL_RADIUS,
                    f"{MAGNET_PULL_RADIUS_UPGRADED if magnet else MAGNET_PULL_RADIUS} px", True))
    score = 2 if abilities.get('score_mult') else 1
    out.append(Stat('SCORE', score, f"x{score}", True))
    return out


def compare(before, after):
    """[(label, before text, after text, direction)] for every stat that moves.

    direction is +1 where the change is an improvement and -1 where it costs something,
    which is what makes a trade legible: a skin that buys two pips with the double jump
    has one of each, and saying so is the whole point of showing it before it is bought.
    """
    was = {s.label: s for s in stats(before)}
    now = {s.label: s for s in stats(after)}
    moved = []
    for label, new in now.items():
        old = was.get(label)
        if old is None or old.value == new.value:
            continue
        better = new.value > old.value if new.better_up else new.value < old.value
        moved.append((label, old.text, new.text, 1 if better else -1))
    for label, old in was.items():
        if label not in now:                       # a move the new loadout cannot make
            moved.append((label, old.text, "-", -1))
    return moved
