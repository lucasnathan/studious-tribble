---
name: tune
description: Tune gameplay numbers stored in .tres data resources toward a feel goal ("jump feels floaty", "enemy too tanky"). It proposes a before/after table, edits only property values, verifies, logs the change in docs/design/balance-log.md and asks for a playtest.
argument-hint: <resource or system> <goal>
disable-model-invocation: true
allowed-tools: Bash(uv run tools/dev.py *) PowerShell(uv run tools/dev.py *)
---

# Tune

Request: $ARGUMENTS

Numbers live in `.tres` files under `data/` (a `class_name X extends Resource` script plus its
instances). Tuning changes values only. It never changes code or tests.

## 1. Understand before touching

- Find the resource: `data/<thing>.tres` and its script `data/<thing>.gd` (the `@export` ranges and
  defaults tell you the intended bounds).
- Read the code that uses each field (Grep for the field name). You need to know what the numbers
  mean before changing them: units (px, px/s, seconds), per-frame or per-second, whether they are
  multiplied by `delta`, and whether two fields interact (in `PlayerMovement`, gravity and jump velocity
  are derived from `jump_height`, `time_to_apex` and `time_to_land`).
- A loaded `.tres` is shared by every scene that uses it, so a change affects all of them. List who
  uses it (Grep for the `.tres` path).
- Read the recent entries in `docs/design/balance-log.md` so you don't undo a deliberate change.
- If the goal needs a new field or new behaviour, that's a feature, not tuning. Say so and suggest
  `/new-feature`.

## 2. Propose, then wait

Show a table and ask for a go-ahead (AskUserQuestion: apply / adjust / cancel). Example for "jump
feels floaty" on `data/player_movement.tres` (`PlayerMovement`; read the real current values first,
the starting values here are the script defaults):

| field | before | after | why |
|---|---|---|---|
| time_to_apex | 0.38 | 0.32 | rises faster, less hang at the top |
| time_to_land | 0.28 | 0.24 | falls faster |

Result: apex stays 40 px (jump_height unchanged); air time of a full jump 0.66 s becomes 0.56 s, and
jump velocity goes from -210.5 to -250 px/s (snappier).

Derive the numbers where you can (v = -2h / t_apex, g = 2h / t², apex = v² / 2g, air time =
t_apex + t_land, DPS = damage / cooldown) and
state the player-facing result of all the changes together. Change as few fields as possible, and
keep values inside the script's `@export_range`.

## 3. Edit only property lines

In the `.tres`, change only the `field = value` lines under `[resource]`. Never touch the
`[gd_resource ...]` header, `uid`, `[ext_resource]` lines or `script = ...`. If a field is missing
from the `.tres`, it is using the script default. Add the line under `[resource]` instead of changing
the default in the script.

If the Godot editor has this `.tres` open, ask the human to close it first, or to type the values in
the Inspector themselves.

## 4. Verify

Run the `verify` skill (`check`, `test`, `smoke`, plus a `shot` if the change is visible).

Tests assert design invariants (ranges, orderings, "falls at least as fast as it rises"), not exact values.
If a new value breaks an invariant test, stop and report it. Either the value or the invariant is
wrong, and a human decides which. Never edit a test to fit a number. If the change establishes a new
rule worth protecting, propose a new invariant test.

## 5. Log it

Append one line per resource to `docs/design/balance-log.md`, matching the format of the existing
lines. Include the date, file, `field old -> new` pairs, the goal in the requester's words, who asked,
and `playtest: pending`.

## 6. Ask for a playtest

Numbers need a human feel check. End with what to try and what to feel for, for example "jump onto
the low ledge from a standstill, then from a run: does the landing feel heavier than before?". Once the
human has played it, update `playtest: pending` in the log line to their verdict.
