# Handoff: teams in Testing

Built into `rouh/static/trialspage.js` and `trialspage.css`, with the server side in `rouh/web/trials.py`, `rouh/trials/__init__.py` (`team`, `set_team_paused`) and `rouh/project/urls.py`.

## Journeys and targets
All seven in journeys.md met in the real screens (see loop-log.md).

## Navigation
Testing keeps its four places. Testers has two tabs: People (`/evolution/testing/testers`) and Teams (`/evolution/testing/teams`). A team's own page is `/evolution/testing/team/<key>`; renaming a team changes its key and address.

## Old to new
- The header's row of a tick for every tester → one "Who runs: 12 of 13" button with a panel: a tick for each team (a dash when only some run), "Show people" for one team's own ticks, Escape or a press outside closes it.
- Teams made only by asking Rouh → New team on Teams and People, and New team… in each card's Team picker.
- "Ask Rouh to put testers on it" → Add people on the team's page.
- The People headline listing every running tester's name → counts, naming at most three who do not run.

## Views and states
Teams list (empty: "No teams yet."), a team (empty: "has nobody on it yet"), Add people grouped by the team each tester is on now, rename in place, delete with a confirmation that says the testers stay, the card and page Team picker with a line saying who it moves off which team, Who runs off ("Who runs: off", ticks count once it is on).

## Data the backend supplies
`GET /api/trials/teams` (teams with members, live testers, paused_all); `POST /api/trials/teams/new {name, members}`; `GET|POST /api/trials/teams/<key>` (read; rename with `{name}`); `POST .../add|remove {members}`, `.../delete`, `.../pause {on}`.

## Tokens (the page's own, dark only, as all of Testing)
`--bg #161827`, `--surface #1F2236`, `--surface-2 #292D46`, `--ink #E7E9F3`, `--ink-2 #A9AFC8`, `--line #383D5A`, `--accent #A796FF`, `--accent-ink #15122B`, `--accent-soft #2E2A55`, `--warn-t #F6D57A` (only for "5 of 6 run", with its words), `--s-blocked #FF5C7A` (Delete only). Testing has no light theme; the same tokens draw in both schemes.

## Dropped, and open
- The Test something form still lists every tester under their team; it was not part of the ask and already ticks a whole team at once.
- On a phone the switch and Who runs take two rows.
