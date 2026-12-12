#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""2d-game-split-platform developer CLI: the single entry point for Godot tooling.

Run from the project root:  uv run tools/dev.py <command> [args]
Works the same in PowerShell 5.1, Git Bash, cmd and Linux CI. Stdlib only.
The hooks in tools/hooks/ import this module and reuse its helpers.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import difflib
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

# ----------------------------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------------------------

CHECK_SCRIPT = "res://tools/godot/check_scripts.gd"
SMOKE_SCRIPT = "res://tools/godot/smoke.gd"
SHOT_SCRIPT = "res://tools/godot/screenshot.gd"
GUT_CMDLN = "res://addons/gut/gut_cmdln.gd"
GUT_CONFIG = "res://.gutconfig.json"
API_DIRNAME = ".godot-api"
SHOTS_DIR = ".agent-out/shots"
CLASS_SCAN_MEMO = ".godot/dev_py_class_scan.txt"
IMPORT_STAMP = "dev_py_import_ok"
GODOT_REPO = "https://github.com/godotengine/godot.git"

IMPORT_TIMEOUT = 900.0
CHECK_TIMEOUT = 180.0
TEST_TIMEOUT = 900.0
API_TIMEOUT = 600.0
VERSION_TIMEOUT = 30.0
TOOL_TIMEOUT = 15.0

DEFAULT_SMOKE_FRAMES = 300
DEFAULT_SHOT_FRAMES = 60

WINGET_CONSOLE_LINK = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "godot_console.exe"
GH_WINDOWS_DEFAULT = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe"
MACOS_GODOT = Path("/Applications/Godot.app/Contents/MacOS/Godot")

ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
SCRIPT_ERROR_RE = re.compile(
    r"^SCRIPT ERROR: (?P<msg>.*)\n[ \t]+at: (?P<func>[^\n(]*?)[ \t]*\((?P<path>res://[^\n]*?):(?P<line>\d+)\)[ \t]*$",
    re.M,
)
FAILED_LOAD_RE = re.compile(r'^ERROR: Failed to load script "(?P<path>res://[^"]+)" with error "(?P<err>[^"]*)"', re.M)
DEPENDENCY_PATH_RE = re.compile(r'Could not (?:preload|resolve|load|find)[^"]*"(res://[^"]+)"')
DEPENDENCY_CLASS_RE = re.compile(r'Could not (?:resolve|find)[^"]*?class "([A-Za-z_]\w*)"')
CLASS_NAME_RE = re.compile(r"^(?:@[A-Za-z_]\w*(?:\([^)\n]*\))?[ \t]+)*class_name[ \t]+([A-Za-z_]\w*)", re.M)

Log = Callable[[str], None]


class DevError(Exception):
    """A problem the user must fix (message is printed as-is)."""


def setup_stdio() -> None:
    """Make stdout/stderr UTF-8 so non-ASCII text survives pipes on Windows."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def say(message: str = "") -> None:
    print(message, flush=True)


def clean_output(raw: bytes | str) -> str:
    """Decode engine output, strip ANSI color codes and normalize line endings."""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    text = ANSI_RE.sub("", text)
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ----------------------------------------------------------------------------------------------
# Project root and paths
# ----------------------------------------------------------------------------------------------


def find_root(start: str | Path | None = None) -> Path:
    """Nearest folder at or above `start` (default: cwd) that contains project.godot."""
    begin = Path(start) if start else Path.cwd()
    try:
        begin = begin.resolve()
    except OSError:
        begin = Path(os.path.abspath(begin))
    for candidate in (begin, *begin.parents):
        if (candidate / "project.godot").is_file():
            return candidate
    fallback = Path(__file__).resolve().parents[1]
    if (fallback / "project.godot").is_file():
        return fallback
    raise DevError(f"no project.godot found at or above {begin}")


def native_path(raw: str) -> str:
    """Turn a Git Bash style path (/c/Users/...) into C:/Users/... on Windows."""
    text = raw.strip().strip('"').strip("'")
    if os.name == "nt":
        match = re.match(r"^/([a-zA-Z])(/.*)?$", text)
        if match:
            text = f"{match.group(1).upper()}:{match.group(2) or '/'}"
    return text


def relative_to_root(root: Path, raw: str, base: Path | None = None) -> str | None:
    """Project-relative POSIX path for a filesystem path, or None if it is outside the project.

    Accepts absolute Windows paths with either slash, drive-letter case differences,
    Git Bash /c/... paths and paths relative to `base` (default: cwd).
    """
    path = Path(native_path(raw))
    if not path.is_absolute():
        path = (base or Path.cwd()) / path
    try:
        path = path.resolve()
    except OSError:
        path = Path(os.path.abspath(path))
    try:
        rel = os.path.relpath(path, root.resolve())
    except ValueError:  # different drive
        return None
    if rel == os.curdir:
        return ""
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return None
    return Path(rel).as_posix()


def to_res_path(root: Path, raw: str, base: Path | None = None) -> str:
    """res://, uid:// pass through; filesystem paths become res:// paths (DevError if outside)."""
    text = raw.strip().strip('"').strip("'")
    if text.startswith(("res://", "uid://")):
        return text
    rel = relative_to_root(root, text, base)
    if rel is None:
        raise DevError(f"{raw} is not inside the project ({root})")
    return "res://" + rel


def res_to_fs(root: Path, res_path: str) -> Path:
    return root / res_path.removeprefix("res://")


def iter_project_files(root: Path, suffix: str, skip_addons: bool = False, start: Path | None = None) -> Iterator[Path]:
    """Walk the project like the Godot editor does: skip dot-folders and folders with .gdignore/project.godot."""
    top = start or root
    for dirpath, dirnames, filenames in os.walk(top):
        here = Path(dirpath)
        kept: list[str] = []
        for name in sorted(dirnames):
            sub = here / name
            if name.startswith("."):
                continue
            if (sub / ".gdignore").exists() or (sub / "project.godot").exists():
                continue
            if skip_addons and sub == root / "addons":
                continue
            kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            if name.endswith(suffix) and not name.startswith("."):
                yield here / name


def read_pinned_version(root: Path) -> str:
    try:
        return (root / ".godot-version").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def read_project_setting(root: Path, section: str, key: str) -> str | None:
    """Tiny project.godot reader for simple string settings (e.g. application/run/main_scene)."""
    current = ""
    try:
        lines = (root / "project.godot").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1]
            continue
        if current == section and stripped.startswith(key + "="):
            value = stripped[len(key) + 1 :].strip()
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            return value
    return None


# ----------------------------------------------------------------------------------------------
# Godot binary resolution (shared by dev.py and both hooks)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class GodotBinary:
    path: str
    source: str
    note: str = ""


def _godot_fix_hint(version: str) -> str:
    ver = version or "4.7.2"
    return (
        f"Install Godot {ver} standard (Windows: winget install --id GodotEngine.GodotEngine --version {ver} -e) "
        "and/or set GODOT to the CONSOLE binary in .claude/settings.local.json -> env "
        "(Windows: run `where.exe godot_console` to find it)."
    )


def _executable(value: str) -> str | None:
    candidate = Path(native_path(value))
    if candidate.is_file():
        return str(candidate)
    found = shutil.which(value)
    return found


def _prefer_console(path: str) -> tuple[str, str]:
    """On Windows, swap a GUI Godot exe for its *_console.exe sibling (GUI exes lose output/exit codes)."""
    if os.name != "nt":
        return path, ""
    exe = Path(path)
    if "console" in exe.name.lower():
        return path, ""
    real = Path(os.path.realpath(exe))
    for folder, stem in ((real.parent, real.stem), (exe.parent, exe.stem)):
        for suffix in ("_console.exe", ".console.exe"):
            sibling = folder / (stem + suffix)
            if sibling.is_file():
                return str(sibling), f"using console binary instead of GUI {exe.name}"
    return path, f"{exe.name} looks like the GUI binary; output and exit codes may be lost (use *_console.exe)"


@functools.cache
def find_godot() -> GodotBinary:
    """Resolution order: $GODOT -> godot_console on PATH -> winget link -> godot/godot4 on PATH."""
    version = ""
    try:
        version = read_pinned_version(find_root())
    except DevError:
        pass
    env_value = os.environ.get("GODOT", "").strip()
    if env_value:
        resolved = _executable(env_value)
        if not resolved:
            raise DevError(f"GODOT is set to '{env_value}' but that is not an executable. " + _godot_fix_hint(version))
        path, note = _prefer_console(resolved)
        return GodotBinary(path, "env GODOT", note)
    found = shutil.which("godot_console")
    if found:
        return GodotBinary(found, "godot_console on PATH")
    if os.name == "nt" and WINGET_CONSOLE_LINK.is_file():
        return GodotBinary(str(WINGET_CONSOLE_LINK), "winget link")
    for name in ("godot", "godot4"):
        found = shutil.which(name)
        if found:
            path, note = _prefer_console(found)
            return GodotBinary(path, f"{name} on PATH", note)
    if sys.platform == "darwin" and MACOS_GODOT.is_file():
        return GodotBinary(str(MACOS_GODOT), "/Applications/Godot.app")
    raise DevError("Godot not found. " + _godot_fix_hint(version))


def version_matches(found: str, pinned: str) -> bool:
    """'4.7.2.stable.official.x' matches '4.7.2'; '4.7.stable' matches '4.7.0' and '4.7'."""
    match = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", found)
    want = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", pinned)
    if not match or not want:
        return False
    return (match.group(1), match.group(2), match.group(3) or "0") == (want.group(1), want.group(2), want.group(3) or "0")


@functools.cache
def godot_version() -> str:
    godot = find_godot()
    result = run_process([godot.path, "--version"], cwd=Path.cwd(), timeout=VERSION_TIMEOUT)
    lines = [line.strip() for line in result.output.splitlines() if line.strip()]
    if result.timed_out or not lines:
        raise DevError(f"`{godot.path} --version` gave no output")
    return lines[-1]


# ----------------------------------------------------------------------------------------------
# Running processes
# ----------------------------------------------------------------------------------------------


@dataclass
class RunResult:
    code: int | None
    output: str
    seconds: float
    timed_out: bool = False


def _kill_tree(proc: subprocess.Popen[bytes]) -> None:
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=TOOL_TIMEOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def run_process(cmd: list[str], *, cwd: Path, timeout: float, env: dict[str, str] | None = None) -> RunResult:
    """Run a command with merged stdout/stderr, no stdin, a hard timeout and tree kill."""
    kwargs: dict[str, object] = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kwargs["start_new_session"] = True
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            **kwargs,  # type: ignore[arg-type]
        )
    except OSError as exc:
        raise DevError(f"could not start {cmd[0]}: {exc}") from exc
    try:
        raw, _ = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            raw, _ = proc.communicate(timeout=TOOL_TIMEOUT)
        except (subprocess.TimeoutExpired, ValueError):
            raw = b""
        timed_out = True
    return RunResult(
        code=None if timed_out else proc.returncode,
        output=clean_output(raw or b""),
        seconds=time.monotonic() - started,
        timed_out=timed_out,
    )


def run_godot(
    root: Path,
    engine_args: list[str],
    user_args: list[str] | None = None,
    *,
    timeout: float,
    headless: bool = True,
) -> RunResult:
    """godot [--headless] --no-header --path <root> <engine_args> [-- <user_args>]. Never passes -d."""
    godot = find_godot()
    cmd = [godot.path]
    if headless:
        cmd.append("--headless")
    cmd += ["--no-header", "--path", str(root), *engine_args]
    if user_args is not None:
        cmd += ["--", *user_args]
    return run_process(cmd, cwd=root, timeout=timeout)


def tail(text: str, count: int = 15) -> list[str]:
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-count:]


def engine_error_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith(("ERROR:", "SCRIPT ERROR:", "USER ERROR:"))]


def describe_exit(result: RunResult, timeout: float) -> str:
    if result.timed_out:
        return f"timed out after {timeout:.0f} s (process killed)"
    return f"exit code {result.code}"


