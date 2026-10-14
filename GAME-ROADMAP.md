# Phantom Chase — Game Roadmap

> **Picked up again on 2026-10-13, after being parked on 2026-09-27.** Items 1, 2, 3, 5 and 7
> below were built; 4 was withdrawn with reasons given; 6 was decided. Item 9 records the
> release polish pass that brought it back, and what that pass left open.

A professional look at where the game stands against the endless-runner genre, and what
would move it from "a solid runner" to "a runner people can't put down." Written 2026-09-27,
after the capstone closed. This supersedes nothing about the design already decided (see
`git log` for those calls) — it audits the shipped game and proposes what's next.

## How this was built

Two passes, kept separate on purpose:

1. **Genre research** — what independent analyses of Subway Surfers, Temple Run 2, Alto's
   Odyssey, Crossy Road and the wider runner/hypercasual literature say drives retention:
   game feel ("juice"), first-time user experience, flow and near-miss psychology, death and
   retry design, procedural-vs-authored content, and accessibility.
2. **A code audit**, not a guess — every claim below about what the game already does or
   doesn't do is grep-checked against `phantoms_assasin.py` and `phantom_chase/`, not
   inferred from the README or from `tools/sim_careers.py` (that tool models an empty save
   and non-learning scripts; see the `sim-careers-is-not-players` note — it is unfit for
   design judgement and nothing here relies on it).

## The honest starting point: this is already an unusually well-built runner

Before listing gaps, the things that would normally *be* the gaps in a first pass at this
genre are already done, and done to a standard above most of the games this was compared
against:

| Standard genre gap | Status here |
|---|---|
| Forgiving input (coyote time, jump buffering) | Done — `COYOTE_FRAMES`, `JUMP_BUFFER_FRAMES` |
| Game feel / juice (hit-stop, screen shake, particles) | Done — `HITSTOP_HURT/STUN/PERFECT`, `Camera.add_shake`, `ParticleSystem` |
| A skill-expression combo system | Done — coin combo with a multiplier, breaks on a miss |
| A "near miss" skill moment | Done, and it's the game's best idea — the perfect dash: land a dash right as the Phantom lunges and it stuns, with its own hit-stop and camera beat |
| Contextual, non-intrusive tutorial | Done — `TIP_ORDER` teaches one verb at a time, only when it applies, and retires itself |
| Transparent scoring (no black-box number) | Done — the game-over screen itemises distance, coins, multiplier, sums to the final score |
| Instant retry, no punishment screen | Done — `R` on the game-over screen, no ad gate, no load |
| A reason to return beyond "beat your score" | Done — Daily Run with a seed everyone shares, a ghost of your best, streaks, three rotating missions, an account level |
| Procedural content that still teaches specific skills | Done — `InfiniteWorldGenerator` plus the daily seed's fixed layout |
| A meta-progression that isn't just numbers going up | Partly — moves earned by distance (not bought) is a genuinely good idea; the *rest* of the shop is closer to the generic tier |

That list is why this roadmap doesn't propose "add a combo system" or "add screen shake" —
those arguments were already had and won, apparently without anyone needing to tell an AI to
research it. What's below is what's left.

## What's actually missing or thin

### 1. The Phantom is introduced, but nothing else has a "why" — DONE (2026-09-27)

