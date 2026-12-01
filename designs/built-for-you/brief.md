# Brief: Built for you (Evolution)

## Petar's words
Petar, 1 December 2026 (task 197, step 197-09, item 14, "Day 30: your Rouh is no longer like anyone else's"): "A monthly 'what I built for you' page that an owner can share in one tap, with their yes."
The woah it is for: "Look at everything it built for me this month. Nobody else's does this."
It failed if: "They forget what it built, and stop noticing."
Item 8, which this feeds: "A weekly page and post: each change in the owner's own words and what Rouh built, with the owner's yes."

## What this is
A page in Rouh, in Evolution, that shows one month of the changes Rouh made to itself for its owner: what they asked for, in their own words, and what Rouh built; and lets them share the month on rouh.land with one press after saying yes to exactly what goes public.

## Who comes here, and how often
The owner, about once a month, on a desk or a phone; more often in the first weeks, when every change is new. An administrator shares; anyone else of the organisation may look.

## The journeys
See journeys.md (7, two marked most frequent).

## Freedom
Design it around the journeys. It lives in Evolution beside Mutations, Nightly run and Testing, but its own structure is free: one view, a panel, a drawer, whatever serves the journeys.

## Must keep
- Each change in the owner's own words, beside what Rouh built.
- Changes nobody asked for (the nightly run) shown as such, never as the owner's request.
- Nothing leaves Rouh without the owner's yes, given after seeing exactly what goes public (words, what was built, the Rouh's name; never the owner's name).
- One press to share once that is seen; a link to copy right after.
- Each entry can be kept out, and its words changed, before sharing.
- A person's name, an address, a number or a secret is flagged before it can go out; a secret can never go.
- Taking the month down again.
- The month before, and the one before that.
- Where it shows up: the owner's month page on rouh.land, and rouh.land's weekly "What Rouhs built".

## Style
Rouh's own look: dark, its tokens (`--bg`, `--panel`, `--line`, `--text`, `--dim`, `--accent` #5ec2ff), system sans. Rouh is dark only; light tokens are made for the check. Desk first inside Evolution's panel (about 820 px), and a phone at 390 px.

## Inputs (data, not structure)
- Petar's own Rouh, 24 November to 1 December 2026: 284 changes landed in 8 days, from about 90 runs: 828 gene events asked in a chat, 222 from the nightly run, 378 landed by hand. So a busy month is 150 to 300 entries; a new owner's is 5 to 30.
- The owner's words are the first line of the run's brief, often with the request quoted inside it ("Petar's words: \"yes please, go\"").
- What was built is the commit subjects, such as "Chat Options' Memory is two switches, Recall from memory and Save to memory".
- rouh.land takes at most 60 entries for a month (the interface).

## Settled words
Built for you (the page), You asked, Built overnight (nobody asked), What I built, Share this month, Share N on rouh.land, Take it down, Update, What Rouhs built (rouh.land's weekly page).

## Deliverables
One direction, `a-month/index.html`, plus journeys.md, ia.md, states.md, loop-log.md, HANDOFF.md.
