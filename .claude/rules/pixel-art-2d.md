---
paths:
  - "scenes/**"
  - "assets/**"
  - "data/**"
---

# Pixel art in 2D (Godot 4.7.2)

The settings below are in `project.godot` and recorded in
`docs/decisions/2026-12-12-pixel-art-resolution-and-renderer.md`. Don't change them per scene or per node;
if one seems wrong, propose a new ADR.

## Resolution and scaling
- The game renders at **320x180** (`display/window/size/viewport_*`) and is scaled up by whole numbers
  (`window/stretch/mode="viewport"`, `scale_mode="integer"`). The default window is 1280x720 (x4).
- 1 world unit = 1 game pixel. Sizes, speeds and positions in scenes and `.tres` files are in game pixels.
- Keep positions of static things on whole pixels in scenes (`Vector2(48, 160)`, not `Vector2(48.5, 160)`).
  `rendering/2d/snap/snap_2d_transforms_to_pixel=true` snaps moving things when drawing.
- UI at 320x180 needs a pixel font used at its native size (or a whole multiple). A default-theme font at
  that resolution is blurry and huge; ask which font to use before building UI.

## Filtering and imports
- `rendering/textures/canvas_textures/default_texture_filter=0` (Nearest) makes every 2D texture crisp.
  Don't set `texture_filter` on individual nodes unless something must be smooth on purpose (say why).
- PNG imports: keep the 2D defaults (Compress > Mode = Lossless, no mipmaps). If a sprite looks smeared,
  check in the Import dock that it wasn't switched to VRAM compression. A human changes import settings in
  the Import dock and clicks Reimport; never edit `.import` files.
- Assets need a row in `docs/ASSETS.md` (source, license, AI-generated or not) in the same commit.

## Characters
- Origin at the feet: the `CharacterBody2D` root sits where the feet touch the ground, so standing on
  the ground means `position.y` = ground top (+Y is down).
- Sprites: `AnimatedSprite2D` with `centered = true` and `offset = Vector2(0, -frame_height / 2)`
  puts the bottom of the frame at the origin. Trim empty space under the feet, or include it in the offset.
- Put the sprite (and any placeholder shapes) under a `Visual` Node2D. Facing: set `Visual.scale.x` to
  `1.0` or `-1.0` (what `player.gd` does), or `flip_h` on the sprite; pick one per character. Never flip or
  scale the `CharacterBody2D` or its `CollisionShape2D`.
- Collision: `RectangleShape2D` sized to the body (not the whole frame), on the root body, with the
  `CollisionShape2D` at `position.y = -height / 2` so its bottom is at the feet. Change `size` on the shape,
  never the node's scale.
- Movement numbers live in a Resource (`data/player_movement.tres` for the player); see `/tune`.

## Levels and tiles
- Levels use `scenes/levels/level.gd` (`class_name Level`): set `player`, `spawn` (a `Marker2D` named
  `PlayerSpawn`) and `fall_limit_y`.
- Tiles: `TileMapLayer`, one node per layer (`TileMap` is deprecated in 4.x). Physics, one-way collision and
  terrain live in the shared `TileSet` resource. Tile size is an open question in the GDD until art exists;
  don't pick one silently.
- Until a tileset exists, geometry is `StaticBody2D` + `CollisionShape2D` + a placeholder `Polygon2D`
  (see `test_level.tscn`). One-way platforms set `one_way_collision = true` on the `CollisionShape2D`.

## Camera
- `Camera2D` must have `process_callback = 0` (physics). With physics interpolation on, the engine forces
  it anyway and logs "Camera2D overridden to physics process mode", which GUT reports as a failure (verified).
- After teleporting what the camera follows, call `reset_physics_interpolation()` on the body and
  `reset_smoothing()` on the camera (`Player.respawn()` does both).
- Per-level bounds: the camera's `limit_left/top/right/bottom`, in game pixels.

## Checking your work
Headless runs render nothing. After changing visuals run `/verify`, then `uv run tools/dev.py shot <scene>` and
Read the PNG: crisp pixels, feet on the ground, nothing cut off at 320x180, UI readable.
