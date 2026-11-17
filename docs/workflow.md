# How a change gets made: the workflow and its tests

Written 16 November 2026, after an audit of the test suite (2,025 tests in 115 files) found
that more of a task's time was going on moving tests than on what the player sees. This
page is the process from a request to a pushed change, what each group of tests is for,
and when each one runs. `CLAUDE.md` holds the same rules in short.

## The short version

| Tier | What is in it | When it runs | Command | Time (8 workers) |
|---|---|---|---|---|
| **Selected** | Only the everyday tests the change can reach | Before every commit | `python tools/select_tests.py` | 15 s to 1 min 40 s (see below) |
| **Batch** | Every everyday test and every slow test | Once, before reporting a batch of work | `python tools/select_tests.py --batch` | 1 min 45 s |
| **Release** | Everything, Store and build tests included | Only before a Store update or a build | `python tools/select_tests.py --release` | 2 min 5 s |

- **Everyday tests** (2,835 of 2,876 cases): the rules of play, the menus, the level, the
  drawing, saving. If one fails, something a player meets is broken.
- **Slow tests** (8): measurements over whole bot runs ("a harder bot lasts longer", "holding
  back takes more of a coin arc"). They move every time the chase is retuned. They are
  information about balance, not an alarm about a bug.
- **Release tests** (33): the Store listing's field limits and screenshots, the Store
  package, the installer's manifest, the privacy policy's wording. Nothing in them can be
  wrong for a player until a build is made.

Plain `python -m pytest` runs the everyday tests only (on one core, so it is slow: use the
tool). A test file from another tier needs its tier named: `python -m pytest -m release
tests/test_store_listing.py`.

## From a request to a pushed change

1. **Read the request and say what will change for the player.** If it is a look (a colour,
   a layout, an animation), the evidence will be frames. If it is a rule of play (what a
   move does, what a hit costs), the evidence will be a test. If it is a number (a
   recharge, a price), it changes in `phantom_chase/tuning.py` and everything shown derives
   from it.
2. **Build it.** While building, run the one or two test files nearest the work by hand if
   that helps (`python -m pytest tests/test_trap.py`). That is a convenience, not a gate.
3. **Add the test the change needs, if it needs one** (see "Which changes need a test").
   Break the fix on purpose, see the test fail, restore it.
4. **Finish editing, then run the selected tests:** `python tools/select_tests.py`. It
   reads what changed since the last commit and runs the tests that can be affected.
   `--list` shows what it would run and why. All green: commit and push to `v3`.
5. **For anything a player sees, look at it** (the `phantom-visual-check` skill): render the
   frames, several across anything that animates, and read them. A green test run says
   nothing about how the game looks.
6. **At the end of the batch, before reporting to Aman:** `python tools/select_tests.py
   --batch`. This is the safety net: every everyday and slow test, whatever the selector
   thought. A slow test that has gone red after a retune is reported with its numbers; it
   is not "fixed" by choosing other seeds or loosening its threshold on the quiet.
7. **Before a Store update, and only then:** `python tools/select_tests.py --release`, and
   bring the release tier up to date in one go: re-time `tools/store_art.py`'s screenshot
   moments, re-read the listing and the policy against the game as it now is.

## How the selector knows which tests a change can reach

Most of the game is one 17,000-line file, so "run the tests for the file that changed"
would run nearly everything. The selector works on functions instead.

- A batch run records, for each test, **which functions of the game it actually ran**
  (2,025 tests against about 1,700 functions). Recording costs nothing measurable: the
  recorded run took 1 min 40 s against 1 min 43 s plain. The record lives in `.testmap/`,
  is never committed, and is refreshed by every `--batch` run.
- A change is read as code, not as lines: which functions are different, which constants
  are different. Comments, blank lines and code that only moved select nothing.
- It then runs:
  - every test that ran a changed function;
  - for a changed number in `tuning.py` (or any constant), every test that ran a function
    using that number, followed through numbers worked out from it;
  - every test file that names the changed constant or function in its own text;
  - every test file that was itself edited or added;
  - **always**, the 80 or so tests that read the repository's own files (the ones that
    check the README's figures, grep the source for a forbidden pattern, or check the build
    spec lists every asset). No recording can tie those to a function, and together they
    take a few seconds.
- A change to `tests/conftest.py`, `pytest.ini` or `requirements.txt` runs every everyday
  test.
- No record yet (a fresh clone)? The tool runs the batch tier once to make one.

What it does **not** do: it does not run slow or release tests (`--batch` and `--release`
do), and it cannot see a dependence that never shows up as a function call, a name, or a
file read. That is what step 6 is for.

### How much it saves

It depends on what was touched, and the honest answer is "a lot for screens, little for the
core of the chase":

| The change (a real commit, replayed) | Tests chosen | Share of the suite's work | Wait, on charge |
|---|---:|---:|---:|
| Shop rows get icons and level pips (5d7f40d) | 368 of 2,012 | 13% | about 15 s |
| Key strips drawn as key caps (7fa21fc) | 335 of 2,021 | 19% | about 20 s |
| CONTINUE? reachable with LEFT / RIGHT (d702e01) | 437 of 1,927 | 26% | about 30 s |
| HUD ammo cells in the skin's colours (5054be7) | 1,088 of 1,972 | 51% | about 55 s |
| Catch-up pace off screen (30c6e36) | 1,063 of 1,835 | 56% | about 1 min |
| Blaster fires a round (02523da) | 1,570 of 1,905 | 82% | about 1 min 25 s |
| Spike beds on a beat (67e95db) | 1,500 of 1,847 | 97% | about 1 min 40 s |
| Everything, as before | all | 100% | 1 min 43 s |

