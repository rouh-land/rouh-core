# Brief: Devices, what Rouh may ask each phone

## Petar's words (5 December 2026, task 218)
"please do those things:" with his "Rouh iPhone: Device Commands Spec": "Every command passes two gates, the iPhone
permission and a Rouh grant for that device, and every use is shown to the person." "Stored in Rouh per device, per
command: off, ask each time, or allowed. Defaults: read commands 'ask each time', write commands always approval, camera
commands always need the person on screen anyway." "Rouh's own event log records the same entries, so the person can see
them on desktop too." Saved places: "The person names places in Rouh: Home, Office, Gym, Parents."

## What this is
The part of Anatomy > Connections > Devices that says, per paired phone, which of the 15 device commands Rouh may use
(off, ask each time, allowed), what Rouh asked the phone lately and what came back, a way to ask the phone for its status
now, and the saved places the phone watches. It replaces the five on/off "Permissions" switches inside each phone card.

## Who comes here, and how often
Petar, on the desk, a few times a week: after pairing, when Rouh says a command is off, when he wonders what Rouh did with
his phone, and to set up Home and Office. Sometimes on the phone's own web view (390 px).

## Journeys
See journeys.md (6, in order of frequency).

## Freedom
Rethink inside the phone card: grouping, disclosure, where activity lives. The rest of the Devices section (pairing, the
phone's name, notifications line, Send a test, Rename, Remove) is another run's work and stays as it is.

## Must keep
- Per phone, per command: Off / Ask each time / Allowed; writes and on-screen commands can only be Off or Ask.
- Each change says what changed, with Undo.
- The activity list: time, command, why Rouh asked, the task (a link), what came back, its state.
- That the phone checks again (its own signed copy) and the iPhone asks its own permission the first time.
- Ask for its status now, with the answer or a plain timeout - never a made-up result.
- Saved places: add by name and coordinates, remove, send to the phone; coordinates never leave Rouh.

## Style
Rouh's own tokens and the Devices section's dv- components (Anatomy's scale). Both themes. Desk first, works at 390 px.

## Inputs (real counts)
15 commands in 6 groups; a phone has 0 to 200 activity entries (shown: last 30); 0 to 20 places (iPhone watches 20).
Longest command words: "Watch your saved places for arrive and leave". Longest why: about 120 characters.
