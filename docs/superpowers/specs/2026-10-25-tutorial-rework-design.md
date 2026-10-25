# Tutorial rework

2026-10-25. Written for Aman. Aman asked for it on 2026-10-21 ("smtg much more understandable nd smtg actual tutorial feel like for the users") and for the build on 2026-10-25 ("research in depth, refer to other games, study how tutorials are made nd then go ahead with the tutorial. make it, i'll try and send review/changes"). Aman opted out of the questions, so every call below is mine and is open to change after you play it.

## What is wrong with today's tutorial

- **It is a checklist.** It has 11 sections, one per move. Each puts the same obstacle down twice, writes the instruction overhead, and counts the move at a gate. You read a sentence, react in time, and get sent back to the section's start, up to 3,200 px back, if the count is short. Nothing in it builds on what came before, and nothing tests it.
- **It teaches things a new player doesn't have, and misses things they do.**
  - It teaches Aero Dash, a shop upgrade, so it plays with a loadout that isn't the player's. It also uses its own dash recharge (`TUTORIAL_DASH_COOLDOWN`), which the Holdback work said the rework should drop.
  - It never teaches the trap or the laser gate, which every player now has from run 1.
- **HOLDBACK teaches the wrong thing.** It uses a pair of pits that you overshoot at full speed. In a run, Holdback is for a laser gate, a bomb, and recharging the dash and Breakthrough twice as fast. None of those appear in that section. This is the section that "made no sense" when you played it.
- **It front-loads what you would find out yourself.** Vents and pads, power-ups and the combo each get a section. They are self-evident on the street, or the in-run tips already cover them at the moment they matter.

## What the research says

