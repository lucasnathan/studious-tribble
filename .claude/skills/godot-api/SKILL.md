---
name: godot-api
description: Check that a Godot 4.7.2 class, method, property, signal, constant, enum or annotation really exists, and get its exact signature, before writing it in GDScript or a .tscn/.tres. Use when unsure of an engine API, when a name looks like Godot 3, or when a check says a member is not found.
allowed-tools: Bash(uv run tools/dev.py lookup *) PowerShell(uv run tools/dev.py lookup *) Bash(uv run tools/dev.py api) PowerShell(uv run tools/dev.py api) Bash(uv run tools/dev.py api *) PowerShell(uv run tools/dev.py api *) Grep Read
---

# Look up the real Godot 4.7.2 API

Your memory of Godot mixes 3.x, early 4.x and guesses. This project pins 4.7.2, and `.godot-api/` is
that exact engine's own API dump, so it is the authority. Look up first, write second.

## When

Before you write any engine class, method, property, signal, constant, enum value or annotation that
you have not already seen working in this repo's code, and always when:
- the name comes from memory of a tutorial or forum post, or looks like Godot 3 (see the table);
- you are about to pass arguments you have not checked (count, order, types, defaults);
- a check, test or smoke run reports "not found", "Invalid call" or "nonexistent function".

## How

```
uv run tools/dev.py lookup CharacterBody2D
uv run tools/dev.py lookup SceneTree.create_timer
uv run tools/dev.py lookup Tween.set_ignore_time_scale
uv run tools/dev.py lookup randf_range
```

- `Class` prints what it inherits plus a short description. `Class.member` prints the signature(s),
  type, default and description. Bare names like `randf_range` are searched in @GlobalScope and
  @GDScript. If an annotation such as `@export_range` isn't found, Grep `@GDScript.xml` (below).
- Exit 1 means it does not exist in 4.7.2. Don't use it. Pick from the close matches it prints, or
  check `godot3-to-4.md` in this skill's folder for the 4.x name.
- A member may be defined on a parent class. If `Sprite2D.modulate` is not found, look up
  `Sprite2D` to see its parent chain and try `CanvasItem.modulate` before concluding it doesn't exist.
- If `.godot-api/` is missing or stale (it is per machine and gitignored), regenerate it with
  `uv run tools/dev.py api`. Add `--with-docs` only when the printed descriptions aren't enough;
  it sparse-clones the matching Godot docs into `.godot-api/src/`.

For broad questions ("which classes have a `one_way_collision` property?") Grep the dump instead:
- `.godot-api/xml/doc/classes/<Class>.xml`: one file per class with signatures and defaults.
- `.godot-api/xml/modules/gdscript/doc_classes/@GDScript.xml`: annotations and GDScript built-ins.
- `.godot-api/extension_api.json`: everything in one 12 MB file, with descriptions. Grep it; don't
  Read the whole file.

## Godot 3 names

Read `godot3-to-4.md` (next to this file) once per session before writing GDScript from memory.
It lists the common 3.x names that no longer exist and their 4.7 replacements, plus the traps:
names that still exist but work differently (`Tween`, `TileMap`, `Viewport`, `JSON.parse`,
`move_and_slide`). Every name in it was checked against this project's dump.

## Report

When a lookup changed what you were going to write, say so in one line ("used `CanvasItem.top_level`,
`set_as_toplevel` does not exist in 4.7"). This helps whoever reviews the diff.
