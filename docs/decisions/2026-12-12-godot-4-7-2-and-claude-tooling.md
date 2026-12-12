# Godot 4.7.2, GDScript only, with the trash-game Claude tooling

Date: 2026-12-12

## Context
The project is built with Claude Code doing much of the coding. The sibling project `trash-game`
already has a working setup for that on the same machine and the same engine version: a stdlib-only
dev CLI (`tools/dev.py`: import, check, test, smoke, shot, API lookup), Claude Code hooks that type-check
every edited `.gd`, rule files for GDScript 2.0 and the `.tscn` text format, GUT for tests and the
godot-ai editor plugin (MCP) for scene edits while the editor is open.

## Decision
We will use Godot **4.7.2** standard (pinned in `.godot-version`), **GDScript only** with typed GDScript
enforced (`debug/gdscript/warnings/untyped_declaration=2`). We copied from `trash-game`: `tools/` (dev.py,
hooks, engine-side scripts), `.claude/settings.json`, the GDScript and scene rules, the generic skills
(verify, godot-api, tune, new-feature, handoff), GUT 9.7.1 and godot-ai 4.3.0 in `addons/`. The 3D-specific
rules and skills were rewritten for 2D (`pixel-art-2d.md`, `new-scene`, `juice`); team-only parts
(GitHub issues, PR review rules) were dropped.

## Status
Proposed

## Consequences
- The two projects' tooling will drift. A fix to `tools/dev.py` in one must be copied by hand to the other.
- GUT's minor version must track Godot's (GUT 9.7 for Godot 4.7); `dev.py doctor` warns on a mismatch.
- Upgrading Godot means: new `.godot-version`, matching GUT, re-check of the rule files, `dev.py api`.
