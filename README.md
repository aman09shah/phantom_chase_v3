# Phantom Chase: Neural Hunter


Welcome to **Phantom Chase: Neural Hunter**, an endless runner built in Python with Pygame. You are a droid on a hover rig, tearing through an infinite cyberpunk city while a Phantom hunts you down. The level, the skyline, every sound effect and every note of the soundtrack come out of code: the repository holds no recorded audio, and its only images, the logo and the window icon, are drawn by scripts in `tools/` from the game's own sprite. The sound is synthesised with NumPy and baked to Ogg so a run starts instantly, with the synthesis kept in the game as the fallback. The Phantom can be driven by scripted rules or by a network trained to catch players.

## Features

- **Infinite Procedural World:** an endlessly generated cityscape of platforms, hazards and coins. Launch pads throw you to the rooftops and updraft vents let you climb at your own pace, so the run uses the whole screen rather than one band across the middle.
- **Five Districts:** the city changes every ~300 m. Neon Row, The Stacks, The Foundry, Skyway and Blackout each bring their own sky, horizon, hazard mix, platform neon and music, and each opens with a clear stretch of street while the colours blend across and its name comes up. You see the next district coming: its landmarks rise over the horizon before the road reaches it.
- **One New Threat a District:** the first time through the city each district brings one thing: Neon Row is walls, spikes and the Phantom; The Stacks adds laser gates and the Cyber Gun; in The Foundry the Phantom starts shooting; the Heli Bomber flies from Skyway. Reaching a district pays coins, more the deeper it is.
- **The Reversal:** a meter fills as you take coins and play with style. Full, `Q` (RB on a pad) turns the chase round for 6 s: the Phantom is thrown out ahead of you and flees on its feet about as fast as you run, and nothing can hurt you. Running alone barely gains on it: the hunt starts with your dash and Breakthrough ready, they gain all they are worth, and each strike readies the dash again. Every touch is a strike that pays 10, 20, then 30 coins; the third banishes it 10 m behind you, stunned, and your trap, dash and Breakthrough are ready again. Let the clock run out and it slips back behind you. Not in the Daily Run.
- **Characters You Earn:** nine other bodies for the droid, each the mark of a feat: reaching a district, a x3 combo, ten bulkheads smashed, fifteen perfect dashes, a marathon run over all your runs, fifty runs played. Looks only. The card after a run names the next one and how far off it is.
- **Two Ways to Be Chased:** *Rookie* is the Phantom you can learn, following a fixed set of rules. *Hunter* is a network trained to catch players, reading when you jump, dash and shoot, and telling you what it read after the run. Only the Phantom is learned — the `HeliBomber` and `CyberGun` are scripted.
- **The Hunt:** the chase from the other side. You are the Phantom and one droid runs from you, on the same street and by the same rules: you both run, jump, dash and stagger exactly as in a normal chase, and the droid is played by a bot that holds the same keys you would. You run by yourself and settle just behind it; your dash, your shot and the Phantom's own tricks (stealth fools each droid once, rage is shotproof, and a dodge does not stop it, until it lands a two-pip hit, in Phase Shift you run on under the street and choose when to come up; never the same one twice running, and holdback passes to the next) close the rest. The droid rolls no dice: what it can answer with is shown on it. Outlined, it dashes out of your dash; its blaster or trap lit, it uses it if you hang on its tail, taking aim first, and you can jump the shot. Your own shot draws each droid's dash out once. Once its dash is spent, or while you are in stealth, your dash is a clean hit, worth two pips, and more from the third in a row or for a dash you drew out; a droid with none left jumps your shot, as you jump the Phantom's, and one it does not jump keeps its dash down; a dash that meets no one ends the row. Take all its pips and the next droid plays better and carries one thing more, or has a habit of its own to learn, named as it comes and then a sign over its head, and every third is a quarry: never fooled by stealth or a shot, and worth double coins. The street runs a little faster after each quarry, for you both, and the tenth droid is the ACE: every hit you land changes its habit. The street's pads and vents carry you as they carry it, and its coins bring your moves back sooner. Reach a power-up before it does and every move of yours is back, and a heal gives you a pip. There is no clock: you have as much health as the droid has in a chase, and the hunt ends when it is gone. A droid that dodges your dash or shoots you, a laser gate, spikes, a downdraft or a bomb each takes one; the ACE gives two back. For the first few droids a cue names the button to press and nothing can hurt you, so every move can be tried. The result keeps one of each kind you have ever taken. From the second district the Cyber Gun joins in on your side: leave a droid untouched for ten seconds and it fires at it. The Heli Bomber follows a district later, and its bombs catch whoever is in the ring. Rage runs through walls. Each droid pays coins. How many can you take down?
- **Full Speed, and Holdback:** the runner runs flat out on its own. Hold Holdback and it eases down to the street's pace, the speed every gap was built for, for as long as you hold it: a run of rooftops, a line of coins over a gap, a bomb you would rather see land ahead. Easing off also recharges the dash and Breakthrough faster. Let go and it eases back up. The tutorial teaches it, and a tip in the run says when it would help.
- **Every Move from the First Run:** the double jump, the Phase Dash, the Neural Blaster and the trap are yours from your very first run. The dash, the blaster and the trap start at a weaker level 1 (a 5 s dash recharge, a 4 s blaster with a 1 s stun, a 25 s trap), and the shop sells the levels after it. For your first ten runs the Rookie Phantom eases off, a little less each run: slower, a longer slow start, longer between its tricks, and fewer shots, none at all on your first run.
- **A Tutorial:** under the two modes on the PLAY screen, a hand-built course that teaches what a new player owns: the jump and double jump, Holdback at a laser gate, the dash and catching your breath to recharge it, Breakthrough, the gun and the bomber, and the Phantom (shoot it, dash its wind-up, trap it). The first time each is needed the world stops and waits for its key; a fall puts you back just before what you failed, with a hint. It ends with THE CHASE, all of it against the clock with the Phantom behind you, and your best time is kept. Nothing in it can end your run; finishing it the first time pays for your first upgrade.
- **Bulkheads and Breakthrough:** about every 140 m a four-step bulkhead stands across the street. Climb it for the coins over its steps and the gold charge cell on its ledge, which puts 40 points on the Reversal's meter, or press `B` for Breakthrough, a shoulder charge that smashes it: the pieces fly on and land in the street, and the Phantom trips on that rubble when it gets there. Breakthrough recharges in 10 s.
- **Adrenaline Rush:** a catch you live through sets off a shockwave around you that throws the Phantom back.
- **Six Integrity Pips:** every hit costs one, whatever landed it, a fall down a pit included: it puts you back on the street past the pit. Reinforced Armor adds pips; Revival Potion buys tokens to continue where you fell.
- **Procedural Soundtrack:** menu synthwave, a chase track and one per district, plus every sound effect, synthesised from NumPy arrays and baked to Ogg by `tools/bake_audio.py`. A run of coins climbs a scale, a note a coin, and the jump, landing, dash and shot each have three takes so none is heard twice running. Nothing here was recorded; delete `assets/audio` and the game synthesises it all again on the way up.
- **Daily Run, Ghosts and Missions:** one seeded level a day, the same moves for everyone and one life; your best run replayed beside you as a ghost; missions in sets of three that rank you up for more score.
- **Persistent Progression:** high scores, coins, upgrades and skins are saved between sessions.

