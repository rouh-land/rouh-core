# Loop log: Music

One direction, A, shown in five states (`a-playing`, `a-long-phone`, `a-idle`, `a-lapsed`, `a-connect`) and eight states clicked into from `a-playing` (search, queue, playlists, an open playlist, speakers, the Add to playlist menu, the toast after adding, the menu's new-playlist field).
Each round was a new critic, given `critic-prompt.md` word for word, the brief, journeys, states, the guide's paths and the screenshots.

## Round 1: 3 blockers (fix)

1. On a phone the Add to playlist menu opened off the left edge of the screen.
2. With nothing playing, the big Play did nothing anybody could see.
3. With nothing playing, the speakers were not listed (states.md, MUST 2).

Changed: the menu spans the strip on a phone; Play is disabled until there is something to play; the page opens on Speakers when nothing plays.
Quality: Shuffle and Repeat show "on" by a dot as well as colour; every list button and menu row is 44 px on a phone (icon-only there, with its name for screen readers); the playing row in Up next says Playing instead of offering Play; a disabled volume says why; tabs have an outline.

## Round 2: 1 blocker (fix)

1. On a phone the open menu widened the page's scroll box, so it could scroll sideways.

Changed: the menu sits inside the strip's own width.
Quality: New playlist is a field in the menu, not the browser's prompt; a not-Premium account has its controls disabled, matching the line that says so; Up next has "Find a song to add"; Like shows the word Liked, not only a filled heart; the lapsed view says its sentence once and offers Disconnect; links on the Connect view use the accent; the selected tab is bolder; "Phone / Phone" became "Phone / Spotify app"; the missing-Rouh line appears once.

## Round 3: 2 blockers (fixed after the last round)

1. The menu said "Your playlists, 20" while the tab said 24 (the menu leaves out playlists that cannot be added to).
2. In the prototype, Play on a search result or a playlist did not change the song (the prototype's stand-in, not the page).

Changed, and proved by a scripted walk at 1440 and 390 px (`Play Copper Rain` puts Copper Rain in the strip; `Play Running` starts Running's first song; the menu reads "Playlists you can add to, 20" beside "Playlists 24"; Escape closes the menu; removing a song takes it out of the list and the count together; the arrow keys move between tabs and keep focus):
- the menu's label; the stand-in plays what is pressed, keeps each playlist's songs and Liked per song.
- Quality: Escape closes the menu wherever focus is; the menu's field is a pill like every other; "Save a Client ID first." beside the disabled Connect; Shuffle and Repeat are not shown on for a not-Premium account.

Kept as is, with the reason: the yellow focus ring is Rouh's own `--focus` token on every screen; the gap above the tabs is the page's one gap (20 px) plus the strip's own; Remove keeps the X, labelled "Remove ... from this playlist", with Undo in the toast.

Built into the real page, one more fault was found and fixed in the browser: while not connected, the four-second read redrew the Connect view and wiped a Client ID being typed. The prefix moved from `mu-` to `msc-`, because Rouh's Models page already uses `mu-` (`.mu-now` in app.css right-aligned the title).
