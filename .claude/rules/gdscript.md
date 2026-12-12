---
paths:
  - "**/*.gd"
---

# GDScript rules (Godot 4.7.2, GDScript 2.0)

Names and behaviours below were checked against the 4.7.2 API dump in `.godot-api/` and the 4.7.2 parser
(in a sibling 3D project, so some examples are 3D), except where marked. For anything else you are not sure of: `uv run tools/dev.py lookup Class.member`.

## Godot 3 -> 4: never write the left column
| Godot 3 (does not exist / does not parse) | Godot 4.7 |
|---|---|
| `yield(obj, "sig")` | `await obj.sig`, `await get_tree().create_timer(0.5).timeout`, `await get_tree().process_frame` |
| `export var x = 1`, `export(int, 0, 9) var x` | `@export var x: int = 1`, `@export_range(0, 9) var x: int = 0` |
| `onready var s = $S` | `@onready var s: AnimatedSprite2D = $S` |
| `tool` | `@tool` (first line of the file) |
| `var x = 0 setget set_x, get_x` | `var x: int = 0: set = set_x, get = get_x`, or inline `set(value):` / `get:` blocks |
| `connect("sig", self, "_on_sig")` | `sig.connect(_on_sig)`; extra args: `sig.connect(_on_sig.bind(3))` |
| `emit_signal("hit", 3)` | `hit.emit(3)` (the string form still runs but is not checked) |
| `scene.instance()` | `scene.instantiate()` |
| `KinematicBody`, `KinematicBody2D` | `CharacterBody3D`, `CharacterBody2D` |
| `move_and_slide(velocity, Vector3.UP)` | set the `velocity` (and `up_direction`) properties, then `move_and_slide()` with no args |
| `Spatial`, `translation` | `Node3D`, `position` |
| `Sprite`, `AnimatedSprite`, `Position2D`, `Position3D` | `Sprite2D`, `AnimatedSprite2D`, `Marker2D`, `Marker3D` |
| `Reference`, `Transform`, `Quat`, `PoolStringArray` | `RefCounted`, `Transform3D`, `Quaternion`, `PackedStringArray` |
| `File`, `Directory` | `FileAccess.open(path, FileAccess.READ)`, `DirAccess` |
| `Tween.new()`, `SceneTreeTween` | `create_tween()` (a `Tween.new()` is invalid) |
| `TileMap` | `TileMapLayer`, one node per layer |
| `rand_range`, `stepify`, `range_lerp` | `randf_range` / `randi_range`, `snappedf`, `remap` |
| `deg2rad`, `rad2deg`, `db2linear`, `str2var`, `var2str` | `deg_to_rad`, `rad_to_deg`, `db_to_linear`, `str_to_var`, `var_to_str` |
| `to_json`, `parse_json` | `JSON.stringify`, `JSON.parse_string` |
| `OS.get_ticks_msec()` | `Time.get_ticks_msec()` |
| `Engine.editor_hint` | `Engine.is_editor_hint()` |
| `get_tree().change_scene(path)` | `get_tree().change_scene_to_file(path)` |
| `update()`, `raise()`, `empty()` | `queue_redraw()`, `move_to_front()`, `is_empty()` |
| `get_world()`, `filename`, `znear` / `zfar` | `get_world_3d()`, `scene_file_path`, `near` / `far` |
| `set_as_toplevel(true)`, `get_slide_count()` | `top_level = true`, `get_slide_collision_count()` |
| `v.clamped(n)`, `v.linear_interpolate(w, t)`, `s.is_valid_integer()` | `v.limit_length(n)`, `v.lerp(w, t)`, `s.is_valid_int()` |
| `BUTTON_LEFT`, `TYPE_REAL` | `MOUSE_BUTTON_LEFT`, `TYPE_FLOAT` |
| `space.intersect_ray(from, to)` | `space.intersect_ray(PhysicsRayQueryParameters3D.create(from, to))` |
| `master` / `puppet` / `remote` | `@rpc("any_peer", "call_local")` |
| `.shader`, `hint_albedo` / `hint_color` (not verified here) | `.gdshader`, `source_color` |

## What the check catches, and what it does not
Verified on 4.7.2: `dev.py check` and the edit hook catch removed keywords, unknown class names, unknown global
functions, wrong names on `self`, unknown enum constants, wrong argument counts and untyped declarations.
They do NOT catch a wrong method or property on ANOTHER object, even a typed one (`node.translation = ...`,
`scene.instance()`): in this project that is only an editor warning, and it fails at runtime. So look those up,
and make `test`/`smoke` actually run the code you changed.

