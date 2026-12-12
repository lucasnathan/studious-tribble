---
name: new-scene
description: Create a new 2D Godot scene (character, prop, level, ui or fx) the way this project does it - folder layout, root node, typed script, stats .tres, GUT test stub, then verify. Use when asked to add or make a new scene, enemy, NPC, prop, pickup, hazard, level, menu, HUD or effect.
argument-hint: <name> <character|prop|level|ui|fx>
arguments: [name, kind]
allowed-tools: Bash(uv run tools/dev.py *) PowerShell(uv run tools/dev.py *)
---

# New scene

Name: `$name`. Kind: `$kind`.

If either is empty, the kind is not one of `character | prop | level | ui | fx`, or the name is not
snake_case, ask with AskUserQuestion before doing anything. Below, `<name>` is the snake_case name
and `<Name>` its PascalCase class name.

## 1. Read first

- `.claude/rules/godot-scenes.md`, `.claude/rules/gdscript.md` and `.claude/rules/pixel-art-2d.md`.
- The closest existing example: `scenes/characters/player/player.tscn` + `player.gd` for a character,
  `scenes/levels/test_level/test_level.tscn` for a level; otherwise any scene in the same category.
  Mirror its node structure and property lines.
- `docs/design/gdd.md` for what the thing is supposed to do. If it isn't there, ask.

Stop and ask if `scenes/<category>/<name>/` already exists.

## 2. Shape by kind

| kind | folder | root | contents |
|---|---|---|---|
| character | `scenes/characters/<name>/` | CharacterBody2D | `CollisionShape2D` (RectangleShape2D, bottom at the origin); a `Visual` Node2D holding the `AnimatedSprite2D` (or a placeholder `Polygon2D`); `@export var stats` |
| prop | `scenes/props/<name>/` | StaticBody2D (Area2D for pickups, hazards and triggers; RigidBody2D if pushed; Node2D if nothing collides) | `CollisionShape2D` + `Sprite2D` |
| level | `scenes/levels/<name>/` | Node2D with `res://scenes/levels/level.gd` (class `Level`) | geometry (`TileMapLayer`s, or `StaticBody2D` placeholders), a `PlayerSpawn` Marker2D, a Player instance; set `player`, `spawn`, `fall_limit_y` |
| ui | `scenes/ui/<name>/` | Control (CanvasLayer for an in-game overlay) | containers and anchors, no hard-coded pixel positions; pixel font at native size |
| fx | `scenes/fx/<name>/` | Node2D | one-shot particles etc.; frees itself when finished |

Physics layers: 1 world, 2 player, 3 enemies, 4 pickups. In `.tscn` files `collision_layer` and
`collision_mask` are bitmasks: layer 1 = 1, layer 2 = 2, layer 3 = 4, layer 4 = 8.

Every scene gets a sibling `<name>.gd` with `class_name <Name>` and `extends <root type>`, fully typed
(a level reuses `level.gd` unless it needs more). Numbers a designer would tune go in a Resource: reuse
a class in `data/` if its fields fit, otherwise create `data/<name>_stats.gd`
(`class_name <Name>Stats extends Resource`, a default on every `@export`) plus `data/<name>_stats.tres`,
and export it on the root (`@export var stats: <Name>Stats`). Don't instance the new scene into main or
a level unless asked.

## 3. Build it

**Editor open** (the godot-ai MCP tools `mcp__godot-ai__*` are available and `editor_state`
answers): build through them. Create the scene (`scene_manage`), add nodes (`node_create`), set
properties (`node_set_property`), attach the script (`script_attach`) and save (`scene_save`). Write
the `.gd` and `.tres` files with Write. Don't write the `.tscn` file yourself while the editor has
the project open.

**Editor closed:** write a minimal text scene following godot-scenes.md (no `uid=`, `unique_id=` or
`load_steps`). This shape loads and instantiates in 4.7.2 (verified with a test like the one below):

```
[gd_scene format=3]

[ext_resource type="Script" path="res://scenes/props/coin/coin.gd" id="1_coin"]
[ext_resource type="Resource" path="res://data/coin_stats.tres" id="2_stats"]

[sub_resource type="CircleShape2D" id="CircleShape2D_coin"]
radius = 4.0

[node name="Coin" type="Area2D"]
collision_layer = 8
collision_mask = 2
script = ExtResource("1_coin")
stats = ExtResource("2_stats")

[node name="Collision" type="CollisionShape2D" parent="."]
shape = SubResource("CircleShape2D_coin")

[node name="Sprite" type="Sprite2D" parent="."]
```

Then run `uv run tools/dev.py import`. It registers the new `class_name`s and creates the `.uid`
files for the new scripts, which must be committed.

## 4. Test stub

Create `test/unit/test_<name>.gd`. This pattern passes on GUT 9.7.1 with the typed-warning gate:

```gdscript
extends GutTest

const SCENE: PackedScene = preload("res://scenes/props/coin/coin.tscn")


func test_scene_instantiates_with_stats() -> void:
	var coin: Coin = add_child_autofree(SCENE.instantiate()) as Coin
	assert_not_null(coin, "root node should have the Coin script")
	assert_not_null(coin.stats, "stats .tres must be assigned in the scene")


func test_stats_invariants() -> void:
	var stats: CoinStats = load("res://data/coin_stats.tres") as CoinStats
	assert_between(stats.value, 1, 100, "value stays in its design range")
```

Invariant tests check ranges and relationships, never exact tuning values. For a level, also copy the
idea of `test/unit/test_test_level.gd`: the player lands at the spawn and a fall respawns it.

## 5. Verify and report

Run the `verify` skill, including `uv run tools/dev.py smoke res://scenes/<category>/<name>/<name>.tscn`
and a `shot` of the scene (UI, levels and characters are visual). Report the files created, including
the `.uid` files to commit, how to instance the scene, and anything the human should check in the
editor (for example sprite frames still to draw).
