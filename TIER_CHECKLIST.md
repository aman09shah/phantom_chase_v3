# Tier Change Checklist

A repeatable process for making and verifying tier-based changes to the game.

## Before starting a tier

- [ ] Working tree is clean (`git status`) — no leftovers from a previous tier
- [ ] Note the current commit hash as this tier's rollback point
- [ ] Write down in 1-2 sentences what this tier is supposed to change (scope)
- [ ] Run the full test suite once as a baseline (`python -m pytest -q`) — confirm green before touching anything

## During the tier

- [ ] Make changes in small, separately-committable steps rather than one giant diff
- [ ] Commit as you go with clear messages (easier to revert one step instead of the whole tier)
- [ ] Avoid touching files/systems outside the tier's stated scope

## After the tier — verify before moving on

- [ ] Run the full test suite — must be 100% green
- [ ] Launch the actual game and play it for real (menu, start a run, play a bit, pause/quit)
- [ ] Visually compare against the previous tier — does anything look different that shouldn't?
- [ ] Check performance/frame pacing hasn't regressed (no stutter, no slowdown)
- [ ] Check the save file still loads correctly (no corruption/format break)
- [ ] `git status` clean, everything intended is committed, nothing stray left behind
- [ ] Push to `v3/main` only after the above all pass
- [ ] Confirm in plain terms what changed — if it can't be explained simply, slow down before the next tier
