# Handoff: a live space, from the invite to the work

Built into `rouh/static/link/live.js`, `rouh/static/app/runs.js`, `rouh/static/app/notices.js`, `rouh/templates/rouh/link_space.html`, `rouh/static/link/space.js`, `rouh/static/link/link.css`, `rouh/link/spaces.py`.

## Journeys and targets
1. Accept from Live: Join on the card, 1 press, then the list. Met.
2. Accept from the notice: Join on the notice, 1 press, then the list. Met.
3. Say no: beside Join on Live, on the notice and on the space page, 1 press. Met.
4. Tick and add: the list is the first thing under the title at 390 px; an item's Claim, Comment and Remove show only on the item being touched. Met.
5. A link to a space not joined: the invite card with the real title, Join and Say no. Met.
6. Ask my Rouh: More, then Ask your Rouh. 2 presses. Met.
7. Find a time: More, Find a time (with one plain sentence on what it does); a proposal being agreed, one just agreed, "no time found" or a calendar-proposal space puts it on the main stage under the work. Met.
8. History and the log: More. Met.

## Structure
Title (in Live's head inside Rouh), one kind line and one live line; banners only when something happens; the work, full width; the meeting when it is about something; More (folded): Your Rouh, Find a time to meet, People here, History, The log and Leave.
Top bar: only the others, one avatar each (their person, else their Rouh); nobody before joining.

## Old place to new home
Join banner (no Say no) -> invite card with Join and Say no. Open on Live -> Join. Your Rouh box (first on a phone) -> More. Meeting box (always) -> More, or the stage when it is about something. Here, History, The log, Leave (side column) -> More.

## Data the backend supplies
`space.title` in the page's state (the invite's title, before the room's doc reaches this Rouh). `link_notice` carries `space` for an invite.

## Tokens
Unchanged: `link.css` `:root` (dark), light by system or switch, and `:root.in-rouh` inside Rouh's frame. New parts use `--panel`, `--line`, `--dim`, `--r` only.

## Dropped
"Open" on Live's invite (Join opens it). The page's own repeat of "asks you into this space" in the live line.

## Open
The invite box in More finds a Rouh only by its exact label, address or email, not by its shown name (older behaviour, not changed here).

## Second pass, 18 December 2026 (Petar's second message)

- The More fold is gone. Everything that is not the work sits in one drawer, `#menu` (`aside.drawer.menu`), opened by `#menuOpen` ("Menu", top right beside who is here), closed by Close, Escape or the scrim. Order: what it is and who is live, your Rouh, a meeting time, people and invites, history, the log, Leave this space.
- The lead shows only while loading; inside Rouh the title is the layer's head, so the work starts right under the bar.
- A live space is a fourth kind Active holds (`rouh/controlslots.py` KINDS `space`, checked against the organisation's own spaces). `#liveActive` in the Live head says Add to Active or In Active, the same box as a run's.
- The duplicate "Back to Live" in the head is hidden: the head's own Live crumb and the bottom bar's Back say it.
