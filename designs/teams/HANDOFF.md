# Handoff: Microsoft Teams (Anatomy, Connections)

Built into `rouh/static/teamspage.js` and `teamspage.css` (the same files as `src/`), the section `teams` in `rouh/templates/rouh/index.html`, `settingsPages` in `app/runs.js`, and the gene manifest `rouh/genes/manifests/teams.json` (route `/anatomy/connections/teams`, order 26, right after Slack).

## Journeys and targets

All eight in `journeys.md`, all met in the real app (see the run's record).

## Navigation

Anatomy, Connections, Microsoft Teams. Microsoft's sign-in comes back to `/auth/teams/callback`, which redirects to the section with `?teams=said|error&say=...`, said once and taken out of the address.

## Views and states

One section, two cards: Your connection (headline, pill, facts, the waiting-for-an-administrator box, what Rouh does, actions) and Microsoft app (steps and form, or the kept values with the steps folded). States: `states.md`.

## Data the backend supplies (`GET /api/settings/teams`, `rouh/teams.py` `public`)

`admin`, `callback`, `permissions` [{scope, what, admin}], `app` {client_id, tenant_id, secret_last4, ready} or null, `consent_url`, `connected`, `lapsed`, `lapsed_said`, `account` {name, email, org}, `since`, `reached`, `reach` {teams, channels, chats}, `missing` [{scope, why}]. POSTs answer the same object with `said`, or `error`.

## Tokens

Rouh's own: `--bg --panel --panel-2 --line --line-soft --text --dim --accent --accent-ink --good --warn --bad --focus --radius --radius-s --mono`, both themes from `app.css`. One accent. Pill states: Connected (good, filled dot), Partly connected (warn, half dot), Signed out (bad, square), Not connected (dim, hollow).

## Dropped, and why

A list of the teams and chats on the page: the tools answer that in a chat, and the counts answer "does it reach them".

## Open

None for the page.
