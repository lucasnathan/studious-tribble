---
name: verify
description: Run this project's Godot gate (script check, GUT tests, smoke run, screenshot) and report real exit codes. Use after changing any .gd, .tscn, .tres, project.godot or asset, and always before saying work is done, fixed, working or ready to commit.
allowed-tools: Bash(uv run tools/dev.py *) PowerShell(uv run tools/dev.py *) Read
---

# Verify a change

Evidence, not vibes: you may only say "works", "fixed" or "done" if this run's output shows it.

## 1. Run the gate

From the project root, run each command as its own tool call, typed exactly as written (forward
slashes, no `cd`, no `&&`/`;` chains) so the pre-approved permission rule matches. Give each call a
5-minute tool timeout: the first run after a pull may re-import.

```
uv run tools/dev.py check
uv run tools/dev.py test
uv run tools/dev.py smoke
```

`uv run tools/dev.py all` runs the same three and stops at the first failure. Use it when you only
need a yes/no; run them one by one when you need to see every failure.

Narrower runs are fine while iterating, never as the final gate:
- `uv run tools/dev.py check res://path/to/file.gd` (one or more scripts)
- `uv run tools/dev.py test -gselect=<test file name without .gd>`
- `uv run tools/dev.py smoke res://scenes/<category>/<name>/<name>.tscn 600` (a specific scene, more frames)

`smoke` with no arguments runs the main scene. If you changed a scene that main does not instance,
smoke that scene too.

## 2. Look at it if anything visual changed

Visual = scenes, sprites, tiles, materials, shaders, camera, resolution/scaling, UI, particles.

```
uv run tools/dev.py shot res://scenes/<category>/<name>/<name>.tscn 60
```

`shot` opens a real window (headless renders no pixels), so it needs a desktop session with a GPU. The
last output line is the PNG's absolute path: Read it. Then write two short lists:
- **Intended:** what the change should look like.
- **Seen:** what is actually in the image (framing at 320x180, facing direction, crisp vs blurry
  pixels, feet on the ground, missing or black areas, draw order, UI placement).

If they differ, say so plainly and treat it as a failure. Don't explain away a wrong image. If a
behaviour only shows over time, shoot several frame counts (for example 30, 45 and 90).

## 3. Report

One line per command:

```
check  exit 0  - 14 scripts, 0 errors
test   exit 1  - 23 passed, 1 failed: test_player.gd::test_jump_height (expected 2.0, got 1.4)
smoke  (not run - test failed first)
shot   exit 0  - .agent-out/shots/main-20260924-181500.png: <one sentence on what it shows>
```

- Read the exit code from the tool result: a non-zero exit shows as `Exit code N`, and no error
  means 0. Never invent one.
- Quote the real error lines (`res://file.gd:LINE: message`, GUT failure names, smoke's error
  count). Don't paraphrase them.
- Any non-zero exit means the work is NOT done: fix it and run the gate again, or report it as
  unresolved with the output. Don't weaken, skip or delete a test to get green.
- List anything you could not run, and why (for example "shot: no desktop session").

## 4. When the tools themselves are broken

If a command fails before it tests your change (Godot not found, version mismatch, uv or Python
errors, missing `.godot` cache, timeout on import), run:

```
uv run tools/dev.py doctor
```

Report its `FAIL` and `WARN` lines with their fix hints to the human. Don't change their machine
setup (installs, PATH, environment variables) yourself. After the fix, start again from step 1.
