# Phantom Chase: Neural Hunter — Infinite Runner Edition

Welcome to **Phantom Chase: Neural Hunter**, a fast-paced, high-energy endless runner game built in Python using Pygame. The game features an engaging neon cyber-aesthetic, adaptive AI enemies, and dynamic procedurally generated environments and music.

## Features

- **Infinite Procedural World:** Dash through an endlessly generated cityscape with platforms, hazards, and dynamic backgrounds.
- **Adaptive AI Enemies:** Face off against enemies like the `ChaserEnemy` and `HeliBomber` that utilize Q-Learning to adapt to your play style.
- **Dynamic Moveset:** Master the double jump, air dashes, and various combat mechanics (like shooting fireballs) to survive the infinite run.
- **Powerups & Loot:** Collect coins and powerful upgrades like shields, speed boosts, magnets, and healing items to push your high score further.
- **Procedural Soundtrack:** A fully procedural, zero-asset soundtrack generating both ambient menu synthwave and intense chase music dynamically using NumPy arrays. No pre-recorded `.mp3` or `.wav` files needed!
- **Day/Night Cycle & Parallax Backgrounds:** Immerse yourself in a visually stunning world that changes as you progress.
- **Persistent Progression:** High scores, currency, and upgrades are automatically saved between sessions.

## Project Structure

- `phantoms_assasin.py`: The core game script. Contains all game logic, engine systems, AI agents, particle effects, world generation, and audio synthesis.
- `phantom_chase_save.json`: Auto-generated save file containing the player's progress and high scores (ignored in version control).

## Requirements

Ensure you have Python 3.8+ installed along with the required libraries:

```bash
pip install pygame numpy
```

## How to Play

1. Run the main game script to start the application:
   ```bash
   python phantoms_assasin.py
   ```
2. Navigate the boot screens and main menu.
3. Master your jumps, dashes, and attacks to outrun and outsmart the Neural Hunter.
4. Collect coins to purchase upgrades in the shop and push for new high scores!

## Controls
- **Jump:** `Space` or `Up Arrow` (Press again in mid-air for a Double Jump)
- **Dash:** `Left Shift` or `Z`
- **Shoot:** `X` or `Mouse Click`
- **Pause:** `Escape` or `P`

## License

This project is intended for personal development and demonstration of Pygame capabilities, AI implementations, and procedural generation techniques.
