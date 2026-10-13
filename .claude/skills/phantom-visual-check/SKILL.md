---
name: phantom-visual-check
description: >
  Verify a change to how Phantom Chase looks by rendering it and looking at the frames,
  rather than by reading the code or trusting the test suite. Use when changing drawing,
  sprites, menus, the shop preview panel, animation, or anything a player sees, and before
  claiming any such change works. Covers tools/golden_frames.py, tools/filmstrip.py, and
  what the suite cannot catch.
---

# Looking at Phantom Chase, instead of reasoning about it

The test suite is large and green almost all of the time. It still does not know what the
game looks like. Every visual bug this project has had was found by rendering frames and
looking at them, and several of them were sitting inside passing tests at the time:

- the player's pose strobing between ground and air poses ~30x a second on flat ground
- the shop preview drawing the bot upscaled from a 72px thumbnail, so it looked pixelated
- the dash and jump vignettes snapping part-way through, because they shared one clock
- magnet coins fading out ~112px short of the bot they were supposed to reach
- a `yes -> no` stat drawing a full-width red bar, as if it were a quantity
- revive tokens drawn as two circles alone in the dark, with no bot beside them

**So: render it and look. A passing suite is not evidence about appearance.**

## The three tools

All of them run headless (`SDL_VIDEODRIVER=dummy`), freeze the clock, seed the RNGs, and
call `paths.scratch()` before importing the game, so they play on a fresh save and write no
real one. Two captures of unchanged code are byte-identical — that is the whole basis of
the compare. (A bare `chdir` is not enough: the game's files live in the per-user data
folder, not the current one.)

### Did this change what the game looks like?

    python tools/golden_frames.py capture BEFORE_DIR    # before the change
    # ...make the change...
    python tools/golden_frames.py capture AFTER_DIR
    python tools/golden_frames.py compare BEFORE_DIR AFTER_DIR

56 frames: menus, three points of a real run, forced effects (stealth, rage, the gun, the
heli bomber), pause, continue, game over, countdown, guide, settings, stats, and the shop.
Every differing frame is listed with a percentage. **0.000% everywhere means nothing moved.**

Use this for work that should *not* change appearance — refactors, performance work, moving
code between modules. A non-zero row you did not expect is the finding.

### Does the character animate well?

    python tools/filmstrip.py OUT.png --start 20 --every 3 --zoom 6

Consecutive frames of a real run, cropped to the player, each labelled with the physics
behind it (vertical speed, grounded flag, distance). `golden_frames` captures unrelated
moments, so it cannot answer this. **Read the G column before blaming the artwork** — the
pose strobe was a grounded-flag bug, not an art bug.

### Does a specific screen look right?

Write a throwaway script in the scratchpad. The pattern that matters:

```python
os.environ['SDL_VIDEODRIVER'] = 'dummy'
sys.path.insert(0, PROJECT_ROOT)
from phantom_chase import paths
paths.scratch()                       # before the game import: no real save or run history
from phantom.headless import game
CLOCK = [0]
game.pygame.time.get_ticks = lambda: CLOCK[0]                    # sample exact moments
```

Then set `CLOCK[0]`, call `G.draw()`, and `pygame.image.save` a crop. Build a **contact
sheet** — one column per thing, one row per timepoint, each cell labelled — and read it with
the Read tool, which can view images. One image beats twelve.

## Anything that animates needs several frames, not one

This is the lesson that keeps recurring. A single still of a moving thing proves almost
nothing: the pixelation and the snapping both lived in frames a lone capture never landed on.

When sampling, **give each scene its own period** and sample across it. The shop vignettes
run on their own clocks — the blaster's arc 1.2 s, the dash 1.6 s, the two-hop jump 2.0 s,
the fallback pose cycle 3.0 s. Sampling all of them on one shared outer loop is exactly the
bug that produced the snapping in the first place.

`golden_frames` now samples nine shop rows across four points each. If you add a vignette,
add its row to that list, or it has no coverage.

## What the suite can and cannot do

`tests/test_shop.py::test_no_vignette_is_an_almost_empty_stage` is a **floor**: it fails if a
scene goes blank or nearly so. It measures ~0.021 for the thinnest real scene and ~0.058 for
the fullest, and it passed the whole time the revive tokens were two dots in the dark.
**A green run there is not a claim that anything looks right.**

If a visual bug gets through, add the frames that would have shown it to `golden_frames`,
not an assertion that re-states the fix.

## Before saying a visual change works

1. Render it. 2. Look at the frames — all of them, across the cycle, for every variant.
3. Say what you actually saw. If you did not look, say that instead.
