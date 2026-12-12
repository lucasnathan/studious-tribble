# 320x180 base resolution, integer scaling, GL Compatibility, physics interpolation on

Date: 2026-12-12

## Context
Pixel-art 2D platformer. Pixel art needs crisp pixels with no uneven scaling. 320x180 is 16:9 and
scales by whole numbers to 1280x720 (x4), 1920x1080 (x6) and 2560x1440 (x8). The game is 2D only, so the
Forward+ renderer's 3D features are not needed, and GL Compatibility runs on the widest range of hardware.
Physics interpolation smooths movement on monitors faster than the 60 Hz physics tick.

## Decision
In `project.godot` we will use: viewport 320x180, window override 1280x720, stretch mode `viewport`,
scale mode `integer`; default canvas texture filter Nearest; `rendering/2d/snap/snap_2d_transforms_to_pixel`
on; renderer `gl_compatibility` (desktop and mobile); `physics/common/physics_interpolation` on, so
movement code runs in `_physics_process` and every `Camera2D` uses `process_callback = 0` (physics).
Physics layer names: 1 world, 2 player, 3 enemies, 4 pickups.

## Status
Proposed

## Consequences
- On screens that are not a whole multiple of 320x180 the game shows black bars. That is the price of
  even pixels.
- Everything (UI included) is laid out at 320x180; UI needs a pixel font at native size.
- With interpolation on, teleports need `reset_physics_interpolation()` (and `reset_smoothing()` on the
  camera); `Player.respawn()` does both. A Camera2D left in idle mode makes the engine log an error,
  which fails the GUT run (seen during setup).
- Pixel snapping plus camera smoothing can show slight jitter on some setups: playtest it, and if it
  shows, the options are turning smoothing off or snapping only the camera.
- Some advanced rendering features exist only in Forward+. Switching renderer later is a one-line
  change plus a visual check.