## Requirements

Python 3.13 with pinned dependencies:

```bash
pip install -r requirements.txt
```

To play without Python, use the Windows installer (see *Building the application*).

### Building the application

A player should not have to install Python. `tools/build_app.py` turns the checkout into
a folder with an executable in it, through PyInstaller and (optionally) Inno Setup:

```bash
pip install -r requirements-build.txt
python tools/build_app.py                 # dist/PhantomChase/PhantomChase.exe
python tools/build_app.py --installer     # and dist/PhantomChase-<version>-setup.exe
python tools/build_msix.py                # dist/PhantomChase-<version>.0.msix, for the Microsoft Store
python tools/store_art.py                 # the Store listing's screenshots and art, in dist/store
```

Both are built from `packaging/PhantomChase.spec`. What it embeds and leaves out is in
`packaging/build_rules.py`: a manifest declaring the executable per-monitor DPI aware from
launch, which the Windows App Certification Kit reads.

The Microsoft Store package is built from that same folder. Its identity comes from
`packaging/msix_identity.json`, copied from Partner Center's Product identity page, and has
to match it exactly. The Store signs the package itself; `--sign-test` signs it with a
throwaway certificate only to install it on this machine first. Packaged, a folder the game
makes under `%LOCALAPPDATA%` is made by Windows inside the package's own folder instead
(`Packages\<family>\LocalCache\Local`), while one an earlier installer left there is used in
place. The crash dialog and the save warning show whichever is real (`paths.shown`). A save in
the package's folder is removed when the Store app is uninstalled. What goes in each field of the Store listing is in
`packaging/store_listing.md`, held to Microsoft's limits by `tests/test_store_listing.py`.
The privacy policy the Store requires is `packaging/privacy/index.html`, published from a
separate small repository so that this one can stay private; `tests/test_privacy_policy.py`
fails if the game ever imports a networking module while the policy says it makes no
network connections.

It draws `assets/icon.ico` from the runner sprite (`tools/make_icon.py`), writes the
version resource Windows shows in the file's properties, and builds one folder rather
than one file — a one-file build unpacks itself on every launch and trips virus
scanners. The version number lives in `phantom_chase/__init__.py` and nowhere else.

## How to Play

