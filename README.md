# 2D Game Split Platform

2D pixel-art platformer made with Godot 4.7.2 (GDScript). Working title.

## Open and play
1. Open `project.godot` in Godot 4.7.2.
2. Press F5. Move with A/D or the arrow keys, jump with Space or Z (gamepad: left stick and A).

## Develop with Claude Code
Open this folder in VS Code with Claude Code. `CLAUDE.md` explains the setup to Claude; the main commands are:

```
uv run tools/dev.py doctor   # check this machine's setup
uv run tools/dev.py all      # script check + GUT tests + headless smoke run
```

Design lives in `docs/design/gdd.md` (PT-BR), technical decisions in `docs/decisions/`.

## Machine setup (once)
- Godot 4.7.2 (`winget install --id GodotEngine.GodotEngine --version 4.7.2 -e`); `.claude/settings.local.json`
  points `GODOT` at its `godot_console.exe` (copy `.claude/settings.local.example.json` on a new machine).
- uv (`winget install --id=astral-sh.uv -e`), Git with Git LFS (`git lfs install`).
