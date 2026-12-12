#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Claude Code PostToolUse hook (matcher Edit|Write): compile-check the edited .gd file.

Reads the hook JSON from stdin. For a .gd file inside the project (not under addons/) it runs the
same code path as `uv run tools/dev.py check <file>`.
  - errors found    -> `res://path.gd:LINE: message` lines on STDERR, exit 2 (Claude sees them)
  - clean / not .gd -> no output, exit 0
  - tooling problem (Godot missing, engine crash) -> one line on stderr, exit 1 (non-blocking notice)
The project root comes from the hook input `cwd` (it follows Claude into worktrees), falling back
to the folder that contains the edited file.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import ModuleType

TOOLS_DIR = Path(__file__).resolve().parents[1]


def _load_dev() -> ModuleType:
    """Import tools/dev.py lazily, so edits to non-.gd files return without paying for it."""
    sys.path.insert(0, str(TOOLS_DIR))
    import dev  # noqa: PLC0415

    return dev


def _project_root(dev: ModuleType, cwd: str, file_path: str) -> Path | None:
    for start in (cwd, str(Path(dev.native_path(file_path)).parent)):
        if not start:
            continue
        try:
            root: Path = dev.find_root(start)
        except dev.DevError:
            continue
        if dev.relative_to_root(root, file_path) is not None:
            return root
    return None


def main() -> int:
    try:
        # utf-8-sig: PowerShell pipes add a BOM; Claude Code sends plain UTF-8.
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", errors="replace") or "{}")
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(file_path, str) or not file_path.lower().endswith(".gd"):
        return 0
    dev = _load_dev()
    dev.setup_stdio()
    root = _project_root(dev, str(data.get("cwd") or os.getcwd()), file_path)
    if root is None:
        return 0
    rel = dev.relative_to_root(root, file_path)
    if rel is None or rel.lower().startswith("addons/") or not (root / rel).is_file():
        return 0
    notes: list[str] = []
    try:
        outcome = dev.run_check(root, ["res://" + rel], log=notes.append)
    except dev.DevError as exc:
        print(f"check_gd hook could not run the GDScript check: {exc}", file=sys.stderr)
        return 1
    if outcome.ok:
        return 0
    if not outcome.finished and not any(line.startswith("res://") for line in outcome.problems):
        print(f"check_gd hook: {outcome.summary}", file=sys.stderr)
        return 1
    for line in notes:  # e.g. "import: SKIPPED - ... editor has this project open" explains stale-class errors
        print(line, file=sys.stderr)
    for line in outcome.problems:
        print(line, file=sys.stderr)
    print(outcome.summary + " - fix these, then the hook re-checks on the next edit", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(1)
