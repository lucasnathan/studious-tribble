---
name: handoff
description: End-of-session handoff for the next session (or a future you). It writes or updates docs/handoff/<branch>.md (done, in progress, next, open questions, how to verify, gotchas), updates the touched sections of docs/design/gdd.md, and proposes an ADR for any decision made. It does not commit.
argument-hint: "[optional note about this session]"
disable-model-invocation: true
shell: bash
allowed-tools: Bash(git branch --show-current) PowerShell(git branch --show-current) Bash(git status --short) PowerShell(git status --short) Bash(git log --oneline origin/main..HEAD) PowerShell(git log --oneline origin/main..HEAD) Bash(git diff --stat origin/main...HEAD) PowerShell(git diff --stat origin/main...HEAD) Bash(true) PowerShell(true)
---

# Handoff

Session note from the human (may be empty; if so, work it out from the conversation): $ARGUMENTS

## Facts, collected when this skill loaded

Branch:
!`git branch --show-current`

Uncommitted changes:
!`git status --short`

Commits on this branch not on origin/main:
!`git log --oneline origin/main..HEAD || true`

Files changed vs origin/main:
!`git diff --stat origin/main...HEAD || true`

(An "unknown revision" error above means `origin/main` isn't fetched yet: say so in Gotchas.) Use
these facts and don't guess others. Run more git commands if you need detail.

## 1. `docs/handoff/<branch>.md`

The file name is the branch name with `/` replaced by `-` (`feat/ana-dash` ->
`docs/handoff/feat-ana-dash.md`). The SessionStart hook prints this file (truncated) to whoever opens
this branch next, so write it for them and put the most useful lines first. If the file exists,
rewrite it to describe the current state: it is a snapshot, not a diary. Keep it under ~40 lines.

```markdown
# Handoff: <branch>

Updated YYYY-MM-DD
**Next step:** <the single most useful thing to do next>

## Done
## In progress        (what is half-built, and in which files)
## Next               (ordered; first item = the next step above)
## Open questions
## How to verify      (exact commands, e.g. `uv run tools/dev.py all`, plus what to look at in-game)
## Gotchas            (traps found this session: editor quirks, flaky tests, scenes not to open)
```

Rules:
- Don't restate the commit list. Spend words on what git can't show: why, what was tried and
  rejected, what is still unproven.
- Be explicit about what was NOT verified or playtested. A handoff that claims something works when
  it never ran is worse than none.
- Uncommitted changes go under "In progress", with a note on whether they are safe to commit.

## 2. `docs/design/gdd.md`

If this session changed how a system behaves or feels, update only that system's `##` section to
match what is now true in the code and data. Don't rewrite other sections, and don't record plans as
facts. If nothing design-relevant changed, leave the file alone.

## 3. Decisions -> ADR

If the session made a decision others must respect (a technique chosen over another, a convention, a
dependency, an engine setting), write `docs/decisions/YYYY-MM-DD-<slug>.md` following
`docs/decisions/README.md`, with `Status: Proposed`. Never edit an accepted ADR. Supersede it with a
new one. If there's no real decision, write none.

## 4. Finish

List the files you wrote or changed and show the handoff's "Next step" line. Don't commit or push
unless the human asks. If they do, commit only these docs, with a message like
`docs: handoff for <branch>`.