1. Run the main game script to start the application:
   ```bash
   python phantoms_assasin.py
   ```
2. Watch the intro (the first time through it plays whole; after that `Enter` or `Space` skips it, `A` on a controller) and the main menu.
3. **PLAY** asks who is chasing you: Rookie or Hunter. Its **HUNT** page (`Tab`, or `Up` to the switch beside the heading) turns it round: you are the Phantom.
4. Master your jumps, dashes and attacks to outrun and outsmart the Phantom.
5. Collect coins to purchase upgrades in the shop and push for new high scores!

`--mode rookie|hunter` starts in a given mode; the default is the last one you played.

## Controls
- **Running:** automatic, at full speed.
- **Holdback:** `Left Arrow` or `A`, held: eases you down to the street's pace, recharging the dash and Breakthrough faster, and back up to full speed when you let go
- **Jump:** `Space`, `W` or `Up Arrow` (hold for a higher jump; press again in mid-air to double jump). With Jet Boots, the Anti-Grav Boots' level 2 in the shop, hold it as you fall once both jumps are spent to hover for 0.8 s (1.1 s at level 3); it never climbs, and refuels when you land. Not in the Daily Run.
- **Dash:** `Shift` (its level 3, Aero Dash, holds your height in mid-air)
- **Shoot backwards:** `F`
- **Breakthrough:** `B`, and `B` (Circle on a PlayStation pad) on a gamepad (not rebindable yet)
- **Trap:** hold Holdback, aim with the mouse, and press `F` (or `Shift`) to throw it; let go of Holdback to put it away. On a gamepad, hold `LB`, aim with the right stick and press `RT`. The Phantom that runs into it (or is hit by it in flight) is blasted back 8 m and stunned, jammed for 5 s with no tricks at all, and your next dash into it is a perfect dash that pays 10 coins and refills the dash and Breakthrough. One at a time, recharging in 25 s (15 s from its level 2; its level 3 jams for 7 s).
- **The way up:** run over a launch pad and it throws you to the rooftops — no move needed. Inside an updraft vent, **hold jump** to rise and let go to drop out; the draught thins near the top, so you arrive rather than overshoot.
- **Pause:** `Escape` or `P`
- **Sound:** `M`
- **Fullscreen:** `F11`, or Settings. The window can also be resized.
- **Menus:** arrow keys and `Enter`, the mouse, or a gamepad. Game over: `Space`, `Enter` or `R` to play again, `Esc` for the menu. Continue prompt: `Y` / `N`.
- **Rebinding:** Settings → Controls moves jump, Holdback, dash or shoot to any key.
- **Gamepad:** `A` jump, `X` shoot, `LT` or `RT` dash, `B` for Breakthrough, left stick, d-pad left or `LB` for Holdback, the right stick to aim a trap, `Start` to pause.

## Scoring and progression
- **Score:** 10 points per metre and 25 per coin. Coins collected in a row build a combo, and it pays in tiers: x2 from 25 in a row, x3 from 75, x4 from 150, x5 from 300, each new tier refilling the trap. Missing a coin starts a 1.75 s clock, drawn as the ring around the combo: the next coin before it runs out keeps it going. A hit that costs a pip ends it (one the shield takes, or a dash goes through, does not), and the badge shatters with COMBO LOST. Style feeds it: a coin over a gap or off a launch pad counts 2, a perfect dash adds 5, a trap that jams the Phantom 5, a laser gate powered down on its strip 3.
- **Speed** rises towards 1.9× the starting speed and levels off. Pressure keeps growing after that: the Heli Bomber drops more often, and spikes, which join the walls about half a minute in, make up a growing share of obstacles.
- **Threats:** the Cyber Gun charges a shot at players who go a while without being hit. Heli Bomber bombs land where you will be in a second, under a red marker. Both hit whoever is in the way: a shot you jump flies on into the Phantom behind you, and a bomb you outrun goes off on it, and either stuns it for a second.
- **Shop:** every move is yours from the first run, and the shop sells the levels after its first. The first paid level of each line costs about two thirds of a good run (1,200 coins), and each level after it twice the last, so the whole set is a long goal rather than a few runs' shopping. Skins are longer goals still; the Spare Pip and Spare Revive are extras for one run. A continue costs a revive token, never coins.
- **Districts** change the run every ~300 m: The Stacks adds ledges, The Foundry more spikes, Skyway more gaps in the road, Blackout more walls in the dark. Once per district the Phantom does something it never otherwise does — an ambush from ahead, or a split in two.
- **Missions and rank:** three at a time on the PLAY screen, one each about the run, a skill and something to try. Each pays coins when done; finishing all three ranks you up, and every rank adds 10% to the score of an ordinary run, up to double (never in the Daily Run). Targets are set from what real runs reach and held near your own bests, a goal needing a move you do not have waits until you do, and one left unfinished for 5 runs makes way for another.

