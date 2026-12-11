# Handoff: Live, redesigned (step 189-13)

Built into Rouh's code: `rouh/templates/rouh/index.html` (the `liveView` layer), `rouh/static/link/live.css`, `rouh/static/link/live.js`. The prototype `a-one-sheet/index.html` is the same markup, styles and script driven by made-up data through a stand-in `LINK_API`.

## Journeys and targets
See journeys.md. Every journey is met in the prototype and on the real page (loop-log.md has the rounds).

## Navigation
- Live's head: the title, what needs you under it, and **Invite** (the page's primary when nothing waits; an ordinary button when Needs you has something, whose first answer is then the primary). Hidden inside a live space, where Back to Live shows.
- The page, top to bottom: headline (counts are links to their sections), Needs you, Live spaces (Start on one line), Your connections beside Invites sent, Settings and less often (five folded rows).
- Sheets over the whole layer (the Invite sheet, the log): Close, Escape and the scrim shut them; Tab stays inside; focus returns to what opened them. On a phone the sheet is the whole screen and Rouh's floating orb and chat toggle step aside while it is up.

## Old -> new
- Invite a Rouh box in the right column -> the Invite sheet from the head.
- Needs you's open picker -> "It would get: ..." in one line, with Change.
- Connection row's Block, The log, Write a grant -> More.
- Less often grid -> Settings and less often, folded rows; Hand-offs opens by itself when one is new.
- Run-on headline -> short sentence with linked counts and the Rouh's name and address under it.

## Data the backend supplies
Unchanged: `GET /api/link` (born, me, settings, peers, invites, spaces, grants, handoffs, abilities, silos, mail), `GET /api/link/calendars`, and the same POSTs. Nothing in `rouh/link/` or `rouh/web/link.py` changed: every check stays in code.

## Tokens
Rouh's own (`app.css`), dark only in the app: --bg #0a0c10, --bg-2 #0e1116, --panel #12161c, --panel-2 #171c24, --line #232a34, --line-soft #1b2129, --text #e7ecf3, --dim #8d9aac, --accent #5ec2ff, --accent-ink #04121c, --good #57d9a3, --warn #f2b45e, --bad #ff7a70. The prototype adds a light set for the design check only: --bg #f6f7f9, --panel #ffffff, --text #121821, --dim #556273, --accent #0b6fb3, --accent-ink #ffffff, --good #137a52, --warn #9a5b00, --bad #c0362c.

## Dropped, and why
Nothing a person used is gone. Two defaults changed: a new invite starts with Watch and Comment only (it was Watch, Comment, See free or busy, Propose), because testers found too much ticked before they chose; Start remembers the kind and silo last used.

## Open
See loop-log.md for what the UX rounds left.
