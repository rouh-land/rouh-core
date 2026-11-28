# Handoff: the watch list's title page (step 202-06)

Built straight into `rouh/static/watchlistpage.js` and `watchlistpage.css`; the prototype (`a-title*/`) is that same script over `mock.js`, built by `build.mjs`.

## Journeys and targets
1. Rate it: 1 tap on one of ten numbers in one line; the same number again clears it. No Save.
2. Watched and To watch: two switches side by side in the button group, 1 press each, neither moves the other.
3. No history: no count and no dates anywhere.
4. Tags: one row under the title, genres (filled pills, not editable) then his own (outlined in the accent, with a cross), then Add tag, which opens a box in place.
5. Where to watch: from JustWatch, In the US and In Bulgaria side by side when there is room; each service with its logo, how (Stream, Free, Free with ads, Rent, Buy), price, quality, and in Bulgaria whether it has Bulgarian subtitles or audio.
6. About it: in the right column under the cast, clamped to five lines with Read more.
7. Everything else: one button group (the next episode for a show, Watched, To watch, Put first, Open <service>, More); More holds Edit the details, Look up its details again, Move to another list, Remove from the list.

## Old place -> new home
Status (three-way) -> the two switches. "Watched N times: dates" -> removed. Tags section -> the tags row. Where to watch box -> JustWatch. About at the bottom -> the hero. More section -> More in the group. The rating's big number, dash, "not rated yet" and Save -> removed.

## On the list
Up next = to watch or watching; Watched = the switch on; a title can be in both. "Watched it" on Tonight and on a card turns Watched on and takes it off Up next in one press, with Undo (it says so in its label for screen readers and in the toast). A title off Up next offers Watch again.

## Data the backend supplies (`rouh/watchlist.py`)
`watched` (bool), `up_next` (bool), `status` (to_watch, watching, off), `where_to_watch` ([{country, said, link, offers: [{service, logo_src, kind, kind_said, price, quality, url, bg_audio, bg_subs}]}]), `where_at`. `POST /api/watch/<n>/where` asks JustWatch when what is kept is a day old; `GET /api/watch/logo/<name>` serves a kept logo. Migration `0288_watched_switch`.

## Tokens
Unchanged from step 202-05 (Rouh's dark set, the list's light set): one accent, `--accent` #5ec2ff dark / #0a64a4 light, `--accent-soft` for a switch that is on and for his own tags.

## Dropped, and why
Watch dates and counts (Petar: not Netflix). Save on the rating (Petar). The Where to watch text box (Petar will never fill it in).

## Open
The rating's ten numbers are 44 px tall but about 32 px wide on a 390 px phone, because Petar asked for one line.