Across the 19 commits replayed the selection averaged 58% of the suite's work: 11 to 31%
for the six screen and menu changes, 51 to 97% for the thirteen changes to play. The waits
are the share applied to the 1 min 43 s whole run; two were timed for real on battery
(90 s and 209 s against 719 s for the batch tier, the same shares).

A change inside `Player.update`, `SimCore.step` or `ChaserEnemy.update` reaches most of the
suite, because most tests play the game for a few frames and those functions are the game.
There is no safe way to run fewer tests for such a change, so the tool does not pretend to.

### The proof: replayed over real history

The selector was checked against what really happened, not against what it should do in
theory. For each of the last 19 commits that changed the game:

1. the record was made at the commit *before* it (what an agent would have had in hand);
2. the commit's code was put beside the tests *as they were before it*, every test was run,
   and the ones that failed were written down: those are the tests the change broke;
3. the selector was given only the change to the code and asked what it would run.

**Result: the 19 commits broke 51 tests between them, and the selector chose all 51.
Recall 100%, nothing missed.** Twelve of the 19 broke at least one old test; the other
seven broke none. The first 16 were replayed before the "tests that read the repository's
files" rule was added, so the result does not lean on it.

A second, cheaper check went further back: over the last 45 commits, 182 existing tests
were rewritten by the commit that changed the game. Given only the code change, the
selector chose 180 of them; the other two no longer exist under those names, so today's
record cannot place them (both were renamed in the same commit that rewrote them).

What this does not prove: that no future change can slip past. A dependence the selector
cannot see (nothing called, named or read) is possible in principle. The batch run before
every report is the cover for that, and it runs everything.

The script is kept outside the repository with its results
(`phantom_chase_iterations/test-audit/replay_real.py`, `replay_real.json`).

## Which changes need a test

"Every change ships a regression test seen failing" stays the rule for behaviour. It gains
limits, because without them the suite grew from 815 tests to 2,025 in a month and from
1,608 to 2,025 in the last three days.

| The change | The evidence |
|---|---|
| A bug fix, or a rule of play (what a move does, what a hit costs, when something appears) | A test, seen failing without the fix. |
| A number the player is shown (shop, guide, HUD, MOVE LIST) | An exact test that the number shown is the number played, read from the constants. `tests/test_loadout.py` is the model. These are never loosened. |
| Balance (how long a bot lasts, how often the Phantom is on screen) | Measure it and report the numbers. In a test, assert a relation or a range that follows from the constants, not the outcome of particular bot runs on particular seeds. A measurement over whole runs goes in the slow tier. |
| Pure look (a colour, a font, a layout, a new icon, an animation) | Frames, looked at. No test that pins pixels or re-states the drawing code. A cheap floor is fine ("the icon is not blank", "the text fits its plate"). |
| Words (a tip, a guide line, a tutorial cue) | Test that the figures in the sentence come from the constants, and that it fits where it is drawn. Do not pin the sentence. |
| A removed feature | Delete its tests in the same commit. |

Before adding a test, look for one that already says it and extend that. A test that needs
editing every time a feature is added (a hand-typed list of names, an exact count) should
derive its expectation from the game instead.

## What we stopped doing, and why

- **Running everything before every commit.** The selected tier answers the same question
  for the change in hand; the batch run still catches the rest before anything is reported.
- **Re-timing the Store screenshots during development.** `tools/store_art.py` replays a
  scripted run to stage each screenshot; any change to the chase shifts its moments. That
  cost about an hour in one week and matters only on the day of a Store update.
- **Treating a bot statistic as a broken build.** A retune is supposed to move those
  numbers. They are checked once per batch and reported.
- **Updating a test count in the README on every commit** (43 of the last 45 commits edited
  the README for it). The README no longer carries the number. To count:
  `python -m pytest --collect-only -q -m "release or not release"`.
- **Running `python -m pytest -q` on one core.** The suite is about 750 seconds of work;
  on 8 workers it is 1 min 43 s. The tool always uses 8 (the laptop's limit; never two
  heavy jobs at once).
- **Running tests on battery without noticing.** The same batch run took 1 min 43 s on
  charge and 11 min 56 s on battery (measured 16 November). Every time on this page is on
  charge. If a run is crawling, check the charger before blaming the tests.

## Rules that stay

- **Never edit a source file while tests are running.** `tests/test_draw_sections.py`
  re-reads `phantoms_assasin.py` from disk mid-run, and the selector compares the files on
  disk with the last commit.
- Constants live in `phantom_chase/tuning.py`; derive from them, never retype a number.
- The bright background is a feature.
- Push every commit to `v3`. Never push to `origin`.

## Time budgets for an agent

- Tests are in service of the change. If more than about a third of a task is going on
  tests, or one test has resisted for ten minutes, stop and say so in the report rather
  than grinding.
- Measure balance (bot batches) once, at the end of a balance change, not after each
  tweak. A change that is not about balance needs no bot batch.
- A critic round or a golden-frame capture is for work a player will see. A refactor needs
  the golden frames (to show nothing moved) and no critic.

## Keeping this working

- **New slow test?** Mark it `@pytest.mark.slow` if it measures whole bot runs or takes
  more than about five seconds. **New release test?** Mark it `@pytest.mark.release` if
  nothing in it can be wrong for a player until a build is made. A test that guards game
  code stays everyday even if it lives in a release file ("nothing but online versus makes
  a network connection", "scikit-learn never ships").
- **The record is stale or gone?** `python tools/select_tests.py --batch` rebuilds it. It
  is safe to delete `.testmap/` at any time.
- **The selector missed something the batch run caught?** That is the system working, and
  also a finding: note in the report which test and which change, so the rule that would
  have chosen it can be added to `tools/select_tests.py`.
