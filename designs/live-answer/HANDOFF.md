# Handoff

Built in `rouh/static/app/steps.js` (the closed line, its groups, one call's view, the live strip's words), `rouh/static/app/transcript.js` (where words, calls and the strip meet), `rouh/static/app.css` (`.did`, `.call-view`, `.live-line`) and `rouh/call_detail.py`.

- **Tokens**: the app's own, no new colour: `--text`, `--dim`, `--accent` (the one dot, focus), `--bad` (a failed call's diamond), `--panel`, `--bg`, `--line-soft`, `--mono`, `--radius-s`. One new size, `--live-h`: 46 px at a desk, 62 px on a phone, the strip's height and the room the conversation keeps for it. The app is dark only; the prototype has a light theme too, for the day it is not.
- **Never changes height**: the strip, from Send to the end. `.transcript.live-room` keeps the same room while it is away.
- **Touch**: every line that opens is 44 px high on a finger, 28 px with a mouse.
- **Different from the prototype**: words a page already had are never moved for the closed line, which comes with the answer's first word; a call that only gets a Claude Code chat ready is on the strip and never in the line.

After the subtraction round: no ring on the tool's line, no names on an open group, no cut-off data in a call's line, no frame round a request, no "no price of its own", and an answered question keeps only its words and its answer.

After the trial: a call's line and its view are named by what it does in plain words, with the tool's own name last in the view; each line has an arrow; what was asked and what came back stand before time and cost; on a phone what came of a call goes under it, up to two lines.
