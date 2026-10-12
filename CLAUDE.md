# Phantom Chase — working notes

A pygame-ce infinite runner. `phantoms_assasin.py` is the game shell and all drawing;
`phantom/` is the headless simulation the tests drive; `phantom_chase/` holds the shared
modules (`tuning.py`, `sprites.py`, `loadout.py`, `missions.py`, `draw.py`, ...).

## Tests

- `python -m pytest -q` runs the suite. It is expected to be green, always.
- **Every change ships with a regression test in the same commit.** A test that has never
  been seen to fail proves nothing — break the fix on purpose, watch the test go red,
  restore it, watch it go green.
- When the test count changes, update the number in the second line of `README.md`.
- **Never edit a source file while the suite is running.** `tests/test_draw_sections.py`
  reads `phantoms_assasin.py` from disk with `inspect.getsource()` mid-run, and an edit
  under it fails with a spurious `NameError: name 'self' is not defined`.

## Anything a player sees

Use the `phantom-visual-check` skill. Short version: the suite does not know what the game
looks like, so render the frames and look at them. Anything that animates needs several
frames across its cycle, not one still.

## Balance and numbers

Constants live in `phantom_chase/tuning.py`. **Derive from them; never retype a number into
prose or UI.** The shop used to describe its levels in hand-written sentences with the
figures written in, which drifted the moment a constant was retuned —
`phantom_chase/loadout.py` exists so the numbers shown are the numbers played with, and
`tests/test_loadout.py` checks them against a real `SimCore`.

## Design decisions that are settled

- **The bright background is a feature, not a contrast problem.** Do not dim the sky, the
  city, or the neon to make the droid stand out. It was tried, played, and rejected: the
  background is part of what the game is, and the player reads fine against it at speed.

## Git

- **Push to `v3` (`phantom_chase_v3`).** `origin` is `capstone_ai`, which is v2 and stays
  untouched — never push there.
- **No attribution lines in commits or PRs.** No `Co-Authored-By`, no "Generated with".
- Commit messages here are a sentence about what changed and why, not a label.

## Roadmap

`GAME-ROADMAP.md` is the plan and what is already done. `TIER_CHECKLIST.md` is the
before/during/after checklist for working through a tier.
