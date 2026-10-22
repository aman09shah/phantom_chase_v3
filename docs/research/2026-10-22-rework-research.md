# Rework research: HUD, combo, economy, characters, jetpack, trap

2026-10-22. Written for Aman, ahead of the major rework that the next Store release will be.
What the game's own data says comes first, then what other games do (with sources), then
proposals. Every proposal is a starting point to play and tune, not a final decision.

---

## 1. What the numbers say

From Aman's own runs (`phantom_chase_runs.jsonl`, 11 runs of 20 s or more) and `phantom_chase/tuning.py`:

| | |
|---|---|
| Coins per run (median) | **667** (max 1,556) |
| Coins per minute (median) | **134** |
| Every upgrade in the shop, all levels | **2,965** coins, so about **4-5 good runs** |
| All 9 skins | 6,100 coins |
| All 3 perks | 3,300 coins |
| Runs where the best combo covered at least 90% of every coin collected | **7 of 11** |

**Why the combo never breaks:**
- A missed coin starts a 4.5 s clock (`COMBO_GRACE_FRAMES = 270`), and any coin inside it keeps the combo. Coins are dense enough that the clock almost never runs out.
- Getting hit by the Phantom, spikes or a bomb does not touch the combo.
- The multiplier tops out at ×3 after 20 coins (`COMBO_STEP = 10`, `COMBO_MAX_MULT = 3`). A combo of 1,000 pays exactly what a combo of 20 does, so the big number means nothing.

**Why the shop empties fast:** upgrade prices rise in small steps (75, 150, 250, 400) while income per
run is in the hundreds. The game's own comment says the shop was sized against "320 a run". At full speed a run now earns about twice that.

---

## 2. HUD

### What is there now
- **Left:** integrity pips as outlined boxes, two unlabelled 3 px lines (dash and Breakthrough recharge), and the mode name.
- **Centre:** distance, with the score beneath.
- **Right:** the coin count with an icon jammed into its first digit, the combo text and its bar, then the active effects as plain text ("SHIELD 6s", "SPEED 4s").

Nothing has a backing, an icon or motion. Aman's play-test confirms it: the right side is ignored, the left is glanced at but plain.