| Source | What it shows | What we take |
|---|---|---|
| Super Mario Bros. 1-1 ([Medium](https://medium.com/@daverage/learning-from-games-onboarding-and-mario-53334c7576f1), [Pinnguaq](https://pinnguaq.com/learn/mario-maker-level-design-basics/)) | The level is the teacher. You meet a hazard in a safe spot, then a harder version right after. | The obstacle asks for the move. Words support it; they don't replace it. |
| Nintendo's kishōtenketsu ([Koichi Hayashida](https://en.wikipedia.org/wiki/Koichi_Hayashida), [MCV / GMTK](https://www.mcvuk.com/development/video-nintendos-level-design-secrets-in-four-steps)) | Introduce a mechanic, develop it, twist it, then a final test that needs everything. | Every lesson runs: *introduce* (safe, guided), *practise* (a nudge, no hand-holding), *twist* (combined with something learned earlier). The course ends with one test that needs it all. |
| Celeste ([commentary](https://mechanicsofmagic.com/?p=14811), [Wayline](https://www.wayline.io/blog/silent-tutorials-player-learning)) | Failure costs seconds: you restart the screen, not the level. Hints come only when you keep failing. | Checkpoints before every obstacle. When you fail, the hint says what went wrong. |
| Mobile runners' first run ([Unity FTUE tips](https://unity.com/how-to/10-first-time-user-experience-tips-games), [Roblox onboarding](https://create.roblox.com/docs/production/game-design/onboarding)) | Get to the fun fast. The first thing you do is the core mechanic. Runners commonly stop the world and wait for the first swipe. | The first time each move is needed, **the world freezes and waits for that key**. Your first jump can't be mistimed. |
| Andersen et al., CHI 2012 ([paper](https://grail.cs.washington.edu/projects/game-abtesting/chi2012/)) | 45,000 players: tutorials raised play time by up to 29%, but only in the complex game. Things you can find by experimenting didn't need teaching. Context-sensitive help did better. | Teach what can't be guessed: the keys, Holdback, the perfect dash and the trap. Leave the self-evident to discovery and the in-run tips. |
| Titanfall 2's Gauntlet ([Aftermath](https://aftermath.site/vholume-game-titanfall-2s-gauntlet-indie-parkour/), [Guinness](https://www.guinnessworldrecords.com/world-records/514353-fastest-completion-of-titanfall-2-gauntlet)) | The training course ends in a timed run with a leaderboard, and people replay it for years. | The tutorial ends with **THE CHASE**, a timed run of everything with the Phantom behind you, and your best time is kept. |
| Mirror's Edge Runner Vision ([World of Level Design](https://worldofleveldesign.com/categories/level_design_tutorials/one-mistake-in-mirrors-edge.php)) | Colour marks what to use. Players get stuck when the next thing is off screen. | Every lesson's obstacle appears on screen before you need to act. The laser gate's strip already lights where to hold. |
| Endowed progress (motivation research doc) | People finish more when they start with progress made. | Finishing the tutorial the first time pays for your first upgrade. |

## The design

Eight sections, about two and a half minutes for a first-timer. Each section is short, and failure puts you back seconds, not a whole section.

| # | Section | Introduce (the world waits) | Practise (a nudge) | Twist / test (no help) |
|---|---|---|---|---|
| 1 | RUN AND JUMP | a wall | a gap | a wall, then a gap close behind it |
| 2 | DOUBLE JUMP | a tall block: jump, then it freezes at the top and waits for the second jump | another block | a pit too wide for one jump |
| 3 | HOLD BACK | a laser gate: it freezes on the lit strip and waits for Holdback | a second gate | (comes back in DASH and THE CHASE) |
| 4 | DASH | spikes: it waits for the dash | a second set, too soon for a dash at full speed: it waits for Holdback ("recharges twice as fast") | spikes right past a laser gate. Hold back on the strip and the dash is ready again |
| 5 | BREAKTHROUGH | a bulkhead: it waits for Breakthrough | a second bulkhead: climb it, Breakthrough isn't back yet | |
| 6 | THREATS | the first shot: it waits for the jump | a second shot, and a bomb's ring | |
| 7 | THE PHANTOM | close behind: it waits for the shot | it winds up: it waits for the perfect dash; then it waits for the trap | |
| 8 | THE CHASE | | | 30 seconds of everything, the Phantom behind you, against the clock |

- **The loadout is the starter loadout**, what a new player owns: dash, blaster and trap at level 1, and the double jump. The dash recharges in its real 5 s. There is no Aero Dash, and `TUTORIAL_DASH_COOLDOWN` is gone.
- **The freeze.** When a cue is reached, the world stops dead (as the game's hit-stop does) and the prompt shows the key. It waits until that key is pressed, or held for Holdback. Then the world goes on with the key in, so the move happens exactly where it should. Each cue fires once per attempt. The background is not dimmed.
- **Checkpoints.** A fall or a lost last pip puts you back just before the obstacle you failed, with full pips, not at the section's start. The hint over your head says what went wrong:
  - FELL SHORT / OVERSHOT for a pit;
  - ZAPPED: HOLD ON THE STRIP for a laser gate;
  - for spikes, either DASH RIGHT BEFORE THEM, or, if the dash wasn't recharged, HOLD BACK TO RECHARGE IT.

  In a lesson, a laser gate zap or a spike hit sends you back at once, because those are the sections teaching them. Anything else costs a pip, as in a run.
- **Gates stay.** They are the section's end. A section still won't open until you've done what it teaches. The cues make that the natural path.
- **THE CHASE.** The Phantom chases as in Rookie. Hits cost pips; a fall costs a pip and puts you past the pit, as in a run. Losing your last pip puts you back at the last checkpoint, and the clock keeps running. The time shows on the HUD while you run.
- **The end card** shows your time and your best, and "+600 COINS: YOUR FIRST UPGRADE" the first time only. It offers PLAY, RUN THE CHASE AGAIN, SHOP and MAIN MENU. Below the buttons it lists what you'll find on the street: vents, pads, power-ups, the combo, districts and revives.
- **Left to discovery and the in-run tips:** vents and pads, power-ups, the combo, Aero Dash and Jet Boots (shop upgrades with their own previews), and the Phantom's ambush from ahead.

## My calls (change any of them after you play)

1. Dropping the VENTS AND PADS, COMBO, POWER-UPS and AERO DASH sections.
2. The first-completion reward is `SHOP_FIRST_PRICE` (600) coins. It is paid once, recorded in the save, and a replay pays nothing.
3. Freeze-and-wait rather than slow motion. The sim steps in fixed frames, so slow motion would judder. A hard freeze reads as deliberate, and the game already uses hit-stop.
4. Checkpoints sit `CHECKPOINT_BACK_PX` before each obstacle.
5. THE CHASE is part of the tutorial, not a separate mode, and its best time is only shown on the end card.
