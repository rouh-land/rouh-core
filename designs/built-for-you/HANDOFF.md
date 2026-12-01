# Handoff: Built for you (Evolution)

One direction, `a-month` (made-up data only; `python3 build.py` writes it and its states from `src/proto.html`; `node shots.mjs <folder>` shoots the share panel's states, which open over the page).
Built into `rouh/static/builtforyoupage.js` and `.css`, `rouh/web/builtforyou.py`, `rouh/builtforyou.py`.

## Journeys and targets (all met in the real screens, 1 December 2026)
1. What did Rouh build for me this month: 1 press from Evolution's menu; headline and first thing above the fold.
2. Share my month: Share this month, Share N on rouh.land: 2 presses; the link with Copy link right after.
3. Keep one out or change its words: 1 press a thing (tick, or Edit then Done).
4. Where did this come from: Open the change, 1 press, to its run.
5. Last month: the arrow, 1 press; the address is /evolution/built/YYYY-MM.
6. Shared: Copy link 1 press; Update then Share 2; Take it down then confirm 2.
7. Only what I asked for: the filter, 1 press; the headline keeps the month's counts.

## Navigation
Evolution's menu: Built for you (gene `built-for-you`, order 26, before Nightly run). /evolution/built is this month on the person's clock.

## Views and states
- The view: month bar, headline sentence, strip of the month's days (a filled square for You asked, a ring for Built overnight; 7 a day, or 6 and "+N"), the share line, the filter, the things by week (Monday to Sunday, newest first), the footer line.
- The share line: Not shared / Taken down (Share this month), Shared (Copy link, Update, Take it down, and how many are new since), not connected (Connect to rouh.land, to /anatomy/your-rouh), not an administrator (one line).
- The review panel: every thing with a tick; flagged ones unticked with what was found; a secret's tick box off and faded; Edit (Your words only for a request); at most 60 ticked; Cancel and Share N on rouh.land; a failure said in the panel with nothing changed; after sharing, the address, Copy link, Open it, Post on X, Done.
- Empty month: how to ask, and See the month before.

## Data the backend supplies (`GET /api/evolution/built?month=`)
`month, name, days, today, current, before, after, counts {all, asked, overnight}, entries [{id, kind, words, built, more[], genes[], at, day, run, commits[], shared, edited, flags [{level, what, found}]}], share {state, count, at, page, new_since}, admin, connected, rouh, most, weekly`.
One thing is one run (a request); its changes are its parts. Rouh's own work, the nightly refactoring, Rouh updates and changes by hand are left out.

## Tokens
Rouh is dark only; it uses Rouh's own: `--bg #0a0c10`, `--panel #12161c`, `--line #232a34`, `--line-soft #1b2129`, `--text #e7ecf3`, `--dim #8d9aac`, `--accent #5ec2ff`, `--accent-ink #04121c`, `--accent-soft`, `--warn #f2b45e`, `--bad #ff7a70`, `--focus #ffd76a`; and its own `--bfy-night #c9b8ff` (the overnight ring) and `--bfy-raise #171c24` (chips).
Light tokens for a light theme, from the prototype: `--bg #f6f7f9`, `--panel #ffffff`, `--raise #eef1f5`, `--line #d5dbe3`, `--text #12161c`, `--dim #4c5767`, `--accent #0a6fb0`, `--accent-ink #ffffff`, `--night #5b44b8`, `--warn #8a5300`, `--bad #b3261e`, `--focus #9a6b00`.

## Dropped, and why
- A left rule beside What I built (too close to a left-border card).
- A strip of zeros on an empty month (an empty month says how to ask instead).

## Open
- A once-a-month nudge ("Your November: 23 things I built for you") on the first of the month, so the page is found without remembering it: Rouh recommends it next, as a notice that opens this page.
- In the review, a jump to the flagged things for a month of 200.
