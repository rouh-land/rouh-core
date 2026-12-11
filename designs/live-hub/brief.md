# Brief: Live, redesigned (the hub at /live)

## Petar's words (12 December 2026), word for word
"use our design principles to redesign the page for live sharing: ‹the owner’s Rouh›/live
once you are done. Put ux team for one round then fix altogether their complains and lets see the page after 2 sets of improvements."

Just before, about the Invite box: "this section is still very confusing. I feel like I need to have two columns with things 1. what this person is allowed to do (watch, comment, status, proposes, edit, decide etc) 2. which silos (multiselect) then the button should say Invite. Also there should be a toggle button "send invite by email" and ON default, but you can toggle it OFF in which case it gives you the link and you are responsible to sending it to the person."

## What this is
Live is where a person's Rouh works together with other people's Rouhs: the live spaces it is in, the Rouhs it is connected to, the invites it has sent, and the few switches about who else may reach it. It is a layer inside Rouh's own frame (navigation on the left, the chat beside it), so on a desk it is often only 800 px wide.

## Who comes, how often
Petar, a few times a week: to open a live space, to invite someone (family, a friend, a colleague) and to see whether they came in. Rarely: to change what a Rouh may do, to cut one, the hand-offs, the calendars agreed meetings go in, and who else may reach his Rouh. Desk (with the chat open) and phone.

## Journeys
See journeys.md.

## Freedom
The page structure, the order, the section names and where each part lives may all be rethought. Today's page is one long scroll: a run-on headline, Needs you with a full picker open, two columns where the right one holds a very long Invite form, then Invites sent, Your connections, and "Less often" at the bottom. On a desk with the chat open, Invite is a scroll down.

## Must keep
- A headline sentence saying where things stand (live spaces, connections, invites waiting, what needs you), and the address other Rouhs reach it at.
- Needs you: a Rouh asking to connect (with what it may do and which silos, Connect, No); being asked into a live space (Open).
- Live spaces: Start a live space (what it is about, the kind incl. Live page with Blank or Paste HTML, the silo), the live ones, Show ended.
- Invite: the finder (email, name, address; exact match only; a picked chip), What it may do (Watch always, Comment, See free or busy, Propose, Edit, Decide for you, each with a hint; ticking one ticks what it needs, and says so) beside Which silos (multiselect, at least one), Good for (1 month default, 3, 6 months, 1 year, a date, No expiry), Send invite by email (on by default; off gives the link with Copy and QR code), the button Invite, Ask its Rouh directly for a picked Rouh not connected.
- Invites sent: who, emailed / link only / not emailed and why, what it may do, silos, expiry, state, Copy link, QR code, Withdraw, Show ended.
- Your connections: name, state, since, what it may do and where, Change what it may do (the same two columns, Save), Cut, Block / Unblock, The log (a drawer, both sides), Write a grant (with Decide for you), grants with Withdraw, Show cut.
- Bring a link someone sent you (with what their Rouh may do); a contact's Rouh by address; find by email through rouh.land (when the open network is on).
- Hand-offs (briefs, quotes, money proposals read on a page with no AI; hand a brief); Agreed meetings (a calendar per silo); Who else may reach your Rouh (three switches, held when the installation holds them, at most N Rouhs a space, the terms link).
- Every check stays in code; money is never decided by a Rouh.

## Style
Rouh's own look and tokens (app.css): dark, one accent (Rouh blue #5ec2ff), panels on near-black, 44 px controls, pills for segmented choices, the system sans. Semantic colours (good, warn, bad) only with a word and a shape.

## Real counts
Live spaces: 0 to 20 live, up to 100 ended. Connections: 0 to 50 (today 1 to 3). Invites waiting: 0 to 10. Asks waiting: 0 to 3. Abilities: 6. Silos: 2 by default, up to 12. Hand-offs: usually 0.

## Settled words
Live, live space, Live page, Needs you, Invite, Invites sent, Your connections, silo, Watch, Comment, See free or busy, Propose, Edit, Decide for you, Send invite by email, Link only, Emailed to, Withdraw, Cut, Block, The log, Hand-offs, Agreed meetings, Who else may reach your Rouh.
