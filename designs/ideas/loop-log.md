# Loop log: Ideas

One direction, A ("rows"), built by `build.py` from the page that ships, and shot at 1440 and 390 px, dark and light, plus the states clicked into: one idea's sheet, after Not for me (with Undo), and a Find with no match.
Each round was a new critic, given `critic-prompt.md` word for word, the brief, journeys, states, the guide's paths and the screenshots, and the prototype to press.

## Round 1: 3 blockers (fix)

1. On a phone the Undo bar after Not for me took the width of its text, widened the page and pushed Undo off the screen.
2. "How to connect" opened the idea's own tip, not the tip that connects what it needs; four ideas had no tip at all.
3. The dimmest grey was under 4.5:1 on the panel (the sheet's note, Find's placeholder, the "..." buttons).

Changed: the Undo bar stays inside the page and cuts the idea's words short; each need carries its own tip (`NEED_LESSONS` in `rouh/ideas.py`, checked against the Guide), and every idea has a tip; dim text uses `--dim`.
Quality also done: the Connect Google idea no longer says it needs Google; a Copy the words button when Rouh is not connected; focus goes to Undo after a hide and back to the list after; the phone sheet's quiet buttons fit one row ("Learn how", named in full for screen readers).

## Round 2: 0 blockers (ship after quality fixes)

Quality done: the sheet takes focus itself, so no ring is drawn on Start when opened with a mouse; a not-ready idea says "You can still start it: Rouh will say in the chat what it needs first."; Copy the words is a normal button; the groups are one row that scrolls on a phone, with the next group cut at the edge; the browser's own clear button in Find is hidden; an unknown status offers no "How to connect".
Left as they are: semantic green and amber are close in lightness (they always come with a shape and a word); a few glyphs are shared by two ideas; the hidden list grows in the foot rather than in a dialog.

Two rounds; the loop stopped with no blocker.
