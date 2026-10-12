# Skills

Dropped in here so they load automatically for this project.

## Written for this project

- **`phantom-visual-check`** — how to verify a change to how the game looks: the headless
  capture tools, contact sheets, and why one still of an animation proves nothing.

## Vendored

Copied unmodified from upstream, so they can be refreshed by copying again.

| Skill | From | Licence |
|---|---|---|
| `game-feel`, `platformer`, `performance-optimization`, `level-design`, `audio-design` | [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) | Apache-2.0 |
| `verification-before-completion`, `systematic-debugging`, `brainstorming`, `writing-plans`, `executing-plans`, `test-driven-development`, `writing-skills` | [obra/superpowers](https://github.com/obra/superpowers) | MIT |
| `handoff`, `grill-me`, `grilling`, `writing-for-agents` | [mattpocock/skills](https://github.com/mattpocock/skills) | MIT |

Full licence texts sit beside this file.

`handoff` and `grill-me` set `disable-model-invocation`, so they are invoked by hand
(`/handoff`, `/grill-me`) rather than picked up automatically. The `agents/openai.yaml`
files inside the mattpocock skills are for other harnesses and are inert here.

**`brainstorming/scripts/` ships a local server** (~1,100 lines of Node and bash) for an
optional "visual companion" browser tab that shows mockups during a design conversation.
It binds 127.0.0.1 on a random port, authenticates with a per-session token, writes
owner-only files under the OS temp directory, and times out when idle. It runs only if the
companion is offered and accepted, and it needs Node on PATH. Nothing else here needs it:
deleting that folder leaves the rest of the skill working, at the cost of the SKILL.md
referring to a companion that is no longer there.

### Why these

**Making the game**

- **`level-design`** — pacing and flow as a tension/rest curve, encounter design, player
  metrics. Checked: it contains no engine-specific content at all. The closest thing here
  to a method for the difficulty curve going flat a kilometre in.
- **`game-feel`** — tuned numbers for juice: trauma-decay screen shake, hit-stop,
  squash-and-stretch. For near-miss and death feedback.
- **`platformer`** — coyote time, jump buffering, variable jump height, with the ranges
  that make a runner feel fair rather than cheap.
- **`audio-design`** — the loudness work in `tools/bake_audio.py` already covers the mixing
  half; SFX variation (a sound that fires constantly turning into a machine gun) and
  ducking are the parts that are not done here.
- **`performance-optimization`** — measure-first profiling and frame-budget reasoning.

**Working on it**

- **`verification-before-completion`** — evidence before claims. Do not call something
  fixed without having run the thing that proves it.
- **`systematic-debugging`** — root cause before fix. The pose strobe and the
  one-directional adaptive difficulty were both symptoms pointing away from their cause.
- **`test-driven-development`** — red-green-refactor, which is what `CLAUDE.md` already
  asks for; this is the discipline written out.
- **`brainstorming`**, **`writing-plans`**, **`executing-plans`** — the design conversation
  before the code, a plan with file paths and per-step verification, then running it.
- **`grill-me`** / **`grilling`** — an interview that will not stop until every branch of a
  plan is resolved. Worth running before building something player-facing.
- **`handoff`** — compacts a session into a document a fresh one can continue from. Written
  to the OS temp directory, not the repo.
- **`writing-skills`**, **`writing-for-agents`** — for writing more skills and for editing
  `CLAUDE.md` well.

### Dead cross-references

The upstream skills point at siblings from their own repos using that repo's naming
(`superpowers:writing-plans`, or a "Related skills" list). Where the named skill is in this
folder, it means that one. Referenced but **not installed**: `subagent-driven-development`,
`using-git-worktrees`, `requesting-code-review`, `receiving-code-review`, `camera-systems`,
`physics-tuning`, `procedural-gen`, `prototype-fast`, and the engine-specific skills
(`godot-*`, `unity-*`). Ignore those pointers.

For code review, use the built-in `/code-review` rather than a community one.

### Deliberately not installed

- **`pygame-core`** — covers the event queue, delta time and `convert_alpha()`. This project
  is well past all of it, and it does not cover `smoothscale`, surface caching, headless
  rendering or vsync, which are the parts that actually bite here.
- **`game-ui-ux`** — reads as Godot stretch-mode settings and Unity CanvasScaler snippets.
  `phantom_chase/screen.py` already owns fixed-resolution layout, `SCALED` and render-scale
  choice, and `phantom_chase/pad.py` already does controller mapping and remapping.
- **`create-game-assets`** — an image-generation and asset-file pipeline. There are no sprite
  files here; the art is drawn in code.
- **`camera-systems`** — a side-scrolling runner barely has a camera problem.
- **Pixel-art skills** — the sprites are not pixel art. They are vector primitives drawn at
  4x oversample and `smoothscale`d down. A palette-locked pixel-placement skill would fight
  the renderer.
- **Web visual-design and design-system skills** (`design-for-ai`, `color-palette-skill`,
  `ux-ui-agent-skills` and similar) — built around WCAG contrast gates, design tokens and
  font pairings. At least two of them would fail this game on contrast and push exactly the
  change that was played, rejected and reverted. See the settled decision in `CLAUDE.md`.
- **Playwright/Puppeteer visual-regression skills** — web-only. `tools/golden_frames.py`
  already does this properly for pygame.
