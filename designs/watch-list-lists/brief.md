# Brief: Add to list everywhere, and each list's own picker (step 202-08 of task 202)

## Petar's words (28 November 2026, from the task's side chat)

> everywehre where there is a movie shown - thumbnail or full screen or highlight - I should have an add to list controller and I should be able to select hte playlist.
>
> and vice versa. for every playlist I should be able to select all the movies. with search with checkboxes, whatever is fastest

"Playlist" is his word for a watch list: My list, a list of his own, a list shared with someone.

## What this is

Two controls on the watch list (`/watch`, one title at `/watch/<number>`), redesigned in 202-05, title page in 202-06, instant presses in 202-07:

1. **Add to list** on every title wherever it shows: a card on the shelf (thumbnail), the title page (full screen), Tonight's pick and After that (highlight), and Add a title. It opens one picker of every list, each a tick; a tick saves at once, with no message, and a new list can be made from it with the title on it.
2. **Pick titles** on every list: one picker of all his titles, searchable, each a tick; Tick all shown; a tick saves at once.

A title can now be on several lists at once (this replaces the 202-04 decision that a title is on one list). One title stays one title: progress, Up next, his rating and notes are the same on every list.

## Who comes, how often

Petar, most evenings, on his phone or at the desk. Three titles today, a few dozen in a year; one list (My list) today, a handful later.

## Journeys

In `journeys.md`, in his order.

## Freedom

Where the control sits on each view, its look, and the pickers' shape are free. The rest of the list, its strip, Tonight and the title page stay as they are (202-05, 202-06, 202-07).

## Must keep

- Every title view of 202-05 to 202-07 as it is: cards, Tonight with After that, the title page's buttons, rating, Where to watch, seasons, notes.
- Presses show at once, no reload, no message after a tick (202-07); a failed save goes back with one line.
- New list, Share a list, People and invites, Rename or delete.
- The person a list is shared with sees only that list: no list picker of the owner's lists for them.
- Remove from the watch list, with Undo.

## Settled words

My list, Up next, To watch, Watched, Add to list, Lists, New list, Pick titles, Tick all shown, Done, Share this list, People and invites.

## Style

Rouh's own dark tokens in the layer, the list's own light set when the device is light (202-05). One accent (Rouh's blue). The pickers are the sheet the share dialog already uses.

## Real counts

3 titles: Ancient Apocalypse (show, 0 of 14 episodes), The Maze Runner (film, watched and to watch, rated 7), The Century of the Self (2 of 4). One list: My list. No other lists, nobody invited.
