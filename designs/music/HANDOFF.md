# Handoff: Music

The design for the Music page (30 November 2026), made before the code from `journeys.md`. One direction, A, shown in five states (`a-playing`, `a-long-phone`, `a-idle`, `a-lapsed`, `a-connect`), built by `build.py` from the page's own `src/musicpage.js` and `src/musicpage.css` with a stand-in for `/api/music` (made-up names only).
Those two files are what ships, as `rouh/static/musicpage.js` and `rouh/static/musicpage.css`: the owner restyles the page in that one stylesheet, under the prefix `msc-`.

## Journeys and targets

| Journey | Target | In the design |
|---|---|---|
| 1. What is playing, and where? | 0 presses, 2 s, above the fold at 390 px | The strip: cover, title, artist, album, progress with both times, "Playing on Rouh" |
| 2. Pause, skip, louder | 1 press, on screen at both widths | Transport and volume in the strip |
| 3. Play something by name | 1 field + 1 press | Search is the first tab; Enter, then Play |
| 4. Start one of my playlists | 2 presses | Playlists tab, Play |
| 5. Move to another speaker | 2 presses | The speaker's name in the strip opens Speakers; Play here |
| 6. Up next, and add to it | 1 press each | Up next tab; Add to queue on a song in Search; "Find a song to add" in Up next |
| 7. Keep this song | Like 1 press; a playlist 2 | Like in the strip; Add to playlist menu, with "New playlist with this song" in it; Undo in the toast |
| 8. Connect the first time | 3 presses + a paste | Three steps, the Redirect URI with Copy, Client ID, Save, Connect Spotify |

## Navigation

One link, Music, in the Now group of the navigation (from its gene manifest), at `/music`; a layer beside the chat like Apps and Home. Inside it: the strip, then four tabs (Search, Up next, Playlists, Speakers); a playlist opens in place with "All playlists" back. With nothing playing it opens on Speakers.

## The data the backend supplies

`GET /api/music`: `connected`, `setup {client_id, redirect, can_set}`, `account {name, product}`, `player {playing, device {id, name, type, volume, can_volume, home}, item {uri, name, artists, album, cover, duration_ms, kind}, progress_ms, shuffle, repeat}`, `saved`, `devices[]`, `home`, `home_found`, and `lapsed`, `said` or `problem` when there is something to say. Covers are `/api/music/cover?u=...`, so the page asks no other site. The rest is in `rouh/web/music.py`.

## Tokens

Rouh's own, from `app.css`: `--bg`, `--panel`, `--line`, `--line-soft`, `--text`, `--dim`, `--dimmer`, `--accent` (the one accent: Play/Pause, on-states), `--accent-ink`, `--accent-soft` (the playing row), `--good` (Playing, always with the bars mark and the word), `--warn` and `--bad` (with the warning mark), `--focus`, `--radius` 14, `--radius-s` 9, `--shadow`. The page's own: `--msc-cover` (168 desk, 104 phone), `--msc-gap`, `--msc-track`, `--msc-fill`, `--msc-row` 52, `--msc-tile`.
Rouh is dark only; the prototype's light tokens (`build.py`) are for the check and for a light theme if Rouh gets one.

## Dropped, and why

- Recommendations, related artists and "songs like this": closed to new Spotify apps since late 2024.
- Lyrics and a full-screen player: not in the brief; the owner restyles from here.

## Open

- The home speaker appears in Spotify's device list only after it has been signed in once by picking "Rouh" in the Spotify app at home (zero-config login).
