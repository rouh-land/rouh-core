# Handoff: the dream journal (direction "a-tonight")

Built into `rouh/static/dreamjournal.js`, `dreamjournal.css` and `dreamcrypt.js`, which are the prototype's own files; the prototype adds only a stand-in server with made-up dreams.

## The look
- The picture: tonight's real moon. Opened, it becomes a month of moons: each night with a dream is lit, in that night's own phase.
- The colour: moonlight (#d8d1bd) for the moon and the nights with a dream, on near-black. Rouh's blue is only for the one thing to press.
- The headline: "What did you dream?", then "9 dreams in December 2026".

## Journeys and targets
The eight in `journeys.md`. Most frequent: write (box, Save; nothing unlocked). Read: one press with Face ID.

## Views
Tonight, Kept, Open your dreams, My dreams, One dream, Change this dream, Lock settings, setup in three steps, Nobody can open it for you. None is in the address: leaving the page locks it.

## Data
`/api/dream-journal/` (`rouh/web/dream_journal.py`), sealed text only.

## Tokens
One theme, dark, on purpose: it is read in bed at night. bg #07090d, panel #10141a, panel-2 #171c24, line #2a323d, text #dfe4ec (while writing #c4cbd5), dim #9aa6b7, accent #5ec2ff (while writing #4a94c2) on ink #04121c, moon #d8d1bd, moon's shaded side #a59d89 on ink #16150f, bad #ff8f86.
Type 14, 15, 17, 20, 44 and 56 px (phone: 38 and 44); radius 14 to 18 (fields), pills round; targets 44 px and up.

## Inside Rouh, since 31 December 2026
Drawn on Rouh's own page, between its bars and beside the orb, in a frame with a document and a policy of its own (`dreamLook` in `rouh/static/app/runs.js`). The page around it is told only fixed words, never one of a dream. On a phone the moon is small and beside the lock, so that the box and Save are on the first screen, and the last link can be scrolled clear of the orb. The settled words are PIN and, for one made of letters, passphrase.

## Open
- Touch ID inside Rouh for Mac (31 December 2026, from 0.5.31): the app gives it from a key of its own in the Mac's Secure Enclave (`window.rouhTouchKey`), kept as a passkey way with `transports: ["rouh-mac"]`. Passkeys in a web view need Apple's leave for each web address, and every Rouh has its own.
- Face ID inside Rouh's iPhone app needs an update of that app, the same way; until then the passphrase opens it there.
