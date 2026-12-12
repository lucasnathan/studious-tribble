# Balance log

Every change to a gameplay number in `data/*.tres`, oldest first. Read the recent lines before
tuning, so you don't undo a deliberate change. `/tune` appends lines here; you can also add them by hand.

## Format

One line per resource per change, appended at the bottom:

```text
- YYYY-MM-DD | data/<file>.tres | field old -> new, field old -> new | goal: "<the requester's words>" | playtest: pending
```

- Put the old and new value for every field that changed. A field missing from the `.tres` file
  uses the script's default, so take "old" from the script in that case.
- `playtest: pending` until someone has played it. Then replace `pending` with the verdict, for
  example `playtest: ok (2026-12-20)` or `playtest: too floaty, see next line`.

## Log

- 2026-12-12 | data/player_movement.tres | initial defaults from data/player_movement.gd (max_speed 110, jump_height 40, time_to_apex 0.38, time_to_land 0.28, coyote_time 0.1, jump_buffer_time 0.12) | goal: "project setup" | playtest: pending
