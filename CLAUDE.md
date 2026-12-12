# 2D Game Split Platform

<!-- Maintainers: this file loads into every Claude Code session in this repo. Keep it under ~150 lines.
     Each line must pass "would removing this cause Claude to make mistakes?". Detailed rules live in
     .claude/rules/, workflows in .claude/skills/, design in docs/. HTML comments are not sent to Claude. -->

A 2D pixel-art platformer, solo project. The concept behind "split" is NOT decided yet: read
`docs/design/gdd.md` (design truth, written in PT-BR) before assuming any mechanic, and record new design
decisions there. Reply in the language the human writes in (usually PT-BR); code, comments, commit messages
and every other file stay in English.

## Engine
- Godot **4.7.2** standard build (pinned in `.godot-version`), **GDScript only** (no C#, no GDExtension),
  **GL Compatibility** renderer.
- **Never write Godot 3 syntax or APIs** (`yield`, `export var`, `onready`, `KinematicBody2D`, `instance()`,
  `connect("sig", self, "method")`, `TileMap`...). Much Godot code you learned from is Godot 3 or early 4.x,
  and changes from 4.4-4.7 may be missing from your memory.
- Look up any engine class, method, property, signal or enum you are not certain exists in 4.7.2 with
  `uv run tools/dev.py lookup Class.member` (or `/godot-api`). Do not guess.
- Typed GDScript is enforced: untyped declarations are compile errors (every var, param, return, signal param, lambda).
- Rule files only auto-load when you READ a matching file, so read them yourself first:
  - Before creating or editing any `.gd`: read `.claude/rules/gdscript.md`.
  - Before creating or editing any `.tscn`/`.tres`: read `.claude/rules/godot-scenes.md`.
  - Before touching sprites, tiles, the camera, resolution/scaling or art imports: read `.claude/rules/pixel-art-2d.md`.
- Subagents may not load this file. When you delegate, tell them: "Godot 4.7.2, 2D, typed GDScript 2.0, no Godot 3
  APIs, check APIs with `uv run tools/dev.py lookup`".

## Pixel-art setup (decided, see docs/decisions/)
- Base resolution **320x180**, stretch mode `viewport` with **integer** scaling, window 1280x720. 1 unit = 1 game pixel.
- Nearest filtering project-wide and 2D transforms snapped to pixels. Don't set `texture_filter` per node.
- **Physics interpolation is ON**: move bodies, cameras and anything that follows them in `_physics_process`;
  call `reset_physics_interpolation()` after teleporting. Every `Camera2D` needs `process_callback = 0`
  (physics), otherwise the engine logs an error that fails the tests.
- Characters have their origin at their feet; +Y is down.

## Commands
Run from the project root as `uv run tools/dev.py <command>` (same in PowerShell and Git Bash).

| command | what it does |
|---|---|
| `doctor` | checks this machine's setup; every FAIL/WARN line has a fix hint |
| `import` | headless import: builds the `.godot/` cache and `.uid` files for new scripts |
| `check [files]` | parse/type-checks all project `.gd` (or the given ones); prints `res://file.gd:LINE: message` |
| `test [GUT args]` | GUT tests in `test/unit/` (e.g. `test -gselect=player`) |
| `smoke [scene] [frames]` | runs a scene headless (default: main scene, 300 frames); fails on any engine/script error |
| `shot [scene] [frames] [--out PATH]` | windowed screenshot; the last line is the PNG path: Read it and describe it |
| `lookup Class[.member]` | 4.7.2 signature/default/description, or "does not exist" plus close matches |
| `api [--with-docs]` | regenerates the local API reference in `.godot-api/` |
| `all` | `check`, then `test`, then `smoke` |

- Run `/verify` (or `uv run tools/dev.py all`) before saying work is done. Never claim success without showing the
  command output. If visuals changed, also run `shot` and look at the PNG.
- A hook checks every `.gd` you change with Edit/Write. When it prints `res://...:LINE:` errors, fix them first.
- Headless runs render no pixels; only `shot` or the godot-ai `editor_screenshot` tool show you the game.
- Prefer dev.py over calling Godot directly. If you must: `godot_console` (not the GUI `godot.exe`), always
  `--headless --path .`, never `-d`/`--debug` (it hangs on an interactive prompt).
- Setup problems: `uv run tools/dev.py doctor`.

## Layout and naming
```
scenes/<category>/<name>/<name>.tscn + <name>.gd   one entity per scene, instanced into parents
scenes/<category>/<shared>.gd   script shared by a whole category (scenes/levels/level.gd = class Level)
scenes/characters/player/   the Player (CharacterBody2D): run, variable jump, coyote time, jump buffer
scenes/levels/test_level/   movement sandbox: ground with a gap, ledge, one-way platform, step
scenes/fx/  scenes/ui/      effects (see /juice) and UI
data/                 Resource scripts (class_name X extends Resource) + their .tres instances
assets/<category>/    raw art/audio (binary, stored in Git LFS)
test/unit/test_*.gd   GUT tests (extends GutTest)
tools/                dev tooling: dev.py, hooks, engine-side scripts
docs/                 design (gdd.md), decisions, specs, handoff, asset register
addons/               third-party plugins (GUT, godot-ai): never edit
.agent-out/           generated output such as screenshots (gitignored)
```
- File and folder names snake_case; `class_name` and node names PascalCase. Reusable scripts live next to the
  scenes that use them. The one-of-a-kind `scenes/main/main.tscn` is the only scene outside a `<name>/` folder.
- Physics layers: 1 world, 2 player, 3 enemies, 4 pickups (named in `project.godot`).

## Code conventions
- Static types everywhere; give a `class_name` to every script other code refers to (names must be unique project-wide).
- Signals up, calls down: children emit signals, parents call methods on children. Use signals instead of
  polling state in `_process`.
- Tunable numbers live in exported fields of `.tres` Resources in `data/` (e.g. `data/player_movement.tres`),
  never as magic numbers in code.
- Compose behaviour from small component nodes/scenes rather than deep inheritance; keep scenes small.
- Input only through InputMap actions (`move_left`, `move_right`, `move_up`, `move_down`, `jump`), never raw keycodes.
- No CSV data files (Godot imports CSV as translations); use `.tres` or JSON.
- New autoloads, input actions, physics layers or project settings are `project.godot` changes (see below).
- Tests assert design invariants (ranges, "falls faster than it rises") rather than exact tuning values.

## Godot editor open? (avoid silently lost work)
The editor does not check the disk before saving scenes: if a scene tab has unsaved changes, Save, Play or the
focus-out autosave write its stale copy over your edit, and "Ignore external changes" re-saves the stale copy.
- Before editing a `.tscn`/`.tres` on disk, the human must save AND close that scene tab (or confirm the editor is closed).
- While the editor is open, prefer the godot-ai MCP tools (`scene_open`, `node_create`, `node_set_property`,
  `scene_save`, ...) for scene edits.
- Tell the human to answer "Reload from disk" when Godot asks, never "Ignore external changes".
- Never edit `project.godot` while the editor is open.
- No headless import while the editor has the project open (both write `.godot/`). With the editor open the tools
  print `import: SKIPPED`, and `Could not find type` errors for new classes may be false: ask the human to click
  into the editor window once (it rescans), then re-run.

## Git
- Default branch `main`; remote `origin` = https://github.com/lucasnathan/studious-tribble.git. Commit or push only when asked. Small commits, one working step each;
  use a `feat/<thing>` branch for anything that takes more than a session.
- Commit `*.uid` and `*.import` files together with their scripts/assets. Never commit `.godot/`, `.godot-api/`, `.agent-out/`.
- Binary assets go to Git LFS automatically via `.gitattributes` (`git lfs install` once per machine). Text files
  (`.gd`, `.tscn`, `.tres`, `.import`, `.uid`) never go in LFS.
- Never use Godot's "Project > Version Control > Create/Override Version Control Metadata": it overwrites
  `.gitignore` and `.gitattributes` (deleting the LFS setup).
- Never hand-merge a conflicted `.tscn`: take one side, then redo the other change in the editor.
- Never commit secrets: `.claude/settings.local.json`, API keys, tokens, `export_credentials.cfg`.

## Project knowledge lives in the repo
When asked to remember a project fact, write it to the right file and say where:
- Rules for Claude: this file (keep it short). Personal preferences: `CLAUDE.local.md` (gitignored).
- Decisions: `docs/decisions/YYYY-MM-DD-slug.md`, one ADR per decision (supersede, don't rewrite).
- Design truth: `docs/design/gdd.md`. Balance changes: `docs/design/balance-log.md`. Feature specs: `docs/specs/`.
- Session handoff notes: `docs/handoff/<branch>.md`; the session-start hook prints it.
- Asset source and license (and whether AI-generated): `docs/ASSETS.md`.

## Writing files on Windows
- Create and change project files only with the Write/Edit tools. Never `>`, `Out-File`, `Set-Content` or
  `Add-Content` (PowerShell 5.1 writes UTF-16/ANSI, which Godot refuses to load), and no shell edits
  (`sed -i`, `echo >`) either: the check hook only sees Write/Edit.
- `.gd`, `.tscn`, `.tres`: TAB indentation (a space-indented line in a tab file is a parse error), LF, UTF-8 without BOM.
- Never create, edit, copy or delete `.uid`/`.import` files by hand. Move files together with their sidecars,
  or ask the human to move them in Godot's FileSystem dock.

## Skills
- `/verify`: full check, test and smoke gate (plus a screenshot when visuals changed), with real output.
- `/godot-api`: look up 4.7.2 engine APIs in the local reference before using them.
- `/new-scene`: scaffold a small instanced 2D scene (scene + typed script + data resource + test) safely.
- `/new-feature`: interview, write a spec in `docs/specs/`, then stop; implement it in a fresh session.
- `/tune`: change numbers in data `.tres` files with a before/after table and a balance-log entry.
- `/juice`: add game feel to one event through a reusable, tunable component.
- `/handoff`: write this branch's handoff note before ending a session.
