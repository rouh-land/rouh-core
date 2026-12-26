# Handoff

- One feature: `rouh/static/app/chief.js`. The row is `#cosBar` over `#composerBox`; the choices are `.cos-opts` at the end of the
  conversation; a draft that comes while he writes is `#cosLate`, in the row's place.
- The row's places never change: the circle, Clear or Bring back, Original draft or Back to my version (empty while there is
  neither), then at the right end Feedback and Love it. A place with nothing to do is empty.
- No answer needed: the circle, the words, Feedback, Correct. Nothing in the box.
- The buttons are the box's own round ones, `.tog`: 34 px at a desk and on a phone, a 44 px target round each on a phone. The box's
  rules for them in `app.css` name `#cosBar` beside `#composerBox`.
- Cleared is `.cos-off` on the row: the arc is grey, the number stays readable in `--dim`.
- Rows of choices are the old suggested replies' (`.rp-list`, `.rp-opt`, `.rp-mark`), one under the other, the draft in two lines at most and every other whole. The
  mark says what a press does (round: in its place, square: added), the brighter fill what is in the box now.
- The box keeps the most room it had until he types (`ROOM`). Checking a square one that makes it grow leaves the list where it
  was while there is room under it (`stay`).
- The dashed line round the box says these are Rouh's words, not sent; it goes with the first letter of his.
- Bigger box, which a long draft brings, stands half over the box's edge as before. The line of a Claude Code chat's fullness stays
  on the box's own edge under the row, and opens on a press there, not on a pointer passing to the row's buttons.
- With no draft none of this is in the page.

Tokens, the app's own (Rouh is dark only): `--accent` dashed line, focus, marks and Send; `--accent-soft` a row under the pointer;
`--panel-2`, `--line`, `--dim` the round buttons at rest; `--text` words. The circle keeps Mini Me's bands: red under 50, orange,
blue from 70, green from 90. Row 44 px high, 10 px between its places, 6 px to the box.
