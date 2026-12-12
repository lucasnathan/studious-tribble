---
name: new-feature
description: Turn a game feature idea into a written spec with acceptance checks by interviewing the human. It writes docs/specs/YYYY-MM-DD-<slug>.md and stops. No code. Implementation happens later in a fresh session.
argument-hint: <feature idea>
disable-model-invocation: true
---

# New feature spec

Idea: $ARGUMENTS

Your job in this session is the spec only. Don't write or edit game code, scenes or data.

## 1. Get context (quietly, before asking anything)

- `docs/design/gdd.md`: the systems this idea touches, and what is already decided.
- `docs/specs/`: an existing spec for the same thing (if there is one, offer to update it instead).
- `docs/decisions/`: ADRs that constrain it.
- `project.godot` `[input]`: the input action names that already exist.
- The code and `.tres` data of the systems involved, enough to ask sharp questions.

## 2. Interview with AskUserQuestion

Ask a few questions per call. Offer concrete options built from the idea and the code, not generic
ones. Cover, in this order, and skip anything the idea already answers:
1. **Goal:** what the player gets out of it, and why now.
2. **Feel:** reference games or moments, adjectives ("snappy", "floaty"), rough numbers to start from.
3. **Controls:** which input actions (existing or new), keyboard/mouse and gamepad.
4. **Edge cases:** interactions with existing systems, failure states, what happens at the limits.
5. **Out of scope:** what this version deliberately does NOT do.
6. **Done when:** how we'll know it works, in the game and in tests.

Follow up on vague answers ("feels good" -> "which of these three?"). Stop when you could hand the spec
to someone who wasn't in the room.

## 3. Write `docs/specs/YYYY-MM-DD-<slug>.md`

Use today's date and a short kebab-case slug. Outline:

```markdown
# <Feature name>

Status: draft · Date: YYYY-MM-DD

## Goal
## Feel
## Controls
## Behaviour          (numbered rules, each testable)
## Edge cases
## Out of scope
## Data               (the .tres fields with starting values; no magic numbers in code)
## Touches            (scenes/scripts/data it changes)
## Acceptance checks
- [ ] GUT `test/unit/test_<area>.gd`: <invariants and rules the tests assert>
- [ ] `uv run tools/dev.py smoke <scene>` passes with 0 errors
- [ ] `uv run tools/dev.py shot <scene> <frames>` shows <what should be visible>
- [ ] Human playtest: <what to try, and what "feels right" means here>
```

Every Behaviour rule should map to at least one acceptance check. Write "TBD" for open
points rather than inventing answers.

## 4. Stop

Show the spec's path and a 3-line summary, then end with:

> Next: commit the spec, then start a fresh session (`/clear`) and say:
> "Implement docs/specs/<file>.md".

Don't start implementing on your own. If the human asks for it now, remind them once why we wait: a
fresh session that reads only the spec checks that the spec stands on its own, and it starts with a
clean context. If they still want it now, that's their call.
