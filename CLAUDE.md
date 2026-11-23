# Phantom Chase — working notes

A pygame-ce infinite runner. `phantoms_assasin.py` is the game shell and all drawing;
`phantom/` is the headless simulation the tests drive; `phantom_chase/` holds the shared
modules (`tuning.py`, `sprites.py`, `loadout.py`, `missions.py`, `draw.py`, ...).

## Aman's checklist: CHECKLIST.md

Every change, improvement or note Aman gives goes into `CHECKLIST.md` the moment it is given,
before any work on it, under the next unused number. Each item says what was asked, what was
done (with commits), and what Aman needs to check.
- Move an item to its new section whenever its status changes.
- Tick a box only when Aman confirms it, or when the item needs nothing from Aman.
- Commit the checklist with the work it records.
- At the end of a batch of work, report from it: what needs Aman, and what is still queued.

## Tests

Three tiers, run through one tool. `docs/workflow.md` has the reasons and the proof.

| When | Command | What runs |
|---|---|---|
| Before every commit | `python tools/select_tests.py` | Only the everyday tests the change can reach (seconds to about a minute and a half). `--list` shows which and why. |
| Once, before reporting a batch of work | `python tools/select_tests.py --batch` | Every everyday and slow test (about 1 min 45 s on 8 workers). |
| Only before a Store update or a build | `python tools/select_tests.py --release` | Everything. |

- Everyday tests are green at every commit. Plain `python -m pytest` runs only these, on
  one core; a slow or release file needs `-m slow` / `-m release`.
- **Slow tests** (`@pytest.mark.slow`) are measurements over whole bot runs. A retune moves
  them. If one is red at the batch run, report its numbers; do not change its seeds or
  threshold to make it pass.
- **Release tests** (`@pytest.mark.release`) are not run, fixed or re-timed during
  development. **Never re-time `tools/store_art.py`'s screenshot moments for a gameplay
  change**; that happens once, before a Store update.
- **Which changes need a test:** a bug fix or a rule of play ships with a regression test
  seen failing (break the fix, watch it go red, restore it). A number shown to the player
  gets an exact shown-equals-played test from the constants. A pure look (colour, layout,
  art, animation) gets frames, not a test. Words get a test that their figures come from
  the constants, not a test of the sentence. Extend an existing test before adding a
  near-copy; delete a removed feature's tests in the same commit.
- **A wording test that breaks because a sentence changed is not retyped.** Replace it with
  what a player would lose (the figure comes from the constants, the cue names the key for the
  device in hand, the line fits its plate) or delete it. Do it as you meet them, not as a pass.
- **Never edit a source file while tests are running.** `tests/test_draw_sections.py`
  reads `phantoms_assasin.py` from disk mid-run (a spurious `NameError: name 'self' is not
  defined`), and the selector compares the files on disk with the last commit.
- At most 8 workers, and never two heavy jobs (a test run, a bot batch) at once.
- The README carries no test count. Do not add one.
- If tests are taking more than about a third of a task, or one test has resisted for ten
  minutes, stop and say so in the report.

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
