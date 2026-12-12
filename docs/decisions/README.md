# Decisions (ADRs)

One file per decision the project must respect: an engine or tool choice, a convention, a technique
picked over another, a dependency, a project-wide setting. Claude reads these before proposing
changes, so a decision that lives only in chat doesn't exist.

## Files

- Name: `YYYY-MM-DD-short-slug.md` (date the decision was made, kebab-case slug).
- `ls docs/decisions` is the index; no separate index file.

## Rules

- **Never rewrite an accepted ADR.** To change a decision, write a new ADR that says what it
  supersedes. The only edit allowed on the old one is its `## Status` section, which becomes
  `Superseded by [YYYY-MM-DD-foo](YYYY-MM-DD-foo.md)`.
- Status is `Proposed` until the human agrees, then `Accepted`.
- Keep it short: readable in two minutes.
- If a decision leaves something open on purpose, say so under Consequences and add it to
  "Perguntas em aberto" in `docs/design/gdd.md`.

## Template

```markdown
# <Decision as a short statement>

Date: YYYY-MM-DD · Supersedes: [..](..) (omit if none)

## Context
What forces are at play: the problem, constraints, facts (with sources), options considered.

## Decision
"We will ..." in full sentences. Concrete: names, versions, paths, commands.

## Status
One of: Proposed · Accepted · Superseded by [..](..) · Deprecated (say why).

## Consequences
What becomes easier, what becomes harder, what we must now do or watch. Include the downsides.
```
