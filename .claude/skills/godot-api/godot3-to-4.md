# Godot 3.x -> 4.7 renames

Models trained on old tutorials write the left column. Every right-column name was checked to exist in
this project's Godot 4.7.2 API dump (`.godot-api/`), and every left-column name in the first three
tables was checked to be absent. Re-check any single name with `uv run tools/dev.py lookup <Name>`.

## Classes

| 3.x (gone) | 4.7 | note |
|---|---|---|
| `Spatial` | `Node3D` | |
| `KinematicBody` | `CharacterBody3D` | set `velocity`, then `move_and_slide()` with no args |
| `KinematicBody2D` | `CharacterBody2D` | |
| `KinematicCollision` | `KinematicCollision3D` | |
| `RigidBody` | `RigidBody3D` | |
| `StaticBody` | `StaticBody3D` | |
| `Area` | `Area3D` | |
| `CollisionShape` | `CollisionShape3D` | |
| `MeshInstance` | `MeshInstance3D` | |
| `Camera` | `Camera3D` | |
| `DirectionalLight` | `DirectionalLight3D` | |
| `OmniLight` | `OmniLight3D` | |
| `SpotLight` | `SpotLight3D` | |
| `RayCast` | `RayCast3D` | |
| `Position3D` | `Marker3D` | |
| `Position2D` | `Marker2D` | |
| `Path` | `Path3D` | |
| `PathFollow` | `PathFollow3D` | |
| `SpringArm` | `SpringArm3D` | |
| `NavigationMeshInstance` | `NavigationRegion3D` | |
| `VisibilityNotifier` | `VisibleOnScreenNotifier3D` | |
| `VisibilityNotifier2D` | `VisibleOnScreenNotifier2D` | |
| `Particles` | `GPUParticles3D` | |
| `CPUParticles` | `CPUParticles3D` | |
| `Particles2D` | `GPUParticles2D` | |
| `GIProbe` | `VoxelGI` | |
| `BakedLightmap` | `LightmapGI` | |
| `SpatialMaterial` | `StandardMaterial3D` | |
| `CubeMesh` | `BoxMesh` | |
| `StreamTexture` | `CompressedTexture2D` | |
| `Sprite` | `Sprite2D` | 3D sprites: `Sprite3D` / `AnimatedSprite3D` |
| `AnimatedSprite` | `AnimatedSprite2D` | |
| `YSort` | `Node2D` | set `CanvasItem.y_sort_enabled` |
| `ViewportContainer` | `SubViewportContainer` | |
| `ToolButton` | `Button` | `flat = true` |
| `Reference` | `RefCounted` | |
| `FuncRef` | `Callable` | `obj.method` is already a Callable |
| `Transform` | `Transform3D` | |
| `Quat` | `Quaternion` | |
| `PoolByteArray` | `PackedByteArray` | |
| `PoolIntArray` | `PackedInt32Array` | or `PackedInt64Array` |
| `PoolRealArray` | `PackedFloat32Array` | or `PackedFloat64Array` |
| `PoolStringArray` | `PackedStringArray` | |
| `PoolVector2Array` | `PackedVector2Array` | |
| `PoolVector3Array` | `PackedVector3Array` | |
| `PoolColorArray` | `PackedColorArray` | |
| `File` | `FileAccess` | `FileAccess.open(path, FileAccess.READ)` |
| `Directory` | `DirAccess` | |
| `SceneTreeTween` | `Tween` | |
| `VisualServer` | `RenderingServer` | |
| `PhysicsServer` | `PhysicsServer3D` | |
| `Physics2DServer` | `PhysicsServer2D` | |
| `PhysicsDirectSpaceState` | `PhysicsDirectSpaceState3D` | |
| `Physics2DDirectSpaceState` | `PhysicsDirectSpaceState2D` | |
| `NetworkedMultiplayerENet` | `ENetMultiplayerPeer` | |

## Members

