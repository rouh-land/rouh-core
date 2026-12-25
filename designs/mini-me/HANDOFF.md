# Handoff: Mini Me

Prototype: `a-the-ring/index.html`, states by address (`#chat`, `#chat38`, `#chatpicked`, `#page`, `#open`, `#first`, `#off` and more, at the top of its script).

## Built as
- Chat: `rouh/static/app/chief.js` with `rouh/static/chief.css`. The ring (`ring()`, `window.RouhRing`) is a link in the first column of `.cos-draft`; the other replies are `.cos-alts`.
- Page: `/anatomy/behaviour/mini-me`, `rouh/static/chiefpage.js`, classes `mini-*`. `/anatomy/behaviour/chief-of-staff` leads there.

## Data
- On the draft: `offer {id, others: [{i, text}]}`, `score` (0 to 100 or null), `of`.
- `GET /api/settings/chief-of-staff`: `on, when, limit, accuracy {score, n, of}, did[], moments[], steps{}, ignored, before, trend[] | null, measure{}, cases {rows, more}, notes[]`; `?cases=1&did=&step=&before=` for more of them; `?case=<id>` for one whole.

## Tokens
The page's own (`--accent`, `--line`, `--panel`, `--panel-2`, `--dim`, `--void`) and four for the ring, on its own black in both themes: `--mm-red-is` #ff6257 under 50, `--mm-orange-is` #ffa23e from 50, `--mm-blue-is` #4f7dff from 70, `--mm-green-is` #63e6a8 from 90. The number is #fff.
52 px beside a draft (44 on a phone), 132 at the top of the page, 44 in a list. The drift is 14 s, by transform alone, and off with reduced motion.

## Changed from the prototype
- "Weakest" sits on the border of its step: beside the name it did not fit a narrow column.
- Choices an answer only lists in its own words stand under the draft too, when it offered no replies.
