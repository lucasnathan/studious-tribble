#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Claude Code SessionStart hook (startup|resume|clear|compact|fork): print compact project context.

stdout becomes context for Claude. Prints: Godot version check against .godot-version, a warning if
uv's managed Python is broken (Windows desktop app), an import if the .godot cache is missing or
stale (fresh clone / new class_name; skipped while a Godot editor has the project open), .godot-api generation if
missing, branch + ahead/behind origin/main (existing refs only, never fetches), last 5 commits,
the branch handoff note (docs/handoff/<branch with / replaced by ->.md) and up to 5 open issues
assigned to you (only if gh is installed and logged in; 5 s timeout).
Always exits 0: a broken step prints one line and the session continues.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dev  # noqa: E402  (tools/dev.py, shared helpers)

HANDOFF_MAX_LINES = 40
HANDOFF_MAX_CHARS = 2500
GIT_TIMEOUT = 10.0
GH_TIMEOUT = 5.0


def _git(root: Path, *args: str) -> str | None:
    git = shutil.which("git")
    if not git:
        return None
    result = dev.run_process([git, "-C", str(root), *args], cwd=root, timeout=GIT_TIMEOUT)
    if result.timed_out or result.code != 0:
        return None
    return result.output.strip()


def godot_lines(root: Path) -> list[str]:
    pinned = dev.read_pinned_version(root)
    try:
        godot = dev.find_godot()
        found = dev.godot_version()
    except dev.DevError as exc:
        return [f"- Godot: NOT READY - {exc} (then run `uv run tools/dev.py doctor`)"]
    if pinned and not dev.version_matches(found, pinned):
        return [f"- Godot: MISMATCH - found {found} ({godot.path}) but .godot-version pins {pinned}; install {pinned} and set GODOT"]
    return [f"- Godot: {found} OK ({godot.source})"]


def uv_lines(root: Path) -> list[str]:
    """Warn while uv still works from cached script environments but can no longer create new ones."""
    if os.name != "nt":
        return []
    lines: list[str] = []
    problems = dev.uv_env_problems()
    if problems:
        lines.append(
            "- uv: WARNING - " + "; ".join(problems) + " (the Claude desktop app virtualizes AppData, which breaks "
            "uv's Python and cache, and with them the hooks). Tell the human: set UV_PYTHON_INSTALL_DIR and "
            "UV_CACHE_DIR in .claude/settings.local.json (CONTRIBUTING.md step 6), then restart Claude."
        )
    if os.environ.get("UV_PYTHON_INSTALL_DIR"):
        return lines
    uv = shutil.which("uv")
    broken = dev.broken_uv_python_links(uv, root) if uv else []
    if broken:
        lines.append(
            "- uv: WARNING - uv's managed Python links are broken (" + ", ".join(broken[:2]) + "; typical inside the "
            "Claude desktop app). Hooks and dev.py only work from cached environments and will fail once those are "
            "gone. Tell the human: set UV_PYTHON_INSTALL_DIR and UV_CACHE_DIR in .claude/settings.local.json "
            "(CONTRIBUTING.md step 6), then restart Claude."
        )
    return lines


def cache_lines(root: Path) -> list[str]:
    lines: list[str] = []
    reason = dev.class_cache_problem(root)
    if reason:
        editor = dev.editor_open(root)
        if editor:
            lines.append(
                f"- Import: {reason}; SKIPPED because the Godot editor has this project open ({editor}). "
                "The editor refreshes .godot/ itself when its window is focused."
            )
        else:
            ok, summary, _ = dev.run_import(root)
            lines.append(f"- Import: {reason} -> {summary}")
            if not ok:
                lines.append("  run `uv run tools/dev.py import -v` to see why")
    if not dev.api_present(root):
        messages: list[str] = []
        ok = dev.generate_api(root, log=messages.append)
        lines.append("- API reference: .godot-api was missing -> " + (messages[-1] if messages else ("OK" if ok else "FAILED")))
    return lines


def git_lines(root: Path) -> list[str]:
    branch = _git(root, "symbolic-ref", "--short", "-q", "HEAD") or _git(root, "rev-parse", "--short", "HEAD")
    if branch is None:
        return ["- Git: not a git checkout (or git missing)"]
    parts = [f"- Branch: {branch}"]
    if _git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/main") is not None:
        counts = _git(root, "rev-list", "--left-right", "--count", "HEAD...refs/remotes/origin/main")
        if counts and len(counts.split()) == 2:
            ahead, behind = counts.split()
            parts.append(f"{ahead} ahead / {behind} behind origin/main (last fetch)")
    else:
        parts.append("no origin/main ref yet")
    status = _git(root, "status", "--porcelain")
    if status is not None:
        changed = len([line for line in status.splitlines() if line.strip()])
        parts.append(f"{changed} uncommitted change(s)" if changed else "clean working tree")
    lines = [" | ".join(parts)]
    log = _git(root, "log", "--oneline", "-5")
    if log:
        lines.append("- Recent commits:")
        lines += [f"    {line}" for line in log.splitlines()]
    else:
        lines.append("- Recent commits: none yet")
    handoff = root / "docs" / "handoff" / f"{branch.replace('/', '-')}.md"
    if handoff.is_file():
        try:
            text = handoff.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            text = ""
        if text:
            body = text.splitlines()[:HANDOFF_MAX_LINES]
            joined = "\n".join(body)[:HANDOFF_MAX_CHARS]
            cut = len(text) > len(joined)
            rel = handoff.relative_to(root).as_posix()
            lines.append(f"- Handoff note ({rel}){' - truncated, Read the file for the rest' if cut else ''}:")
            lines += [f"    {line}" for line in joined.splitlines()]
    return lines


def issue_lines(root: Path) -> list[str]:
    gh = dev.find_gh()
    if not gh:
        return []
    result = dev.run_process(
        [gh, "issue", "list", "--assignee", "@me", "--state", "open", "--limit", "5"],
        cwd=root,
        timeout=GH_TIMEOUT,
    )
    if result.timed_out or result.code != 0:
        return []
    rows = [row.split("\t") for row in result.output.strip().splitlines() if row.strip()]
    if not rows:
        return ["- Your open issues: none assigned"]
    lines = ["- Your open issues:"]
    for row in rows:
        number, title = (row + ["", ""])[:2]
        labels = row[2] if len(row) > 2 and row[2] else ""
        lines.append(f"    #{number} {title}" + (f" [{labels}]" if labels else ""))
    return lines


def main() -> int:
    dev.setup_stdio()
    data: dict[str, object] = {}
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
            parsed = json.loads(raw) if raw.strip() else {}
            data = parsed if isinstance(parsed, dict) else {}
    except (OSError, ValueError):
        data = {}
    try:
        root = dev.find_root(str(data.get("cwd") or os.getcwd()))
    except dev.DevError:
        return 0
    out: list[str] = [f"2d-game-split-platform session context (tools/hooks/session_start.py, {data.get('source', 'manual')}):"]
    for section in (godot_lines, uv_lines, cache_lines, git_lines, issue_lines):
        try:
            out += section(root)
        except Exception as exc:  # noqa: BLE001 - never block the session
            out.append(f"- {section.__name__}: skipped ({type(exc).__name__}: {exc})")
    out.append("- Verify with `uv run tools/dev.py check|test|smoke|all`; look up engine APIs with `uv run tools/dev.py lookup Class.member`.")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    try:
        main()
    except BaseException:  # noqa: BLE001 - a SessionStart hook must never fail the session
        pass
    sys.exit(0)
