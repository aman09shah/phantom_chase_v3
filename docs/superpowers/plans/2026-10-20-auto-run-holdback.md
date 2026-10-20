# Auto-run, Holdback, Adaptive removed: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Version 1.9.0: Adaptive gone; the runner always runs at full speed; a new Holdback move eases it down to run speed while held; every speed change is smooth; the game recalibrated and checked.

**Architecture:** The simulation (`SimCore`/`Player` in `phantoms_assasin.py`) reads fixed key codes that `InputState.game_keys` maps the player's bindings onto; sprint was `K_RIGHT`, Holdback becomes `K_LEFT`. Speed becomes a target the runner eases towards through a 0..1 `holdback` amount shaped by smoothstep. Balance is checked with `tools/sim_careers.py` against a baseline captured before any change.

**Tech Stack:** Python 3.13, pygame-ce 2.5.8, pytest (-n 8), PyInstaller 6, the project's headless sim.

**Spec:** `docs/superpowers/specs/2026-10-20-auto-run-holdback-design.md`

## Global Constraints

- Every change ships with a regression test seen failing first; the suite stays green.
- Never edit a source file while the suite is running (`tests/test_draw_sections.py` reads `phantoms_assasin.py` from disk).
- Numbers live in `phantom_chase/tuning.py`; UI and prose derive from them, never retype them.
- Never dim the bright background.
- Anything a player sees: render frames and look (`phantom-visual-check`).
- Training or parallel sims: at most 8 workers.
- Commits: one sentence on what changed and why; no `Co-Authored-By`, no "Generated with". Push only to `v3`.
- README line 3 carries the version and the test count; update it when they change.
- Full speed starts at 1.5x run speed (`FULL_SPEED_MULT = 1.5`); lowered only if Task 9 finds the game too hard after retuning, and Aman play-tests the result.
- Existing records (best distance, high score, mission progress, run history) are kept.
- Version 1.9.0.

## Review Focus

1. A save whose keyboard bindings already put another action on Left (or A): Holdback must still get a working key, and the other action must keep its key. (Task 5)
2. A gamepad: left stick left and D-pad left hold Holdback in a run; menus still navigate with them. (Task 5)
3. Holdback pressed during a dash, during a speed power-up, or across a difficulty step: no frame-to-frame speed jump above the easing bound. (Task 4)
4. A 1.8.x save with `mode: 'adaptive'` or `adaptive_difficulty: true`, and run history rows with mode `adaptive`: loads on Rookie, Stats still lists those runs. (Task 2)
5. A player who never presses Holdback in the tutorial's Holdback section: the landing fails and the section restarts, as every section teaches; it never becomes impassable or passes without the move. (Task 7)

---

### Task 1: Baseline before anything changes

**Files:**
- Create: `tools/calibration.py`
- Create: `results/calibration/1.8.3-scripted.json`, `results/calibration/1.8.3-hunter.json`
- Test: `tests/test_calibration.py`

**Interfaces:**
- Consumes: `tools/sim_careers.py --json` output (a list of run dicts with `family`, `run`, `seconds`, `metres`, `cause`, `unlocked` {move: seconds}, `met` {threat: seconds}).
- Produces: `summary(runs) -> dict` with keys `median_s`, `median_m`, `causes` {cause: share}, `unlock_s` {move: median seconds}, `met_s` {threat: median seconds}, each also per family under `by_family`; `compare(before, after) -> list[str]` of lines, one per metric, flagging any relative change above 10%; CLI `python tools/calibration.py BEFORE.json AFTER.json`.

- [ ] **Step 1: Write `tests/test_calibration.py`** with a hand-made three-run list: `test_summary_takes_medians_and_shares` (median_s, causes shares sum to 1, unlock_s median), `test_compare_flags_a_change_over_ten_percent` (median_s 100 -> 115 flagged, 100 -> 105 not).
- [ ] **Step 2: Run** `python -m pytest -q tests/test_calibration.py` — Expected: FAIL, `tools/calibration.py` missing.
- [ ] **Step 3: Implement** `summary` and `compare` in `tools/calibration.py` (load the tool in tests by path, as `tests/test_msix.py` does).
- [ ] **Step 4: Run** the test — Expected: PASS.
- [ ] **Step 5: Capture the baseline on unchanged game code:** `python tools/sim_careers.py --json results/calibration/1.8.3-scripted.json` and `--chaser hunter --json results/calibration/1.8.3-hunter.json` (defaults: 5 styles x 8 players x 6 runs; workers capped at 8).
- [ ] **Step 6: Commit** tool, test and both JSONs.