# ----------------------------------------------------------------------------------------------
# Import and class-cache freshness
# ----------------------------------------------------------------------------------------------


def cache_missing(root: Path) -> bool:
    """True on a fresh clone. uid_cache.bin is only written when some resource has a UID, so a
    completed import (IMPORT_STAMP) also counts as present."""
    cache = root / ".godot"
    if not (cache / "global_script_class_cache.cfg").is_file():
        return True
    return not (cache / "uid_cache.bin").is_file() and not (cache / IMPORT_STAMP).is_file()


def scan_class_names(root: Path) -> set[tuple[str, str]]:
    """(class_name, res path) pairs declared in project .gd files (regex scan, like the editor's)."""
    found: set[tuple[str, str]] = set()
    for file in iter_project_files(root, ".gd"):
        try:
            text = file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        match = CLASS_NAME_RE.search(text)
        if match:
            rel = file.relative_to(root).as_posix()
            found.add((match.group(1), "res://" + rel))
    return found


def cached_class_names(root: Path) -> set[tuple[str, str]] | None:
    cache_file = root / ".godot" / "global_script_class_cache.cfg"
    try:
        text = cache_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    found: set[tuple[str, str]] = set()
    for block in re.findall(r"\{[^{}]*\}", text):
        name = re.search(r'"class":\s*&?"([^"]+)"', block)
        path = re.search(r'"path":\s*"([^"]+)"', block)
        if name and path and path.group(1).endswith(".gd"):
            found.add((name.group(1), path.group(1)))
    return found