## Project Structure

- `phantoms_assasin.py`: The game. The engine, menus and screens (`Game`), world generation, the scripted threats, and `SimCore` — the renderer-free simulation step that both the game and the headless tools drive.
- `phantom_chase/`: The game's own package — resolution-independent drawing, render caches, baked sprites, tuning constants, procedural audio, the districts and the landmarks on their horizons, the learned Hunter's policy (`hunter.py`, weights in `hunter_policy.json`), missions and gamepad handling.
- `assets/`: The baked audio, and the window/taskbar icon drawn from the runner sprite.
- `packaging/`: The PyInstaller spec and the Inno Setup script the installer is built from.
- `tools/`: Development tooling — draw benchmarks and per-section profiling, golden frames, a filmstrip of consecutive gameplay frames, simulated careers for balance, audio baking, the run-history summary, the chase and the Hunt measured side by side (`compare_modes.py`, into `docs/chase-vs-hunt.md`), the Hunter's trainer (`train_hunter.py`) and the application build.
- `tests/`: The pytest suite — the simulation, level generation, the moves, the menus and screens, drawing, audio, the chasers and the determinism guards.
- `phantom/`: The headless simulation: running the game without a display or the 60 fps clock, scripted player archetypes that act as automated playtesters, and the Hunter's training (`phantom/training/`: a DQN learning from reward and from the Rookie's rules, against the scripted players). The tests and the tools in `tools/` drive the game through it.
### Where the game keeps what it writes

Not beside itself: an installed copy sits somewhere read-only, and a relative name
follows whatever folder the game was started from, so two shortcuts meant two saves.
Everything writable lives in the per-user data folder instead — `%LOCALAPPDATA%\PhantomChase`
on Windows, `~/.local/share/PhantomChase` on Linux, `~/Library/Application Support/PhantomChase`
on macOS — and `PHANTOM_CHASE_DATA` overrides it. A save written by an earlier build is
copied across on first launch. See `phantom_chase/paths.py`.

- `phantom_chase_save.json`: the player's progress, purchases and high scores, written
  atomically. The save it replaces is kept as `.bak`, and a save that will not load falls
  back to it rather than silently starting the player over.
- `phantom_chase_runs.jsonl`: one line per finished run (see below).
- `phantom_chase_display.log`: what the display did, for a screen that came out wrong.
- `crash_reports/`: one `crash-*.txt` per crash, for a tester to send. Each says what the
  game was doing (screen, mode, distance, district, display, input), the version and the
  machine, the traceback and the end of the display log. A crash below Python, in SDL or a
  driver, is caught by `faulthandler` and filed as a report on the next launch. A windowed
  build has no console, so a dialog says where the report went and offers to open the
  folder, and the next launch's main menu asks for it once more.

## Development

```bash
python tools/select_tests.py             # the tests your change can affect (docs/workflow.md)
python tools/select_tests.py --batch     # every everyday and slow test, before reporting work
python tools/select_tests.py --release   # every test, before a Store update
python tools/sim_careers.py              # scripted players play whole careers, to check balance
python tools/bench_draw.py               # how long each screen takes to draw
python tools/golden_frames.py capture DIR   # frames for before/after visual checks
python tools/bake_audio.py               # rebuild assets/audio
python tools/train_hunter.py train       # retrain the Hunter (needs torch)
python tools/run_history.py              # what is ending your runs, from the run history
python tools/build_app.py                # the installable application
python tools/make_icon.py                # redraw assets/icon.png and .ico from the sprite
```

**Every finished run is recorded.** The game appends one line per run to
`phantom_chase_runs.jsonl` — time, distance, score, what ended it, which threats took
each pip, perfect dashes, the loadout it was played with and the district it ended in.
The save file keeps lifetime totals, which answer "how much"; the history answers "what
is actually happening", which is the question balance turns on. `tools/run_history.py`
summarises it; `phantom_chase/history.py` reads it back as plain dicts. A write that
fails is swallowed on purpose: a missing line costs one run of data, never the run.

**Determinism is a rule.** A run is reproducible from its seed alone, which is what daily runs, ghosts and bug reports rely on. Drawing code never touches the world's random stream: visual effects use their own, so whether anything was rendered cannot change the simulated world. `tests/test_determinism.py` and `tests/test_render_rng.py` guard this.

The simulation can be run headlessly, without a display or a 60 fps clock, which makes balance checks practical:

```python
from phantom.config import SimConfig
from phantom.runner import run_episode, sprinter_policy

a = run_episode(sprinter_policy, SimConfig(seed=42))
b = run_episode(sprinter_policy, SimConfig(seed=42))
assert a["digest"] == b["digest"]
```

## License

This project is intended for personal development and demonstration of Pygame capabilities, AI implementations, and procedural generation techniques.
