# Handoff: Devices, what Rouh may ask each phone

Built into rouh/static/devicecommands.js and devicecommands.css (the same files as a-grants/), drawn by devicespage.js
into each phone card's `.dv-cmds-slot` and into `#dvPlaces` (index.html, the Devices section of Anatomy > Connections).

## Journeys and targets
1. Let Rouh do something without asking: open "What Rouh may ask", press Allowed. 2 clicks.
2. What did Rouh do: open "What Rouh asked lately"; the newest 8 show, then Show all. 1 click.
3. Turn something off: "Turn off" on its activity row, or Off in the grants. 1 to 2 clicks, Undo in the toast.
4. Is the phone reachable: "Ask for its status now", above both disclosures. 1 click; answer or plain timeout in 26 s.
5. Set up Home: Saved places, name and "lat, lon", Add place, Send to the phone. Under a minute.
6. Why refused: the activity row says "Refused" and why; the grants show Off.

## Views and states
Per phone card: the ask row (idle, Asking..., answered, timed out, not reached, refused), What Rouh may ask (six groups,
a three-way switch per command: Off / Ask each time / Allowed; writes and on-screen ones: Off / Ask each time or
Ask, with Face ID), What Rouh asked lately (empty sentence; rows with state shape, why, result or error, Decision number
for a waiting approval, task link, Turn off; Show all). Below the phones: Saved places (empty sentence, list, form,
Send to the phone).

## Data the backend supplies
`GET /api/devices/phones/<id>/commands` -> {catalog: [{id, words, commands: [{name, words, kind, screen, bg, modes,
default}]}], grants: {name: mode}, activity: [shown()], places: [...], wait_s}. `POST .../command` {command, mode, scope?};
`POST .../ask` {command, why} -> {command: shown(), said}; `POST /api/devices/places` {name, lat, lon, radius} | {drop}.

## Tokens (Rouh's own, dark: Rouh has one theme)
--bg #0a0c10, --panel #12161c, --panel-2 #171c24, --line #232a34, --text #e7ecf3, --dim #8d9aac, --accent #5ec2ff,
--good #57d9a3, --warn #f2b45e, --bad #ff7a70, --radius-s 9px. States: good = dot, warn = triangle, bad = square,
waiting = clock; always with words.

## Dropped, and open
- The five old on/off Permissions (location, contacts, calendar, camera, clipboard) are replaced by the 15 commands.
- Places are typed as coordinates; "use where the phone is now" (location.get) is left for later.
