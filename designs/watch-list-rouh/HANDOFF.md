# Handoff: a shared watch list arrives in the other person's own Rouh (step 202-10 of task 202)

## Journeys and targets
Eight, in `journeys.md`; all met in the real code between two test Rouhs (made-up people Alex and Mira).

## Navigation
- `/watch/a<id>`: a list another person's Rouh shares with this one; `/watch/a<id>-<number>`: a title on it (`app/address.js`, `watchlistpage.js` `addr`).
- The strip: the person's own lists, then each list shared in (people mark, name, keeper's first name, New until opened), then New list.
- A notice above the strip for a list not opened yet: "<keeper> shared the list <name> with you from their Rouh", Open it.
- Rouh's own notice (`link_notice` with `open`): "Open Watch list".

## Views and states
Share a list / People and invites (the Rouh line, the letter box hidden, Share with their Rouh); the people line "in their Rouh, <its name>"; the shared-in list as any shared list (You, the keeper "keeps it in their Rouh", Leave this list); keeper's Rouh off (one status line, the list as last read, one's own rating still shown, presses put back with the usual line); gone (the sentence that came first, Back to your lists, out of the strip).

## Data the backend supplies (`rouh/watch_link.py`, `rouh/web/watchlist.py`)
- Owner's listing: `away` [{id, name, owner_name, rouh, role, new, titles, up_next}], `rouh_peers` (how many connections a list could go to).
- `GET /api/watch/rouh-for?email=` -> {rouh: {label, name} | null}.
- `/api/watch/away/<id>[/<route>]`: every shared-list route, passed to the keeper's Rouh as one signed `watch.call`; `leave`.
- People entries: `rouh` (the Rouh's name) for a share held by a Rouh.
- Socket: `watchlist` with `away` (and `gone`), no `counts`.

## Tokens
No new tokens: the screen's own (`--accent`, `--accent-soft`, `--accent-ink`, `--text`, `--dim`, `--line`), both themes as steps 202-05 to 202-07 set them. New classes: `wl-list-away`, `wl-list-from`, `wl-list-newb`, `wl-arrived`, `wl-offline`, `wl-rouh-line`.

## Dropped, and why
- A copy of the list in the other Rouh, merged both ways: two copies drift; one list kept where it was made, read and changed through its keeper's Rouh, is always the same on both sides.
- Finding a Rouh by rouh.land's look-up by email (the open network): it only ever gives a stranger's request to connect, and it is held off on every Rouh until `ROUH_LINK_OPEN=1`.
- The voice tool on lists shared in: what another Rouh sends is never given to a model (Rouh Link's rule); the tool keeps to the person's own lists.

## Open
- All lists counts only the person's own lists; a list shared in has its own count in the strip.
- A press while the keeper's Rouh is off is not queued: it is put back and said.
