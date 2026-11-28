# Handoff: Add to list everywhere, Pick titles on every list (step 202-08 of task 202)

## Journeys and targets

1. Put this title on a list, from where it is seen: 2 presses (Add to list, a tick), no reload, no message.
2. Pick many titles into one list: Pick titles (1), a tick a title, search, Tick all shown.
3. A new list with this title on it: a name and Make it.
4. Off one list, kept on the others: 1 untick.
5. Which lists a title is on: "On My list and Film night" on the title page and on cards under All lists; Lists with its count.
6. A new title straight onto lists: Goes on ticks in Add a title, the list shown ticked.

## Where the controls are

- Card: an icon press beside the card's one press (44 px), labelled "Add <title> to a list: on ...".
- Tonight's pick: "Add to list" beside Open and Something else. After that: an icon press on each row.
- Title page: "Lists N" in the button group; the "On ..." line under the title opens the same sheet. "Move to another list" in More is gone.
- Add a title: "Goes on" ticks under the box; a match already on the list has its own Add to list press.
- Each list's line (who sees it): Pick titles, beside Share this list or People and invites; a list with nothing on it offers Pick titles as its main press.
- The person a list is shared with: none of these (they see only that list).

## Sheets

The share dialog's sheet (`.wl-sheet`), with `.is-picker`: heading, one line, rows of 48 px ticks (`.wl-pickrow`, ticked rows on `--accent-soft`), a scroll box of their own, Done as the one primary. A failed save is one red line under the heading naming the title, and the tick goes back.

## Data the page needs (rouh/watchlist.py)

- Each title: `my_list` (on My list), `lists` (other list ids), `list` (the first, for what reads one).
- `POST /api/watch/<n>` with `{"lists": [0, 3]}`: every list it is on (0 is My list), newest press wins.
- `POST /api/watch/lists/<id>/titles` with `{"add": [n]}` or `{"remove": [n]}`: one list's picker (0 is My list); answers counts only.
- `POST /api/watch/new` takes `lists`.

## Tokens

None new. Rouh's dark tokens and the list's light set (watchlistpage.css, step 202-05): `--accent`, `--accent-soft`, `--panel-2`, `--line`, `--focus`, `--bad` for the failed-save line.

## Dropped

- Move to another list (the picker does it, and more).
- "A title is on one list" (step 202-04).

## Open

- A list's own order: Up next is one order for every list.