## Typing (untyped declarations are compile errors here)
- Type every `var`, parameter, return (`-> void`), signal parameter (`signal hit(damage: int)`) and lambda
  (`func(x: int) -> int:`). Untyped `const` and `for` variables are accepted; `for i: int in range(3):` is fine too.
- Use `:=` only when the right side has a static type. These return Variant and FAIL with `:=`:
  `abs`, `clamp`, `lerp`, `min`, `max`, `sign`, `snapped`, `wrap`, `floor`, `ceil`, `round`, and element access on an
  untyped `Array`/`Dictionary`. Use the typed variants (`absf`/`absi`, `clampf`/`clampi`, `lerpf`, `minf`/`mini`,
  `maxf`/`maxi`, `signf`/`signi`, `snappedf`, `wrapf`, `floorf`, `roundi`) or write the type: `var x: float = lerp(a, b, t)`.
- Prefer typed containers: `var a: Array[int]`, `var d: Dictionary[String, int]` (4.4+); then `var x := a[0]` works.
- `instantiate()` returns `Node`; `load()` and `duplicate()` return `Resource`. Cast to what you need:
  `var p := PLAYER_SCENE.instantiate() as Player`, `var s := stats.duplicate() as PlayerStats`.
- `$Path` / `get_node()` return `Node`; declare the real type: `@onready var sprite: AnimatedSprite2D = $Visual/Sprite`.
- A function with a return type must return on every path ("Not all code paths return a value").
- `class_name` names are global: an inner class or another script with the same name is a parse error.

## Behaviour that differs from what you may expect
- Overriding `_ready`/`_process`/`_physics_process`/`_input`/`_init` or any normal method does NOT run the
  parent's version (verified): call `super()` or `super._ready()` yourself when the parent does work.
  Exception: `_notification(what)` runs at EVERY script level automatically; never call `super._notification()`
  (verified: the parent's handler would then run twice).
- `$Node` in a plain `var` initializer is an error; use `@onready`. `@onready` values are only set right before
  `_ready()`. `@export @onready` on the same var is an error.
- `preload("res://...")` resolves at compile time (constant path, file must exist); `load(path)` at runtime.
  Use `preload` for scenes/resources a script always needs, stored in a `const`.
- Resources loaded from a `.tres` are shared by everyone who loads that file: changing a field changes it for all.
  For per-instance runtime state, `duplicate()` it (or use `resource_local_to_scene`).
- Call `create_tween()` on the node being animated (the tween is killed when that node is freed); make a new
  tween per animation instead of reusing one.
- `@tool` scripts run inside the editor: guard gameplay code with `if Engine.is_editor_hint(): return`.
- Physics interpolation is ON (`project.godot`): move bodies, cameras and anything that follows them in
  `_physics_process`, not `_process`, and call `reset_physics_interpolation()` right after teleporting a node.
  A `Camera2D` needs `process_callback = Camera2D.CAMERA2D_PROCESS_PHYSICS` (0).

## Valid newer syntax (do not "fix" it back)
- Typed dictionaries `Dictionary[K, V]` (4.4). `@export_tool_button("Label") var b: Callable = do_it` (4.4,
  only in `@tool` scripts).
- `@export_storage`, `@export_custom` (4.3). Typed `for` variables.
- `@abstract` classes and bodyless `@abstract func cry() -> void` (4.5).
- Variadic functions `func sum(first: float, ...rest: Array) -> float:` (4.5).
- Traits and structs do NOT exist in 4.7 (they are only proposals; verified: `trait`, `uses` and `struct` do not parse).

## Style
- TAB indentation; one space-indented line in a tab-indented file is a parse error. LF, UTF-8 without BOM.
- Order: `@tool`, `class_name`, `extends`, `##` doc comment, signals, enums, constants, `@export` vars, other vars,
  `@onready` vars, built-in virtuals (`_ready`, `_process`, ...), public methods, private `_methods`, inner classes.
- snake_case for functions/variables/files, PascalCase for classes and nodes, CONSTANT_CASE for constants,
  signals named as past-tense events (`died`, `health_changed`), handlers `_on_<node>_<signal>`.
- `##` doc comments on the class and on public members that are not obvious.
- After editing, the hook runs the check on the file; before calling work done run `/verify`.
