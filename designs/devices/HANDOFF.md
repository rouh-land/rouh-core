# Handoff: Devices (a-phones)

Built into Rouh as `rouh/templates/rouh/devices.html` (body = `body.inc`), `rouh/static/devicespage.css` and `devicespage.js`; `build.py` makes this prototype from the same files, with `fake.js` standing in for the server.

## Journeys and targets
1. Pair my new phone: Add phone, Confirm this phone. 2 presses, under 60 s.
2. Is my phone getting notifications: the headline sentence, 0 presses; Send a test, 1.
3. Lost phone: Remove, Remove phone. 2 presses; ends at the phone's next request.
4. Permissions: the fold under each phone (N of 5 on), one switch each, Undo in the toast.
5. A phone I don't know: Refuse, 1 press.
6. The code ran out: Make a new code, 1 press.
7. Rename: Rename, type, Save.

## Navigation
One page, `/devices`, a link in the Machine group (gene `mobile`, `nav.place` list, order 30).

## Views and states
Headline, then the pairing panel (QR with time left; a phone asked; the code ran out), the phones, the relay line, Removed (folded). Empty: what Rouh Mobile is and how to get it while it is in testing. The remove sheet. The toast.

## Data the backend supplies
`GET /api/devices/phones`: `phones[]` (id, name, platform, model, state waiting|paired|refused|revoked, created_at, paired_at, last_seen_at, revoked_at, push, push_off_why, last_push_at, last_push_ok, grants{5}, key_print, expires_at), `grants[]` (id, words), `relay` (url, joined, last_ok_at, last_error, last_error_at). `POST /api/devices/phones/add` gives link, qr (SVG in currentColor), expires_at, seconds. Acts: confirm, refuse, revoke, rename {name}, grant {grant, on}, test.

## Tokens
Dark: ground #0a0c10, panel #12161c, raised #181d25, line #232a34, ink #e7ecf3, dim #9aa6b5, accent #5ec2ff, accent-ink #04121c, focus #e7ecf3, good #57d9a3, warn #ffc46b, bad #ff8f86.
Light: ground #f5f7fa, panel #ffffff, raised #eef2f6, line #d5dbe3, ink #10161d, dim #4c5767, accent #0a6aa8, accent-ink #ffffff, focus #10161d, good #12704a, warn #8a5a00, bad #b3261e.
The QR is always drawn dark on a white tile, in both themes, so a camera reads it.

## Dropped, and open
- No per-kind notification settings or quiet hours yet (the spec puts them in Rouh; a later step).
- The page polls every 2 s only while a pairing waits; nothing is read in the background otherwise.
- The phone itself shows the same key print (first 10 characters of base64url(sha256(device key))) so the person can match them: the app must show it.

## Moved inside Rouh (5 December 2026, step 218-13, small tier)

Petar: "can the devices be an embedded page as part of the entire framework? currently it seems like it loads totally separate page outside of our current layout".
Devices is now a section of Anatomy, Connections > Devices, at `/anatomy/connections/devices`, inside Rouh's own page: the conversation and the menu stay beside it, and Anatomy's head (Back to Connections, the name Devices, Close) replaces the page's own h1 and Back to Rouh.
Machine's Devices link opens it there; `/devices` sends on to it, so links already given out still work.
The section is the same: the verdict and Add phone, the QR whole on white with its 4-module quiet zone, the clock, the three steps and Close, the confirm with key print, the phones, permissions, Send a test, Rename, Remove.
It uses Rouh's tokens (`app.css`, dark) at Anatomy's type scale, and every class is `dv-`; the prototype's `build.py` stands Rouh's tokens in for it.
