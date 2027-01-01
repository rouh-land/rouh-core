# Handoff

One view, `earlier`, in `rouh/static/dreamjournal.js`, and its few rules at the end of `dreamjournal.css`. It uses the journal's own tokens, letters, buttons, folds and paintings; there is no new token and no new picture, and the night land has one look in both themes.

| State | What is said | The one button |
|---|---|---|
| No lock | Kept for the therapist alone; choose a PIN first | Choose a PIN |
| Shut | It opens and shuts with your locked dreams | Open |
| Never looked for | What Rouh can do, and that each thing can be put back | Look for it |
| Looking | It takes a while, and you can leave; drawn again every 8 seconds | none |
| Something kept | How many | none: the things are the buttons |
| Nothing kept | Rouh looked; it goes on looking at what is new | none |

Data: `/api/dream-journal/private/` `state`, `open`, `list` (`about`, `before`), `one`, `gather`, `sort`, `back`.
`list` gives `items`, `total`, `next`, `doubtful`, `unsorted`.
What was said about a dream is never in `list`.
`back` also takes back "it is not".

Dropped: deleting a thing (it would be the only copy of some, and nobody asked), a date picker, grouping by month.
Open: more than forty unsure ones show the first forty, and the next come as those are answered.
