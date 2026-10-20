# Auto-run, Holdback, and Adaptive removed: design

Status: draft for Aman's approval. Steps 1 and 2 of the PvP road (see "Where this sits").

## Why

- **Sprint is a chore, not a choice.** The runner moves at `BASE_SCROLL_SPEED` and holding
  sprint (Right / D, left stick right) multiplies that by `SPRINT_MULT` (1.5). Holding a
  button for a whole run is effort without a decision, and on a controller it ties up the
  left stick. Every auto-runner in the genre runs for you.
- **Holdback is the decision sprint never was.** Running fast is the default; slowing down
  becomes the move you choose, for a moment, when you want it. It is a new movement option,
  not a button to keep held.
- **Adaptive is not worth what it costs.** To a player it is a third version of the same
  Phantom; it needs scikit-learn and SciPy, about 80 MB of a 153 MB build; it is one more
  thing to keep working as movement changes. Aman's decision: remove it, not turn it into a
  setting.
- **The Hunter must be retrained on the new movement anyway** (step 4), and Local Versus
  (step 5) is built on whatever movement exists. Movement settles first.

## Goals

1. The runner always runs at full speed, starting at today's sprint speed (`BASE_SCROLL_SPEED *
   SPRINT_MULT` times the difficulty ramp), with no input. If the checks show 1.5x too hard
   after retuning the rest, `FULL_SPEED_MULT` itself is lowered; Aman play-tests the result.
2. A new move, **Holdback**: while held, the runner eases down to today's plain running
   speed (`BASE_SCROLL_SPEED` times the ramp); on release it eases back up.
3. Every change of speed is smooth: Holdback in and out, the speed power-up starting and
   ending, the dash easing out (already eased, `DASH_EASE_FRAMES`). The background, parallax
   and camera move with the smoothed speed, so nothing on screen snaps.
4. Adaptive is gone from the game, the code, the tests, the build and the Store listing.
5. The whole game is recalibrated for the new default speed, and checked thoroughly: the
   simulated balance, the tests, and rendered frames.

## Non-goals

- No change to the Hunter network in this step. It must keep working at least as well as
  today against the scripted players (measured, see Checks); retraining is step 4.
- No new reward system for Holdback (no bonus for slowing). It earns its place by what the
  level and the threats already ask of you; if playtesting says it doesn't, that is a later
  change.
- No Versus work, no recording switch.

## Anti-goals (would make this a failure even if it works)

- Any visible snap or stutter in speed, camera, parallax or the runner's hover cycle.
- A game that is simply harder for everyone because the default speed rose and nothing
  was retuned.
- Holdback that is never worth pressing.
- A save from 1.8.x that loads broken: a lost binding, a mode that no longer exists, a crash.
- Dimming or otherwise changing the bright background (settled design, CLAUDE.md).

## Decided (Aman)

- Remove Adaptive entirely.
- Remove sprint; the runner always moves at full (today's sprint) speed, no input needed.
- Add Holdback: hold to slow down, release to return to full speed.
- Smooth transitions between speeds, and smooth movement and background throughout.
- Recalibrate the rest of the game accordingly and check everything thoroughly.
- Full speed starts at today's sprint speed (1.5x), but the speed itself is tuned too if the
  checks show the game too hard at 1.5x after the Phantom and threats are retuned. Aman will
  play-test it as well.
- Existing records (best distance, high score, mission progress, run history) are kept.

## Calls made in the conversation (Claude's, accepted in passing; check them)

- Holdback slows to today's plain running speed, the speed every gap and threat is already
  tuned against, so `SPRINT_MULT`'s two speeds survive as "full" and "held back".
- Holdback takes sprint's place on the controls, mirrored: Left arrow / A on the keyboard,
  left stick left and D-pad left on a controller. Rebindable, like every action.
- A save whose last mode was Adaptive starts on Rookie.
- Scikit-learn and SciPy leave the build with Adaptive.

## The design

### Speed and Holdback

- `Player.update` stops reading Right / D. The target speed each frame is
  `scroll_speed * FULL_SPEED_MULT` (today's `SPRINT_MULT`, renamed for what it now means),
  or `scroll_speed` while Holdback is held.
- The runner's actual speed eases towards the target, it never jumps to it. Easing time is
  a tuning constant (`HOLDBACK_EASE_S`, a starting guess of 0.25 s down and 0.35 s back up),
  set by filmstrips and play, not by argument.
- The speed power-up's multiplier eases in and out the same way rather than switching.
- Dash is unchanged: it already eases out over `DASH_EASE_FRAMES`, and the ease returns to
  the runner's current (possibly held-back) speed.
- Holdback works on the ground and in the air (it shapes a jump's length, which is half its
  use), and does nothing while dashing.
- The runner's hover cycle (`hover_px`) is keyed to full speed rather than to "a sprint",
  same curve, so its look at the default speed is unchanged from a sprint today.

### Where Holdback earns its place

These exist in the game today; Holdback must make each of them easier, and the checks
measure that rather than assume it:

- **Short landings**: rooftops and ledges a full-speed jump overshoots.
- **Launch pads and vents**: arriving at a pad or vent with time to line it up.
- **The Phantom's lunge**: letting it close to land a perfect dash (stagger).
- **Threat timing**: letting a Cyber Gun shot or a bomb ring land ahead of you.
- **Coin arcs**: staying on a coin line over a gap to keep the combo.

The cost is the obvious one: the Phantom gains on you while you hold back.

### Recalibration

The default speed rising from 1.0x to 1.5x shifts everything tuned in time against
everything tuned in distance. Each item below is checked, and changed only where the check
says so, with the number derived in `tuning.py` and a test holding it:

- **The Phantom**: its base speed is set relative to the runner's
  (`PHANTOM_BASE_SPEED`, the grace ramp `PHANTOM_GRACE_S`), Rookie's sprint and hysteresis,
  Hunter's `HUNTER_SPRINT_MULT`. Target: catches per minute against the scripted players at
  today's levels for each mode, with each archetype's play mapped to the new controls.
- **Difficulty** advances by distance (`_distance_difficulty`), so it now climbs faster per
  second. Target: the time to each district and to each move unlock
  (`MOVE_UNLOCKS_M`) close to today's for a player who sprinted most of the time.
- **The level**: every gap must be clearable at both speeds (it is today: gaps are tuned
  against the run speed), every landing reachable, coin arcs on the path of a full-speed
  jump (`_LANDING_REACH`, coin placement), the threat calendar's spacing.
- **Threats**: Cyber Gun shot speed and lead, Heli Bomber's drop timing against a faster
  default runner.
- **Run length**: `PLAYER_PIPS` was set with `tools/sim_careers.py` against a first run's
  length; re-run it.
- **Missions, scores, Daily Run**: distance targets still sensible in time; the score per
  metre unchanged. A Daily Run's ghost recorded under the old movement cannot race the new
  one: old ghosts are dropped (Daily is still marked in development).

### Controls, tutorial, tips, text

- Action `'sprint'` becomes `'holdback'` everywhere: `ACTIONS`, labels, default keys
  (Left, alternate A), pad defaults (`ls_left`, extra `dpad_left`), the remap screen.
- Saved bindings: `BINDINGS_VERSION` goes up; a saved sprint binding is dropped and
  Holdback takes its default, with a test for the migration (as for `dash: 'rb'`).
- Tutorial: the SPRINT section becomes HOLDBACK, built round a landing a full-speed jump
  overshoots and a held-back jump makes.
- In-run tips: the sprint tip ("HOLD TO SPRINT: IT'S BEHIND YOU") goes; a Holdback tip is
  shown before the first short landing or pad, and retires once used.
- Guide, help lines, controls hint (`F3`), Store listing and certification notes, README:
  every mention of sprint and Adaptive, and the controls list.

### Removing Adaptive

- Mode `'adaptive'` leaves `MODES`, the PLAY cards (two cards, Rookie and Hunter, laid out
  for two), `mode_unavailable`, `--mode`, `--dda`, the debug readout, the guide, settings
  help.
- `phantom/dda/` and its tests, `results/phase05/`, the `DDA_*` constants,
  `SimCore.dda`/`level_dda` and the world's `difficulty_offset` go, unless something
  the Hunter's training or the scripted players use depends on them (checked, not assumed).
- Saves: `settings['mode'] == 'adaptive'` and `adaptive_difficulty` load as Rookie; run
  history rows with mode `adaptive` still display in Stats.
- Build: `sklearn`, `scipy`, `joblib` excluded; `--no-adaptive` and `PHANTOM_BUILD_ADAPTIVE`
  go; `build_rules.LEFT_OUT` loses its scikit-learn line. `requirements.txt` drops
  scikit-learn.
- Store: description, features, screenshot 6 (the PLAY screen) and its caption regenerated.

### Version

1.9.0: a change players will feel, not a fix.

## Checks (what "thoroughly" means here)

- The full suite green, with every test that held sprint rewritten to the new controls, and
  new tests for: the speed easing (no frame-to-frame jump above a threshold), Holdback's
  target speeds, the binding migration, the Adaptive-save migration, and each recalibrated
  number against its target.
- Simulated: catch rates per mode and archetype, time to districts and unlocks, run length
  (`sim_careers`), before and after, in a table in the commit or the README.
- Holdback measured worth it: for each situation listed above, a scripted player that holds
  back there does better than one that doesn't.
- Rendered: filmstrips of Holdback in and out, the speed power-up, a dash, across the cycle;
  golden frames compared, with every change explained; the PLAY screen with two cards.
- The Hunter: catch rate against the scripted players no worse than today's, else its
  pressure is retuned (not retrained) until it is.
- The built game launched; the Store package built and run through the certification kit.

## Left to the builder

- Exact easing curve and times, within "smooth on a filmstrip and in play".
- How each recalibrated number is reached, as long as it is derived in `tuning.py` and
  tested.
- The tutorial's Holdback layout and the tip's wording.
- Order of the work.

## Where this sits

1. Remove Adaptive. 2. Auto-run, Holdback, smoothing, recalibration (this document covers
1 and 2). 3. A developer-only recording switch; Aman plays. 4. Clone players from the
recordings and retrain the Hunter against them and the scripted players, measured on
held-out runs. 5. Local Versus.