| 3.x (gone) | 4.7 | note |
|---|---|---|
| `Node3D.translation` | `Node3D.position` | |
| `Node3D.get_world` | `Node3D.get_world_3d` | |
| `Node3D.set_as_toplevel` | `Node3D.top_level` | property; setter `set_as_top_level()` |
| `Node.filename` | `Node.scene_file_path` | |
| `Node.pause_mode` | `Node.process_mode` | |
| `Node.PAUSE_MODE_PROCESS` | `Node.PROCESS_MODE_ALWAYS` | |
| `PackedScene.instance` | `PackedScene.instantiate` | |
| `SceneTree.change_scene` | `SceneTree.change_scene_to_file` | |
| `SceneTree.change_scene_to` | `SceneTree.change_scene_to_packed` | |
| `CharacterBody3D.get_slide_count` | `CharacterBody3D.get_slide_collision_count` | |
| `Camera3D.znear` | `Camera3D.near` | |
| `Camera3D.zfar` | `Camera3D.far` | |
| `CanvasItem.update` | `CanvasItem.queue_redraw` | |
| `CanvasItem.raise` | `CanvasItem.move_to_front` | |
| `Control.rect_position` | `Control.position` | |
| `Control.rect_size` | `Control.size` | |
| `Control.rect_min_size` | `Control.custom_minimum_size` | |
| `Control.margin_left` | `Control.offset_left` | same for top/right/bottom |
| `InputEventKey.scancode` | `InputEventKey.keycode` | |
| `Tween.interpolate_property` | `Tween.tween_property` | tweens come from `create_tween()` |
| `AnimatedSprite3D.playing` | `AnimatedSprite3D.is_playing` | start with `play()` |
| `Vector2.clamped` | `Vector2.limit_length` | |
| `Vector3.linear_interpolate` | `Vector3.lerp` | same for Vector2/Color |
| `String.is_valid_integer` | `String.is_valid_int` | |
| `String.empty` | `String.is_empty` | same for Array/Dictionary |
| `String.find_last` | `String.rfind` | |
| `Array.invert` | `Array.reverse` | |
| `Array.remove` | `Array.remove_at` | |
| `Engine.editor_hint` | `Engine.is_editor_hint` | |
| `OS.get_ticks_msec` | `Time.get_ticks_msec` | |
| `OS.get_unix_time` | `Time.get_unix_time_from_system` | |
| `OS.window_fullscreen` | `DisplayServer.window_set_mode` | `DisplayServer.WINDOW_MODE_FULLSCREEN` |
| `OS.get_screen_size` | `DisplayServer.screen_get_size` | |
| `JSON.print` | `JSON.stringify` | |
| `ResourceLoader.load_interactive` | `ResourceLoader.load_threaded_request` | |

## Global functions and constants

| 3.x (gone) | 4.7 | note |
|---|---|---|
| `rand_range()` | `randf_range()` | ints: `randi_range()` |
| `stepify()` | `snapped()` | returns Variant; typed: `snappedf()` / `snappedi()` |
| `range_lerp()` | `remap()` | |
| `deg2rad()` | `deg_to_rad()` | |
| `rad2deg()` | `rad_to_deg()` | |
| `db2linear()` | `db_to_linear()` | |
| `linear2db()` | `linear_to_db()` | |
| `str2var()` | `str_to_var()` | |
| `var2str()` | `var_to_str()` | |
| `inst2dict()` | `inst_to_dict()` | |
| `dict2inst()` | `dict_to_inst()` | |
| `to_json()` | `JSON.stringify` | |
| `parse_json()` | `JSON.parse_string` | |
| `funcref()` | `Callable` | |
| `BUTTON_LEFT` | `MOUSE_BUTTON_LEFT` | |
| `BUTTON_RIGHT` | `MOUSE_BUTTON_RIGHT` | |
| `BUTTON_WHEEL_UP` | `MOUSE_BUTTON_WHEEL_UP` | |
| `KEY_CONTROL` | `KEY_CTRL` | |
| `TYPE_REAL` | `TYPE_FLOAT` | |

## Traps: the name still exists in 4.7 but works differently

| 3.x habit | 4.7 | note |
|---|---|---|
| `Tween` as a node | `Node.create_tween` | a Tween is a RefCounted from `create_tween()`; `Tween.new()` is invalid; one tween per animation, never reuse |
| `TileMap` | `TileMapLayer` | TileMap is deprecated since 4.3 |
| `Viewport` as a node | `SubViewport` | Viewport is the abstract base class |
| `JSON.parse` | `JSON.parse_string` | `JSON.parse` is now an instance method returning Error |
| `CharacterBody3D.move_and_slide` | `CharacterBody3D.velocity` | no arguments; set `velocity` and `up_direction` first |
| `Object.connect` | `Signal.connect` | `pressed.connect(_on_pressed)`, not `connect("pressed", self, "_on_pressed")` |
| `Object.emit_signal` | `Signal.emit` | prefer `hit.emit(5)` over `emit_signal("hit", 5)` |
| `Texture` | `Texture2D` | Texture is only the abstract base now |
| `Light2D` | `PointLight2D` | Light2D is only the abstract base now |
| `Camera2D.offset` | `Camera3D.h_offset` | 3D camera shake uses `h_offset` / `v_offset` |

## Syntax (GDScript 2.0)

Checked by compiling with Godot 4.7.2: every left form fails to parse, every right form compiles.

| 3.x (parse error) | 4.7 | note |
|---|---|---|
| `yield(obj, "sig")` | `await obj.sig` | timers: `await get_tree().create_timer(0.5).timeout` |
| `export var speed = 5.0` | `@export var speed: float = 5.0` | ranges: `@export_range(0.0, 10.0, 0.1)` |
| `onready var s = $Sprite` | `@onready var s: Sprite3D = $Sprite` | |
| `tool` | `@tool` | first line of the file |
| `var hp setget set_hp` | `var hp: int: set = set_hp` | or an inline `set(value):` block |
| `remote func sync_pos()` | `@rpc("any_peer") func sync_pos() -> void:` | master/puppet/remotesync are gone too |
| `.method()` (parent call) | `super.method()` | overrides never call the parent implicitly (`super()` in `_init`); exception: `_notification` runs at every level, never call `super._notification()` |