### Task 2: Adaptive removed from the game

**Files:**
- Modify: `phantoms_assasin.py` (`MODES`, mode cards and their layout, `mode_unavailable`, `_apply_adaptive_difficulty`, `enable_adaptive_difficulty`, the flow-band helper, settings help, debug readout, guide lines, `--mode`/`--dda` args, `SimCore.dda`/`level_dda` and the world's `difficulty_offset`, `DEFAULT_SETTINGS['adaptive_difficulty']`)
- Modify: `phantom_chase/tuning.py` (delete the `DDA_*` block)
- Delete: `phantom/dda/`, `results/phase05/`, `tests/test_adaptive_difficulty.py`, `tests/test_dda.py`, `tests/test_dda_controller.py`, `tests/test_dda_signals.py`, and the `level_dda` tests in `tests/test_levels.py`
- Modify: `phantom/__init__.py`, `phantom/headless.py` docstrings; `tools/golden_frames.py`, `tools/run_history.py`; `tests/test_modes.py`, `test_guide.py`, `test_render_scale.py`, `test_stats_view.py`, `test_tutorial.py`, `test_phantom_motion.py` where they name Adaptive

**Interfaces:**
- Produces: `MODES == ('rookie', 'hunter')`; settings never contain `adaptive_difficulty`; `SimCore` has no `dda`/`level_dda`.

- [ ] **Step 1: Write the failing tests** in `tests/test_modes.py`: `test_there_are_two_modes` (`game.MODES == ('rookie', 'hunter')`); `test_an_adaptive_save_loads_on_rookie` (save `{'settings': {'mode': 'adaptive'}}` -> `settings['mode'] == 'rookie'`); `test_an_old_adaptive_flag_loads_on_rookie` (`{'adaptive_difficulty': True}` with no mode -> rookie, and the key is gone from `settings`); in `tests/test_stats_view.py`: `test_adaptive_runs_in_history_still_list` (a history row with `mode: 'adaptive'` renders in Stats without error and is counted).
- [ ] **Step 2: Run them** — Expected: FAIL on MODES and the loads.
- [ ] **Step 3: Remove Adaptive** as listed. Before deleting `phantom/dda/`, grep that nothing under `phantom/training`, `phantom/players`, `tools/sim_careers.py`, `tools/train_hunter.py` imports it; if something does, keep that piece and ledger why. The PLAY screen lays out two cards across the width the three used.
- [ ] **Step 4: Run the full suite** — Expected: all pass; the count drops by the deleted tests.
- [ ] **Step 5: Render the PLAY screen** (mode cards, hover on each, the Tutorial button) and the Settings and Guide pages that mentioned Adaptive; look at them.
- [ ] **Step 6: Commit.**

### Task 3: Adaptive removed from the build

**Files:**
- Modify: `packaging/PhantomChase.spec` (always exclude `sklearn`, `scipy`, `joblib`; drop the `ADAPTIVE` branch and `results/phase05` data), `packaging/build_rules.py` (drop the scikit-learn `LEFT_OUT` line and its comment), `tools/build_app.py` (drop `--no-adaptive`, `PHANTOM_BUILD_ADAPTIVE`), `requirements.txt` (drop scikit-learn and the comment above it), `README.md` (build commands)
- Test: `tests/test_build.py`

- [ ] **Step 1: Write the failing tests**: `test_scikit_learn_never_ships` (spec text has no `PHANTOM_BUILD_ADAPTIVE` and its `excludes` always include `'sklearn', 'scipy', 'joblib'`); replace the sklearn cases in `test_scikit_learns_datasets_are_left_out` with a `LEFT_OUT`-is-empty check or delete them with the rule.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement** the edits.
- [ ] **Step 4: Run** `tests/test_build.py` then the full suite — Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: Full speed and Holdback, eased

**Files:**
- Modify: `phantom_chase/tuning.py`: rename `SPRINT_MULT` to `FULL_SPEED_MULT = 1.5`; add `HOLDBACK_EASE_DOWN_S = 0.25`, `HOLDBACK_EASE_UP_S = 0.35`, `SPEED_BOOST_EASE_S = 0.3`
- Modify: `phantoms_assasin.py` `Player.update` (around line 1771), `hover_px`, `_LANDING_REACH`, every other `SPRINT_MULT` use
- Test: `tests/test_holdback.py` (new); fix tests that asserted sprint speed

**Interfaces:**
- Produces: `Player.holdback: float` in [0, 1] (1 = fully held back); `Player.boost: float` in [0, 1]; `smoothstep(t: float) -> float` (module level, `3t^2 - 2t^3`, clamped). Speed each frame: `scroll_speed * (1 + (FULL_SPEED_MULT - 1) * (1 - smoothstep(holdback)))`, times `1 + (SPEED_BOOST_MULT - 1) * smoothstep(boost)` while boosted. `holdback` moves towards 1 by `1 / (HOLDBACK_EASE_DOWN_S * 60)` a frame while `keys[pygame.K_LEFT]`, towards 0 by `1 / (HOLDBACK_EASE_UP_S * 60)` otherwise; `boost` likewise with `SPEED_BOOST_EASE_S` while `speed_boost_timer > 0`. A dash overrides speed as today and holds `holdback` where it is.

- [ ] **Step 1: Write `tests/test_holdback.py`** on a `make_sim()` run (no Phantom contact needed; use the runner on flat ground after the opening):
  - `test_it_runs_at_full_speed_with_nothing_held`: after 60 frames of empty `Keys()`, `player.vx == pytest.approx(player.scroll_speed * FULL_SPEED_MULT)`.
  - `test_right_does_nothing_now`: 60 frames holding `K_RIGHT` give the same `vx` as empty keys.
  - `test_holding_back_eases_down_to_run_speed`: hold `K_LEFT`; at `round(HOLDBACK_EASE_DOWN_S*60)` frames `vx == approx(scroll_speed)`; at half that, strictly between run and full speed.
  - `test_letting_go_eases_back_up`: the same with `HOLDBACK_EASE_UP_S`.
  - `test_no_speed_change_is_a_snap`: over holdback in, out, a speed power-up start and end, and a difficulty step, `max |vx[i] - vx[i-1]|` (dash frames excluded) <= `1.5 * scroll_speed * (FULL_SPEED_MULT - 1) / (HOLDBACK_EASE_DOWN_S * 60) + difficulty step's own change`. Write the bound from the constants.
  - `test_holdback_works_in_the_air`: two identical jumps, one holding `K_LEFT` from take-off, land at least 40 px apart.
  - `test_a_dash_ignores_holdback_and_hands_back_to_it`: hold `K_LEFT` and dash; dash frames match a dash without it; after the dash eases out, `vx` settles to run speed.
- [ ] **Step 2: Run** — Expected: FAIL (`K_LEFT` does nothing; `FULL_SPEED_MULT` missing).
- [ ] **Step 3: Implement** per Interfaces. `hover_px` keys `full` to `BASE_SCROLL_SPEED * FULL_SPEED_MULT`; `_LANDING_REACH` uses `FULL_SPEED_MULT`.
- [ ] **Step 4: Run** the file, then the full suite. Fix tests that relied on the runner being slower without `K_RIGHT` (each changed assertion keeps its intent at the new speed; a test whose intent was "sprint is faster" is rewritten as the Holdback equivalent). `tests/test_determinism.py` digests change: regenerate them and say why in the commit.
- [ ] **Step 5: Filmstrip** Holdback in and out and a speed power-up (`tools/filmstrip.py`, several frames across each ease) and look: runner, hover cycle, parallax, camera.
- [ ] **Step 6: Commit.**

### Task 5: Holdback on the controls

**Files:**
- Modify: `phantoms_assasin.py` (`ACTIONS = ('jump', 'holdback', 'dash', 'shoot')`, `ACTION_LABELS['holdback'] = 'HOLDBACK'`, `DEFAULT_BINDINGS['holdback'] = pygame.K_LEFT`, `ALTERNATE_KEYS['holdback'] = (pygame.K_a,)`, settings help line 521, controls hint ~7861), `phantom_chase/pad.py` (`PAD_DEFAULTS['holdback'] = 'ls_left'`, `PAD_EXTRAS['holdback'] = ('dpad_left',)`, `BINDINGS_VERSION = 3`, `clean_bindings` drops `sprint`)
- Test: `tests/test_pad.py`, `tests/test_bindings.py` (or the file that tests `InputState`; find with `grep -l InputState tests`)

- [ ] **Step 1: Write the failing tests**: `test_left_and_a_hold_holdback` (`InputState().game_keys` with Left, then A, held contains `K_LEFT`); `test_a_saved_sprint_binding_is_dropped` (`InputState({'sprint': K_RIGHT})` has no `sprint` and `holdback == K_LEFT`); `test_holdback_finds_a_key_when_left_is_taken` (saved `{'jump': K_LEFT}`: jump keeps Left, Holdback is bound to `K_a`); `test_pad_stick_left_and_dpad_left_hold_holdback`; `test_old_pad_save_with_sprint_cleans` (`clean_bindings({'sprint': 'ls_right', 'version': 2})` -> no `sprint`, `holdback == 'ls_left'`, version 3).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.** When a loaded binding set gives Holdback's default to another action, Holdback takes its first free alternate.
- [ ] **Step 4: Run** the files, then the full suite — PASS.
- [ ] **Step 5: Render** Settings > Controls (keyboard and pad prompts) and the in-run controls hint; look.
- [ ] **Step 6: Commit.**

### Task 6: Scripted players, policies, telemetry, Daily ghosts

**Files:**
- Modify: `phantom/players/archetypes.py` (an idle moment, `forward = False`, now holds `K_LEFT`; rename `K_FORWARD` to `K_HOLDBACK = pg.K_LEFT` and invert), `phantom/runner.py` (`sprinter_policy` holds nothing but jump; `random_policy(seed=0, jump_p=0.04, right_p=0.7)` becomes `random_policy(seed=0, jump_p=0.04, holdback_p=0.3)`, holding `K_LEFT` with probability `holdback_p`: the old 30% of frames without sprint), `phantom/players/telemetry.py` (`KEY_FIELDS = ("holdback", "jump", "dash", "shoot")`, first group `(pg.K_LEFT, pg.K_a)`, `FORMAT_VERSION = 2`), `phantoms_assasin.py` Daily ghost (`MOVEMENT_VERSION = 2` stored with the ghost; a ghost without it is ignored)
- Test: `tests/test_archetypes.py` or the file covering players, `tests/test_telemetry*.py`, `tests/test_ghosts.py`

- [ ] **Step 1: Write the failing tests**: `test_an_idle_moment_is_a_holdback` (an archetype with `idle_rate=1` holds `K_LEFT`); `test_telemetry_records_holdback` (a recorded frame with `K_LEFT` held has `holdback` 1, format 2); `test_a_ghost_from_the_old_movement_is_not_raced` (today's `daily` with a `ghost` and no `movement` -> `_ghost()` is None).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the files and the full suite — PASS.
- [ ] **Step 5: Commit.**

### Task 7: Tutorial and tips teach Holdback

**Files:**
- Modify: `phantom_chase/tutorial.py` (`NEED_KINDS`: `sprint` -> `holdback`; the SPRINT `Section` becomes `Section('holdback', "HOLDBACK", ...)` built round a landing a full-speed jump overshoots and a held-back jump makes), `phantoms_assasin.py` (`TutorialSim`: counts `holdback` held `HOLDBACK_FRAMES = 20`; tips: `TIP_ORDER` replaces `'sprint'` with `'holdback'`, text from the binding's name, shown before the first short landing or pad ahead, retired after 20 held frames; guide and help lines that taught sprint)
- Test: `tests/test_tutorial.py`, `tests/test_tips.py`

- [ ] **Step 1: Write the failing tests**: `test_the_holdback_section_needs_holdback` (a policy that jumps at the prompt without `K_LEFT` falls and the section restarts; the same jump holding `K_LEFT` from before take-off lands and the section completes); `test_holding_back_counts_after_twenty_frames`; `test_the_holdback_tip_shows_before_a_short_landing` and `..._retires_once_used`; `test_no_tip_or_section_mentions_sprint` (scan `COURSE`, tip texts, guide lines for "SPRINT").
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** Section geometry is the builder's: the first test is the definition of done.
- [ ] **Step 4: Run** the files and the full suite — PASS.
- [ ] **Step 5: Render** the Holdback section at its prompt, mid-jump held back and not, and the tip in a run; look.
- [ ] **Step 6: Commit.**

### Task 8: Words outside the game

**Files:**
- Modify: `packaging/store_listing.md` (description: Rookie and Hunter only; Holdback in EARN YOUR MOVES or controls; features list; certification notes' controls: "Left arrow or A to hold back" replaces sprint), `tools/store_art.py` (screenshot 6 caption: "Choose who chases you: Rookie or Hunter."), `README.md` (features, controls, modes)
- Test: `tests/test_store_listing.py`

- [ ] **Step 1: Write the failing tests**: `test_the_listing_does_not_mention_what_was_removed` ("adaptive" and "sprint" absent, case-insensitive); `test_the_certification_notes_name_holdback`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Edit** the texts; regenerate `python tools/store_art.py screenshots` and look at screenshot 6.
- [ ] **Step 4: Run** the full suite — PASS.
- [ ] **Step 5: Commit** (the regenerated images are in `dist/`, not committed).

### Task 9: Recalibration, measured

**Files:**
- Create: `results/calibration/1.9.0-scripted.json`, `results/calibration/1.9.0-hunter.json`
- Modify: `phantom_chase/tuning.py` only where a measure below says so
- Test: `tests/test_balance.py` (new assertions per retuned number), `tests/test_holdback_worth.py` (new)

- [ ] **Step 1: Measure**: run `sim_careers` for both chasers as in Task 1; `python tools/calibration.py results/calibration/1.8.3-scripted.json results/calibration/1.9.0-scripted.json`, and the same for `-hunter`.
- [ ] **Step 2: Rule on each flagged line.** Targets: median run seconds per family, end-cause shares, unlock times and threat first-met times within 10% of baseline; Hunter's share of runs ended by the Phantom no lower than baseline. Retune in this order, re-measuring after each: the Phantom (`PHANTOM_BASE_SPEED`, grace, Rookie hysteresis, `HUNTER_SPRINT_MULT`), threat timing, then `DIFFICULTY_STEP_PX`, then `FULL_SPEED_MULT` itself (in steps of 0.05, never below 1.3). Every retuned number gets a `test_balance.py` assertion of the property it was tuned for. Each ruling goes in the ledger with before/after.
- [ ] **Step 3: Measure Holdback's worth**: in `tests/test_holdback_worth.py`, for each situation in the spec (short landing, launch pad, vent, Phantom lunge -> perfect dash, threat timing, coin arc) a scripted scenario comparing a player that holds back there with one that doesn't. Keep as a test each one where holding back does better; for each where it doesn't, write no test and record the measured result for Aman.
- [ ] **Step 4: Run** the full suite — PASS.
- [ ] **Step 5: Commit** the JSONs, the tuning changes, the tests, and a before/after table in the commit body.

### Task 10: Look at it, and ship 1.9.0

**Files:**
- Modify: `phantom_chase/__init__.py` (`VERSION = "1.9.0"`), `README.md` line 3 (version, test count, "1.9.0 is the next update")

- [ ] **Step 1: Golden frames**: `python tools/golden_frames.py capture` on the baseline commit (`git worktree add <scratch> 5b08e36`, captured there) and on HEAD; `compare`; every differing frame explained (PLAY cards, controls text, guide, tutorial). Unexplained differences are findings.
- [ ] **Step 2: Filmstrips** of a real run at the start, across a district change and through a speed power-up; look for any snap in runner, camera, parallax.
- [ ] **Step 3: Bump the version** and README line 3 with the suite's count.
- [ ] **Step 4: Build**: `python tools/build_app.py --installer`, `python tools/build_msix.py`; confirm `_internal` has no `sklearn`/`scipy`; launch the built exe 15 s (alive, no new crash report); run the certification kit on the registered package (only if the Store copy is not installed; never against it).
- [ ] **Step 5: Run** the full suite — PASS. **Commit and push to `v3`.**
