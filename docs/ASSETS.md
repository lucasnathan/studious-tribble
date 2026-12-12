# Asset register

Every art, audio, font or model file in the repo gets a row here, added in the same commit as the file.
This is also what a store's AI disclosure and the credits screen will be filled from, so keep it honest.

| Path | Source file location | License | AI-generated? (tool) | Notes |
|---|---|---|---|---|
| `icon.svg` | this file (hand-written SVG) | Ours | Yes (Claude, written as SVG code) | Placeholder app icon |

The player and level visuals are coloured `Polygon2D` shapes defined inside the scenes, not asset files.
**Placeholders: must not ship.**

## Columns

- **Path:** the file, or a folder plus glob when the files come from one source (`assets/audio/sfx/*.wav`).
- **Source file location:** where the editable master lives (`.aseprite`, `.psd`, project file):
  "outside repo: <path>", "in repo: <path>", or "none". Commit the exported file (`.png`, `.ogg`).
- **License:** "Ours" for self-made, otherwise the exact license and a link (CC0, CC-BY 4.0 with the
  required attribution text, a store licence). No license means it can't be used.
- **AI-generated?:** "No", or "Yes (<tool>)" for anything an AI tool made or substantially made,
  including assets Claude drew with code. Say so even for placeholders.