### What the references say
- **Readability comes from shape, contrast and change, not detail.** Research on glanceable
  peripheral displays names change detection, colour, shape and complexity as the levers for
  information read out of the corner of the eye ([Berkeley, Matthews 2007](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2007/EECS-2007-56.html)).
  The HUD is a car dashboard read in peripheral vision ([RocketBrush](https://rocketbrush.com/blog/designing-practical-and-pretty-hud-in-video-games)).
- **Fixed places, fixed formats.** Players learn where things are, and moving them needs a reason
  ([bugnet: readable HUD](https://bugnet.io/blog/how-to-design-a-readable-hud)).
- **Only what earns its place.** Every element competes for attention ([Inlingo](https://inlingogames.com/blog/how-to-create-a-hud/)).
- **Judge it at real size**, not zoomed in ([Wayline](https://www.wayline.io/learn/game-ui-art/0)).
- **Flashing:** stay under 3 flashes a second, and be careful with saturated red flashes.
- **Reference library:** the [Game UI Database](https://www.gameuidatabase.com/) holds 55,000+ HUD screens, filterable by
  element ([Creative Bloq](https://creativebloq.com/3d/video-game-design/game-ui-database-20-is-the-ultimate-free-reference-tool-for-game-designers)).
  Look there at Hades, Dead Cells, Hi-Fi Rush, Neon White, Sonic Mania and Katana Zero.
- **Neon White** builds everything around clarity and "zero ambiguity", and its resources (cards) are always
  readable at a glance ([Giant Bomb review](https://www.giantbomb.com/reviews/neon-white-review/1900-801/)).
- **Jetpack Joyride:** coins are the real score and distance is secondary
  ([Pixel Poppers](https://pixelpoppers.com/review/jetpack-joyride/)), so its coin counter is never an afterthought.

### Proposal
Three clusters that stay where they are, each on a dark translucent **plate**. Only the plates are dark: the
background is never dimmed (settled design).

- **Left plate, "the droid's status":**
  - A small portrait chip of the current character.
  - Integrity as one segmented bar, with damage flashing the lost segment.
  - Dash and Breakthrough as two **labelled gauges with their key glyphs** (radial or chunky
    segmented), with a glow while Holdback speeds them up.
  - The trap charge and, later, jetpack fuel each get a slot here.
  - Mode tag and revives move under the plate in small type.
- **Centre:** distance stays big. The score sits beneath it, ticking up with a short roll.
- **Right plate, "the run's loot":**
  - A coin badge, with the icon and the number aligned on one baseline and a "+1" that flies in on each pickup.
  - The combo as a **multiplier badge** (×2, ×3…) with a draining ring for its clock.
  - Active effects as **icon chips with radial countdowns**, not lines of text.
- **Motion carries the meaning.** A value that changes pulses once, then settles. A gauge that fills
  gives a small "ready" pop. That is what the eye catches at speed.

Next step: render 2-3 versions of each plate as one contact sheet and pick together, before anything is built in.

---

## 3. Combo rework

### What other games do
- **Tony Hawk's Pro Skater:** bailing forfeits the whole combo, while landing cleanly ends it and pays it.
  In the first game the combo window shrinks over time, so tricks have to be chained quickly
  ([Gfinity](https://www.gfinityesports.com/article/tony-hawks-pro-skater-1-2-remake-remaster-manual-how-to-guide),
  [StrategyWiki](https://strategywiki.org/wiki/Tony_Hawk%27s_Pro_Skater/Gameplay)).
- **Style meters** (Ultrakill, Devil May Cry): the meter drains every second, and faster the higher the rank
  (Ultrakill: 15 points a second times 1×…8×). They reward variety and punish repeating one move
  ([Ultrakill wiki](https://ultrakill.fandom.com/wiki/Style_Index),
  [Death of a Wish](https://www.gamedeveloper.com/design/style-meters-and-play-aesthetics-in-death-of-a-wish),
  [Giant Bomb: Style Meter](https://giantbomb.com/wiki/Concepts/Style_Meter)).

### Proposal
1. **A hit breaks the combo.** The Phantom, spikes, a bomb and the Cyber Gun all break it, and the risk is the point.
2. **A shorter clock:** about 1.5-2 s from a missed coin, tuned so a clean line of play keeps it and drifting loses it.
3. **Steeper, higher tiers,** so a long combo is worth having: for example ×2 at 25, ×3 at 75, ×4 at 150, ×5 at 300.
4. **Style feeds it.** Coins taken over a gap or off a launch pad, a perfect dash, a trap that lands, and a near miss
   each add more than a plain street coin. Variety climbs faster than holding one line.
5. **Each new tier earns a trap charge** (see section 7). That gives the combo a job beyond score.

Target, checked against the scripted players and then by Aman playing: a good run's best combo is a few hundred, not
the whole run, and an average run's sits somewhere under 100.

---

## 4. Economy and shop

### What other games do
- **Faucets and sinks.** An economy that adds more faucets than sinks inflates and wrecks late-game pacing. Cosmetics
  are the classic sink, and costs rising with level is the standard lever
  ([mwm.ai glossary](https://mwm.ai/glossary/game-economy), [metavert](https://metavert.io/game-economy-design),
  [Adrian Crook](https://adriancrook.com/?p=4918)).
- **Cost curves.** Costs that grow by a fixed factor per level (cost = base × rate^level) against income that grows
  slowly is how idle games keep spending meaningful. Small changes to the rate swing late-game pacing a lot
  ([The Math of Idle Games, Kongregate on Game Developer](https://www.gamedeveloper.com/design/the-math-of-idle-games-part-i)).
- **Jetpack Joyride's Stash:** clothes, jetpacks that handle differently, vehicle upgrades, gadgets (two equipped, a
  third slot bought), one-use items ([Wikipedia](https://en.wikipedia.org/wiki/Jetpack_Joyride),
  [Giant Bomb](https://giantbomb.com/wiki/Games/Jetpack_Joyride)).
- **Subway Surfers:** characters are purely cosmetic. Collecting them is a long-term goal, and the hardest one to get
  becomes a status symbol ([8ration](https://www.8ration.com/blogs/?p=12568),
  [fandom wiki](https://subwaysurf.fandom.com/wiki/File:Ox1.png)).

### Proposal
- **The basics stay cheap.** The double jump, dash and blaster are earned by distance, as now. The **first** paid level of
  each line (Aero Dash, the first armour pip, the first revive) costs about one run.
- **Everything past that climbs geometrically,** around ×2 per level. The full set of upgrades should take
  **roughly 40-60 runs**, not 5.
- **Long-term sinks that mean something:** characters (section 5), the jetpack line (section 6), trap upgrades, and
  style items.
- **A coin earns more deeper in a run,** for example +1 value per district. Long runs earn more, which rewards
  skill rather than replaying short ones.
- **Missions and the Daily streak** stay the steady faucets.
- The **price list lives in `tuning.py`** and is checked with `tools/sim_careers.py`: how many runs to reach each
  item for each kind of player.

---

## 5. Characters and skins

### What the references say
- **Silhouette first.** Valve built each Team Fortress 2 class to be identifiable from its silhouette alone, before
  any interior detail, using proportions, what each class carries, and outline shapes
  ([Valve GDC 2008, "Stylization with a Purpose"](https://cdn.steamstatic.com/apps/valve/2008/GDC2008_StylizationWithAPurpose_TF2.pdf),
  [Mitchell et al. 2007](https://www.cs.princeton.edu/courses/archive/fall07/cos597B/papers/mitchell-team-fortress.pdf),
  [Game Developer](https://gamedeveloper.com/art/in-depth-how-valve-makes-art-to-enhance-gameplay)).
  A colour swap fails this test, which is exactly Aman's complaint.
- **Characters and outfits are the long-term collection** in Subway Surfers, and are purely cosmetic (above).
- **Alto's Odyssey** has six characters, each with its own attributes. Unlocking them is a reason players keep
  playing ([App Store listing](https://apps.apple.com/no/app/id1182456409),
  [TouchArcade](https://toucharcade.com/games/altos-odyssey)).
- **Geometry Dash** splits cosmetics into icons, colours, **trails** and **death effects**, bought with orbs or unlocked
  by achievements ([ludo.guide](https://www.ludo.guide/guide/geometry-dash/icon-types-unlocks),
  [Blueprint](https://bhsblueprint.org/showcase/2017/01/18/geometry-dash-2-1-official-release/)).
- **Jetpack Joyride's jetpacks** each look different and leave a different exhaust (above).

### Proposal
- **Characters are new bodies, not new colours.** Each has its own silhouette and its own run, jump and dash animation,
  drawn procedurally like today's droid so it stays sharp at any resolution. A first roster to sketch:
  - the current droid;
  - a long-legged courier with a trailing scarf or antenna;
  - a heavy, broad-shouldered bulwark;
  - a legless hover drone with a thruster;
  - a four-legged hound unit;
  - a glitch body that flickers between frames.
- **Cosmetic only.** The Daily Run and Versus need every player on the same rules. Trades stay in **perks**, which
  already exist for exactly this.
- **Style slots beside the character:** a dash trail, a death/catch effect, a victory pose on the result card. Each is
  cheap to make and gives the shop many smaller things to buy.
- **Unlock by coins and by achievements** ("reach Blackout", "50 perfect dashes"), so some characters prove skill
  rather than grind.
- The current colour skins become **colourways of each character,** not the product itself.

---

## 6. The next boots upgrade: a jetpack hover

- **Yoshi's flutter jump** is the closest reference. It is used only in the air, ends when the button is released,
  extends a jump's reach, and can rescue a fall. Critics credit it with making the platforming more precise
  ([Super Mario Wiki](https://www.mariowiki.com/Flutter_Jump)).
- **Zombie Catchers** uses its jetpack as a movement tool that is upgraded over time (a faster jetpack among
  reinvested gear). The sources found were thin and unofficial, so its fuel rules are unconfirmed.

**Proposal: Jet Boots.** Hold jump in the air after the double jump to hover on a small fuel gauge (about 0.6-1 s,
tuned by play). It refuels on landing and shows on the left HUD plate. It pairs with Holdback: hang over a gap, time a
laser gate, line up a trap throw. Upgrade levels add fuel.

---

## 7. The trap (decided so far)

- **Controls:**
  - Keyboard: only while holding Holdback (A). Aim with the mouse, press F to throw, and release A first to cancel.
  - Controller: Holdback is on the left stick (left) and on LB. The right stick aims and RT throws.
  - The trap is a reason to hold back.
- **Against the Phantom, JAMMED and EXPOSED:**
  - For a few seconds it cannot use any trick: no stealth, rage, shots or phase, and being caught knocks it out of
    an active rage.
  - The next dash into it counts as a perfect dash.
  - Why not another stun or slow: the game already has four (blaster, perfect dash, rubble, catch), and the Phantom's
    3× catch-up sprint erases any lost distance within seconds. Catch-up that undoes what the player did is the
    standard complaint about rubber-banding ([Giant Bomb](https://giantbomb.com/wiki/Concepts/Rubber_Band_AI)).
- **Against another runner (Versus): a slowdown,** so racers bait each other to the Phantom. The prior art is
  SpeedRunners' crates and Golden Hook ([Giant Bomb](https://giantbomb.com/wiki/Games/SpeedRunners)) and Mario
  Kart's banana ([Mario Kart wiki](https://mariokart.fandom.com/wiki/Banana)).
- **Getting traps (first guess):**
  - Unlocked by distance (about 400 m).
  - One held at a time.
  - Earned by each new combo tier.
- **Next:** a throwaway prototype to feel the aim before the Phantom's reaction and the Hunter retraining.

## 8. Recorded for later
- **Time-slow sticky bomb.** A chargeable super: slow time, stick a bomb on the Phantom (or the other runner),
  and set it off whenever you choose.
- **The tutorial rework.**
