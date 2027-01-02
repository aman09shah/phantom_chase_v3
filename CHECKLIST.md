# Checklist

Every change, improvement or note Aman gives goes in here the moment it is given, before any
work starts. Each item says what was asked, what was done, and what Aman needs to check.

- Each item has a number. Numbers are never reused, so "#7" always means the same thing.
- The box is ticked only when Aman confirms the item, or when it needed nothing from Aman.
- When the status changes, the item moves to its new section.
- Statuses:
  - **NEEDS YOU**: built, or a decision is waiting.
  - **IN PROGRESS**
  - **QUEUED**
  - **PARKED**: waiting on Aman's word.
  - **DONE**
- Commits are on `v3` / main.

---

## Everything left, ranked by impact and need (25 Dec)

Replaces the 30 Nov ranking. "Who" is who has to move next. Work goes from the top.

| Rank | Item | Who | Why here |
|---|---|---|---|
| **A** | **The repo and the filing** | | |
| 1 | #59 The public repo still shows a private detail in old commits | You, later | Put off on 31 Dec |
| 2 | #50 What the public repo shows | You (decide) | This list and your commit email are visible |
| 3 | #45, #46 Submit the IPR filing, NOC signed | Done, sent | |
| **B** | **Needed for the update** | | |
| 4 | #51 "Out of memory" crash on pause | Done 25 Dec | |
| 5 | #52 Enter does nothing on the main menu and on pause | Done 25 Dec | |
| 6 | #60 HUNT, judged and upgraded (with #42, #6, #8, #32) | Me | The weakest part, and new in this update |
| 7 | #61 Internet play (with #53, #5) | You (Epic setup), then me | A button that can't do what it says |
| 8 | #54 A new player's first minutes (with #21, #23) | You (check) | Tips, PLAY and the HUD in parts are done |
| 9 | #7 Daily Run has one counted try now (#78) | You (play it) | It no longer says "In development" |
| 10 | #55 The Hunter's card, and its difficulty | You (play it) | Card fixed; EASY is easier |
| 11 | #92, #95, #96 The Shadow Runners and the Phantom of your sheets, their colours and their animation | On hold, back to it 2 Jan | Not liked, 1 Jan; the original droid and Phantom are back (#97) |
| 12 | #28 The laser gate's power-down looked "on" | You (look) | Fixed 25 Dec |
| 13 | #16 Shop prices | Me, last | Approved; after every other change |
| 14 | #56 Store listing, privacy page, README line; #17 screenshots; the build | Me, then you | The last step; the listing describes an older game |
| **C** | **After the update** | | |
| 15 | #33 The hook: a reason to play past the first lap of districts | You | The biggest thing for keeping players |
| 16 | #22 Chasers react to traps, and a Hunter retrain | Me | The Hunter's next real step |
| 17 | #15 Visuals group 2 | Me | Polish; item 6 is built and not committed |
| 18 | #25, #24, #26, #29, #30 | You (decide) | Balance calls |
| 19 | #31, #18, #27, #19 | Parked | |

Waiting on you to play, look or listen: #1 to #4, #10 to #14, #41 (rebuild the installer: 4 and 5 are fixed), #47.
Clearing up: #38.

## Needs you: check or decide

- [ ] **#94 Your notes on HUNT, after playing it again**: WAITING ON YOU, said 1 Jan
  - Said: HUNT overall and the Phantom's abilities have improved, but there are quite a few points of improvement. You will play it again and send them all.
  - To do: remind you on 2 Jan, first thing.

- [x] **#102 Menu music: tense and sparse, in place of the score**: done, "feels great now" (you, 1 Jan)
  - Asked: take the music score off the menu and put in music of the Among Us kind, which will add the thrill.
  - Done: a new piece, written for this game and not taken from Among Us: a low hum that never settles, a few cold notes far apart, metal moving somewhere off, and a heartbeat that
    quickens as the Phantom comes near. 46 s, twice round the visions, with no seam. It sits a little under the chase's music, so pressing PLAY lifts.
  - The old score is kept: `phantom_chase_iterations/42-menu-music`.
  - I cannot hear it: I checked its loudness, its seam and that it is made of what a laptop's speakers can play. Your ears decide.
  - Said: it needs sharpness; this version is blurred.
  - Done: made again. Measured, the notes swelled in where they should strike, a 4 s echo lay over all of it, and nothing was left above 6 kHz. Now every note is struck hard and
        ends clean, the echo is short and thin, the hum is lower, and there is a ticking clock, which doubles as the claws close.
  - Said: it feels a little like a mash of random beats. The feel is nice; improve it a bit.
  - Done: one beat and one tune. Each part had kept a time of its own, and a third of what was struck fell off the beat. Now the clock, the heart, the steel and the notes are all on
    one beat. A short tune of four notes comes back again and again, and changes: resting, then unable to rest, then low, then over and over as the claws close, and then it stops.
    The visions follow the music's own clock, so the two always move together. Coming back to the menu, you come back to wherever it is.
  - Check: does it hold together now? Is the tune too simple, or right?

