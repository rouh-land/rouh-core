# Handoff

The screen is `rouh/static/dreamjournal.js` (views `explore`, `bringing`, `reading`, `therapist`, and the chapter on a dream's page) and the second half of `dreamjournal.css`.
The prototype in `a-star-chart/` came first. Where the two differ the code is newer: see `loop-log.md`.

## Tokens

The journal has one look, night, in both of Rouh's themes. These are its own, at the top of `dreamjournal.css`.

| Token | For |
|---|---|
| `--ground` | the page |
| `--deep` | the sky behind the stars |
| `--cloth`, `--cloth-2` | the answer field, quiet buttons, the sheet, quotes from the dream |
| `--amber`, `--amber-2` | the one main button; a lit star and the theme being talked about |
| `--text`, `--dim`, `--hint` | all that is said; notes beside it; what waits |
| green bubble | the person's own words, in the talk and as what a claim rests on |
| paper | what is taken away: the short version for one's own therapist |

## A theme's star

Lit: explored. Ringed: now. An outline: still to come. A speck: left out.
Under the stars: how many of the themes something was said about. One begun and left says "Mira comes back to this" in the sheet.
Each says so in words to a screen reader (`HOW`).

## How sure

A full moon "Much points to it", a half "Mira finds this likely", a thin one "Mira has a hunch". Never a number.

## Words

The therapist is called by their name. Rouh is "Rouh" only where it remembers. Never "analysis", "session", "insight".

## How the talk moves (2 January 2027)

‹owner›: "The chat is overally buggy. Jumps, things change questions are big but then they get merged into a block of text".
- One thing scrolls, `.reel`, and the answer stands under it, in every state: with the keyboard up, after a reload, on a phone and a computer. The page itself is as tall as what is left to see.
- What was said is drawn once. `paint` touches a turn only when something of its own changed, so a question keeps its size, its place and the theme over it.
- Two functions move the reel: `show`, after something was said, and `keep1`, when the room for it changed. A scroll of the person's own since they sent is left alone.
- What was typed is kept on the device (`KEEP.answer`) until it is in the talk; a locked dream's only sealed.
- A connection that breaks is waited for, and what was said is looked for in the talk before it is said again.
- What a message took from memory stands closed under it, "From what Rouh remembers": the therapist has said it already, to "you", and the line itself is a note about the person, which a tester called "reading somebody's file about me".
