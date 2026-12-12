---
name: juice
description: Add game feel to ONE gameplay event ("player lands", "enemy hit") with reusable scenes/fx/ effects tuned in data/juice_settings.tres - squash, hit-stop, screen shake, particles, flash, sound. Tests that time scale and camera offset reset, then shows frames and asks for a playtest.
argument-hint: <event, e.g. "player lands">
disable-model-invocation: true
allowed-tools: Bash(uv run tools/dev.py *) PowerShell(uv run tools/dev.py *)
---

# Juice one event

Event: $ARGUMENTS. One event per pass. If more were given, ask which one goes first.

## Rules

- Effects live in reusable code under `scenes/fx/`: an autoload `Juice` (`res://scenes/fx/juice.gd`)
  for the global effects (hit-stop, shake) plus small components in `scenes/fx/<effect>/`
  (`<effect>.gd`, plus `<effect>.tscn` for particles) for per-node effects. Gameplay code makes one
  call per effect (`Juice.hit_stop(...)`) or connects an existing signal (`Player.landed`,
  `Player.jumped`); it never builds tweens inline.
- Every magnitude and duration lives in `data/juice_settings.tres` (`class_name JuiceSettings`), not
  in code. That includes an accessibility switch `reduce_shake` that turns off screen shake. Add a
  `reduce_flashing` switch too the first time you add flashes.
- If the `Juice` autoload isn't registered yet, stop and ask. The human adds it (Project Settings >
  Globals > Autoload, or godot-ai's `autoload_manage` while the editor is open), or approves you
  editing `project.godot` with the editor closed.
- Check every engine call with the `godot-api` skill (`uv run tools/dev.py lookup Tween.set_trans`).

## Checklist (pick what fits the event, and say why you skipped the rest)

1. **Anticipation:** a short wind-up before the action. For player-triggered actions keep it under
   ~0.05 s, or input feels laggy.
2. **Squash and stretch:** tween the `Visual` node's `scale` (for example `Vector2(1.25, 0.8)` and
   back, `Tween.TRANS_BACK`, `Tween.EASE_OUT`). Never scale the `CharacterBody2D` or its collision.
   `Visual.scale.x` also carries the facing sign (`1.0` / `-1.0`, see `player.gd`): multiply by it and
   return to the current facing, not to `1.0`.
3. **Hit-stop:** a few frames of near-freeze through `Engine.time_scale`, restored by a timer that
   ignores time scale (snippet below). Keep it in the autoload: a node freed mid-`await` would leave
   the game stuck in slow motion.
4. **Screen shake:** trauma-based (strength = max_offset × trauma²). Tween
   `get_viewport().get_camera_2d()`'s `offset` through a few random offsets with falloff, ending at
   exactly `Vector2.ZERO`. At 320x180 a few pixels is already a lot; use whole-pixel offsets. Create the
   tween on the camera (`cam.create_tween().set_ignore_time_scale(true)`), so it dies with the camera and
   keeps playing during hit-stop. `kill()` the previous shake tween before starting a new one. Do nothing
   when `reduce_shake` is on.
5. **Particles:** a one-shot `CPUParticles2D` (or `GPUParticles2D`) scene: `one_shot = true`, then
   `emitting = true`. Free it on its `finished` signal. Square, unfiltered particles fit pixel art.
6. **Flash:** tween the sprite's `modulate` to a tint and back. `modulate` multiplies, so it can't
   make a sprite whiter than its texture. A pure-white hit flash needs a shader: propose it and ask
   before adding one.
7. **Sound:** an `AudioStreamPlayer2D` (or `AudioStreamPlayer` for UI) with
   `pitch_scale = randf_range(0.9, 1.1)` for variety. Use WAV for short SFX (`assets/audio/`).
   `Engine.time_scale` does not slow audio.

Tweens come from `create_tween()`. Never use `Tween.new()` and never reuse a finished tween.

Hit-stop sketch for `res://scenes/fx/juice.gd`:

```gdscript
const SETTINGS: JuiceSettings = preload("res://data/juice_settings.tres")


func hit_stop(duration: float) -> void:
	Engine.time_scale = SETTINGS.hit_stop_time_scale
	# create_timer(time_sec, process_always, process_in_physics, ignore_time_scale)
	await get_tree().create_timer(duration, true, false, true).timeout
	Engine.time_scale = 1.0
```

## Test: nothing gets stuck

Add or extend `test/unit/test_juice.gd` along these lines:

```gdscript
extends GutTest


func after_each() -> void:
	Engine.time_scale = 1.0  # a failed test must not leave the next one in slow motion


func _wait_real(seconds: float) -> void:
	await get_tree().create_timer(seconds, true, false, true).timeout


func test_shake_returns_camera_offset_to_zero_even_during_hit_stop() -> void:
	var cam: Camera2D = Camera2D.new()
	cam.process_callback = Camera2D.CAMERA2D_PROCESS_PHYSICS
	add_child_autofree(cam)
	cam.make_current()
	Juice.hit_stop(0.2)
	Juice.shake(1.0)
	await _wait_real(0.5)
	assert_eq(cam.offset, Vector2.ZERO)
	assert_eq(Engine.time_scale, 1.0)
```

Also assert that squashed nodes return to their rest `scale` (with the facing sign), and that
`reduce_shake = true` leaves the offset at `Vector2.ZERO` throughout. The settings `.tres` is shared, so
reset `reduce_shake` in `after_each`. Don't assert exact magnitudes: those are tuning.

## Verify and show

1. Run the `verify` skill: `check`, `test`, `smoke`.
2. Frames: headless can't show juice. Make the event fire at a known frame (for example a debug
   scene that triggers it at frame 30), then shoot around it:
   `uv run tools/dev.py shot res://<scene>.tscn 31`, then 34, 40 and 60. Read each PNG and describe
   what changes between them (squash visible? shake offset? particles? back to rest by the last one?).
3. Ask for a human playtest: what to trigger, what to feel for ("does the landing feel weightier
   without feeling sticky?"), and a reminder to try `reduce_shake`. Juice is judged by hands, not
   tests. Adjust magnitudes afterwards with `/tune`.