- [ ] **#129 How the game gets harder as it goes on**: researched, yours to decide, asked 2 Jan
  - Asked: research how games progress with time or distance without being the same thing faster. New things at intervals, the same things changed after a distance, or only speed? And find out which ours does.
  - Found, in others: speed alone is the plainest way. Better ones let speed level off and use three more: a new thing at intervals; a known thing changed or put together with another; and a rest before the next push. Mario shows a thing safely, builds on it, twists it, drops it. Sure Footing spends a growing budget on harder patterns and swaps the kind of pattern. Race the Sun gives each region its own challenges.
  - Found, in ours (12 test runs of 3,200 m that cannot die): to about 900 m it does this well, one new thing a district: walls, spikes, laser gates and the gun, the Phantom's shots, the bomber. Hazards go from 6.7 to 11.5 every 100 m and the pace from 7.5 to 10.6 m/s. **After 900 m nothing new comes, hazards stay level (10 to 12) and the pace adds under 1 m/s.** 1,000 m and 3,000 m are the same game.
  - My view: new things up to 1,500 m, by district (#127). From the second time through the city, two districts' pieces together.
  - Check: say whether to build it, with #127.

- [ ] **#128 The game has taken a step down in the last day or two**: done, yours to look at, said 2 Jan
  - Said: since about the middle level and the colour change it looks flatter, a little plain and a little empty. Not asking for the colours to be reverted, an observation.
  - Found: you are right, and for two reasons.
    - **The long middle street** took the street's own pieces away: over 2,000 m, ledges went from 6.0 to 2.2 every 100 m, launch pads 0.9 to 0.4, pits 1.1 to 0.6. Fixed (#125): all back to what they were.
    - **The colours**: the platforms and the street were lit in each district's own neon, and are now one pale blue everywhere. That was a part of every screen that changed every 300 m.
  - My view: give the platforms and the street their district's neon back, and keep the rest (red hurts, amber to use, grey wall). The Foundry's would be a warm red-pink rather than the orange that meant a bulkhead.
  - Pictures: `phantom_chase_iterations/57-district-colours`, the same moment before and now.
  - Said, 2 Jan: yes, give the districts their neon back.
  - Done: platforms and street wear their district's neon again: cyan, pink, violet, mint, green. The rest of the colour change stays.
    - The Foundry is violet, not the red-pink I first said: it stands out on the orange city, and red is kept for what hurts.
  - Pictures: `phantom_chase_iterations/58-cracked-ledges`, one for each district from The Stacks on.
  - Check: does each district feel like its own place again?

- [ ] **#127 What makes famous games' worlds interesting, and what ours lacks**: the falling ledges are built, yours to play, asked 2 Jan
  - Asked: research famous games properly: the environment, what you run around, the objects, what you can interact with. Find the common thread that makes them interesting, and what is lacking in ours. Think as a game developer.
  - Looked at: Canabalt, Alto's Odyssey, Jetpack Joyride, Subway Surfers, Sonic, Sure Footing, Race the Sun, Super Mario 3D World.
  - **The common thread: the ground does something.** What you run on and past acts on you, or you on it, with the buttons you already have. Alto added walls to ride and balloons to bounce on because its first world was "too static", with no new button. Canabalt's buildings collapse under you. Sonic has springs, bumpers and walls to burst.
  - What ours lacks:
    - **Platforms that do anything.** Six ledges every 100 m and all are the same slab. Only the pad, vent, bulkhead and hanging crate act, about 5 every 100 m, and most of those are bulkheads.
    - **Districts that play differently.** Ours change the city, the odds of the same pieces, and one threat. Alto's were "designed to feel distinct to play, instead of being a purely visual change".
    - **Shape.** Pieces are scattered by chance. Sure Footing builds runs of known shapes (stairs, drops, two-way splits, springs) with a rest after each.
  - My view, the one thing to build: each district gets a platform of its own that does something to the chase, not only to you. Decks, haulers and rails failed because they only took you the way you were going.
    - The Stacks: ledges that fall a moment after you land, and take the Phantom down if it follows.
    - The Foundry: a spring plate that throws you up and ahead of it.
    - Skyway: platforms that move, over wide pits.
    - Blackout: ledges that are lit in turn, and hold you only while lit.
  - Said, 2 Jan: yes, the falling ledges first.
  - Done, The Stacks (300 to 600 m, and each time round): most ledges are cracked, dark with an amber broken edge.
    - Half a second after you land on one it splits and falls. Keep running and you are off it in time; stop and you come down with it, unhurt.
    - If the Phantom is on it or under it, it goes down too, stunned: TAKEN DOWN! The Phantom alone never breaks one.
    - In HUNT as well, and in HOW TO PLAY.
  - Measured, 48 whole test runs: 4.4 ledges broken a run, the Phantom taken down 1.1 times. Median run 792 to 780 m; hits a minute in The Stacks 6.8 to 6.4. HUNT over 30 hunts: reading the droid pays 1.62 times as well as mashing, 1.69 before.
  - Tests: 3,201 passed, 3 slow measurements failed, the same three as before this work: perfect dash v holding back (72 v 84 catches, unchanged); HUNT over six hunts (1.26, was 1.38, asks 1.4); the runner bots over three runs.
  - Picture: `phantom_chase_iterations/58-cracked-ledges/1-the-phantom-goes-down-with-it.png`.
  - Check: play The Stacks. Is it fun to bait the Phantom onto one? Too many? Enough warning? The other three districts' platforms wait for your answer.

- [ ] **#126 The trap green again**: done, yours to look at, asked 2 Jan
  - Done: the lime it was, on the street, in the HUD, the shop and HOW TO PLAY.

- [ ] **#125 The middle level**: "this is what I meant" (you, 2 Jan), to be improved on
  - Said, after playing the first one: you meant platforms like the ones the game already has. It was the ground again, a long plain empty platform, and made the game more boring and flatter. Before that: walls and spikes on them, and check everything: no overlapping, distances, collision, nothing in the way of other objects.
  - Done: the long street is out. From about 80 m, small platforms like the others climb from the low ledges towards the rooftops, one to four at a time, at different heights, some one over another. About one in five has a wall or spikes, with coins over it. You come up through them. In HUNT and VERSUS too.
  - They are laid last, in air that is free, so the rest of the street is exactly the one it would be without them. A test compares the two.
  - Checked on 40 streets of 70 chunks each, and kept as tests: none overlaps or touches a platform, wall, spikes, coin, power-up, pad, vent, gate, crate or bulkhead; each is one jump from the last at every speed; there is room to land before a wall or spikes and to leave after; no pit or spikes where you come down off one.
  - Measured, 48 whole test runs, against before any middle level: the middle on screen 8% to 40% of the time; hits a minute 6.8 to 6.9; median run 833 to 831 m; coins 197 to 194; pads 5.2, as they were. HUNT: reading the droid pays 1.69 times as well as mashing, 1.68 before.
  - Tests: 3,190 passed, 4 failed. One was real and is fixed: a wall stood up there 20 m before walls start. Three are slow measurements: #25; HUNT over its six hunts (1.38, asks 1.4; 1.69 over 30); and the runner bots over three runs, which is luck of the draw (2 Jan, 24 runs).
  - Kept from the first one: the Phantom no longer hovers for good on a roof over a runner who stands still.
  - Pictures: `phantom_chase_iterations/56-small-platforms`.
  - Said, 2 Jan: yes, this is what you meant. It can be improved on, but it is a start.

- [ ] **#124 Power-ups keep their own colours**: done, yours to look at, said 2 Jan
  - Said: keep the power-up colours; the rest of the colour change seems OK.
  - Done: shield blue, overdrive yellow, magnet pink and heal green again, on the street and in the HUD. Everything else from #118 stays.
  - Check: nothing, unless I misread you and you meant keep them amber.

- [ ] **#123 Look for more places like #119 to #122**: two found and fixed; two left for you, said 2 Jan
  - Said: look for similar areas of improvement, if there are any.
  - Done: ROOKIE and HUNTER shared one best score on each difficulty. Each has its own now, and the result card names it. Old bests were sorted from the run history.
  - Done: a Daily Run counted towards the best of whichever mode was picked last. It no longer does.
  - Left: missions ask for a distance taken from your best on any difficulty, so a best on EASY makes them harder on HARD.
  - Left: PROFILE's chart draws runs on all three difficulties as one line.
  - Check: say if you want either of those two changed.

- [ ] **#119 Revival potions come back after one is used**: done, yours to play, said 2 Jan
  - Said: after using one it was back to three without buying any. There is definitely a problem with the potion.
  - Found: it does what it was written to do, which is not what a potion looks like. Revival Potion is a permanent upgrade: level 3 gives three revives at the start of **every** run. Used inside a run they do go down. This is the old question #29.
  - Proposed: make it a stock you use up. You keep up to three, a used one is gone until you buy another, and your three stay yours. Spare Revive, which already works that way, folds into it.
  - Said, 2 Jan: go ahead.
  - Done: a potion is used up when it brings you back, and kept if you do not need it. You hold up to three, at 1,000 coins each. Spare Revive is gone: it was the same thing.
  - Done: a save that bought the old upgrade keeps a potion for each level and gets the rest of the price back. Yours: three potions and 5,400 coins.
  - Check: use one, and see two at the start of the next run.

- [ ] **#120 Train the Phantom better?**: my opinion given; your call, said 2 Jan
  - Said: for a big improvement, train the Phantom better. What do you think?
  - Found: strength is not what it lacks. The test players last 36 s (median) against the trained Hunter and 65 s against the scripted Rookie, and it catches them 8.5 times a minute to 4.8.
  - Found: it is trained on the game of 14 Oct. It cannot see traps, spikes, laser gates or crates, so it runs into them. The Rookie, which most runs are against, is rules and is not trained at all.
  - Proposed: teach it to see those things and retrain, aiming at a Phantom that looks clever, not one that catches sooner (#22). After the friends' build, not before it.
  - Check: say whether to do it, and when.

- [ ] **#121 One best distance for every difficulty**: done, yours to look at, said 2 Jan
  - Said: the high score is pooled, so you cannot tell which difficulty it was set on. Keep them apart.
  - Found: scores were already kept for each difficulty. Distances were not: the PLAY cards, PROFILE and the BEST post in a run all used one number.
  - Done: each mode keeps a best distance for each difficulty. The PLAY cards change as you change difficulty, PROFILE shows the one you play on, and the post in a run stands at that difficulty's best. Your old runs are sorted by what the run history says.
  - Tests: 1,648 passed.
  - Check: change difficulty on PLAY and see that the bests are the ones you remember.

- [ ] **#122 Power-ups and heals by difficulty**: done, yours to play, said 2 Jan
  - Said: how often they come needs checking, and maybe balancing for easy, normal and hard. Say what you think, and whether there are other places like this.
  - Found: nothing on the street knows the difficulty. It changes only the Phantom (and the score's share). Power-ups, heals, coins, spikes, gates, the Cyber Gun and the Heli Bomber are the same on all three.
  - Measured, 20 whole test runs on each: power-ups are fine, about 2.5 to 3.8 a minute everywhere. Heals are scarce: with a starting kit 0.35 taken a run on EASY, 0.15 on NORMAL, 0.20 on HARD, for 5 to 6.6 pips lost a minute. Most runs end before the first one.
  - Found: in your last 30 runs laser gates, the Cyber Gun and bombs ended about 40%, and those are as hard on EASY as on HARD.
  - Proposed: heals sooner on EASY, a little sooner on NORMAL, as now on HARD. Power-ups left alone. The gates, gun and bombs gentler on EASY and sharper on HARD. Coins worth the same share as the score.
  - Said, 2 Jan: go ahead.
  - Done: a hurt runner waits 7 stretches of street for a heal on EASY, 10 on NORMAL and 14, as before, on HARD. Gates, Cyber Gun shots and bombs come 0.65 times as often on EASY and 1.25 on HARD. Coins are banked at the score's share, x0.8, x1 and x1.2, and the result card shows the sum. Power-ups are as they were.
  - Measured the same way, before and after, with your kit: heals taken a run 1.70 to 4.50 on EASY, 0.95 to 2.55 on NORMAL, 0.75 to 0.75 on HARD. Median distance 984 to 1,143 m, 820 to 780 m and 636 to 632 m.
  - HUNT, VERSUS and the Daily Run keep their own rules.
  - Check: does EASY feel easier on the street now, and HARD fair?

- [ ] **#118 Too many colours during a run?**: yes, it is an issue; one colour per meaning is built, yours to play, said 2 Jan
  - Said: in the chase and the hunt there are a lot of colours, from the number of objects and hazards. Do not just agree: analyse it, be sure, and say whether it is an issue or not.
  - Found: **yes, it is an issue, but the number of objects is not the main cause.** 450 frames of real runs, city left out: the objects alone show about 6 different colours at once in the chase (up to 10) and 6.6 in HUNT; with the HUD and words, about 8 of the 12 on the colour wheel. Even with only 3 or 4 kinds of object up there are 4 or 5.
  - Found: **the cause is that a colour does not mean anything.** Cyan is a wall that blocks you and, in Neon Row, a platform you stand on. Orange is a bulkhead to smash and, in Foundry, a platform. Red is the Phantom, the spikes and some of the new crates. Dangers are red, violet, pink and blue.
  - Found: bright object colour covers only about 2% of the screen, so it is not garish; it is many small things in different colours. The bright city is not the cause and stays.
  - Proposed: one colour per meaning. Red: hurts or hunts you (the Cyber Gun and the Heli Bomber too). Amber: use it, break it, collect it (crates in plain steel with amber trim). One calm colour for every platform edge, and pale grey for walls. Power-ups told apart by their icon. Then a calmer HUD: HUNT's seven move buttons are seven colours.
  - Said, 2 Jan: yes, build it and see if it works.
  - Done: **red** hurts or hunts you (the Cyber Gun, the Heli Bomber and a pit's edge were violet and pink). **Amber** is there to be used (pads, vents, power-ups, your trap, crate trim). **Pale blue** is what you stand on, in every district, and an opened gate. **Pale grey** is a wall. **Green** is health: the heal is the one power-up that is not amber.
  - Done: crates are plain steel. HUNT's seven buttons are one colour, and the one to press lights gold. The city is untouched.
  - Measured on the same runs, before and after: colours among the objects 6.1 to 4.0 in the chase, 6.6 to 3.9 in HUNT; with the HUD, 8.3 to 5.8 and 8.5 to 5.6.
  - Left alone: the Phantom still turns blue in RAGE, because that is its warning; and the rest of the chase's HUD.
  - Pictures: `phantom_chase_iterations/54-one-colour-per-meaning`, each before and after.
  - Tests: 3,173 passed, 1 failed, the slow measurement of #25.
  - Check: does it read calmer? Do you miss each district having its own platform colour?

- [ ] **#117 The grind rails are not a good addition**: rails out, falling crates in, yours to play, said 2 Jan
  - Said: they are there and it is okay, but you feel no need to ride them, and riding one is not enjoyable.
  - Found: the third thing in a row to fail the same way (deck, hauler, rail). Each is another way to go where you were going already; none of them does anything to the chase, so there is no reason to want it.
  - Said, 2 Jan: go ahead with loads you drop on the Phantom; you will only know by trying it.
  - Done: the rails are gone, and the street is as it was before decks, haulers and rails.
  - Done: **crates hung over the street on an amber cord.** Run past, then shoot the cord (your shots fly back at it), or dash through it. The crate comes down 0.3 s later. A Phantom under it is
    flattened, with the crate on top of it, for 1.5 s; then it heaves the crate off. It pays 10 coins and the biggest jump in combo there is. The cord burns white when a cut now would land. Too early or too late, the
    crate only breaks. It never hurts you or blocks you.
  - The neon sign is not built: one kind first, to see whether you like it.
  - How often: 24 whole test runs of about 450 m met 2.3 each, none met none, the first at about 150 m. None hangs before 100 m.
  - Found on the way and fixed: with the Phantom right behind you, the shot hit it before it reached the cord.
  - In HUNT and VERSUS too, by the same rules: there the droid can drop one on you. Hang back when the cord burns white, or dash under it.
  - To try one at once: F10 in a run, SPAWN: LOAD.
  - Pictures: `phantom_chase_iterations/53-falling-loads`. The friends' installer (#105) has had them since its second build of 2 Jan.
  - HUNT is as hard as it was: over 16 hunts a good hunter catches it in 48 s as before, and the droid lands a crate on a slow one about once in two minutes.
  - Tests: 3,171 passed, 1 failed, the slow measurement of #25.
  - Check: do you want to drop them? Is the white cord enough warning to time it, and do they come too often or too rarely?

- [x] **#116 The menu's vision of the claws fades before they close on the droid**: done, "nailed it", and it lands with the music (you, 2 Jan)
  - Said: when the Phantom has its claws over the droid, the scene fades away before the droid is hidden. Keep it until the droid is completely in shadow, captured by the Phantom's hands.
  - Found: you are right, and it was more than the fade. The fade began 0.9 s before the hands had closed, and even closed they stopped over the droid's head and never touched it.
  - Done: the hands hang there, then come down and across the droid, quicker and quicker, and the Phantom's shadow shuts round it until nothing of it is left. Its eyes stay clear over the top.
  - It shuts on the beat the music's heartbeat stops on, which used to play to an empty city. It holds for about half a second, then goes, the eyes last.
  - Pictures: `phantom_chase_iterations/52-menu-capture`.
  - Said, 2 Jan, having watched it: not nearly as thrilling as you pictured. A bounce, or a sudden capture, from the claws being away to the droid being inside.
  - Done: a pounce. The hands hang there, draw back and spread while the Phantom leans away and its eyes narrow, hold a moment, then snap shut in 0.12 s with a blur behind them. They go
    too far, bounce and settle; the Phantom lunges down with them, its eyes wide as it strikes. A second later, one more squeeze. The droid ducks, and is gone.
  - Done, the music: a breath drawn in over the three beats before, and a heavy blow with a clang of steel on the snap. The tune you liked is otherwise as it was, at the same loudness; the one without
    the blow is kept (`phantom_chase_iterations/42-menu-music/4-deeper.ogg`).
  - Tried and taken out: sparks off the claws. They looked cheap.
  - Said, 2 Jan: nailed the menu animation; it also aligns perfectly with the music, the cherry on top.

- [ ] **#115 Bug: the controller went dead again (#112 came back)**: a likely cause fixed, yours to play, said 2 Jan
  - Said: the controller glitch just happened again.
  - Found, from the record of that run: for the last 6 seconds before the pause no press and no stick reached the game, while every frame was on time. The droid was not caught on anything:
    it stood at a wall, and nothing told it to jump. Windows never said the pad had gone.
  - Found, the likely cause: the part that reads controllers (SDL) listened to Xbox-style pads by a route on which Windows can stop sending presses with the pad still connected. It is a known
    fault, and SDL's makers have since turned that route off. It fits everything seen, but it was not caught in the act. A short loss of the pad's wireless link would look the same, and the pad worked again in that same run after the pause, which a lost link explains at least as well.
  - Done: the game reads the pad by the other route, which asks Windows for its state every frame. The two empty entries the pad shows there are ignored, so VERSUS does not count them as players.
  - Done: the record now also holds what Windows itself saw, and whether the pause came from the pad or the keyboard. If it happens again, it says which of the two it was.
  - Checked with your pad on this laptop: a button held on it was seen by the game and by Windows alike.
  - Not in the friends' installer of 2 Jan, which still has the old route (#105).
  - Check: play with the controller. If it goes dead, pause (on the keyboard if START is dead too) and tell me.

- [x] **#114 The deck and the hauler are pointless**: closed: the rails went out too, see #117, said 2 Jan
  - Said: having played more: you are already moving forward, so what is the point of two things that take you forward? The hauler makes a little sense, not much; the deck none. Neither is fun or
    interactive, and you barely land on one and last under half a second. The review of the rail (#113) is to come.
  - Done: both are out of the game. Grind rails take their place from 300 m on, not 2,500 m.
  - Kept as it was around them: laser gates, rooftops, launch pads, walls, spikes and coins come as often as before; rails were crowding out the gates and the rooftops, and that is put right.
  - Found on the way and fixed: a wall on a high ledge could stand up into a rail you were riding (about 1 rail in 100), and a rooftop run could be laid under one, with its coins on the line.
  - Also fixed: when the droid stood at a wall, the Phantom pressed against the same wall shivered by a pixel (131 turns in 40 s in one test run, none now).
  - Tests: 3,163 passed, 2 failed, both slow measurements: #25, and what holding back earns on rooftops, where the two streets it uses fall just short. Over twelve streets holding back pays as it did.

- [x] **#113 Something to interact with once the run is fast**: closed: the rails went out too, see #117, said 2 Jan
  - Said: the decks and haulers are a good addition, but they only work while the game is slower, up to about 3,000 to 3,500 m. After that they barely get time to be interactive: where it gets
    fast it needs a different object, one that goes with the pace.
  - Done: **grind rails**, a glowing power line over the street in the district's colour, orange at the end of each span. Jump onto its low end and you lock to it, 1.3 times as fast as on foot.
    It comes in three spans: jump at the orange end to cross the gap to the next. The last end throws you high and far along. Miss a gap and you are only back on the street. The Phantom can
    follow you up. In HUNT and VERSUS too.
  - Its lengths are times, not distances, so a ride lasts as long however fast the street is.
  - Said, 2 Jan, 4 am: what are the orange rails? They never spawned, in two games after they were added.
  - Found: nothing was broken: they started too far in. They began at 2,500 m, few at first, and were only common from 3,500 m. Of your runs with them in the game, one got to about 3,160 m and the
    others recorded ended before 1,100 m.
  - Done: they start at 300 m now. Over 40 streets laid by the game, the first stood at about 370 m (657 m at the latest), and there were at least 3 in the first 1,050 m, 5 on average.
  - Pictures: `phantom_chase_iterations/51-grind-rail`. The friends' installer (#105) does not have them.

- [x] **#112 Bug: stuck again, the controls not registering, then random jumps**: the random jumps are gone; the dead controls came back once, now #115, said 2 Jan
  - Said: it happened again: got stuck and the controls were not registering, either the game or the controller; then it started doing random jumps. Find out the problem.
  - Found, the random jumps: the game. Left on the stick holds back and up on it jumps, so the stick pushed left and leaning up (35 degrees or more) was a jump too: the droid jumped at every
    landing, 17 times in 10 seconds, with A never pressed.
  - Found, controls not registering: the game looked at what was held once a frame, so in a hitch a whole press fell between two looks and was lost (a 200 ms frame lost two taps of three).
    Tests running on the laptop beside the game did cause such frames, but few: this alone does not explain controls that stay dead.
  - Found, the controller: read directly, it is healthy (sticks rest at zero, seen once, one way in). Windows shows no drop of its link while you played. A short loss between the pad
    and its receiver would not show there, so that is not ruled out.
  - Looked for and not found: the droid held by something on the street. About 100 one-minute runs in the new build, decks and haulers included, and it never stuck while presses arrived.
  - Done: the stick jumps only when pushed more up than sideways; a press always counts, however long the frame; a pad that drops out pauses the run (a round in HUNT and VERSUS too); in VERSUS
    a pad that comes back is its player's again, where it left them with no controls for the rest of the match.
  - Done: pausing a run writes its last 30 seconds (what was held, how long each frame took, where the droid was) to `phantom_chase_input.log` beside the save. It stays on the computer.
  - Check: play with the controller. If it ever sticks again, **press START to pause**, then tell me: the log will say whether the presses reached the game.

- [x] **#111 The chase looks empty and flat: mid-level platforms, and one new object that is not a hazard**: DONE, "a good addition", early in a run; the fast part is #113, said 2 Jan
  - Said: there are obstacles on the ground and platforms high up, but most of the time the run looks plain. Add platforms at the middle level. Confirm it with screenshots from many points in a run.
  - Said: also some new object, not a hazard (there are enough of those): an obstacle, or a platform or object to climb or interact with. Research, analyse, and bring the options.
  - Found: you are right. Over three two-minute runs, 43% of the time there is no platform at all at low or middle height, for up to 13 s at a stretch, and 54% of the time at most one
    object stands on the street. The band between the ledges and the skyline (about 150 to 260 px up) holds 2% of all platforms. SKYWAY is barest, THE STACKS fullest.
    Pictures: `phantom_chase_iterations/49-empty-middle`.
  - Options, in my order: **A** mid-level decks with a ramp up, filling the empty band (the base for the rest); **B** traffic: cargo haulers flying along the street that you land on and
    ride; **C** a power line to grind along from a low ledge up to the skyline; **D** awnings that bounce you up a level; **E** crates you can push or stack.
  - My pick: A and B together, then C.
  - Said: text alone cannot be judged; show it, or put it in the game. So A and B are being built into the game to play.
  - Done, A: **decks** half way up, on a lattice, with a ramp: one jump onto its lip and running carries you up, with coins along the top. From a deck the skyline is a jump away. You can jump
    up through one from the street, so none can bump your head or hold you. The Phantom takes the ramp after you.
  - Done, B: **cargo haulers** hanging over the street. Land on one and it lifts off and flies on a little slower than you run, so you run along it, take the coins on its way, and come off its front.
  - Both are a choice: the street under them is played as before. They stand only where nothing would have been overhead, in the chase, HUNT and VERSUS.
  - Measured over 45 whole runs, before and after: the screen has nothing at low or middle height 31% of the time before, 14% now; hits a minute 6.3 before, 6.1 now; coins up by about an eighth (110 a minute against 97),
    HUNT lasts as long as it did.
  - Pictures, one scene each at full size: `phantom_chase_iterations/50-decks-and-haulers`.
  - Not built, for after you have played these: **C** the power line to grind, **D** bouncing awnings, **E** crates to push.
  - Check: does the run still look empty? Are decks worth going up to, and is riding a hauler fun? How often each comes is one number each.

- [x] **#110 Bug: the droid gets stuck and cannot move**: DONE, "the controller problem is gone now", said 2 Jan
  - Said: got stuck at 390 m in NEON ROW, on the street against the end of a low ledge with a crate on it; could not move.
  - Found: after a Jet Boots hover, the jump you land holding is ignored until it is let go, so you do not bounce. On a controller the left stick tipped up is a jump too. Hover, land with
    the stick tipped up, and the game waited for a release that never came: A did nothing, the dash still worked, and a low ledge in front held the droid for good.
  - Done: that wait now ends by itself after 0.3 s on the ground, and pressing A or a key counts as a jump even while the stick is up, in every mode. Reproduced in the whole game, and gone.
  - Said: it was the controller. That is the cause found, and there is no second one.
  - Check: play on with the controller; it should not happen again.

- [x] **#109 The droid is too small**: DONE, "the droid feels proper now", said 2 Jan
  - Said: after quite a few runs the droid is quite small, its effects are barely visible, and beside the rest of the street it should be a little bigger. Asked for my view.
  - My view: yes. It stands 50 px on a 720 px screen. Draw it 1.35 times as large, with its trails, dash, shield, flames and flashes, and the Phantom 1.2 times so that it still looms.
    Only what is drawn grows: what can hit you, the jumps and the speeds stay, so nothing gets harder and old records stand. At 1.5 it starts to look like a toy on the ledges.
  - Pictures (a mock-up, softer than the real thing will be): `phantom_chase_iterations/48-droid-size`.
  - Said: too many frames in one picture, blurry when zoomed. One scene a picture, or just make the change in the game. So it is being built into the game.
  - Done: in the game, in every mode: the droid 1.35 times as large and the Phantom 1.2, drawn sharp at that size with everything on them (trails, dash, shield, flames, muzzle flash,
    wind-up ring, stun cage, all the looks). What is written over their heads moved up with them. What can hit you, the jumps and the speeds are exactly as they were. Menus and shop are unchanged.
  - Pictures, one scene each at full size: `phantom_chase_iterations/48-droid-size`.
  - Check: play a few runs. Is the droid large enough, and are its effects easy to see now? Both sizes are one number each, so "a bit more" is a minute's work.

- [ ] **#108 The bomber's searchlight: out of step with the bombs, and it swings about**: DONE, yours to play, said 2 Jan
  - Said: the searchlight is messed up with the bomb drops, its behaviour is messy, and it goes abruptly back and forth as you move.
  - Found: you were right on all three. The light came on before the bomb and guessed where you would be from your speed at that instant, so a dash threw it ahead and back (up to
    156 px in one frame), and the bomb then fell up to 155 px from it. A bomb let go in the middle of a dash was aimed off the screen. In HUNT it was worse: a bomb waiting for the
    droid's rest to end kept the light burning, and chasing the droid, all through the rest.
  - Done: the light comes on as the bomb is let go, stands on the exact spot that bomb will hit, and stays there until it lands. Light, ring, bomb and blast are one place. Bombs are
    aimed at your running pace and no longer at a dash. Before the drop the sign is the bomber's belly opening red, as it was before the light.
  - Measured over three whole chases: the light moves 0 px on the road, and as many bombs land on a runner who ignores them as before, so it is no easier and no harder.
  - Film: `phantom_chase_iterations/46-searchlight`.
  - Check: does it read now, and do you still notice the bomber in time without the early light?

- [ ] **#107 Trails as skins, bought with coins**: DONE, yours to play, asked 1 Jan
  - Asked (your cousin's idea): dash trails, ordinary trails and wind-ups as skins to collect, bought with the coins earned in the game.
  - Done: three new tabs in the LOCKER, eleven skins. What you have now is the first of each, free, and is unchanged.
    - **TRAIL**, as you run: Footlights (the street lights up where you ran), Loose Wire (sparks that fall), Bad Signal (the picture of you, a moment late), Light Line (a ribbon).
    - **DASH**: Slipstream, Hard Light (your outline left standing in the air), Burnout (fire down the road), Lightning.
    - **WIND-UP**: what closes on the Phantom before it strikes, in place of the ring, and yours when you play it in HUNT: Lock-On, Jaws, Talons.
  - My reading of "wind-ups": the Phantom's. The droid has none, and giving it one would make its dash late.
  - Rules I kept: a trail is behind you, short, and gone in about a third of a second. A wind-up closes at the ring's size and pace, so the warning is the same.
  - Prices: 2,500, 4,500 and 6,000 coins, worked out as 1.5, 2.5 and 3.5 of your usual runs. In VERSUS a trail takes the seat's colour.
  - Check: play with a few on. Are they too faint or too loud at speed? Are the prices right? Pictures are in `phantom_chase_iterations/45-trails-dashes-and-wind-ups`.

- [ ] **#106 A personality for each new look: its own animations, more detail, something special when it acts**: DONE, yours to look at, asked 1 Jan
  - Asked: the Hauler heavy, with a heavy jump and a thump as it lands; the Scout jittery, its eye darting around; the Reaper gliding slowly. More detail, in the faces and on the
    bodies above all. Something special when they act. The personalities and animations should be well thought out, not random.
  - The rule I work to: one idea for each, and every movement comes from it. If a movement does not say the idea, it is not in.
    - **Hauler**: it weighs too much to be doing this. Everything starts late and stops late. Slow deep bob; it gathers itself and heaves into a jump; its arms float up as it
      drops; it lands like a dropped crate, and its shoulders arrive after it does. It dashes shoulder first.
    - **Scout**: it sees everything, and all of it is frightening. Its eye leads and its body follows. The eye is never random: it darts to what matters, the Phantom when that is
      close, the ground it will land on, the road ahead. The nearer the Phantom, the more it shakes.
    - **Twin**: two eyes that do not agree until it matters. At ease each looks its own way and it rocks from side to side; in danger, in a dash or in the air both snap to one place.
    - **Reaper**: it is in no hurry, because it does not need to be. No bob at all: it glides, upright, its hem trailing in one long slow wave. To strike, it rises.
    - **Horned**: a bull. It gallops, head low, breath at each stride. To strike, its horns go down.
    - **Watcher**: it does not chase you, it watches you. It drifts like something under water, and its eye follows the runner, up and down. To strike, the pupil shrinks to a point.
  - Looks only: how it plays, its size to hit and every timing stay the same for all of them.
  - Done: `phantom_chase/manner.py` holds the six, in the chase, HUNT, VERSUS and the LOCKER's preview. Detail added: eyelids, an iris and a glint in the eyes; vents, lamps
    and rivets on the droids; seams, ribs and hide on the Phantoms. The original droid and Phantom are pixel for pixel what they were.
  - Check: wear each one for a run. Films are in `phantom_chase_iterations/44-a-manner-for-each`. Say which ideas land and which do not.

- [ ] **#105 An installer to send to a few friends**: you are checking it first, asked 1 Jan
  - Said, 2 Jan: build the installer once the colours (#118) are settled.
  - Said, 2 Jan: the second build of the day was not asked for. An installer is built only when you ask, after all the day's changes are done.
  - Rebuilt 2 Jan from `788f27a`, with the colours settled: #113 to #124 in it, falling crates and the used-up potion included. Same place and name; the earlier one of 2 Jan is in `dist/old`.
    The release run: 3,209 passed, 3 failed: #25, the Store screenshot moments (#17), and a three-run measurement of the runner bots. That one is the luck of three runs: over 24 runs each
    the hard bot lasts 185 s and the normal one 133 s. The packaged game ran 25 s with no crash, without a window. The setup program itself was not run.
  - Asked: a build of the game they can install and try. With #103 and #104 in it.
  - Rebuilt 2 Jan from `f46ca3e`, after the day's fixes, as asked: with #106 to #112 in it. Same place and name; the 1 Jan one is in `dist/old`. The release run: 3,187 passed, 3 failed: #25, the Store
    screenshot moments (#17), and a six-hunt measurement that is luck of the seeds (over 24 hunts it holds, and is as it was before #111). The packaged game ran 25 s with no crash, without a window.
  - Done: `dist/PhantomChase-1.9.0-setup.exe` (43 MB, 1 Jan), built from `3c795ed`. The November one is in `dist/old`.
    - The full release run before it: 3,111 passed, 4 failed. None stops a build for friends: the sharpness bar of the new music (a guess of mine, now set between the blurred
      one and the liked one); a check for a version note you took out of the README (removed); #25; and the Store screenshot moments (#17).
    - The packaged game ran for 25 s on a throwaway save with no crash, and every part of it is inside. The setup program itself was not run on this laptop, so as not to touch
      the copy of the game installed here, if there is one.
  - To tell them: Windows warns that it does not know the app, because it is not signed. Playing together over the internet does not work yet (#61): same laptop or same network only.

- [ ] **#104 New looks made from the droid and the Phantom themselves**: kept for now; you are checking how they move, asked 1 Jan
  - Asked: try them; you will check whether both of them work.
  - Done: three of each, in the LOCKER (RUNNER and PHANTOM), free. They come out of the same drawing as the originals, in other proportions: the same outline, shading and glow.
    - Droids: **Scout** (slight, one great round eye), **Hauler** (huge shoulders, a slit to see by, hazard paint), **Twin** (two eyes, two aerials).
    - Phantoms: **Reaper** (tall, a long pointed hood, bone edge), **Horned** (broad, bull's horns, orange), **Watcher** (round as a bell, one eye, green).
    - Rage, a stun, a flight and stealth look on them as they do on the Phantom. In VERSUS a droid wears its seat's colour. The originals are the default, and are unchanged.
  - Said, 1 Jan: quite nice next to the ones before, and decent, but not yet what you would want in an update. Kept for now. You will check the animations and come back.
  - To do before the update: take them further, from what you say about how they move.

- [x] **#103 The menu's music, deeper**: done, "sounds good" (you, 1 Jan): the deeper one stays
  - Asked: try it once with a lower pitch.
  - Done: the whole tune is an octave lower, the heart and the clock lower with it. The one you liked is kept: `phantom_chase_iterations/42-menu-music/3-one-beat-and-a-tune.ogg`.
  - Check: this one, or back to that one?

- [ ] **#101 Main menu: visions of the droid and the Phantom in place of the slow chase**: in the game, to be looked at, 1 Jan
  - Asked: fleeting or pulsating images of the droid and the Phantom, one after the other, where the slow chase is now. The rest of the background stays. Think on it and say
    what I feel about it.
  - My view: good, and worth trying, if it is slow and still tells the chase. The chase now is small, low in the corner, and the same loop every time. Large faces would say
    who the game is about, and fit its mood of being hunted.
    - Slow, not flashing: each one comes out of the haze, holds and goes, about 4 s. A quick pulse behind the menu's words is tiring, and can harm people sensitive to flashes.
    - To the right, over the city, never behind the words.
    - In an order that tells a story: the Phantom's eyes in the dark; the droid looking back; the Phantom nearer; both, for a moment; dark.
    - The droid and the Phantom need drawing afresh for that size: as they are, they are made for 50 px.
  - Said, 1 Jan: yes to the test film.
  - Done: a 23 s film of the real menu with the visions in it, and the droid and the Phantom drawn large in their own designs:
    `phantom_chase_iterations/41-menu-visions`. The order: eyes in the dark, the droid looks back, the Phantom closer, both with the searchlight on the droid, dark.
  - The game's menu is not touched. If it goes in, the intro's last shot has to change too, because it ends on the slow chase.
  - Said, 1 Jan: good enough, add it.
  - Done: it is the main menu now. It begins from the eyes each time you come back to the menu, the pages opened from it have the city alone behind them, and the intro ends on the
    empty city. It draws more evenly than the chase did (its slow frames are about half as long).
  - Said, 1 Jan: the last shot, both together, makes them look like buddies, not menacing or thrilling.
  - Done: the last shot is made again. The droid stands small and alone on the street; two eyes open over it, far too large; the Phantom rises behind, all shadow but its edge;
    claws close in from both sides; and the eyes are the last thing to go.
  - Check: start the game and watch it round once, from the intro.

- [ ] **#100 One new figure, redrawn in the game's own style**: NOT LIKED, hidden, 1 Jan; what to do next needs you (the next step of #92)
  - Asked: start working on the redraw.
  - Done: the hooded runner drawn from nothing the way the droid is: flat shapes, the same dark outline, a lit top and a shaded underside, one bright light for its eye.
    Kept from the Shadow Runner: the hood, the mask, the long scarf, the coat, the belt and strap, and a person's proportions. Five poses, three colours, and a picture of
    it in the real street at its real size beside the droid: `phantom_chase_iterations/40-redraw-in-the-games-style`.
  - My pick: the teal one, because it wears the droid's own colours.
  - Not done: it is a picture. Nothing is animated or in the game until you say yes. Then its full animation, and the Phantom redrawn the same way.
  - Said, 1 Jan: it does not look made for the game at all. Still, animate it and add it, so you can check it out.
  - Done, 1 Jan: LOCKER > RUNNER has the **Street Runner** under the Droid, in three colours, free. 130 frames: the run, jump and fall, somersault, dash, landing, a hit, the
    hover, standing, and its arm out to shoot. The Droid is what everyone starts as, and the menu keeps it. The figures cut from your sheets stay hidden.
  - Said, 1 Jan, having played it: it does not match the theme of the game and does not seem to fit in it. So it is hidden with the others.

- [ ] **#99 In VERSUS the Phantom plays differently from HUNT**: DONE, yours to play, asked 1 Jan
  - Asked: why is the Phantom's gameplay in VERSUS different from the HUNT's? The rest of VERSUS is good.
  - Why: VERSUS has its own Phantom from 11 Nov (sprint tank, pounce, an Eye it aims, walls, strikes and blinks bought with Dread). HUNT was rebuilt on 28 Dec on the
    chase's own moves (dash, shoot, STEALTH, RAGE, PHASE SHIFT, AMBUSH, SPLIT), and VERSUS was never moved over.
  - My view: it should be one Phantom everywhere. What you learn in HUNT should be what you play against a friend. So: HUNT's moves, buttons and HUD in VERSUS, and the Eye,
    walls, strikes and Dread go. VERSUS keeps its own round: a clock, up to three runners, and points.
  - Done, 2 Jan: VERSUS has HUNT's Phantom, run by the same code: dash, shoot, STEALTH, RAGE, PHASE SHIFT, AMBUSH and SPLIT, on HUNT's buttons, with its card and its marks on
    the street. The sprint tank, pounce, Eye, walls, strikes, blinks and Dread are gone. What a droid does to you (a trap, a shot, a perfect dash) is what it does in HUNT.
  - New rule, mine: every runner starts a round with pips, and a catch costs one; out on the last. 8 for one runner, 6 each for two, 5 for three, 4 for four, 11 each in 2 v 2.
    HUNT's Phantom catches far more often than the old one: with one catch and out, 2 v 2 was over for a runner in about 4 seconds.
  - Measured with bots on both sides: the Phantom gets everyone in 8 rounds of 10 against one runner, 10 of 16 against two, 12 of 18 against three, 13 of 16 against four.
    It is held at the edge of the screen for 4 to 19% of a round; it was 25 to 77%. Two machines playing online agree frame for frame.
  - Pictures: `phantom_chase_iterations/47-versus-phantom`.
  - Check: play a round each way. Is the Phantom's side as good as HUNT's now? Are the pips too many or too few with people, who are not bots?

- [ ] **#98 The new characters back in the game as options, with the original droid and Phantom kept**: done, to be looked at, asked 1 Jan
  - Asked: add all the characters back, but as character and skin options, keeping the default droid and Phantom.
  - Done: LOCKER > RUNNER has the Droid, then the Shadow Runner and the Hooded Runner in six colours each. LOCKER > PHANTOM has the Phantom, then the Shadow Phantom,
    Wraith, Corrupted and Overclocked. All free. Everyone starts as the original droid, hunted by the original Phantom. What you wear is seen in the chase, HUNT,
    VERSUS and both tutorials. The menu, the intro and the shop keep the originals whatever is worn: compared frame by frame, they are as they were.
  - My reading of "all the characters": the ones from your sheets. The nine older ones you had scrapped for good are not back.
  - The look itself is not changed: making them blend in with the game is still to do, when you are back to it (#92).
  - Check: wear a few, then go back to the Droid and the Phantom.
  - Said, 1 Jan, evening: the same criticism of the characters as before: cheap, like AI slop, out of place, and not blending in with the rest of the game.
    So having them as options is not enough; the look itself has to change. To do, when character work starts again: one figure first, drawn in the game's own
    style (flat shapes, clean edges, the droid's outline and colours), shown as a picture in the real street beside the droid. Nothing is built until you like it.
  - Said, 1 Jan, later: hide the characters, and start the redraw (#100).
  - Done: hidden. The LOCKER has the blaster skins only, and every run is the droid and the Phantom. Nothing is deleted: one line (`OFFERED` in `looks.py`) brings them back.

- [ ] **#97 The original droid and Phantom, and the main menu, back as they were**: done, said 1 Jan
  - Said: the new characters look cheap, like AI slop, and out of place, like a copy and paste from somewhere: they do not blend in with the rest of the game. And being
    asked to add characters did not mean taking the original droid and Phantom out, or changing the main menu. Stop the character work for now; back to it tomorrow.
  - Done: the whole change (0336edd) is undone. The droid, the Phantom, the menu, the intro and the LOCKER are what they were before it. The new characters stay in the
    project's history, and their pictures and films in `phantom_chase_iterations/38-shadow-runner-in-the-game`.
  - For when we are back to it: a new character is added beside the originals, never in place of them, and does not touch the menu. It has to look made for this game.
  - Check: start the game. Is everything back as you knew it?

- [ ] **#92 New character designs, for the droid and for the Phantom**: ON HOLD on your word, out of the game again (#97), asked 1 Jan
  - Asked: the next big piece of work, at the same level as the cities. A few designs of the droid, and some of the Phantom, as pictures to look at first.
    Free to use references from the internet and any tools.
  - Done: three droids and three Phantoms, modelled in 3D and drawn in flat steps with a dark outline. Each has a card with a run, its other poses, and itself in
    the real game at its real size. They are in `phantom_chase_iterations/35-new-characters`, with their source; `0-all-six.png` has them side by side.
    - Droids: **the Fugitive** (white, lean, cyan visor, long orange scarf), **the Runaway** (today's droid grown up, in a torn yellow coat), **the Scout** (all legs
      and one great pink eye).
    - Phantoms: **the Wraith** (empty hood, long hands, a cloak coming apart), **the Mask** (cracked white face, cable mane, blades for arms), **the Hound** (four legs, low
      and heavy).
    - The Phantoms have a thin red edge, because without it they were lost against the dark towers at their real size.
  - My pick: the Fugitive and the Mask. The Hound is the weakest: it is the furthest from today's Phantom, and least readable small.
  - They are poses, not animations. A picked one still has to be animated and watched in a real run before it goes in.
  - Said, 1 Jan: none of them liked. Two sheets of ideas you made earlier given as inspiration; you really like the **Shadow Runner**: a hooded, masked runner in
    dark clothes with a glowing scarf, straps, belt and arm guards. The key is that it suits the theme, in look and in feel. A recommendation, not to be
    followed to the word: better decisions are mine to make. (The sheets are in `phantom_chase_iterations/37-shadow-runner/references`.)
  - Said, 1 Jan, later: a third sheet, for the pair. The runner has spiky hair and a glowing scarf; the Phantom is a hooded, faceless figure, larger, whose cloak
    streams back like fire.
  - Done: the pair, made anew from those sheets: **the runner**, masked, with spiky hair, one bright scarf, straps, belt and guards; and **the Phantom**, hooded, with nothing
    under the hood but two eyes, claws, and a red cloak that burns away behind it. Pictures, and two films of them in a real run of the game, are in
    `phantom_chase_iterations/37-shadow-runner`. Both have a 12-frame run, and jump, fall, dash, lunge and stand.
  - My calls, away from the sheets: drawn like the city, not in pixels (at their real size the pixels lose the face and the claws); a cyan scarf, because a violet
    one sinks into the violet city; a red Phantom, so that the two are never mistaken. Both of the sheets' colours are shown beside mine.
  - Said, 1 Jan: keep both Shadow Runner designs (the hooded one and the one with spiky hair) as they are on the sheets, and the chaser too. So: violet, and as close
    to the sheets as can be made, not my changes to them. Colours are #95, animation #96.
  - Done, 1 Jan: all three are in the game, cut from the sheets' own art and not drawn again. My 3D versions are dropped. They are everywhere a figure is drawn:
    the chase, HUNT, VERSUS, both tutorials, the menu, the intro, the shop, the move list and the PLAY cards. LOCKER > RUNNER chooses between the Shadow Runner
    (spiky hair) and the Hooded Runner. The Shadow Runner is what a save starts with: my pick, because its face and scarf read best at speed.
    Nothing about play changed: the size to hit, the speeds and the jumps are the same.
  - Pictures and three films: `phantom_chase_iterations/38-shadow-runner-in-the-game`.
  - Check: play a run and a HUNT. Are they the figures you sent? Can you tell the two apart at speed, both being violet?
  - Left for the release: the game's icon still shows the old droid.

- [ ] **#95 The colour options on the sheets, for the runner and for the Phantom**: ON HOLD with #92, out of the game again (#97), asked 1 Jan
  - Asked: add those too. The runner's: Default, White Ops, Urban, Forest, Neo, Rebel. The Phantom's: Default, Wraith, Corrupted, Overclocked.
  - Done: all ten, in the LOCKER (COLOUR, and PHANTOM), each shown running before you wear it. Both runners have all six. They are kept in the save, and are worn in
    every mode; the Phantom's is what hunts you, and you in HUNT. Its states (rage blue, stunned grey, afraid pale, stealth a ghost) look the same in every colour,
    so a colour never hides what it is doing. In VERSUS each player's scarf keeps their seat's colour.
  - My call: they are free. They could cost coins, or be earned by the feats, as the old characters were.
  - Check: try each one. Should any be earned or bought?

- [ ] **#96 The new characters' animation needs to be improved**: ON HOLD with #92, out of the game again (#97), asked 1 Jan
  - Said, having seen the two films of the second round.
  - Done: 16 frames to a stride, where there were 12, and every foot stays put on the street while it carries the weight. The scarf and the cloak are cloth, with a wave
    running down them. New for the runner: a somersault for a double jump, an arm out to fire (behind it or ahead), knocked back by a hit, a landing that runs on, the
    hover, and standing still. New for the Phantom: a crouch for its wind-up, a flat-out sprint as it bursts, staggering, getting up, rising from the street, landing.
    130 frames to a runner, 78 to the Phantom.
  - Check: the run, the double jump and the dash, in your hands.

- [ ] **#91 The Cyber Gun and the Heli Bomber go unnoticed at the edges of the screen**: a searchlight built, to be played, said 1 Jan
  - Said: this has been so from the start. Every other hazard is in another part of the screen, so during a run you never look at them. Not sure they should be
    brought more to the attention, because that might spoil the gameplay.
  - My opinion: leave the two where they are, and do not make them louder. You are right to look at the street, and what you must react to is already there: the
    gun's line and closing mark are on the droid, and the bomb's ring is on the road. What is missing is the link between that ring and the helicopter.
  - What I would try: a searchlight. For the 0.7 s its bay is open, a soft red beam from the helicopter lights the stretch of road it is about to bomb, and the
    ring takes over from it. The helicopter is then noticed from the road up, and you get a little more warning. The gun needs nothing.
  - A mock-up is in `phantom_chase_iterations/36-heli-bomber/idea-searchlight-mock-up.png`.
  - Said, 1 Jan: build it.
  - Changed 2 Jan (#108): the light now comes on with the bomb and stands where it will land. What follows is how it first was.
  - Done (this commit): as its bay opens, 0.7 s before a bomb, a soft red beam lights the stretch of road it is about to hit, as wide as the blast. It follows
    you if you dash or slow down. When the bomb drops the beam goes out and the bomb's own ring carries on. In RUN, HUNT and VERSUS. When and where bombs
    fall has not changed.
  - Check: do you notice the helicopter now, without it getting in the way?

- [ ] **#89 The Phantom's tutorial needs a complete rework**: played 1 Jan, "rest is fine"; its pacing fixed 1 Jan, to be played
  - Asked: LEARN THE PHANTOM was "really bad from before": a mess, not understandable, very confusing. A complete rework, in the same way as #90.
  - Done: the old one is gone (it taught VERSUS's Phantom, not the hunt's). The new one is a hunt with eleven parts: the wall to jump, DASH, SHOOT, jumping
    its shot, STEALTH, RAGE, PHASE SHIFT, AMBUSH, SPLIT, getting away from its Reversal, and a last hunt of three pips. Each move comes where it is the
    answer: the street stops, black bars close in, the camera moves in, the button is shown large with the move's name, and a ghost of you does it over and
    over until you press. Nothing hurries you, and a move that does not come off is set up again. The pause menu can skip one. It pays nothing and keeps no best.
    A scripted player that presses only what is shown, once, gets through every move the first time.
  - Also: it is on PLAY > HUNT only. The bar for it on FRIENDS is gone, because VERSUS's Phantom has other moves; VERSUS has no lesson until it is redone after HUNT.
  - Also fixed: on a 1080p screen, going under the street in a PHASE SHIFT left the right and bottom third of the picture stuck for a few frames.
  - Said, having played it, 1 Jan: a bit of a fast pacing issue, at random; the rest is fine.
  - Found: between moves the droid was carried along at your speed, so the street went by at anything from 4 pixels a frame to 21, fastest after RAGE,
    which ran on into the next move. Done: the droid keeps its own pace and you are brought to your place behind it. About 5 a frame, all the way. A test holds it.
  - Also: as in #90, no button does anything on the way to a stop, and a stop takes no answer for its first 0.75 s.
  - Check: does it still speed up anywhere? If so, at which move?

- [ ] **#90 The droid's tutorial: cinematic, and mostly without words**: played 1 Jan, "quite good"; one fix made, to be played
  - Asked: it does not need much of a rework. A normal run; when an ability or an obstacle is to be shown, the screen pauses, the picture narrows from the top
    and bottom like a film, and it shows the control and what it does. Not much text, mostly visual, only what is needed. Then time to do it.
    Suggestions are welcome.
  - Done: it is one run now, from the first wall to THE CHASE, with no title cards or breaks between lessons. Where a move is the answer the street stops,
    black bars close in, the camera moves in, one button and a few words come up, and a ghost of the droid does the move until you press. A button that is
    held keeps the bars until it has done its work, with a line filling under it. Fifteen stops. After each, the same thing comes again for you to do alone.
  - Gone: the section names and numbers, the dots counting what is left, the lines said ahead of each move, the reasons under them, SECTION CLEAR,
    CHECKPOINT and the labels on the gauges. Each gauge now joins the screen with its own lesson. It runs at 80% of a run's speed at first, not 60%.
  - Also fixed: a quick tap was too small a hop for the wall it stopped for; a jump key still held as the street stopped lost the second jump; stood
    against a wall, nothing said how to get over; the bomber came while the gun was still shooting; hit by the second shot, nothing was shown again.
  - Same course and the same moves, THE CHASE, its medals and its coins are as they were.
  - Said, having played it, 1 Jan: quite good. The game must not take any controls before a new move's or obstacle's tip, so that pressing
    buttons at random before it does not skip it.
  - Done: on the way to a new move or obstacle no button does anything, and a move does nothing before its own tip. A stop takes no answer for its first
    0.75 s, and a button already held down has to be let go and pressed again. THE CHASE is not a lesson, so nothing is held back there.
    A scripted player hitting every button at random met every tip, in every lesson.
  - Also fixed: being in the air just as a lesson ended could close the game with an error.
  - Check: press anything you like before a tip. Does one still get skipped?

- [ ] **#87 HUNT: a better way than marks over the Phantom to show what is ready**: the next one built, to be played, said 31 Dec
  - Asked: one small mark over the Phantom is a nice idea, but stacked up they look bad, like part of its body following it about. Something along those
    lines but better, maybe a HUD design. "Let's experiment."
  - Done (this commit): the stack of marks is gone. There are three ways instead, and HUNT's pause menu has a row that changes between them
    (ABILITIES), with the hunt behind the menu changing at once. It keeps the one you leave it on.
    - **ONE MARK** (what you start with): one mark over the Phantom, never two. It is the move to use right now, with its button. The red line
      round you still means DASH is ready. It goes under the Phantom when you are high up, so it is not over the distance.
    - **DIAL**: all seven as round pictures in the dark of the road, just under the chase, with no words. Ready is in colour, one coming back has a ring
      filling, and the move to use right now is larger. The row at the top left goes, so there is one place to look.
    - **SIGHT**: a ring round the droid, a piece of it for each move, lit when ready, and the one mark beside it.
    - In all three, the ability you are in runs down in a ring, and one pressed too soon shows the seconds it needs.
    - The move to use now changed too quickly to read: about a third lasted under a third of a second. It now holds for half a second while it is ready.
  - Said, having played it: the ability popping up over the Phantom when it is ready "is quite good. That helped me quite a bit", but it is fleeting. When it
    gets fast, or several abilities have charged, it goes before it is read, and each has its own button: either remember them all and look at the HUD
    for the charge, or look at the HUD for both. "Nonetheless, quite an improvement." No new ideas yet; suggest something.
  - My suggestion, built (this commit): **your buttons, drawn as they lie under your hands.** In the dark of the road just under the chase:
    - On a pad: LT and LB on the left, X Y B in their diamond, RT and RB on the right. On the keyboard: Q E R F over SHIFT C V. It follows whichever you
      touch, and any button you have changed.
    - Each button has its ability's picture on it, fills as it comes back, and is in full colour when ready. So what is charged and what to press are
      one look at one place, and the place itself tells you which finger.
    - **The mark over the Phantom stays**, and longer: over a second before a better one takes its place, and 2.5 s when there is nothing better. It used to
      go after half a second. The button for it is larger in the road at the same time.
    - The panel at the top left is gone, unless you want it: pause, ABILITIES. The DIAL and the SIGHT are out; pictures of them are in the drafts folder.
  - [ ] Check: once a few abilities have charged, can you use the one you want without hunting for its button?

- [ ] **#85 HUNT gives no reason to use an ability**: built, to be played, said 31 Dec
  - Asked: "I don't even have the motivation or the incentive to use an ability of the Phantom."
  - Found: the abilities did matter. A scripted player with only DASH never caught the droid in 150 s, and one with all seven moves caught it in 46 s.
    But nothing showed you that, or paid you for it, and nothing said which one to use when.
  - Done (5ef9395):
    - **A pip taken out of an ability is named and paid.** RAGE CATCH +10, the light in that ability's colour. A different ability next time pays
      +20, then +30, until something stuns you. These are the coins the strikes of a Reversal pay in the chase.
    - **It brings your other abilities back 3 s sooner and fills the AMBUSH and SPLIT meter twice as fast**, so one good use leads to the next.
      By themselves they take a little longer than before (STEALTH 14 s, RAGE 17 s, PHASE SHIFT 12 s).
    - **AMBUSH works on ledges and through walls.** It used to put you on the street under a droid that was up on a ledge, or behind a wall.
    - The end card counts the pips you took with abilities.
  - Counted over whole hunts on NORMAL: a scripted player who picks its moments now catches it in about 300 m (349 before); one who presses whatever
    is lit needs about 620 m (491 before). No pip is worth more than in the chase.
  - Weakest: AMBUSH still lands less than half the time for the scripted player.
  - Check: do you reach for the abilities now? Do you feel the difference between a good moment and a bad one?

- [ ] **#79 HUNT is too fast all of a sudden, and its pacing is bad**: built, to be played, said 31 Dec
  - Asked: it feels a little too fast paced suddenly; the overall pacing is really bad. (Of the build with seven moves: "quite an improvement".)
  - Found, measured over whole hunts: the armour made hunts longer, so they reached street speeds they never had before. The street ran nearly twice as
    fast after 75 s as at the start; something hit or stunned one of you every 2.5 s, with no rest; new words came up every 2 s; and all four of the
    city's threats arrived within 60 m of each other.
  - Done (this commit):
    - The street gets faster at a quarter (EASY), a third (NORMAL) or half (HARD) of the chase's rate. On NORMAL it now goes up by about a quarter.
    - **A rest after every pip you take, every stun and every new threat**: 4 s on EASY, 3 on NORMAL, 2 on HARD. The droid only runs, and no gun fires.
    - Stuns are shorter, and nothing stuns you again for 1.5 s after one: you blink, as the droid does.
    - The threats come one at a time: Cyber Gun at 50 m, laser gates 100, Heli Bomber 145, spikes 160.
    - A move is named the first time you use it, not every time.
    - On NORMAL and HARD a pip you take readies the droid's dash, so you have to get it to spend that again: no two free hits in a row.
    - One more pip of armour on NORMAL (9) and HARD (10), as the changes above made hunts shorter. Good scripted players now take 26 to 43 s on EASY,
      44 to 60 s on NORMAL and 68 to 84 s on HARD.
  - Found on the way, both mine:
    - **SPLIT did nothing.** Its second Phantom started far behind and never reached the droid: no pips in 25 splits. Its test passed on a Cyber Gun
      hit. It now starts at the droid's heels and lunges as you do while the droid watches you: 16 pips in 28 splits.
    - The droid's perfect dash could stun you while you were under the street in a PHASE SHIFT. Fixed in HUNT only. **In the chase a perfect
      dash still stuns the Phantom under the street**, the only thing that does. Close it there too: #86.
  - Said 31 Dec: "the hunt does feel better than before".
  - Check: does it build now instead of rushing? Are the rests long enough, or do they feel empty? Is SPLIT worth its meter?

- [ ] **#81 HUNT's cooldowns shown as the chase shows the droid's**: the HUD at the top stays; what goes near the Phantom is #87, said 31 Dec
  - Asked: there is no proper skill cooldown like the droid's. The row of rectangles with text at the bottom takes your eyes off the game to read it:
    a HUD or a better visual, as in the chase.
  - Done (this commit): the row at the bottom is gone. The HUD is the chase's, in the chase's places:
    - Top left, where the droid's pips and dash are: your seven moves, a picture each. A slot fills from the foot as its move comes back, counts the
      seconds, and flashes when it is ready. The button is under it, drawn as it is on your pad.
    - Top right, where the coins are: the droid's face, its pips and its Reversal.
    - Middle: how far it has run, and the rank that would be.
  - Said 31 Dec, having played it: "I can't tell what's ready without looking away."
  - Done again (5ef9395): **what is ready is now worn by the Phantom, where you are looking.** The HUD at the top left stays, for the seconds.
    - A red line round you means your DASH is ready, as the blue one round the droid means its dash is.
    - Each other move that is ready is a coloured mark over your head, always in the same place. It pops in with a sound as it comes back, and goes when used.
    - The one that best beats what the droid can do right now is larger, with its button: STEALTH while its dash is ready, AMBUSH, PHASE SHIFT or RAGE once it is spent.
    - The ability you are in stays there with a ring running down. One pressed too soon shows how many seconds it needs.
  - Said 31 Dec, having played that: still can't tell without looking away, and the marks stacking up over the Phantom do not look good. Goes on as #87.

- [x] **#82 One look for every screen**: done; you played VERSUS on 1 Jan: good, but for its Phantom (#99), said 31 Dec
  - Asked: HUNT's pause menu and end screen are different from the chase's. Every screen in the game must look alike or go together, not like random
    pieces put together.
  - Done (this commit):
    - HUNT's pause is the chase's: the same column, with RESTART and SETTINGS, which HUNT did not have, and MOVE LIST.
    - HUNT's end is the chase's: the screen breaks, then the distance, your best, the figures in a row, what stunned you most and what to do about it,
      and the coins pour in.
    - The page before a first hunt and MOVE LIST are in the menus' style.
    - VERSUS and LEARN THE PHANTOM have the same pause menu, and VERSUS's buttons are the menus' own.
  - Done, 1 Jan, the rest of it, in VERSUS:
    - Before a round: a page like HUNT's, with who is the Phantom and what each side presses, drawn as the real keys of whoever holds them (keyboard, Xbox or
      PlayStation). It is up for 5 s, where it was 3: there is more to read than 3 s allows.
    - After a round: said large over the street, as HUNT says a catch, with everyone's points in their colours.
    - The winner: the screen breaks as a run's does, then the standings build as bars, the winner first.
    - Its HUD: the pips are blocks as in a run, and the clock is outlined. It hides behind the page and the winner's card. LEARN THE PHANTOM's boxes went with #89.
  - Check: play a VERSUS round or two. Does any screen in the game still look out of place? Is 5 s right for the page?

- [ ] **#84 Images as well as drawn shapes: a wide search for what could improve the visuals**: done, going ahead as #83, said 31 Dec
  - Asked: use images where they give better options than shapes drawn in code. Search widely: resources, skills, references, platforms, tools.
  - Done: `docs/research/2026-12-31-better-visuals.md` (this commit), with what was found, the licences, and a picture of the menu's city behind a real run.
  - What I would do for #83: paint a city like the menu's for each of the five districts, as bright as the run is now; make the Cyber Gun and the Heli
    Bomber as 3D models in Blender and render them to images. No bought art packs: nearly all are pixel art, and many may not be put in a public repo.

- [ ] **#76 HUNT is too short and NORMAL feels like EASY**: built, to be played, said 30 Dec (with #77 in: "quite an improvement", 31 Dec; lengths and pips changed again in #79)
  - Asked: runs are a little short; NORMAL felt like easy; put the difficulty up a bit.
  - Done (this commit), with what a person buys in the chase's own shop, and no rule of HUNT's own:
    - The droid wears armour: 7 pips on EASY, 8 on NORMAL, 9 on HARD (it had 6 on all three). Its blaster holds two shots on NORMAL now.
    - Its Reversal (#77) costs you time as well.
    - A good scripted player now takes about 35 s on EASY, 55 to 75 s on NORMAL and 75 to 110 s on HARD. It was about 30 to 40 s on NORMAL.
    - Ranks moved with it: S+ within 200 m, S 350, A 550, B 900, C 1,500. Your bests start again, as they were set against a droid with six pips.
  - Known: whoever leans on one move, or mashes, now rarely catches it on NORMAL at all. EASY is for them, and it can still be caught there.
  - Check: is NORMAL a fight now? Is EASY still easy? Say if a hunt starts to drag.

- [ ] **#77 More controls in HUNT, the ambush and the split as yours, and the droid's Reversal**: built, to be played, said 30 Dec
  - Asked: three controls feel boring, repetitive and flat. Add the Reversal, and the ambush and the split as the Phantom's abilities, as the droid has its own.
  - Done (this commit):
    - **Seven moves, each on a button of its own.** The one TRICK button that went round three tricks is gone; each trick has its own clock.
      Keyboard: Shift DASH, F SHOOT, Q STEALTH, E RAGE, R PHASE SHIFT, C AMBUSH, V SPLIT. Pad: RT, X, LB, RB, Y, B, LT, with A to jump and the
      stick or D-pad left to hold back. A button you have bound to something else is stepped round.
    - **AMBUSH**: you vanish, and come at the droid from ahead. It dashes through you if it can, or jumps you: jump with it.
    - **SPLIT**: a second you hunts it beside you for 8 seconds.
    - Those two share one meter, filled by the pips you take and the coins you pick up. Using either takes all of it.
    - **The droid's Reversal**: the yellow line under its pips. Full, it turns on you once you are near and it can see you. Run on and it strikes you
      three times and throws you far back; DASH as it closes and you get away. STEALTH keeps it from starting.
  - Found on the way: at the chase's own pace the Reversal always landed all three strikes, whatever you did, so it now gains on you half as fast.
    A new move pressed in the short hold after a hit would have been lost; it is kept.
  - Check: can you tell the seven apart at speed? Is anything on a button your hand does not find? Is the Reversal fair?

- [ ] **#78 Try all five ideas of #74 and see what works**: two of five built, to be played, said 30 Dec
  - Asked: try them all, keep what works.
  - Done:
    1. The ambush as your move in HUNT: with #77.
    2. **Daily Run with one counted try** (this commit; settles #7). Pressing DAILY RUN asks: PRACTISE, as often as you like, or THE ONE TRY, once a day.
       How far the try gets is your distance for the day, on the card and on the result. It is spent as it starts: quitting, restarting or closing the
       game keeps what it got and does not give it back. Practice runs still race today's best. "In development" is gone from the card.
  - Queued, one at a time: a quiet moment before each new threat (small), short fixed streets with medals (medium), a road to pick at each district (big).
  - Found on the way, not changed: a Daily Run's distance also counts as ROOKIE's best on PLAY, though it is run with a better kit.
  - Check: does having one try make you practise first? Would you come back tomorrow for it?

- [ ] **#75 HUNT: shot out of a RAGE, and no Heli Bomber or Cyber Gun**: built, to be played, said 30 Dec
  - Asked: "why do I get shot out of rage? That's not how it works in chase." There is no Heli Bomber and no Cyber Gun. Basic things that should not
    need pointing out.
  - Found: both were mistakes of mine.
    - The guns came in at the chase's distances, from about 300 m and 600 m, and a good hunt is over in about 250 m. Counted over whole runs: a chase
      met 10.8 Cyber Gun shots and 10.6 bombs, a good hunt 0.1 and 0. Laser gates were missing too (7.8 against 0.1 to 0.4). The comparison sheet said
      "Same" because the code was there; nobody had counted what a hunt meets.
    - The droid only ever shot from right behind it, the one range where a shot is a full stun and ends a trick, and it did so in your RAGE.
  - Done (this commit):
    - Cyber Gun from about 50 m, laser gates from 80 m, spikes from 100 m, Heli Bomber from 110 m, each gun named as it comes. A good hunt now meets
      2 to 3 shots, 3 bombs and about 1 gate.
    - The droid jumps the Cyber Gun's shot, and the shot flies on at you: jump it too. It holds back from a bomb's ring. It dashes a laser gate if you
      are on its tail, and then its dash is spent.
    - It never shoots or traps you in a RAGE: it answers one with its dash. A shot already in the air when you press can still land.
    - A shot from too far to stun was called a stun: it is the chase's flinch again, and is not counted.
    - CATCH IT no longer covers the Heli Bomber.
  - Still in a chase and not in a hunt: the droid's Reversal, the ambush and the split. Not added without asking.
  - Said 30 Dec: RAGE feels better. The missing three are #77.
  - Check: do the guns make it better or just busier?

- [x] **#73 PLAY on a pad: LB / RB between RUN and HUNT, LT / RT for the difficulty**: works, said 30 Dec
  - Asked: as the menus of big games do it; the idea came from playing Black Myth, where it is convenient.
  - Done (this commit): on PLAY, LB / RB step between RUN and HUNT and LT / RT change the difficulty, wherever the cursor is. LB / RB also step
    through the tabs of the SHOP and the LOCKER. The buttons are drawn beside what they change, with a PlayStation pad's own names on one, and
    only with a pad in hand. The D-pad still does all of it.
  - Check: on your controller, that each does what it says, and that one pull of a trigger is one step.

- [ ] **#74 Research features and gameplay ideas the game could use**: NEEDS YOU (pick one or two), said 30 Dec
  - Asked: look at what other games do and bring back ideas for features, gameplay and the rest.
  - Found, best first. None is built.
    1. **Pick a road at each district** (Hades): as a district ends, two ways on, each with an upgrade that lasts for that run only. Every run turns out
       different, which is the reason to go past the first lap that #33 is missing. The biggest of these to build.
    2. **Daily Run with one counted try** (Spelunky, OlliOlli): the same street for everyone, practise it as often as you like, then one try counts.
       Most of it exists, so it is small, and it settles #7.
    3. **Short fixed streets with medals** (Neon White): under a minute each, bronze to gold, made to be replayed. Medium.
    4. **A quiet moment before each new threat** (Outlast 2): a few safe seconds, then the new thing. Small, and mostly pacing.
    5. **The ambush as a move of yours in HUNT**: vanish from behind it and come from ahead, as the Phantom does in a chase. Small to medium.
  - Left out, as the game has them or you turned them down: Black Myth's focus (the Reversal's meter is that), three goals at a time (missions), shake.
  - Sources: gamedeveloper.com on Spelunky's daily challenge, on daily runs and on Outlast 2's chases; gamesradar.com on Neon White; gamespot.com on Hades.

- [ ] **#72 In HUNT you cannot tell what is happening, why, or why it ends**: built, played once (#75), said 30 Dec
  - Asked: after playing #70: there is enough time now and the droid behaves a little better, but "I don't understand anything that's going on". What
    does shooting the droid do? Why does it end? In the chase you know what being caught, a laser gate or a burst bulkhead does; here the rules are not
    the same ones, so it feels random. Someone new would have no chance.
  - Found: HUNT had grown a rulebook of its own over about twenty rounds of additions (clean hits, baits, rows, habits, quarries, an ACE, droid after
    droid, your own pips). None of it is in the chase. And #70 was read wrongly: the chase ends when the *droid's* pips run out, so a hunt should too.
  - Done (this commit): all of that is out. HUNT is one chase from the other side:
    - One droid, with its six pips. You catch it, or shoot it: one pip. Spikes, gates, pits and the city's guns take them as they do in a chase.
    - What stuns the Phantom in a chase stuns you: its perfect dash, shot, trap and shield, a laser gate, spikes, a downdraft, bulkhead rubble, the
      city's guns. Nothing can hurt you.
    - It ends when its last pip goes, whatever took it. The less far it ran, the better: that is the best kept, and the rank.
    - HOLD BACK on a laser gate's strip now opens it for you too, as it does for the droid.
    - Always on the screen: CATCH IT, its pips, how far it has run. Every pip is said ("CAUGHT IT: 5 LEFT"); what stuns you is named over your head
      for as long as it lasts ("STUNNED: LASER GATE"); the end says why; the card adds up what took its pips, what stunned you, and one thing to try.
    - One page of rules before a hunt, and in your first two a cue over the droid with the button for the moment.
    - Old bests counted droids, so they are not shown any more: the first hunt at each level sets a new one.
  - Known: a good player is done in about 40 s on NORMAL, others in 80 to 130 s. You are stunned 10 to 17 times a minute, which may be too often.
  - Check: play NORMAL three times. Each time something happens, can you say what and why? Do you know why it ended? Are you stunned too often?

- [ ] **#70 HUNT without a timer: it ends on health, as the chase does**: built 30 Dec, played; no timer stays, whose health it is was put right in #72
  - Asked: after playing step 2: "there just doesn't seem to be enough time to try all the features out". Take the timer out; let a hunt end the way
    the chase does, when health runs out.
  - Taken to mean: in the chase you are the droid and it ends when yours is gone, so here you are the Phantom and it ends when yours is.
  - Done (this commit): no clock, and nothing left that costs or gives seconds. You have the droid's own six pips. A droid that dodges your DASH, its
    shot, a laser gate, spikes, a downdraft or a bomb takes one, and then nothing can for a second and a half. A move that only misses costs nothing.
    Nothing can hurt you for the first three droids (five on EASY), so every move can be tried for as long as you like; your health comes up on the
    screen after them, and it is said. The ACE gives two back, and a heal one. A scripted player as late as a person now lasts about 3 minutes and
    takes 18 droids on NORMAL, from about 90 s and 10. SHOOT then DASH is no longer as good as knowing the game: 9 droids against 22. The ranks ask
    for more droids to match (S from 10 to 19). A best kept from before was made on the clock, so it is easier to beat now.
  - Check: play NORMAL. Is there time to try everything? Is losing health fair, and do you see why you lost it? Is it too long, or too easy?

- [ ] **#71 An idea for a separate, long-term project**: to discuss, said 30 Dec
  - Asked: what I think of it, whether it exists already, how it could be built, and its pros and cons. Not part of this game.

- [ ] **#69 HUNT has no foundation yet: it plays like work, not like the chase**: step 1, the controls, played and a little better; step 2, the street, played: too little time to try things; step 3, no timer (#70), played: enough time, but no telling what is going on; step 4, the chase's own rules (#72), to be played, said 30 Dec
  - Asked: after playing it: "still quite bad". The Phantom seems to jump by itself; it is not as responsive or interactive as the chase, and
    has nowhere near as many options as the droid has there; perhaps a step down from the version before, and not improved. There is no one thing to
    fix: "the complete mode is unbuilt", "not even on a foundation", "a whole load of work", like the very early days of the chase.
  - Found: played on 30 Dec at 19:07 in the project folder, which holds round 17's build. Both things named are true there and in
    round 22's: with nothing pressed the Phantom leaps about 16 times a minute by itself, at walls and ledges; DASH starts 13 frames after the
    press (0.22 s), SHOOT leaves after 17 (0.28 s) and a TRICK begins after 31 (0.52 s). Rounds 18 to 22 never touched either.
  - Done: the last judge round (22) gave 7.6 and no more are started (#65): they changed the rules around the controls, not the controls.
  - Done, step 1, the controls:
    - The Phantom never leaves the ground unless you press. It jumps as the droid does: held for height, once more in the air, and forgiven if
      you press a moment early or late. With nothing pressed it now leaps 0 times a minute, and you have to jump the walls yourself.
    - DASH and SHOOT act on the frame you press, a TRICK one frame after.
    - A droid with its dash still dodges yours, but not if you are right behind it (75 px, 65 on HARD).
    - A droid no longer shoots you for winding up, as there is no wind-up left.
    - The droids went down too easily after that, so a run of clean hits gives less time back.
  - Known: SHOOT then DASH is nearly enough by itself (15.4 droids for a scripted player after step 2, 19.4 for the best one).
  - Check: play it. Only two questions: does the Phantom do what you press, when you press it? Is running and jumping after the droid any fun by itself?
  - You said (30 Dec, after playing step 1): "a little better now, a little more responsive"; "we've got something to work on, unlike before";
    still needs quite a bit of work before it can be published.
  - Found: launch pads threw the droid up about 5 times a minute and did nothing for you, coins did nothing, and the droid was far above you a quarter of the time.
  - Done, step 2, the street is yours too:
    - A launch pad throws you as it throws the droid, so you can follow it to the rooftops. A vent lifts you while you hold jump.
    - Coins are yours: the droid leaves them, and each brings all your moves back a little sooner, with the chase's climbing sound.
    - Each message (why you missed, what a hit was) is said in words twice, and after that only its seconds: about a quarter fewer words in the first minute.
    - The cue no longer covers the Phantom.
  - Check step 2: is following it up onto the roofs fun? Do you go for the coins? Is it still too much to read?
  - Next: a move or two more for you, and SHOOT then DASH made less of an answer to everything.

- [ ] **#59 The repo is public, and old commits still show a private detail**: put off by Aman on 31 Dec, found 25 Dec
  - **You said:** the repo is public, because the copyright office will need it.
  - **Found:** the detail in #49 is gone from `main`, but GitHub still opens the replaced commits by id, and its public activity feed lists those ids.
  - **To do (you):** delete the GitHub repo and create an empty public one with the same name. Its address stays the same. Then I push the clean history.

- [ ] **#60 HUNT judged and upgraded until it is good**: STOPPED after round 5 (7.3): you found the core is wrong, see #64, asked 25 Dec
  - **Asked:** HUNT "is still very flat and bad, does not feel like the full potential or complete use of the phantom". Go back to the version before the rebuild, have an external judge (Opus 5.6) score it on criteria that suit it, keep upgrading on its reviews, and research other games and sources to improve how it plays.
  - **Also asked (25 Dec, later):** "keep working until the judge scores 9/10". So the bar is a mean of 9 or more, both key marks 9 or more, nothing under 8.
  - **Done:** the rebuild (`8bd1f60`, `77da7ee`) is taken out, with its pad buttons (#58). Judged as it was before (round 0): **4.1/10**.
  - **Done:** a new HUNT, built from that review and the research:
    - You chase a pack of 4, 5 or 6 for 75 s with five moves: pounce, shot, dive under the street, vanish and ambush, and a nightmare bought with terror. A catch gives the pounce straight back.
    - A clean catch raises a chain that multiplies the score: the right move for that runner, and not the one you just used. A miss lowers it.
    - Runners come in kinds: one with a dash, a gunner, a shield, a flyer, and a gold mark that leaves soon. They frighten when they see a catch, and go back for one who is down.
    - It ends in a frenzy, where SHOT calls down the helicopter's bomb. A chain still on at 0:00 plays on until it breaks. Ranks D to S+.
  - **Done, round 3:** built from round 2's review.
    - Each kind has one best move, and a catch made with it is PERFECT: four times the points and two steps on the chain. The wrong move takes a step off.
    - Runners hunted for too long make a break for the edge of the screen, and one that gets away costs a step. One with a dash ready also dodges shots.
    - Every hunt has a twist part-way through (a convoy, an airlift, a wall of shields, or two gold marks), and the kinds come in a different order each time.
    - The Phantom grows and darkens as the chain builds, and frightened runners look back, scream and drop things.
  - **Also asked (25 Dec, later still):** "pause the work after this round": it stopped once round 4 was built and scored. 26 Dec: "cont w the rounds", then "lets pause here, will cont later". 28 Dec: "cont".
  - **Done, round 4:** built from round 3's review.
    - The colour of a "!" is now always the best move for that runner. The wrong move halves the chain, and a PERFECT one counts even if you just used it.
    - A white ring marked NOW runs out round a runner who has just spent its dash, its shot or its jets: a pounce then is PERFECT. So are two at once from below.
    - A long chain hands you the Cyber Gun (a beam along the height of your eyes), and the next long one the helicopter's bomb, before the frenzy.
    - A pack left alone turns on you and fires together. Flyers climb out of a pounce's way. Runners come in pairs. A shot bowls over whoever is beside the one it hits.
    - Fixed: "IT IS OPEN NOW" was untrue after a shield broke, and a pounce then was punished.
  - **Scores so far:** round 0 (the old HUNT) 4.1, round 1 6.6, round 2 7.1, round 3 7.8, round 4 7.3.
    - Round 4 lost its points to a crash I put in: on a new save the game closed within the first two catches. It is fixed, with a test that draws a new player's hunt, and 33 whole rounds from a new save run through. Without the crash the judge's marks come to 7.8, so the round itself moved nothing forward.
  - **Done, round 5:** built from round 4's review.
    - The only wrong move is a pounce into a "!", and it breaks the chain. The "!" is an amber plate that shows what the runner has ready: a dash, a gun, a shield or jets. It turns red as it takes aim at you.
    - White means a PERFECT is there: two at once from below, one who never saw you, one with its sights on you, one who has just spent its dash, or one about to escape. Ordinary catches take the chain to x4; only a PERFECT goes past it.
    - Any move works on a frightened runner, and an ambush goes through a shield. The slower moves pay more than a pounce.
    - The pack also turns on you when your chain grows long, and aims right at you. Catching one no longer calls the rest off.
    - Runners stay near the street: high ledges are left out. A dodge leaves a trail and a broken chain snaps in two.
    - Fixed: "TIME!" over other words, the Nightmare not holding the chain in LAST CHAIN, coins behind the intro, and a last chain that could gain time from a catch.
    - Measured on NORMAL: mashing D, only pouncing C, a beginner C, every "!" read backwards B, good play S.
  - **Pad:** RT or LT pounce, X shot, stick or D-pad down (or Y) dive, B vanish, RB nightmare, A jump, stick left turn back.
  - **Every round's build, pictures and scorecard:** `Desktop/phantom_chase_iterations/23-hunt-judged/`.
  - **To check:** play it in PLAY > HUNT, and say whether it is still flat.

- [ ] **#68 Your notes are an opinion, not the final word**: in use, given 29 Dec
  - **Asked:** "Random events per se was not my complaint. It was the random behavior." Also: you are not a professional game developer, so your word
    need not be the last one; take it as a gamer's and tester's opinion.
  - **Done:** noted for every session. Design choices are now made here and explained, with a plain word when they differ from yours. The city's guns, held
    out of HUNT because "random" was read as random events, can come in with fixed rules (next piece of #65).
  - **Check:** nothing, unless a choice made this way feels wrong in play.
- [ ] **#67 HUNT feels random: make it follow rules you can learn**: NEEDS YOU (play), asked 29 Dec
  - Asked: what felt most unlike the chase was the "non-uniform behavior, the randomness". There were a
    few controls but they "didn't really feel like they mattered for long. It was random actions with
    no order".
  - Done: the droid rolls no dice any more. What it can answer with is lit over its head: DASH lit, it dashes
    out of yours; the gold light (blaster) or the lime one (trap), it uses it if you hang on its tail; none lit, or
    TIRED, it can only run. It never answers STEALTH. A DASH it could dodge landed 49% of the time and
    one it could not 75%; now 1% and 80%. What you do lasts longer: a CLEAN HIT (its dash spent, or from
    STEALTH) takes 2 pips and gives time, and more for each in a row. Gold brackets show when one is on.
    From its fifth droid the trap was still thrown at random; found and fixed the same day.
  - Measured on NORMAL, by scripted players: pressing at random 2 to 3 droids, playing it well 7 to 8. The ranks were
    moved to match (S is 8).
  - Check: play three or four hunts. Can you say why each DASH hit or missed? Do the lights over its head tell
    you what to do next? Does anything still feel random?

- [ ] **#66 The chase and the hunt compared side by side, kept up to date**: NEEDS YOU (read), asked 29 Dec
  - Asked: you said HUNT is now a good foundation, still far from an update. Your idea: write down the
    essentials the chase has that the hunt should have too, and compare the two in words, in pictures, in
    physics and in code, so we always know where each stands. It may help the chase as well. You asked
    for my own thoughts, then its flaws, then said yes to the guards against them.
  - Done: `docs/chase-vs-hunt.md`: 30 lines, 12 numbers, six pairs of matched pictures with their frames, the top three
    gaps, and your own verdicts in a table of their own. `python tools/compare_modes.py` measures it again. It has already
    found one thing: HUNT never changed its music with the district; now it does.
  - The guards: fun is judged by people playing, never by the sheet; every line is Same, Mirrored, Different on
    purpose or Missing, and closing a gap is never a goal in itself; numbers are ranges over several scripted players;
    at most 40 lines, about 12 numbers, top three gaps only; a change to the chase is proposed to you, never
    made to match; if two rounds of using it change nothing you can feel, it is dropped.
  - Correction: I told you both of them are on the screen 57% of the time in the chase. That was a newcomer's
    slowed Phantom. For a player past the first runs it is 68 to 79%.
  - Check: read the top three gaps. Are they the three you would pick?

- [ ] **#65 HUNT judged again, on new marks**: IN PROGRESS, asked 28 Dec
  - Asked: start the judge rounds on the new HUNT, with the two changes to the marking: a key mark for
    "does it play like the normal chase?" (the judge plays both and compares them), and the same bar as
    before (9 or more on average and on every key mark, nothing under 8). Add marks for the general feel
    in play and for how it looks: many screenshots, and films looked at frame by frame.
  - Done: the new marking sheet and tools. Nine marks: Same game, Fantasy and Decisions (the key three),
    The droid, Mastery, Feel frame by frame, Display, Arc and return, Clarity. The judge must bring at
    least 12 HUNT screenshots, 4 of the chase, and 5 film strips.
  - Round 1: 6.4, a fail. Biggest finding: careful play earned no more than mashing. It is
    fixed: careful play now takes about twice the droids.
  - Round 2: 6.9, a fail. No longer random, it said, but STEALTH then DASH beat everything and a good hunt could last ten
    minutes. Answered: no trick twice running; RAGE shrugs off the blaster; PHASE SHIFT finds a droid with no dash; only
    a dodged DASH costs time; the last droids are fooled by STEALTH once; less time back as the droids go down, so a
    good hunt lasts about 2 min 15 s; the camera eases, and the next droid drops in from off the screen. Fixed: a takedown
    said less time than it gave, a droid's dash from your shot often went unsaid, and the TRICK tile looked ready
    while a trick ran.
  - Round 3: 7.5, a fail. It confirms the randomness is gone (a DASH the droid could dodge was dodged 101 times in 101) but
    pressing blindly earned nearly as much as thinking. Answered: a DASH at no one costs 2 s and the run of clean hits;
    the third clean hit in a row on takes 3 pips; STEALTH fools each droid once; a RAGE is good for one hit; later droids
    ignore shots or hit back sooner, in a different order each hunt; one droid a hunt is worth double time (every third, from round 9). The
    marks round the droid warn you early and never lie; you no longer blink out while staggered.
  - Round 4: 7.4, a fail. PHASE SHIFT failed more than half the time without saying why, the second and third droids posed the
    same problem as the first, pressing blindly still did too well on NORMAL, hits were lighter than the chase's, and nothing on
    the street was yours. Answered: PHASE SHIFT waits for an open droid to land, comes up through ledges, and says why when
    it fails (76% land, from 45%); habits begin with the second droid on NORMAL, two of them new (one spends its dash when you come
    near, one keeps hopping); a red flash and a burst on a clean hit; a power-up you reach first brings your moves back. Fixed:
    a DASH called a miss and then landing.
  - Round 5: 7.7, a fail, the best yet. "Random actions with no order", it says, no longer holds. It found a serious bug: you could
    be stuck between two ledges until the hunt ended (4 hunts in 40). Fixed: not once in 160 hunts. Also answered: each move now has
    its own use against a droid whose dash is lit (a dodge no longer stops a RAGE, and only a shot makes it spend its dash);
    a clean hit throws the droid on and you keep your ground; a dodged DASH is seen to lunge and miss before you stagger;
    the clock out with a droid hurt gives one LAST CHANCE at it; words no longer run into the droid's lights. Not done: habits
    shown in how a droid moves as well as said.
  - Round 6: 7.4, a fail. Its best finding: doing what the gold marks say, and TRICK whenever it is full, beat thinking (10.6 droids to
    7.5 on NORMAL), which none of my measuring had tried. Answered: the marks show for the first two droids only; a PHASE SHIFT into a lit
    dash costs 2 s; a clean DASH just after you drew its dash out takes a pip more; an open PHASE SHIFT lands about four times in
    five; the clock holds 60 s at most; "ONE MORE BEATS YOUR BEST" is said when it is so; the camera is smoother. Now on NORMAL: doing
    what the screen says 3.3, reading and choosing 9.6. Fixed: the droid's lights hidden by a banner, words behind the
    clock or left behind on the street, TIME! over a last takedown.
  - Round 7: 7.7, a fail; the three key marks are 8, 8 and 7. Its best finding: height. A DASH at an open droid hit 37 times in 40 on its level
    and half the time off it, and nothing said so. Answered: an arrow by the droid's lights when it is above or below your DASH;
    SHOOT brings a droid down out of the air, and baiting with it pays most (the best scripted player used to do better never
    shooting; now worse); only a jumpy droid wastes its dash when you come near, and any on EASY; PHASE SHIFT is half a second quicker;
    the gold marks stay all through an EASY hunt; a DASH at no one, or being shot as you wind up, costs 3 s. Fixed: the droid's lights
    flitting above and below it, a takedown's words over the next droid, a message cut off at the edge, a dash that came back too
    late for you to see dodging you.
  - Round 8: 7.2, a fail; the key marks are 8, 7 and 7. Its best finding: the droid was in the air 61 to 65% of the time, so you trotted
    under one you could not reach. The cause was a fault: it acted on what it had seen a moment before, and jumped at things already
    behind it about 25 times a minute. That will have been part of what looked random. Answered: it is in the air 45% of the time
    now (a chase player: 38 to 43%); it runs off ledges, taps over what is low, and the hopper rests between hops, a rhythm to
    time; your DASH climbs to an open droid 150 px up; a droid with no dash left jumps your shot, as you jump the Phantom's; a bait
    must be followed within 1.25 s; every third droid is a QUARRY, a pip tougher and worth double time (it was one at random). On
    NORMAL, pressing the moves in turn without looking takes 3.2 droids, playing it well 6.6. Fixed: NOW said when a DASH would not
    get there; a takedown's words lost over ledges.
  - Round 9: 7.6, a fail; the key marks are 8, 7.5 and 7.5. It found the droid very consistent (235 of 247 DASHes into a lit dash were
    dodged). Its best findings: a droid that ignores shots shows the same lights as one that does not, "where random creeps back
    in"; NORMAL's first droid fell to the same opening every time; SHOOT was worth almost nothing. Answered: the habit is named over
    the droid for its whole life (COOL, QUICK, JUMPY, HOPPER); no hunt opens with a trick ready and NORMAL's first droid has a habit;
    on its last pip a droid PANICS and spends its dash on you coming near; SHOOT knocks one off a ledge, a DASH on a droid you shot
    down is paid as a bait, you have 2 s to follow a bait up, and a shot that misses no longer ends your run of clean hits; your
    hits are gold and white, red is only for what you lose. Playing it well now takes 8.0 on NORMAL and 7.5 on HARD, pressing the
    moves in turn 4.1 and 4.7. Ranks A and S now take 7 and 10. Fixed: a quarry's double time lost at the 60 s cap, the same tip on
    every result, LAST CHANCE opening under "DODGED", nothing naming the level on the opening page. Its asks for a district threat and for
    coins wait on the two questions below.
  - Round 10: 7.7, a fail; the key marks are 8, 7.5 and 7.5. "It is no longer random: the same move gets the same answer." Its best
    findings: reading the droid's light paid no better than pressing blindly, and PHASE SHIFT was 1.4 s of watching an empty street.
    Answered: PHASE SHIFT is played. You run under the street, HOLDBACK hangs you back beneath the droid, one that feels you there
    bolts and spends its dash, and TRICK again brings you up. A clean DASH gives half of itself back. The hopper goes two quick
    hops and a rest. Now on NORMAL: mashing 2.0, the moves in turn 3.5, reading its light 7.1, playing it well 9.3. Fixed: EASY's first
    droid could not be hit clean; a shot could fly backwards; words covered the droid; its lights jumped below it; a DASH that came
    too late did not say so; doing nothing earned a C on EASY (C now takes 3 droids, B 5).
  - Round 11: 7.8, a fail, the best yet; the key marks are 8.5, 7.5 and 7.5. Its best findings: SHOOT could be left out at no cost,
    HARD played like NORMAL, and RAGE and PHASE SHIFT were nothing to fear. Answered: a shot that lands on a spent droid keeps its
    dash down and pays as a bait, and only SHOOT or PHASE SHIFT reaches a ledge; HARD's droids take a pip more and later droids have two
    habits; RAGE takes 2 pips; the screen's edges glow in your trick's colour; a marker shows where you would come up; a QUARRY is
    never fooled by STEALTH; every hit says what it took and gave ("BAITED: 4 PIPS +2 S"); the next droid is told of in one line;
    EASY's marks stop after five droids. Fixed: a droid shot down jumped again at once, one that dashed clear of PHASE SHIFT was
    still hit, and a DASH pressed as a droid went down was wasted. Now the best scripted player takes 13.2 on EASY, 10.5 on
    NORMAL, 9.0 on HARD. Still weak: SHOOT adds only about one droid in ten.
  - Round 12: 7.9, a fail, the best yet; the key marks are 8, 8 and 8. Its best finding: a hunt does not build, minute two is like minute
    one. Answered: the street runs 5% faster after each quarry (four times), the tenth droid is THE ACE (tougher, double time, a new
    habit with every hit) and there is a rank above S for 15 droids; coming up out of a PHASE SHIFT you drift to a droid that cannot
    dodge; a dodge shows your hands cutting the air and your feet skidding; a droid on its last pip sparks. Fixed: SHOOT or TRICK pressed as
    a droid went down was wasted; words were hard to read over billboards; doing nothing could be called a new best; EASY's
    opening page explained a light its first droid does not have. Tried and dropped: a droid that keeps to the ledges, which only hopped
    over them. Now the best scripted player takes 10.2 on EASY, 8.5 on NORMAL, 7.4 on HARD. Not solved: that player still does as
    well without SHOOT. Its ask for coins, missions and a daily hunt waits on your answer below.
  - Round 13: 7.4, a fail, and the most useful round so far; the key marks are 7.5, 7 and 7.5. It found that your own body did not obey you,
    which may be much of what felt random. Fixed: a DASH that passed its droid turned round and threw you back off the screen;
    all three buttons looked ready while you were staggered and could not act; a PHASE SHIFT could come up 160 px from its mark; the
    droid popped up over your head from a hit beside a ledge; its lights covered it at the top of the screen. Also: no stagger is
    longer than 0.4 s, a move pressed just before one ends is kept, and a cue over the first three droids (five on EASY) says which
    button to press and when. Following it takes 6.6 droids on NORMAL (3.2 before, no better than pressing blindly). Now the best
    scripted player takes 10.5 on EASY, 8.5 on NORMAL, 7.2 on HARD.
  - Round 14: 7.94, a fail; the key marks are 8.5, 8 and 8, the best yet. Answered: a PHASE SHIFT begun in the air plunges to the street
    instead of vanishing there; its marker is fixed as you press, beside spikes too; a DASH that met no one is called as it passes, beside
    the droid, with an outline left where it was, and one that was close says JUST SHORT; a cue stays up long enough to read; a quarry
    now ignores shots as well as STEALTH, so tricks are needed (and is no longer a pip tougher); a droid with two habits is announced with
    what to do about both; the buttons go dark when the clock is out; a droid over the top of the screen keeps its lights. The best scripted player
    takes 11.1 on EASY, 8.2 on NORMAL, 6.8 on HARD. Not answered, waiting for Aman: coins and missions in a hunt.
  - Round 15: 7.6, a fail; the key marks are 8, 8 and 7. Its best finding: you were stopped dead about nine times a minute with no word why, which
    may be much of what felt random. Answered: the rubble of walls the droid breaks no longer trips you; on its tail the droid takes aim for
    half a second first, with a line you can see, and JUMP goes over the shot; everything that holds you is said. SHOOT then DASH answered nearly every
    droid: a shot now draws each droid's dash out once, then it jumps it. SHOOT at a droid with no dash always keeps it down. The result card
    keeps one of each of the eight droids, taken or still to take. The best scripted player takes 10.2 on EASY, 9.1 on NORMAL, 7.2 on HARD.
    Not answered, waiting for Aman: one of the city's guns in each district, and a daily hunt.
  - Round 16: 8.06, a fail and the best yet; the key marks are 8.5, 8 and 8. It said the largest gap left is reading the screen at speed. Answered: a bright
    outline round the droid while it can dodge, none when it is yours to strike, in place of the word and bar; how it plays is named for two seconds and is then a sign;
    one message at a time, what to press first; the opening page is three buttons and one rule; NORMAL's first droid has only its dash.
    Bugs: a droid hit clean was hidden for the whole freeze (now it goes white and tumbles out ahead of you), and one could hang still between two walls for
    over a second (once in 30 minutes). The best scripted player takes 10.8 on EASY, 8.6 on NORMAL, 7.1 on HARD.
  - Round 17: 7.6, a fail; the key marks are 8, 7.5 and 7.5. Its best finding: the game's loudest instruction was wrong. Press DASH a moment after
    "NOW" and it missed, since the droid was still dashing away. Answered: NOW is said only if a DASH pressed a third of a second later still
    lands (a clean hit 80% of the time, from 53%). Close on the droid's tail your DASH comes back twice as fast. A wall no longer moves the PHASE SHIFT
    marker: you break it as you come up. DASH from a jump gets a droid on a ledge. The outline goes while STEALTH hides you and is blue in a RAGE.
    A DASH that misses in a RAGE is free. A dodged DASH now costs 6 s, being shot as you wind up 4 s, and a shot at a droid that knows it 2 s.
    The best scripted player takes 11.7 on EASY, 9.4 on NORMAL, 8.5 on HARD; pressing blindly in turn 5.8, 4.9 and 2.9.
    Not done: the city's guns, which are next. Waits of 9 to 19 s between strikes still happen.
  - Round 18: 7.7, a fail; the key marks are 8, 7 and 8. It would play again at once, but is less sure about tomorrow. Largest gap: you feel "efficient,
    not frightening". It asks, in order, for a droid that acts afraid (looks back, stumbles on its last pip) and a screen that shows your power;
    a droid less often above you (37% of the time); each button to matter more (dropping SHOOT or TRICK cost its player nothing); a stronger look for
    PHASE SHIFT; and a named goal, coins and a city event. Bugs: the outline is back half a second to a second before the droid really dodges, so a
    DASH then still lands; and two messages can still show at once. Answered for round 19: the
    chase's heartbeat and red edge are now the droid's fear, stronger as you close in and as it loses pips; on its last pip it stumbles as it lands; in a
    PHASE SHIFT your claws cut along the street and your eyes show under it; the Cyber Gun comes in at the second district and fires at a droid you have
    not touched for ten seconds (it spends its dash on it, or loses a pip; it never fires at you); a DASH climbs higher; the outline is up only when the droid
    can really dodge; a hit clears whatever banner was up. The best scripted player takes 12.4 on EASY, 10.4 on NORMAL and 8.6 on HARD.
    My call, tell me if it is wrong: a hunt now pays coins, 15 a droid, a quarry double, the ACE four times (11 droids pay 255 for two and a half minutes;
    a chase pays about 134 a minute).
    It scored 7.9, a fail; the key marks are 8, 8 and 8 and only Clarity (7) is under 8.
  - Round 20's build answers round 19: a DASH that broke the droid's shield was called a miss and cost 3 s (a bug), and now costs nothing, is ready again
    and leaves the droid open; the gold brackets light round every droid, not only the first few, when a DASH will land; a droid that blinks is faded, never
    gone; a RAGE runs through walls; in STEALTH the droid shows it has lost you; the quarry's line no longer gives the answer; the Heli Bomber comes in at the
    third district, and its bombs catch you too.
    Not done: a named goal for each hunt, and the waits of 9 to 22 s between strikes.
    It scored 7.9, a fail; the key marks are 8, 8 and 8, and again only Clarity (7) is under 8.
  - Round 21's build answers round 20. No outline now means yours to hit: a DASH goes up or down after an open droid, through the ledges, and the
    opening page shows the gold brackets. SHOOT has a job of its own: a droid off its feet cannot jump it, even a quarry, and comes down with its dash
    gone (it takes no pip there: SHOOT opens a droid, DASH wears it down). A RAGE goes through a shield and lands. A droid you have not touched for
    8 s trips where you can see it, in place of the old TIRED, which switched it off after 12. LAST CHANCE starts with every move ready and nothing
    holding you. A PHASE SHIFT that draws its dash out no longer freezes you. The words about the next droid no longer cover it as it drops in.
    Measured on NORMAL: a player who knows the rule but reacts late takes 8.9 droids, from 7.5; the best scripted player 13.9, and pressing blindly 6.5.
    That best player takes 14.4 with every button in the same test, 11.4 without SHOOT, 11.6 without TRICK, 7.1 with neither.
    Not done: ambushes in each district, a named goal for each hunt, sounds of its own.
    It scored 7.7, a fail; the key marks are 8, 7.5 and 8. Fantasy, Mastery and Feel are 7.5 and Clarity 7.
  - Round 22's build answers round 21. A PHASE SHIFT could carry you up to 979 px past the droid and off your own screen for over two seconds (a bug):
    now never more than about 235 px, and the camera keeps you in view. The hints come back for each habit you have not met, until you hit that droid. The same mistake on
    the same droid costs double, and says AGAIN. After two clean hits in a row you leave gold shapes behind you until you miss. LAST CHANCE is said at the side, not over the
    droid. A droid that falls in a pit drops back in. DASH and SHOOT no longer light for an instant as you burst up. The opening page says less about SHOOT.
    Measured on NORMAL (18 hunts): the best scripted player 13.9 droids, pressing blindly in turn 5.3 (38% of it, from 47%), mashing 4.4.
    Not done: the ambush turned round. It is the next big piece, asked for by two judges, and touches how every move is aimed.
  - Decided by me under #68, for Aman to overrule: a hunt pays coins, and the Cyber Gun joins in by one fixed rule.
  - Slow test red, not from this work (the same on the 28 Dec build) and left as it is: `test_the_rookie_comes_for_a_perfect_dash_without_being_waited_for`
    expects holding back to bring more catches in the chase; it measures 72 with it and 84 without.
  - Check: nothing yet. Your own verdict from playing (#64) still outranks the judge's.

- [ ] **#64 HUNT is wrong at its core: make it play like the normal chase**: NEEDS YOU (play), asked 28 Dec (replaces the judge rounds in #60)
  - **Asked:** the Phantom and the droid behave completely differently in HUNT from the normal chase. The droid "literally acts like a bot": no uniform movement and none of the rules it has in the chase, so HUNT is random, unplayable, and not ready even for testers. It is a fast chase, and the movement should suit that.
  - **Wanted:** movement, physics and mechanics like the normal chase; uniform with it; appealing, playable, enjoyable, and something players come back to.
  - **How:** an extensive search first (game development articles, the latest games, similar games), learnt properly, then a good design from it.
  - **Found:** measured against the chase, HUNT had its own physics. Your Phantom averaged 16 speed (the chase's: 5 to 6) and jerked seven times as hard; its runners changed speed back and forth 109 times a minute (the chase: 3 to 7) and dashed about once a minute.
  - **Done:** made again from nothing. HUNT is now the chase from the other side: you are the chase's own Phantom, and one droid runs from you with the chase's own body, moves and rules, played by a bot that holds a person's keys and reacts no faster than a person. The pack, the "!" signs, the chain, the mark, the frenzy, the twists and the nightmare are gone.
  - **How it plays:** you run by yourself and settle just behind it. DASH (the droid's own dash), SHOOT and TRICK (stealth, rage, Phase Shift, in turn, as in the chase) close the rest. 3 hits are a takedown: time back, your moves back, and the next droid plays better and carries one thing more. None runs faster. The hunt ends with the clock; your best is how many droids you took down.
  - **Measured:** speed see-saws 18 a minute, dashes 9. On NORMAL doing nothing takes 1 droid, pressing at random 5, playing it well 8. (These are scripted players, not people.)
  - **To check:** play it a few times in PLAY > HUNT. Does it feel like the chase now? Did you know what to do? Do you want another go when the clock runs out? Nothing more is added until you say the core is right.
  - **Kept outside the game:** the old HUNT and this one's first test, in `Desktop/phantom_chase_iterations/24-hunt-like-the-chase/`.

- [ ] **#63 CLAUDE.md checked, every rule and fact**: NEEDS YOU (read), asked 28 Dec
  - **Asked:** go through it once, and make sure the rules, facts and conditions are up to date and make sense.
  - **Done:** every line checked against the project. It lives only on your laptop, so it has no commit.
    - Corrected: the full test run takes about 2 min 30 s now, not 1 min 45 s. And where the code is: it said `phantom/` was the simulation; that is in `phantoms_assasin.py`, and the modes are in `phantom_chase/`.
    - Added, all things you had already decided: no screen shake, nothing that pulls the eye off the street, no small-print strips, characters stay as they are, every commit pushed at once, the repo is public so nothing private goes in it, fewer workers while someone is playing.
  - **Check:** the four new lines under "Design decisions that are settled" say what you meant.

- [ ] **#61 Internet play for this update**: NEEDS YOU (set up Epic, about 15 minutes), asked 25 Dec
  - **Asked:** build it for the update (your answer to #53).
  - **Why it needs you:** many home and mobile connections can't be reached directly, so the game needs relay servers. Epic Online Services has them, tries a direct connection first and falls back to a relay by itself. Its SDK and ids only come from the owner's Epic account. Players need no Epic account.
  - **To do (you):**
    1. Sign in at `dev.epicgames.com/portal` and create an organization when it asks.
    2. Under "Your products", choose Create Product and name it Phantom Chase.
    3. In the product's settings, add a client with a client policy that allows Connect, Lobbies and P2P for an untrusted game client.
    4. Dashboard > Downloads & Release notes > EOS SDK: choose C, the latest version, and download it.
    5. Put the zip in Downloads and tell me. I also need the product, sandbox, deployment and client ids and the client secret. Put those in a text file in your user folder, not in the repo. Epic says a game client's id and secret may ship inside the game.
  - **Then (me):** rooms by code over Epic's connection, using the netcode already built and tested.

- [ ] **#62 The HUD shows each part when it first matters**: NEEDS YOU (look), asked 25 Dec
  - **Asked:** yes to showing a new player each part only then (your answer to #54).
  - **Done:** a new player starts with their health, the distance and the mode. The dash, blaster and trap gauges come with their tips, Breakthrough with the first wall that needs it, coins with the first coin, the combo when it first multiplies, and the Reversal when it is first full. Each stays from then on. The key hints along the bottom follow the same order.
    - Anyone who has already played keeps the whole HUD, and finishing the tutorial brings in the moves it taught.
  - **Check:** the new-player steps in #54 show this too.

- [ ] **#48 Full review of the game and the project**: NEEDS YOU (read), asked 25 Dec
  - **Asked:** go through the whole project, play the game, take screenshots, and analyse the gameplay, features and options. Break down everything in and around the game: what it is, what it does, where it lacks, what could improve, and anything you should know. Then put everything left on this checklist in order of priority, by impact and need.
  - **Done:** `phantom_chase_iterations/21-full-review/REVIEW.md`, with the screenshots beside it. It covers every mode, screen and part of the project, three runs from a new save, 300 bot runs and your own 147 runs. The new findings are #49 to #56, and the ranking above is new.
    - All tests: 2992 passed, 3 failed: the holdback measure (#25), the Store screenshot moments (#17), and the README's version line (#56).
  - **Check:** does the order match what matters to you?

- [ ] **#58 Controller buttons in HUNT**: SUPERSEDED by #60 (that version of HUNT is taken out), asked 25 Dec
  - **Asked:** make sure the controller controls are mapped properly before you test it.
  - **Done:** checked with a simulated pad, since none is plugged in here. A jump (twice for a double), stick left or LB turn back, RT or LT pounce, X shot (hold), B rage, RB dive (hold), Y stealth, MENU pause.
    - Stealth moved to Y. It was on stick or D-pad down, so turning back with the stick pulled low set it off.
    - The A or B that resumes a paused hunt no longer jumps or uses rage.
    - If you have moved a button in settings, dive and stealth take the next free one and the screen names it. Dive used to vanish if RB was taken.
  - **Check:** do the buttons feel right on your own pad?

- [ ] **#57 Clean the repo, then the improvements**: NEEDS YOU (decide on the old commits), asked 25 Dec
  - **Asked:** remove CLAUDE.md and `.claude` from the repo, remove the home address from the repo, then start the improvements with playing as the Phantom (#42). Check in once after the first two, before starting on the Phantom.
  - **Done:** CLAUDE.md and `.claude` are out of the repo; the copies on this laptop stay. The detail in #49 is out of every commit on `main`.
    - Still there: GitHub keeps the replaced commits, and they can be opened by id. Older commits still hold CLAUDE.md and `.claude`.
  - **Decide:** before going public, replace the GitHub repo with a fresh one under the same name, which clears the replaced commits. Should the Claude files come out of the older commits at the same time? That changes most commit ids.

- [ ] **#49 A private detail in the old commits**: NEEDS YOU (one step on GitHub), found 25 Dec
  - **Found:** on 2 Dec I wrote a private detail of yours into this file, against your rule.
  - **Done:** with your OK, the commits from 2 Dec on were rewritten without it and force-pushed. The files are identical to before; only those commits' ids changed.
  - **Check:** see #57: GitHub may keep the replaced commits for a while.

- [ ] **#50 What the public repo shows**: NEEDS YOU (decide), found 25 Dec; public since 25 Dec
  - **Found:** the IPR filing links to the repo, but nobody else can open it yet.
  - **Decide:** what goes public with it. This checklist (your notes, the IPR items), the `.claude` folder and your commit email would all be visible. I recommend taking this file and `.claude` out of the public copy.

- [ ] **#53 Online can't connect over the internet**: DECIDED 25 Dec, build it for this update: see #61
  - **Found:** the room code holds the host's home-network address, so it only works on the same network, even with the port open.
  - **Decide:** label it "same network" for this update (small), or build the internet connection first (EOS, which needs your account).

- [ ] **#54 A new player's first minutes**: NEEDS YOU (check, and one decision), found 25 Dec
  - **Found:** the dash and the trap were prompted within two seconds, and the jump as late as 18 s. TUTORIAL and ROOKIE both said "Start here", and ROOKIE was the one selected. The whole HUD shows from the start. Bots' first runs last about 100 s against the 120 s target.
  - **Done:** JUMP is the first tip, from the first moment until the player jumps. The double jump, dash and blaster tips wait for that, and the trap tip waits for the dash too.
    - PLAY opens on TUTORIAL until the player has finished it or made a run. Only its card says "Start here".
  - **Check:** on the menu press F10, choose NEW PLAYER LOADOUT and set RUNS PLAYED to 0, then play a Rookie run: do the first tips read well? (That takes away what you have bought in the save the code uses; EVERY UPGRADE gives it back.)
  - **Decide:** should the HUD show each part only when it first matters (the Reversal bar when it first fills, the combo at the first coin streak), or stay whole from the start?
  - **Not done:** the length of a first run. It moves with the prices and balance, so it goes with #16.

- [ ] **#55 The Hunter's card, and its difficulty**: NEEDS YOU (play it), found 25 Dec
  - **Found:** the card said "It learns", but it is trained beforehand and frozen. EASY was barely easier than HARD, because the Hunter's sprint closed all the way in at every level.
  - **Done:** the card says "Trained on runners", as HOW TO PLAY already did.
    - On EASY the Hunter now eases off a little sooner as it closes. A starting kit lasts about 57 s against it (bots, median of 60 runs), up from 36 s. The Hunter on NORMAL is 35 s and the Rookie on EASY is 76 s. NORMAL and HARD are unchanged.
  - **Check:** a Hunter run on EASY: is it still tense, and fair?

- [ ] **#28 The laser gate's power-down looked "on"**: NEEDS YOU (look), from before this list
  - **Found:** switching the gate off made it flash white, brighter than the live beam, and an open gate kept two red lines.
  - **Done:** the red goes at once. The pylons turn green and the arrows on the street turn to point forward.
  - **Check:** in the tutorial's laser lesson, is it clear when the gate is off?

- [ ] **#56 The Store text describes an older game**: QUEUED, found 25 Dec
  - **Found:** the listing says moves are earned by distance and the game is single player, and it tells Microsoft it makes no network connections. The live privacy page says there are no online features. The README's version line, which you removed on 16 Dec, is still expected by a release test.

- [ ] **#1 Label font**: NEEDS YOU (look), asked 23 Nov; you picked D and asked for it bigger on 24 Nov
  - **Asked:** the small labels (PROFILE's "BEST ON HARD", the chart's axes, the bottom strip) are "vibe coded slop"; you want a legible font for labels, which aren't titles or body text.
  - **Done:** Saira Semi Condensed SemiBold replaced Share Tech Mono everywhere that face was used:
    - PROFILE;
    - every screen's key strip and captions;
    - SETTINGS values;
    - the shop preview's figures;
    - the intro's HUD text.

    Labels are set 20% larger (`LABEL_SCALE` in `phantom_chase/render.py`). The menus' shared label font is 24 instead of 22, which is as large as it can go while the longest setting value still fits its row. A decimal point in the shop's figures gets a small gap on each side, so "1.7 s" can't read as "17 s". Frames: `phantom_chase_iterations/18-label-font/after_*.png`.
  - **Check:** look around the menus. Is the size right everywhere?

- [x] **#37 ROADMAP.md still there**: DONE 24 Nov
  - **Asked:** why is ROADMAP.md still kept?
  - **Found:** it came from `.claude/worktrees/agent-a6e33423628baf5c0`, a leftover copy of the repo from my failed worktree attempt on 23 Nov. That copy was a September commit, and VS Code shows it inside the phantom_chase folder.
  - **Done:** deleted with your OK, along with its branch. No ROADMAP.md remains anywhere in the folder.

- [ ] **#38 Old files and folders still in the project folder**: NEEDS YOU (decide on yours), asked 24 Nov
  - **Asked:** "what did u even do when i asked u to delete dead code/ old files/folders". Item #34 cleared dead code in the tracked files but never audited the folder itself. That was a miss.
  - **Done:** audited every file and folder at the top level, including what git ignores.
  - Deleted as outdated:
    - `docs/superpowers/specs/2026-10-20-auto-run-holdback-design.md`: the design for the holdback work that is on hold; its plan was already removed, and nothing points to it.
    - `docs/research/2026-10-23-economy-prices.md`: price research superseded by the approved price plan (#16); nothing points to it.
    - `graphify-out/`: 22 MB, a code map generated on 24 Oct and long out of date; it is regenerated on demand.
  - Kept on purpose:
    - `results/calibration` (the balance baseline that `tools/calibration.py` and its tests read);
    - `docs/research/2026-10-22-rework-research.md` (the code cites it);
    - the tutorial design spec (the code cites it);
    - `docs/workflow.md`;
    - `.testmap` (the test selector's map);
    - `resume/` and `ipr/` (yours, never committed).
  - The caches (`__pycache__`, `.pytest_cache`, `.ruff_cache`) remake themselves: no point deleting them.
  - **Decide:**
    - `dist/` (192 MB) holds the built 1.9.0 installer and MSIX, a Store folder and an `old/` folder.
    - `build/` (25 MB) holds the PyInstaller scratch and the MSIX SDK that packaging uses.
    - Your own files: `project-guide-light-mode.pdf` (13 MB, 21 Sep), `image.png` (21 Sep) and `Blender 4.5.lnk` (a shortcut).
    - On the Desktop, beside the project: the unused IPR snapshots `phantom_chase_ipr_snapshot_6fb4657` (about 100 MB), `phantom_chase_ipr_snapshot_2c7e626` and `phantom_chase_ipr_snapshot_82a07d7`. The filing now uses `phantom_chase_ipr_snapshot_ca6f851`; keep that one.

- [ ] **#39 The professor's changes to the IPR filing (#36)**: NEEDS YOU (look, then send), asked 26 Nov
  - **Asked:**
    - Source Code: remove the roll no. column on the first page; add Dr. Amarsinh V. Vidhate as second guide.
    - Manual: no college name needed; add the HOD as second guide; on the last page, remove the roll no. and add Dr. Amarsinh Vidhate.
    - Report: delete the roll no.; add the second guide.
    - The GitHub/Drive link is left out: you'll ask ma'am whether it's needed and tell her the repo is private because the work is published.
    - Later on 26 Nov: Ms. Mahajan and Dr. Vidhate are both kept as "Guide", as she stated in her message. With the college name off the Manual, the department name comes off too.
  - **Done:** rebuilt all three PDFs in `ipr/phantom_chase_filing/` (not committed, as always). Page counts are unchanged: Report 25, Manual 36, Source 22.
    - Report and Source, page 1: the Roll No. column is gone. Ms. Neha Mahajan and Dr. Amarsinh V. Vidhate are rows 2 and 3, both as "Guide". You are "Author and Owner".
    - Manual: the college and department names are off the cover and the title page. The title page lists both guides. The last page (Acknowledgement) has no roll number, lists both guides, and thanks Dr. Vidhate as guide and Head of the Department.
    - The Report and Source still give the college as the "Address of Authors and Owners", as the example does. The professor only asked for it to come off the Manual.
  - **Check:** look at the three PDFs, then ask ma'am about the link.

- [ ] **#47 One name for the game everywhere**: NEEDS YOU (look), asked 2 Dec
  - **Asked:** the game is called "Phantom Chase: Infinite Runner" in some places and "Phantom Chase: Neural Hunter" in others. Make it the same everywhere.
  - **Done:** `a30b4d3`. The name is **Phantom Chase: Neural Hunter**, as on the window, the app's file details and all the IPR documents. "Infinite Runner Edition" was left in three places, and it is gone from all of them: the first line of `phantoms_assasin.py`, the line the game prints when it starts, and the README's heading.
    - **The IPR filing** is rebuilt from that version (snapshot `phantom_chase_ipr_snapshot_ca6f851`). Compared line by line with the PDFs before the rebuild, the only changes are those two lines in the Source Code PDF. The page counts and check results are the same.
    - **Left alone on purpose:**
      - "Phantom Chase" is the short form, used on the Store (the name reserved there), the installer, the main menu's title, the privacy page and crash reports.
      - "an infinite runner" in a sentence says what kind of game it is. It isn't a name.
    - The old snapshot `phantom_chase_ipr_snapshot_6fb4657` (about 100 MB, with its test build) isn't used any more. It's added to #38.
  - **Check:** say if you'd rather the main menu or the Store showed the full name. The Store's name is changed in Partner Center, and only you can do that.

- [ ] **#44 The characters and colour skins back in the game**: taken out again 1 Jan at your word (#93), asked 2 Dec
  - **Asked:** put the characters and skins back in the game, so the IPR filing (#43) doesn't have to say they aren't in the code or the game.
  - **Done:** the 21 Nov removal (`3d67f1a`) is undone on top of everything since. That brings back:
    - all nine characters, Stride and Spray included, with their sprite sheets and the Blender pipeline;
    - the nine colour skins;
    - the LOCKER's CHARACTERS and SKINS tabs.
  - Each feat on CHALLENGES earns its character again.
  - The result card's news says "NEW CHARACTER: COURIER, in the LOCKER" when one is earned, and "NEXT CHARACTER" otherwise.
  - Colour skins dropped from saves on 21 Nov don't come back. There was no refund then, and nothing is refunded now.
  - Tests: 2,879 selected passed. Frames checked: the LOCKER's tabs, a run as Stride, the card, CHALLENGES.
  - **Check:** the LOCKER in the game. You called Stride and Spray off-tone on 21 Nov; say if those two should stay out (the filing would drop them too).
  - **Your note, 2 Dec:** these are temporary changes to the game, made just for the IPR. We'll look at the rest of the changes later; until then, nothing more is built on them.

- [ ] **#43 IPR filing brought up to the current game, and the professor's three points**: NEEDS YOU (look, then send), asked 2 Dec
  - **Asked:** update the Manual and the other documents to the game as it is now, without removing the characters and skins part. The professor asked for three things:
    1. the complete code, from start to end;
    2. the GitHub repo link;
    3. every reference to the project being published removed from the documents and the repo, because, by her account, published works get more scrutiny.
  - You'd rather file it as a published work, and asked for my honest view on the unpublished road.
  - **Done:** rebuilt all three PDFs in `ipr/phantom_chase_filing/` (not committed, as always) from a new snapshot of the current game, `Desktop/phantom_chase_ipr_snapshot_2c7e626`. The 20 Nov snapshot and its screenshots are kept beside it.
    - **Current game:** the HUNT (a new Manual section and a Report snapshot), the painted menu city, the new game-over card, threat rings and mission badges, heals, the label font, online time sync. All 148 screenshots were re-taken from the current game.
    - **Characters and skins kept:** Manual 2.3 keeps the nine characters, their feats, the nine colour skins and all their figures. It says plainly that they were taken out on 21 Nov, pending a redesign, so they aren't in the version filed, and that its pictures come from the 20 Nov build. The LOCKER section now shows the blaster skins only, as the game has them.
    - **Point 1, complete code:** the Source Code PDF now prints every line of all 62 game files, 36,420 lines on 557 pages (1.9 MB). The tests and tools are still left out; they would add about 34,000 lines.
    - **Point 2, GitHub link:** on page 1 of the Report and the Source Code, and in Manual 3.4: https://github.com/aman09shah/phantom_chase_v3, marked "private repository; access is given on request".
    - **Point 3, published or not:** not changed, pending your decision. The Manual still says 1.8.2 was published on the Microsoft Store in October 2026, and that 1.9.0, the version filed, hasn't been released.
    - Pages now: Report 26, Manual 38, Source Code 557.
  - **Decide:** published (my recommendation, and your preference) or unpublished. Then look at the PDFs.
  - **Answered 2 Dec:** published. Also: your own address on the filing is now your home address (given in chat, kept out of this file); both guides keep the college's address.
  - **Done after your answer:** with the characters back in the game (#44), the PDFs are rebuilt from a snapshot of `6fb4657` (`Desktop/phantom_chase_ipr_snapshot_6fb4657`).
    - Every screenshot, the characters' included, was re-taken from that version.
    - The characters and skins are described as part of the game, with no "taken out" wording anywhere.
    - Page 1 of the Report and the Source Code gives each person's address: yours on one line, the college's for both guides on another. The Manual carries no addresses, as before.
    - Filed as published: the Manual keeps 1.8.2's Store publication in October 2026.
    - Pages: Report 26, Manual 37, Source Code 561 (all 63 game files, 36,663 lines).
  - **Check:** your address has no PIN code; tell me it and I'll add it. Then look at the PDFs and send them.

- [ ] **#40 IPR manual: the intro diagram says "any key skips it"**: NEEDS YOU (look), asked 27 Nov
  - **Asked:** you caught it in the manual's flow diagram. In the filed version, the intro plays in full the first time. After that, only Enter, Space, or A or START on a controller skip it, not any key.
  - **Done:** rebuilt the PDFs (not committed).
    - The diagram's box now says "Intro (skippable after the first time)". The keys didn't fit in the box.
    - Manual §5.1 (page 19) names the keys in its text.
    - The Report's intro text (page 10) already named Enter, Space and A, but it left out START; it's added.
  - **Check:** page 19 of the manual.

- [ ] **#41 Installer of the latest version, to send to friends**: NEEDS YOU (send it, and hear back), asked 27 Nov
  - **Asked:** an installer build of the latest version, to send to friends.
  - **Done:** `dist/PhantomChase-1.9.0-setup.exe` (29 MB, 27 Nov), built from `69abe0a`, with the new menu background. The 13 Nov installer moved to `dist/old/PhantomChase-1.9.0-setup-2026-11-13.exe`.
    - The full release run before the build: 2922 passed, 2 failed. Neither stops a build for friends:
      - `test_holdback_worth`, red since 18 Nov (#25);
      - the Store screenshot moments, which are re-timed only before a Store update (#17).
    - The packaged game ran for 12 s with a throwaway save folder and didn't crash.
  - **Check:** send it. Your friends will see Windows' "unrecognised app" warning, because the installer isn't signed. Pass on anything they report.

- [ ] **#42 Playing as the Phantom is flawed**: IN PROGRESS as #60 (you played the rebuild below: "very flat and bad"; it is taken out), noted 30 Nov
  - **Your note:** "playing w phantom is really flawed and seems poorly designed, not nearly on par w playing as droid. needs a major rework/redesign/reengineering."
  - This covers the HUNT mode (#6) and the Phantom's side of versus.
  - **Done: a diagnosis** (no code changed). Hunts were played headlessly, 3 rounds each, with five kinds of Phantom player against EASY, NORMAL and HARD runners. Frames and numbers are in `phantom_chase_iterations/20-phantom-play/diagnosis/`.
    1. **The screen isn't yours.** The camera follows the lead runner, and the Phantom is held at the left edge. A player who runs, sprints and pounces spends 75–96% of the round pinned there, a median 740 px behind, and catches 0–3 runners in three rounds.
    2. **The body can't do the job.** Running and pouncing never close that gap. The only thing that does is the blink, cast with a second cursor (the Eye) on I J K L while the body runs on the arrows. That is two-handed aiming on one keyboard.
    3. **No skill curve.** Better play doesn't catch more. Against NORMAL runners, the game's own Phantom bot caught 1 on EASY, 35 on NORMAL and 1 on HARD. The results are luck.
    4. **Nothing to read, nothing to lose.** The Phantom has a hard floor (pits can't take it) and nothing on the street hurts it. The droid's whole game is reading the street; the Phantom's isn't.
    5. **It isn't the Phantom players know.** The Phantom you run from has rage, stealth, Phase Shift and shots, and it calls in the Cyber Gun and the Heli. The one you play has walls, strikes and blinks.
    6. **The HUD is about the runners.** Their pips and kits fill the top; your Dread is a thin strip in the corner.
  - **Proposed direction** (not built: it needs your OK):
    - Give the Phantom its own camera in HUNT, so the runners flee ahead of it and one that gets away off the right edge escapes.
    - Give it its known moves on single buttons, aimed by where it's facing (rage burst, stealth, Phase Shift dive, a charged shot), with no second cursor.
    - Give it stakes: the street blocks and trips it too.
    - Tune it so better play catches more.
    - Versus then takes the same Phantom.
  - **25 Dec:** you said go on this direction. **Built in HUNT**, for you to play. Versus is unchanged; it follows once you like this one.
    - **The screen is yours.** The camera follows the Phantom, with the runners ahead. One who leaves the screen got away and scores nothing. Only your catches score.
    - **Five moves, one button each:** pounce (Shift), a charged shot that slows (F), rage through walls (B), a dive under the street (Q, held), stealth (Down). The second cursor is gone. Every catch brings all five back.
    - **The street counts.** Walls stop you, pits and spikes cost you time. A runner's bolt staggers you for a third of a second, then you have two seconds' grace.
    - **On screen:** your moves and their buttons along the top, brackets round a runner your pounce would reach, a column over a dive that lights up when it would hit, GETTING AWAY under a runner near the edge.
    - **Better play now catches more.** Bot players with 2 NORMAL runners, average of 4 rounds: doing nothing 0, a beginner 1.2, a decent player 4.0, a strong one 8.8. It was 1 / 35 / 1.
    - Fixed on the way: with two runners, a dive could catch the wrong one.
    - Frames and numbers: `phantom_chase_iterations/22-hunt-rebuild/`.
  - **Check:** play PLAY > HUNT a few times, on EASY and NORMAL. Is it fun? Are five moves too many? Is NORMAL too hard at first?
  - **Not done yet:** versus, and LEARN THE PHANTOM, which still teaches the versus moves (its card now says so). HUNT teaches its own on the opening screen.

- [ ] **#2 Cha-ching on purchases**: NEEDS YOU (listen), asked 23 Nov
  - **Asked:** a cha-ching sound when anything is bought or upgraded in the shop.
  - **Done:** `99ce915`. It's a till: a lever clack with coins rattling, then a small bell struck twice. It replaced the power-up chirp. I only checked its waveform; I can't hear it.
  - **Check:** buy something in the shop. Is it the right sound and the right volume?

- [ ] **#3 Health power-up too rare**: NEEDS YOU (play), asked 23 Nov
  - **Asked:** you never saw a health power-up in a run, not even after a revive.
  - **Done:** `5005ef0`.
    - **Before:** it only came when you were under half health, and then 1 time in 25.
    - **Now:** once you're down a pip, one comes every 14 stretches of street, about every 25 s at the start of a run.
    - **Bots:** 9 heals in 15 runs became 28, and every run got one.
  - **Check:** play a few runs. Is it now too often, too rare, or right?

- [ ] **#4 Game-over card, too much text**: NEEDS YOU (look), asked 23 Nov
  - **Asked:** too much text; it makes the end of a run less interesting. Reduce it and organise it.
  - **Done:** `ae26193`. The card now has:
    - the score, large, with your best (or NEW BEST);
    - the sum as one row of figures;
    - what ended the run;
    - one news line: a rank, a feat or a mission done, else what your coins are for;
    - the buttons.

    The missions panel is gone from the card (it's on CHALLENGES), and the Hunter's panel is now a single line. Frames: `phantom_chase_iterations/16-game-over-card/round-1`.
  - **Check:** die a few times. Is anything missing, or still too much?

- [ ] **#5 Online lag**: NEEDS YOU (test online), asked 16 Nov, answered 23 Nov
  - **Asked:** heavy lag at times. You played once, probably on the same internet, with two players.
  - **Done:** `8d1b6fe`. The two machines never re-synced: once one dropped frames, the other ran at the rollback limit for the rest of the match, so the other player jumped about and the game froze. Now the machine that's ahead waits a frame now and then until they're level. On a simulated connection with one machine hitching, freezes went from 40 to 0 and frames re-run from 476 to 22.
  - **Check:** play online with a friend. Does it still stutter?

- [ ] **#6 HUNT mode (play as the Phantom)**: NEEDS YOU (play when you can), asked 15 Nov
  - **Done:** `30e2416`. PLAY has a RUN / HUNT switch. In HUNT you're the Phantom against 1 to 3 bot runners for 75 s, a caught runner comes back a second later, and each catch scores 100 plus up to 100 for a quick one.
  - **Check:** play it. Three questions:
    - Should a runner who falls off the edge, or runs out of pips, count as a catch?
    - Should the hunt pay coins?
    - Is the scoring right?

- [ ] **#7 Daily Run: keep or remove?**: kept, with one counted try (#78), to be played, asked 16 Nov
  - **Done:** a review.
    - **Use:** you played it 6 times in about 150 runs, and the streak never passed 1.
    - **The problem:** with no server, "the same level for everyone" can't be compared, and friend challenges already do the same.
  - **Decide:** I recommend keeping it, adding "SEND TODAY'S RUN" as a challenge code and dropping "In development" (about half a day). The alternative is removing it (about an hour).

- [ ] **#8 PvP: missing threats and blaster skins**: NEEDS YOU (decide), found 23 Nov
  - **Found:** while checking PvP against the current mechanics (the set-piece bug is fixed: #20).
  - **Decide:**
    - The Cyber Gun and Heli Bomber never appear in versus. Add them?
    - Versus ignores your blaster skin, so everyone fires plasma. Show each player's own skin?

- [x] **#9 dist/ and build/ folders**: merged into #38 on 24 Nov. A correction to what I said on 23 Nov: `build/` isn't only scratch; it also holds the MSIX SDK that packaging uses.

- [ ] **#10 PvP HUD readability**: NEEDS YOU (look), asked 15 Nov
  - **Done:** `94c43ac`.
    - Each bar is labelled.
    - Moves are shown as chips that fill as they recharge.
    - Each card shows how its player scores, with a +1 pop.
    - Each player's colour is on a badge.

    Frames: `phantom_chase_iterations/15-pvp-hud/round-1`.
  - **Check:** play a local versus round.

- [ ] **#11 Wall Breaker (dash level 4)**: NEEDS YOU (play), asked 15 Nov
  - **Done:** `60885e4`. A level-4 dash smashes plain street walls, but not bulkheads.
  - **Check:** buy it (F10, EVERY UPGRADE) and dash into walls.

- [ ] **#12 Speed power-up ease and dash blink**: NEEDS YOU (play), asked 21 Nov
  - **Done:**
    - `1990ab9`: the speed boost now eases in over 1 s; it was "abruptly fast".
    - `e3b3062`: a dash no longer makes the droid blink off the screen.
  - **Check:** whether both feel right.

- [ ] **#13 Hunter on HARD**: NEEDS YOU (keep playing), 23 Nov
  - **Your note:** "feels difficult, like it should". You'll keep playing and tell me if it needs anything. Nothing changed.

## In progress

- [ ] **#14 Menu background redesign**: NEEDS YOU (look in the game), merged 25 Nov
  - **Asked:** the chase-into-run transition didn't work because the mode screen sits between them. Improve the menu background instead.
    - Judge it with a critic on relevance, quality and animation; accept at 8/10 or more.
    - Blender or any tool is allowed.
    - Added 24 Nov: if the critic scores it really low, research how to design it, how popular games design their menus, and take references (my call).
    - Added 24 Nov: shut the laptop down when this is done.
    - Added 24 Nov: since round 1 scored close, the bar is now 9: an average of 9 or more, with no axis under 8.
  - **Doing:**
    - Round 1 built (`cf90689`, `2bceba9`, `08f5971` on `menu-bg`): a painted city with four bands fading into a magenta haze, a moon, a train, cars, and billboards of the Phantom's eyes. The critic scored it 7.8 and it failed: animation 7.5 and readability 7.5, the other three 8.0. That's close, so no research round was needed; round 2 is being built from the critic's notes.
    - Round 2 added the "hunt beat": every 8–12 s the Phantom surges, its eyes flare on the billboards, and on alternate beats a red searchlight sweeps from the spire and throws a giant shadow. It also brought a cooler sky and a crafted moon. A fresh critic scored it 7.9 against the 9 bar: the plain surge doesn't read, the shadow is physically wrong and pops, billboard frames are left empty, the storefronts look like placeholders, and the beam is banded. The critic also had the darker page dim (185→195) reverted, because it darkened the pause too. Round 3 is being built.
    - Round 3 (`97f561f`) brought the surge to one body length with a red road flash, a soft searchlight that holds on the droid, varied shopfronts, no empty billboard frames, and the pause back to how it was. It scored 8.3. Open problems: the silhouettes aren't truly black, there's a pink smear behind the droid, billboards sit under the page text, the plain surge's landing is weak, the moon still pulls the eye, and one tower has a window blob. Round 4 is being built.
    - Round 4 (`1b33893`) made the silhouettes truly black with a red rim, fixed the smear and the window blob, gave the plain surge a burst and wake plus sky rings, veiled the moon between beats, and dimmed billboards on pages. It scored 8.5. Open problems: the half-lit figure shows as a see-through ghost for a frame, the shadows are mushy, the sky rings read as HUD, the moon veil is weak, billboards and drones still sit under page text, pale rectangles stand on the street, a train crosses a surge, and the Phantom's flared eyes are flat discs. Round 5, the last, is being built.
    - Added 25 Nov: Aman asked to see the latest round in the game so they can review it once. Round 5 (`339cee2`) is opened from the `phantom_chase_menu_bg` folder (`python phantoms_assasin.py`), with the same save as a normal dev run. Main is untouched until Aman decides.
    - Added 25 Nov (Aman, with a screenshot of the menu chase): improve the picture quality, the droid especially. On the menu it looks pixelated and soft next to the crisp Phantom.
      - Done in `155d7ba`: the droid is drawn at its menu size instead of being scaled up 1.75×, and the Phantom is re-drawn at 2×.
    - Added 25 Nov (Aman, after seeing round 5 in the game): "looks quite nice, interested to see how u improve on it further". Keep improving past round 5, on the critic's notes.
    - Round 5 scored 8.6. Open problems:
      - cyan streaks cross the Phantom's face at the peak;
      - the Phantom flickers black and red twice as the light goes out;
      - the spire and moon sit behind HARD and NORMAL on the PLAY page;
      - grey domes at the figures' feet;
      - the moon's veil edge is blocky;
      - the lens glow is banded;
      - the red billboard pulls the eye in calm stretches;
      - a ghost tagline at the hand-off;
      - the scanline overlay stripes unevenly at 1080p.
      Round 6 is being built.
    - Added 25 Nov (Aman): "let me see round wise results from now on". Round 5 is good as it is, but Aman wants to see how far it improves. After each round:
      - open it in the game;
      - update `phantom_chase_iterations/19-menu-background/progression.png` (a row per round, with the score);
      - report the score and what changed.
    - Round 6 (`0b27f39`, `e002879`) scored 8.5. A fresh critic each round moves the score by about ±0.2, so rounds 4–6 sit level at 8.5–8.6.
      - **Fixed:** the streaks across the Phantom, the light-out flicker, the moon and spire behind the PLAY row, the grey domes, the banded lens glow, the board's pull between beats. The scanlines are dropped, which the critic agreed looks better, and the menu now draws faster than main.
      - **Left:** stair-stepped shadows, the moon reveal reading as a phase change, a scribbly ring, an earlier tagline ghost, and pixel-art eye boards.
      - **Not done, Aman's call:** the critic marked the Phantom's flat red style down as placeholder-looking. That's character art, which is on hold, so it's left alone.
      - Round 7 is being built.
    - Added 25 Nov (Aman): stop after round 7. After it is scored, Aman picks a round to merge (or none).
    - Round 7 (`0d5a7a9`, the final round) scored 8.7, the highest of the seven but under the 9 bar.
      - **Fixed:** the shadows have smooth edges, the ring is three arcs off the moon, there's no tagline ghost, the eye boards are clean with slit eyes, and there's no grey ring under the droid.
      - **Left:** the droid's shadow reads as a mitten, the moon reveal is a fade rather than cloud drifting off, the cloud is partly airbrushed, and the Phantom's trail looks like stacked coins.
      - **Critic's verdict:** "a different class of menu from the old one".
      - The scores by round are on `progression.png`.
  - **Check:** pick which round to merge into the game: 7 (recommended), an earlier one, or none. Merging means a rebase onto main, then a batch run and a push.
    - Aman, 25 Nov: "go ahead w r7". Merged: `menu-bg` rebased onto main with no conflicts and fast-forwarded (12 commits, up to `6fac088`).
      - **Batch:** 2889 passed. The known holdback test failed. `test_snapshot` also missed its 2 ms limit at 2.00 ms, with the laptop loaded (the batch took 8 min against the usual 2); it passed alone.
      - The menu code is identical to what the critic judged.
    - An Opus builder works on branch `menu-bg`, in the folder `phantom_chase_menu_bg`.
    - A fresh critic scores each round on five axes: relevance to the game, visual quality and composition, animation (must reach 8), menu readability and technical polish. The average must be 8 or more, with nothing under 6.
    - Only a passing round is merged to main.
    - Every round's frames go to `phantom_chase_iterations/19-menu-background/round-N`.
  - **Check:** when it passes, you'll get the frames and the scorecard.

## Queued

- [ ] **#15 Visuals group 2**: QUEUED, asked 16 Nov ("group-wise as before, then decide what to keep or remove")
  - One commit per item, like group 1; then you keep or drop each one:
    - coins fly into the counter;
    - icons on the DASH, BREAKTHROUGH and REVERSAL plates;
    - threat warnings as filling rings;
    - a mission-complete badge that flies to the corner;
    - an icon for what ended the run on the result card;
    - the next shop item's icon with a coin bar;
    - Phantom heads on the difficulty buttons;
    - a rank badge in place of PROFILE's header line;
    - toggle switches and volume sliders in SETTINGS.
  - Main menu row icons wait for #14.
  - **Done so far** (sheets in `phantom_chase_iterations/visuals-group2/`, notes in its notes.md):
    - ~~Coins fly into the counter~~: DROPPED 28 Nov at your word after playing it ("so distracting, pointless and bad"): in a runner the eyes belong on the street, and it pulled them to the corner on every coin. Reverted; the "+1" along the coin plate is back.
    - Marks on the DASH, BREAKTHROUGH and REVERSAL plates: chevrons, a bulkhead breaking, a U-turn; each in the plate's lettering colour.
    - Threat warnings as filling rings: the bomb and the Cyber Gun fill a ring, orange to red, as they come; their name and seconds (or charge) sit on a tab under it.
    - Mission-complete badge: a medal, the mission and its coins pop in, then the medal flies to a row under the status strip and stays for the run (a rank gained: yellow, with chevrons).
    - What ended the run, as a badge on the result card: one for each of the seven causes, before its line.
    - Switches and volume sliders in SETTINGS (1 Jan): SOUND and FLASH EFFECTS are switches; MUSIC and EFFECTS are sliders you can drag with the mouse, in steps of 10 where
      they moved by 25.
  - **Left:** the next shop item with a coin bar, Phantom heads on the difficulty buttons, a rank badge on PROFILE, icons on the main menu's rows.
  - **Check:** the switches and sliders are kept (you, 1 Jan). Keep or drop each of the others done.

- [ ] **#16 Shop prices**: QUEUED, LAST, approved 19 Nov
  - **Approved:**
    - the first upgrade costs 1,200;
    - skins cost 2.5 times as much;
    - Score Multiplier is removed and refunded once;
    - Spare Pip and Spare Revive appear only once Armour or Revival Potion is maxed.
  - **Plan:** `phantom_chase_iterations/11-shop-prices/proposal.md`. Built after every other change.

- [ ] **#17 Store screenshots**: QUEUED, before the next Store update
  - Regenerate them with `tools/store_art.py`; the moments they capture have moved. This is release work, not development.

## Parked (on your word)

- [ ] **#18 Voice chat with a mic on/off button**: PARKED, asked 16 Nov, you said "later" on 23 Nov
  - **Found:** no voice code exists, so this means building voice chat first, about half a day to a day.
  - The Store package would need the microphone capability, and the privacy policy would need a line about voice.

- [ ] **#19 Characters**: PARKED, on hold since 21 Nov, until you ask.
- [ ] **#36 IPR copyright filing**: PARKED, sent to the professor 23 Nov. Waiting for her changes; rebuild with `python ipr/phantom_chase_filing/build_filing.py`.

## Older open items (from before this list): keep or drop?

These were raised before 23 Nov and never closed. Tell me which to keep, and they move up into
the right section.

- [ ] **#21** Newcomer ease on hazards: a first run lasts about 78 s, and the target was 2 minutes.
- [ ] **#22** The Rookie and the Hunter react to traps; then retrain the Hunter with traps in the world.
- [ ] **#23** Tutorial: you said a change made it "worse" (29 Oct), and the cause was never pinned down. My read is that the slow-motion pace teaches the wrong timings.
- [ ] **#24** Catch-up: a 1 s stun brings the Phantom back 0.68 s after the stun ends. Is that OK?
- [ ] **#25** The holdback slow test: the Rookie comes for a perfect dash without being waited for. It has been red since 18 Nov.
- [ ] **#26** Phase Shift while the runner is on rooftops: a design call, for example no Phase Shift then.
- [ ] **#27** Menu colour options: you wanted to change them, and I asked what bothered you.
- [ ] **#29** Revival Potion: now #119.
- [ ] **#30** A diminishing-stun rule, so the Phantom can't be stun-locked from every source.
- [ ] **#31** Catch-up music: a build-up as a stunned Phantom closes in from off screen. This is for a sound rework.
- [ ] **#32** PvP: the bot Phantom's levels play too alike.
- [ ] **#33** The game's hook: you were thinking about it.

## Done

- [x] **#93 Take the current characters and colour skins out of the game**: DONE 1 Jan
  - Asked: scrap all of the current ones; they were only put in for the copyright build (#44).
  - Done (this commit): the nine characters, the nine colour skins, their pictures and the tools that made them are gone, and the LOCKER has the blaster
    looks only. The droid stays as the runner until a new design is picked (#92). The nine feats stay on CHALLENGES. A save that wore one is the droid again.
  - They are still in the version the filing describes, `a30b4d3`, which stays in the history on GitHub.
  - The filing was already sent (said 1 Jan). Someone who opens its link sees today's game; the filed version is in the history.

- [x] **#83 Big update: redesign the Cyber Gun, the Heli Bomber and the background and landscape, in all modes**: the cities are done ("fantastic"); all liked: the cities, the Cyber Gun, the bomb and the Heli Bomber, said 1 Jan
  - Asked: noted for a big update. The main menu's background could be the inspiration. Follows from what #84 finds.
  - Said 31 Dec: go ahead; "I'll only know if it's good when I see it". So one district is built first, in the game, to be seen.
  - Done (this commit): Neon Row, the first 300 m of every run, has a painted city like the main menu's in place of the boxes.
    - It is in RUN, HUNT and VERSUS, and behind the pause.
    - Four rows of towers at different distances, with lit windows, neon signs, blinking roof lights and a few far cars. The same city by night and by
      day, and it turns from one to the other as you run.
    - No darker than before, by night or by day (a test holds that). Under the street it stays dark, so a pit still looks like a pit.
    - The droid, the Phantom, ledges, coins and every trap are as they were. A few white and grey words over the bright day sky got a dark edge or a
      lighter grey so they can be read.
    - At 300 m it fades into The Stacks, which still has the old look, so both can be compared in one run.
    - You still see The Stacks' water towers coming up ahead before you reach it.
    - Timed in real runs at full-screen size: Neon Row now takes less time to draw than the old look did. The first try dropped frames as the sun moved
      and at the 300 m fade; both are fixed.
    - `tools/make_run_city.py` paints it; the pictures add 0.9 MB to the game.
  - Said 31 Dec, having seen Neon Row: "looks pretty impressive, go ahead with the rest."
  - Done (this commit): the other four, each built its own way and not Neon Row in new colours. All by night and by day, in RUN, HUNT and VERSUS.
    - **The Stacks:** homes piled on homes, with water tanks, aerials, washing and strings of lamps, under a pink and purple sky.
    - **The Foundry:** sawtooth halls, chimneys with smoke, tanks and cranes, lit orange from the furnaces.
    - **Skyway:** slim glass towers with decks round them, and a road hung from cables, in open blue.
    - **Blackout:** broken towers you can see the sky through, dead signs, and a few green lamps still on.
    - **Where two districts meet**, the next one's towers now come up among the last one's before you get there, then the sky turns. No building is cut in two.
    - All five are brighter than the old look was, by night and by day (a test holds that). The old box city is gone.
    - Timed in real runs at your screen's size: about 7 ms a frame, and 12 ms while one sky turns into the next, of the 16.7 there are. The city takes up to
      275 MB of memory there, near a border, where two are held.
  - Done (this commit): **the Cyber Gun and the Heli Bomber**, modelled in 3D in Blender and turned into pictures. In RUN and HUNT; VERSUS has the Heli Bomber.
    - **The Cyber Gun** is a rail cannon at the edge of the screen. As it charges its rails part and light up from the back, its fins open, and it turns from
      violet to red. A shot throws it back.
    - **The Heli Bomber** is an armoured helicopter. Its belly opens 0.7 s before a bomb drops, so you can see one coming.
    - **The bomb** is a real bomb that tips over as it falls, and **the blast** is fire and smoke in place of flat orange circles.
    - What they do has not changed: same timing, same damage, same reach. The marks on the street are the same too.
    - They add about 1 ms to a frame at your screen's size, and 1.4 MB to the game. `tools/threats/make.py` rebuilds them.
  - Said, having seen them: the cities "look fantastic". The Heli Bomber and the Cyber Gun are "okay. They seem a little too much. Maybe try something
    different. We'll keep this one as a draft."
  - Done (this commit): **a second design, much plainer**, shaded in flat steps with a dark outline, the way the droid and the characters are drawn.
    - **The Cyber Gun** is an eye in the air: a dark ball, one lens, one ring. As it charges the ring comes forward, closes on the lens and turns from violet to red.
    - **The Heli Bomber** is a small dark helicopter with one red light. Its belly glows red just before a bomb.
    - The blast is as it was. The first design is kept, with its source, in `phantom_chase_iterations/31-cyber-gun-heli-bomber/draft-1-source`.
  - Said, having seen it, 1 Jan: the Cyber Gun is good, and so is the bomb. The Heli Bomber looks like a plain, fun, cartoon helicopter, not a chopper that
    drops bombs. (That neither is noticed in a run is #91.)
  - Done (this commit): **a third Heli Bomber**, a gunship in the same plain drawn look: two canopies in steps, a gun under its nose, bombs with red rings hanging
    under its wings, a swept tail. The bay in its belly opens on a red light 0.7 s before a bomb, as before. What it does has not changed.
  - The second one is kept, with its source, in `phantom_chase_iterations/36-heli-bomber/second`.
  - Said, 1 Jan: the helicopter is good.

- [x] **#45 All three IPR documents ready to submit**: DONE, you said on 1 Jan that the filing was sent; asked 2 Dec
  - **Asked:** the PIN code goes on your address. The Manual looked poorly formatted last time. Do a very thorough check of all three documents (Report, Manual, Source Code), so they're ready to submit with no errors at all.
  - **Done** (the PDFs are not committed, as always). Pages now: Report 26, Manual 33, Source Code 561.
    - **Address:** yours is the home address you gave, now with its PIN code (kept in ipr/ only). Page 1 of the Report and the Source Code gives the addresses as a table: your row, and one row for both guides with the college's address.
    - **What made the Manual look bad, fixed:**
      - A table's caption held the whole table to it, so long tables jumped to the next page and left half a page empty.
      - Each figure went to the next page whole.
      - Headings were glued to what followed.

      Tables now break across pages with their header repeated. Figures shrink a little to fit the page they're on. A heading never sits alone at the bottom of a page. The Manual went from 37 pages to 33.
    - **Screenshots re-taken:**
      - The first-run tips were covering the street in the run shots. They're gone.
      - The game-over card was missing its cause line. It now shows the cause and its badge.
      - PROFILE's charts were caught before they had grown in.
      - The "worn looks" strip is cropped closer to the runner.
    - **Text fixes:**
      - the Hunter's card line is "THE HUNTER READ", as the game has it;
      - the Storage figure is measured: about 80 MB for the game with the characters back;
      - the data-flow diagram's arc no longer runs off the top;
      - "Hardware Requirements" now matches "Software Requirements";
      - the doubled brackets in page 1's language line are gone.
    - **Fonts:** every font is now embedded, Times and Arial included, so the PDFs look the same on any computer.
    - **Checked by script:**
      - All 89 entries in the Manual's contents, list of figures and list of tables point to the right page.
      - Every figure and table number cited in the text exists.
      - No text runs off a page or overlaps other text.
      - No leftover template braces.
      - Of the 806 words that appear only once or twice, none is misspelt.
      - The Source Code PDF was read back and compared with the code, line by line, indentation included: all 63 files and 36,663 lines match exactly, in order.
    - **Read by eye:** every page of the Report and the Manual, and pages 1, 2, 3 and 561 of the Source Code.
  - **Your notes, 2 Dec (after skimming them):** you're making the repo public, so the "access is given on request" line comes off. Move the Report's novelty section wholly onto the next page; its heading sat alone at the foot of page 25. The rest looked fine.
    - **Done:** the line is gone from the Report, the Source Code and the Manual. The repository link now stands on its own. The novelty section starts on a fresh page (page 26) with all its points; page 25 ends after the versus figure. Page counts are unchanged, and the Manual's contents page numbers were checked again: all correct.

- [x] **#46 The institute's NOC for the IPR filing**: DONE, sent with the filing (#45); asked 2 Dec
  - **Asked:** you added an institute NOC reference document given by the professor. Make the changes in it for our project.
  - **Done:** `ipr/phantom_chase_filing/Institute_NOC_Phantom_Chase.docx`, with a PDF copy beside it. The reference is untouched. The layout, wording and signature block are the reference's own. Changed:
    - **The work:** "PHANTOM CHASE: NEURAL HUNTER" (it was another team's project).
    - **Department:** Computer Science and Business Systems (it was Computer Engineering).
    - **People:** as the filing names them. You: Student, Author and Owner. Ms. Neha Mahajan (her surname added) and Dr. Amarsinh V. Vidhate: Faculty, Guide. Their columns now line up with tab stops; before, runs of spaces left them ragged.
    - **The sentences:** "developed by the following student, under the guidance of the following faculty", and "in favor of the above applicant, who has developed the software under the guidance of the above faculty". The reference had several applicants.
    - **Dates:** the reference's date (18/09/2026) is removed. Both date lines are left blank for the office to fill in, as its "Dated:" line already was.
  - **Check:** get it signed. You said on 2 Dec to keep the guides as "Guide".

- [x] **#88 LEARN THE PHANTOM: walking under a trap counted as jumping it**: DONE, found 31 Dec
  - **Found** by a test, as the cities went in: on about one street in six the droid's trap landed up on a ledge, and going under it passed the lesson.
  - **Done** (this commit): only a trap you could have run into counts; another is thrown. Nothing to check.

- [x] **#80 A pause or a slow-down as the droid's Reversal hits**: DONE, said 31 Dec
  - Asked: the change is very abrupt; a light pause, a slow-down or something like it.
  - Done (this commit): you see it coming, and then you get time to take it in.
    1. The droid gathers itself for 0.6 s: gold rings draw in on it, IT IS TURNING ON YOU, and a sound. STEALTH, or getting away from it, calls it off.
    2. It turns: the world stops for 0.4 s, with REVERSAL and what to do.
    3. Everything comes back from slow motion to full speed over about a second. A button pressed meanwhile is kept.
  - Said 31 Dec: the pause was not noticed. Aman will say once it has been.
  - Said 31 Dec, after more play: "the reversal pause is okay now."

- [x] **#86 In the chase, the droid's perfect dash stunned the Phantom while it was under the street**: DONE, said 31 Dec
  - Asked: fix it there too (it was fixed in HUNT only, #79).
  - Done (5ef9395): nothing reaches the Phantom under the street now, in any mode. The same dash still staggers it once it is up.

- [x] **#51 "Out of memory" crash on pause**: DONE, found 25 Dec
  - **Found:** your crash of 28 Nov, pausing 3 s into a run. Two causes: NumPy reserved about 640 MB at launch, and the pause menu loaded the whole main-menu city for an effect nobody could see.
  - **Done:** the game starts at 154 MB of memory where it was 795 MB, and a paused run takes 287 MB. Pausing no longer loads the city.
    - Your other crash report (11 Nov, leaving an online lobby) was already fixed.

- [x] **#52 Enter does nothing on the main menu and on pause**: DONE, found 25 Dec
  - **Found:** PLAY looked selected, but no row was until an arrow key was pressed.
  - **Done:** PLAY is highlighted when the menu appears, and Enter (A on a pad) takes it. Every pause starts on RESUME, the tutorial's too, wherever the last one was left.

- [x] **#20 PvP brought up to date with the current mechanics**: 23 Nov, `9463f25`. Scripted set pieces no longer hit a Phantom a person controls; the ambush had been throwing it about 1,500 px. Nothing to check. The findings are in #8.
- [x] **#34 Dead code and outdated files cleared**: 23 Nov, `f1aa61d` and `389ce53`. The golden frames are identical before and after. Nothing to check.
- [x] **#35 Menu chase flowing into the run**: built in `5cf4104`, then taken out in `630923c` at your word; it became #14.
