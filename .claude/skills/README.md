# Skills

Dropped in here so they load automatically for this project.

## Written for this project

- **`phantom-visual-check`** — how to verify a change to how the game looks: the headless
  capture tools, contact sheets, and why one still of an animation proves nothing.

## Vendored

Copied unmodified from their upstream repos, so they can be refreshed by copying again.
Their "Related skills" sections point at skills from those repos that are *not* installed
here; those references are dead and can be ignored.

| Skill | From | Licence |
|---|---|---|
| `game-feel` | [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) | Apache-2.0 |
| `platformer` | same | Apache-2.0 |
| `performance-optimization` | same | Apache-2.0 |
| `verification-before-completion` | [obra/superpowers](https://github.com/obra/superpowers) | MIT |

Full licence texts: `LICENSE-Apache-2.0-gamedev-skills.txt`, `LICENSE-MIT-superpowers.txt`.

### Why these four

- **`game-feel`** — concrete tuned numbers for juice (trauma-decay screen shake, hit-stop,
  squash-and-stretch), engine-neutral. Relevant to near-miss and death feedback.
- **`platformer`** — coyote time, jump buffering, variable jump height, with the ranges that
  make a runner feel fair rather than cheap. Worth checking the jump against.
- **`performance-optimization`** — measure-first profiling and frame-budget reasoning.
- **`verification-before-completion`** — evidence before claims: do not call something fixed
  without having run the thing that proves it. This is the habit that catches "the tests
  passed so the shop must look right".

### Deliberately not installed

- `pygame-core` (same upstream) — covers the event queue, delta time and `convert_alpha()`.
  This project is well past all of it, and it does not cover `smoothscale`, surface caching,
  headless rendering or vsync, which are the parts that actually bite here.
- Pixel-art skills — the sprites are not pixel art. They are vector primitives drawn at 4x
  oversample and `smoothscale`d down. A palette-locked pixel-placement skill would fight
  the renderer.
- Playwright/Puppeteer visual-regression skills — web-only. `tools/golden_frames.py` already
  does this properly for pygame.
