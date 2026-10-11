# Phantom Chase: Neural Hunter — Infinite Runner Edition

> **This game is parked.** Development stopped on 2026-09-27 with the game complete and
> playable: 892 tests passing, every feature below working. It is finished as far as it
> goes, and it is not being added to. Active work moved to a physics-driven run-and-gun
> built in Godot, which is a different game in a different engine rather than a successor
> to this one. Nothing here is broken — clone it, run it, play it.

Welcome to **Phantom Chase: Neural Hunter**, an endless runner built in Python with Pygame. You are a droid on a hover rig, tearing through an infinite cyberpunk city while a Phantom hunts you down. The level, the skyline, every sound effect and every note of the soundtrack come out of code: the repository holds no recorded audio and no image files at all. The sound is synthesised with NumPy and baked to Ogg so a run starts instantly, with the synthesis kept in the game as the fallback. The Phantom can be driven by scripted rules or by a network trained to catch players.

## Features

- **Infinite Procedural World:** an endlessly generated cityscape of platforms, hazards and coins. Launch pads throw you to the rooftops and updraft vents let you climb at your own pace, so the run uses the whole screen rather than one band across the middle.
- **Five Districts:** the city changes every ~300 m. Neon Row, The Stacks, The Foundry, Skyway and Blackout each bring their own sky, horizon, hazard mix, platform neon and music, and each opens with a clear stretch of street while the colours blend across and its name comes up. You see the next district coming: its landmarks rise over the horizon before the road reaches it.
- **Three Ways to Be Chased:** *Rookie* is the Phantom you can learn, following a fixed set of rules. *Hunter* is a network trained to catch players, reading when you jump, dash and shoot, and telling you what it read after the run. *Adaptive* keeps the scripted rules but watches how often you are hit and eases the threats off or pushes them harder to keep you in a flow band. Only the Phantom is learned — the `HeliBomber` and `CyberGun` are scripted.
- **Moves Earned in the Run:** the double jump arrives at 120 m, the Phase Dash at 250 m and the Neural Blaster at 300 m — the first time you reach each distance, with a "NEW MOVE" moment. From then on the move is yours from the start of every run. The shop sells their later levels, not the moves themselves.
- **Six Integrity Pips:** every hit costs one, whatever landed it. Reinforced Armor adds pips; Revival Potion buys tokens to continue where you fell.
- **Procedural Soundtrack:** menu synthwave, a chase track and one per district, plus every sound effect, synthesised from NumPy arrays and baked to Ogg by `tools/bake_audio.py`. Nothing here was recorded; delete `assets/audio` and the game synthesises it all again on the way up.
- **Daily Run, Ghosts and Missions:** one seeded level a day, the same moves for everyone and one life; your best run replayed beside you as a ghost; three missions at a time and an account level that climbs.
- **Persistent Progression:** high scores, coins, upgrades and skins are saved between sessions.

## Requirements

Python 3.13 with pinned dependencies:

```bash
pip install -r requirements.txt
```

To play only, `requirements-play.txt` is enough (pygame-ce, NumPy and scikit-learn). On Windows, `Play Phantom Chase.bat` sets that up in a private environment and starts the game.

## How to Play

1. Run the main game script to start the application:
   ```bash
   python phantoms_assasin.py
   ```
2. Navigate the boot screens and main menu.
3. **PLAY** asks who is chasing you: Rookie, Hunter or Adaptive.
4. Master your jumps, dashes and attacks to outrun and outsmart the Phantom.
5. Collect coins to purchase upgrades in the shop and push for new high scores!

`--mode rookie|hunter|adaptive` starts in a given mode; the default is the last one you played.