The chaser has a name, a look, and three modes (Rookie/Hunter/Adaptive) with mechanical
identity. Everything else in the world — five districts, the Cyber Gun, the Heli Bomber — is
introduced by title card and hazard type, with no in-fiction reason to care. Subway Surfers'
entire cast-and-cosmetics business is built on a wisp of narrative ("you tagged a train, a
cop is after you"); it's doing almost no simulation work and a lot of hook work. This game
has a much better premise sitting right there (a droid, a hunting AI, a collapsing city) and
currently spends none of it outside flavour text.

**Done (2026-09-27), and the premise turned out to be already written.** The boot sequence
establishes it: the signal link drops, `SIGNAL LINK: UNSTABLE`, `ERR0R_#91`, and a voice spells
out *"...they are watching..."* and *"...don't stop..."* before `RUN.` Nothing else in the game
ever picked that thread up — the guide was mechanical from top to bottom.

So the fix was to continue it rather than invent a second premise: a new **THE SETUP** section,
first in the Game Guide, saying that you came up unsupervised and the city noticed, that the
Phantom only has to reach you once, and that the districts are not a route you chose. It also
gives each of the three modes a reason to exist in fiction rather than only in mechanics —
Adaptive in particular reads much better as *"not trying to end the run; it holds the pressure
where you are working hardest and watches what you do there"* than as a difficulty setting.

It is plain strings in `_get_guide_sections`, so it is easy to rewrite — and it should be
rewritten in Aman's voice rather than kept as drafted. One rendering note: the guide's text
renderer treats an em dash as a label/description separator and dims everything after it, so
lines meant to read uniformly must not contain one.

### 2. The difficulty curve freezes about a kilometre in — PARTLY DONE (2026-09-27)

**This item was rewritten once the real numbers turned up.** It originally argued from threat
*arrival times*. Aman's own save says the arrival times are not the problem:

| | `sim_careers` claimed | Aman's save |
|---|---|---|
| Mean run | 38 s | **186 s** |
| Mean distance | ~290 m | **1,859 m** |
| Best | ~600 m | **6,300 m** (Hunter) |

The sim was out by roughly 7x, which is the second time it has misled this analysis. What the
constants actually say is that **every difficulty dial saturates long before a real run ends**:

| System | Stops changing at |
|---|---|
| Cyber Gun charge threshold | ~480 m |
| Level generator difficulty (`get_difficulty` clamped to 8.0) | ~1,024 m |
| Speed ramp (1.78 of a 1.90 asymptote) | ~1,200 m |
| District variety (the four-district cycle repeats) | ~1,200 m |
| Heli Bomber drop interval (6 s floor) | ~1,440 m |

So the game stops changing around 1.4 km, and an average run goes 400 m past that while the best
run goes **4,850 m past it — 77% of it spent on a frozen curve.**

**Done:** `get_difficulty` no longer stops at 8. Past that knee it keeps climbing at a quarter
speed to `LEVEL_DIFFICULTY_MAX` (14) around 4 km, and `GAP_CHANCE_MAX` rises with it. Measured
over 60 seeds per stretch: gaps per 19-chunk stretch go 9.00 at the old ceiling, 11.28 at 2.2 km,
11.75 at 4.7 km — about **a third more holes in the road** deep into a run. Nothing below the
knee moves at all, so the early game is untouched.

**Tried and put back**, which is the more useful finding: raising the spike-share and
ground-obstacle ceilings as well. A district says what it is by *adding to the base* — Blackout
+2 walls, Foundry x1.6 spikes — so lifting the base for everyone eats the margin that makes it
recognisable. Blackout's obstacle edge over Neon Row fell from 1.50x to 1.14x and a district
test caught it. Gaps are safe only because `gap_mult` multiplies the cap rather than being
clamped against it, so Skyway keeps its full 1.8x.

**Also done — the district cycle now escalates per lap.** The remaining dials could not be
pushed further without unfairness or the dilution above, so the answer was a new element rather
than a larger number, exactly as the genre research says. Districts kept their set piece for the
whole run, so a second pass through The Stacks split in two exactly as the first had.
`districts.lap()` counts whole passes through the cycle and `districts.setpiece_at()` hands back
the district's own trick on even laps and **its opposite on odd ones** — so The Stacks splits at
300 m and ambushes at 1,500 m. Both set pieces already existed, so this costs no new art, no new
code paths and no new balance surface. The district card names the pass (`DISTRICT 6    PASS 2`)
so the escalation is legible rather than merely felt.

### 2b. The original framing: the threat calendar arrives before most runs are half over

This is a fact about `phantom_chase/tuning.py`, not about simulated players — these are
absolute game-time constants, not distance or skill dependent:

| Threat | Arrives at |
|---|---|
| Walls | 10–20 s (randomised) |
| Cyber Gun | 30 s |
| Spikes | 26 s |
| Heli Bomber | 34 s |

Every hazard in the game is on-screen by 34 seconds of game time, regardless of who's
playing. What separates a new player from an expert is only how well they dodge an already-
complete roster, never *discovering more of the game*. Genre research on procedural runners
is unanimous that difficulty should ramp by introducing new *elements*, not just more of the
same ones, for as long as the design can afford to stagger them.

**Proposal:** stretch the threat calendar out — push Heli Bomber and the Cyber Gun's charge
threshold later, or gate them by district instead of raw seconds, so a competent player is
still meeting something new in district two and three. This is a `tuning.py` constant change
plus a design pass, testable in isolation with `tools/sim_careers.py --set` for the mechanical
side (it can still measure *when a threat first appears*, even though it can't judge *whether
a change feels good* — that's a you-playtest question, not a sim one).

### 3. Skins are cosmetic-only — ONE PROTOTYPE SHIPPED (2026-09-27)

Confirmed in code: `skin_color` only changes the player's colour (`phantoms_assasin.py:1466`).
Alto's Odyssey's whole cast-selection hook is that each character *plays* slightly differently
(higher jump, better wall-ride) — cosmetic choice becomes a playstyle choice, which is a far
stronger reason to unlock the next one than colour alone. This doesn't need six characters;
even one alternate "build" — say, a skin that trades max integrity for a faster dash recharge —
would validate whether build variety is worth investing in further.

**Done as one prototype, deliberately not a roster.** `SKIN_TRAITS` is a table beside `SKINS`
holding exactly one entry, and **Overclock** (600 coins) is the test case: **one less integrity
pip, and perfect dashes stun for twice as long.** It is a trade rather than an upgrade, and it
points at the move the game is proudest of, so buying it is a statement about how you intend to
play rather than a straight power increase.

Two things fell out nicely. Existing skins were left alone on purpose — adding a trait to
Shadow Purple would silently change the game for anyone already wearing it. And the Daily Run
needed no special case at all: a ranked run swaps the whole loadout for `DAILY_LOADOUT`, which
carries no skin, so a trait can never reach it and the shared seed stays fair. There is a test
pinning that, because it is the kind of thing a later trait could quietly break.

Whether to build a roster on top of this is the open question, and it wants play, not analysis.

### 4. Colour-vision check: mostly fine, one real spot, checked and corrected

First pass at this flagged `NEON_GREEN` heal pickups against `NEON_RED` hazards as a red-green
colour-blindness risk (the pair that fails for deuteranopia and protanopia, ~1 in 12 men). Went
back and read the actual draw code rather than stop at the colour constants, and that specific
worry doesn't hold up: the heal pickup draws as a floating pulsing cross, hazards draw as
ground-mounted spike triangles with a skull icon, and barriers are a cross-hatched cyan box —
three different silhouettes in three different contexts, readable with colour removed entirely.
The Adaptive-difficulty HUD line pairs colour with its own text ("easing off" / "pushing
harder"), so that's covered too. **Retracting that finding rather than leave it standing.**

One spot was flagged as remaining: the integrity pip bar (`_draw_pips`) uses colour alone to
mark "more than half health" (green) versus "half or under" (yellow). On a second look that
doesn't survive either. **The information a player needs from the bar is how many pips are
left, and that is carried by the count** — filled pips are bright, spent ones are near-black
(`50, 18, 26`), which is a luminance difference that survives any colour vision. The last pip
pulses, which is motion. The green/yellow threshold is decorative emphasis on top of
information already conveyed three other ways. **Nothing to fix here; item withdrawn.**

### 5. No death cause on the result card — DONE (2026-09-27)

The game-over screen is genuinely good — the itemised score breakdown is the "textual feedback"
research explicitly calls out as a retention lever, and the Hunter card explaining what it read
about you is a standout idea unique to this game.

*Correction to the first draft of this item:* it claimed the game never says how you died. It
does — `_begin_death_moment` shouts a word over the freeze-frame (CAUGHT / FELL / SPIKED /
BOMBED / SHOT). What was actually missing is that the word is **gone by the time the result card
is up**, so the screen you sit and read carries no trace of what ended the run.

Fixed: `DEATH_CAUSES` phrases each cause in full, and the card now carries one muted line under
the score — *"Shot down by the Cyber Gun  —  THE STACKS, 77 s"*. The separate "Time" row was
folded into it rather than stacked on top, so the card gained information without gaining
height. Verified by rendering both the plain card and the crowded one (score-multiplier row plus
the Hunter card beside it) and checking the line clears both.

### 6. The boot sequence is a toll on every launch — but the first draft of this item was backwards

The original version of this item said a *first-ever* launch should skip the 11.75s boot
sequence, on the FTUE principle that the first thirty seconds decide whether someone comes back.
Reading the code changed my mind, and it's worth recording why rather than quietly swapping it.

What the code does: `Game.__init__` always starts in `STATE_BOOT_SCREEN`, the full sequence runs
every launch, "PRESS ANY KEY TO SKIP" appears at 1.6s, and **nothing is written to the save about
having seen it**. There is no first-launch case and no returning-player case — every launch is
identical.

Why the first draft was wrong: the first launch is when the sequence is *worth the most*. It's
novel, it sets the tone, and the player just chose to install and open a game — they have intent
and they are not one tap from a store page. The FTUE research is drawn largely from free-to-play
mobile, where a user with no investment bails in seconds; it transfers badly to a download
someone sought out. The launch where the sequence is a pure tax is the *fiftieth*, and that's
also the one where the player must press a key to get past it, every single time.

So the change worth considering is the opposite one: **remember that the sequence has been seen,
and on later launches either shorten it or let it pass on its own.** That is a taste call about
a piece of the game built deliberately and recently, not a defect — so it is left here as a
decision for Aman, not something to implement unasked. Doing nothing is a perfectly defensible
answer; the sequence is good, and it is already skippable.

**Decided (2026-10-13): the short version.** Aman chose it. The first launch plays the whole
sequence; every launch after comes in on the dark after the cut to white, then RUN. and the
menu, in under two seconds. It starts after the flash rather than on it: the flash is what ten
seconds of build-up pay off in, and cold it is only a white screen. A save that already has runs
in it counts as having seen it.

### 7. The near-miss is real but invisible on the scoreboard — DONE (2026-09-27)

The perfect-dash mechanic *is* the near-miss effect the psychology research describes — it's
there, it's already excellent design. What's missing is surfacing it as a *stat you're chasing*
outside the run itself: best combo and best distance are tracked and shown; best perfect-dash
streak in a single run isn't surfaced anywhere a player would see it between runs (it's logged
as `perfect_dashes` in `stats`, feeding a mission, but has no visible "best" the way distance
and combo do). Small, and it directly rewards the game's single best skill move by name.

Fixed: `best_perfect_run` joins the lifetime stats, updated in `_record_run` alongside the other
bests, and the Stats screen carries one row for both numbers — *"Perfect dashes  12  (best 4 in
a run)"*. The lifetime tally was being kept and shown nowhere either, so both are now visible.
Old saves pick the key up from `DEFAULT_STATS` on load, and `_stats_layout` closed the list up
to fit the extra row without touching BACK.

### 9. The release polish pass (2026-10-13)

Played through the real game loop with a scripted player that uses every move, and read
against the run history (53 runs). What it found and what changed, each with its test:

- **A first run was a Phantom gauntlet.** Stealth shots at 11 s and rage at 18 s, before a new
  player has a dash or a blaster: every hit in the first 40 s was the Phantom's, and Aman's
  own first installed run went exactly that way (39 s). Rage now waits for the dash and the
  stealth shot for the level the Phantom's other shots start at (a gate it skipped).
  Simulated new players: median first run 39 s -> 78 s, all three moves earned 11/30 -> 26/30.
- **Rage was hiding a safe spot.** Pinned against a wall, a runner had the Phantom jump the
  wall and stand on top of it, out of reach, for good. It no longer jumps a wall the runner
  is this side of, and comes down off anything it stands on straight over them.
- **A pit ended the run whatever pips were left** (a fifth of all recorded runs). It costs a
  pip and puts you back past the pit; the tutorial still sends a fall back to the section start.
- **A revived runner was invisible through the 3-2-1**, and the hit's red flash froze over it.
- **SPACE on the game-over card went to the menu.** It retries now; ESC leaves.
- **Tips on the skyline landed on the ability banner.** They drop under the runner up there.
- **The Game Guide described a game that no longer exists** (coin continues, 20-damage spikes,
  a charge meter, an 8-11 hits/min adaptive band) and never mentioned bulkheads or B.

Left open, for a decision rather than a fix:

- ~~The overlay menus (pause, settings, controls, the end card) are still the old boxed buttons,
  where the main menu is the redesigned terminal column.~~ Done in 1.5.0 (item 11).
- ~~The chase music sits about 4 dB quieter than the menu track (RMS -24.5 against -20.9 dBFS).~~
  Done in 1.5.0 (item 11).
- The bulkhead's ledge is still waiting for the reward the tuning says will go there.

### 10. A new intro, THE HUNT, and a logo (2026-10-14)

The boot sequence was eleven seconds of small terminal text in a box: it never showed the
city, the droid or the Phantom, and the title simply appeared in the menu. It is replaced by an
11 s cinematic drawn live from the game's own city, sprites and street. The Phantom's eyes open
in the dark; its red sight hunts the city, locks on the wrong thing, then finds the droid (the
only colour in the frame); the droid bolts and the colour floods back; the chase cuts on a
quickening heartbeat; the Phantom winds up with its real tell and lunges; three claw marks tear
the frame; half a second of black and silence; the title slams in and glides to its place in the
menu without a cut. It plays whole on every launch: the first time it cannot be skipped, and
after that `Enter` or `Space` (`A` or `Start` on a pad) skips it, with a note on screen saying so.

The logo replaces the typeset title: PHANTOM over CHASE, the O drawn as the Phantom's hood with
its eyes inside (`tools/make_logo.py`, chosen by Aman out of six directions). The intro opens on
those eyes and ends on them. Its sounds are synthesised in `phantom_chase/intro_sound.py` and
baked with the rest; the slam is the loudest thing in it, and the menu's music rises under it.

Measured at 1080p it holds 60 fps through every visible beat. What that took is in the code:
frame buffers drawn into rather than allocated, the title's art built in the black, and the
city always drawn onto the frame itself, because pygame re-encodes its layers for each new
surface (60 ms) and that stall had landed on the frame the menu takes over on.

### 11. The tester build, 1.5.0 (2026-10-14)

What had to be right before the game went to people who are not Aman:

- **The free revive token says so.** Reaching 150 m gives a token, and a player who had bought
  no potions was offered a continue with no idea why: the only sign was a word in the HUD's
  corner turning white for a second. Picking it up now puts REVIVE TOKEN PICKED UP, the
  distance and what it does in the middle of the screen, queued with the other banners. (For a
  build, 1.4.1, the token was removed instead; it came back with the banner.)
- **The chase is as loud as the menu.** Both were levelled to the same peak, and the chase's
  drums are nearly all peak, so pressing PLAY turned the music down by 2-2.7 LU. A look-ahead
  limiter holds the hits under a ceiling before levelling; every chase track is now within half
  a LU of the menu's, measured K-weighted, with the mixer's headroom unchanged.
- **Crash reports.** One file per crash in `crash_reports/`, saying what the game was doing,
  the version, the machine and the end of the display log; faults below Python are caught by
  `faulthandler` and filed on the next launch; the dialog offers to open the folder and the next
  main menu asks for the report once. The installed build had never shown its crash dialog at
  all: the handler wrote to a stderr a windowed build does not have, and raised.
- **One game, not two.** Pause, settings, controls and the tutorial's end card were stacks of
  outlined boxes. They are the main menu's column now: a heading over its rule, labels with a
  gliding marker, settings' values set right, a strip naming the keys (or the pad's buttons), and
  the paused run or the city showing on the right. The game-over and continue cards' buttons are
  rows with their keys.

