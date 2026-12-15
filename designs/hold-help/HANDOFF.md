# Hold for help: handoff

Direction A, "one gesture", built into Rouh's own page.
One registry (`rouh/hold_help.json`), several ways in, each ending at one card.

## Where it lives

| Part | File |
|---|---|
| The registry: one entry per control, navigation row, rail group and page heading, written from the Guide | `rouh/hold_help.json` |
| The registry, what each person has held, learned, reminders, most held, the coverage check, the chat's search | `rouh/hold_help.py` |
| `POST /api/hold-help {act, key, day}` | `rouh/web/hold_help.py` |
| The page's layer: hold, ripple, card, resting hint, ? explain mode, Help popup, practice, reminder line, lost hint, About you card | `rouh/static/app/hold_help.js`, styles under "Hold for help" at the end of `rouh/static/app.css` |
| About you: Hold for help, and the owner's "What people hold most" | `#holdHelpCard` in `rouh/templates/rouh/index.html` |
| First run, the last step: "Hold me" | `rouh/templates/rouh/firstrun.html` (`hold_help` from `rouh/web/firstrun.py`) |
| Chat: "what is this button?" | the tool `what_is_this` in `rouh/tools.py` |
| Landing refuses a control with no entry | `help` in `rouh/buildchecks.py` (`python -m rouh.hold_help`) |

## Behaviour

- Hold 480 ms without moving 10 px. The ripple starts at 140 ms, so a quick press does not flicker. The release is not a press. The same thing held again closes the card.
- Never taken over: typing boxes, pictures, words and links inside what is read, rows that drag, the orb (its hold opens it full screen), terminals and live web screens. At a desk these are still explained by a resting pointer and by ? then a click.
- A control with no entry still says its own name and its tooltip, or "Rouh has no explanation of this one yet."
- Desk: a resting pointer gives one line after 1 s, unless the control has its own tooltip (the composer) or a first-use tip.
- ? outside a box starts explain mode; the next click, or Enter on the focused thing, is explained instead of pressed. Esc ends it. Its bar has All keys (the old ? list).
- Help in the navigation opens a popup (a sheet at the foot on a phone): the ways for this device, a "Hold me" button to practise on, and Open the Guide. Ctrl or Cmd-click still opens the Guide.
- Learned once things were held on 3 different days. Until then a closable line, "Tip: hold anything to see what it does.", after gaps of 0, 1, 2, 4 and 7 days, never on a day something was held. Going back and forth between the same two screens within a minute gives one hint a day. Never a dialog.
- Retired while it is on: the composer's own hold tip, the Fork and cost Got it lines, the quicker-way line, and the Guide's orb note. The (?) cards say Done and carry the tip line.

## Tokens

Rouh's own, both themes, nothing new: `--panel-2` (card), `--line` (borders), `--text`, `--dim`, `--accent` (ripple edge, practice done, links), `--accent-soft` (ripple fill), `--shadow`, `--radius`.
Layers: ring 1430, line 1425, hint 1435, card 1440, bar 1445, phone Help sheet 1446.
Touch targets 44 px; the bar's buttons 40 px.

## Data the page is given (`HOLD_HELP`, `#rouhHoldHelp`)

`{on, entries: {key: {name, say, line?, route?, title?, at?, heading?}}, learned, days, reminded, lost, practised, first, gaps, need, owner, most: [{key, name, holds, people}]}`.
`most` is filled only for the owner.