## Controls
- **Sprint:** `Right Arrow` or `D`
- **Jump:** `Space`, `W` or `Up Arrow` (hold for a higher jump; press again in mid-air once the double jump is earned, at 120 m)
- **Dash:** `Shift` (earned at 250 m; its level 2, Aero Dash, holds your height in mid-air)
- **Shoot backwards:** `F` (earned at 300 m)
- **The way up:** run over a launch pad and it throws you to the rooftops — no earned move needed. Inside an updraft vent, **hold jump** to rise and let go to drop out; the draught thins near the top, so you arrive rather than overshoot.
- **Pause:** `Escape` or `P`
- **Sound:** `M`
- **Fullscreen:** `F11`, or Settings. The window can also be resized.
- **Menus:** arrow keys and `Enter`, the mouse, or a gamepad. Game over: `R` to play again, `Space` for the menu. Continue prompt: `Y` / `N`.
- **Rebinding:** Settings → Controls moves jump, sprint, dash or shoot to any key.
- **Gamepad:** `A` jump, `X` shoot, `RB` dash, left stick or d-pad right to sprint, `Start` to pause.

## Scoring and progression
- **Score:** 10 points per metre and 25 per coin. Coins collected in a row build a combo: 10 in a row doubles what each coin is worth, 20 in a row triples it, and missing one resets it. The Score Multiplier doubles everything.
- **Speed** rises towards 1.9× the starting speed and levels off. Pressure keeps growing after that: the Heli Bomber drops more often, and spikes, which appear after the first minute, make up a growing share of obstacles.
- **Threats:** the Cyber Gun charges a shot at players who go a while without being hit. Heli Bomber bombs land where you will be in a second, under a red marker.
- **Shop:** abilities and upgrades have levels at rising prices. Each continue in a run costs double the last: 100, 200, then 400 coins.
- **Districts** change the run every ~300 m: The Stacks adds ledges, The Foundry more spikes, Skyway more gaps in the road, Blackout more walls in the dark. Once per district the Phantom does something it never otherwise does — an ambush from ahead, or a split in two.
- **Adaptive mode** (chosen on PLAY, not in Settings): watches how often you are hit and aims for a flow band of hit rate. Hit too often and the Phantom, Cyber Gun and Heli Bomber ease off; too rarely and they push harder; in between it changes nothing. It starts 30 s into a run, never changes your speed, the level or scoring, and shows what it is doing under the difficulty readout.
- **Missions and the account level:** three missions are active at a time — a goal for one run, or a running total. Finishing one pays XP and coins, and the next of that kind asks for more.

## Project Structure

- `phantoms_assasin.py`: The game. The engine, menus and screens (`Game`), world generation, the scripted threats, and `SimCore` — the renderer-free simulation step that both the game and the headless tools drive.
- `phantom_chase/`: The game's own package — resolution-independent drawing, render caches, baked sprites, tuning constants, procedural audio, the districts and the landmarks on their horizons, the learned Hunter's policy (`hunter.py`, weights in `hunter_policy.json`), missions and gamepad handling.
- `assets/`: The baked audio.
- `tools/`: Development tooling — draw benchmarks and per-section profiling, golden frames, a filmstrip of consecutive gameplay frames, simulated careers for balance, audio baking, the Hunter exporter and the playtester package.
- `tests/`: The pytest suite — the simulation, level generation, the moves, the menus and screens, drawing, audio, the chasers and the determinism guards.
- `phantom/`: The headless simulation and the code behind the learned modes: running the game without a display or the 60 fps clock, scripted player archetypes that act as automated playtesters, the training environment for the chaser, and Adaptive's signals, skill model and controller.
- `results/`: What the game reads from earlier training. `phase05/` holds the fitted skill model that Adaptive mode loads, and `phase04_chase/policies/` the trained networks Hunter was exported from. The capstone experiments and write-up are frozen at the `v1.0-capstone` tag and are no longer maintained.
- `phantom_chase_save.json`: Auto-generated save file containing the player's progress and high scores (ignored in version control).

## Development

```bash
python -m pytest -q                      # the test suite
python tools/sim_careers.py              # scripted players play whole careers, to check balance
python tools/bench_draw.py               # how long each screen takes to draw
python tools/golden_frames.py capture DIR   # frames for before/after visual checks
python tools/bake_audio.py               # rebuild assets/audio
python tools/package_testers.py          # build the playtester zip in dist/
```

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