### 12. The Phantom moves like a body, and the shop joins the menus (1.6.0, 2026-10-14)

- **No floating.** Traced frame by frame over eight two-minute runs it spent 14-31% of each run floating
  up after the runner and drifting down, and passed back and forth under a runner overhead. It now has
  the runner's ways up and no others: a jump, to a runner standing within a jump's reach; a launch pad
  it runs over and an updraft vent, by the runner's physics, when the runner is up out of reach. Under
  a runner it cannot reach it closes no faster than it can brake to their pace 60px behind them.
- **The pause dims the run**, and **the shop** is in the menus' column, with the key strip (and a
  clickable BACK) along the bottom of the shop, guide, stats and mode screens.
- **The Hunter measured weaker than Rookie** (test players ~80 s against it, 50-70 s against
  Rookie): its policy was trained on an older Phantom's movement. Retrained in 1.7.0 (item 13).

### 13. The Hunter retrained, and every screen in one language (1.7.0, 2026-10-14)

- **A trainer in the repository** (`tools/train_hunter.py`, `phantom/training/`): double DQN with
  3-step returns, actors in worker processes, learning from the Rookie's rules as demonstrations
  (DQfD's large-margin loss) as well as from reward. It trains through the shipped
  `HunterController`'s own encoding, and a test checks the two choose identically over a run.
- **What retraining showed.** On the Rookie's body no policy beat the Rookie's rules: plain DQN came
  out at 57-90 s, with demonstrations 61 s, against 59 s. The Rookie's sprint eases to the runner's
  pace and settles ~120px behind, so any chaser with it catches only a runner who falters. The
  Hunter's sprint now closes all the way in (`HUNTER_PACE_NEAR/RAMP`), and keeps the Rookie's
  distance from a runner it cannot catch -- closing in on an invincible runner only ran it through
  them, front and back.
- **Result** (40 held-out test players, 150 s cap, every move owned): Rookie 59 s and 4.9 catches a
  minute; the Rookie's rules in the Hunter's body 46 s; the trained Hunter 43 s and 8.7 a minute.
  Careers from an empty save: first runs 70 s against Rookie, 31 s against Hunter, ~33 s through six
  runs with dash earned by 75% by the fourth -- near the 28 s the mode was first tuned to.
- **1.7.3:** a dash carries ~40% further (139px over running, from 97), the perfect-dash window reaches
  155px behind (from 110), and Breakthrough's charge goes ~40% further; the Hunter is fine-tuned on the
  new dash from its own weights (`--init`): Rookie 61 s, Hunter 43 s.
- **The guide, the stats and the mode choice** are drawn in the menus' language (city, heading in
  the column, plates, rows), and the boxed-button path every menu drew through is gone.

