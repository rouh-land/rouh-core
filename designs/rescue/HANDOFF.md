# Handoff

The page is made by `guard/rescue/page.py`: pure functions from plain values to one whole HTML page, with its own style and script inside. `build.py` makes the prototype from those same functions, so the two cannot differ. `guard/rescue/service.py` fills the values in.

## Tokens (CSS custom properties, `page.CSS`)

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | #0a0c10 | #f5f6f8 | page |
| `--panel` | #12161c | #ffffff | fields, notes, the report |
| `--line` / `--edge` | #2b3440 / #6b7888 | #d3d9e1 / #77828f | rules / edges of buttons and fields |
| `--text` / `--dim` | #e7ecf3 / #a3afbf | #12161c / #4b5563 | words |
| `--accent` / `--accent-ink` | #5ec2ff / #04121c | #0b6fae / #ffffff | the one filled button, links |
| `--good` / `--bad` | #57d9a3 / #ff8b80 | #13795b / #b42318 | the tick and the cross, always with their shape |
| `--focus` | #ffd76a | #9a6a00 | the ring round what has focus |

Type: the system's own, 28/24 px headline, 16 px body, 14 px times. Spacing: 8, 12, 16, 24, 32. Buttons 48 px high, 44 in the list. Width 600 at most.

## Rules

- One filled button a view, chosen by the state (`Rescue.about`, `main`).
- Nothing is loaded: no font, picture, script or style from anywhere. It works with scripts off.
- The message on Rouh's own dead screen (`dead-screen.html`) is in `rouh/templates/rouh/index.html`, inline, and asks for no file.
- Every action is a form with a token only this browser's page has; every one says what happens to the data before it is pressed.
