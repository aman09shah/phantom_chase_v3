# Shop prices, 2026-10-23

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
| Neural Blaster Lv 2 / Lv 3 | 700 / 1,400 | 1.0 / 2.1 | 4.2 / 8.5 |
| Phase Dash Lv 2 (Aero) / Lv 3 | 700 / 1,400 | 1.0 / 2.1 | 4.2 / 8.5 |
| Anti-Grav Boots Lv 2 (Jet Boots) / Lv 3 (more fuel) | 700 / 1,400 | 1.0 / 2.1 | 4.2 / 8.5 |
| Reinforced Armor Lv 1-4 | 700 / 1,400 / 2,800 / 5,600 | 1.0 / 2.1 / 4.2 / 8.4 | 4.2 / 8.5 / 17 / 34 |
| Revival Potion Lv 1-3 | 700 / 1,400 / 2,800 | 1.0 / 2.1 / 4.2 | 4.2 / 8.5 / 17 |
| Coin Magnet+ | 700 | 1.0 | 4.2 |
| Score Multiplier | 10,000 | 15.0 | 60.6 |
| Spare Pip / Spare Revive (one run) | 350 / 500 | 0.5 / 0.7 | 2.1 / 3.0 |
| Skins | 1,500 - 7,000 | 2.2 - 10.5 | 9 - 42 |
| **All upgrades** | **32,400** | **48.6** (39.2 with missions) | 196 |
| All skins | 30,500 | 45.7 | 185 |

Before this change, every upgrade came to 2,965 coins: 4.4 of Aman's runs. Jet Boots (2026-10-23) added the
Anti-Grav Boots' two paid levels, priced as every line's are, which took the set from 30,300 (45.4 runs) to 32,400.

Coins are not worth more deeper in a run. A long run already earns in proportion to its length. A bonus for each
district would make income grow with the square of the run's length, and then no one price list could suit both a
one-minute player and a five-minute one.