### 14. Missions with a point, a forgiving combo, a solid shop (1.7.3, 2026-10-14)

- **What missions are for:** something to aim at in every run besides distance, each pointing at a part
  of the game a player might not try alone. Modelled on Subway Surfers (sets of three raising a score
  multiplier), Jetpack Joyride (three at a time) and Alto's Adventure (sets of two familiar goals and
  one stretch), and on their known failure: a goal nobody can do parks the set.
- **The design** (`phantom_chase/missions.py`): a set is one goal about the run, one skill, one thing to
  try. Finishing a set ranks you up; every rank adds 10% to an ordinary run's score, up to double (never
  the Daily Run). Goals needing a move are offered only once it is earned; targets climb with rank but
  are held to 10% past a personal best and a ceiling set from measured runs; an unfinished goal rotates
  out after 5 runs. The old XP levels carry over as one rank per three missions finished.
- **The combo** survives a missed coin: a miss starts a 4.5 s clock, drawn draining under it.
- **PLAY** has the tutorial as a card under Rookie and the missions in the space beside it; **the shop**
  alone is on a solid page; the free 150 m revive token is gone; the menus' page is darker.


### 8. What this roadmap deliberately does not recommend

Respecting decisions already made, not oversights:

- **No leaderboards, no server-backed social competition.** [[competitiveness-personal-best]]
  chose local-only (missions, Daily Run, ghosts) on purpose. The genre-research finding that
  "leaderboards and social features increase retention" is true for free-to-play mobile titles
  with backend infrastructure; it does not apply to a downloadable desktop game with no server,
  and building one to chase this would be the single biggest architecture change on this list
  for a benefit the design has already opted out of.
