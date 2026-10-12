# Tutorial — design

*2026-10-12. Draft for approval; nothing is built yet.*

## Intent

A new player meets every move in the middle of a chase. Moves unlock by distance (double
jump at 120 m, dash at 250 m, blaster at 300 m), so the first time you dash, the Phantom is
already behind you. There is nowhere to *practise*.

The tutorial is that place: a short, safe, hand-built course, reached from the menu, where
you do every move yourself and meet every hazard, threat and system once.

**Why a separate course.** The usual practice in action games is to have both: teaching
built into the main game, plus an optional, separate place to practise. Mirror's Edge, the
closest thing to this game in the genre, opens with a training course that teaches its
movement one move at a time; Doom Eternal has separate practice rooms. Tutorial research
recommends one concept at a time, then a check of it in a slightly different situation,
and warns that a tedious tutorial, or one that takes away the player's freedom, damages
the first impression of the whole game.
Phantom Chase already has the built-in half — the in-run tips ("DASH THROUGH", "NOW! DASH
AS IT LUNGES"), moves unlocking as you go, and the Game Guide. This is the other half.

## Goals

- Every move practised by doing it, one at a time, in the order the game unlocks them.
- Every hazard, threat, power-up and system met once, somewhere it cannot hurt you.
- Short: about 3–5 minutes for a player who gets each thing first time.
- Replayable at any time; one course for all three modes.

## Non-goals

- Replacing the in-run tips or the Game Guide. Both stay as they are.
- Teaching Breakthrough or the bulkhead. They are an experiment on the
  `spike/breakthrough` branch; a lesson is added only if they are kept.
- A challenge. No score, no time, no leaderboard.

## Anti-goals — a failure even if it works

- **Reading.** No walls of text, nothing that stops the run to be read. A prompt is a key
  and a few words, shown above the runner while running, in the existing tip style.
- **Punishment.** Nothing ends the run, costs a pip for good, or loses your place.
- **Length.** A section a player has understood should pass in seconds.
- **Touching the real game.** Playing the tutorial must not change the save: coins, best
  distances, stats, missions and their progress, moves earned, shelf stock, the in-run tips
  already retired. (The one exception is a single "tutorial finished" flag.)

## Where it lives

On the mode-select screen ("WHO CHASES YOU?"), as a full-width **TUTORIAL** bar beneath the
three mode cards. The cards are shortened by about 60 px to make room — they have unused
space between their description and the "Best" line. DOWN from any card reaches the bar,
UP goes back; ENTER, a click or the pad's confirm starts it. The hint line under the cards
mentions DOWN.

## Shape of the course

- **Hand-built and fixed**, not made by the level generator, so every player gets the same
  lessons in the same order.
- **Made of sections.** Each one: a prompt says what to do, you do it, a second spot asks
  for it again a little differently (the "check"), and the next section opens.
- **A fixed, standard loadout**, the same for everyone whatever the save holds: every move,
  Aero Dash included, the default pips, and no skin traits. Aero Dash is a shop upgrade
  (Phase Dash level 2, not earned by distance) and the Ironclad skin has no double jump, so
  the player's own loadout would break sections 3 and 5 for some players. Section 5 says
  that Aero Dash is bought in the shop.
- **Hits work as they do in a run**: a spike, a shot, a bomb or the Phantom costs a pip,
  which is how the pip bar gets taught and why the heal power-up has something to heal.
  **Only at zero pips, or after a fall into a gap, are you put back** at the start of the
  current section, with full pips. Nothing ends the tutorial. No section should be able to
  wear a player down to zero by itself.
- **Leaving.** ESC pauses with RESUME, RESTART SECTION, SKIP SECTION and LEAVE TUTORIAL.
- **The end** is a card — "That's everything. Now run." — with PLAY (to the mode screen),
  SHOP and MAIN MENU, and a line pointing at missions.

## Sections, in order

1. **Run and jump** — the run is automatic; JUMP a low wall, then a gap.
2. **Sprint** — hold to run faster.
3. **Double jump** — a jump too far or too high for one.
4. **Dash** — an invincible burst: dash through spikes.
5. **Aero Dash** — dash in mid-air across a pit too wide to jump. The prompt says it is a
   shop upgrade.
6. **Vents and launch pads** — hold jump to ride a vent up; a pad throws you up to the
   rooftops, where the coins are denser.
7. **Coins and the combo** — a line of coins; every 10 in a row raises what each is worth,
   up to x3; miss one and it resets.
8. **Power-ups** — shield, speed, magnet and heal, one each, named as you take it.
9. **Threats** — the Cyber Gun's shots (jump or dash them); the Heli Bomber's drops (leave
   the marked ring before it lands).
10. **The Phantom** — it chases; being caught costs a pip; the red arrow says how far behind
    it is. Sprint away. SHOOT stuns it. DASH as it lunges, a perfect dash, staggers it. Its
    ambush from ahead: jump it, dash through or shoot. Its abilities are announced by banner
    (stealth, rage burst, shield break, phase shift); the tutorial shows one.
11. **The end card** — also mentions in a line each: revive tokens and the continue,
    districts changing as you go, the shop and missions.

## Constraints

- **It plays exactly like the game.** Built from the simulation and the game's own objects
  (walls, spikes, platforms, vents, launch pads, power-ups, the Cyber Gun, the Heli Bomber,
  the Phantom), not imitations of them.
- **The existing prompt style** for every instruction, with the key shown for whichever
  device the player is using — keyboard or controller, as the in-run tips already do.
- **Testable headlessly.** Deterministic, so that: a scripted player can pass every section;
  every section can be reached; playing it leaves the save unchanged; `tools/golden_frames.py`
  can capture it.

## What Aman decided

- A separate, safe, hand-built course (option 1).
- One tutorial, shared by all three modes, placed beneath the three modes.
- Breakthrough stays out until it is kept.

## My calls — check these

- **The bar on the mode-select screen**, rather than an item on the main menu.
- **Per-section respawn** rather than any kind of failure.
- **The Phantom only in section 10**, using the scripted (Rookie) Phantom, so it behaves the
  same every time.
- **No reward for finishing**, so the tutorial cannot be farmed for coins. A tick on the bar
  shows it has been finished.
- **Skip section** is allowed, for a returning player who wants one part.
- **A hit costs a pip, as in a run**; back to the section start only at zero pips or a fall.
- **A fixed, standard loadout** rather than the player's own (see "Shape of the course").
- **"Finished" means reaching the end card**, skipped sections included. Leaving partway
  remembers nothing: it is a 3–5 minute course, and the "finished" flag stays the only
  thing the tutorial writes to the save.

## Left to the builder

- The exact layout and spacing of each section.
- The exact words of each prompt, within the existing style.
- How a section visibly "opens" to the next.
