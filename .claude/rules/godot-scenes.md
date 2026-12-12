---
paths:
  - "**/*.tscn"
  - "**/*.tres"
---

# Editing .tscn / .tres files (Godot 4.7.2 text format)

## First choose the channel
- **Editor open** (the godot-ai MCP tools respond, e.g. `editor_state`): change scenes through godot-ai
  (`scene_open`, `scene_get_hierarchy`, `node_create`, `node_set_property`, `node_manage`, `resource_manage`,
  `scene_save`), not with Write/Edit on the file. The editor then writes the file itself.
- **Editor closed**, or the human confirmed that scene's tab is saved AND closed: text edits with Edit/Write are fine.
- Can't tell? Ask. If Godot is running when you edit a file, tell the human to click "Reload from disk", never
  "Ignore external changes" (that re-saves the stale copy over your edit).
- `project.godot`: only with the editor closed, in a commit of its own that says so.
  Autoloads, input map, layers and plugins are often easier for the human to do in Project Settings.
- A new entity gets its own small scene (`/new-scene`) instanced into its parent; don't grow shared scenes.

## How the engine writes a scene (4.7.2 format, 2D example)
```
[gd_scene format=3 uid="uid://..."]

[ext_resource type="Script" uid="uid://..." path="res://scenes/characters/player/player.gd" id="1_i3pqv"]
[ext_resource type="PackedScene" path="res://scenes/props/crate/crate.tscn" id="2_sweqy"]

[sub_resource type="RectangleShape2D" id="RectangleShape2D_2hs0m"]
size = Vector2(10, 14)

[node name="Player" type="CharacterBody2D" unique_id=1334005255 node_paths=PackedStringArray("target")]
collision_layer = 2
script = ExtResource("1_i3pqv")
target = NodePath("Crate")

[node name="Collision" type="CollisionShape2D" parent="." unique_id=1219735320]
position = Vector2(0, -7)
shape = SubResource("RectangleShape2D_2hs0m")

[node name="Visual" type="Node2D" parent="." unique_id=1518311285]

[node name="Sprite" type="AnimatedSprite2D" parent="Visual" unique_id=1518311286 groups=["actors"]]
offset = Vector2(0, -8)

[node name="Crate" parent="." unique_id=764119071 instance=ExtResource("2_sweqy")]

[connection signal="body_entered" from="Crate" to="." method="_on_crate_body_entered"]
```

## Rules ("verified" = tested on 4.7.2)
- Header: `[gd_scene format=3]`, or `[gd_resource type="Resource" script_class="PlayerStats" format=3]` for a
  custom resource. Never `format=2` or `ExtResource( 1 )` (Godot 3). Don't add `load_steps` (dropped in 4.6).
  If an existing file says `format=4`, keep it.
- Keep the engine's order: header, `ext_resource`s, `sub_resource`s, nodes (each parent before its children),
  `connection`s. A `sub_resource` used before its block makes the scene fail to load (verified).
- **Never invent `uid://` values.** On new files and new `ext_resource` lines, leave `uid=` out: loading by path
  works (verified). `dev.py import` does NOT add uids to `.tscn`/`.tres` (verified); the editor adds one when a
  human saves the file. It does create `.uid` sidecars for new scripts: commit those.
- A valid uid wins over `path`. When you change an ext_resource `path`, delete its `uid=`. When you copy a
  `.tscn`/`.tres` to make a new file, delete the header `uid=`. (An unknown uid only warns and falls back to the path.)
- `ext_resource` needs `type`, `path` and `id` (missing `type`: load fails, verified). A new id is any string
  unique in the file, e.g. `id="5_new"`. Refer to it as `ExtResource("5_new")`, sub-resources as `SubResource("id")`.
- Nodes: the root has no `parent`; its children use `parent="."`; deeper nodes use the path from the root
  WITHOUT the root's name (`parent="Visual"`, `parent="Geometry/GroundLeft"`).
- An instanced scene is `[node name="X" parent="." instance=ExtResource("id")]` with NO `type`; overridden
  properties go on the lines below it.
- `unique_id=<int>` (4.6+): leave it out on new nodes (loads fine without, verified). When copying a node block,
  delete the copy's `unique_id` instead of duplicating it.
- An exported Node reference needs `node_paths=PackedStringArray("prop")` in the node header plus
  `prop = NodePath("../Enemy")` (relative to that node).
- `%Name` in code only finds nodes with `unique_name_in_owner = true` in the same scene.
- Signal connections: `[connection signal="..." from="NodePath" to="." method="_on_..."]`. A misspelled
  `method` loads and fires with NO error (verified), so check the name against the target's script.
- Enum properties are stored as ints (`process_callback = 0` on a Camera2D). Get the numbers from
  `uv run tools/dev.py lookup Camera2D.process_callback` (the property's lookup names its enum); never guess them.
- 2D nodes store `position = Vector2(x, y)`, `rotation` (radians) and `scale` separately; to move a node, change
  only `position`. Keep static positions on whole pixels (see pixel-art-2d.md).
- Properties still at their default value are not written (verified); add a line only to override one.
- Touch only the lines you need. Don't reorder, reformat or renumber others: small diffs merge, big ones conflict.

## .tres data resources (tuning)
- Change only `key = value` lines under `[resource]`. Never touch the header, `uid`, `script_class` or
  `ext_resource` lines. Write floats with a decimal point (`7.0`) like the engine does.
- Give every `@export` in a resource script a sensible default. If the script defines `_init()`, every
  parameter needs a default value, or creating the resource in the Inspector breaks (Godot docs).
- Record balance changes in `docs/design/balance-log.md` (`/tune` does this).

## Never
- Never create, edit, copy or delete `.uid` or `.import` files, or edit binary `.scn`/`.res`/`.mesh`.
- Never hand-merge a conflicted `.tscn`: take one side, then redo the other change in the editor.
- Never commit a scene that was only opened and re-saved; `git restore` it.
- Never add a `Camera2D` without `process_callback = 0` (physics interpolation is on; see pixel-art-2d.md).

## After every scene or resource edit
1. `uv run tools/dev.py smoke res://path/to/edited_scene.tscn` (loads and runs it, fails on any error).
   For a `.tres`, smoke a scene that uses it, or run `uv run tools/dev.py test`.
2. New scripts were added? `uv run tools/dev.py import` (editor closed) and commit the new `.uid` files.
3. `/verify` (or `uv run tools/dev.py all`) before saying the work is done.
