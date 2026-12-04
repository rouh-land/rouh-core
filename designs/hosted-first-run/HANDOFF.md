# Handoff: a hosted Rouh's first run (direction a-two-doors)

Built into `rouh/templates/rouh/firstrun.html` (screens `connect` when hosted, `restore`, `closed` when hosted), `rouh/web/firstrun.py` (`restore`, `restore_state`) and `rouh/hosted.py`.

## Journeys and targets
All six of `journeys.md`, met in the real code (4 December 2026, run 58d391b5).

## Navigation
The setup link (`/setup?code=...`, through the relay) -> `/setup/connect`: Connected Rouh (primary, -> `/setup/you`, the existing steps) or Bring back your copy (-> `/setup/restore`). `/setup/restore` posts to itself; while fetching or opening it follows `/setup/restore/state` every 2 s and reloads when the step changes; once handed over the page names the address the Rouh had.

## Views and states
connect (hosted): two doors, no Independent card. restore: asking, asking with a refusal (field outlined, secrets empty), fetching (bar, MB of MB), opening, handed (address, how to sign in), failed (the reason above the form). closed (hosted): get a new link, or sign in if set up.

## Data the backend supplies
`hosted.restore_state()`: state, said, copy {key, bytes, made}, got, address, made_on, made_at. `/setup/restore/state`: state, said, got, size, share.

## Tokens (the sign-in pages' own, dark in both themes)
Ground #0b0d10, ink #e8ecf1, ink 2 #c5ccd6, muted #8b95a3, line #232a33 / #2b333d, card #11151a, accent #4c8dff (text #8fb8ff), refusal #ff8b8b, done #8fe0aa.

## Dropped, and why
The Independent card on a hosted Rouh: a hosted Rouh is reached only through its relay address, which only a Connected Rouh has.

## Open
The step dots are not shown on the bring-back path (it is not one of the four steps).