def _mismatch_key(root: Path, mismatch: set[tuple[str, str]]) -> str:
    parts: list[str] = []
    for name, res in sorted(mismatch):
        try:
            mtime = res_to_fs(root, res).stat().st_mtime_ns
        except OSError:
            mtime = -1
        parts.append(f"{name}|{res}|{mtime}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def class_cache_problem(root: Path) -> str | None:
    """Why the .godot cache needs an import, or None if it looks fresh."""
    if cache_missing(root):
        return ".godot import cache missing (fresh clone?)"
    scanned = scan_class_names(root)
    cached = cached_class_names(root) or set()
    mismatch = scanned ^ cached
    if not mismatch:
        return None
    memo = root / CLASS_SCAN_MEMO
    key = _mismatch_key(root, mismatch)
    try:
        if memo.read_text(encoding="utf-8").strip() == key:
            return None  # an import already ran for exactly this state; importing again would not help
    except OSError:
        pass
    added = {name for name, _ in scanned - cached}
    removed = {name for name, _ in cached - scanned}
    parts = []
    for label, names in (("new", added - removed), ("moved", added & removed), ("removed", removed - added)):
        if names:
            parts.append(f"{label}: " + ", ".join(sorted(names)[:6]))
    return "class_name list changed (" + "; ".join(parts) + ")"


def _remember_class_state(root: Path) -> None:
    scanned = scan_class_names(root)
    cached = cached_class_names(root) or set()
    mismatch = scanned ^ cached
    memo = root / CLASS_SCAN_MEMO
    try:
        if mismatch:
            memo.write_text(_mismatch_key(root, mismatch) + "\n", encoding="utf-8")
        elif memo.exists():
            memo.unlink()
    except OSError:
        pass


@contextlib.contextmanager
def import_lock(root: Path) -> Iterator[bool]:
    """Serialize imports of one checkout (parallel hooks/agents). Yields True if it had to wait."""
    key = hashlib.sha1(str(root.resolve()).lower().encode("utf-8")).hexdigest()[:12]
    lock = Path(tempfile.gettempdir()) / f"dev_py_import_{key}.lock"
    deadline = time.monotonic() + IMPORT_TIMEOUT
    waited = False
    while True:
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(handle, str(os.getpid()).encode("ascii"))
            os.close(handle)
            break
        except FileExistsError:
            try:
                age = time.time() - lock.stat().st_mtime
            except OSError:
                continue
            if age > IMPORT_TIMEOUT + 60:
                lock.unlink(missing_ok=True)  # left behind by a killed process
                continue
            if time.monotonic() > deadline:
                raise DevError(f"another import still holds {lock}; delete it if no Godot import is running") from None
            waited = True
            time.sleep(0.5)
    try:
        yield waited
    finally:
        lock.unlink(missing_ok=True)


def _godot_command_lines() -> list[tuple[str, str]]:
    """(pid, command line) of running processes whose executable name starts with "godot"."""
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            # Cheap pre-check (~0.2 s): usually no Godot process runs at all.
            listing = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH", "/FI", "IMAGENAME eq godot*"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=TOOL_TIMEOUT, creationflags=flags,
            )
            if b'"' not in listing.stdout:
                return []
            # Command lines need CIM (~1 s); only paid while some Godot process is running.
            # UTF-8 output, so project paths with accented user names still match.
            script = (
                "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
                "Get-CimInstance Win32_Process -Filter \"Name LIKE 'godot%'\" | "
                "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }"
            )
            encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=TOOL_TIMEOUT, creationflags=flags,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        text = result.stdout.decode("utf-8", errors="replace")
        rows = [line.split("|", 1) for line in text.splitlines() if "|" in line]
        return [(pid.strip(), cmd.strip()) for pid, cmd in rows]
    try:
        result = subprocess.run(["ps", "-Ao", "pid=,args="], stdin=subprocess.DEVNULL, capture_output=True, timeout=TOOL_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return []
    found: list[tuple[str, str]] = []
    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and Path(parts[1].split(" ", 1)[0]).name.lower().startswith("godot"):
            found.append((parts[0], parts[1]))
    return found


def editor_open(root: Path) -> str | None:
    """'pid N' of a Godot EDITOR that has this project open, else None.

    Matches how editors get started: the Project Manager and the editor's own restart pass
    `--path <dir> --editor` / `-e`, a terminal runs `godot -e --path <dir>`, and double-clicking
    project.godot passes its path. A running game (`--editor-pid`) is not an editor; a headless
    `--editor` run is (it writes .godot/ too). dev.py's own engine runs never pass -e/--editor.
    """
    try:
        wanted = str(root.resolve()).replace("\\", "/").rstrip("/").lower()
    except OSError:
        return None
    here = re.escape(wanted)
    for pid, command in _godot_command_lines():
        text = command.replace("\\", "/").lower()
        editor_flag = re.search(r'(?:^|[\s"])(?:-e|--editor)(?=[\s"]|$)', text)
        opens_here = re.search(here + r'/?(?=[\s"]|$)', text)
        project_file = re.search(here + r'/project\.godot(?=[\s"]|$)', text)
        if (editor_flag and opens_here) or project_file:
            return f"pid {pid}"
    return None


EDITOR_OPEN_HINT = (
    "click into the Godot editor window once (it rescans and registers new class_name scripts itself), "
    "then re-run; or close the editor and run `uv run tools/dev.py import`"
)


def run_import(root: Path) -> tuple[bool, str, RunResult]:
    """godot --headless --path <root> --import. Returns (ok, one-line summary, result)."""
    with import_lock(root):
        result = run_godot(root, ["--import"], timeout=IMPORT_TIMEOUT)
    _remember_class_state(root)
    errors = engine_error_lines(result.output)
    if result.timed_out or result.code != 0:
        return False, f"import: FAILED - {describe_exit(result, IMPORT_TIMEOUT)} after {result.seconds:.1f} s", result
    try:
        (root / ".godot" / IMPORT_STAMP).write_text(time.strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8")
    except OSError:
        pass
    summary = f"import: OK ({result.seconds:.1f} s)"
    if errors:
        summary += f" - {len(errors)} engine error line(s) ignored (common on a first import; `check` is the real gate; -v shows them)"
    return True, summary, result


def ensure_fresh_cache(root: Path, log: Log = say) -> None:
    """Import first when the .godot cache is missing or the class_name list changed.

    Never imports while a Godot editor has this project open (both would write .godot/): it logs
    why and carries on with the current cache instead.
    """
    reason = class_cache_problem(root)
    if reason is None:
        return
    editor = editor_open(root)
    if editor:
        log(
            f"import: SKIPPED - {reason}, but the Godot editor has this project open ({editor}); "
            f"errors about new or renamed classes may be false until you {EDITOR_OPEN_HINT}"
        )
        return
    with import_lock(root) as waited:
        pass
    if waited and class_cache_problem(root) is None:
        log("import: another process just refreshed the .godot cache")
        return
    log(f"import: {reason} - running import first...")
    ok, summary, result = run_import(root)
    log(summary)
    if not ok:
        for line in tail(result.output, 10):
            log("  " + line)
        raise DevError("import failed; fix the errors above or run `uv run tools/dev.py import -v`")


def cmd_import(root: Path, verbose: bool) -> int:
    editor = editor_open(root)
    if editor:
        say(f"import: ERROR - the Godot editor has this project open ({editor}) and imports by itself; {EDITOR_OPEN_HINT}")
        return 1
    ok, summary, result = run_import(root)
    if verbose:
        say(result.output.rstrip())
    elif not ok:
        for line in tail(result.output, 15):
            say("  " + line)
    say(summary)
    return 0 if ok else 1


# ----------------------------------------------------------------------------------------------
# check
# ----------------------------------------------------------------------------------------------


@dataclass
class CheckOutcome:
    ok: bool
    problems: list[str]
    notes: list[str]
    summary: str
    finished: bool = True


@dataclass
class _Problem:
    path: str
    line: int
    message: str
    compile_error: bool = False

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def parse_script_errors(output: str) -> list[_Problem]:
    """SCRIPT ERROR blocks -> problems. Compile errors are the ones raised in GDScript::reload."""
    problems: list[_Problem] = []
    seen: set[tuple[str, int, str]] = set()
    for match in SCRIPT_ERROR_RE.finditer(output):
        message = match.group("msg").strip()
        if message.startswith("Parse Error: "):
            message = message[len("Parse Error: ") :]
        key = (match.group("path"), int(match.group("line")), message)
        if key in seen:
            continue
        seen.add(key)
        problems.append(_Problem(key[0], key[1], key[2], match.group("func").strip() == "GDScript::reload"))
    return problems


def _order_problems(problems: list[_Problem]) -> list[_Problem]:
    return sorted(problems, key=lambda p: (p.path, p.line))


def expand_check_targets(root: Path, targets: list[str]) -> list[str]:
    """Turn user arguments into res:// .gd paths (folders expand to the .gd files inside them)."""
    result: list[str] = []
    for raw in targets:
        res = to_res_path(root, raw)
        if res.startswith("uid://"):
            raise DevError(f"{raw}: pass a file path, not a uid")
        fs_path = res_to_fs(root, res)
        if fs_path.is_dir():
            skip_addons = not res.rstrip("/").startswith("res://addons")
            files = [
                "res://" + f.relative_to(root).as_posix()
                for f in iter_project_files(root, ".gd", skip_addons=skip_addons, start=fs_path)
            ]
            result.extend(files)
        elif res.endswith(".gd"):
            result.append(res)
        else:
            raise DevError(f"{raw}: check only handles .gd files or folders")
    return list(dict.fromkeys(result))


def _check_run(root: Path, user_args: list[str]) -> tuple[RunResult, list[_Problem], list[str], list[str], re.Match[str] | None]:
    """One engine run of check_scripts.gd -> (result, problems, failed, missing, CHECK_DONE match)."""
    result = run_godot(root, ["-s", CHECK_SCRIPT], user_args, timeout=CHECK_TIMEOUT)
    output = result.output
    problems = parse_script_errors(output)
    failed = re.findall(r"^CHECK_FAIL (\S+)", output, re.M)
    missing = re.findall(r"^CHECK_MISSING (\S+)", output, re.M)
    done = re.search(r"^CHECK_DONE checked=(\d+) failed=(\d+)", output, re.M)
    load_errors = {m.group("path"): m.group("err") for m in FAILED_LOAD_RE.finditer(output)}
    problem_paths = {p.path for p in problems}
    for path in failed:
        if path not in problem_paths:
            reason = load_errors.get(path, "failed to compile; no engine message captured")
            problems.append(_Problem(path, 1, f"failed to load ({reason})"))
    for path in missing:
        problems.append(_Problem(path, 1, "file not found"))
    return result, problems, failed, missing, done


def _broken_dependencies(root: Path, problems: list[_Problem], checked: set[str]) -> list[str]:
    """Scripts named in 'could not resolve/preload' errors. The engine does not print a
    dependency's own parse error, so those files get a second check run."""
    deps: list[str] = []
    classes: dict[str, str] | None = None
    for problem in problems:
        for path in DEPENDENCY_PATH_RE.findall(problem.message):
            deps.append(path)
        for name in DEPENDENCY_CLASS_RE.findall(problem.message):
            if classes is None:
                classes = dict(scan_class_names(root))
            if name in classes:
                deps.append(classes[name])
    return [d for d in dict.fromkeys(deps) if d not in checked and d.endswith(".gd")]


def run_check(root: Path, targets: list[str] | None = None, log: Log = say, raw: list[str] | None = None) -> CheckOutcome:
    """Compile-check all project scripts (targets=None) or the given res:// .gd files."""
    ensure_fresh_cache(root, log)
    explicit = targets is not None
    user_args = list(targets or [])
    if explicit and not user_args:
        return CheckOutcome(True, [], [], "check: nothing to check (no .gd files matched)")
    result, problems, failed, missing, done = _check_run(root, user_args)
    if raw is not None:
        raw.append(result.output)
    if explicit and done and failed:
        deps = _broken_dependencies(root, [p for p in problems if p.path in failed], set(user_args))
        if deps:
            dep_result, dep_problems, dep_failed, _, _ = _check_run(root, deps)
            if raw is not None:
                raw.append(dep_result.output)
            known = {(p.path, p.line, p.message) for p in problems}
            problems += [p for p in dep_problems if (p.path, p.line, p.message) not in known and p.path in dep_failed]
    problems = _order_problems(problems)

    notes: list[str] = []
    if explicit:
        wanted = set(user_args)
        target_failed = any(p in wanted for p in failed + missing)
        if not target_failed:
            # The requested files compiled. Errors in other files (e.g. a broken autoload printed at
            # startup) are unrelated to this check: report them as notes, do not fail.
            notes = [p.render() for p in problems if p.path not in wanted]
            problems = [p for p in problems if p.path in wanted]

    seconds = f"{result.seconds:.1f} s"
    if not done:
        detail = describe_exit(result, CHECK_TIMEOUT)
        if not problems:
            problems_text = [f"  {line}" for line in tail(result.output, 12)]
            return CheckOutcome(False, problems_text, notes, f"check: ERROR - the engine run did not finish ({detail})", finished=False)
        return CheckOutcome(False, [p.render() for p in problems], notes, f"check: FAILED - engine run did not finish ({detail})", finished=False)
    checked = int(done.group(1))
    bad = len(set(failed) | set(missing))
    if problems or bad:
        files = len({p.path for p in problems} | set(failed) | set(missing))
        summary = f"check: FAILED - {len(problems)} error(s) in {files} file(s); {checked} script(s) checked ({seconds})"
        return CheckOutcome(False, [p.render() for p in problems], notes, summary)
    return CheckOutcome(True, [], notes, f"check: OK - {checked} script(s) compiled ({seconds})")


def cmd_check(root: Path, files: list[str], verbose: bool) -> int:
    targets = expand_check_targets(root, files) if files else None
    raw: list[str] = []
    outcome = run_check(root, targets, raw=raw)
    if verbose:
        for output in raw:
            say(output.rstrip())
    for line in outcome.problems:
        say(line)
    for note in outcome.notes:
        say(f"note (other file, not counted): {note}")
    say(outcome.summary)
    return 0 if outcome.ok else 1


# ----------------------------------------------------------------------------------------------
# test (GUT)
# ----------------------------------------------------------------------------------------------


def _gut_settings(root: Path) -> tuple[list[str], bool, str, str]:
    try:
        data = json.loads((root / ".gutconfig.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    dirs = [str(d) for d in data.get("dirs", [])] or ["res://test/"]
    return dirs, bool(data.get("include_subdirs", False)), str(data.get("prefix", "test_")), str(data.get("suffix", ".gd"))


def find_test_scripts(root: Path) -> list[str]:
    dirs, subdirs, prefix, suffix = _gut_settings(root)
    found: list[str] = []
    for res_dir in dirs:
        folder = res_to_fs(root, res_dir)
        if not folder.is_dir():
            continue
        if subdirs:
            files = iter_project_files(root, suffix, start=folder)
        else:
            files = (f for f in sorted(folder.iterdir()) if f.is_file() and f.name.endswith(suffix))
        found += ["res://" + f.relative_to(root).as_posix() for f in files if f.name.startswith(prefix)]
    return found


def cmd_test(root: Path, gut_args: list[str], verbose: bool) -> int:
    info_flags = ("-gh", "-gpo", "-gprint_gutconfig_sample", "-gcheck_update")
    info_only = any(a.split("=")[0] in info_flags for a in gut_args)
    custom_selection = any(a.startswith(("-gdir", "-gtest", "-gconfig")) for a in gut_args)
    if not custom_selection and not info_only:
        scripts = find_test_scripts(root)
        if not scripts:
            dirs = ", ".join(_gut_settings(root)[0])
            say(f"test: NO TESTS - no test_*.gd scripts under {dirs}; GUT was not run and nothing was verified")
            return 0
    ensure_fresh_cache(root)
    args = ["-s", GUT_CMDLN, f"-gconfig={GUT_CONFIG}", "-gexit", *gut_args]
    result = run_godot(root, args, timeout=TEST_TIMEOUT)
    output = result.output
    if verbose or info_only:
        say(output.rstrip())
        if info_only:
            return result.code if result.code is not None else 1

    compile_errors = [p for p in parse_script_errors(output) if p.compile_error]
    ignored = re.findall(r"Ignoring script (\S+) because it does not extend GutTest", output)
    nothing_run = "Nothing was run." in output
    unknown = re.search(r"^Unknown arguments:.*$", output, re.M)
    gut_errors = [line for line in output.splitlines() if line.startswith("[GUT ERROR]") and "Nothing was run" not in line]

    summary_lines: list[str] = []
    marker = output.find("= Run Summary")
    if marker != -1:
        for line in output[marker:].splitlines()[2:]:
            if line.strip() and not line.startswith("====="):
                summary_lines.append(line.rstrip())
    tests_ran = re.search(r"^Tests\s+(\d+|none)\s*$", output, re.M)
    failing = re.search(r"^Failing Tests\s+(\d+)\s*$", output, re.M)
    passing = re.search(r"^Passing Tests\s+(\d+|none)\s*$", output, re.M)

    # A test script that fails to compile is skipped by GUT with only a warning, and GUT still
    # exits 0, so compile errors (engine SCRIPT ERROR ... GDScript::reload) fail the run here.
    problems: list[str] = [p.render() for p in compile_errors]
    for path in ignored:
        if not any(p.startswith(path + ":") for p in problems):
            problems.append(f"{path}:1: skipped by GUT (does not extend GutTest, or failed to compile)")

    if not verbose:
        for line in problems:
            say(line)
        for line in gut_errors:
            say(line)
        for line in summary_lines:
            say(line)

    if result.timed_out:
        say(f"test: FAILED - GUT {describe_exit(result, TEST_TIMEOUT)}")
        return 1
    if unknown:
        say(unknown.group(0))
        say("test: FAILED - unknown GUT option (see `uv run tools/dev.py test -gh`)")
        return result.code or 1
    if result.code not in (0, None):
        count = failing.group(1) if failing else "?"
        say(f"test: FAILED - {count} failing test(s) (GUT exit code {result.code})")
        return result.code or 1
    if problems:
        say("test: FAILED - test script(s) did not compile; GUT skips them silently and would still exit 0")
        return 1
    if nothing_run or marker == -1 or not tests_ran or tests_ran.group(1) == "none":
        say("test: FAILED - GUT ran no tests (do -gselect / -gunit_test_name / -ginner_class match anything?)")
        return 1
    count = passing.group(1) if passing else "all"
    say(f"test: OK - {count} test(s) passed ({result.seconds:.1f} s)")
    return 0


# ----------------------------------------------------------------------------------------------
# smoke and shot
# ----------------------------------------------------------------------------------------------


def resolve_scene(root: Path, scene: str | None) -> str:
    if scene:
        res = to_res_path(root, scene)
        if res.startswith("res://") and not res_to_fs(root, res).is_file():
            raise DevError(f"scene not found: {res}")
        return res
    main = read_project_setting(root, "application", "run/main_scene")
    if not main:
        raise DevError("no scene given and application/run/main_scene is not set in project.godot")
    return main


RESOURCE_ERROR_RES = (
    # ERROR: res://a.tscn:3 - Parse Error: Missing 'type' in external resource tag.
    re.compile(r"^ERROR: (?P<path>res://[^\s:]+):(?P<line>\d+) - (?P<msg>.+)$"),
    # ERROR: Parse Error: Parse error. [Resource file res://a.tscn:5]
    re.compile(r"^ERROR: (?P<msg>.+?) \[Resource file (?P<path>res://[^\s:\]]+):(?P<line>\d+)\]$"),
)


def resource_load_errors(output: str, limit: int = 5) -> list[str]:
    """Engine ERROR lines that name a res:// file (e.g. a .tscn parse error), as `res://f:LINE: msg`.

    When a scene fails to load, these carry the real cause; the rest of the output only says
    "could not load scene".
    """
    found: list[str] = []
    for line in output.splitlines():
        if not line.startswith("ERROR:") or "res://" not in line:
            continue
        match = next((m for m in (r.match(line.strip()) for r in RESOURCE_ERROR_RES) if m), None)
        text = f"{match.group('path')}:{match.group('line')}: {match.group('msg').strip()}" if match else line[len("ERROR:") :].strip()
        if text not in found:
            found.append(text)
    return found[:limit]


def _print_load_failure(output: str) -> None:
    problems = [p.render() for p in parse_script_errors(output)]
    for line in problems + [e for e in resource_load_errors(output) if e not in problems]:
        say(line)


def _split_scene_frames(scene: str | None, frames: int | None) -> tuple[str | None, int | None]:
    """Allow `smoke 600` (frames only)."""
    if scene is not None and frames is None and scene.isdigit():
        return None, int(scene)
    return scene, frames


def cmd_smoke(root: Path, scene: str | None, frames: int | None, verbose: bool) -> int:
    scene, frames = _split_scene_frames(scene, frames)
    frame_count = max(1, frames or DEFAULT_SMOKE_FRAMES)
    scene_res = resolve_scene(root, scene)
    ensure_fresh_cache(root)
    timeout = 60.0 + frame_count * 0.1
    result = run_godot(root, ["--fixed-fps", "60", "-s", SMOKE_SCRIPT], [scene_res, str(frame_count)], timeout=timeout)
    output = result.output
    if verbose:
        say(output.rstrip())
    errors = re.findall(r"^SMOKE_ERROR (.*)$", output, re.M)
    fail = re.search(r"^SMOKE_FAIL (.*)$", output, re.M)
    done = re.search(r"^SMOKE_DONE scene=\S+ frames=(\d+) errors=(\d+)", output, re.M)
    if not verbose:
        for line in errors:
            say(line)
    if fail:
        if not verbose:
            _print_load_failure(output)
        say(f"smoke: FAILED - {fail.group(1)}")
        return 1
    if not done:
        for line in engine_error_lines(output)[:10] or tail(output, 10):
            say("  " + line)
        say(f"smoke: FAILED - {scene_res} did not finish {frame_count} frame(s): {describe_exit(result, timeout)} - did the scene hang, crash or quit early?")
        return 1
    count = int(done.group(2))
    if count:
        extra = f" (first {len(errors)} shown)" if count > len(errors) else ""
        say(f"smoke: FAILED - {count} error(s) logged while running {scene_res} for {frame_count} frames{extra}")
        return 1
    say(f"smoke: OK - {scene_res} ran {frame_count} frames with 0 errors ({result.seconds:.1f} s)")
    return 0


def cmd_shot(root: Path, scene: str | None, frames: int | None, out: str | None, verbose: bool) -> int:
    scene, frames = _split_scene_frames(scene, frames)
    frame_count = max(1, frames or DEFAULT_SHOT_FRAMES)
    scene_res = resolve_scene(root, scene)
    ensure_fresh_cache(root)
    if out:
        out_path = Path(native_path(out))
        if not out_path.is_absolute():
            out_path = Path.cwd() / out_path
    else:
        stem = Path(scene_res.split("://", 1)[-1]).stem or "scene"
        out_path = root / SHOTS_DIR / f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}.png"
    if out_path.suffix.lower() != ".png":
        raise DevError(f"--out must end in .png: {out_path}")
    out_path = Path(os.path.abspath(out_path))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    timeout = 120.0 + frame_count * 0.2
    result = run_godot(
        root,
        ["--fixed-fps", "60", "-s", SHOT_SCRIPT],
        [scene_res, out_path.as_posix(), str(frame_count)],
        timeout=timeout,
        headless=False,
    )
    output = result.output
    if verbose:
        say(output.rstrip())
    fail = re.search(r"^SHOT_FAIL (.*)$", output, re.M)
    ok = re.search(r"^SHOT_OK ", output, re.M)
    if fail or not ok or not out_path.is_file():
        if not verbose:
            _print_load_failure(output)
        reason = fail.group(1) if fail else describe_exit(result, timeout)
        say(f"shot: FAILED - {reason}")
        return 1
    errors = engine_error_lines(output)
    if errors:
        say(f"shot: note - {len(errors)} engine error line(s) while rendering (run `smoke` to investigate)")
    say(f"shot: OK - {scene_res} after {frame_count} frames ({result.seconds:.1f} s)")
    say(str(out_path))
    return 0


# ----------------------------------------------------------------------------------------------
# api
# ----------------------------------------------------------------------------------------------


def api_dir(root: Path) -> Path:
    return root / API_DIRNAME


def api_present(root: Path) -> bool:
    folder = api_dir(root)
    return (folder / "extension_api.json").is_file() and (folder / "xml" / "doc" / "classes").is_dir()


def api_version(root: Path) -> str | None:
    """Version recorded in .godot-api/extension_api.json (reads only the header)."""
    try:
        with open(api_dir(root) / "extension_api.json", encoding="utf-8") as handle:
            head = handle.read(4096)
    except OSError:
        return None
    parts = [re.search(rf'"version_{key}":\s*(\d+)', head) for key in ("major", "minor", "patch")]
    if not all(parts):
        return None
    return ".".join(p.group(1) for p in parts if p)


def _rmtree(path: Path) -> None:
    def on_error(func: Callable[..., object], target: str, _exc: object) -> None:
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=on_error)
    else:
        shutil.rmtree(path, onerror=on_error)


def generate_api(root: Path, log: Log = say) -> bool:
    """Regenerate .godot-api/extension_api.json and .godot-api/xml/ (staged, then swapped in)."""
    godot = find_godot()
    folder = api_dir(root)
    staging = folder / ".staging"
    _rmtree(staging)
    staging.mkdir(parents=True)
    # --path would chdir into the project, so run from the staging folder without it.
    dump = run_process([godot.path, "--headless", "--dump-extension-api-with-docs"], cwd=staging, timeout=API_TIMEOUT)
    if dump.timed_out or not (staging / "extension_api.json").is_file():
        log(f"api: FAILED - --dump-extension-api-with-docs ({describe_exit(dump, API_TIMEOUT)})")
        for line in tail(dump.output, 8):
            log("  " + line)
        return False
    (staging / "xml").mkdir()
    doctool = run_process([godot.path, "--headless", "--doctool", "xml"], cwd=staging, timeout=API_TIMEOUT)
    if doctool.timed_out or doctool.code != 0 or not (staging / "xml" / "doc" / "classes").is_dir():
        log(f"api: FAILED - --doctool ({describe_exit(doctool, API_TIMEOUT)})")
        for line in tail(doctool.output, 8):
            log("  " + line)
        return False
    os.replace(staging / "extension_api.json", folder / "extension_api.json")
    old = folder / "xml.old"
    _rmtree(old)
    if (folder / "xml").exists():
        os.replace(folder / "xml", old)
    os.replace(staging / "xml", folder / "xml")
    _rmtree(old)
    _rmtree(staging)
    count = sum(1 for _ in (folder / "xml").rglob("*.xml"))
    log(f"api: OK - .godot-api for Godot {api_version(root) or '?'} ({count} XML files; {dump.seconds + doctool.seconds:.1f} s)")
    return True


def fetch_doc_sources(root: Path, version: str, log: Log = say) -> bool:
    """Sparse-clone godotengine/godot at <version>-stable (class reference XML with descriptions)."""
    git = shutil.which("git")
    if not git:
        log("api: FAILED - git not found (needed for --with-docs)")
        return False
    src = api_dir(root) / "src"
    tag = f"{version}-stable"
    marker = src / ".dev_py_tag"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == tag:
        log(f"api: docs source already at {tag} ({src})")
        return True
    _rmtree(src)
    clone = run_process(
        [git, "clone", "--depth", "1", "--branch", tag, "--filter=blob:none", "--sparse", GODOT_REPO, str(src)],
        cwd=root,
        timeout=API_TIMEOUT,
    )
    if clone.code != 0:
        log(f"api: FAILED - git clone of {tag} ({describe_exit(clone, API_TIMEOUT)})")
        for line in tail(clone.output, 6):
            log("  " + line)
        return False
    # Argument list, no shell: Git Bash path mangling of '/doc/classes/' cannot happen here.
    sparse = run_process(
        [git, "-C", str(src), "sparse-checkout", "set", "--no-cone", "/doc/classes/", "/modules/*/doc_classes/", "/platform/*/doc_classes/"],
        cwd=root,
        timeout=API_TIMEOUT,
    )
    if sparse.code != 0:
        log(f"api: FAILED - git sparse-checkout ({describe_exit(sparse, API_TIMEOUT)})")
        for line in tail(sparse.output, 6):
            log("  " + line)
        return False
    marker.write_text(tag + "\n", encoding="utf-8")
    count = sum(1 for _ in src.rglob("*.xml"))
    log(f"api: OK - docs source {tag} in {src} ({count} XML files with descriptions)")
    return True


def cmd_api(root: Path, with_docs: bool) -> int:
    ok = generate_api(root)
    if ok and with_docs:
        ok = fetch_doc_sources(root, read_pinned_version(root) or godot_version().split(".stable")[0])
    return 0 if ok else 1


# ----------------------------------------------------------------------------------------------
# lookup
# ----------------------------------------------------------------------------------------------

# Godot 3 names that models still produce. Every target is verified against the 4.7.2 API by
# `lookup` itself (targets that do not resolve are dropped at runtime).
GODOT3_RENAMES: dict[str, tuple[str, str]] = {
    # classes
    "KinematicBody": ("CharacterBody3D", "Godot 3 name; velocity is a property, move_and_slide() takes no arguments"),
    "KinematicBody2D": ("CharacterBody2D", "Godot 3 name; velocity is a property, move_and_slide() takes no arguments"),
    "KinematicCollision": ("KinematicCollision3D", "Godot 3 name"),
    "Spatial": ("Node3D", "Godot 3 name"),
    "SpatialMaterial": ("StandardMaterial3D", "Godot 3 name"),
    "MeshInstance": ("MeshInstance3D", "Godot 3 name"),
    "MultiMeshInstance": ("MultiMeshInstance3D", "Godot 3 name"),
    "Camera": ("Camera3D", "Godot 3 name"),
    "Area": ("Area3D", "Godot 3 name"),
    "RigidBody": ("RigidBody3D", "Godot 3 name"),
    "StaticBody": ("StaticBody3D", "Godot 3 name"),
    "PhysicsBody": ("PhysicsBody3D", "Godot 3 name"),
    "CollisionObject": ("CollisionObject3D", "Godot 3 name"),
    "CollisionShape": ("CollisionShape3D", "Godot 3 name"),
    "CollisionPolygon": ("CollisionPolygon3D", "Godot 3 name"),
    "RayCast": ("RayCast3D", "Godot 3 name"),
    "SpringArm": ("SpringArm3D", "Godot 3 name"),
    "RemoteTransform": ("RemoteTransform3D", "Godot 3 name"),
    "Position2D": ("Marker2D", "Godot 3 name"),
    "Position3D": ("Marker3D", "Godot 3 name"),
    "Sprite": ("Sprite2D", "Godot 3 name (for 2D-in-3D characters use Sprite3D / AnimatedSprite3D)"),
    "AnimatedSprite": ("AnimatedSprite2D", "Godot 3 name (for 2D-in-3D characters use AnimatedSprite3D)"),
    "Particles": ("GPUParticles3D", "Godot 3 name"),
    "Particles2D": ("GPUParticles2D", "Godot 3 name"),
    "CPUParticles": ("CPUParticles3D", "Godot 3 name"),
    "Light": ("Light3D", "Godot 3 name"),
    "DirectionalLight": ("DirectionalLight3D", "Godot 3 name"),
    "OmniLight": ("OmniLight3D", "Godot 3 name"),
    "SpotLight": ("SpotLight3D", "Godot 3 name"),
    "GIProbe": ("VoxelGI", "Godot 3 name"),
    "BakedLightmap": ("LightmapGI", "Godot 3 name"),
    "GeometryInstance": ("GeometryInstance3D", "Godot 3 name"),
    "VisualInstance": ("VisualInstance3D", "Godot 3 name"),
    "Listener": ("AudioListener3D", "Godot 3 name"),
    "Listener2D": ("AudioListener2D", "Godot 3 name"),
    "VisibilityNotifier": ("VisibleOnScreenNotifier3D", "Godot 3 name"),
    "VisibilityNotifier2D": ("VisibleOnScreenNotifier2D", "Godot 3 name"),
    "VisibilityEnabler": ("VisibleOnScreenEnabler3D", "Godot 3 name"),
    "VisibilityEnabler2D": ("VisibleOnScreenEnabler2D", "Godot 3 name"),
    "Path": ("Path3D", "Godot 3 name"),
    "PathFollow": ("PathFollow3D", "Godot 3 name"),
    "NavigationMeshInstance": ("NavigationRegion3D", "Godot 3 name"),
    "NavigationPolygonInstance": ("NavigationRegion2D", "Godot 3 name"),
    "NavigationAgent": ("NavigationAgent3D", "Godot 3 name"),
    "Skeleton": ("Skeleton3D", "Godot 3 name"),
    "BoneAttachment": ("BoneAttachment3D", "Godot 3 name"),
    "SoftBody": ("SoftBody3D", "Godot 3 name"),
    "VehicleBody": ("VehicleBody3D", "Godot 3 name"),
    "VehicleWheel": ("VehicleWheel3D", "Godot 3 name"),
    "Joint": ("Joint3D", "Godot 3 name"),
    "HingeJoint": ("HingeJoint3D", "Godot 3 name"),
    "PinJoint": ("PinJoint3D", "Godot 3 name"),
    "SliderJoint": ("SliderJoint3D", "Godot 3 name"),
    "ConeTwistJoint": ("ConeTwistJoint3D", "Godot 3 name"),
    "Generic6DOFJoint": ("Generic6DOFJoint3D", "Godot 3 name"),
    "BoxShape": ("BoxShape3D", "Godot 3 name"),
    "SphereShape": ("SphereShape3D", "Godot 3 name"),
    "CapsuleShape": ("CapsuleShape3D", "Godot 3 name"),
    "CylinderShape": ("CylinderShape3D", "Godot 3 name"),
    "ConvexPolygonShape": ("ConvexPolygonShape3D", "Godot 3 name"),
    "ConcavePolygonShape": ("ConcavePolygonShape3D", "Godot 3 name"),
    "HeightMapShape": ("HeightMapShape3D", "Godot 3 name"),
    "PlaneShape": ("WorldBoundaryShape3D", "Godot 3 name"),
    "LineShape2D": ("WorldBoundaryShape2D", "Godot 3 name"),
    "RayShape": ("SeparationRayShape3D", "Godot 3 name"),
    "RayShape2D": ("SeparationRayShape2D", "Godot 3 name"),
    "CubeMesh": ("BoxMesh", "Godot 3 name"),
    "CSGBox": ("CSGBox3D", "Godot 3 name"),
    "CSGSphere": ("CSGSphere3D", "Godot 3 name"),
    "CSGCylinder": ("CSGCylinder3D", "Godot 3 name"),
    "CSGMesh": ("CSGMesh3D", "Godot 3 name"),
    "CSGPolygon": ("CSGPolygon3D", "Godot 3 name"),
    "CSGTorus": ("CSGTorus3D", "Godot 3 name"),
    "CSGCombiner": ("CSGCombiner3D", "Godot 3 name"),
    "ARVROrigin": ("XROrigin3D", "Godot 3 name"),
    "ARVRCamera": ("XRCamera3D", "Godot 3 name"),
    "ARVRServer": ("XRServer", "Godot 3 name"),
    "World": ("World3D", "Godot 3 name"),
    "ViewportContainer": ("SubViewportContainer", "Godot 3 name"),
    "ToolButton": ("Button", "Godot 3 name (set flat = true)"),
    "VideoPlayer": ("VideoStreamPlayer", "Godot 3 name"),
    "WindowDialog": ("Window", "Godot 3 name"),
    "PopupDialog": ("Popup", "Godot 3 name"),
    "Reference": ("RefCounted", "Godot 3 name"),
    "StreamTexture": ("CompressedTexture2D", "Godot 3 name"),
    "DynamicFont": ("FontFile", "Godot 3 name"),
    "DynamicFontData": ("FontFile", "Godot 3 name"),
    "BitmapFont": ("FontFile", "Godot 3 name"),
    "AnimationTreePlayer": ("AnimationTree", "Godot 3 name"),
    "AStar": ("AStar3D", "Godot 3 name"),
    "File": ("FileAccess", "Godot 3 name; use FileAccess.open(path, FileAccess.READ)"),
    "Directory": ("DirAccess", "Godot 3 name; use DirAccess.open(path)"),
    "JSONParseResult": ("JSON", "Godot 3 name; use JSON.parse_string() or JSON.new().parse()"),
    "VisualServer": ("RenderingServer", "Godot 3 name"),
    "PhysicsServer": ("PhysicsServer3D", "Godot 3 name"),
    "Physics2DServer": ("PhysicsServer2D", "Godot 3 name"),
    "PhysicsDirectSpaceState": ("PhysicsDirectSpaceState3D", "Godot 3 name"),
    "Physics2DDirectSpaceState": ("PhysicsDirectSpaceState2D", "Godot 3 name"),
    "PhysicsDirectBodyState": ("PhysicsDirectBodyState3D", "Godot 3 name"),
    "PhysicsShapeQueryParameters": ("PhysicsShapeQueryParameters3D", "Godot 3 name"),
    "StreamPeerSSL": ("StreamPeerTLS", "Godot 3 name"),
    "NetworkedMultiplayerENet": ("ENetMultiplayerPeer", "Godot 3 name"),
    "Quat": ("Quaternion", "Godot 3 name"),
    "Transform": ("Transform3D", "Godot 3 name"),
    "PoolByteArray": ("PackedByteArray", "Godot 3 name"),
    "PoolIntArray": ("PackedInt32Array", "Godot 3 name (PackedInt64Array also exists)"),
    "PoolRealArray": ("PackedFloat32Array", "Godot 3 name (PackedFloat64Array also exists)"),
    "PoolStringArray": ("PackedStringArray", "Godot 3 name"),
    "PoolVector2Array": ("PackedVector2Array", "Godot 3 name"),
    "PoolVector3Array": ("PackedVector3Array", "Godot 3 name"),
    "PoolColorArray": ("PackedColorArray", "Godot 3 name"),
    "FuncRef": ("Callable", "Godot 3 name; use Callable(object, \"method\") or a method reference"),
    "EditorSpatialGizmo": ("EditorNode3DGizmo", "Godot 3 name"),
    # members (checked when the class exists but the member does not; ancestors apply too)
    "PackedScene.instance": ("PackedScene.instantiate", "Godot 3 name"),
    "SceneTree.change_scene": ("SceneTree.change_scene_to_file", "Godot 3 name"),
    "CanvasItem.update": ("CanvasItem.queue_redraw", "Godot 3 name"),
    "Node.filename": ("Node.scene_file_path", "Godot 3 name"),
    "Node.raise": ("CanvasItem.move_to_front", "Godot 3 name; for a plain Node use get_parent().move_child(self, -1)"),
    "Node.pause_mode": ("Node.process_mode", "Godot 3 name"),
    "Node.set_network_master": ("Node.set_multiplayer_authority", "Godot 3 name"),
    "Node3D.translation": ("Node3D.position", "Godot 3 name"),
    "Node3D.global_translation": ("Node3D.global_position", "Godot 3 name"),
    "Control.rect_position": ("Control.position", "Godot 3 name"),
    "Control.rect_global_position": ("Control.global_position", "Godot 3 name"),
    "Control.rect_size": ("Control.size", "Godot 3 name"),
    "Control.rect_min_size": ("Control.custom_minimum_size", "Godot 3 name"),
    "Control.rect_rotation": ("Control.rotation", "Godot 3 name"),
    "Control.rect_scale": ("Control.scale", "Godot 3 name"),
    "Control.rect_pivot_offset": ("Control.pivot_offset", "Godot 3 name"),
    "CharacterBody3D.move_and_slide_with_snap": ("CharacterBody3D.move_and_slide", "Godot 3 API; set floor_snap_length instead"),
    "CharacterBody2D.move_and_slide_with_snap": ("CharacterBody2D.move_and_slide", "Godot 3 API; set floor_snap_length instead"),
    "AnimatedSprite3D.frames": ("AnimatedSprite3D.sprite_frames", "Godot 3 name"),
    "AnimatedSprite2D.frames": ("AnimatedSprite2D.sprite_frames", "Godot 3 name"),
    "Tween.interpolate_property": ("Tween.tween_property", "Godot 3 API; create tweens with Node.create_tween()"),
    "Engine.editor_hint": ("Engine.is_editor_hint", "Godot 3 name"),
    "Engine.get_idle_frames": ("Engine.get_process_frames", "Godot 3 name"),
    "OS.get_ticks_msec": ("Time.get_ticks_msec", "moved to Time"),
    "OS.get_ticks_usec": ("Time.get_ticks_usec", "moved to Time"),
    "OS.get_unix_time": ("Time.get_unix_time_from_system", "moved to Time"),
    "OS.get_datetime": ("Time.get_datetime_dict_from_system", "moved to Time"),
    "Texture2D.get_data": ("Texture2D.get_image", "Godot 3 name"),
    "Array.empty": ("Array.is_empty", "Godot 3 name"),
    "Dictionary.empty": ("Dictionary.is_empty", "Godot 3 name"),
    "String.empty": ("String.is_empty", "Godot 3 name"),
    "Array.remove": ("Array.remove_at", "Godot 3 name"),
    "Array.invert": ("Array.reverse", "Godot 3 name"),
    # global functions
    "deg2rad": ("@GlobalScope.deg_to_rad", "Godot 3 name"),
    "rad2deg": ("@GlobalScope.rad_to_deg", "Godot 3 name"),
    "linear2db": ("@GlobalScope.linear_to_db", "Godot 3 name"),
    "db2linear": ("@GlobalScope.db_to_linear", "Godot 3 name"),
    "rand_range": ("@GlobalScope.randf_range", "Godot 3 name (randi_range for ints)"),
    "stepify": ("@GlobalScope.snapped", "Godot 3 name"),
    "range_lerp": ("@GlobalScope.remap", "Godot 3 name"),
    "str2var": ("@GlobalScope.str_to_var", "Godot 3 name"),
    "var2str": ("@GlobalScope.var_to_str", "Godot 3 name"),
    "bytes2var": ("@GlobalScope.bytes_to_var", "Godot 3 name"),
    "var2bytes": ("@GlobalScope.var_to_bytes", "Godot 3 name"),
    "inst2dict": ("@GDScript.inst_to_dict", "Godot 3 name"),
    "dict2inst": ("@GDScript.dict_to_inst", "Godot 3 name"),
    "parse_json": ("JSON.parse_string", "Godot 3 function"),
    "to_json": ("JSON.stringify", "Godot 3 function"),
    "funcref": ("Callable", "Godot 3 function; use Callable(object, \"method\")"),
    "yield": ("", "Godot 3 keyword; use `await signal` / `await coroutine()`"),
    "export": ("@GDScript.@export", "Godot 3 keyword; use the @export annotation"),
    "onready": ("@GDScript.@onready", "Godot 3 keyword; use the @onready annotation"),
    "tool": ("@GDScript.@tool", "Godot 3 keyword; use the @tool annotation"),
}

BBCODE_REFS = re.compile(r"\[(?:member|method|signal|constant|enum|param|theme_item|annotation|constructor|operator) ([^\]]+)\]")


def bbcode_to_text(text: str) -> str:
    """Readable plain text from Godot doc BBCode (GDScript code blocks only)."""
    text = re.sub(r"\[csharp\].*?\[/csharp\]", "", text, flags=re.S)
    text = re.sub(r"\[/?(?:codeblocks|gdscript)\]", "", text)

    def block(match: re.Match[str]) -> str:
        code = textwrap.dedent(match.group(1).strip("\n"))
        return "\n" + textwrap.indent(code, "    ") + "\n"

    text = re.sub(r"\[codeblock[^\]]*\](.*?)\[/codeblock\]", block, text, flags=re.S)
    text = re.sub(r"\[code\](.*?)\[/code\]", r"`\1`", text, flags=re.S)
    text = re.sub(r"\[url=([^\]]+)\](.*?)\[/url\]", r"\2 (\1)", text, flags=re.S)

    def ref(match: re.Match[str]) -> str:
        value = match.group(1)
        return value + "()" if match.group(0).startswith("[method") else value

    text = BBCODE_REFS.sub(ref, text)
    text = re.sub(r"\[/?(?:b|i|u|s|kbd|center|font[^\]]*|color[^\]]*)\]", "", text)
    text = text.replace("[br]", "\n")
    text = re.sub(r"\[([A-Za-z@][A-Za-z0-9_]*)\]", lambda m: m.group(0) if m.group(1) in ("lb", "rb") else m.group(1), text)
    text = text.replace("[lb]", "[").replace("[rb]", "]")
    lines = [line.rstrip() for line in text.strip().splitlines()]
    return "\n".join(lines).strip()


def _type_text(element: ET.Element | None) -> str:
    if element is None:
        return "void"
    value = element.get("enum") or element.get("type") or "Variant"
    if value.endswith("[]"):
        value = f"Array[{value[:-2]}]"
    return value


class ApiDB:
    """Reads .godot-api (doctool XML for signatures, extension_api.json for descriptions)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.folder = api_dir(root)
        self.version = api_version(root) or read_pinned_version(root) or "?"
        self.xml_index = self._index(self.folder / "xml")
        self.src_index = self._index(self.folder / "src")
        self._xml_cache: dict[Path, ET.Element | None] = {}
        self._json: dict[str, object] | None = None

    @staticmethod
    def _index(base: Path) -> dict[str, Path]:
        index: dict[str, Path] = {}
        if not base.is_dir():
            return index
        for folder in [base / "doc" / "classes", *sorted(base.glob("modules/*/doc_classes")), *sorted(base.glob("platform/*/doc_classes"))]:
            if folder.is_dir():
                for file in folder.glob("*.xml"):
                    index.setdefault(file.stem, file)
        return index

    # -- raw access -----------------------------------------------------------------------------

    def _parse(self, path: Path | None) -> ET.Element | None:
        if path is None:
            return None
        if path not in self._xml_cache:
            try:
                self._xml_cache[path] = ET.parse(path).getroot()
            except (OSError, ET.ParseError):
                self._xml_cache[path] = None
        return self._xml_cache[path]

    def xml(self, cls: str) -> ET.Element | None:
        return self._parse(self.xml_index.get(cls))

    def src(self, cls: str) -> ET.Element | None:
        return self._parse(self.src_index.get(cls))

    @property
    def json(self) -> dict[str, object]:
        if self._json is None:
            try:
                with open(self.folder / "extension_api.json", encoding="utf-8") as handle:
                    self._json = json.load(handle)
            except (OSError, ValueError):
                self._json = {}
        return self._json

    def json_class(self, cls: str) -> dict[str, object] | None:
        for key in ("classes", "builtin_classes"):
            for entry in self.json.get(key, []):  # type: ignore[union-attr]
                if isinstance(entry, dict) and entry.get("name") == cls:
                    return entry
        return None

    # -- names ----------------------------------------------------------------------------------

    def class_names(self) -> list[str]:
        return sorted(self.xml_index)

    def canonical_class(self, name: str) -> str | None:
        if name in self.xml_index:
            return name
        lowered = {n.lower(): n for n in self.xml_index}
        return lowered.get(name.lower())

    def chain(self, cls: str) -> list[str]:
        result: list[str] = []
        current: str | None = cls
        while current and current not in result:
            result.append(current)
            element = self.xml(current)
            current = element.get("inherits") if element is not None else None
        return result

    def enum_values(self, enum: str) -> list[tuple[str, str]]:
        """[(NAME, value)] for 'Class.Enum' or a global enum name."""
        if "." in enum:
            cls, name = enum.rsplit(".", 1)
        else:
            cls, name = "@GlobalScope", enum
        element = self.xml(cls)
        if element is None:
            return []
        return [(c.get("name", ""), c.get("value", "")) for c in element.iterfind("constants/constant") if c.get("enum") == name]

    # -- descriptions ---------------------------------------------------------------------------

    def _src_description(self, cls: str, tag: str, name: str | None) -> str:
        element = self.src(cls)
        if element is None:
            return ""
        if name is None:
            node = element.find("brief_description")
            full = element.find("description")
            parts = [textwrap.dedent((n.text or "").strip("\n")).strip() for n in (node, full) if n is not None]
            return "\n\n".join(p for p in parts if p)
        for candidate in element.iter(tag):
            if candidate.get("name") == name:
                desc = candidate.find("description")
                text = desc.text if desc is not None else candidate.text
                return textwrap.dedent((text or "").strip("\n")).strip()
        return ""

    def _json_description(self, cls: str, kind: str, name: str | None) -> str:
        if cls == "@GlobalScope":
            if kind == "method":
                for entry in self.json.get("utility_functions", []):  # type: ignore[union-attr]
                    if isinstance(entry, dict) and entry.get("name") == name:
                        return str(entry.get("description", ""))
            if kind == "constant":
                for enum in self.json.get("global_enums", []):  # type: ignore[union-attr]
                    for value in enum.get("values", []) if isinstance(enum, dict) else []:
                        if value.get("name") == name:
                            return str(value.get("description", ""))
                for entry in self.json.get("global_constants", []):  # type: ignore[union-attr]
                    if isinstance(entry, dict) and entry.get("name") == name:
                        return str(entry.get("description", ""))
            if kind == "property" and name:
                entry = self.json_class(name)
                return str(entry.get("brief_description", "")) if entry else ""
            return ""
        entry = self.json_class(cls)
        if entry is None:
            return ""
        if name is None:
            brief = str(entry.get("brief_description", "")).strip()
            full = str(entry.get("description", "")).strip()
            return "\n\n".join(p for p in (brief, full) if p)
        keys = {"method": ("methods",), "property": ("properties", "members"), "signal": ("signals",), "constant": ("constants",), "operator": ("operators",)}.get(kind, ())
        for key in keys:
            for item in entry.get(key, []) or []:  # type: ignore[union-attr]
                if isinstance(item, dict) and item.get("name") == name:
                    return str(item.get("description", ""))
        if kind == "constant":
            for enum in entry.get("enums", []) or []:  # type: ignore[union-attr]
                for value in enum.get("values", []) if isinstance(enum, dict) else []:
                    if value.get("name") == name:
                        return str(value.get("description", ""))
        return ""

    def description(self, cls: str, kind: str, name: str | None) -> str:
        tag = {"method": "method", "property": "member", "signal": "signal", "constant": "constant", "annotation": "annotation", "theme_item": "theme_item"}.get(kind, kind)
        text = self._src_description(cls, tag, name) if self.src_index else ""
        if not text:
            text = self._json_description(cls, kind, name)
        text = text.replace("$DOCS_URL", docs_url(self.version, "").split("/classes/")[0])
        return bbcode_to_text(text) if text else ""

    def brief(self, cls: str) -> str:
        element = self.src(cls)
        if element is not None:
            node = element.find("brief_description")
            if node is not None and (node.text or "").strip():
                return bbcode_to_text(node.text or "")
        entry = self.json_class(cls)
        return bbcode_to_text(str(entry.get("brief_description", ""))) if entry else ""

    # -- members --------------------------------------------------------------------------------

    def members(self, cls: str) -> list[tuple[str, str, ET.Element | None]]:
        """[(kind, name, element)] declared directly on cls."""
        element = self.xml(cls)
        if element is None:
            return []
        found: list[tuple[str, str, ET.Element | None]] = []
        for kind, path in (
            ("method", "methods/method"),
            ("property", "members/member"),
            ("signal", "signals/signal"),
            ("constant", "constants/constant"),
            ("annotation", "annotations/annotation"),
            ("theme_item", "theme_items/theme_item"),
        ):
            for node in element.iterfind(path):
                found.append((kind, node.get("name", ""), node))
        enums = sorted({c.get("enum", "") for c in element.iterfind("constants/constant") if c.get("enum")})
        found += [("enum", name, None) for name in enums]
        return found

    def find_member(self, cls: str, name: str) -> tuple[str, str, str, ET.Element | None] | None:
        """(owner class, kind, name, element), searching the inheritance chain."""
        for owner in self.chain(cls):
            items = self.members(owner)
            for kind, member, node in items:
                if member == name or (kind == "annotation" and member == "@" + name):
                    return owner, kind, member, node
        for owner in self.chain(cls):
            for kind, member, node in self.members(owner):
                if member.lower() == name.lower():
                    return owner, kind, member, node
        return None

    def all_member_names(self, cls: str) -> list[str]:
        names: set[str] = set()
        for owner in self.chain(cls):
            names.update(member for _, member, _ in self.members(owner))
        return sorted(names)


def docs_url(version: str, cls: str, kind: str | None = None, name: str | None = None) -> str:
    major_minor = ".".join(version.split(".")[:2]) if version and version != "?" else "stable"
    page = f"https://docs.godotengine.org/en/{major_minor}/classes/class_{cls.lower()}.html"
    if kind in ("method", "property", "signal", "constant") and name:
        anchor_kind = {"property": "property", "method": "method", "signal": "signal", "constant": "constant"}[kind]
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        page += f"#class-{cls.lower().lstrip('@')}-{anchor_kind}-{slug}"
    return page


def _truncate(text: str, full: bool, limit: int = 1500) -> str:
    if full or len(text) <= limit:
        return text
    cut = text[:limit].rsplit("\n", 1)[0] if "\n" in text[:limit] else text[:limit]
    return cut.rstrip() + "\n  ... (truncated; add --full for the whole text)"


def _indent(text: str) -> str:
    return textwrap.indent(text, "  ")


class Lookup:
    def __init__(self, db: ApiDB, full: bool) -> None:
        self.db = db
        self.full = full
        self.lines: list[str] = []

    def emit(self, line: str = "") -> None:
        self.lines.append(line)

    def emit_description(self, text: str) -> None:
        if text:
            self.emit(_indent(_truncate(text, self.full)))
        elif not self.db.src_index:
            self.emit("  (no description in the local dump; `uv run tools/dev.py api --with-docs` adds full docs)")

    def emit_enum(self, enum: str) -> None:
        values = self.db.enum_values(enum)
        if not values:
            return
        shown = ", ".join(f"{n}={v}" for n, v in values[:16])
        more = f", ... ({len(values)} values)" if len(values) > 16 else ""
        self.emit(f"  enum {enum}: {shown}{more}")

    def enum_default(self, enum: str | None, default: str | None) -> str:
        if not enum or default is None:
            return ""
        for name, value in self.db.enum_values(enum):
            if value == default:
                return f"  # {name}"
        return ""

    # -- renderers ------------------------------------------------------------------------------

    def render_class(self, cls: str) -> None:
        db = self.db
        chain = db.chain(cls)
        element = db.xml(cls)
        builtin_names = {c.get("name") for c in db.json.get("builtin_classes", []) if isinstance(c, dict)}  # type: ignore[union-attr]
        kind = "builtin type" if cls in builtin_names else "class"
        self.emit(f"{kind} {cls}  (Godot {db.version})")
        if len(chain) > 1:
            self.emit("  inherits: " + " < ".join(chain[1:]))
        brief = db.brief(cls)
        if brief:
            self.emit(_indent(_truncate(brief, self.full, 600)))
        if element is not None and self.full:
            self.emit_description(db.description(cls, "class", None))
        grouped: dict[str, list[str]] = {}
        for member_kind, name, _ in db.members(cls):
            grouped.setdefault(member_kind, []).append(name)
        labels = (("property", "properties"), ("method", "methods"), ("signal", "signals"), ("enum", "enums"), ("constant", "constants"), ("annotation", "annotations"), ("theme_item", "theme items"))
        for member_kind, label in labels:
            names = grouped.get(member_kind, [])
            if not names:
                continue
            if member_kind == "constant" and len(names) > 40 and not self.full:
                self.emit(f"  {label} ({len(names)}): {', '.join(names[:40])}, ... (--full for all)")
                continue
            self.emit(f"  {label} ({len(names)}): {', '.join(names)}")
        self.emit(f"  docs: {docs_url(db.version, cls)}")
        self.emit(f"  next: uv run tools/dev.py lookup {cls}.<member>   (inherited members resolve too)")

    def render_member(self, queried_cls: str, owner: str, kind: str, name: str, node: ET.Element | None) -> None:
        db = self.db
        inherited = f"  (inherited from {owner})" if owner != queried_cls else ""
        prefix = "" if owner.startswith("@") else f"{owner}."
        enums_to_show: list[str] = []
        if kind == "method" and node is not None:
            params = sorted(node.findall("param"), key=lambda p: int(p.get("index", "0")))
            rendered: list[str] = []
            for param in params:
                ptype = _type_text(param)
                if param.get("enum"):
                    enums_to_show.append(param.get("enum", ""))
                text = f"{param.get('name')}: {ptype}"
                if param.get("default") is not None:
                    text += f" = {param.get('default')}"
                rendered.append(text)
            qualifiers = node.get("qualifiers", "")
            if "vararg" in qualifiers:
                rendered.append("...")
            ret = node.find("return")
            if ret is not None and ret.get("enum"):
                enums_to_show.append(ret.get("enum", ""))
            head = "static func" if "static" in qualifiers else "func"
            quals = [q for q in qualifiers.split() if q not in ("static", "vararg")]
            extra = f"  [{' '.join(quals)}]" if quals else ""
            self.emit(f"{head} {prefix}{name}({', '.join(rendered)}) -> {_type_text(ret)}{extra}{inherited}")
        elif kind == "property" and node is not None:
            ptype = _type_text(node)
            default = node.get("default")
            default_text = f" = {default}" if default is not None else ""
            self.emit(f"var {prefix}{name}: {ptype}{default_text}{self.enum_default(node.get('enum'), default)}{inherited}")
            accessors = [f"{label} {node.get(label)}()" for label in ("setter", "getter") if node.get(label)]
            if accessors:
                self.emit("  " + ", ".join(accessors))
            if node.get("enum"):
                enums_to_show.append(node.get("enum", ""))
        elif kind == "signal" and node is not None:
            params = sorted(node.findall("param"), key=lambda p: int(p.get("index", "0")))
            rendered = ", ".join(f"{p.get('name')}: {_type_text(p)}" for p in params)
            self.emit(f"signal {prefix}{name}({rendered}){inherited}")
        elif kind == "constant" and node is not None:
            enum = node.get("enum")
            enum_text = ""
            if enum:
                qualified = enum if owner.startswith("@") else f"{owner}.{enum}"
                enum_text = f"  (enum {qualified})"
            self.emit(f"const {prefix}{name} = {node.get('value')}{enum_text}{inherited}")
        elif kind == "enum":
            qualified = name if owner.startswith("@") else f"{owner}.{name}"
            self.emit(f"enum {qualified}{inherited}")
            values = db.enum_values(qualified)
            limit = len(values) if self.full else 40
            for value_name, value in values[:limit]:
                desc = db.description(owner, "constant", value_name).split("\n")[0]
                if len(desc) > 110:
                    desc = desc[:107].rsplit(" ", 1)[0] + "..."
                self.emit(f"  {value_name} = {value}" + (f"  - {desc}" if desc else ""))
            if len(values) > limit:
                self.emit(f"  ... {len(values) - limit} more (--full for all)")
            self.emit(f"  docs: {docs_url(db.version, owner)}")
            return
        elif kind == "annotation" and node is not None:
            params = sorted(node.findall("param"), key=lambda p: int(p.get("index", "0")))
            rendered = ", ".join(f"{p.get('name')}: {_type_text(p)}" + (f" = {p.get('default')}" if p.get("default") is not None else "") for p in params)
            if "vararg" in node.get("qualifiers", ""):
                rendered += (", " if rendered else "") + "..."
            self.emit(f"annotation {name}({rendered})")
        elif kind == "theme_item" and node is not None:
            default = node.get("default")
            self.emit(f"theme item {owner}.{name}: {node.get('type')} ({node.get('data_type')})" + (f" = {default}" if default else "") + inherited)
        self.emit_description(db.description(owner, kind, name))
        for enum in dict.fromkeys(enums_to_show):
            self.emit_enum(enum)
        self.emit(f"  docs: {docs_url(db.version, owner, kind, name)}")


def _rename_hint(db: ApiDB, key: str) -> str | None:
    entry = GODOT3_RENAMES.get(key)
    if not entry:
        return None
    target, note = entry
    if target and not _target_exists(db, target):
        return None
    return f"{key} -> {target} ({note})" if target else f"{key}: {note}"


def _target_exists(db: ApiDB, target: str) -> bool:
    if "." not in target:
        return db.canonical_class(target) is not None
    cls, member = target.split(".", 1)
    return db.canonical_class(cls) is not None and db.find_member(cls, member) is not None


def _global_lookup(db: ApiDB, name: str) -> tuple[str, str, str, ET.Element | None] | None:
    """Search @GlobalScope then @GDScript (functions, constants, singletons, annotations)."""
    for scope in ("@GlobalScope", "@GDScript"):
        if scope in db.xml_index:
            found = db.find_member(scope, name)
            if found:
                return found
    return None


def _setting_lookup(db: ApiDB, name: str) -> list[tuple[str, str, str, ET.Element | None]]:
    """Exact project setting, else every setting whose path ends with /<name>."""
    element = db.xml("ProjectSettings")
    if element is None:
        return []
    matches: list[tuple[str, str, str, ET.Element | None]] = []
    for node in element.iterfind("members/member"):
        member = node.get("name", "")
        if member == name:
            return [("ProjectSettings", "property", member, node)]
        if member.endswith("/" + name.strip("/")):
            matches.append(("ProjectSettings", "property", member, node))
    return matches


def lookup(root: Path, query: str, full: bool = False) -> tuple[int, list[str]]:
    db = ApiDB(root)
    view = Lookup(db, full)
    text = query.strip()
    version = db.version
    if not text:
        return 1, ["lookup: give Class, Class.member, a global function or a project setting path"]

    # Project settings: "ProjectSettings.a/b/c", "a/b/c" or "ProjectSettings.<suffix>"
    setting_query: str | None = None
    if text.startswith("ProjectSettings.") and "/" in text:
        setting_query = text.split(".", 1)[1]
    elif "/" in text and "." not in text.split("/")[0]:
        setting_query = text
    if setting_query:
        matches = _setting_lookup(db, setting_query)
        if len(matches) == 1:
            owner, kind, name, node = matches[0]
            view.render_member("ProjectSettings", owner, kind, name, node)
            return 0, view.lines
        if matches:
            return 0, [f"{len(matches)} project settings match '{setting_query}':"] + [f"  {m[2]}" for m in matches[:30]]
        return 1, [f"Project setting '{setting_query}' does not exist in Godot {version}."]

    cls_part, _, member_part = text.partition(".")
    if text.startswith("@") and cls_part not in db.xml_index:
        # "@export" style annotation lookups
        found = _global_lookup(db, text)
        if found:
            view.render_member(found[0], *found)
            return 0, view.lines
    cls = db.canonical_class(cls_part)

    if not member_part:
        if cls:
            view.render_class(cls)
            return 0, view.lines
        found = _global_lookup(db, text)
        if found:
            view.render_member(found[0], *found)
            return 0, view.lines
        matches = _setting_lookup(db, text)  # bare last segment of a project setting
        if len(matches) == 1:
            view.render_member("ProjectSettings", *matches[0])
            return 0, view.lines
        if matches:
            return 0, [f"{len(matches)} project settings end with '{text}':"] + [f"  {m[2]}" for m in matches[:30]]
        return 1, not_found(db, text, None)

    if cls is None:
        return 1, not_found(db, text, None)
    if cls == "ProjectSettings":
        matches = _setting_lookup(db, member_part)
        if len(matches) == 1:
            view.render_member("ProjectSettings", *matches[0])
            return 0, view.lines
        if len(matches) > 1:
            return 0, [f"{len(matches)} project settings match '{member_part}':"] + [f"  {m[2]}" for m in matches[:30]]
    found = db.find_member(cls, member_part)
    if found:
        view.render_member(cls, *found)
        return 0, view.lines
    return 1, not_found(db, text, cls)


def not_found(db: ApiDB, query: str, cls: str | None) -> list[str]:
    lines = [f"{query} does not exist in Godot {db.version}."]
    hints: list[str] = []
    suggestions: list[str] = []
    cls_part, _, member = query.partition(".")
    if cls is None:
        hint = _rename_hint(db, cls_part) or _rename_hint(db, query)
        if hint:
            hints.append(hint)
            suggestions.append(GODOT3_RENAMES[cls_part if cls_part in GODOT3_RENAMES else query][0])
        pool = db.class_names()
        suggestions += difflib.get_close_matches(cls_part, pool, n=6, cutoff=0.6)
        lowered = cls_part.lower()
        suggestions += [n for n in pool if lowered and lowered in n.lower()][:6]
        if not member:
            globals_pool: list[str] = []
            for scope in ("@GlobalScope", "@GDScript"):
                globals_pool += [n for _, n, _ in db.members(scope)]
            suggestions += difflib.get_close_matches(cls_part, globals_pool, n=4, cutoff=0.7)
    else:
        for owner in db.chain(cls):
            hint = _rename_hint(db, f"{owner}.{member}")
            if hint:
                hints.append(hint)
                break
        pool = db.all_member_names(cls)
        suggestions += difflib.get_close_matches(member, pool, n=6, cutoff=0.55)
        suggestions += [n for n in pool if member.lower() in n.lower()][:6]
        suggestions = [f"{cls}.{s}" if "." not in s else s for s in suggestions]
    for hint in hints:
        lines.append(f"  Godot 3 -> 4: {hint}")
    unique = [s for s in dict.fromkeys(suggestions) if s]
    if unique:
        lines.append("  close matches: " + ", ".join(unique[:10]))
    elif not hints:
        lines.append("  no close matches")
    return lines


def cmd_lookup(root: Path, query: str, full: bool) -> int:
    if not api_present(root):
        say("lookup: .godot-api is missing - generating it first (one time, about a minute)...")
        if not generate_api(root):
            return 1
    code, lines = lookup(root, query, full)
    for line in lines:
        say(line)
    return code


# ----------------------------------------------------------------------------------------------
# doctor
# ----------------------------------------------------------------------------------------------


def find_gh() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    if os.name == "nt" and GH_WINDOWS_DEFAULT.is_file():
        return str(GH_WINDOWS_DEFAULT)
    return None


def broken_uv_python_links(uv: str, root: Path) -> list[str]:
    """Windows only: uv's minor-version junctions (cpython-3.12-...) whose python.exe cannot be reached.

    Inside the MSIX-packaged Claude desktop app, writes to AppData are redirected to a private
    per-package folder, but the junction targets point at the real AppData path, so `uv run`
    fails with "Missing expected target directory for Python minor version link".
    """
    if os.name != "nt":
        return []
    result = run_process([uv, "python", "dir"], cwd=root, timeout=TOOL_TIMEOUT)
    folder = Path(result.output.strip().splitlines()[-1]) if result.code == 0 and result.output.strip() else None
    if folder is None or not folder.is_dir():
        return []
    broken: list[str] = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        is_junction = getattr(os.path, "isjunction", lambda _p: False)(entry) or entry.is_symlink()
        if is_junction and not (entry / "python.exe").exists():
            broken.append(entry.name)
    return broken


def in_packaged_claude_desktop() -> bool:
    """True inside the Windows Claude desktop app, an MSIX package that virtualizes writes to AppData."""
    if os.name != "nt":
        return False
    execpath = os.environ.get("CLAUDE_CODE_EXECPATH", "").replace("/", "\\").lower()
    return "\\packages\\claude_" in execpath or os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "claude-desktop"


def uv_env_problems() -> list[str]:
    """Inside the packaged desktop app, uv's Python AND cache must live outside AppData.

    Otherwise uv's Python links break (see broken_uv_python_links), and uv cannot rebuild a script
    environment that a normal terminal created in the real AppData ("failed to remove directory ...
    os error 4395"), which breaks the hooks. CONTRIBUTING.md step 6 sets both variables.
    """
    if not in_packaged_claude_desktop():
        return []
    appdata = [os.environ.get(name, "").replace("\\", "/").lower().rstrip("/") for name in ("APPDATA", "LOCALAPPDATA")]
    problems: list[str] = []
    for var in ("UV_PYTHON_INSTALL_DIR", "UV_CACHE_DIR"):
        value = os.environ.get(var, "").replace("\\", "/").lower()
        if not value:
            problems.append(f"{var} is not set")
        elif any(base and value.startswith(base + "/") for base in appdata):
            problems.append(f"{var} points inside AppData")
    return problems


def _plugin_version(root: Path, plugin: str) -> str | None:
    try:
        text = (root / "addons" / plugin / "plugin.cfg").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r'^version="([^"]+)"', text, re.M)
    return match.group(1) if match else "?"


def doctor_checks(root: Path) -> list[tuple[str, str, str]]:
    """[(status, name, detail)] with status OK / WARN / FAIL."""
    checks: list[tuple[str, str, str]] = []
    pinned = read_pinned_version(root)

    try:
        godot = find_godot()
        found = godot_version()
        where = f"{godot.path} ({godot.source})" + (f"; {godot.note}" if godot.note else "")
        if not pinned:
            checks.append(("WARN", "godot", f"{found} at {where}; .godot-version is missing"))
        elif version_matches(found, pinned):
            checks.append(("OK", "godot", f"{found} at {where}"))
        else:
            checks.append(("FAIL", "godot", f"{found} at {where}, but .godot-version pins {pinned} -> install {pinned} and point GODOT at it"))
    except DevError as exc:
        checks.append(("FAIL", "godot", str(exc)))

    uv = shutil.which("uv")
    if uv:
        result = run_process([uv, "--version"], cwd=root, timeout=TOOL_TIMEOUT)
        checks.append(("OK", "uv", result.output.strip().splitlines()[0] if result.output.strip() else uv))
        broken = broken_uv_python_links(uv, root)
        if broken:
            checks.append((
                "WARN",
                "uv-python",
                f"uv's Python links are broken ({', '.join(broken[:2])}); typical inside the Claude desktop app, which "
                "virtualizes AppData -> set env UV_PYTHON_INSTALL_DIR to a folder outside AppData (e.g. C:/Users/<you>/.uv-python) "
                "in .claude/settings.local.json (see .claude/settings.local.example.json), then restart Claude",
            ))
        env_problems = uv_env_problems()
        if env_problems:
            checks.append((
                "WARN",
                "uv-env",
                "; ".join(env_problems) + " -> the Claude desktop app virtualizes AppData, so uv must keep its Python and "
                "cache outside it: set UV_PYTHON_INSTALL_DIR and UV_CACHE_DIR in .claude/settings.local.json "
                "(CONTRIBUTING.md step 6), then restart Claude",
            ))
    else:
        checks.append(("FAIL", "uv", "uv not on PATH -> winget install --id=astral-sh.uv -e (then reopen the terminal / Claude)"))

    git = shutil.which("git")
    if git:
        result = run_process([git, "--version"], cwd=root, timeout=TOOL_TIMEOUT)
        checks.append(("OK", "git", result.output.strip()))
        lfs = run_process([git, "lfs", "version"], cwd=root, timeout=TOOL_TIMEOUT)
        if lfs.code == 0:
            hooked = run_process([git, "config", "--get", "filter.lfs.process"], cwd=root, timeout=TOOL_TIMEOUT)
            if hooked.code == 0 and hooked.output.strip():
                checks.append(("OK", "git-lfs", lfs.output.strip().split(" (")[0] + "; filters installed"))
            else:
                checks.append(("WARN", "git-lfs", lfs.output.strip().split(" (")[0] + " but filters not installed -> git lfs install"))
        else:
            checks.append(("FAIL", "git-lfs", "git lfs missing -> install Git for Windows with LFS (or git-lfs.com), then: git lfs install"))
    else:
        checks.append(("FAIL", "git", "git not on PATH -> install Git for Windows (it also provides Git Bash)"))
        checks.append(("FAIL", "git-lfs", "needs git"))

    gh = find_gh()
    if not gh:
        checks.append(("WARN", "gh", "GitHub CLI not found -> winget install --id GitHub.cli, then: gh auth login"))
    else:
        status = run_process([gh, "auth", "status"], cwd=root, timeout=TOOL_TIMEOUT)
        if status.code == 0:
            account = re.search(r"account (\S+)", status.output)
            checks.append(("OK", "gh", "logged in" + (f" as {account.group(1)}" if account else "")))
        else:
            checks.append(("WARN", "gh", f"installed ({gh}) but not logged in -> gh auth login"))

    local = root / ".claude" / "settings.local.json"
    if not local.is_file():
        checks.append(("WARN", "settings", ".claude/settings.local.json missing -> copy .claude/settings.local.example.json to .claude/settings.local.json and set env.GODOT"))
    else:
        try:
            data = json.loads(local.read_text(encoding="utf-8"))
            godot_env = (data.get("env") or {}).get("GODOT")
            if godot_env:
                checks.append(("OK", "settings", f".claude/settings.local.json sets GODOT={godot_env}"))
            else:
                checks.append(("WARN", "settings", ".claude/settings.local.json has no env.GODOT (auto-detection is used)"))
        except ValueError as exc:
            checks.append(("FAIL", "settings", f".claude/settings.local.json is not valid JSON: {exc}"))

    gut = _plugin_version(root, "gut")
    godot_ai = _plugin_version(root, "godot_ai")
    enabled = read_project_setting(root, "editor_plugins", "enabled") or ""
    addon_problems: list[str] = []
    if gut is None:
        addon_problems.append("addons/gut missing")
    elif pinned and not gut.startswith("9." + pinned.split(".")[1] + "."):
        addon_problems.append(f"GUT {gut} does not match Godot {pinned} (GUT 9.x minor tracks Godot 4.x minor)")
    if godot_ai is None:
        addon_problems.append("addons/godot_ai missing")
    for plugin in ("gut", "godot_ai"):
        if f"res://addons/{plugin}/plugin.cfg" not in enabled:
            addon_problems.append(f"{plugin} not enabled in project.godot")
    detail = f"GUT {gut or '-'}, godot-ai {godot_ai or '-'}"
    if addon_problems:
        status = "FAIL" if (gut is None or godot_ai is None) else "WARN"
        checks.append((status, "addons", detail + "; " + "; ".join(addon_problems)))
    else:
        checks.append(("OK", "addons", detail + "; both enabled"))

    if cache_missing(root):
        checks.append(("WARN", "cache", ".godot import cache missing -> uv run tools/dev.py import"))
    else:
        checks.append(("OK", "cache", ".godot import cache present"))

    if not api_present(root):
        checks.append(("WARN", "api", ".godot-api missing -> uv run tools/dev.py api"))
    else:
        have = api_version(root) or "?"
        if pinned and not version_matches(have, pinned):
            checks.append(("WARN", "api", f".godot-api is for {have}, project pins {pinned} -> uv run tools/dev.py api"))
        else:
            docs = " + full docs (src/)" if (api_dir(root) / "src").is_dir() else " (signatures + JSON descriptions; `api --with-docs` adds full docs)"
            checks.append(("OK", "api", f".godot-api for {have}{docs}"))
    return checks


def cmd_doctor(root: Path) -> int:
    say(f"doctor: {root}")
    checks = doctor_checks(root)
    for status, name, detail in checks:
        say(f"{status:<4} {name:<9} {detail}")
    fails = sum(1 for c in checks if c[0] == "FAIL")
    warns = sum(1 for c in checks if c[0] == "WARN")
    say(f"doctor: {fails} FAIL, {warns} WARN")
    return 1 if fails else 0


# ----------------------------------------------------------------------------------------------
# all
# ----------------------------------------------------------------------------------------------


def cmd_all(root: Path, verbose: bool) -> int:
    steps: list[tuple[str, Callable[[], int]]] = [
        ("check", lambda: cmd_check(root, [], verbose)),
        ("test", lambda: cmd_test(root, [], verbose)),
        ("smoke", lambda: cmd_smoke(root, None, None, verbose)),
    ]
    for name, step in steps:
        try:
            code = step()
        except DevError as exc:
            say(f"{name}: ERROR - {exc}")
            code = 1
        if code != 0:
            say(f"all: FAILED at {name} (exit code {code})")
            return code
    say("all: OK (check, test, smoke)")
    return 0


# ----------------------------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------------------------

DESCRIPTION = """\
2d-game-split-platform dev CLI. Run from the project root: uv run tools/dev.py <command> [args]

commands:
  doctor                         check the machine setup (OK/WARN/FAIL per line; exit 1 on any FAIL)
  import                         godot --headless --import (one summary line; exit 1 on crash/timeout,
                                 or refused while a Godot editor has this project open)
  check [FILE_OR_DIR ...]        compile-check .gd files (default: all outside addons/), prints
                                 res://path.gd:LINE: message lines; exit 1 on any error
  test [GUT args]                run GUT tests headless (e.g. -gselect=player, -gunit_test_name=jump);
                                 exit = GUT's code, 1 if a test script did not compile or nothing ran
  smoke [SCENE] [FRAMES]         run SCENE (default: main scene) headless for FRAMES (300) frames;
                                 exit 1 if any error was logged
  shot [SCENE] [FRAMES] [--out PATH]
                                 WINDOWED screenshot after FRAMES (60) frames; last line = PNG path
  api [--with-docs]              regenerate .godot-api/ (engine API dump for lookup)
  lookup QUERY [--full]          Class | Class.member | global function | @annotation | setting path;
                                 exit 1 if it does not exist in the pinned Godot version
  all                            check, then test, then smoke (stops at the first failure; CI gate)

Paths may be res://..., relative, or absolute Windows paths. Add -v to see raw engine output (e.g. `check -v`).
Auto-import: check/test/smoke/shot and the hooks run `import` first when .godot is missing or a class_name
was added/renamed, except while a Godot editor has this project open (then they say so and skip it).
Godot is found via $GODOT, godot_console on PATH, the winget link, then godot/godot4 on PATH.
"""


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="store_true", help="print the raw engine output")
    parser = argparse.ArgumentParser(
        prog="uv run tools/dev.py",
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", metavar="command")
    sub.add_parser("doctor", parents=[common], help="check the machine setup")
    sub.add_parser("import", parents=[common], help="import the project headless")
    p_check = sub.add_parser("check", parents=[common], help="compile-check .gd files")
    p_check.add_argument("files", nargs="*", help="res://, relative or absolute .gd files or folders")
    sub.add_parser("test", parents=[common], help="run GUT (extra args are passed to GUT)")
    p_smoke = sub.add_parser("smoke", parents=[common], help="headless error gate for a scene")
    p_smoke.add_argument("scene", nargs="?", help="scene path (default: application/run/main_scene)")
    p_smoke.add_argument("frames", nargs="?", type=int, help=f"frames to run (default {DEFAULT_SMOKE_FRAMES})")
    p_shot = sub.add_parser("shot", parents=[common], help="windowed screenshot of a scene")
    p_shot.add_argument("scene", nargs="?", help="scene path (default: application/run/main_scene)")
    p_shot.add_argument("frames", nargs="?", type=int, help=f"frames to wait (default {DEFAULT_SHOT_FRAMES})")
    p_shot.add_argument("--out", help="PNG path (default .agent-out/shots/<scene>-<timestamp>.png)")
    p_api = sub.add_parser("api", parents=[common], help="regenerate .godot-api")
    p_api.add_argument("--with-docs", action="store_true", help="also sparse-clone the engine docs (descriptions) into .godot-api/src")
    p_lookup = sub.add_parser("lookup", parents=[common], help="look up an engine API")
    p_lookup.add_argument("query", help="Class, Class.member, global name or project setting")
    p_lookup.add_argument("--full", action="store_true", help="do not truncate descriptions")
    sub.add_parser("all", parents=[common], help="check + test + smoke")
    return parser


def main(argv: list[str] | None = None) -> int:
    setup_stdio()
    args_in = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    # `-v` is a per-command flag; also accept it before the command (`dev.py -v check`).
    leading_verbose = False
    while args_in and args_in[0] in ("-v", "--verbose"):
        leading_verbose = True
        args_in.pop(0)
    if leading_verbose and args_in:
        args_in.insert(1, "-v")
    if args_in and args_in[0] == "test":
        verbose = any(a in ("-v", "--verbose") for a in args_in[1:])
        gut_args = [a for a in args_in[1:] if a not in ("-v", "--verbose")]
        command = "test"
        args = argparse.Namespace(command="test", verbose=verbose)
    else:
        args = parser.parse_args(args_in)
        command = args.command
        gut_args = []
    if not command:
        parser.print_help()
        return 2
    try:
        root = find_root()
        if command == "doctor":
            return cmd_doctor(root)
        if command == "import":
            return cmd_import(root, args.verbose)
        if command == "check":
            return cmd_check(root, args.files, args.verbose)
        if command == "test":
            return cmd_test(root, gut_args, args.verbose)
        if command == "smoke":
            return cmd_smoke(root, args.scene, args.frames, args.verbose)
        if command == "shot":
            return cmd_shot(root, args.scene, args.frames, args.out, args.verbose)
        if command == "api":
            return cmd_api(root, args.with_docs)
        if command == "lookup":
            return cmd_lookup(root, args.query, args.full)
        if command == "all":
            return cmd_all(root, args.verbose)
    except DevError as exc:
        say(f"{command}: ERROR - {exc}")
        return 1
    except KeyboardInterrupt:
        say(f"{command}: interrupted")
        return 130
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
