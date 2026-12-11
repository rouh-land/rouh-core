# Handoff: Live, Connect and Invites sent

Built into `rouh/templates/rouh/index.html` (Live's Connect column), `rouh/static/link/live.js`, `rouh/static/link/live.css`, and the live space's invite box (`link_space.html`, `link_livepage.html`, `space.js`).

## Placement
Live keeps its two columns: Live spaces on the left; Invite a Rouh, Invites sent and Your connections on the right, in that order.

## Tokens (Rouh's own, both themes)
Dark: --bg #0a0c10, --panel #12161c, --panel-2 #171c24, --line #232a34, --text #e7ecf3, --dim #8d9aac, --accent #5ec2ff, --accent-ink #04121c, --good #57d9a3, --warn #f2b45e, --bad #ff7a70.
Light: Rouh's light theme values for the same names (app.css); nothing new.
Radius 14 px for sections, 9 px for fields and chips' boxes; pills 999 px. Controls at least 44 px.

## Parts
- Finder `.lv-finder`: input (combobox), one `.lv-match` in `.lv-drop` on an exact match only, picked into `.lv-chip` with a 44 px clear.
- Level select, `.lv-says` line for the chosen level, `.lv-textbtn` "Compare the five levels" opening `.lv-levels` (a table; stacked rows under 560 px).
- Silo select of the person's silos; options a level never reaches are disabled with "(not for Family)".
- Good for `.lv-seg`: 1 month (default), 3 months, 6 months, 1 year, A date… (a date field), No expiry; one line says it works once.
- One primary: "Make a connect link", or "Ask <name> to connect" with "Make a link only it can use" beside it, or disabled "<name> is connected already".
- Invites sent rows `.lv-item`: who, how and when, a dot (`wait` amber, `on` green, `off` hollow) and a word, level, silo, good until; a failed try line; Copy link, QR code, Withdraw. Ended behind Show ended (n).

## Data
`GET /api/link` gives `invites` (links and asks, each with state waiting, connected, expired, withdrawn or replaced, its link and QR when kept), `silos`, and `levels` with `says` and `reaches`. `POST /api/link/invite` takes trust, silo, for_label, for_name, length (1m, 3m, 6m, 1y), until (seconds) or never. `POST /api/link/lookup` {q} gives {match} or {match: null}.
