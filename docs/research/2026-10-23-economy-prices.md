# Shop prices, 2026-10-23 (revised 2026-10-24)

The price list in `phantom_chase/tuning.py` (`SHOP_FIRST_PRICE`, `SHOP_PRICE_GROWTH`, `level_prices`,
`SCORE_MULT_PRICE`, `SKINS`, `CONSUMABLES`), measured against what a run banks.

Income per run:
- **Aman:** 667 coins (the median of his own runs, about 5 min each), plus about 160 from missions.
- **Scripted players, 5-min runs** (`--set PLAYER_PIPS=40`): about 500, plus 161 from missions (24% of income).
- **Scripted players as they play** (`tools/sim_careers.py`, about 1 min a run): 96, plus 69 from missions over a 40-run
  career, 165 in all. In the first 5 runs it is 250 a run, and missions are 60% of it.

Per minute the two are close, at 134 and 93 coins a minute. A short run earns less, but its player is not much poorer.

| item | price | runs @ 667 (Aman) | runs @ 165 (scripted) |
|---|---:|---:|---:|
| Neural Blaster Lv 2 / Lv 3 / Lv 4 | 600 / 1,200 / 2,400 | 0.9 / 1.8 / 3.6 | 3.6 / 7.3 / 14.5 |
| Phase Dash Lv 2 / Lv 3 (Aero) / Lv 4 | 600 / 1,200 / 2,400 | 0.9 / 1.8 / 3.6 | 3.6 / 7.3 / 14.5 |
| Anti-Grav Boots Lv 2 (Jet Boots) / Lv 3 (more fuel) | 600 / 1,200 | 0.9 / 1.8 | 3.6 / 7.3 |
| Trap Lv 2 (recharge) / Lv 3 (longer jam) | 600 / 1,200 | 0.9 / 1.8 | 3.6 / 7.3 |
| Reinforced Armor Lv 1-4 | 600 / 1,200 / 2,400 / 4,800 | 0.9 / 1.8 / 3.6 / 7.2 | 3.6 / 7.3 / 14.5 / 29.1 |
| Revival Potion Lv 1-3 | 600 / 1,200 / 2,400 | 0.9 / 1.8 / 3.6 | 3.6 / 7.3 / 14.5 |
| Coin Magnet+ | 600 | 0.9 | 3.6 |
| Score Multiplier | 10,000 | 15.0 | 60.6 |
| Spare Pip / Spare Revive (one run) | 350 / 500 | 0.5 / 0.7 | 2.1 / 3.0 |
| Skins | 1,500 - 7,000 | 2.2 - 10.5 | 9 - 42 |
| **All upgrades** | **35,800** | **53.7** | 217 |
| All skins | 30,500 | 45.7 | 185 |

Before this change, every upgrade came to 2,965 coins: 4.4 of Aman's runs. Jet Boots (2026-10-23) added the
Anti-Grav Boots' two paid levels, priced as every line's are, which took the set from 30,300 (45.4 runs) to 32,400.

**2026-10-24, every move from the first run.** Moves are no longer earned by distance: the double jump, Phase
Dash, Neural Blaster and trap are owned from run one, the dash, blaster and trap at a weaker free level 1, and what
was level 1 is now the first paid level. That gave the dash and blaster lines a third paid level and the trap a line
of its own (two paid levels), which at a first price of 700 took every upgrade to 40,100 coins, 60.1 of Aman's runs:
past the 40-60 the shop is built for (`tests/test_economy.py`). `SHOP_FIRST_PRICE` came down to 600, which keeps it
within "about a run" (0.9 of 667) and brings every upgrade to 35,800, 53.7 runs. Saves keep every level they
bought, read one up on the dash, blaster and trap. The scripted players' income per run rises with the newcomer ease
on the Rookie (a first run banks ~120 coins where it banked ~82 without it), which has not been re-measured into the
165 a run above.

Coins are not worth more deeper in a run. A long run already earns in proportion to its length. A bonus for each
district would make income grow with the square of the run's length, and then no one price list could suit both a
one-minute player and a five-minute one.