- **No battle pass / seasonal live-ops content.** That entire model exists to monetise a F2P
  pipeline with a backend pushing new content on a schedule. This is a paid or free download
  with no live-ops infrastructure; a "season" here would be unshippable busywork, not a hook.
- **No push notifications.** Same reason — there's no backend to schedule them from, and
  desktop games don't have the OS-level notification channel mobile does.

## Proposed order

Roughly cheapest-and-highest-signal first, since the game is close enough to right that small
things matter more than a rebuild:

1. ~~**Death-cause line on game over** (item 5)~~ — done 2026-09-27.
2. ~~**Perfect-dash best streak, surfaced** (item 7)~~ — done 2026-09-27.
3. ~~**First-launch boot skip** (item 6)~~ — withdrawn; the reasoning was backwards, and the
   replacement (remember it across launches) is a taste call for Aman, not a defect.
4. ~~**Pip bar half-health cue** (item 4)~~ — withdrawn; pip *count* already carries the
   information, in luminance and motion, not colour.
5. ~~**A few lines of "why"** (item 1)~~ — done 2026-09-27; drafted, and wants Aman's voice over it.
6. ~~**Threat-calendar pacing pass** (item 2)~~ — done 2026-09-27; gaps keep climbing to ~4 km,
   and each further pass through the district cycle flips every set piece.
7. ~~**One skin with a real mechanical trait** (item 3)~~ — done 2026-09-27; Overclock ships as
   the single prototype. Whether a roster follows is a question for play, not analysis.

Items 1–4 are days, not weeks, and every one of them ships before the next mode (the
Zombotron-style explorable mode discussed separately) is worth starting — that mode inherits
whatever the runner's hooks currently are, so tightening them first raises the floor of
everything built after.
